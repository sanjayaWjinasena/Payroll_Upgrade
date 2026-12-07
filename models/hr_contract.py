from odoo import fields, models


class HrContract(models.Model):
    _inherit = "hr.contract"

    jin_division_id = fields.Many2one(
        "account.analytic.account",
        string="Division",
        tracking=True,
        domain="[('root_plan_id', '=', jin_division_plan_id), "
        "'|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="Analytic account of the Division (Department) analytic plan.",
    )
    jin_division_plan_id = fields.Many2one(related="company_id.jin_division_plan_id")
