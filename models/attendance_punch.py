import base64
import csv
import io
from datetime import datetime, timedelta

import pytz

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .attendance_schedule import to_utc_naive

try:
    from openpyxl import load_workbook
except ImportError:  # pragma: no cover
    load_workbook = None

CODE_HEADERS = {
    "code",
    "emp_code",
    "employee code",
    "emp code",
    "badge",
    "badge id",
    "barcode",
    "epf",
    "epf no",
    "id",
    "enroll no",
    "enrollno",
    "user id",
}
TIME_HEADERS = {
    "datetime",
    "date time",
    "date_time",
    "punch time",
    "time",
    "timestamp",
    "check time",
    "checktime",
}
DATE_HEADERS = {"date", "punch date"}
CLOCK_HEADERS = {"clock", "punch clock", "hour"}
DEVICE_HEADERS = {"device", "terminal", "machine", "device id"}
DATE_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y %H:%M",
    "%m/%d/%Y %H:%M:%S",
    "%m/%d/%Y %H:%M",
    "%d-%m-%Y %H:%M:%S",
    "%d-%m-%Y %H:%M",
    "%Y/%m/%d %H:%M:%S",
    "%Y/%m/%d %H:%M",
)
MIN_GAP = timedelta(minutes=2)  # punches closer than this are duplicates


def parse_datetime(value):
    if isinstance(value, datetime):
        return value.replace(microsecond=0)
    text = str(value or "").strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValueError(text)


class AttendancePunchImport(models.Model):
    _name = "jin.attendance.punch.import"
    _description = "Attendance Punch Import"
    _inherit = ["mail.thread"]
    _order = "id desc"

    name = fields.Char(default=lambda self: _("New"), readonly=True, copy=False)
    company_id = fields.Many2one(
        "res.company", default=lambda self: self.env.company, required=True
    )
    import_file = fields.Binary(string="Punch File (CSV / XLSX)")
    import_filename = fields.Char()
    state = fields.Selection(
        [("draft", "Draft"), ("loaded", "Loaded"), ("processed", "Processed")],
        default="draft",
        tracking=True,
    )
    punch_ids = fields.One2many("jin.attendance.punch", "import_id", string="Punches")
    punch_count = fields.Integer(compute="_compute_counts")
    attendance_count = fields.Integer(compute="_compute_counts")
    exception_count = fields.Integer(compute="_compute_counts")
    log = fields.Text(readonly=True)

    @api.depends("punch_ids.state", "punch_ids.attendance_id")
    def _compute_counts(self):
        for rec in self:
            rec.punch_count = len(rec.punch_ids)
            rec.attendance_count = len(rec.punch_ids.attendance_id)
            rec.exception_count = self.env["jin.attendance.exception"].search_count(
                [("punch_id", "in", rec.punch_ids.ids)]
            )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "jin.attendance.punch.import"
                ) or _("New")
        return super().create(vals_list)

    # -- reading the file -----------------------------------------------

    def _read_rows(self):
        data = base64.b64decode(self.import_file)
        name = (self.import_filename or "").lower()
        if name.endswith((".xlsx", ".xlsm")):
            if not load_workbook:
                raise UserError(
                    _("The Python library openpyxl is needed to read Excel files.")
                )
            sheet = load_workbook(
                io.BytesIO(data), data_only=True, read_only=True
            ).active
            return [list(row) for row in sheet.iter_rows(values_only=True)]
        text = data.decode("utf-8-sig", errors="replace")
        dialect = (
            csv.Sniffer().sniff(text[:2048], delimiters=",;\t")
            if text.strip()
            else "excel"
        )
        return [row for row in csv.reader(io.StringIO(text), dialect)]

    @staticmethod
    def _columns(header):
        names = [str(c or "").strip().lower() for c in header]

        def find(options):
            return next((i for i, n in enumerate(names) if n in options), None)

        cols = {
            "code": find(CODE_HEADERS),
            "datetime": find(TIME_HEADERS),
            "date": find(DATE_HEADERS),
            "clock": find(CLOCK_HEADERS),
            "device": find(DEVICE_HEADERS),
        }
        if cols["code"] is None:
            raise UserError(
                _(
                    'No employee code column found. Name it "Code", "Badge ID" '
                    'or "EPF No".'
                )
            )
        if cols["datetime"] is None and (cols["date"] is None or cols["clock"] is None):
            raise UserError(
                _(
                    'No punch time column found. Use one "DateTime" column, or '
                    '"Date" and "Clock" columns.'
                )
            )
        return cols

    def _employee_map(self):
        field = "epf_no" if self.company_id.jin_punch_key == "epf" else "barcode"
        employees = self.env["hr.employee"].search(
            [("company_id", "=", self.company_id.id), (field, "!=", False)]
        )
        return {str(e[field]).strip(): e for e in employees}

    def action_load(self):
        self.ensure_one()
        if not self.import_file:
            raise UserError(_("Choose a punch file first."))
        rows = self._read_rows()
        if len(rows) < 2:
            raise UserError(_("The file has no punches."))
        cols = self._columns(rows[0])
        employees = self._employee_map()
        tz = pytz.timezone(self.company_id.jin_punch_tz or "Asia/Colombo")
        Punch = self.env["jin.attendance.punch"]
        errors, values = [], []
        for number, row in enumerate(rows[1:], 2):
            row = list(row) + [None] * 10
            code = str(row[cols["code"]] or "").strip()
            code = code.removesuffix(".0")
            if not code:
                continue
            employee = employees.get(code)
            if not employee:
                errors.append(
                    _(
                        "Row %(row)s: no employee with code %(code)s",
                        row=number,
                        code=code,
                    )
                )
                continue
            try:
                if cols["datetime"] is not None:
                    local = parse_datetime(row[cols["datetime"]])
                else:
                    local = parse_datetime(
                        "%s %s" % (row[cols["date"]], row[cols["clock"]])
                    )
            except ValueError as err:
                errors.append(
                    _(
                        'Row %(row)s: cannot read the time "%(value)s"',
                        row=number,
                        value=err,
                    )
                )
                continue
            values.append(
                {
                    "import_id": self.id,
                    "employee_id": employee.id,
                    "raw_code": code,
                    "punch_time": to_utc_naive(tz.localize(local)),
                    "device": cols["device"] is not None
                    and str(row[cols["device"]] or "")
                    or False,
                }
            )
        existing = {
            (p.employee_id.id, p.punch_time)
            for p in Punch.search(
                [
                    ("employee_id", "in", list({v["employee_id"] for v in values})),
                    ("punch_time", "in", [v["punch_time"] for v in values]),
                ]
            )
        }
        new = [v for v in values if (v["employee_id"], v["punch_time"]) not in existing]
        Punch.create(new)
        self.write(
            {
                "state": "loaded",
                "import_file": False,
                "log": _(
                    "%(new)s punches loaded, %(dup)s already known, %(err)s errors.",
                    new=len(new),
                    dup=len(values) - len(new),
                    err=len(errors),
                )
                + ("\n" + "\n".join(errors[:200]) if errors else ""),
            }
        )
        return True

    def action_process(self):
        for rec in self:
            rec.punch_ids.filtered(lambda p: p.state == "new")._jin_pair()
            rec.state = "processed"
        return True

    def action_view_punches(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "jin.attendance.punch",
            "name": _("Punches"),
            "view_mode": "tree,form",
            "domain": [("import_id", "=", self.id)],
        }

    def action_view_attendances(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "hr.attendance",
            "name": _("Attendances"),
            "view_mode": "tree,form",
            "domain": [("id", "in", self.punch_ids.attendance_id.ids)],
        }

    def action_view_exceptions(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "jin.attendance.exception",
            "name": _("Exceptions"),
            "view_mode": "tree,form",
            "domain": [("punch_id", "in", self.punch_ids.ids)],
        }


class AttendancePunch(models.Model):
    _name = "jin.attendance.punch"
    _description = "Attendance Punch"
    _order = "employee_id, punch_time"

    import_id = fields.Many2one(
        "jin.attendance.punch.import", ondelete="cascade", index=True
    )
    employee_id = fields.Many2one("hr.employee", required=True, index=True)
    company_id = fields.Many2one(related="employee_id.company_id", store=True)
    raw_code = fields.Char(string="Code in File")
    punch_time = fields.Datetime(required=True, index=True)
    device = fields.Char()
    state = fields.Selection(
        [
            ("new", "New"),
            ("used", "Used"),
            ("duplicate", "Duplicate"),
            ("error", "Exception"),
        ],
        default="new",
        required=True,
    )
    attendance_id = fields.Many2one("hr.attendance", ondelete="set null", index=True)

    _sql_constraints = [
        (
            "employee_time_uniq",
            "unique(employee_id, punch_time)",
            "This punch is already loaded.",
        )
    ]

    def _jin_pair(self):
        """Turn punches into attendances: per scheduled shift (or per local day on
        off days) the first punch is the check-in and the last the check-out.
        A shift with a single punch becomes a missing-punch exception."""
        Attendance = self.env["hr.attendance"].sudo()
        Exception_ = self.env["jin.attendance.exception"].sudo()
        for employee in self.employee_id:
            punches = self.filtered(lambda p: p.employee_id == employee).sorted(
                "punch_time"
            )
            if not punches:
                continue
            first = employee._jin_local_date(punches[0].punch_time)
            last = employee._jin_local_date(punches[-1].punch_time)
            shifts = employee._jin_shifts(
                first - timedelta(days=1), last + timedelta(days=1)
            )
            groups, shift_of = {}, {}
            for punch in punches:
                shift = employee._jin_match_shift(shifts, punch.punch_time)
                key = (
                    (shift["start"], shift["end"])
                    if shift
                    else employee._jin_local_date(punch.punch_time)
                )
                groups[key] = (groups.get(key) or self.browse()) | punch
                shift_of[key] = shift
            for key, group in groups.items():
                group = group.sorted("punch_time")
                kept = group[:1]
                for punch in group[1:]:
                    if punch.punch_time - kept[-1].punch_time < MIN_GAP:
                        punch.state = "duplicate"
                    else:
                        kept |= punch
                if len(kept) < 2:
                    shift = shift_of[key]
                    day = (
                        shift["date"]
                        if shift
                        else employee._jin_local_date(kept.punch_time)
                    )
                    missing = "missing_out"
                    if (
                        shift
                        and kept.punch_time
                        > shift["start"] + (shift["end"] - shift["start"]) / 2
                    ):
                        missing = "missing_in"
                    kept.state = "error"
                    Exception_.create(
                        {
                            "employee_id": employee.id,
                            "date": day,
                            "punch_id": kept.id,
                            "exception_type": missing,
                            "note": _(
                                "Only one punch at %s",
                                fields.Datetime.to_string(kept.punch_time),
                            ),
                        }
                    )
                    continue
                check_in, check_out = kept[0].punch_time, kept[-1].punch_time
                overlap = Attendance.search(
                    [
                        ("employee_id", "=", employee.id),
                        ("check_in", "<", check_out),
                        "|",
                        ("check_out", "=", False),
                        ("check_out", ">", check_in),
                    ],
                    limit=1,
                )
                if overlap:
                    if overlap.check_in == check_in and overlap.check_out == check_out:
                        kept.write({"state": "used", "attendance_id": overlap.id})
                    else:
                        kept.write({"state": "error"})
                        Exception_.create(
                            {
                                "employee_id": employee.id,
                                "punch_id": kept[0].id,
                                "date": employee._jin_local_date(check_in),
                                "exception_type": "invalid_shift",
                                "attendance_id": overlap.id,
                                "note": _("Punches overlap an existing attendance."),
                            }
                        )
                    continue
                attendance = Attendance.create(
                    {
                        "employee_id": employee.id,
                        "check_in": check_in,
                        "check_out": check_out,
                        "in_mode": "manual",
                        "out_mode": "manual",
                    }
                )
                kept.write({"state": "used", "attendance_id": attendance.id})
                if check_out - check_in > timedelta(hours=16):
                    Exception_.create(
                        {
                            "employee_id": employee.id,
                            "punch_id": kept[0].id,
                            "date": attendance.jin_work_date,
                            "attendance_id": attendance.id,
                            "exception_type": "invalid_shift",
                            "note": _(
                                "More than 16 hours between first and last punch."
                            ),
                        }
                    )
