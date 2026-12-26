"""Datenabruf von Rabattschmeee: Belege auswerten, Shops abfragen, Hinweise bilden."""
from __future__ import annotations

import json
import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from . import logic
from .api import ShopClient
from .const import (
    CONF_EXPENSES, CONF_INTERVAL, CONF_LIDL, CONF_SHOPPING, CONF_SHOPS, CONF_THRESHOLD, CONF_TOP_N,
    DEFAULT_EXPENSES, DEFAULT_INTERVAL, DEFAULT_SHOPPING, DEFAULT_SHOPS, DEFAULT_THRESHOLD, DEFAULT_TOP_N,
    DOMAIN, MAX_WATCHED, REQUEST_DELAY, STORAGE_VERSION,
)

_LOGGER = logging.getLogger(__name__)


class RabattCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Holt alle paar Stunden die Angebote für die beobachteten Artikel."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        opts = {**entry.data, **entry.options}
        self.shops: list[str] = list(opts.get(CONF_SHOPS, DEFAULT_SHOPS))
        self.shopping: str = opts.get(CONF_SHOPPING, DEFAULT_SHOPPING)
        self.expenses: str = opts.get(CONF_EXPENSES, DEFAULT_EXPENSES)
        self.threshold: int = int(opts.get(CONF_THRESHOLD, DEFAULT_THRESHOLD))
        self.top_n: int = int(opts.get(CONF_TOP_N, DEFAULT_TOP_N))
        self.lidl: list[str] = list(opts.get(CONF_LIDL, []) or [])
        interval = int(opts.get(CONF_INTERVAL, DEFAULT_INTERVAL))
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=timedelta(hours=interval), config_entry=entry)
        self.client = ShopClient(async_get_clientsession(hass), REQUEST_DELAY)
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self.saved: dict[str, Any] = {"seen": {}, "flyer": [], "alerts": []}

    async def async_load(self) -> None:
        data = await self._store.async_load()
        if data:
            self.saved.update(data)

    async def async_save(self) -> None:
        await self._store.async_save(self.saved)

    # ---------- Hilfen ----------
    async def _todo_items(self, entity_id: str) -> list[dict[str, Any]]:
        if not self.hass.states.get(entity_id):
            return []
        try:
            resp = await self.hass.services.async_call(
                "todo", "get_items", {"status": ["needs_action", "completed"]},
                target={"entity_id": entity_id}, blocking=True, return_response=True,
            )
        except Exception as err:  # noqa: BLE001 - Liste fehlt/ist nicht erreichbar
            _LOGGER.debug("Liste %s nicht lesbar: %s", entity_id, err)
            return []
        return (resp or {}).get(entity_id, {}).get("items", [])

    def _lidl_offers(self) -> list[dict[str, Any]]:
        offers: list[dict[str, Any]] = []
        for ent in self.lidl:
            st = self.hass.states.get(ent)
            if not st:
                continue
            for value in st.attributes.values():
                if isinstance(value, list) and value and isinstance(value[0], dict):
                    for raw in value:
                        o = logic.parse_generic_offer(raw, "Lidl", "lidl", "lidl")
                        if o:
                            offers.append(o)
        return offers

    def _active_flyer(self) -> list[dict[str, Any]]:
        today = dt_util.now().date().isoformat()
        keep = [f for f in self.saved.get("flyer", []) if not f.get("valid_until") or f["valid_until"] >= today]
        self.saved["flyer"] = keep
        return [logic.parse_generic_offer(f, f.get("shop") or "Flugblatt", (f.get("shop") or "flugblatt").lower(), "flugblatt") for f in keep]

    # ---------- Abruf ----------
    async def _async_update_data(self) -> dict[str, Any]:
        exp_items = await self._todo_items(self.expenses)
        expenses = []
        for it in exp_items:
            try:
                j = json.loads(it.get("description") or "")
            except (TypeError, ValueError):
                continue
            if isinstance(j, dict):
                expenses.append(j)
        frequent = logic.frequent_items(expenses, top_n=self.top_n)

        watched: list[dict[str, Any]] = []
        seen_keys: set[str] = set()
        for it in await self._todo_items(self.shopping):
            if it.get("status") == "completed" or str(it.get("description") or "").startswith("privat:"):
                continue  # erledigte und private Artikel nicht abfragen
            name = str(it.get("summary") or "").strip()
            key = logic.item_key(name)
            if not name or key in seen_keys:
                continue
            seen_keys.add(key)
            usual = next((f for f in frequent if f.key == key or logic.match_score(name, f.name) >= 0.8), None)
            watched.append({"key": key, "name": name, "source": "liste", "query": logic.search_query(name),
                            "usual_price": usual.usual_price if usual else None, "count": usual.count if usual else 0})
        for f in frequent:
            if f.key in seen_keys:
                continue
            seen_keys.add(f.key)
            watched.append({**f.as_dict(), "source": "haeufig"})
        watched = watched[:MAX_WATCHED]

        extra = [o for o in self._lidl_offers() + self._active_flyer() if o]
        cache: dict[tuple[str, str], list[dict[str, Any]]] = {}

        async def search(shop: str, q: str) -> list[dict[str, Any]]:
            if (shop, q) not in cache:
                cache[(shop, q)] = await self.client.search(shop, q)
            return cache[(shop, q)]

        items = []
        for w in watched:
            offers: list[dict[str, Any]] = list(extra)
            for shop in self.shops:
                offers += await search(shop, w["query"])
            best = logic.best_offers(w["name"], offers)
            fq = logic.fallback_query(w["name"])
            if not best and fq:
                for shop in self.shops:
                    offers += await search(shop, fq)
                best = logic.best_offers(w["name"], offers, min_score=0.5)
            items.append({**w, "offers": best, "best": best[0] if best else None})

        # Hinweise: neue gute Angebote, bereits gesehene bleiben weg
        today = dt_util.now().date()
        seen: dict[str, str] = {k: v for k, v in self.saved.get("seen", {}).items()
                                if v >= (today - timedelta(days=45)).isoformat()}
        alerts = []
        for it in items:
            a = logic.alert_for(it, it["best"], self.threshold)
            if a:
                a["seen"] = a["id"] in seen
                a["source"] = it["source"]
                alerts.append(a)
        self.saved["seen"] = seen
        self.saved["alerts"] = alerts
        await self.async_save()

        return {
            "updated": dt_util.now().isoformat(),
            "items": items,
            "frequent": [f.as_dict() for f in frequent],
            "alerts": alerts,
            "flyer": self.saved.get("flyer", []),
            "errors": dict(self.client.errors),
            "shops": self.shops,
            "threshold": self.threshold,
        }

    # ---------- Aktionen ----------
    async def mark_seen(self, alert_id: str | None) -> None:
        today = dt_util.now().date().isoformat()
        for a in self.saved.get("alerts", []):
            if alert_id in (None, "", "alle", a["id"]):
                self.saved["seen"][a["id"]] = today
                a["seen"] = True
        await self.async_save()
        if self.data:
            self.async_set_updated_data({**self.data, "alerts": self.saved["alerts"]})

    async def add_flyer(self, offers: list[dict[str, Any]]) -> int:
        added = 0
        for raw in offers:
            o = logic.clean_flyer_offer(raw)
            if o:
                self.saved.setdefault("flyer", []).append(o)
                added += 1
        await self.async_save()
        await self.async_request_refresh()
        return added

    async def remove_flyer(self, offer_id: str | None) -> None:
        self.saved["flyer"] = [f for f in self.saved.get("flyer", []) if offer_id not in (None, "", "alle", f.get("id"))]
        await self.async_save()
        await self.async_request_refresh()

    async def free_search(self, query: str) -> list[dict[str, Any]]:
        offers: list[dict[str, Any]] = [o for o in self._lidl_offers() + self._active_flyer() if o]
        for shop in self.shops:
            offers += await self.client.search(shop, logic.search_query(query) or query)
        return logic.best_offers(query, offers, min_score=0.5, limit=10)
