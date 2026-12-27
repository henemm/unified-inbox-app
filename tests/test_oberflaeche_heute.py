"""Startseite „Heute“ und Seite „Überblick“ im echten Browser (docs/specs/fast/web-app-heute.md, AC-3 bis AC-12). Alle Daten sind erfunden."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

import beispiel
from inbox import speicher as inbox_speicher, texte_de
from test_heute import ich_wartende, wartende, zusagen_anlegen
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
    return speicher.heute()["tag"]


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
async def test_reihenfolge_und_wortlaut(dienst, monat, browser):  # AC-3, AC-4
    speicher, _ = monat
    _abgelegt(speicher)
    _termine(speicher)
    wartende(speicher, 2)
    quelle = speicher.konto_anlegen({"kanal": "mail", "kurzname": "gm", "bezeichnung": "Geschäftliche E-Mail"})["id"]
    speicher.konto_zustand_setzen(quelle, "gestoert", "anmeldung")
    speicher.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id IN (SELECT id FROM konten LIMIT 2)")
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.locator(".karte.ueberblick").wait_for()
        assert await s.get_by_role("heading", level=1).inner_text() == "Today"
        koepfe = [x.strip() for x in await s.locator("main h2").all_inner_texts()]
        h = speicher.heute()
        wartet, ich = h["wartet_auf_mich"]["anzahl"], h["ich_warte"]["anzahl"]
        zusagen = [f"Zusagen · {h['zusagen']['anzahl']}"] if h["zusagen"]["anzahl"] else []
        assert koepfe == [texte_de.TEXTE["web.heute.karte"], f"Wartet auf dich · {wartet}", f"Du wartest · {ich}", *zusagen, "Termine heute und morgen"]
        fuss = await _text(s, ".karte.ueberblick .fuss")
        assert fuss.startswith("3 Belege · von Claude zusammengefasst · ") and fuss.endswith(" ausgenommen")
        assert await s.locator(".karte.ueberblick time").count() == 1
        assert await s.locator(".hinweiskarte.achtung").count() == 0  # die Störung steht an Setup, nicht hier (#85)
        assert await s.locator(".hinweiskarte.hinweis").count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_karte_ist_kurz(dienst, monat, browser):  # AC-5
    speicher, _ = monat
    _abgelegt(speicher, lose=True)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.locator(".karte.ueberblick").wait_for()
        assert await s.locator(".karte.ueberblick .aussagen li").all_inner_texts() == ["Zwei Dinge warten auf dich."]
        await s.locator(".karte.ueberblick h2 a").click()
        await s.get_by_role("heading", level=1, name=t("web.ueberblick.titel")).wait_for()
        assert s.url.endswith("#/ueberblick")
    _abgelegt(speicher, lose=False)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.locator(".karte.ueberblick").wait_for()
        assert await s.locator(".karte.ueberblick .aussagen li").count() == 3
        assert "Rückruf beim Steuerbüro" not in await _text(s, ".karte.ueberblick")


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_ueberblick_frueherer_tag_und_ausfall(dienst, monat, browser):  # AC-6
    speicher, _ = monat
    wartende(speicher, 1)

    async def hinweis(s):
        await s.locator(".hinweiskarte.hinweis").wait_for()
        assert (await _text(s, ".hinweiskarte.hinweis b")).endswith("Heute ohne Überblick von Claude")
        assert await _text(s, ".hinweiskarte.hinweis p") == "Die Morgen-Sitzung hat heute nicht geliefert. Unten steht, was der Dienst selbst weiß."
        assert await s.locator(".karte.ueberblick").count() == 0
        assert await s.locator("h2.abschnitt").count() >= 1  # der Rest bleibt

    async with seite(dienst, browser, HANDY, angemeldet=True) as s:  # keiner
        await hinweis(s)
    gestern = (date.fromisoformat(_heute(speicher)) - timedelta(days=1)).isoformat()
    _abgelegt(speicher, tag=gestern)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:  # früherer Tag
        await hinweis(s)
        await s.goto(s.url.split("#")[0] + "#/ueberblick")
        await s.locator("ul.aussagen").first.wait_for()
        assert gestern.split("-")[2].lstrip("0") in await _text(s, ".datum")
    _abgelegt(speicher)
    async with seite(dienst, browser, HANDY, angemeldet=True, worker=False) as s:  # Abruf schlägt fehl
        await s.evaluate(VORRAT_LEEREN)  # ohne Vorrat zeigt ein Netzfehler die Fehlerkarte (mit Vorrat: Lesen aus dem Vorrat, #57)
        await s.route("**/api/vorrat*", lambda r: r.fulfill(status=503, content_type="application/json", body="{}"))  # kein neuer Vorrat
        await s.route("**/api/ueberblick", lambda r: r.abort())
        await s.reload()
        await hinweis(s)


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
        await s.get_by_role("heading", level=1, name="Today", exact=True).wait_for()
        assert s.url.endswith("#/heute")


@pytest.mark.parametrize("browser", BROWSER)
async def test_termine_mit_link_und_herkunft(dienst, monat, fester_jetzt, browser):  # AC-9
    speicher, _ = monat
    ids = _termine(speicher, FESTES_JETZT)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.locator(".termine .termin").first.wait_for()
        zeilen = await s.locator(".termine .termin").all_inner_texts()
        assert [x.strip() for x in await s.locator(".termine .titel").all_inner_texts()] == ["Zahnarzt", "Baubesprechung", "Tischler", "Elternabend"]
        assert zeilen[3].startswith(t("web.heute.morgen"))
        links = await s.locator(".termine a.termin").evaluate_all("es => es.map(e => e.getAttribute('href'))")
        assert links == [f"#/termine/{i}" for i in (ids[0], ids[1], ids[3], ids[2])]  # nach Beginn, morgen zuletzt
        assert "Kalender privat · sicher" in zeilen[0] and "Kalender privat · vermutet" in zeilen[1]
        assert "Kalender privat · bestätigt" in zeilen[2] and "vermutet" not in zeilen[2]
        assert "Kalender privat · Herkunft unbekannt" in zeilen[3]
        assert await s.locator(".stufe.sicher").count() == 1 and await s.locator(".stufe.vermutet").count() == 1
        farbe = lambda auswahl: s.eval_on_selector(auswahl, "e => getComputedStyle(e).color")  # noqa: E731
        assert await farbe(".stufe.sicher") == await farbe(".stufe.bestaetigt") != await farbe(".stufe.vermutet")
        await s.locator(".termine a.termin").first.click()  # Klick öffnet die Seite Termin
        await s.get_by_role("heading", level=1, name="Zahnarzt").wait_for()
        assert s.url.endswith(f"#/termine/{ids[0]}")


@pytest.mark.parametrize("browser", BROWSER)
async def test_wartende_mehr_fuehrt_zum_eingang(dienst, monat, browser):  # AC-10
    speicher, _ = monat
    wartende(speicher, 12)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.locator("ul.eingang a.zeile").first.wait_for()
        assert await s.locator("ul.eingang:not(.ich-warte) a.zeile").count() == 10  # „Du wartest“ (#91) zählt hier nicht
        zeile = s.locator("ul.eingang a.zeile").first
        ziel = await zeile.get_attribute("href")
        assert ziel.startswith("#/unterhaltung/")
        await s.locator("a.mehr").click()
        await s.locator("ul.eingang a.zeile").first.wait_for()
        assert s.url.endswith("#/eingang/wartet")  # #91 AC-7: der Eingang öffnet mit dem Filter „Wartet auf dich“


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("farben", ["light", "dark"])
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
@pytest.mark.parametrize("pfad", ["/#/heute", "/#/ueberblick"])
async def test_masse_und_barrierefreiheit_mit_daten(dienst, monat, browser, farben, groesse, pfad):  # AC-12; #170 AC-9
    speicher, _ = monat
    _abgelegt(speicher)
    _termine(speicher)
    wartende(speicher, 2)
    _mail_wartet(speicher)
    for u in speicher.heute()["wartet_auf_mich"]["unterhaltungen"][:3]:
        speicher.db.execute("UPDATE nachrichten SET adresse = ? WHERE id = ? AND adresse = ''",
                            ("whatsapp://send?phone=4917100000001", u["letzte"]["id"]))
    quelle = speicher.konto_anlegen({"kanal": "mail", "kurzname": "gm", "bezeichnung": "Geschäftliche E-Mail"})["id"]
    speicher.konto_zustand_setzen(quelle, "gestoert", "verbindung")
    async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad=pfad) as s:
        await s.locator("main h2").first.wait_for()
        await s.wait_for_timeout(200)
        fehler = await s.evaluate("""() => {
          const f = [], de = document.documentElement;
          if (de.scrollWidth > de.clientWidth) f.push('seitwärts rollbar');
          for (const e of document.querySelectorAll('a, button')) {
            const r = e.getBoundingClientRect();
            if (r.width && (r.height < 44 || r.width < 44) && !e.closest('nav') && e.className !== 'zeile') f.push('zu klein: ' + e.textContent.trim() + ' ' + r.width + 'x' + r.height);
          }
          return f;
        }""")
        assert not fehler, fehler
        verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
        assert not verstoesse, (farben, verstoesse)
        await s.keyboard.press("Tab")
        if pfad.endswith("ueberblick"):
            gesehen = await s.evaluate("() => { const a = document.querySelector('a.beleg'); a.focus(); return document.activeElement === a; }")
            assert gesehen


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
async def test_termine_nennen_den_beleg(dienst, monat, fester_jetzt, browser):  # #50
    speicher, _ = monat
    ids = _termine(speicher, FESTES_JETZT)
    nachricht = speicher.termin(ids[0])["herkunft"][0]["nachricht"]
    wer = nachricht["von"]["person"]["name"] if nachricht["von"] and nachricht["von"].get("person") else (nachricht["von"] or {}).get("name") or (nachricht["von"] or {}).get("wert")
    assert wer, "der Beispielmonat nennt einen Absender"
    art = "Mail" if nachricht["kanal"] == "mail" else "Nachricht"
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.locator(".termine .termin").first.wait_for()
        zeilen = [" ".join(z.split()) for z in await s.locator(".termine .termin .herkunft").all_inner_texts()]
        assert zeilen[0] == f"Kalender privat · sicher Einladung von {wer}"
        assert zeilen[1] == f"Kalender privat · vermutet {art} von {wer}"
        assert zeilen[2] == f"Kalender privat · bestätigt {art} von {wer}"
        assert zeilen[3] == "Kalender privat · Herkunft unbekannt"


@pytest.mark.parametrize("browser", BROWSER)
async def test_seite_laedt_nicht_karte_mit_noch_einmal(dienst, monat, browser):  # #130
    async with seite(dienst, browser, HANDY, angemeldet=True, worker=False) as s:
        await s.locator(".karte.ueberblick, .hinweiskarte").first.wait_for()
        await s.evaluate(VORRAT_LEEREN)  # ohne Vorrat zeigt ein Netzfehler die Fehlerkarte (mit Vorrat: Lesen aus dem Vorrat, #57)
        await s.route("**/api/vorrat*", lambda r: r.fulfill(status=503, content_type="application/json", body="{}"))  # kein neuer Vorrat
        await s.route("**/api/heute", lambda r: r.abort())
        await s.reload()
        karte = s.locator(".hinweiskarte.achtung")
        await karte.wait_for()
        assert "lädt gerade nicht" in await karte.inner_text()
        await s.unroute("**/api/heute")
        await karte.get_by_role("button", name=t("web.hinweis.noch_einmal")).click()
        await s.locator(".karte.ueberblick, h2.abschnitt, .hinweiskarte.hinweis").first.wait_for()
        assert await s.locator(".hinweiskarte.achtung").count() == 0


# ---- #91: „Du wartest“ und Zusagen (docs/specs/feature/heute-zusagen.md) -------------------------------------------------

def _uebersicht(s):
    return s.locator("main h2.abschnitt")


@pytest.mark.parametrize("browser", BROWSER)
async def test_91_reihenfolge_texte_und_wege(dienst, speicher, ohne_beispiel, browser):  # AC-5, AC-8
    wartende(speicher, 2)
    ich_wartende(speicher, 2)
    von_mir, = zusagen_anlegen(speicher, 1, "von_mir", mit_bis=True)
    zusagen_anlegen(speicher, 1, "an_mich")
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.locator("ul.zusagen").wait_for()
        koepfe = [x.strip() for x in await _uebersicht(s).all_inner_texts()]
        wartet = speicher.heute()["wartet_auf_mich"]["anzahl"]  # die Unterhaltungen der Zusagen warten ebenfalls auf mich
        assert koepfe == [f"Wartet auf dich · {wartet}", "Du wartest · 2", "Zusagen · 2"]
        assert await s.locator(".marke-ich-warte").count() == 2 and (await _text(s, ".marke-ich-warte")) == "du wartest"
        zeilen = s.locator("ul.zusagen li")
        assert "Du an Zusager von_mir 0" in await zeilen.nth(0).inner_text() and "bis" in await zeilen.nth(0).inner_text()
        assert "Zusager an_mich 0 an dich" in await zeilen.nth(1).inner_text() and "bis" not in await zeilen.nth(1).inner_text()
        await zeilen.nth(0).locator("a.zusage-text, .zusage-text").first.click()
        await s.wait_for_url("**/#/unterhaltung/*")


@pytest.mark.parametrize("browser", BROWSER)
async def test_91_abhaken_und_fehlerfall(dienst, speicher, ohne_beispiel, browser):  # AC-6
    a, b = zusagen_anlegen(speicher, 2, "von_mir")
    async with seite(dienst, browser, HANDY, angemeldet=True, worker=False) as s:
        await s.locator("ul.zusagen").wait_for()
        await s.route("**/api/zusagen/*/erledigt", lambda r: r.fulfill(status=500, body="{}"))
        await s.get_by_role("button", name="Erledigt").first.click()
        await s.locator(".hinweiskarte").first.wait_for()
        assert await s.locator("ul.zusagen li").count() == 2
        await s.unroute("**/api/zusagen/*/erledigt")
        await s.get_by_role("button", name="Erledigt").first.click()
        await s.wait_for_function("() => document.querySelectorAll('ul.zusagen li').length === 1")
        assert "Zusagen · 1" in [x.strip() for x in await _uebersicht(s).all_inner_texts()]
        await s.get_by_role("button", name="Erledigt").click()
        await s.wait_for_function("() => document.querySelectorAll('ul.zusagen').length === 0")
        await s.reload()
        await s.get_by_role("heading", level=1).wait_for()
        assert await s.locator("ul.zusagen").count() == 0
    assert speicher.zusagen() == []


@pytest.mark.parametrize("browser", BROWSER)
async def test_91_mehr_anzeigen_wartet_oeffnet_eingang_mit_filter(dienst, speicher, ohne_beispiel, browser):  # AC-7
    wartende(speicher, 12)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.get_by_role("link", name=t("web.eingang.mehr")).first.click()
        await s.wait_for_url("**/#/eingang/wartet")
        # Dort stehen alle, die auf dich warten (#191: der Bereich „Wartet auf dich“ statt der Filterknöpfe).
        await s.wait_for_function("() => document.querySelectorAll('.bereiche ul.eingang > li').length === 12")
        assert await s.locator(".bereiche h2.abschnitt").inner_text() == t("web.eingang.bereich_wartet")
        assert await s.locator(".bereiche ul.eingang .zeichen").count() == 12
        await s.goto(s.url.split("#")[0] + "#/eingang")
        await s.locator(".bereiche h2.abschnitt").first.wait_for()
        assert t("web.eingang.gruppe_braucht_dich") in await s.locator(".bereiche h2.abschnitt").first.inner_text()  # #293: Entwurf A


@pytest.mark.parametrize("browser", BROWSER)
async def test_91_aufklappen_an_ort_und_stelle_und_fehlerfall(dienst, speicher, ohne_beispiel, browser):  # AC-12
    ich_wartende(speicher, 12)
    zusagen_anlegen(speicher, 12)
    async with seite(dienst, browser, HANDY, angemeldet=True, worker=False) as s:
        await s.locator("ul.zusagen li").first.wait_for()
        assert await s.locator("ul.zusagen li").count() == 10
        await s.route("**/api/heute?alle=*", lambda r: r.abort())
        await s.get_by_role("button", name=t("web.eingang.mehr")).nth(1).click()
        await s.locator(".hinweiskarte").first.wait_for()
        assert await s.locator("ul.zusagen li").count() == 10
        await s.unroute("**/api/heute?alle=*")
        await s.get_by_role("button", name=t("web.eingang.mehr")).nth(1).click()
        await s.wait_for_function("() => document.querySelectorAll('ul.zusagen li').length === 12")
        await s.get_by_role("button", name=t("web.eingang.mehr")).click()
        await s.wait_for_function("() => document.querySelectorAll('ul.ich-warte li').length === 12")
        assert await s.get_by_role("button", name=t("web.eingang.mehr")).count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_91_leerzustand_und_reiner_text(dienst, speicher, ohne_beispiel, browser):  # AC-9
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.get_by_text("Gerade ist nichts offen.").wait_for()
    z, = zusagen_anlegen(speicher, 1)
    speicher.db.execute("UPDATE einordnungen SET text = '<b>fett</b> <img src=x>' WHERE id = ?", (z["id"],))
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.locator("ul.zusagen").wait_for()
        assert await s.get_by_text("Gerade ist nichts offen.").count() == 0
        assert await s.locator("ul.zusagen b, ul.zusagen img").count() == 0 and "<b>fett</b>" in await _text(s, "ul.zusagen")


# ---- #170: Kanal und Verweis ins Original (docs/specs/fast/kanal-verweis-eingang.md) --------------------------------

MAIL_ADRESSE = "message://%3Cgruss-170%40sommer-familie.example%3E"


def _mail_wartet(speicher) -> int:
    """Eine Mail von Ida, die auf Antwort wartet, mit Adresse zum Öffnen in der Mail-App."""
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "pv", "bezeichnung": "privat"})["id"]
    ida = {"art": "mail", "wert": "ida@sommer-familie.example", "name": "Ida Sommer"}
    speicher.rohnachricht_aufnehmen(konto, {
        "kennung": "<gruss-170@sommer-familie.example>", "verweise": [], "unterhaltung": {"titel": "Grüße", "art": "direkt"},
        "zeit": "2026-12-01T07:00:00Z", "richtung": "eingehend", "von": ida, "an": [], "betreff": "Grüße", "text": "Hallo",
        "adresse": MAIL_ADRESSE})
    return konto


@pytest.mark.parametrize("browser", BROWSER)
async def test_170_kachel_konto_und_pfeil_in_heute(dienst, speicher, ohne_beispiel, browser):  # #170 AC-3 bis AC-7
    wartende(speicher, 2)
    _mail_wartet(speicher)
    liste = speicher.heute()["wartet_auf_mich"]["unterhaltungen"]
    chat = next(u for u in liste if u["konto"]["kanal"] == "whatsapp")
    speicher.db.execute("UPDATE nachrichten SET adresse = ? WHERE id = ?", ("javascript:alert(1)", chat["letzte"]["id"]))
    mail_u = next(u for u in liste if u["konto"]["kanal"] == "mail")
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.locator("ul.eingang a.zeile").first.wait_for()
        zeilen = await s.evaluate("""() => [...document.querySelectorAll('ul.eingang > li')].map((li) => {
          const a = li.querySelector(':scope > a.zeile'), wort = a.querySelector('.kanal .kanalwort');
          const p = li.querySelector(':scope > a.original'), r = p?.getBoundingClientRect();
          return { href: a.getAttribute('href'), zeichen: a.querySelector('.kanal .kanalzeichen')?.textContent ?? null,
            wort: wort?.textContent ?? null, groesse: wort ? parseFloat(getComputedStyle(wort).fontSize) : 0,
            konto: a.querySelector('.konto')?.textContent ?? null, verschachtelt: a.querySelectorAll('a').length,
            pfeil: p ? [p.getAttribute('href'), p.getAttribute('aria-label'), r.width, r.height] : null };
        })""")
        assert len(zeilen) == len(liste) == 3
        for z in zeilen:
            u = next(u for u in liste if z["href"] == f"#/unterhaltung/{u['id']}")
            kanal = u["konto"]["kanal"]
            assert (z["zeichen"], z["wort"]) == (t("web.kanalzeichen." + kanal), t("web.kanal." + kanal)) and z["groesse"] >= 11, z
            assert z["konto"] == ("Konto privat" if kanal == "mail" else None) and z["verschachtelt"] == 0, z
            if u["id"] == mail_u["id"]:
                ziel, name, breite, hoehe = z["pfeil"]
                assert ziel == MAIL_ADRESSE and name == t("web.eingang.original") and breite >= 44 and hoehe >= 44, z
            else:
                assert z["pfeil"] is None, z  # ohne oder mit unbekannter Adresse (javascript:)
        # Der Pfeil gibt den Tipp nicht an die Zeile weiter; das Verlassen der Seite hält der Test an.
        zeile = s.locator("ul.eingang > li").filter(has=s.locator(f'a.zeile[href="#/unterhaltung/{mail_u["id"]}"]'))
        await zeile.evaluate("""(li) => {
          window.zeileGetippt = 0;
          li.addEventListener('click', () => { window.zeileGetippt += 1; });
          li.querySelector('a.original').addEventListener('click', (e) => e.preventDefault());
        }""")
        vorher = await s.evaluate("location.hash")
        await zeile.get_by_role("link", name=t("web.eingang.original"), exact=True).click()
        await s.wait_for_timeout(300)
        assert await s.evaluate("location.hash") == vorher and await s.evaluate("window.zeileGetippt") == 0
        await zeile.locator("a.zeile").click()
        await s.wait_for_function("(h) => location.hash === h", arg=f"#/unterhaltung/{mail_u['id']}")
