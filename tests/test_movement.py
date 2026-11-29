from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import PayrollUpgradeCase


@tagged("post_install", "-at_install")
class TestMovement(PayrollUpgradeCase):
    def _movement(self, **vals):
        movement = (
            self.env["jin.employee.movement"]
            .with_user(self.officer)
            .create(dict({"employee_id": self.employee.id}, **vals))
        )
        return movement

    def test_snapshot(self):
        movement = self._movement()
        self.assertTrue(movement.name.startswith("MOV/"))
        self.assertEqual(movement.contract_id, self.contract)
        self.assertEqual(movement.old_job_id, self.job_a)
        self.assertEqual(movement.old_division_id, self.div_stores)
        self.assertEqual(movement.old_wage, 100000)
        self.assertEqual(movement.new_job_id, self.job_a)

    def test_promotion_starts_new_contract(self):
        today = fields.Date.today()
        movement = self._movement(
            movement_type="promotion",
            effective_date=today,
            new_job_id=self.job_b.id,
            new_wage=150000,
            new_division_id=self.div_sales.id,
            new_grade="Executive",
        )
        movement.action_submit()
        self.assertEqual(movement.state, "submitted")
        with self.assertRaises(UserError):
            movement.with_user(self.officer).action_approve()
        movement.with_user(self.manager).action_approve()
        self.assertEqual(movement.state, "applied")
        self.assertEqual(self.contract.state, "close")
        self.assertEqual(self.contract.date_end, today - timedelta(days=1))
        new = movement.result_contract_id
        self.assertNotEqual(new, self.contract)
        self.assertEqual(new.state, "open")
        self.assertEqual(new.date_start, today)
        self.assertEqual(new.job_id, self.job_b)
        self.assertEqual(new.wage, 150000)
        self.assertEqual(new.jin_division_id, self.div_sales)
        self.assertEqual(new.occupation_grade, "Executive")
        self.assertEqual(self.employee.job_id, self.job_b)
        self.assertEqual(self.employee.jin_division_id, self.div_sales)
        self.assertEqual(self.employee.contract_id, new)

    def test_increment_updates_contract(self):
        movement = self._movement(movement_type="increment", new_wage=120000)
        movement.action_submit()
        movement.with_user(self.manager).action_approve()
        self.assertEqual(movement.state, "applied")
        self.assertEqual(movement.result_contract_id, self.contract)
        self.assertEqual(self.contract.state, "open")
        self.assertEqual(self.contract.wage, 120000)

    def test_future_movement_applied_by_cron(self):
        tomorrow = fields.Date.today() + timedelta(days=1)
        movement = self._movement(
            movement_type="transfer",
            effective_date=tomorrow,
            new_division_id=self.div_sales.id,
        )
        movement.action_submit()
        movement.with_user(self.manager).action_approve()
        self.assertEqual(movement.state, "approved")
        self.env["jin.employee.movement"]._cron_apply_due()
        self.assertEqual(movement.state, "approved")
        movement.effective_date = fields.Date.today()
        self.env["jin.employee.movement"]._cron_apply_due()
        self.assertEqual(movement.state, "applied")
        self.assertEqual(self.contract.jin_division_id, self.div_sales)
        self.assertEqual(self.employee.jin_division_id, self.div_sales)

    def test_nothing_changed_cannot_submit(self):
        with self.assertRaises(UserError):
            self._movement().action_submit()

    def test_applied_cannot_be_cancelled_or_deleted(self):
        movement = self._movement(movement_type="increment", new_wage=110000)
        movement.action_submit()
        movement.with_user(self.manager).action_approve()
        with self.assertRaises(UserError):
            movement.action_cancel()
        with self.assertRaises(UserError):
            movement.unlink()
