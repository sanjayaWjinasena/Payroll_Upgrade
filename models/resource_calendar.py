from odoo import api, fields, models

HOLIDAY_TYPES = [
    ("public", "Public Holiday"),
    ("poya", "Full Moon Poya Day"),
    ("mercantile", "Mercantile Holiday"),
    ("company", "Company Holiday"),
]
DEFAULT_MULTIPLIER = {"public": 2.0, "mercantile": 2.0, "poya": 1.5, "company": 1.0}


class ResourceCalendar(models.Model):
    _inherit = "resource.calendar"

    jin_grace_minutes = fields.Integer(
        string="Late / Early Grace (minutes)",
        default=10,
        help="Arrivals up to this many minutes after the shift start (or leaving this "
        "many minutes before the end) are not counted. Past it, all minutes count.",
    )
    jin_min_ot_minutes = fields.Integer(
        string="Minimum OT (minutes)",
        default=30,
        help="Overtime after the shift end is counted only from this many minutes.",
    )


class ResourceCalendarLeaves(models.Model):
    _inherit = "resource.calendar.leaves"

    jin_holiday_type = fields.Selection(
        HOLIDAY_TYPES,
        string="Holiday Type",
        help="Set on company-wide holidays (Public Holidays menu). Work "
        "on these days is "
        "paid as holiday work.",
    )
    jin_pay_multiplier = fields.Float(
        string="Pay Multiplier",
        compute="_compute_jin_pay_multiplier",
        store=True,
        readonly=False,
        help="Times the normal daily/hourly rate for work on this holiday.",
    )

    @api.depends("jin_holiday_type")
    def _compute_jin_pay_multiplier(self):
        for leave in self:
            leave.jin_pay_multiplier = DEFAULT_MULTIPLIER.get(
                leave.jin_holiday_type, 0.0
            )
