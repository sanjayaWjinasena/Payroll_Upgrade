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

## Next phases (same app)
- **Phase 2, attendance:** punch upload and pairing, late/early, absence, exception queue, amendment requests, shifts and day types.
- **Phase 3, leave rules:** short leave, first-year pro-rata, lieu leave.
- **Phase 4, payroll SL and reports:** gratuity, T-10/T-9, history card, registers.

## Branches and deploy
- Work on `upgrade-testing`, then open a PR into `main`.
- Merging into `main` runs `.github/workflows/sync-to-jinstage.yml`, which copies the module into `rohanabalagalla/JinStage` (branch `Upgrade_Testing`, folder `Jinasena_Payroll_Upgrade`).
- The workflow needs the repo secret `JINSTAGE_TOKEN`.
- **Bump the version for every change.** The workflow refuses to overwrite a newer version.

Design: `docs/2026-11-23-payroll-upgrade-phase1-design.md`.
