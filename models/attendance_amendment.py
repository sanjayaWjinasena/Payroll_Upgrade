from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class AttendanceAmendment(models.Model):
    _name = "jin.attendance.amendment"
    _description = "Attendance Amendment Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"

    name = fields.Char(default=lambda self: _("New"), readonly=True, copy=False)
    employee_id = fields.Many2one(
        "hr.employee",
        required=True,
        index=True,
        tracking=True,
        default=lambda self: self.env.user.employee_id,
    )
    company_id = fields.Many2one(related="employee_id.company_id", store=True)
    date = fields.Date(required=True, default=fields.Date.context_today)
    attendance_id = fields.Many2one(
        "hr.attendance",
        string="Attendance to Correct",
        domain="[('employee_id', '=', employee_id)]",
    )
    exception_id = fields.Many2one("jin.attendance.exception", readonly=True)
    old_check_in = fields.Datetime(readonly=True, copy=False)
    old_check_out = fields.Datetime(readonly=True, copy=False)
    requested_check_in = fields.Datetime(required=True, tracking=True)
    requested_check_out = fields.Datetime(required=True, tracking=True)
    reason = fields.Text(required=True)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("submitted", "Submitted"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        default="draft",
        required=True,
        tracking=True,
    )
    approved_by = fields.Many2one("res.users", readonly=True, copy=False)
    can_approve = fields.Boolean(compute="_compute_can_approve")

    @api.depends_context("uid")
    @api.depends("employee_id")
    def _compute_can_approve(self):
        officer = self.env.user.has_group("hr_attendance.group_hr_attendance_officer")
        for rec in self:
            rec.can_approve = (
                officer or rec.employee_id.attendance_manager_id == self.env.user
            )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "jin.attendance.amendment"
                ) or _("New")
        return super().create(vals_list)

    @api.constrains("requested_check_in", "requested_check_out")
    def _check_times(self):
        for rec in self:
            if rec.requested_check_out <= rec.requested_check_in:
                raise ValidationError(_("The check-out must be after the check-in."))

    @api.onchange("attendance_id")
    def _onchange_attendance(self):
        if self.attendance_id:
            self.requested_check_in = self.attendance_id.check_in
            self.requested_check_out = self.attendance_id.check_out

    def action_submit(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Only draft requests can be submitted."))
            rec.state = "submitted"
            approver = rec.employee_id.attendance_manager_id
            if approver:
                rec.activity_schedule(
                    "mail.mail_activity_data_todo",
                    user_id=approver.id,
                    summary=_("Approve attendance correction %s", rec.name),
                )

    def _check_approver(self):
        for rec in self:
            if not rec.can_approve:
                raise UserError(
                    _(
                        "Only the attendance manager of %s or an Attendance "
                        "Officer can decide on this request.",
                        rec.employee_id.name,
                    )
                )

    def action_approve(self):
        self._check_approver()
        Attendance = self.env["hr.attendance"].sudo()
        for rec in self:
            if rec.state != "submitted":
                raise UserError(_("Only submitted requests can be approved."))
            values = {
                "check_in": rec.requested_check_in,
                "check_out": rec.requested_check_out,
                "jin_amended": True,
            }
            if rec.attendance_id:
                rec.write(
                    {
                        "old_check_in": rec.attendance_id.check_in,
                        "old_check_out": rec.attendance_id.check_out,
                    }
                )
                rec.attendance_id.sudo().write(values)
            else:
                rec.attendance_id = Attendance.create(
                    dict(
                        values,
                        employee_id=rec.employee_id.id,
                        in_mode="manual",
                        out_mode="manual",
                    )
                )
            if rec.exception_id:
                rec.exception_id.sudo().write(
                    {"state": "resolved", "attendance_id": rec.attendance_id.id}
                )
            rec.write({"state": "approved", "approved_by": self.env.user.id})
            rec.activity_unlink(["mail.mail_activity_data_todo"])
            rec.message_post(body=_("Approved; attendance updated."))

    def action_reject(self):
        self._check_approver()
        self.filtered(lambda r: r.state == "submitted").write({"state": "rejected"})
        self.activity_unlink(["mail.mail_activity_data_todo"])

    def action_reset_draft(self):
        self.filtered(lambda r: r.state == "rejected").write({"state": "draft"})
