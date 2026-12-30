"""Lange Nachrichten in der Mitteilung zusammengefasst (#732, Teil 2): kurz sofort, lang nach Claude oder nach der Geduld als
Textanfang; nie für „Nicht für Claude“, keine doppelt, keine verloren. Alles erfunden."""
import json
from datetime import timedelta

import beispiel
import pytest
from inbox import kurz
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
