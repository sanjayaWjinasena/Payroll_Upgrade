import re

from odoo import api, fields, models

OLD_NIC = re.compile(r"^\d{9}[VvXx]$")
NEW_NIC = re.compile(r"^\d{12}$")


def nic_type(value):
    value = (value or "").strip().replace(" ", "")
    if not value:
        return False
    if OLD_NIC.match(value):
        return "old"
    if NEW_NIC.match(value):
        return "new"
    return "invalid"


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    jin_division_id = fields.Many2one(
        "account.analytic.account",
        string="Division",
        tracking=True,
        domain="[('root_plan_id', '=', jin_division_plan_id), "
        "'|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="Analytic account of the Division (Department) analytic plan.",
    )
    jin_division_plan_id = fields.Many2one(related="company_id.jin_division_plan_id")
    jin_nic_type = fields.Selection(
        [
            ("old", "Old (9 digits + V/X)"),
            ("new", "New (12 digits)"),
            ("invalid", "Invalid format"),
        ],
        string="NIC Type",
        compute="_compute_jin_nic_type",
        store=True,
    )
    jin_dependant_ids = fields.One2many(
        "jin.employee.dependant",
        "employee_id",
        string="Dependants",
        groups="hr.group_hr_user",
    )
    jin_movement_ids = fields.One2many(
        "jin.employee.movement",
        "employee_id",
        string="Movements",
        groups="hr.group_hr_user",
    )
    jin_movement_count = fields.Integer(
        compute="_compute_jin_movement_count", groups="hr.group_hr_user"
    )

    @api.depends("identification_id")
    def _compute_jin_nic_type(self):
        for employee in self:
            employee.jin_nic_type = nic_type(employee.identification_id)

    @api.depends("jin_movement_ids")
    def _compute_jin_movement_count(self):
        for employee in self:
            employee.jin_movement_count = len(employee.jin_movement_ids)

    def action_jin_view_movements(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "Jinasena_Payroll_Upgrade.action_employee_movement"
        )
        action["domain"] = [("employee_id", "=", self.id)]
        action["context"] = {"default_employee_id": self.id}
        return action
