"""Die Web-App frischt ihre Daten bei Rückkehr und im Takt auf, ohne Neuladen (#437, Teil von #436). Echter Dienst, echter
Browser, alle Daten erfunden. Die Uhr der Seite steht unter der Hand des Tests (Playwright `clock`): Die Minute Abstand und der
Takt von fünf Minuten laufen in Sekunden ab."""
import asyncio
from datetime import date, timedelta

import pytest

import beispiel
from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_vorgaenge import umzug  # noqa: F401 – Fixture

NEU = "Frischer Vorgang Lindenhof"
SICHTBAR = "Object.defineProperty(document, 'visibilityState', {value: '%s', configurable: true}); document.dispatchEvent(new Event('visibilitychange'))"


@pytest.fixture
def monat(speicher):
    tag = date.today() - timedelta(days=27)
    return speicher, beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())


def neuer_vorgang(speicher, n):
    speicher.vorgang_anlegen(NEU, n[2:3], anlass="Gehört zusammen.")


async def grundlage_abwarten(s):
    """Neu laden und warten, bis die erste Frage nach dem Stand beantwortet ist (#666). Erst danach dürfen sich die Daten
    ändern: Die Seite frischt nur auf, was nach dieser Grundlage kam; eine Änderung davor steckt schon in der Grundlage.
    Die fertige Seite allein belegt das nicht, die Antwort kann unter Last später kommen.
    Es zählt nur eine fertig geladene Antwort des neuen Dokuments: Eine Frage der alten Seite, die noch unterwegs war, bricht
    das Neuladen ab, und auf ihr Ende zu warten hing ohne Zeitgrenze (CI, PR zu #666)."""
    neu = []
    def geladen(f):
        if f == s.main_frame:
            neu.append(f)
    s.on("framenavigated", geladen)
    try:
        async with s.expect_event("requestfinished", lambda r: bool(neu) and r.url.endswith("/api/stand"), timeout=15000):
            await s.reload()
    finally:
        s.remove_listener("framenavigated", geladen)


def lesen_verfolgen(s):
    """Merkt sich an der Seite, welche Abrufe der Schnittstelle noch laufen. Zwei zählen nicht: das Protokoll des Geräts und die
    Frage nach den Geräten, deren Inhalt die App nie liest (sie endet deshalb erst mit ihrer Frist)."""
    s.offen = set()
    zaehlt = lambda r: "/api/" in r.url and "geraeteprotokoll" not in r.url and not r.url.endswith("/api/anmeldung/geraete")
    def begonnen(r):
        if r.is_navigation_request() and r.frame == s.main_frame:
            s.offen.clear()  # neues Dokument: Was das alte noch holte, meldet nicht jeder Browser als gescheitert
        elif zaehlt(r):
            s.offen.add(r)
    s.on("request", begonnen)
    s.on("requestfinished", s.offen.discard)
    s.on("requestfailed", s.offen.discard)


async def vorspulen(s, ms):
    """Die Uhr der Seite erst vorstellen, wenn alle Abrufe fertig sind (#720). Die Uhr von Playwright stellt auch die Fristen
    `AbortSignal.timeout`: Ein noch laufender Abruf bräche sonst ab, die App hielte das zu Recht für einen Netzfehler und fragte
    nach dem Stand. Unter Last antwortet der Dienst oft erst, wenn die Ansicht schon steht."""
    ruhig = 0
    for _ in range(150):
        await s.wait_for_timeout(100)
        ruhig = 0 if s.offen else ruhig + 1
        if ruhig == 5:  # auch kein Abruf, der gleich auf einen fertigen folgt
            return await s.clock.fast_forward(ms)
    raise AssertionError(f"Abrufe laufen noch: {[r.url for r in s.offen]}")


async def bereit(s, adresse):
    """Seite Vorgänge steht, die Uhr ist unter Kontrolle, der Start liegt mehr als eine Minute zurück."""
    await s.clock.install()
    await s.goto(adresse + "/#/vorgaenge")
    lesen_verfolgen(s)
    await grundlage_abwarten(s)  # `seite` hat die Seite schon geladen: erst ein neues Dokument steht unter der Uhr des Tests
    await s.locator(".vorgang-gruppen").wait_for()
    await s.evaluate("window.__marke = 1")
    await vorspulen(s, 61000)


def abrufe(s):
    """Alle Abrufe der Schnittstelle ab jetzt (Pfade ohne Abfrage), ohne das Protokoll des Geräts (kein Abruf von Daten)."""
    liste = []
    s.on("request", lambda r: liste.append(r.url.split("//", 1)[1].split("/", 1)[1].split("?")[0]) if "/api/" in r.url and "geraeteprotokoll" not in r.url else None)
    return liste


@pytest.mark.parametrize("browser", BROWSER)
async def test_rueckkehr_zeigt_neuen_stand_ohne_neuladen(dienst, umzug, browser):
    speicher, v, u, n = umzug
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s, dienst[0])
        assert await s.get_by_text(NEU).count() == 0
        neuer_vorgang(speicher, n)
        await s.evaluate(SICHTBAR % "visible")
        await s.get_by_text(NEU).first.wait_for()
        assert await s.evaluate("window.__marke") == 1  # nicht neu geladen


@pytest.mark.parametrize("browser", BROWSER)
async def test_takt_zeigt_neuen_stand_ohne_ereignis(dienst, umzug, browser):
    speicher, v, u, n = umzug
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s, dienst[0])
        neuer_vorgang(speicher, n)
        await vorspulen(s, 5 * 60 * 1000 + 1000)
        await s.get_by_text(NEU).first.wait_for()
        assert await s.evaluate("window.__marke") == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_gleicher_stand_fragt_nur_den_stand(dienst, umzug, browser):
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s, dienst[0])
        liste = abrufe(s)
        await s.evaluate(SICHTBAR % "visible")
        await s.wait_for_timeout(1500)
        assert liste == ["api/stand"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_traege_antwort_beim_vorstellen_der_uhr_bricht_nicht_ab(dienst, umzug, browser):
    """Antwortet der Dienst unter Last erst, wenn die Ansicht schon steht, darf das Vorstellen der Uhr den Abruf nicht
    abbrechen (#720): Sonst fragt die App ein zweites Mal nach dem Stand."""
    async with seite(dienst, browser, HANDY, angemeldet=True, worker=False) as s:
        async def traege(route):
            await asyncio.sleep(2)  # die Last: die Antwort kommt nach der fertigen Ansicht
            try:
                await route.continue_()
            except Exception:  # noqa: BLE001 – das Neuladen hat die Anfrage verworfen
                pass
        await s.route("**/api/konten", traege)
        await bereit(s, dienst[0])
        liste = abrufe(s)
        await s.evaluate(SICHTBAR % "visible")
        await s.wait_for_timeout(1500)
        assert liste == ["api/stand"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_verborgene_seite_ruft_nichts_ab(dienst, umzug, browser):
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s, dienst[0])
        await s.evaluate(SICHTBAR % "hidden")
        liste = abrufe(s)
        await vorspulen(s, 6 * 60 * 1000)
        await s.wait_for_timeout(1000)
        assert liste == []


@pytest.mark.parametrize("browser", BROWSER)
async def test_eingabe_bleibt_erhalten_und_wird_danach_nachgeholt(dienst, umzug, browser):
    speicher, v, u, n = umzug
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s, dienst[0])
        await s.evaluate("() => { const f = document.createElement('textarea'); f.id = 'probe'; document.getElementById('app').append(f); f.focus(); f.value = 'halb geschriebene Antwort'; }")
        neuer_vorgang(speicher, n)
        await s.evaluate(SICHTBAR % "visible")
        await s.wait_for_timeout(1500)
        assert await s.get_by_text(NEU).count() == 0  # solange getippt wird, bleibt die Ansicht stehen
        assert await s.input_value("#probe") == "halb geschriebene Antwort"
        await s.evaluate("document.getElementById('probe').remove()")
        await vorspulen(s, 61000)
        await s.evaluate(SICHTBAR % "visible")
        await s.get_by_text(NEU).first.wait_for()


@pytest.mark.parametrize("browser", ("chromium",))
async def test_aeltere_antwort_ueberschreibt_nichts(dienst, umzug, browser):
    """Antwortet die Stand-Frage mit einer kleineren Zahl als der bekannten (verspätete, alte Antwort), ändert sich nichts."""
    speicher, v, u, n = umzug
    async with seite(dienst, browser, HANDY, angemeldet=True, worker=False) as s:
        await bereit(s, dienst[0])
        neuer_vorgang(speicher, n)
        await s.route("**/api/stand", lambda r: r.fulfill(status=200, content_type="application/json", body='{"stand": 0}'))
        liste = abrufe(s)
        await s.evaluate(SICHTBAR % "visible")
        await s.wait_for_timeout(1500)
        assert "api/vorgaenge" not in liste
        assert await s.get_by_text(NEU).count() == 0


@pytest.mark.parametrize("browser", ("chromium",))
async def test_auffrischen_loest_sich_nicht_selbst_wieder_aus(dienst, umzug, browser):
    """Am Rechner öffnet die Seite einen Vorgang und setzt dabei seine Lesemarke (ändert den Stand). Das Auffrischen darf daran
    nicht hängen bleiben: Nach einer Auffrischung liefert die nächste Rückkehr bei gleichem Stand nur die Stand-Frage."""
    speicher, v, u, n = umzug
    async with seite(dienst, browser, RECHNER, angemeldet=True) as s:
        await bereit(s, dienst[0])
        neuer_vorgang(speicher, n)
        await s.evaluate(SICHTBAR % "visible")
        await s.get_by_text(NEU).first.wait_for()
        await s.wait_for_timeout(1500)
        await vorspulen(s, 61000)
        liste = abrufe(s)
        await s.evaluate(SICHTBAR % "visible")
        await s.wait_for_timeout(1500)
        assert liste == ["api/stand"]
