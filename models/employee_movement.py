from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

# (movement field suffix, employee field, contract field)
TRACKED = [
    ("job_id", "job_id", "job_id"),
    ("department_id", "department_id", "department_id"),
    ("division_id", "jin_division_id", "jin_division_id"),
    ("work_location_id", "work_location_id", None),
    ("wage", None, "wage"),
    ("grade", None, "occupation_grade"),
]


class EmployeeMovement(models.Model):
    _name = "jin.employee.movement"
    _description = "Employee Movement"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "effective_date desc, id desc"

    name = fields.Char(default=lambda self: _("New"), readonly=True, copy=False)
    employee_id = fields.Many2one(
        "hr.employee",
        required=True,
        index=True,
        tracking=True,
        domain="[('company_id', 'in', allowed_company_ids)]",
    )
    company_id = fields.Many2one(
        related="employee_id.company_id", store=True, readonly=True
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    contract_id = fields.Many2one(
        "hr.contract",
        string="Running Contract",
        compute="_compute_snapshot",
        store=True,
        readonly=True,
    )
    movement_type = fields.Selection(
        [
            ("promotion", "Promotion"),
            ("increment", "Increment"),
            ("transfer", "Transfer"),
        ],
        string="Type",
        required=True,
        default="promotion",
        tracking=True,
    )
    effective_date = fields.Date(
        required=True, default=fields.Date.context_today, tracking=True
    )
    reason = fields.Text()
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("submitted", "Submitted"),
            ("approved", "Approved"),
            ("applied", "Applied"),
            ("cancel", "Cancelled"),
        ],
        default="draft",
        required=True,
        tracking=True,
        copy=False,
    )
    submitted_by = fields.Many2one("res.users", readonly=True, copy=False)
    approved_by = fields.Many2one("res.users", readonly=True, copy=False)
    result_contract_id = fields.Many2one(
        "hr.contract", string="Resulting Contract", readonly=True, copy=False
    )

    old_job_id = fields.Many2one(
        "hr.job", string="Current Job Position", compute="_compute_snapshot", store=True
    )
    new_job_id = fields.Many2one(
        "hr.job",
        string="New Job Position",
        compute="_compute_new_values",
        store=True,
        readonly=False,
        precompute=True,
        tracking=True,
    )
    old_department_id = fields.Many2one(
        "hr.department",
        string="Current Department",
        compute="_compute_snapshot",
        store=True,
    )
    new_department_id = fields.Many2one(
        "hr.department",
        string="New Department",
        compute="_compute_new_values",
        store=True,
        readonly=False,
        precompute=True,
        tracking=True,
    )
    old_division_id = fields.Many2one(
        "account.analytic.account",
        string="Current Division",
        compute="_compute_snapshot",
        store=True,
    )
    new_division_id = fields.Many2one(
        "account.analytic.account",
        string="New Division",
        compute="_compute_new_values",
        store=True,
        readonly=False,
        precompute=True,
        tracking=True,
        domain="[('root_plan_id', '=', division_plan_id), "
        "'|', ('company_id', '=', False), ('company_id', '=', company_id)]",
    )
    division_plan_id = fields.Many2one(related="company_id.jin_division_plan_id")
    old_work_location_id = fields.Many2one(
        "hr.work.location",
        string="Current Work Location",
        compute="_compute_snapshot",
        store=True,
    )
    new_work_location_id = fields.Many2one(
        "hr.work.location",
        string="New Work Location",
        compute="_compute_new_values",
        store=True,
        readonly=False,
        precompute=True,
        tracking=True,
    )
    old_wage = fields.Monetary(
        string="Current Wage", compute="_compute_snapshot", store=True
    )
    new_wage = fields.Monetary(
        string="New Wage",
        compute="_compute_new_values",
        store=True,
        readonly=False,
        precompute=True,
        tracking=True,
    )
    old_grade = fields.Char(
        string="Current Occupation Grade", compute="_compute_snapshot", store=True
    )
    new_grade = fields.Char(
        string="New Occupation Grade",
        compute="_compute_new_values",
        store=True,
        readonly=False,
        precompute=True,
        tracking=True,
    )
    position_changed = fields.Boolean(compute="_compute_position_changed")

    # -- snapshot -------------------------------------------------------

    def _jin_current_values(self):
        """Current values of the employee and their running contract."""
        self.ensure_one()
        employee = self.employee_id.sudo()
        contract = (
            employee.contract_id
            if employee.contract_id.state == "open"
            else self.env["hr.contract"]
        )
        values = {"contract_id": contract}
        for suffix, emp_field, contract_field in TRACKED:
            if contract_field and contract:
                value = contract[contract_field]
            elif emp_field:
                value = employee[emp_field]
            else:
                value = False
            values["old_" + suffix] = value
        return values

    @api.depends("employee_id")
    def _compute_snapshot(self):
        for movement in self:
            if not movement.employee_id:
                movement.contract_id = False
                for suffix, _e, _c in TRACKED:
                    movement["old_" + suffix] = False
                continue
            for field, value in movement._jin_current_values().items():
                movement[field] = value

    @api.depends("employee_id")
    def _compute_new_values(self):
        for movement in self:
            current = movement._jin_current_values() if movement.employee_id else {}
            for suffix, _e, _c in TRACKED:
                movement["new_" + suffix] = current.get("old_" + suffix, False)

    @api.depends("old_job_id", "new_job_id")
    def _compute_position_changed(self):
        for movement in self:
            movement.position_changed = movement.new_job_id != movement.old_job_id

    def _jin_changes(self):
        """{suffix: new value} for the values that differ from the current ones."""
        self.ensure_one()
        changes = {}
        for suffix, _e, _c in TRACKED:
            old, new = self["old_" + suffix], self["new_" + suffix]
            if suffix == "wage":
                if self.currency_id.compare_amounts(old or 0.0, new or 0.0) != 0:
                    changes[suffix] = new
            elif (old or False) != (new or False):
                changes[suffix] = new
        return changes

    # -- ORM ------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "jin.employee.movement"
                ) or _("New")
        return super().create(vals_list)

    def write(self, vals):
        if "employee_id" in vals and any(m.state != "draft" for m in self):
            raise UserError(
                _("The employee of a submitted movement cannot be changed.")
            )
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if any(m.state not in ("draft", "cancel") for m in self):
            raise UserError(_("Only draft or cancelled movements can be deleted."))

    @api.constrains("new_wage")
    def _check_wage(self):
        for movement in self:
            if movement.new_wage < 0:
                raise ValidationError(_("The new wage cannot be negative."))

    # -- buttons --------------------------------------------------------

    def action_submit(self):
        for movement in self:
            if movement.state != "draft":
                raise UserError(_("Only draft movements can be submitted."))
            # refresh the snapshot so it matches the employee right now
            current = movement._jin_current_values()
            if not current["contract_id"]:
                raise UserError(
                    _("%s has no running contract.", movement.employee_id.name)
                )
            movement.write(
                {
                    k: (v.id if isinstance(v, models.BaseModel) else v)
                    for k, v in current.items()
                }
            )
            if not movement._jin_changes():
                raise UserError(
                    _("%s changes nothing: set at least one new value.", movement.name)
                )
            movement.write({"state": "submitted", "submitted_by": self.env.user.id})

    def action_approve(self):
        if not self.env.user.has_group("hr.group_hr_manager"):
            raise UserError(_("Only an Employees Administrator can approve movements."))
        today = fields.Date.context_today(self)
        for movement in self:
            if movement.state != "submitted":
                raise UserError(_("Only submitted movements can be approved."))
            movement.write({"state": "approved", "approved_by": self.env.user.id})
            if movement.effective_date <= today:
                movement._jin_apply()

    def action_cancel(self):
        for movement in self:
            if movement.state == "applied":
                raise UserError(
                    _("%s is already applied and cannot be cancelled.", movement.name)
                )
        self.write({"state": "cancel"})

    def action_reset_draft(self):
        self.filtered(lambda m: m.state == "cancel").write({"state": "draft"})

    # -- apply ----------------------------------------------------------

    def _jin_apply(self):
        for movement in self:
            if movement.state != "approved":
                continue
            contract = movement.contract_id.sudo()
            if not contract or contract.state != "open":
                movement.message_post(
                    body=_(
                        "Not applied: %s has no running contract.",
                        movement.employee_id.name,
                    )
                )
                continue
            changes = movement._jin_changes()
            employee_vals, contract_vals = {}, {}
            for suffix, emp_field, contract_field in TRACKED:
                if suffix not in changes:
                    continue
                value = changes[suffix]
                value = value.id if isinstance(value, models.BaseModel) else value
                if emp_field:
                    employee_vals[emp_field] = value
                if contract_field:
                    contract_vals[contract_field] = value
            eff = movement.effective_date
            if "job_id" in changes and contract.date_start < eff:
                if contract.date_end and contract.date_end < eff:
                    raise UserError(
                        _(
                            "%s: the running contract ends before the effective date.",
                            movement.name,
                        )
                    )
                end = contract.date_end
                contract.write({"date_end": eff - timedelta(days=1)})
                contract.write({"state": "close"})
                result = contract.copy(
                    dict(
                        contract_vals,
                        name=(
                            f"{movement.employee_id.name} - {movement.new_job_id.name}"
                        ),
                        date_start=eff,
                        date_end=end,
                    )
                )
                result.write({"state": "open"})
            else:
                contract.write(contract_vals)
                result = contract
            if employee_vals:
                movement.employee_id.sudo().write(employee_vals)
            movement.write({"state": "applied", "result_contract_id": result.id})
            movement.message_post(
                body=_("Applied on contract %s.", result.display_name)
            )

    @api.model
    def _cron_apply_due(self):
        today = fields.Date.context_today(self)
        self.search(
            [("state", "=", "approved"), ("effective_date", "<=", today)]
        )._jin_apply()

    def action_view_contract(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "hr.contract",
            "res_id": self.result_contract_id.id,
            "view_mode": "form",
        }
