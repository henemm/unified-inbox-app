"""Handgriffe im Eingang, Teil 1 (docs/specs/fast/handgriffe-eingang.md, #193): Wischen, Leiste, Tasten und Rückgängig
für Erledigt, Nicht persönlich und Doch persönlich auf dem Protokoll aus #192. Alle Daten sind erfunden."""
import asyncio
import json
import re
import time
from pathlib import Path

import pytest

from inbox import texte
from leistenknopf import leistenknopf
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import SAMMEL, eingang, monat, name, von  # noqa: F401 – monat ist eine Fixture

HINWEIS = ".handgriff-hinweis"
NEUE_TEXTE = {
    "web.handgriff.erledigt": ("Erledigt", "Done"),
    "web.handgriff.nicht_persoenlich": ("Aus Inbox entfernen", "Remove from Inbox"),
    "web.handgriff.doch_persoenlich": ("Doch persönlich", "Mark as personal"),
    "web.handgriff.hinweis_erledigt": ("Erledigt · {name}", "Done · {name}"),
    "web.handgriff.hinweis_nicht_persoenlich": ("Aus Inbox entfernt · {name}", "Removed from Inbox · {name}"),
    "web.handgriff.hinweis_doch_persoenlich": ("Doch persönlich · {name}", "Personal · {name}"),
    "web.handgriff.rueckgaengig": ("Rückgängig", "Undo"),
    "web.handgriff.tasten": ("Tasten im Eingang", "Inbox shortcuts"),
}



def zeile(s, u):
    return s.locator(f'.bereiche li[data-unterhaltung="{u["id"]}"]').first


def hinweis_text(art: str, u) -> str:
    return texte.text("de", "web.handgriff.hinweis_" + art, name=name(u))


def rueckgaengig(s):
    return s.locator(HINWEIS).get_by_role("button", name=t("web.handgriff.rueckgaengig"))


def mitschnitt(s) -> list:
    """Jede Anfrage an die Handgriff-Wege als (Pfad, Körper)."""
    liste = []
    s.on("request", lambda r: liste.append((re.sub(r"^https?://[^/]+", "", r.url), r.post_data))
         if "/handgriff" in r.url and r.method == "POST" else None)
    return liste


def arten(liste) -> list:
    return [json.loads(k)["art"] for p, k in liste if p.endswith("/handgriff")]


async def wischen(s, u, weite: int = 160):
    """Wischt eine Zeile nach rechts, wie ein Finger (Pointer-Ereignisse vom Typ touch)."""
    a = zeile(s, u).locator("a.zeile")
    box = await a.bounding_box()
    await a.evaluate("""(a, [x, y, dx]) => {
      const p = (typ, px) => a.dispatchEvent(new PointerEvent(typ, { bubbles: true, cancelable: true, pointerId: 7,
        pointerType: 'touch', isPrimary: true, clientX: px, clientY: y }));
      p('pointerdown', x);
      for (let i = 1; i <= 4; i++) p('pointermove', x + dx * i / 4);
      p('pointerup', x + dx);
    }""", [box["x"] + 20, box["y"] + box["height"] / 2, weite])


def wartet_erste(speicher):
    return speicher.bereiche(anzahl=20)["wartet"]["unterhaltungen"]


def meldung_mit_einem(speicher):
    """Eine Meldung mit genau einem fremden Absender (nicht persönlich eingestuft)."""
    return next(u for u in speicher.bereiche(anzahl=200)["meldungen"]["nichts_zu_tun"]
                if u["art"] != "gruppe" and len([b for b in u["beteiligte"] if not b["eigen"]]) == 1)


async def oeffnen(s, nummer: int):
    await s.goto(s.url.split("#")[0] + f"#/unterhaltung/{nummer}")
    await s.locator(".detail .nachricht").first.wait_for()


@pytest.mark.parametrize("browser", BROWSER)
async def test_wischen_erledigt_und_rueckgaengig(dienst, monat, browser):  # AC-1, AC-2, AC-8
    speicher, _ = monat
    u = wartet_erste(speicher)[0]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        anfragen = mitschnitt(s)
        await eingang(s)
        await wischen(s, u, weite=30)  # zu kurz: nichts passiert
        assert await zeile(s, u).is_visible() and not anfragen
        await wischen(s, u)
        await s.locator(HINWEIS).get_by_text(hinweis_text("erledigt", u)).wait_for()
        assert arten(anfragen) == ["erledigt"] and anfragen[0][0] == f"/api/unterhaltungen/{u['id']}/handgriff"
        assert not await zeile(s, u).is_visible()
        assert speicher.unterhaltung(u["id"])["erledigt"] is True
        await rueckgaengig(s).click()
        await zeile(s, u).wait_for(state="visible")
        await s.wait_for_function("(sel) => !document.querySelector(sel).textContent.trim()", arg=HINWEIS)
        nummer = speicher.handgriffe(zurueckgenommene=True)["handgriffe"][0]["id"]
        assert anfragen[-1][0] == f"/api/handgriffe/{nummer}/zurueck"
        assert speicher.unterhaltung(u["id"])["erledigt"] is False


@pytest.mark.parametrize("browser", BROWSER)
async def test_hinweis_verschwindet_nach_acht_sekunden(dienst, monat, browser):  # AC-2
    speicher, _ = monat
    u = wartet_erste(speicher)[0]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        anfragen = mitschnitt(s)
        await eingang(s)
        await wischen(s, u)
        await rueckgaengig(s).wait_for()
        beginn = time.monotonic()
        await s.wait_for_function("(sel) => !document.querySelector(sel).textContent.trim()", arg=HINWEIS, timeout=12000)
        assert 7.0 < time.monotonic() - beginn < 11
        await s.keyboard.press("z")  # nach Ablauf wirkt auch Z nicht mehr
        await s.wait_for_timeout(300)
        assert [p for p, _ in anfragen if p.endswith("/zurueck")] == []
        assert speicher.unterhaltung(u["id"])["erledigt"] is True


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_leiste_in_der_unterhaltung(dienst, monat, browser, groesse):  # AC-3, AC-7
    speicher, _ = monat
    direkt, meldung = wartet_erste(speicher)[0], meldung_mit_einem(speicher)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        anfragen = mitschnitt(s)
        await oeffnen(s, direkt["id"])
        detail = s.locator(".detail")
        knopf = lambda schluessel: leistenknopf(detail, t(schluessel))
        assert await knopf("web.handgriff.erledigt").count() == 1
        assert await knopf("web.handgriff.nicht_persoenlich").count() == 1
        assert await knopf("web.handgriff.doch_persoenlich").count() == 0
        await knopf("web.handgriff.nicht_persoenlich").click()
        await s.locator(HINWEIS).get_by_text(hinweis_text("nicht_persoenlich", direkt)).wait_for()
        await knopf("web.handgriff.erledigt").click()
        await s.locator(HINWEIS).get_by_text(hinweis_text("erledigt", direkt)).wait_for()
        assert await rueckgaengig(s).count() == 1
        assert speicher.unterhaltung(direkt["id"])["erledigt"] is True
        await oeffnen(s, meldung["id"])
        await knopf("web.handgriff.doch_persoenlich").wait_for()  # erst die neue Unterhaltung, nicht die vorige
        assert await knopf("web.handgriff.erledigt").count() == 1
        assert await knopf("web.handgriff.nicht_persoenlich").count() == 0
        await knopf("web.handgriff.doch_persoenlich").click()
        await s.locator(HINWEIS).get_by_text(hinweis_text("doch_persoenlich", meldung)).wait_for()
        assert {"art": von(meldung)[0], "wert": von(meldung)[1]} in speicher.absender_persoenlich_liste()
        assert arten(anfragen) == ["nicht_persoenlich", "erledigt", "doch_persoenlich"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_gegenlaeufig_gilt_der_letzte(dienst, monat, browser):  # AC-5
    speicher, _ = monat
    meldung = meldung_mit_einem(speicher)
    kennung = {"art": von(meldung)[0], "wert": von(meldung)[1]}
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await oeffnen(s, meldung["id"])
        detail = s.locator(".detail")
        knopf = lambda schluessel: leistenknopf(detail, t(schluessel))
        await knopf("web.handgriff.doch_persoenlich").click()
        await knopf("web.handgriff.nicht_persoenlich").wait_for()  # der Stand aus der Antwort des Dienstes
        assert kennung in speicher.absender_persoenlich_liste()
        await rueckgaengig(s).click()
        await knopf("web.handgriff.doch_persoenlich").wait_for()
        assert speicher.absender_persoenlich_liste() == []
        await knopf("web.handgriff.doch_persoenlich").click()
        await knopf("web.handgriff.nicht_persoenlich").click()
        await s.locator(HINWEIS).get_by_text(hinweis_text("nicht_persoenlich", meldung)).wait_for()
        await knopf("web.handgriff.doch_persoenlich").wait_for()
        assert speicher.absender_persoenlich_liste() == []
        await rueckgaengig(s).click()
        await knopf("web.handgriff.nicht_persoenlich").wait_for()
        assert kennung in speicher.absender_persoenlich_liste()


async def aktive_zeile(s) -> str:
    return await s.evaluate("document.activeElement.closest('li[data-unterhaltung]')?.dataset.unterhaltung ?? ''")


@pytest.mark.parametrize("browser", BROWSER)
async def test_tasten_im_eingang(dienst, monat, browser):  # AC-4, AC-7
    speicher, _ = monat
    erste, zweite = wartet_erste(speicher)[:2]
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/eingang") as s:
        anfragen = mitschnitt(s)
        await eingang(s)
        for taste, soll in (("j", erste), ("j", zweite), ("k", erste)):
            await s.keyboard.press(taste)
            assert await aktive_zeile(s) == str(soll["id"]), taste
        await s.keyboard.press("e")
        await s.locator(HINWEIS).get_by_text(hinweis_text("erledigt", erste)).wait_for()
        assert not await zeile(s, erste).is_visible() and await aktive_zeile(s) == str(zweite["id"])
        await s.keyboard.press("z")
        await zeile(s, erste).wait_for(state="visible")
        assert speicher.unterhaltung(erste["id"])["erledigt"] is False
        await s.keyboard.press("k")
        assert await aktive_zeile(s) == str(erste["id"])
        await s.keyboard.press("n")
        await s.locator(HINWEIS).get_by_text(hinweis_text("nicht_persoenlich", erste)).wait_for()
        await s.keyboard.press("z")
        await s.wait_for_function("(sel) => !document.querySelector(sel).textContent.trim()", arg=HINWEIS)
        await zeile(s, erste).locator("a.zeile").focus()  # die Bereiche sind neu geladen; Fokus markiert die Zeile
        await s.keyboard.press("p")
        await s.locator(HINWEIS).get_by_text(hinweis_text("doch_persoenlich", erste)).wait_for()
        assert {"art": von(erste)[0], "wert": von(erste)[1]} in speicher.absender_persoenlich_liste()
        verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
        assert not verstoesse, ("Hinweis", verstoesse)
        await s.keyboard.press("z")
        await s.wait_for_function("(sel) => !document.querySelector(sel).textContent.trim()", arg=HINWEIS)
        assert speicher.absender_persoenlich_liste() == []
        vorher = len(anfragen)
        # S öffnet das Blatt „Später“ (#213, test_oberflaeche_spaeter.py); Esc schließt es ohne Aufruf.
        # W (Wichtig, #207) prüft test_oberflaeche_wichtig.py.
        await zeile(s, erste).locator("a.zeile").focus()
        await s.keyboard.press("s")
        blatt = s.get_by_role("dialog", name=texte.text("de", "web.spaeter.titel", name=name(erste)))
        await blatt.wait_for()
        await s.keyboard.press("Escape")
        # Erst warten, bis das Blatt aus dem DOM ist: Unsichtbar ist es schon vorher (Rollen-Abfragen übersehen Verstecktes),
        # sein close-Ereignis entfernt es und gibt den Fokus an die Zeile zurück; ein früheres Fokussieren des Auswahlfelds
        # würde davon überholt und E träfe die Zeile (#248).
        await s.wait_for_function("() => !document.querySelector('dialog')")
        await s.evaluate("() => { document.querySelector('.eingang-seite .filter').hidden = false; }")  # #550: der Filter steht hinter dem Knopf
        await s.get_by_label(t("web.eingang.alle_kanaele")).focus()
        await s.keyboard.press("e")  # nicht in Eingabefeldern
        await s.wait_for_timeout(300)
        assert len(anfragen) == vorher
        assert not await s.locator(HINWEIS).inner_text()
        await s.locator(".bereiche a.zeile").first.focus()
        await s.keyboard.press("?")
        hilfe = s.get_by_role("dialog", name=t("web.handgriff.tasten"))
        await hilfe.wait_for()
        inhalt = await hilfe.inner_text()
        assert all(t("web.handgriff.taste_" + x) in inhalt for x in ("e", "s", "n", "p", "z", "jk", "hilfe")), inhalt
        verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
        assert not verstoesse, ("Hilfe", verstoesse)
        await s.keyboard.press("Escape")
        await s.wait_for_function("() => !document.querySelector('dialog')")
        assert arten(anfragen) == ["erledigt", "nicht_persoenlich", "doch_persoenlich"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_tasten_auf_die_offene_unterhaltung(dienst, monat, browser):  # AC-4 (am Handy ohne Liste)
    speicher, _ = monat
    u = wartet_erste(speicher)[0]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        anfragen = mitschnitt(s)
        await oeffnen(s, u["id"])
        await s.keyboard.press("e")
        await s.locator(HINWEIS).get_by_text(hinweis_text("erledigt", u)).wait_for()
        assert await rueckgaengig(s).is_visible()
        assert anfragen[0][0] == f"/api/unterhaltungen/{u['id']}/handgriff"
        await s.keyboard.press("z")
        await s.wait_for_function("(sel) => !document.querySelector(sel).textContent.trim()", arg=HINWEIS)
        assert speicher.unterhaltung(u["id"])["erledigt"] is False


@pytest.mark.parametrize("browser", BROWSER)
async def test_fehler_bleibt_am_ort(dienst, monat, browser):  # AC-6
    speicher, _ = monat
    u = wartet_erste(speicher)[0]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang", worker=False) as s:
        await eingang(s)
        # 4xx: Lehnt der Dienst ab, steht sein Grund aus dem Katalog an der Zeile, sie bleibt, es gibt kein Rückgängig.
        await s.route("**/api/unterhaltungen/*/handgriff", lambda r: r.fulfill(
            status=400, content_type="application/json", body=json.dumps({"fehler": "handgriff_art", "meldung": texte.text("de", "fehler.handgriff_art")})))
        await wischen(s, u)
        await zeile(s, u).locator(".ortzeile.fehler").wait_for()
        assert texte.text("de", "fehler.handgriff_art") in await zeile(s, u).locator(".ortzeile").inner_text()
        assert await zeile(s, u).is_visible() and await rueckgaengig(s).count() == 0
        await s.unroute("**/api/unterhaltungen/*/handgriff")
        # Netz weg (#503): Erledigt wird vorgemerkt statt als Fehler gezeigt, die Zeile geht wie mit Netz; Rückgängig nimmt es heraus.
        await s.route("**/api/unterhaltungen/*/handgriff", lambda r: r.abort())
        await wischen(s, u)
        await s.locator(HINWEIS).get_by_text(texte.text("de", "web.handgriff.hinweis_vorgemerkt", name=name(u))).wait_for()
        assert not await zeile(s, u).is_visible()
        await rueckgaengig(s).click()
        await zeile(s, u).wait_for(state="visible")
        await s.unroute("**/api/unterhaltungen/*/handgriff")
        # Auch im Blatt der Unterhaltung steht ein 4xx am Ort, ohne Rückgängig.
        await s.route("**/api/unterhaltungen/*/handgriff", lambda r: r.fulfill(
            status=400, content_type="application/json", body=json.dumps({"fehler": "handgriff_art", "meldung": texte.text("de", "fehler.handgriff_art")})))
        await oeffnen(s, u["id"])
        await s.locator(".detail").get_by_role("button", name=t("web.handgriff.erledigt"), exact=True).click()
        await s.locator(".detail .handgriffe .ortzeile.fehler").wait_for()
        assert await rueckgaengig(s).count() == 0
        assert speicher.unterhaltung(u["id"])["erledigt"] is False


@pytest.mark.parametrize("browser", BROWSER)
async def test_bisherige_knoepfe_laufen_ueber_den_handgriff(dienst, monat, browser):  # Was sich nicht ändern darf
    speicher, _ = monat
    rund = speicher.bereiche(anzahl=200)["rundschreiben"]["unterhaltungen"]
    ziel = next(u for u in rund if u["art"] != "gruppe" and len([b for b in u["beteiligte"] if not b["eigen"]]) == 1)
    ein = wartet_erste(speicher)[0]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        anfragen = mitschnitt(s)
        await eingang(s)
        await s.locator(SAMMEL + '[data-bereich="sammel"]').click()
        await s.locator(".bereiche h2.bereich-titel").wait_for()
        li = s.locator(".bereiche > ul.eingang > li").filter(has=s.locator(f'a[href="#/unterhaltung/{ziel["id"]}"]'))
        await li.get_by_role("button", name=t("web.eingang.doch")).click()
        await s.get_by_text(texte.text("de", "web.eingang.doch_hinweis", name=name(ziel))).wait_for()
        assert (anfragen[-1][0], json.loads(anfragen[-1][1])) == (f"/api/unterhaltungen/{ziel['id']}/handgriff", {"art": "doch_persoenlich"})
        await s.get_by_role("button", name=t("web.eingang.zuruecknehmen")).click()
        await li.get_by_role("button", name=t("web.eingang.doch")).wait_for()
        assert anfragen[-1][0].startswith("/api/handgriffe/") and anfragen[-1][0].endswith("/zurueck")
        assert speicher.absender_persoenlich_liste() == []
        await oeffnen(s, ein["id"])
        await leistenknopf(s.locator(".detail"), t("web.unterhaltung.abhaken")).click()
        await leistenknopf(s.locator(".detail"), t("web.unterhaltung.wieder_offen")).wait_for()
        assert (anfragen[-1][0], json.loads(anfragen[-1][1])) == (f"/api/unterhaltungen/{ein['id']}/handgriff", {"art": "erledigt"})
        assert speicher.unterhaltung(ein["id"])["erledigt"] is True


def test_neue_texte_nur_im_katalog():  # AC-7
    app = re.sub(r"^\s*//.*$", "", (Path(texte.__file__).parent / "oberflaeche" / "app.js").read_text(encoding="utf-8"), flags=re.M)
    for schluessel, (de, en) in NEUE_TEXTE.items():
        assert (texte.KATALOGE["de"].get(schluessel), texte.KATALOGE["en"].get(schluessel)) == (de, en), schluessel
        assert de not in app and en not in app, schluessel
    for taste in ("e", "n", "p", "z", "jk", "hilfe"):
        assert texte.KATALOGE["de"].get("web.handgriff.taste_" + taste) and texte.KATALOGE["en"].get("web.handgriff.taste_" + taste)


@pytest.mark.parametrize("browser", BROWSER)
async def test_erledigt_an_einer_meldung_braucht_dich(dienst, monat, browser):  # #360: war ein Absturz im Dienst (500)
    speicher, _ = monat
    konto = speicher.db.execute("SELECT id FROM konten WHERE kanal = 'mail' LIMIT 1").fetchone()[0]
    eigen = speicher.db.execute("SELECT wert FROM kennungen WHERE art = 'mail' AND eigen = 1 LIMIT 1").fetchone()[0]
    u = speicher.rohnachricht_aufnehmen(konto, {
        "kennung": "<meldung360@test.example>", "unterhaltung": {"kennung": "meldung-360", "art": "automatisch", "titel": "Nachtlauf fehlgeschlagen"},
        "zeit": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 3600)),
        "von": {"art": "mail", "wert": "dienst@monitoring.example", "name": "Nachtdienst"}, "an": [{"art": "mail", "wert": eigen}],
        "betreff": "Nachtlauf fehlgeschlagen", "text": "Erfundene Meldung", "automatisch": True})["unterhaltung"]
    alarm = f'.bereiche a.alarm[href="#/unterhaltung/{u}"]'
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        antworten = []
        s.on("response", lambda r: antworten.append((r.status, r.url)) if "/handgriff" in r.url else None)
        await eingang(s)
        await s.locator(alarm).wait_for()  # die Meldung steht unter „Braucht dich“
        await oeffnen(s, u)
        async def langsam(r):
            await asyncio.sleep(1.5)
            await r.continue_()
        await s.route("**/api/eingang/bereiche*", langsam)
        await s.locator('button[data-art="erledigt"]').first.click()
        await s.locator(HINWEIS).get_by_text("Erledigt").wait_for()
        assert [st for st, _ in antworten] == [200]
        assert speicher.unterhaltung(u)["erledigt"] is True
        await s.goto(s.url.split("#")[0] + "#/eingang")
        await eingang(s)
        # Die Liste bleibt beim Wechsel in die Unterhaltung stehen (seiteGeteilt) und zeigt nach der Rückkehr noch den alten Stand,
        # bis die Auffrischung nach dem Handgriff antwortet. Darauf warten statt sofort zu zählen (#409).
        await s.locator(alarm).wait_for(state="detached")
        assert await s.locator(alarm).count() == 0  # die Karte ist erledigt
