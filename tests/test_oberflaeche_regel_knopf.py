"""Knopf „Immer für diesen Absender“ im Hinweis nach „Nicht persönlich“ (#250, Oberfläche zu #245). Alle Daten sind erfunden."""
import json
import re
import time
from pathlib import Path

import pytest

from inbox import texte
from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import eingang, monat, name  # noqa: F401 – monat ist eine Fixture
from test_oberflaeche_handgriffe import HINWEIS, mitschnitt, rueckgaengig, wartet_erste, zeile, wischen

NEUE_TEXTE = {
    "web.handgriff.immer_absender": ("Immer für diesen Absender", "Always for this sender"),
    "web.handgriff.hinweis_regel": ("Regel angelegt · {name} → Rundschreiben", "Rule created · {name} → Newsletters"),
}


def regelfaehig(speicher):
    """Eine Unterhaltung aus „Wartet auf dich“, deren Absender eine Regel bekommen darf (sonst gibt es keinen Knopf)."""
    for u in wartet_erste(speicher):
        k = next(b for b in u["beteiligte"] if not b["eigen"])
        kn = speicher.db.execute("SELECT id FROM kennungen WHERE art = ? AND wert = ?", (k["art"], k["wert"])).fetchone()
        if kn and speicher._regelfaehig(kn["id"]):
            return u
    pytest.skip("kein regelfähiger Absender in den Beispieldaten")


def knopf(s):
    return s.locator(HINWEIS).get_by_role("button", name=t("web.handgriff.immer_absender"))


async def nicht_persoenlich(s, u):
    await s.locator(f'.bereiche li[data-unterhaltung="{u["id"]}"] a.zeile').focus()
    await s.keyboard.press("n")


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_knopf_legt_regel_an_und_rueckgaengig(dienst, monat, browser, groesse):  # AC-1, AC-2, AC-3
    speicher, _ = monat
    u = regelfaehig(speicher)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        anfragen = mitschnitt(s)
        await eingang(s)
        await nicht_persoenlich(s, u)
        await knopf(s).wait_for()
        assert await rueckgaengig(s).is_visible()
        assert speicher.regeln() == []  # ohne Tipp keine Regel
        a, b = await knopf(s).bounding_box(), await s.locator(HINWEIS).bounding_box()
        if groesse is HANDY:  # Knopf in voller Breite unter dem Text
            assert a["width"] > b["width"] * 0.8
        else:  # am Rechner eine Zeile: Text, Rückgängig und Knopf nebeneinander
            assert b["height"] < 80 and a["width"] < 300
        await knopf(s).click()
        await s.locator(HINWEIS).get_by_text(texte.text("de", "web.handgriff.hinweis_regel", name=name(u))).wait_for()
        (regel,) = speicher.regeln()
        assert regel["ziel"] == "rundschreiben"
        await rueckgaengig(s).click()
        await s.wait_for_function("(sel) => !document.querySelector(sel).textContent.trim()", arg=HINWEIS)
        assert speicher.regeln() == []
        geltende = speicher.handgriffe()["handgriffe"]  # das „Nicht persönlich“ selbst bleibt
        assert [h["art"] for h in geltende] == ["nicht_persoenlich"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_tipp_nur_diese_mail_und_zwoelf_sekunden(dienst, monat, browser):  # AC-4
    speicher, _ = monat
    u = regelfaehig(speicher)
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        await nicht_persoenlich(s, u)
        await knopf(s).wait_for()
        beginn = time.monotonic()
        await s.wait_for_function("(sel) => !document.querySelector(sel).textContent.trim()", arg=HINWEIS, timeout=16000)
        assert 11.0 < time.monotonic() - beginn < 15
        assert speicher.regeln() == []


@pytest.mark.parametrize("browser", BROWSER)
async def test_kein_knopf_ohne_angebot(dienst, monat, browser):  # AC-5
    speicher, _ = monat
    u = wartet_erste(speicher)[0]
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        async def ohne(route):
            antwort = await route.fetch()
            await route.fulfill(response=antwort, json={"handgriff": {**(await antwort.json())["handgriff"], "regel_angebot": None}})
        await s.route("**/api/unterhaltungen/*/handgriff", ohne)
        await nicht_persoenlich(s, u)
        await rueckgaengig(s).wait_for()
        assert await knopf(s).count() == 0


def test_neue_texte_nur_im_katalog():  # AC-6
    app = re.sub(r"^\s*//.*$", "", (Path(texte.__file__).parent / "oberflaeche" / "app.js").read_text(encoding="utf-8"), flags=re.M)
    for schluessel, (de, en) in NEUE_TEXTE.items():
        assert (texte.KATALOGE["de"].get(schluessel), texte.KATALOGE["en"].get(schluessel)) == (de, en), schluessel
        assert de not in app and en not in app, schluessel
