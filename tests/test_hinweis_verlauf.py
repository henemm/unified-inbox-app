"""Claude-Verlauf an der Person (Issue #678, Teil 1 von #673): Claude antwortet kurz auf einen Hinweis, kann zurückfragen, der Betreiber
antwortet im selben Verlauf, und der Lauf startet sofort nach der Eingabe. Was Claude eintragen will, ist nur ein Vorschlag, bis der
Betreiber übernimmt; „Rückgängig“ stellt den Stand davor her. Alle Daten sind erfunden."""
import json

import pytest

from inbox import eingang
from inbox.regeln import Fehler
from test_eingangslauf import (JETZT, SCHLUESSEL, Claude, durchgang, einst, welt_datei, zeit, zugang)  # noqa: F401
from test_hinweise import nur_hinweis, welt  # noqa: F401
from test_vorgaenge_web import dienst as dienst_web  # noqa: F401 – Fixture

FRAGE = "Ergänze, dass wir zusammen im Chor singen."
RUECKFRAGE = "In welchem Chor seid ihr? Dann trage ich es ins Woher ein."
ANTWORT = "Im Kammerchor Musterstadt."


def antwortet(*schritte):
    """Je Lauf ein Schritt: Liste von (werkzeug, angaben); `hinweis` und `person` (wo das Werkzeug sie kennt) setzt die Attrappe selbst ein."""
    schritte = list(schritte)

    def verhalten(claude, eingabe):
        h = eingabe.get("hinweis")
        if not h or not schritte:
            return
        for werkzeug, angaben in schritte.pop(0):
            extra = {"hinweis": h["nummer"], **({"person": h["person"]} if werkzeug not in ("hinweis_antworten", "zusammenfuehren_vorschlagen") else {})}
            text, fehler = claude.werkzeug(werkzeug, {**extra, **angaben})
            assert not fehler, text
    return verhalten


def test_antwort_mit_rueckfrage_und_folgeantwort_im_selben_verlauf(einst, welt, zugang):
    speicher, pfad, p, _ = welt
    claude = Claude(pfad, antwortet([("hinweis_antworten", {"text": RUECKFRAGE, "rueckfrage": True})],
                                    [("woher_schreiben", {"text": "Ihr singt zusammen im Kammerchor Musterstadt.", "belege": []}),
                                     ("hinweis_antworten", {"text": "Im Woher eingetragen."})]), schluessel=zugang)
    erster = speicher.hinweis_geben(p, FRAGE)
    durchgang(einst, speicher, claude, hoechstens=0)
    (v,) = speicher.person(p)["claude_verlauf"]
    assert (v["id"], v["text"], v["antwort"], v["rueckfrage"], v["stand"]) == (erster["id"], FRAGE, RUECKFRAGE, True, "erledigt")
    assert v["antwort_am"] and v["geaendert"] == []

    zweiter = speicher.hinweis_geben(p, ANTWORT)
    durchgang(einst, speicher, claude, hoechstens=0)
    eingabe = json.loads(nur_hinweis(claude)[-1]["eingabe"])
    assert eingabe["vorher"] == [{"text": FRAGE, "antwort": RUECKFRAGE, "rueckfrage": True}]  # Claude versteht die Antwort
    neu, alt = speicher.person(p)["claude_verlauf"]  # neueste zuerst, die Rückfrage bleibt stehen
    assert (neu["id"], neu["antwort"], neu["rueckfrage"], neu["geaendert"]) == (zweiter["id"], "Im Woher eingetragen.", False, [])
    assert neu["vorschlag"] == [{"art": "woher", "text": "Ihr singt zusammen im Kammerchor Musterstadt."}] and neu["entscheidung"] == ""
    assert alt["id"] == erster["id"] and alt["vorschlag"] == []
    assert speicher.person(p)["woher"]["text"] is None  # erst „Übernehmen“ ändert etwas
    speicher.hinweis_uebernehmen(zweiter["id"])
    assert speicher.person(p)["woher"]["text"] == "Ihr singt zusammen im Kammerchor Musterstadt."


def test_antwort_ohne_aenderung_ist_erledigt_nicht_nicht_eingearbeitet(einst, welt, zugang):
    speicher, pfad, p, _ = welt
    speicher.hinweis_geben(p, "Ordne sie der Firma Beispiel GmbH zu.")
    claude = Claude(pfad, antwortet([("hinweis_antworten", {"text": "Firmen zuordnen kann ich noch nicht."})]), schluessel=zugang)
    durchgang(einst, speicher, claude, hoechstens=0)
    (v,) = speicher.person(p)["claude_verlauf"]
    assert (v["stand"], v["antwort"], v["rueckfrage"]) == ("erledigt", "Firmen zuordnen kann ich noch nicht.", False)
    assert speicher.person(p, fuer_claude=True).get("claude_verlauf") is None  # Claude sieht den Verlauf nur über den Lauf


def test_ohne_antwort_bleibt_es_bei_nicht_eingearbeitet(einst, welt, zugang):
    speicher, pfad, p, _ = welt
    speicher.hinweis_geben(p, FRAGE)
    durchgang(einst, speicher, Claude(pfad, schluessel=zugang), hoechstens=0)
    assert speicher.person(p)["claude_verlauf"][0]["stand"] == "nicht_eingearbeitet"


def test_antwort_nur_einmal_nur_auf_offene_und_nur_mit_text(welt):
    speicher, _, p, _ = welt
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    for text, rueckfrage in (("", False), ("x" * 501, False), ("Gut.", "ja")):
        with pytest.raises(Fehler):
            speicher.hinweis_antworten(h, text, rueckfrage)
    speicher.hinweis_antworten(h, "Gut.")
    with pytest.raises(Fehler, match="antwort_schon"):
        speicher.hinweis_antworten(h, "Noch einmal.")
    andere = speicher.hinweis_geben(p, "neu")["id"]
    speicher.hinweis_lauf(andere, True, zeit(0))  # lief durch, ohne zu antworten: nicht mehr offen
    with pytest.raises(Fehler, match="eingabe"):
        speicher.hinweis_antworten(andere, "Zu spät.")


def test_beantworteter_hinweis_faellt_bei_neuer_eingabe_nicht_weg(welt):
    speicher, _, p, _ = welt
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    speicher.hinweis_antworten(h, RUECKFRAGE, True)  # mitten im Lauf: noch offen, aber schon beantwortet
    speicher.hinweis_geben(p, ANTWORT)
    assert [v["text"] for v in speicher.person(p)["claude_verlauf"]] == [ANTWORT, FRAGE]
    assert speicher.hinweis_zuruecknehmen(h) == {"zurueckgenommen": False}


def test_ein_hinweis_laeuft_nur_einmal_auch_bei_zwei_laeufen(welt):
    speicher, _, p, _ = welt
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    assert speicher.hinweis_vormerken(h, zeit(0)) is True
    assert speicher.hinweis_vormerken(h, zeit(0)) is False  # der andere Lauf hat ihn schon


def test_eingabe_ueber_die_seite_stoesst_den_lauf_sofort_an(einst, welt, zugang):
    speicher, pfad, p, _ = welt
    marke = eingang.anstossdatei(einst)
    assert not marke.exists()
    eingang.anstossen(einst)
    assert marke.exists()
    speicher.hinweis_geben(p, FRAGE)
    claude = Claude(pfad, antwortet([("hinweis_antworten", {"text": "Im Woher fehlt der Chor noch, ich frage nach."})]), schluessel=zugang)
    eingang.hinweise_sofort(einst, SCHLUESSEL, speicher, ausfuehren=claude, jetzt=JETZT)
    assert not marke.exists() and len(nur_hinweis(claude)) == 1
    assert speicher.person(p)["claude_verlauf"][0]["stand"] == "erledigt"
    eingang.hinweise_sofort(einst, SCHLUESSEL, speicher, ausfuehren=claude, jetzt=JETZT)  # nichts mehr offen: kein Lauf
    assert len(nur_hinweis(claude)) == 1


def test_anstossen_nur_mit_datenbankdatei(tmp_path):
    from inbox.einstellungen import Einstellungen
    einst_ = Einstellungen(daten=str(tmp_path / "inbox.sqlite"))
    eingang.anstossen(einst_)
    assert (tmp_path / "hinweis.anstoss").exists()
    eingang.anstossen(Einstellungen(daten=":memory:"))  # ohne Datei: nichts


def test_auftrag_verlangt_eine_antwort_und_sagt_was_noch_nicht_geht():
    assert "hinweis_antworten" in eingang.WERKZEUGE_HINWEIS
    assert "hinweis_antworten" in eingang.ANWEISUNG_HINWEIS and "noch nicht kannst" in eingang.ANWEISUNG_HINWEIS
    assert "rueckfrage" in eingang.ANWEISUNG_HINWEIS and "„vorher“" in eingang.ANWEISUNG_HINWEIS
    assert "gilt noch nicht" in eingang.ANWEISUNG_HINWEIS and "nicht wiederholen" in eingang.ANWEISUNG_HINWEIS  # nur Vorschlag (#678)


def test_frueheres_geht_nicht_an_claude_wenn_die_person_nicht_fuer_claude_ist(welt):
    speicher, _, p, _ = welt
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    speicher.hinweis_antworten(h, RUECKFRAGE, True)
    zweiter = speicher.hinweis_geben(p, ANTWORT)["id"]
    assert speicher.hinweis_vorher(zweiter) != []
    speicher.person_aendern(p, {"nicht_fuer_claude": True})
    assert speicher.hinweis_vorher(zweiter) == []


# ---- Vorschlag statt Schreiben: Übernehmen, Verwerfen, Rückgängig (#678) -----------------------------------------------

WOHER_ALT = "Ihr plant den Büroumzug."
WOHER_NEU = "Ihr singt zusammen im Kammerchor Musterstadt."


def vorschlag(speicher, p, n, *, akte=True):
    """Ein Hinweis, zu dem Claude Woher (ersetzt den alten) und Akte (neue Fassung) vorgeschlagen hat; der Lauf ist vorbei."""
    speicher.woher_schreiben(p, WOHER_ALT, [n])
    if akte:
        speicher.akte_schreiben("person", p, "## Wer ist das\nAlt.", [n])
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    speicher.hinweis_vorschlagen(h, "woher", p, WOHER_NEU, [])
    if akte:
        speicher.hinweis_vorschlagen(h, "akte", p, "## Wer ist das\nAlt.\nSingt im Chor (von dir).", [])
    speicher.hinweis_antworten(h, "Ich schlage Woher und Akte vor.")
    assert speicher.hinweis_lauf(h, True, zeit(0), p) == "erledigt"
    return h


def zustand(speicher, p):
    person = speicher.person(p)
    akte = speicher.person_akte_seite(p)["akte"]
    return person["woher"]["text"], akte and akte["text"], [v["entscheidung"] for v in person["claude_verlauf"]]


def test_vorschlag_aendert_nichts_bis_zum_uebernehmen(welt):
    speicher, _, p, n = welt
    h = vorschlag(speicher, p, n)
    assert zustand(speicher, p) == (WOHER_ALT, "## Wer ist das\nAlt.", [""])
    assert [v["art"] for v in speicher.person(p)["hinweis"]["vorschlag"]] == ["woher", "akte"]
    speicher.hinweis_uebernehmen(h)
    assert zustand(speicher, p) == (WOHER_NEU, "## Wer ist das\nAlt.\nSingt im Chor (von dir).", ["uebernommen"])
    assert speicher.person(p)["hinweis"]["geaendert"] == ["woher", "akte"]
    with pytest.raises(Fehler, match="hinweis_geaendert"):
        speicher.hinweis_uebernehmen(h)  # nur einmal


def test_rueckgaengig_nach_uebernehmen_stellt_den_stand_davor_her(welt):
    speicher, _, p, n = welt
    h = vorschlag(speicher, p, n)
    vorher_belege = [b["id"] for b in speicher.person(p)["woher"]["belege"]]
    speicher.hinweis_uebernehmen(h)
    speicher.hinweis_rueckgaengig(h)
    assert zustand(speicher, p) == (WOHER_ALT, "## Wer ist das\nAlt.", [""])
    assert [b["id"] for b in speicher.person(p)["woher"]["belege"]] == vorher_belege
    assert speicher.person(p)["hinweis"]["geaendert"] == []
    speicher.hinweis_uebernehmen(h)  # der Vorschlag wartet wieder
    assert zustand(speicher, p)[0] == WOHER_NEU


def test_rueckgaengig_ohne_fruehere_akte_nimmt_die_neue_wieder_weg(welt):
    speicher, _, p, n = welt
    speicher.woher_schreiben(p, WOHER_ALT, [n])
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    speicher.hinweis_vorschlagen(h, "akte", p, "Singt im Chor.", [n])
    speicher.hinweis_lauf(h, True, zeit(0), p)
    speicher.hinweis_uebernehmen(h)
    assert speicher.person_akte_seite(p)["akte"]["text"] == "Singt im Chor."
    speicher.hinweis_rueckgaengig(h)
    assert speicher.person_akte_seite(p)["akte"] is None


def test_verwerfen_aendert_nichts_und_laesst_sich_zuruecknehmen(welt):
    speicher, _, p, n = welt
    h = vorschlag(speicher, p, n)
    speicher.hinweis_verwerfen(h)
    assert zustand(speicher, p) == (WOHER_ALT, "## Wer ist das\nAlt.", ["verworfen"])
    with pytest.raises(Fehler, match="hinweis_geaendert"):
        speicher.hinweis_uebernehmen(h)
    speicher.hinweis_rueckgaengig(h)
    assert zustand(speicher, p)[2] == [""]


def test_rueckgaengig_geht_nicht_mehr_wenn_sich_inzwischen_etwas_geaendert_hat(welt):
    speicher, _, p, n = welt
    h = vorschlag(speicher, p, n, akte=False)
    speicher.hinweis_uebernehmen(h)
    speicher.woher_setzen(p, "Selbst geschrieben.")
    with pytest.raises(Fehler, match="hinweis_geaendert"):
        speicher.hinweis_rueckgaengig(h)
    assert zustand(speicher, p)[0] == "Selbst geschrieben." and zustand(speicher, p)[2] == ["uebernommen"]


def test_uebernehmen_lehnt_ab_was_inzwischen_widerspricht(welt):
    speicher, _, p, n = welt
    h = vorschlag(speicher, p, n, akte=False)
    speicher.woher_setzen(p, "Selbst geschrieben.")  # ein Woher des Betreibers ersetzt Claude nie
    with pytest.raises(Fehler, match="schon_da"):
        speicher.hinweis_uebernehmen(h)
    assert zustand(speicher, p) == ("Selbst geschrieben.", None, [""])


def test_nur_der_betreiber_entscheidet_und_erst_nach_dem_lauf(welt):
    speicher, _, p, n = welt
    speicher.woher_schreiben(p, WOHER_ALT, [n])
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    speicher.hinweis_vorschlagen(h, "woher", p, WOHER_NEU, [])
    with pytest.raises(Fehler, match="unbekannt"):
        speicher.hinweis_uebernehmen(h)  # der Lauf ist noch nicht vorbei
    speicher.hinweis_lauf(h, True, zeit(0), p)
    for tun in (speicher.hinweis_uebernehmen, speicher.hinweis_verwerfen, speicher.hinweis_rueckgaengig):
        with pytest.raises(Fehler):
            tun(h, wer="claude")
    with pytest.raises(Fehler):
        speicher.hinweis_vorschlagen(h, "woher", p, WOHER_NEU, [])  # nach dem Lauf schlägt Claude nichts mehr vor
    with pytest.raises(Fehler):
        speicher.hinweis_vorschlagen(h, "notiz", p, "Chor", [])


def test_ein_neuer_vorschlag_derselben_stelle_ersetzt_den_frueheren(welt):
    speicher, _, p, n = welt
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    speicher.hinweis_vorschlagen(h, "zusammenfassung", p, "Erst so.", [])
    speicher.hinweis_vorschlagen(h, "zusammenfassung", p, "Dann so.", [])
    assert speicher.person(p)["hinweis"]["vorschlag"] == [{"art": "zusammenfassung", "text": "Dann so."}]
    assert speicher.person(p)["zusammenfassungen"] == []


async def test_die_knoepfe_ueber_den_dienst(dienst_web):
    from test_vorgang_punkte_web import _senden
    client, speicher = dienst_web
    p = speicher.personen(fuer_claude=True)[0]["id"]
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    speicher.hinweis_vorschlagen(h, "zusammenfassung", p, "Singt im Chor.", [])
    await _senden(client, f"/api/hinweise/{h}/uebernehmen", {}, 404)  # der Lauf ist noch nicht vorbei
    speicher.hinweis_lauf(h, True, zeit(0), p)
    x = (await _senden(client, f"/api/hinweise/{h}/uebernehmen", {}))["hinweis"]
    assert x["entscheidung"] == "uebernommen" and [z["text"] for z in speicher.person(p)["zusammenfassungen"]] == ["Singt im Chor."]
    assert (await _senden(client, f"/api/hinweise/{h}/verwerfen", {}, 409))["fehler"] == "hinweis_geaendert"
    assert (await _senden(client, f"/api/hinweise/{h}/rueckgaengig", {}))["hinweis"]["entscheidung"] == ""
    assert speicher.person(p)["zusammenfassungen"] == []
    assert (await _senden(client, f"/api/hinweise/{h}/verwerfen", {}))["hinweis"]["entscheidung"] == "verworfen"
    await _senden(client, f"/api/hinweise/{h}/verwerfen", {"mehr": 1}, 400)
    await _senden(client, "/api/hinweise/99999/uebernehmen", {}, 404)


def test_rueckgaengig_nimmt_den_vorschlag_an_der_akte_des_betreibers_zurueck(welt):
    speicher, _, p, n = welt
    speicher.akte_schreiben("person", p, "Alt.", [n])
    a = speicher.person_akte_seite(p)["akte"]
    speicher.akte_aendern("person", p, "Meine Fassung.", a["fassung"])  # die Akte ist jetzt die des Betreibers
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    speicher.hinweis_vorschlagen(h, "akte", p, "Meine Fassung.\nSingt im Chor (von dir).", [])
    speicher.hinweis_lauf(h, True, zeit(0), p)
    speicher.hinweis_uebernehmen(h)
    assert speicher.person_akte_seite(p)["akte"]["vorschlag"]  # liegt als Vorschlag an seiner Akte
    speicher.hinweis_rueckgaengig(h)
    assert speicher.person_akte_seite(p)["akte"]["vorschlag"] is None


def test_ein_wartender_vorschlag_geht_beim_zusammenfuehren_mit(welt):
    speicher, _, p, n = welt
    ziel = speicher.personen(fuer_claude=True)[1]["id"]
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    speicher.hinweis_vorschlagen(h, "zusammenfassung", p, "Singt im Chor.", [])
    speicher.hinweis_lauf(h, True, zeit(0), p)
    speicher.personen_zusammenfuehren(ziel, p)
    assert speicher.person(ziel)["hinweis"]["id"] == h
    speicher.hinweis_uebernehmen(h)
    assert [z["text"] for z in speicher.person(ziel)["zusammenfassungen"]] == ["Singt im Chor."]
