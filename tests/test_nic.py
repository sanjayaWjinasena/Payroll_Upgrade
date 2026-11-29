from odoo.exceptions import ValidationError
from odoo.tests import tagged

from ..models.hr_employee import nic_type
from .common import PayrollUpgradeCase


@tagged("post_install", "-at_install")
class TestNic(PayrollUpgradeCase):
    def test_nic_type_function(self):
        self.assertEqual(nic_type("853400937V"), "old")
        self.assertEqual(nic_type("853400937x"), "old")
        self.assertEqual(nic_type("198534000937"), "new")
        self.assertEqual(nic_type("12345"), "invalid")
        self.assertFalse(nic_type(""))

    def test_employee_nic_type(self):
        self.employee.identification_id = "198534000937"
        self.assertEqual(self.employee.jin_nic_type, "new")
        self.employee.identification_id = "853400937V"
        self.assertEqual(self.employee.jin_nic_type, "old")

    def test_dependant_nic_checked(self):
        Dependant = self.env["jin.employee.dependant"]
        Dependant.create(
            {
                "employee_id": self.employee.id,
                "name": "Kid",
                "relationship": "child",
                "nic": "200512345678",
            }
        )
        with self.assertRaises(ValidationError):
            Dependant.create(
                {
                    "employee_id": self.employee.id,
                    "name": "Bad",
                    "relationship": "child",
                    "nic": "ABC",
                }
            )
        self.assertEqual(len(self.employee.jin_dependant_ids), 1)
