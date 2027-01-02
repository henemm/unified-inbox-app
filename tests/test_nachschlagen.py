"""„Wer ist das?“: Suchwörter, Quellenprüfung, Bestätigen und Verlauf (Issue #37, docs/specs/feature/wer-ist-das.md).

Die Kennungen AC-… verweisen auf diese Spec. Alle Namen, Adressen, Firmen und Quellen sind erfunden. Die Suche ist in
jedem Test ein Ersatz, der seine Aufrufe aufzeichnet; nichts geht nach außen.
"""
import urllib.parse

import pytest

from inbox import regeln, speicher as speicher_modul, texte
from inbox.regeln import Fehler
from inbox.speicher import Speicher

ERIKA = "Erika Musterfrau"
ERIKA_MAIL = "erika@beispiel.de"
QUELLE_1 = "https://beispiel.de/team/erika-musterfrau"
QUELLE_2 = "https://presse.beispiel-nachrichten.example/2026/holzbau-preis"
LINKEDIN = "https://www.linkedin.com/search/results/people/?keywords="
HANDELNDE = ("claude", "dienst", "", None)

# Die freigegebenen Wortlaute (#25), Schlüssel im Textkatalog (Deutsch).
WORTLAUTE = {
    "nachschlagen.titel": "Wer ist das?",
    "nachschlagen.gesucht": "Gesucht wird nach:",
    "nachschlagen.hinweis": "Die Firma stammt aus der Mailadresse. Sonst geht nichts hinaus.",
    "nachschlagen.los": "Im Internet nachschlagen",
    "nachschlagen.aendern": "Ändern",
    "nachschlagen.ungeprueft": "nachgeschlagen, nicht bestätigt",
    "nachschlagen.quelle": "Quelle: {quelle}",
    "nachschlagen.unklar": "Unklar: {unklar}",
    "nachschlagen.am": "Nachgeschlagen am {datum}",
    "nachschlagen.passt": "Passt",
    "nachschlagen.falsch": "Falsche Person",
    "nachschlagen.linkedin": "Auf LinkedIn nach dem Namen suchen",
}
NEUE_FEHLER = ("ohne_quelle", "laeuft", "gesperrt")
NEUE_VERLAUFSARTEN = ("nachgeschlagen", "nachschlagen_bestaetigt", "nachschlagen_verworfen")


def fehler(code):
    return pytest.raises(Fehler, match=f"^{code}$")


def angabe(text, quelle=QUELLE_1) -> dict:
    return {"text": text, "quelle": quelle}


def gutes_ergebnis() -> dict:
    return {"rolle": angabe("Geschäftsführerin"), "firma": angabe("Beispiel Holzbau GmbH"),
            "hintergrund": angabe("Gewann 2026 einen Preis für Holzbau.", QUELLE_2),
            "unklar": [angabe("Ob sie auch die Musterfrau aus dem Vereinsregister ist.", QUELLE_2)]}


class ErsatzSuche:
    """Ersatz für die Suchfunktion aus 14b: zeichnet jeden Aufruf mit allen Werten auf und liefert ein festes Ergebnis."""

    def __init__(self, ergebnis=None, urls=(QUELLE_1, QUELLE_2), fehler=None, waehrenddessen=None):
        self.ergebnis = gutes_ergebnis() if ergebnis is None else ergebnis
        self.urls, self.fehler, self.waehrenddessen = list(urls), fehler, waehrenddessen
        self.aufrufe = []

    def __call__(self, *werte, **benannt):
        self.aufrufe.append((werte, benannt))
        if self.waehrenddessen:
            self.waehrenddessen()
        if self.fehler:
            raise self.fehler
        return self.ergebnis, self.urls


_nr = iter(range(1, 100_000))


def mail(s, konto, von, name="", text="Hallo"):
    nr = next(_nr)
    return s.rohnachricht_aufnehmen(konto, {
        "kennung": f"<wer-{nr}@test.example>", "unterhaltung": {"kennung": f"faden-{nr}", "art": "direkt"},
        "zeit": "2026-06-01T10:00:00Z", "von": {"art": "mail", "wert": von, "name": name},
        "an": [{"art": "mail", "wert": "robin@keller.example"}], "betreff": "Angebot", "text": text})


def person_von(s, wert) -> dict:
    z = s.db.execute("SELECT person_id FROM kennungen WHERE wert = ?", (wert,)).fetchone()
    return s.person(z[0])


def inhalt(s: Speicher) -> dict:
    alle = [z[0] for z in s.db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'volltext_%'")]
    return {t: sorted((tuple(z) for z in s.db.execute(f"SELECT * FROM {t}")), key=repr) for t in alle}


def zeilen(s, person_id) -> list[tuple]:
    return [tuple(z) for z in s.db.execute("SELECT stand, name, firma FROM nachschlagen WHERE person_id = ? ORDER BY id", (person_id,))]


def arten(s, person_id) -> list[str]:
    return [e["art"] for e in s.verlauf(person_id)["eintraege"]]


@pytest.fixture
def erika(speicher):
    """Ein Postfach mit einer Nachricht von Erika (erfunden). Antwort: (Speicher, Konto, Person)."""
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "Mail"})["id"]
    mail(speicher, konto, ERIKA_MAIL, ERIKA, "Vertraulich: Angebot für das Dach, Telefon 0171 3920055.")
    return speicher, konto, person_von(speicher, ERIKA_MAIL)


# ---- AC-1: Die Suche erhält nur Name und Firma ------------------------------------------------------------------------

def test_suche_erhaelt_genau_name_und_firma(erika):
    s, _, p = erika
    s.person_aendern(p["id"], {"notiz": "Kennt Robin vom Holzbau-Stammtisch.", "merkmale": ["kundin"]})
    suche = ErsatzSuche()
    s.nachschlagen(p["id"], ERIKA, "beispiel", suche)
    assert len(suche.aufrufe) == 1
    werte, benannt = suche.aufrufe[0]
    assert list(werte) + list(benannt.values()) == [ERIKA, "beispiel"] or (werte == () and benannt == {"name": ERIKA, "firma": "beispiel"})
    gesendet = repr(suche.aufrufe)
    for geheim in ("Vertraulich", "0171", ERIKA_MAIL, "Stammtisch", "kundin", str(p["id"])):
        assert geheim not in gesendet


# ---- AC-2: Ohne Tipp auf „Nachschlagen“ geschieht nichts ------------------------------------------------------------

def test_vorschlag_und_anzeige_suchen_nicht_und_schreiben_nichts(erika):
    s, _, p = erika
    vorher, zaehler = inhalt(s), s.stand()
    vorschlag = s.nachschlagen_vorschlag(p["id"])
    assert vorschlag == {"name": ERIKA, "firma": "beispiel", "linkedin_suche": regeln.linkedin_suchverweis(ERIKA, "beispiel"),
                         "gesperrt": False}
    anzeige = s.person(p["id"])
    assert anzeige["nachgeschlagen"] is None and anzeige["linkedin_suche"] == regeln.linkedin_suchverweis(ERIKA, "beispiel")
    assert inhalt(s) == vorher and s.stand() == zaehler
    assert s.db.execute("SELECT COUNT(*) FROM nachschlagen").fetchone()[0] == 0


def test_vorschlag_nimmt_die_erste_geschaeftliche_adresse(speicher):
    s = speicher
    p = s.person_anlegen({"name": ERIKA, "kennungen": [{"art": "mail", "wert": "erika.musterbeispiel@gmail.com"},
                                                        {"art": "mail", "wert": "erika@mail.beispiel.de"}]})
    assert s.nachschlagen_vorschlag(p["id"])["firma"] == "beispiel"
    nur_privat = s.person_anlegen({"name": "Max Mustermann", "kennungen": [{"art": "mail", "wert": "max@web.de"}]})
    assert s.nachschlagen_vorschlag(nur_privat["id"])["firma"] == ""


# ---- AC-3 bis AC-5: Prüfung der Quellen -----------------------------------------------------------------------------

@pytest.mark.parametrize("schlecht", [
    pytest.param({"rolle": angabe("Geschäftsführerin", "")}, id="ohne-quelle"),
    pytest.param({"rolle": {"text": "Geschäftsführerin"}}, id="quelle-fehlt"),
    pytest.param({"firma": angabe("Beispiel Holzbau GmbH", "https://www.linkedin.com/in/erika-musterfrau-123")}, id="linkedin"),
    pytest.param({"firma": angabe("Beispiel Holzbau GmbH", "https://de.linkedin.com/in/erika-musterfrau-123")}, id="linkedin-unterdomaene"),
    pytest.param({"hintergrund": angabe("Lebt in Musterstadt.", "https://ausgedacht.example/erika")}, id="fremde-url"),
    pytest.param({"unklar": [angabe("Vielleicht Vorsitzende eines Vereins.", "")]}, id="unklar-ohne-quelle"),
    pytest.param({"unklar": [angabe("Vielleicht Vorsitzende eines Vereins.", "https://ausgedacht.example/verein")]}, id="unklar-fremd"),
])
def test_angabe_ohne_gelieferte_quelle_wird_abgelehnt(erika, schlecht):
    s, _, p = erika
    ergebnis = {**gutes_ergebnis(), **schlecht}
    urls = (QUELLE_1, QUELLE_2, "https://www.linkedin.com/in/erika-musterfrau-123", "https://de.linkedin.com/in/erika-musterfrau-123")
    with fehler("ohne_quelle"):
        s.nachschlagen(p["id"], ERIKA, "beispiel", ErsatzSuche(ergebnis, urls))
    assert zeilen(s, p["id"]) == [("verworfen", ERIKA, "beispiel")]
    assert s.db.execute("SELECT ergebnis FROM nachschlagen").fetchone()[0] in ("", None, "null", "{}")
    assert s.person(p["id"])["nachgeschlagen"] is None


def test_ergebnis_pruefen_als_regel():
    urls = [QUELLE_1, QUELLE_2]
    geprueft = regeln.ergebnis_pruefen(gutes_ergebnis(), urls)
    assert geprueft["rolle"] == angabe("Geschäftsführerin") and geprueft["unklar"] == gutes_ergebnis()["unklar"]
    # Fehlt eine Angabe ganz, ist sie leer und braucht keine Quelle.
    leer = regeln.ergebnis_pruefen({"rolle": angabe("Geschäftsführerin")}, urls)
    assert leer["firma"] is None and leer["hintergrund"] is None and leer["unklar"] == []
    # Die Quelle muss genau so geliefert worden sein, nicht nur ähnlich.
    with fehler("ohne_quelle"):
        regeln.ergebnis_pruefen({"rolle": angabe("Geschäftsführerin", QUELLE_1 + "/")}, urls)
    with fehler("ohne_quelle"):
        regeln.ergebnis_pruefen({"rolle": angabe("Geschäftsführerin", "https://LINKEDIN.com/in/x")}, ["https://LINKEDIN.com/in/x"])


def test_fehler_der_suche_verwirft_die_zeile_und_kommt_durch(erika):
    s, _, p = erika
    with pytest.raises(RuntimeError):
        s.nachschlagen(p["id"], ERIKA, "beispiel", ErsatzSuche(fehler=RuntimeError("Netz weg")))
    assert zeilen(s, p["id"]) == [("verworfen", ERIKA, "beispiel")]
    s.nachschlagen(p["id"], ERIKA, "beispiel", ErsatzSuche())  # danach geht es wieder
    assert s.person(p["id"])["nachgeschlagen"]["stand"] == "ungeprueft"


# ---- AC-6: Firma aus der Adresse -------------------------------------------------------------------------------------

@pytest.mark.parametrize("adresse, firma", [
    ("erika.musterbeispiel@gmail.com", ""), ("erika.musterbeispiel@web.de", ""), ("erika.musterbeispiel@gmx.de", ""), ("erika.musterbeispiel@icloud.com", ""),
    ("erika@outlook.com", ""), ("erika@t-online.de", ""), ("erika@googlemail.com", ""), ("erika@posteo.de", ""),
    (ERIKA_MAIL, "beispiel"), ("erika@mail.beispiel.de", "beispiel"), ("e.musterfrau@musterfrau-holzbau.example", "musterfrau-holzbau"),
])
def test_firma_aus_adresse(adresse, firma):
    assert regeln.firma_aus_adresse(adresse) == firma


# ---- AC-7: Suchwörter und Suchverweis -------------------------------------------------------------------------------

@pytest.mark.parametrize("name, firma", [
    ("", "beispiel"), ("   ", "beispiel"), (None, "beispiel"), ("E" * 121, ""), (ERIKA, "b" * 121),
    ("Erika\nMusterfrau", ""), (ERIKA, "beispiel\nmehr"), ("Erika\x00Musterfrau", ""), (42, ""),
])
def test_suchwoerter_werden_geprueft(name, firma):
    with fehler("eingabe"):
        regeln.suchwoerter_lesen(name, firma)


def test_suchwoerter_gueltig_und_suchverweis_kodiert():
    assert regeln.suchwoerter_lesen("  Erika Musterfrau ", "") == (ERIKA, "")
    assert regeln.suchwoerter_lesen("E" * 120, "b" * 120) == ("E" * 120, "b" * 120)
    verweis = regeln.linkedin_suchverweis("Jürgen Groß & Söhne", "beispiel")
    assert verweis.startswith(LINKEDIN)
    rest = verweis.removeprefix(LINKEDIN)
    assert " " not in rest and "&" not in rest and "ü" not in rest
    assert urllib.parse.unquote_plus(rest) == "Jürgen Groß & Söhne beispiel"
    assert urllib.parse.unquote_plus(regeln.linkedin_suchverweis(ERIKA, "").removeprefix(LINKEDIN)) == ERIKA


def test_nachschlagen_prueft_die_suchwoerter_vor_der_suche(erika):
    s, _, p = erika
    suche = ErsatzSuche()
    with fehler("eingabe"):
        s.nachschlagen(p["id"], "Erika\nMusterfrau", "beispiel", suche)
    assert suche.aufrufe == [] and zeilen(s, p["id"]) == []


def test_geaenderte_suchwoerter_werden_benutzt(erika):
    s, _, p = erika
    suche = ErsatzSuche()
    s.nachschlagen(p["id"], "Erika M. Musterfrau", "Beispiel Holzbau", suche)
    werte, benannt = suche.aufrufe[0]
    assert list(werte) + list(benannt.values()) == ["Erika M. Musterfrau", "Beispiel Holzbau"]
    assert zeilen(s, p["id"]) == [("ungeprueft", "Erika M. Musterfrau", "Beispiel Holzbau")]


# ---- AC-8: gesperrte Personen ---------------------------------------------------------------------------------------

def test_person_nicht_fuer_claude_ist_gesperrt(erika):
    s, _, p = erika
    s.person_aendern(p["id"], {"nicht_fuer_claude": True})
    suche, vorher = ErsatzSuche(), inhalt(s)
    with fehler("gesperrt"):
        s.nachschlagen(p["id"], ERIKA, "beispiel", suche)
    assert suche.aufrufe == [] and inhalt(s) == vorher
    assert s.nachschlagen_vorschlag(p["id"])["gesperrt"] is True
    anzeige = s.person(p["id"])
    assert anzeige["linkedin_suche"] == regeln.linkedin_suchverweis(ERIKA, "beispiel") and anzeige["nachgeschlagen"] is None


def test_im_zweifel_verborgene_person_ist_gesperrt(erika):
    s, konto, helene = erika
    # Eine ausgenommene Person und eine zweite mit gleichem Namen: Solange der Vorschlag offen ist, ist auch die zweite verborgen.
    mail(s, konto, "kanzlei@steuerberatung-voss.example", "Dr. Helene Voss", "Entwurf folgt.")
    ausgenommen = person_von(s, "kanzlei@steuerberatung-voss.example")
    s.person_aendern(ausgenommen["id"], {"nicht_fuer_claude": True})
    mail(s, konto, "h.voss@voss-garten.example", "Helene Voss", "Alles angekommen.")
    zweite = person_von(s, "h.voss@voss-garten.example")
    assert zweite["nicht_fuer_claude"] is False
    assert s.db.execute("SELECT 1 FROM verborgene_personen WHERE id = ?", (zweite["id"],)).fetchone()
    suche = ErsatzSuche()
    with fehler("gesperrt"):
        s.nachschlagen(zweite["id"], "Helene Voss", "voss-garten", suche)
    assert suche.aufrufe == [] and zeilen(s, zweite["id"]) == []
    assert s.nachschlagen_vorschlag(zweite["id"])["gesperrt"] is True
    assert s.person(zweite["id"])["linkedin_suche"].startswith(LINKEDIN)


# ---- AC-9, AC-13: Ergebnis, „Passt“ und „Falsche Person“ ------------------------------------------------------------

def test_ergebnis_wird_ungeprueft_angezeigt(erika):
    s, _, p = erika
    s.nachschlagen(p["id"], ERIKA, "beispiel", ErsatzSuche())
    anzeige = s.person(p["id"])
    n = anzeige["nachgeschlagen"]
    assert n["stand"] == "ungeprueft" and n["am"][:10] == s.db.execute("SELECT am FROM nachschlagen").fetchone()[0][:10]
    assert n["suchwoerter"] == {"name": ERIKA, "firma": "beispiel"}
    assert n["rolle"] == angabe("Geschäftsführerin") and n["firma"] == angabe("Beispiel Holzbau GmbH")
    assert n["hintergrund"] == angabe("Gewann 2026 einen Preis für Holzbau.", QUELLE_2)
    assert n["unklar"] == [angabe("Ob sie auch die Musterfrau aus dem Vereinsregister ist.", QUELLE_2)]
    assert anzeige["linkedin_suche"] == regeln.linkedin_suchverweis(ERIKA, "beispiel")


def test_passt_bestaetigt(erika):
    s, _, p = erika
    s.nachschlagen(p["id"], ERIKA, "beispiel", ErsatzSuche())
    antwort = s.nachschlagen_entscheiden(p["id"], True)
    assert antwort["nachgeschlagen"]["stand"] == "bestaetigt"
    assert zeilen(s, p["id"]) == [("bestaetigt", ERIKA, "beispiel")]
    with fehler("unbekannt"):  # „Passt“ gilt nur für ein ungeprüftes Ergebnis
        s.nachschlagen_entscheiden(p["id"], True)
    assert zeilen(s, p["id"]) == [("bestaetigt", ERIKA, "beispiel")]


def test_stimmt_nicht_nimmt_die_bestaetigung_zurueck(erika):  # #89, AC-6
    s, _, p = erika
    s.nachschlagen(p["id"], ERIKA, "beispiel", ErsatzSuche())
    s.nachschlagen_entscheiden(p["id"], True)
    s.nachschlagen(p["id"], ERIKA, "", ErsatzSuche())
    s.nachschlagen_entscheiden(p["id"], True)
    antwort = s.nachschlagen_entscheiden(p["id"], False)  # das neueste bestätigte wird verworfen
    assert zeilen(s, p["id"]) == [("bestaetigt", ERIKA, "beispiel"), ("verworfen", ERIKA, "")]
    assert antwort["nachgeschlagen"]["suchwoerter"]["firma"] == "beispiel"
    s.nachschlagen_entscheiden(p["id"], False)
    assert s.person(p["id"])["nachgeschlagen"] is None and arten(s, p["id"]).count("nachschlagen_verworfen") == 2
    with fehler("unbekannt"):  # nichts mehr da
        s.nachschlagen_entscheiden(p["id"], False)


def test_falsche_person_verwirft_und_verschwindet(erika):
    s, _, p = erika
    s.nachschlagen(p["id"], ERIKA, "beispiel", ErsatzSuche())
    s.nachschlagen_entscheiden(p["id"], True)
    s.nachschlagen(p["id"], "Erika Musterfrau", "", ErsatzSuche())
    antwort = s.nachschlagen_entscheiden(p["id"], False)
    assert zeilen(s, p["id"]) == [("bestaetigt", ERIKA, "beispiel"), ("verworfen", ERIKA, "")]
    # Das verworfene Ergebnis erscheint nicht mehr; sichtbar bleibt das ältere bestätigte.
    assert antwort["nachgeschlagen"]["stand"] == "bestaetigt" and s.person(p["id"])["nachgeschlagen"]["suchwoerter"]["firma"] == "beispiel"


def test_nur_verworfen_zeigt_nichts(erika):
    s, _, p = erika
    s.nachschlagen(p["id"], ERIKA, "beispiel", ErsatzSuche())
    s.nachschlagen_entscheiden(p["id"], False)
    assert s.person(p["id"])["nachgeschlagen"] is None


def test_entscheiden_ohne_ergebnis_ist_unbekannt(erika):
    s, _, p = erika
    for passt in (True, False):
        with fehler("unbekannt"):
            s.nachschlagen_entscheiden(p["id"], passt)
    with fehler("unbekannt"):
        s.nachschlagen(999_999, ERIKA, "", ErsatzSuche())


# ---- AC-10: Verlauf -------------------------------------------------------------------------------------------------

def test_verlauf_nennt_suche_und_entscheidungen(erika):
    s, _, p = erika
    s.nachschlagen(p["id"], ERIKA, "beispiel", ErsatzSuche())
    s.nachschlagen_entscheiden(p["id"], True)
    s.nachschlagen(p["id"], ERIKA, "", ErsatzSuche())
    s.nachschlagen_entscheiden(p["id"], False)
    eintraege = [e for e in s.verlauf(p["id"])["eintraege"] if e["art"] in NEUE_VERLAUFSARTEN]
    assert [e["art"] for e in eintraege] == ["nachschlagen_verworfen", "nachgeschlagen", "nachschlagen_bestaetigt", "nachgeschlagen"]
    assert all(e["wer"] == "ich" and e["am"] for e in eintraege)
    assert eintraege[3]["angaben"] == {"name": ERIKA, "firma": "beispiel"}
    assert eintraege[1]["angaben"] == {"name": ERIKA, "firma": ""}
    assert set(NEUE_VERLAUFSARTEN) <= set(regeln.VERLAUF_PERSON)


def test_abgelehnte_suche_steht_auch_im_verlauf(erika):
    s, _, p = erika
    with fehler("ohne_quelle"):
        s.nachschlagen(p["id"], ERIKA, "beispiel", ErsatzSuche({"rolle": angabe("Geschäftsführerin", "")}))
    assert "nachgeschlagen" in arten(s, p["id"])


# ---- AC-11: Nur der Betreiber -----------------------------------------------------------------------------------

@pytest.mark.parametrize("wer", HANDELNDE)
def test_nur_ich_darf_nachschlagen_und_entscheiden(erika, wer):
    s, _, p = erika
    suche = ErsatzSuche()
    vorher = inhalt(s)
    with fehler("nur_ich"):
        s.nachschlagen(p["id"], ERIKA, "beispiel", suche, wer=wer)
    assert suche.aufrufe == [] and inhalt(s) == vorher
    s.nachschlagen(p["id"], ERIKA, "beispiel", ErsatzSuche())
    s.nachschlagen_entscheiden(p["id"], True)
    s.nachschlagen(p["id"], ERIKA, "", ErsatzSuche())
    vorher = inhalt(s)
    for passt in (True, False):
        with fehler("nur_ich"):
            s.nachschlagen_entscheiden(p["id"], passt, wer=wer)
    assert inhalt(s) == vorher


# ---- AC-12: Eine Suche zur Zeit -------------------------------------------------------------------------------------

def test_laufende_suche_sperrt_die_zweite(erika):
    s, _, p = erika
    zweite = ErsatzSuche()

    def nochmal():
        with fehler("laeuft"):
            s.nachschlagen(p["id"], ERIKA, "beispiel", zweite)
        assert zeilen(s, p["id"]) == [("laeuft", ERIKA, "beispiel")]

    erste = ErsatzSuche(waehrenddessen=nochmal)
    s.nachschlagen(p["id"], ERIKA, "beispiel", erste)
    assert len(erste.aufrufe) == 1 and zweite.aufrufe == []
    assert zeilen(s, p["id"]) == [("ungeprueft", ERIKA, "beispiel")]


def test_haengende_zeile_sperrt(erika):
    s, _, p = erika
    s.db.execute("INSERT INTO nachschlagen (person_id, am, name, firma, stand, ergebnis, wer) VALUES (?, ?, ?, ?, 'laeuft', '', 'ich')",
                 (p["id"], "2026-12-23T09:00:00Z", ERIKA, "beispiel"))
    suche = ErsatzSuche()
    with fehler("laeuft"):
        s.nachschlagen(p["id"], ERIKA, "beispiel", suche)
    assert suche.aufrufe == []


# ---- Stufe 6 an einer vorhandenen Datei der Stufe 5 ----------------------------------------------------------------

def test_stufe_6_kommt_zu_einer_vorhandenen_datei_der_stufe_5(tmp_path, monkeypatch):
    assert len(speicher_modul.SCHEMA) >= 6, "Stufe 6 (Nachschlagen) fehlt"
    pfad = str(tmp_path / "inbox.sqlite")
    with monkeypatch.context() as m:
        m.setattr(speicher_modul, "SCHEMA", speicher_modul.SCHEMA[:5])
        alt = Speicher(pfad)
        konto = alt.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "Mail"})["id"]
        mail(alt, konto, ERIKA_MAIL, ERIKA)
        assert alt.db.execute("PRAGMA user_version").fetchone()[0] == 5
        assert not alt.db.execute("SELECT 1 FROM sqlite_master WHERE name = 'nachschlagen'").fetchone()
        vorher = inhalt(alt)
        alt.schliessen()
    neu = Speicher(pfad)
    try:
        assert neu.db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA)
        assert {"id", "person_id", "am", "name", "firma", "stand", "ergebnis", "wer"} <= {z[1] for z in neu.db.execute("PRAGMA table_info(nachschlagen)")}
        # Stufe 29 (#27) hängt an jede Person die leere Spalte sofort_melden an, Stufe 60 (#534) ansprache und ansprache_neu
        # (gleich beim Start ermittelt); sonst bleibt alles, wie es war.
        assert all(r[-3] is None and r[-1] == 0 for r in inhalt(neu)["personen"])
        assert {t: ([r[:-3] for r in z] if t == "personen" else [r[:-2] for r in z] if t == "unterhaltungen" else [r[:-1] for r in z] if t in ("nachrichten", "konten") else z) for t, z in inhalt(neu).items() if t not in {"nummern", "veranstaltung_abgelehnt", "linkedin_einladungen", "firma_fragen", "firma_frage_belege", "firmen", "firma_adressen", "firma_personen", "firma_aenderungen", "geraeteprotokoll", "vorgang_herausnahmen", "vorgang_zustand_wahlen", "vorgang_nachfassen", "zusammenfuehrung_nachpruefung", "vorgang_punkte", "vorgang_punkt_belege", "vorgang_zustaende", "vorgang_zustand_belege", "vorgang_erledigt_fragen", "vorgang_erledigt_frage_belege", "vorgang_zuordnungen", "vorgang_zuordnung_belege", "nachschlagen", "linkedin_nachschlagen", "konnektor_zugaenge", "leseprotokoll", "passkeys", "kopplungscodes", "aufgaben", "sitzungen", "oauth_programme", "oauth_codes",
                                                         "ueberblick_aussagen", "ueberblick_belege", "erledigt", "persoenliche_absender", "ausgang", "stilprofile",
                                                         "push_schluessel", "push_abos", "sicherheitsmeldungen", "entwuerfe", "handgriffe", "app_einstellungen", "schreibzustaende", "absender_regeln", "regel_vorschlaege", "regel_vorschlag_belege", "vorschlag_messungen", "bewertungen", "bewertung_belege", "bewertung_unterhaltungen", "bewertung_versuche", "vorgaenge", "vorgang_belege", "extrakte", "akten", "akte_belege", "akten_neuschreiben", "vorgang_merknamen", "vorgang_vorschlaege", "vorgang_vorschlag_belege", "person_hinweise", "akte_vorschlaege", "akte_vorschlag_belege", "sqlite_sequence", "zusammenfuehrung_gruende", "zusammenfuehrung_belege"}} == vorher  # spätere Stufen legen nur leere Tabellen an
        p = person_von(neu, ERIKA_MAIL)
        neu.nachschlagen(p["id"], ERIKA, "beispiel", ErsatzSuche())
        assert neu.person(p["id"])["nachgeschlagen"]["stand"] == "ungeprueft"
    finally:
        neu.schliessen()


# ---- AC-14: Texte ---------------------------------------------------------------------------------------------------

def test_neue_texte_in_beiden_katalogen():
    de, en = texte.KATALOGE["de"], texte.KATALOGE["en"]
    for schluessel, wortlaut in WORTLAUTE.items():
        assert de.get(schluessel) == wortlaut, schluessel
        assert en.get(schluessel, "").strip(), schluessel
    for code in NEUE_FEHLER:
        assert de.get("fehler." + code, "").strip() and en.get("fehler." + code, "").strip(), code
    for art in NEUE_VERLAUFSARTEN:
        assert de.get("verlauf." + art, "").strip() and en.get("verlauf." + art, "").strip(), art


# ---- Gegenprüfung F001 (AC-4): Quellen, die ein Browser anders liest als Python ------------------------------------

@pytest.mark.parametrize("quelle", [
    "https://linkedin.com./in/x", "https://www.linkedin.com./in/x", "https://WWW.LinkedIn.COM./in/x",
    "https://www.linkedin.com\\@evil.de/", "https://evil.de/\\x", "https://evil.de/a b", "https://evil.de/\tx",
    "https://evil.de/\x00x", "https://evil.de/\u200bx", "ftp://evil.de/x", "javascript:alert(1)", "https:///pfad",
    "evil.de/ohne-schema", "http://[::1/kaputt",
    # Gegenprüfung F004: Browser normalisieren den Host (WHATWG) und landen bei linkedin.com.
    "https://linkedin%2Ecom/in/x", "https://link%65din.com/in/x", "https://linkedin.com%2e/in/x",
    "https://linkedin\u3002com/in/x", "https://linkedin\uff0ecom/in/x", "https://linkedin\uff61com/in/x",
    "https://linkedin%E3%80%82com/in/x", "https://\uff4cinkedin.com/in/x", "https://link%C2%ADedin.com/x",
])
def test_verdaechtige_quelle_wird_abgelehnt(quelle):
    with fehler("ohne_quelle"):
        regeln.ergebnis_pruefen({"rolle": angabe("Geschäftsführerin", quelle)}, [quelle])


@pytest.mark.parametrize("quelle", ["https://linkedin.com.evil.de/x", "https://evil.de/?linkedin.com", "https://notlinkedin.com/x",
                                    "http://beispiel.de/team", "https://xn--bcher-kva.example/"])
def test_aehnliche_aber_fremde_quelle_bleibt_erlaubt(quelle):
    assert regeln.ergebnis_pruefen({"rolle": angabe("Geschäftsführerin", quelle)}, [quelle])["rolle"]["quelle"] == quelle


# ---- Gegenprüfung F002 (AC-6): Länderendungen mit zweiter Ebene und Punkt am Ende ----------------------------------

@pytest.mark.parametrize("adresse, firma", [
    ("e@beispiel.co.uk", "beispiel"), ("e@mail.beispiel.co.uk", "beispiel"), ("e@beispiel.com.au", "beispiel"),
    ("e@web.de.", ""), ("e@beispiel.de.", "beispiel"), ("e@yahoo.co.uk", ""), ("e@co.uk", "co"),
])
def test_firma_aus_adresse_mit_laenderendung(adresse, firma):
    assert regeln.firma_aus_adresse(adresse) == firma
