"""Nachrichten wie im Messenger (#546, Entwurf 2 aus #527): eigene rechts, andere links; zu zweit kein Name, in Gruppen Vorname
(bei gleichen Vornamen mit Anfangsbuchstaben des Nachnamens, Regel wie #534) und Bildchen mit Anfangsbuchstaben; enge Folgen;
in der Blase nur die Uhrzeit, der Tag einmal als Marke; Tipp auf die Blase zeigt Absender, Kanal und volles Datum.
Alle Daten sind erfunden."""
import re
from datetime import date, datetime, timedelta

import pytest

import beispiel
from test_oberflaeche import BROWSER, HANDY, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_unterhaltung import monat, oeffnen  # noqa: F401 – monat ist eine Fixture
from test_oberflaeche_verlauf import alle, jonas  # noqa: F401 – jonas ist eine Fixture

WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONATE_KURZ = ["Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sept.", "Okt.", "Nov.", "Dez."]
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]


def ortszeit(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone()


def tagesmarke(tag: date) -> str:
    """Wie im Messenger: Heute, Gestern, Wochentag in der letzten Woche, sonst Tag und Monat (anderes Jahr mit Jahr)."""
    heute = date.today()
    abstand = (heute - tag).days
    if abstand == 0:
        return t("web.verlauf.heute")
    if abstand == 1:
        return t("web.verlauf.gestern")
    if 1 < abstand < 7:
        return WOCHENTAGE[tag.weekday()]
    return f"{tag.day}. {MONATE_KURZ[tag.month - 1]}" + (f" {tag.year}" if tag.year != heute.year else "")


def gruppe_ergaenzen(speicher, gruppe):
    """Heute in der Familie: eine zweite Ida (anderer Nachname) und zwei Nachrichten von Wolfgang innerhalb von zehn Minuten."""
    konto = speicher.unterhaltung(gruppe)["konto"]["id"]
    heute = date.today().isoformat()
    for i, (uhr, wer, text) in enumerate([
            ("09:00", ("+491713920077", "Ida Brandt"), "Ich bringe den Kartoffelsalat mit."),
            ("09:02", (beispiel.WOLFGANG_TELEFON, "Wolfgang Sommer"), "Prima."),
            ("09:05", (beispiel.WOLFGANG_TELEFON, "Wolfgang Sommer"), "Und Getränke?")]):
        speicher.rohnachricht_aufnehmen(konto, {
            "kennung": f"wa-546:{i}", "unterhaltung": {"kennung": "wa-gruppe-familie", "titel": "Familie Sommer", "art": "gruppe", "beteiligte": []},
            "zeit": f"{heute}T{uhr}:00+01:00", "richtung": "eingehend", "von": {"art": "telefon", "wert": wer[0], "name": wer[1]}, "an": [], "text": text})


@pytest.mark.parametrize("browser", BROWSER)
async def test_zu_zweit_ohne_namen_mit_uhrzeit_und_tagesmarken(dienst, jonas, browser):
    speicher, kurz = jonas
    erwartet = alle(speicher, kurz)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await oeffnen(s, kurz["whatsapp"]["id"])
        await s.locator(".detail .nachricht").nth(len(erwartet) - 1).wait_for()
        # Kein Name in der Blase, wenn er oben steht: Jonas schreibt alle fremden Nachrichten dieses Verlaufs.
        assert await s.locator(".detail .nachricht .absender").count() == 0
        # In der Blase nur die Uhrzeit (mit Kanalzeichen, der Verlauf hat drei Kanäle).
        zeiten = await s.locator(".detail .nachricht time").evaluate_all(
            "(a) => a.map((e) => [...e.childNodes].filter((k) => !k.classList?.contains('kz')).map((k) => k.textContent).join('').trim())")
        assert zeiten == [ortszeit(x["zeit"]).strftime("%H:%M") for x in erwartet]
        # Der Tag steht einmal als Marke vor seiner ersten Nachricht (vor deren Betreffzeile, wenn ein Mail-Faden beginnt).
        tage = list(dict.fromkeys(ortszeit(x["zeit"]).date() for x in erwartet))
        assert await s.locator(".detail .tagesmarke").all_inner_texts() == [tagesmarke(d) for d in tage]
        danach = await s.locator(".detail .tagesmarke").evaluate_all(
            "(a) => a.map((e) => e.nextElementSibling.classList.contains('faden') || e.nextElementSibling.classList.contains('nachricht'))")
        assert all(danach)
        # Eigene rechts, andere links.
        liste = await s.locator(".detail .nachrichten").bounding_box()
        eigen = await s.locator(".detail .nachricht.eigen").first.bounding_box()
        fremd = await s.locator(".detail .nachricht:not(.eigen)").first.bounding_box()
        assert abs((eigen["x"] + eigen["width"]) - (liste["x"] + liste["width"])) < 2
        assert abs(fremd["x"] - liste["x"]) < 2
        assert not await s.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")


@pytest.mark.parametrize("browser", BROWSER)
async def test_gruppe_mit_vorname_bildchen_und_folgen(dienst, monat, browser):
    speicher, angaben = monat
    gruppe = angaben["gruppen"]["Familie Sommer"]
    gruppe_ergaenzen(speicher, gruppe)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await oeffnen(s, gruppe)
        await s.locator(".detail .nachricht").nth(len(speicher.nachrichten(gruppe)["nachrichten"]) - 1).wait_for()
        namen = await s.locator(".detail .nachricht .absender:visible").all_inner_texts()
        # Zwei Idas: mit Anfangsbuchstaben des Nachnamens; Wolfgangs zweite Nachricht gehört zur Folge und trägt keinen Namen.
        assert namen == ["Wolfgang", "Ida S.", "Renate", "Ida B.", "Wolfgang"], namen
        bilder = await s.locator(".detail .nachricht .bild").evaluate_all(
            "(a) => a.map((e) => [e.textContent, getComputedStyle(e).visibility])")
        assert bilder == [["WS", "visible"], ["IS", "visible"], ["RS", "visible"], ["IB", "visible"], ["WS", "hidden"], ["WS", "visible"]], bilder
        prima, getraenke = s.locator(".detail .nachricht").filter(has_text="Prima."), s.locator(".detail .nachricht").filter(has_text="Und Getränke?")
        assert "weiter" in await prima.get_attribute("class") and "folge" in await getraenke.get_attribute("class")
        oben, unten = await prima.bounding_box(), await getraenke.bounding_box()
        assert unten["y"] - (oben["y"] + oben["height"]) < 4  # eng zusammen
        assert await s.locator(".detail .kz").count() == 0  # ein Kanal: kein Zeichen
        # Ein Tipp auf den Namen führt weiter zur Person, nicht ins Menü der Blase.
        assert await s.locator(".detail .nachricht .absender a.person-link").count() >= 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_tipp_auf_die_blase_zeigt_absender_kanal_und_datum(dienst, jonas, browser):
    speicher, kurz = jonas
    n = [x for x in speicher.nachrichten(kurz["whatsapp"]["id"])["nachrichten"] if x["richtung"] == "eingehend"][-1]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await oeffnen(s, kurz["whatsapp"]["id"])
        blase = s.locator(f'.detail .nachricht[data-id="{n["id"]}"]')
        await blase.locator(".text").click()
        angaben = blase.locator(".angaben")
        await angaben.wait_for()
        z = ortszeit(n["zeit"])
        text = await angaben.inner_text()
        assert "Jonas Albrecht · WhatsApp" in text, text
        assert f"{WOCHENTAGE[z.weekday()]}, {z.day}. {MONATE[z.month - 1]} {z.year}, {z:%H:%M}" in text, text
        assert re.fullmatch(r"\S+\s*\d\d:\d\d", (await blase.locator("time").inner_text()).strip())
        await s.keyboard.press("Escape")
        await angaben.wait_for(state="detached")
        # Ein zweiter Tipp schließt wieder; ein Tipp auf eine andere Blase schließt die erste.
        await blase.locator(".text").click()
        await angaben.wait_for()
        await s.locator(".detail .nachricht").first.locator(".text").click()
        await angaben.wait_for(state="detached")
        assert await s.locator(".detail .angaben").count() == 1
        # Mit der Tastatur: die Blase ist per Tab erreichbar, Enter zeigt die Angaben.
        await s.keyboard.press("Escape")
        await s.locator(".detail .angaben").wait_for(state="detached")
        await blase.focus()
        assert await blase.evaluate("(e) => e.tabIndex") == 0
        await s.keyboard.press("Enter")
        await angaben.wait_for()
