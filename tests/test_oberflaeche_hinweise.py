"""Bausteine für Hinweise der Web-App (docs/specs/fast/web-app-hinweise.md, #86). Alle Daten sind erfunden."""
import pytest

import beispiel
from inbox import texte
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture

SCHLUESSEL = ("achtung", "hinweis", "erledigt", "noch_einmal", "seite_laedt_nicht", "nur_mit_netz", "ohne_netz", "neue_version",
              "aktualisieren", "alle_anzeigen", "suche.keine", "suche.keine_tipp",
              "mitteilung.ueberblick", "mitteilung.person", "mitteilung.quelle")

LADEN = """async () => {
  const h = await import('/hinweise.js');
  const T = await (await fetch('/api/texte')).json();
  h.setzeTexte((k) => T[k] ?? '');
  window.h = h;
  window.klicks = [];
  const wurzel = document.createElement('main');
  wurzel.id = 'probe';
  document.getElementById('app').replaceChildren(wurzel);
}"""


@pytest.fixture
def monat(speicher):
    return speicher, beispiel.anlegen(speicher)


def test_texte_in_beiden_sprachen():
    for sprache in ("de", "en"):
        for k in SCHLUESSEL:
            assert texte.KATALOGE[sprache]["web.hinweis." + k]
    assert t("web.hinweis.mitteilung.ueberblick") == "Der Überblick des Tages ist fertig."
    assert t("web.hinweis.mitteilung.person") == "Eine ausgewählte Person hat geschrieben."
    assert t("web.hinweis.mitteilung.quelle") == "Eine Quelle fällt länger aus."
    assert t("web.hinweis.nur_mit_netz") == "Nur mit Netz"


async def bereit(s):
    await s.get_by_role("heading", level=1).wait_for()  # die App hat ihre Seite fertig gezeichnet
    await s.evaluate(LADEN)


@pytest.mark.parametrize("browser", BROWSER)
async def test_leiste(dienst, browser):  # AC-1
    async with seite(dienst, browser, HANDY) as s:
        await bereit(s)
        leiste = s.locator("#leiste")
        assert await leiste.is_hidden()
        assert await s.get_by_role("status").count() == 0
        oben = (await s.locator("#app").bounding_box())["y"]
        await s.evaluate("() => h.leisteSetzen('version', {text: 'Neue Version bereit', aktion: {text: 'Aktualisieren', tun: () => klicks.push('neu')}})")
        assert await s.get_by_role("status").inner_text() == "Neue Version bereit\nAktualisieren"
        assert (await s.locator("#app").bounding_box())["y"] > oben  # schiebt den Inhalt nach unten
        await s.evaluate("() => h.leisteSetzen('netz', {text: 'Ohne Netz · Stand von 07:58'})")
        assert await s.get_by_role("status").count() == 1  # höchstens eine, Netz vor Version
        assert "Ohne Netz" in await leiste.inner_text() and "Neue Version" not in await leiste.inner_text()
        assert await leiste.get_by_role("button").count() == 0  # nicht schließbar, hier auch kein Knopf
        await s.evaluate("() => h.leisteLeeren('netz')")
        assert "Neue Version" in await leiste.inner_text()
        await s.get_by_role("button", name="Aktualisieren").click()
        assert await s.evaluate("() => klicks") == ["neu"]
        await s.evaluate("() => h.leisteLeeren('version')")
        assert await leiste.is_hidden() and await s.get_by_role("status").count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_karten(dienst, browser):  # AC-2
    async with seite(dienst, browser, HANDY) as s:
        await bereit(s)
        await s.evaluate("""() => {
          const k = h.karten(); window.k = k; document.getElementById('probe').append(k.wurzel);
          k.setzen('a', {art: 'hinweis', titel: 'Kein Überblick', text: 'Noch keiner da.'});
          k.setzen('b', {art: 'achtung', titel: 'Quelle gestört', zeilen: ['Geschäftliche E-Mail 1: seit 08:00 kein Abruf.', 'Privat: seit 09:00 kein Abruf.'],
                         aktion: {text: 'Noch einmal', tun: () => klicks.push('nochmal')}});
          k.setzen('c', {art: 'hinweis', titel: 'Dritte'});
        }""")
        karten = s.locator(".hinweiskarte")
        assert await karten.count() == 2  # höchstens zwei
        assert "Quelle gestört" in await karten.nth(0).inner_text()  # Achtung zuerst
        assert await karten.nth(0).get_attribute("role") == "alert"
        assert await karten.nth(1).get_attribute("role") == "status"
        assert await karten.nth(0).locator(".hinweiskarte-zeile").count() == 2  # gebündelt: eine Zeile je Quelle
        assert await karten.nth(0).locator(".nur-sr").inner_text() == "Achtung:"
        await s.get_by_role("button", name="Noch einmal").click()
        assert await s.evaluate("() => klicks") == ["nochmal"]
        await s.evaluate("() => k.entfernen('b')")
        assert await s.locator(".hinweiskarte.achtung").count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_zeile_am_ort(dienst, browser):  # AC-3
    async with seite(dienst, browser, HANDY) as s:
        await bereit(s)
        await s.evaluate("() => { window.z = h.ort(); document.getElementById('probe').append(z); }")
        z = s.locator(".ortzeile")
        await s.evaluate("() => z.fehler('Das hat nicht geklappt.')")
        assert await z.get_attribute("role") == "alert" and await z.evaluate("e => e.classList.contains('fehler')")
        await s.evaluate("() => z.erledigt('Gemeldet.', {text: 'Zurücknehmen', tun: () => klicks.push('zurueck')})")
        assert await z.get_attribute("role") == "status"
        assert "Das hat nicht" not in await z.inner_text()  # die neue ersetzt die alte
        await s.get_by_role("button", name="Zurücknehmen").click()
        assert await s.evaluate("() => klicks") == ["zurueck"]
        await s.evaluate("() => z.hinweis('WhatsApp liefert keinen Weg.')")
        assert "WhatsApp" in await z.inner_text()
        await s.evaluate("() => z.leeren()")
        assert await z.inner_text() == "" and await z.get_attribute("role") == "status"  # die Live-Region bleibt am Element (#130)


@pytest.mark.parametrize("browser", BROWSER)
async def test_rueckfrage(dienst, browser):  # AC-4
    async with seite(dienst, browser, HANDY) as s:
        await bereit(s)
        await s.evaluate("""() => {
          const mk = (id, endgueltig) => h.rueckfrage({id, knopf: 'Löschen ' + id, frage: 'Wirklich ' + id + '?', ja: 'Ja ' + id, nein: 'Abbrechen',
                                                      endgueltig, tun: () => klicks.push(id)});
          document.getElementById('probe').append(mk('x', false), mk('y', true));
        }""")
        dialog = s.get_by_role("alertdialog")
        assert await dialog.count() == 0  # nur sichtbar, wenn offen
        await s.get_by_role("button", name="Löschen x").click()
        assert await s.evaluate("() => document.activeElement.textContent") == "Abbrechen"
        await s.keyboard.press("Escape")
        assert await dialog.count() == 0
        assert await s.evaluate("() => document.activeElement.textContent") == "Löschen x"
        await s.get_by_role("button", name="Löschen x").click()
        assert not await s.get_by_role("button", name="Ja x").evaluate("e => e.classList.contains('rot')")
        await s.keyboard.press("Escape")
        await s.get_by_role("button", name="Löschen y").click()
        assert await s.get_by_role("button", name="Ja y").evaluate("e => e.classList.contains('rot')")
        await s.get_by_role("button", name="Ja y").click()
        assert await s.evaluate("() => klicks") == ["y"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_leerstelle(dienst, browser):  # AC-5
    async with seite(dienst, browser, HANDY) as s:
        await bereit(s)
        await s.evaluate("""() => document.getElementById('probe').append(h.leerstelle('Nichts gefunden.',
            {tipp: 'Prüfe die Schreibweise.', weg: {text: 'Alle anzeigen', tun: () => klicks.push('alle')}}))""")
        assert "Nichts gefunden." in await s.locator(".leer").inner_text()
        assert await s.get_by_text("Prüfe die Schreibweise.").is_visible()
        await s.get_by_role("button", name="Alle anzeigen").click()
        assert await s.evaluate("() => klicks") == ["alle"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_gesperrter_knopf(dienst, browser):  # AC-6
    async with seite(dienst, browser, HANDY) as s:
        await bereit(s)
        await s.evaluate("""() => { const b = document.createElement('button'); b.id = 'b'; b.textContent = 'Mit Passkey anmelden';
          b.addEventListener('click', () => klicks.push('b')); document.getElementById('probe').append(b); h.sperren(b); }""")
        b = s.locator("#b")
        await b.focus()
        assert await s.evaluate("() => document.activeElement.id") == "b"  # bleibt fokussierbar
        await b.click(force=True)  # Playwright hält aria-disabled für „nicht bedienbar“; ein echter Tipp wirkt trotzdem nicht
        assert await s.evaluate("() => klicks") == []
        beschreibung = await b.get_attribute("aria-describedby")
        assert await s.locator("#" + beschreibung).inner_text() == "Nur mit Netz"
        await s.evaluate("() => h.entsperren(document.getElementById('b'))")
        await b.click()
        assert await s.evaluate("() => klicks") == ["b"]
        assert await b.get_attribute("aria-disabled") is None and await s.locator(".gesperrt-text").count() == 0


@pytest.mark.parametrize("farben", ("light", "dark"))
@pytest.mark.parametrize("groesse", (HANDY, RECHNER))
@pytest.mark.parametrize("browser", BROWSER)
async def test_kontrast_leiste_und_karten(dienst, browser, groesse, farben):  # AC-8
    async with seite(dienst, browser, groesse, farben=farben) as s:
        await bereit(s)
        await s.evaluate("""() => {
          h.leisteSetzen('netz', {text: 'Ohne Netz · Stand von 07:58'});
          const k = h.karten(); document.getElementById('probe').append(k.wurzel);
          k.setzen('a', {art: 'achtung', titel: 'Inbox lädt gerade nicht', text: 'Das hat nicht geklappt.', aktion: {text: 'Noch einmal', tun: () => {}}});
          k.setzen('b', {art: 'hinweis', text: 'Gesucht wird nur in den letzten 30 Tagen.'});
        }""")
        ergebnis = await axe_modul.Axe().run(s, options={"runOnly": ["wcag2a", "wcag2aa"]})
        assert ergebnis.response["violations"] == []
        # Leiste und Karte gleichzeitig (zwei zugleich), ohne dass die Leiste die Karte verdeckt
        leiste, karte = await s.locator("#leiste").bounding_box(), await s.locator(".hinweiskarte").first.bounding_box()
        assert leiste["y"] + leiste["height"] <= karte["y"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_haertung_vorsatz_mitteilung_rueckfrage(dienst, browser):  # #130
    async with seite(dienst, browser, HANDY) as s:
        await bereit(s)
        assert await s.evaluate("() => h.mitteilungText('unbekannt')") == ""
        assert await s.evaluate("() => h.mitteilungText('quelle')") == "Eine Quelle fällt länger aus."
        await s.evaluate("""() => {
          h.setzeTexte(() => '');  // ohne Katalog bleibt der Vorsatz leer, kein „: “
          const z = h.ort(); z.fehler('Kaputt'); document.getElementById('probe').append(z); window.z = z;
          let n = 0;
          document.getElementById('probe').append(h.rueckfrage({id: 'r', knopf: 'Weg', frage: 'Sicher?', ja: 'Ja', nein: 'Nein',
            tun: async () => { if (++n === 1) throw new Error('x'); }}));
        }""")
        assert await s.locator(".ortzeile .nur-sr").inner_text() == ""
        await s.get_by_role("button", name="Weg").click()
        await s.get_by_role("button", name="Ja").click()
        assert await s.get_by_role("alertdialog").count() == 1  # Fehler: bleibt offen
        await s.get_by_role("button", name="Ja").click()
        assert await s.get_by_role("alertdialog").count() == 0  # gelungen: schließt
