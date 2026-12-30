"""„Aus Inbox entfernen“ legt mit einem Tipp den Filter an (#717): Hinweis mit „Rückgängig“, neuer Wortlaut überall.
Alle Daten sind erfunden."""
import re
from pathlib import Path

import pytest

from inbox import texte, texte_de, texte_en
from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import eingang, monat, name  # noqa: F401 – monat ist eine Fixture
from test_oberflaeche_handgriffe import HINWEIS, rueckgaengig, wartet_erste

NEUE_TEXTE = {
    "web.handgriff.nicht_persoenlich": ("Aus Inbox entfernen", "Remove from Inbox"),
    "web.handgriff.hinweis_nicht_persoenlich": ("Aus Inbox entfernt · {name}", "Removed from Inbox · {name}"),
    "web.handgriff.hinweis_filter": ("Aus Inbox entfernt · {name} · Neues kommt nicht mehr",
                                     "Removed from Inbox · {name} · No more will come in"),
    "web.handgriff.taste_n": ("N – Aus Inbox entfernen", "N – Remove from Inbox"),
    "web.claude_hinweis.stelle.nicht_persoenlich": ("Aus Inbox entfernen", "Remove from Inbox"),
}


def filterbar(speicher):
    """Eine Unterhaltung aus „Wartet auf dich“, an der der Tipp einen Filter anlegt."""
    for u in wartet_erste(speicher):
        h = speicher.handgriff("nicht_persoenlich", u["id"])
        speicher.handgriff_zuruecknehmen(h["id"])
        if "regel" in h:
            return u
    pytest.skip("kein filterbarer Absender in den Beispieldaten")


async def taste_n(s, u):
    await s.locator(f'.bereiche li[data-unterhaltung="{u["id"]}"] a.zeile').focus()
    await s.keyboard.press("n")


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_ein_tipp_filtert_und_rueckgaengig_nimmt_den_filter_weg(dienst, monat, browser, groesse):
    speicher, _ = monat
    u = filterbar(speicher)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        await taste_n(s, u)
        await s.locator(HINWEIS).get_by_text(texte.text("de", "web.handgriff.hinweis_filter", name=name(u))).wait_for()
        assert len(speicher.regeln()) == 1
        assert await s.locator(HINWEIS + " button").count() == 1  # nur „Rückgängig“, keine Rückfrage, kein zweiter Knopf
        await rueckgaengig(s).click()
        await s.wait_for_function("(sel) => !document.querySelector(sel).textContent.trim()", arg=HINWEIS)
        assert speicher.regeln() == []


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_filter_nur_der_kurze_hinweis(dienst, monat, browser):
    speicher, _ = monat
    u = filterbar(speicher)
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)

        async def ohne(route):
            antwort = await route.fetch()
            h = (await antwort.json())["handgriff"]
            h.pop("regel", None)
            await route.fulfill(response=antwort, json={"handgriff": h})

        await s.route("**/api/unterhaltungen/*/handgriff", ohne)
        await taste_n(s, u)
        await s.locator(HINWEIS).get_by_text(texte.text("de", "web.handgriff.hinweis_nicht_persoenlich", name=name(u)), exact=True).wait_for()


def test_neuer_wortlaut():
    app = re.sub(r"^\s*//.*$", "", (Path(texte.__file__).parent / "oberflaeche" / "app.js").read_text(encoding="utf-8"), flags=re.M)
    for schluessel, (de, en) in NEUE_TEXTE.items():
        assert (texte.KATALOGE["de"].get(schluessel), texte.KATALOGE["en"].get(schluessel)) == (de, en), schluessel
        assert de not in app and en not in app, schluessel


def test_kein_sichtbarer_text_nennt_den_alten_wortlaut():
    for katalog in (texte_de.TEXTE, texte_en.TEXTE):
        alt = [k for k, v in katalog.items() if re.search(r"nicht persönlich|not personal", v, re.I)]
        assert alt == []
