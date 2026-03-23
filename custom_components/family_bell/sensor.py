"""Sensors: next ring and last activity."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo, EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import FamilyBellCoordinator
from .models import Bell, parse_iso


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: FamilyBellCoordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    async_add_entities(
        [
            FamilyBellNextRingSensor(coordinator, entry.entry_id),
            FamilyBellLastEventSensor(coordinator, entry.entry_id),
        ]
    )


class FamilyBellSensorBase(CoordinatorEntity[FamilyBellCoordinator], SensorEntity):
    """Shared metadata."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: FamilyBellCoordinator,
        entry_id: str,
        key: str,
        display_name: str,
    ) -> None:
        super().__init__(coordinator)
        self._entry_id = entry_id
        self._attr_unique_id = f"{entry_id}-{key}"
        self._attr_name = display_name

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self._entry_id)},
            name="Family Bell",
            manufacturer="Family Bell",
            model="Household announcements",
        )


class FamilyBellNextRingSensor(FamilyBellSensorBase):
    """Next scheduled bell (local time)."""

    def __init__(self, coordinator: FamilyBellCoordinator, entry_id: str) -> None:
        super().__init__(coordinator, entry_id, "next_ring", "Next ring")

    @property
    def native_value(self) -> str | None:
        bells = list(self.coordinator.storage.bells.values())
        if not bells:
            return None
        best: tuple[datetime, Bell] | None = None
        now = dt_util.utcnow()
        for b in bells:
            if not b.enabled or not self.coordinator.storage.global_state.master_enabled:
                continue
            nxt = parse_iso(b.runtime.next_scheduled)
            if nxt is None:
                continue
            nu = dt_util.as_utc(nxt)
            if nu < now:
                continue
            if best is None or nu < best[0]:
                best = (nu, b)
        if best is None:
            return None
        local = dt_util.as_local(best[0])
        return local.strftime("%Y-%m-%d %H:%M")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        bells = list(self.coordinator.storage.bells.values())
        timeline: list[dict[str, Any]] = []
        for b in sorted(
            bells,
            key=lambda x: x.runtime.next_scheduled or "",
        ):
            if b.runtime.next_scheduled:
                timeline.append(
                    {
                        "title": b.title,
                        "bell_id": b.bell_id,
                        "next": b.runtime.next_scheduled,
                        "enabled": b.enabled,
                    }
                )
        return {"bells": timeline}


class FamilyBellLastEventSensor(FamilyBellSensorBase):
    """Most recent log line."""

    def __init__(self, coordinator: FamilyBellCoordinator, entry_id: str) -> None:
        super().__init__(coordinator, entry_id, "last_event", "Last event")

    @property
    def native_value(self) -> str | None:
        log = self.coordinator.storage.global_state.event_log
        if not log:
            return None
        last = log[-1]
        status = last.get("status", "?")
        title = last.get("title", last.get("bell_id", ""))
        reason = last.get("reason")
        base = f"{status}: {title}".strip()
        if reason:
            return f"{base} ({reason})"
        return base

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"log": self.coordinator.storage.global_state.event_log[-20:]}
