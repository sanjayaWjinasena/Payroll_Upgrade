from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from markupsafe import Markup, escape

from odoo import _, api, fields, models


def _same_day_in_year(day, year):
    """day moved to year; 29 Feb becomes 28 Feb in non-leap years."""
    try:
        return day.replace(year=year)
    except ValueError:
        return date(year, 2, 28)


def _next_occurrence(day, start, end):
    """The date in [start, end] that has day's month and day, or None."""
    for year in {start.year, end.year}:
        candidate = _same_day_in_year(day, year)
        if start <= candidate <= end:
            return candidate
    return None


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    def _jin_alert_user(self, contract):
        self.ensure_one()
        return contract.hr_responsible_id or self.parent_id.user_id

    def _jin_schedule_alert(self, record, summary, deadline, user):
        """One To-Do per (record, summary, user); never duplicated."""
        Activity = self.env["mail.activity"]
        model_id = self.env["ir.model"]._get_id(record._name)
        if Activity.search_count(
            [
                ("res_model_id", "=", model_id),
                ("res_id", "=", record.id),
                ("summary", "=", summary),
                ("user_id", "=", user.id),
            ]
        ):
            return False
        record.activity_schedule(
            "mail.mail_activity_data_todo",
            date_deadline=deadline,
            summary=summary,
            user_id=user.id,
        )
        return True

    @api.model
    def _jin_cron_alerts(self):
        today = fields.Date.context_today(self)
        for company in self.env["res.company"].search([]):
            employees = self.search([("company_id", "=", company.id)])
            for employee in employees:
                contract = (
                    employee.contract_id
                    if employee.contract_id.state == "open"
                    else self.env["hr.contract"]
                )
                user = employee._jin_alert_user(contract)
                if not user:
                    continue
                if employee.birthday and company.jin_retirement_age:
                    retire = employee.birthday + relativedelta(
                        years=company.jin_retirement_age
                    )
                    if (
                        today
                        <= retire
                        <= today + timedelta(days=company.jin_retirement_lead_days)
                    ):
                        employee._jin_schedule_alert(
                            employee,
                            _(
                                "Retirement of %(name)s on %(date)s",
                                name=employee.name,
                                date=retire,
                            ),
                            retire,
                            user,
                        )
                if not contract:
                    continue
                trial = contract.trial_date_end
                if trial and today <= trial <= today + timedelta(
                    days=company.jin_probation_lead_days
                ):
                    employee._jin_schedule_alert(
                        contract,
                        _(
                            "Probation of %(name)s ends on %(date)s",
                            name=employee.name,
                            date=trial,
                        ),
                        trial,
                        user,
                    )
                end = contract.date_end
                if end and today <= end <= today + timedelta(
                    days=company.jin_contract_end_lead_days
                ):
                    employee._jin_schedule_alert(
                        contract,
                        _(
                            "Contract of %(name)s ends on %(date)s",
                            name=employee.name,
                            date=end,
                        ),
                        end,
                        user,
                    )

    @api.model
    def _jin_digest_rows(self, company, start, end):
        birthdays, anniversaries = [], []
        for employee in self.search([("company_id", "=", company.id)]):
            if employee.birthday:
                day = _next_occurrence(employee.birthday, start, end)
                if day:
                    birthdays.append((day, employee.name))
            first = employee.first_contract_date
            if first:
                day = _next_occurrence(first, start, end)
                if day and day.year > first.year:
                    anniversaries.append((day, employee.name, day.year - first.year))
        return sorted(birthdays), sorted(anniversaries)

    @api.model
    def _jin_cron_digest(self):
        start = fields.Date.context_today(self)
        end = start + timedelta(days=6)
        for company in self.env["res.company"].search(
            [("jin_digest_channel_id", "!=", False)]
        ):
            birthdays, anniversaries = self._jin_digest_rows(company, start, end)
            if not birthdays and not anniversaries:
                continue
            parts = [
                Markup("<p><b>%s</b></p>")
                % _("This week (%(start)s to %(end)s)", start=start, end=end)
            ]
            if birthdays:
                parts.append(Markup("<p><b>%s</b></p><ul>") % _("Birthdays"))
                parts += [
                    Markup("<li>%s: %s</li>") % (d, escape(n)) for d, n in birthdays
                ]
                parts.append(Markup("</ul>"))
            if anniversaries:
                parts.append(
                    Markup("<p><b>%s</b></p><ul>") % _("Service anniversaries")
                )
                parts += [
                    Markup("<li>%s: %s (%s)</li>") % (d, escape(n), _("%s years", y))
                    for d, n, y in anniversaries
                ]
                parts.append(Markup("</ul>"))
            company.jin_digest_channel_id.message_post(
                body=Markup("").join(parts),
                message_type="comment",
                subtype_xmlid="mail.mt_comment",
            )
