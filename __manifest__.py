{
    'name': 'Jinasena Payroll Upgrade',
    'version': '17.0.1.0.0',
    'category': 'Human Resources/Employees',
    'summary': 'Closes the DMS vs Odoo 17 HR/Payroll gaps (phase 1: employee master)',
    'description': """
Phase 1, employee master:
- Division (analytic account of the Department plan) on employee and contract
- NIC type (old / new) computed from the identification number
- Dependants table
- Employee Movement register (promotion, increment, transfer) with approval
- Retirement / probation / contract-end activities and a weekly birthday and
  service-anniversary digest
""",
    'author': 'Jinasena',
    'license': 'LGPL-3',
    'depends': ['hr_contract', 'analytic', 'mail', 'BugFix-HR'],
    'data': [
        'security/ir.model.access.csv',
        'security/security.xml',
        'data/sequence.xml',
        'data/cron.xml',
        'views/employee_movement_views.xml',
        'views/hr_employee_views.xml',
        'views/hr_contract_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
}
