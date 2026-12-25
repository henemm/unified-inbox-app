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
