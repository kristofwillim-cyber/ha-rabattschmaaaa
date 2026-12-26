"""Reine Logik von Rabattschmeee (ohne Home-Assistant-Abhängigkeiten).

- Belegpositionen auswerten: oft gekaufte Produkte und euren üblichen Preis finden
- Shop-Treffer (Billa/Penny-Format) in einheitliche Angebote umwandeln
- Treffer bewerten: passt das Produkt zum gesuchten Artikel?
- Hinweise erzeugen, wenn etwas deutlich billiger ist als üblich
"""
from __future__ import annotations

import re
import statistics
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable

SHOPS: dict[str, dict[str, str]] = {
    "billa": {"name": "Billa", "base": "https://shop.billa.at", "product": "https://shop.billa.at/produkte/{slug}"},
    "penny": {"name": "Penny", "base": "https://www.penny.at", "product": "https://www.penny.at/produkte/{slug}"},
}

# Wörter, die bei der Suche/beim Vergleich nichts aussagen
STOPWORDS = {
    "inkl", "pfand", "flaschen", "kistenpfand", "und", "mit", "ohne", "im", "in", "der", "die", "das",
    "stuck", "stk", "packung", "pkg", "glas", "dose", "flasche", "aufgeschnitten", "classic", "original",
    "x", "je", "ca", "bio", "s", "budget", "spar", "clever", "ja", "naturlich", "milfina", "ogt", "hm",
}
# Positionen, die keine Lebensmittel/Produkte sind
IGNORE = re.compile(r"papier(trage)?tasche|tragetasche|pfand(ruckgabe)?$|^rabatt|gutschein|leergut", re.I)

UNIT_MAP = {"g": ("g", 1), "gr": ("g", 1), "gramm": ("g", 1), "kg": ("g", 1000), "kilogramm": ("g", 1000), "kilo": ("g", 1000),
            "ml": ("ml", 1), "milliliter": ("ml", 1), "l": ("ml", 1000), "lt": ("ml", 1000), "liter": ("ml", 1000), "cl": ("ml", 10)}
SIZE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kilogramm|kilo|kg|gramm|gr|g|milliliter|ml|cl|liter|lt|l)\b", re.I)
MULTI_RE = re.compile(r",\s*(\d+)\s*(?:stück|stk)\b.*$", re.I)
PACK_RE = re.compile(r"\((\d+)\s*(?:stück|stk)\)", re.I)
# Abkürzungen auf Belegen -> Begriffe, wie sie in Shops heißen
SYNONYMS = {"esl": "länger frisch", "sch.": "scheiben", "schn.": "schnitten", "fasch.": "faschiertes"}


def fold(text: str) -> str:
    """Kleinbuchstaben, Umlaute vereinfachen, Satzzeichen weg."""
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.replace("ß", "ss")
    return re.sub(r"[^a-z0-9.,/ ]+", " ", t)


def size_of(text: str) -> tuple[str, float] | None:
    m = SIZE_RE.search(text.replace(",", "."))
    if not m:
        return None
    unit, factor = UNIT_MAP[m.group(2).lower()]
    try:
        return unit, float(m.group(1).replace(",", ".")) * factor
    except ValueError:
        return None


def tokens(text: str) -> list[str]:
    t = SIZE_RE.sub(" ", fold(text))
    out = []
    for w in re.split(r"[\s,./-]+", t):
        if len(w) < 2 or w.isdigit() or w in STOPWORDS:
            continue
        out.append(w)
    return out


def split_multi(name: str, price: float) -> tuple[str, float]:
    """Stückpreis: „Kinder Choco Fresh, 2 Stück“ 4,58 € -> 2,29 €; „Kornspitz (6 Stück)“ 3,54 € -> 0,59 €."""
    m = MULTI_RE.search(name)
    if m and int(m.group(1)) > 1:
        return name[: m.start()].strip(), round(price / int(m.group(1)), 2)
    m = PACK_RE.search(name)
    if m and int(m.group(1)) > 1:
        return (name[: m.start()] + name[m.end():]).strip(), round(price / int(m.group(1)), 2)
    return name.strip(), price


def expand(name: str) -> str:
    out = []
    for w in name.split():
        out.append(SYNONYMS.get(w.lower(), w))
    return " ".join(out)


def item_key(name: str) -> str:
    toks = tokens(name)
    sz = size_of(name)
    return " ".join(toks) + (f"|{sz[0]}{int(sz[1])}" if sz else "")


def search_query(name: str) -> str:
    """Suchbegriff für den Shop: ohne Größen, Klammern und Füllwörter."""
    n = re.sub(r"\([^)]*\)", " ", expand(name))
    n = MULTI_RE.sub("", n)
    toks = tokens(n)
    return " ".join(toks[:4]) if toks else name.strip()


def fallback_query(name: str) -> str | None:
    """Zweiter Versuch mit dem längsten Kernwort (z. B. „vollmilch“)."""
    toks = sorted(tokens(re.sub(r"\([^)]*\)", " ", expand(name))), key=len, reverse=True)
    q = toks[0] if toks else None
    return q if q and q != search_query(name) else None


@dataclass
class FrequentItem:
    key: str
    name: str
    count: int
    usual_price: float | None
    last_price: float | None
    shops: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"key": self.key, "name": self.name, "count": self.count, "usual_price": self.usual_price,
                "last_price": self.last_price, "shops": self.shops, "query": search_query(self.name)}


def frequent_items(expenses: Iterable[dict[str, Any]], top_n: int = 15, min_count: int = 2) -> list[FrequentItem]:
    """Wertet die Belegpositionen aus der Liste „WG Ausgaben“ aus."""
    groups: dict[str, dict[str, Any]] = {}
    for exp in expenses:
        shop = (exp.get("notiz") or "").split(" ")[0].strip(" –-,").title()
        for pos in exp.get("artikel") or []:
            raw = str(pos.get("name") or "").strip()
            try:
                price = float(pos.get("preis"))
            except (TypeError, ValueError):
                continue
            if not raw or price <= 0 or IGNORE.search(fold(raw)):
                continue
            name, unit_price = split_multi(raw, price)
            key = item_key(name)
            if not key.strip("|"):
                continue
            g = groups.setdefault(key, {"names": {}, "prices": [], "dates": [], "shops": set()})
            g["names"][name] = g["names"].get(name, 0) + 1
            g["prices"].append(unit_price)
            g["dates"].append(exp.get("datum") or "")
            if shop:
                g["shops"].add(shop)
    items = []
    for key, g in groups.items():
        count = len(g["prices"])
        if count < min_count:
            continue
        name = max(g["names"].items(), key=lambda kv: kv[1])[0]
        last = g["prices"][max(range(count), key=lambda i: g["dates"][i])]
        items.append(FrequentItem(key, name, count, round(statistics.median(g["prices"]), 2), last, sorted(g["shops"])))
    items.sort(key=lambda i: (-i.count, i.name))
    return items[:top_n]


def parse_rewe_product(p: dict[str, Any], shop: str) -> dict[str, Any] | None:
    """Billa/Penny-Produkt -> einheitliches Angebot (Preise in Euro)."""
    pr = p.get("price") or {}
    reg = pr.get("regular") or {}
    value = reg.get("value")
    if value is None:
        return None
    price = value / 100
    std = (pr.get("standard") or {}).get("value") or pr.get("crossed")
    regular = std / 100 if std else None
    disc = pr.get("discountPercentage")
    discount = abs(int(disc)) if disc else (round((1 - price / regular) * 100) if regular and regular > price else 0)
    promo = bool(p.get("inPromotion")) or discount > 0 or bool(pr.get("validityEnd"))
    unit_price = (reg.get("perStandardizedQuantity") or 0) / 100 or None
    factor = pr.get("basePriceFactor") or "1"
    unit = pr.get("baseUnitShort") or ""
    brand = (p.get("brand") or {}).get("name") or ""
    info = SHOPS.get(shop, {})
    return {
        "shop": info.get("name", shop),
        "shop_id": shop,
        "name": p.get("name") or "",
        "brand": brand,
        "size": (f"{p.get('amount')} {p.get('volumeLabelShort') or ''}".strip() if p.get("amount") else ""),
        "price": round(price, 2),
        "regular_price": round(regular, 2) if regular and regular > price else None,
        "discount": discount,
        "promotion": promo,
        "valid_until": pr.get("validityEnd"),
        "valid_from": pr.get("validityStart"),
        "unit_price": unit_price,
        "unit": f"{'' if factor in ('1', 1) else factor} {unit}".strip(),
        "url": info.get("product", "").format(slug=p.get("slug", "")) if p.get("slug") else None,
        "image": (p.get("images") or [None])[0],
        "source": "online",
    }


# Vorsilben, die das Produkt nicht ändern (Vollmilch ist Milch, ein Schneebesen ist kein Besen)
FOOD_MODIFIERS = {"voll", "mager", "halb", "bio", "frisch", "roh", "h", "heu", "alpen", "weide", "hafer", "soja",
                  "mandel", "reis", "dinkel", "weizen", "roggen", "vollkorn", "sonnenblumen", "oliven", "raps",
                  "rind", "schweine", "puten", "huhn", "hühner", "kalb", "lamm", "bergkäse", "jung", "fein", "grob"}


def match_score(wanted: str, offer_name: str, offer_brand: str = "") -> float:
    """0..1: wie gut passt ein Shop-Produkt zum gesuchten Artikel."""
    want = set(tokens(expand(re.sub(r"\([^)]*\)", " ", wanted))))
    if not want:
        return 0.0
    have = set(tokens(f"{offer_brand} {offer_name}"))
    hits = 0.0
    for w in want:
        if w in have:
            hits += 1
        elif any(h.startswith(w) or w.startswith(h) for h in have if min(len(h), len(w)) >= 4):
            hits += 0.7
        elif any(h.endswith(w) and h[: -len(w)] in FOOD_MODIFIERS for h in have if len(w) >= 4):
            hits += 0.6  # „milch“ in „vollmilch“, aber nicht „besen“ in „schneebesen“
    score = hits / len(want)
    ws, os_ = size_of(wanted), size_of(offer_name)
    if ws and os_ and ws[0] == os_[0]:
        ratio = min(ws[1], os_[1]) / max(ws[1], os_[1])
        score *= 0.75 + 0.25 * ratio
    return round(min(score, 1.0), 3)


def offer_size(o: dict[str, Any]) -> tuple[str, float] | None:
    return size_of(o.get("size") or "") or size_of(o.get("name") or "")


def compare_price(wanted: str, o: dict[str, Any]) -> float:
    """Preis auf die gesuchte Packungsgröße umgerechnet (z. B. 0,5 l -> 1 l)."""
    ws, os_ = size_of(wanted), offer_size(o)
    if ws and os_ and ws[0] == os_[0] and os_[1] > 0 and abs(ws[1] - os_[1]) / ws[1] > 0.15:
        return round(o["price"] * ws[1] / os_[1], 2)
    return o["price"]


def best_offers(wanted: str, offers: list[dict[str, Any]], min_score: float = 0.6, limit: int = 3) -> list[dict[str, Any]]:
    scored = []
    seen = set()
    for o in offers:
        s = match_score(wanted, o["name"], o.get("brand", ""))
        ident = (o.get("shop_id"), o.get("name"), o.get("price"))
        if s >= min_score and ident not in seen:
            seen.add(ident)
            scored.append({**o, "match": s, "compare_price": compare_price(wanted, o)})
    if not scored:
        return []
    # nur Treffer nahe am besten Treffer behalten, davon die günstigsten zuerst
    top_match = max(o["match"] for o in scored)
    close = [o for o in scored if o["match"] >= top_match - 0.2]
    close.sort(key=lambda o: (o["compare_price"], -o["match"]))
    return close[:limit]


def alert_for(item: dict[str, Any], best: dict[str, Any] | None, threshold: int) -> dict[str, Any] | None:
    """Hinweis, wenn der beste Preis deutlich unter dem üblichen liegt oder stark rabattiert ist."""
    if not best:
        return None
    usual = item.get("usual_price")
    saving = None
    if usual and usual > 0:
        saving = round((1 - best.get("compare_price", best["price"]) / usual) * 100)
    reason = None
    if saving is not None and saving >= threshold:
        reason = f"{saving} % unter eurem üblichen Preis"
    elif best.get("discount", 0) >= threshold and best.get("promotion"):
        reason = f"{best['discount']} % Rabatt bei {best['shop']}"
    if not reason:
        return None
    key = f"{item['key']}|{best['shop_id']}|{best['price']}|{best.get('valid_until') or ''}"
    return {"id": re.sub(r"[^a-z0-9|.]", "", key.lower())[:120], "item": item.get("name"), "reason": reason,
            "shop": best["shop"], "product": best["name"], "price": best["price"], "usual_price": usual,
            "regular_price": best.get("regular_price"), "discount": best.get("discount"), "saving": saving,
            "valid_until": best.get("valid_until"), "url": best.get("url")}


def _num(v: Any) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = re.search(r"-?\d+(?:[.,]\d+)?", str(v))
    return float(m.group(0).replace(",", ".")) if m else None


def _first(d: dict[str, Any], *keys: str) -> Any:
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return None


def parse_generic_offer(raw: dict[str, Any], shop: str, shop_id: str, source: str) -> dict[str, Any] | None:
    """Angebot aus Flugblatt oder Lidl-Erweiterung (unterschiedliche Feldnamen) vereinheitlichen."""
    if not isinstance(raw, dict):
        return None
    name = _first(raw, "name", "title", "product", "productName", "description")
    price = _num(_first(raw, "price", "preis", "discountedPrice", "discount_price", "currentPrice", "price_current"))
    if price is None and isinstance(raw.get("price"), dict):
        price = _num(raw["price"].get("value") or raw["price"].get("amount"))
    if not name or price is None or price <= 0:
        return None
    if price > 1000:  # Cent-Angaben
        price = price / 100
    regular = _num(_first(raw, "regular_price", "normalpreis", "old_price", "oldPriceValue", "oldPrice", "original_price",
                          "originalPrice", "price_original", "strikePrice", "crossed"))
    if regular and regular > 1000:
        regular = regular / 100
    disc_raw = _first(raw, "discount", "rabatt", "discountPercentage", "discount_percent")
    disc = None if isinstance(disc_raw, str) and "%" not in disc_raw else _num(disc_raw)  # „1+1 gratis“ ist kein Prozentwert
    discount = abs(int(disc)) if disc else (round((1 - price / regular) * 100) if regular and regular > price else 0)
    brand = _first(raw, "brand", "marke") or ""
    if isinstance(brand, dict):
        brand = brand.get("name", "")
    return {
        "shop": _first(raw, "shop", "store") or shop, "shop_id": shop_id, "name": str(name), "brand": str(brand),
        "size": str(_first(raw, "size", "groesse", "packaging", "unit", "quantity") or ""),
        "price": round(price, 2), "regular_price": round(regular, 2) if regular and regular > price else None,
        "discount": discount, "promotion": True,
        "valid_until": str(_first(raw, "valid_until", "gueltig_bis", "validTo", "valid_to", "endDate", "end_date") or "")[:10] or None,
        "unit_price_text": str(_first(raw, "price_per_unit", "unit_price", "basePrice") or ""),
        "valid_from": str(_first(raw, "valid_from", "gueltig_ab", "validFrom", "valid_from_date", "startDate", "start_date") or "")[:10] or None,
        "unit_price": None, "unit": "", "url": _first(raw, "url", "link"), "image": _first(raw, "image", "imageUrl", "image_url"),
        "category": str(_first(raw, "category", "category_slug") or ""),
        "source": source, "id": raw.get("id"),
    }


def clean_flyer_offer(raw: dict[str, Any]) -> dict[str, Any] | None:
    """Eingabe für den Dienst „Flugblatt-Angebote hinzufügen“ prüfen und speichern."""
    o = parse_generic_offer(raw, str(raw.get("shop") or "Flugblatt"), "flugblatt", "flugblatt")
    if not o:
        return None
    ident = fold(f"{o['shop']} {o['name']} {o['price']} {o.get('valid_until') or ''}").replace(" ", "-")[:100]
    return {"id": ident, "shop": o["shop"], "name": o["name"], "brand": o["brand"], "size": o["size"],
            "price": o["price"], "regular_price": o["regular_price"], "discount": o["discount"],
            "valid_from": o["valid_from"], "valid_until": o["valid_until"], "note": str(raw.get("note") or raw.get("notiz") or "")}
