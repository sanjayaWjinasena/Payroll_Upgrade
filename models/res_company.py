from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    jin_division_plan_id = fields.Many2one(
        "account.analytic.plan",
        string="Division Analytic Plan",
        help="Analytic plan whose accounts are used as employee Divisions.",
    )
    jin_retirement_age = fields.Integer(string="Retirement Age", default=60)
    jin_retirement_lead_days = fields.Integer(
        string="Retirement Alert (days before)", default=90
    )
    jin_probation_lead_days = fields.Integer(
        string="Probation End Alert (days before)", default=14
    )
    jin_contract_end_lead_days = fields.Integer(
        string="Contract End Alert (days before)", default=30
    )
    jin_digest_channel_id = fields.Many2one(
        "discuss.channel",
        string="HR Digest Channel",
        help="Weekly birthdays and service anniversaries are posted here.",
    )

    # Phase 2: attendance
    jin_punch_key = fields.Selection(
        [("barcode", "Badge ID"), ("epf", "EPF No")],
        string="Punch Employee Code",
        default="barcode",
        help="Employee field matched against the code in punch files.",
    )
    jin_punch_tz = fields.Char(
        string="Punch File Time Zone",
        default="Asia/Colombo",
        help="Time zone of the date-times in punch files.",
    )
    jin_ot_tag_ids = fields.Many2many(
        "hr.employee.category",
        "jin_company_ot_tag_rel",
        "company_id",
        "tag_id",
        string="OT-eligible Tags",
        help="Only employees with one of these tags earn overtime. Empty = everyone.",
    )
    jin_ot_requires_approval = fields.Boolean(
        string="Only Approved OT",
        default=True,
        help='Only attendances marked "OT Approved" count towards normal overtime.',
    )
    jin_ot_multiplier = fields.Float(
        string="OT Rate Multiplier",
        default=1.5,
        help="How many times the hourly wage the employee OT Rate is. Used to turn "
        "holiday pay multipliers into OT Sheet holiday hours.",
    )
    jin_holiday_full_day = fields.Boolean(
        string="Holiday Work Counts as Full Day",
        default=True,
        help="Any work on a holiday is paid as at least the full scheduled day.",
    )
    jin_nopay_input_code = fields.Char(
        string="No Pay Input Code",
        default="NPS",
        help="Payslip input type code used for absent days.",
    )
    jin_nopay_divisor = fields.Float(
        string="Days per Month for No Pay",
        default=30.0,
        help="Daily rate for No Pay = contract wage / this number.",
    )

    # Phase 3: leave
    jin_lieu_leave_type_id = fields.Many2one(
        "hr.leave.type",
        string="Lieu Leave Type",
        help=(
            "Time off type allocated (1 day) for holiday work by "
            "lieu-category employees."
        ),
    )
    jin_lieu_tag_ids = fields.Many2many(
        "hr.employee.category",
        "jin_company_lieu_tag_rel",
        "company_id",
        "tag_id",
        string="Lieu Leave Tags",
        help=(
            "Employees with these tags get lieu leave for holiday work "
            "instead of holiday OT."
        ),
    )
