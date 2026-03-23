"""Buttons for skip-next and test announcement."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo, EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import FamilyBellCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: FamilyBellCoordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    engine = hass.data[DOMAIN][entry.entry_id]["engine"]
    async_add_entities(
        [
            FamilyBellSkipNextButton(coordinator, entry.entry_id, engine),
            FamilyBellTestButton(coordinator, entry.entry_id, engine),
        ]
    )


class FamilyBellButtonBase(CoordinatorEntity[FamilyBellCoordinator], ButtonEntity):
    """Shared device."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: FamilyBellCoordinator,
        entry_id: str,
        engine: object,
        key: str,
        display_name: str,
    ) -> None:
        super().__init__(coordinator)
        self._entry_id = entry_id
        self._engine = engine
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


class FamilyBellSkipNextButton(FamilyBellButtonBase):
    """Skip the next scheduled firing for all bells (or use service with bell_id)."""

    def __init__(self, coordinator: FamilyBellCoordinator, entry_id: str, engine: object) -> None:
        super().__init__(coordinator, entry_id, engine, "skip_next", "Skip next bell")

    async def async_press(self) -> None:
        await self._engine.async_skip_next(None)
        await self.coordinator.storage.async_save()
        await self.coordinator.async_refresh_entities()


class FamilyBellTestButton(FamilyBellButtonBase):
    """Speak a short test phrase on the default media player."""

    def __init__(self, coordinator: FamilyBellCoordinator, entry_id: str, engine: object) -> None:
        super().__init__(coordinator, entry_id, engine, "test_announcement", "Test announcement")

    async def async_press(self) -> None:
        await self._engine.async_test_announcement(
            "Family Bell test. Your speakers are working.",
            None,
            None,
        )
        await self.coordinator.async_refresh_entities()
