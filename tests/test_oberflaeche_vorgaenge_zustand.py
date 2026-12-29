"""Vorgänge 4 (#420, Teil von Epic #426): Liste nach Zustand mit „Heute dran“ oben, „Stimmt das noch?“, Zustand und „Nächster Schritt“ im
Vorgang, Zahl an der Navigation. Echter Browser, Rechner und Handy; Texte aus dem Entscheid zu #406. Alle Daten sind erfunden."""
import os
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

import beispiel
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture

BILDER = os.environ.get("VORGAENGE_BILDER")


def seit_text(speicher, nachricht):
    """„seit …“ so, wie es der Betreiber lesen muss, wenn die Nachricht der Anfang ist: Kalendertage in der Zeitzone der Instanz (#497).
    Der Beispielmonat liegt auf Wochentagen, nicht auf „heute“; ob es „seit heute“ oder „seit 1 Tag“ heißt, hängt also vom Tag des Laufs ab."""
    zeit = speicher.db.execute("SELECT zeit FROM nachrichten WHERE id = ?", (nachricht,)).fetchone()[0]
    ort = ZoneInfo("Europe/Berlin")
    tage = (datetime.now(ort).date() - datetime.fromisoformat(zeit.replace("Z", "+00:00")).astimezone(ort).date()).days
    return t("web.vorgaenge.seit_heute") if tage == 0 else t("web.vorgaenge.seit_tag") if tage == 1 else t("web.vorgaenge.seit_tagen").format(n=tage)


@pytest.fixture
def monat(speicher):
    tag = date.today() - timedelta(days=27)
    nummern = beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())
    return speicher, nummern


@pytest.fixture
def zustaende(monat):
    """Sechs Vorgänge in sechs Unterhaltungen: zwei mit „du“, einer „andere (zugesagt bis)“, einer „andere“, einer mit Frage „Erledigt?“,
    einer ruht, einer erledigt. Claude hat bei „Büroumbau Nordlicht“ den nächsten Schritt geschrieben, dazu liegt ein Entwurf bereit."""
    speicher, _ = monat
    nachrichten = []
    for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]:
        eingehend = [m for m in speicher.nachrichten(u["id"], anzahl=200, fuer_claude=True)["nachrichten"] if m["richtung"] == "eingehend"]
        if eingehend:
            nachrichten.append((u["id"], eingehend[0]["id"]))
    assert len(nachrichten) >= 6
    namen = ["Büroumbau Nordlicht", "Umzug Büro Hafenstraße 12", "Lindenhof Fassade", "Jahresabschluss 2026", "Kita-Platz Mila", "Garten Nachbar"]
    v = {}
    for name, (u, n) in zip(namen, nachrichten):
        v[name] = speicher.vorgang_anlegen(name, [n], anlass="Gehört zusammen.")["id"]
    heute = date.today()
    wahl = speicher.vorgang_zustand_waehlen
    wahl(v["Lindenhof Fassade"], "andere", (heute + timedelta(days=3)).isoformat())
    wahl(v["Jahresabschluss 2026"], "andere")
    wahl(v["Garten Nachbar"], "ruht", (heute + timedelta(days=20)).isoformat())
    speicher.vorgang_erledigt_fragen(v["Kita-Platz Mila"], [nachrichten[4][1]], "Die Kita hat die Kosten genannt; offen war nur das.")
    speicher.vorgang_zustand_setzen(v["Büroumbau Nordlicht"], "du", [nachrichten[0][1]], "Dr. Albers antworten: Die Bauleitung läuft nach Aufwand.")
    speicher.entwurf_anlegen(nachrichten[0][1], "Guten Tag, die Bauleitung rechnen wir nach Aufwand ab.", "ich")
    return speicher, v, nachrichten


@pytest.mark.parametrize("browser", BROWSER)
async def test_liste_nach_zustand_am_rechner(dienst, zustaende, browser):
    speicher, v, nachrichten = zustaende
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/vorgaenge") as s:
        await s.locator(".vorgang-gruppe").first.wait_for()
        assert t("web.vorgaenge.untertitel") in await s.locator("main").inner_text()
        gruppen = s.locator(".vorgang-gruppe")
        kopf = lambda art: s.locator(f'[data-gruppe="{art}"]').locator("h2, summary").first  # noqa: E731
        assert await kopf("heute").inner_text() == "Heute dran · 2"
        assert await kopf("frage").inner_text() == "Stimmt das noch? · 1"
        assert await kopf("andere").inner_text() == "Andere sind dran · 2"
        assert await kopf("ruht").inner_text() == "Ruht · 1" and await kopf("erledigt").count() == 0
        assert await gruppen.evaluate_all("els => els.map(e => e.dataset.gruppe)") == ["heute", "frage", "andere", "ruht"]
        heute = s.locator('[data-gruppe="heute"] li')
        assert await heute.count() == 2
        zeile = await heute.first.inner_text()
        assert "Büroumbau Nordlicht" in zeile and t("web.vorgaenge.zustand.du") in zeile and seit_text(speicher, nachrichten[0][1]) in zeile
        andere = await s.locator('[data-gruppe="andere"] li').all_inner_texts()
        assert any("Lindenhof Fassade" in x and "zugesagt bis" in x for x in andere)
        assert any("Jahresabschluss 2026" in x and t("web.vorgaenge.seit_heute") in x for x in andere)
        frage = s.locator('[data-gruppe="frage"] li')
        assert "Kita-Platz Mila" in await frage.inner_text() and "Die Kita hat die Kosten genannt" in await frage.inner_text()
        assert await frage.get_by_role("button", name=t("web.vorgaenge.ja_erledigt")).count() == 1
        assert await frage.get_by_role("button", name=t("web.vorgaenge.noch_offen")).count() == 1
        # Ruht ist zugeklappt, die Zeile erscheint erst nach dem Aufklappen
        assert not await s.locator('[data-gruppe="ruht"] li').first.is_visible()
        await kopf("ruht").click()
        assert t("web.vorgaenge.ruht_bis").split("{")[0] in await s.locator('[data-gruppe="ruht"] li').first.inner_text()
        # Die Zahl an der Navigation ist „Heute dran“
        assert await s.locator("nav a[href='#/vorgaenge'] b.neu").inner_text() == "2"
        # Am Rechner steht der erste Vorgang der Liste schon rechts
        await s.locator('[data-abschnitt="stand"], p.leise').first.wait_for()
        assert await s.locator(".detail h1").inner_text() == "Büroumbau Nordlicht"
        if BILDER and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(BILDER, "liste-rechner.png"), full_page=True)


@pytest.mark.parametrize("browser", BROWSER)
async def test_liste_am_handy_und_zahl_an_der_leiste(dienst, zustaende, browser):
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/vorgaenge") as s:
        await s.locator('[data-gruppe="heute"] li').first.wait_for()
        assert not await s.locator(".detail").is_visible()
        zahl = s.locator("nav a[href='#/vorgaenge'] b.neu")
        await zahl.wait_for()
        assert await zahl.inner_text() == "2"
        sr = await s.locator("nav a[href='#/vorgaenge'] .nur-sr").inner_text()
        assert "Heute dran · 2" in sr
        if BILDER and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(BILDER, "liste-handy.png"), full_page=True)


@pytest.mark.parametrize("browser", BROWSER)
async def test_erledigt_frage_ja_und_noch_offen(dienst, zustaende, browser):
    speicher, v, _ = zustaende
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/vorgaenge") as s:
        frage = s.locator('[data-gruppe="frage"] li')
        await frage.get_by_role("button", name=t("web.vorgaenge.noch_offen")).click()
        await s.locator('[data-gruppe="frage"]').wait_for(state="detached")
        assert "Kita-Platz Mila" in await s.locator('[data-gruppe="heute"]').inner_text()  # zurück in seine Gruppe
        assert speicher.vorgang_erledigt_frage(v["Kita-Platz Mila"]) is None
        await s.locator("nav a[href='#/vorgaenge'] b.neu", has_text=re.compile("^3$")).wait_for()  # die Zahl kommt mit eigenem Abruf nach
        # Die zweite Frage: Claude fragt erst nach einer neuen Nachricht wieder; hier legt der Test sie direkt neu an
        speicher.db.execute("INSERT INTO vorgang_erledigt_fragen (vorgang_id, grund, am) VALUES (?, 'Wieder fertig?', '2999-01-01T00:00:00Z')", (v["Kita-Platz Mila"],))
        await s.reload()
        await s.locator('[data-gruppe="frage"]').wait_for()
        await s.locator('[data-gruppe="frage"] li').get_by_role("button", name=t("web.vorgaenge.ja_erledigt")).click()
        await s.locator('[data-gruppe="frage"]').wait_for(state="detached")
        assert speicher.vorgang(v["Kita-Platz Mila"])["stand"] == "erledigt"
        await s.locator('[data-gruppe="erledigt"] summary').click()
        assert "Kita-Platz Mila" in await s.locator('[data-gruppe="erledigt"]').inner_text()


@pytest.mark.parametrize("browser", BROWSER)
async def test_vorgang_zeigt_zustand_naechsten_schritt_und_aendert_ihn(dienst, zustaende, browser):
    speicher, v, nachrichten = zustaende
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/vorgaenge/" + str(v["Büroumbau Nordlicht"])) as s:
        kopf = s.locator(".zustand-kopf .marke")
        await kopf.wait_for()
        assert await kopf.inner_text() == f"{t('web.vorgaenge.zustand.du')} · {seit_text(speicher, nachrichten[0][1])}"
        karte = s.locator('[data-abschnitt="naechster"]')
        assert t("web.vorgaenge.naechster_schritt") in await karte.inner_text()
        assert "Dr. Albers antworten" in await karte.inner_text()
        href = await karte.get_by_role("link", name=t("web.vorgaenge.entwurf_ansehen")).get_attribute("href")
        assert href == f"#/unterhaltung/{nachrichten[0][0]}/nachricht/{nachrichten[0][1]}"
        if BILDER and browser == BROWSER[0]:
            await s.locator(".zustand-menue summary").click()
            await s.screenshot(path=os.path.join(BILDER, "vorgang-rechner.png"), full_page=True)
            await s.locator(".zustand-menue summary").click()
        # Zustand ändern: andere sind dran
        await s.locator(".zustand-menue summary").click()
        await s.locator('.zustand-wahl button[data-zustand="andere"]').click()
        await s.wait_for_function("() => document.querySelector('.zustand-kopf .marke')?.classList.contains('zustand-andere')")
        assert await s.locator(".zustand-kopf .marke").inner_text() == f"{t('web.vorgaenge.zustand.andere')} · {t('web.vorgaenge.seit_heute')}"
        assert await s.locator('[data-abschnitt="naechster"]').count() == 0  # nur wer dran ist, hat einen nächsten Schritt
        assert speicher.vorgang_zustand(v["Büroumbau Nordlicht"])["zustand"] == "andere"
        assert "Büroumbau Nordlicht" in await s.locator('[data-gruppe="andere"]').inner_text()
        # Zurück auf „du“, dann „Ruhen lassen bis …“ mit einem Datum
        await s.locator(".zustand-menue summary").click()
        await s.locator('.zustand-wahl button[data-zustand="du"]').click()
        await s.wait_for_function("() => document.querySelector('.zustand-kopf .marke')?.classList.contains('zustand-du')")
        bis = (date.today() + timedelta(days=9)).isoformat()
        await s.locator('[data-abschnitt="naechster"]').get_by_role("button", name=t("web.vorgaenge.ruhen_bis")).click()
        await s.locator('[data-abschnitt="naechster"] input[type=date]').fill(bis)
        await s.locator('[data-abschnitt="naechster"]').get_by_role("button", name=t("web.vorgaenge.ruhen_ja"), exact=True).click()
        await s.wait_for_function("() => document.querySelector('.zustand-kopf .marke')?.classList.contains('zustand-ruht')")
        z = speicher.vorgang_zustand(v["Büroumbau Nordlicht"])
        assert (z["zustand"], z["bis"], z["wer"]) == ("ruht", bis, "ich")
        assert t("web.vorgaenge.zustand.ruht") in await s.locator(".zustand-kopf .marke").inner_text()


async def test_vorgang_am_handy_bild(dienst, zustaende):
    speicher, v, _ = zustaende
    async with seite(dienst, "chromium", HANDY, angemeldet=True, pfad="/#/vorgaenge/" + str(v["Büroumbau Nordlicht"])) as s:
        await s.locator('[data-abschnitt="naechster"]').wait_for()
        if BILDER:
            await s.screenshot(path=os.path.join(BILDER, "vorgang-handy.png"), full_page=True)


async def test_barrierefrei_liste_und_vorgang(dienst, zustaende):
    _, v, _ = zustaende
    for groesse in (HANDY, RECHNER):
        for pfad in ("/#/vorgaenge", "/#/vorgaenge/" + str(v["Büroumbau Nordlicht"])):
            async with seite(dienst, "chromium", groesse, angemeldet=True, pfad=pfad) as s:
                await s.locator('[data-gruppe="heute"]').wait_for(state="attached")
                await s.locator(".detail h1" if pfad.endswith(str(v["Büroumbau Nordlicht"])) else ".vorgang-gruppe h2").first.wait_for()
                ergebnis = await axe_modul.Axe().run(s)
                assert ergebnis.response["violations"] == [], ergebnis.generate_report()
