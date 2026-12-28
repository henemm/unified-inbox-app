"""Änderungsnotizen der Web-App (#441, PWA-27): Jede Version der Hülle hat einen Eintrag in einfacher Sprache, Deutsch und
Englisch; die Notizen liegen im Vorrat der Version (/aenderungen.json). Ohne Browser. Alle Daten sind erfunden."""
import json
import re
from datetime import date

import pytest

from inbox import aenderungen, seiten, texte
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from passkey import ADRESSE
from test_dienst import SCHLUESSEL

# Wörter, die der Betreiber nicht versteht oder die Mechanik statt Nutzen nennen (Klartext, CLAUDE.md).
TECHNIK = re.compile(r"\b(commit|pull request|merge|branch|hash|cache|service worker|deploy|api|json|ci|pr|pwa|test|tests|code)\b", re.I)
SATZ_MAX = 140


@pytest.fixture
async def dienst(aiohttp_client, monat):
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), monat[0]))


def test_zur_aktuellen_huelle_gibt_es_einen_eintrag():
    """Ändert sich eine Datei der Hülle, muss oben ein neuer Eintrag stehen und HUELLENSTAND neu gesetzt sein."""
    assert aenderungen.HUELLENSTAND == seiten.huellenstand(), (
        "Die Hülle hat sich geändert: oben in inbox/aenderungen.py einen neuen Eintrag (nr + 1, Datum, Satz auf Deutsch und "
        f"Englisch) schreiben und HUELLENSTAND = \"{seiten.huellenstand()}\" setzen (python -m inbox.aenderungen).")


def test_eintraege_sind_wohlgeformt():
    nummern = [e["nr"] for e in aenderungen.EINTRAEGE]
    assert nummern == sorted(set(nummern), reverse=True) and nummern[-1] >= 1, nummern  # neueste zuerst, lückenlos eindeutig
    for e in aenderungen.EINTRAEGE:
        date.fromisoformat(e["datum"])
        for sprache in ("de", "en"):
            f = e[sprache]
            assert f["satz"].strip() and len(f["satz"]) <= SATZ_MAX, (e["nr"], sprache, len(f["satz"]))
            assert len(f["punkte"]) <= 4 and all(p.strip() and len(p) <= 200 for p in f["punkte"]), (e["nr"], sprache)
            assert not TECHNIK.search(" ".join([f["satz"], *f["punkte"]])), (e["nr"], sprache, TECHNIK.search(f["satz"]))
        assert len(e["de"]["punkte"]) == len(e["en"]["punkte"]), e["nr"]
    assert not all(e.get("intern") for e in aenderungen.EINTRAEGE)


def test_neue_texte_in_beiden_sprachen():
    for k in ("titel", "mehr", "weniger", "mehrere", "weitere", "aelter", "laeuft"):
        for sprache in ("de", "en"):
            assert texte.KATALOGE[sprache]["web.neu." + k].strip(), (k, sprache)
    assert "{n}" in texte.KATALOGE["de"]["web.neu.mehrere"] and "{n}" in texte.KATALOGE["en"]["web.neu.weitere"]


async def test_notizen_im_vorrat_der_version(dienst):
    assert seiten.AENDERUNGEN in seiten.HUELLE
    antwort = await dienst.get("/aenderungen.json")
    assert antwort.status == 200 and antwort.headers["Content-Type"].startswith("application/json")
    assert await antwort.json() == json.loads(aenderungen.als_json())
    worker = await (await dienst.get("/sw.js")).text()
    assert '"/aenderungen.json"' in worker and '"/aenderungen.js"' in worker  # im Vorrat des Workers


async def test_neue_notiz_ergibt_neue_version(aiohttp_client, monat, monkeypatch):
    """Die Notizen gehören zur Hülle: Ändert sich nur ein Satz, ändert sich die Version (sonst käme kein Hinweis)."""
    async def version():
        d = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), monat[0]))
        return re.search(r"const VERSION = '(\w+)'", await (await d.get("/sw.js")).text()).group(1)
    vorher = await version()
    neu = ({**aenderungen.EINTRAEGE[0], "nr": 99},) + aenderungen.EINTRAEGE
    monkeypatch.setattr(aenderungen, "EINTRAEGE", neu)
    assert await version() != vorher
