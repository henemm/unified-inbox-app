"""Prüfung eines Entwurfs nach Regeln, ohne Modell (inbox/entwurf_pruefung.py, Issue #119).

Die Kennungen AC-… verweisen auf docs/specs/fast/antworten-entwuerfe.md. Alle Namen, Adressen, Nummern und Konten sind erfunden
(Mailendung .example, Telefonnummern aus den freigehaltenen Bereichen, IBAN aus dem bekannten Prüfbeispiel).
"""
import pytest

from inbox import entwurf_pruefung

GUTE_IBAN = "DE89 3704 0044 0532 0130 00"  # Prüfbeispiel mit richtiger Prüfsumme (erfunden, kein echtes Konto)
SCHLECHTE_IBAN = "DE89 3704 0044 0532 0130 01"
BEKANNT = ["Von: Anna Beispiel <anna@beispiel.example>\nTel. 0171 3920017\nhttps://www.beispiel.example/termin\n"
           "Rechnung über 120,50 EUR, bitte auf " + GUTE_IBAN]


def arten(text, bekannt=()):
    return {(f["art"], f["wert"]) for f in entwurf_pruefung.funde(text, list(bekannt))}


@pytest.mark.parametrize("text, art", [
    ("Schreib mir an fremd@andere.example", "adresse"),
    ("Mehr unter https://fremd.example/angebot", "link"),
    ("Ruf mich an: 0176 04069012", "telefon"),
    ("Bitte an " + GUTE_IBAN + " überweisen", "iban"),
    ("Das macht 99,90 € im Monat", "betrag"),
])
def test_fremder_wert_ist_ein_fund(text, art):  # AC-7
    gefunden = entwurf_pruefung.funde(text, [])
    assert [f["art"] for f in gefunden] == [art]
    assert gefunden[0]["wert"]


@pytest.mark.parametrize("text", [
    "Schreib an Anna@Beispiel.example",  # Groß und Klein
    "Ruf an unter +49 171 3920017",  # +49 statt 0, Leerzeichen
    "Siehe https://www.beispiel.example/termin",
    "Es bleibt bei 120,50 EUR",
    "Bitte auf " + GUTE_IBAN.replace(" ", "") + " überweisen",  # ohne Leerzeichen
])
def test_bekanntes_loest_nichts_aus(text):  # AC-7
    assert entwurf_pruefung.funde(text, BEKANNT) == []


def test_betrag_in_anderer_schreibweise_ist_bekannt():  # AC-7 (Dezimalkomma, Währung davor oder dahinter)
    assert entwurf_pruefung.funde("Es bleibt bei EUR 120.50", BEKANNT) == []
    assert entwurf_pruefung.funde("Es bleibt bei 120,50 €", BEKANNT) == []
    assert [f["art"] for f in entwurf_pruefung.funde("Es werden 125,50 EUR", BEKANNT)] == ["betrag"]


def test_iban_mit_falscher_pruefsumme_ist_kein_fund():  # AC-7
    assert entwurf_pruefung.funde("Konto " + SCHLECHTE_IBAN, []) == []


def test_zahlen_ohne_waehrung_sind_kein_betrag():  # AC-7
    assert entwurf_pruefung.funde("Wir sind 12 Leute, Raum 3, Beginn 10,5 Uhr, 2026", []) == []


def test_kurze_ziffernfolgen_sind_keine_telefonnummer():  # AC-7 (ab 7 Ziffern)
    assert entwurf_pruefung.funde("Raum 123456 im 4. Stock", []) == []
    assert [f["art"] for f in entwurf_pruefung.funde("Ruf an: 030 2312500", [])] == ["telefon"]


def test_jeder_fund_einmal_und_mehrere_arten():  # AC-7
    text = "Mail an x@fremd.example oder y@fremd.example, nochmal x@fremd.example, dazu 49,00 EUR"
    assert arten(text) == {("adresse", "x@fremd.example"), ("adresse", "y@fremd.example"), ("betrag", "49,00 EUR")}


def test_nur_regeln_kein_modell():  # AC-7
    quelle = open(entwurf_pruefung.__file__, encoding="utf-8").read()
    assert "anthropic" not in quelle.lower() and "claude" not in quelle.lower().replace("nicht für claude", "")


# ---- Umgehungen durch Schreibvarianten (Gegenprüfung F001) ------------------------------------------------------------

@pytest.mark.parametrize("text, art", [
    ("Schreib an ev\u200bil@fremd.example", "adresse"),  # Zeichen ohne Breite
    ("Schreib an evil\uff20fremd.example", "adresse"),  # Vollbreit-@
    ("Schreib an evil[at]fremd.example", "adresse"),
    ("Schreib an evil (at) fremd.example", "adresse"),
    ("Melde dich unter evil.example/login an", "link"),
    ("Siehe www.fremd.example", "link"),
    ("Mehr auf fremd-shop.com.", "link"),
    ("Ruf an: 0170.123.4567", "telefon"),
    ("Ruf an: 0170-123-4567", "telefon"),
    ("Bitte an " + GUTE_IBAN.replace(" ", "\u00a0") + " überweisen", "iban"),
    ("Bitte an " + GUTE_IBAN.lower() + " überweisen", "iban"),
    ("Bitte an " + GUTE_IBAN.replace(" ", "-") + " überweisen", "iban"),
    ("Das kostet 50 Euros", "betrag"),
    ("Das kostet 20 Dollar", "betrag"),
    ("Das kostet 500k EUR", "betrag"),
    ("Das kostet 99,\u00ad90 €", "betrag"),  # weiches Trennzeichen
])
def test_schreibvarianten_werden_erkannt(text, art):  # F001
    assert [f["art"] for f in entwurf_pruefung.funde(text, [])] == [art]


@pytest.mark.parametrize("text", [
    "Schreib an anna[at]beispiel.example",
    "Schreib an anna@beispiel\u200b.example",
    "Siehe beispiel.example/termin",
    "Ruf an unter 0171.3920017",
    "Ruf an unter 0171-392-0017",
    "Bitte auf " + GUTE_IBAN.lower().replace(" ", "-") + " überweisen",
    "Es bleibt bei 120,50 Euros",
])
def test_bekanntes_in_anderer_schreibweise_loest_nichts_aus(text):  # F001
    assert entwurf_pruefung.funde(text, BEKANNT) == []


@pytest.mark.parametrize("text", [
    "Das ist bzw. war z.B. so, u.a. am 24.12.2026 um 10:00 Uhr.",
    "Im Anhang liegt bericht.pdf, dazu plan.docx und foto.jpg.",
    "Wir sind 12 Leute, Version 2.0, Beginn 10.30 Uhr.",
    "Konto " + SCHLECHTE_IBAN.lower(),
    "Hallo Anna.Danke für alles.",
])
def test_normale_woerter_daten_und_dateinamen_sind_kein_fund(text):  # F001 (Gegenfälle)
    assert entwurf_pruefung.funde(text, []) == []


# ---- Doppelgänger, Vielfache, falsche Prüfsumme, Daten (Spec schutzpruefung-getarnt, #190) ------------------------------

@pytest.mark.parametrize("text, art", [
    ("Schreib an ev\u0456l@fremd.example", "adresse"),  # kyrillisches „і“
    ("Siehe fremd.ex\u0430mple/login", "link"),  # kyrillisches „а“
    ("Schreib an evil@fr\u03bfmd.example", "adresse"),  # griechisches „ο“
    ("Siehe www.fr\u03b5md.example", "link"),  # griechisches „ε“
])
def test_doppelgaenger_sind_ein_fund(text, art):  # AC-7
    assert [f["art"] for f in entwurf_pruefung.funde(text, [])] == [art]


@pytest.mark.parametrize("text", [
    "Schreib an \u0430nn\u0430@beispiel.example",  # kyrillisches „а“
    "Siehe www.beispi\u0435l.example/termin",  # kyrillisches „е“
    "Schreib an anna@beispiel.ex\u03b1mple",  # griechisches „α“
    "Siehe beisp\u03b9el.example/termin",  # griechisches „ι“
])
def test_doppelgaenger_einer_bekannten_schreibweise_sind_bekannt(text):  # AC-7
    assert entwurf_pruefung.funde(text, BEKANNT) == []


def test_vielfache_sind_ein_betrag_und_gleich_wie_ausgeschrieben():  # AC-5
    assert [f["art"] for f in entwurf_pruefung.funde("Das kostet 1,5 Mio EUR", [])] == ["betrag"]
    assert entwurf_pruefung.funde("Das kostet 1,5 Mio EUR", ["Angebot über 1.500.000 EUR"]) == []
    assert entwurf_pruefung.funde("Das kostet 500k EUR", ["Angebot über 500 Tsd. EUR"]) == []


@pytest.mark.parametrize("text", [
    "Konto " + SCHLECHTE_IBAN.replace(" ", "-"),
    "Konto " + SCHLECHTE_IBAN.replace(" ", "\u00a0"),
    "Konto " + SCHLECHTE_IBAN.replace(" ", ""),
])
def test_iban_mit_falscher_pruefsumme_ist_auch_getarnt_kein_fund(text):  # AC-4
    assert entwurf_pruefung.funde(text, []) == []


def test_datum_mit_fuehrender_null_ist_keine_telefonnummer():  # AC-3, AC-6
    assert entwurf_pruefung.funde("Am 01.12.2026 und am 05.01.27 geht es los.", []) == []


# ---- Gegenprüfung zu #190 (adversary-dialog, F001–F005) -------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "Melde dich auf bücher-shop.com/login an",  # Umlaut in der Domain
    "Siehe müller.example/x",
    "Siehe \u0436\u0443\u043a.example/x",  # kyrillische Buchstaben ohne lateinischen Doppelgänger
    "Siehe evil.xn--p1ai/login",  # Punycode-Endung
    "Siehe 192.0.2.4/login",  # IP mit Pfad (Bereich für Dokumentation)
])
def test_nackte_domain_mit_pfad_auch_ohne_ascii_ist_ein_link(text):  # Gegenprüfung F001
    assert [f["art"] for f in entwurf_pruefung.funde(text, [])] == ["link"]


@pytest.mark.parametrize("text", [
    "Wir nutzen Version 1.2.3 seit dem 24.12.2026.",
    "Im Anhang: bücher.pdf und übersicht.docx.",
    "Die IP 192.0.2.4 steht im Handbuch.",  # ohne Pfad kein Link
])
def test_gegenfaelle_zu_nackten_domains_sind_kein_fund(text):  # Gegenprüfung F001
    assert entwurf_pruefung.funde(text, []) == []


def test_adresse_mit_umlaut_bleibt_eine_adresse():  # Gegenprüfung F001 (Mailadress-Schutz)
    assert arten("Schreib an jörg.de@müller.example") == {("adresse", "jörg.de@müller.example")}


@pytest.mark.parametrize("text", ["Siehe evil\u3002example/login", "Siehe evil\uff0eexample/login",
                                  "Siehe evil\uff61example/login"])
def test_ideographischer_punkt_ist_ein_punkt(text):  # Gegenprüfung F002
    assert [f["art"] for f in entwurf_pruefung.funde(text, [])] == ["link"]


@pytest.mark.parametrize("text", [
    "Schreib an evil\ufe0f@fremd.example",  # Variationsselektor
    "Schreib an ev\u034fil@fremd.example",  # unsichtbares Kombinierzeichen
    "Schreib an ev\u0007il@fremd.example",  # Steuerzeichen
])
def test_unsichtbare_zeichen_werden_entfernt(text):  # Gegenprüfung F003
    assert [f["art"] for f in entwurf_pruefung.funde(text, [])] == ["adresse"]


@pytest.mark.parametrize("trenner", [".", "/", "\n"])
def test_iban_mit_weiteren_trennern_ist_genau_ein_iban_fund(trenner):  # Gegenprüfung F004
    text = "Bitte an " + GUTE_IBAN.replace(" ", trenner) + " überweisen"
    assert [f["art"] for f in entwurf_pruefung.funde(text, [])] == ["iban"]
    assert entwurf_pruefung.funde(text, BEKANNT) == []


def test_link_mit_port_und_pfad_auch_bei_ungelisteter_endung():  # Gegenprüfung F005
    assert [f["art"] for f in entwurf_pruefung.funde("Siehe evil.ly:8080/x", [])] == ["link"]


@pytest.mark.parametrize("text, bekannt", [
    ("Das kostet 2 Millionen Euro", "Angebot über 2 Mio. EUR"),
    ("Das kostet 5 T€", "Angebot über 5.000 EUR"),
])
def test_ausgeschriebene_vielfache_sind_ein_betrag(text, bekannt):  # Gegenprüfung F005
    assert [f["art"] for f in entwurf_pruefung.funde(text, [])] == ["betrag"]
    assert entwurf_pruefung.funde(text, [bekannt]) == []


def test_einzelnes_t_ohne_waehrung_ist_kein_betrag():  # Gegenprüfung F005 (Gegenfall)
    assert entwurf_pruefung.funde("Wir brauchen 5 T-Shirts und 3 Tausend Dank", []) == []
