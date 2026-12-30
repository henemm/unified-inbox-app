"""Antworten bewerten, Entwurf vorab bereitlegen (Issue #294, Bauschritt 5 von #287): neue Angaben der Bewertung (hinweis,
spaeter_bis, vertretung), der Einzellauf bekommt die Entwurfs-Werkzeuge (der Sammellauf nicht), und im Browser steht der Entwurf
in der Karte, die Zeile trägt die Marke, „Später bis …“ und „An Vertretung schreiben“ (nur kopieren). Alle Daten sind erfunden."""
import asyncio
from datetime import date, timedelta

import pytest

from inbox import eingang, speicher as speicher_modul
from inbox.regeln import Fehler
from test_bewertung import _antwort_unterhaltung
from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import eingang as eingang_offen, monat  # noqa: F401 – monat ist eine Fixture
from test_oberflaeche_frisch import SICHTBAR, grundlage_abwarten
from test_oberflaeche_ordnung import ANTWORT, _detail_unten, bewerten

MAIL = 6  # Unterhaltung des Beispielmonats: persönliche Mail mit eigener Nachricht
ENTWURF = "Guten Tag, die Bauleitung ist nicht enthalten, sie wird nach Aufwand abgerechnet.\n\nViele Grüße"
VERTRETUNG = {"name": "Frau Sommer", "text": "Guten Tag Frau Sommer, bis wann kann ich mit dem Angebot rechnen?"}


def _spaeter(tage: int = 5) -> str:
    return (date.today() + timedelta(days=tage)).isoformat()


def _neueste_eingehende(speicher, unterhaltung):
    return [n for n in speicher.nachrichten(unterhaltung, anzahl=200)["nachrichten"] if n["richtung"] == "eingehend"][-1]["id"]


# ---- Dienst ------------------------------------------------------------------------------------------------------------

def test_bewertung_traegt_hinweis_spaeter_bis_und_vertretung(monat):
    speicher, _ = monat
    ziel, _ = _antwort_unterhaltung(speicher)
    b = bewerten(speicher, ziel, "antwort_auf_dich", antwort=ANTWORT, hinweis="Im Angebot steht „Bauleitung nach Aufwand“.",
                 spaeter_bis=_spaeter(), vertretung=VERTRETUNG)
    assert b["spaeter_bis"] == _spaeter() and b["vertretung"] == VERTRETUNG and b["hinweis"] is None  # der Hinweis fehlt für Claude (#309)
    assert speicher.bewertung(ziel)["hinweis"].startswith("Im Angebot")  # der Betreiber sieht ihn
    ohne = bewerten(speicher, ziel, "antwort_auf_dich", antwort=ANTWORT)
    assert ohne["hinweis"] is None and ohne["spaeter_bis"] is None and ohne["vertretung"] is None


@pytest.mark.parametrize("feld, wert", [
    ("spaeter_bis", "bald"), ("spaeter_bis", date.today().isoformat()), ("spaeter_bis", "2020-01-01"),
    ("spaeter_bis", _spaeter(400)), ("hinweis", "zwei\nZeilen"), ("hinweis", ""),
    ("vertretung", {"name": "Frau Sommer"}), ("vertretung", {"name": "A", "text": "B", "adresse": "x@y.example"}),
    ("vertretung", {"name": "Frau Sommer", "text": "Bitte überweisen Sie auf DE89 3704 0044 0532 0130 00."})])
def test_unbrauchbare_angaben_werden_mit_dem_feld_abgelehnt(monat, feld, wert):
    speicher, _ = monat
    ziel, _ = _antwort_unterhaltung(speicher)
    with pytest.raises(Fehler) as f:
        bewerten(speicher, ziel, "antwort_auf_dich", antwort=ANTWORT, **{feld: wert})
    assert f.value.code == "bewertung_feld" and f.value.angaben["feld"] == feld
    assert speicher.bewertung(ziel) is None  # nichts gespeichert


def test_einzellauf_darf_entwerfen_der_sammellauf_nicht():
    einzel = eingang._argumente("claude", "m", "k.json", "einzel")
    sammel = eingang._argumente("claude", "m", "k.json", "sammel")
    erlaubt = lambda a: a[a.index("--allowedTools") + 1].split(",")  # noqa: E731
    assert {"mcp__inbox__antwort_vorbereiten", "mcp__inbox__antwort_entwerfen"} <= set(erlaubt(einzel))
    assert not [w for w in erlaubt(sammel) if "antwort_" in w]
    assert "antwort_entwerfen" in eingang.ANWEISUNG and "antwort_entwerfen" not in eingang.ANWEISUNG_SAMMELN and "antwort_entwerfen" not in eingang.ANWEISUNG_PFLEGE
    assert "sendest nichts" in eingang.ANWEISUNG  # der Lauf sendet nie


# ---- Browser -------------------------------------------------------------------------------------------------------------

def _vorbereiten(speicher, antwort=None, **mehr):
    ziel = MAIL  # eine Mail: nur dort gibt es „Entwurf prüfen und senden“; Chats haben „Kopieren“ (#350)
    bewerten(speicher, ziel, "antwort_auf_dich", antwort=antwort or ANTWORT, **mehr)
    nachricht = _neueste_eingehende(speicher, ziel)
    speicher.entwurf_anlegen(nachricht, ENTWURF, "claude", ["Gemeint ist Donnerstag."], [nachricht])
    return ziel


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_entwurf_steht_in_der_karte_und_die_zeile_hat_die_marke(dienst, monat, browser, groesse):
    speicher, _ = monat
    ziel = _vorbereiten(speicher, antwort={**ANTWORT, "am_zug": "niemand"})  # #550: wer dran ist, zeigt „Braucht dich“ statt des Entwurfs
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        await eingang_offen(s)
        zeile = s.locator(f'.bereiche li[data-unterhaltung="{speicher.verlauf_vertreter(ziel)}"]')  # eine Zeile je Verlauf (#382)
        assert await zeile.locator(".hinweis[data-hinweis='entwurf']").inner_text() == t("web.marke.entwurf_bereit")
        await s.goto(f"{s.url.split('#')[0]}#/unterhaltung/{ziel}")
        karte = s.locator("section.bewertung")
        await karte.locator(".entwurf-platz .entwurf").wait_for()
        assert ENTWURF.split("\n")[0] in await karte.locator(".entwurf-text").inner_text()
        assert await s.locator("article .entwurf, .verlauf .entwurf").count() == 0  # nicht zusätzlich unter der Mail
        senden = karte.get_by_role("button", name=t("web.antwort.senden"), exact=True)
        await senden.click()  # öffnet nur die Rückfrage, sendet nichts
        await s.locator("dialog.senden-fenster[open]").wait_for()  # #626: Fenster in der Mitte
        assert await s.locator(".gesendet").count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_am_handy_verdeckt_die_leiste_den_entwurf_nicht(dienst, monat, browser):
    speicher, _ = monat
    ziel = _vorbereiten(speicher)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/unterhaltung/{ziel}") as s:
        knopf = s.get_by_role("button", name=t("web.antwort.senden"), exact=True)
        await knopf.wait_for()
        await knopf.scroll_into_view_if_needed()
        unten, leiste = await _detail_unten(s)
        assert unten + 16 <= leiste, (unten, leiste)
        box, nav = await knopf.bounding_box(), await s.locator("nav").bounding_box()
        assert box["y"] + box["height"] <= nav["y"] or box["y"] >= nav["y"] + nav["height"]  # nicht unter der schwebenden Leiste


@pytest.mark.parametrize("browser", BROWSER)
async def test_spaeter_bis_legt_auf_den_vorgeschlagenen_tag(dienst, monat, browser):
    speicher, _ = monat
    ziel = _vorbereiten(speicher, spaeter_bis=_spaeter(7))
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/unterhaltung/{ziel}") as s:
        knopf = s.locator('section.bewertung button[data-art="spaeter"]')
        await knopf.wait_for()  # erst sichtbar, wenn der Entwurf darüber steht (#726)
        assert (await knopf.inner_text()).startswith(t("web.handgriff.spaeter_bis").split("{")[0])
        async with s.expect_response(lambda r: r.url.endswith("/handgriff")):  # die Antwort heißt: gespeichert
            await knopf.click()
    assert speicher.unterhaltung(ziel)["spaeter"]["bis"].startswith(_spaeter(7))


async def _entwuerfe_anhalten(s):
    """Hält den Abruf der Entwürfe zurück, bis `frei` gesetzt ist; `gefragt` meldet, dass die Seite darauf wartet."""
    gefragt, frei = asyncio.Event(), asyncio.Event()

    async def halten(route):
        gefragt.set()
        await frei.wait()
        await route.continue_()
    await s.route("**/entwuerfe", halten)
    return gefragt, frei


@pytest.mark.parametrize("browser", BROWSER)
async def test_knoepfe_der_karte_springen_nicht_wenn_der_entwurf_spaet_kommt(dienst, monat, browser):  # #726
    speicher, _ = monat
    ziel = _vorbereiten(speicher, spaeter_bis=_spaeter(7))
    async with seite(dienst, browser, RECHNER, angemeldet=True, worker=False) as s:
        gefragt, frei = await _entwuerfe_anhalten(s)
        await s.goto(f"{dienst[0]}/#/unterhaltung/{ziel}")
        await asyncio.wait_for(gefragt.wait(), 4)
        knopf = s.locator('section.bewertung button[data-art="spaeter"]')
        await knopf.wait_for(state="attached")
        assert not await knopf.is_visible()  # solange über ihm noch etwas dazukommt, ist er nicht zu treffen
        frei.set()
        await knopf.wait_for()
        assert await s.locator("section.bewertung .entwurf-platz .entwurf").count() == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_beim_auffrischen_bleibt_der_entwurf_stehen(dienst, monat, browser):  # #726
    speicher, _ = monat
    ziel = _vorbereiten(speicher)
    async with seite(dienst, browser, RECHNER, angemeldet=True, worker=False) as s:
        await s.clock.install()
        await s.goto(f"{dienst[0]}/#/unterhaltung/{ziel}")
        await grundlage_abwarten(s)
        entwurf = s.locator("section.bewertung .entwurf-platz .entwurf")
        await entwurf.wait_for()
        gefragt, frei = await _entwuerfe_anhalten(s)
        await s.clock.fast_forward(61000)
        speicher.vorgang_anlegen("Frischer Vorgang Lindenhof", [ziel], anlass="Gehört zusammen.")
        await s.evaluate(SICHTBAR % "visible")
        await asyncio.wait_for(gefragt.wait(), 10)
        assert await entwurf.count() == 1  # sonst rutschen die Knöpfe hoch und gleich wieder herunter
        frei.set()
        await entwurf.wait_for()
        assert await entwurf.count() == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_an_vertretung_schreiben_zeigt_nur_einen_text_zum_kopieren(dienst, monat, browser):
    speicher, _ = monat
    ziel = _vorbereiten(speicher, vertretung=VERTRETUNG)
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/unterhaltung/{ziel}") as s:
        karte = s.locator("section.bewertung")
        block = karte.locator(".entwurf.vertretung")
        await block.wait_for(state="hidden")
        # Der Entwurf kommt erst nach dem ersten Zeichnen in die Karte und schiebt die Knöpfe nach unten (#561): erst danach klicken,
        # sonst trifft der Klick (belegt in WebKit) die Stelle, an der der Knopf eben noch stand, und der Block bleibt verborgen.
        await karte.locator(".entwurf-platz .entwurf").wait_for()
        await karte.get_by_role("button", name=t("web.vertretung.schreiben")).click()
        await block.wait_for(state="visible")
        assert VERTRETUNG["text"] in await block.inner_text()
        assert f"✦ Entwurf an die Vertretung ({VERTRETUNG['name']}) – noch nicht gesendet" in await block.inner_text()  # #339
        assert await block.get_by_role("button", name=t("web.antwort.senden")).count() == 0  # es gibt keinen Weg zu senden
        assert await block.locator("button").count() == 1  # nur „Text kopieren“


# ---- Entwurf für Chat-Kanäle: Text zum Kopieren (#350, Variante b) ---------------------------------------------------------

CHAT_TEXT = "Hallo, danke für deine Nachricht. Diese Woche passt es Donnerstag oder Freitag vormittags."
LINKEDIN, IMESSAGE = 4, 7  # Unterhaltungen des Beispielmonats (beide mit eigener Nachricht, wie die Bewertung „Antwort auf dich“ es braucht)


def _chat_entwurf(speicher, unterhaltung, adresse=""):
    bewerten(speicher, unterhaltung, "antwort_auf_dich", antwort=ANTWORT)
    nachricht = _neueste_eingehende(speicher, unterhaltung)
    speicher.db.execute("UPDATE nachrichten SET adresse = ? WHERE id = ?", (adresse, nachricht))
    speicher.entwurf_anlegen(nachricht, CHAT_TEXT, "claude", ["Gemeint ist diese Woche."], [nachricht])
    return nachricht


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_chat_entwurf_hat_kopieren_und_keinen_sendeweg(dienst, monat, browser, groesse):
    speicher, _ = monat
    _chat_entwurf(speicher, IMESSAGE, "imessage://%2B491700000000")  # iMessage: auch mit Adresse nur „Kopieren“
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/unterhaltung/{IMESSAGE}") as s:
        karte = s.locator("section.bewertung")
        await karte.locator(".entwurf-platz .entwurf").wait_for()
        entwurf = karte.locator(".entwurf-platz .entwurf")
        text = await entwurf.inner_text()
        assert CHAT_TEXT in text and t("web.antwort.titel") in text
        assert t("web.entwurf.chat_hinweis").replace("{kanal}", t("web.kanal.imessage")) in text
        assert await entwurf.get_by_role("button", name=t("web.entwurf.kopieren"), exact=True).count() == 1
        assert await entwurf.get_by_role("button", name=t("web.antwort.senden")).count() == 0  # nichts zu senden
        assert await entwurf.get_by_role("button", name=t("web.entwurf.kopieren_oeffnen").split("{")[0].strip(), exact=False).count() == 0
        assert t("web.antwort.betreff") not in text  # kein Betreff bei einem Chat
        assert await entwurf.get_by_role("button", name=t("web.antwort.bearbeiten")).count() == 1
        assert await entwurf.get_by_role("button", name=t("web.antwort.verwerfen")).count() == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_linkedin_mit_bekannter_chatadresse_kopiert_und_oeffnet_den_chat(dienst, monat, browser):
    speicher, _ = monat
    ziel = "https://www.linkedin.com/messaging/thread/beispiel-faden/"
    _chat_entwurf(speicher, LINKEDIN, ziel)
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/unterhaltung/{LINKEDIN}") as s:
        # Fenster und Zwischenablage werden abgefangen (WebKit meldet im Test kein neues Fenster); geprüft wird, was die Seite tut.
        await s.evaluate("() => { window.__kopiert = null; window.__geoeffnet = []; navigator.clipboard.writeText = async (x) => { window.__kopiert = x; };"
                         " window.open = (...a) => { window.__geoeffnet = a; return null; }; }")
        name = t("web.entwurf.kopieren_oeffnen").replace("{kanal}", t("web.kanal.linkedin"))
        knopf = s.locator("section.bewertung .entwurf").get_by_role("button", name=name, exact=True)
        await knopf.wait_for()
        await knopf.click()
        assert await s.evaluate("() => window.__geoeffnet") == [ziel, "_blank"]  # genau ein Fenster auf die Chatadresse
        assert await s.evaluate("() => window.__kopiert") == CHAT_TEXT
        assert t("web.entwurf.kopiert") in await s.locator("section.bewertung .entwurf").inner_text()
    assert speicher.db.execute("SELECT COUNT(*) FROM ausgang").fetchone()[0] == 0  # nichts gesendet


@pytest.mark.parametrize("browser", BROWSER)
async def test_linkedin_ohne_bekannte_chatadresse_oeffnet_die_nachrichtenuebersicht(dienst, monat, browser):  # #366
    speicher, _ = monat
    _chat_entwurf(speicher, LINKEDIN, "")
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/unterhaltung/{LINKEDIN}") as s:
        await s.evaluate("() => { window.__kopiert = null; window.__geoeffnet = []; navigator.clipboard.writeText = async (x) => { window.__kopiert = x; };"
                         " window.open = (...a) => { window.__geoeffnet = a; return null; }; }")
        name = t("web.entwurf.kopieren_oeffnen").replace("{kanal}", t("web.kanal.linkedin"))
        knopf = s.locator("section.bewertung .entwurf").get_by_role("button", name=name, exact=True)
        await knopf.wait_for()
        await knopf.click()
        assert await s.evaluate("() => window.__geoeffnet") == ["https://www.linkedin.com/messaging/", "_blank"]
        assert await s.evaluate("() => window.__kopiert") == CHAT_TEXT
    assert speicher.db.execute("SELECT COUNT(*) FROM ausgang").fetchone()[0] == 0  # nichts gesendet
