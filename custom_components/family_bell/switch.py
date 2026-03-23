"""Switches: master, modes, groups, and per-bell enable."""

from __future__ import annotations

import re
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo, EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .const import (
    DOMAIN,
    GROUP_SWITCH_PREFIX,
    MODE_NORMAL,
    MODE_QUIET_OVERRIDE,
    MODE_SCHOOL_DAY,
    MODE_VACATION,
)
from .coordinator import FamilyBellCoordinator
from .models import Bell, parse_iso


def _group_slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return s or "group"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: FamilyBellCoordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    engine = hass.data[DOMAIN][entry.entry_id]["engine"]

    entities: list[SwitchEntity] = [
        FamilyBellMasterSwitch(coordinator, entry.entry_id, engine),
        FamilyBellVacationSwitch(coordinator, entry.entry_id, engine),
        FamilyBellQuietSwitch(coordinator, entry.entry_id, engine),
        FamilyBellSchoolDaySwitch(coordinator, entry.entry_id, engine),
    ]

    groups: set[str] = set()
    for bell in coordinator.storage.bells.values():
        for g in bell.groups:
            groups.add(g)

    for g in sorted(groups):
        entities.append(FamilyBellGroupSwitch(coordinator, entry.entry_id, engine, g))

    for bell in coordinator.storage.bells.values():
        entities.append(FamilyBellBellSwitch(coordinator, entry.entry_id, engine, bell.bell_id))

    async_add_entities(entities)


class FamilyBellSwitchBase(CoordinatorEntity[FamilyBellCoordinator], SwitchEntity):
    """Shared device info and helpers."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: FamilyBellCoordinator,
        entry_id: str,
        engine: Any,
        key: str,
        display_name: str,
    ) -> None:
        super().__init__(coordinator)
        self._entry_id = entry_id
        self._engine = engine
        self._key = key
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


class FamilyBellMasterSwitch(FamilyBellSwitchBase):
    """Global enable for scheduled bells."""

    def __init__(self, coordinator: FamilyBellCoordinator, entry_id: str, engine: Any) -> None:
        super().__init__(coordinator, entry_id, engine, "master", "All bells")

    @property
    def is_on(self) -> bool:
        return self.coordinator.storage.global_state.master_enabled

    async def async_turn_on(self) -> None:
        self.coordinator.storage.global_state.master_enabled = True
        await self.coordinator.storage.async_save()
        await self._engine.async_reschedule_all()
        self.async_write_ha_state()

    async def async_turn_off(self) -> None:
        self.coordinator.storage.global_state.master_enabled = False
        await self.coordinator.storage.async_save()
        await self._engine.async_reschedule_all()
        self.async_write_ha_state()


class FamilyBellVacationSwitch(FamilyBellSwitchBase):
    """Vacation mode — skips bells that use vacation rules."""

    def __init__(self, coordinator: FamilyBellCoordinator, entry_id: str, engine: Any) -> None:
        super().__init__(coordinator, entry_id, engine, "vacation_mode", "Vacation mode")

    @property
    def is_on(self) -> bool:
        return self.coordinator.storage.global_state.vacation_mode

    async def async_turn_on(self) -> None:
        gs = self.coordinator.storage.global_state
        gs.vacation_mode = True
        gs.household_mode = MODE_VACATION
        await self.coordinator.storage.async_save()
        await self._engine.async_reschedule_all()
        self.async_write_ha_state()

    async def async_turn_off(self) -> None:
        gs = self.coordinator.storage.global_state
        gs.vacation_mode = False
        if gs.household_mode == MODE_VACATION:
            gs.household_mode = MODE_NORMAL
        await self.coordinator.storage.async_save()
        await self._engine.async_reschedule_all()
        self.async_write_ha_state()


class FamilyBellQuietSwitch(FamilyBellSwitchBase):
    """Manual quiet hours (in addition to scheduled quiet window)."""

    def __init__(self, coordinator: FamilyBellCoordinator, entry_id: str, engine: Any) -> None:
        super().__init__(coordinator, entry_id, engine, "quiet_hours", "Quiet hours")

    @property
    def is_on(self) -> bool:
        return self.coordinator.storage.global_state.quiet_hours_override

    async def async_turn_on(self) -> None:
        gs = self.coordinator.storage.global_state
        gs.quiet_hours_override = True
        gs.household_mode = MODE_QUIET_OVERRIDE
        await self.coordinator.storage.async_save()
        await self.coordinator.async_refresh_entities()
        self.async_write_ha_state()

    async def async_turn_off(self) -> None:
        gs = self.coordinator.storage.global_state
        gs.quiet_hours_override = False
        if gs.household_mode == MODE_QUIET_OVERRIDE:
            gs.household_mode = MODE_NORMAL
        await self.coordinator.storage.async_save()
        await self.coordinator.async_refresh_entities()
        self.async_write_ha_state()


class FamilyBellSchoolDaySwitch(FamilyBellSwitchBase):
    """School-day context for condition rules."""

    def __init__(self, coordinator: FamilyBellCoordinator, entry_id: str, engine: Any) -> None:
        super().__init__(coordinator, entry_id, engine, "school_day_mode", "School day")

    @property
    def is_on(self) -> bool:
        return self.coordinator.storage.global_state.school_day_mode

    async def async_turn_on(self) -> None:
        gs = self.coordinator.storage.global_state
        gs.school_day_mode = True
        gs.household_mode = MODE_SCHOOL_DAY
        await self.coordinator.storage.async_save()
        await self.coordinator.async_refresh_entities()
        self.async_write_ha_state()

    async def async_turn_off(self) -> None:
        gs = self.coordinator.storage.global_state
        gs.school_day_mode = False
        if gs.household_mode == MODE_SCHOOL_DAY:
            gs.household_mode = MODE_NORMAL
        await self.coordinator.storage.async_save()
        await self.coordinator.async_refresh_entities()
        self.async_write_ha_state()


class FamilyBellGroupSwitch(FamilyBellSwitchBase):
    """Enable/disable all bells that belong to a named group (Siri-friendly)."""

    def __init__(
        self,
        coordinator: FamilyBellCoordinator,
        entry_id: str,
        engine: Any,
        group_name: str,
    ) -> None:
        slug = _group_slug(group_name)
        super().__init__(
            coordinator,
            entry_id,
            engine,
            f"{GROUP_SWITCH_PREFIX}{slug}",
            group_name,
        )
        self._group_name = group_name

    def _bells_in_group(self) -> list[Bell]:
        return [b for b in self.coordinator.storage.bells.values() if self._group_name in b.groups]

    @property
    def is_on(self) -> bool:
        bells = self._bells_in_group()
        return bool(bells) and all(b.enabled for b in bells)

    async def async_turn_on(self) -> None:
        for b in self._bells_in_group():
            b.enabled = True
        await self.coordinator.storage.async_save()
        await self._engine.async_reschedule_all()
        self.async_write_ha_state()

    async def async_turn_off(self) -> None:
        for b in self._bells_in_group():
            b.enabled = False
        await self.coordinator.storage.async_save()
        await self._engine.async_reschedule_all()
        self.async_write_ha_state()


class FamilyBellBellSwitch(FamilyBellSwitchBase):
    """Per-bell enable."""

    def __init__(
        self,
        coordinator: FamilyBellCoordinator,
        entry_id: str,
        engine: Any,
        bell_id: str,
    ) -> None:
        self._bell_id = bell_id
        bell = coordinator.storage.bells[bell_id]
        super().__init__(
            coordinator,
            entry_id,
            engine,
            f"bell-{bell_id}",
            bell.title,
        )
        self._attr_entity_category = EntityCategory.CONFIG

    @property
    def available(self) -> bool:
        return self._bell_id in self.coordinator.storage.bells

    @property
    def is_on(self) -> bool:
        b = self.coordinator.storage.bells.get(self._bell_id)
        return bool(b and b.enabled)

    async def async_turn_on(self) -> None:
        b = self.coordinator.storage.bells.get(self._bell_id)
        if b:
            b.enabled = True
            await self.coordinator.storage.async_save()
            await self._engine.async_reschedule_all()
        self.async_write_ha_state()

    async def async_turn_off(self) -> None:
        b = self.coordinator.storage.bells.get(self._bell_id)
        if b:
            b.enabled = False
            await self.coordinator.storage.async_save()
            await self._engine.async_reschedule_all()
        self.async_write_ha_state()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        b = self.coordinator.storage.bells.get(self._bell_id)
        if not b:
            return {}
        return {
            "bell_id": b.bell_id,
            "category": b.category,
            "groups": b.groups,
            "next_scheduled": b.runtime.next_scheduled,
            "target": b.target_entity_id,
            "last_result": b.runtime.last_result,
        }
