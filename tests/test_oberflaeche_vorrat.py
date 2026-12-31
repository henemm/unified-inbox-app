"""Vorrat auf dem Gerät, Löschregeln und Lesen ohne Netz (Issue #57, Paket 4f-3; docs/specs/feature/web-app-vorrat.md,
AC-1 bis AC-10 und AC-12). Echter Dienst, echter Browser, alle Daten erfunden. Offline mit `context.set_offline`."""
import asyncio
import json
import socket
from datetime import date, datetime, timedelta, timezone

import pytest
from aiohttp import web

import beispiel
from inbox import texte
from inbox.dienst import ANMELDUNG, app_bauen
from inbox.einstellungen import Einstellungen
from test_dienst import SCHLUESSEL
from test_oberflaeche import BROWSER, HANDY, seite, sitzung_aus_kopf, t

UMLEITEN = "X-Test-Umleitung"

NEUE_SCHLUESSEL = ("zeile", "loeschen", "loeschen_frage", "loeschen_ja", "loeschen_nein", "abmelden_frage", "abmelden_ja",
                   "abmelden_nein", "leer", "startbildschirm", "dauerhaft_ja", "dauerhaft_nein")
SPEICHER = ("unterhaltungen", "nachrichten", "einordnungen", "personen", "termine", "heute", "meta")

DA = """async () => (await indexedDB.databases()).some((d) => d.name === 'vorrat')"""
LESEN = """async (name) => {
  if (!(await indexedDB.databases()).some((d) => d.name === 'vorrat')) return null;
  const db = await new Promise((ok, nein) => { const r = indexedDB.open('vorrat'); r.onsuccess = () => ok(r.result); r.onerror = () => nein(r.error); });
  try {
    if (!db.objectStoreNames.contains(name)) return null;
    return await new Promise((ok, nein) => { const r = db.transaction(name).objectStore(name).getAll(); r.onsuccess = () => ok(r.result); r.onerror = () => nein(r.error); });
  } finally { db.close(); }
}"""
NAMEN = """async () => {
  const db = await new Promise((ok, nein) => { const r = indexedDB.open('vorrat'); r.onsuccess = () => ok(r.result); r.onerror = () => nein(r.error); });
  const n = [...db.objectStoreNames]; db.close(); return n;
}"""


@web.middleware
async def umleiten(anfrage, handler):
    """Für AC-7 „Umleitung“: 302 auf eine Anmeldeseite des WLANs, wie ein Netz mit Vorschaltseite. Der eigene Dienst
    leitet um, weil WebKit in Playwright `fulfill` mit 302 nicht kann und eine fremde Adresse an der Richtlinie scheitert."""
    if anfrage.headers.get(UMLEITEN) and anfrage.path == "/api/vorrat":
        raise web.HTTPFound("/wlan-anmeldung")
    return await handler(anfrage)


@pytest.fixture
async def dienst(monat):
    """Wie `test_oberflaeche.dienst`, dazu die Umleitung auf Zuruf (Kopfzeile `X-Test-Umleitung`)."""
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        port = so.getsockname()[1]
    adresse = f"http://localhost:{port}"
    speicher, _ = monat
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=adresse), speicher)
    app.middlewares.insert(0, sitzung_aus_kopf)
    app.middlewares.insert(0, umleiten)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    yield adresse, app[ANMELDUNG]
    await runner.cleanup()


@pytest.fixture
def monat(speicher):
    # Der ganze Beispielmonat liegt in den letzten 30 Tagen: er beginnt am ersten Montag ab heute − 29 Tagen.
    ab = date.today() - timedelta(days=29)
    nummern = beispiel.anlegen(speicher, (ab + timedelta(days=(7 - ab.weekday()) % 7)).isoformat())
    return speicher, nummern


async def warten(s, ausdruck, sekunden=4.0):
    """Wartet, bis der (auch asynchrone) Ausdruck im Browser wahr ist. `wait_for_function` wartet ein Versprechen nicht
    ab, sondern wertet es sofort als wahr; deshalb hier eine Schleife mit `evaluate`."""
    for _ in range(int(sekunden / 0.05)):
        if await s.evaluate(ausdruck):
            return
        await asyncio.sleep(0.05)
    raise AssertionError("Zeit abgelaufen: " + ausdruck[:120])


async def huelle_bereit(s):
    """Vor dem Abschalten des Netzes: Der Worker ist aktiv, die Hülle liegt in seinem Cache."""
    await warten(s, """async () => { const r = await Promise.race([navigator.serviceWorker.ready, new Promise((ok) => setTimeout(ok, 300))]);
      return Boolean(r && r.active && r.active.state === 'activated'); }""")


async def vorrat(s, name):
    return await s.evaluate(LESEN, name)


async def vorrat_gefuellt(s):
    await warten(s, """async () => {
      if (!(await indexedDB.databases()).some((d) => d.name === 'vorrat')) return false;
      const db = await new Promise((ok) => { const r = indexedDB.open('vorrat'); r.onsuccess = () => ok(r.result); });
      try {
        if (!db.objectStoreNames.contains('meta')) return false;
        return await new Promise((ok) => { const r = db.transaction('meta').objectStore('meta').count(); r.onsuccess = () => ok(r.result > 0); });
      } finally { db.close(); }
    }""")


async def ueberschrift_da(s):
    await s.get_by_role("heading", level=1).wait_for()


async def anmeldung_da(s):
    # Zeigt die App „Anmelden“ erst, wenn das Löschen des Vorrats (IndexedDB) fertig ist; das dauert in Firefox auf einem
    # ausgelasteten CI-Läufer länger als die üblichen 4 s (gemessen unter Last: 0,03 bis 1,6 s auf einem schnellen Rechner; #545).
    await s.get_by_role("heading", level=1, name=t("web.anmelden.titel")).wait_for(timeout=20000)


# Die Zahl an der Navigation (#591) kommt vom Dienst und fehlt ohne Netz bewusst (keine Zahl statt einer veralteten); sie gehört nicht zum Vergleich.
ZAHLEN_AUS = "[...document.querySelectorAll('#app nav b.neu, #app nav span[data-zahl]')]"


async def text(s):
    return await s.evaluate("() => { const z = " + ZAHLEN_AUS + "; for (const e of z) e.style.display = 'none'; const t = document.querySelector('#app').innerText;"
                            " for (const e of z) e.style.display = ''; return t; }")


# Sichtbarer Text ohne die Zeilen „Nur mit Netz“ und das Schloss gesperrter Knöpfe (die prüft AC-5); jede herausgenommene
# Zeile muss genau dieser Text sein.
OHNE_SPERRTEXT = """() => {
  const zeilen = [...document.querySelectorAll('#app .gesperrt-text')];
  const knoepfe = [...document.querySelectorAll('#app .gesperrt')];
  const schloesser = knoepfe.flatMap((k) => [...k.querySelectorAll('.zeichen')]);
  const texte = zeilen.map((z) => z.textContent);
  const zahlen = [...document.querySelectorAll('#app nav b.neu, #app nav span[data-zahl]')];
  for (const z of [...zeilen, ...schloesser, ...zahlen]) z.style.display = 'none';
  for (const k of knoepfe) k.classList.remove('gesperrt');  // Gestaltung des gesperrten Knopfs ändert die Zeilen
  const sichtbar = document.querySelector('#app').innerText;
  for (const z of [...zeilen, ...schloesser, ...zahlen]) z.style.display = '';
  for (const k of knoepfe) k.classList.add('gesperrt');
  return [sichtbar, texte];
}"""


def test_texte_in_beiden_sprachen():  # AC-12
    for sprache in ("de", "en"):
        for k in NEUE_SCHLUESSEL:
            assert texte.KATALOGE[sprache]["web.vorrat." + k]
    assert t("web.vorrat.loeschen") == "Vorrat löschen"
    assert texte.text("de", "web.vorrat.zeile", n=12) == "Vorrat: letzte 30 Tage, 12 Nachrichten"
    assert t("web.vorrat.abmelden_ja") == "Abmelden und löschen"
    assert t("web.vorrat.abmelden_frage") == "Beim Abmelden wird auch der Vorrat auf diesem Gerät gelöscht. Mit Netz meldest du dich später wieder an."


@pytest.mark.parametrize("browser", BROWSER)
async def test_vorrat_wird_gefuellt_zweiter_start_aendert_nichts(dienst, monat, browser):  # AC-1
    speicher, _ = monat
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await vorrat_gefuellt(s)
        assert await s.evaluate(NAMEN) == sorted(SPEICHER)
        assert await vorrat(s, "unterhaltungen") and await vorrat(s, "nachrichten") and await vorrat(s, "personen")
        assert await vorrat(s, "termine") and await vorrat(s, "heute")
        meta = json.dumps(await vorrat(s, "meta"))
        assert str(speicher.stand()) in meta
        vorher = json.dumps(await vorrat(s, "nachrichten"))
        anfragen = []
        s.on("request", lambda r: anfragen.append(r.url) if "/api/vorrat" in r.url else None)
        await s.reload()
        await ueberschrift_da(s)
        await s.wait_for_timeout(800)
        assert any(f"stand={speicher.stand()}" in u for u in anfragen)
        assert json.dumps(await vorrat(s, "nachrichten")) == vorher


@pytest.mark.parametrize("browser", BROWSER)
async def test_abgebrochener_schnappschuss_laesst_vorrat_unveraendert(dienst, monat, browser):  # AC-2
    speicher, nummern = monat
    async with seite(dienst, browser, HANDY, angemeldet=True, worker=False) as s:
        await vorrat_gefuellt(s)
        vorher = json.dumps([await vorrat(s, n) for n in SPEICHER])
        speicher.person_vergessen(nummern["personen"]["Ida Sommer"])  # der Dienst hat jetzt einen neuen Stand
        await s.route("**/api/vorrat*", lambda r: r.fulfill(status=200, content_type="application/json", body='{"stand": 99, "unterhaltungen": [{"id"'))
        await s.reload()
        await ueberschrift_da(s)
        await s.wait_for_timeout(800)
        assert json.dumps([await vorrat(s, n) for n in SPEICHER]) == vorher  # zerschnittene Antwort: alles beim Alten
        await s.unroute("**/api/vorrat*")
        await s.reload()
        await warten(s, """async () => JSON.stringify(await new Promise((ok) => { const r = indexedDB.open('vorrat');
          r.onsuccess = () => { const q = r.result.transaction('personen').objectStore('personen').getAll(); q.onsuccess = () => { r.result.close(); ok(q.result); }; }; }))
          .includes('Ida Sommer') === false""")  # der vollständige Schnappschuss ersetzt den Vorrat: die vergessene Person ist weg
        assert await vorrat(s, "nachrichten")  # die Nachrichten bleiben


@pytest.mark.parametrize("browser", BROWSER)
async def test_zuschneiden_nach_30_tagen_auch_bei_unveraendertem_stand(dienst, monat, browser):  # AC-3
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await vorrat_gefuellt(s)
        await s.evaluate("""async () => {
          const db = await new Promise((ok) => { const r = indexedDB.open('vorrat'); r.onsuccess = () => ok(r.result); });
          const st = db.transaction('nachrichten', 'readwrite').objectStore('nachrichten');
          const alle = await new Promise((ok) => { const r = st.getAll(); r.onsuccess = () => ok(r.result); });
          const alt = { ...alle[0], zeit: new Date(Date.now() - 40 * 86400000).toISOString().replace(/\\.\\d+Z/, 'Z'), alt_markiert: true };
          await new Promise((ok) => { const r = st.put(alt); r.onsuccess = ok; });
          db.close();
        }""")
        assert any(n.get("alt_markiert") for n in await vorrat(s, "nachrichten"))
        await s.reload()
        await ueberschrift_da(s)
        await warten(s, """async () => !JSON.stringify(await new Promise((ok) => { const r = indexedDB.open('vorrat');
          r.onsuccess = () => { const q = r.result.transaction('nachrichten').objectStore('nachrichten').getAll(); q.onsuccess = () => { r.result.close(); ok(q.result); }; }; })).includes('alt_markiert')""")
        assert len(await vorrat(s, "nachrichten")) > 5  # die jungen Nachrichten bleiben


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_netz_gleicher_inhalt_wie_mit_netz(dienst, monat, browser):  # AC-4
    speicher, _ = monat
    # Bewertungen von Claude (#293): Eingang nach Dringlichkeit und Karte müssen ohne Netz gleich aussehen.
    sichtbar = [u["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]]
    for nummer, einschaetzung in zip(sichtbar, ("wartet_auf_dich", "zur_kenntnis", "rundschreiben", "meldung_braucht_dich", "antwort_auf_dich")):
        belege = [n["id"] for n in speicher.nachrichten(nummer, anzahl=200)["nachrichten"]]
        antwort = {"antwort": {"beantwortet": "nein", "reaktion": "info", "am_zug": "du", "naechster_schritt": "Nachfragen."}} \
            if einschaetzung == "antwort_auf_dich" and any(n["richtung"] == "ausgehend" for n in speicher.nachrichten(nummer, anzahl=200)["nachrichten"]) else {}
        speicher.bewertung_setzen(nummer, {"kurzfassung": f"Satz zu {einschaetzung}.", "einschaetzung": einschaetzung, "wichtig": False,
                                           "grund": "erfundener Grund", "kernpunkte": [{"art": "frist", "text": "x", "datum": "2027-01-13"}], **antwort}, belege)
    unterhaltung = sichtbar[0]
    seiten = ("#/eingang", "#/eingang/wartet", f"#/unterhaltung/{unterhaltung}")
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await vorrat_gefuellt(s)
        mit = {}
        for ziel in seiten:
            await s.evaluate("(z) => { location.hash = z; }", ziel)
            await s.wait_for_timeout(500)
            await ueberschrift_da(s)
            mit[ziel] = await text(s)
        await huelle_bereit(s)
        await s.context.set_offline(True)
        await s.reload()
        await ueberschrift_da(s)
        assert await s.get_by_role("navigation").count() == 1  # angemeldet, nicht die Anmeldeseite
        leiste = await s.locator("#leiste").inner_text()
        assert leiste.startswith("Ohne Netz · Stand von ")
        for ziel in seiten:
            await s.evaluate("(z) => { location.hash = z; }", ziel)
            await s.wait_for_timeout(500)
            sichtbar, gesperrt = await s.evaluate(OHNE_SPERRTEXT)
            assert sichtbar == mit[ziel], ziel
            assert all(g == t("web.hinweis.nur_mit_netz") for g in gesperrt), ziel
        assert t("web.hinweis.nur_mit_netz")  # Text vorhanden; Sperren prüft AC-5


@pytest.mark.parametrize("browser", BROWSER)
async def test_knoepfe_ohne_netz_gesperrt_mit_netz_wieder_frei(dienst, monat, browser):  # AC-5
    speicher, _ = monat
    direkt = next(u for u in speicher.unterhaltungen()["unterhaltungen"] if u["art"] == "direkt")["id"]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/unterhaltung/{direkt}") as s:
        await vorrat_gefuellt(s)
        await ueberschrift_da(s)
        anfragen = []
        s.on("request", lambda r: anfragen.append(r.method + " " + r.url) if r.method == "POST" else None)
        await huelle_bereit(s)
        await s.context.set_offline(True)
        await s.reload()
        await ueberschrift_da(s)
        knoepfe = s.locator("#app button.knapp, #app button.knopf")
        assert await knoepfe.count() > 0
        for i in range(await knoepfe.count()):
            k = knoepfe.nth(i)
            if await k.is_visible() and await k.get_attribute("data-art") == "erledigt":
                continue  # Erledigt geht ohne Netz (#503: vorgemerkt), alles andere bleibt gesperrt
            if await k.is_visible():
                assert await k.is_disabled() or await k.get_attribute("aria-disabled") == "true"
                assert t("web.hinweis.nur_mit_netz") in ((await k.get_attribute("title")) or "") + (await k.get_attribute("aria-label") or "") + await k.inner_text() \
                    + (await k.get_attribute("aria-describedby") and await s.locator("#" + await k.get_attribute("aria-describedby")).inner_text() or "")
        await s.context.set_offline(False)
        await s.evaluate("() => window.dispatchEvent(new Event('online'))")
        await s.wait_for_function("() => document.querySelector('#leiste')?.hidden !== false || !document.querySelector('#leiste').innerText.includes('Ohne Netz')")
        assert not any("/api/unterhaltungen" in a or "/api/zusagen" in a for a in anfragen)  # gesperrte Knöpfe lösten nichts aus
        assert await s.locator("#app button.knapp:disabled").count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_netz_und_ohne_vorrat_zeigt_anmeldung(dienst, monat, browser):  # AC-6
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await vorrat_gefuellt(s)
        await s.evaluate("() => new Promise((ok) => { const r = indexedDB.deleteDatabase('vorrat'); r.onsuccess = ok; r.onblocked = ok; })")
        await huelle_bereit(s)
        await s.context.set_offline(True)
        await s.reload()
        await s.get_by_role("heading", level=1, name=t("web.anmelden.titel")).wait_for()
        assert await s.get_by_role("navigation").count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_vorrat_loeschen_mit_rueckfrage(dienst, monat, browser):  # AC-6 (zweiter Teil), AC-8
    speicher, _ = monat
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/einstellungen/geraete") as s:
        await vorrat_gefuellt(s)
        n = len(await vorrat(s, "nachrichten"))
        zeile = texte.text("de", "web.vorrat.zeile", n=n)
        await s.get_by_text(zeile).wait_for()
        await s.get_by_role("button", name=t("web.vorrat.loeschen")).click()
        frage = s.get_by_role("alertdialog")
        assert texte.text("de", "web.vorrat.loeschen_frage", n=n) in await frage.inner_text()  # Browser-Dialog gäbe es hier nicht
        await frage.get_by_role("button", name=t("web.vorrat.loeschen_nein")).click()
        assert len(await vorrat(s, "nachrichten")) == n
        await s.get_by_role("button", name=t("web.vorrat.loeschen")).click()
        await s.get_by_role("alertdialog").get_by_role("button", name=t("web.vorrat.loeschen_ja")).click()
        await warten(s, """async () => !(await indexedDB.databases()).some((d) => d.name === 'vorrat')""")
        assert await s.get_by_role("heading", level=1).count() == 1  # die Seite bleibt
        assert await s.evaluate("async () => (await caches.keys()).length") > 0  # der Hüllen-Cache bleibt
        await huelle_bereit(s)
        await s.context.set_offline(True)
        await s.reload()
        await s.get_by_role("heading", level=1).wait_for()
        await s.evaluate("() => { location.hash = '#/einstellungen/geraete'; }")
        assert t("web.vorrat.leer") in await text(s) or await s.get_by_role("heading", level=1, name=t("web.anmelden.titel")).count() == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_abmelden_loescht_vorrat_vor_dem_abmelden(dienst, monat, browser):  # AC-9
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/einstellungen/geraete", worker=False) as s:
        await vorrat_gefuellt(s)
        stand = []

        async def abfangen(route):
            stand.append(await s.evaluate(DA))  # beim Abschicken muss der Vorrat schon weg sein
            await route.continue_()
        await s.route("**/api/anmeldung/abmelden", abfangen)
        await s.evaluate("() => { location.hash = '#/einstellungen'; }")  # „Abmelden“ steht auf der Übersicht (#521)
        await s.get_by_role("button", name=t("web.einstellungen.abmelden"), exact=True).click()
        frage = s.get_by_role("alertdialog")
        assert t("web.vorrat.abmelden_frage") in await frage.inner_text()
        await frage.get_by_role("button", name=t("web.vorrat.abmelden_nein")).click()
        assert await s.evaluate(DA) and stand == []
        await s.evaluate("() => { location.hash = '#/einstellungen'; }")  # „Abmelden“ steht auf der Übersicht (#521)
        await s.get_by_role("button", name=t("web.einstellungen.abmelden"), exact=True).click()
        await s.get_by_role("alertdialog").get_by_role("button", name=t("web.vorrat.abmelden_ja")).click()
        await anmeldung_da(s)
        assert stand == [False] and not await s.evaluate(DA)


@pytest.mark.parametrize("browser", BROWSER)
async def test_person_vergessen_stoesst_abgleich_an(dienst, monat, browser):  # AC-10
    speicher, nummern = monat
    ida = nummern["personen"]["Ida Sommer"]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{ida}", worker=False) as s:
        await vorrat_gefuellt(s)
        assert "Ida Sommer" in json.dumps(await vorrat(s, "personen"))
        nachrichten = len(await vorrat(s, "nachrichten"))
        await s.get_by_role("button", name=t("web.person.vergessen")).click()
        await s.get_by_role("alertdialog").get_by_role("button", name=t("web.person.vergessen_ja")).click()
        await warten(s, """async () => !JSON.stringify(await new Promise((ok) => { const r = indexedDB.open('vorrat');
          r.onsuccess = () => { const q = r.result.transaction('personen').objectStore('personen').getAll(); q.onsuccess = () => { r.result.close(); ok(q.result); }; }; })).includes('Ida Sommer')""")
        assert len(await vorrat(s, "nachrichten")) == nachrichten  # die Nachrichten bleiben


# ---- AC-7: Löschen nur bei der erwarteten 401, nie bei Netzfehler und anderem --------------------------------------

def antwort_aus(art):
    zusagen = {
        "netz": lambda r: r.abort(),
        "500": lambda r: r.fulfill(status=500, content_type="application/json", body="{}"),
        "umleitung": lambda r: r.continue_(headers={**r.request.headers, UMLEITEN: "1"}),
        "fremd": lambda r: r.fulfill(status=200, content_type="text/html", body="<html><body>Willkommen im WLAN</body></html>"),
        "401_ohne_json": lambda r: r.fulfill(status=401, content_type="text/html", body="<html>Nein</html>"),
        "401_anderes_json": lambda r: r.fulfill(status=401, content_type="application/json", body='{"fehler": "etwas"}'),
    }
    return zusagen[art]


@pytest.mark.parametrize("browser", BROWSER)
async def test_erwartete_401_loescht_und_zeigt_anmeldung(dienst, monat, browser):  # AC-7
    async with seite(dienst, browser, HANDY, angemeldet=True, worker=False) as s:
        await vorrat_gefuellt(s)
        await s.route("**/api/vorrat*", lambda r: r.fulfill(status=401, content_type="application/json", body='{"fehler": "anmeldung"}'))
        await s.reload()
        await anmeldung_da(s)
        assert not await s.evaluate(DA)


@pytest.mark.parametrize("art", ("netz", "500", "umleitung", "fremd", "401_ohne_json", "401_anderes_json"))
@pytest.mark.parametrize("browser", BROWSER)
async def test_andere_antworten_loeschen_nie(dienst, monat, browser, art):  # AC-7
    async with seite(dienst, browser, HANDY, angemeldet=True, worker=False) as s:
        await vorrat_gefuellt(s)
        vorher = json.dumps([await vorrat(s, n) for n in SPEICHER if n != "meta"])
        umgeleitet = []
        s.on("response", lambda a: umgeleitet.append(a.status) if "/api/vorrat" in a.url and a.status == 302 else None)
        await s.route("**/api/vorrat*", antwort_aus(art))
        await s.reload()
        await ueberschrift_da(s)
        await s.wait_for_timeout(800)
        assert await s.evaluate(DA)
        assert json.dumps([await vorrat(s, n) for n in SPEICHER if n != "meta"]) == vorher
        assert await s.get_by_role("navigation").count() == 1  # die App zeigt weiter aus dem Vorrat
        assert art != "umleitung" or umgeleitet  # die Umleitung kam wirklich an


# ---- Nachträge aus der Prüfung (Adversary F001 bis F003) ------------------------------------------------------------

# „weg“: keine Datenbank `vorrat` (das Öffnen bräuchte ein Anlegen); unabhängig von `indexedDB.databases()`.
WEG = """() => new Promise((ok) => { const r = indexedDB.open('vorrat');
  r.onupgradeneeded = () => r.transaction.abort();
  r.onsuccess = () => { r.result.close(); ok('da'); }; r.onerror = () => ok('weg'); })"""


async def abmelden_bestaetigen(s):
    await s.evaluate("() => { location.hash = '#/einstellungen'; }")  # „Abmelden“ steht auf der Übersicht (#521)
    await s.get_by_role("button", name=t("web.einstellungen.abmelden"), exact=True).click()
    await s.get_by_role("alertdialog").get_by_role("button", name=t("web.vorrat.abmelden_ja")).click()
    await anmeldung_da(s)


async def vorrat_loeschen_bestaetigen(s):
    await s.get_by_role("button", name=t("web.vorrat.loeschen")).click()
    await s.get_by_role("alertdialog").get_by_role("button", name=t("web.vorrat.loeschen_ja")).click()
    await s.get_by_text(t("web.vorrat.leer")).wait_for()


async def abgemeldet_beim_lesen(s):
    await s.route("**/api/eingang/bereiche*", lambda r: r.fulfill(status=401, content_type="application/json", body='{"fehler": "anmeldung"}'))
    await s.evaluate("() => { location.hash = '#/eingang'; }")
    await anmeldung_da(s)


@pytest.mark.parametrize("ausloeser", ("abmelden", "loeschen", "401"))
@pytest.mark.parametrize("browser", BROWSER)
async def test_laufender_abgleich_legt_geloeschten_vorrat_nicht_neu_an(dienst, monat, browser, ausloeser):  # F001, Löschregeln
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/einstellungen/geraete", worker=False) as s:
        await vorrat_gefuellt(s)
        freigabe = asyncio.Event()

        async def bremsen(route):
            # Der ganze Schnappschuss, geholt solange die Sitzung gilt, kommt erst nach dem Löschen an.
            antwort = await route.fetch(url=route.request.url.split("?")[0])
            await freigabe.wait()
            await route.fulfill(response=antwort)
        await s.route("**/api/vorrat*", bremsen)
        await s.reload()
        await ueberschrift_da(s)
        await s.wait_for_timeout(300)  # der Abgleich ist unterwegs
        await {"abmelden": abmelden_bestaetigen, "loeschen": vorrat_loeschen_bestaetigen, "401": abgemeldet_beim_lesen}[ausloeser](s)
        assert await s.evaluate(WEG) == "weg"
        freigabe.set()
        await s.wait_for_timeout(1000)
        assert await s.evaluate(WEG) == "weg"  # die späte Antwort legt den Vorrat nicht wieder an


@pytest.mark.parametrize("browser", BROWSER)
async def test_ein_netzfehler_haelt_ohne_netz_nicht_fest(dienst, monat, browser):  # F002
    async with seite(dienst, browser, HANDY, angemeldet=True, worker=False) as s:
        await vorrat_gefuellt(s)
        abgebrochen = []

        async def einmal(route):
            if abgebrochen:
                await route.continue_()
            else:
                abgebrochen.append(route.request.url)
                await route.abort()
        await s.route("**/api/eingang/bereiche?*", einmal)
        await s.evaluate("() => { location.hash = '#/ueberblick'; }")  # die Inbox ist die Startseite: erst weg, dann zurück
        await ueberschrift_da(s)
        await s.evaluate("() => { location.hash = '#/eingang'; }")
        # Die Anfrage der Liste brach ab; ihre Zeilen kommen also aus dem Vorrat (der Netzfehler wurde erkannt).
        await warten(s, "() => document.querySelectorAll('ul.eingang li').length > 0")
        assert abgebrochen
        await s.evaluate("() => { location.hash = '#/ueberblick'; }")
        await ueberschrift_da(s)
        await warten(s, "() => document.querySelector('#leiste').hidden")
        await s.wait_for_timeout(300)
        assert await s.locator("#app [data-gesperrt]").count() == 0
        assert await s.locator("#app button.gesperrt").count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_5xx_beim_start_wie_netzfehler(dienst, monat, browser):  # F003
    async with seite(dienst, browser, HANDY, angemeldet=True, worker=False) as s:
        await vorrat_gefuellt(s)
        vorher = json.dumps([await vorrat(s, n) for n in SPEICHER if n != "meta"])
        await s.route("**/api/anmeldung/geraete", lambda r: r.fulfill(status=503, content_type="application/json", body="{}"))
        await s.reload()
        await ueberschrift_da(s)
        assert await s.get_by_role("navigation").count() == 1  # angemeldet aus dem Vorrat, nicht die Anmeldung
        await s.wait_for_timeout(500)
        assert json.dumps([await vorrat(s, n) for n in SPEICHER if n != "meta"]) == vorher


async def abmelden_antippen(s):
    await s.evaluate("() => { location.hash = '#/einstellungen'; }")  # „Abmelden“ steht auf der Übersicht (#521)
    await s.get_by_role("button", name=t("web.einstellungen.abmelden"), exact=True).click()
    await s.get_by_role("alertdialog").get_by_role("button", name=t("web.vorrat.abmelden_ja")).click()


@pytest.mark.parametrize("browser", BROWSER)
async def test_abgleich_waehrend_des_abmeldens_legt_nichts_an(dienst, monat, browser):  # F006
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/einstellungen/geraete", worker=False) as s:
        await vorrat_gefuellt(s)
        freigabe = asyncio.Event()

        async def anhalten(route):
            await freigabe.wait()
            await route.continue_()
        await s.route("**/api/anmeldung/abmelden", anhalten)
        await abmelden_antippen(s)
        await warten(s, f"async () => (await ({WEG})()) === 'weg'")  # gelöscht, die Abmeldung ist noch unterwegs
        await s.evaluate("() => window.dispatchEvent(new Event('online'))")  # stößt einen Abgleich an
        await s.wait_for_timeout(1000)
        assert await s.evaluate(WEG) == "weg"  # der Abgleich im Fenster vor dem Abmelden legt nichts an
        freigabe.set()
        await s.get_by_role("heading", level=1, name=t("web.anmelden.titel")).wait_for()
        assert await s.evaluate(WEG) == "weg"


@pytest.mark.parametrize("browser", BROWSER)
async def test_fehlgeschlagenes_abmelden_gibt_den_abgleich_wieder_frei(dienst, monat, browser):  # F006
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/einstellungen/geraete", worker=False) as s:
        await vorrat_gefuellt(s)
        await s.route("**/api/anmeldung/abmelden", lambda r: r.fulfill(status=500, content_type="application/json", body="{}"))
        await abmelden_antippen(s)
        await s.get_by_text(t("web.fehler")).wait_for()
        assert await s.get_by_role("navigation").count() == 1  # weiter angemeldet
        await s.reload()  # der nächste Abgleich (beim Start; `online` allein gleicht seit #435 nicht mehr ab) füllt den Vorrat wieder
        await vorrat_gefuellt(s)


STUB_SPEICHER = """(gewaehrt) => {
  window.__persist = 0;
  const setzen = (name, wert) => Object.defineProperty(StorageManager.prototype, name, { value: wert, configurable: true });
  setzen('persist', async () => { window.__persist += 1; return gewaehrt; });
  setzen('persisted', async () => gewaehrt);
}"""


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("gewaehrt", [True, False])
async def test_bitte_um_dauerhaften_speicher(dienst, monat, browser, gewaehrt):  # Beschreibung #16: Bitte um dauerhaften Speicher
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/einstellungen/geraete") as s:
        await vorrat_gefuellt(s)
        await s.add_init_script(f"({STUB_SPEICHER})({'true' if gewaehrt else 'false'})")
        await s.get_by_role("button", name=t("web.vorrat.loeschen")).click()
        await s.get_by_role("alertdialog").get_by_role("button", name=t("web.vorrat.loeschen_ja")).click()
        await warten(s, """async () => !(await indexedDB.databases()).some((d) => d.name === 'vorrat')""")
        await s.reload()  # leerer Vorrat: der erste gelungene Abgleich bittet genau einmal um dauerhaften Speicher
        await vorrat_gefuellt(s)
        await warten(s, "() => window.__persist === 1")
        schluessel = "web.vorrat.dauerhaft_ja" if gewaehrt else "web.vorrat.dauerhaft_nein"
        await s.get_by_text(t(schluessel)).wait_for()


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_netz_dieselbe_inbox_ohne_automatisches(dienst, monat, browser):  # #716: vorrat.js rechnet wie der Dienst
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        zeilen = s.locator(".bereiche > ul.eingang a.zeile")
        await zeilen.first.wait_for()
        mit_netz = [await z.get_attribute("href") for z in await zeilen.all()]
        await vorrat_gefuellt(s)
        await s.context.set_offline(True)
        await s.reload()
        await zeilen.first.wait_for()
        assert [await z.get_attribute("href") for z in await zeilen.all()] == mit_netz
        assert await s.locator(".bereiche a.alarm").count() == 0
        assert await s.locator('.bereiche button.sammel[data-bereich="sammel"]').count() == 0


@pytest.mark.parametrize("einschaetzung", ["rundschreiben", "meldung_braucht_dich"])
@pytest.mark.parametrize("browser", BROWSER)
async def test_linkedin_direktnachricht_steht_mit_und_ohne_netz_ruhig_in_der_inbox(dienst, monat, browser, einschaetzung):  # #749
    speicher, _ = monat
    zeit = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def neu(kanal: str, wert: str, name: str) -> int:
        konto = speicher.db.execute("SELECT id FROM konten WHERE kanal = ? LIMIT 1", (kanal,)).fetchone()[0]
        person = {"art": kanal, "wert": wert, "name": name}
        roh = {"kennung": f"<{kanal}-749@erfunden.example>", "unterhaltung": {"kennung": f"749-{kanal}", "titel": name, "art": "direkt"},
               "zeit": zeit, "von": person, "text": "Darf ich dir unser Programm vorstellen?"}
        roh |= {"an": [{"art": "mail", "wert": "robin@keller.example"}], "betreff": name} if kanal == "mail" else {"richtung": "eingehend"}
        u = speicher.rohnachricht_aufnehmen(konto, roh)["unterhaltung"]
        beleg = speicher.db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id = ?", (u,)).fetchone()[0]
        speicher.bewertung_setzen(u, {"kurzfassung": "Stellt ein Programm vor.", "einschaetzung": einschaetzung, "wichtig": False,
                                      "grund": "erfunden"}, [beleg])
        return u

    linkedin, mail = neu("linkedin", "mira-tannhof-erfunden", "Mira Tannhof"), neu("mail", "info@hoerbuch-lindenau.example", "Hörbuch Lindenau")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang", ansicht="neueste") as s:
        async def pruefen():
            zeile = s.locator(".bereiche li").filter(has=s.locator(f'a[href="#/unterhaltung/{linkedin}"]'))
            await zeile.first.wait_for()
            assert await zeile.locator(".hinweis").count() == 0  # kein „Braucht dich“
            assert await s.locator(f'.bereiche a[href="#/unterhaltung/{mail}"]').count() == 0

        await pruefen()
        await vorrat_gefuellt(s)
        await huelle_bereit(s)
        await s.context.set_offline(True)
        await s.reload()
        await pruefen()
        await s.goto(s.url.split("#")[0] + f"#/unterhaltung/{linkedin}")
        await s.locator(".kopf-zeile").first.wait_for()
        assert await s.locator(".marke-braucht").count() == 0
