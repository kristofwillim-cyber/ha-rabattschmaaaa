"""Einrichtung von Rabattschmeee über die Oberfläche."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_AUTO_SOURCES, CONF_EXPENSES, CONF_INTERVAL, CONF_LIDL, CONF_SHOPPING, CONF_SHOPS, CONF_THRESHOLD, CONF_TOP_N,
    DEFAULT_EXPENSES, DEFAULT_INTERVAL, DEFAULT_SHOPPING, DEFAULT_SHOPS, DEFAULT_THRESHOLD, DEFAULT_TOP_N, DOMAIN,
)


def _schema(d: dict[str, Any]) -> vol.Schema:
    return vol.Schema({
        vol.Required(CONF_SHOPS, default=d.get(CONF_SHOPS, DEFAULT_SHOPS)): selector.SelectSelector(
            selector.SelectSelectorConfig(options=[{"value": "billa", "label": "Billa"}, {"value": "penny", "label": "Penny"}],
                                          multiple=True, mode=selector.SelectSelectorMode.LIST)),
        vol.Required(CONF_SHOPPING, default=d.get(CONF_SHOPPING, DEFAULT_SHOPPING)): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="todo")),
        vol.Required(CONF_EXPENSES, default=d.get(CONF_EXPENSES, DEFAULT_EXPENSES)): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="todo")),
        vol.Required(CONF_THRESHOLD, default=d.get(CONF_THRESHOLD, DEFAULT_THRESHOLD)): selector.NumberSelector(
            selector.NumberSelectorConfig(min=5, max=80, step=5, unit_of_measurement="%", mode=selector.NumberSelectorMode.SLIDER)),
        vol.Required(CONF_INTERVAL, default=d.get(CONF_INTERVAL, DEFAULT_INTERVAL)): selector.NumberSelector(
            selector.NumberSelectorConfig(min=2, max=48, step=1, unit_of_measurement="h", mode=selector.NumberSelectorMode.BOX)),
        vol.Required(CONF_TOP_N, default=d.get(CONF_TOP_N, DEFAULT_TOP_N)): selector.NumberSelector(
            selector.NumberSelectorConfig(min=3, max=30, step=1, mode=selector.NumberSelectorMode.BOX)),
        vol.Required(CONF_AUTO_SOURCES, default=d.get(CONF_AUTO_SOURCES, True)): selector.BooleanSelector(),
        vol.Optional(CONF_LIDL, default=d.get(CONF_LIDL, [])): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="sensor", multiple=True)),
    })


def _clean(user_input: dict[str, Any]) -> dict[str, Any]:
    out = dict(user_input)
    for k in (CONF_THRESHOLD, CONF_INTERVAL, CONF_TOP_N):
        out[k] = int(out[k])
    return out


class RabattConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input.get(CONF_SHOPS):
                errors[CONF_SHOPS] = "no_shops"
            else:
                return self.async_create_entry(title="Rabattschmeee", data=_clean(user_input))
        return self.async_show_form(step_id="user", data_schema=_schema(user_input or {}), errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return RabattOptionsFlow()


class RabattOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=_clean(user_input))
        return self.async_show_form(step_id="init", data_schema=_schema({**self.config_entry.data, **self.config_entry.options}))
