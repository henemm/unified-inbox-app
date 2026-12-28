"""Installierte App auf dem iPhone (#442, PWA-08): Apple-Angaben und Höhenmessung nach der Tastatur. Alle Daten sind erfunden.

Das iPhone wird nachgestellt: iPhone-Kennung, `navigator.standalone = true`, Handygröße. Dass die Fensterhöhe nach dem
Schließen der Tastatur zu klein stehen bleibt, stellt der Test mit einer verkleinerten Fensterhöhe nach, in der kein Feld
den Fokus hat."""
import contextlib
import re

import pytest

from inbox import seiten
from test_oberflaeche import BROWSER, HANDY, browser_holen
from test_oberflaeche_version import dienst, instanz, monat  # noqa: F401

IPHONE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
          "Version/18.0 Mobile/15E148 Safari/604.1")


@contextlib.asynccontextmanager
async def app(dienst, browser, installiert=True, ua=IPHONE):
    adresse, _ = dienst
    b = await browser_holen(browser)
    kontext = await b.new_context(viewport=HANDY, locale="de-DE", user_agent=ua, service_workers="block")
    try:
        if installiert:
            await kontext.add_init_script("Object.defineProperty(navigator, 'standalone', { get: () => true })")
        s = await kontext.new_page()
        s.set_default_timeout(4000)
        await s.goto(adresse + "/")
        await s.wait_for_selector("[data-hoehe-anker]", state="attached")
        yield s
    finally:
        await kontext.close()


async def variable(s, name):
    return await s.evaluate("(n) => document.documentElement.style.getPropertyValue(n)", name)


async def erwartet(s, name, wert):
    """Wartet auf den Wert: Ein frisch gestartetes WebKit misst nach dem Ändern der Fenstergröße auch einmal deutlich später."""
    await s.wait_for_function("([n, w]) => document.documentElement.style.getPropertyValue(n) === w", arg=[name, wert])


async def fenster(s, hoehe):
    await s.set_viewport_size({"width": HANDY["width"], "height": hoehe})
    await s.wait_for_function("(h) => innerHeight === h", arg=hoehe)  # WebKit meldet die neue Höhe unter Last später
    await s.wait_for_timeout(120)


def test_apple_angaben_in_der_huelle():
    html = (seiten.ORDNER / "index.html").read_text(encoding="utf-8")
    assert re.search(r'<meta name="apple-mobile-web-app-capable" content="yes">', html)
    assert re.search(r'<meta name="apple-mobile-web-app-status-bar-style" content="default">', html)
    assert "/hoehe.js" in seiten.HUELLE and "/hoehe.js" in seiten.DATEIEN


@pytest.mark.parametrize("browser", BROWSER)
async def test_fehlende_hoehe_wird_gemessen_und_wieder_gut(dienst, browser):
    async with app(dienst, browser) as s:
        assert await variable(s, "--hoehe-fehlt") == "0px"
        await fenster(s, 500)   # Fenster bleibt klein stehen, kein Feld im Fokus
        await erwartet(s, "--hoehe-fehlt", "344px")
        await fenster(s, HANDY["height"])
        await erwartet(s, "--hoehe-fehlt", "0px")


@pytest.mark.parametrize("browser", BROWSER)
async def test_mit_feld_im_fokus_ist_es_die_tastatur(dienst, browser):
    async with app(dienst, browser) as s:
        await s.evaluate("() => { const f = document.createElement('textarea'); f.id = 'probe'; document.body.append(f); f.focus(); }")
        feld = s.locator("#probe")
        await s.evaluate("() => { window.__t = []; addEventListener('tastatur', (e) => window.__t.push(e.detail)); }")
        await fenster(s, 500)
        await erwartet(s, "--tastatur", "344px")
        assert await variable(s, "--hoehe-fehlt") == "0px"   # mit offener Tastatur kein Fehler
        assert await s.evaluate("() => window.__t.at(-1)") == {"offen": True, "hoehe": 344}
        await feld.evaluate("(e) => e.blur()")
        await fenster(s, HANDY["height"])
        await s.wait_for_timeout(500)
        await erwartet(s, "--tastatur", "0px")
        assert await s.evaluate("() => window.__t.at(-1)") == {"offen": False, "hoehe": 0}


@pytest.mark.parametrize("browser", BROWSER)
async def test_ausserhalb_der_iphone_app_wird_nichts_ausgeglichen(dienst, browser):
    async with app(dienst, browser, installiert=False) as s:   # iPhone im Browser-Tab
        await fenster(s, 500)
        assert await variable(s, "--hoehe-fehlt") == "0px"
    async with app(dienst, browser, ua="Mozilla/5.0 (X11; Linux x86_64) Chrome/130 Safari/537.36") as s:   # installiert, aber kein iPhone
        await fenster(s, 500)
        assert await variable(s, "--hoehe-fehlt") == "0px"


def test_feste_teile_unten_rücken_um_den_fehlbetrag():
    css = (seiten.ORDNER / "app.css").read_text(encoding="utf-8")
    unten = re.findall(r"^\s*bottom: calc\([^;]*;", css, re.M)
    assert len(unten) == 3 and all("var(--hoehe-fehlt, 0px)" in z for z in unten), unten


@pytest.mark.parametrize("browser", ["webkit"])
async def test_leiste_sitzt_nach_der_tastatur_wieder_unten(dienst, browser):
    """Als Nutzer: angemeldet, App geöffnet, Fenster bleibt klein stehen – die Navigationsleiste steht nicht mitten im Bild."""
    from test_oberflaeche import seite
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.context.add_init_script("Object.defineProperty(navigator, 'standalone', { get: () => true });"
                                        f"Object.defineProperty(navigator, 'userAgent', {{ get: () => '{IPHONE}' }})")
        await s.reload()
        await s.wait_for_selector("[data-hoehe-anker]", state="attached")
        nav = s.locator("nav")
        await nav.wait_for()
        unten = lambda: s.evaluate("() => innerHeight - document.querySelector('nav').getBoundingClientRect().bottom")  # noqa: E731
        normal = await unten()
        await fenster(s, 500)   # stehengebliebene Fensterhöhe
        # Gemessen wird gegen die alte Höhe: die Leiste rückt um 344 px nach unten, aus dem sichtbaren Teil heraus
        await erwartet(s, "--hoehe-fehlt", "344px")
        assert await s.evaluate("() => document.querySelector('nav').getBoundingClientRect().bottom") == pytest.approx(844 - normal, abs=1)


# --- #477 (PWA-09): Feld und Speichern bleiben bei offener Tastatur sichtbar ---------------------------------------
# iOS im Browser verkleinert das Fenster nicht, nur den sichtbaren Bereich (visualViewport). Der Test baut diesen Zustand nach.

FALSCHER_SICHTBEREICH = """
(() => {
  const vv = new EventTarget();
  Object.assign(vv, { height: innerHeight, offsetTop: 0, offsetLeft: 0, scale: 1, width: innerWidth });
  Object.defineProperty(window, 'visualViewport', { get: () => vv });
  window.__tastatur = (px) => { vv.height = innerHeight - px; vv.dispatchEvent(new Event('resize')); };
})();
"""

BAUEN = """
(wurzel, ids) => {
  const e = (tag, eig = {}, ...kinder) => { const n = Object.assign(document.createElement(tag), eig); n.append(...kinder); return n; };
  const feld = e('textarea', { id: 'probe', rows: 6 });
  const knopf = e('button', { type: 'button', className: 'knopf haupt', id: 'speichern', textContent: 'Speichern' });
  wurzel.append(e('label', { className: 'pflege-feld' }, 'Text', feld), e('div', { className: 'knoepfe' }, knopf));
  return feld;
}
"""

BLATT = "() => { const d = document.createElement('dialog'); d.className = 'pflege-blatt'; document.body.append(d); d.showModal(); (" + BAUEN + ")(d).focus(); }"
EINGEBETTET = """() => {
  const f = document.createElement('div'); f.id = 'editor'; f.style.marginTop = (innerHeight - 160) + 'px';
  const ende = document.createElement('div'); ende.style.height = '900px';
  document.body.append(f, ende); window.scrollTo(0, 0); (""" + BAUEN + """)(f).focus();
}"""


@pytest.mark.parametrize("browser", BROWSER)
async def test_blatt_bleibt_bei_offener_tastatur_im_sichtbaren_teil(dienst, browser):
    adresse, _ = dienst
    b = await browser_holen(browser)
    kontext = await b.new_context(viewport=HANDY, locale="de-DE", user_agent=IPHONE, service_workers="block")
    try:
        await kontext.add_init_script(FALSCHER_SICHTBEREICH)
        s = await kontext.new_page()
        s.set_default_timeout(4000)
        await s.goto(adresse + "/")
        await s.wait_for_selector("[data-hoehe-anker]", state="attached")
        await s.evaluate(BLATT)
        grenze = lambda: s.evaluate("() => { const v = visualViewport; return v.height + v.offsetTop; }")  # noqa: E731
        kante = lambda sel: s.evaluate("(q) => document.querySelector(q).getBoundingClientRect().bottom", sel)  # noqa: E731
        ohne = await kante("#speichern")
        await s.evaluate("() => window.__tastatur(344)")
        await s.wait_for_timeout(200)
        assert await variable(s, "--verdeckt") == "344px"
        assert await kante("#speichern") <= await grenze() + 0.5
        assert await kante("#probe") <= await grenze() + 0.5
        await s.evaluate("() => window.__tastatur(0)")
        await s.wait_for_timeout(200)
        assert await variable(s, "--verdeckt") == "0px"
        assert await kante("#speichern") == pytest.approx(ohne, abs=1)
    finally:
        await kontext.close()


@pytest.mark.parametrize("browser", BROWSER)
async def test_eingebettetes_formular_scrollt_speichern_ins_bild(dienst, browser):
    adresse, _ = dienst
    b = await browser_holen(browser)
    kontext = await b.new_context(viewport=HANDY, locale="de-DE", user_agent=IPHONE, service_workers="block")
    try:
        await kontext.add_init_script(FALSCHER_SICHTBEREICH)
        s = await kontext.new_page()
        s.set_default_timeout(4000)
        await s.goto(adresse + "/")
        await s.wait_for_selector("[data-hoehe-anker]", state="attached")
        await s.evaluate(EINGEBETTET)
        await s.evaluate("() => window.__tastatur(344)")
        await s.wait_for_timeout(500)
        unten = await s.evaluate("() => document.querySelector('#speichern').getBoundingClientRect().bottom")
        assert 0 < unten <= HANDY["height"] - 344 + 0.5
    finally:
        await kontext.close()
