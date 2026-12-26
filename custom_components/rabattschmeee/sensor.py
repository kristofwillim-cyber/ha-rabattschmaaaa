"""Sensoren von Rabattschmeee."""
from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import RabattCoordinator

BIG = frozenset({"items", "frequent", "alerts", "flyer", "errors", "offers", "shops", "sources"})


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    coordinator: RabattCoordinator = entry.runtime_data
    async_add_entities([OverviewSensor(coordinator), AlertSensor(coordinator)])
    known: set[str] = set()

    @callback
    def add_price_sensors() -> None:
        new = []
        for f in (coordinator.data or {}).get("frequent", []):
            if f["key"] not in known:
                known.add(f["key"])
                new.append(PriceSensor(coordinator, f["key"], f["name"]))
        if new:
            async_add_entities(new)

    add_price_sensors()
    entry.async_on_unload(coordinator.async_add_listener(add_price_sensors))


class Base(CoordinatorEntity[RabattCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _unrecorded_attributes = BIG

    def __init__(self, coordinator: RabattCoordinator, suffix: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{suffix}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.entry.entry_id)}, name="Rabattschmeee",
            manufacturer="Rabattschmeee", entry_type=DeviceEntryType.SERVICE,
        )


class OverviewSensor(Base):
    """Anzahl beobachteter Artikel mit Angebot; alle Details in den Attributen."""

    _attr_name = "Angebote"
    _attr_icon = "mdi:tag-multiple"

    def __init__(self, coordinator: RabattCoordinator) -> None:
        super().__init__(coordinator, "angebote")

    @property
    def native_value(self) -> int:
        return sum(1 for i in (self.coordinator.data or {}).get("items", []) if i.get("best"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        d = self.coordinator.data or {}
        return {k: d.get(k) for k in ("updated", "items", "frequent", "flyer", "errors", "shops", "sources", "threshold")}


class AlertSensor(Base):
    """Anzahl neuer, noch nicht gesehener Schnäppchen."""

    _attr_name = "Hinweise"
    _attr_icon = "mdi:fire"

    def __init__(self, coordinator: RabattCoordinator) -> None:
        super().__init__(coordinator, "hinweise")

    @property
    def native_value(self) -> int:
        return sum(1 for a in (self.coordinator.data or {}).get("alerts", []) if not a.get("seen"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"alerts": (self.coordinator.data or {}).get("alerts", [])}


class PriceSensor(Base):
    """Bester aktueller Preis eines oft gekauften Produkts (für den Preisverlauf)."""

    _attr_icon = "mdi:chart-line"
    _attr_native_unit_of_measurement = "€"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2
    _unrecorded_attributes = BIG | {"url"}

    def __init__(self, coordinator: RabattCoordinator, key: str, name: str) -> None:
        super().__init__(coordinator, "preis_" + "".join(c if c.isalnum() else "_" for c in key)[:80])
        self._key = key
        self._attr_name = f"Preis {name}"

    def _item(self) -> dict[str, Any] | None:
        return next((i for i in (self.coordinator.data or {}).get("items", []) if i.get("key") == self._key), None)

    @property
    def native_value(self) -> float | None:
        it = self._item()
        b = it and it.get("best")
        return b.get("compare_price", b["price"]) if b else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        it = self._item() or {}
        b = it.get("best") or {}
        return {"geschaeft": b.get("shop"), "produkt": b.get("name"), "ueblicher_preis": it.get("usual_price"),
                "rabatt": b.get("discount"), "gueltig_bis": b.get("valid_until"), "url": b.get("url")}
