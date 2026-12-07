from datetime import date, timedelta

from odoo import _, api, fields, models


class HrAttendance(models.Model):
    _inherit = "hr.attendance"

    jin_lieu_allocation_id = fields.Many2one(
        "hr.leave.allocation", string="Lieu Leave", readonly=True, copy=False
    )

    def _jin_gets_lieu(self):
        self.ensure_one()
        company = self.employee_id.company_id
        return bool(
            self.jin_holiday_hours
            and company.jin_lieu_leave_type_id
            and self.employee_id.category_ids & company.jin_lieu_tag_ids
        )

    def _jin_grant_lieu(self):
        """One lieu-leave day (valid to 31 December) per holiday attendance of a
        lieu-category employee. Never granted twice for the same attendance."""
        Allocation = self.env["hr.leave.allocation"].sudo()
        for attendance in self.filtered(
            lambda a: not a.jin_lieu_allocation_id and a._jin_gets_lieu()
        ):
            day = attendance.jin_work_date
            allocation = Allocation.create(
                {
                    "name": _("Lieu leave for work on %s", day),
                    "holiday_type": "employee",
                    "employee_id": attendance.employee_id.id,
                    "holiday_status_id": (
                        attendance.employee_id.company_id.jin_lieu_leave_type_id.id
                    ),
                    "number_of_days": 1,
                    "date_from": day,
                    "date_to": date(day.year, 12, 31),
                }
            )
            if allocation.state != "validate":
                allocation.action_validate()
            attendance.sudo().jin_lieu_allocation_id = allocation

    @api.model
    def _cron_jin_grant_lieu(self):
        since = fields.Date.context_today(self) - timedelta(days=31)
        self.search(
            [
                ("jin_work_date", ">=", since),
                ("jin_holiday_hours", ">", 0),
                ("check_out", "!=", False),
                ("jin_lieu_allocation_id", "=", False),
            ]
        )._jin_grant_lieu()
