"""Handgriff „Später“ im Eingang (docs/specs/fast/handgriff-spaeter-eingang.md, #213, AC-1 bis AC-13) im echten Browser,
in Handy- und Rechnerbreite: Wischen nach links, Blatt mit festen Zeiten, Freitag ohne Antwort, eigene Zeit, Hinweis und
Rückgängig, Taste S, Leiste, Zeile „Später“ unter „Gesammelt“, Marke „wieder da“, Fehlerfall, Texte in Deutsch und Englisch.
Speicher und Dienst (#206) bleiben unverändert; die Tests nutzen POST /api/unterhaltungen/{id}/handgriff mit art "spaeter",
bis und ohne_antwort, den Abschnitt spaeter der Bereiche und spaeter.wieder_da. Alle Daten sind erfunden.

Die Uhr des Browsers steht fest (Playwright clock), und zwar einige Tage nach heute: So sind alle Zeitpunkte, die das Blatt
aus der Ortszeit des Geräts rechnet, auch für den Dienst (echte Uhr) in der Zukunft und höchstens ein Jahr voraus."""
import asyncio
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from inbox import texte
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import SAMMEL, eingang, hrefs, monat, name, warten_auf_hrefs  # noqa: F401 – monat ist eine Fixture
from test_oberflaeche_handgriffe import HINWEIS, meldung_mit_einem, mitschnitt, oeffnen, rueckgaengig, wischen, zeile
from test_oberflaeche_wichtig import knopf, knopf_texte, leiste, ziel

NEUE_TEXTE = {
    "web.handgriff.spaeter": ("Später", "Later"),
    "web.handgriff.hinweis_spaeter": ("Später · {name}, {wann}", "Later · {name}, {wann}"),
    "web.handgriff.taste_s": ("S – Später", "S – Later"),
    "web.spaeter.titel": ("Später · {name}", "Later · {name}"),
    "web.spaeter.heute_abend": ("Heute Abend 18:00", "This evening 18:00"),
    "web.spaeter.morgen_frueh": ("Morgen früh 8:00", "Tomorrow morning 8:00"),
    "web.spaeter.naechste_woche": ("Nächste Woche Montag 8:00", "Next week Monday 8:00"),
    "web.spaeter.ohne_antwort": ("Wenn bis Freitag keine Antwort kommt", "If no reply comes by Friday"),
    "web.spaeter.ohne_antwort_grund": ("nur wenn du auf Antwort wartest", "only when you are waiting for a reply"),
    "web.spaeter.eigene_zeit": ("Tag und Uhrzeit wählen …", "Choose day and time …"),
    "web.spaeter.feld": ("Tag und Uhrzeit", "Day and time"),
    "web.spaeter.legen": ("Später legen", "Snooze"),
    "web.spaeter.fehler_zeit": ("Bitte einen Zeitpunkt in der Zukunft wählen, höchstens ein Jahr voraus.",
                                "Please choose a time in the future, at most one year ahead."),
    "web.spaeter.heute": ("heute {zeit}", "today {zeit}"),
    "web.spaeter.morgen": ("morgen {zeit}", "tomorrow {zeit}"),
    "web.spaeter.am": ("{tag} {zeit}", "{tag} {zeit}"),
    "web.wochentag.mo": ("Mo", "Mon"),
    "web.wochentag.di": ("Di", "Tue"),
    "web.wochentag.mi": ("Mi", "Wed"),
    "web.wochentag.do": ("Do", "Thu"),
    "web.wochentag.fr": ("Fr", "Fri"),
    "web.wochentag.sa": ("Sa", "Sat"),
    "web.wochentag.so": ("So", "Sun"),
    "web.eingang.bereich_spaeter": ("Später", "Later"),
    "web.eingang.spaeter_zeile": ("Später · {name} · {wann}", "Later · {name} · {wann}"),
    "web.eingang.spaeter_eine": ("{name} · {wann}", "{name} · {wann}"),
    "web.eingang.marke_wieder_da": ("wieder da", "back"),
}
WOCHENTAGE = ("mo", "di", "mi", "do", "fr", "sa", "so")
WAHLEN = ("web.spaeter.heute_abend", "web.spaeter.morgen_frueh", "web.spaeter.naechste_woche", "web.spaeter.ohne_antwort",
          "web.spaeter.eigene_zeit")
LISTEN = ".bereiche > ul.eingang"
MO, MI, FR = 0, 2, 4


@pytest.fixture(autouse=True)
def frueher_aufgenommen(monat):
    """Die Beispielnachrichten kamen vor einer Stunde an: Sonst fiele ihre Ankunft in dieselbe Sekunde wie ein Später, und
    die Unterhaltung wäre sofort „wieder da“ (#206)."""
    speicher, _ = monat
    vorher = (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = ?", (vorher,))


# ---- Uhr und Zeitpunkte ----------------------------------------------------------------------------------------------

def naechster(wochentag: int, ab: int = 2) -> date:
    """Der nächste Tag mit diesem Wochentag, frühestens „ab“ Tage nach heute (damit alles für den Dienst Zukunft ist)."""
    tag = date.today() + timedelta(days=ab)
    return tag + timedelta(days=(wochentag - tag.weekday()) % 7)


def um(tag: date, stunde: int, minute: int = 0) -> datetime:
    """Ortszeit (ohne Zone) an einem Tag."""
    return datetime(tag.year, tag.month, tag.day, stunde, minute)


async def uhr(s, jetzt: datetime, neu_laden: bool = True):
    """Stellt die Uhr des Browsers fest auf „jetzt“ (Ortszeit); Zeitgeber laufen weiter.

    Lädt erst neu, wenn die Seite gestartet ist (#259, #263): Ein Neuladen mitten im Start bricht den Abruf der Geräte ab; die
    alte Seite hält das für „nicht angemeldet“ und schreibt #/anmelden in die Adresse, die neue landet dann auf #/heute
    statt im Eingang (Firefox, CI, belegt mit dem Verlauf der Adresse)."""
    await s.wait_for_selector("nav")
    await s.clock.set_fixed_time(jetzt.astimezone())
    if neu_laden:
        await s.reload()


def iso(wann: datetime) -> str:
    """Ein Zeitpunkt mit Zeitzone für den Speicher (Ortszeit des Testrechners wie die des Browsers)."""
    return wann.astimezone().isoformat()


def utc(wann: datetime) -> str:
    return wann.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def wann_text(jetzt: datetime, bis: datetime, sprache: str = "de") -> str:
    """„heute 18:00“, „morgen 8:00“, „Mo 8:00“ (innerhalb einer Woche) in der Sprache der Seite."""
    zeit = f"{bis.hour}:{bis.minute:02d}"
    tage = (bis.date() - jetzt.date()).days
    if tage == 0:
        return texte.text(sprache, "web.spaeter.heute", zeit=zeit)
    if tage == 1:
        return texte.text(sprache, "web.spaeter.morgen", zeit=zeit)
    assert 1 < tage < 7, (jetzt, bis)
    return texte.text(sprache, "web.spaeter.am", tag=t("web.wochentag." + WOCHENTAGE[bis.weekday()], sprache), zeit=zeit)


async def bis_pruefen(s, bis: str, soll: datetime):
    """bis steht in der Ortszeit des Geräts mit Zeitzonenangabe und meint „soll“."""
    assert isinstance(bis, str) and re.search(r"(Z|[+-]\d\d:\d\d)$", bis), bis
    ist = datetime.fromisoformat(bis)
    versatz = await s.evaluate("([j, m, d, h, mi]) => -new Date(j, m - 1, d, h, mi).getTimezoneOffset()",
                               [soll.year, soll.month, soll.day, soll.hour, soll.minute])
    assert ist.replace(tzinfo=None, second=0, microsecond=0) == soll, (bis, soll)
    assert ist.utcoffset() == timedelta(minutes=versatz), (bis, versatz)


# ---- Blatt, Wahl und Anfragen ----------------------------------------------------------------------------------------

def blatt(s, u, sprache: str = "de"):
    return s.get_by_role("dialog", name=texte.text(sprache, "web.spaeter.titel", name=name(u)))


def wahl(b, schluessel: str, sprache: str = "de"):
    return b.get_by_role("button", name=re.compile("^" + re.escape(t(schluessel, sprache))))


def spaeter_koerper(anfragen) -> list[dict]:
    return [json.loads(k) for p, k in anfragen if p.endswith("/handgriff") and json.loads(k)["art"] == "spaeter"]


def hinweis_spaeter(u, wann: str, sprache: str = "de") -> str:
    return texte.text(sprache, "web.handgriff.hinweis_spaeter", name=name(u), wann=wann)


async def wischen_links(s, u, weite: int = 160):
    """Wischt eine Zeile nach links, wie ein Finger (Pointer-Ereignisse vom Typ touch), vom rechten Rand aus."""
    a = zeile(s, u).locator("a.zeile")
    box = await a.bounding_box()
    await a.evaluate("""(a, [x, y, dx]) => {
      const p = (typ, px) => a.dispatchEvent(new PointerEvent(typ, { bubbles: true, cancelable: true, pointerId: 8,
        pointerType: 'touch', isPrimary: true, clientX: px, clientY: y }));
      p('pointerdown', x);
      for (let i = 1; i <= 4; i++) p('pointermove', x - dx * i / 4);
      p('pointerup', x - dx);
    }""", [box["x"] + box["width"] - 20, box["y"] + box["height"] / 2, weite])


async def blatt_aus_der_zeile(s, u, groesse, sprache: str = "de"):
    """Öffnet das Blatt an einer Zeile des Eingangs: am Handy per Wischen nach links, am Rechner mit der Taste S."""
    if groesse is HANDY:
        await wischen_links(s, u)
    else:
        await zeile(s, u).locator("a.zeile").focus()
        await s.keyboard.press("s")
    b = blatt(s, u, sprache)
    await b.wait_for()
    return b


async def blatt_aus_der_leiste(s, u):
    await oeffnen(s, u["id"])
    await knopf(s, "web.handgriff.spaeter").click()
    b = blatt(s, u)
    await b.wait_for()
    return b


async def fokus_text(s) -> str:
    return await s.evaluate("document.activeElement?.textContent.trim() ?? ''")


async def hinweis_leer(s):
    await s.wait_for_function("(sel) => !document.querySelector(sel).textContent.trim()", arg=HINWEIS)


def ausgehend(speicher) -> dict:
    """Eine persönliche Direktunterhaltung mit einem Gegenüber, deren letzte Nachricht von mir ist (ich warte auf Antwort)."""
    for u in speicher.bereiche(anzahl=200)["persoenlich_neu"]["unterhaltungen"]:
        if u["art"] == "direkt" and u["letzte"]["richtung"] == "ausgehend" and len([b for b in u["beteiligte"] if not b["eigen"]]) == 1:
            return u
    pytest.fail("Der Beispielmonat hat keine Unterhaltung mit ausgehender letzter Nachricht")


def wieder_da(speicher, u):
    """Stellt eine Unterhaltung zurück und lässt die Zeit ablaufen: Sie ist wieder da (#206, ohne Zeitgeber)."""
    h = speicher.handgriff("spaeter", u["id"], bis=iso(datetime.now() + timedelta(days=2)))
    speicher.db.execute("UPDATE handgriffe SET bis = ? WHERE id = ?", (utc(datetime.now() - timedelta(minutes=1)), h["id"]))
    assert speicher.unterhaltung(u["id"])["spaeter"]["wieder_da"] is True


def marke(ort):
    """In der Liste das Zeichen des Bereichs (#550), in der Leiste der Unterhaltung weiter das Wort."""
    return ort.locator('.bereich[data-bereich="wieder_da"], .marke-wieder-da')


async def am_ort(s, u, text: str):
    """Wartet, bis „text“ am Ort steht: im offenen Blatt, an der Zeile der Unterhaltung oder in der Leiste."""
    await s.wait_for_function("""([id, text]) => [...document.querySelectorAll('dialog[open]'),
        document.querySelector('.bereiche li[data-unterhaltung="' + id + '"]'), document.querySelector('.detail .handgriffe')]
      .some((o) => o && o.textContent.includes(text))""", arg=[str(u["id"]), text])


# ---- AC-1: Wischen nach links öffnet das Blatt --------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_wischen_links_oeffnet_das_blatt(dienst, monat, browser):  # AC-1, AC-7 (Esc ohne Aufruf)
    speicher, _ = monat
    u = ziel(speicher)
    jetzt = um(naechster(MI), 10)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await uhr(s, jetzt)
        anfragen = mitschnitt(s)
        await eingang(s)
        await wischen_links(s, u, weite=30)  # zu kurz: nichts passiert
        await s.wait_for_timeout(300)
        assert await blatt(s, u).count() == 0 and not anfragen and await zeile(s, u).is_visible()
        # Nach rechts bleibt Erledigt, ohne Blatt.
        await wischen(s, u)
        await s.locator(HINWEIS).get_by_text(texte.text("de", "web.handgriff.hinweis_erledigt", name=name(u))).wait_for()
        assert await blatt(s, u).count() == 0
        assert [json.loads(k)["art"] for _, k in anfragen] == ["erledigt"]
        await rueckgaengig(s).click()
        await zeile(s, u).wait_for(state="visible")
        await hinweis_leer(s)
        # Nach links, weit genug: das Blatt „Später · <Name>“ mit allen Wahlmöglichkeiten in dieser Reihenfolge.
        b = await blatt_aus_der_zeile(s, u, HANDY)
        inhalt = await b.inner_text()
        stellen = [inhalt.find(t(x)) for x in WAHLEN]
        assert all(x >= 0 for x in stellen) and stellen == sorted(stellen), inhalt
        for x in WAHLEN:
            assert await wahl(b, x).count() == 1, x
        await s.keyboard.press("Escape")
        await b.wait_for(state="hidden")
        assert spaeter_koerper(anfragen) == [] and speicher.unterhaltung(u["id"])["spaeter"] is None


# ---- AC-2, AC-6: feste Zeiten, Hinweis, Rückgängig ----------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_feste_zeiten_mit_hinweis_und_rueckgaengig(dienst, monat, browser, groesse):  # AC-2, AC-3, AC-6, AC-9
    speicher, _ = monat
    u = ziel(speicher)
    tag = naechster(MI)
    jetzt = um(tag, 10)
    faelle = (("web.spaeter.heute_abend", um(tag, 18)), ("web.spaeter.morgen_frueh", um(tag + timedelta(days=1), 8)),
              ("web.spaeter.naechste_woche", um(tag + timedelta(days=5), 8)))
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        await uhr(s, jetzt)
        anfragen = mitschnitt(s)
        await eingang(s)
        vorher = await hrefs(s, LISTEN)
        assert f"#/unterhaltung/{u['id']}" in vorher
        for nummer, (schluessel, soll) in enumerate(faelle):
            b = await blatt_aus_der_zeile(s, u, groesse)
            await wahl(b, schluessel).click()  # die Wahl führt sofort aus, kein Zwischenknopf
            await s.locator(HINWEIS).get_by_text(hinweis_spaeter(u, wann_text(jetzt, soll))).wait_for()
            assert await rueckgaengig(s).is_visible()
            await b.wait_for(state="hidden")
            koerper = spaeter_koerper(anfragen)
            assert len(koerper) == nummer + 1, koerper  # genau ein Aufruf je Wahl
            assert [p for p, _ in anfragen if p.endswith("/handgriff")][-1] == f"/api/unterhaltungen/{u['id']}/handgriff"
            await bis_pruefen(s, koerper[-1]["bis"], soll)
            assert not koerper[-1].get("ohne_antwort")
            assert speicher.unterhaltung(u["id"])["spaeter"]["bis"] == utc(soll)
            await zeile(s, u).wait_for(state="hidden")  # aus ihrem Bereich verschwunden …
            await s.locator(SAMMEL + '[data-bereich="spaeter"]').wait_for()  # … und unter „Gesammelt“ als „Später“
            if groesse is HANDY:
                await rueckgaengig(s).click()
            else:
                await s.keyboard.press("z")
            await warten_auf_hrefs(s, vorher)  # wieder an ihrem Platz
            await hinweis_leer(s)
            letzter = speicher.handgriffe(art="spaeter", zurueckgenommene=True)["handgriffe"][0]
            assert anfragen[-1][0] == f"/api/handgriffe/{letzter['id']}/zurueck"
            assert speicher.unterhaltung(u["id"])["spaeter"] is None
            assert await s.locator(SAMMEL + '[data-bereich="spaeter"]').count() == 0


@pytest.mark.parametrize("browser", ["chromium"])
async def test_hinweis_spaeter_verschwindet_nach_acht_sekunden(dienst, monat, browser):  # AC-6
    speicher, _ = monat
    u = ziel(speicher)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        anfragen = mitschnitt(s)
        await eingang(s)
        b = await blatt_aus_der_zeile(s, u, HANDY)
        await wahl(b, "web.spaeter.morgen_frueh").click()
        await rueckgaengig(s).wait_for()
        beginn = time.monotonic()
        await s.wait_for_function("(sel) => !document.querySelector(sel).textContent.trim()", arg=HINWEIS, timeout=12000)
        assert 7.0 < time.monotonic() - beginn < 11
        await s.keyboard.press("z")  # nach Ablauf wirkt auch Z nicht mehr
        await s.wait_for_timeout(300)
        assert [p for p, _ in anfragen if p.endswith("/zurueck")] == []
        assert speicher.unterhaltung(u["id"])["spaeter"] is not None


# ---- AC-3: „Heute Abend“ entfällt ab 18:00, „Nächste Woche“ nie heute ----------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_heute_abend_entfaellt_ab_18_uhr(dienst, monat, browser):  # AC-3, AC-7 (Fokus auf der ersten Wahl)
    speicher, _ = monat
    u = ziel(speicher)
    mittwoch, montag = naechster(MI), naechster(MO)
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/eingang") as s:
        await uhr(s, um(mittwoch, 17, 59))
        anfragen = mitschnitt(s)
        await eingang(s)
        b = await blatt_aus_der_zeile(s, u, RECHNER)
        assert await wahl(b, "web.spaeter.heute_abend").count() == 1
        assert (await fokus_text(s)).startswith(t("web.spaeter.heute_abend"))
        await s.keyboard.press("Escape")
        await b.wait_for(state="hidden")
        # Ab 18:00 fehlt „Heute Abend“; die erste Wahl ist dann „Morgen früh“.
        await uhr(s, um(mittwoch, 18), neu_laden=False)
        b = await blatt_aus_der_zeile(s, u, RECHNER)
        assert await wahl(b, "web.spaeter.heute_abend").count() == 0
        assert t("web.spaeter.heute_abend") not in await b.inner_text()
        assert (await fokus_text(s)).startswith(t("web.spaeter.morgen_frueh"))
        await wahl(b, "web.spaeter.naechste_woche").click()
        await rueckgaengig(s).wait_for()
        await bis_pruefen(s, spaeter_koerper(anfragen)[-1]["bis"], um(mittwoch + timedelta(days=5), 8))
        await s.keyboard.press("z")
        await hinweis_leer(s)
        await zeile(s, u).wait_for(state="visible")
        # Am Montag früh meint „Nächste Woche“ den Montag darauf, nie heute; „Morgen früh“ den Dienstag.
        await uhr(s, um(montag, 7), neu_laden=False)
        for schluessel, soll in (("web.spaeter.naechste_woche", um(montag + timedelta(days=7), 8)),
                                 ("web.spaeter.morgen_frueh", um(montag + timedelta(days=1), 8))):
            b = await blatt_aus_der_zeile(s, u, RECHNER)
            await wahl(b, schluessel).click()
            await rueckgaengig(s).wait_for()
            await bis_pruefen(s, spaeter_koerper(anfragen)[-1]["bis"], soll)
            await s.keyboard.press("z")
            await hinweis_leer(s)
            await zeile(s, u).wait_for(state="visible")
        assert len(spaeter_koerper(anfragen)) == 3


# ---- AC-4: Wenn bis Freitag keine Antwort kommt -----------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_freitag_ohne_antwort(dienst, monat, browser, groesse):  # AC-4, AC-8
    speicher, _ = monat
    meins, wartet = ausgehend(speicher), ziel(speicher)
    mittwoch, freitag = naechster(MI), naechster(FR)
    faelle = ((um(mittwoch, 10), um(mittwoch + timedelta(days=2), 8)),  # der nächste Freitag
              (um(freitag, 7), um(freitag, 8)),  # heute ist Freitag vor 8:00: dieser
              (um(freitag, 9), um(freitag + timedelta(days=7), 8)))  # Freitag nach 8:00: der nächste
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        anfragen = mitschnitt(s)
        for nummer, (jetzt, soll) in enumerate(faelle):
            await uhr(s, jetzt, neu_laden=nummer == 0)
            b = await blatt_aus_der_leiste(s, meins)
            freitags = wahl(b, "web.spaeter.ohne_antwort")
            assert await freitags.is_enabled()
            await freitags.click()
            await rueckgaengig(s).wait_for()
            koerper = spaeter_koerper(anfragen)
            assert len(koerper) == nummer + 1 and koerper[-1]["ohne_antwort"] is True, koerper
            await bis_pruefen(s, koerper[-1]["bis"], soll)
            if (soll.date() - jetzt.date()).days < 7:
                await s.locator(HINWEIS).get_by_text(hinweis_spaeter(meins, wann_text(jetzt, soll))).wait_for()
            assert speicher.unterhaltung(meins["id"])["spaeter"]["ohne_antwort"] is True
            await rueckgaengig(s).click()
            await hinweis_leer(s)
            assert speicher.unterhaltung(meins["id"])["spaeter"] is None
        # Die letzte Nachricht ist nicht von mir: nicht wählbar, mit Grund.
        b = await blatt_aus_der_leiste(s, wartet)
        freitags = wahl(b, "web.spaeter.ohne_antwort")
        assert await freitags.count() == 1 and await freitags.is_disabled()
        assert t("web.spaeter.ohne_antwort_grund") in await b.inner_text()
        await freitags.click(force=True)
        await s.wait_for_timeout(300)
        assert len(spaeter_koerper(anfragen)) == len(faelle) and await b.is_visible()
        await s.keyboard.press("Escape")
        await b.wait_for(state="hidden")
        assert speicher.unterhaltung(wartet["id"])["spaeter"] is None


# ---- AC-5: Tag und Uhrzeit selbst wählen --------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_eigene_zeit_mit_fehlerfaellen(dienst, monat, browser, groesse):  # AC-5
    speicher, _ = monat
    u = ziel(speicher)
    tag = naechster(MI)
    jetzt, soll = um(tag, 10), um(tag + timedelta(days=3), 9, 30)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        await uhr(s, jetzt)
        anfragen = mitschnitt(s)
        b = await blatt_aus_der_leiste(s, u)
        await wahl(b, "web.spaeter.eigene_zeit").click()
        feld = b.get_by_label(t("web.spaeter.feld"))
        await feld.wait_for()
        legen = b.get_by_role("button", name=t("web.spaeter.legen"), exact=True)
        # Leer, in der Vergangenheit (nach der Uhr des Geräts) und über ein Jahr voraus: kein Aufruf, Fehler im Blatt.
        for eingabe in ("", (jetzt - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"),
                        (jetzt + timedelta(days=400)).strftime("%Y-%m-%dT%H:%M")):
            await feld.fill(eingabe)
            await legen.click()
            await b.get_by_text(t("web.spaeter.fehler_zeit")).wait_for()
            assert await b.is_visible() and spaeter_koerper(anfragen) == [], eingabe
        await feld.fill(soll.strftime("%Y-%m-%dT%H:%M"))
        await legen.click()
        await s.locator(HINWEIS).get_by_text(hinweis_spaeter(u, wann_text(jetzt, soll))).wait_for()
        await b.wait_for(state="hidden")
        koerper = spaeter_koerper(anfragen)
        assert len(koerper) == 1 and not koerper[0].get("ohne_antwort")
        await bis_pruefen(s, koerper[0]["bis"], soll)
        assert speicher.unterhaltung(u["id"])["spaeter"]["bis"] == utc(soll)


# ---- AC-7: Taste S und Bedienung per Tastatur ---------------------------------------------------------------------------

async def aktive_zeile(s) -> str:
    return await s.evaluate("document.activeElement.closest('li[data-unterhaltung]')?.dataset.unterhaltung ?? ''")


@pytest.mark.parametrize("browser", BROWSER)
async def test_taste_s_und_blatt_per_tastatur(dienst, monat, browser):  # AC-7, AC-6 (Taste Z)
    speicher, _ = monat
    u = ziel(speicher)
    tag = naechster(MI)
    jetzt = um(tag, 10)
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/eingang") as s:
        await uhr(s, jetzt)
        anfragen = mitschnitt(s)
        await eingang(s)
        vorher = await hrefs(s, LISTEN)
        b = await blatt_aus_der_zeile(s, u, RECHNER)
        # Fokus auf der ersten Wahl, Pfeiltasten und Tab wandern durch die Wahlen.
        assert (await fokus_text(s)).startswith(t("web.spaeter.heute_abend"))
        await s.keyboard.press("ArrowDown")
        assert (await fokus_text(s)).startswith(t("web.spaeter.morgen_frueh"))
        await s.keyboard.press("ArrowUp")
        assert (await fokus_text(s)).startswith(t("web.spaeter.heute_abend"))
        await s.keyboard.press("Tab")
        assert (await fokus_text(s)).startswith(t("web.spaeter.morgen_frueh"))
        # Esc schließt ohne Aufruf, der Fokus kehrt zur Zeile zurück.
        await s.keyboard.press("Escape")
        await b.wait_for(state="hidden")
        assert spaeter_koerper(anfragen) == [] and await aktive_zeile(s) == str(u["id"])
        # Die Eingabetaste wählt.
        await s.keyboard.press("s")
        await b.wait_for()
        await s.keyboard.press("ArrowDown")
        await s.keyboard.press("ArrowDown")
        assert (await fokus_text(s)).startswith(t("web.spaeter.naechste_woche"))
        await s.keyboard.press("Enter")
        soll = um(tag + timedelta(days=5), 8)
        await s.locator(HINWEIS).get_by_text(hinweis_spaeter(u, wann_text(jetzt, soll))).wait_for()
        assert len(spaeter_koerper(anfragen)) == 1
        await bis_pruefen(s, spaeter_koerper(anfragen)[0]["bis"], soll)
        await s.keyboard.press("z")
        await warten_auf_hrefs(s, vorher)
        assert speicher.unterhaltung(u["id"])["spaeter"] is None
        # Nicht in Eingabefeldern und nicht bei offenem Dialog.
        await s.evaluate("() => { document.querySelector('.eingang-seite .filter').hidden = false; }")  # #550: der Filter steht hinter dem Knopf
        kanaele = s.get_by_label(t("web.eingang.alle_kanaele"))
        await kanaele.focus()
        await s.keyboard.press("s")  # wählt im Feld höchstens einen Kanal mit S, öffnet aber kein Blatt
        await s.wait_for_timeout(300)
        assert await s.get_by_role("dialog").count() == 0
        await kanaele.select_option(index=0)
        await zeile(s, u).locator("a.zeile").focus()
        await s.keyboard.press("?")
        hilfe = s.get_by_role("dialog", name=t("web.handgriff.tasten"))
        await hilfe.wait_for()
        assert t("web.handgriff.taste_s") in await hilfe.inner_text()  # die Hilfe nennt „S – Später“
        await s.keyboard.press("s")
        await s.wait_for_timeout(300)
        assert await blatt(s, u).count() == 0
        await s.keyboard.press("Escape")
        await hilfe.wait_for(state="hidden")
        assert len(spaeter_koerper(anfragen)) == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_taste_s_auf_die_offene_unterhaltung(dienst, monat, browser):  # AC-7 (am Handy ohne Liste)
    speicher, _ = monat
    u = ziel(speicher)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        anfragen = mitschnitt(s)
        await oeffnen(s, u["id"])
        await s.keyboard.press("s")
        b = blatt(s, u)
        await b.wait_for()
        await wahl(b, "web.spaeter.morgen_frueh").click()
        await rueckgaengig(s).wait_for()
        assert [p for p, _ in anfragen] == [f"/api/unterhaltungen/{u['id']}/handgriff"] and len(spaeter_koerper(anfragen)) == 1
        await s.keyboard.press("z")
        await hinweis_leer(s)
        assert speicher.unterhaltung(u["id"])["spaeter"] is None


# ---- AC-8: Leiste der Unterhaltung --------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_leiste_mit_spaeter(dienst, monat, browser, groesse):  # AC-8
    speicher, _ = monat
    u, meldung = ziel(speicher), meldung_mit_einem(speicher)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        anfragen = mitschnitt(s)
        await oeffnen(s, meldung["id"])
        await knopf(s, "web.handgriff.erledigt").wait_for()
        assert await knopf_texte(s) == [t("web.handgriff.erledigt"), t("web.handgriff.spaeter"), t("web.handgriff.wichtig"),
                                        t("web.handgriff.doch_persoenlich")]
        await oeffnen(s, u["id"])
        await knopf(s, "web.handgriff.erledigt").wait_for()
        assert await knopf_texte(s) == [t("web.handgriff.erledigt"), t("web.handgriff.spaeter"), t("web.handgriff.wichtig"),
                                        t("web.handgriff.nicht_persoenlich")]
        await knopf(s, "web.handgriff.spaeter").click()
        b = blatt(s, u)
        await b.wait_for()
        await wahl(b, "web.spaeter.morgen_frueh").click()
        await rueckgaengig(s).wait_for()
        assert t("web.handgriff.hinweis_spaeter").split("{")[0] in await s.locator(HINWEIS).inner_text()
        await b.wait_for(state="hidden")
        assert [p for p, _ in anfragen] == [f"/api/unterhaltungen/{u['id']}/handgriff"]
        assert speicher.unterhaltung(u["id"])["spaeter"] is not None
        await knopf(s, "web.handgriff.spaeter").wait_for()  # der neue Stand der Leiste
        await rueckgaengig(s).click()
        await hinweis_leer(s)
        assert speicher.unterhaltung(u["id"])["spaeter"] is None


# ---- AC-9: Zeile „Später“ unter „Gesammelt“ -----------------------------------------------------------------------------

async def sammel_stand(s) -> list[tuple[str, str]]:
    return [(await k.get_attribute("data-bereich"), (await k.inner_text()).strip()) for k in await s.locator(SAMMEL).all()]


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_zeile_spaeter_unter_gesammelt(dienst, monat, browser, groesse):  # AC-9
    speicher, _ = monat
    a = ziel(speicher)
    b = next(x for x in speicher.bereiche(anzahl=20)["wartet"]["unterhaltungen"] if x["id"] != a["id"] and name(x) != name(a))
    tag = naechster(MI)
    jetzt = um(tag, 10)
    frueh, spaet = um(tag, 18), um(tag + timedelta(days=1), 8)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        await uhr(s, jetzt)
        await eingang(s)
        ohne = await sammel_stand(s)
        assert ohne == []  # ohne Zurückgestellte keine Zeile „Später“, und Automatisches steht nicht mehr gesammelt darunter (#716)
        # Genau eine: „<Name> · <wann>“ und die Zahl 1.
        speicher.handgriff("spaeter", a["id"], bis=iso(spaet))
        await s.reload()
        await eingang(s)
        zeile_spaeter = s.locator(SAMMEL + '[data-bereich="spaeter"]')
        await zeile_spaeter.wait_for()
        text = await zeile_spaeter.inner_text()
        assert t("web.eingang.bereich_spaeter") in text
        assert texte.text("de", "web.eingang.spaeter_eine", name=name(a), wann=wann_text(jetzt, spaet)) in text, text
        assert (await zeile_spaeter.locator(".anzahl").inner_text()).strip() == "1"
        assert [x for x in await sammel_stand(s) if x[0] != "spaeter"] == ohne  # sonst kommt keine Zeile dazu
        assert f"#/unterhaltung/{a['id']}" not in await hrefs(s, LISTEN)
        # Zwei: die Namen und die Zahl 2; der Bereich zeigt sie nach Zeit aufsteigend.
        speicher.handgriff("spaeter", b["id"], bis=iso(frueh))
        await s.reload()
        await eingang(s)
        await zeile_spaeter.wait_for()
        text = await zeile_spaeter.inner_text()
        assert name(a) in text and name(b) in text, text
        assert (await zeile_spaeter.locator(".anzahl").inner_text()).strip() == "2"
        assert [x for x in await sammel_stand(s) if x[0] != "spaeter"] == ohne
        await zeile_spaeter.click()
        titel = s.locator(".bereiche h2.bereich-titel")
        await titel.wait_for()
        assert await titel.inner_text() == t("web.eingang.bereich_spaeter")
        assert await hrefs(s, LISTEN) == [f"#/unterhaltung/{b['id']}", f"#/unterhaltung/{a['id']}"]
        for u, bis in ((b, frueh), (a, spaet)):
            soll = texte.text("de", "web.eingang.spaeter_zeile", name=name(u), wann=wann_text(jetzt, bis))
            assert soll in await zeile(s, u).inner_text(), soll


# ---- AC-10: Rückkehr mit der Marke „wieder da“ --------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_rueckkehr_mit_marke_wieder_da(dienst, monat, browser, groesse):  # AC-10
    speicher, _ = monat
    u = ziel(speicher)
    wieder_da(speicher, u)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        # Zurück an ihrem Platz in „Wartet auf dich“, mit der Marke als Wort; keine Zeile „Später“.
        assert f"#/unterhaltung/{u['id']}" in await hrefs(s, LISTEN + ":nth-of-type(1)")
        await marke(zeile(s, u)).wait_for()
        assert await marke(zeile(s, u)).is_visible()
        assert await s.locator(SAMMEL + '[data-bereich="spaeter"]').count() == 0
        assert await marke(s.locator(".bereiche li[data-unterhaltung]")).count() == 1  # nur an dieser Zeile
        # Der nächste Handgriff an ihr (W in der Liste) nimmt die Marke weg.
        await zeile(s, u).locator("a.zeile").focus()
        await s.keyboard.press("w")
        await rueckgaengig(s).wait_for()
        await s.wait_for_function("([id, wort]) => { const li = document.querySelector("
                                  "'.bereiche li[data-unterhaltung=\"' + id + '\"]'); return li && !li.querySelector('.bereich[data-bereich=wieder_da]'); }",
                                  arg=[str(u["id"]), t("web.eingang.marke_wieder_da")])
        assert speicher.unterhaltung(u["id"])["spaeter"] is None
        # In der Leiste der Unterhaltung: Marke, nach dem nächsten Handgriff (Erledigt) weg.
        wieder_da(speicher, u)
        await oeffnen(s, u["id"])
        await marke(leiste(s)).wait_for()
        assert await marke(leiste(s)).is_visible()
        await knopf(s, "web.handgriff.erledigt").click()
        await rueckgaengig(s).wait_for()
        await marke(leiste(s)).wait_for(state="detached")
        assert speicher.unterhaltung(u["id"])["spaeter"] is None


# ---- AC-11: Fehler am Ort, kein Hinweis -------------------------------------------------------------------------------

def antwort_400(schluessel: str):
    meldung = texte.text("de", "fehler." + schluessel)
    return meldung, lambda r: r.fulfill(status=400, content_type="application/json",
                                        body=json.dumps({"fehler": schluessel, "meldung": meldung}))


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_fehler_bei_spaeter_bleibt_am_ort(dienst, monat, browser, groesse):  # AC-11
    speicher, _ = monat
    u, meins = ziel(speicher), ausgehend(speicher)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang", worker=False) as s:
        await eingang(s)
        vorher = await hrefs(s, LISTEN)
        # 4xx (handgriff_bis): die Meldung des Dienstes am Ort, die Zeile bleibt, kein Rückgängig.
        meldung, antwort = antwort_400("handgriff_bis")
        await s.route("**/api/unterhaltungen/*/handgriff", antwort)
        b = await blatt_aus_der_zeile(s, u, groesse)
        await wahl(b, "web.spaeter.morgen_frueh").click()
        await am_ort(s, u, meldung)
        assert await rueckgaengig(s).count() == 0 and not (await s.locator(HINWEIS).inner_text()).strip()
        if await b.count():
            await s.keyboard.press("Escape")
            await b.wait_for(state="hidden")
        assert await hrefs(s, LISTEN) == vorher and await zeile(s, u).is_visible()
        # Netz weg: die allgemeine Fehlermeldung am Ort.
        await s.unroute("**/api/unterhaltungen/*/handgriff")
        await s.route("**/api/unterhaltungen/*/handgriff", lambda r: r.abort())
        b = await blatt_aus_der_zeile(s, u, groesse)
        await wahl(b, "web.spaeter.morgen_frueh").click()
        await am_ort(s, u, t("web.fehler"))
        assert await rueckgaengig(s).count() == 0
        if await b.count():
            await s.keyboard.press("Escape")
            await b.wait_for(state="hidden")
        assert await hrefs(s, LISTEN) == vorher
        # 4xx (handgriff_ohne_antwort) aus der Leiste: Meldung im Blatt oder in der Leiste, kein Rückgängig.
        await s.unroute("**/api/unterhaltungen/*/handgriff")
        meldung, antwort = antwort_400("handgriff_ohne_antwort")
        await s.route("**/api/unterhaltungen/*/handgriff", antwort)
        b = await blatt_aus_der_leiste(s, meins)
        await wahl(b, "web.spaeter.ohne_antwort").click()
        await am_ort(s, meins, meldung)
        assert await rueckgaengig(s).count() == 0
        assert speicher.unterhaltung(u["id"])["spaeter"] is None and speicher.unterhaltung(meins["id"])["spaeter"] is None
        assert speicher.handgriffe(art="spaeter", zurueckgenommene=True)["handgriffe"] == []


# ---- AC-12: hell und dunkel lesbar, Texte nur im Katalog, Deutsch und Englisch ----------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
@pytest.mark.parametrize("farben", ["light", "dark"])
async def test_blatt_und_marke_hell_und_dunkel(dienst, monat, browser, groesse, farben):  # AC-12
    speicher, _ = monat
    u = ziel(speicher)
    andere = next(x for x in speicher.bereiche(anzahl=20)["wartet"]["unterhaltungen"] if x["id"] != u["id"])
    wieder_da(speicher, u)
    async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad="/#/eingang") as s:
        await eingang(s)
        await marke(zeile(s, u)).wait_for()
        verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
        assert not verstoesse, ("Marke", verstoesse)
        b = await blatt_aus_der_zeile(s, andere, groesse)
        await wahl(b, "web.spaeter.eigene_zeit").click()
        await b.get_by_label(t("web.spaeter.feld")).wait_for()
        verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
        assert not verstoesse, ("Blatt", verstoesse)


async def englisch(route):
    await route.continue_(headers={**await route.request.all_headers(), "accept-language": "en-US,en;q=0.9"})


@pytest.mark.parametrize("browser", BROWSER)
async def test_blatt_und_hinweis_auf_englisch(dienst, monat, browser):  # AC-12 (Texte, Wochentage, „today“, „tomorrow“)
    speicher, _ = monat
    u = ziel(speicher)
    tag = naechster(MI)
    jetzt = um(tag, 10)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang", worker=False) as s:
        await s.route("**/*", englisch)
        await uhr(s, jetzt)
        await eingang(s)
        assert await s.evaluate("document.documentElement.lang") == "en"
        b = await blatt_aus_der_zeile(s, u, HANDY, sprache="en")
        for x in WAHLEN:
            assert await wahl(b, x, "en").count() == 1, x
        await wahl(b, "web.spaeter.naechste_woche", "en").click()
        soll = um(tag + timedelta(days=5), 8)
        await s.locator(HINWEIS).get_by_text(hinweis_spaeter(u, wann_text(jetzt, soll, "en"), "en")).wait_for()
        assert hinweis_spaeter(u, wann_text(jetzt, soll, "en"), "en").endswith(", Mon 8:00")
        await s.locator(HINWEIS).get_by_role("button", name=t("web.handgriff.rueckgaengig", "en")).click()
        await hinweis_leer(s)
        b = await blatt_aus_der_zeile(s, u, HANDY, sprache="en")
        await wahl(b, "web.spaeter.morgen_frueh", "en").click()
        await s.locator(HINWEIS).get_by_text(f"Later · {name(u)}, tomorrow 8:00").wait_for()


def test_texte_spaeter_in_deutsch_und_englisch():  # AC-12
    # Ohne Kommentare, auch hinter dem Code („// … wieder da“); Adressen wie https:// bleiben.
    app = re.sub(r"(^|\s)//\s.*$", "", (Path(texte.__file__).parent / "oberflaeche" / "app.js").read_text(encoding="utf-8"), flags=re.M)
    for schluessel, (de, en) in NEUE_TEXTE.items():
        assert (texte.KATALOGE["de"].get(schluessel), texte.KATALOGE["en"].get(schluessel)) == (de, en), schluessel
        assert sorted(re.findall(r"\{(\w+)\}", de)) == sorted(re.findall(r"\{(\w+)\}", en)), schluessel
        for x in (de, en):
            if len(re.sub(r"\{\w+\}|[ ·,]", "", x)) >= 6:  # kurze Wörter und reine Muster nicht
                assert x not in app, (schluessel, x)
    zeit = texte.text("de", "web.spaeter.heute", zeit="18:00")
    assert texte.text("de", "web.handgriff.hinweis_spaeter", name="Ida Sommer", wann=zeit) == "Später · Ida Sommer, heute 18:00"
    assert texte.text("de", "web.eingang.spaeter_zeile", name="Ida Sommer", wann=zeit) == "Später · Ida Sommer · heute 18:00"
    assert texte.text("de", "web.spaeter.titel", name="Ida Sommer") == "Später · Ida Sommer"
    montag = texte.text("en", "web.spaeter.am", tag=texte.text("en", "web.wochentag.mo"), zeit="8:00")
    assert texte.text("en", "web.handgriff.hinweis_spaeter", name="Ida Sommer", wann=montag) == "Later · Ida Sommer, Mon 8:00"


async def test_blatt_schliesst_vor_dem_auffrischen(dienst, monat):
    """#563: Das Blatt schließt, sobald „Später“ gilt, nicht erst nach dem Auffrischen der Unterhaltung. Sonst nimmt die Taste Z
    (Rückgängig) bei langsamem Dienst nichts an: Sie zählt nicht, solange ein Fenster offen ist."""
    speicher, _ = monat
    u = ziel(speicher)
    async with seite(dienst, "chromium", HANDY, angemeldet=True, pfad="/#/eingang", worker=False) as s:
        await oeffnen(s, u["id"])
        langsam = []

        async def verzoegern(route):
            if langsam:  # erst das Auffrischen nach dem Handgriff, nicht das Öffnen
                await asyncio.sleep(2)
            await route.continue_()
        await s.route(f"**/api/unterhaltungen/{u['id']}", verzoegern)
        await s.keyboard.press("s")
        b = blatt(s, u)
        await b.wait_for()
        langsam.append(1)
        await wahl(b, "web.spaeter.morgen_frueh").click()
        await rueckgaengig(s).wait_for()
        await b.wait_for(state="hidden", timeout=1000)  # nicht erst nach den 2 s des Auffrischens
        await s.keyboard.press("z")
        await hinweis_leer(s)
        assert speicher.unterhaltung(u["id"])["spaeter"] is None
