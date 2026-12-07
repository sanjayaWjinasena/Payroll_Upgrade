from datetime import date

from odoo.tests import tagged

from .test_attendance import MONDAY, TestAttendance, dt


@tagged("post_install", "-at_install")
class TestPayrollReports(TestAttendance):
    def test_gratuity(self):
        self.contract.date_start = date(2019, 6, 1)
        years, amount = self.employee._jin_gratuity_on(date(2026, 6, 1))
        self.assertEqual(years, 7)
        self.assertEqual(amount, 100000 / 2 * 7)
        years, amount = self.employee._jin_gratuity_on(date(2023, 6, 1))
        self.assertEqual((years, amount), (4, 0.0))  # under 5 years: nothing due
        provision = self.env["jin.gratuity.provision"].create(
            {"date": date(2026, 6, 1)}
        )
        provision.action_compute()
        line = provision.line_ids.filtered(lambda l: l.employee_id == self.employee)
        self.assertEqual(line.amount, 350000)

    def test_gratuity_to_payroll_import(self):
        self.contract.date_start = date(2015, 1, 1)
        action = self.employee.action_jin_gratuity_to_import()
        payroll_import = self.env["hr.payroll.import"].browse(action["res_id"])
        line = payroll_import.line_ids.filtered(
            lambda l: l.employee_id == self.employee
        )
        self.assertEqual(line.input_type_id.code, "GRATUITY")
        self.assertEqual(line.amount, self.employee.jin_gratuity_amount)

    def test_tax_rows(self):
        structure_type = self.env["hr.payroll.structure.type"].create(
            {"name": "PU Type"}
        )
        structure = self.env["hr.payroll.structure"].create(
            {"name": "PU Structure", "type_id": structure_type.id}
        )
        self.contract.structure_type_id = structure_type
        slip = self.env["hr.payslip"].create(
            {
                "name": "PU slip",
                "employee_id": self.employee.id,
                "contract_id": self.contract.id,
                "struct_id": structure.id,
                "date_from": date(2026, 5, 1),
                "date_to": date(2026, 5, 31),
            }
        )
        slip.compute_sheet()
        slip.write({"state": "done"})
        self.company.jin_gross_rule_code = "GROSS"
        wizard = self.env["jin.tax.certificate.wizard"].create(
            {"year": 2026, "employee_ids": [(6, 0, self.employee.ids)]}
        )
        rows = wizard._rows()
        self.assertEqual(len(rows), 1)
        gross = sum(slip.line_ids.filtered(lambda l: l.code == "GROSS").mapped("total"))
        self.assertEqual(rows[0]["gross"], gross)
        self.assertEqual(rows[0]["months"], 1)
        wizard.year = 2025  # 2025/26 = Apr 2025 - Mar 2026: excludes May 2026
        self.assertFalse(wizard._rows())

    def test_attendance_register(self):
        self._att(dt(MONDAY, 8, 30), dt(MONDAY, 17))  # late
        self._att(dt(date(2026, 11, 17), 8), dt(date(2026, 11, 17), 17))  # present
        self.env["jin.attendance.exception"].create(
            {
                "employee_id": self.employee.id,
                "date": date(2026, 11, 18),
                "exception_type": "absent",
            }
        )
        wizard = self.env["jin.attendance.register.wizard"].create(
            {"month": "11", "year": 2026}
        )
        row = next(r for r in wizard._register() if r["employee"] == self.employee)
        self.assertEqual(row["cells"][15], "L")  # 16 Nov
        self.assertEqual(row["cells"][16], "P")  # 17 Nov
        self.assertEqual(row["cells"][17], "A")  # 18 Nov
        self.assertEqual(row["cells"][20], "OFF")  # Saturday 21 Nov
        self.assertEqual(row["late"], 30)
