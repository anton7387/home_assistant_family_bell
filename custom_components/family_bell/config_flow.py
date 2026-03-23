"""Config and options flow for Family Bell."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    TextSelector,
)

from .const import (
    CONF_CHIME_MEDIA,
    CONF_DEFAULT_MEDIA_PLAYER,
    CONF_QUIET_END,
    CONF_QUIET_START,
    CONF_TIMEZONE,
    CONF_TTS_ENTITY,
    DOMAIN,
)


class FamilyBellConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle first-time setup."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="Family Bell", data={})

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({}),
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: Any,
    ) -> OptionsFlow:
        return FamilyBellOptionsFlow(config_entry)


class FamilyBellOptionsFlow(OptionsFlow):
    """Defaults for delivery, quiet hours, and timezone."""

    def __init__(self, config_entry: Any) -> None:
        self.config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        cur = dict(self.config_entry.options)
        hass = self.hass
        tz_default = cur.get(CONF_TIMEZONE) or hass.config.time_zone or "UTC"

        schema = vol.Schema(
            {
                vol.Optional(CONF_DEFAULT_MEDIA_PLAYER): EntitySelector(
                    EntitySelectorConfig(domain="media_player", multiple=False)
                ),
                vol.Optional(CONF_TTS_ENTITY): EntitySelector(
                    EntitySelectorConfig(domain=["tts"], multiple=False)
                ),
                vol.Optional(
                    CONF_CHIME_MEDIA,
                    default=cur.get(CONF_CHIME_MEDIA, ""),
                ): TextSelector(),
                vol.Optional(CONF_QUIET_START, default=cur.get(CONF_QUIET_START, "21:30")): cv.string,
                vol.Optional(CONF_QUIET_END, default=cur.get(CONF_QUIET_END, "07:00")): cv.string,
                vol.Optional(CONF_TIMEZONE, default=tz_default): cv.string,
            }
        )

        return self.async_show_form(
            step_id="init",
            data_schema=schema,
            description_placeholders={
                "tz_hint": tz_default,
            },
        )
