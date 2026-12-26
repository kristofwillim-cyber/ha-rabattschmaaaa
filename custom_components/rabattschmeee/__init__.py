"""Rabattschmeee: Angebote und Preis-Tracking für die WG-Einkaufsliste."""
from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
import homeassistant.helpers.config_validation as cv

from .const import DOMAIN
from .coordinator import RabattCoordinator

PLATFORMS = [Platform.SENSOR]

type RabattConfigEntry = ConfigEntry[RabattCoordinator]


def _coordinator(hass: HomeAssistant) -> RabattCoordinator:
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        return entry.runtime_data
    raise ServiceValidationError("Rabattschmeee ist nicht eingerichtet")


async def async_setup_entry(hass: HomeAssistant, entry: RabattConfigEntry) -> bool:
    coordinator = RabattCoordinator(hass, entry)
    await coordinator.async_load()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))
    _register_services(hass)
    return True


async def _reload(hass: HomeAssistant, entry: RabattConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: RabattConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


def _register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, "refresh"):
        return

    async def refresh(call: ServiceCall) -> None:
        await _coordinator(hass).async_request_refresh()

    async def mark_seen(call: ServiceCall) -> None:
        await _coordinator(hass).mark_seen(call.data.get("id"))

    async def add_flyer(call: ServiceCall) -> ServiceResponse:
        added = await _coordinator(hass).add_flyer(call.data["offers"])
        return {"added": added}

    async def remove_flyer(call: ServiceCall) -> None:
        await _coordinator(hass).remove_flyer(call.data.get("id"))

    async def search(call: ServiceCall) -> ServiceResponse:
        return {"offers": await _coordinator(hass).free_search(call.data["query"])}

    hass.services.async_register(DOMAIN, "refresh", refresh)
    hass.services.async_register(DOMAIN, "mark_seen", mark_seen, schema=vol.Schema({vol.Optional("id"): cv.string}))
    hass.services.async_register(
        DOMAIN, "add_flyer_offers", add_flyer,
        schema=vol.Schema({vol.Required("offers"): vol.All(cv.ensure_list, [dict])}),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(DOMAIN, "remove_flyer_offer", remove_flyer, schema=vol.Schema({vol.Optional("id"): cv.string}))
    hass.services.async_register(
        DOMAIN, "search", search, schema=vol.Schema({vol.Required("query"): cv.string}),
        supports_response=SupportsResponse.ONLY,
    )
