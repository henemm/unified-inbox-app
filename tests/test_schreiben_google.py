"""Schreibmodul für Parallel-Termine im Google-Kalender (inbox/schreiben_google.py, Teil 1 von #76) gegen einen nachgestellten Dienst.

Die Kennungen AC-… beschreiben das Verhalten aus docs/specs/feature/termin-angaben-google-parallel.md. Alle Termine, Namen und
Schlüssel sind erfunden.
"""
import pytest

from inbox import abruf_kalender, google_kalender, schreiben_google, termin_notiz, texte
from inbox.abruf_mail import Gestoert
from inbox.einstellungen import Kalender
from tests.google_schreiben import PFAD, GoogleSchreiben

KENNUNG, FOLGE = "b-1@google.com", ""
JONAS = {"name": "Jonas Albrecht", "woher": "bekannt seit März über LinkedIn", "zuletzt": "Angebot Carport"}
LEA = {"name": "Lea Brandt", "woher": "Nachbarin", "zuletzt": "Zaun"}
BEGINN = "2026-06-12T08:00:00Z"


@pytest.fixture
def google(monkeypatch):
    g = GoogleSchreiben()
    monkeypatch.setattr(google_kalender, "TOKEN_ADRESSE", g.adresse + "/token")
    yield g
    g.schliessen()


def zugang(g, **mehr):
    angaben = dict(kurzname="kal-dienst", art="google", adresse=g.adresse + PFAD, client_id="123-erfunden.apps.googleusercontent.com",
                   client_geheimnis="erfundenes-geheimnis", erneuerung="1//erfunden", zeitzone="Europe/Berlin")
    return Kalender(**{**angaben, **mehr})


def inhalt(personen=(JONAS,), beginn=BEGINN):
    return schreiben_google.inhalt(list(personen), beginn)


def angelegt(google, personen=(JONAS,)):
    s = schreiben_google.Schreiber(zugang(google))
    ereignis_id, etag = s.anlegen(KENNUNG, FOLGE, inhalt(personen))
    return s, ereignis_id, etag


def kennung():
    return schreiben_google.kennung(KENNUNG, FOLGE)


# ---- Inhalt (Darstellung B) -------------------------------------------------------------------------------------------

def test_ac_titel_hat_symbol_und_den_namen_beschreibung_je_person_und_hinweis():
    e = inhalt()
    assert e["summary"] == "ⓘ Jonas Albrecht"
    zeilen = e["description"].split("\n")
    assert zeilen[0] == "Jonas Albrecht · bekannt seit März über LinkedIn · zuletzt: Angebot Carport"
    assert zeilen[-1] == texte.text("de", "google.parallel_hinweis")
    assert "---" not in e["description"]  # keine Marken wie in der Notiz


def test_ac_titel_nennt_bis_zu_zwei_namen_danach_plus_n():
    assert inhalt([JONAS, LEA])["summary"] == "ⓘ Jonas Albrecht, Lea Brandt"
    drei = inhalt([JONAS, LEA, {"name": "Tom Roth", "woher": "", "zuletzt": ""}])
    assert drei["summary"] == "ⓘ Jonas Albrecht, Lea Brandt + 1"
    assert len(drei["description"].split("\n")) == 3 + 1  # drei Personen und der Hinweis


def test_ac_beginn_ist_der_terminbeginn_und_das_ende_fuenfzehn_minuten_spaeter():
    e = inhalt()
    assert (e["beginn"], e["ende"]) == ("2026-06-12T08:00:00Z", "2026-06-12T08:15:00Z")


def test_ac_titel_und_beschreibung_gehen_durch_die_bereinigung():
    boese = {"name": "Max https://example.org/x", "woher": "Zeile 1\nZeile 2 max@example.org", "zuletzt": "Tel +49 170 1234567"}
    e = inhalt([boese])
    for text in (e["summary"], e["description"].split("\n")[0]):
        assert "http" not in text and "@" not in text and "1234567" not in text and "\n" not in text


def test_englisch_nutzt_den_englischen_katalog():
    assert schreiben_google.inhalt([JONAS], BEGINN, "en")["description"].split("\n")[-1] == texte.text("en", "google.parallel_hinweis")


def test_ac_kennung_ist_fest_und_erlaubt():
    a, b = schreiben_google.kennung(KENNUNG, ""), schreiben_google.kennung(KENNUNG, "2026-06-12T08:00:00Z")
    assert a == schreiben_google.kennung(KENNUNG, "") and a != b
    for k in (a, b):
        assert 5 <= len(k) <= 1024 and set(k) <= set("0123456789abcdefghijklmnopqrstuv")


# ---- Anlegen ---------------------------------------------------------------------------------------------------------

def test_ac_anlegen_ist_still_ohne_gaeste_privat_verfuegbar_ohne_erinnerung_mit_merker(google):
    s, ereignis_id, _ = angelegt(google)
    (verb, pfad, _, koerper), = google.schreibende()
    assert verb == "POST" and "sendUpdates=none" in pfad
    assert "attendees" not in koerper and "conferenceData" not in koerper and "location" not in koerper
    assert koerper["visibility"] == "private" and koerper["transparency"] == "transparent"
    assert koerper["reminders"] == {"useDefault": False, "overrides": []}
    assert koerper["id"] == ereignis_id == schreiben_google.kennung(KENNUNG, FOLGE)
    assert koerper["start"]["dateTime"] == BEGINN and koerper["end"]["dateTime"] == "2026-06-12T08:15:00Z"
    assert koerper["extendedProperties"]["private"] == {"inbox_parallel": "1", "inbox_original": KENNUNG, "inbox_folge": FOLGE}
    assert koerper["summary"] == "ⓘ Jonas Albrecht" and koerper["colorId"]


def test_ac_anlegen_zweimal_meldet_vorhanden_und_legt_keine_dublette_an(google):
    s, _, _ = angelegt(google)
    with pytest.raises(Gestoert) as f:
        s.anlegen(KENNUNG, FOLGE, inhalt())
    assert f.value.grund == "vorhanden" and len(google.ereignisse) == 1


# ---- Ändern, Sperre --------------------------------------------------------------------------------------------------

def test_ac_aendern_setzt_nur_titel_beschreibung_und_zeit_mit_if_match(google):
    s, ereignis_id, etag = angelegt(google)
    neu = s.aendern(ereignis_id, KENNUNG, FOLGE, inhalt([JONAS, LEA], "2026-06-12T09:00:00Z"), etag)
    patch = [a for a in google.schreibende() if a[0] == "PATCH"]
    assert len(patch) == 1 and "sendUpdates=none" in patch[0][1] and patch[0][2]["If-Match"] == etag
    assert set(patch[0][3]) == {"summary", "description", "start", "end"}
    assert google.ereignisse[ereignis_id]["start"]["dateTime"] == "2026-06-12T09:00:00Z" and neu != etag


def test_ac_vom_betreiber_geaendert_wird_nicht_ueberschrieben(google):
    s, ereignis_id, etag = angelegt(google)
    google.ereignisse[ereignis_id]["summary"] = "Von Hand umbenannt"
    google.ereignisse[ereignis_id]["etag"] = '"von-hand"'
    with pytest.raises(Gestoert) as f:
        s.aendern(ereignis_id, KENNUNG, FOLGE, inhalt([LEA]), etag)
    assert f.value.grund == "veraendert" and not [a for a in google.schreibende() if a[0] == "PATCH"]
    assert google.ereignisse[ereignis_id]["summary"] == "Von Hand umbenannt"


def test_ac_vom_betreiber_geloescht_bleibt_geloescht(google):
    s, ereignis_id, etag = angelegt(google)
    google.ereignisse[ereignis_id]["status"] = "cancelled"
    with pytest.raises(Gestoert) as f:
        s.aendern(ereignis_id, KENNUNG, FOLGE, inhalt([LEA]), etag)
    assert f.value.grund == "entfernt" and not [a for a in google.schreibende() if a[0] in ("PATCH", "DELETE")]


@pytest.mark.parametrize("verb", ["aendern", "loeschen"])
def test_ac_sperre_fremder_termin_ohne_merker_wird_nie_beruehrt(google, verb):
    google.fremd(kennung())  # ein Termin des Betreibers trägt zufällig die Kennung
    s = schreiben_google.Schreiber(zugang(google))
    args = (kennung(), KENNUNG, FOLGE, inhalt(), '"v1"') if verb == "aendern" else (kennung(), KENNUNG, FOLGE)
    with pytest.raises(Gestoert) as f:
        getattr(s, verb)(*args)
    assert f.value.grund == "sperre" and not google.schreibende()


def test_ac_sperre_merker_eines_anderen_originals_wird_nie_beruehrt(google):
    s, ereignis_id, etag = angelegt(google)
    google.ereignisse[ereignis_id]["extendedProperties"]["private"]["inbox_original"] = "anderes@google.com"
    for aufruf in (lambda: s.aendern(ereignis_id, KENNUNG, FOLGE, inhalt(), etag), lambda: s.loeschen(ereignis_id, KENNUNG, FOLGE)):
        with pytest.raises(Gestoert) as f:
            aufruf()
        assert f.value.grund == "sperre"
    assert [a[0] for a in google.schreibende()] == ["POST"]


# ---- Löschen ---------------------------------------------------------------------------------------------------------

def test_ac_loeschen_entfernt_den_parallel_termin_still(google):
    s, ereignis_id, _ = angelegt(google)
    s.loeschen(ereignis_id, KENNUNG, FOLGE)
    loeschen = [a for a in google.schreibende() if a[0] == "DELETE"]
    assert len(loeschen) == 1 and "sendUpdates=none" in loeschen[0][1]
    assert google.ereignisse[ereignis_id]["status"] == "cancelled"


def test_ac_loeschen_ist_wiederholbar_und_ohne_termin_still(google):
    s, ereignis_id, _ = angelegt(google)
    s.loeschen(ereignis_id, KENNUNG, FOLGE)
    s.loeschen(ereignis_id, KENNUNG, FOLGE)  # schon abgesagt
    s.loeschen(schreiben_google.kennung("ganz-anders@google.com", ""), "ganz-anders@google.com", "")  # gibt es nicht
    assert len([a for a in google.schreibende() if a[0] == "DELETE"]) == 1


def test_ac_alle_entfernen_loescht_nur_eigene_parallel_termine(google):
    s, _, _ = angelegt(google)
    s.anlegen("c-2@google.com", "", inhalt([LEA]))
    google.fremd("zahnarzt-1")
    assert s.alle_entfernen() == 2
    assert {e["status"] for k, e in google.ereignisse.items() if k != "zahnarzt-1"} == {"cancelled"}
    assert google.ereignisse["zahnarzt-1"]["status"] == "confirmed"
    assert "privateExtendedProperty=inbox_parallel%3D1" in [a for a in google.anfragen if a[0] == "GET" and "privateExtendedProperty" in a[1]][0][1]


# ---- Grenzen ---------------------------------------------------------------------------------------------------------

def test_ac_ein_token_je_schreiber_und_nur_die_vier_verben(google):
    s, ereignis_id, etag = angelegt(google)
    s.aendern(ereignis_id, KENNUNG, FOLGE, inhalt([LEA]), etag)
    s.loeschen(ereignis_id, KENNUNG, FOLGE)
    assert {a[0] for a in google.anfragen if not a[1].startswith("/token")} <= {"GET", "POST", "PATCH", "DELETE"}


def test_ac_nur_art_google_und_nur_adressen_des_kalenders(google):
    with pytest.raises(Gestoert):
        schreiben_google.Schreiber(zugang(google, art="abo")).anlegen(KENNUNG, FOLGE, inhalt())
    fremd = zugang(google, adresse="https://www.example.org/calendar/v3/calendars/primary/events")
    with pytest.raises(Gestoert):
        schreiben_google.Schreiber(fremd).anlegen(KENNUNG, FOLGE, inhalt())
    assert not google.schreibende()


def test_ac_fehlende_berechtigung_ist_der_kurzcode_recht(google):
    google.status["POST"] = 403
    with pytest.raises(Gestoert) as f:
        schreiben_google.Schreiber(zugang(google)).anlegen(KENNUNG, FOLGE, inhalt())
    assert f.value.grund == "recht"


# ---- Neu anlegen und Übernehmen --------------------------------------------------------------------------------------

def test_ac_nach_eigenem_loeschen_gibt_ein_anderes_salz_eine_neue_kennung_die_alte_bleibt_vergeben(google):
    s, ereignis_id, _ = angelegt(google)
    s.loeschen(ereignis_id, KENNUNG, FOLGE)
    with pytest.raises(Gestoert) as f:
        s.anlegen(KENNUNG, FOLGE, inhalt())
    assert f.value.grund == "vorhanden"
    neu, _ = s.anlegen(KENNUNG, FOLGE, inhalt(), "0.1")
    assert neu != ereignis_id == schreiben_google.kennung(KENNUNG, FOLGE) and google.ereignisse[neu]["status"] == "confirmed"


def test_ac_uebernehmen_nimmt_einen_gleichen_termin_an_auch_wenn_google_die_zeit_anders_schreibt(google):
    s, ereignis_id, etag = angelegt(google)
    google.ereignisse[ereignis_id]["start"] = {"dateTime": "2026-06-12T10:00:00+02:00"}  # derselbe Zeitpunkt wie 08:00 UTC
    google.ereignisse[ereignis_id]["end"] = {"dateTime": "2026-06-12T10:15:00+02:00"}
    assert s.uebernehmen(KENNUNG, FOLGE, inhalt()) == (ereignis_id, etag)
    assert [a[0] for a in google.schreibende()] == ["POST"]


def test_ac_uebernehmen_ueberschreibt_nie_einen_geaenderten_termin(google):
    s, ereignis_id, _ = angelegt(google)
    google.ereignisse[ereignis_id]["summary"] = "Von Hand umbenannt"
    with pytest.raises(Gestoert) as f:
        s.uebernehmen(KENNUNG, FOLGE, inhalt())
    assert f.value.grund == "veraendert" and [a[0] for a in google.schreibende()] == ["POST"]
