# Jinasena_Payroll_Upgrade, Phase 1: Employee master (design, 2026-11-23)

## Context
- The DMS vs Odoo 17 gap sheet (`Copy of DMS_vs_Odoo17_GAP_Analysis (3).xlsx`) lists HR/Payroll Gap and Partial items. A read-only check showed most of them are missing in both Clear-DB (jinasena-clear-db-41986871) and UT.
- The user wants the fixes in a **new app/repo `Jinasena_Payroll_Upgrade`**, built in phases:
  1. Employee master (this design).
  2. Attendance engine.
  3. Leave rules.
  4. Payroll SL and reports.
- Rule from the user: **add only what is missing. Reuse what Clear-DB already has; do not redesign.**

## Coverage
- **Phase 1** closes gap-sheet rows 2, 3, 5, 10 and 13.
- **Next phases**, each designed straight after the previous release, in this same app:
  - **Phase 2** (attendance): 18, 22, 28, 30–36, 63.
  - **Phase 3** (leave): 38, 43.
  - **Phase 4** (payroll and reports): 20, 50, 54, 55, 61, 62.
- **Row 21** (licence count) is a business decision, not code.

## Reused, not rebuilt
| Need | Existing field (Clear-DB and UT) |
|---|---|
| Site | standard Work Location (`work_location_id`: Ekala, Head Office…) |
| Executive / Non-Executive | employee tags Executive / Worker; pay structures Executive / Workers |
| Grade | `hr.contract.x_studio_occupation_grade` (BugFix-HR) |
| Name with initials | `hr.contract.x_studio_initial` + `x_studio_surname` (BugFix-HR) |
| EPF / ETF no. | `hr.employee.x_studio_epf_no` / `x_studio_etf_no` (BugFix-HR) |
| NIC | standard `identification_id` |

## What Phase 1 adds
1. **Division** = an analytic account from the **Department** analytic plan (FINANCE, PRODUCTION, STORES…).
   - Field `jin_division_id` on `hr.employee` and `hr.contract`.
   - The plan is a company setting, `jin_division_plan_id`, filled at install by finding the plan named "Department". No hardcoded ids.
   - Domain: the account's root plan = that plan, so Clear-DB's sub-plan "Department / Department" counts too.
   - Work Location stays as the site.
2. **NIC type** (computed, read-only, on the employee) from `identification_id`:
   - 9 digits + V/X = Old;
   - 12 digits = New;
   - anything else = Invalid.
3. **Dependants**: model `jin.employee.dependant`.
   - Fields: employee, name, relationship (Spouse / Child / Parent / Other), birth date, NIC.
   - Shown as an editable tab on the employee form.
4. **Employee Movement**: model `jin.employee.movement` (mail.thread).
   - **Types:** Promotion, Increment, Transfer.
   - **Values:** effective date, then old → new for Job Position, Department, Division, Work Location, Wage and Occupation Grade.
     - The "old" values are copied from the employee and their running contract when the employee is chosen.
     - The "new" values default to the old ones.
   - **Stages:** Draft → Submitted (HR officer, `hr.group_hr_user`) → Approved (Employees Administrator, `hr.group_hr_manager`, only) → Applied; plus Cancelled.
   - **Apply:** on approval if the effective date is today or earlier; otherwise a daily job applies it on the effective date.
     - **Job Position changed:** the running contract gets end date = effective − 1 and is closed. A copy starts on the effective date (state open) with the new values, and the employee is updated.
     - **No position change** (increment or transfer): the new values are written onto the running contract and the employee.
     - A movement can't be approved if the employee has no running contract.
   - **Screens:** smart button "Movements" on the employee; menu Employees › Movements; list, form and search.
5. **Alerts**:
   - **Daily job** creates To-Do activities, ahead of time, for:
     - retirement (birthday + retirement age);
     - probation end (contract `trial_date_end`);
     - contract end (contract `date_end`).

     They go to the contract's HR Responsible, falling back to the manager's user. No duplicate is made if an open activity with the same summary already exists.
   - **Weekly job** posts a digest of birthdays and service anniversaries (from the first contract start) for the coming week to an HR channel.
   - **Settings** (Employees › Settings): retirement age (default 60), lead days for each alert, the digest channel, and the division plan.

## Repo and packaging
- **Local repo:** `D:\Odoo Repositories\Jinasena_Payroll_Upgrade`, on GitHub `sanjayaWjinasena/Jinasena_Payroll_Upgrade`.
- **Branches:** `upgrade-testing` → PR → `main` → `.github/workflows/sync-to-jinstage.yml` (copied from Jinasena_Transfer_Order, `FOLDER: Jinasena_Payroll_Upgrade`) → JinStage `Upgrade_Testing`.
- **Setup on GitHub:** you create the repo; the secret `JINSTAGE_TOKEN` is set as for Transfer Order.
- **Manifest:**
  - version `17.0.1.0.0`, LGPL-3;
  - depends `hr_contract`, `analytic`, `BugFix-HR`;
  - files: security (ACL csv), data (crons, company defaults via post-init hook), views (employee, contract, movement, settings, menus).
- **Code layout:**
  - Models: `models/hr_employee.py`, `hr_contract.py`, `employee_dependant.py`, `employee_movement.py`, `res_company.py` / `res_config_settings.py`, `hr_alerts.py`.
  - Tests: `tests/test_movement.py`, `test_alerts.py`, `test_nic.py`.
  - Docs: README and `docs/2026-11-23-payroll-upgrade-phase1-design.md`.
- **Push only after an explicit OK.** Bump the version on every change.

## Verification
- **Unit tests (TransactionCase):**
  - promotion → old contract closed at effective − 1 and a new contract with the new job, wage, division and grade;
  - increment → same contract with the new wage;
  - future-dated movement applied by the daily job;
  - an HR officer can't approve;
  - NIC type cases;
  - alerts create one activity each and don't duplicate on re-run.
- **On UT after install:**
  - set a division and dependants on a JAM employee;
  - run a promotion and an increment;
  - check the contract history and that the activities appear.
- **Before pushing:** XML parse check and py_compile.
