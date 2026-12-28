"""Die Seite „Einstellungen“, Teil 1, im echten Browser (Paket 4e, Issue #46): Quellen und Gruppen. Alle Daten sind erfunden."""
import re
from datetime import date, datetime, timedelta, timezone

import pytest

import beispiel
from inbox import texte
from passkey import Passkey
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture


@pytest.fixture
def monat(speicher):
    tag = date.today() - timedelta(days=27)
    nummern = beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())
    return speicher, nummern


def karte(s, name):
    return s.locator(".einstellungen-inhalt .karte", has=s.locator("b", has_text=name)).first


def zeile(s, gruppe):
    return s.locator(".gruppen-zeile", has_text=gruppe)  # entschiedene Gruppen (#521)


@pytest.mark.parametrize("browser", BROWSER)
async def test_quellen_und_gruppen_wie_im_entwurf(dienst, monat, browser):
    speicher, nummern = monat
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen/quellen") as s:
        await s.locator(".detail .karte").first.wait_for()
        alle = await s.locator(".detail").inner_text()
        for k in speicher.konten():
            assert k["bezeichnung"] in alle
        assert await s.get_by_role("switch", name=t("web.person.nicht_fuer_claude")).count() == len(speicher.konten())
        await s.evaluate("() => { location.hash = '#/einstellungen/gruppen'; }")
        erste = s.locator(".detail .karte", has_text="Laufgruppe Dienstag").first
        await erste.wait_for()
        assert await s.locator(".detail .karte").first.inner_text() == await erste.inner_text()  # neue stehen oben
        assert t("web.einstellungen.offen") in await erste.inner_text()
        assert t("web.einstellungen.wird_gelesen") in await zeile(s, "Familie Sommer").inner_text()


@pytest.mark.parametrize("browser", BROWSER)
async def test_gruppenkarten_reichen_zum_entscheiden(dienst, monat, browser):
    """#404: Name, sonst die Mitglieder; Kanal, Personen, letzte Aktivität; bei Namen „mit …“; ohne Angaben ans Ende."""
    speicher, nummern = monat
    konto = nummern["konten"]["imessage"]
    speicher.person_anlegen({"name": "Anna Berg", "kennungen": [{"art": "telefon", "wert": "+491713920081"}]})
    gestern = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    vier = [{"art": "imessage", "wert": "+49171392008" + str(i), "name": "Ben Kurz" if i == 2 else ""} for i in range(1, 5)]
    speicher.gruppe_melden(konto, {"kennung": "chat-leer", "titel": "", "personen": 5})  # Zahl bekannt, Mitglieder nicht
    speicher.gruppe_melden(konto, {"kennung": "chat-ohne-namen", "titel": "", "mitglieder": vier, "zuletzt": gestern})
    speicher.gruppe_melden(konto, {"kennung": "chat-bastel", "titel": "Bastelkreis", "mitglieder": vier[:2], "zuletzt": gestern})
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen/gruppen") as s:
        ohne = karte(s, "Anna Berg, Ben Kurz, +491713920083 und 1 weitere")
        await ohne.wait_for()
        zeile = "iMessage · " + texte.text("de", "web.einstellungen.gruppe_personen", n=5) + " · zuletzt gestern"
        assert zeile in await ohne.inner_text()
        bastel = await karte(s, "Bastelkreis").inner_text()
        assert "iMessage · 3 Personen · zuletzt gestern" in bastel and "mit Anna Berg und Ben Kurz" in bastel
        leer = karte(s, t("web.einstellungen.gruppe_ohne_namen"))
        assert t("web.einstellungen.offen") in await leer.inner_text() and "iMessage · 5 Personen" in await leer.inner_text()
        # Unentschiedene ohne bekannte Aktivität stehen unten, nicht mehr ganz oben.
        namen = await s.locator(".einstellungen-inhalt .karte b").all_inner_texts()
        assert namen.index("Anna Berg, Ben Kurz, +491713920083 und 1 weitere") < namen.index(t("web.einstellungen.gruppe_ohne_namen"))
        # Die Rückfrage nennt die Gruppe mit dem gezeigten Namen.
        await leer.get_by_role("button", name=t("web.einstellungen.nicht_einlesen"), exact=True).click()
        frage = await s.get_by_role("alertdialog").inner_text()
        assert frage.startswith(texte.text("de", "web.einstellungen.abwahl_frage", gruppe=t("web.einstellungen.gruppe_ohne_namen"))[:40])
        # Entschieden (#521): Auch die schmale Zeile und ihr Schalter nennen die Mitglieder, wenn die Gruppe keinen Namen hat.
        await ohne.get_by_role("button", name=t("web.einstellungen.einlesen"), exact=True).click()
        name = "Anna Berg, Ben Kurz, +491713920083 und 1 weitere"
        await s.locator(".gruppen-zeile", has_text=name).get_by_role("switch", name=texte.text("de", "web.setup.gruppe_einlesen", gruppe=name)).wait_for()


@pytest.mark.parametrize("browser", BROWSER)
async def test_gruppenkarten_reichen_zum_entscheiden(dienst, monat, browser):
    """#404: Name, sonst die Mitglieder; Kanal, Personen, letzte Aktivität; bei Namen „mit …“; ohne Angaben ans Ende."""
    speicher, nummern = monat
    konto = nummern["konten"]["imessage"]
    speicher.person_anlegen({"name": "Anna Berg", "kennungen": [{"art": "telefon", "wert": "+491713920081"}]})
    gestern = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    vier = [{"art": "imessage", "wert": "+49171392008" + str(i), "name": "Ben Kurz" if i == 2 else ""} for i in range(1, 5)]
    speicher.gruppe_melden(konto, {"kennung": "chat-leer", "titel": "", "personen": 5})  # Zahl bekannt, Mitglieder nicht
    speicher.gruppe_melden(konto, {"kennung": "chat-ohne-namen", "titel": "", "mitglieder": vier, "zuletzt": gestern})
    speicher.gruppe_melden(konto, {"kennung": "chat-bastel", "titel": "Bastelkreis", "mitglieder": vier[:2], "zuletzt": gestern})
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen") as s:
        ohne = karte(s, "Anna Berg, Ben Kurz, +491713920083 und 1 weitere")
        await ohne.wait_for()
        zeile = "iMessage · " + texte.text("de", "web.einstellungen.gruppe_personen", n=5) + " · zuletzt gestern"
        assert zeile in await ohne.inner_text()
        bastel = await karte(s, "Bastelkreis").inner_text()
        assert "iMessage · 3 Personen · zuletzt gestern" in bastel and "mit Anna Berg und Ben Kurz" in bastel
        leer = karte(s, t("web.einstellungen.gruppe_ohne_namen"))
        assert t("web.einstellungen.offen") in await leer.inner_text() and "iMessage · 5 Personen" in await leer.inner_text()
        # Unentschiedene ohne bekannte Aktivität stehen unten, nicht mehr ganz oben.
        namen = await s.locator(".einstellungen-inhalt .karte b").all_inner_texts()
        assert namen.index("Anna Berg, Ben Kurz, +491713920083 und 1 weitere") < namen.index(t("web.einstellungen.gruppe_ohne_namen"))
        # Die Rückfrage nennt die Gruppe mit dem gezeigten Namen.
        await leer.get_by_role("button", name=t("web.einstellungen.nicht_einlesen"), exact=True).click()
        frage = await s.get_by_role("alertdialog").inner_text()
        assert frage.startswith(texte.text("de", "web.einstellungen.abwahl_frage", gruppe=t("web.einstellungen.gruppe_ohne_namen"))[:40])


@pytest.mark.parametrize("browser", BROWSER)
async def test_nicht_fuer_claude_je_konto(dienst, monat, browser):
    speicher, nummern = monat
    konto = next(k for k in speicher.konten() if not k["nicht_fuer_claude"])
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen/quellen") as s:
        schalter = karte(s, konto["bezeichnung"]).get_by_role("switch")
        await schalter.wait_for()
        assert await schalter.get_attribute("aria-checked") == "false"
        await schalter.click()
        await s.wait_for_selector('.einstellungen-inhalt [role="switch"][aria-checked="true"] >> nth=0')
        assert speicher.konto(konto["id"])["nicht_fuer_claude"] is True
        assert konto["id"] not in {k["id"] for k in speicher.konten(fuer_claude=True)}  # wirkt sofort für Claude


@pytest.mark.parametrize("browser", BROWSER)
async def test_gruppe_einlesen_und_abwaehlen_mit_rueckfrage(dienst, monat, browser):
    speicher, nummern = monat
    laufen, familie = nummern["gruppen"]["Laufgruppe Dienstag"], nummern["gruppen"]["Familie Sommer"]
    wahl = lambda g: next(x for x in speicher.gruppen() if x["id"] == g)["ausgewaehlt"]  # noqa: E731
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen/gruppen") as s:
        await karte(s, "Laufgruppe Dienstag").wait_for()
        await karte(s, "Laufgruppe Dienstag").get_by_role("button", name=t("web.einstellungen.einlesen"), exact=True).click()
        await s.wait_for_function("() => !document.body.innerText.includes('noch nicht entschieden')")
        assert wahl(laufen) is True
        # Abwählen: erst die Rückfrage mit dem Wortlaut; „Abbrechen“ ändert nichts.
        await zeile(s, "Familie Sommer").get_by_role("switch").click()
        frage = s.get_by_role("alertdialog")
        assert (await frage.inner_text()).startswith(texte.text("de", "web.einstellungen.abwahl_frage", gruppe="Familie Sommer")[:60])
        assert "30 Tagen gelöscht" in await frage.inner_text() and "zurücknehmen" in await frage.inner_text()
        await frage.get_by_role("button", name=t("web.einstellungen.abwahl_nein")).click()
        assert wahl(familie) is True and await s.locator('[role="alertdialog"]:not([hidden])').count() == 0
        await zeile(s, "Familie Sommer").get_by_role("switch").click()
        await s.get_by_role("alertdialog").get_by_role("button", name=t("web.einstellungen.abwahl_ja")).click()
        await zeile(s, "Familie Sommer").get_by_text(t("web.einstellungen.wird_nicht_gelesen")).wait_for()
        assert wahl(familie) is False
        # Bis zur Löschung lässt sich die Abwahl zurücknehmen.
        await zeile(s, "Familie Sommer").get_by_role("switch").click()
        await zeile(s, "Familie Sommer").get_by_text(t("web.einstellungen.wird_gelesen")).wait_for()
        assert wahl(familie) is True


@pytest.mark.parametrize("browser", BROWSER)
async def test_masse_und_barrierefreiheit(dienst, monat, browser):
    for groesse, farben in ((HANDY, "light"), (RECHNER, "light"), (HANDY, "dark")):
        async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad="/#/einstellungen/gruppen") as s:
            await s.wait_for_selector(".einstellungen-inhalt .karte")
            await zeile(s, "Familie Sommer").get_by_role("switch").click()  # auch die Rückfrage prüfen
            fehler = await s.evaluate("""() => {
              const f = [], de = document.documentElement;
              if (de.scrollWidth > de.clientWidth) f.push('seitwärts rollbar');
              for (const e of document.querySelectorAll('a, button, input, select')) {
                const r = e.getBoundingClientRect();
                if (!r.width) continue;
                if (r.height < 44) f.push('zu niedrig: ' + (e.textContent || e.id).trim() + ' ' + r.height);
              }
              return f;
            }""")
            assert not fehler, (groesse, fehler)
            verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
            assert not verstoesse, (farben, verstoesse)


# ---- Teil 2 (Issue #47): Geräte, Zugänge von Claude, Abmelden ------------------------------------------------------

def zweites_geraet(dienst, name="MacBook"):
    adresse, anmeldung = dienst
    aufgabe = anmeldung.aufgabe_anlegen(anmeldung.code_ausstellen()["code"], name)["aufgabe"]
    anmeldung.anlegen(Passkey().anlegen(aufgabe, herkunft=adresse, rp_id=anmeldung.rp_id))


@pytest.mark.parametrize("browser", BROWSER)
async def test_geraete_und_zugaenge_wie_im_entwurf(dienst, monat, browser):
    speicher, _ = monat
    speicher.zugang_anlegen("claude_app", "Claude-App")
    zweites_geraet(dienst)
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen/geraete") as s:
        await karte(s, "MacBook").wait_for()
        assert "Telefon Dachs" in await s.locator(".detail .karte").first.inner_text()  # das eigene zuerst
        assert texte.text("de", "web.einstellungen.geraet_zuletzt", wann="heute") in await karte(s, "MacBook").inner_text()
        assert await s.get_by_role("button", name=t("web.einstellungen.geraet_hinzufuegen")).count() == 1
        await s.evaluate("() => { location.hash = '#/einstellungen/zugaenge'; }")
        await karte(s, "Claude-App").wait_for()
        assert t("web.einstellungen.kein_zugriff") in await karte(s, "Claude-App").inner_text()
        await s.evaluate("() => { location.hash = '#/einstellungen'; }")
        await s.get_by_role("button", name=t("web.einstellungen.abmelden")).wait_for()


@pytest.mark.parametrize("browser", BROWSER)
async def test_widerrufen_nur_nach_rueckfrage(dienst, monat, browser):
    speicher, _ = monat
    nummer, schluessel = speicher.zugang_anlegen("claude_app", "Claude-App")
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen/zugaenge") as s:
        await karte(s, "Claude-App").wait_for()
        await karte(s, "Claude-App").get_by_role("button", name=t("web.einstellungen.widerrufen"), exact=True).click()
        frage = s.get_by_role("alertdialog")
        assert texte.text("de", "web.einstellungen.widerrufen_frage", name="Claude-App") == await frage.locator("p").inner_text()
        assert speicher.zugang_pruefen(schluessel) == nummer  # ein Tipp allein ändert nichts
        await frage.get_by_role("button", name=t("web.einstellungen.abbrechen")).click()
        assert speicher.zugang_pruefen(schluessel) == nummer
        await karte(s, "Claude-App").get_by_role("button", name=t("web.einstellungen.widerrufen"), exact=True).click()
        await s.get_by_role("alertdialog").get_by_role("button", name=t("web.einstellungen.widerrufen")).click()
        await s.wait_for_function("() => !document.body.innerText.includes('Claude-App')")
        assert speicher.zugang_pruefen(schluessel) is None  # wirkt sofort


@pytest.mark.parametrize("browser", BROWSER)
async def test_geraet_entziehen_nur_nach_rueckfrage_und_hinzufuegen_zeigt_den_code(dienst, monat, browser):
    zweites_geraet(dienst)
    _, anmeldung = dienst
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen/geraete") as s:
        await karte(s, "MacBook").wait_for()
        await karte(s, "MacBook").get_by_role("button", name=t("web.einstellungen.entziehen"), exact=True).click()
        frage = s.get_by_role("alertdialog")
        assert texte.text("de", "web.einstellungen.entziehen_frage", name="MacBook") == await frage.locator("p").inner_text()
        await frage.get_by_role("button", name=t("web.einstellungen.abbrechen")).click()
        assert sorted(g["name"] for g in anmeldung.geraete() if not g["entzogen"]) == ["MacBook", "Telefon Dachs"]
        await karte(s, "MacBook").get_by_role("button", name=t("web.einstellungen.entziehen"), exact=True).click()
        await s.get_by_role("alertdialog").get_by_role("button", name=t("web.einstellungen.entziehen")).click()
        await s.wait_for_function("() => !document.body.innerText.includes('MacBook')")
        assert [g["name"] for g in anmeldung.geraete() if not g["entzogen"]] == ["Telefon Dachs"]
        assert await s.get_by_role("button", name=t("web.einstellungen.entziehen")).count() == 0  # das eigene entzieht nur ein anderes (#521)
        await s.get_by_role("button", name=t("web.einstellungen.geraet_hinzufuegen")).click()
        await s.wait_for_function("() => /\\d{8}/.test(document.querySelector('.ortzeile.erledigt')?.textContent ?? '')")
        satz = await s.locator(".ortzeile.erledigt").inner_text()
        assert re.search(r"\b\d{8}\b", satz) and "zehn Minuten" in satz


@pytest.mark.parametrize("browser", BROWSER)
async def test_abmelden_fuehrt_zur_anmeldung(dienst, monat, browser):
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen") as s:
        await s.get_by_role("button", name=t("web.einstellungen.abmelden")).click()
        await s.get_by_role("alertdialog").get_by_role("button", name=t("web.vorrat.abmelden_ja")).click()  # Ansage (#57)
        await s.get_by_role("heading", level=1, name=t("web.anmelden.titel")).wait_for()
        assert (await s.evaluate("fetch('/api/stand').then(r => r.status)")) == 401
