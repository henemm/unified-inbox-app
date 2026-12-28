"""Ohne Netz: Erledigt vormerken und nachreichen (Issue #503, Teil von #436; PO-Entscheidung 28.12.2026 „Nur Erledigt nachreichen“,
PWA-17). Echter Dienst, echter Browser, alle Daten erfunden. Offline mit `context.set_offline`."""
import json
import re

import pytest

from inbox import texte
from test_oberflaeche import BROWSER, HANDY, seite, t  # noqa: F401
from test_oberflaeche_eingang import eingang, monat, name  # noqa: F401 – monat ist eine Fixture
from test_oberflaeche_handgriffe import HINWEIS, mitschnitt, rueckgaengig, wartet_erste, wischen, zeile
from test_oberflaeche_vorrat import dienst, huelle_bereit, vorrat_gefuellt, warten  # noqa: F401 – dienst ist eine Fixture

LISTE = """async () => {
  const db = await new Promise((ok, nein) => { const r = indexedDB.open('vorgemerkt'); r.onsuccess = () => ok(r.result); r.onerror = () => nein(r.error); });
  try { return await new Promise((ok) => { const r = db.transaction('handgriffe').objectStore('handgriffe').getAll(); r.onsuccess = () => ok(r.result); }); }
  finally { db.close(); }
}"""
EINTRAGEN = """async (e) => {
  const db = await new Promise((ok) => { const r = indexedDB.open('vorgemerkt'); r.onsuccess = () => ok(r.result); });
  try { await new Promise((ok) => { const tx = db.transaction('handgriffe', 'readwrite'); tx.objectStore('handgriffe').add(e); tx.oncomplete = ok; }); }
  finally { db.close(); }
}"""


async def ohne_netz(s):
    """Netz weg, danach neu laden: die Hülle kommt aus dem Cache, die Daten aus dem Vorrat."""
    await vorrat_gefuellt(s)
    await huelle_bereit(s)
    await s.context.set_offline(True)
    await s.reload()
    await eingang(s)
    await s.wait_for_function("() => document.querySelector('#leiste')?.innerText.startsWith('Ohne Netz')")


async def netz_zurueck(s):
    await s.context.set_offline(False)
    await s.evaluate("() => window.dispatchEvent(new Event('online'))")
    await s.wait_for_function("() => !document.querySelector('#leiste')?.innerText.includes('Ohne Netz')")


async def vorgemerkt(s):
    return await s.evaluate(LISTE)


async def posts_abwarten(anfragen, n, s):
    for _ in range(80):
        if len(anfragen) >= n and not await vorgemerkt(s):
            return
        await s.wait_for_timeout(50)


@pytest.mark.parametrize("browser", BROWSER)
async def test_erledigt_ohne_netz_vormerken_neu_laden_nachreichen(dienst, monat, browser):  # Hauptweg
    speicher, _ = monat
    vorher = len(speicher.handgriffe(art="erledigt", anzahl=100)["handgriffe"])
    u = wartet_erste(speicher)[0]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        anfragen = mitschnitt(s)
        await ohne_netz(s)
        await wischen(s, u)
        await s.locator(HINWEIS).get_by_text(texte.text("de", "web.handgriff.hinweis_vorgemerkt", name=name(u))).wait_for()
        assert not await zeile(s, u).is_visible()
        assert [e["unterhaltung"] for e in await vorgemerkt(s)] == [u["id"]]
        assert speicher.unterhaltung(u["id"])["erledigt"] is False and not anfragen  # nichts ging raus
        assert "1" in await s.locator("#leiste").inner_text()  # die Leiste nennt die Zahl zum Nachreichen
        await s.reload()  # überlebt das Neuladen, die Zeile bleibt weg
        await eingang(s)
        assert await zeile(s, u).count() == 0
        assert [e["unterhaltung"] for e in await vorgemerkt(s)] == [u["id"]]
        await netz_zurueck(s)
        await posts_abwarten(anfragen, 1, s)
        assert len(anfragen) == 1 and anfragen[0][0] == f"/api/unterhaltungen/{u['id']}/handgriff"  # genau einmal
        assert json.loads(anfragen[0][1]) == {"art": "erledigt"}
        assert speicher.unterhaltung(u["id"])["erledigt"] is True
        assert await vorgemerkt(s) == []
        assert await zeile(s, u).count() == 0
        assert len(speicher.handgriffe(art="erledigt", anzahl=100)["handgriffe"]) == vorher + 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_reihenfolge_und_lehnt_der_dienst_ab_bleibt_nichts_haengen(dienst, monat, browser):
    speicher, _ = monat
    u1, u2 = wartet_erste(speicher)[:2]
    vorher = len(speicher.handgriffe(art="erledigt", anzahl=100)["handgriffe"])
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        anfragen = mitschnitt(s)
        await ohne_netz(s)
        await wischen(s, u1)
        await wischen(s, u2)
        # Dazwischen eine Nachricht, die es beim Dienst nicht gibt: Er lehnt sie ab.
        await s.evaluate(EINTRAGEN, {"art": "erledigt", "unterhaltung": 987654, "name": "Gerda Fehlstelle"})
        await s.evaluate(EINTRAGEN, {"art": "erledigt", "unterhaltung": u1["id"], "name": name(u1)})  # doppelt: Dienst ändert nichts
        await netz_zurueck(s)
        await posts_abwarten(anfragen, 4, s)
        assert [p.split("/")[3] for p, _ in anfragen] == [str(u1["id"]), str(u2["id"]), "987654", str(u1["id"])]  # in Reihenfolge
        assert await vorgemerkt(s) == []  # bleibt nichts hängen
        assert speicher.unterhaltung(u1["id"])["erledigt"] and speicher.unterhaltung(u2["id"])["erledigt"]
        assert len(speicher.handgriffe(art="erledigt", anzahl=100)["handgriffe"]) == vorher + 2  # u1 doppelt gesendet zählt einmal
        await s.locator(HINWEIS).get_by_text("Gerda Fehlstelle").wait_for()  # kurze Meldung zur Ablehnung


@pytest.mark.parametrize("browser", BROWSER)
async def test_ablehnung_stellt_die_zeile_wieder_her(dienst, monat, browser):
    speicher, _ = monat
    u = wartet_erste(speicher)[0]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        anfragen = mitschnitt(s)
        await ohne_netz(s)
        await wischen(s, u)
        await s.locator(HINWEIS).get_by_text(texte.text("de", "web.handgriff.hinweis_vorgemerkt", name=name(u))).wait_for()
        assert not await zeile(s, u).is_visible()
        # Der Dienst lehnt ab: die Unterhaltung ist inzwischen verschwunden (hier: der Eintrag zeigt auf eine andere Nummer).
        eintrag = (await vorgemerkt(s))[0]
        await s.evaluate("""async (nr) => { const db = await new Promise((ok) => { const r = indexedDB.open('vorgemerkt'); r.onsuccess = () => ok(r.result); });
          await new Promise((ok) => { const tx = db.transaction('handgriffe', 'readwrite'); tx.objectStore('handgriffe').delete(nr); tx.oncomplete = ok; }); db.close(); }""", eintrag["nr"])
        await s.evaluate(EINTRAGEN, {"art": "erledigt", "unterhaltung": 987654, "name": name(u)})
        await netz_zurueck(s)
        await posts_abwarten(anfragen, 1, s)
        await zeile(s, u).wait_for(state="visible")  # nicht erledigt: die Zeile steht wieder da
        assert speicher.unterhaltung(u["id"])["erledigt"] is False


@pytest.mark.parametrize("browser", BROWSER)
async def test_rueckgaengig_nimmt_den_handgriff_aus_der_warteschlange(dienst, monat, browser):
    speicher, _ = monat
    u = wartet_erste(speicher)[0]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        anfragen = mitschnitt(s)
        await ohne_netz(s)
        await wischen(s, u)
        await rueckgaengig(s).click()
        await zeile(s, u).wait_for(state="visible")
        assert await vorgemerkt(s) == []
        await s.reload()
        await eingang(s)
        await zeile(s, u).wait_for(state="visible")  # auch nach dem Neuladen noch offen
        await netz_zurueck(s)
        await s.wait_for_timeout(500)
        assert not anfragen and speicher.unterhaltung(u["id"])["erledigt"] is False


@pytest.mark.parametrize("browser", BROWSER)
async def test_spaeter_und_wichtig_bleiben_ohne_netz_gesperrt(dienst, monat, browser):
    speicher, _ = monat
    u = wartet_erste(speicher)[0]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/unterhaltung/{u['id']}") as s:
        await s.locator(".detail .nachricht").first.wait_for()
        await vorrat_gefuellt(s)
        await huelle_bereit(s)
        await s.context.set_offline(True)
        await s.reload()
        await s.locator(".detail .nachricht").first.wait_for()
        await s.wait_for_function("() => document.querySelector('#leiste')?.innerText.startsWith('Ohne Netz')")
        leiste = s.locator(".detail")
        for art in ("spaeter", "wichtig"):
            assert await leiste.locator(f'button[data-art="{art}"]').get_attribute("aria-disabled") == "true"
        assert await leiste.locator('button[data-art="erledigt"]').get_attribute("aria-disabled") is None


@pytest.mark.parametrize("browser", BROWSER)
async def test_rueckgaengig_nach_dem_nachreichen_nimmt_den_echten_handgriff_zurueck(dienst, monat, browser):
    speicher, _ = monat
    u = wartet_erste(speicher)[0]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        anfragen = mitschnitt(s)
        await ohne_netz(s)
        await wischen(s, u)
        await s.locator(HINWEIS).get_by_text(texte.text("de", "web.handgriff.hinweis_vorgemerkt", name=name(u))).wait_for()
        await netz_zurueck(s)
        await posts_abwarten(anfragen, 1, s)
        assert speicher.unterhaltung(u["id"])["erledigt"] is True
        await rueckgaengig(s).click()
        await zeile(s, u).wait_for(state="visible")
        assert speicher.unterhaltung(u["id"])["erledigt"] is False
