from datetime import date

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .test_attendance import TestAttendance, dt


@tagged("post_install", "-at_install")
class TestLeaveRules(TestAttendance):
    """Reuses the attendance fixture (8-17 UTC schedule) for the leave rules."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        LeaveType = cls.env["hr.leave.type"]
        cls.short = LeaveType.create(
            {
                "name": "PU Short Leave",
                "request_unit": "hour",
                "requires_allocation": "no",
                "leave_validation_type": "no_validation",
                "jin_is_short_leave": True,
                "jin_short_max_per_month": 2,
                "jin_short_max_hours": 1.5,
            }
        )
        cls.exec_tag = cls.env["hr.employee.category"].create({"name": "PU Executive"})
        cls.exec_only = LeaveType.create(
            {
                "name": "PU Exec Leave",
                "requires_allocation": "no",
                "leave_validation_type": "no_validation",
                "jin_employee_category_ids": [(6, 0, cls.exec_tag.ids)],
            }
        )
        cls.lieu = LeaveType.create(
            {
                "name": "PU Lieu",
                "requires_allocation": "yes",
                "allocation_validation_type": "no",
            }
        )
        cls.annual = LeaveType.create(
            {
                "name": "PU Annual",
                "requires_allocation": "yes",
                "allocation_validation_type": "no",
                "jin_is_prorata": True,
            }
        )

    def _leave(self, leave_type, start, end):
        return self.env["hr.leave"].create(
            {
                "holiday_status_id": leave_type.id,
                "employee_id": self.employee.id,
                "request_date_from": start.date(),
                "request_date_to": end.date(),
                "date_from": start,
                "date_to": end,
                "request_unit_hours": leave_type.request_unit == "hour",
                "request_hour_from": str(start.hour),
                "request_hour_to": str(end.hour),
            }
        )

    def test_short_leave_limits(self):
        self._leave(self.short, dt(date(2026, 11, 2), 8), dt(date(2026, 11, 2), 9))
        self._leave(self.short, dt(date(2026, 11, 3), 8), dt(date(2026, 11, 3), 9))
        with self.assertRaises(ValidationError):
            self._leave(self.short, dt(date(2026, 11, 4), 8), dt(date(2026, 11, 4), 9))
        with self.assertRaises(ValidationError):
            self._leave(self.short, dt(date(2026, 12, 1), 8), dt(date(2026, 12, 1), 11))

    def test_short_leave_cancels_late(self):
        leave = self._leave(
            self.short, dt(date(2026, 11, 9), 8), dt(date(2026, 11, 9), 9)
        )
        if leave.state != "validate":
            leave.action_validate()
        att = self._att(dt(date(2026, 11, 9), 9, 0), dt(date(2026, 11, 9), 17))
        self.assertEqual(att.jin_late_minutes, 0)

    def test_allowed_tags(self):
        with self.assertRaises(ValidationError):
            self._leave(
                self.exec_only, dt(date(2026, 11, 10), 8), dt(date(2026, 11, 10), 17)
            )
        self.employee.category_ids = self.exec_tag
        self._leave(
            self.exec_only, dt(date(2026, 11, 10), 8), dt(date(2026, 11, 10), 17)
        )

    def test_prorata(self):
        self.contract.date_start = date(2025, 5, 20)  # joined in Q2 last year
        self.assertEqual(self.employee.first_contract_date, date(2025, 5, 20))
        allocations = self.annual.action_jin_generate_prorata(2026)
        mine = allocations.filtered(lambda a: a.employee_id == self.employee)
        self.assertEqual(mine.number_of_days, 10)
        self.assertFalse(
            self.annual.action_jin_generate_prorata(2026).filtered(
                lambda a: a.employee_id == self.employee
            ),
            "not twice",
        )

    def test_lieu_instead_of_holiday_ot(self):
        self.company.write(
            {
                "jin_lieu_leave_type_id": self.lieu.id,
                "jin_lieu_tag_ids": [(6, 0, self.exec_tag.ids)],
            }
        )
        self.employee.category_ids = self.exec_tag
        day = date(2026, 11, 18)
        self.env["resource.calendar.leaves"].create(
            {
                "name": "PU Holiday",
                "date_from": dt(day, 0),
                "date_to": dt(day, 23, 59),
                "jin_holiday_type": "mercantile",
                "company_id": self.company.id,
            }
        )
        att = self._att(dt(day, 9), dt(day, 12))
        self.assertTrue(att._jin_gets_lieu())
        att._jin_grant_lieu()
        self.assertEqual(att.jin_lieu_allocation_id.number_of_days, 1)
        self.assertEqual(att.jin_lieu_allocation_id.date_to, date(2026, 12, 31))
        sheet = self.env["hr.ot.sheet"].create({"month": "11", "year": 2026})
        sheet.action_jin_generate_from_attendance()
        self.assertFalse(
            sheet.line_ids.filtered(
                lambda l: l.employee_id == self.employee and l.ot_holiday_hrs
            )
        )
