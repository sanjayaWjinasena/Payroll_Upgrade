from datetime import timedelta

from odoo import api, fields, models

EXCEPTION_TYPES = [
    ("missing_in", "Missing In Punch"),
    ("missing_out", "Missing Out Punch"),
    ("absent", "Absent"),
    ("invalid_shift", "Invalid Shift"),
]


class AttendanceException(models.Model):
    _name = "jin.attendance.exception"
    _description = "Attendance Exception"
    _inherit = ["mail.thread"]
    _order = "date desc, employee_id"

    employee_id = fields.Many2one("hr.employee", required=True, index=True)
    company_id = fields.Many2one(related="employee_id.company_id", store=True)
    department_id = fields.Many2one(related="employee_id.department_id", store=True)
    division_id = fields.Many2one(
        related="employee_id.jin_division_id", store=True, string="Division"
    )
    date = fields.Date(required=True, index=True)
    exception_type = fields.Selection(EXCEPTION_TYPES, string="Type", required=True)
    state = fields.Selection(
        [("open", "Open"), ("resolved", "Resolved"), ("ignored", "Excused")],
        default="open",
        required=True,
        tracking=True,
    )
    punch_id = fields.Many2one("jin.attendance.punch", ondelete="set null")
    attendance_id = fields.Many2one("hr.attendance", ondelete="set null")
    amendment_ids = fields.One2many("jin.attendance.amendment", "exception_id")
    note = fields.Char()

    def action_ignore(self):
        self.write({"state": "ignored"})

    def action_reopen(self):
        self.write({"state": "open"})

    def action_request_amendment(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "jin.attendance.amendment",
            "view_mode": "form",
            "target": "current",
            "context": {
                "default_employee_id": self.employee_id.id,
                "default_date": self.date,
                "default_exception_id": self.id,
                "default_attendance_id": self.attendance_id.id,
                "default_requested_check_in": self.punch_id.punch_time,
            },
        }

    @api.model
    def _jin_detect_absences(self, day):
        """Absent exception for each employee scheduled to work on local date `day`
        who has no attendance, no approved time off covering the shift, and no
        missing-punch exception that day."""
        Employee = self.env["hr.employee"]
        created = self.browse()
        for employee in Employee.search([("resource_calendar_id", "!=", False)]):
            contract = employee.contract_id
            if contract.state != "open" or contract.date_start > day:
                continue
            shifts = employee._jin_shifts(day, day).get(day)
            if not shifts or employee._jin_holidays(day, day).get(day):
                continue
            start, end = shifts[0]["start"], shifts[-1]["end"]
            if (
                self.env["hr.attendance"]
                .sudo()
                .search_count(
                    [
                        ("employee_id", "=", employee.id),
                        ("check_in", "<", end),
                        "|",
                        ("check_out", "=", False),
                        ("check_out", ">", start),
                    ]
                )
            ):
                continue
            if (
                self.env["hr.leave"]
                .sudo()
                .search_count(
                    [
                        ("employee_id", "=", employee.id),
                        ("state", "=", "validate"),
                        ("date_from", "<", end),
                        ("date_to", ">", start),
                    ]
                )
            ):
                continue
            if self.search_count(
                [("employee_id", "=", employee.id), ("date", "=", day)]
            ):
                continue
            created |= self.create(
                {"employee_id": employee.id, "date": day, "exception_type": "absent"}
            )
        return created

    @api.model
    def _cron_detect_absences(self):
        today = fields.Date.context_today(self)
        self._jin_detect_absences(today - timedelta(days=1))
