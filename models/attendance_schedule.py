"""Scheduled shifts, day types and attendance rules per employee.

All datetimes handled here are naive UTC (Odoo's storage format) unless a name
says local. A "shift" is a dict:
    {'date': local date, 'start': utc, 'end': utc, 'hours': float, 'source': str}
"""

from collections import defaultdict
from datetime import datetime, time, timedelta

import pytz

from odoo import api, models

WINDOW_BEFORE = timedelta(hours=4)  # punches this long before a shift belong to it
WINDOW_AFTER = timedelta(hours=8)  # ... and this long after its end (overtime)


def to_utc_naive(dt):
    return dt.astimezone(pytz.utc).replace(tzinfo=None)


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    def _jin_tz(self):
        self.ensure_one()
        return pytz.timezone(self.tz or self.company_id.jin_punch_tz or "Asia/Colombo")

    def _jin_local_date(self, utc_dt):
        return pytz.utc.localize(utc_dt).astimezone(self._jin_tz()).date()

    def _jin_shifts(self, date_from, date_to):
        """Scheduled shifts for local dates date_from..date_to (inclusive).
        A Planning shift on a day replaces the working schedule for that day
        (several shifts on one day = split shift)."""
        self.ensure_one()
        tz = self._jin_tz()
        start_local = tz.localize(datetime.combine(date_from, time.min))
        end_local = tz.localize(datetime.combine(date_to + timedelta(days=1), time.min))
        start_utc, end_utc = to_utc_naive(start_local), to_utc_naive(end_local)
        shifts = defaultdict(list)
        slots = (
            self.env["planning.slot"]
            .sudo()
            .search(
                [
                    ("employee_id", "=", self.id),
                    ("start_datetime", "<", end_utc),
                    ("end_datetime", ">", start_utc),
                ]
            )
        )
        for slot in slots:
            day = self._jin_local_date(slot.start_datetime)
            shifts[day].append(
                {
                    "date": day,
                    "start": slot.start_datetime,
                    "end": slot.end_datetime,
                    "hours": (slot.end_datetime - slot.start_datetime).total_seconds()
                    / 3600,
                    "source": "planning",
                }
            )
        calendar = self.resource_calendar_id
        if calendar:
            intervals = calendar._attendance_intervals_batch(
                start_local, end_local, resources=self.resource_id, tz=tz
            ).get(self.resource_id.id, [])
            per_day = defaultdict(list)
            for start, stop, _meta in intervals:
                per_day[start.date()].append((start, stop))
            for day, parts in per_day.items():
                if day in shifts:
                    continue
                hours = sum((b - a).total_seconds() for a, b in parts) / 3600
                shifts[day].append(
                    {
                        "date": day,
                        "start": to_utc_naive(min(a for a, _b in parts)),
                        "end": to_utc_naive(max(b for _a, b in parts)),
                        "hours": hours,
                        "source": "calendar",
                    }
                )
        return {
            day: sorted(items, key=lambda s: s["start"])
            for day, items in shifts.items()
        }

    def _jin_holidays(self, date_from, date_to):
        """{local date: resource.calendar.leaves} for company holidays with a type."""
        self.ensure_one()
        tz = self._jin_tz()
        start_utc = to_utc_naive(tz.localize(datetime.combine(date_from, time.min)))
        end_utc = to_utc_naive(
            tz.localize(datetime.combine(date_to + timedelta(days=1), time.min))
        )
        leaves = (
            self.env["resource.calendar.leaves"]
            .sudo()
            .search(
                [
                    ("resource_id", "=", False),
                    ("jin_holiday_type", "!=", False),
                    ("company_id", "in", [self.company_id.id, False]),
                    ("calendar_id", "in", [self.resource_calendar_id.id, False]),
                    ("date_from", "<", end_utc),
                    ("date_to", ">", start_utc),
                ]
            )
        )
        result = {}
        for leave in leaves:
            day = self._jin_local_date(max(leave.date_from, start_utc))
            last = self._jin_local_date(
                min(leave.date_to, end_utc) - timedelta(seconds=1)
            )
            while day <= last:
                result.setdefault(day, leave)
                day += timedelta(days=1)
        return result

    def _jin_ot_eligible(self):
        self.ensure_one()
        tags = self.company_id.jin_ot_tag_ids
        return not tags or bool(self.category_ids & tags)

    def _jin_match_shift(self, shifts, utc_dt):
        """The shift whose window contains utc_dt, else None."""
        for items in shifts.values():
            for shift in items:
                if (
                    shift["start"] - WINDOW_BEFORE
                    <= utc_dt
                    <= shift["end"] + WINDOW_AFTER
                ):
                    return shift
        return None

    def _jin_leave_covers(self, start, end, short_only=False):
        """True if an approved time off covers [start, end] (utc)."""
        self.ensure_one()
        if end <= start:
            return False
        domain = [
            ("employee_id", "=", self.id),
            ("state", "=", "validate"),
            ("date_from", "<=", start),
            ("date_to", ">=", end),
        ]
        if short_only:
            domain.append(("holiday_status_id.jin_is_short_leave", "=", True))
        return bool(self.env["hr.leave"].sudo().search_count(domain))


class HrAttendanceRules(models.AbstractModel):
    _name = "jin.attendance.rules"
    _description = "Jinasena attendance rules"

    @api.model
    def evaluate(self, employee, check_in, check_out):
        """Rule results for one attendance (utc naive datetimes)."""
        company = employee.company_id
        day = employee._jin_local_date(check_in)
        shifts = employee._jin_shifts(day - timedelta(days=1), day + timedelta(days=1))
        shift = employee._jin_match_shift(shifts, check_in)
        if shift:
            day = shift["date"]
        holiday = employee._jin_holidays(day, day).get(day)
        res = {
            "jin_work_date": day,
            "jin_scheduled_start": shift and shift["start"] or False,
            "jin_scheduled_end": shift and shift["end"] or False,
            "jin_day_type": holiday
            and holiday.jin_holiday_type
            or ("working" if shift else "off"),
            "jin_late_minutes": 0,
            "jin_early_minutes": 0,
            "jin_ot_hours": 0.0,
            "jin_holiday_hours": 0.0,
            "jin_holiday_multiplier": 0.0,
        }
        if not check_out:
            return res
        worked = (check_out - check_in).total_seconds() / 3600
        calendar = employee.resource_calendar_id
        grace = timedelta(minutes=calendar.jin_grace_minutes if calendar else 10)
        min_ot = (calendar.jin_min_ot_minutes if calendar else 30) / 60
        eligible = employee._jin_ot_eligible()
        if holiday:
            full_day = (
                shift["hours"]
                if shift
                else (calendar.hours_per_day if calendar else 8.0)
            )
            paid = max(worked, full_day) if company.jin_holiday_full_day else worked
            res["jin_holiday_hours"] = round(paid, 2)
            res["jin_holiday_multiplier"] = holiday.jin_pay_multiplier
        elif shift:
            start, end = shift["start"], shift["end"]
            if check_in > start + grace and not employee._jin_leave_covers(
                start, check_in, short_only=True
            ):
                res["jin_late_minutes"] = int((check_in - start).total_seconds() // 60)
            if check_out < end - grace and not employee._jin_leave_covers(
                check_out, end, short_only=True
            ):
                res["jin_early_minutes"] = int((end - check_out).total_seconds() // 60)
            after = (check_out - end).total_seconds() / 3600
            if eligible and after >= min_ot:
                res["jin_ot_hours"] = round(after, 2)
        elif eligible:
            # weekly rest / off day: all hours are overtime
            res["jin_ot_hours"] = round(worked, 2)
        return res
