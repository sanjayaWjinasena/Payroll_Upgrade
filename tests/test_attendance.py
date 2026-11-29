import base64
from datetime import date, datetime

from odoo.tests import tagged

from .common import PayrollUpgradeCase

MONDAY = date(2026, 11, 16)


def dt(day, hour, minute=0):
    return datetime(day.year, day.month, day.day, hour, minute)


@tagged("post_install", "-at_install")
class TestAttendance(PayrollUpgradeCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.write(
            {
                "jin_punch_tz": "UTC",
                "jin_ot_requires_approval": False,
                "jin_ot_tag_ids": [(5, 0, 0)],
                "jin_holiday_full_day": True,
                "jin_ot_multiplier": 1.5,
            }
        )
        cls.calendar = cls.env["resource.calendar"].create(
            {
                "name": "PU 8-17",
                "tz": "UTC",
                "jin_grace_minutes": 10,
                "jin_min_ot_minutes": 30,
                "attendance_ids": [(5, 0, 0)]
                + [
                    (
                        0,
                        0,
                        {
                            "name": "d%s%s" % (d, p),
                            "dayofweek": str(d),
                            "hour_from": f,
                            "hour_to": t,
                            "day_period": p,
                        },
                    )
                    for d in range(5)
                    for f, t, p in ((8, 12, "morning"), (13, 17, "afternoon"))
                ],
            }
        )
        cls.employee.write(
            {"resource_calendar_id": cls.calendar.id, "tz": "UTC", "barcode": "PU001"}
        )
        cls.Attendance = cls.env["hr.attendance"]

    def _att(self, start, end):
        return self.Attendance.create(
            {"employee_id": self.employee.id, "check_in": start, "check_out": end}
        )

    def test_late_and_ot(self):
        att = self._att(dt(MONDAY, 8, 25), dt(MONDAY, 18, 0))
        self.assertEqual(att.jin_day_type, "working")
        self.assertEqual(att.jin_work_date, MONDAY)
        self.assertEqual(att.jin_late_minutes, 25)  # past grace: all minutes count
        self.assertEqual(att.jin_early_minutes, 0)
        self.assertEqual(att.jin_ot_hours, 1.0)

    def test_within_grace_and_short_ot(self):
        att = self._att(dt(MONDAY, 8, 5), dt(MONDAY, 17, 20))
        self.assertEqual(att.jin_late_minutes, 0)
        self.assertEqual(att.jin_ot_hours, 0.0)  # 20 min < minimum OT

    def test_early_out(self):
        att = self._att(dt(MONDAY, 8, 0), dt(MONDAY, 16, 0))
        self.assertEqual(att.jin_early_minutes, 60)

    def test_off_day_is_ot(self):
        saturday = date(2026, 11, 21)
        att = self._att(dt(saturday, 9, 0), dt(saturday, 13, 0))
        self.assertEqual(att.jin_day_type, "off")
        self.assertEqual(att.jin_ot_hours, 4.0)

    def test_holiday_full_day(self):
        self.env["resource.calendar.leaves"].create(
            {
                "name": "PU Poya",
                "date_from": dt(MONDAY, 0),
                "date_to": dt(MONDAY, 23, 59),
                "jin_holiday_type": "poya",
                "company_id": self.company.id,
            }
        )
        att = self._att(dt(MONDAY, 9, 0), dt(MONDAY, 10, 0))
        self.assertEqual(att.jin_day_type, "poya")
        self.assertEqual(att.jin_holiday_multiplier, 1.5)
        self.assertEqual(att.jin_holiday_hours, 8.0)  # one hour worked, full day paid

    def test_punch_import_pairs_and_flags_missing(self):
        csv_data = (
            "Code,DateTime\n"
            "PU001,2026-11-16 07:58:00\n"
            "PU001,2026-11-16 07:59:00\n"  # duplicate within 2 minutes
            "PU001,2026-11-16 17:05:00\n"
            "PU001,2026-11-17 08:01:00\n"  # single punch -> missing out
            "XX999,2026-11-16 08:00:00\n"
        )  # unknown code
        imp = self.env["jin.attendance.punch.import"].create(
            {
                "import_file": base64.b64encode(csv_data.encode()),
                "import_filename": "p.csv",
            }
        )
        imp.action_load()
        self.assertEqual(len(imp.punch_ids), 4)
        self.assertIn("XX999", imp.log)
        imp.action_process()
        att = imp.punch_ids.attendance_id
        self.assertEqual(len(att), 1)
        self.assertEqual(att.check_in, dt(MONDAY, 7, 58))
        self.assertEqual(att.check_out, dt(MONDAY, 17, 5))
        exception = self.env["jin.attendance.exception"].search(
            [("employee_id", "=", self.employee.id)]
        )
        self.assertEqual(exception.exception_type, "missing_out")
        self.assertEqual(exception.date, date(2026, 11, 17))

    def test_absence_and_amendment(self):
        Exception_ = self.env["jin.attendance.exception"]
        absent = Exception_._jin_detect_absences(MONDAY)
        absent = absent.filtered(lambda e: e.employee_id == self.employee)
        self.assertEqual(absent.exception_type, "absent")
        self.assertFalse(
            Exception_._jin_detect_absences(MONDAY).filtered(
                lambda e: e.employee_id == self.employee
            ),
            "no duplicate",
        )
        amendment = self.env["jin.attendance.amendment"].create(
            {
                "employee_id": self.employee.id,
                "date": MONDAY,
                "exception_id": absent.id,
                "requested_check_in": dt(MONDAY, 8),
                "requested_check_out": dt(MONDAY, 17),
                "reason": "Forgot to punch",
            }
        )
        amendment.action_submit()
        amendment.action_approve()
        self.assertEqual(absent.state, "resolved")
        self.assertTrue(amendment.attendance_id.jin_amended)
        self.assertEqual(amendment.attendance_id.check_in, dt(MONDAY, 8))

    def test_ot_sheet_generation(self):
        self.employee.write({"ot_rate": 300.0, "employee_rate": 200.0})
        self._att(dt(MONDAY, 8, 30), dt(MONDAY, 19, 0))  # 30 late, 2h OT
        self.env["resource.calendar.leaves"].create(
            {
                "name": "PU Holiday",
                "date_from": dt(date(2026, 11, 18), 0),
                "date_to": dt(date(2026, 11, 18), 23, 59),
                "jin_holiday_type": "public",
                "company_id": self.company.id,
            }
        )
        self._att(dt(date(2026, 11, 18), 9), dt(date(2026, 11, 18), 12))  # holiday
        self.env["jin.attendance.exception"].create(
            {
                "employee_id": self.employee.id,
                "date": date(2026, 11, 19),
                "exception_type": "absent",
            }
        )
        sheet = self.env["hr.ot.sheet"].create({"month": "11", "year": 2026})
        sheet.action_jin_generate_from_attendance()
        line = sheet.line_ids.filtered(lambda l: l.employee_id == self.employee)
        self.assertEqual(line.ot_normal_hrs, 2.0)
        self.assertEqual(line.late_ded_hrs, 0.5)
        # 8h full day x 2.0 multiplier / 1.5 OT multiplier
        self.assertAlmostEqual(line.ot_holiday_hrs, round(8 * 2.0 / 1.5, 2))
        nopay = sheet.jin_nopay_import_id.line_ids.filtered(
            lambda l: l.employee_id == self.employee
        )
        self.assertAlmostEqual(nopay.amount, -round(100000 / 30, 2))
        # regenerating replaces, not duplicates
        sheet.action_jin_generate_from_attendance()
        self.assertEqual(
            len(sheet.line_ids.filtered(lambda l: l.employee_id == self.employee)), 1
        )
