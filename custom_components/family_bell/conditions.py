"""Structured rule evaluation for bell execution."""

from __future__ import annotations

from datetime import datetime, time
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import condition
from homeassistant.util import dt as dt_util

from .const import (
    MODE_VACATION,
    QUIET_BEHAVIOR_ALLOW_HIGH,
    RULE_HOME_OCCUPIED,
    RULE_MEDIA_IDLE_OR_PRIORITY,
    RULE_NOT_AWAY,
    RULE_NOT_MANUAL_SKIP,
    RULE_NOT_QUIET,
    RULE_NOT_VACATION,
    RULE_SCHOOL_DAY,
    RULE_WEEKDAYS,
)
from .models import Bell, GlobalState, parse_iso


def quiet_hours_active(
    hass: HomeAssistant,
    now: datetime,
    options: dict[str, Any],
    global_state: GlobalState,
) -> bool:
    """True when manual quiet is on or local time is inside configured quiet window."""
    if global_state.quiet_hours_override:
        return True
    return _in_quiet_hours_window(
        hass,
        now,
        options.get("quiet_hours_start"),
        options.get("quiet_hours_end"),
    )


def _in_quiet_hours_window(
    hass: HomeAssistant,
    now: datetime,
    quiet_start: str | None,
    quiet_end: str | None,
) -> bool:
    if not quiet_start or not quiet_end:
        return False
    try:
        sh, sm = int(quiet_start.split(":")[0]), int(quiet_start.split(":")[1])
        eh, em = int(quiet_end.split(":")[0]), int(quiet_end.split(":")[1])
    except (ValueError, IndexError):
        return False
    local = dt_util.as_local(now)
    t = local.time()
    start_t = time(sh, sm)
    end_t = time(eh, em)
    if start_t <= end_t:
        return start_t <= t < end_t
    return t >= start_t or t < end_t


async def evaluate_rule(
    hass: HomeAssistant,
    rule_type: str,
    params: dict[str, Any],
    bell: Bell,
    global_state: GlobalState,
    options: dict[str, Any],
    now: datetime | None = None,
) -> tuple[bool, str | None]:
    """Return (pass, reason_if_fail)."""
    now = now or dt_util.utcnow()

    if rule_type == RULE_NOT_VACATION:
        if global_state.vacation_mode or global_state.household_mode == MODE_VACATION:
            return False, "vacation_mode"
        return True, None

    if rule_type == RULE_NOT_QUIET:
        if quiet_hours_active(hass, now, options, global_state):
            if bell.priority == "high" and bell.quiet_hours_behavior == QUIET_BEHAVIOR_ALLOW_HIGH:
                return True, None
            return False, "quiet_hours"
        return True, None

    if rule_type == RULE_WEEKDAYS:
        local = dt_util.as_local(now)
        if local.weekday() >= 5:
            return False, "weekend"
        return True, None

    if rule_type == RULE_SCHOOL_DAY:
        if not global_state.school_day_mode:
            return False, "not_school_day_mode"
        return True, None

    if rule_type == RULE_HOME_OCCUPIED:
        entity_id = params.get("entity_id")
        if entity_id:
            st = hass.states.get(entity_id)
            if st and st.state == "home":
                return True, None
            if st and st.state not in ("not_home", "away"):
                return True, None
        people = hass.states.async_entity_ids("person")
        if any(hass.states.get(p) and hass.states.get(p).state == "home" for p in people):
            return True, None
        return False, "nobody_home"

    if rule_type == RULE_NOT_AWAY:
        entity_id = params.get("entity_id")
        if not entity_id:
            return True, None
        st = hass.states.get(entity_id)
        if st and st.state == "away":
            return False, "house_away"
        return True, None

    if rule_type == RULE_NOT_MANUAL_SKIP:
        until = parse_iso(bell.runtime.manual_completed_until)
        if until:
            u = dt_util.as_utc(until)
            if dt_util.utcnow() < u:
                return False, "manual_completed"
        return True, None

    if rule_type == RULE_MEDIA_IDLE_OR_PRIORITY:
        target = bell.target_entity_id
        st = hass.states.get(target)
        if bell.priority == "high":
            return True, None
        if not st:
            return True, None
        if st.state in ("playing", "paused") and st.attributes.get("media_content_id"):
            return False, "media_busy"
        return True, None

    if rule_type == "template":
        value_template = params.get("value_template")
        if not value_template:
            return True, None
        try:
            ok = await condition.async_template(
                hass, {"value_template": value_template}
            )
            if not ok:
                return False, "template_false"
            return True, None
        except Exception:
            return False, "template_error"

    if rule_type == "state":
        entity_id = params.get("entity_id")
        want = params.get("state")
        if not entity_id or want is None:
            return True, None
        st = hass.states.get(entity_id)
        if not st or st.state != want:
            return False, f"state_not_{want}"
        return True, None

    return True, None


async def evaluate_all_conditions(
    hass: HomeAssistant,
    bell: Bell,
    global_state: GlobalState,
    options: dict[str, Any],
) -> tuple[bool, str | None]:
    for rule in bell.conditions:
        rtype = rule.get("type")
        if not rtype:
            continue
        params = dict(rule.get("params") or {})
        ok, reason = await evaluate_rule(
            hass, str(rtype), params, bell, global_state, options
        )
        if not ok:
            return False, reason
    return True, None
