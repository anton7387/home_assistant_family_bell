"""Persistent storage for bells and global state."""

from __future__ import annotations

import uuid
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import STORAGE_KEY, STORAGE_VERSION
from .models import Bell, GlobalState


class FamilyBellStorage:
    """JSON store for bell definitions and global options snapshot."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self.bells: dict[str, Bell] = {}
        self.global_state = GlobalState()
        self.options: dict[str, Any] = {}

    async def async_load(self) -> None:
        data = await self._store.async_load()
        if not data:
            return
        self.options = dict(data.get("options") or {})
        self.global_state = GlobalState.from_dict(data.get("global") or {})
        bells_raw = data.get("bells") or {}
        self.bells = {
            bid: Bell.from_dict(bd) for bid, bd in bells_raw.items() if isinstance(bd, dict)
        }

    async def async_save(self) -> None:
        await self._store.async_save(
            {
                "version": STORAGE_VERSION,
                "options": self.options,
                "global": self.global_state.to_dict(),
                "bells": {bid: b.to_dict() for bid, b in self.bells.items()},
            }
        )

    def create_bell(self, data: dict[str, Any]) -> Bell:
        bell_id = data.get("bell_id") or str(uuid.uuid4())
        data = {**data, "bell_id": bell_id}
        bell = Bell.from_dict(data)
        self.bells[bell_id] = bell
        return bell

    def delete_bell(self, bell_id: str) -> bool:
        return self.bells.pop(bell_id, None) is not None
