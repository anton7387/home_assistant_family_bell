"""Coordinator for Family Bell entity platforms."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import DOMAIN
from .storage import FamilyBellStorage

_LOGGER = logging.getLogger(__name__)


class FamilyBellCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Pushes bell and global state to entities."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        storage: FamilyBellStorage,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=None,
        )
        self.entry = entry
        self.storage = storage

    async def _async_update_data(self) -> dict[str, Any]:
        return {
            "bells": dict(self.storage.bells),
            "global": self.storage.global_state,
            "options": dict(self.storage.options),
        }

    async def async_refresh_entities(self) -> None:
        await self.async_request_refresh()
