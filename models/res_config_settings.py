from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    jin_division_plan_id = fields.Many2one(
        related="company_id.jin_division_plan_id", readonly=False
    )
    jin_retirement_age = fields.Integer(
        related="company_id.jin_retirement_age", readonly=False
    )
    jin_retirement_lead_days = fields.Integer(
        related="company_id.jin_retirement_lead_days", readonly=False
    )
    jin_probation_lead_days = fields.Integer(
        related="company_id.jin_probation_lead_days", readonly=False
    )
    jin_contract_end_lead_days = fields.Integer(
        related="company_id.jin_contract_end_lead_days", readonly=False
    )
    jin_digest_channel_id = fields.Many2one(
        related="company_id.jin_digest_channel_id", readonly=False
    )
    jin_punch_key = fields.Selection(related="company_id.jin_punch_key", readonly=False)
    jin_punch_tz = fields.Char(related="company_id.jin_punch_tz", readonly=False)
    jin_ot_tag_ids = fields.Many2many(
        related="company_id.jin_ot_tag_ids", readonly=False
    )
    jin_ot_requires_approval = fields.Boolean(
        related="company_id.jin_ot_requires_approval", readonly=False
    )
    jin_ot_multiplier = fields.Float(
        related="company_id.jin_ot_multiplier", readonly=False
    )
    jin_holiday_full_day = fields.Boolean(
        related="company_id.jin_holiday_full_day", readonly=False
    )
    jin_nopay_input_code = fields.Char(
        related="company_id.jin_nopay_input_code", readonly=False
    )
    jin_nopay_divisor = fields.Float(
        related="company_id.jin_nopay_divisor", readonly=False
    )
    jin_lieu_leave_type_id = fields.Many2one(
        related="company_id.jin_lieu_leave_type_id", readonly=False
    )
    jin_lieu_tag_ids = fields.Many2many(
        related="company_id.jin_lieu_tag_ids", readonly=False
    )
