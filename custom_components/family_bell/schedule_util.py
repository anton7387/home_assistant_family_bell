"""Compute next fire times with timezone and DST awareness."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from .const import SCHEDULE_CUSTOM, SCHEDULE_ONCE, SCHEDULE_RECURRING, SCHEDULE_WEEKDAYS, SCHEDULE_WEEKENDS
from .models import Bell, BellSchedule


def _parse_time(t: str) -> time:
    parts = t.replace(".", ":").split(":")
    h = int(parts[0]) if parts else 0
    m = int(parts[1]) if len(parts) > 1 else 0
    s = int(parts[2]) if len(parts) > 2 else 0
    return time(hour=h, minute=m, second=s)


def _combine_local(d: date, t: time, tz: ZoneInfo) -> datetime:
    return datetime.combine(d, t, tzinfo=tz)


def _next_weekday_occurrence(
    start_local: datetime, days_set: set[int], bell_time: time, tz: ZoneInfo
) -> datetime | None:
    """Find next local datetime matching weekday in days_set at bell_time."""
    for i in range(0, 14):
        cand_date = (start_local + timedelta(days=i)).date()
        wd = cand_date.weekday()
        if wd not in days_set:
            continue
        cand = _combine_local(cand_date, bell_time, tz)
        if cand > start_local:
            return cand
    return None


def days_for_schedule_type(schedule: BellSchedule) -> set[int]:
    st = schedule.schedule_type
    if st == SCHEDULE_WEEKDAYS:
        return {0, 1, 2, 3, 4}
    if st == SCHEDULE_WEEKENDS:
        return {5, 6}
    if st == SCHEDULE_CUSTOM:
        return set(schedule.days_of_week)
    if st == SCHEDULE_RECURRING:
        return set(range(7))
    if st == SCHEDULE_ONCE:
        return set()
    return set(schedule.days_of_week) if schedule.days_of_week else set(range(7))


def next_fire_utc(
    bell: Bell,
    now_utc: datetime,
    default_tz_name: str,
) -> datetime | None:
    """Return next fire instant in UTC, or None if no future occurrence."""
    sched = bell.schedule
    tz_name = sched.timezone or default_tz_name
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo(default_tz_name)
    now_local = now_utc.astimezone(tz)
    bell_time = _parse_time(sched.time)
    st = sched.schedule_type

    if st == SCHEDULE_ONCE:
        if not sched.once_date:
            return None
        try:
            od = date.fromisoformat(sched.once_date)
        except ValueError:
            return None
        cand_local = _combine_local(od, bell_time, tz)
        if cand_local <= now_local:
            return None
            return cand_local.astimezone(timezone.utc)

    days = days_for_schedule_type(sched)
    if not days:
        return None

    start = now_local
    today_local = now_local.date()
    today_at = _combine_local(today_local, bell_time, tz)
    if today_at <= now_local:
        start = now_local + timedelta(seconds=1)

    exceptions = set(bell.exception_dates or [])
    search_from = start
    for _ in range(370):
        next_local = _next_weekday_occurrence(search_from, days, bell_time, tz)
        if next_local is None:
            return None
        if next_local.date().isoformat() not in exceptions:
            return next_local.astimezone(timezone.utc)
        search_from = next_local + timedelta(seconds=1)
    return None
