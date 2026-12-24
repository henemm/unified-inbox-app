"""Stilprofil nach Regeln aus „Gesendet“ (Issue #118, Teil von #9): Regeln, Speicher, Web-Schnittstelle, Konnektor, Messung.

Alle Daten sind erfunden: Robin Keller schreibt an ausgedachte Leute unter Adressen der reservierten Endung `.example`.
Spec: docs/specs/fast/stilprofil.md.

Schnittstelle, auf die sich diese Tests stützen:
- `inbox.stil.merkmale(text)` → {du_sie, sprache, anrede, anredewort, gruss, unterschrift, saetze} je Mail (None ohne Beleg).
- `inbox.stil.profil(texte, person=bool)` → {du_sie, sprache, anrede, gruss, unterschrift, laenge}; `texte` alt nach neu.
- `inbox.stil.stufe(saetze)` → kurz, mittel oder lang.
- `Speicher.stil(person=None, fuer_claude=False)` → {person, gilt, mails, merkmale: {merkmal: {wert, herkunft, mails,
  zuletzt, geaendert}}}.
- `Speicher.stil_messen()` → {anrede|gruss|du_sie: {treffer, versuche, quote}}.
"""
import json
import re

import pytest

from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler

try:
    from inbox import stil
except ImportError:  # vor dem Bau: jeder Test scheitert einzeln statt die ganze Datei
    stil = None

SCHLUESSEL = "nur-fuer-tests-erfunden-0123456789abcdef"
MIT = {"Authorization": "Bearer " + SCHLUESSEL}
ADRESSE = "https://posteingang.example"
MERKMALE = {"du_sie", "sprache", "anrede", "gruss", "unterschrift", "laenge"}

ICH = ("Robin Keller", "robin@keller.example")
JONAS = ("Jonas Albrecht", "jonas@albrecht-holzbau.example")
IDA = ("Ida Sommer", "ida@sommer-familie.example")
ERIKA = ("Dr. Erika Muster", "kanzlei@muster-beratung.example")
MEHMET = ("Mehmet Yilmaz", "mehmet@yilmaz-elektro.example")

DU = "Hallo {name},\n\nkannst du mir bis Freitag dein Angebot schicken? Danke dir.\n\nViele Grüße\nRobin"
SIE = ("Sehr geehrter Herr {name},\n\nkönnen Sie mir bis Freitag Ihr Angebot schicken? Vielen Dank.\n\n"
       "Mit freundlichen Grüßen\nRobin Keller")
HI_OHNE_GRUSS = "Hi {name},\n\nkommst du morgen zur Baustelle? Ich bin ab acht da.\n\nRobin"


# ---- Bausteine ------------------------------------------------------------------------------------------------------

class Bestand:
    """Ein leerer Speicher mit eigenem Konto, Postfächern und Personen; Mails gehen über „Gesendet“ hinein."""

    def __init__(self, speicher):
        self.speicher = speicher
        self.nummer = 0
        self.konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat",
                                             "nicht_fuer_claude": False})["id"]
        self.geheim = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-beirat", "bezeichnung": "Mail Beirat",
                                              "nicht_fuer_claude": True})["id"]
        self.chat = speicher.konto_anlegen({"kanal": "whatsapp", "kurzname": "whatsapp", "bezeichnung": "WhatsApp",
                                            "nicht_fuer_claude": False})["id"]
        speicher.eigene_kennung_anlegen({"art": "mail", "wert": ICH[1], "name": ICH[0]})
        speicher.eigene_kennung_anlegen({"art": "telefon", "wert": "+491713920001", "name": ICH[0]})
        self.personen = {}
        for (name, adresse), ausnahme in ((JONAS, False), (IDA, False), (ERIKA, True), (MEHMET, False)):
            self.personen[name] = speicher.person_anlegen({"name": name, "nicht_fuer_claude": ausnahme,
                                                           "kennungen": [{"art": "mail", "wert": adresse}]})["id"]

    def gesendet(self, an, text, tag=1, uhr="12:00", konto=None):
        """Eine Mail aus „Gesendet“ an (Name, Adresse); `tag` zählt ab dem 1.12.2026."""
        self.nummer += 1
        nr = self.nummer
        return self.speicher.rohnachricht_aufnehmen(konto or self.konto, {
            "kennung": f"<stil-{nr}@keller.example>", "verweise": [], "unterhaltung": {"titel": f"Planung {nr}", "art": "direkt"},
            "zeit": f"2026-12-{tag:02d}T{uhr}:00+01:00", "richtung": "ausgehend",
            "von": {"art": "mail", "wert": ICH[1], "name": ICH[0]}, "an": [{"art": "mail", "wert": an[1], "name": an[0]}],
            "betreff": f"Planung {nr}", "text": text.format(name=an[0].split()[-1] if "Sie" in text else an[0].split()[0]),
            "original": f"Gesendet/{nr}"})

    def eingehend(self, von, text, tag=1):
        self.nummer += 1
        nr = self.nummer
        return self.speicher.rohnachricht_aufnehmen(self.konto, {
            "kennung": f"<ein-{nr}@example.example>", "verweise": [], "unterhaltung": {"titel": f"Frage {nr}", "art": "direkt"},
            "zeit": f"2026-12-{tag:02d}T09:00:00+01:00", "von": {"art": "mail", "wert": von[1], "name": von[0]},
            "an": [{"art": "mail", "wert": ICH[1], "name": ICH[0]}], "betreff": f"Frage {nr}", "text": text,
            "original": f"INBOX/{nr}"})

    def chat_gesendet(self, text, tag=1):
        self.nummer += 1
        nr = self.nummer
        return self.speicher.rohnachricht_aufnehmen(self.chat, {
            "kennung": f"chat-jonas:{nr}", "unterhaltung": {"kennung": "chat-jonas", "titel": "", "art": "direkt",
                                                            "beteiligte": [{"art": "telefon", "wert": "+4917604069012", "name": "Jonas"}]},
            "zeit": f"2026-12-{tag:02d}T10:00:00+01:00", "richtung": "ausgehend",
            "von": {"art": "telefon", "wert": "+491713920001", "name": ICH[0]},
            "an": [{"art": "telefon", "wert": "+4917604069012", "name": "Jonas"}], "text": text})


@pytest.fixture
def bestand(speicher):
    return Bestand(speicher)


def werte(profil: dict) -> dict:
    return {m: e["wert"] for m, e in profil["merkmale"].items()}


# ---- AC-1: reine Regeln je Merkmal, jede mit Gegenfall ----------------------------------------------------------------

def test_du_und_gegenfall_sie():
    assert stil.merkmale(DU.format(name="Jonas"))["du_sie"] == "du"
    assert stil.merkmale(SIE.format(name="Albrecht"))["du_sie"] == "sie"


def test_sie_nur_am_satzanfang_ist_kein_beleg():
    text = "Hallo,\n\nSie kommen morgen um acht. Das passt gut.\n\nGruß\nRobin"
    assert stil.merkmale(text)["du_sie"] is None
    # „Sehr geehrte…“ allein reicht für Sie.
    assert stil.merkmale("Sehr geehrte Frau Sommer,\n\nanbei der Plan.\n\nGruß\nRobin")["du_sie"] == "sie"


def test_sprache_deutsch_und_gegenfall_englisch():
    assert stil.merkmale(DU.format(name="Jonas"))["sprache"] == "de"
    englisch = "Hi Jonas,\n\nthanks for the offer. I will send you the plan and the photos tomorrow.\n\nBest regards\nRobin"
    m = stil.merkmale(englisch)
    assert m["sprache"] == "en"
    assert m["gruss"] == "Best regards" and m["unterschrift"] == "Robin"


def test_anrede_mit_namen_und_anredewort():
    m = stil.merkmale(DU.format(name="Jonas"))
    assert m["anrede"] == "Hallo Jonas" and m["anredewort"] == "Hallo"
    m = stil.merkmale(SIE.format(name="Albrecht"))
    assert m["anrede"] == "Sehr geehrter Herr Albrecht" and m["anredewort"].startswith("Sehr geehrte")
    assert stil.merkmale("Guten Morgen Ida,\n\nwie geht es dir?\n\nLiebe Grüße\nRobin")["anredewort"] == "Guten Morgen"


def test_ohne_anrede_kein_wert():
    m = stil.merkmale("kurze Rückfrage zum Dach: Kommst du am Freitag?\n\nViele Grüße\nRobin")
    assert m["anrede"] is None and m["anredewort"] is None


def test_gruss_ohne_satzzeichen_und_unterschrift():
    m = stil.merkmale("Hallo Ida,\n\ndanke dir für alles.\n\nLiebe Grüße,\nRobin")
    assert m["gruss"] == "Liebe Grüße" and m["unterschrift"] == "Robin"
    m = stil.merkmale(SIE.format(name="Albrecht"))
    assert m["gruss"] == "Mit freundlichen Grüßen" and m["unterschrift"] == "Robin Keller"


def test_ohne_gruss_kein_wert():
    m = stil.merkmale(HI_OHNE_GRUSS.format(name="Jonas"))
    assert m["gruss"] is None and m["unterschrift"] is None


def test_zitierter_text_zaehlt_nicht():
    text = ("Hallo Ida,\n\npasst, kommst du um zwölf?\n\nViele Grüße\nRobin\n\n"
            "Am 02.12.2026 um 19:42 schrieb Ida Sommer <ida@sommer-familie.example>:\n"
            "> Sehr geehrte Damen und Herren,\n> können Sie Ihren Saal reservieren?\n> Mit freundlichen Grüßen\n> Ida")
    m = stil.merkmale(text)
    assert m["du_sie"] == "du" and m["gruss"] == "Viele Grüße" and m["unterschrift"] == "Robin"
    englisch = ("Hi Jonas,\n\nkannst du das Angebot schicken?\n\nViele Grüße\nRobin\n\n"
                "On Mon, 30 Nov 2026 at 08:00, Jonas Albrecht wrote:\n> Dear Sir,\n> could you send the plan?\n> Kind regards\n> Jonas")
    m = stil.merkmale(englisch)
    assert m["sprache"] == "de" and m["gruss"] == "Viele Grüße"
    nur_zitat = "> Sehr geehrte Frau Sommer,\n> können Sie mir helfen?\n> Mit freundlichen Grüßen"
    m = stil.merkmale(nur_zitat)
    assert m["du_sie"] is None and m["gruss"] is None


def test_saetze_zwischen_anrede_und_gruss():
    text = "Hallo Jonas,\n\nDas Angebot passt. Kannst du am Freitag kommen? Super!\n\nViele Grüße\nRobin"
    assert stil.merkmale(text)["saetze"] == 3


def test_stufen_der_laenge():
    assert [stil.stufe(n) for n in (1, 4, 5, 8, 9, 20)] == ["kurz", "kurz", "mittel", "mittel", "lang", "lang"]


def test_profil_mehrheit_und_gleichstand_juengere():
    du, sie = DU.format(name="Jonas"), SIE.format(name="Albrecht")
    assert stil.profil([du, du, sie], person=True)["du_sie"] == "du"
    assert stil.profil([du, sie], person=True)["du_sie"] == "sie"  # Gleichstand: die jüngere Mail
    assert stil.profil([sie, du], person=True)["du_sie"] == "du"


def test_profil_anrede_je_person_mit_namen_allgemein_nur_wort():
    texte = [DU.format(name="Jonas"), DU.format(name="Jonas"), HI_OHNE_GRUSS.format(name="Jonas")]
    assert stil.profil(texte, person=True)["anrede"] == "Hallo Jonas"
    assert stil.profil(texte, person=False)["anrede"] == "Hallo"


def test_profil_ohne_beleg_und_leere_mails():
    leer = stil.profil(["", "   \n  "], person=False)
    assert set(leer) == MERKMALE and all(w is None for w in leer.values())
    p = stil.profil([HI_OHNE_GRUSS.format(name="Jonas")], person=True)
    assert p["gruss"] is None and p["unterschrift"] is None and p["du_sie"] == "du"


def test_profil_laenge_median():
    def mit(saetze):
        return "Hallo Jonas,\n\n" + " ".join(["Das passt."] * saetze) + "\n\nViele Grüße\nRobin"
    assert stil.profil([mit(2), mit(3), mit(10)], person=True)["laenge"] == "kurz"
    assert stil.profil([mit(6), mit(7), mit(2)], person=True)["laenge"] == "mittel"
    assert stil.profil([mit(12), mit(9), mit(3)], person=True)["laenge"] == "lang"


# ---- AC-1, AC-2: Speicher ermittelt, allgemein und je Person -------------------------------------------------------------

def test_ermitteln_aus_gesendeten_mails(bestand):
    s = bestand.speicher
    jonas = bestand.personen["Jonas Albrecht"]
    for tag in (1, 2, 3):
        bestand.gesendet(JONAS, DU, tag=tag)
    s.stil_ermitteln(jonas)
    profil = s.stil(jonas)
    assert profil["person"] == jonas and profil["gilt"] == "person" and profil["mails"] == 3
    assert set(profil["merkmale"]) == MERKMALE
    assert werte(profil) == {"du_sie": "du", "sprache": "de", "anrede": "Hallo Jonas", "gruss": "Viele Grüße",
                             "unterschrift": "Robin", "laenge": "kurz"}


def test_nur_gesendete_mails_zaehlen(bestand):
    s = bestand.speicher
    jonas = bestand.personen["Jonas Albrecht"]
    bestand.gesendet(JONAS, DU, tag=1)
    bestand.gesendet(JONAS, DU, tag=2)
    for tag in (3, 4, 5):  # Mails von Jonas und eigene Chats prägen den eigenen Stil nicht
        bestand.eingehend(JONAS, SIE.format(name="Keller"), tag=tag)
        bestand.chat_gesendet("Sehr geehrter Herr Albrecht, können Sie kommen? Mit freundlichen Grüßen", tag=tag)
    s.stil_ermitteln(jonas)
    s.stil_ermitteln(None)
    assert s.stil(jonas)["mails"] == 2 and werte(s.stil(jonas))["du_sie"] == "du"
    allgemein = s.stil(None)
    assert allgemein["mails"] == 2 and werte(allgemein)["gruss"] == "Viele Grüße"


def test_nur_die_letzten_dreissig_mails(bestand):
    s = bestand.speicher
    for i in range(20):  # ältere Mails in Sie
        bestand.gesendet(MEHMET, SIE, tag=1, uhr=f"{8 + i // 6:02d}:{(i % 6) * 10:02d}")
    for i in range(18):  # jüngere in Du
        bestand.gesendet(IDA, DU, tag=2, uhr=f"{8 + i // 6:02d}:{(i % 6) * 10:02d}")
    s.stil_ermitteln(None)
    allgemein = s.stil(None)
    assert allgemein["mails"] == 30
    assert werte(allgemein)["du_sie"] == "du"  # über alle 38 wäre es Sie
    assert allgemein["merkmale"]["du_sie"]["zuletzt"].startswith("2026-12-02")


def test_gilt_allgemein_bis_zur_zweiten_mail(bestand):
    s = bestand.speicher
    jonas = bestand.personen["Jonas Albrecht"]
    for tag in (1, 2, 3):
        bestand.gesendet(IDA, DU, tag=tag)
    bestand.gesendet(JONAS, HI_OHNE_GRUSS, tag=4)
    bestand.gesendet(JONAS, "", tag=5)  # ohne Text zählt nicht
    s.stil_alle()
    profil = s.stil(jonas)
    assert profil["gilt"] == "allgemein"
    assert werte(profil)["anrede"] == "Hallo" and werte(profil)["gruss"] == "Viele Grüße"
    bestand.gesendet(JONAS, HI_OHNE_GRUSS, tag=6)
    s.stil_alle()
    profil = s.stil(jonas)
    assert profil["gilt"] == "person" and profil["mails"] == 2
    assert werte(profil)["anrede"] == "Hi Jonas"
    assert werte(profil)["gruss"] == "Viele Grüße"  # die Person hat keinen Gruß: es bleibt der allgemeine


def test_allgemeines_profil_aus_allen_gesendeten(bestand):
    s = bestand.speicher
    bestand.gesendet(IDA, DU, tag=1)
    bestand.gesendet(JONAS, DU, tag=2)
    bestand.gesendet(MEHMET, DU, tag=3)
    s.stil_alle()
    allgemein = s.stil(None)
    assert allgemein["gilt"] == "allgemein" and allgemein["person"] is None and allgemein["mails"] == 3
    assert werte(allgemein)["anrede"] == "Hallo" and werte(allgemein)["du_sie"] == "du"
    assert s.stil(bestand.personen["Ida Sommer"])["gilt"] == "allgemein"


def test_herkunft_ermittelt_mit_zahl_und_zeit(bestand):
    s = bestand.speicher
    jonas = bestand.personen["Jonas Albrecht"]
    bestand.gesendet(JONAS, DU, tag=3)
    bestand.gesendet(JONAS, DU, tag=7, uhr="15:30")
    s.stil_ermitteln(jonas)
    anrede = s.stil(jonas)["merkmale"]["anrede"]
    assert anrede["herkunft"] == "ermittelt" and anrede["mails"] == 2
    assert anrede["zuletzt"].startswith("2026-12-07") and not anrede["geaendert"]


# ---- AC-3, AC-4: Ändern und „Wie ermittelt“ ---------------------------------------------------------------------------

def test_aendern_gilt_sofort_und_wird_nie_ueberschrieben(bestand):
    s = bestand.speicher
    jonas = bestand.personen["Jonas Albrecht"]
    bestand.gesendet(JONAS, DU, tag=1)
    bestand.gesendet(JONAS, DU, tag=2)
    s.stil_ermitteln(jonas)
    s.stil_aendern(jonas, "anrede", "Moin Jonas", wer="ich")
    anrede = s.stil(jonas)["merkmale"]["anrede"]
    assert anrede["wert"] == "Moin Jonas" and anrede["herkunft"] == "geaendert" and anrede["geaendert"]
    bestand.gesendet(JONAS, DU, tag=3)
    s.stil_ermitteln(jonas)
    s.stil_alle()
    profil = s.stil(jonas)
    assert profil["merkmale"]["anrede"]["wert"] == "Moin Jonas" and profil["merkmale"]["anrede"]["herkunft"] == "geaendert"
    assert profil["mails"] == 3 and profil["merkmale"]["gruss"]["mails"] == 3  # die übrigen Merkmale rechnen weiter


def test_aendern_allgemein(bestand):
    s = bestand.speicher
    bestand.gesendet(IDA, DU, tag=1)
    s.stil_ermitteln(None)
    s.stil_aendern(None, "du_sie", "sie", wer="ich")
    s.stil_aendern(None, "laenge", "lang", wer="ich")
    s.stil_ermitteln(None)
    assert werte(s.stil(None))["du_sie"] == "sie" and werte(s.stil(None))["laenge"] == "lang"


def test_aendern_prueft_werte_und_wer(bestand):
    s = bestand.speicher
    jonas = bestand.personen["Jonas Albrecht"]
    bestand.gesendet(JONAS, DU, tag=1)
    bestand.gesendet(JONAS, DU, tag=2)
    s.stil_ermitteln(jonas)
    vorher = s.stil(jonas)
    for merkmal, wert in (("du_sie", "ihr"), ("sprache", "fr"), ("laenge", "sehr lang"), ("anrede", "x" * 81),
                          ("farbe", "blau"), ("unterschrift", 5)):
        with pytest.raises(Fehler):
            s.stil_aendern(jonas, merkmal, wert, wer="ich")
    with pytest.raises(Fehler) as fehler:
        s.stil_aendern(jonas, "anrede", "Moin Jonas", wer="claude")
    assert fehler.value.code == "nur_ich"
    with pytest.raises(Fehler) as fehler:
        s.stil_zuruecksetzen(jonas, "anrede", wer="claude")
    assert fehler.value.code == "nur_ich"
    assert s.stil(jonas) == vorher
    s.stil_aendern(jonas, "anrede", "y" * 80, wer="ich")  # genau 80 Zeichen gehen
    with pytest.raises(Fehler):
        s.stil_aendern(999999, "anrede", "Moin", wer="ich")


def test_zuruecksetzen_stellt_ermittelten_wert_her(bestand):
    s = bestand.speicher
    jonas = bestand.personen["Jonas Albrecht"]
    bestand.gesendet(JONAS, DU, tag=1)
    bestand.gesendet(JONAS, DU, tag=4, uhr="18:00")
    s.stil_ermitteln(jonas)
    s.stil_aendern(jonas, "anrede", "Moin Jonas", wer="ich")
    s.stil_aendern(jonas, "gruss", "Bis bald", wer="ich")
    s.stil_zuruecksetzen(jonas, "anrede", wer="ich")
    profil = s.stil(jonas)
    anrede = profil["merkmale"]["anrede"]
    assert anrede["wert"] == "Hallo Jonas" and anrede["herkunft"] == "ermittelt"
    assert anrede["mails"] == 2 and anrede["zuletzt"].startswith("2026-12-04") and not anrede["geaendert"]
    assert profil["merkmale"]["gruss"]["wert"] == "Bis bald"  # nur das genannte Merkmal
    s.stil_zuruecksetzen(jonas, None, wer="ich")  # alle Merkmale
    assert werte(s.stil(jonas))["gruss"] == "Viele Grüße"
    assert all(e["herkunft"] == "ermittelt" for e in s.stil(jonas)["merkmale"].values())


# ---- AC-5: Nicht für Claude -------------------------------------------------------------------------------------------

def test_person_nicht_fuer_claude_unbekannt_fuer_claude(bestand):
    s = bestand.speicher
    erika = bestand.personen["Dr. Erika Muster"]
    bestand.gesendet(ERIKA, SIE, tag=1)
    bestand.gesendet(ERIKA, SIE, tag=2)
    s.stil_alle()
    assert s.stil(erika)["gilt"] == "person" and werte(s.stil(erika))["du_sie"] == "sie"
    with pytest.raises(Fehler) as verborgen:
        s.stil(erika, fuer_claude=True)
    with pytest.raises(Fehler) as unbekannt:
        s.stil(999999, fuer_claude=True)
    assert verborgen.value.code == unbekannt.value.code == "unbekannt"


def test_konto_nicht_fuer_claude_fliesst_nicht_ins_allgemeine_fuer_claude(bestand):
    s = bestand.speicher
    for tag in (1, 2, 3):
        bestand.gesendet(MEHMET, SIE, tag=tag, konto=bestand.geheim)
    bestand.gesendet(IDA, DU, tag=4)
    bestand.gesendet(JONAS, DU, tag=5)
    s.stil_alle()
    fuer_mich = s.stil(None)
    fuer_claude = s.stil(None, fuer_claude=True)
    assert fuer_mich["mails"] == 5 and werte(fuer_mich)["du_sie"] == "sie"
    assert fuer_claude["mails"] == 2 and werte(fuer_claude)["du_sie"] == "du"
    assert werte(fuer_claude)["gruss"] == "Viele Grüße"


# ---- AC-6: Web-Schnittstelle und Konnektor -----------------------------------------------------------------------------

@pytest.fixture
async def dienst(aiohttp_client, bestand):
    s = bestand.speicher
    for tag in (1, 2, 3):
        bestand.gesendet(IDA, DU, tag=tag)
    bestand.gesendet(JONAS, DU, tag=4)
    bestand.gesendet(JONAS, DU, tag=5)
    bestand.gesendet(ERIKA, SIE, tag=6)
    bestand.gesendet(ERIKA, SIE, tag=7)
    s.stil_alle()
    _, schluessel = s.zugang_anlegen("schluessel", "Claude Code am iMac")
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), s)
    return await aiohttp_client(app), bestand, schluessel


async def lesen(client, pfad, status=200):
    antwort = await client.get(pfad, headers=MIT)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


async def schreiben(client, pfad, daten=None, status=200):
    antwort = await client.post(pfad, json=daten, headers=MIT)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


async def werkzeug(client, schluessel, name, eingaben=None):
    """tools/call am Konnektor; gibt (Text, isError) zurück."""
    antwort = await client.post("/mcp", headers={"Authorization": "Bearer " + schluessel}, json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": eingaben or {}}})
    assert antwort.status == 200, await antwort.text()
    ergebnis = (await antwort.json())["result"]
    return "\n".join(t["text"] for t in ergebnis["content"] if t["type"] == "text"), bool(ergebnis.get("isError"))


async def test_web_liest_allgemein_und_person(dienst):
    client, bestand, _ = dienst
    s = bestand.speicher
    jonas = bestand.personen["Jonas Albrecht"]
    assert (await lesen(client, "/api/stil"))["stil"] == s.stil(None)
    assert (await lesen(client, f"/api/personen/{jonas}/stil"))["stil"] == s.stil(jonas)
    await lesen(client, "/api/personen/999999/stil", status=404)
    erika = bestand.personen["Dr. Erika Muster"]
    assert werte((await lesen(client, f"/api/personen/{erika}/stil"))["stil"])["du_sie"] == "sie"  # der Betreiber sieht es


async def test_web_aendert_und_setzt_zurueck(dienst):
    client, bestand, _ = dienst
    s = bestand.speicher
    jonas = bestand.personen["Jonas Albrecht"]
    antwort = await schreiben(client, f"/api/personen/{jonas}/stil/aendern", {"merkmal": "anrede", "wert": "Moin Jonas"})
    assert antwort["stil"]["merkmale"]["anrede"]["wert"] == "Moin Jonas"
    assert s.stil(jonas)["merkmale"]["anrede"]["herkunft"] == "geaendert"
    await schreiben(client, f"/api/personen/{jonas}/stil/aendern", {"merkmal": "du_sie", "wert": "ihr"}, status=400)
    await schreiben(client, f"/api/personen/{jonas}/stil/aendern", {"merkmal": "anrede"}, status=400)
    await schreiben(client, f"/api/personen/{jonas}/stil/aendern", {"merkmal": "anrede", "wert": "x", "x": 1}, status=400)
    antwort = await schreiben(client, f"/api/personen/{jonas}/stil/zuruecksetzen", {"merkmal": "anrede"})
    assert antwort["stil"]["merkmale"]["anrede"]["wert"] == "Hallo Jonas"
    await schreiben(client, "/api/stil/aendern", {"merkmal": "gruss", "wert": "Bis bald"})
    assert werte(s.stil(None))["gruss"] == "Bis bald"
    await schreiben(client, "/api/stil/zuruecksetzen", {})
    assert werte(s.stil(None))["gruss"] == "Viele Grüße"


async def test_konnektor_liest_dieselben_werte(dienst):
    client, bestand, schluessel = dienst
    s = bestand.speicher
    jonas = bestand.personen["Jonas Albrecht"]
    text, fehler = await werkzeug(client, schluessel, "stil_lesen", {"person": jonas})
    assert not fehler
    web = (await lesen(client, f"/api/personen/{jonas}/stil"))["stil"]
    assert web == s.stil(jonas, fuer_claude=True)
    for merkmal in ("anrede", "gruss", "unterschrift", "sprache", "laenge"):
        assert str(web["merkmale"][merkmal]["wert"]) in text
    text, fehler = await werkzeug(client, schluessel, "stil_lesen")
    assert not fehler and "Viele Grüße" in text and "Hallo" in text


async def test_konnektor_person_nicht_fuer_claude_wie_unbekannt(dienst):
    client, bestand, schluessel = dienst
    erika = bestand.personen["Dr. Erika Muster"]
    nie, fehler = await werkzeug(client, schluessel, "stil_lesen", {"person": 999999})
    assert fehler
    text, fehler = await werkzeug(client, schluessel, "stil_lesen", {"person": erika})
    assert fehler and text == nie and "Erika" not in text and "Mit freundlichen Grüßen" not in text


async def test_konnektor_hat_kein_werkzeug_zum_aendern(dienst):
    client, bestand, schluessel = dienst
    from inbox import konnektor
    assert "stil_lesen" in konnektor.WERKZEUGE
    assert [n for n in konnektor.WERKZEUGE if "stil" in n] == ["stil_lesen"]
    antwort = await client.post("/mcp", headers={"Authorization": "Bearer " + schluessel},
                                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    namen = [w["name"] for w in (await antwort.json())["result"]["tools"]]
    assert "stil_lesen" in namen and not any(n != "stil_lesen" and "stil" in n for n in namen)
    jonas = bestand.personen["Jonas Albrecht"]
    vorher = bestand.speicher.stil(jonas)
    for name in ("stil_aendern", "stil_zuruecksetzen"):
        _, fehler = await werkzeug(client, schluessel, name, {"person": jonas, "merkmal": "anrede", "wert": "Moin"})
        assert fehler
    _, fehler = await werkzeug(client, schluessel, "stil_lesen", {"person": jonas, "wert": "Moin"})
    assert fehler
    assert bestand.speicher.stil(jonas) == vorher


# ---- AC-7: Messung ------------------------------------------------------------------------------------------------------

def test_messen_treffer_versuche_quote_ohne_inhalte(bestand):
    s = bestand.speicher
    for tag in range(1, 6):  # fünf gleiche Mails, dann eine, die abweicht
        bestand.gesendet(JONAS, DU, tag=tag)
    bestand.gesendet(JONAS, SIE, tag=6)
    bericht = s.stil_messen()
    assert set(bericht) == {"anrede", "gruss", "du_sie"}
    for merkmal, eintrag in bericht.items():
        assert set(eintrag) == {"treffer", "versuche", "quote"}
        # Die erste Mail hat kein Profil vor sich; die zweite bis fünfte treffen, die sechste nicht.
        assert eintrag["versuche"] == 5 and eintrag["treffer"] == 4, merkmal
        assert eintrag["quote"] == pytest.approx(0.8, abs=0.01)
    roh = json.dumps(bericht, ensure_ascii=False)
    for inhalt in ("Hallo", "Jonas", "Grüße", "Robin", "Angebot", "@", "example"):
        assert inhalt not in roh
    assert not re.search(r"[A-Za-zÄÖÜäöüß]{3,}", re.sub(r'"(anrede|gruss|du_sie|treffer|versuche|quote)"', "", roh))


def test_messen_nur_wo_das_profil_einen_wert_hatte(bestand):
    s = bestand.speicher
    bestand.gesendet(JONAS, HI_OHNE_GRUSS, tag=1)
    bestand.gesendet(JONAS, DU, tag=2)
    bestand.gesendet(JONAS, DU, tag=3)
    bericht = s.stil_messen()
    # Vor der zweiten Mail kennt das Profil keinen Gruß, erst vor der dritten.
    assert bericht["gruss"]["versuche"] == 1 and bericht["gruss"]["treffer"] == 1
    assert bericht["anrede"]["versuche"] == 2 and bericht["du_sie"]["versuche"] == 2


def test_messen_auf_leerem_bestand(bestand):
    bericht = bestand.speicher.stil_messen()
    assert all(e["versuche"] == 0 and e["treffer"] == 0 for e in bericht.values())


def test_abruf_stoesst_das_ermitteln_an(bestand):
    s = bestand.speicher
    jonas = bestand.personen["Jonas Albrecht"]
    roh = [{"kennung": f"<abruf-{nr}@keller.example>", "verweise": [], "unterhaltung": {"titel": "Dach", "art": "direkt"},
            "zeit": f"2026-12-0{nr}T12:00:00+01:00", "richtung": "ausgehend", "von": {"art": "mail", "wert": ICH[1], "name": ICH[0]},
            "an": [{"art": "mail", "wert": JONAS[1], "name": JONAS[0]}], "betreff": "Dach", "text": DU.format(name="Jonas"),
            "original": f"Gesendet/abruf-{nr}"} for nr in (1, 2)]
    s.abschnitt_aufnehmen(bestand.konto, roh)
    assert s.stil(jonas)["gilt"] == "person" and werte(s.stil(jonas))["anrede"] == "Hallo Jonas"
    assert s.stil(None)["mails"] == 2


# ---- Befunde der Prüfung (Adversary F001 bis F004) ---------------------------------------------------------------------

def test_person_fuer_claude_ohne_mails_aus_ausgenommenem_konto(bestand):
    s = bestand.speicher
    jonas = bestand.personen["Jonas Albrecht"]
    bestand.gesendet(JONAS, HI_OHNE_GRUSS, tag=1)
    bestand.gesendet(JONAS, SIE, tag=2, konto=bestand.geheim)
    bestand.gesendet(JONAS, SIE, tag=3, konto=bestand.geheim)
    s.stil_alle()
    fuer_mich = s.stil(jonas)
    assert fuer_mich["mails"] == 3 and fuer_mich["gilt"] == "person" and werte(fuer_mich)["unterschrift"] == "Robin Keller"
    fuer_claude = s.stil(jonas, fuer_claude=True)
    assert fuer_claude["mails"] == 1 and fuer_claude["gilt"] == "allgemein"
    assert werte(fuer_claude)["unterschrift"] != "Robin Keller" and werte(fuer_claude)["du_sie"] == "du"
    assert "Robin Keller" not in json.dumps(fuer_claude, ensure_ascii=False)


def test_claude_sicht_folgt_der_freigabe_sofort(bestand):
    s = bestand.speicher
    bestand.gesendet(IDA, DU, tag=1)
    bestand.gesendet(MEHMET, SIE, tag=2)
    s.stil_alle()
    assert s.stil(None, fuer_claude=True)["mails"] == 2
    s.person_aendern(bestand.personen["Mehmet Yilmaz"], {"nicht_fuer_claude": True})
    claude = s.stil(None, fuer_claude=True)
    assert claude["mails"] == 1 and werte(claude)["du_sie"] == "du"
    s.konto_nicht_fuer_claude(bestand.konto, True)
    claude = s.stil(None, fuer_claude=True)
    assert claude["mails"] == 0 and all(w is None for w in werte(claude).values())
    s.konto_nicht_fuer_claude(bestand.konto, False)
    s.person_aendern(bestand.personen["Mehmet Yilmaz"], {"nicht_fuer_claude": False})
    assert s.stil(None, fuer_claude=True)["mails"] == 2
    assert s.stil(None)["mails"] == 2  # für den Betreiber zählt immer alles


def test_unterschrift_nur_aus_zeichen_ist_kein_wert():
    m = stil.merkmale("Hallo Ida,\n\ndanke dir.\n\nViele Grüße\n-- ")
    assert m["gruss"] == "Viele Grüße" and m["unterschrift"] is None
    m = stil.merkmale("Hallo Ida,\n\ndanke dir.\n\nViele Grüße\n-- \nRobin")
    assert m["unterschrift"] == "Robin"
    assert stil.profil(["Hallo Ida,\n\ndanke dir.\n\nViele Grüße\n--"] * 2 + [DU.format(name="Ida")], person=True)["unterschrift"] == "Robin"


def test_am_montag_schrieb_im_fliesstext_ist_kein_zitatkopf():
    text = ("Hallo Ida,\n\nAm Montag schrieb ich dir schon, dass du den Saal reservieren kannst.\nKommst du um zwölf?\n\n"
            "Viele Grüße\nRobin")
    m = stil.merkmale(text)
    assert m["gruss"] == "Viele Grüße" and m["unterschrift"] == "Robin" and m["saetze"] == 2
    englisch = "Hi Jonas,\n\nOn Monday I wrote you about the roof. Could you check it?\n\nBest regards\nRobin"
    assert stil.merkmale(englisch)["gruss"] == "Best regards"
