"""Einschätzung liest den ganzen Vorgang mit (#417, Schritt 1 von Epic #426).

Erfundener Fall (Beispielmonat, tests/beispiel.py): Eine andere Person fragt in ihrer Unterhaltung nach, der Betreiber antwortet
in einer Unterhaltung von Jonas Albrecht (WhatsApp); beides gehört zum Vorgang „Dachstuhl Lindenhof“.
"""
import pytest

from inbox import eingang, konnektor, texte

from test_eingangslauf import JETZT_S, neue_nachricht, zeit
from test_personenverlauf import _faeden

GUT = {"kurzfassung": "Die Rückfrage ist beantwortet.", "einschaetzung": "zur_kenntnis", "wichtig": False, "grund": "Antwort ging per WhatsApp raus"}


@pytest.fixture
def fall(monat):
    """(Speicher, Nummern, Verlauf von Jonas, Unterhaltung der anderen Person, Vorgang)."""
    speicher, nummern = monat
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = ?", (zeit(10),))
    f = _faeden(speicher)
    eigene = set(f.values())
    anderer = next(u["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]
                   if u["id"] not in eigene and u["art"] == "direkt"
                   and any(m["richtung"] == "eingehend" for m in speicher.nachrichten(u["id"], anzahl=200, fuer_claude=True)["nachrichten"]))
    frage = next(m["id"] for m in speicher.nachrichten(anderer, anzahl=200, fuer_claude=True)["nachrichten"] if m["richtung"] == "eingehend")
    antwort = next(m["id"] for m in speicher.nachrichten(f["whatsapp"], anzahl=200, fuer_claude=True)["nachrichten"])
    vorgang = speicher.vorgang_anlegen("Dachstuhl Lindenhof", [frage, antwort], anlass="Angebot und Rückfrage")
    return speicher, nummern, f, anderer, vorgang, antwort


def _offen(speicher):
    return [o["unterhaltung"] for o in speicher.bewertung_offen(JETZT_S, anzahl=500)]


def test_lesen_zeigt_stand_und_juengste_auszuege_des_vorgangs(fall):
    speicher, _, f, anderer, vorgang, antwort = fall
    for sprache in ("de", "en"):
        text, geliefert = konnektor.bewertung_lesen(speicher, {"unterhaltung": anderer}, sprache)
        assert texte.text(sprache, "konnektor.bewertung.vorgang", name="Dachstuhl Lindenhof", nummern=str(f["whatsapp"])) in text
        assert texte.text(sprache, "konnektor.nachricht", nummer=antwort) in text  # die Antwort des Betreibers in der anderen Unterhaltung
        assert antwort in geliefert["nachrichten"] and f["whatsapp"] in geliefert["unterhaltungen"]


def test_ohne_vorgang_bleibt_lesen_wie_bisher(fall):
    speicher, _, f, _, _, _ = fall
    ohne = next(u["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]
                if u["id"] not in f.values() and u["id"] != fall[3])
    text, _ = konnektor.bewertung_lesen(speicher, {"unterhaltung": ohne}, "de")
    assert "Vorgang „Dachstuhl Lindenhof“: weitere Unterhaltungen" not in text  # nur der Vorschlag zum Zuordnen (#418) nennt den Vorgang


def test_ausgenommener_vorgang_bleibt_fuer_claude_unsichtbar(fall):
    speicher, _, f, anderer, _, antwort = fall
    speicher.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id = (SELECT konto_id FROM unterhaltungen WHERE id = ?)", (f["whatsapp"],))
    text, geliefert = konnektor.bewertung_lesen(speicher, {"unterhaltung": anderer}, "de")
    assert "Dachstuhl Lindenhof" not in text and antwort not in geliefert["nachrichten"]


def test_beleg_aus_dem_vorgang_gilt_und_bewertung_kennt_den_vorgang(fall):
    speicher, _, f, anderer, _, antwort = fall
    frage = speicher.nachrichten(anderer, anzahl=200, fuer_claude=True)["nachrichten"][0]["id"]
    b = speicher.bewertung_setzen(anderer, GUT, [frage, antwort])
    assert antwort in b["belege"]
    assert speicher.bewertung_aktuell(anderer) and speicher.bewertung_aktuell(f["whatsapp"]) is False  # die andere hat noch keine eigene


def test_neue_nachricht_im_vorgang_macht_die_andere_unterhaltung_neu_faellig(fall):
    speicher, nummern, f, anderer, _, antwort = fall
    frage = speicher.nachrichten(anderer, anzahl=200, fuer_claude=True)["nachrichten"][0]["id"]
    speicher.bewertung_setzen(anderer, GUT, [frage, antwort])
    speicher.bewertung_setzen(f["whatsapp"], GUT, [antwort])
    assert speicher.bewertung_aktuell(anderer) and speicher.bewertung_aktuell(f["whatsapp"])
    assert anderer not in _offen(speicher)
    neue_nachricht(speicher, nummern, f["whatsapp"], zeit(10))  # eine neue Nachricht in einer Unterhaltung des Vorgangs
    assert not speicher.bewertung_aktuell(anderer)  # die Bewertung der anderen Person ist veraltet
    assert speicher.unterhaltung(anderer)["bewertung"] is None
    assert anderer in _offen(speicher)  # und wieder in der Warteschlange
    assert sum(1 for u in _offen(speicher) if u in f.values()) == 1  # der Verlauf von Jonas steht dort weiter nur einmal


def test_nachricht_ausserhalb_des_vorgangs_aendert_nichts(fall):
    speicher, nummern, f, anderer, _, antwort = fall
    frage = speicher.nachrichten(anderer, anzahl=200, fuer_claude=True)["nachrichten"][0]["id"]
    speicher.bewertung_setzen(anderer, GUT, [frage, antwort])
    fremd = next(u["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]
                 if u["id"] not in f.values() and u["id"] != anderer and u["art"] == "direkt"
                 and any(m["richtung"] == "eingehend" for m in speicher.nachrichten(u["id"], anzahl=200, fuer_claude=True)["nachrichten"]))
    neue_nachricht(speicher, nummern, fremd, zeit(10))
    assert speicher.bewertung_aktuell(anderer)


def test_antwort_des_betreibers_im_vorgang_macht_neu_faellig(fall):
    speicher, nummern, f, anderer, _, antwort = fall
    frage = speicher.nachrichten(anderer, anzahl=200, fuer_claude=True)["nachrichten"][0]["id"]
    speicher.bewertung_setzen(anderer, GUT, [frage, antwort])
    assert speicher.bewertung_aktuell(anderer) and anderer not in _offen(speicher)
    speicher.db.execute("INSERT INTO nachrichten (konto_id, unterhaltung_id, quelle_kennung, zeit, richtung, absender_id, text, aufgenommen)"
                        " SELECT konto_id, unterhaltung_id, 'antwort-neu', zeit, 'ausgehend', absender_id, 'Erledigt.', aufgenommen FROM nachrichten WHERE id = ?", (antwort,))
    assert not speicher.bewertung_aktuell(anderer) and anderer in _offen(speicher)


def test_vorgang_nachtraeglich_ueber_alte_nachrichten_haelt_die_bewertung_nicht_dauerhaft_veraltet(fall):
    speicher, _, f, anderer, vorgang, antwort = fall
    frage = speicher.nachrichten(anderer, anzahl=200, fuer_claude=True)["nachrichten"][0]["id"]
    speicher.db.execute("DELETE FROM vorgang_belege")
    speicher.bewertung_setzen(anderer, GUT, [frage])
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = '2020-01-01T00:00:00Z'")  # alles weit vor dem Rückblick
    speicher.db.execute("INSERT INTO vorgang_belege (vorgang_id, nachricht_id) VALUES (?, ?), (?, ?)", (vorgang["id"], frage, vorgang["id"], antwort))
    assert speicher.bewertung_aktuell(anderer) or anderer in _offen(speicher)  # veraltet heißt: wieder in der Warteschlange, nie dauerhaft draußen


def test_fehlversuche_zaehlen_auch_fuer_vorgangs_kandidaten(fall):
    speicher, nummern, f, anderer, _, antwort = fall
    frage = speicher.nachrichten(anderer, anzahl=200, fuer_claude=True)["nachrichten"][0]["id"]
    speicher.bewertung_setzen(anderer, GUT, [frage, antwort])
    neue_nachricht(speicher, nummern, f["whatsapp"], zeit(10))
    speicher.bewertung_versuch(anderer, False, JETZT_S)
    (o,) = [x for x in speicher.bewertung_offen("2026-12-24T11:00:00Z", anzahl=500) if x["unterhaltung"] == anderer]
    assert o["versuche"] == 1
    assert speicher.bewertung_wiederholungen("2026-12-24T11:00:00Z") >= 1


def test_beleg_aus_fremder_unterhaltung_gilt_weiter_nicht(fall):
    from inbox.regeln import Fehler
    speicher, _, f, anderer, _, _ = fall
    fremd = next(m["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]
                 if u["id"] not in (*f.values(), anderer) for m in speicher.nachrichten(u["id"], anzahl=200, fuer_claude=True)["nachrichten"])
    with pytest.raises(Fehler):
        speicher.bewertung_setzen(anderer, GUT, [fremd])


def test_die_anweisung_nennt_den_vorgang():
    assert "Vorgang" in eingang.ANWEISUNG and "bewertung_lesen" in eingang.ANWEISUNG
    assert "in einem anderen Kanal" in eingang.ANWEISUNG and "im selben Vorgang" in eingang.ANWEISUNG
