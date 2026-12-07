from datetime import date

from odoo.tests import TransactionCase


class PayrollUpgradeCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.company = cls.env.company
        plan = cls.env["account.analytic.plan"].create({"name": "PU Department"})
        cls.company.jin_division_plan_id = plan
        Account = cls.env["account.analytic.account"]
        cls.div_sales = Account.create({"name": "PU SALES", "plan_id": plan.id})
        cls.div_stores = Account.create({"name": "PU STORES", "plan_id": plan.id})
        cls.job_a = cls.env["hr.job"].create({"name": "PU Store Keeper"})
        cls.job_b = cls.env["hr.job"].create({"name": "PU Senior Store Keeper"})
        cls.dept = cls.env["hr.department"].create({"name": "PU Stores"})
        Users = cls.env["res.users"].with_context(no_reset_password=True)
        cls.officer = Users.create(
            {
                "name": "PU Officer",
                "login": "pu_officer",
                "groups_id": [
                    (
                        6,
                        0,
                        [
                            cls.env.ref("hr.group_hr_user").id,
                            cls.env.ref("hr_contract.group_hr_contract_manager").id,
                        ],
                    )
                ],
            }
        )
        cls.manager = Users.create(
            {
                "name": "PU Manager",
                "login": "pu_manager",
                "groups_id": [
                    (
                        6,
                        0,
                        [
                            cls.env.ref("hr.group_hr_manager").id,
                            cls.env.ref("hr_contract.group_hr_contract_manager").id,
                        ],
                    )
                ],
            }
        )
        cls.employee = cls.env["hr.employee"].create(
            {
                "name": "PU Employee",
                "job_id": cls.job_a.id,
                "department_id": cls.dept.id,
                "jin_division_id": cls.div_stores.id,
                "birthday": date(1980, 3, 15),
            }
        )
        cls.contract = cls.env["hr.contract"].create(
            {
                "name": "PU Contract",
                "employee_id": cls.employee.id,
                "job_id": cls.job_a.id,
                "department_id": cls.dept.id,
                "jin_division_id": cls.div_stores.id,
                "wage": 100000,
                "date_start": date(2020, 1, 1),
                "hr_responsible_id": cls.manager.id,
            }
        )
        cls.contract.state = "open"
