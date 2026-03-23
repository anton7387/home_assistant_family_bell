"""Binary sensors for pause / attention state."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo, EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import FamilyBellCoordinator
from .models import parse_iso


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: FamilyBellCoordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    async_add_entities([FamilyBellPausedBinarySensor(coordinator, entry.entry_id)])


class FamilyBellPausedBinarySensor(CoordinatorEntity[FamilyBellCoordinator], BinarySensorEntity):
    """True while global pause-all is active."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_name = "Bells paused"

    def __init__(self, coordinator: FamilyBellCoordinator, entry_id: str) -> None:
        super().__init__(coordinator)
        self._entry_id = entry_id
        self._attr_unique_id = f"{entry_id}-bells_paused"

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self._entry_id)},
            name="Family Bell",
            manufacturer="Family Bell",
            model="Household announcements",
        )

    @property
    def is_on(self) -> bool:
        gs = self.coordinator.storage.global_state
        pu = parse_iso(gs.pause_all_until)
        if pu and dt_util.utcnow() < dt_util.as_utc(pu):
            return True
        return False

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"pause_all_until": self.coordinator.storage.global_state.pause_all_until}
