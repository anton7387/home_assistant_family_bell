"""Household mode select (mirrors switches for HomeKit-friendly scenes)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo, EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MODE_NORMAL, MODE_QUIET_OVERRIDE, MODE_SCHOOL_DAY, MODE_VACATION
from .coordinator import FamilyBellCoordinator

OPTIONS = [MODE_NORMAL, MODE_VACATION, MODE_SCHOOL_DAY, MODE_QUIET_OVERRIDE]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: FamilyBellCoordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    engine = hass.data[DOMAIN][entry.entry_id]["engine"]
    async_add_entities([FamilyBellModeSelect(coordinator, entry.entry_id, engine)])


class FamilyBellModeSelect(CoordinatorEntity[FamilyBellCoordinator], SelectEntity):
    """Single control surface for common household modes."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.CONFIG
    _attr_name = "Household mode"
    _attr_options = OPTIONS

    def __init__(
        self,
        coordinator: FamilyBellCoordinator,
        entry_id: str,
        engine: object,
    ) -> None:
        super().__init__(coordinator)
        self._entry_id = entry_id
        self._engine = engine
        self._attr_unique_id = f"{entry_id}-household_mode"

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self._entry_id)},
            name="Family Bell",
            manufacturer="Family Bell",
            model="Household announcements",
        )

    @property
    def current_option(self) -> str:
        gs = self.coordinator.storage.global_state
        if gs.vacation_mode:
            return MODE_VACATION
        if gs.quiet_hours_override:
            return MODE_QUIET_OVERRIDE
        if gs.school_day_mode:
            return MODE_SCHOOL_DAY
        return MODE_NORMAL

    async def async_select_option(self, option: str) -> None:
        gs = self.coordinator.storage.global_state
        gs.household_mode = option
        if option == MODE_NORMAL:
            gs.vacation_mode = False
            gs.quiet_hours_override = False
            gs.school_day_mode = False
        elif option == MODE_VACATION:
            gs.vacation_mode = True
            gs.quiet_hours_override = False
            gs.school_day_mode = False
        elif option == MODE_SCHOOL_DAY:
            gs.school_day_mode = True
            gs.vacation_mode = False
            gs.quiet_hours_override = False
        elif option == MODE_QUIET_OVERRIDE:
            gs.quiet_hours_override = True
            gs.vacation_mode = False
            gs.school_day_mode = False
        await self.coordinator.storage.async_save()
        await self._engine.async_reschedule_all()
        self.async_write_ha_state()
