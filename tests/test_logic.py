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


def test_compound_words():
    assert logic.match_score("Besen", "Vivess Schneebesen 22cm") < 0.5
    assert logic.match_score("Milch", "Ja! Natürlich Vollmilch 3.5%") >= 0.6
    assert logic.match_score("Messbecher", "Nutella Eisbecher") < 0.5


def test_lidl_and_action_fields():
    lidl = logic.parse_generic_offer({"title": "Kochtopf-Set 3-tlg.", "brand": "ERNESTO", "price": "19.99", "old_price": "24.99",
                                      "discount": "-20%", "packaging": "je Set", "start_date": "2026-12-29", "end_date": "2027-01-03",
                                      "image_url": "https://x/img.jpg"}, "Lidl", "lidl", "lidl")
    assert lidl["price"] == 19.99 and lidl["regular_price"] == 24.99 and lidl["discount"] == 20
    assert lidl["valid_from"] == "2026-12-29" and lidl["valid_until"] == "2027-01-03"
    knaller = logic.parse_generic_offer({"title": "Saft", "price": "1.99", "discount": "1+1 gratis"}, "Lidl", "lidl", "lidl")
    assert knaller["discount"] == 0
    action = logic.parse_generic_offer({"title": "Messbecher 1 l", "price": 0.89, "regular_price": None, "url": "https://action/x",
                                        "valid_from": "2026-12-24T00:00:00", "valid_to": "2026-12-30T23:59:59"}, "Action", "action", "action")
    assert action["price"] == 0.89 and action["valid_until"] == "2026-12-30"
    assert logic.best_offers("Messbecher", [action])[0]["shop"] == "Action"
