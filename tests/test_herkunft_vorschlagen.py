"""Paket 6f: Claude vermutet die Herkunft eines Termins, mit Beleg. Alle Daten sind erfunden."""
import re

import pytest

from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler

SCHLUESSEL = "beispiel-schluessel-fuer-tests"


def fehler(code):
    return pytest.raises(Fehler, match=f"^{code}$")


def mail(nr, kennung="", betreff="Frage zum Hoffest"):
    return {"kennung": f"<v{nr}@lindenhof.example>", "unterhaltung": {"kennung": f"v{nr}", "titel": betreff, "art": "direkt"},
            "zeit": "2026-11-05T09:00:00+01:00", "von": {"art": "mail", "wert": "ida.sommer@lindenhof.example", "name": "Ida Sommer"},
            "an": [{"art": "mail", "wert": "robin@keller.example"}], "betreff": betreff, "text": "Wir treffen uns am Samstag.",
            "termin_kennung": kennung}


@pytest.fixture
def welt(speicher):
    """Ein Postfach, ein verborgenes Postfach, ein Kalender, ein Termin „Hoffest“ und zwei Nachrichten ohne Einladung."""
    s = speicher
    post = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-a", "bezeichnung": "Mail A"})["id"]
    heimlich = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-b", "bezeichnung": "Mail B", "nicht_fuer_claude": True})["id"]
    kalender = s.konto_anlegen({"kanal": "kalender", "kurzname": "kal-a", "bezeichnung": "Kalender A"})["id"]
    termin = s.termin_aufnehmen(kalender, {"kennung": "hoffest-1", "titel": "Hoffest", "beginn": "2026-11-20T15:00:00+01:00"})["termin"]
    n1 = s.rohnachricht_aufnehmen(post, mail(1))["nachricht"]
    n2 = s.rohnachricht_aufnehmen(post, mail(2))["nachricht"]
    versteckt = s.rohnachricht_aufnehmen(heimlich, mail(3, betreff="Geheimes Hoffest"))["nachricht"]
    return s, post, termin, n1, n2, versteckt


def termin_von(s, nummer, fuer_claude=False):
    return next(t for t in s.termine(fuer_claude=fuer_claude) if t["id"] == nummer)


def test_vorschlag_steht_als_vermutet_mit_beleg_da(welt):
    s, _, termin, n1, n2, _ = welt
    x = s.herkunft_vorschlagen(termin, [n1, n2])
    assert [h["nachricht"] for h in x["herkunft"]] == [n1, n2] and all(h["neu"] for h in x["herkunft"])
    t = termin_von(s, termin, True)
    assert t["herkunft_stufe"] == "vermutet" and [(h["stufe"], h["wer"]) for h in t["herkunft"]] == [("vermutet", "claude")] * 2
    assert s.db.execute("SELECT COUNT(*) FROM verlauf WHERE gegenstand = 'termin' AND art = 'herkunft_vermutet'").fetchone()[0] == 2


def test_ohne_gueltigen_beleg_wird_abgelehnt_und_nichts_gespeichert(welt):
    s, _, termin, n1, _, versteckt = welt
    stand = s.stand()
    with fehler("beleg_fehlt"):
        s.herkunft_vorschlagen(termin, [])
    for schlecht in (99999, versteckt, True, "x"):
        with fehler("beleg_unbekannt"):
            s.herkunft_vorschlagen(termin, [n1, schlecht])  # ein schlechter Beleg verwirft den ganzen Vorschlag
    with fehler("unbekannt"):
        s.herkunft_vorschlagen(99999, [n1])
    with fehler("eingabe"):
        s.herkunft_vorschlagen(termin, [n1], wer="ich")
    assert s.stand() == stand and not termin_von(s, termin)["herkunft"]


def test_vorschlag_ueberschreibt_nie_sicheres_bestaetigtes_oder_verworfenes(welt):
    s, post, termin, n1, n2, _ = welt
    sicher = s.rohnachricht_aufnehmen(post, mail(4, kennung="hoffest-1"))["nachricht"]
    x = s.herkunft_vorschlagen(termin, [sicher, n1, n2])
    assert [h["neu"] for h in x["herkunft"]] == [False, True, True]
    assert x["herkunft"][0]["stufe"] == "sicher"
    ids = {h["nachricht"]: h["id"] for h in x["herkunft"]}
    s.herkunft_entscheiden(ids[n1], True)
    s.herkunft_entscheiden(ids[n2], False)
    y = s.herkunft_vorschlagen(termin, [sicher, n1, n2])
    assert [(h["stufe"], h["neu"]) for h in y["herkunft"]] == [("sicher", False), ("bestaetigt", False), ("verworfen", False)]
    stufen = {h["nachricht"]["id"]: h["stufe"] for h in termin_von(s, termin)["herkunft"]}
    assert stufen == {sicher: "sicher", n1: "bestaetigt"}  # Verworfenes bleibt ausgeblendet


def test_zweiter_gleicher_vorschlag_aendert_nichts(welt):
    s, _, termin, n1, _, _ = welt
    s.herkunft_vorschlagen(termin, [n1])
    stand = s.stand()
    assert not s.herkunft_vorschlagen(termin, [n1])["herkunft"][0]["neu"]
    assert s.stand() == stand


def test_vermutete_herkunft_laesst_sich_bestaetigen_und_verwerfen(welt):
    s, _, termin, n1, n2, _ = welt
    a, b = (h["id"] for h in s.herkunft_vorschlagen(termin, [n1, n2])["herkunft"])
    assert s.herkunft_entscheiden(a, True)["stufe"] == "bestaetigt"
    assert s.herkunft_entscheiden(b, False)["stufe"] == "verworfen"
    assert termin_von(s, termin)["herkunft_stufe"] == "bestaetigt"


def test_verborgener_termin_und_verborgener_beleg_verraten_nichts(welt):
    s, _, termin, n1, _, versteckt = welt
    heimlich = s.konto_anlegen({"kanal": "kalender", "kurzname": "kal-b", "bezeichnung": "Kalender B", "nicht_fuer_claude": True})["id"]
    geheim = s.termin_aufnehmen(heimlich, {"kennung": "geheim-1", "titel": "Geheimtermin", "beginn": "2026-11-21T10:00:00+01:00"})["termin"]
    with fehler("unbekannt"):
        s.herkunft_vorschlagen(geheim, [n1])
    with fehler("beleg_unbekannt"):  # gleiche Antwort wie bei einer Nummer, die es nicht gibt
        s.herkunft_vorschlagen(termin, [versteckt])
    # Der Betreiber (nicht Claude) sieht eine sichere Herkunft aus dem verborgenen Konto, Claude nicht.
    s.db.execute("INSERT INTO herkunft (termin_id, nachricht_id, stufe, grundlage, wer, am) VALUES (?, ?, 'sicher', 'einladung', 'dienst', '2026-11-06T08:00:00Z')",
                 (termin, versteckt))
    assert termin_von(s, termin, True)["herkunft"] == [] and termin_von(s, termin, True)["herkunft_stufe"] == "unbekannt"


# ---- über den Konnektor ---------------------------------------------------------------------------------------------

@pytest.fixture
async def dienst(aiohttp_client, welt):
    s = welt[0]
    nummer, schluessel = s.zugang_anlegen("schluessel", "Claude Code am iMac")
    client = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), s))
    return client, schluessel


async def aufruf(dienst, name, eingaben, **koepfe):
    client, schluessel = dienst
    antwort = await client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": eingaben}},
                                headers={"Authorization": "Bearer " + schluessel, **koepfe})
    ergebnis = (await antwort.json())["result"]
    return "\n".join(t["text"] for t in ergebnis["content"]), bool(ergebnis["isError"])


async def test_werkzeug_steht_in_der_liste_ohne_senden_oder_loeschen(dienst):
    client, schluessel = dienst
    antwort = await client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, headers={"Authorization": "Bearer " + schluessel})
    namen = [w["name"] for w in (await antwort.json())["result"]["tools"]]
    assert "herkunft_vorschlagen" in namen
    assert not [n for n in namen if "herkunft" in n and n != "herkunft_vorschlagen"]  # bestätigen und verwerfen gibt es nur in der Web-App


async def test_werkzeug_schlaegt_vor_und_termine_lesen_zeigt_die_herkunft(dienst, welt):
    s, _, termin, n1, n2, _ = welt
    text, f = await aufruf(dienst, "herkunft_vorschlagen", {"termin": termin, "belege": [n1, n2]})
    assert not f, text
    assert termin_von(s, termin)["herkunft_stufe"] == "vermutet"
    text, f = await aufruf(dienst, "termine_lesen", {"von": "2026-11-01", "bis": "2026-11-30"})
    assert not f
    assert "vermutet" in text and f"{n1}, {n2}" in text
    for sprache, wort in (("de", "Herkunft"), ("en", "Origin")):
        text, _ = await aufruf(dienst, "termine_lesen", {"von": "2026-11-01", "bis": "2026-11-30"}, **{"Accept-Language": sprache})
        assert wort in text


async def test_werkzeug_ohne_beleg_und_mit_verborgenem_beleg_lehnt_ab_ohne_zu_verraten(dienst, welt):
    s, _, termin, n1, _, versteckt = welt
    stand = s.stand()
    text, f = await aufruf(dienst, "herkunft_vorschlagen", {"termin": termin})
    assert f
    text, f = await aufruf(dienst, "herkunft_vorschlagen", {"termin": termin, "belege": []})
    assert f
    verborgen, f = await aufruf(dienst, "herkunft_vorschlagen", {"termin": termin, "belege": [versteckt]})
    unbekannt, g = await aufruf(dienst, "herkunft_vorschlagen", {"termin": termin, "belege": [99999]})
    assert f and g and verborgen == unbekannt
    assert not re.search(r"Geheim|Mail B", verborgen)
    assert s.stand() == stand


async def test_termine_lesen_nennt_keinen_beleg_aus_verborgener_unterhaltung(dienst, welt):
    s, _, termin, n1, _, versteckt = welt
    s.db.execute("INSERT INTO herkunft (termin_id, nachricht_id, stufe, grundlage, wer, am) VALUES (?, ?, 'sicher', 'einladung', 'dienst', '2026-11-06T08:00:00Z')",
                 (termin, versteckt))
    text, f = await aufruf(dienst, "termine_lesen", {"von": "2026-11-01", "bis": "2026-11-30"})
    assert not f and str(versteckt) not in re.sub(r"Termin \d+", "", text) and "sicher" not in text
