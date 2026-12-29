"""Web-App installierbar im echten Browser (docs/specs/feature/web-app-installierbar.md, #55, AC-4 bis AC-7). Alle Daten sind erfunden.

Der Dienst läuft auf einer Kopie der Hülle; für „neue Version“ wird eine Datei verändert und der Dienst neu gestartet."""
import asyncio
import re
import shutil
import socket
import time

import pytest
from aiohttp import web

import beispiel
from inbox import seiten
from inbox.dienst import ANMELDUNG, app_bauen
from inbox.einstellungen import Einstellungen
from test_dienst import SCHLUESSEL
from test_versionswort import versionswort as versionswort_python
from test_oberflaeche import BROWSER, HANDY, axe_modul, playwright_api, seite, sitzung_aus_kopf, t  # noqa: F401

NEU = "Neue Version bereit"


def WORT_DER_HUELLE(kennung):
    return versionswort_python(kennung)


@pytest.fixture
def monat(speicher):
    return speicher, beispiel.anlegen(speicher)


SPUR = """(() => {
  window.__spur = []; const log = (...a) => window.__spur.push(performance.now().toFixed(0)+' '+a.join(' '));
  const o = ServiceWorkerRegistration.prototype.update;
  ServiceWorkerRegistration.prototype.update = function () { const n = (window.__n = (window.__n||0)+1); log('update#'+n+' start inst='+!!this.installing+' wait='+!!this.waiting);
    return o.call(this).then((r) => { log('update#'+n+' ok inst='+!!this.installing+' wait='+!!this.waiting+(this.installing? ' st='+this.installing.state:'')); return r; }, (e) => { log('update#'+n+' err '+e); throw e; }); };
  addEventListener('click', (e) => log('click '+(e.target&&e.target.textContent)+' disabled='+(e.target&&e.target.disabled)), true);
  navigator.serviceWorker && navigator.serviceWorker.addEventListener('controllerchange', () => log('controllerchange'));
})()"""


def _spur_mw(instanz):
    @web.middleware
    async def spur(req, handler):
        if req.path != "/sw.js":
            return await handler(req)
        instanz.spur.append(f"{time.monotonic():.3f} srv sw.js start {req.headers.get('Service-Worker', '')}")
        try:
            r = await handler(req)
        except BaseException as f:
            instanz.spur.append(f"{time.monotonic():.3f} srv sw.js fehler {f!r}")
            raise
        instanz.spur.append(f"{time.monotonic():.3f} srv sw.js ende {r.status} etag={r.headers.get('ETag')} len={r.content_length}")
        return r
    return spur


class Instanz:
    def __init__(self, speicher, ordner):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.adresse, self.speicher, self.ordner, self.runner, self.app = f"http://localhost:{self.port}", speicher, ordner, None, None
        self.spur = []

    async def start(self):
        self.app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=self.adresse), self.speicher)
        self.app.middlewares.insert(0, sitzung_aus_kopf)
        self.app.middlewares.insert(0, _spur_mw(self))
        self.runner = web.AppRunner(self.app)
        await self.runner.setup()
        await web.TCPSite(self.runner, "127.0.0.1", self.port).start()

    async def neu_starten(self):
        # Der Speicher bleibt offen: ein Neustart des Dienstes soll die Seite nicht in „ohne Netz“ schicken (#438).
        echt = self.speicher.schliessen
        self.speicher.schliessen = lambda: None
        try:
            await self.runner.cleanup()
        finally:
            self.speicher.schliessen = echt
        await self.start()

    def anmeldung(self):
        return self.app[ANMELDUNG]


@pytest.fixture
async def instanz(monat, tmp_path, monkeypatch):
    ordner = tmp_path / "oberflaeche"
    shutil.copytree(seiten.ORDNER, ordner)
    monkeypatch.setattr(seiten, "ORDNER", ordner)
    i = Instanz(monat[0], ordner)
    await i.start()
    yield i
    await i.runner.cleanup()


@pytest.fixture
def dienst(instanz):
    return instanz.adresse, instanz.anmeldung()


def huelle_aendern(instanz):
    css = instanz.ordner / "app.css"
    css.write_text(css.read_text(encoding="utf-8") + "\n/* neue Fassung */\n", encoding="utf-8")


async def bereit(s):
    await s.get_by_role("heading", level=1).wait_for()
    await s.wait_for_function("() => navigator.serviceWorker && navigator.serviceWorker.controller !== undefined", timeout=4000)
    await s.evaluate("() => Promise.race([navigator.serviceWorker.ready, new Promise((_, nein) => setTimeout(() => nein(new Error('kein Worker')), 3000))]).then(() => true)")


async def hinweise(s) -> int:
    return await s.get_by_role("status").filter(has_text=NEU).count()


@pytest.mark.parametrize("browser", BROWSER)
async def test_kein_phantom_hinweis(dienst, browser):  # AC-4
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s)
        assert await hinweise(s) == 0  # Erstinstallation
        await s.reload()
        await bereit(s)
        assert await hinweise(s) == 0  # Neuladen mit gleicher Version
        await s.goto(dienst[0] + "/#/einstellungen")
        await s.get_by_role("button", name=t("web.version.pruefen")).click()
        await s.get_by_text("· aktuell").wait_for()
        assert await hinweise(s) == 0  # Prüflauf ohne Änderung


@pytest.mark.parametrize("browser", BROWSER)
async def test_neue_version_hinweis_und_aktualisieren(instanz, dienst, browser):  # AC-5
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s)
        huelle_aendern(instanz)
        await instanz.neu_starten()
        await s.goto(dienst[0] + "/#/einstellungen")
        await s.get_by_role("button", name=t("web.version.pruefen")).click()
        await s.get_by_role("status").filter(has_text=NEU).wait_for()
        assert await hinweise(s) == 1
        ladungen = []
        s.on("load", lambda *_: ladungen.append(1))
        await s.locator("#versionskarte").get_by_role("button", name=t("web.hinweis.aktualisieren")).click()
        await s.wait_for_function("() => !document.body.innerText.includes('Neue Version bereit')")
        await s.wait_for_timeout(500)
        assert len(ladungen) == 1  # genau ein Neuladen
        assert await hinweise(s) == 0


# Nicht in WebKit: Playwright kann dort `set_offline` nicht mit einem Service Worker verbinden (Vorbild frieda-reist#154, #174).
@pytest.mark.parametrize("browser", ["chromium", "firefox"])
async def test_start_ohne_netz(dienst, browser):  # AC-6
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s)
        await s.context.set_offline(True)
        await s.reload()
        await s.get_by_role("heading", level=1).wait_for()
        assert await s.locator("#app").inner_text()
        # Nicht-GET und /api/ (außer Texte) gehen nie durch den Worker-Cache
        antwort = await s.evaluate("""async () => { try { const r = await fetch('/api/stand'); return r.status; } catch (e) { return 'netz'; } }""")
        assert antwort == "netz"


@pytest.mark.parametrize("browser", BROWSER)
async def test_einstellungen_abschnitt_version(dienst, browser):  # AC-7
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/einstellungen") as s:
        await s.locator(".version-fuss", has_text="Version ").wait_for()
        await bereit(s)
        assert "· aktuell" in await s.locator(".version-fuss").inner_text()
        knopf = s.get_by_role("button", name=t("web.version.pruefen"))
        # Der Knopf wird beim Anmelden des Workers noch einmal gezeichnet: auf den stehenden warten, statt den alten zu messen.
        await s.wait_for_function("(text) => [...document.querySelectorAll('.version-fuss button')].some((b) => b.textContent === text && b.getBoundingClientRect().height >= 44)", arg=t("web.version.pruefen"))
        meta = await s.locator('meta[name="huellenversion"]').get_attribute("content")
        inhalt = await s.locator(".version-fuss").inner_text()
        assert t("web.version.stand").replace("{v}", WORT_DER_HUELLE(meta)) in inhalt  # #439: das Wort, nicht die Kennung
        assert t("web.version.kennung").replace("{k}", meta) in inhalt


@pytest.mark.parametrize("browser", BROWSER)
async def test_pruefknopf_bleibt_derselbe(dienst, browser):
    """#563: Nach einer Prüfung steht derselbe Knopf da, kein neu gebauter: Fokus und Verweise auf ihn bleiben gültig (sonst
    verliert, wer gerade auf ihm steht, die Stelle, und ein Test greift ins Leere)."""
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/einstellungen") as s:
        await bereit(s)
        knopf = s.get_by_role("button", name=t("web.version.pruefen"))
        await knopf.wait_for()
        griff = await knopf.element_handle()
        await knopf.click()
        await s.wait_for_function("(b) => !b.disabled", arg=griff)
        assert await griff.evaluate("(b) => b.isConnected")
        assert await knopf.count() == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_worker_nur_version(dienst, browser):  # AC-7
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/") as s:
        await s.add_init_script("Object.defineProperty(navigator, 'serviceWorker', {value: undefined})")
        await s.goto(dienst[0] + "/#/einstellungen")
        await s.reload()
        await s.locator(".version-fuss", has_text="Version ").wait_for()
        assert await s.get_by_role("button", name=t("web.version.pruefen")).count() == 0
        assert "Version " in await s.locator(".version-fuss").inner_text()


# --- Suche nach Neuem wie die erprobten PWAs (#438) ---

ZAEHLER = """() => { window.__updates = 0; const o = ServiceWorkerRegistration.prototype.update;
  ServiceWorkerRegistration.prototype.update = function () { window.__updates++; return o.call(this); }; }"""
VOR = "() => { const j = Date.now; const v = (window.__versatz = (window.__versatz || 0) + 120000); Date.now = () => j.call(Date) + v; }"


async def rueckkehr(s, art):
    await s.evaluate(VOR)  # zwei Minuten später: die Drossel von einer Minute ist abgelaufen
    if art == "pageshow":
        await s.evaluate("() => window.dispatchEvent(new Event('pageshow'))")
    else:
        await s.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("art", ["pageshow", "visibilitychange"])
async def test_rueckkehr_findet_neue_version(instanz, dienst, browser, art):
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s)
        huelle_aendern(instanz)
        await instanz.neu_starten()
        await rueckkehr(s, art)
        await s.get_by_role("status").filter(has_text=NEU).wait_for()


@pytest.mark.parametrize("browser", BROWSER)
async def test_drossel_und_wartende_version(instanz, dienst, browser):
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s)
        await s.evaluate(ZAEHLER)
        await s.wait_for_timeout(1500)  # eine Prüfung beim Start ist durch
        vorher = await s.evaluate("() => window.__updates")
        await s.evaluate("() => window.dispatchEvent(new Event('pageshow'))")  # unter einer Minute nach der letzten Prüfung
        await s.wait_for_timeout(500)
        assert await s.evaluate("() => window.__updates") == vorher
        await s.evaluate("() => { window.__updates = 0; }")
        await rueckkehr(s, "pageshow")
        await s.wait_for_function("() => window.__updates >= 1")
        erste = await s.evaluate("() => window.__updates")
        await rueckkehr(s, "pageshow")
        await s.wait_for_function(f"() => window.__updates > {erste}")
        # Wartet eine Version, sucht die Seite nicht mehr
        huelle_aendern(instanz)
        await instanz.neu_starten()
        await rueckkehr(s, "pageshow")
        await s.get_by_role("status").filter(has_text=NEU).wait_for()
        zahl = await s.evaluate("() => window.__updates")
        await rueckkehr(s, "pageshow")
        await s.wait_for_timeout(300)
        assert await s.evaluate("() => window.__updates") == zahl


@pytest.mark.parametrize("browser", BROWSER)
async def test_unsichtbar_keine_suche(dienst, browser):
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s)
        await s.evaluate(ZAEHLER)
        await s.evaluate("() => Object.defineProperty(document, 'visibilityState', {get: () => 'hidden', configurable: true})")
        await rueckkehr(s, "pageshow")
        await s.wait_for_timeout(300)
        assert await s.evaluate("() => window.__updates") == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_rueckfall_neuladen_ohne_controllerchange(instanz, dienst, browser):
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        # der Wechsel kommt nie: der Auftrag zur Übernahme erreicht den wartenden Worker nicht
        await s.add_init_script("""(() => { const o = ServiceWorker.prototype.postMessage;
          ServiceWorker.prototype.postMessage = function (m, ...r) { if (m && m.art === 'uebernehmen') return; return o.call(this, m, ...r); }; })()""")
        await s.add_init_script(SPUR)
        await bereit(s)
        await s.goto(dienst[0] + "/?neu")  # eine Navigation: nun steuert der Worker die Seite
        await bereit(s)
        await s.goto(dienst[0] + "/#/einstellungen")
        await s.get_by_role("button", name=t("web.version.pruefen")).wait_for()
        instanz.spur.append(f"{time.monotonic():.3f} test neustart beginnt; seite {await s.evaluate('performance.now()'):.0f}")
        huelle_aendern(instanz)
        await instanz.neu_starten()
        instanz.spur.append(f"{time.monotonic():.3f} test neustart fertig; seite {await s.evaluate('performance.now()'):.0f}")
        await s.get_by_role("button", name=t("web.version.pruefen")).dispatch_event("click", timeout=15000)
        try:
            await s.get_by_role("status").filter(has_text=NEU).wait_for(timeout=15000)
        except Exception:
            seite_spur = await s.evaluate("window.__spur")
            satz = await s.locator(".version-satz").all_inner_texts()
            knopf = await s.evaluate("[...document.querySelectorAll('button')].map(b => b.textContent + (b.disabled ? '(aus)' : '')).join(' | ')")
            reg = await s.evaluate("navigator.serviceWorker.getRegistration().then(r => ({i: r.installing && r.installing.state, w: r.waiting && r.waiting.state, a: r.active && r.active.state, c: !!navigator.serviceWorker.controller}))")
            print("\nSPUR494", browser, "\n".join(["seite:"] + seite_spur + ["dienst:"] + instanz.spur), satz, knopf, reg, s.diagnose[-20:], sep="\n")
            raise
        ladungen = []
        s.on("load", lambda *_: ladungen.append(time.monotonic()))
        beginn = time.monotonic()
        await s.locator("#versionskarte").get_by_role("button", name=t("web.hinweis.aktualisieren")).click()
        # Auf den Zustand warten (das Neuladen), nicht auf feste Zeiten: ein langsamer Lauf (Firefox in der CI) verschiebt nur den Zeitpunkt.
        while not ladungen and time.monotonic() - beginn < 20:
            await asyncio.sleep(0.1)
        assert ladungen, "kein Neuladen nach dem Rückfall"
        assert ladungen[0] - beginn >= 3.5  # nicht vor Ablauf der 4 s des Rückfalls
        await asyncio.sleep(1.5)
        assert len(ladungen) == 1  # und genau einmal


@pytest.mark.parametrize("browser", BROWSER)
async def test_pruefen_findet_version_bei_laufender_browserpruefung(instanz, dienst, browser):
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s)
        await s.goto(dienst[0] + "/#/einstellungen")
        knopf = s.get_by_role("button", name=t("web.version.pruefen"))
        await knopf.wait_for()
        # Der Browser legt den Klick mit einer laufenden Prüfung zusammen: sie hat sw.js schon vor dem neuen Stand gelesen.
        await s.evaluate("""() => { const o = ServiceWorkerRegistration.prototype.update; let erste = true;
          ServiceWorkerRegistration.prototype.update = function () { if (erste) { erste = false; return Promise.resolve(this); } return o.call(this); }; }""")
        huelle_aendern(instanz)
        await instanz.neu_starten()
        await knopf.dispatch_event("click", timeout=15000)
        await s.get_by_role("status").filter(has_text=NEU).wait_for(timeout=15000)


async def test_pruefen_versucht_es_nach_getrennter_verbindung_noch_einmal(instanz, dienst):
    """#521: Nach dem Neustart des Dienstes scheitern Abrufe über alte Verbindungen; „aktuell“ wäre dann falsch."""
    async with seite(dienst, "chromium", HANDY, angemeldet=True) as s:
        await bereit(s)
        await s.goto(dienst[0] + "/#/einstellungen")
        knopf = s.get_by_role("button", name=t("web.version.pruefen"))
        await knopf.wait_for()
        # Beide Prüfungen eines Klicks scheitern sofort, wie über eine getrennte Verbindung; danach geht es wieder.
        await s.evaluate("""() => { const o = ServiceWorkerRegistration.prototype.update; let ende = 0;
          ServiceWorkerRegistration.prototype.update = function () { ende ||= performance.now() + 300;
            return performance.now() < ende ? Promise.reject(new TypeError('getrennt')) : o.call(this); }; }""")
        huelle_aendern(instanz)
        await instanz.neu_starten()
        await knopf.click()
        await s.locator(".version-fuss").get_by_text(NEU).wait_for()


async def neue_version_melden(instanz, dienst, s):
    """Die Hülle ändert sich; die Seite findet die neue Version über „Auf Neueres prüfen“ in den Einstellungen."""
    await bereit(s)
    huelle_aendern(instanz)
    await instanz.neu_starten()
    await s.goto(dienst[0] + "/#/einstellungen")
    await s.get_by_role("button", name=t("web.version.pruefen")).click()


KARTE = "#versionskarte"
FELD = "() => { const f = document.createElement('textarea'); f.id = 'probe-feld'; f.setAttribute('aria-label', 'Probe'); document.getElementById('app').append(f); }"


@pytest.mark.parametrize("browser", BROWSER)
async def test_spaeter_blendet_aus_und_alte_version_laeuft(instanz, dienst, browser):  # #440
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await neue_version_melden(instanz, dienst, s)
        karte = s.locator(KARTE)
        await karte.wait_for(state="visible")
        spaeter = karte.get_by_role("button", name=t("web.hinweis.spaeter"))
        aktualisieren = karte.get_by_role("button", name=t("web.hinweis.aktualisieren"))
        # Karte unten über der Navigation (BED-01); „Später“ links, der Hauptknopf rechts (BED-15)
        k, n = await karte.bounding_box(), await s.locator("nav").bounding_box()
        assert k["y"] + k["height"] <= n["y"] + 1
        assert (await spaeter.bounding_box())["x"] < (await aktualisieren.bounding_box())["x"]
        assert (await spaeter.bounding_box())["height"] >= 44
        assert await s.locator("#leiste").is_hidden()  # nicht mehr oben
        ladungen = []
        s.on("load", lambda *_: ladungen.append(1))
        await spaeter.click()
        await karte.wait_for(state="hidden")
        await rueckkehr(s, "pageshow")
        await s.wait_for_timeout(1500)
        assert await karte.is_hidden() and not ladungen  # bleibt aus, die alte Version läuft weiter
        # „Aktualisieren“ steht weiter in den Einstellungen (nicht in der Karte) und wirkt
        weiter = s.locator(".version-fuss").get_by_role("button", name=t("web.hinweis.aktualisieren"))
        await weiter.click()
        await s.wait_for_function("() => !document.body.innerText.includes('Neue Version bereit')")


@pytest.mark.parametrize("browser", BROWSER)
async def test_angefangener_text_haelt_den_hinweis_zurueck(instanz, dienst, browser):  # #440, PWA-04
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s)
        await s.goto(dienst[0] + "/#/einstellungen")
        await s.get_by_role("button", name=t("web.version.pruefen")).wait_for()
        await s.evaluate(FELD)
        feld = s.get_by_label("Probe")
        await feld.fill("Guten Tag Frau Beispiel, ich melde mich")
        huelle_aendern(instanz)
        await instanz.neu_starten()
        await s.get_by_role("button", name=t("web.version.pruefen")).click()
        await s.locator(".version-fuss").get_by_text(NEU).wait_for()  # die Version ist da (Einstellungen)
        await s.wait_for_timeout(2500)
        assert await s.locator(KARTE).is_hidden()  # aber kein Hinweis über dem Text
        await feld.fill("")  # gesendet oder geleert
        await s.locator(KARTE).wait_for(state="visible", timeout=4000)
        await feld.fill("noch einmal angefangen")
        await s.locator(KARTE).wait_for(state="hidden", timeout=4000)  # wer wieder tippt, dem verschwindet er


@pytest.mark.parametrize("browser", BROWSER)
async def test_offenes_fenster_haelt_den_hinweis_zurueck(instanz, dienst, browser):  # #440, BED-02
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s)
        await s.goto(dienst[0] + "/#/einstellungen")
        await s.get_by_role("button", name=t("web.version.pruefen")).wait_for()
        await s.evaluate("() => { const d = document.createElement('dialog'); d.id = 'probe-fenster'; d.textContent = 'Probe'; document.getElementById('app').append(d); d.showModal(); }")
        huelle_aendern(instanz)
        await instanz.neu_starten()
        await s.get_by_role("button", name=t("web.version.pruefen")).dispatch_event("click")
        await s.locator(".version-fuss").get_by_text(NEU).wait_for()
        await s.wait_for_timeout(2500)
        assert await s.locator(KARTE).is_hidden()
        await s.evaluate("() => document.getElementById('probe-fenster').close()")
        await s.locator(KARTE).wait_for(state="visible", timeout=4000)


@pytest.mark.parametrize("browser", BROWSER)
async def test_neuladen_ohne_tipp_wartet_auf_den_text(instanz, dienst, browser):  # #440, PWA-04
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s)
        await s.goto(dienst[0] + "/?neu")  # eine Navigation: nun steuert der Worker die Seite
        await bereit(s)
        await s.goto(dienst[0] + "/#/einstellungen")
        await s.get_by_role("button", name=t("web.version.pruefen")).wait_for()
        await s.evaluate(FELD)
        feld = s.get_by_label("Probe")
        await feld.fill("angefangene Antwort")
        ladungen = []
        s.on("load", lambda *_: ladungen.append(1))
        # Ein anderer Tab hat den Wechsel ausgelöst: `controllerchange` ohne Tipp
        await s.evaluate("() => navigator.serviceWorker.dispatchEvent(new Event('controllerchange'))")
        await s.wait_for_timeout(2500)
        assert not ladungen  # kein Neuladen über dem Text
        await feld.fill("")
        await s.wait_for_function("() => true")
        for _ in range(40):
            if ladungen:
                break
            await s.wait_for_timeout(100)
        assert len(ladungen) == 1  # danach genau einmal


@pytest.mark.parametrize("browser", BROWSER)
async def test_hinweis_nennt_laufende_und_neue_version_als_wort(instanz, dienst, browser):  # #439
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s)
        alt = versionswort_python(await s.locator('meta[name="huellenversion"]').get_attribute("content"))
        huelle_aendern(instanz)
        await instanz.neu_starten()
        seite_neu = await (await s.context.request.get(dienst[0] + "/")).text()
        neu = versionswort_python(re.search(r'name="huellenversion" content="([0-9a-f]+)"', seite_neu).group(1))
        await s.goto(dienst[0] + "/#/einstellungen")
        await s.get_by_role("button", name=t("web.version.pruefen")).click()
        leiste = s.get_by_role("status").filter(has_text=NEU).first
        await leiste.wait_for()
        assert f"die Version „{alt}“ → die Version „{neu}“" in await leiste.inner_text()
        assert alt != neu
