"""Zustand eines Vorgangs als Leiste aus vier Zeichen (#649, Teil 2 von #644): ein Tipp wechselt, „Ruht“ öffnet erst die Auswahl,
unten steht eine einzeilige Zeile mit „Rückgängig“. Echter Browser, Handy (390 px) und Rechner. Alle Daten sind erfunden."""
import os
from datetime import date, timedelta

import pytest

from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_vorgaenge_zustand import monat, zustaende  # noqa: F401

BILDER = os.environ.get("VORGAENGE_BILDER")
NAMEN = {"du": "web.vorgaenge.zustand.du", "andere": "web.vorgaenge.zustand.andere", "ruht": "web.vorgaenge.zustand.ruht", "erledigt": "web.vorgaenge.erledigt"}
KURZ = {z: t("web.vorgaenge.leiste_" + z) for z in NAMEN}


def radio(s, zustand):
    return s.get_by_role("radio", name=t(NAMEN[zustand]), exact=True)


async def gewaehlt(s):
    return await s.locator('.zustand-leiste [role="radio"][aria-checked="true"]').evaluate_all("els => els.map(e => e.dataset.zustand)")


def naechster_montag(heute):
    return heute + timedelta(days=(7 - heute.weekday()) % 7 or 7)


@pytest.mark.parametrize("groesse", [HANDY, RECHNER], ids=["handy", "rechner"])
@pytest.mark.parametrize("browser", BROWSER)
async def test_leiste_zeigt_vier_zeichen_mit_wort(dienst, zustaende, browser, groesse):
    speicher, v, _ = zustaende
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/vorgaenge/{v['Büroumbau Nordlicht']}") as s:
        leiste = s.locator(".zustand-leiste")
        await leiste.wait_for()
        assert await leiste.get_attribute("role") == "radiogroup"
        assert await leiste.get_attribute("aria-label") == t("web.vorgaenge.leiste")
        knoepfe = leiste.get_by_role("radio")
        assert await knoepfe.count() == 4
        assert [await k.inner_text() for k in await knoepfe.all()] == [KURZ[z] for z in NAMEN]
        assert await gewaehlt(s) == ["du"]
        for k in await knoepfe.all():
            kasten = await k.bounding_box()
            assert kasten["height"] >= 44 and kasten["width"] >= 44, kasten
            assert await k.locator("svg").count() == 1
        # Satz darunter wie bisher; die Leiste steht unter dem Namen und über dem Satz
        assert (await s.locator(".zustand-kopf .marke").inner_text()).startswith(t("web.vorgaenge.zustand.du"))
        assert (await s.locator(".detail h1").bounding_box())["y"] < (await leiste.bounding_box())["y"] < (await s.locator(".zustand-kopf .marke").bounding_box())["y"]
        # Entfallen: „Zustand ändern“, die Knopfzeile und „Ruhen lassen bis …“ unter „Nächster Schritt“; „Entwurf ansehen“ bleibt
        assert await s.locator(".zustand-menue, .zustand-wahl").count() == 0
        karte = s.locator('[data-abschnitt="naechster"]')
        assert await karte.get_by_role("button", name=t("web.vorgaenge.ruhen_bis")).count() == 0
        assert await karte.get_by_role("link", name=t("web.vorgaenge.entwurf_ansehen")).count() == 1
        if BILDER and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(BILDER, f"leiste-{groesse['width']}.png"))


@pytest.mark.parametrize("browser", BROWSER)
async def test_ein_tipp_wechselt_und_rueckgaengig_stellt_her(dienst, zustaende, browser):
    speicher, v, _ = zustaende
    nummer = v["Büroumbau Nordlicht"]
    vorher = speicher.vorgang_zustand(nummer)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/vorgaenge/{nummer}") as s:
        await radio(s, "du").wait_for()
        hinweis = s.locator(".handgriff-hinweis")
        # Tipp auf den gewählten Zustand: nichts
        await radio(s, "du").click()
        await s.wait_for_timeout(300)
        assert await hinweis.inner_text() == "" and speicher.vorgang_zustand(nummer) == vorher
        # Andere: gilt sofort, unten die Zeile mit „Rückgängig“
        await radio(s, "andere").click()
        await s.wait_for_function("() => document.querySelector('.zustand-kopf .marke')?.classList.contains('zustand-andere')")
        assert speicher.vorgang_zustand(nummer)["zustand"] == "andere"
        assert await gewaehlt(s) == ["andere"]
        assert t("web.vorgaenge.zustand.andere") in await hinweis.inner_text()
        assert await s.locator('[data-abschnitt="naechster"]').count() == 0
        # Rückgängig: alles wie vorher, samt Grund und Belegen, und die Karte „Nächster Schritt“ ist wieder da
        await hinweis.get_by_role("button", name=t("web.handgriff.rueckgaengig")).click()
        await s.wait_for_function("() => document.querySelector('.zustand-kopf .marke')?.classList.contains('zustand-du')")
        assert speicher.vorgang_zustand(nummer) == vorher
        assert await gewaehlt(s) == ["du"] and await s.locator('[data-abschnitt="naechster"]').count() == 1
        # Erledigt
        await radio(s, "erledigt").click()
        await s.wait_for_function("() => document.querySelector('.zustand-kopf .marke')?.classList.contains('zustand-erledigt')")
        assert speicher.vorgang(nummer)["stand"] == "erledigt"
        await hinweis.get_by_role("button", name=t("web.handgriff.rueckgaengig")).click()
        await s.wait_for_function("() => document.querySelector('.zustand-kopf .marke')?.classList.contains('zustand-du')")
        assert speicher.vorgang_zustand(nummer) == vorher and speicher.vorgang(nummer)["stand"] != "erledigt"


@pytest.mark.parametrize("groesse", [HANDY, RECHNER], ids=["handy", "rechner"])
@pytest.mark.parametrize("browser", BROWSER)
async def test_ruht_oeffnet_erst_die_auswahl(dienst, zustaende, browser, groesse):
    speicher, v, _ = zustaende
    nummer = v["Büroumbau Nordlicht"]
    heute = date.today()
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/vorgaenge/{nummer}") as s:
        await radio(s, "ruht").click()
        blatt = s.locator("dialog.spaeter-blatt[open]")
        await blatt.wait_for()
        assert await blatt.locator("h2").inner_text() == t("web.vorgaenge.ruhen_bis")
        namen = [(await b.inner_text()).split("\n")[0] for b in await blatt.locator("button.wahl").all()]
        assert namen == [t("web.vorgaenge.ruhen_" + k) for k in ("morgen", "woche", "monat", "tag")]
        assert speicher.vorgang_zustand(nummer)["zustand"] == "du"  # bis zur Wahl bleibt der alte Zustand
        if BILDER and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(BILDER, f"leiste-blatt-{groesse['width']}.png"))
        # „Schließen“ ändert nichts
        await blatt.get_by_role("button", name=t("web.handgriff.schliessen")).click()
        await blatt.wait_for(state="detached")
        assert speicher.vorgang_zustand(nummer)["zustand"] == "du" and await gewaehlt(s) == ["du"]
        assert await s.locator(".handgriff-hinweis").inner_text() == ""
        # „Nächste Woche“ ist der nächste Montag
        await radio(s, "ruht").click()
        await s.locator("dialog.spaeter-blatt button.wahl", has_text=t("web.vorgaenge.ruhen_woche")).click()
        await s.wait_for_function("() => document.querySelector('.zustand-kopf .marke')?.classList.contains('zustand-ruht')")
        z = speicher.vorgang_zustand(nummer)
        assert (z["zustand"], z["bis"], z["wer"]) == ("ruht", naechster_montag(heute).isoformat(), "ich")
        assert await gewaehlt(s) == ["ruht"] and await s.locator("dialog[open]").count() == 0
        assert await s.locator(".handgriff-hinweis .text").inner_text() == await s.locator(".zustand-kopf .marke").inner_text()
        if BILDER and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(BILDER, f"leiste-ruht-{groesse['width']}.png"))
        # Auf dem gewählten „Ruht“ öffnet ein Tipp wieder die Auswahl (Tag ändern)
        await radio(s, "ruht").click()
        await s.locator("dialog.spaeter-blatt[open]").wait_for()
        await s.locator("dialog.spaeter-blatt button.wahl", has_text=t("web.vorgaenge.ruhen_morgen")).click()
        await s.wait_for_function("() => document.querySelectorAll('dialog[open]').length === 0")
        await s.wait_for_timeout(300)
        assert speicher.vorgang_zustand(nummer)["bis"] == (heute + timedelta(days=1)).isoformat()


@pytest.mark.parametrize("browser", BROWSER)
async def test_tag_waehlen_und_monat(dienst, zustaende, browser):
    speicher, v, _ = zustaende
    nummer = v["Büroumbau Nordlicht"]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/vorgaenge/{nummer}") as s:
        await radio(s, "ruht").click()
        blatt = s.locator("dialog.spaeter-blatt[open]")
        feld = blatt.locator("input[type=date]")
        await blatt.locator("button.wahl", has_text=t("web.vorgaenge.ruhen_tag")).click()
        ja = blatt.get_by_role("button", name=t("web.vorgaenge.ruhen_ja"), exact=True)
        await ja.click()  # ohne Datum geschieht nichts
        assert await feld.count() == 1 and speicher.vorgang_zustand(nummer)["zustand"] == "du"
        bis = (date.today() + timedelta(days=9)).isoformat()
        await feld.fill(bis)
        await s.wait_for_timeout(300)  # das Datum allein speichert noch nicht (am iPhone meldet das Rad jede Drehung)
        assert speicher.vorgang_zustand(nummer)["zustand"] == "du"
        await ja.click()
        await s.wait_for_function("() => document.querySelector('.zustand-kopf .marke')?.classList.contains('zustand-ruht')")
        assert speicher.vorgang_zustand(nummer)["bis"] == bis
        # „In einem Monat“: derselbe Tag im nächsten Monat, am Monatsende der letzte Tag
        await radio(s, "ruht").click()
        await s.locator("dialog.spaeter-blatt button.wahl", has_text=t("web.vorgaenge.ruhen_monat")).click()
        await s.wait_for_function("() => document.querySelectorAll('dialog[open]').length === 0")
        heute = date.today()
        jahr, monat_ = (heute.year + (heute.month == 12), heute.month % 12 + 1)
        erwartet = next(date(jahr, monat_, tag) for tag in range(heute.day, 0, -1) if _gibt_es(jahr, monat_, tag))
        assert speicher.vorgang_zustand(nummer)["bis"] == erwartet.isoformat()


def _gibt_es(jahr, monat_, tag):
    try:
        date(jahr, monat_, tag)
        return True
    except ValueError:
        return False


@pytest.mark.parametrize("browser", BROWSER)
async def test_hinweis_am_handy_einzeilig(dienst, zustaende, browser):
    speicher, v, _ = zustaende
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/vorgaenge/{v['Büroumbau Nordlicht']}") as s:
        await radio(s, "ruht").click()
        await s.locator("dialog.spaeter-blatt button.wahl", has_text=t("web.vorgaenge.ruhen_woche")).click()
        hinweis = s.locator(".handgriff-hinweis")
        await hinweis.get_by_role("button").wait_for()
        text, knopf, ganz = (await hinweis.locator(".text").bounding_box(), await hinweis.get_by_role("button").bounding_box(), await hinweis.bounding_box())
        zeilenhoehe = await hinweis.locator(".text").evaluate("e => parseFloat(getComputedStyle(e).lineHeight) || parseFloat(getComputedStyle(e).fontSize) * 1.5")
        assert text["height"] <= zeilenhoehe * 1.2, (text, zeilenhoehe)  # eine Zeile Text
        assert abs((text["y"] + text["height"] / 2) - (knopf["y"] + knopf["height"] / 2)) < 12  # „Rückgängig“ in derselben Zeile
        assert ganz["x"] >= 0 and ganz["x"] + ganz["width"] <= HANDY["width"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_leiste_mit_tastatur(dienst, zustaende, browser):
    speicher, v, _ = zustaende
    nummer = v["Büroumbau Nordlicht"]
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/vorgaenge/{nummer}") as s:
        await radio(s, "du").focus()
        await s.keyboard.press("ArrowRight")
        assert await s.evaluate("document.activeElement.dataset.zustand") == "andere"
        assert speicher.vorgang_zustand(nummer)["zustand"] == "du"  # Pfeile bewegen nur den Fokus
        await s.keyboard.press("Enter")
        await s.wait_for_function("() => document.querySelector('.zustand-kopf .marke')?.classList.contains('zustand-andere')")
        assert speicher.vorgang_zustand(nummer)["zustand"] == "andere" and await gewaehlt(s) == ["andere"]
        # Nur der gewählte Knopf ist mit Tab erreichbar
        assert await s.locator('.zustand-leiste [role="radio"][tabindex="0"]').evaluate_all("els => els.map(e => e.dataset.zustand)") == ["andere"]
        await radio(s, "andere").focus()
        await s.keyboard.press("ArrowRight")
        await s.keyboard.press("Space")
        await s.locator("dialog.spaeter-blatt[open]").wait_for()
        await s.keyboard.press("Escape")
        await s.locator("dialog.spaeter-blatt").wait_for(state="detached")
        assert speicher.vorgang_zustand(nummer)["zustand"] == "andere"
