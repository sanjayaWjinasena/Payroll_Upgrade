from odoo import fields, models


class HrLeaveType(models.Model):
    _inherit = 'hr.leave.type'

    jin_is_short_leave = fields.Boolean(
        string='Short Leave',
        help='Approved short leave covering a late arrival or early departure cancels '
             'those late / early minutes.')
