"""Die Seiten laden nichts von fremden Servern (#478, PWA-13, Teil von #436). Echter Dienst, echter Browser, alle Daten erfunden.

Drei Sperren, damit es dauerhaft so bleibt: (1) der Browser meldet jede Anfrage, die einer Seite oder ihrem Worker
entweicht, und jede von der Richtlinie (CSP) abgewiesene Anfrage; beide Listen müssen leer sein, auf allen Seiten.
(2) Die Quelltexte der Oberfläche enthalten keine fremde Adresse außer der kleinen, begründeten Liste unten.
(3) Beide Prüfer schlagen nachweislich an, wenn man etwas Fremdes einbaut."""
import re
import shutil
from urllib.parse import urlsplit

import pytest

from inbox import seiten
from test_oberflaeche import BROWSER, HANDY, dienst, seite  # noqa: F401

SEITEN_ANGEMELDET = ("eingang", "vorgaenge", "termine", "personen", "suche", "einstellungen")
SEITEN_OFFEN = ("anmelden", "erstes-geraet")
FREMD = "https://fremd.example.invalid/spur.js"  # .invalid ist nie auflösbar; es geht ohnehin nie etwas hinaus

# Adressen im Quelltext, die keine Anfrage auslösen: Namensraum-Kennung oder ein Link, den erst der Nutzer antippt.
ERLAUBT = {
    "http://www.w3.org/2000/svg": "Namensraum für createElementNS, wird nie geladen",
    "https://www.linkedin.com/messaging/": "Rückfall-Link, öffnet nur nach Tipp des Nutzers in neuem Tab",
}
ADRESSE = re.compile(r"""(?:https?:)?//[A-Za-z0-9][^\s'"`)<>]*""")
# „//“ als Kommentarzeichen oder in Platzhaltern ist keine Adresse; erst ein Schema oder ein Ladeweg macht sie dazu.
LADEWEG = re.compile(r"""(?:\b(?:src|href|action|poster)\s*=\s*|url\(\s*|@import\s*|\bimport\s*\(?\s*|\bfrom\s+|fetch\(\s*|\.open\(\s*[^,]+,\s*)["']?(//[^\s'")]+)""")


def fremde_adressen(ordner) -> list[str]:
    """Alles in den Quelltexten, was auf einen fremden Server zeigt, außer der begründeten Liste."""
    fund = []
    for datei in sorted(p for p in ordner.iterdir() if p.suffix in (".html", ".js", ".css", ".webmanifest")):
        text = datei.read_text(encoding="utf-8")
        for treffer in re.findall(r"https?://[A-Za-z0-9][^\s'\"`)<>]*", text):
            if treffer not in ERLAUBT:
                fund.append(f"{datei.name}: {treffer}")
        for treffer in LADEWEG.findall(text):
            fund.append(f"{datei.name}: {treffer}")
    return fund


def gleicher_ursprung(url: str, adresse: str) -> bool:
    teile = urlsplit(url)
    return teile.scheme in ("data", "blob", "about") or (teile.scheme, teile.netloc) == (urlsplit(adresse).scheme, urlsplit(adresse).netloc)


MERKER = """
window.__csp = [];
addEventListener('securitypolicyviolation', (e) => window.__csp.push(e.violatedDirective + ' ' + e.blockedURI));
"""


async def seiten_besuchen(dienst, browser: str, extra_skript: str | None = None) -> tuple[list[str], list[str]]:
    """Alle Seiten besuchen; zurück: (Anfragen an fremde Ursprünge, von der Richtlinie abgewiesene Anfragen)."""
    adresse, _ = dienst
    fremd: list[str] = []
    abgewiesen: list[str] = []
    for angemeldet, namen in ((True, SEITEN_ANGEMELDET), (False, SEITEN_OFFEN)):
        async with seite(dienst, browser, groesse=HANDY, angemeldet=angemeldet) as s:
            s.context.on("request", lambda a: fremd.append(a.url) if not gleicher_ursprung(a.url, adresse) else None)
            await s.context.add_init_script(MERKER + (extra_skript or ""))
            for name in namen:
                await s.goto(f"{adresse}/#/{name}")
                await s.reload()  # der Init-Skript-Merker gilt erst ab dem nächsten Laden
                await s.get_by_role("heading", level=1).first.wait_for()
                await s.wait_for_function("() => window.__startFertig === true")  # die App frischt im Takt auf: kein „networkidle“
                await s.wait_for_timeout(500)
                abgewiesen += [f"{name}: {x}" for x in await s.evaluate("() => window.__csp")]
    return fremd, abgewiesen


@pytest.mark.parametrize("browser", BROWSER)
async def test_alle_seiten_laden_nichts_von_fremden_servern(dienst, browser):  # noqa: F811
    fremd, abgewiesen = await seiten_besuchen(dienst, browser)
    assert fremd == []
    assert abgewiesen == []


@pytest.mark.parametrize("browser", ("chromium",))
async def test_der_browserpruefer_schlaegt_bei_fremdem_nach_aussen_an(dienst, browser):  # noqa: F811
    """Wächter des Wächters: baut jemand einen Abruf ein, muss der Test oben rot werden."""
    fremd, abgewiesen = await seiten_besuchen(dienst, browser, extra_skript=f"fetch('{FREMD}').catch(() => {{}});")
    assert fremd or abgewiesen
    assert any("fremd.example.invalid" in x for x in fremd + abgewiesen)


def test_quelltexte_enthalten_keine_fremde_adresse():
    assert fremde_adressen(seiten.ORDNER) == []


@pytest.mark.parametrize("zeile", [
    '<script src="https://cdn.example.invalid/x.js"></script>',
    '<link rel="stylesheet" href="//fonts.example.invalid/f.css">',
    '@import url("https://fonts.example.invalid/f.css");',
    "const k = await fetch('https://zaehler.example.invalid/p');",
])
def test_der_quelltextpruefer_schlaegt_bei_fremdem_an(tmp_path, zeile):
    shutil.copytree(seiten.ORDNER, tmp_path / "o")
    (tmp_path / "o" / "index.html").write_text(zeile + "\n", encoding="utf-8")
    assert fremde_adressen(tmp_path / "o") != []
