{
    "name": "Jinasena Payroll Upgrade",
    "version": "17.0.4.0.1",
    "category": "Human Resources/Employees",
    "summary": (
        "Closes the DMS vs Odoo 17 HR/Payroll gaps: employee master, "
        "attendance, leave, payroll reports"
    ),
    "description": """
Phase 4, payroll and reports: gratuity (amount, provision, payroll import),
T-10 certificates and T-9 schedule, annual payroll history card, monthly
attendance register, new joiner / leaver / increment lists, headcount pivot.

Phase 3, leave: allowed tags per time off type, short leave limits, first-year
pro-rata annual leave, lieu leave for holiday work.

Phase 2, attendance: punch import and pairing, late / early / OT / holiday rules,
exception queue, correction requests, OT Sheet generation, attendance reports.

Phase 1, employee master:
- Division (analytic account of the Department plan) on employee and contract
- NIC type (old / new) computed from the identification number
- Dependants table
- Employee Movement register (promotion, increment, transfer) with approval
- Retirement / probation / contract-end activities and a weekly birthday and
  service-anniversary digest
""",
    "author": "Jinasena",
    "license": "LGPL-3",
    "depends": [
        "hr_contract",
        "analytic",
        "mail",
        "hr_attendance",
        "hr_holidays",
        "planning",
        "hr_payroll",
        "hr_ot_sheet",
        "payroll_imports",
        "BugFix-HR",
    ],
    "external_dependencies": {"python": ["openpyxl"]},
    "data": [
        "security/ir.model.access.csv",
        "security/security.xml",
        "data/sequence.xml",
        "data/cron.xml",
        "views/employee_movement_views.xml",
        "views/hr_employee_views.xml",
        "views/hr_contract_views.xml",
        "views/attendance_views.xml",
        "views/payroll_report_views.xml",
        "reports/payroll_reports.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
    "application": False,
}
