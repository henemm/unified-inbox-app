"""Beim Wischen in der Inbox-Liste steht hinter der Karte, was passiert (#783): rechts Haken und „Erledigt“ auf Grün, links Uhr
und „Später“ auf Grau, unter der Schwelle blass, ab der Schwelle kräftig. Alle Daten sind erfunden."""
import pytest

from test_oberflaeche import BROWSER, HANDY, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import BEKANNT, adressen_setzen, eingang, monat  # noqa: F401 – monat ist eine Fixture
from test_oberflaeche_handgriffe import mitschnitt, wartet_erste, zeile

GRUND = ".wisch-grund"


async def finger(s, u, typ: str, dx: int = 0):
    """Ein einzelnes Finger-Ereignis an der Zeile, damit der Test mitten im Wischen stehen bleiben kann."""
    await zeile(s, u).locator("a.zeile").evaluate("""(a, [typ, dx]) => a.dispatchEvent(new PointerEvent(typ, { bubbles: true,
        cancelable: true, pointerId: 9, pointerType: 'touch', isPrimary: true, clientX: 150 + dx, clientY: 0 }))""", [typ, dx])


async def grund(s, u) -> dict:
    """Was hinter der Karte steht: Wort, Zeichen, Farbe und Lage im Vergleich zur Karte."""
    return await zeile(s, u).evaluate("""(li) => {
      const g = li.querySelector('.wisch-grund'), a = li.querySelector('a.zeile'), s = getComputedStyle(g);
      const wort = g.querySelector('span').getBoundingClientRect(), r = g.getBoundingClientRect(), k = a.getBoundingClientRect();
      const x = wort.left + wort.width / 2, y = wort.top + wort.height / 2, oben = document.elementFromPoint(x, y);
      return { wort: g.textContent, zeichen: g.querySelectorAll('svg').length, art: g.dataset.art, kraeftig: g.classList.contains('kraeftig'),
        farbe: s.backgroundColor, versteckt: g.getAttribute('aria-hidden'), links: wort.left - r.left, rechts: r.right - wort.right,
        hoehe: Math.abs(r.height - k.height), oben: Math.abs(r.top - k.top),
        frei: wort.right <= k.left || wort.left >= k.right, unter_karte: a.contains(oben) };
    }""")


@pytest.mark.parametrize("farben", ["light", "dark"])
@pytest.mark.parametrize("browser", BROWSER)
async def test_wischen_zeigt_die_handlung(dienst, monat, browser, farben):
    speicher, _ = monat
    u = wartet_erste(speicher)[0]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang", farben=farben) as s:
        anfragen = mitschnitt(s)
        await eingang(s)
        assert await s.locator(GRUND).count() == 0  # ohne Wischen ist nichts da
        await finger(s, u, "pointerdown")
        gesehen = {}
        for art, wort, richtung in (("erledigt", "web.handgriff.erledigt", 1), ("spaeter", "web.handgriff.spaeter", -1)):
            for weite, kraeftig in ((40, False), (79, False), (80, True), (140, True)):
                await finger(s, u, "pointermove", richtung * weite)
                g = await grund(s, u)
                assert (g["art"], g["wort"], g["zeichen"], g["versteckt"]) == (art, t(wort), 1, "true"), g
                assert g["kraeftig"] is kraeftig, (art, weite, g)
                assert g["hoehe"] < 1 and g["oben"] < 1, g  # genau so groß wie die Karte
                assert (g["links"] < g["rechts"]) is (richtung > 0), g  # auf der Seite, die frei wird
                if kraeftig:
                    assert g["frei"], (art, weite, g)  # ab der Schwelle ist das Wort ganz zu sehen
                gesehen[art, kraeftig] = g["farbe"]
        assert len(set(gesehen.values())) == 4, gesehen  # blass und kräftig, Grün und Grau
        await finger(s, u, "pointermove", -20)  # zurückgezogen und losgelassen: nichts passiert
        assert not (await grund(s, u))["kraeftig"]
        await finger(s, u, "pointerup", -20)
        assert await s.locator(GRUND).count() == 0 and not anfragen and await s.locator("dialog[open]").count() == 0
        # Bricht der Browser ab (etwa beim Scrollen), verschwindet die Fläche auch.
        await finger(s, u, "pointerdown")
        await finger(s, u, "pointermove", 120)
        await finger(s, u, "pointercancel", 120)
        assert await s.locator(GRUND).count() == 0 and not anfragen


@pytest.mark.parametrize("browser", BROWSER)
async def test_pfeil_zum_original_geht_mit_der_karte(dienst, monat, browser):
    speicher, _ = monat
    gesetzt = adressen_setzen(speicher)
    nummer = next(n for n, adresse in gesetzt.items() if adresse == BEKANNT[0])
    u = {"id": nummer}
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        lage = "(li) => [li.querySelector('a.zeile'), li.querySelector('a.original')].map((e) => e.getBoundingClientRect().left)"
        vorher = await zeile(s, u).evaluate(lage)
        await finger(s, u, "pointerdown")
        await finger(s, u, "pointermove", 120)
        gezogen = await zeile(s, u).evaluate(lage)
        assert [round(g - v) for g, v in zip(gezogen, vorher)] == [120, 120], (vorher, gezogen)
        await finger(s, u, "pointercancel", 120)
        assert await zeile(s, u).evaluate(lage) == vorher
