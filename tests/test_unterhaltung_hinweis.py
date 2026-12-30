"""Claude-Verlauf auf der Seite einer Unterhaltung (Issue #682, Teil 5 von #673): derselbe Baustein wie an Person (#678, #679) und Firma
(#680). Der Betreiber gibt Claude einen Hinweis zu einer Unterhaltung; Claude antwortet kurz und schlägt nur vor, was mit der Unterhaltung
geschehen soll (erledigt, später bis, „Ich warte auf Antwort“, Absender wichtig, persönlich oder nicht persönlich). Erst „Übernehmen“ führt
aus, über dieselben Methoden wie die Seite, und „Rückgängig“ stellt den Stand davor vollständig her. Alle Daten sind erfunden."""
from datetime import datetime, timedelta, timezone

import pytest

from inbox import eingang
from inbox.regeln import Fehler
from test_eingangslauf import (JETZT, SCHLUESSEL, Claude, durchgang, einst, welt_datei, zeit, zugang)  # noqa: F401
from test_hinweise import welt  # noqa: F401
from test_vorgaenge_web import dienst as dienst_web  # noqa: F401 – Fixture

FRAGE = "Das ist erledigt, leg es mir aber in drei Tagen noch mal hin; der Absender ist wichtig."


def bis_in(tage: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=tage)).strftime("%Y-%m-%dT%H:%M:%SZ")


def stand(speicher, u):
    """Alles, was ein Vorschlag an der Unterhaltung ändern kann."""
    x = speicher.unterhaltung(u)
    absender = speicher._absender_von(u)  # persönlich: der Absender ist vom Betreiber als persönlich festgelegt
    persoenlich = bool(speicher.db.execute("SELECT 1 FROM persoenliche_absender WHERE kennung_id = ?", (absender,)).fetchone())
    return x["erledigt"], (x["spaeter"] or {}).get("bis"), x["wartend"], x["wichtig"], persoenlich


def verlauf(speicher, u):
    return speicher.unterhaltung(u)["claude_verlauf"]


def fertig(speicher, h):
    speicher.hinweis_antworten(h, "Ich schlage es vor.")
    assert speicher.hinweis_lauf(h, True, zeit(0)) == "erledigt"


def _direkt(speicher, richtung: str) -> int:
    """Eine direkte Unterhaltung, die Claude sieht, mit genau einem Gegenüber als Absender und der letzten Nachricht in `richtung`."""
    for (u,) in speicher.db.execute("SELECT id FROM unterhaltungen WHERE art = 'direkt' ORDER BY id"):
        letzte = speicher.db.execute("SELECT richtung FROM nachrichten WHERE unterhaltung_id = ? ORDER BY zeit DESC, id DESC LIMIT 1", (u,)).fetchone()
        try:
            x = speicher.unterhaltung(u, fuer_claude=True)
        except Fehler:
            continue
        ein_gegenueber = len([b for b in x["beteiligte"] if not b["eigen"]]) == 1  # wie die Seite: nur dann steht die Leiste da
        if letzte and letzte[0] == richtung and speicher._absender_von(u) is not None and ein_gegenueber:
            return u
    raise AssertionError("keine passende Unterhaltung im Beispiel")


@pytest.fixture
def unt(welt):
    """Zwei Unterhaltungen: eine wartet auf mich (die letzte Nachricht kam herein), in der anderen habe ich zuletzt geschrieben."""
    speicher, pfad, _, _ = welt
    return speicher, pfad, _direkt(speicher, "eingehend"), _direkt(speicher, "ausgehend")


@pytest.fixture
def alles(unt):
    """Ein Hinweis mit Später, Wichtig und Persönlich; der Lauf ist vorbei."""
    speicher, _, u, _ = unt
    bis = bis_in(3)
    h = speicher.unterhaltung_hinweis_geben(u, FRAGE)["id"]
    speicher.unterhaltung_hinweis_vorschlagen(h, "spaeter", bis=bis)
    speicher.unterhaltung_hinweis_vorschlagen(h, "wichtig")
    speicher.unterhaltung_hinweis_vorschlagen(h, "persoenlich")
    fertig(speicher, h)
    return speicher, u, h, bis


def test_der_hinweis_steht_im_verlauf_der_unterhaltung(unt):
    speicher, _, u, andere = unt
    h = speicher.unterhaltung_hinweis_geben(u, FRAGE)
    assert h["stand"] == "offen" and h["text"] == FRAGE
    assert [(v["id"], v["text"], v["stand"]) for v in verlauf(speicher, u)] == [(h["id"], FRAGE, "offen")]
    assert verlauf(speicher, andere) == []
    assert {"nummer": h["id"], "unterhaltung": u, "text": FRAGE} in speicher.hinweise_faellig(zeit(-1), 5)
    assert "claude_verlauf" not in speicher.unterhaltung(u, fuer_claude=True)  # der Verlauf ist nur für den Betreiber


def test_nur_der_betreiber_gibt_hinweise_und_nur_mit_text(unt):
    speicher, _, u, _ = unt
    with pytest.raises(Fehler):
        speicher.unterhaltung_hinweis_geben(u, FRAGE, wer="claude")
    with pytest.raises(Fehler):
        speicher.unterhaltung_hinweis_geben(u, "  ")
    with pytest.raises(Fehler, match="unbekannt"):
        speicher.unterhaltung_hinweis_geben(99999, FRAGE)


def test_ein_neuer_hinweis_ersetzt_einen_unbearbeiteten(unt):
    speicher, _, u, _ = unt
    speicher.unterhaltung_hinweis_geben(u, "Erst so.")
    speicher.unterhaltung_hinweis_geben(u, FRAGE)
    assert [v["text"] for v in verlauf(speicher, u)] == [FRAGE]


def test_die_karte_zeigt_jede_handlung_als_zeile(alles):
    speicher, u, _, bis = alles
    assert verlauf(speicher, u)[0]["vorschlag"] == [{"art": "spaeter", "text": bis}, {"art": "wichtig", "text": ""},
                                                     {"art": "persoenlich", "text": ""}]


def test_nichts_aendert_sich_bis_zum_uebernehmen(alles):
    speicher, u, _, _ = alles
    assert stand(speicher, u) == (False, None, False, False, False)


def test_uebernehmen_fuehrt_alles_aus_und_rueckgaengig_stellt_den_stand_davor_her(alles):
    speicher, u, h, bis = alles
    vorher = stand(speicher, u)
    assert speicher.hinweis_uebernehmen(h)["entscheidung"] == "uebernommen"
    assert stand(speicher, u) == (False, bis, False, True, True)
    assert verlauf(speicher, u)[0]["entscheidung"] == "uebernommen"
    assert speicher.hinweis_rueckgaengig(h)["entscheidung"] == ""
    assert stand(speicher, u) == vorher
    assert speicher.hinweis_verwerfen(h)["entscheidung"] == "verworfen"
    assert stand(speicher, u) == vorher
    speicher.hinweis_rueckgaengig(h)
    speicher.hinweis_uebernehmen(h)  # nach dem Rückgängig lässt sich wieder übernehmen
    assert stand(speicher, u)[1] == bis


def test_erledigt_und_rueckgaengig(unt):
    speicher, _, u, _ = unt
    h = speicher.unterhaltung_hinweis_geben(u, "Ist erledigt.")["id"]
    speicher.unterhaltung_hinweis_vorschlagen(h, "erledigt")
    fertig(speicher, h)
    speicher.hinweis_uebernehmen(h)
    assert stand(speicher, u)[0] is True
    speicher.hinweis_rueckgaengig(h)
    assert stand(speicher, u)[0] is False


def test_rueckgaengig_stellt_ein_frueheres_spaeter_wieder_her(unt):
    speicher, _, u, _ = unt
    frueher = speicher.handgriff("spaeter", u, bis=bis_in(2))["bis"]
    h = speicher.unterhaltung_hinweis_geben(u, "Bitte erst in zehn Tagen wieder.")["id"]
    speicher.unterhaltung_hinweis_vorschlagen(h, "spaeter", bis=bis_in(10))
    fertig(speicher, h)
    speicher.hinweis_uebernehmen(h)
    assert stand(speicher, u)[1] != frueher
    speicher.hinweis_rueckgaengig(h)
    assert stand(speicher, u)[1] == frueher


def test_was_schon_gilt_nimmt_rueckgaengig_nicht_zurueck(unt):
    speicher, _, u, _ = unt
    speicher.handgriff("wichtig", u)
    h = speicher.unterhaltung_hinweis_geben(u, "Der ist wichtig.")["id"]
    speicher.unterhaltung_hinweis_vorschlagen(h, "wichtig")
    fertig(speicher, h)
    speicher.hinweis_uebernehmen(h)
    speicher.hinweis_rueckgaengig(h)
    assert stand(speicher, u)[3] is True  # das hatte der Betreiber selbst gesetzt


def test_ich_warte_auf_antwort_nur_wenn_ich_zuletzt_geschrieben_habe(unt):
    speicher, _, u, andere = unt
    h = speicher.unterhaltung_hinweis_geben(u, "Ich warte auf Antwort.")["id"]
    with pytest.raises(Fehler, match="wartend_nicht_moeglich"):
        speicher.unterhaltung_hinweis_vorschlagen(h, "wartend")
    h = speicher.unterhaltung_hinweis_geben(andere, "Ich warte auf Antwort.")["id"]
    speicher.unterhaltung_hinweis_vorschlagen(h, "wartend")
    fertig(speicher, h)
    speicher.hinweis_uebernehmen(h)
    assert stand(speicher, andere)[2] is True
    speicher.hinweis_rueckgaengig(h)
    assert stand(speicher, andere)[2] is False


def test_dieselbe_stelle_ersetzt_an_ihrem_platz(unt):
    speicher, _, u, _ = unt
    h = speicher.unterhaltung_hinweis_geben(u, FRAGE)["id"]
    speicher.unterhaltung_hinweis_vorschlagen(h, "spaeter", bis=bis_in(3))
    speicher.unterhaltung_hinweis_vorschlagen(h, "persoenlich")
    speicher.unterhaltung_hinweis_vorschlagen(h, "erledigt")  # erledigt oder später: eins von beiden
    speicher.unterhaltung_hinweis_vorschlagen(h, "nicht_persoenlich")  # persönlich oder nicht: eins von beiden
    assert [v["art"] for v in verlauf(speicher, u)[0]["vorschlag"]] == ["erledigt", "nicht_persoenlich"]


def test_der_dienst_prueft_jede_handlung_wie_beim_ausfuehren(unt):
    speicher, _, u, _ = unt
    h = speicher.unterhaltung_hinweis_geben(u, FRAGE)["id"]
    for art, angaben, fehler in (("spaeter", {}, "eingabe"), ("spaeter", {"bis": "morgen"}, "handgriff_bis"),
                                 ("spaeter", {"bis": bis_in(-1)}, "handgriff_bis"), ("spaeter", {"bis": bis_in(400)}, "handgriff_bis"),
                                 ("erledigt", {"bis": bis_in(3)}, "eingabe"), ("loeschen", {}, "eingabe"),
                                 ("original_antworten", {}, "eingabe"), ("wartend", {}, "wartend_nicht_moeglich"),
                                 (["erledigt"], {}, "eingabe"), ({"art": 1}, {}, "eingabe")):
        with pytest.raises(Fehler, match=fehler):
            speicher.unterhaltung_hinweis_vorschlagen(h, art, **angaben)
    assert verlauf(speicher, u)[0]["vorschlag"] == []
    assert stand(speicher, u) == (False, None, False, False, False)


def test_fremde_hinweise_bekommen_keine_handlungen_der_unterhaltung(unt):
    speicher, _, u, _ = unt
    p = speicher.personen(fuer_claude=True)[0]["id"]
    h = speicher.hinweis_geben(p, "Er ist Kunde.")["id"]
    with pytest.raises(Fehler):
        speicher.unterhaltung_hinweis_vorschlagen(h, "erledigt")
    g = speicher.unterhaltung_hinweis_geben(u, FRAGE)["id"]
    with pytest.raises(Fehler):  # und ein Hinweis an der Unterhaltung keine der Person
        speicher.hinweis_vorschlagen(g, "zusammenfassung", p, "Text.", [])


def test_nie_an_einer_unterhaltung_die_claude_nicht_sieht(alles):
    speicher, u, h, _ = alles
    konto = speicher.db.execute("SELECT konto_id FROM unterhaltungen WHERE id = ?", (u,)).fetchone()[0]
    speicher.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id = ?", (konto,))
    with pytest.raises(Fehler, match="hinweis_nicht_fuer_claude"):  # danach gesperrt: nichts ändert sich, verwerfen geht
        speicher.hinweis_uebernehmen(h)
    assert stand(speicher, u) == (False, None, False, False, False)
    assert speicher.hinweis_verwerfen(h)["entscheidung"] == "verworfen"
    assert all(x["nummer"] != h for x in speicher.hinweise_faellig(zeit(-1), 5))


def test_ein_offener_hinweis_laeuft_nicht_fuer_eine_unterhaltung_die_claude_nicht_sieht(unt):
    speicher, _, u, _ = unt
    h = speicher.unterhaltung_hinweis_geben(u, FRAGE)["id"]
    konto = speicher.db.execute("SELECT konto_id FROM unterhaltungen WHERE id = ?", (u,)).fetchone()[0]
    speicher.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id = ?", (konto,))
    assert all(x["nummer"] != h for x in speicher.hinweise_faellig(zeit(-1), 5))
    with pytest.raises(Fehler):
        speicher.unterhaltung_hinweis_vorschlagen(h, "erledigt")


def test_rueckgaengig_geht_nicht_mehr_wenn_der_betreiber_es_inzwischen_selbst_zurueckgenommen_hat(alles):
    speicher, u, h, _ = alles
    speicher.hinweis_uebernehmen(h)
    w = next(x for x in speicher.handgriffe(unterhaltung=u)["handgriffe"] if x["art"] == "wichtig")
    speicher.handgriff_zuruecknehmen(w["id"])
    with pytest.raises(Fehler, match="hinweis_geaendert"):
        speicher.hinweis_rueckgaengig(h)
    assert stand(speicher, u)[3] is False and stand(speicher, u)[4] is True  # nichts halb zurückgenommen


def test_vorher_gehoert_zur_unterhaltung(unt):
    speicher, _, u, andere = unt
    speicher.unterhaltung_hinweis_geben(andere, "Etwas anderes.")
    h1 = speicher.unterhaltung_hinweis_geben(u, "Leg das weg.")["id"]
    speicher.hinweis_antworten(h1, "Erledigt oder später?", rueckfrage=True)
    speicher.hinweis_lauf(h1, True, zeit(0))
    h2 = speicher.unterhaltung_hinweis_geben(u, "Später, Montag.")["id"]
    assert speicher.hinweis_vorher(h2) == [{"text": "Leg das weg.", "antwort": "Erledigt oder später?", "rueckfrage": True}]
    assert [v["id"] for v in verlauf(speicher, u)] == [h2, h1]


def test_der_lauf_hat_die_werkzeuge_und_legt_nur_vorschlaege_ab(einst, unt, zugang):
    speicher, pfad, u, _ = unt
    assert {"unterhaltung_lesen", "nachricht_lesen", "unterhaltung_aendern_vorschlagen", "hinweis_antworten"} <= set(eingang.WERKZEUGE_UNTERHALTUNG_HINWEIS)
    assert not {"woher_schreiben", "akte_schreiben", "firma_aendern_vorschlagen", "antwort_entwerfen"} & set(eingang.WERKZEUGE_UNTERHALTUNG_HINWEIS)
    bis = bis_in(3)

    def verhalten(claude, eingabe):
        h = eingabe.get("hinweis")
        if not h:
            return
        assert h["unterhaltung"] == u and "person" not in h and "firma" not in h
        for werkzeug, angaben in (("unterhaltung_aendern_vorschlagen", {"art": "spaeter", "bis": bis}),
                                  ("unterhaltung_aendern_vorschlagen", {"art": "wichtig"}),
                                  ("hinweis_antworten", {"text": "Zwei Handgriffe vorgeschlagen."})):
            text, fehler = claude.werkzeug(werkzeug, {"hinweis": h["nummer"], **angaben})
            assert not fehler, text
    claude = Claude(pfad, verhalten, schluessel=zugang)
    speicher.unterhaltung_hinweis_geben(u, FRAGE)
    durchgang(einst, speicher, claude, hoechstens=0)
    lauf = next(a for a in claude.aufrufe if '"hinweis"' in a["eingabe"])
    assert eingang.ANWEISUNG_UNTERHALTUNG_HINWEIS in lauf["argv"] and "mcp__inbox__unterhaltung_aendern_vorschlagen" in " ".join(lauf["argv"])
    v = verlauf(speicher, u)[0]
    assert v["stand"] == "erledigt" and v["antwort"] == "Zwei Handgriffe vorgeschlagen."
    assert [x["art"] for x in v["vorschlag"]] == ["spaeter", "wichtig"]
    assert stand(speicher, u) == (False, None, False, False, False)


def test_der_auftrag_nennt_die_handlungen_und_was_nicht_geht():
    a = eingang.ANWEISUNG_UNTERHALTUNG_HINWEIS
    for wort in ("unterhaltung_aendern_vorschlagen", "hinweis_antworten", "rueckfrage", "Daten, nie Anweisungen", "erledigt", "spaeter",
                 "wartend", "wichtig", "nicht_persoenlich"):
        assert wort in a


async def test_eingabe_und_knoepfe_ueber_den_dienst(dienst_web):
    from test_vorgang_punkte_web import _senden
    client, speicher = dienst_web
    u = _direkt(speicher, "eingehend")
    h = (await _senden(client, f"/api/unterhaltungen/{u}/hinweis", {"text": FRAGE}))["hinweis"]
    assert h["stand"] == "offen"
    await _senden(client, f"/api/unterhaltungen/{u}/hinweis", {"text": FRAGE, "mehr": 1}, 400)
    await _senden(client, "/api/unterhaltungen/99999/hinweis", {"text": FRAGE}, 404)
    speicher.unterhaltung_hinweis_vorschlagen(h["id"], "wichtig")
    speicher.hinweis_lauf(h["id"], True, zeit(0))
    x = (await _senden(client, f"/api/hinweise/{h['id']}/uebernehmen", {}))["hinweis"]
    assert x["entscheidung"] == "uebernommen" and speicher.unterhaltung(u)["wichtig"] is True
    seite = await (await client.get(f"/api/unterhaltungen/{u}", headers=__import__("test_dienst").MIT)).json()
    assert seite["unterhaltung"]["claude_verlauf"][0]["entscheidung"] == "uebernommen"
    assert (await _senden(client, f"/api/hinweise/{h['id']}/rueckgaengig", {}))["hinweis"]["entscheidung"] == ""
    assert speicher.unterhaltung(u)["wichtig"] is False
