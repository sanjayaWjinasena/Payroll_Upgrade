from datetime import date, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class HrLeaveType(models.Model):
    _inherit = "hr.leave.type"

    jin_is_short_leave = fields.Boolean(
        string="Short Leave",
        help="Approved short leave covering a late arrival or early departure cancels "
        "those late / early minutes.",
    )
    jin_short_max_per_month = fields.Integer(string="Short Leaves per Month", default=2)
    jin_short_max_hours = fields.Float(string="Max Hours per Short Leave", default=1.5)
    jin_employee_category_ids = fields.Many2many(
        "hr.employee.category",
        "jin_leave_type_category_rel",
        "leave_type_id",
        "tag_id",
        string="Allowed Employee Tags",
        help=(
            "Only employees with one of these tags may take this time off. Empty = all."
        ),
    )
    jin_is_prorata = fields.Boolean(
        string="First-Year Pro-Rata",
        help="Employees who joined last year get an allocation for this year depending "
        "on the quarter they joined in.",
    )
    jin_prorata_q1 = fields.Float(string="Joined Jan-Mar", default=14)
    jin_prorata_q2 = fields.Float(string="Joined Apr-Jun", default=10)
    jin_prorata_q3 = fields.Float(string="Joined Jul-Sep", default=7)
    jin_prorata_q4 = fields.Float(string="Joined Oct-Dec", default=4)

    def _jin_prorata_days(self, joined):
        self.ensure_one()
        quarter = (joined.month - 1) // 3
        return [
            self.jin_prorata_q1,
            self.jin_prorata_q2,
            self.jin_prorata_q3,
            self.jin_prorata_q4,
        ][quarter]

    def action_jin_generate_prorata(self, year=None):
        """Allocations for employees whose first contract started last year."""
        year = year or fields.Date.context_today(self).year
        Allocation = self.env["hr.leave.allocation"].sudo()
        created = Allocation
        for leave_type in self.filtered("jin_is_prorata"):
            employees = self.env["hr.employee"].search(
                [
                    ("first_contract_date", ">=", date(year - 1, 1, 1)),
                    ("first_contract_date", "<=", date(year - 1, 12, 31)),
                    (
                        "company_id",
                        "in",
                        (leave_type.company_id or self.env.companies).ids,
                    ),
                ]
            )
            for employee in employees:
                if leave_type.jin_employee_category_ids and not (
                    employee.category_ids & leave_type.jin_employee_category_ids
                ):
                    continue
                if Allocation.search_count(
                    [
                        ("employee_id", "=", employee.id),
                        ("holiday_status_id", "=", leave_type.id),
                        ("date_from", ">=", date(year, 1, 1)),
                        ("date_from", "<=", date(year, 12, 31)),
                    ]
                ):
                    continue
                days = leave_type._jin_prorata_days(employee.first_contract_date)
                if not days:
                    continue
                allocation = Allocation.create(
                    {
                        "name": _(
                            "First-year %(type)s %(year)s",
                            type=leave_type.name,
                            year=year,
                        ),
                        "holiday_type": "employee",
                        "employee_id": employee.id,
                        "holiday_status_id": leave_type.id,
                        "number_of_days": days,
                        "date_from": date(year, 1, 1),
                        "date_to": date(year, 12, 31),
                    }
                )
                if allocation.state != "validate":
                    allocation.action_validate()
                created |= allocation
        return created

    @api.model
    def _cron_jin_prorata(self):
        self.search([("jin_is_prorata", "=", True)]).action_jin_generate_prorata()


class HrLeave(models.Model):
    _inherit = "hr.leave"

    @api.constrains("holiday_status_id", "employee_id", "date_from", "date_to", "state")
    def _jin_check_leave_rules(self):
        for leave in self:
            leave_type, employee = leave.holiday_status_id, leave.employee_id
            if not employee or leave.state in ("refuse", "cancel"):
                continue
            tags = leave_type.jin_employee_category_ids
            if tags and not (employee.category_ids & tags):
                raise ValidationError(
                    _(
                        "%(type)s is only for employees tagged %(tags)s.",
                        type=leave_type.name,
                        tags=", ".join(tags.mapped("name")),
                    )
                )
            if not leave_type.jin_is_short_leave:
                continue
            hours = (leave.date_to - leave.date_from).total_seconds() / 3600
            if (
                leave_type.jin_short_max_hours
                and hours > leave_type.jin_short_max_hours + 1e-6
            ):
                raise ValidationError(
                    _(
                        "A short leave can be at most %s hours.",
                        leave_type.jin_short_max_hours,
                    )
                )
            if leave_type.jin_short_max_per_month:
                first = leave.date_from.replace(day=1, hour=0, minute=0, second=0)
                nxt = (first + timedelta(days=32)).replace(day=1)
                count = self.search_count(
                    [
                        ("employee_id", "=", employee.id),
                        ("holiday_status_id", "=", leave_type.id),
                        ("state", "not in", ("refuse", "cancel")),
                        ("date_from", ">=", first),
                        ("date_from", "<", nxt),
                    ]
                )
                if count > leave_type.jin_short_max_per_month:
                    raise ValidationError(
                        _(
                            "Only %s short leaves are allowed per month.",
                            leave_type.jin_short_max_per_month,
                        )
                    )
