"""Family Bell — scheduled household announcements for Home Assistant."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.entity_registry import async_get as async_get_entity_registry

from .const import (
    ATTR_BELL_ID,
    ATTR_MESSAGE,
    ATTR_MINUTES,
    ATTR_TARGET,
    ATTR_UNTIL,
    ATTR_VOLUME,
    DOMAIN,
)
from .coordinator import FamilyBellCoordinator
from .engine import FamilyBellEngine
from .models import BellSchedule
from .storage import FamilyBellStorage

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.SWITCH,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SELECT,
]


def _sync_options_to_storage(entry: ConfigEntry, storage: FamilyBellStorage) -> None:
    storage.options.update(
        {
            k: v
            for k, v in entry.options.items()
            if v not in (None, "")
        }
    )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    storage = FamilyBellStorage(hass)
    await storage.async_load()
    _sync_options_to_storage(entry, storage)

    coordinator = FamilyBellCoordinator(hass, entry, storage)
    engine = FamilyBellEngine(
        hass,
        storage,
        entry.entry_id,
        update_cb=coordinator.async_refresh_entities,
    )

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {
        "storage": storage,
        "engine": engine,
        "coordinator": coordinator,
        "entry": entry,
    }

    await coordinator.async_config_entry_first_refresh()
    await engine.async_start()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    _register_services(hass)

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    data = hass.data[DOMAIN].get(entry.entry_id)
    if not data:
        return
    storage: FamilyBellStorage = data["storage"]
    engine: FamilyBellEngine = data["engine"]
    _sync_options_to_storage(entry, storage)
    await storage.async_save()
    await engine.async_reschedule_all()
    await data["coordinator"].async_refresh_entities()


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if not unload_ok:
        return False
    data = hass.data[DOMAIN].pop(entry.entry_id, None)
    if data:
        await data["engine"].async_stop()
    if not hass.data[DOMAIN]:
        hass.data.pop(DOMAIN)
        hass.data.pop(f"{DOMAIN}_services_registered", None)
    return True


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await async_unload_entry(hass, entry)
    await async_setup_entry(hass, entry)


CONFIG_ENTRY_ID = "config_entry_id"


def media_player_entity(value: str) -> str:
    """Validate entity is a media_player."""
    value = cv.entity_id(value)
    if not value.startswith("media_player."):
        raise vol.Invalid("Expected a media_player entity")
    return value


SCHEDULE_SCHEMA = vol.Schema(
    {
        vol.Optional("schedule_type", default="recurring"): cv.string,
        vol.Optional("time", default="07:00:00"): cv.string,
        vol.Optional("days_of_week"): [vol.All(vol.Coerce(int), vol.Range(0, 6))],
        vol.Optional("once_date"): cv.string,
        vol.Optional("timezone"): cv.string,
    }
)

CREATE_BELL_SCHEMA = vol.Schema(
    {
        vol.Optional(CONFIG_ENTRY_ID): cv.string,
        vol.Required("title"): cv.string,
        vol.Required("message"): cv.string,
        vol.Required("target_entity_id"): media_player_entity,
        vol.Required("schedule"): vol.Any(SCHEDULE_SCHEMA, dict),
        vol.Optional("enabled", default=True): cv.boolean,
        vol.Optional("slug"): cv.string,
        vol.Optional("category", default="general"): cv.string,
        vol.Optional("groups"): [cv.string],
        vol.Optional("message_template_variables"): dict,
        vol.Optional("pre_chime_enabled", default=False): cv.boolean,
        vol.Optional("pre_chime_media"): cv.string,
        vol.Optional("volume"): vol.All(vol.Coerce(float), vol.Range(0, 1)),
        vol.Optional("repeat_count", default=1): vol.All(vol.Coerce(int), vol.Range(1, 10)),
        vol.Optional("repeat_spacing_seconds", default=60): cv.positive_int,
        vol.Optional("quiet_hours_behavior", default="skip"): cv.string,
        vol.Optional("conditions"): [dict],
        vol.Optional("exception_dates"): [cv.string],
        vol.Optional("fallback_action", default="skip"): cv.string,
        vol.Optional("priority", default="normal"): cv.string,
    }
)

UPDATE_BELL_SCHEMA = vol.Schema(
    {
        vol.Optional(CONFIG_ENTRY_ID): cv.string,
        vol.Required("bell_id"): cv.string,
        vol.Optional("title"): cv.string,
        vol.Optional("message"): cv.string,
        vol.Optional("target_entity_id"): media_player_entity,
        vol.Optional("schedule"): vol.Any(SCHEDULE_SCHEMA, dict),
        vol.Optional("enabled"): cv.boolean,
        vol.Optional("slug"): cv.string,
        vol.Optional("category"): cv.string,
        vol.Optional("groups"): [cv.string],
        vol.Optional("message_template_variables"): dict,
        vol.Optional("pre_chime_enabled"): cv.boolean,
        vol.Optional("pre_chime_media"): cv.string,
        vol.Optional("volume"): vol.All(vol.Coerce(float), vol.Range(0, 1)),
        vol.Optional("repeat_count"): vol.All(vol.Coerce(int), vol.Range(1, 10)),
        vol.Optional("repeat_spacing_seconds"): cv.positive_int,
        vol.Optional("quiet_hours_behavior"): cv.string,
        vol.Optional("conditions"): [dict],
        vol.Optional("exception_dates"): [cv.string],
        vol.Optional("fallback_action"): cv.string,
        vol.Optional("priority"): cv.string,
        vol.Optional("runtime"): dict,
    }
)


def _family_bell_data(hass: HomeAssistant, call: ServiceCall) -> dict[str, Any]:
    """Resolve integration data for a service call (first loaded entry if omitted)."""
    domain_data = hass.data.get(DOMAIN)
    if not domain_data:
        raise HomeAssistantError("Family Bell is not configured")
    entry_id = call.data.get(CONFIG_ENTRY_ID) if call.data else None
    if entry_id:
        if entry_id not in domain_data:
            raise HomeAssistantError("Unknown Family Bell config entry")
        return domain_data[entry_id]
    for ent in hass.config_entries.async_entries(DOMAIN):
        if ent.state is ConfigEntryState.LOADED and ent.entry_id in domain_data:
            return domain_data[ent.entry_id]
    raise HomeAssistantError("No active Family Bell configuration")


def _register_services(hass: HomeAssistant) -> None:
    """Register domain services once (multi-entry safe via config_entry_id)."""

    if hass.data.get(f"{DOMAIN}_services_registered"):
        return
    hass.data[f"{DOMAIN}_services_registered"] = True

    async def _reload_entry(entry_id: str) -> None:
        await hass.config_entries.async_reload(entry_id)

    async def svc_trigger_now(call: ServiceCall) -> None:
        d = _family_bell_data(hass, call)
        bell_id = call.data.get(ATTR_BELL_ID)
        await d["engine"].async_trigger_now(bell_id)

    async def svc_skip_next(call: ServiceCall) -> None:
        d = _family_bell_data(hass, call)
        await d["engine"].async_skip_next(call.data.get(ATTR_BELL_ID))
        await d["storage"].async_save()
        await d["coordinator"].async_refresh_entities()

    async def svc_snooze(call: ServiceCall) -> None:
        d = _family_bell_data(hass, call)
        await d["engine"].async_snooze(
            call.data[ATTR_BELL_ID],
            call.data.get(ATTR_MINUTES, 10),
        )

    async def svc_pause_bell(call: ServiceCall) -> None:
        d = _family_bell_data(hass, call)
        await d["engine"].async_pause_bell(
            call.data[ATTR_BELL_ID],
            call.data.get(ATTR_UNTIL),
        )

    async def svc_pause_all(call: ServiceCall) -> None:
        d = _family_bell_data(hass, call)
        await d["engine"].async_pause_all(call.data.get(ATTR_UNTIL))

    async def svc_resume_all(call: ServiceCall) -> None:
        d = _family_bell_data(hass, call)
        await d["engine"].async_resume_all()

    async def svc_create_bell(call: ServiceCall) -> None:
        d = _family_bell_data(hass, call)
        raw = {k: v for k, v in call.data.items() if k != CONFIG_ENTRY_ID}
        sched_in = raw.pop("schedule", {})
        sched = BellSchedule.from_dict(sched_in if isinstance(sched_in, dict) else {})
        raw["schedule"] = sched.to_dict()
        await d["engine"].async_create_bell(raw)
        await _reload_entry(d["entry"].entry_id)

    async def svc_update_bell(call: ServiceCall) -> None:
        d = _family_bell_data(hass, call)
        bell_id = call.data["bell_id"]
        updates = {
            k: v
            for k, v in call.data.items()
            if k not in (CONFIG_ENTRY_ID, "bell_id")
        }
        if "schedule" in updates and isinstance(updates["schedule"], dict):
            updates["schedule"] = BellSchedule.from_dict(updates["schedule"]).to_dict()
        await d["engine"].async_update_bell(bell_id, updates)
        await _reload_entry(d["entry"].entry_id)

    async def svc_delete_bell(call: ServiceCall) -> None:
        d = _family_bell_data(hass, call)
        reg = async_get_entity_registry(hass)
        entry = d["entry"]
        bell_id = call.data[ATTR_BELL_ID]
        unique_id = f"{entry.entry_id}-bell-{bell_id}"
        for plat in ("switch",):
            eid = reg.async_get_entity_id(plat, DOMAIN, unique_id)
            if eid:
                reg.async_remove(eid)
        await d["engine"].async_delete_bell(bell_id)
        await d["storage"].async_save()
        await _reload_entry(entry.entry_id)

    async def svc_test_announcement(call: ServiceCall) -> None:
        d = _family_bell_data(hass, call)
        raw_target = call.data.get(ATTR_TARGET)
        target = media_player_entity(raw_target) if raw_target else None
        await d["engine"].async_test_announcement(
            call.data.get(ATTR_MESSAGE, "Family Bell test."),
            target,
            call.data.get(ATTR_VOLUME),
        )

    hass.services.async_register(
        DOMAIN,
        "trigger_now",
        svc_trigger_now,
        schema=vol.Schema(
            {
                vol.Optional(CONFIG_ENTRY_ID): cv.string,
                vol.Optional(ATTR_BELL_ID): cv.string,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        "skip_next",
        svc_skip_next,
        schema=vol.Schema(
            {
                vol.Optional(CONFIG_ENTRY_ID): cv.string,
                vol.Optional(ATTR_BELL_ID): cv.string,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        "snooze",
        svc_snooze,
        schema=vol.Schema(
            {
                vol.Optional(CONFIG_ENTRY_ID): cv.string,
                vol.Required(ATTR_BELL_ID): cv.string,
                vol.Optional(ATTR_MINUTES, default=10): cv.positive_int,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        "pause_bell",
        svc_pause_bell,
        schema=vol.Schema(
            {
                vol.Optional(CONFIG_ENTRY_ID): cv.string,
                vol.Required(ATTR_BELL_ID): cv.string,
                vol.Optional(ATTR_UNTIL): cv.string,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        "pause_all",
        svc_pause_all,
        schema=vol.Schema(
            {
                vol.Optional(CONFIG_ENTRY_ID): cv.string,
                vol.Optional(ATTR_UNTIL): cv.string,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        "resume_all",
        svc_resume_all,
        schema=vol.Schema({vol.Optional(CONFIG_ENTRY_ID): cv.string}),
    )
    hass.services.async_register(
        DOMAIN,
        "create_bell",
        svc_create_bell,
        schema=CREATE_BELL_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        "update_bell",
        svc_update_bell,
        schema=UPDATE_BELL_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        "delete_bell",
        svc_delete_bell,
        schema=vol.Schema(
            {
                vol.Optional(CONFIG_ENTRY_ID): cv.string,
                vol.Required(ATTR_BELL_ID): cv.string,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        "test_announcement",
        svc_test_announcement,
        schema=vol.Schema(
            {
                vol.Optional(CONFIG_ENTRY_ID): cv.string,
                vol.Optional(ATTR_MESSAGE): cv.string,
                vol.Optional(ATTR_TARGET): cv.string,
                vol.Optional(ATTR_VOLUME): vol.All(vol.Coerce(float), vol.Range(0, 1)),
            }
        ),
    )
