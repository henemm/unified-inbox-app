"""Auswertung des Messlaufs #287: Güte gegen die Soll-Angaben des Korpus, Regel-Spalte als Vergleich, Verbrauch je Nachricht."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import date, timedelta
from itertools import combinations

from messlauf import ERGEBNIS, korpus, regeln

WOCHENTAGE = ("montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag")
_DATUM = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4}|\d{2})?")
_UHR = re.compile(r"\b(?:um\s+)?(\d{1,2})(?::(\d{2}))?\s*uhr\b|\b(\d{1,2}):(\d{2})\b", re.I)
_BITTE = re.compile(r"\b(bitte|könntest|kannst du|können sie|could you|please|schick|brauche|benötige|gib mir|sag mir)\b", re.I)
_REGEL_VORGAENGE = {"lindenhof": r"lindenhof", "umzug-buero": r"hafenstra(ß|ss)e|umzug", "kita-mila": r"\bkita\b|sonnenhügel",
                    "steuer-2026": r"jahresabschluss|brandner|steuer"}
BEKANNT = (None, "lindenhof", "umzug-buero", "kita-mila", "steuer-2026")


def _tag_aus(text: str, bezug: date):
    m = _DATUM.search(text)
    if m:
        jahr = int(m.group(3)) if m.group(3) else bezug.year
        jahr += 2000 if jahr < 100 else 0
        try:
            d = date(jahr, int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
        return d if m.group(3) or d >= bezug - timedelta(days=7) else date(jahr + 1, d.month, d.day)
    t = text.lower()
    if "übermorgen" in t:
        return bezug + timedelta(days=2)
    if "morgen" in t and "guten morgen" not in t and "morgens" not in t:
        return bezug + timedelta(days=1)
    for i, w in enumerate(WOCHENTAGE):
        if re.search(rf"\b{w}\b", t):
            return bezug + timedelta(days=(i - bezug.weekday()) % 7 or 7)
    return None


def regel_spalte(u: dict) -> dict:
    """Was feste Regeln ohne Modell liefern (Vergleichsspalte)."""
    ein = [n for n in u["nachrichten"] if n["von"] != "ich"]
    letzte = ein[-1] if ein else u["nachrichten"][-1]
    text = letzte["text"]
    ich_vorher = any(n["von"] == "ich" for n in u["nachrichten"][:u["nachrichten"].index(letzte)])
    adresse = (letzte["von"] or {}).get("adresse", "") if letzte["von"] != "ich" else ""
    kopf = " ".join(f"{k}: {v}" for k, v in (letzte.get("kopf") or {}).items()).lower()
    if u["art"] == "rundschreiben":
        einsch = "rundschreiben"
    elif ich_vorher:
        einsch = "antwort"
    elif u["art"] == "automatisch":
        k = regeln.kurzfassung(letzte.get("betreff") or u["titel"], text, u["kanal"], "eingehend", "automatisch")
        einsch = "meldung_handeln" if k["marke"] == "fehler" else "meldung"
    elif regeln.enthaelt_frage(text) or _BITTE.search(text):
        einsch = "wartet_auf_dich"
    else:
        einsch = "zur_kenntnis"
    bezug = date.fromisoformat(letzte["zeit"][:10])
    frist = None
    m = re.search(r"\b(bis|spätestens|frist)\b(.{0,40})", text, re.I)
    if m:
        frist = _tag_aus(m.group(2), bezug)
    termin = None
    for satz in re.split(r"(?<=[.!?\n])", text):
        if _UHR.search(satz) and (d := _tag_aus(satz, bezug)):
            uhr = _UHR.search(satz)
            h, mi = (uhr.group(1), uhr.group(2)) if uhr.group(1) else (uhr.group(3), uhr.group(4))
            termin = f"{d.isoformat()}T{int(h):02d}:{int(mi or 0):02d}"
            break
    antwort = None
    if einsch == "antwort":
        t = text.lower()
        if "mailer-daemon" in adresse or "postmaster" in adresse or "unzustellbar" in t or "undeliverable" in t:
            reaktion = "zustellfehler"
        elif "auto-replied" in kopf or re.search(r"abwesen|urlaub|out of office|nicht im büro", t):
            reaktion = "abwesend"
        elif u["art"] == "automatisch":
            reaktion = "eingangsbestaetigung"
        elif re.search(r"\b(leider|nicht möglich|absagen|klappt nicht|schaffe ich nicht)\b", t):
            reaktion = "absage"
        elif regeln.enthaelt_frage(text):
            reaktion = "rueckfrage"
        elif re.search(r"\b(passt|gerne|gern|klappt|machen wir|zugesagt|einverstanden|ja,)\b", t):
            reaktion = "zusage"
        else:
            reaktion = "info"
        am_zug = "ich" if reaktion == "rueckfrage" else "andere" if reaktion in ("abwesend", "eingangsbestaetigung") else "niemand"
        antwort = {"beantwortet": "nein" if reaktion in ("abwesend", "zustellfehler", "eingangsbestaetigung") else "ja",
                   "reaktion": reaktion, "am_zug": am_zug}
    alles = " ".join([u["titel"]] + [n["text"] for n in u["nachrichten"]]).lower()
    thema = None if u["art"] == "rundschreiben" else next((k for k, mu in _REGEL_VORGAENGE.items() if re.search(mu, alles)), None)
    kurz = regeln.kurzfassung(letzte.get("betreff") or u["titel"], text, u["kanal"], "eingehend", u["art"])["text"]
    return {"k": u["id"], "kurz": kurz, "einschaetzung": einsch,
            "wichtig": einsch in ("wartet_auf_dich", "antwort", "meldung_handeln"),
            "kern": {"frage_an_mich": regeln.enthaelt_frage(text) and u["art"] in ("direkt", "gruppe"),
                     "bitte_an_mich": bool(_BITTE.search(text)) and u["art"] in ("direkt", "gruppe"),
                     "frist": frist.isoformat() if frist else None, "termin": termin},
            "antwort": antwort, "thema": thema, "belege": [letzte["nr"]]}


def _fakten(kurz: str, fakten) -> float:
    if not fakten:
        return 1.0
    t = (kurz or "").casefold()
    return sum(1 for gruppe in fakten if any(v.casefold() in t for v in gruppe)) / len(fakten)


def _termin_gleich(soll, ist) -> bool:
    if not soll or not ist:
        return not soll and not ist
    return str(ist)[:len(soll)] == soll if "T" in soll else str(ist)[:10] == soll[:10]


def _beleg_nr(x):
    s = str(x).lstrip("n")
    return int(s) if s.isdigit() else None


def guete(antworten: dict, daten: list) -> dict:
    """Kennzahlen einer Spalte; antworten: k -> Antwort (fehlende zählen als falsch)."""
    z = defaultdict(lambda: [0, 0])

    def zaehle(name, ok):
        z[name][0] += 1 if ok else 0
        z[name][1] += 1

    kurz_laenge, belege_gut = [], 0
    for u in daten:
        g, a = u["gold"], antworten.get(u["id"]) or {}
        k, gk = a.get("kern") or {}, g["kern"]
        zaehle("Einschätzung", a.get("einschaetzung") == g["einschaetzung"])
        zaehle("Wichtig", bool(a.get("wichtig")) == bool(g["wichtig"]))
        will = gk["frage_an_mich"] or gk["bitte_an_mich"]
        zaehle("Will etwas von dir", bool(k.get("frage_an_mich") or k.get("bitte_an_mich")) == will)
        zaehle("Frist", (k.get("frist") or None) == gk["frist"] if gk["frist"] else not k.get("frist"))
        zaehle("Termin", _termin_gleich(gk["termin"], k.get("termin")))
        if g.get("antwort"):
            aa = a.get("antwort") or {}
            zaehle("Antwort: Reaktion", aa.get("reaktion") == g["antwort"]["reaktion"])
            zaehle("Antwort: beantwortet", aa.get("beantwortet") == g["antwort"]["beantwortet"])
            zaehle("Antwort: am Zug", aa.get("am_zug") == g["antwort"]["am_zug"])
        if g.get("thema") in BEKANNT:
            zaehle("Vorgang (bekannt oder keiner)", a.get("thema") == g.get("thema"))
        z["_fakten"][0] += _fakten(a.get("kurz", ""), g.get("fakten"))
        z["_fakten"][1] += 1
        if a.get("kurz"):
            kurz_laenge.append(len(a["kurz"]))
        nrs = {n["nr"] for n in u["nachrichten"]}
        b = [_beleg_nr(x) for x in (a.get("belege") or [])]
        belege_gut += 1 if b and all(x in nrs for x in b) else 0
    neu = [u for u in daten if u["gold"].get("thema") not in BEKANNT or str((antworten.get(u["id"]) or {}).get("thema") or "").startswith("neu:")]
    soll, ist = set(), set()
    for x, y in combinations(neu, 2):
        if x["gold"].get("thema") not in BEKANNT and x["gold"].get("thema") == y["gold"].get("thema"):
            soll.add((x["id"], y["id"]))
        tx, ty = (antworten.get(x["id"]) or {}).get("thema"), (antworten.get(y["id"]) or {}).get("thema")
        if tx and tx == ty and str(tx).startswith("neu:"):
            ist.add((x["id"], y["id"]))
    p = len(soll & ist) / len(ist) if ist else 0.0
    r = len(soll & ist) / len(soll) if soll else 0.0
    out = {name: f"{w[0]}/{w[1]}" for name, w in z.items() if not name.startswith("_")}
    out["Kurzfassung: Kernangaben enthalten"] = f"{round(100 * z['_fakten'][0] / max(z['_fakten'][1], 1))} %"
    out["Kurzfassung: Länge (Zeichen, Mittel)"] = round(sum(kurz_laenge) / len(kurz_laenge)) if kurz_laenge else 0
    out["Neue Vorgänge gebündelt (F1)"] = round(2 * p * r / (p + r), 2) if p + r else 0.0
    out["Belege gültig"] = f"{belege_gut}/{len(daten)}"
    return out


def _token(l) -> int:
    return l["eingabe"] + l["ausgabe"] + l["cache_schreiben"] + l["cache_lesen"]


def ausgeben() -> None:
    daten = korpus()
    nach_id = {u["id"]: u for u in daten}
    m = json.loads(ERGEBNIS.read_text(encoding="utf-8"))
    zeilen = ["# Messung #287 (erfundener Tag, %d Unterhaltungen, %d Nachrichten)" % (len(daten), sum(len(u["nachrichten"]) for u in daten)), ""]
    laeufe = m.get("stapel", {}).get("laeufe", {})
    gruppen = defaultdict(list)
    for name, l in laeufe.items():
        gruppen["/".join(name.split("/")[:2])].append(l)
    zeilen += ["## Verbrauch", "",
               "| Lauf | Läufe | gelungen | Unterhaltungen | Nachrichten | Token gesamt | davon Ausgabe | Token je Nachricht | USD je Nachricht (gerechnet) | Sekunden je Lauf |",
               "|---|---|---|---|---|---|---|---|---|---|"]
    for name, ls in sorted(gruppen.items()):
        tok = sum(_token(l) for l in ls)
        nach = sum(l["nachrichten"] for l in ls)
        zeilen.append(f"| {name} | {len(ls)} | {sum(1 for l in ls if l['ok'])} | {sum(len(l['unterhaltungen']) for l in ls)} | {nach} | {tok} | "
                      f"{sum(l['ausgabe'] for l in ls)} | {round(tok / max(nach, 1))} | {sum(l['kosten_usd'] for l in ls) / max(nach, 1):.4f} | "
                      f"{round(sum(l['dauer_s'] for l in ls) / len(ls))} |")
    for name, l in m.items():
        if name.startswith("konnektor/"):
            nach = sum(len(nach_id[k]["nachrichten"]) for k in l["unterhaltungen"])
            zeilen.append(f"| {name} | 1 | {int(l['ok'])} | {len(l['unterhaltungen'])} | {nach} | {_token(l)} | {l['ausgabe']} | "
                          f"{round(_token(l) / max(nach, 1))} | {l['kosten_usd'] / max(nach, 1):.4f} | {round(l['dauer_s'])} |")
    s = m.get("stapel", {})
    zeilen += ["", f"Abo-Auslastung vor und nach dem Stapel-Messlauf (ganzes Konto, andere Sitzungen laufen mit): {s.get('grenzen_vorher')} → {s.get('grenzen_nachher')}", ""]
    ergebnisse = {"Regeln": guete({u["id"]: regel_spalte(u) for u in daten}, daten)}
    for name, ls in sorted(gruppen.items()):
        antworten = {a["k"]: a for l in ls for a in l["antworten"] if isinstance(a, dict) and a.get("k")}
        ergebnisse[name] = guete(antworten, [nach_id[k] for l in ls for k in l["unterhaltungen"]])
    zeilen += ["## Güte gegen die Soll-Angaben", "", "| Merkmal | " + " | ".join(ergebnisse) + " |", "|---|" + "---|" * len(ergebnisse)]
    for mk in ergebnisse["Regeln"]:
        zeilen.append(f"| {mk} | " + " | ".join(str(e.get(mk, "–")) for e in ergebnisse.values()) + " |")
    text = "\n".join(zeilen) + "\n"
    (ERGEBNIS.parent / "messung.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    ausgeben()
