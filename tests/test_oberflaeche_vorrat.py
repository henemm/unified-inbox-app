"""Vorrat auf dem Gerät, Löschregeln und Lesen ohne Netz (Issue #57, Paket 4f-3; docs/specs/feature/web-app-vorrat.md,
AC-1 bis AC-10 und AC-12). Echter Dienst, echter Browser, alle Daten erfunden. Offline mit `context.set_offline`."""
import json
from datetime import date, timedelta

import pytest

import beispiel
from inbox import texte
from test_oberflaeche import BROWSER, HANDY, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture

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


@pytest.fixture
def monat(speicher):
    tag = date.today() - timedelta(days=27)  # der ganze Beispielmonat liegt in den letzten 30 Tagen
    nummern = beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())
    return speicher, nummern


async def vorrat(s, name):
    return await s.evaluate(LESEN, name)


async def vorrat_gefuellt(s):
    await s.wait_for_function("""async () => {
      if (!(await indexedDB.databases()).some((d) => d.name === 'vorrat')) return false;
      const db = await new Promise((ok) => { const r = indexedDB.open('vorrat'); r.onsuccess = () => ok(r.result); });
      try {
        if (!db.objectStoreNames.contains('meta')) return false;
        return await new Promise((ok) => { const r = db.transaction('meta').objectStore('meta').count(); r.onsuccess = () => ok(r.result > 0); });
      } finally { db.close(); }
    }""")


async def ueberschrift_da(s):
    await s.get_by_role("heading", level=1).wait_for()


async def text(s):
    return await s.locator("#app").inner_text()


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
        await s.wait_for_function("""async () => JSON.stringify(await new Promise((ok) => { const r = indexedDB.open('vorrat');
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
        await s.wait_for_function("""async () => !JSON.stringify(await new Promise((ok) => { const r = indexedDB.open('vorrat');
          r.onsuccess = () => { const q = r.result.transaction('nachrichten').objectStore('nachrichten').getAll(); q.onsuccess = () => { r.result.close(); ok(q.result); }; }; })).includes('alt_markiert')""")
        assert len(await vorrat(s, "nachrichten")) > 5  # die jungen Nachrichten bleiben


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_netz_gleicher_inhalt_wie_mit_netz(dienst, monat, browser):  # AC-4
    speicher, _ = monat
    unterhaltung = speicher.unterhaltungen()["unterhaltungen"][0]["id"]
    seiten = ("#/heute", "#/eingang", "#/eingang/wartet", f"#/unterhaltung/{unterhaltung}")
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await vorrat_gefuellt(s)
        mit = {}
        for ziel in seiten:
            await s.evaluate("(z) => { location.hash = z; }", ziel)
            await s.wait_for_timeout(500)
            await ueberschrift_da(s)
            mit[ziel] = await text(s)
        await s.context.set_offline(True)
        await s.reload()
        await ueberschrift_da(s)
        assert await s.get_by_role("navigation").count() == 1  # angemeldet, nicht die Anmeldeseite
        leiste = await s.locator("#leiste").inner_text()
        assert leiste.startswith("Ohne Netz · Stand von ")
        for ziel in seiten:
            await s.evaluate("(z) => { location.hash = z; }", ziel)
            await s.wait_for_timeout(500)
            assert await text(s) == mit[ziel], ziel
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
        await s.context.set_offline(True)
        await s.reload()
        await ueberschrift_da(s)
        knoepfe = s.locator("#app button.knapp, #app button.knopf")
        assert await knoepfe.count() > 0
        for i in range(await knoepfe.count()):
            k = knoepfe.nth(i)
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
        await s.context.set_offline(True)
        await s.reload()
        await s.get_by_role("heading", level=1, name=t("web.anmelden.titel")).wait_for()
        assert await s.get_by_role("navigation").count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_vorrat_loeschen_mit_rueckfrage(dienst, monat, browser):  # AC-6 (zweiter Teil), AC-8
    speicher, _ = monat
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/einstellungen") as s:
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
        await s.wait_for_function("""async () => !(await indexedDB.databases()).some((d) => d.name === 'vorrat')""")
        assert await s.get_by_role("heading", level=1).count() == 1  # die Seite bleibt
        assert await s.evaluate("async () => (await caches.keys()).length") > 0  # der Hüllen-Cache bleibt
        await s.context.set_offline(True)
        await s.reload()
        await s.get_by_role("heading", level=1).wait_for()
        await s.evaluate("() => { location.hash = '#/einstellungen'; }")
        assert t("web.vorrat.leer") in await text(s) or await s.get_by_role("heading", level=1, name=t("web.anmelden.titel")).count() == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_abmelden_loescht_vorrat_vor_dem_abmelden(dienst, monat, browser):  # AC-9
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/einstellungen", worker=False) as s:
        await vorrat_gefuellt(s)
        stand = []

        async def abfangen(route):
            stand.append(await s.evaluate(DA))  # beim Abschicken muss der Vorrat schon weg sein
            await route.continue_()
        await s.route("**/api/anmeldung/abmelden", abfangen)
        await s.get_by_role("button", name=t("web.einstellungen.abmelden"), exact=True).click()
        frage = s.get_by_role("alertdialog")
        assert t("web.vorrat.abmelden_frage") in await frage.inner_text()
        await frage.get_by_role("button", name=t("web.vorrat.abmelden_nein")).click()
        assert await s.evaluate(DA) and stand == []
        await s.get_by_role("button", name=t("web.einstellungen.abmelden"), exact=True).click()
        await s.get_by_role("alertdialog").get_by_role("button", name=t("web.vorrat.abmelden_ja")).click()
        await s.get_by_role("heading", level=1, name=t("web.anmelden.titel")).wait_for()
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
        await s.wait_for_function("""async () => !JSON.stringify(await new Promise((ok) => { const r = indexedDB.open('vorrat');
          r.onsuccess = () => { const q = r.result.transaction('personen').objectStore('personen').getAll(); q.onsuccess = () => { r.result.close(); ok(q.result); }; }; })).includes('Ida Sommer')""")
        assert len(await vorrat(s, "nachrichten")) == nachrichten  # die Nachrichten bleiben


# ---- AC-7: Löschen nur bei der erwarteten 401, nie bei Netzfehler und anderem --------------------------------------

def antwort_aus(art):
    zusagen = {
        "netz": lambda r: r.abort(),
        "500": lambda r: r.fulfill(status=500, content_type="application/json", body="{}"),
        "umleitung": lambda r: r.fulfill(status=302, headers={"Location": "/wlan-anmeldung"}),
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
        await s.get_by_role("heading", level=1, name=t("web.anmelden.titel")).wait_for()
        assert not await s.evaluate(DA)


@pytest.mark.parametrize("art", ("netz", "500", "umleitung", "fremd", "401_ohne_json", "401_anderes_json"))
@pytest.mark.parametrize("browser", BROWSER)
async def test_andere_antworten_loeschen_nie(dienst, monat, browser, art):  # AC-7
    async with seite(dienst, browser, HANDY, angemeldet=True, worker=False) as s:
        await vorrat_gefuellt(s)
        vorher = json.dumps([await vorrat(s, n) for n in SPEICHER if n != "meta"])
        await s.route("**/api/vorrat*", antwort_aus(art))
        await s.reload()
        await ueberschrift_da(s)
        await s.wait_for_timeout(800)
        assert await s.evaluate(DA)
        assert json.dumps([await vorrat(s, n) for n in SPEICHER if n != "meta"]) == vorher
        assert await s.get_by_role("navigation").count() == 1  # die App zeigt weiter aus dem Vorrat
