# Rabattschmeee 🏷️

Home-Assistant-Erweiterung für die WG-Einkaufsliste: findet Angebote für alles auf der Einkaufsliste und
für eure oft gekauften Produkte, verfolgt die Preise und zeigt einen Hinweis, wenn etwas deutlich billiger ist als sonst.

## Was sie macht

- **Online-Shops (automatisch):** Billa und Penny – Preis, Normalpreis, Rabatt, Gültigkeit.
- **Lidl (automatisch):** nutzt die Sensoren der Erweiterung „Lidl Weekly Offers“, inklusive Non-Food-Aktionen.
- **Action (automatisch):** nutzt die Wochenangebote der Erweiterung „Action.com (European Non-Food-Discounter)“ –
  ideal für Haushaltsartikel wie Messbecher, Besen, Töpfe oder Besteck.
- **Weitere Quellen:** beliebige Sensoren mit einer Angebotsliste in den Attributen lassen sich zusätzlich auswählen.
- **Flugblätter (halbautomatisch):** Angebote aus eingescannten Flugblättern (Spar, Hofer, ADEG, Nah & Frisch …)
  über den Dienst `rabattschmeee.add_flyer_offers`; sie gelten bis zu ihrem Ablaufdatum.
- **Oft gekauft & üblicher Preis:** wertet die Belegpositionen der Liste „WG Ausgaben“ aus
  (Stückpreise werden umgerechnet, z. B. „Kornspitz (6 Stück)“).
- **Vergleich je Packungsgröße:** 0,5 l werden auf 1 l umgerechnet usw.
- **Hinweise:** wenn ein Preis mindestens X % unter eurem üblichen Preis liegt (Standard 25 %).

## Entitäten

| Entität | Inhalt |
|---|---|
| `sensor.rabattschmeee_angebote` | Anzahl Artikel mit Angebot; Details in den Attributen |
| `sensor.rabattschmeee_hinweise` | Anzahl neuer Schnäppchen-Hinweise |
| `sensor.rabattschmeee_preis_*` | bester aktueller Preis je oft gekauftem Produkt (mit Preisverlauf) |

## Dienste

`refresh`, `mark_seen` (id oder „alle“), `add_flyer_offers`, `remove_flyer_offer`, `search` (mit Antwort).

## Installation

Marketplace → **Add from link** → dieses Repository (Kategorie *Integration*) → installieren → Home Assistant neu starten →
*Einstellungen → Geräte & Dienste → Integration hinzufügen → Rabattschmeee*.

## Hinweis

Die Shops bieten keine offizielle Schnittstelle an; die Erweiterung nutzt die öffentliche Produktsuche der Online-Shops,
fragt sparsam ab (nacheinander, mit Pause, standardmäßig alle 6 Stunden) und kann bei Änderungen der Shops angepasst werden müssen.
Spar und Hofer blockieren automatische Abfragen und werden daher nur über Flugblätter abgedeckt.
