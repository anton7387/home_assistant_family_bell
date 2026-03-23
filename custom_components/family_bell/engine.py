"""Scheduler and runtime engine for Family Bell."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Coroutine
from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_track_point_in_time
from homeassistant.util import dt as dt_util

from . import conditions
from .const import QUIET_BEHAVIOR_REDUCE, QUIET_BEHAVIOR_SKIP
from .delivery import async_deliver_bell
from .models import Bell, GlobalState, merge_bell_update, parse_iso
from .schedule_util import next_fire_utc
from .storage import FamilyBellStorage

_LOGGER = logging.getLogger(__name__)


def _append_log(
    global_state: GlobalState,
    entry: dict[str, Any],
    max_items: int = 200,
) -> None:
    entry["ts"] = dt_util.utcnow().isoformat()
    global_state.event_log.append(entry)
    global_state.event_log = global_state.event_log[-max_items:]


class FamilyBellEngine:
    """Schedules bells, evaluates rules, and dispatches delivery."""

    def __init__(
        self,
        hass: HomeAssistant,
        storage: FamilyBellStorage,
        entry_id: str,
        update_cb: Callable[[], Coroutine[Any, Any, None]] | None = None,
    ) -> None:
        self.hass = hass
        self.storage = storage
        self.entry_id = entry_id
        self._update_cb = update_cb
        self._unsub: dict[str, CALLBACK_TYPE] = {}
        self._fire_lock = asyncio.Lock()
        self._debounce: dict[str, datetime] = {}

    @property
    def global_state(self) -> GlobalState:
        return self.storage.global_state

    def _default_tz(self) -> str:
        return str(
            self.storage.options.get("timezone") or self.hass.config.time_zone or "UTC"
        )

    def _tts(self) -> str | None:
        return self.storage.options.get("tts_entity")

    def _chime(self) -> str | None:
        return self.storage.options.get("default_chime_media")

    async def async_start(self) -> None:
        await self.async_reschedule_all()

    async def async_stop(self) -> None:
        for unsub in self._unsub.values():
            unsub()
        self._unsub.clear()

    async def async_reschedule_all(self) -> None:
        await self.async_stop()
        now = dt_util.utcnow()
        for bell_id, bell in self.storage.bells.items():
            if not bell.enabled or not self.global_state.master_enabled:
                bell.runtime.next_scheduled = None
                continue
            nxt = next_fire_utc(bell, now, self._default_tz())
            bell.runtime.next_scheduled = nxt.isoformat() if nxt else None
            if nxt:
                self._schedule_bell(bell_id, nxt)
        await self.storage.async_save()
        await self._notify()

    def _schedule_bell(self, bell_id: str, when_utc: datetime) -> None:
        if bell_id in self._unsub:
            self._unsub.pop(bell_id)()

        @callback
        def _on_time(_now: datetime) -> None:
            self.hass.async_create_task(self._async_fire_safe(bell_id))

        self._unsub[bell_id] = async_track_point_in_time(self.hass, _on_time, when_utc)

    async def _async_fire_safe(self, bell_id: str) -> None:
        async with self._fire_lock:
            await self._async_fire_bell(bell_id)

    async def _async_fire_bell(self, bell_id: str) -> None:
        bell = self.storage.bells.get(bell_id)
        if not bell or not bell.enabled:
            await self._reschedule_one(bell_id)
            return

        gs = self.global_state
        if not gs.master_enabled:
            _append_log(
                gs,
                {"bell_id": bell_id, "title": bell.title, "status": "skipped", "reason": "master_off"},
            )
            await self._reschedule_one(bell_id)
            await self.storage.async_save()
            await self._notify()
            return

        if gs.pause_all_until:
            pu = parse_iso(gs.pause_all_until)
            if pu and dt_util.utcnow() < dt_util.as_utc(pu):
                _append_log(
                    gs,
                    {"bell_id": bell_id, "status": "skipped", "reason": "pause_all"},
                )
                await self._reschedule_one(bell_id)
                await self.storage.async_save()
                await self._notify()
                return

        if bell.runtime.skip_next_once:
            bell.runtime.skip_next_once = False
            _append_log(
                gs,
                {"bell_id": bell_id, "title": bell.title, "status": "skipped", "reason": "skip_next"},
            )
            await self._reschedule_one(bell_id)
            await self.storage.async_save()
            await self._notify()
            return

        if bell.runtime.paused_until:
            pu = parse_iso(bell.runtime.paused_until)
            if pu and dt_util.utcnow() < dt_util.as_utc(pu):
                _append_log(
                    gs,
                    {"bell_id": bell_id, "title": bell.title, "status": "skipped", "reason": "paused"},
                )
                await self._reschedule_one(bell_id)
                await self.storage.async_save()
                await self._notify()
                return

        if bell.runtime.snooze_until:
            su = parse_iso(bell.runtime.snooze_until)
            if su and dt_util.utcnow() < dt_util.as_utc(su):
                _append_log(
                    gs,
                    {"bell_id": bell_id, "title": bell.title, "status": "skipped", "reason": "snoozed"},
                )
                await self._reschedule_one(bell_id)
                await self.storage.async_save()
                await self._notify()
                return

        ok, reason = await conditions.evaluate_all_conditions(
            self.hass, bell, gs, self.storage.options
        )
        if not ok:
            bell.runtime.last_result = "skipped"
            bell.runtime.last_skip_reason = reason
            _append_log(
                gs,
                {
                    "bell_id": bell_id,
                    "title": bell.title,
                    "status": "skipped",
                    "reason": reason,
                },
            )
            await self._reschedule_one(bell_id)
            await self.storage.async_save()
            await self._notify()
            return

        now = dt_util.utcnow()
        if bell_id in self._debounce:
            if (now - self._debounce[bell_id]).total_seconds() < 5:
                await self._reschedule_one(bell_id)
                return
        self._debounce[bell_id] = now

        bell_for_delivery = bell
        if self._in_quiet_hours() and bell.quiet_hours_behavior == QUIET_BEHAVIOR_SKIP:
            bell.runtime.last_result = "skipped"
            bell.runtime.last_skip_reason = "quiet_hours"
            _append_log(
                gs,
                {
                    "bell_id": bell_id,
                    "title": bell.title,
                    "status": "skipped",
                    "reason": "quiet_hours",
                },
            )
            await self._reschedule_one(bell_id)
            await self.storage.async_save()
            await self._notify()
            return

        if self._in_quiet_hours() and bell.quiet_hours_behavior == QUIET_BEHAVIOR_REDUCE:
            from dataclasses import replace

            base_vol = bell.volume if bell.volume is not None else 0.35
            bell_for_delivery = replace(bell, volume=max(0.05, base_vol * 0.45))

        bell.runtime.snooze_until = None
        success, fail_reason = await async_deliver_bell(
            self.hass,
            bell_for_delivery,
            self._tts(),
            self._chime(),
        )
        bell.runtime.last_fired = now.isoformat()
        if success:
            bell.runtime.last_result = "ok"
            bell.runtime.last_failure_reason = None
            _append_log(
                gs,
                {"bell_id": bell_id, "title": bell.title, "status": "success"},
            )
        else:
            bell.runtime.last_result = "failed"
            bell.runtime.last_failure_reason = fail_reason
            _append_log(
                gs,
                {
                    "bell_id": bell_id,
                    "title": bell.title,
                    "status": "failed",
                    "reason": fail_reason,
                },
            )

        await self._reschedule_one(bell_id)
        await self.storage.async_save()
        await self._notify()

    def _in_quiet_hours(self) -> bool:
        from .conditions import quiet_hours_active

        return quiet_hours_active(
            self.hass,
            dt_util.utcnow(),
            self.storage.options,
            self.global_state,
        )

    async def _reschedule_one(self, bell_id: str) -> None:
        bell = self.storage.bells.get(bell_id)
        if not bell:
            return
        if bell_id in self._unsub:
            self._unsub.pop(bell_id)()
        now = dt_util.utcnow()
        if not bell.enabled or not self.global_state.master_enabled:
            bell.runtime.next_scheduled = None
            return
        nxt = next_fire_utc(bell, now, self._default_tz())
        bell.runtime.next_scheduled = nxt.isoformat() if nxt else None
        if nxt:
            self._schedule_bell(bell_id, nxt)

    async def _notify(self) -> None:
        if self._update_cb:
            await self._update_cb()

    async def async_trigger_now(self, bell_id: str | None = None) -> None:
        """Fire a bell immediately (test or manual)."""
        if bell_id:
            ids = [bell_id] if bell_id in self.storage.bells else []
        else:
            ids = list(self.storage.bells.keys())
        for bid in ids:
            await self._async_fire_forced(bid)

    async def _async_fire_forced(self, bell_id: str) -> None:
        bell = self.storage.bells.get(bell_id)
        if not bell:
            return
        gs = self.global_state
        ok, reason = await conditions.evaluate_all_conditions(
            self.hass, bell, gs, self.storage.options
        )
        if not ok:
            _append_log(
                gs,
                {
                    "bell_id": bell_id,
                    "title": bell.title,
                    "status": "skipped",
                    "reason": reason,
                    "manual": True,
                },
            )
            await self.storage.async_save()
            await self._notify()
            return
        success, fail_reason = await async_deliver_bell(
            self.hass, bell, self._tts(), self._chime()
        )
        now = dt_util.utcnow()
        bell.runtime.last_fired = now.isoformat()
        bell.runtime.last_result = "ok" if success else "failed"
        bell.runtime.last_failure_reason = fail_reason
        _append_log(
            gs,
            {
                "bell_id": bell_id,
                "title": bell.title,
                "status": "success" if success else "failed",
                "reason": fail_reason,
                "manual": True,
            },
        )
        await self._reschedule_one(bell_id)
        await self.storage.async_save()
        await self._notify()

    async def async_skip_next(self, bell_id: str | None = None) -> None:
        if bell_id:
            b = self.storage.bells.get(bell_id)
            if b:
                b.runtime.skip_next_once = True
        else:
            for b in self.storage.bells.values():
                b.runtime.skip_next_once = True
        await self.storage.async_save()
        await self._notify()

    async def async_snooze(
        self, bell_id: str, minutes: int = 10
    ) -> None:
        b = self.storage.bells.get(bell_id)
        if not b:
            return
        until = dt_util.utcnow() + timedelta(minutes=minutes)
        b.runtime.snooze_until = until.isoformat()
        _append_log(
            self.global_state,
            {"bell_id": bell_id, "title": b.title, "status": "snoozed", "minutes": minutes},
        )
        await self._reschedule_one(bell_id)
        await self.storage.async_save()
        await self._notify()

    async def async_pause_bell(self, bell_id: str, until_iso: str | None) -> None:
        b = self.storage.bells.get(bell_id)
        if not b:
            return
        b.runtime.paused_until = until_iso
        await self._reschedule_one(bell_id)
        await self.storage.async_save()
        await self._notify()

    async def async_pause_all(self, until_iso: str | None) -> None:
        self.global_state.pause_all_until = until_iso
        await self.async_reschedule_all()

    async def async_resume_all(self) -> None:
        self.global_state.pause_all_until = None
        for b in self.storage.bells.values():
            b.runtime.paused_until = None
            b.runtime.snooze_until = None
        await self.async_reschedule_all()

    async def async_create_bell(self, data: dict[str, Any]) -> Bell:
        bell = self.storage.create_bell(data)
        await self.async_reschedule_all()
        return bell

    async def async_update_bell(self, bell_id: str, updates: dict[str, Any]) -> Bell | None:
        b = self.storage.bells.get(bell_id)
        if not b:
            return None
        nb = merge_bell_update(b, updates)
        self.storage.bells[bell_id] = nb
        await self.async_reschedule_all()
        return nb

    async def async_delete_bell(self, bell_id: str) -> bool:
        if bell_id in self._unsub:
            self._unsub.pop(bell_id)()
        ok = self.storage.delete_bell(bell_id)
        if ok:
            await self.storage.async_save()
            await self._notify()
        return ok

    async def async_test_announcement(
        self, message: str, target: str | None, volume: float | None
    ) -> None:
        from .models import BellSchedule

        tid = target or self.storage.options.get("default_media_player")
        if not tid:
            _LOGGER.warning("test_announcement: no target")
            return
        dummy = Bell(
            bell_id="__test__",
            title="Test",
            message=message,
            target_entity_id=tid,
            schedule=BellSchedule(),
            volume=volume,
            repeat_count=1,
            pre_chime_enabled=False,
        )
        await async_deliver_bell(self.hass, dummy, self._tts(), None)
