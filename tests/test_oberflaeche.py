"""Oberfläche der Web-App im echten Browser (docs/specs/fast/web-app-grundgeruest.md, AC-6 bis AC-16).

Der Dienst läuft auf einem lokalen Port, der Browser benutzt ihn wie ein Nutzer. Passkey-Ablauf nur in Chromium mit
virtuellem Passkey (CDP); in Firefox und WebKit wird die Sitzung direkt angelegt. Fehlt ein Browser, wird übersprungen,
auf GitHub (CI) schlägt der Test stattdessen fehl.
Alle Daten sind erfunden.
"""
import json
import os
import socket
from contextlib import asynccontextmanager

import pytest
from aiohttp import web

import testuhr
from inbox import texte
from inbox.dienst import ANMELDUNG, app_bauen
from inbox.einstellungen import Einstellungen
from inbox.speicher import Speicher
from passkey import Passkey
from test_dienst import SCHLUESSEL
from browser_teilen import browser_holen
from zeitgrenze import browser_nicht_installiert

playwright_api = pytest.importorskip("playwright.async_api")
axe_modul = pytest.importorskip("axe_playwright_python.async_playwright")

BROWSER = ("chromium", "firefox", "webkit")
NAV = ("eingang", "vorgaenge", "termine", "personen", "suche", "einstellungen")
HANDY, RECHNER = {"width": 390, "height": 844}, {"width": 1280, "height": 800}
SITZUNG = "__Host-sitzung"
SITZUNG_KOPF = "X-Test-Sitzung"


def t(schluessel: str, sprache: str = "de") -> str:
    return texte.text(sprache, schluessel)


@web.middleware
async def sitzung_aus_kopf(request, handler):
    """Nur für WebKit: Unter Linux sendet es Secure-Cookies nicht über http, auch nicht an localhost
    (https://bugs.webkit.org/show_bug.cgi?id=232088). Der Test schickt die Sitzung deshalb als Kopfzeile."""
    if wert := request.headers.get(SITZUNG_KOPF):
        request = request.clone(headers={**request.headers, "Cookie": f"{SITZUNG}={wert}"})
    return await handler(request)


@pytest.fixture
async def dienst(monat):
    """(Adresse, Anmeldung) eines echten Dienstes auf einem freien lokalen Port."""
    # Der Port bleibt gebunden, bis der Dienst ihn übernimmt: gäbe man ihn zwischendurch frei, könnte ein gleichzeitiger Lauf oder ein Browser
    # ihn als eigenen Port nehmen (ERR_CONNECTION_RESET, #491).
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    adresse = f"http://localhost:{port}"
    speicher, _ = monat
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=adresse), speicher)
    app.middlewares.insert(0, sitzung_aus_kopf)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.SockSite(runner, sock).start()
    yield adresse, app[ANMELDUNG]
    await runner.cleanup()


def sitzung_direkt(adresse: str, anmeldung) -> str:
    """Ein Gerät und seine Sitzung ohne Browser anlegen (für Firefox und WebKit)."""
    aufgabe = anmeldung.aufgabe_anlegen(anmeldung.code_ausstellen()["code"], "Telefon Dachs")["aufgabe"]
    return anmeldung.anlegen(Passkey().anlegen(aufgabe, herkunft=adresse, rp_id=anmeldung.rp_id))


@asynccontextmanager
async def seite(dienst, browser: str, groesse=HANDY, angemeldet: bool = False, farben: str = "light", pfad: str = "/",
                worker: bool = True, ansicht: str = "dringlichkeit"):
    """worker=False sperrt den Service Worker (#55): Anfragen einer von ihm gesteuerten Seite fängt `route` in WebKit
    nicht ab, Tests mit `route` brauchen ihn deshalb aus."""
    adresse, anmeldung = dienst
    try:
        b = await browser_holen(browser)
    except Exception as f:  # noqa: BLE001
        if os.environ.get("CI") or not browser_nicht_installiert(f):
            raise
        pytest.skip(f"{browser} nicht verfügbar: {type(f).__name__}")
    kontext = await b.new_context(viewport=groesse, color_scheme=farben, locale="de-DE",
                                  service_workers="allow" if worker else "block")
    try:
        if angemeldet and browser == "webkit":
            await kontext.set_extra_http_headers({SITZUNG_KOPF: sitzung_direkt(adresse, anmeldung)})
        elif angemeldet:
            await kontext.add_cookies([{"name": SITZUNG, "value": sitzung_direkt(adresse, anmeldung),
                                        # Mit "url" auf http lehnt Chromium ein Secure-Cookie ab; host-only über Domain und Pfad.
                                        "domain": "localhost", "path": "/",
                                        "secure": True, "httpOnly": True, "sameSite": "Strict"}])
        # Die Vorgabe des Eingangs ist „Neueste zuerst“ (#357); die älteren Tests prüfen die Ansicht nach Dringlichkeit.
        await kontext.add_init_script(testuhr.browser_zeit_skript())  # `Date` im Browser auf der Testuhr (#519)
        await kontext.add_init_script(f"if (!localStorage.getItem('eingang_ansicht')) localStorage.setItem('eingang_ansicht', '{ansicht}')")
        s = await kontext.new_page()
        s.diagnose = diagnose = []  # für Zeitüberschreitungen: was die Seite zuletzt gemeldet hat (#259)
        s.on("console", lambda m: diagnose.append(f"console.{m.type}: {m.text}"))
        s.on("pageerror", lambda f: diagnose.append(f"pageerror: {f}"))
        s.on("requestfailed", lambda r: diagnose.append(f"requestfailed: {r.url} {r.failure}"))
        s.on("response", lambda r: diagnose.append(f"{r.status} {r.url}") if r.status >= 400 else None)
        s.set_default_timeout(4000)
        await s.goto(adresse + pfad)
        yield s
    finally:
        await kontext.close()


async def virtueller_passkey(s, verifiziert: bool = True) -> tuple:
    cdp = await s.context.new_cdp_session(s)
    await cdp.send("WebAuthn.enable")
    antwort = await cdp.send("WebAuthn.addVirtualAuthenticator", {"options": {
        "protocol": "ctap2", "transport": "internal", "hasResidentKey": True, "hasUserVerification": True,
        "isUserVerified": verifiziert, "automaticPresenceSimulation": True}})
    return cdp, antwort["authenticatorId"]


async def ueberschrift(s) -> str:
    # Am Rechner steht neben der Liste auch die Vorschau einer Unterhaltung (#293), die Seite ist die erste Überschrift.
    await s.get_by_role("heading", level=1).first.wait_for()
    return (await s.get_by_role("heading", level=1).first.inner_text()).strip()


async def rahmen_sichtbar(s) -> None:
    nav = s.get_by_role("navigation")
    await nav.wait_for()
    am_handy = s.viewport_size["width"] < 768  # Setup sitzt dort oben rechts, nicht in der Leiste (#351)
    assert await nav.get_by_role("link").count() == len(NAV) - (1 if am_handy else 0)


# ---- AC-6, AC-7, AC-11 (unangemeldet), AC-12 bis AC-14 in allen drei Browsern (AC-16) --------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_anmeldeseite(dienst, browser):  # AC-6
    async with seite(dienst, browser) as s:
        assert await ueberschrift(s) == t("web.anmelden.titel")
        assert await s.get_by_text(t("web.anmelden.satz")).is_visible()
        assert await s.get_by_role("button", name=t("web.anmelden.knopf")).is_visible()
        assert await s.get_by_text(t("web.anmelden.neu")).is_visible()
        assert await s.get_by_role("navigation").count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_erstes_geraet_seite(dienst, browser):  # AC-7
    async with seite(dienst, browser, pfad="/#/erstes-geraet") as s:
        assert await ueberschrift(s) == t("web.erstes.titel")
        assert await s.get_by_label(t("web.erstes.code")).is_visible()
        assert await s.get_by_label(t("web.erstes.name")).is_visible()
        assert await s.get_by_role("button", name=t("web.erstes.knopf")).is_visible()


@pytest.mark.parametrize("browser", BROWSER)
async def test_unangemeldet_nur_anmelden_und_erstes_geraet(dienst, browser):  # AC-11
    async with seite(dienst, browser) as s:
        for ziel in ("#/eingang", "#/personen", "#/irgendwas"):
            await s.evaluate(f"location.hash = '{ziel}'")
            assert await ueberschrift(s) == t("web.anmelden.titel"), ziel
            assert await s.get_by_role("navigation").count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_rahmen_mit_navigation(dienst, browser):  # AC-12 (Firefox und WebKit mit direkt angelegter Sitzung, AC-16)
    for groesse in (HANDY, RECHNER):
        async with seite(dienst, browser, groesse, angemeldet=True) as s:
            await rahmen_sichtbar(s)
            assert await ueberschrift(s) == t("web.nav.eingang")
            nav = (await s.get_by_role("navigation").bounding_box())
            if groesse is HANDY:
                assert nav["y"] > groesse["height"] / 2 and groesse["width"] - 30 < nav["width"] < groesse["width"]  # schwebende Leiste über die ganze Breite (#85, #351)
            else:
                assert nav["x"] <= 16 and nav["width"] < groesse["width"] / 2 and nav["height"] >= groesse["height"] - 40
            for schluessel in NAV:
                am_handy_oben = groesse is HANDY and schluessel == "einstellungen"  # Setup sitzt am Handy als Symbol oben rechts (#351)
                eintrag = s.locator(".kopf-setup") if am_handy_oben else s.get_by_role("navigation").get_by_role("link", name=t("web.nav." + schluessel))
                await eintrag.click()
                assert await ueberschrift(s) == t("web.nav." + schluessel)
                assert await eintrag.get_attribute("aria-current") == "page"
                assert await s.get_by_role("navigation").locator("[aria-current=page]").count() == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_angemeldet_landet_in_der_inbox(dienst, browser):  # AC-11 (angemeldet)
    async with seite(dienst, browser, angemeldet=True) as s:
        await rahmen_sichtbar(s)
        for ziel in ("#/anmelden", "#/erstes-geraet"):
            await s.evaluate(f"location.hash = '{ziel}'")
            assert await ueberschrift(s) == t("web.nav.eingang"), ziel
            assert await s.get_by_role("navigation").count() == 1


SEITEN = (("anmelden", "/", False), ("erstes-geraet", "/#/erstes-geraet", False), ("rahmen", "/#/eingang", True),
          ("heute", "/#/heute", True), ("ueberblick", "/#/ueberblick", True))


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("name,pfad,angemeldet", SEITEN)
async def test_masse_und_beschriftung(dienst, browser, name, pfad, angemeldet):  # AC-13
    for groesse in (HANDY, RECHNER):
        async with seite(dienst, browser, groesse, angemeldet=angemeldet, pfad=pfad) as s:
            await ueberschrift(s)
            fehler = await s.evaluate("""() => {
              const f = [], de = document.documentElement;
              if (de.scrollWidth > de.clientWidth) f.push('seitwärts rollbar');
              for (const e of document.querySelectorAll('a, button, input, select, textarea, [role=button]')) {
                const r = e.getBoundingClientRect();
                if (!r.width) continue;
                if (r.height < 44) f.push('zu niedrig: ' + (e.textContent || e.name || e.id).trim() + ' ' + r.height);
                if (/INPUT|SELECT|TEXTAREA/.test(e.tagName) && parseFloat(getComputedStyle(e).fontSize) < 16) f.push('Schrift unter 16 px');
              }
              for (const e of document.querySelectorAll('h1, p, label, button, a')) {
                if (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflow !== 'visible') f.push('abgeschnitten: ' + e.textContent.trim());
              }
              return f;
            }""")
            assert not fehler, (name, groesse, fehler)


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("farben", ["light", "dark"])
@pytest.mark.parametrize("name,pfad,angemeldet", SEITEN)
async def test_barrierefreiheit(dienst, browser, farben, name, pfad, angemeldet):  # AC-14
    async with seite(dienst, browser, angemeldet=angemeldet, farben=farben, pfad=pfad) as s:
        await ueberschrift(s)
        ergebnis = await axe_modul.Axe().run(s)
        verstoesse = [(v["id"], v["help"]) for v in ergebnis.response["violations"]]
        assert not verstoesse, (name, farben, verstoesse)


# ---- AC-8 bis AC-10, AC-15: Passkey-Ablauf in Chromium mit virtuellem Passkey ---------------------------------------

async def erstes_geraet(s, code: str, name: str = "Telefon Dachs") -> None:
    await s.evaluate("location.hash = '#/erstes-geraet'")
    await s.get_by_label(t("web.erstes.code")).fill(code)
    await s.get_by_label(t("web.erstes.name")).fill(name)
    await s.get_by_role("button", name=t("web.erstes.knopf")).click()


async def test_erstes_geraet_einrichten(dienst):  # AC-8
    async with seite(dienst, "chromium", pfad="/#/erstes-geraet") as s:
        await virtueller_passkey(s)
        await erstes_geraet(s, dienst[1].code_ausstellen()["code"])
        await rahmen_sichtbar(s)
        assert await ueberschrift(s) == t("web.nav.eingang")
        assert s.url.endswith("#/eingang")
        assert any(c["name"] == SITZUNG for c in await s.context.cookies())


async def test_wieder_anmelden(dienst):  # AC-9
    async with seite(dienst, "chromium", pfad="/#/erstes-geraet") as s:
        await virtueller_passkey(s)
        await erstes_geraet(s, dienst[1].code_ausstellen()["code"])
        await rahmen_sichtbar(s)
        await s.context.clear_cookies()
        await s.goto(dienst[0] + "/")
        assert await ueberschrift(s) == t("web.anmelden.titel")
        await s.get_by_role("button", name=t("web.anmelden.knopf")).click()
        await rahmen_sichtbar(s)
        assert await ueberschrift(s) == t("web.nav.eingang")


async def test_fehler_bei_falschem_code_und_abbruch(dienst):  # AC-10
    async with seite(dienst, "chromium", pfad="/#/erstes-geraet") as s:
        cdp, kennung = await virtueller_passkey(s)
        await erstes_geraet(s, "00000000")
        await s.get_by_text(t("web.fehler")).wait_for()
        knopf = s.get_by_role("button", name=t("web.erstes.knopf"))
        assert await knopf.is_enabled()
        # Abbruch der Passkey-Abfrage: Der Nutzer bestätigt nicht.
        await cdp.send("WebAuthn.setUserVerified", {"authenticatorId": kennung, "isUserVerified": False})
        await s.reload()
        await erstes_geraet(s, dienst[1].code_ausstellen()["code"])
        await s.get_by_text(t("web.fehler")).wait_for()
        assert await s.get_by_role("button", name=t("web.erstes.knopf")).is_enabled()
        assert not any(c["name"] == SITZUNG for c in await s.context.cookies())
        assert await s.get_by_role("navigation").count() == 0


async def test_fremder_text_bleibt_text(dienst):  # AC-15
    boese = "<img src=x onerror=\"window.__ausgefuehrt=1\">"

    async def texte_veraendern(route):
        antwort = await route.fetch()
        daten = await antwort.json()
        daten["web.fehler"] = boese
        await route.fulfill(response=antwort, body=json.dumps(daten))

    async with seite(dienst, "chromium", pfad="/#/erstes-geraet", worker=False) as s:
        await s.route("**/api/texte", texte_veraendern)
        await s.reload()
        await virtueller_passkey(s)
        await erstes_geraet(s, "00000000")
        await s.locator(".ortzeile.fehler").wait_for()
        assert boese in await s.locator(".ortzeile.fehler").inner_text()
        assert await s.locator("img[src='x']").count() == 0
        assert await s.evaluate("window.__ausgefuehrt") is None
