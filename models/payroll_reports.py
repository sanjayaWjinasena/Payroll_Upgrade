import calendar
from collections import OrderedDict, defaultdict
from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

DONE_SLIPS = ("done", "paid")
MONTHS = [(str(m), calendar.month_name[m]) for m in range(1, 13)]


def tax_year_bounds(start_year):
    """Sri Lankan year of assessment: 1 April start_year .. 31 March start_year+1."""
    return date(start_year, 4, 1), date(start_year + 1, 3, 31)


class ResCompany(models.Model):
    _inherit = "res.company"

    jin_gratuity_min_years = fields.Integer(string="Gratuity after (years)", default=5)
    jin_gross_rule_code = fields.Char(string="Gross Salary Rule Code", default="GROSS")
    jin_tax_rule_code = fields.Char(string="PAYE / APIT Rule Code", default="PAYEE")


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    jin_gratuity_min_years = fields.Integer(
        related="company_id.jin_gratuity_min_years", readonly=False
    )
    jin_gross_rule_code = fields.Char(
        related="company_id.jin_gross_rule_code", readonly=False
    )
    jin_tax_rule_code = fields.Char(
        related="company_id.jin_tax_rule_code", readonly=False
    )


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    jin_service_years = fields.Integer(
        string="Completed Years of Service",
        compute="_compute_jin_gratuity",
        groups="hr.group_hr_user",
    )
    jin_gratuity_amount = fields.Monetary(
        string="Gratuity Due",
        compute="_compute_jin_gratuity",
        currency_field="jin_currency_id",
        groups="hr.group_hr_user",
        help="Half a month of the last wage for each completed year of service, once "
        "the minimum years (Settings) are reached (Payment of Gratuity Act).",
    )
    jin_currency_id = fields.Many2one(related="company_id.currency_id")

    def _jin_gratuity_on(self, on_date):
        """(completed years, amount) at on_date."""
        self.ensure_one()
        start = self.first_contract_date
        if not start or start > on_date:
            return 0, 0.0
        years = relativedelta(on_date, start).years
        wage = self.contract_id.wage if self.contract_id else 0.0
        if years < (self.company_id.jin_gratuity_min_years or 5):
            return years, 0.0
        return years, self.company_id.currency_id.round(wage / 2.0 * years)

    @api.depends("first_contract_date", "contract_id.wage", "departure_date")
    def _compute_jin_gratuity(self):
        today = fields.Date.context_today(self)
        for employee in self:
            years, amount = employee._jin_gratuity_on(employee.departure_date or today)
            employee.jin_service_years = years
            employee.jin_gratuity_amount = amount

    def action_jin_gratuity_to_import(self):
        """Put the gratuity on this month's Payroll Import (input GRATUITY)."""
        today = fields.Date.context_today(self)
        InputType = self.env["hr.payslip.input.type"].sudo()
        input_type = InputType.search(
            [("code", "=", "GRATUITY")], limit=1
        ) or InputType.create({"name": _("Gratuity"), "code": "GRATUITY"})
        Import = self.env["hr.payroll.import"]
        payroll_import = Import.search(
            [
                ("month", "=", str(today.month)),
                ("year", "=", today.year),
                ("state", "=", "draft"),
            ],
            limit=1,
        ) or Import.create({"month": str(today.month), "year": today.year})
        for employee in self:
            if not employee.jin_gratuity_amount:
                raise UserError(_("%s has no gratuity due.", employee.name))
            self.env["hr.payroll.import.line"].create(
                {
                    "import_id": payroll_import.id,
                    "employee_id": employee.id,
                    "input_type_id": input_type.id,
                    "amount": employee.jin_gratuity_amount,
                    "description": _("Gratuity, %s years", employee.jin_service_years),
                }
            )
        return {
            "type": "ir.actions.act_window",
            "res_model": "hr.payroll.import",
            "res_id": payroll_import.id,
            "view_mode": "form",
        }


# ---------------------------------------------------------------------------
# Gratuity provision
# ---------------------------------------------------------------------------


class GratuityProvision(models.TransientModel):
    _name = "jin.gratuity.provision"
    _description = "Gratuity Provision"

    date = fields.Date(required=True, default=fields.Date.context_today)
    company_id = fields.Many2one("res.company", default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    line_ids = fields.One2many("jin.gratuity.provision.line", "provision_id")
    total = fields.Monetary(compute="_compute_total")
    include_under_minimum = fields.Boolean(
        string="Include employees under the minimum years",
        help=(
            "Show the accrued (not yet payable) gratuity of everyone, for provisioning."
        ),
    )

    @api.depends("line_ids.amount")
    def _compute_total(self):
        for rec in self:
            rec.total = sum(rec.line_ids.mapped("amount"))

    def action_compute(self):
        self.ensure_one()
        self.line_ids.unlink()
        lines = []
        employees = self.env["hr.employee"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("first_contract_date", "!=", False),
            ]
        )
        for employee in employees:
            years, amount = employee._jin_gratuity_on(self.date)
            wage = employee.contract_id.wage
            if not amount and self.include_under_minimum:
                amount = self.currency_id.round(wage / 2.0 * years)
            if not years:
                continue
            lines.append(
                (
                    0,
                    0,
                    {
                        "employee_id": employee.id,
                        "join_date": employee.first_contract_date,
                        "years": years,
                        "wage": wage,
                        "amount": amount,
                    },
                )
            )
        self.line_ids = lines
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "current",
        }


class GratuityProvisionLine(models.TransientModel):
    _name = "jin.gratuity.provision.line"
    _description = "Gratuity Provision Line"
    _order = "amount desc"

    provision_id = fields.Many2one("jin.gratuity.provision", ondelete="cascade")
    currency_id = fields.Many2one(related="provision_id.currency_id")
    employee_id = fields.Many2one("hr.employee", readonly=True)
    department_id = fields.Many2one(related="employee_id.department_id")
    join_date = fields.Date(readonly=True)
    years = fields.Integer(readonly=True)
    wage = fields.Monetary(string="Last Wage", readonly=True)
    amount = fields.Monetary(string="Gratuity", readonly=True)


# ---------------------------------------------------------------------------
# Report wizards
# ---------------------------------------------------------------------------


class TaxCertificateWizard(models.TransientModel):
    _name = "jin.tax.certificate.wizard"
    _description = "T-10 / T-9 Tax Reports"

    def _default_year(self):
        today = fields.Date.context_today(self)
        return today.year - 1 if today.month <= 3 else today.year

    year = fields.Integer(
        string="Year of Assessment starting April", required=True, default=_default_year
    )
    employee_ids = fields.Many2many(
        "hr.employee",
        string="Employees",
        help="Empty = every employee with payslips in the year.",
    )
    company_id = fields.Many2one("res.company", default=lambda self: self.env.company)

    def _rows(self):
        """[{'employee', 'gross', 'tax', 'months'}] from validated payslips."""
        self.ensure_one()
        date_from, date_to = tax_year_bounds(self.year)
        company = self.company_id
        domain = [
            ("slip_id.state", "in", DONE_SLIPS),
            ("slip_id.date_to", ">=", date_from),
            ("slip_id.date_to", "<=", date_to),
            ("slip_id.company_id", "=", company.id),
            ("code", "in", [company.jin_gross_rule_code, company.jin_tax_rule_code]),
        ]
        if self.employee_ids:
            domain.append(("slip_id.employee_id", "in", self.employee_ids.ids))
        rows = OrderedDict()
        for line in (
            self.env["hr.payslip.line"].sudo().search(domain, order="employee_id")
        ):
            employee = line.slip_id.employee_id
            row = rows.setdefault(
                employee.id,
                {"employee": employee, "gross": 0.0, "tax": 0.0, "months": set()},
            )
            row["months"].add(line.slip_id.date_to.strftime("%Y-%m"))
            if line.code == company.jin_gross_rule_code:
                row["gross"] += line.total
            else:
                row["tax"] += abs(line.total)
        for row in rows.values():
            row["months"] = len(row["months"])
        return list(rows.values())

    def action_print_t10(self):
        return self.env.ref("Jinasena_Payroll_Upgrade.action_report_t10").report_action(
            self
        )

    def action_print_t9(self):
        return self.env.ref("Jinasena_Payroll_Upgrade.action_report_t9").report_action(
            self
        )


class HistoryCardWizard(models.TransientModel):
    _name = "jin.history.card.wizard"
    _description = "Annual Payroll History Card"

    year = fields.Integer(
        required=True, default=lambda self: fields.Date.context_today(self).year
    )
    employee_ids = fields.Many2many("hr.employee", string="Employees", required=True)

    def _cards(self):
        """[{'employee', 'codes': [(code, name)], 'months': [(label, {code: total})],
        'totals': {code: total}}]"""
        self.ensure_one()
        cards = []
        for employee in self.employee_ids:
            slips = (
                self.env["hr.payslip"]
                .sudo()
                .search(
                    [
                        ("employee_id", "=", employee.id),
                        ("state", "in", DONE_SLIPS),
                        ("date_to", ">=", date(self.year, 1, 1)),
                        ("date_to", "<=", date(self.year, 12, 31)),
                    ],
                    order="date_to",
                )
            )
            codes, months, totals = OrderedDict(), OrderedDict(), defaultdict(float)
            for slip in slips:
                label = slip.date_to.strftime("%b %Y")
                month = months.setdefault(label, defaultdict(float))
                for line in slip.line_ids.sorted("sequence"):
                    if not line.total:
                        continue
                    codes.setdefault(line.code, line.name)
                    month[line.code] += line.total
                    totals[line.code] += line.total
            cards.append(
                {
                    "employee": employee,
                    "codes": list(codes.items()),
                    "months": list(months.items()),
                    "totals": totals,
                }
            )
        return cards

    def action_print(self):
        return self.env.ref(
            "Jinasena_Payroll_Upgrade.action_report_history_card"
        ).report_action(self)


class AttendanceRegisterWizard(models.TransientModel):
    _name = "jin.attendance.register.wizard"
    _description = "Monthly Attendance Register"

    month = fields.Selection(
        MONTHS,
        required=True,
        default=lambda self: str(fields.Date.context_today(self).month),
    )
    year = fields.Integer(
        required=True, default=lambda self: fields.Date.context_today(self).year
    )
    department_ids = fields.Many2many(
        "hr.department", string="Departments", help="Empty = all departments."
    )
    company_id = fields.Many2one("res.company", default=lambda self: self.env.company)

    def _days(self):
        year, month = int(self.year), int(self.month)
        return [
            date(year, month, d)
            for d in range(1, calendar.monthrange(year, month)[1] + 1)
        ]

    def _register(self):
        """[{'employee', 'cells': [code per day], 'summary': {code: count}, 'late':
        min}]
        Codes: P present, L late, A absent, LV time off, H holiday, HW holiday worked,
        OFF off day, M missing punch, '' not scheduled / not employed."""
        self.ensure_one()
        days = self._days()
        first, last = days[0], days[-1]
        domain = [("company_id", "=", self.company_id.id)]
        if self.department_ids:
            domain.append(("department_id", "in", self.department_ids.ids))
        rows = []
        for employee in self.env["hr.employee"].search(
            domain, order="department_id, name"
        ):
            attendances = (
                self.env["hr.attendance"]
                .sudo()
                .search(
                    [
                        ("employee_id", "=", employee.id),
                        ("jin_work_date", ">=", first),
                        ("jin_work_date", "<=", last),
                    ]
                )
            )
            by_day = defaultdict(lambda: self.env["hr.attendance"])
            for att in attendances:
                by_day[att.jin_work_date] |= att
            exceptions = {
                (e.date, e.exception_type)
                for e in self.env["jin.attendance.exception"]
                .sudo()
                .search(
                    [
                        ("employee_id", "=", employee.id),
                        ("date", ">=", first),
                        ("date", "<=", last),
                        ("state", "=", "open"),
                    ]
                )
            }
            leaves = (
                self.env["hr.leave"]
                .sudo()
                .search(
                    [
                        ("employee_id", "=", employee.id),
                        ("state", "=", "validate"),
                        ("request_date_from", "<=", last),
                        ("request_date_to", ">=", first),
                    ]
                )
            )
            shifts = employee._jin_shifts(first, last)
            holidays = employee._jin_holidays(first, last)
            cells, summary, late = [], defaultdict(int), 0
            for day in days:
                atts = by_day.get(day)
                if atts:
                    late += sum(atts.mapped("jin_late_minutes"))
                    code = (
                        "HW"
                        if day in holidays
                        else ("L" if any(atts.mapped("jin_is_late")) else "P")
                    )
                elif (day, "missing_in") in exceptions or (
                    day,
                    "missing_out",
                ) in exceptions:
                    code = "M"
                elif any(
                    l.request_date_from <= day <= l.request_date_to for l in leaves
                ):
                    code = "LV"
                elif day in holidays:
                    code = "H"
                elif (day, "absent") in exceptions:
                    code = "A"
                elif day in shifts:
                    code = ""
                else:
                    code = "OFF"
                cells.append(code)
                if code:
                    summary[code] += 1
            rows.append(
                {"employee": employee, "cells": cells, "summary": summary, "late": late}
            )
        return rows

    def action_print(self):
        return self.env.ref(
            "Jinasena_Payroll_Upgrade.action_report_attendance_register"
        ).report_action(self)
