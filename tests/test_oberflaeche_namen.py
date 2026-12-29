"""Namen in der Web-App (Issue #534, Umbau Design Schritt 6; Design-Abschnitt „Namen“): wen du duzt, steht mit Vornamen da, Titel
fallen weg; gleicher Vorname in einer Ansicht: „Ida S.“ und „Ida B.“; wen du siezt oder nie angeschrieben hast, mit vollem Namen;
eigene Karten tragen „Du“; in People bleibt der volle Name. Alle Daten sind erfunden (tests/beispiel.py)."""
import pytest

from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import monat  # noqa: F401 – monat ist eine Fixture

BRANDT_TELEFON = "+49 160 5550142"


def familie(speicher) -> int:
    return next(u["id"] for u in speicher.unterhaltungen(anzahl=200)["unterhaltungen"] if u["titel"] == "Familie Sommer")


def zweite_ida(speicher) -> None:
    """Eine zweite Ida, auch geduzt, schreibt in die Gruppe „Familie Sommer“."""
    konto = next(k["id"] for k in speicher.konten() if k["kurzname"] == "whatsapp")
    ida = speicher.person_anlegen({"name": "Dr. Ida Brandt", "kennungen": [{"art": "telefon", "wert": BRANDT_TELEFON}]})
    speicher.stil_aendern(ida["id"], "du_sie", "du")
    speicher.rohnachricht_aufnehmen(konto, {
        "kennung": "wa-gruppe-familie:99", "zeit": "2099-01-01T00:00:00+00:00", "richtung": "eingehend", "text": "Ich bringe Salat mit.",
        "unterhaltung": {"kennung": "wa-gruppe-familie", "titel": "Familie Sommer", "art": "gruppe", "beteiligte": []},
        "von": {"art": "telefon", "wert": BRANDT_TELEFON, "name": "Dr. Ida Brandt"}, "an": []})


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_gruppe_zeigt_vornamen_und_bei_gleichem_vornamen_den_anfangsbuchstaben(dienst, monat, browser, groesse):
    speicher, _ = monat
    zweite_ida(speicher)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/unterhaltung/{familie(speicher)}") as s:
        await s.locator(".detail .nachricht").first.wait_for()
        kopf = await s.locator(".detail .personen").inner_text()
        absender = await s.locator(".detail .nachricht .absender").all_inner_texts()
        assert "Ida S." in absender and "Ida B." in absender, absender
        assert "Wolfgang" in absender and "Renate" in absender, absender
        assert "Ida S." in kopf and "Ida B." in kopf, kopf  # auch die Mitgliederliste im Kopf
        assert t("web.karte.du") in " ".join(await s.locator(".detail .nachricht .karte-kopf").all_inner_texts())  # eigene Karte
        for voll in ("Ida Sommer", "Dr. Ida Brandt", "Wolfgang Sommer", "Renate Sommer", "Dr."):
            assert voll not in kopf + " ".join(absender), voll


@pytest.mark.parametrize("browser", BROWSER)
async def test_inbox_vorname_bei_du_voller_name_bei_sie(dienst, monat, browser):
    speicher, _ = monat
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await s.wait_for_selector(".bereiche ul.eingang > li, .bereiche .leer")
        await s.get_by_role("button", name=t("web.eingang.filter")).click()
        await s.locator(".ansicht button[data-ansicht='neueste']").click()
        await s.wait_for_selector(".bereiche ul.eingang > li")
        text = await s.locator(".bereiche").inner_text()
        assert "Jonas Albrecht" in text and "Ida Sommer" not in text and "Helene Voss" in text
        assert "Ida" in text


@pytest.mark.parametrize("browser", BROWSER)
async def test_people_behaelt_den_vollen_namen(dienst, monat, browser):
    speicher, nummern = monat
    ida = nummern["personen"]["Ida Sommer"]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{ida}") as s:
        await s.get_by_role("heading", level=1, name="Ida Sommer").wait_for()
