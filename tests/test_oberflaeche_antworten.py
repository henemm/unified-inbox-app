"""Antworten in der Unterhaltung im echten Browser: Entwurfskarte unter der Mail, Schutzkarte, eigene Antwort, Senden
mit Rückfrage (Issue #120; die Marke in Today entfiel mit #421).

Die Kennungen AC-… verweisen auf docs/specs/fast/antworten-web-unterhaltung.md. Der Dienst läuft auf einem lokalen Port
mit einem Postfach, das an den Test-SMTP-Server (tests/smtp_server.py) sendet und im nachgestellten Postfach
(tests/postfach.py) ablegt. Entwürfe von Claude legt der Test über den Speicher an. Alle Namen und Adressen sind erfunden.
"""
import email
import email.policy
import email.utils
import json
import re
import socket
from datetime import datetime, timedelta, timezone

import pytest
from aiohttp import web

from inbox import abruf_mail, texte_de
from inbox.dienst import ANMELDUNG, app_bauen
from inbox.einstellungen import Einstellungen
from test_dienst import SCHLUESSEL
from test_oberflaeche import HANDY, RECHNER, axe_modul, seite, sitzung_aus_kopf
from test_senden import ANNA, KENNUNG, aufnehmen, rohmail
from test_senden_schnittstelle import imap, smtp, zugang  # noqa: F401 (Fixtures)

BROWSER = ("chromium",)
KARTE = ".detail .entwurf"            # Entwurf von Claude unter der beantworteten Mail
EIGENE = ".detail .eigene-antwort"    # Block „Deine Antwort“
SCHUTZ = ".schutzkarte"
RUECKFRAGE = "dialog.senden-fenster[open]"  # Fenster in der Mitte (#626); geschlossen ist es weg
GESENDET = ".detail .gesendet"

BO = "bo@beispiel.example"
FREMD = "fremd@andere.example"
KONTO = "Mail privat"
ENTWURF = "Hallo Frau Beispiel,\n\nDonnerstag um zehn passt mir gut.\n\nViele Grüße\nRobin"
ANNAHME = "Gemeint ist der Donnerstag dieser Woche."
ANREDE, GRUSS, UNTERSCHRIFT = "Hallo Frau Beispiel", "Viele Grüße", "Robin"


def t(schluessel: str, **angaben) -> str:
    """Der deutsche Text des Katalogs, Platzhalter ersetzt (wie die Seite sie füllt)."""
    text = texte_de.TEXTE[schluessel]
    for name, wert in angaben.items():
        text = text.replace("{" + name + "}", str(wert))
    return text


# ---- Daten -------------------------------------------------------------------------------------------------------------

def _datum(stunden: int) -> bytes:
    return email.utils.format_datetime(datetime.now(timezone.utc) - timedelta(hours=stunden)).encode()


def mail(speicher, konto, stunden: int = 48, **angaben) -> int:
    """Eine eingehende Mail (wie tests/test_senden.rohmail), `stunden` vor jetzt, damit sie in „Wartet auf dich“ steht."""
    roh = rohmail(**angaben).replace(b"Tue, 22 Dec 2026 10:00:00 +0100", _datum(stunden))
    return aufnehmen(speicher, konto, roh)


def unterhaltung_von(speicher, nachricht: int) -> int:
    return speicher.nachricht(nachricht)["unterhaltung"]


def claude(speicher, nachricht: int, text: str = ENTWURF, annahmen=(ANNAHME,)) -> dict:
    return speicher.entwurf_anlegen(nachricht, text, "claude", list(annahmen), [nachricht])


@pytest.fixture
def anna(speicher):
    """Ein Postfach mit Senden und eine direkte Mail von Anna; Anna ist eine Person mit Stil „Sie“.
    Liefert (Speicher, Konto, Nummer der Mail, Unterhaltung, Person)."""
    konto = abruf_mail.konto_einrichten(speicher, zugang())
    nummer = mail(speicher, konto)
    person = speicher.nachricht(nummer)["von"]["person"]["id"]
    for merkmal, wert in (("du_sie", "sie"), ("anrede", ANREDE), ("gruss", GRUSS), ("unterschrift", UNTERSCHRIFT)):
        speicher.stil_aendern(person, merkmal, wert)
    return speicher, konto, nummer, unterhaltung_von(speicher, nummer), person


@pytest.fixture
async def dienst(speicher, smtp, imap):  # noqa: F811
    """(Adresse, Anmeldung) eines echten Dienstes auf einem freien lokalen Port, mit Postfach und Test-SMTP."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    adresse = f"http://localhost:{port}"
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=adresse, postfaecher=(zugang(),), mail_takt=3600),
                    speicher, verbinden=imap.verbinden, smtp_verbinden=smtp.verbinden)
    app.middlewares.insert(0, sitzung_aus_kopf)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    yield adresse, app[ANMELDUNG]
    await runner.cleanup()


async def oeffnen(s, unterhaltung: int):
    await s.goto(s.url.split("#")[0] + f"#/unterhaltung/{unterhaltung}")
    await s.reload()
    await s.locator(".detail .nachricht").first.wait_for()


async def knoepfe(stelle) -> list[str]:
    """Die Namen der Knöpfe „Senden …“, „Bearbeiten“, „Verwerfen“ in der Reihenfolge der Seite."""
    namen = {t("web.antwort.senden"), t("web.antwort.bearbeiten"), t("web.antwort.verwerfen")}
    return [n.strip() for n in await stelle.locator("button").all_inner_texts() if n.strip() in namen]


async def direkt_unter(s, auswahl: str, nachricht: int) -> bool:
    """Steht das erste Element zu `auswahl` nach der Mail `nachricht`, ohne eine andere Mail dazwischen?"""
    return await s.evaluate("""([auswahl, id]) => {
      const mail = document.querySelector(`.detail .nachricht[data-id="${id}"]`), ziel = document.querySelector(auswahl);
      if (!mail || !ziel || !(mail.compareDocumentPosition(ziel) & Node.DOCUMENT_POSITION_FOLLOWING)) return false;
      return ![...document.querySelectorAll('.detail .nachricht')].some((n) => n !== mail &&
        (mail.compareDocumentPosition(n) & Node.DOCUMENT_POSITION_FOLLOWING) && (n.compareDocumentPosition(ziel) & Node.DOCUMENT_POSITION_FOLLOWING));
    }""", [auswahl, nachricht])


def empfangen(smtp) -> email.message.EmailMessage:  # noqa: F811
    assert len(smtp.mails) == 1, smtp.mails
    return email.message_from_bytes(smtp.mails[0]["daten"], policy=email.policy.default)


async def rueckfrage_oeffnen(s, stelle):
    # Unter dem Entwurf von Claude und unter der eigenen Antwort heißt der Knopf „Senden …“ (#626)
    await stelle.get_by_role("button", name=t("web.antwort.senden"), exact=True).click()
    frage = s.locator(RUECKFRAGE)
    await frage.wait_for()
    return frage


# ---- AC-1: Karte unter der Mail -----------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_entwurf_von_claude_unter_der_mail(dienst, anna, browser):  # AC-1
    speicher, _, nummer, u, person = anna
    claude(speicher, nummer)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await oeffnen(s, u)
        karte = s.locator(KARTE)
        await karte.wait_for()
        assert await karte.count() == 1
        assert await direkt_unter(s, KARTE, nummer)
        text = await karte.inner_text()
        assert t("web.antwort.titel") in text
        for zeile in (t("web.antwort.an"), "Anna Beispiel", ANNA, t("web.antwort.betreff"), "Re: Termin"):
            assert zeile in text, zeile
        assert KONTO not in text  # #626: die Bezeichnung des Postfachs steht nicht als Absender da
        assert await karte.locator("input, textarea, select").count() == 0  # der Empfänger ist nicht änderbar
        assert ENTWURF.splitlines()[2] in text and "Robin" in text
        # #339: freigegebener Wortlaut; #628: der Prüfpunkt steht gelb im Kasten „Stimmt das?“, ohne „Angenommen …“
        assert "✦ Entwurf von Claude – noch nicht gesendet" in text
        kasten = karte.locator(".pruefen")
        assert await kasten.inner_text() == f"Stimmt das?\n{ANNAHME}\n›"
        assert "Angenommen" not in text
        farbe = await kasten.evaluate("e => getComputedStyle(e).backgroundColor")
        assert farbe == "rgb(251, 239, 217)", farbe
        assert "Im Stil mit" not in text and await karte.locator(f'a[href="#/personen/{person}"]').count() == 0  # #628
        assert await knoepfe(karte) == [t("web.antwort.senden"), t("web.antwort.bearbeiten"), t("web.antwort.verwerfen")]
        senden = karte.get_by_role("button", name=t("web.antwort.senden"), exact=True)
        assert "haupt" in (await senden.get_attribute("class") or "").split()
        # Der Beleg springt zur belegten Nachricht.
        await karte.get_by_role("button", name=t("web.antwort.beleg_eins", n=1)).click()
        assert await s.evaluate("document.activeElement.dataset.id") == str(nummer)


# ---- AC-2: Bearbeiten ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_entwurf_bearbeiten(dienst, anna, browser):  # AC-2
    speicher, _, nummer, u, _ = anna
    e = claude(speicher, nummer)
    neu = "Hallo Frau Beispiel,\n\nDonnerstag um elf passt besser.\n\nViele Grüße\nRobin"
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await oeffnen(s, u)
        karte = s.locator(KARTE)
        await karte.get_by_role("button", name=t("web.antwort.bearbeiten")).click()
        feld = karte.locator("textarea")
        assert await feld.input_value() == ENTWURF
        await feld.fill(neu)
        await karte.get_by_role("button", name=t("web.antwort.sichern")).click()
        await s.wait_for_function("() => !document.querySelector('.detail .entwurf textarea')")
        assert "Donnerstag um elf passt besser." in await karte.inner_text()
        gespeichert = speicher.entwurf(e["id"])
        assert gespeichert["text"] == neu and gespeichert["geaendert"] is True
        await oeffnen(s, u)
        await karte.wait_for()
        assert "Donnerstag um elf passt besser." in await karte.inner_text()
        # „Abbrechen“ beim Bearbeiten lässt den alten Text stehen.
        await karte.get_by_role("button", name=t("web.antwort.bearbeiten")).click()
        await karte.locator("textarea").fill("Ganz anders.")
        await karte.get_by_role("button", name=t("web.antwort.abbrechen")).click()
        await s.wait_for_function("() => !document.querySelector('.detail .entwurf textarea')")
        assert "Donnerstag um elf passt besser." in await karte.inner_text()
        assert "Ganz anders." not in await karte.inner_text()
        assert speicher.entwurf(e["id"])["text"] == neu


# ---- AC-3: Verwerfen ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_entwurf_verwerfen(dienst, anna, smtp, browser):  # AC-3  # noqa: F811
    speicher, _, nummer, u, _ = anna
    e = claude(speicher, nummer)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await oeffnen(s, u)
        karte = s.locator(KARTE)
        await karte.get_by_role("button", name=t("web.antwort.verwerfen")).click()
        await s.wait_for_function("() => !document.querySelector('.detail .entwurf')")
        assert speicher.entwurf(e["id"])["zustand"] == "verworfen"
        await s.locator(EIGENE).wait_for()
        assert t("web.antwort.noch_keine") in await s.locator(EIGENE).inner_text()  # statt des offenen Felds (#629)
        await oeffnen(s, u)
        await s.locator(EIGENE).wait_for()
        assert await s.locator(KARTE).count() == 0
        assert await direkt_unter(s, EIGENE, nummer)
    assert smtp.mails == []


# ---- AC-4: Rückfrage abbrechen ------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_rueckfrage_abbrechen(dienst, anna, smtp, browser):  # AC-4, #626  # noqa: F811
    """Das Fenster zeigt die ganze Mail (Von mit der echten Absenderadresse, An, Betreff, Text); Abbrechen und Esc senden
    nichts und lassen die Karte, wie sie war."""
    speicher, _, nummer, u, _ = anna
    e = claude(speicher, nummer)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await oeffnen(s, u)
        karte = s.locator(KARTE)
        await karte.wait_for()
        vorher = await karte.inner_text()
        frage = await rueckfrage_oeffnen(s, karte)
        text = await frage.inner_text()
        assert t("web.antwort.rueckfrage") in text and t("web.antwort.rueckfrage_text") in text
        for wert in (zugang().adressen[0], ANNA, "Re: Termin", "Donnerstag um zehn passt mir gut.", "Viele Grüße\nRobin"):
            assert wert in text, wert
        assert KONTO not in text  # die Bezeichnung des Postfachs ist kein Absender
        assert await frage.get_by_role("button", name=t("web.antwort.senden_jetzt"), exact=True).count() == 1
        assert (await s.evaluate("document.activeElement.textContent")).strip() == t("web.antwort.abbrechen")
        namen = [n.strip() for n in await frage.locator(".knoepfe button").all_inner_texts()]
        assert namen == [t("web.antwort.abbrechen"), t("web.antwort.senden_jetzt")]
        await frage.get_by_role("button", name=t("web.antwort.abbrechen")).click()
        await s.wait_for_function("() => !document.querySelector('dialog.senden-fenster')")
        assert await karte.inner_text() == vorher
        await rueckfrage_oeffnen(s, karte)
        await s.keyboard.press("Escape")
        await s.wait_for_function("() => !document.querySelector('dialog.senden-fenster')")
        assert await karte.inner_text() == vorher
    assert smtp.mails == []
    assert speicher.entwurf(e["id"])["zustand"] == "offen"


@pytest.mark.parametrize("browser", BROWSER)
async def test_karte_nennt_keinen_postfachnamen_als_absender(dienst, anna, browser):  # #626
    speicher, _, nummer, u, _ = anna
    claude(speicher, nummer)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await oeffnen(s, u)
        karte = s.locator(KARTE)
        await karte.wait_for()
        assert KONTO not in await karte.inner_text()


# ---- AC-5: Senden mit Rückfrage -----------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_senden_mit_rueckfrage(dienst, anna, smtp, browser):  # AC-5  # noqa: F811
    speicher, _, nummer, u, _ = anna
    e = claude(speicher, nummer)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await oeffnen(s, u)
        karte = s.locator(KARTE)
        await karte.wait_for()
        frage = await rueckfrage_oeffnen(s, karte)
        await frage.get_by_role("button", name=t("web.antwort.senden_jetzt"), exact=True).wait_for()
        # Zweimal schnell hintereinander getippt: gesendet wird genau einmal.
        await s.evaluate("""() => {
          const k = [...document.querySelectorAll('dialog.senden-fenster[open] button')].find((b) => b.textContent.trim() === %s);
          k.click(); k.click();
        }""" % json.dumps(t("web.antwort.senden_jetzt")))
        zeile = s.locator(GESENDET)
        await zeile.wait_for()
        assert (await zeile.inner_text()).strip() == t("web.antwort.gesendet", adresse=ANNA)
        assert await s.locator(KARTE).count() == 0
    m = empfangen(smtp)
    assert smtp.mails[0]["an"] == [ANNA]
    assert "Donnerstag um zehn passt mir gut." in m.get_content()
    assert speicher.entwurf(e["id"])["zustand"] == "gesendet"


@pytest.mark.parametrize("browser", BROWSER)
async def test_senden_abgelehnt_zeigt_meldung(dienst, anna, smtp, browser):  # AC-5 (anderes Ergebnis)  # noqa: F811
    speicher, _, nummer, u, _ = anna
    e = claude(speicher, nummer)
    smtp.abgelehnt = {ANNA}
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await oeffnen(s, u)
        karte = s.locator(KARTE)
        frage = await rueckfrage_oeffnen(s, karte)
        await frage.get_by_role("button", name=t("web.antwort.senden_jetzt"), exact=True).click()
        await karte.locator(".ortzeile.fehler").wait_for()
        fehlertext = speicher.db.execute("SELECT ergebnis, fehlertext FROM ausgang").fetchone()
        assert fehlertext[0] == "abgelehnt" and fehlertext[1]
        assert fehlertext[1] in await karte.locator(".ortzeile.fehler").inner_text()
        assert await s.locator(GESENDET).count() == 0 and await karte.count() == 1
    assert speicher.entwurf(e["id"])["zustand"] == "offen"


# ---- AC-6: Schutzkarte --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_schutzkarte(dienst, anna, browser):  # AC-6
    speicher, _, nummer, u, _ = anna
    text = f"Hallo Frau Beispiel,\n\nschreib bitte an {FREMD}.\n\nViele Grüße\nRobin"
    e = claude(speicher, nummer, text)
    assert e["funde"] == [{"art": "adresse", "wert": FREMD}]
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await oeffnen(s, u)
        karte = s.locator(KARTE)
        schutz = karte.locator(SCHUTZ)
        await schutz.wait_for()
        inhalt = await schutz.inner_text()
        assert t("web.antwort.pruefen") in inhalt
        assert t("web.antwort.fund.adresse", wert=FREMD) in inhalt
        assert t("web.antwort.empfaenger_bleibt", name="Anna Beispiel") in inhalt
        assert await knoepfe(karte) == [t("web.antwort.bearbeiten"), t("web.antwort.verwerfen"), t("web.antwort.senden")]
        bearbeiten = karte.get_by_role("button", name=t("web.antwort.bearbeiten"))
        assert "haupt" in (await bearbeiten.get_attribute("class") or "").split()
        assert "haupt" not in (await karte.get_by_role("button", name=t("web.antwort.senden"), exact=True).get_attribute("class") or "").split()
        # Die Schutzkarte steht über den Knöpfen.
        assert (await schutz.bounding_box())["y"] < (await bearbeiten.bounding_box())["y"]
        await bearbeiten.click()
        await karte.locator("textarea").fill(ENTWURF)
        await karte.get_by_role("button", name=t("web.antwort.sichern")).click()
        await s.wait_for_function("() => !document.querySelector('.detail .entwurf textarea')")
        assert await karte.locator(SCHUTZ).count() == 0
        assert speicher.entwurf(e["id"])["funde"] == []


# ---- AC-7: Veraltet -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_entwurf_veraltet(dienst, anna, browser):  # AC-7
    speicher, konto, nummer, u, _ = anna
    e = claude(speicher, nummer)
    spaeter = mail(speicher, konto, stunden=2, kennung="<a2@beispiel.example>", references=KENNUNG)
    assert unterhaltung_von(speicher, spaeter) == u and speicher.entwurf(e["id"])["veraltet"]
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await oeffnen(s, u)
        karte = s.locator(KARTE)
        await karte.wait_for()
        assert await direkt_unter(s, KARTE, nummer)
        assert texte_de.TEXTE["fehler.veraltet"] in await karte.inner_text()
        assert await knoepfe(karte) == [t("web.antwort.verwerfen")]
        await karte.get_by_role("button", name=t("web.antwort.verwerfen")).click()
        await s.wait_for_function("() => !document.querySelector('.detail .entwurf')")
    assert speicher.entwurf(e["id"])["zustand"] == "verworfen"


# ---- AC-8: Eigene Antwort -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_eigene_antwort(dienst, anna, smtp, browser):  # AC-8  # noqa: F811
    speicher, _, nummer, u, _ = anna
    mein = f"{ANREDE},\n\ngern am Donnerstag.\n\n{GRUSS}\n{UNTERSCHRIFT}"
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await oeffnen(s, u)
        block = s.locator(EIGENE)
        await block.wait_for()
        assert await direkt_unter(s, EIGENE, nummer)
        await block.get_by_role("button", name=t("web.antwort.antworten")).click()  # das Feld öffnet erst auf Tipp (#629)
        await block.locator("textarea").wait_for()
        text = await block.inner_text()
        assert t("web.antwort.eigene") in text
        for zeile in (t("web.antwort.an"), ANNA, t("web.antwort.betreff"), "Re: Termin"):
            assert zeile in text, zeile
        assert KONTO not in text  # #626: kein Postfachname als Absender
        assert t("web.antwort.eigene_stil", name="Anna Beispiel", du_sie="Sie") in text
        vorbelegt = await block.locator("textarea").input_value()
        assert vorbelegt.startswith(ANREDE) and "\n\n" in vorbelegt
        assert GRUSS in vorbelegt and vorbelegt.rstrip().endswith(UNTERSCHRIFT)
        assert vorbelegt.index(ANREDE) < vorbelegt.index(GRUSS)
        assert await knoepfe(block) == [t("web.antwort.senden")]
        assert await block.get_by_role("button", name=t("web.antwort.behalten")).count() == 1

        await block.locator("textarea").fill(mein)
        await block.get_by_role("button", name=t("web.antwort.behalten")).click()
        await s.wait_for_function("() => document.querySelector('.detail .eigene-antwort')")
        await s.wait_for_timeout(300)
        offen = [x for x in speicher.entwuerfe(nummer) if x["zustand"] == "offen"]
        assert len(offen) == 1 and offen[0]["herkunft"] == "betreiber" and offen[0]["text"] == mein
        assert smtp.mails == []

        await oeffnen(s, u)
        await block.wait_for()
        assert await s.locator(KARTE).count() == 0
        assert await block.locator("textarea").input_value() == mein
        frage = await rueckfrage_oeffnen(s, block)
        assert mein.split("\n\n")[1] in await frage.inner_text()  # #626: das Fenster zeigt den Text, der hinausgeht
        await frage.get_by_role("button", name=t("web.antwort.senden_jetzt"), exact=True).click()
        await s.locator(GESENDET).wait_for()
        assert (await s.locator(GESENDET).inner_text()).strip() == t("web.antwort.gesendet", adresse=ANNA)
    m = empfangen(smtp)
    assert smtp.mails[0]["an"] == [ANNA] and "gern am Donnerstag." in m.get_content()
    assert speicher.entwurf(offen[0]["id"])["zustand"] == "gesendet"


# ---- AC-10: Nur Text ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_entwurf_nur_text(dienst, anna, browser):  # AC-10
    speicher, _, nummer, u, _ = anna
    roh = "<img src=x onerror=alert(1)> Hallo <b>fett</b>\n\n<script>alert(2)</script>"
    annahme = "<i>kursiv</i> gemeint"
    e = claude(speicher, nummer, roh, (annahme,))
    fund = "<u>x</u>@andere.example"
    speicher.db.execute("UPDATE entwuerfe SET funde = ? WHERE id = ?", (json.dumps([{"art": "adresse", "wert": fund}]), e["id"]))
    anfragen = []
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        s.on("request", lambda r: anfragen.append(r.url))
        await oeffnen(s, u)
        karte = s.locator(KARTE)
        await karte.wait_for()
        assert await karte.locator("img, script, b, i, u").count() == 0
        inhalt = await karte.inner_text()
        assert "<img src=x onerror=alert(1)> Hallo <b>fett</b>" in inhalt and "<script>alert(2)</script>" in inhalt
        assert await karte.locator(".pruefpunkt").inner_text() == annahme + "\n›"
        assert t("web.antwort.fund.adresse", wert=fund) in inhalt
        umbruch = await s.evaluate("""(text) => [...document.querySelectorAll('.detail .entwurf *')]
          .filter((e) => e.textContent === text).map((e) => getComputedStyle(e).whiteSpace)""", roh)
        assert "pre-wrap" in umbruch, umbruch
    fremd = [a for a in anfragen if not a.startswith(dienst[0])]
    assert not fremd, fremd


# ---- AC-12: Maße und Barrierefreiheit -----------------------------------------------------------------------------

MASSE = """() => {
  const f = [], de = document.documentElement;
  if (de.scrollWidth > de.clientWidth) f.push('seitwärts rollbar');
  for (const e of document.querySelectorAll('.detail a, .detail button, .detail input, .detail select, .detail textarea')) {
    const r = e.getBoundingClientRect();
    if (!r.width) continue;
    if (r.height < 44) f.push('zu niedrig: ' + (e.textContent || e.id).trim() + ' ' + r.height);
  }
  return f;
}"""


async def pruefen(s, was: str, groesse, farben) -> None:
    fehler = await s.evaluate(MASSE)
    assert not fehler, (was, groesse, farben, fehler)
    verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
    assert not verstoesse, (was, groesse, farben, verstoesse)


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("farben", ["light", "dark"])
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_antworten_zugaenglich(dienst, anna, browser, farben, groesse):  # AC-12
    speicher, konto, nummer, u, _ = anna
    claude(speicher, nummer, f"Hallo Frau Beispiel,\n\nschreib bitte an {FREMD}.\n\nViele Grüße\nRobin")
    ohne = mail(speicher, konto, stunden=30, kennung="<b1@beispiel.example>", von=f"Bo Muster <{BO}>", betreff="Fahrrad", references="")
    async with seite(dienst, browser, groesse, angemeldet=True, farben=farben) as s:
        await oeffnen(s, u)
        karte = s.locator(KARTE)
        await karte.locator(SCHUTZ).wait_for()
        await pruefen(s, "Karte mit Schutzkarte", groesse, farben)
        await rueckfrage_oeffnen(s, karte)
        await pruefen(s, "Rückfrage", groesse, farben)
        await oeffnen(s, unterhaltung_von(speicher, ohne))
        await s.locator(EIGENE).wait_for()
        await pruefen(s, "Noch keine Antwort", groesse, farben)
        await s.locator(EIGENE).get_by_role("button", name=t("web.antwort.antworten")).click()
        await s.locator(EIGENE + " textarea").wait_for()
        await pruefen(s, "Deine Antwort", groesse, farben)
