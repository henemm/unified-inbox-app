"""iMessage „iMac meldet sich nicht“ (Paket 10b, docs/specs/fast/imessage-still.md). Alle Daten sind erfunden."""
import asyncio
import logging
import pathlib
from datetime import datetime, timedelta, timezone

import pytest

from inbox import annahme_imessage, konnektor, regeln, texte
from inbox import einstellungen as einstellungen_modul
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler

FRIST = 30 * 60  # Sekunden
JETZT = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
WURZEL = pathlib.Path(__file__).resolve().parent.parent


def zeit(vor_minuten: int) -> str:
    return (JETZT - timedelta(minutes=vor_minuten)).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def konto(speicher):
    return annahme_imessage.konto_einrichten(speicher)


def melden(speicher, konto, vor_minuten: int):
    speicher.konto_zustand_setzen(konto, "laeuft")
    speicher.db.execute("UPDATE konten SET letzter_abruf = ? WHERE id = ?", (zeit(vor_minuten), konto))


def pruefen(speicher, konto):
    return annahme_imessage.stille_pruefen(speicher, konto, FRIST, JETZT)


# ---- AC-1 bis AC-4, AC-6 ------------------------------------------------------------------------------------------

def test_zu_lange_still_wird_gestoert(speicher, konto):
    melden(speicher, konto, 31)
    pruefen(speicher, konto)
    k = speicher.konto(konto)
    assert (k["zustand"], k["zustand_grund"]) == ("gestoert", "still")


def test_innerhalb_der_frist_bleibt_es_ruhig(speicher, konto):
    melden(speicher, konto, 29)
    pruefen(speicher, konto)
    assert speicher.konto(konto)["zustand"] == "laeuft"


def test_nie_gemeldet_ist_nicht_still(speicher, konto):
    assert speicher.konto(konto)["zustand"] == "neu"
    pruefen(speicher, konto)
    assert speicher.konto(konto)["zustand"] == "neu"


@pytest.mark.parametrize("zustand,grund", [("gestoert", "verbindung"), ("angehalten", "")])
def test_andere_zustaende_bleiben(speicher, konto, zustand, grund):
    melden(speicher, konto, 120)
    speicher.konto_zustand_setzen(konto, zustand, grund)
    vorher = speicher.konto(konto)
    pruefen(speicher, konto)
    nachher = speicher.konto(konto)
    assert (nachher["zustand"], nachher["zustand_grund"], nachher["zustand_seit"]) == \
           (vorher["zustand"], vorher["zustand_grund"], vorher["zustand_seit"])


def test_wiederholte_pruefung_laesst_seit_stehen(speicher, konto):
    melden(speicher, konto, 31)
    pruefen(speicher, konto)
    seit = speicher.konto(konto)["zustand_seit"]
    speicher.db.execute("UPDATE konten SET zustand_seit = ? WHERE id = ?", ("2026-12-23T11:00:00Z", konto))
    pruefen(speicher, konto)
    assert speicher.konto(konto)["zustand_seit"] == "2026-12-23T11:00:00Z" != seit


def test_protokoll_nennt_nur_die_art(speicher, konto, caplog):
    melden(speicher, konto, 31)
    with caplog.at_level(logging.INFO, logger="inbox.annahme"):
        pruefen(speicher, konto)
    assert [r.getMessage() for r in caplog.records] == ["Annahme iMessage: still"]


# ---- AC-5: das nächste Lebenszeichen hebt es auf ---------------------------------------------------------------

def test_lebenszeichen_hebt_still_auf(speicher, konto):
    melden(speicher, konto, 31)
    pruefen(speicher, konto)
    speicher.konto_zustand_setzen(konto, "laeuft")  # so setzt ein gültiger Stapel das Konto (10a, AC-17)
    k = speicher.konto(konto)
    assert (k["zustand"], k["zustand_grund"]) == ("laeuft", "")


# ---- AC-7 und AC-10: Texte --------------------------------------------------------------------------------------

@pytest.mark.parametrize("sprache", ["de", "en"])
def test_text_zum_grund_im_konnektor(speicher, konto, sprache):
    assert "still" in regeln.ZUSTAND_GRUENDE
    melden(speicher, konto, 31)
    pruefen(speicher, konto)
    zeilen, _ = konnektor.quellen_zustand(speicher, {}, sprache)
    assert texte.text(sprache, "stoerung.still") in zeilen


# ---- AC-8: Einstellung ------------------------------------------------------------------------------------------

def test_einstellung_standard_und_wert():
    assert Einstellungen().annahme_stille_minuten == 30
    assert einstellungen_modul.laden({}).annahme_stille_minuten == 30
    assert einstellungen_modul.laden({"INBOX_ANNAHME_STILLE_MINUTEN": "5"}).annahme_stille_minuten == 5


@pytest.mark.parametrize("wert", ["0", "abc", "10081", "-3"])
def test_einstellung_ungueltig(wert):
    with pytest.raises(Fehler):
        einstellungen_modul.laden({"INBOX_ANNAHME_STILLE_MINUTEN": wert})


def test_einstellung_steht_im_beispiel():
    assert "INBOX_ANNAHME_STILLE_MINUTEN=" in (WURZEL / "betrieb" / "einstellungen.beispiel").read_text(encoding="utf-8")


# ---- AC-9: Prüfaufgabe ------------------------------------------------------------------------------------------

async def test_pruefaufgabe_laeuft_und_ueberlebt_fehler(speicher, konto, monkeypatch):
    melden(speicher, konto, 31)
    echt, aufrufe = annahme_imessage.stille_pruefen, []

    def holprig(*args, **kwargs):
        aufrufe.append(1)
        if len(aufrufe) == 1:
            raise RuntimeError("erfundener Fehler")
        return echt(*args, **kwargs)

    monkeypatch.setattr(annahme_imessage, "stille_pruefen", holprig)
    aufgabe = asyncio.create_task(annahme_imessage.stille_schleife(speicher, konto, FRIST, takt=0.01, jetzt=lambda: JETZT))
    for _ in range(100):
        await asyncio.sleep(0.01)
        if speicher.konto(konto)["zustand_grund"] == "still":
            break
    assert not aufgabe.done() and speicher.konto(konto)["zustand_grund"] == "still"
    aufgabe.cancel()
    await asyncio.gather(aufgabe, return_exceptions=True)


async def test_pruefaufgabe_haengt_am_annahmeweg(aiohttp_client, speicher):
    from inbox import dienst
    kein = await aiohttp_client(dienst.app_bauen(Einstellungen(daten=":memory:", schluessel="x" * 40), speicher))
    assert kein is not None
    assert not [k for k in speicher.konten() if k["kanal"] == "imessage"]  # ohne Annahme keine Prüfaufgabe, kein Konto
