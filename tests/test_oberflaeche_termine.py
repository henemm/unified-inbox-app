"""Die Seiten „Termine“ und „Termin“ im echten Browser (Paket 6g, Issue #22). Alle Daten sind erfunden."""
from datetime import date, timedelta

import pytest

import beispiel
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture

BETREFF = "Angebot Werkstatt, kurz durchgehen?"
SICHER = "gartenfest-besprechen@lindenhof.example"
KARTEN = "a.terminkarte"


def mail(nr, betreff, kennung=""):
    return {"kennung": f"<t{nr}@albrecht-holzbau.example>", "unterhaltung": {"kennung": f"t{nr}", "titel": betreff, "art": "direkt"},
            "zeit": "2026-11-05T09:00:00+01:00", "von": {"art": "mail", "wert": beispiel.JONAS_MAIL, "name": "Jonas Albrecht"},
            "an": [{"art": "mail", "wert": beispiel.ICH_ARBEIT}], "betreff": betreff, "text": "Können wir das am Montag durchgehen?",
            "termin_kennung": kennung}


def wann(tage, uhr):
    return f"{(date.today() + timedelta(days=tage)).isoformat()}T{uhr}:00+00:00"


@pytest.fixture
def monat(speicher):
    """Der Beispielmonat und drei Termine in den nächsten Tagen: mit Einladung (sicher), vermutet, ohne Herkunft."""
    tag = date.today() - timedelta(days=28)  # nicht 27: sonst fällt „Papas 70. Geburtstag“ (letzter Tag des Monats) sonntags auf heute (#340)
    nummern = beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())
    kalender, post = nummern["konten"]["kalender-arbeit"], nummern["konten"]["mail-arbeit"]
    jonas = [{"art": "mail", "wert": beispiel.JONAS_MAIL, "name": "Jonas Albrecht"}]
    aufnehmen = lambda **angaben: speicher.termin_aufnehmen(kalender, angaben)["termin"]  # noqa: E731
    gartenfest = aufnehmen(kennung=SICHER, titel="Gartenfest besprechen", beginn=wann(1, "10:00"), ende=wann(1, "11:00"), teilnehmer=jonas)
    werkstatt = aufnehmen(kennung="werkstatt-1@kalender.example", titel="Angebot Werkstatt", beginn=wann(3, "09:30"), ende=wann(3, "10:30"), teilnehmer=jonas)
    zahnarzt = aufnehmen(kennung="zahnarzt-2@kalender.example", titel="Zahnarzt", beginn=wann(3, "14:00"))
    speicher.rohnachricht_aufnehmen(post, mail(1, "Einladung: Gartenfest besprechen", SICHER))
    beleg = speicher.rohnachricht_aufnehmen(post, mail(2, BETREFF))
    speicher.herkunft_vorschlagen(werkstatt, [beleg["nachricht"]])
    return speicher, {"gartenfest": gartenfest, "werkstatt": werkstatt, "zahnarzt": zahnarzt, "unterhaltung": beleg["unterhaltung"],
                      "kalender": kalender, "post": post}


@pytest.mark.parametrize("browser", BROWSER)
async def test_liste_nach_tagen_mit_herkunft_und_hinweis(dienst, monat, browser):
    async with seite(dienst, browser, angemeldet=True, pfad="/#/termine") as s:
        await s.wait_for_selector(KARTEN)
        assert await s.get_by_role("link", name=t("web.nav.termine")).get_attribute("aria-current") == "page"
        assert [await k.locator("b").inner_text() for k in await s.locator(KARTEN).all()] == ["Gartenfest besprechen", "Angebot Werkstatt"]  # Zahnarzt ohne Beteiligte fehlt (#412)
        assert await s.locator("main h2").count() == 2  # morgen, und der Tag danach
        assert (await s.locator("main h2").first.inner_text()).startswith(t("web.termine.morgen") + " · ")
        assert (await s.locator(".hinweiskarte.hinweis p").inner_text()) == t("web.termine.vermutung_eine")
        zeichen = [await z.inner_text() for z in await s.locator(".terminkarte .stufe").all()]
        assert zeichen[0] == "Sicher · Einladung von Jonas Albrecht"  # #50, #534: gesiezt, also voller Name
        assert zeichen[1] == "Vermutet · Mail von Jonas Albrecht"
        assert len(zeichen) == 2


@pytest.mark.parametrize("browser", BROWSER)
async def test_nur_einmalige_termine_mit_anderen_ohne_erinnerungen(dienst, monat, browser):
    """#93: Serien und rein eigene Termine fehlen; seit #412 auch Termine ganz ohne Beteiligte (Erinnerungen)."""
    speicher, nummern = monat
    kalender = nummern["kalender"]
    ich = [{"art": "mail", "wert": beispiel.ICH_ARBEIT}]
    jonas = [{"art": "mail", "wert": beispiel.JONAS_MAIL, "name": "Jonas Albrecht"}]
    speicher.termin_aufnehmen(kalender, dict(kennung="serie-1@kalender.example", titel="Wöchentliche Teamrunde", beginn=wann(2, "16:00"),
                                             ende=wann(2, "16:30"), teilnehmer=jonas, folge="2026-12-30T16:00:00Z"))
    speicher.termin_aufnehmen(kalender, dict(kennung="eigen-1@kalender.example", titel="Steuerunterlagen sortieren", beginn=wann(2, "11:00"),
                                             ende=wann(2, "12:00"), teilnehmer=ich))
    async with seite(dienst, browser, angemeldet=True, pfad="/#/termine") as s:
        await s.wait_for_selector(KARTEN)
        assert [await k.locator("b").inner_text() for k in await s.locator(KARTEN).all()] == ["Gartenfest besprechen", "Angebot Werkstatt"]
        assert await s.locator(".terminkarte .marke").count() == 0
        assert await s.locator("main > p.leise").inner_text() == t("web.termine.untertitel")


@pytest.mark.parametrize("browser", BROWSER)
async def test_vermutung_bestaetigen_und_verwerfen(dienst, monat, browser):
    speicher, nummern = monat
    async with seite(dienst, browser, angemeldet=True, pfad=f"/#/termine/{nummern['werkstatt']}") as s:
        await s.get_by_role("heading", level=1, name="Angebot Werkstatt").wait_for()
        woher = await s.locator(".woher").inner_text()
        assert t("web.herkunft.vermutet") in woher and f"„{BETREFF}“" in woher
        assert "Claude denkt: gehört zur Mail von Jonas Albrecht." in woher and "Beleg · Mail vom 5.11." in woher  # #50
        await s.get_by_role("link", name=t("web.termin.unterhaltung")).click()
        await s.locator(".detail .nachricht .betreff").filter(has_text=BETREFF).wait_for()  # im Verlauf der Person (#380)
        assert f"#/unterhaltung/{nummern['unterhaltung']}/nachricht/" in s.url  # #99: der Beleg führt an die Nachricht
        await s.go_back()
        await s.get_by_role("button", name=t("web.termin.ja")).click()
        await s.wait_for_selector(".woher-bestaetigt")
        assert speicher.termin(nummern["werkstatt"])["herkunft_stufe"] == "bestaetigt"
        assert "bestätigt, dass er zur Mail von Jonas Albrecht gehört." in await s.locator(".woher").inner_text()  # #50
        await s.get_by_role("button", name=t("web.termin.doch_nicht")).click()
        await s.wait_for_selector(".woher-unbekannt")
        assert speicher.termin(nummern["werkstatt"])["herkunft_stufe"] == "unbekannt"
        assert t("web.termin.satz_unbekannt") in await s.locator(".woher").inner_text()


@pytest.mark.parametrize("browser", BROWSER)
async def test_sicher_und_vorgeschichte(dienst, monat, browser):
    speicher, nummern = monat
    async with seite(dienst, browser, angemeldet=True, pfad=f"/#/termine/{nummern['gartenfest']}") as s:
        await s.get_by_role("heading", level=1, name="Gartenfest besprechen").wait_for()
        woher = await s.locator(".woher").inner_text()
        assert t("web.herkunft.sicher") in woher and "Die Einladung kam per Mail von Jonas Albrecht und trägt dieselbe Termin-Kennung." in woher
        assert await s.get_by_role("button", name=t("web.termin.nicht_sicher")).count() == 1
        assert await s.get_by_role("button", name=t("web.termin.ja")).count() == 0
        karte = await s.locator(".bisher .karte").first.inner_text()
        assert "Jonas Albrecht" in karte and "Kontakt seit" in karte
        await s.get_by_role("button", name=t("web.termin.nicht_sicher")).click()
        await s.wait_for_selector(".woher-unbekannt")
        assert speicher.termin(nummern["gartenfest"])["herkunft_stufe"] == "unbekannt"


@pytest.mark.parametrize("browser", BROWSER)
async def test_unbekannt_ohne_teilnehmer(dienst, monat, browser):
    _, nummern = monat
    async with seite(dienst, browser, angemeldet=True, pfad=f"/#/termine/{nummern['zahnarzt']}") as s:
        await s.get_by_role("heading", level=1, name="Zahnarzt").wait_for()
        assert await s.get_by_role("button").count() == 0
        text = await s.locator("main").inner_text()
        assert t("web.herkunft.unbekannt") in text and t("web.termin.nur_du") in text


@pytest.mark.parametrize("browser", BROWSER)
async def test_text_aus_titel_bleibt_text(dienst, monat, browser):
    speicher, nummern = monat
    speicher.termin_aufnehmen(nummern["kalender"], {"kennung": "xss@kalender.example", "titel": "<img src=x onerror=alert(1)> Fest",
                                                     "beginn": wann(2, "08:00"),
                                                     "teilnehmer": [{"art": "mail", "wert": beispiel.JONAS_MAIL, "name": "Jonas Albrecht"}]})
    async with seite(dienst, browser, angemeldet=True, pfad="/#/termine") as s:
        await s.wait_for_selector(KARTEN)
        assert await s.locator("main img").count() == 0
        assert "<img src=x onerror=alert(1)> Fest" in await s.locator("main").inner_text()


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("seite_", ("/#/termine", "/#/termine/{werkstatt}", "/#/termine/{zahnarzt}"))
async def test_masse_und_barrierefreiheit(dienst, monat, browser, seite_):
    pfad = seite_.format(**monat[1])
    for groesse, farben in ((HANDY, "light"), (RECHNER, "light"), (HANDY, "dark")):
        async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad=pfad) as s:
            await s.wait_for_selector(KARTEN + ", .woher")
            fehler = await s.evaluate("""() => {
              const f = [], de = document.documentElement;
              if (de.scrollWidth > de.clientWidth) f.push('seitwärts rollbar');
              for (const e of document.querySelectorAll('main a, main button')) {
                const r = e.getBoundingClientRect();
                if (r.width && r.height < 44) f.push('zu niedrig: ' + e.textContent.trim() + ' ' + r.height);
              }
              return f;
            }""")
            assert not fehler, (groesse, fehler)
            verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
            assert not verstoesse, (farben, verstoesse)


@pytest.mark.parametrize("browser", BROWSER)
async def test_beleg_eigene_nachricht_fehlender_absender_und_anderer_kanal(dienst, monat, browser):  # #50
    speicher, nummern = monat
    seite_termin = f"/#/termine/{nummern['werkstatt']}"
    speicher.db.execute("UPDATE nachrichten SET richtung = 'ausgehend' WHERE betreff = ?", (BETREFF,))
    async with seite(dienst, browser, angemeldet=True, pfad="/#/termine") as s:
        await s.wait_for_selector(KARTEN)
        assert "Vermutet · Mail von dir" in await s.locator(".terminkarte .stufe").nth(1).inner_text()
    speicher.db.execute("UPDATE nachrichten SET richtung = 'eingehend', absender_id = NULL WHERE betreff = ?", (BETREFF,))
    async with seite(dienst, browser, angemeldet=True, pfad=seite_termin) as s:
        woher = await (await s.wait_for_selector(".woher")).inner_text()
        assert "Claude denkt: gehört zur Mail vom 5.11." in woher
    speicher.db.execute("UPDATE konten SET kanal = 'whatsapp' WHERE id = (SELECT konto_id FROM nachrichten WHERE betreff = ? LIMIT 1)", (BETREFF,))
    async with seite(dienst, browser, angemeldet=True, pfad=seite_termin) as s:
        woher = await (await s.wait_for_selector(".woher")).inner_text()
        assert "gehört zur Nachricht vom 5.11." in woher and "Beleg · Nachricht vom 5.11." in woher


def test_beleg_texte_gibt_es_auf_englisch():  # #50
    from inbox import texte
    assert texte.text("en", "web.herkunft.zeile_vermutet", beleg="email from Jonas A.") == "Guessed · email from Jonas A."
    assert texte.text("en", "web.beleg.von", art="message", wer="Jonas A.") == "message from Jonas A."
    assert texte.text("en", "web.termin.satz_bestaetigt", wann="20/12", beleg="email from Jonas Albrecht").endswith("belongs to the email from Jonas Albrecht.")


@pytest.mark.parametrize("browser", BROWSER)
async def test_buchungslink_der_regel_mit_eigenem_satz(dienst, monat, browser):
    """#451: Jonas hat über den Buchungslink aus der Mail des Betreibers gebucht; die Regel vermutet die Herkunft, nicht Claude."""
    speicher, nummern = monat
    ich = {"art": "mail", "wert": beispiel.ICH_ARBEIT}
    jonas = {"art": "mail", "wert": beispiel.JONAS_MAIL, "name": "Jonas Albrecht"}
    gesendet = (date.today() - timedelta(days=4)).isoformat() + "T08:00:00+00:00"
    speicher.rohnachricht_aufnehmen(nummern["post"], {
        "kennung": "<buchung@buero-keller.example>", "unterhaltung": {"kennung": "buchung", "titel": "Intro", "art": "direkt"},
        "zeit": gesendet, "richtung": "ausgehend", "von": ich, "an": [jonas], "betreff": "Re: Intro Jonas und Robin",
        "text": "Lass uns gerne sprechen: https://calendar.app.google/AbCdEf12345"})
    termin = speicher.termin_aufnehmen(nummern["kalender"], dict(kennung="buchung-1@kalender.example", titel="25min mit Robin (Jonas Albrecht)",
                                                                  beginn=wann(2, "10:30"), ende=wann(2, "10:55"), veranstalter=ich, teilnehmer=[ich, jonas]))["termin"]
    async with seite(dienst, browser, angemeldet=True, pfad=f"/#/termine/{termin}") as s:
        await s.get_by_role("heading", level=1, name="25min mit Robin (Jonas Albrecht)").wait_for()
        woher = await s.locator(".woher").inner_text()
        tag = date.fromisoformat(gesendet[:10])
        assert t("web.herkunft.vermutet") in woher and "„Re: Intro Jonas und Robin“" in woher
        assert f"Vermutlich über deinen Buchungslink gebucht: Du hast ihn am {tag.day}.{tag.month}. geschickt." in woher
        assert "Claude denkt" not in woher and t("web.herkunft.unbekannt") not in woher
        await s.get_by_role("button", name=t("web.termin.ja")).click()
        await s.wait_for_selector(".woher-bestaetigt")
