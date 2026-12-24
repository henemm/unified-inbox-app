# PO-Briefing: termine-personen-messen

- **Spec:** docs/specs/fast/termine-personen-messen.md
- **Issue:** #105
- **Erstellt:** 2026-12-24

## Was gebaut wird

Ein Messwerkzeug zählt, wie viele Termine eine fremde Person haben, getrennt nach Erkennungsweg, vorerst nur mit erfundenen Daten.

## Definition of Done

Das Werkzeug liefert an erfundenen Daten je Weg, je Konto, kommend und vergangen nur Zahlen, und die Datenbank bleibt unverändert.

## Wie geprüft wird

Tests mit erfundenen Daten belegen jede Anforderung; sie sagen nichts über die Trefferquote an echten Postfächern.

## Kritische Anmerkungen

- Gegen den Issue-Text geprüft (Tech Lead, 24.12.2026): Umfang, Reihenfolge Regeln vor Claude und „nur Zahlen“ stimmen; der echte Lauf und die Folgerung bleiben ausdrücklich draußen.
- Neu geklärt: Eine Einladung zählt nur über ihre Herkunft; verworfene Einladungen zählen nie. Bestätigt der Betreiber eine Vermutung zu früh, erscheint sie unter „durch Claude“.
- Einwortige Namen im Titel stehen als eigene Zahl, nicht in den Regeln; der Betreiber entscheidet danach.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
