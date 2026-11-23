# Jinasena Payroll Upgrade

An Odoo 17 module that closes the HR/Payroll gaps found in the DMS vs Odoo 17 gap
analysis. It is built in phases. It only **adds** what is missing; existing fields are
reused, not rebuilt. Those include Work Location, the Executive/Worker tags, Occupation
Grade, Initial/Surname and EPF/ETF no.

## Phase 1: employee master (17.0.1.0.x)
Gap-sheet rows 2, 3, 5, 10 and 13.

- **Division:** an analytic account of the **Department** analytic plan, on the employee and the contract.
  - The plan is set in Employees › Settings and filled at install.
  - Work Location stays as the site.
- **NIC type:** Old (9 digits + V/X), New (12 digits) or Invalid, computed from Identification No.
- **Dependants:** a tab on the employee with name, relationship, birth date and NIC.
- **Employee Movements** (Employees › Employees › Movements, and a smart button on the employee):
  - Types: Promotion, Increment, Transfer.
  - Steps: Draft → Submitted (HR officer) → Approved (Employees Administrator) → Applied.
  - Applied on approval if the effective date has come, otherwise by a daily job.
    - **Job position changed:** the running contract ends the day before, and a new contract starts with the new job, department, division, wage and grade.
    - **Otherwise:** the running contract and the employee are updated.
- **Alerts:**
  - A daily job creates To-Do activities for the contract's HR Responsible (or the manager) before retirement (age 60 by default), probation end and contract end.
  - A weekly job posts upcoming birthdays and service anniversaries to the HR channel chosen in Settings.

## Phase 2: attendance (17.0.2.0.x)
Gap-sheet rows 18, 22, 28 and 30 to 36, plus 63.

- **Punch Imports** (Attendances › Processing):
  - Upload a CSV or XLSX with an employee code (Badge ID, or EPF No set in Settings) and a date-time.
  - Punches are paired into attendances per scheduled shift: the first punch is the check-in and the last is the check-out.
  - The shift comes from the employee's Planning shift if there is one (split shifts included), otherwise from their working schedule. Night shifts are allowed.
  - Punches less than 2 minutes apart count as duplicates.
- **Rules on each attendance:**
  - **Late / early out:** after the schedule's grace period (default 10 min), all minutes count. An approved Short Leave covering the time cancels them.
  - **Normal OT:** time after the shift end, from the minimum OT (default 30 min). On off days, all hours are OT. Only OT-eligible tags earn OT.
  - **Holiday work:** each company holiday has a type and a pay multiplier (Public / Mercantile 2.0, Poya 1.5). Any work counts as a full day when that setting is on.
- **Exceptions:**
  - Missing in/out punch, invalid shift, and **Absent**. Absences are detected each night: scheduled to work, no attendance, no approved time off.
  - Exceptions are resolved with an **Attendance Correction** request (employee or HR, with a reason), approved by the attendance manager or an Attendance Officer. Approval rewrites the attendance and keeps the old times.
- **OT Sheet › Generate from Attendance:**
  - Fills OT normal hrs, OT holiday hrs and late hrs for the month on the existing OT Sheet. Apply to Payslips is unchanged.
  - Holiday hours are converted with *multiplier / OT Rate Multiplier* (default 1.5), so the sheet's OT Rate pays the right amount.
  - Absent days become a No Pay Payroll Import: wage / 30 per day, input code NPS (both configurable).
- **Reports:** Attendance Analysis, Monthly Late Summary, Exceptions, and Division / Job / Day Type group-bys.

## Phase 3: leave rules (17.0.3.0.x)
Gap-sheet rows 38 and 43.

- **Time off type settings:**
  - Allowed employee tags (for example Executive-only leave).
  - Short-leave limits: per month (default 2) and hours per request (default 1.5).
- **First-year pro-rata:** employees who joined last year get an allocation this year by joining quarter (14 / 10 / 7 / 4 days, editable). It runs from a button on the time off type and a monthly job, and is never created twice.
- **Lieu leave:**
  - Holiday work by employees with the lieu tags (default Executive) gives one day of the lieu time off type, valid to 31 December.
  - That holiday work is then left off the OT Sheet.

## Phase 4: payroll and reports (17.0.4.0.x)
Gap-sheet rows 20, 50, 54, 55, 61 and 62.

- **Gratuity:**
  - Half a month of the last wage for each completed year once 5 years are served (setting), shown on the employee's HR Settings tab.
  - **Add Gratuity to Payroll Import** puts it on an input coded GRATUITY.
  - **Gratuity Provision** (Payroll › Reporting › Jinasena Reports) lists it for everyone. It can include accrued but not yet payable gratuity.
- **T-10 / T-9 tax reports:**
  - A T-10 certificate per employee and a T-9 schedule for a year of assessment (April to March), from validated payslips.
  - Uses the gross and PAYE rule codes set in Settings (GROSS / PAYEE).
  - **Check the layout against the current Inland Revenue format before filing.**
- **Annual History Card:** a PDF of every month's payslip lines per employee.
- **Monthly Attendance Register:** a PDF grid (P / L / A / LV / H / HW / M / OFF) per employee and day, with totals.
- **Employees › Reporting › Jinasena:** New Joiners, Resigned / Left, Increments and Promotions, Headcount (pivot by department and division).

## Not code
- **Row 21 (licence count):** a business decision.
- **Holiday pay:** the multipliers and the "full day" rule are settings. Confirm them with HR / legal (Holidays Act, Shop and Office Employees Act, Wages Boards).

## Branches and deploy
- Work on `upgrade-testing`, then open a PR into `main`.
- Merging into `main` runs `.github/workflows/sync-to-jinstage.yml`, which copies the module into `rohanabalagalla/JinStage` (branch `Upgrade_Testing`, folder `Jinasena_Payroll_Upgrade`).
- The workflow needs the repo secret `JINSTAGE_TOKEN`.
- **Bump the version for every change.** The workflow refuses to overwrite a newer version.

Design: `docs/2026-11-23-payroll-upgrade-phase1-design.md`.
