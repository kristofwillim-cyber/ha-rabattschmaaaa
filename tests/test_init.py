import json

from homeassistant.core import HomeAssistant, SupportsResponse
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.rabattschmeee.const import DOMAIN

SHOP = {"results": [
    {"name": "Choco Fresh", "brand": {"name": "Kinder"}, "amount": "102.5", "volumeLabelShort": "g", "slug": "choco-fresh-1",
     "price": {"baseUnitShort": "kg", "basePriceFactor": "1", "regular": {"value": 169, "perStandardizedQuantity": 1649},
               "validityStart": "2026-12-01", "validityEnd": "2099-01-05"}},
    {"name": "Ja! Natürlich Vollmilch länger frisch 3.5%", "brand": {"name": "Ja! Natürlich"}, "amount": "1", "volumeLabelShort": "liter",
     "slug": "milch-1", "price": {"regular": {"value": 170}}},
]}


async def _setup(hass: HomeAssistant, aioclient_mock):
    aioclient_mock.get("https://shop.billa.at/api/product-discovery/products/search/", json=SHOP, exact=False) if False else None
    for base in ("https://shop.billa.at", "https://www.penny.at"):
        import re
        aioclient_mock.get(re.compile(re.escape(base) + r"/api/product-discovery/products/search/.*"), json=SHOP)
    exp = [{"summary": f"x{i}", "uid": str(i), "status": "needs_action", "description": json.dumps(
        {"quitt": True, "notiz": "HOFER x", "datum": f"2026-12-0{i}", "betrag": 5, "artikel": [{"name": "Kinder Choco Fresh", "preis": 2.29}, {"name": "ESL Vollmilch 1 l", "preis": 1.32}]})}
        for i in range(1, 4)]
    shop = [{"summary": "Vollmilch 1 l", "uid": "a", "status": "needs_action"}, {"summary": "Lachs", "uid": "b", "status": "needs_action", "description": "privat:x"}]

    async def get_items(call):
        ent = call.data["entity_id"][0] if isinstance(call.data.get("entity_id"), list) else call.data.get("entity_id")
        return {ent: {"items": exp if ent == "todo.wg_ausgaben" else shop}}

    hass.states.async_set("todo.wg_ausgaben", "3")
    hass.states.async_set("todo.wg_einkaufsliste", "2")
    hass.services.async_register("todo", "get_items", get_items, supports_response=SupportsResponse.ONLY)
    entry = MockConfigEntry(domain=DOMAIN, data={"shops": ["billa", "penny"], "shopping_list": "todo.wg_einkaufsliste",
                                                 "expenses_list": "todo.wg_ausgaben", "threshold": 25, "interval_hours": 6, "top_n": 15})
    entry.add_to_hass(hass)
    import custom_components.rabattschmeee.const as c
    c.REQUEST_DELAY = 0
    import custom_components.rabattschmeee.coordinator as co
    co.REQUEST_DELAY = 0
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_setup_and_sensors(hass: HomeAssistant, aioclient_mock):
    await _setup(hass, aioclient_mock)
    ov = hass.states.get("sensor.rabattschmeee_angebote")
    al = hass.states.get("sensor.rabattschmeee_hinweise")
    assert ov is not None and al is not None
    items = ov.attributes["items"]
    names = [i["name"] for i in items]
    assert "Vollmilch 1 l" in names and "Lachs" not in names  # private Artikel werden nicht abgefragt
    choco = next(i for i in items if i["name"] == "Kinder Choco Fresh")
    assert choco["best"]["price"] == 1.69
    assert int(al.state) >= 1  # Choco Fresh 1,69 statt 2,29
    price = hass.states.get("sensor.rabattschmeee_preis_kinder_choco_fresh")
    assert price is not None and float(price.state) == 1.69


async def test_services(hass: HomeAssistant, aioclient_mock):
    await _setup(hass, aioclient_mock)
    await hass.services.async_call(DOMAIN, "mark_seen", {"id": "alle"}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.rabattschmeee_hinweise").state == "0"
    res = await hass.services.async_call(DOMAIN, "add_flyer_offers", {"offers": [
        {"shop": "Spar", "name": "Kinder Choco Fresh", "price": 0.99, "regular_price": 2.29, "valid_until": "2099-01-01"}]},
        blocking=True, return_response=True)
    assert res["added"] == 1
    await hass.async_block_till_done()
    items = hass.states.get("sensor.rabattschmeee_angebote").attributes["items"]
    choco = next(i for i in items if i["name"] == "Kinder Choco Fresh")
    assert choco["best"]["shop"] == "Spar" and choco["best"]["price"] == 0.99
    found = await hass.services.async_call(DOMAIN, "search", {"query": "Vollmilch"}, blocking=True, return_response=True)
    assert found["offers"]


async def test_lidl_and_action_sources(hass: HomeAssistant, aioclient_mock):
    from homeassistant.helpers import entity_registry as er

    reg = er.async_get(hass)
    reg.async_get_or_create("sensor", "lidl", "lidl_store1", suggested_object_id="lidl_offers")
    hass.states.async_set("sensor.lidl_offers", "1", {"discounts": [
        {"title": "Kinder Choco Fresh 5er", "brand": "Kinder", "price": "1.49", "old_price": "2.29", "discount": "-35%",
         "packaging": "102,5 g", "start_date": "2026-12-01", "end_date": "2099-01-01"}]})

    async def weekly(call):
        return {"items": [{"title": "Messbecher 1 l", "price": 0.89, "regular_price": 1.29, "url": "https://action/x",
                           "valid_from": "2026-12-01T00:00:00", "valid_to": "2099-01-01T00:00:00"}]}

    hass.services.async_register("action_eu_discounter", "weekly_deals_list", weekly, supports_response=SupportsResponse.ONLY)
    await _setup(hass, aioclient_mock)
    ov = hass.states.get("sensor.rabattschmeee_angebote")
    assert ov.attributes["sources"] == {"Action": 1, "Lidl": 1}
    choco = next(i for i in ov.attributes["items"] if i["name"] == "Kinder Choco Fresh")
    assert choco["best"]["shop"] == "Lidl" and choco["best"]["price"] == 1.49
    found = await hass.services.async_call(DOMAIN, "search", {"query": "Messbecher"}, blocking=True, return_response=True)
    assert found["offers"][0]["shop"] == "Action"


async def test_config_flow(hass: HomeAssistant):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] == "form"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {
        "shops": ["billa"], "shopping_list": "todo.wg_einkaufsliste", "expenses_list": "todo.wg_ausgaben",
        "threshold": 30, "interval_hours": 6, "top_n": 10, "lidl_entities": []})
    assert result["type"] == "create_entry" and result["data"]["threshold"] == 30
