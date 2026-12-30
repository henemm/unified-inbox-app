"""Web-Push auf dem Gerät: Schalter, Worker und Mitteilung im echten Browser (docs/specs/fast/web-push.md, #26/#180,
AC-9, AC-10 und AC-12, dazu AC-1 und AC-8 über die Oberfläche). Nur Chromium; das Abo und die Erlaubnis des Browsers sind
gestubbt, der Versand ist ausgetauscht (kein Push-Dienst, kein Netz). Alle Daten erfunden."""
import asyncio
import json
import re
import socket
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from aiohttp import web

import beispiel
from inbox import texte
from inbox.dienst import ANMELDUNG, MITTEILUNGEN, app_bauen
from inbox.einstellungen import Einstellungen
from test_dienst import SCHLUESSEL
from browser_teilen import browser_holen
from zeitgrenze import browser_nicht_installiert
from test_mitteilungen import ENDPUNKT, Abo, Sender, geraet
from test_oberflaeche import HANDY, SITZUNG, playwright_api, sitzung_aus_kopf, sitzung_direkt, t

NEUE_SCHLUESSEL = ("titel", "aus", "an", "probe", "blockiert", "iphone", "probe_gesendet", "app")
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"

# Ersetzt Abo und Erlaubnis: Headless-Chromium hat keinen Push-Dienst. Nach `subscribe` liefert `getSubscription` dasselbe Abo.
STUB = """(({ abo, erlaubnis, nachfrage }) => {
  let aktuell = null;
  const neu = () => ({ endpoint: abo.endpoint, expirationTime: null, toJSON() { return { endpoint: abo.endpoint, expirationTime: null, keys: abo.keys }; },
    unsubscribe: async () => { aktuell = null; return true; } });
  PushManager.prototype.subscribe = async function (optionen) { window.__abo_optionen = optionen; aktuell = neu(); return aktuell; };
  PushManager.prototype.getSubscription = async function () { return aktuell; };
  let stand = erlaubnis;
  Object.defineProperty(Notification, 'permission', { get: () => stand, configurable: true });
  Notification.requestPermission = async () => { window.__nachgefragt = (window.__nachgefragt || 0) + 1; stand = nachfrage; return stand; };
})"""


@pytest.fixture
def sender():
    return Sender()


@pytest.fixture
async def dienst(monat, sender):
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        port = so.getsockname()[1]
    adresse = f"http://localhost:{port}"
    speicher, _ = monat
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=adresse), speicher, mitteilung_sender=sender)
    app.middlewares.insert(0, sitzung_aus_kopf)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    yield adresse, app[ANMELDUNG], app[MITTEILUNGEN], speicher
    await runner.cleanup()


@pytest.fixture
def monat(speicher):
    from datetime import date, timedelta
    ab = date.today() - timedelta(days=29)
    nummern = beispiel.anlegen(speicher, (ab + timedelta(days=(7 - ab.weekday()) % 7)).isoformat())
    return speicher, nummern


@asynccontextmanager
async def einstellungen(dienst, abo: Abo, erlaubnis="default", nachfrage="granted", agent=None, worker=False):
    """Chromium mit Sitzung, gestubbtem Abo und Erlaubnis; `worker` nimmt das volle Chromium, in dem der Service Worker
    Push-Nachrichten bekommt. Echte Erlaubnis zum Anzeigen bekommt der Browser nie (#559): Eine Mitteilung des Workers
    landete sonst in der Mitteilungszentrale des Rechners, auf dem der Test läuft. Angezeigt wird nur im Ersatz (`worker_ersatz`)."""
    adresse, anmeldung, _, _ = dienst
    try:
        b = await browser_holen("chromium", **({"channel": "chromium"} if worker else {}))
    except Exception as f:  # noqa: BLE001
        import os
        if os.environ.get("CI") or not browser_nicht_installiert(f):
            raise
        pytest.skip(f"chromium nicht verfügbar: {type(f).__name__}")
    kontext = await b.new_context(viewport=HANDY, color_scheme="light", locale="de-DE", service_workers="allow",
                                  **({"user_agent": agent} if agent else {}))
    try:
        await kontext.add_cookies([{"name": SITZUNG, "value": sitzung_direkt(adresse, anmeldung), "domain": "localhost",
                                    "path": "/", "secure": True, "httpOnly": True, "sameSite": "Strict"}])
        await kontext.add_init_script(f"{STUB}({{abo: {{endpoint: {abo.endpoint!r}, keys: {{p256dh: {abo.p256dh!r}, auth: {abo.auth!r}}}}}, "
                                      f"erlaubnis: {erlaubnis!r}, nachfrage: {nachfrage!r}}});")
        s = await kontext.new_page()
        s.set_default_timeout(4000)
        await s.goto(adresse + "/#/einstellungen/mitteilungen")
        yield s
    finally:
        await kontext.close()


# Ersatz im Service Worker (#559): showNotification hält Titel und Optionen fest, statt eine echte Mitteilung zu zeigen;
# getNotifications liefert das Festgehaltene, close() nimmt es weg. So prüfen die Tests Titel, Text und Tipp-Ziel, ohne dass auf
# dem Rechner je eine Mitteilung erscheint. Ohne Erlaubnis (siehe `einstellungen`) schlüge ein echter Aufruf ohnehin fehl.
WORKER_ERSATZ = """() => {
  const liste = [];
  self.__mitteilungen = liste;
  const zeigen = async function (title, optionen = {}) {
    const n = { title, body: optionen.body || '', data: optionen.data, tag: optionen.tag || '',
      close() { const i = liste.indexOf(n); if (i >= 0) liste.splice(i, 1); } };
    liste.push(n);
  };
  const holen = async function () { return liste.slice(); };
  ServiceWorkerRegistration.prototype.showNotification = zeigen;
  ServiceWorkerRegistration.prototype.getNotifications = holen;
  self.registration.showNotification = zeigen;
  self.registration.getNotifications = holen;
  return true;
}"""

# Tipp auf die festgehaltene Mitteilung: dasselbe, was der Browser beim Tipp schickt, als Ereignis mit Mitteilung und waitUntil.
WORKER_TIPP = """async () => {
  const n = self.__mitteilungen[0];
  const e = new Event('notificationclick');
  const warten = [];
  Object.defineProperty(e, 'notification', { value: n });
  e.waitUntil = (p) => warten.push(p);
  self.dispatchEvent(e);
  await Promise.allSettled(warten);
}"""


async def worker_ersatz(s):
    """Der Service Worker der Seite, mit dem Ersatz für Mitteilungen; wartet, bis er läuft."""
    for _ in range(100):
        if s.context.service_workers:
            break
        await asyncio.sleep(0.05)
    worker = s.context.service_workers[0]
    # Vor allem anderen: Der Worker darf keine echte Erlaubnis haben, sonst bricht der Test ab, bevor eine Push-Nachricht kommt.
    assert await worker.evaluate("() => Notification.permission") != "granted"
    assert await worker.evaluate(WORKER_ERSATZ)
    return worker


async def angezeigt(worker) -> list:
    """[Titel, Text] jeder Mitteilung, die der Worker angezeigt hätte."""
    for _ in range(100):
        liste = await worker.evaluate("() => self.__mitteilungen.map((n) => [n.title, n.body])")
        if liste:
            return liste
        await asyncio.sleep(0.05)
    return []


def schalter(s):
    return s.get_by_role("switch", name=t("web.mitteilung.titel"))


def abos(speicher) -> int:
    return speicher.db.execute("SELECT COUNT(*) FROM push_abos").fetchone()[0]


def test_texte_in_beiden_sprachen():  # AC-12
    for sprache in ("de", "en"):
        for k in NEUE_SCHLUESSEL:
            assert texte.KATALOGE[sprache]["web.mitteilung." + k]
    assert t("web.mitteilung.titel") == "Mitteilungen auf diesem Gerät"
    assert t("web.mitteilung.aus") == "Aus. Beim Einschalten fragt das Gerät einmal, ob die Inbox Mitteilungen schicken darf."  # #523
    assert t("web.mitteilung.an") == "Dieses Gerät bekommt Mitteilungen. Du kannst es jederzeit ausschalten."  # #523
    assert t("web.mitteilung.probe") == "Probe senden"
    assert t("web.mitteilung.blockiert") == ("Der Browser blockiert Mitteilungen für diese Seite. Erlaube sie in den Einstellungen "
                                             "des Browsers und öffne die Seite neu.")
    assert t("web.mitteilung.iphone") == ("Mitteilungen gehen auf dem iPhone erst, wenn die Web-App auf dem Home-Bildschirm liegt: "
                                          "Teilen, dann „Zum Home-Bildschirm“.")


async def test_schalter_aus_an_aus_wirkt_auf_das_abo(dienst):  # AC-1, AC-10
    abo = Abo()
    _, _, _, speicher = dienst
    async with einstellungen(dienst, abo) as s:
        await schalter(s).wait_for()
        assert await schalter(s).get_attribute("aria-checked") == "false"
        assert await s.get_by_text(t("web.mitteilung.aus")).is_visible()
        assert await s.get_by_role("button", name=t("web.mitteilung.probe")).count() == 0
        assert abos(speicher) == 0 and await s.evaluate("window.__nachgefragt || 0") == 0  # gefragt wird erst beim Tipp
        await schalter(s).click()
        await s.wait_for_function("() => document.querySelector('.mitteilung-karte [role=switch]').getAttribute('aria-checked') === 'true'")
        assert await s.evaluate("window.__nachgefragt") == 1
        assert abos(speicher) == 1
        assert await s.get_by_text(t("web.mitteilung.an")).is_visible()
        assert await s.get_by_role("button", name=t("web.mitteilung.probe")).is_visible()
        await s.reload()  # der Zustand kommt vom Dienst
        await schalter(s).wait_for()
        assert await schalter(s).get_attribute("aria-checked") == "true"
        await schalter(s).click()
        await s.wait_for_function("() => document.querySelector('.mitteilung-karte [role=switch]').getAttribute('aria-checked') === 'false'")
        assert abos(speicher) == 0
        assert await s.get_by_text(t("web.mitteilung.aus")).is_visible()


async def test_probe_geht_nur_an_dieses_geraet(dienst, sender):  # AC-8
    abo = Abo()
    _, _, mt, speicher = dienst
    fremd = Abo("https://push.example.net/wpush/v2/anderes-geraet")
    mt.anmelden(geraet(speicher, "Tablet Marder"), fremd.endpoint, fremd.p256dh, fremd.auth)
    async with einstellungen(dienst, abo) as s:
        await schalter(s).click()
        knopf = s.get_by_role("button", name=t("web.mitteilung.probe"))
        await knopf.click()
        await s.get_by_text(t("web.mitteilung.probe_gesendet")).wait_for()
    assert sender.ziele == [ENDPUNKT]


async def test_vom_browser_blockiert_sperrt_den_schalter(dienst):  # AC-10
    async with einstellungen(dienst, Abo(), erlaubnis="denied") as s:
        await schalter(s).wait_for()
        assert await schalter(s).is_disabled()
        assert await s.get_by_text(t("web.mitteilung.blockiert")).is_visible()
        assert await s.get_by_role("button", name=t("web.mitteilung.probe")).count() == 0


async def test_verweigerte_frage_bleibt_aus(dienst):  # AC-10
    _, _, _, speicher = dienst
    async with einstellungen(dienst, Abo(), nachfrage="denied") as s:
        await schalter(s).click()
        await s.get_by_text(t("web.mitteilung.blockiert")).wait_for()
        assert await schalter(s).get_attribute("aria-checked") == "false" and abos(speicher) == 0


async def test_iphone_ohne_home_bildschirm_zeigt_nur_die_erklaerung(dienst):  # AC-10
    async with einstellungen(dienst, Abo(), agent=IPHONE) as s:
        await s.get_by_text(t("web.mitteilung.iphone")).wait_for()
        assert await schalter(s).count() == 0


async def test_worker_zeigt_die_mitteilung_und_der_tipp_oeffnet_die_app(dienst):  # AC-9
    adresse, _, _, _ = dienst
    async with einstellungen(dienst, Abo(), worker=True) as s:
        await schalter(s).click()
        await s.wait_for_function("() => document.querySelector('.mitteilung-karte [role=switch]').getAttribute('aria-checked') === 'true'")
        worker = await worker_ersatz(s)
        await push(s, adresse, '{"anlass":"probe"}')
        assert await angezeigt(worker) == [[t("web.hinweis.mitteilung_titel.probe"), t("web.hinweis.mitteilung.probe")]]
        # Tipp darauf: der Worker erhält `notificationclick`; das offene Fenster wird fokussiert, die Mitteilung geschlossen.
        await worker.evaluate(WORKER_TIPP)
        assert await worker.evaluate("() => self.__mitteilungen.length") == 0
        assert len(s.context.pages) == 1  # kein zweites Fenster


async def push(s, adresse: str, daten: str) -> None:
    """Schickt dem Service Worker eine Push-Nachricht wie der Push-Dienst (über die Entwicklerschnittstelle von Chromium)."""
    cdp = await s.context.new_cdp_session(s)
    kennungen: list[str] = []
    cdp.on("ServiceWorker.workerRegistrationUpdated", lambda e: kennungen.extend(r["registrationId"] for r in e["registrations"]))
    await cdp.send("ServiceWorker.enable")
    for _ in range(40):
        if kennungen:
            break
        await asyncio.sleep(0.05)
    assert kennungen
    await cdp.send("ServiceWorker.deliverPushMessage", {"origin": adresse, "registrationId": kennungen[0], "data": daten})


@pytest.mark.parametrize("anlass,ziel", [('nachricht","nr":7,"x":"', "#/unterhaltung/7"), ('vorgang","nr":4,"x":"', "#/vorgaenge/4"),
                                         ('termin","nr":9,"x":"', "#/termine/9"), ("ueberblick", "#/ueberblick"), ("nachricht", "#/eingang"), ("wichtig", "#/eingang"),
                                         ("vorgang", "#/vorgaenge"), ("nachfassen", "#/vorgaenge"), ("termin", "#/termine"),
                                         ("quelle", "#/einstellungen/quellen"), ("probe", "#/einstellungen/mitteilungen")])
async def test_tipp_auf_die_mitteilung_fuehrt_zur_passenden_stelle(dienst, anlass, ziel):  # #479, PWA-18
    adresse, _, _, _ = dienst
    async with einstellungen(dienst, Abo(), worker=True) as s:
        await schalter(s).click()
        await s.wait_for_function("() => document.querySelector('.mitteilung-karte [role=switch]').getAttribute('aria-checked') === 'true'")
        worker = await worker_ersatz(s)
        await push(s, adresse, '{"anlass":"%s"}' % anlass)
        assert await angezeigt(worker)
        await s.evaluate("() => { location.hash = '#/suche'; }")  # woanders in der App
        await worker.evaluate(WORKER_TIPP)
        await s.wait_for_function("(z) => location.hash === z", arg=ziel, timeout=5000)
        assert len(s.context.pages) == 1


BEGINN = "2026-12-29T09:00:00Z"


@pytest.mark.parametrize("nutzlast,titel,text", [
    ({"anlass": "nachricht", "nr": 3, "kanal": "whatsapp", "titel": "Ida Sommer", "text": "Kommst du um acht? 🙂"},
     "Ida Sommer", "WhatsApp · Kommst du um acht? 🙂"),
    ({"anlass": "nachricht", "kanal": "signal", "titel": "Ida Sommer", "gruppe": "Chor", "zahl": 3, "text": "Bis gleich"},
     "Ida Sommer in Chor", "Signal · 3 neue: Bis gleich"),
    ({"anlass": "nachricht", "kanal": "whatsapp", "titel": "Ida Sommer", "anhang": "sprache"},
     "Ida Sommer", "WhatsApp · Sprachnachricht"),
    ({"anlass": "nachricht"}, "Neue Nachricht", "Eine neue Nachricht."),
    ({"anlass": "wichtig", "kanal": "mail", "titel": "Jonas Albrecht", "text": "Angebot – bis Freitag zusagen"},
     "Wichtig: Jonas Albrecht", "E-Mail · Angebot – bis Freitag zusagen"),
    ({"anlass": "wichtig"}, "Wichtige Nachricht", "Eine Nachricht wartet auf deine Antwort."),
    ({"anlass": "vorgang", "nr": 4, "titel": "Dachstuhl", "text": "Angebot prüfen"}, "Dachstuhl", "Angebot prüfen"),
    ({"anlass": "vorgang", "nr": 4, "titel": "Dachstuhl"}, "Dachstuhl", "Ein Vorgang wartet jetzt auf dich."),
    ({"anlass": "nachfassen", "titel": "Dachstuhl", "text": "Angebot prüfen"}, "Dachstuhl", "Nachfassen: Angebot prüfen"),
    ({"anlass": "termin", "beginn": BEGINN, "titel": "Baubesprechung", "ort": "Lindenhof"}, "Baubesprechung", None),
    ({"anlass": "ueberblick", "text": "Zwei Dinge warten."}, "Überblick ist fertig", "Zwei Dinge warten."),
    ({"anlass": "quelle", "text": "Mail privat"}, "Quelle fällt aus", "Mail privat fällt länger aus."),
    ({"anlass": "quelle", "quelle": "eingang"}, "Quelle fällt aus", "Die Einschätzung durch Claude fällt länger aus."),
    ({"anlass": "quelle"}, "Quelle fällt aus", "Eine Quelle fällt länger aus."),
])
async def test_worker_zeigt_titel_und_text_je_anlass(dienst, nutzlast, titel, text):  # #523 (Wahl B)
    adresse, _, _, _ = dienst
    async with einstellungen(dienst, Abo(), worker=True) as s:
        await schalter(s).click()
        await s.wait_for_function("() => document.querySelector('.mitteilung-karte [role=switch]').getAttribute('aria-checked') === 'true'")
        worker = await worker_ersatz(s)
        await push(s, adresse, json.dumps(nutzlast))
        if text is None:  # die Uhrzeit rechnet das Gerät in seiner Zeitzone und Sprache
            uhrzeit = await s.evaluate("(b) => new Date(b).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })", BEGINN)
            text = "Um " + uhrzeit + " Uhr · Lindenhof"
        assert await angezeigt(worker) == [[titel, text]]


def test_kein_test_gibt_die_echte_erlaubnis_fuer_mitteilungen():  # #559: auf dem Rechner darf nie eine echte Mitteilung entstehen
    ordner = Path(__file__).resolve().parent
    for datei in sorted(ordner.glob("*.py")):
        text = datei.read_text(encoding="utf-8")
        assert not re.search(r"grant_permissions\([^)]*notifications", text), datei.name
        assert not re.search(r"permissions\s*=\s*\[[^\]]*notifications", text), datei.name
    worker_tests = (ordner / "test_mitteilungen_ui.py").read_text(encoding="utf-8")
    for kopf in re.findall(r"async with einstellungen\([^\n]*worker=True[^\n]*\n(?:.*\n){0,3}", worker_tests):
        assert "worker_ersatz(s)" in kopf, kopf  # jeder Test mit Worker setzt zuerst den Ersatz ein
