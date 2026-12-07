import calendar
from collections import defaultdict
from datetime import date

from odoo import _, fields, models
from odoo.exceptions import UserError


class HrOtSheet(models.Model):
    _inherit = "hr.ot.sheet"

    jin_nopay_import_id = fields.Many2one(
        "hr.payroll.import", string="No Pay Import", readonly=True, copy=False
    )
    jin_generated = fields.Boolean(
        string="Generated from Attendance", readonly=True, copy=False
    )
    jin_warning = fields.Text(string="Generation Notes", readonly=True, copy=False)

    def _jin_period(self):
        self.ensure_one()
        year, month = int(self.year), int(self.month)
        return date(year, month, 1), date(
            year, month, calendar.monthrange(year, month)[1]
        )

    def _jin_ensure_input_type(self, code, name):
        InputType = self.env["hr.payslip.input.type"].sudo()
        return InputType.search([("code", "=", code)], limit=1) or InputType.create(
            {"name": name, "code": code}
        )

    def action_jin_generate_from_attendance(self):
        """Fill the OT lines (normal OT hrs, holiday OT hrs, late hrs) from the
        processed attendances of the month, and put absent days on a Payroll
        Import as No Pay. Existing generated lines are replaced; lines typed
        or imported by hand are left alone."""
        self.ensure_one()
        if self.state != "draft":
            raise UserError(_("Only a draft OT Sheet can be generated."))
        company = self.env.company
        date_from, date_to = self._jin_period()
        attendances = self.env["hr.attendance"].search(
            [
                ("jin_work_date", ">=", date_from),
                ("jin_work_date", "<=", date_to),
                ("employee_id.company_id", "=", company.id),
                ("check_out", "!=", False),
            ]
        )
        attendances.action_jin_recompute()
        totals = defaultdict(lambda: {"ot": 0.0, "holiday": 0.0, "late": 0.0})
        ot_multiplier = company.jin_ot_multiplier or 1.5
        for att in attendances:
            row = totals[att.employee_id]
            if att.jin_ot_hours and (
                not company.jin_ot_requires_approval or att.ot_approved
            ):
                row["ot"] += att.jin_ot_hours
            if att.jin_holiday_hours and not att._jin_gets_lieu():
                # OT Sheet pays holiday hours at the OT Rate (= ot_multiplier x hourly),
                # so convert the holiday multiplier into equivalent OT hours.
                row["holiday"] += (
                    att.jin_holiday_hours * att.jin_holiday_multiplier / ot_multiplier
                )
            row["late"] += (att.jin_late_minutes + att.jin_early_minutes) / 60.0
        self.line_ids.filtered(lambda l: l.jin_generated and not l.applied).unlink()
        hand_made = {l.employee_id for l in self.line_ids}
        Line = self.env["hr.ot.sheet.line"]
        skipped = []
        for employee, row in totals.items():
            if not any(row.values()):
                continue
            if employee in hand_made:
                skipped.append(employee.name)
                continue
            Line.create(
                {
                    "sheet_id": self.id,
                    "employee_id": employee.id,
                    "jin_generated": True,
                    "ot_normal_hrs": round(row["ot"], 2),
                    "ot_holiday_hrs": round(row["holiday"], 2),
                    "late_ded_hrs": round(row["late"], 2),
                }
            )
        notes = self._jin_generate_nopay(date_from, date_to)
        open_missing = self.env["jin.attendance.exception"].search_count(
            [
                ("date", ">=", date_from),
                ("date", "<=", date_to),
                ("state", "=", "open"),
                (
                    "exception_type",
                    "in",
                    ("missing_in", "missing_out", "invalid_shift"),
                ),
                ("company_id", "=", company.id),
            ]
        )
        if open_missing:
            notes.append(
                _(
                    "%s open missing-punch / invalid-shift exceptions this month "
                    "are not counted until they are resolved.",
                    open_missing,
                )
            )
        if skipped:
            notes.append(
                _("Already on the sheet (not overwritten): %s", ", ".join(skipped))
            )
        self.write({"jin_generated": True, "jin_warning": "\n".join(notes) or False})
        return True

    def _jin_generate_nopay(self, date_from, date_to):
        company = self.env.company
        absences = self.env["jin.attendance.exception"].search(
            [
                ("date", ">=", date_from),
                ("date", "<=", date_to),
                ("state", "=", "open"),
                ("exception_type", "=", "absent"),
                ("company_id", "=", company.id),
            ]
        )
        days = defaultdict(int)
        for absence in absences:
            days[absence.employee_id] += 1
        if not days:
            return []
        code = company.jin_nopay_input_code or "NPS"
        input_type = self._jin_ensure_input_type(code, _("No Pay"))
        Import = self.env["hr.payroll.import"]
        nopay = self.jin_nopay_import_id
        if nopay and nopay.state != "draft":
            return [_("No Pay import %s is already applied; not changed.", nopay.name)]
        if not nopay:
            nopay = Import.create({"month": self.month, "year": self.year})
            self.jin_nopay_import_id = nopay
        nopay.line_ids.filtered(lambda l: not l.applied).unlink()
        divisor = company.jin_nopay_divisor or 30.0
        notes = []
        for employee, count in days.items():
            contract = employee.contract_id
            if not contract:
                notes.append(
                    _("%s: %s absent days but no contract.", employee.name, count)
                )
                continue
            self.env["hr.payroll.import.line"].create(
                {
                    "import_id": nopay.id,
                    "employee_id": employee.id,
                    "input_type_id": input_type.id,
                    "amount": -round(contract.wage / divisor * count, 2),
                    "description": _("%s absent day(s)", count),
                }
            )
        return notes


class HrOtSheetLine(models.Model):
    _inherit = "hr.ot.sheet.line"

    jin_generated = fields.Boolean(string="From Attendance", readonly=True, copy=False)
