from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    jin_division_plan_id = fields.Many2one(
        related='company_id.jin_division_plan_id', readonly=False)
    jin_retirement_age = fields.Integer(
        related='company_id.jin_retirement_age', readonly=False)
    jin_retirement_lead_days = fields.Integer(
        related='company_id.jin_retirement_lead_days', readonly=False)
    jin_probation_lead_days = fields.Integer(
        related='company_id.jin_probation_lead_days', readonly=False)
    jin_contract_end_lead_days = fields.Integer(
        related='company_id.jin_contract_end_lead_days', readonly=False)
    jin_digest_channel_id = fields.Many2one(
        related='company_id.jin_digest_channel_id', readonly=False)
