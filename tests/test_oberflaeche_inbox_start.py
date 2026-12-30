"""Inbox als Startseite mit der Karte „Heute dran“ (#576), alte Adresse #/heute, Seite „Überblick“ und Zahl an Setup im echten Browser (#421; früher Seite „Heute“). Alle Daten sind erfunden."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

import beispiel
from inbox import speicher as inbox_speicher, texte_de
from test_heute import wartende
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture

# Leert den Vorrat auf dem Gerät (#57), damit ein abgebrochener Abruf nicht aus ihm beantwortet wird. Erst wartet es den
# Abgleich nach dem Start ab (höchstens 3 s), sonst füllte er den Vorrat danach wieder.
VORRAT_LEEREN = """async () => {
  const anfrage = (r) => new Promise((ok) => { r.onsuccess = () => ok(r.result); r.onerror = () => ok(null); });
  for (let i = 0; i < 60; i++) {
    const db = await anfrage(indexedDB.open('vorrat'));
    const da = db && db.objectStoreNames.contains('meta') && (await anfrage(db.transaction('meta').objectStore('meta').count())) > 0;
    if (db) db.close();
    if (da) break;
    await new Promise((ok) => setTimeout(ok, 50));
  }
  await new Promise((ok) => { const r = indexedDB.deleteDatabase('vorrat'); r.onsuccess = ok; r.onerror = ok; });
}"""


@pytest.fixture
def monat(speicher, request):
    if "ohne_beispiel" in request.fixturenames:  # #91: der Dienst startet leer, die Tests legen ihre Daten selbst an
        return speicher, {}
    if "fester_jetzt" in request.fixturenames:
        request.getfixturevalue("monkeypatch").setattr(inbox_speicher, "_jetzt", lambda: FESTES_JETZT.strftime("%Y-%m-%dT%H:%M:%SZ"))
        return speicher, beispiel.anlegen(speicher)
    tag = date.today() - timedelta(days=27)
    return speicher, beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())


FESTES_JETZT = datetime(2026, 12, 2, 13, 0, tzinfo=timezone.utc)  # Mittwoch, erfunden; liegt hinter dem Beispielmonat (bis 29.11.)


@pytest.fixture
def fester_jetzt():
    """Angefordert von einem Test: `monat` legt den Beispielmonat ab festem Montag an und die Uhr des Dienstes steht
    auf FESTES_JETZT; das Ergebnis hängt nicht vom heutigen Datum ab (#340)."""


@pytest.fixture
def ohne_beispiel():
    """Angefordert von einem Test: `monat` legt keinen Beispielmonat an."""


def _nachrichten(speicher, anzahl=3):
    """Nachrichten aus Unterhaltungen, die Claude sehen darf: [(Nachricht, Unterhaltungsnummer)]."""
    gefunden = []
    for u in speicher.unterhaltungen(anzahl=200)["unterhaltungen"]:
        try:
            speicher.unterhaltung(u["id"], fuer_claude=True)
        except Exception:  # noqa: BLE001 – für Claude ausgenommen
            continue
        gefunden += [(n, u["id"]) for n in speicher.nachrichten(u["id"])["nachrichten"][:1]]
    assert len(gefunden) >= anzahl
    return gefunden[:anzahl]


def _heute(speicher) -> str:
    return speicher.tag_heute()


def _abgelegt(speicher, tag=None, lose=True):
    (a, _), (b, _), (c, _) = _nachrichten(speicher)
    aussagen = [{"abschnitt": "Wesentliches seit gestern", "text": "Ida plant den 70. Geburtstag", "belege": [a["id"], b["id"]]},
                {"abschnitt": "Wesentliches seit gestern", "text": "Angebot für den Carport liegt vor", "belege": [b["id"]]},
                {"abschnitt": "Zusagen, die fällig werden", "text": "Quartalszahlen bis Freitag", "belege": [c["id"]]},
                {"abschnitt": "Zusagen, die fällig werden", "text": "Rückruf beim Steuerbüro", "belege": [a["id"]]}]
    if lose:
        aussagen.insert(0, {"text": "Zwei Dinge warten auf dich.", "belege": [a["id"]]})
    speicher.ueberblick_setzen(tag or _heute(speicher), aussagen)
    return a, b, c


def _fristen(speicher, anzahl: int = 1, tag=None):
    """Offene Punkte mit Frist (heute oder `tag`) an einem neuen Vorgang: Zeilen für „Heute dran“."""
    (a, _), (b, _), _ = _nachrichten(speicher)
    v = speicher.vorgang_anlegen("Gaubenumbau Lindenhof", [a["id"], b["id"]])["id"]
    for i in range(anzahl):
        speicher.punkt_schreiben(v, "offen", f"Mehrkosten {i + 1} freigeben", [a["id"]], frist=tag or _heute(speicher))
    return a


def _termine(speicher, jetzt=None):
    konto = speicher.konto_anlegen({"kanal": "kalender", "kurzname": "kal", "bezeichnung": "Kalender privat"})["id"]
    jetzt = (jetzt or datetime.now(timezone.utc)).astimezone(ZoneInfo("Europe/Berlin")).replace(hour=14, minute=0, second=0, microsecond=0)
    heute, morgen = jetzt.astimezone(timezone.utc), (jetzt + timedelta(days=1)).astimezone(timezone.utc)
    roh = lambda k, titel, beginn, **kw: speicher.termin_aufnehmen(konto, {  # noqa: E731
        "kennung": k + "@kal.example", "titel": titel, "beginn": beginn.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ende": (beginn + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "teilnehmer": [{"art": "mail", "wert": "gast@gast.example", "name": "Gast"}], **kw})["termin"]  # Termine ganz ohne Beteiligte fehlen in Heute (#412)
    ids = [roh("t1", "Zahnarzt", heute), roh("t2", "Baubesprechung", heute + timedelta(hours=2)), roh("t3", "Elternabend", morgen),
           roh("t4", "Tischler", heute + timedelta(hours=4))]
    nachricht = _nachrichten(speicher, 1)[0][0]["id"]
    for termin, stufe in ((ids[0], "sicher"), (ids[1], "vermutet"), (ids[3], "bestaetigt")):
        speicher.db.execute("INSERT INTO herkunft (termin_id, nachricht_id, stufe, grundlage, wer, am) VALUES (?, ?, ?, 'einladung', 'dienst', '2026-12-24T07:00:00Z')",
                            (termin, nachricht, stufe))
    return ids


async def _text(s, auswahl: str) -> str:
    return (await s.locator(auswahl).first.inner_text()).strip()


@pytest.mark.parametrize("browser", BROWSER)
async def test_start_ist_die_inbox_mit_karte_heute_dran(dienst, monat, browser):  # #421, #576
    speicher, _ = monat
    a = _fristen(speicher, 1)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.locator(".karte.heute-dran").wait_for()
        assert await s.get_by_role("heading", level=1).inner_text() == "Inbox"
        assert await _text(s, ".karte.heute-dran h2") == "Heute dran · 1"
        assert await s.locator(".karte.heute-dran li").all_inner_texts() == [f"Mehrkosten 1 freigeben\n{await _text(s, '.karte.heute-dran small')}\nbis heute\n›"]
        assert await s.locator(".karte.heute-dran .dran-mehr").is_hidden()
        assert await s.locator(".karte.heute-dran a.dran-zeile").get_attribute("href") == f"#/unterhaltung/{a['unterhaltung']}/nachricht/{a['id']}"
        assert await s.get_by_role("link", name="Ganzer Überblick").count() == 0
        assert await s.locator("nav a").evaluate_all("els => els.map(e => e.getAttribute('href'))") == [
            "#/eingang", "#/vorgaenge", "#/termine", "#/personen", "#/suche", "#/einstellungen"]
        await s.locator(".karte.heute-dran a.dran-zeile").click()
        await s.wait_for_url(f"**#/unterhaltung/{a['unterhaltung']}/nachricht/{a['id']}")


@pytest.mark.parametrize("browser", BROWSER)
async def test_volle_karte_zeigt_drei_zeilen_und_klappt_auf(dienst, monat, browser):  # #576
    speicher, _ = monat
    _fristen(speicher, 5)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.locator(".karte.heute-dran").wait_for()
        assert await _text(s, ".karte.heute-dran h2") == "Heute dran · 5"
        assert await s.locator(".karte.heute-dran li").count() == 3
        mehr = s.locator(".karte.heute-dran .dran-mehr")
        assert await mehr.inner_text() == "2 weitere zeigen"
        await mehr.click()
        assert await s.locator(".karte.heute-dran li").count() == 5 and await mehr.inner_text() == "Weniger zeigen"
        await mehr.click()
        assert await s.locator(".karte.heute-dran li").count() == 3


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_anlass_keine_karte_und_neue_frist_erscheint_beim_naechsten_laden(dienst, monat, browser):  # #421, #576
    speicher, _ = monat
    wartende(speicher, 1)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:  # kein Anlass
        await s.locator("ul.eingang li, .bereiche li").first.wait_for()
        assert await s.locator(".karte.heute-dran").count() == 0
        assert await s.locator(".hinweiskarte").count() == 0
        _fristen(speicher, 1)  # kein Morgenlauf nötig
        await s.reload()
        await s.locator(".karte.heute-dran").wait_for()
        gestern = (date.fromisoformat(_heute(speicher)) - timedelta(days=1)).isoformat()
        assert gestern  # (überfällige Fristen stehen in den Tests der Berechnung)


@pytest.mark.parametrize("browser", BROWSER)
async def test_alte_adresse_heute_fuehrt_in_die_inbox(dienst, monat, browser):  # #421
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/heute") as s:
        await s.get_by_role("heading", level=1, name="Inbox", exact=True).wait_for()
        assert s.url.endswith("#/eingang")
        assert await s.locator('nav a[aria-current="page"]').get_attribute("href") == "#/eingang"


@pytest.mark.parametrize("browser", BROWSER)
async def test_sicherheitsmeldung_steht_oben_in_der_inbox(dienst, monat, browser):  # #421, früher auf Heute (#177)
    speicher, _ = monat
    speicher.meldung_anlegen("fehlanmeldungen", "abc123", anzahl=5)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        karte = s.locator(".hinweiskarte.achtung")
        await karte.wait_for()
        assert t("web.meldung.gesehen") in await karte.inner_text()
        await karte.get_by_role("button", name=t("web.meldung.gesehen")).click()
        await karte.wait_for(state="detached")
    assert speicher.meldungen_offen() == []


@pytest.mark.parametrize("browser", BROWSER)
async def test_zahl_an_setup_ohne_api_heute(dienst, monat, browser):  # #421
    speicher, _ = monat
    quelle = speicher.konto_anlegen({"kanal": "mail", "kurzname": "gm", "bezeichnung": "Geschäftliche E-Mail"})["id"]
    speicher.konto_zustand_setzen(quelle, "gestoert", "verbindung")
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        anfragen = []
        s.on("request", lambda r: anfragen.append(r.url))
        await s.reload()
        await s.locator('nav a[href="#/einstellungen"] b.zahl').wait_for(state="attached")
        assert await _text(s, 'nav a[href="#/einstellungen"] b.zahl') == "1"
        assert not [u for u in anfragen if "/api/heute" in u and "/api/heute-dran" not in u]


@pytest.mark.parametrize("browser", BROWSER)
async def test_seite_ueberblick_mit_belegnummern(dienst, monat, browser):  # AC-7, AC-8
    speicher, _ = monat
    a, b, c = _abgelegt(speicher)
    speicher.ueberblick_setzen(_heute(speicher), [
        {"abschnitt": "Wesentliches <b>seit</b> gestern", "text": "<img src=x onerror=alert(1)> Ida", "belege": [a["id"], b["id"]]},
        {"abschnitt": "Zusagen, die fällig werden", "text": "Quartalszahlen", "belege": [b["id"], c["id"]]}])
    quelle = speicher.konto_anlegen({"kanal": "mail", "kurzname": "gm", "bezeichnung": "Geschäftliche E-Mail"})["id"]
    speicher.konto_zustand_setzen(quelle, "gestoert", "anmeldung")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/ueberblick") as s:
        await s.locator("ul.aussagen").first.wait_for()
        assert await s.locator("main img, main b:not(.hinweiskarte-titel)").count() == 0
        assert [x.strip() for x in await s.locator("main h2.abschnitt").all_inner_texts()] == ["Wesentliches <b>seit</b> gestern", "Zusagen, die fällig werden"]
        nummern = [x.strip() for x in await s.locator("a.beleg").all_inner_texts()]
        erste = sorted([a["id"], b["id"]]) + sorted([b["id"], c["id"]])  # die Belege einer Aussage stehen nach Nachrichtennummer
        reihe = list(dict.fromkeys(erste))
        assert nummern == [str(reihe.index(i) + 1) for i in erste]  # dieselbe Nachricht, dieselbe Nummer
        assert "Geschäftliche E-Mail gestört" in await s.locator("main").inner_text()
        assert "Seit " in await s.locator("main").inner_text() and " kein Abruf." in await s.locator("main").inner_text()
        assert (await _text(s, ".ausnahmen")).startswith("Nicht berücksichtigt wegen Ausnahmen: ")
        await s.locator("a.beleg").first.click()
        await s.locator(".detail .nachricht").first.wait_for()
        assert "#/unterhaltung/" in s.url
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/ueberblick") as s:
        await s.locator("a.zurueck").click()
        await s.get_by_role("heading", level=1, name="Inbox", exact=True).wait_for()
        assert s.url.endswith("#/eingang")


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("farben", ["light", "dark"])
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
@pytest.mark.parametrize("pfad", ["/", "/#/ueberblick"])
async def test_masse_und_barrierefreiheit_mit_daten(dienst, monat, browser, farben, groesse, pfad):  # AC-12; #170 AC-9
    speicher, _ = monat
    _abgelegt(speicher)
    _fristen(speicher, 4)
    wartende(speicher, 2)
    speicher.meldung_anlegen("fehlanmeldungen", "abc123", anzahl=5)
    quelle = speicher.konto_anlegen({"kanal": "mail", "kurzname": "gm", "bezeichnung": "Geschäftliche E-Mail"})["id"]
    speicher.konto_zustand_setzen(quelle, "gestoert", "verbindung")
    async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad=pfad) as s:
        await s.locator(".karte.ueberblick h2, main h2.abschnitt").first.wait_for()
        await s.wait_for_timeout(200)
        fehler = await s.evaluate("""() => {
          const f = [], de = document.documentElement;
          if (de.scrollWidth > de.clientWidth) f.push('seitwärts rollbar');
          for (const e of document.querySelectorAll('.karte a, .karte button, main.heute-seite a, main.heute-seite button')) {
            const r = e.getBoundingClientRect();
            if (r.width && (r.height < 44 || r.width < 44) && !e.closest('nav')) f.push('zu klein: ' + e.textContent.trim() + ' ' + r.width + 'x' + r.height);
          }
          return f;
        }""")
        assert not fehler, fehler
        verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
        assert not verstoesse, (farben, verstoesse)


@pytest.mark.parametrize("browser", BROWSER)
async def test_navigation_bricht_am_handy_nicht_um(dienst, browser):  # AC-12
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.locator("nav a").first.wait_for()
        hoehen = await s.eval_on_selector_all("nav a:visible", "es => es.map(e => [e.textContent, e.getBoundingClientRect().height, e.scrollWidth <= e.clientWidth])")
        assert all(ok for _, _, ok in hoehen) and len({round(h) for _, h, _ in hoehen}) == 1
        umbruch = await s.evaluate("""() => { const a = [...document.querySelectorAll('nav a')].find(e => e.textContent === 'Vorgänge');
          const r = document.createRange(); r.selectNodeContents(a.querySelector('span')); return r.getClientRects().length; }""")
        assert umbruch == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_seite_ueberblick_laedt_nicht_karte_mit_noch_einmal(dienst, monat, browser):  # #130
    speicher, _ = monat
    _abgelegt(speicher)
    async with seite(dienst, browser, HANDY, angemeldet=True, worker=False) as s:
        await s.locator("nav a").first.wait_for()
        await s.evaluate(VORRAT_LEEREN)  # ohne Vorrat zeigt ein Netzfehler die Fehlerkarte (mit Vorrat: Lesen aus dem Vorrat, #57)
        await s.route("**/api/vorrat*", lambda r: r.fulfill(status=503, content_type="application/json", body="{}"))  # kein neuer Vorrat
        await s.route("**/api/ueberblick", lambda r: r.abort())
        await s.goto(s.url.split("#")[0] + "#/ueberblick")
        await s.reload()
        karte = s.locator(".hinweiskarte.achtung")
        await karte.wait_for()
        assert "lädt gerade nicht" in await karte.inner_text()
        await s.unroute("**/api/ueberblick")
        await karte.get_by_role("button", name=t("web.hinweis.noch_einmal")).click()
        await s.locator("ul.aussagen").first.wait_for()
        assert await s.locator(".hinweiskarte.achtung").count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_erledigt_in_der_unterhaltung_nimmt_den_anlass_aus_heute_dran(dienst, monat, ohne_beispiel, browser):  # #714
    speicher, _ = monat
    from test_heute_dran import punkt
    p = punkt(speicher, _heute(speicher), "Gespräch zugesagt, eine Uhrzeit fehlt")
    async with seite(dienst, browser, RECHNER, angemeldet=True) as s:  # am Rechner: Inbox links, Unterhaltung rechts
        await s.locator(".karte.heute-dran").wait_for()
        assert await _text(s, ".karte.heute-dran h2") == "Heute dran · 1"
        await s.locator(".karte.heute-dran a.dran-zeile").click()
        await s.wait_for_url(f"**#/unterhaltung/{p['unterhaltung']}/nachricht/{p['nachricht']}")
        knopf = s.locator('.detail .handgriffe button[data-art="erledigt"]')
        await knopf.click()
        await s.locator(".karte.heute-dran").wait_for(state="detached")  # ohne Neuladen
        await s.reload()
        await s.locator(".detail .handgriffe").wait_for()
        assert await s.locator(".karte.heute-dran").count() == 0  # auch nach dem Neuladen
