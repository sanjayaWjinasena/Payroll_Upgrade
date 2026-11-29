from datetime import date, timedelta

from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.tests import tagged

from ..models.hr_alerts import _next_occurrence
from .common import PayrollUpgradeCase


@tagged("post_install", "-at_install")
class TestAlerts(PayrollUpgradeCase):
    def _activities(self, record):
        return self.env["mail.activity"].search(
            [("res_model", "=", record._name), ("res_id", "=", record.id)]
        )

    def test_contract_end_and_probation_once(self):
        today = fields.Date.today()
        self.contract.write(
            {
                "date_end": today + timedelta(days=10),
                "trial_date_end": today + timedelta(days=5),
            }
        )
        Employee = self.env["hr.employee"]
        Employee._jin_cron_alerts()
        Employee._jin_cron_alerts()  # second run must not duplicate
        activities = self._activities(self.contract)
        self.assertEqual(len(activities), 2)
        self.assertEqual(activities.user_id, self.manager)

    def test_retirement(self):
        today = fields.Date.today()
        self.employee.birthday = (
            today
            + timedelta(days=30)
            - relativedelta(years=self.company.jin_retirement_age)
        )
        self.env["hr.employee"]._jin_cron_alerts()
        self.assertEqual(len(self._activities(self.employee)), 1)

    def test_next_occurrence(self):
        start, end = date(2027, 12, 28), date(2028, 1, 3)
        self.assertEqual(
            _next_occurrence(date(1990, 1, 2), start, end), date(2028, 1, 2)
        )
        self.assertEqual(
            _next_occurrence(date(1990, 12, 30), start, end), date(2027, 12, 30)
        )
        self.assertIsNone(_next_occurrence(date(1990, 6, 1), start, end))
        self.assertEqual(
            _next_occurrence(date(1992, 2, 29), date(2027, 2, 25), date(2027, 3, 3)),
            date(2027, 2, 28),
        )

    def test_digest_posts_to_channel(self):
        channel = self.env["discuss.channel"].create({"name": "PU HR"})
        self.company.jin_digest_channel_id = channel
        self.employee.birthday = fields.Date.today() - relativedelta(years=30)
        before = len(channel.message_ids)
        self.env["hr.employee"]._jin_cron_digest()
        self.assertEqual(len(channel.message_ids), before + 1)
        self.assertIn("PU Employee", channel.message_ids[0].body)
