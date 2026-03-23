"""Announcement delivery abstraction (media player + TTS)."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.template import Template, TemplateError

from .models import Bell

_LOGGER = logging.getLogger(__name__)


@dataclass
class MediaSnapshot:
    """Minimal state to restore after announcement."""

    volume_level: float | None
    is_volume_muted: bool | None


async def async_snapshot_media_player(hass: HomeAssistant, entity_id: str) -> MediaSnapshot | None:
    state = hass.states.get(entity_id)
    if not state:
        return None
    vol = state.attributes.get("volume_level")
    muted = state.attributes.get("is_volume_muted")
    return MediaSnapshot(
        volume_level=float(vol) if vol is not None else None,
        is_volume_muted=bool(muted) if muted is not None else None,
    )


async def async_restore_media_player(
    hass: HomeAssistant, entity_id: str, snap: MediaSnapshot | None
) -> None:
    if snap is None:
        return
    data: dict[str, Any] = {"entity_id": entity_id}
    if snap.volume_level is not None:
        data["volume_level"] = snap.volume_level
    try:
        await hass.services.async_call("media_player", "volume_set", data, blocking=False)
    except HomeAssistantError as err:
        _LOGGER.debug("Volume restore failed for %s: %s", entity_id, err)
    if snap.is_volume_muted is not None:
        try:
            await hass.services.async_call(
                "media_player",
                "volume_mute",
                {"entity_id": entity_id, "is_volume_muted": snap.is_volume_muted},
                blocking=False,
            )
        except HomeAssistantError as err:
            _LOGGER.debug("Mute restore failed for %s: %s", entity_id, err)


def render_message(hass: HomeAssistant, bell: Bell) -> tuple[str | None, str | None]:
    """Return (message, error)."""
    try:
        tpl = Template(bell.message, hass)
        out = tpl.async_render(
            variables=dict(bell.message_template_variables or {}),
            limited=True,
            parse_result=False,
        )
        if out is None:
            return "", None
        return str(out), None
    except TemplateError as err:
        return None, str(err)


async def async_deliver_bell(
    hass: HomeAssistant,
    bell: Bell,
    tts_entity_id: str | None,
    default_chime: str | None,
) -> tuple[bool, str | None]:
    """Run delivery pipeline. Returns (success, failure_reason)."""
    target = bell.target_entity_id
    if not target or not hass.states.get(target):
        return False, "target_unavailable"

    msg, terr = render_message(hass, bell)
    if terr:
        return False, f"template:{terr}"
    if not msg:
        return False, "empty_message"

    snap = await async_snapshot_media_player(hass, target)
    chime = bell.pre_chime_media or default_chime

    try:
        if bell.volume is not None:
            await hass.services.async_call(
                "media_player",
                "volume_set",
                {"entity_id": target, "volume_level": float(bell.volume)},
                blocking=False,
            )

        if bell.pre_chime_enabled and chime:
            await hass.services.async_call(
                "media_player",
                "play_media",
                {
                    "entity_id": target,
                    "media_content_id": chime,
                    "media_content_type": "music",
                },
                blocking=False,
            )
            await asyncio.sleep(2.0)

    except HomeAssistantError as err:
        await async_restore_media_player(hass, target, snap)
        return False, str(err)

    if not tts_entity_id:
        _LOGGER.warning("No TTS entity configured; skipping spoken message for %s", bell.title)
        await async_restore_media_player(hass, target, snap)
        return False, "no_tts_entity"

    try:
        for repeat in range(max(1, bell.repeat_count)):
            await hass.services.async_call(
                "tts",
                "speak",
                {
                    "entity_id": tts_entity_id,
                    "media_player_entity_id": target,
                    "message": msg,
                    "cache": True,
                },
                blocking=False,
            )
            if repeat < bell.repeat_count - 1:
                await asyncio.sleep(max(1, bell.repeat_spacing_seconds))
    except HomeAssistantError as err:
        await async_restore_media_player(hass, target, snap)
        return False, str(err)

    await async_restore_media_player(hass, target, snap)
    return True, None


def target_entity_valid(hass: HomeAssistant, entity_id: str) -> bool:
    """Return True if entity_id is a media_player known to HA."""
    if not entity_id or "." not in entity_id:
        return False
    domain = entity_id.split(".", 1)[0]
    if domain != "media_player":
        return False
    reg = er.async_get(hass)
    if reg.async_get(entity_id) is None and hass.states.get(entity_id) is None:
        return False
    return True
