"""Lange Nachrichten in der Mitteilung zusammengefasst (#732, Teil 2): kurz sofort, lang nach Claude oder nach der Geduld als
Textanfang; nie für „Nicht für Claude“, keine doppelt, keine verloren. Alles erfunden."""
import asyncio
import json
import sqlite3
from datetime import timedelta
from pathlib import Path

import beispiel
import pytest
from inbox import kurz, mitteilungen
from inbox.mitteilungen import Mitteilungen
from test_mitteilungen_b import ADRESSE, bewerten, nachricht, nur, nutzlasten, sender, uhr, welt  # noqa: F401 – Fixtures

LANG = "Wir müssen noch über das Gerüst am Lindenhof sprechen. " * 8
KURZFASSUNG = "Jonas will über das Gerüst sprechen."


@pytest.fixture
def lage(welt, uhr):
    speicher, nummern, mt, abo = welt
    anstoesse = []
    mt.anstossen = lambda: anstoesse.append(1)
    speicher.bewertung_lauf_vermerken("2026-12-01T00:00:00Z")  # der Eingangslauf ist eingerichtet
    nur(speicher, "nachricht", "wichtig")
    return speicher, nummern, mt, abo, anstoesse


def claude(antwort=KURZFASSUNG, gesehen=None, code=0):
    def ausfuehren(argumente, eingabe, umgebung, ordner, zeit):
        if gesehen is not None:
            gesehen.append((argumente, eingabe))
        return code, json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": antwort})
    return ausfuehren


class Einst:
    claude_befehl, daten = "claude", ":memory:"


async def test_kurze_nachricht_geht_sofort(lage, sender, uhr):
    speicher, nummern, mt, abo, anstoesse = lage
    await mt.pruefen()
    nachricht(speicher, nummern, uhr, text="Bis morgen")
    await mt.pruefen()
    assert len(nutzlasten(sender, abo)) == 1 and not anstoesse


async def test_lange_nachricht_wartet_und_kommt_zusammengefasst_genau_einmal(lage, sender, uhr):
    speicher, nummern, mt, abo, anstoesse = lage
    await mt.pruefen()
    nachricht(speicher, nummern, uhr, text=LANG)
    await mt.pruefen()
    assert sender.anfragen == [] and anstoesse == [1]
    gesehen = []
    kurz.abarbeiten(Einst(), speicher, ausfuehren=claude(gesehen=gesehen))
    argumente, eingabe = gesehen[0]
    assert argumente[argumente.index("--tools") + 1] == "" and "--allowedTools" not in argumente
    assert "Gerüst" in eingabe and "Gerüst" not in " ".join(argumente)
    await mt.pruefen()
    await mt.pruefen()
    assert [n["text"] for n in nutzlasten(sender, abo)] == [KURZFASSUNG]
    assert speicher.kurz_offen() == []


@pytest.mark.parametrize("scheitert", [False, True])
async def test_zu_spaet_oder_gescheitert_kommt_der_textanfang(lage, sender, uhr, scheitert):
    speicher, nummern, mt, abo, _ = lage
    await mt.pruefen()
    nachricht(speicher, nummern, uhr, text=LANG)
    await mt.pruefen()
    if scheitert:
        kurz.abarbeiten(Einst(), speicher, ausfuehren=claude(code=1))
    else:
        uhr.jetzt = uhr() + kurz.GEDULD + timedelta(seconds=1)
    await mt.pruefen()
    await mt.pruefen()
    (n,) = nutzlasten(sender, abo)
    assert "Gerüst am Lindenhof" in n["text"]


async def test_nicht_fuer_claude_wird_nie_zusammengefasst(lage, sender, uhr):
    speicher, nummern, mt, abo, anstoesse = lage
    speicher.db.execute("UPDATE konten SET nicht_fuer_claude = 1")
    await mt.pruefen()
    nachricht(speicher, nummern, uhr, text=LANG)
    await mt.pruefen()
    assert len(sender.anfragen) == 1 and not anstoesse and speicher.kurz_offen() == []


async def test_ohne_eingangslauf_wird_nicht_gewartet(welt, sender, uhr):
    speicher, nummern, mt, _ = welt
    mt.anstossen = lambda: None
    nur(speicher, "nachricht")
    await mt.pruefen()
    nachricht(speicher, nummern, uhr, text=LANG)
    await mt.pruefen()
    assert len(sender.anfragen) == 1


async def test_wartendes_und_neues_derselben_unterhaltung_kommt_als_eines(lage, sender, uhr):
    speicher, nummern, mt, abo, _ = lage
    await mt.pruefen()
    nachricht(speicher, nummern, uhr, faden="b-kurz", text=LANG)
    await mt.pruefen()
    nachricht(speicher, nummern, uhr, faden="b-kurz", text="Und bis Freitag")
    await mt.pruefen()
    (n,) = nutzlasten(sender, abo)
    assert n["zahl"] == 2 and n["text"].endswith("Und bis Freitag")


async def test_einschaetzung_waehrend_des_wartens_ersetzt_und_verdoppelt_nicht(lage, sender, uhr):
    speicher, nummern, mt, abo, _ = lage
    await mt.pruefen()
    neu = nachricht(speicher, nummern, uhr, text=LANG)
    await mt.pruefen()
    bewerten(speicher, neu, True)
    await mt.pruefen()
    await mt.pruefen()
    assert [(n["anlass"], n["text"]) for n in nutzlasten(sender, abo)] == [("wichtig", "Eine Rückfrage zum Angebot.")]


async def test_wartendes_uebersteht_einen_neustart(lage, sender, uhr):
    speicher, nummern, mt, abo, _ = lage
    await mt.pruefen()
    nachricht(speicher, nummern, uhr, text=LANG)
    await mt.pruefen()
    uhr.jetzt = uhr() + kurz.GEDULD
    neu = Mitteilungen(speicher, ADRESSE, sender=sender, uhr=uhr)
    await neu.pruefen()
    assert len(sender.anfragen) == 1


async def test_wichtig_aus_laesst_die_wartende_nachricht_nicht_verschwinden(lage, sender, uhr):
    speicher, nummern, mt, abo, _ = lage
    nur(speicher, "nachricht")
    await mt.pruefen()
    neu = nachricht(speicher, nummern, uhr, text=LANG)
    await mt.pruefen()
    bewerten(speicher, neu, True)
    await mt.pruefen()
    uhr.jetzt = uhr() + kurz.GEDULD
    await mt.pruefen()
    assert [n["anlass"] for n in nutzlasten(sender, abo)] == ["nachricht"]


async def test_fehler_beim_anstossen_haelt_keine_mitteilung_auf(lage, sender, uhr):
    speicher, nummern, mt, abo, _ = lage

    def kaputt():
        raise PermissionError("erfunden")

    mt.anstossen = kaputt
    await mt.pruefen()
    nachricht(speicher, nummern, uhr, text=LANG)
    await mt.pruefen()
    uhr.jetzt = uhr() + kurz.GEDULD
    await mt.pruefen()
    assert len(sender.anfragen) == 1


async def test_waechter_ueberlebt_eine_gesperrte_datenbank(lage, monkeypatch):
    speicher, _, mt, _, _ = lage
    takte = []

    def gesperrt():
        raise sqlite3.OperationalError("database is locked")

    async def schlafen(sekunden):
        takte.append(sekunden)
        if len(takte) == 2:
            raise asyncio.CancelledError

    monkeypatch.setattr(speicher, "mitteilung_merker", gesperrt)
    monkeypatch.setattr(mitteilungen.asyncio, "sleep", schlafen)
    with pytest.raises(asyncio.CancelledError):
        await mt.waechter()
    assert len(takte) == 2


async def test_claude_sieht_bei_mail_weder_zitat_noch_signatur(lage, sender, uhr):
    speicher, nummern, mt, *_ = lage
    await mt.pruefen()
    nachricht(speicher, nummern, uhr, text=LANG + "\n\nViele Grüße\nJonas Dachs\n\n> Altes Zitat vom Kran")
    await mt.pruefen()
    gesehen = []
    kurz.abarbeiten(Einst(), speicher, ausfuehren=claude(gesehen=gesehen))
    eingabe = gesehen[0][1]
    assert "Gerüst" in eingabe and "Kran" not in eingabe and "Grüße" not in eingabe


def test_die_marke_ist_vor_dem_lauf_weg():
    """Scheitert der Lauf früh, startet inbox-kurz.path sonst endlos neu."""
    betrieb = Path(__file__).resolve().parent.parent / "betrieb"
    dienst = (betrieb / "inbox-kurz.service").read_text(encoding="utf-8")
    assert "ExecStartPre=-/bin/rm -f <ORDNER>/daten/kurz.anstoss" in dienst
    assert all("StartLimitIntervalSec=0" not in (betrieb / f"inbox-kurz.{a}").read_text(encoding="utf-8")
               for a in ("path", "service"))


async def test_ohne_angemeldetes_geraet_wird_claude_nicht_gefragt(lage, sender, uhr):
    speicher, nummern, mt, _, anstoesse = lage
    speicher.db.execute("DELETE FROM push_abos")
    await mt.pruefen()
    nachricht(speicher, nummern, uhr, text=LANG)
    await mt.pruefen()
    assert not anstoesse and speicher.kurz_offen() == []


async def test_waehrend_des_laufs_ausgenommenes_geht_nicht_mehr_an_claude(lage, sender, uhr):
    speicher, nummern, mt, *_ = lage
    await mt.pruefen()
    for _ in range(7):
        nachricht(speicher, nummern, uhr, text=LANG)
    await mt.pruefen()
    gesehen, ablegen = [], speicher.kurz_ablegen

    def ausnehmen(nummer, text):
        ablegen(nummer, text)
        speicher.db.execute("UPDATE konten SET nicht_fuer_claude = 1")

    speicher.kurz_ablegen = ausnehmen
    kurz.abarbeiten(Einst(), speicher, ausfuehren=claude(gesehen=gesehen))
    assert len(gesehen) == 3 and speicher.kurz_offen() == []
