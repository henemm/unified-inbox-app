"""Der Eingang (docs/specs/fast/web-app-eingang.md, AC-1 bis AC-5). Alle Daten sind erfunden."""
from datetime import date, timedelta

import pytest

import beispiel
from inbox import texte, texte_de, texte_en
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler
from inbox.speicher import Speicher
from test_dienst import MIT, SCHLUESSEL


def _montag_vor(tage: int) -> str:
    tag = date.today() - timedelta(days=tage)
    return (tag - timedelta(days=tag.weekday())).isoformat()


@pytest.fixture
def heute(speicher):
    """Ein Monat, der bis kurz vor heute reicht, damit „wartet auf dich“ mit der echten Uhr gilt."""
    return speicher, beispiel.anlegen(speicher, _montag_vor(27))


@pytest.fixture
async def dienst(aiohttp_client, heute):
    speicher, _ = heute
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), speicher))


async def lesen(dienst, pfad, status=200):
    antwort = await dienst.get(pfad, headers=MIT)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


async def alle(dienst, abfrage="", anzahl=4):
    """Alle Abschnitte hintereinander: (Unterhaltungen, Zahl der Abschnitte)."""
    liste, marke, abschnitte = [], None, 0
    while True:
        pfad = f"/api/eingang?anzahl={anzahl}{abfrage}" + (f"&vor={marke}" if marke else "")
        antwort = await lesen(dienst, pfad)
        liste += antwort["unterhaltungen"]
        abschnitte += 1
        marke = antwort["weiter"]
        if not marke:
            return liste, abschnitte
        assert abschnitte < 200


async def test_eingang_blaettert_und_deckt_alles_ab(dienst, heute):  # AC-1
    speicher, _ = heute
    liste, abschnitte = await alle(dienst, anzahl=5)
    erwartet = []
    marke = None
    while True:
        a = speicher.unterhaltungen(vor=marke, anzahl=50)
        erwartet += a["unterhaltungen"]
        marke = a["weiter"]
        if not marke:
            break
    assert abschnitte > 1 and len(liste) == len(erwartet)
    assert [u["id"] for u in liste] == [u["id"] for u in erwartet]
    assert len({u["id"] for u in liste}) == len(liste)
    assert all(isinstance(u["wartet_auf_dich"], bool) for u in liste)
    assert [u["letzte_zeit"] for u in liste] == sorted((u["letzte_zeit"] for u in liste), reverse=True)


async def test_filter_einzeln_und_zusammen(dienst):  # AC-2
    alle_, _ = await alle(dienst, anzahl=50)
    direkt, _ = await alle(dienst, "&art=direkt")
    assert direkt and len(direkt) < len(alle_) and {u["art"] for u in direkt} == {"direkt"}
    linkedin, _ = await alle(dienst, "&kanal=linkedin")
    assert linkedin and {u["konto"]["kanal"] for u in linkedin} == {"linkedin"}
    kombi, _ = await alle(dienst, "&kanal=mail&art=direkt&tage=3650")
    assert kombi and all(u["konto"]["kanal"] == "mail" and u["art"] == "direkt" for u in kombi)
    woche, _ = await alle(dienst, "&tage=7")
    monat, _ = await alle(dienst, "&tage=30")
    assert len(woche) <= len(monat) <= len(alle_)
    grenze = (date.today() - timedelta(days=7)).isoformat()
    assert all(u["letzte_zeit"][:10] >= grenze for u in woche)
    for schlecht in ("tage=0", "tage=x", "tage=3651", "wartet=2", "wartet=ja", "kanal=fax", "art=x", "jetzt=2026-01-01",
                     "kanal=mail&kanal=signal", "unbekannt=1"):
        antwort = await lesen(dienst, "/api/eingang?" + schlecht, 400)
        assert antwort["fehler"]


async def test_wartet_filter_blaettert_ohne_luecke(dienst, heute):  # AC-3
    speicher, _ = heute
    ganz, _ = await alle(dienst, "&wartet=1", anzahl=50)
    erwartet = [u["id"] for u in speicher.wartet_auf_mich(anzahl=200)["unterhaltungen"]]
    assert ganz and [u["id"] for u in ganz] == erwartet
    assert all(u["wartet_auf_dich"] for u in ganz)
    klein, abschnitte = await alle(dienst, "&wartet=1", anzahl=1)
    assert [u["id"] for u in klein] == erwartet and abschnitte == len(erwartet)
    gemischt, _ = await alle(dienst, "&wartet=1&kanal=mail&tage=3650")
    assert [u["id"] for u in gemischt] == [u["id"] for u in ganz if u["konto"]["kanal"] == "mail"]


def test_wartet_auf_dich_folgt_der_regel(heute):  # AC-4
    speicher, _ = heute
    wartend = {u["id"] for u in speicher.wartet_auf_mich(anzahl=200)["unterhaltungen"]}
    for u in speicher.eingang(anzahl=200)["unterhaltungen"]:
        assert u["wartet_auf_dich"] == (u["id"] in wartend)
    assert wartend and speicher.eingang(anzahl=200)["unterhaltungen"]
    with pytest.raises(Fehler):
        speicher.eingang(tage=0)
    with pytest.raises(Fehler):
        speicher.eingang(wartet="ja")


def test_kataloge_stimmen_ueberein():  # AC-5
    def schluessel(katalog):
        return {k: sorted(__import__("re").findall(r"\{(\w+)\}", v)) for k, v in katalog.items()
                if k.startswith(("web.eingang.", "web.kanal.", "web.kanalzeichen."))}
    de, en = schluessel(texte_de.TEXTE), schluessel(texte_en.TEXTE)
    assert de == en and "web.eingang.persoenlich" in de and "web.kanal.linkedin" in de and "web.kanalzeichen.mail" in de
    for name in ("persoenlich", "wartet", "alle_kanaele", "zeitraum", "zeichen", "zeitraum_woche",
                 "zeitraum_monat", "mehr", "leer", "ohne_titel"):
        assert texte.text("de", "web.eingang." + name)
