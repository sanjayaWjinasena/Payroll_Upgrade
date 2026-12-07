from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .hr_employee import nic_type


class EmployeeDependant(models.Model):
    _name = "jin.employee.dependant"
    _description = "Employee Dependant"
    _order = "employee_id, birth_date, id"

    employee_id = fields.Many2one(
        "hr.employee", string="Employee", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="employee_id.company_id", store=True)
    name = fields.Char(required=True)
    relationship = fields.Selection(
        [
            ("spouse", "Spouse"),
            ("child", "Child"),
            ("parent", "Parent"),
            ("other", "Other"),
        ],
        required=True,
        default="child",
    )
    birth_date = fields.Date()
    nic = fields.Char(string="NIC")

    @api.constrains("nic")
    def _check_nic(self):
        for dependant in self:
            if dependant.nic and nic_type(dependant.nic) == "invalid":
                raise ValidationError(
                    _(
                        "NIC of %s must be 9 digits followed by V or X, or 12 digits.",
                        dependant.name,
                    )
                )
