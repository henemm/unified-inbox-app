"""Die Seite „Unterhaltung“ im echten Browser (docs/specs/fast/web-app-unterhaltung.md, AC-5 bis AC-12; „Ich warte auf
Antwort“ und „Erledigt, keine Antwort nötig“: docs/specs/fast/web-app-inbox-persoenlich.md, AC-7 und AC-8). Alle Daten sind erfunden."""
import copy
from datetime import date, timedelta

import pytest

import beispiel
from inbox import texte_de
from inbox.regeln import Fehler
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture

ZEILEN = "ul.eingang > li a.zeile"


@pytest.fixture
def monat(speicher):
    tag = date.today() - timedelta(days=27)
    return speicher, beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())


@pytest.fixture
def faden(monat):
    """Eine Mail-Unterhaltung mit eigenen und fremden Nachrichten, die Claude sehen darf: (Speicher, Unterhaltung, Nachrichten)."""
    speicher, _ = monat
    for u in speicher.unterhaltungen(art="direkt", kanal="mail", anzahl=100)["unterhaltungen"]:
        try:
            speicher.unterhaltung(u["id"], fuer_claude=True)
        except Fehler:
            continue
        n = speicher.nachrichten(u["id"])["nachrichten"]
        if {x["richtung"] for x in n} == {"eingehend", "ausgehend"}:
            return speicher, u, n
    raise AssertionError("keine passende Unterhaltung im Beispiel")


async def oeffnen(s, nummer: int):
    await s.goto(s.url.split("#")[0] + f"#/unterhaltung/{nummer}")
    await s.locator(".detail .nachricht").first.wait_for()


@pytest.mark.parametrize("browser", BROWSER)
async def test_zeile_oeffnet_die_unterhaltung(dienst, faden, browser):  # AC-5
    speicher, u, n = faden
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await s.wait_for_selector(ZEILEN)
        vertreter = speicher.verlauf_vertreter(u["id"])  # im Eingang steht je Verlauf eine Zeile (#382); sie öffnet die Seite des Verlaufs
        zeile = s.locator(f"li[data-unterhaltung='{vertreter}'] a.zeile").first
        await zeile.click()
        await s.locator(".detail .nachricht").first.wait_for()
        assert s.url.endswith(f"#/unterhaltung/{vertreter}")
        # Im Verlauf (#380) steht die Person als Überschrift, der Betreff über dem Mail-Faden.
        person = speicher.personenverlauf(u["id"])["person"]
        assert await s.locator(".detail h1").inner_text() == (person["name"] if person else u["titel"])
        assert u["titel"] in " ".join(await s.locator(".detail .nachricht .betreff").all_inner_texts())  # Betreff fett als erste Zeile (#527)
        ganzer = speicher.personenverlauf_nachrichten(u["id"], anzahl=30)["nachrichten"] if person else n
        assert await s.locator(".detail .nachricht").count() == len(ganzer)
        texte = await s.locator(".detail .nachricht").all_inner_texts()
        assert all(x["text"].strip().splitlines()[0][:30] in " ".join(texte) for x in n)
        # Am Handy steht die Unterhaltung allein; zurück führt in den Eingang.
        assert not await s.locator(".eingang-seite").is_visible()
        await s.get_by_role("link", name=t("web.nav.eingang"), exact=False).first.click()
        await s.wait_for_selector(ZEILEN)
        assert s.url.endswith("#/eingang")


@pytest.mark.parametrize("browser", BROWSER)
async def test_eigene_rechts_fremde_links_als_reiner_text(dienst, faden, browser):  # AC-6
    speicher, u, n = faden
    speicher.db.execute("UPDATE nachrichten SET text = ? WHERE id = ?", ("<img src=x onerror=alert(1)> Hallo <b>fett</b>", n[0]["id"]))
    anfragen = []
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        s.on("request", lambda r: anfragen.append(r.url))
        await oeffnen(s, u["id"])
        assert await s.locator(".detail img, .detail script, .detail .text b").count() == 0
        assert "<img src=x onerror=alert(1)> Hallo <b>fett</b>" in await s.locator(f'.detail .nachricht[data-id="{n[0]["id"]}"]').inner_text()
        boxen = {}
        for x in n:
            el = s.locator(f'.detail .nachricht[data-id="{x["id"]}"]')
            box = await el.bounding_box()
            klasse = await el.get_attribute("class")
            assert ("eigen" in klasse.split()) == (x["richtung"] == "ausgehend")
            boxen[x["richtung"]] = box
        assert boxen["ausgehend"]["x"] > boxen["eingehend"]["x"]
        fremd = [a for a in anfragen if not a.startswith(dienst[0])]
        assert not fremd, fremd


@pytest.mark.parametrize("browser", BROWSER)
async def test_einschaetzung_mit_beleg_und_stimmt_nicht(dienst, faden, browser):  # AC-7
    speicher, u, n = faden
    e = speicher.einordnung_setzen("einschaetzung", {"unterhaltung": u["id"]}, "wichtig", "Wartet auf eine Zusage.", [n[0]["id"]])
    speicher.einordnung_setzen("zusammenfassung", {"unterhaltung": u["id"]}, "", "Es geht um einen Termin.", [n[0]["id"]])
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await oeffnen(s, u["id"])
        karte = s.locator(".detail .einordnung").first
        await karte.wait_for()
        assert await s.locator(".detail .einordnung").count() == 2
        text = await karte.inner_text()
        assert t("web.unterhaltung.einschaetzung") in text and "Wartet auf eine Zusage." in text and t("web.einschaetzung.wichtig") in text
        assert t("web.unterhaltung.zusammenfassung") in await s.locator(".detail .einordnung").nth(1).inner_text()
        # Der Beleg führt zur Nachricht.
        await karte.locator("button.beleg").first.click()
        assert await s.evaluate("document.activeElement.dataset.id") == str(n[0]["id"])
        await karte.get_by_role("button", name=t("web.unterhaltung.stimmt_nicht")).click()
        await s.wait_for_function("() => document.querySelectorAll('.detail .einordnung').length === 1")
        assert t("web.unterhaltung.einschaetzung") not in await s.locator(".detail").inner_text()
        assert speicher.einordnungen(unterhaltung=u["id"], fuer_claude=True)[0]["art"] == "zusammenfassung"
        assert speicher.db.execute("SELECT stand FROM einordnungen WHERE id = ?", (e["id"],)).fetchone()[0] == "verworfen"
        await s.reload()
        await s.locator(".detail .nachricht").first.wait_for()
        assert await s.locator(".detail .einordnung").count() == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_weg_zur_original_app_nur_mit_sicherer_adresse(dienst, faden, browser):  # AC-8
    speicher, u, n = faden
    speicher.db.execute("UPDATE nachrichten SET adresse = ? WHERE id = ?", ("message://%3Cabc%40beispiel.example%3E", n[0]["id"]))
    speicher.db.execute("UPDATE nachrichten SET adresse = ? WHERE id = ?", ("javascript:alert(1)", n[-1]["id"]))
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await oeffnen(s, u["id"])
        await s.locator(f'.detail .kopf-zeile summary[aria-label="{t("web.unterhaltung.mehr")}"]').click()  # der Weg zum Original liegt hinter ⋯ im Kopf (#527)
        link = s.get_by_role("link", name=t("web.unterhaltung.original_mail"))
        assert await link.count() == 1
        assert await link.get_attribute("href") == "message://%3Cabc%40beispiel.example%3E"
        assert "noopener" in await link.get_attribute("rel")
    speicher.db.execute("UPDATE nachrichten SET adresse = 'javascript:alert(1)'")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await oeffnen(s, u["id"])
        assert await s.locator(".detail a.original").count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_anhang_wird_genannt_nicht_geoeffnet(dienst, monat, browser):  # AC-9
    speicher, _ = monat
    zeile = speicher.db.execute("SELECT n.unterhaltung_id, a.name FROM anhaenge a JOIN nachrichten n ON n.id = a.nachricht_id LIMIT 1").fetchone()
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await oeffnen(s, zeile[0])
        anhang = s.locator(".detail .anhang", has_text=zeile[1])
        assert await anhang.inner_text() == texte_de.TEXTE["web.unterhaltung.anhang"].replace("{name}", zeile[1])
        assert await s.locator(".detail .anhang a").count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_fruehere_nachrichten_in_abschnitten(dienst, faden, browser):  # AC-10
    speicher, u, n = faden
    basis = beispiel.daten()["nachrichten"][0]
    roh = copy.deepcopy(next(r for k, r in beispiel.daten()["nachrichten"] if r["kennung"] == speicher.db.execute(
        "SELECT quelle_kennung FROM nachrichten WHERE id = ?", (n[0]["id"],)).fetchone()[0]))
    konto = speicher.db.execute("SELECT konto_id FROM unterhaltungen WHERE id = ?", (u["id"],)).fetchone()[0]
    for i in range(40):
        neu = copy.deepcopy(roh)
        neu["kennung"] = f"<viele.{i}@beispiel.example>"
        neu["zeit"] = f"2026-01-{1 + i // 2:02d}T{8 + i % 2:02d}:00:00+01:00"
        neu["text"] = f"Zwischenstand {i}"
        speicher.rohnachricht_aufnehmen(konto, neu)
    assert basis
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await oeffnen(s, u["id"])
        erste = await s.locator(".detail .nachricht").count()
        assert 0 < erste < len(n) + 40
        # Das Neueste steht oben, die älteren hängen unten an („N ältere zeigen“, #527).
        zeiten = [await x.get_attribute("datetime") for x in await s.locator(".detail .nachricht time").all()]
        assert zeiten == sorted(zeiten, reverse=True)
        verlauf = speicher.personenverlauf(u["id"])
        gesamt = sum(x["anzahl"] for x in verlauf["unterhaltungen"]) if verlauf["person"] else len(n) + 40
        assert await s.locator(".detail .verlauf-titel").inner_text() == t("web.unterhaltung.titel_viele").replace("{n}", str(gesamt))
        knopf = s.get_by_role("button", name=t("web.unterhaltung.aeltere").replace("{n}", str(gesamt - erste)))
        assert await knopf.evaluate("(k) => k.compareDocumentPosition(document.querySelector('.detail .nachrichten')) & Node.DOCUMENT_POSITION_PRECEDING") > 0  # unter dem Verlauf
        await knopf.click()
        await s.wait_for_function("(n) => document.querySelectorAll('.detail .nachricht').length > n", arg=erste)
        zeiten = [await x.get_attribute("datetime") for x in await s.locator(".detail .nachricht time").all()]
        assert zeiten == sorted(zeiten, reverse=True)


@pytest.mark.parametrize("browser", BROWSER)
async def test_rechner_ansicht_geteilt_liste_bleibt(dienst, faden, browser):  # AC-11
    speicher, u, n = faden
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/eingang") as s:
        await s.wait_for_selector(ZEILEN)
        await s.get_by_role("button", name=t("web.eingang.filter")).click()  # #550: der Filter steht hinter dem Knopf
        kanal = s.get_by_label(t("web.eingang.alle_kanaele"))
        await kanal.select_option("mail")
        await s.wait_for_function("() => [...document.querySelectorAll('ul.eingang > li > a.zeile > .dienst')].every((k) => k.dataset.dienst === 'mail')")
        await s.locator(ZEILEN).first.click()
        await s.locator(".detail .nachricht").first.wait_for()
        assert await s.locator("ul.eingang").first.is_visible() and await s.locator(".detail").is_visible()
        # Die Liste wurde nicht neu aufgebaut: Der Filter steht noch.
        assert await kanal.input_value() == "mail"
        erster = await s.locator(".detail h1").inner_text()
        zeilen = await s.locator(ZEILEN).count()
        if zeilen > 1:
            await s.locator(ZEILEN).nth(1).click()
            await s.wait_for_function("(t) => document.querySelector('.detail h1')?.textContent !== t", arg=erster)
        assert await s.locator(ZEILEN + '[aria-current="true"]').count() == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_masse_in_der_unterhaltung(dienst, faden, browser):  # AC-12
    speicher, u, n = faden
    speicher.einordnung_setzen("einschaetzung", {"unterhaltung": u["id"]}, "wichtig", "Wartet auf eine Zusage.", [n[0]["id"]])
    speicher.db.execute("UPDATE nachrichten SET adresse = 'message://x' WHERE id = ?", (n[0]["id"],))
    for groesse in (HANDY, RECHNER):
        async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
            await oeffnen(s, u["id"])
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


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("farben", ["light", "dark"])
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_barrierefreiheit_in_der_unterhaltung(dienst, faden, browser, farben, groesse):  # AC-12
    speicher, u, n = faden
    speicher.einordnung_setzen("einschaetzung", {"unterhaltung": u["id"]}, "wichtig", "Wartet auf eine Zusage.", [n[0]["id"]])
    speicher.db.execute("UPDATE nachrichten SET adresse = 'message://x' WHERE id = ?", (n[0]["id"],))
    async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad="/#/eingang") as s:
        await oeffnen(s, u["id"])
        verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
        assert not verstoesse, (farben, verstoesse)


# ---- „Ich warte auf Antwort“ und „Erledigt, keine Antwort nötig“ (#87) ----------------------------------------------

def auswahl(speicher) -> tuple[dict, dict, dict]:
    """(direkt, letzte von mir), (direkt, letzte an mich und wartet auf mich), (Gruppe) aus dem Eingang."""
    liste = speicher.eingang(anzahl=200)["unterhaltungen"]
    aus = next(u for u in liste if u["art"] == "direkt" and u["letzte"]["richtung"] == "ausgehend")
    ein = next(u for u in liste if u["art"] == "direkt" and u["letzte"]["richtung"] == "eingehend" and u["wartet_auf_dich"])
    return aus, ein, next(u for u in liste if u["art"] == "gruppe")


async def frisch(s, nummer: int):
    """Die Unterhaltung nach einem echten Neuladen (sonst stünde kurz noch die vorige da)."""
    await s.goto(s.url.split("#")[0] + f"#/unterhaltung/{nummer}")
    await s.reload()
    await s.locator(".detail .nachricht").first.wait_for()


async def im_menue(s, name: str, warten: bool = True):
    """Der Knopf hinter ⋯ in der Leiste der Unterhaltung (#527): das Menü wird (wieder) geöffnet, bis er da ist."""
    knopf = s.get_by_role("button", name=name)
    for _ in range(30 if warten else 3):
        await s.locator(".detail .handgriffe details.mehr").evaluate_all("(a) => a.forEach((d) => { d.open = true; })")
        if await knopf.count():
            break
        await s.wait_for_timeout(100)
    return knopf


@pytest.mark.parametrize("browser", BROWSER)
async def test_ich_warte_auf_antwort(dienst, monat, browser):  # #87 AC-7
    speicher, _ = monat
    aus, ein, gruppe = auswahl(speicher)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await frisch(s, aus["id"])
        assert await (await im_menue(s, t("web.unterhaltung.abhaken"), False)).count() == 0
        await (await im_menue(s, t("web.unterhaltung.warten"))).click()
        await (await im_menue(s, t("web.unterhaltung.nicht_mehr_warten"))).wait_for()
        assert speicher.unterhaltung(aus["id"])["wartend"] is True
        assert await (await im_menue(s, t("web.unterhaltung.warten"), False)).count() == 0
        await (await im_menue(s, t("web.unterhaltung.nicht_mehr_warten"))).click()
        await (await im_menue(s, t("web.unterhaltung.warten"))).wait_for()
        assert speicher.unterhaltung(aus["id"])["wartend"] is False
        for andere in (ein, gruppe):
            await frisch(s, andere["id"])
            assert await (await im_menue(s, t("web.unterhaltung.warten"), False)).count() == 0
            assert await (await im_menue(s, t("web.unterhaltung.nicht_mehr_warten"), False)).count() == 0
        # Gruppe (docs/design.md, #715): Erledigt und Später stehen offen wie an jedem Eintrag; nur das Abhaken mit
        # „keine Antwort nötig“ (#87) bleibt den direkten Unterhaltungen vorbehalten.
        for art in ("erledigt", "spaeter"):
            assert await s.locator(f'.detail .handgriffe button[data-art="{art}"]').is_visible()
        assert await (await im_menue(s, t("web.unterhaltung.abhaken"), False)).count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_erledigt_keine_antwort_noetig(dienst, monat, browser):  # #87 AC-8
    speicher, _ = monat
    aus, ein, _ = auswahl(speicher)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await frisch(s, ein["id"])
        await (await im_menue(s, t("web.unterhaltung.abhaken"))).click()
        await (await im_menue(s, t("web.unterhaltung.wieder_offen"))).wait_for()
        assert speicher.unterhaltung(ein["id"])["erledigt"] is True
        eintrag = next(u for u in speicher.eingang(anzahl=200)["unterhaltungen"] if u["id"] == ein["id"])
        assert eintrag["wartet_auf_dich"] is False
        await (await im_menue(s, t("web.unterhaltung.wieder_offen"))).click()
        await (await im_menue(s, t("web.unterhaltung.abhaken"))).wait_for()
        assert speicher.unterhaltung(ein["id"])["erledigt"] is False
        await frisch(s, aus["id"])
        assert await (await im_menue(s, t("web.unterhaltung.abhaken"), False)).count() == 0
        assert await (await im_menue(s, t("web.unterhaltung.wieder_offen"), False)).count() == 0
