from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    jin_division_plan_id = fields.Many2one(
        'account.analytic.plan', string='Division Analytic Plan',
        help='Analytic plan whose accounts are used as employee Divisions.')
    jin_retirement_age = fields.Integer(string='Retirement Age', default=60)
    jin_retirement_lead_days = fields.Integer(string='Retirement Alert (days before)', default=90)
    jin_probation_lead_days = fields.Integer(string='Probation End Alert (days before)', default=14)
    jin_contract_end_lead_days = fields.Integer(string='Contract End Alert (days before)', default=30)
    jin_digest_channel_id = fields.Many2one(
        'discuss.channel', string='HR Digest Channel',
        help='Weekly birthdays and service anniversaries are posted here.')
