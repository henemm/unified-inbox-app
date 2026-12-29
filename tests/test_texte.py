"""Textkataloge: gleiche Schlüssel, gleiche Platzhalter, ein Text zu jedem Fehler."""
import re
import string
from pathlib import Path

import pytest

from inbox import regeln, texte
from test_nachschlagen import WORTLAUTE

PAKET = Path(texte.__file__).parent


def platzhalter(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_beide_kataloge_haben_dieselben_schluessel_und_platzhalter():
    # AC-26
    de, en = texte.KATALOGE["de"], texte.KATALOGE["en"]
    assert set(de) == set(en)
    assert set(texte.KATALOGE) == set(regeln.SPRACHEN)
    for schluessel in de:
        assert platzhalter(de[schluessel]) == platzhalter(en[schluessel]), schluessel
        assert de[schluessel].strip() and en[schluessel].strip(), schluessel


def test_zu_jedem_fehler_im_paket_gibt_es_einen_text():
    # AC-27: jeder Code, der irgendwo im Paket als Fehler("…") oder als Fehlercode einer Prüfung vorkommt.
    codes = set()
    for datei in PAKET.glob("*.py"):
        if datei.name.startswith("texte"):
            continue
        quelltext = datei.read_text(encoding="utf-8")
        codes |= set(re.findall(r'Fehler\("([a-z_]+)"', quelltext))
        codes |= set(re.findall(r'text_lesen\(.*?, \d+, "([a-z_]+)"', quelltext))  # text_lesen(wert, laenge, "code")
        codes |= set(re.findall(r'code: str = "([a-z_]+)"', quelltext))
    assert len(codes) > 15
    assert not {c for c in codes if "fehler." + c not in texte.KATALOGE["de"]}
    # Und umgekehrt steht kein Fehlertext im Katalog, den niemand mehr auslöst.
    assert not {k for k in texte.KATALOGE["de"] if k.startswith("fehler.") and k.removeprefix("fehler.") not in codes}


def test_kataloge_nennen_jeden_kanal_und_jede_art():
    for sprache in regeln.SPRACHEN:
        for kanal in regeln.KANAELE:
            assert texte.text(sprache, "kanal." + kanal)
        for art in regeln.UNTERHALTUNG_ARTEN:
            assert texte.text(sprache, "art." + art)
        for richtung in regeln.RICHTUNGEN:
            assert texte.text(sprache, "richtung." + richtung)
        for zustand in regeln.KONTO_ZUSTAENDE:
            assert texte.text(sprache, "zustand." + zustand)
        for grund in regeln.ZUSTAND_GRUENDE:
            assert texte.text(sprache, "stoerung." + grund)
    # Und umgekehrt hängt jeder solche Text an einer Liste im Code (die drei Stände einer Gruppe stehen hier fest).
    erwartet = ({"kanal." + k for k in regeln.KANAELE} | {"art." + a for a in regeln.UNTERHALTUNG_ARTEN}
                | {"richtung." + r for r in regeln.RICHTUNGEN} | {"zustand." + z for z in regeln.KONTO_ZUSTAENDE}
                | {"gruppe.offen", "gruppe.ja", "gruppe.nein"}
                | {"zuordnung." + z for z in regeln.ZUORDNUNG_STAENDE if z and z != "vergessen"}
                | {"grund." + g for g in regeln.VORSCHLAG_GRUENDE} | {"stoerung." + g for g in regeln.ZUSTAND_GRUENDE} | {"vorschlag." + v for v in regeln.VORSCHLAG_STAENDE}
                | {"verlauf." + v for v in regeln.VERLAUF_PERSON} | {"offen.wartet_auf_mich", "offen.ich_warte"} | set(WORTLAUTE)
                | {"termin_notiz." + t for t in ("anfang", "ende", "zeile", "zeile_ohne_herkunft", "weitere")})
    assert {k for k in texte.KATALOGE["de"] if not k.startswith(("fehler.", "betrieb.", "konnektor.", "google.", "oauth.", "web."))} == erwartet


def test_text_mit_angaben_und_rueckfall_auf_deutsch():
    assert texte.text("de", "fehler.anzahl", hoechstens=200) == "Bitte eine Anzahl zwischen 1 und 200 angeben."
    assert texte.text("en", "fehler.anzahl", hoechstens=200) == "Please give a number between 1 and 200."
    assert texte.text("fr", "fehler.unbekannt") == texte.text("de", "fehler.unbekannt")
    with pytest.raises(KeyError):
        texte.text("de", "gibt.es.nicht")


def test_sprache_aus_dem_kopf_der_anfrage():
    assert texte.sprache_aus_kopf("en-GB,en;q=0.9,de;q=0.8") == "en"
    assert texte.sprache_aus_kopf("fr-FR, de;q=0.5") == "de"
    assert texte.sprache_aus_kopf("fr") == "de"
    assert texte.sprache_aus_kopf(None) == "de"


# AC-9 (#87): die Texte der Inbox „Persönlich“, wörtlich wie im freigegebenen Entwurf und in docs/offene-entscheidungen.md.
PERSOENLICH = {
    "web.eingang.ausgeblendet": ("{n} ausgeblendet", "{n} hidden"),
    "web.eingang.doch": ("Doch persönlich", "Mark as personal"),
    "web.eingang.doch_erklaerung": ("„Doch persönlich“ gilt für diesen Absender dauerhaft.",
                                    "“Mark as personal” applies to this sender permanently."),
    "web.eingang.doch_hinweis": ("{name} gilt jetzt dauerhaft als persönlich.", "{name} now always counts as personal."),
    "web.eingang.zuruecknehmen": ("Zurücknehmen", "Undo"),
    "web.unterhaltung.warten": ("Ich warte auf Antwort", "I'm waiting for a reply"),
    "web.unterhaltung.nicht_mehr_warten": ("Nicht mehr warten", "Stop waiting"),
    "web.unterhaltung.abhaken": ("Erledigt, keine Antwort nötig", "Done, no reply needed"),
    "web.unterhaltung.wieder_offen": ("Wieder offen", "Reopen"),
}


def test_texte_der_inbox_persoenlich_nur_im_katalog():
    app = re.sub(r"^\s*//.*$", "", (PAKET / "oberflaeche" / "app.js").read_text(encoding="utf-8"), flags=re.M)  # ohne Kommentare
    for schluessel, (de, en) in PERSOENLICH.items():
        assert (texte.KATALOGE["de"].get(schluessel), texte.KATALOGE["en"].get(schluessel)) == (de, en), schluessel
        assert platzhalter(de) == platzhalter(en), schluessel
        assert de not in app and en not in app, schluessel


# AC-11 (#120): die Texte für Antworten, Deutsch wörtlich wie freigegeben (PO, 24.12.2026) bzw. vom Tech Lead ergänzt;
# Englisch muss es mit denselben Platzhaltern geben. docs/specs/fast/antworten-web-unterhaltung.md
ANTWORTEN = {
    "web.antwort.titel": "✦ Entwurf von Claude – noch nicht gesendet",
    "web.antwort.an": "An",
    "web.antwort.von": "Von",
    "web.antwort.betreff": "Betreff",
    "web.antwort.stimmt_das": "Stimmt das?",  # #628, PO 29.12.2026
    "web.antwort.senden": "Senden …",
    "web.antwort.bearbeiten": "Bearbeiten",
    "web.antwort.verwerfen": "Verwerfen",
    "web.antwort.rueckfrage": "Diese Mail senden?",
    "web.antwort.rueckfrage_text": "Gesendet lässt sie sich nicht zurückholen.",
    "web.antwort.senden_jetzt": "Jetzt senden",
    "web.antwort.abbrechen": "Abbrechen",
    "web.antwort.gesendet": "Gesendet an {adresse}. Steht im Ausgang.",
    "web.antwort.ausgang_ansehen": "Ausgang ansehen",
    "web.antwort.eigene": "Deine Antwort",
    "web.antwort.eigene_stil": "Anrede und Gruß aus deinem Stil mit {name}: {du_sie}. Den Text schreibst du.",
    "web.antwort.behalten": "Als Entwurf behalten",
    "web.antwort.pruefen": "Prüfe diesen Entwurf genau",
    "web.antwort.fund.adresse": "Er nennt eine Adresse, die zu niemandem in dieser Unterhaltung gehört: {wert}.",
    "web.antwort.fund.link": "Er nennt einen Link, der in dieser Unterhaltung nicht vorkommt: {wert}.",
    "web.antwort.fund.telefon": "Er nennt eine Telefonnummer, die zu niemandem in dieser Unterhaltung gehört: {wert}.",
    "web.antwort.fund.iban": "Er nennt eine Kontonummer, die in dieser Unterhaltung nicht vorkommt: {wert}.",
    "web.antwort.fund.betrag": "Er nennt einen Betrag, der in dieser Unterhaltung nicht vorkommt: {wert}.",
    "web.antwort.empfaenger_bleibt": "Der Empfänger bleibt {name}.",
    "web.antwort.beleg_eins": "{n} Nachricht",
    "web.antwort.beleg_mehr": "{n} Nachrichten",
    "web.antwort.sichern": "Sichern",
    "web.antwort.verworfen": "Entwurf verworfen",  # #629, PO 29.12.2026
    "web.antwort.noch_keine": "Noch keine Antwort.",  # #629, PO 29.12.2026
    "web.antwort.antworten": "Antworten",  # #629, PO 29.12.2026
}


def test_texte_der_antworten_wortlich_und_nur_im_katalog():
    de, en = texte.KATALOGE["de"], texte.KATALOGE["en"]
    app = re.sub(r"^\s*//.*$", "", (PAKET / "oberflaeche" / "app.js").read_text(encoding="utf-8"), flags=re.M)  # ohne Kommentare
    assert {s for s in de if s.startswith("web.antwort.")} == {s for s in ANTWORTEN if s.startswith("web.antwort.")}
    for schluessel, wortlaut in ANTWORTEN.items():
        assert de.get(schluessel) == wortlaut, schluessel
        assert schluessel in en and en[schluessel].strip(), schluessel
        assert platzhalter(en[schluessel]) == platzhalter(wortlaut), schluessel
        # Sichtbarer Text steht nie in app.js (kurze Wörter wie „An“ prüft nur der Katalog).
        if len(wortlaut) > 8 and " " in wortlaut:
            assert wortlaut not in app and en[schluessel] not in app, schluessel
        elif len(wortlaut) > 8:  # ein einzelnes Wort („Antworten“ steckt auch in Funktionsnamen): nicht als Zeichenkette
            assert not re.search(r"""['"`]""" + re.escape(wortlaut) + r"""['"`]""", app), schluessel


# #350 (Variante b, PO 27.12.2026): Texte des Entwurfs für Chat-Kanäle, wörtlich wie im Issue festgehalten.
ENTWURF_CHAT = {
    "web.entwurf.kopieren": "Kopieren",
    "web.entwurf.kopieren_oeffnen": "Kopieren und {kanal} öffnen",
    "web.entwurf.kopiert": "Kopiert.",
    "web.entwurf.chat_hinweis": "Zum Kopieren: Über {kanal} sendet Claude nicht. Text kopieren und dort selbst einfügen.",
}


def test_texte_des_chat_entwurfs_wortlich_und_nur_im_katalog():
    de, en = texte.KATALOGE["de"], texte.KATALOGE["en"]
    app = re.sub(r"^\s*//.*$", "", (PAKET / "oberflaeche" / "app.js").read_text(encoding="utf-8"), flags=re.M)
    assert {s for s in de if s.startswith("web.entwurf.")} == set(ENTWURF_CHAT)
    for schluessel, wortlaut in ENTWURF_CHAT.items():
        assert de.get(schluessel) == wortlaut, schluessel
        assert schluessel in en and en[schluessel].strip() and platzhalter(en[schluessel]) == platzhalter(wortlaut), schluessel
        if len(wortlaut) > 8:
            assert wortlaut not in app and en[schluessel] not in app, schluessel
