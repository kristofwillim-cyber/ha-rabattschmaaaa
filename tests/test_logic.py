import json
from pathlib import Path

from custom_components.rabattschmeee import logic


def _exps():
    arts = json.loads((Path(__file__).parent / "artikel_fixture.json").read_text())
    return [{"notiz": a.split("|")[2], "datum": "2026-12-01", "artikel": [{"name": a.split("|")[0], "preis": a.split("|")[1]}]} for a in arts]


def test_frequent_items():
    items = {i.name: i for i in logic.frequent_items(_exps())}
    assert items["Kinder Choco Fresh"].count == 5
    assert items["Kinder Choco Fresh"].usual_price == 2.29
    assert items["Kornspitz"].usual_price == 0.59
    assert "Papiertasche 110 g" not in items


def test_size_and_compare():
    assert logic.size_of("ESL Vollmilch 1 l") == ("ml", 1000.0)
    assert logic.size_of("0.5 liter") == ("ml", 500.0)
    o = {"name": "Vollmilch", "size": "0.5 liter", "price": 1.09}
    assert logic.compare_price("ESL Vollmilch 1 l", o) == 2.18


def test_match_and_alert():
    offers = [
        {"shop": "Penny", "shop_id": "penny", "name": "Choco Fresh", "brand": "Kinder", "size": "102.5 g", "price": 1.69, "discount": 0, "promotion": True},
        {"shop": "Billa", "shop_id": "billa", "name": "Kinder Choco Fresh", "brand": "Kinder", "size": "102.5 g", "price": 2.29, "discount": 0, "promotion": False},
        {"shop": "Billa", "shop_id": "billa", "name": "Kinder Bueno", "brand": "Kinder", "size": "43 g", "price": 1.29, "discount": 0, "promotion": False},
    ]
    best = logic.best_offers("Kinder Choco Fresh", offers)
    assert best[0]["price"] == 1.69 and all("Bueno" not in b["name"] for b in best)
    a = logic.alert_for({"key": "k", "name": "Kinder Choco Fresh", "usual_price": 2.29}, best[0], 25)
    assert a and a["saving"] == 26


def test_flyer_offer():
    o = logic.clean_flyer_offer({"shop": "Spar", "name": "Milka Alpenmilch", "price": "0,99", "regular_price": 1.79, "valid_until": "2027-01-07"})
    assert o["price"] == 0.99 and o["discount"] == 45 and o["shop"] == "Spar"
