from odoo import api, fields, models

from .resource_calendar import HOLIDAY_TYPES

DAY_TYPES = [("working", "Working Day"), ("off", "Off Day")] + HOLIDAY_TYPES


class HrAttendance(models.Model):
    _inherit = "hr.attendance"

    jin_work_date = fields.Date(
        string="Work Date",
        compute="_compute_jin_rules",
        store=True,
        index=True,
        help="Local date of the shift this attendance belongs to (night "
        "shifts keep the "
        "date they started).",
    )
    jin_scheduled_start = fields.Datetime(
        string="Scheduled Start", compute="_compute_jin_rules", store=True
    )
    jin_scheduled_end = fields.Datetime(
        string="Scheduled End", compute="_compute_jin_rules", store=True
    )
    jin_day_type = fields.Selection(
        DAY_TYPES, string="Day Type", compute="_compute_jin_rules", store=True
    )
    jin_late_minutes = fields.Integer(
        string="Late (min)", compute="_compute_jin_rules", store=True
    )
    jin_early_minutes = fields.Integer(
        string="Early Out (min)", compute="_compute_jin_rules", store=True
    )
    jin_ot_hours = fields.Float(
        string="Normal OT (h)", compute="_compute_jin_rules", store=True
    )
    jin_holiday_hours = fields.Float(
        string="Holiday Paid (h)", compute="_compute_jin_rules", store=True
    )
    jin_holiday_multiplier = fields.Float(
        string="Holiday Multiplier", compute="_compute_jin_rules", store=True
    )
    jin_is_late = fields.Boolean(
        string="Late", compute="_compute_jin_rules", store=True
    )
    jin_division_id = fields.Many2one(
        related="employee_id.jin_division_id", store=True, string="Division"
    )
    jin_job_id = fields.Many2one(
        related="employee_id.job_id", store=True, string="Job Position"
    )
    jin_punch_ids = fields.One2many(
        "jin.attendance.punch", "attendance_id", string="Punches"
    )
    jin_amended = fields.Boolean(string="Amended", readonly=True, copy=False)

    @api.depends("employee_id", "check_in", "check_out")
    def _compute_jin_rules(self):
        Rules = self.env["jin.attendance.rules"]
        for attendance in self:
            if not attendance.employee_id or not attendance.check_in:
                attendance.update(
                    {
                        "jin_work_date": False,
                        "jin_scheduled_start": False,
                        "jin_scheduled_end": False,
                        "jin_day_type": False,
                        "jin_late_minutes": 0,
                        "jin_early_minutes": 0,
                        "jin_ot_hours": 0.0,
                        "jin_holiday_hours": 0.0,
                        "jin_holiday_multiplier": 0.0,
                        "jin_is_late": False,
                    }
                )
                continue
            values = Rules.evaluate(
                attendance.employee_id, attendance.check_in, attendance.check_out
            )
            values["jin_is_late"] = bool(values["jin_late_minutes"])
            attendance.update(values)

    def action_jin_recompute(self):
        """Re-apply the rules (after changing schedules, holidays or settings)."""
        self._compute_jin_rules()
        return True
