"""Domain models for bells, schedules, and runtime state."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

from .const import (
    DEFAULT_REPEAT_COUNT,
    DEFAULT_REPEAT_SPACING,
    MODE_NORMAL,
    QUIET_BEHAVIOR_SKIP,
    SCHEDULE_RECURRING,
)


def _slugify(text: str) -> str:
    s = "".join(c if c.isalnum() or c in " -_" else "" for c in text.lower())
    return "_".join(s.split()).strip("_") or "bell"


@dataclass
class BellSchedule:
    """When a bell should fire."""

    schedule_type: str = SCHEDULE_RECURRING
    time: str = "07:00:00"
    days_of_week: list[int] = field(default_factory=lambda: [0, 1, 2, 3, 4, 5, 6])
    once_date: str | None = None
    timezone: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BellSchedule:
        return cls(
            schedule_type=data.get("schedule_type", SCHEDULE_RECURRING),
            time=data.get("time", "07:00:00"),
            days_of_week=list(data.get("days_of_week", list(range(7)))),
            once_date=data.get("once_date"),
            timezone=data.get("timezone"),
        )


@dataclass
class BellRuntime:
    """Volatile / persisted execution state per bell."""

    skip_next_once: bool = False
    snooze_until: str | None = None
    paused_until: str | None = None
    last_fired: str | None = None
    last_result: str | None = None
    last_skip_reason: str | None = None
    last_failure_reason: str | None = None
    next_scheduled: str | None = None
    manual_completed_until: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BellRuntime:
        return cls(
            skip_next_once=bool(data.get("skip_next_once", False)),
            snooze_until=data.get("snooze_until"),
            paused_until=data.get("paused_until"),
            last_fired=data.get("last_fired"),
            last_result=data.get("last_result"),
            last_skip_reason=data.get("last_skip_reason"),
            last_failure_reason=data.get("last_failure_reason"),
            next_scheduled=data.get("next_scheduled"),
            manual_completed_until=data.get("manual_completed_until"),
        )


@dataclass
class Bell:
    """A Family Bell definition plus runtime."""

    bell_id: str
    title: str
    message: str
    target_entity_id: str
    schedule: BellSchedule
    enabled: bool = True
    slug: str = ""
    category: str = "general"
    groups: list[str] = field(default_factory=list)
    message_template_variables: dict[str, Any] = field(default_factory=dict)
    pre_chime_enabled: bool = False
    pre_chime_media: str | None = None
    volume: float | None = None
    repeat_count: int = DEFAULT_REPEAT_COUNT
    repeat_spacing_seconds: int = DEFAULT_REPEAT_SPACING
    quiet_hours_behavior: str = QUIET_BEHAVIOR_SKIP
    conditions: list[dict[str, Any]] = field(default_factory=list)
    exception_dates: list[str] = field(default_factory=list)
    fallback_action: str = "skip"
    priority: str = "normal"
    runtime: BellRuntime = field(default_factory=BellRuntime)

    def __post_init__(self) -> None:
        if not self.slug:
            self.slug = _slugify(self.title)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["schedule"] = self.schedule.to_dict()
        d["runtime"] = self.runtime.to_dict()
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Bell:
        sched = BellSchedule.from_dict(data.get("schedule") or {})
        rt = BellRuntime.from_dict(data.get("runtime") or {})
        return cls(
            bell_id=data["bell_id"],
            title=data.get("title", "Bell"),
            message=data.get("message", ""),
            target_entity_id=data.get("target_entity_id", ""),
            schedule=sched,
            enabled=bool(data.get("enabled", True)),
            slug=data.get("slug") or "",
            category=data.get("category", "general"),
            groups=list(data.get("groups") or []),
            message_template_variables=dict(data.get("message_template_variables") or {}),
            pre_chime_enabled=bool(data.get("pre_chime_enabled", False)),
            pre_chime_media=data.get("pre_chime_media"),
            volume=data.get("volume"),
            repeat_count=int(data.get("repeat_count", DEFAULT_REPEAT_COUNT)),
            repeat_spacing_seconds=int(
                data.get("repeat_spacing_seconds", DEFAULT_REPEAT_SPACING)
            ),
            quiet_hours_behavior=data.get("quiet_hours_behavior", QUIET_BEHAVIOR_SKIP),
            conditions=list(data.get("conditions") or []),
            exception_dates=list(data.get("exception_dates") or []),
            fallback_action=data.get("fallback_action", "skip"),
            priority=data.get("priority", "normal"),
            runtime=rt,
        )


@dataclass
class GlobalState:
    """Integration-wide modes and master controls."""

    master_enabled: bool = True
    pause_all_until: str | None = None
    vacation_mode: bool = False
    quiet_hours_override: bool = False
    school_day_mode: bool = False
    household_mode: str = MODE_NORMAL
    event_log: list[dict[str, Any]] = field(default_factory=list)
    test_bell_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GlobalState:
        return cls(
            master_enabled=bool(data.get("master_enabled", True)),
            pause_all_until=data.get("pause_all_until"),
            vacation_mode=bool(data.get("vacation_mode", False)),
            quiet_hours_override=bool(data.get("quiet_hours_override", False)),
            school_day_mode=bool(data.get("school_day_mode", False)),
            household_mode=data.get("household_mode", MODE_NORMAL),
            event_log=list(data.get("event_log") or [])[-200:],
            test_bell_id=data.get("test_bell_id"),
        )


def merge_bell_update(existing: Bell, updates: dict[str, Any]) -> Bell:
    """Apply partial dict updates to a Bell."""
    data = existing.to_dict()
    for key, value in updates.items():
        if key == "schedule" and isinstance(value, dict):
            data["schedule"] = {**data["schedule"], **value}
        elif key == "runtime" and isinstance(value, dict):
            data["runtime"] = {**data["runtime"], **value}
        elif key in data:
            data[key] = value
    return Bell.from_dict(data)


def parse_iso(dt_str: str | None) -> datetime | None:
    """Parse ISO datetime from storage."""
    if not dt_str:
        return None
    try:
        return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
    except ValueError:
        return None
