"""Das Leseprotokoll in der Web-App (Issue #518, Teil von #3): je Zugang die letzten Aufrufe mit Namen statt Nummern.
Alle Daten sind erfunden (tests/beispiel.py)."""
import pytest
from playwright.async_api import expect

from inbox.regeln import Fehler
from test_oberflaeche import BROWSER, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture


def ids(speicher, tabelle, spalte="id", wo="1", n=3):
    return [z[0] for z in speicher.db.execute(f"SELECT {spalte} FROM {tabelle} WHERE {wo} ORDER BY id LIMIT {n}")]


def test_eintraege_mit_namen_neueste_zuerst_und_seitenweise(monat):
    speicher, _ = monat
    zugang, _ = speicher.zugang_anlegen("schluessel", "Claude Code am iMac")
    u, p, k = ids(speicher, "unterhaltungen", n=4), ids(speicher, "personen", n=2), ids(speicher, "konten", n=1)
    n = ids(speicher, "nachrichten", n=5)
    speicher.lesen_protokollieren(zugang, "eingang_lesen", {"unterhaltungen": u, "konten": k})
    speicher.lesen_protokollieren(zugang, "notiz_schreiben", {"personen": p[:1], "nachrichten": n})
    speicher.lesen_protokollieren(zugang, "suchen", {"nachrichten": n})
    seite1 = speicher.leseprotokoll_zeigen(zugang, anzahl=2)
    assert [e["werkzeug"] for e in seite1["eintraege"]] == ["suchen", "notiz_schreiben"]  # neueste zuerst
    assert seite1["weiter"] is not None
    notiz = seite1["eintraege"][1]
    assert notiz["anzahl"]["personen"] == 1 and notiz["anzahl"]["nachrichten"] == 5
    assert notiz["namen"]["personen"] == [speicher.db.execute("SELECT name FROM personen WHERE id = ?", (p[0],)).fetchone()[0]]
    assert "nachrichten" not in notiz["namen"]  # Nachrichten nur als Zahl, nie als Text
    rest = speicher.leseprotokoll_zeigen(zugang, vor=seite1["weiter"], anzahl=2)
    (ersterer,) = rest["eintraege"]
    assert ersterer["werkzeug"] == "eingang_lesen" and rest["weiter"] is None
    assert len(ersterer["namen"]["unterhaltungen"]) == 3 and ersterer["anzahl"]["unterhaltungen"] == 4  # höchstens drei Namen
    assert len(ersterer["namen"]["konten"]) == 1


def test_nur_dieser_zugang_nur_der_besitzer_und_unbekannt(monat):
    speicher, _ = monat
    a, _ = speicher.zugang_anlegen("schluessel", "Claude Code am iMac")
    b, _ = speicher.zugang_anlegen("schluessel", "Claude Code am MacBook")
    speicher.lesen_protokollieren(a, "heute_lesen", {})
    assert speicher.leseprotokoll_zeigen(b) == {"eintraege": [], "weiter": None}
    with pytest.raises(Fehler):
        speicher.leseprotokoll_zeigen(a, fuer_claude=True)
    with pytest.raises(Fehler):
        speicher.leseprotokoll_zeigen(9999)


def test_gelöschtes_fehlt_als_name_bleibt_aber_in_der_zahl(monat):
    speicher, _ = monat
    zugang, _ = speicher.zugang_anlegen("schluessel", "Claude Code am iMac")
    p = ids(speicher, "personen", n=2)
    speicher.lesen_protokollieren(zugang, "person_lesen", {"personen": p})
    speicher.db.execute("PRAGMA foreign_keys = OFF")
    speicher.db.execute("DELETE FROM personen WHERE id = ?", (p[0],))
    (e,) = speicher.leseprotokoll_zeigen(zugang)["eintraege"]
    assert e["anzahl"]["personen"] == 2 and len(e["namen"]["personen"]) == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_blatt_zeigt_aufrufe_mit_namen_und_laedt_aeltere(dienst, monat, browser):
    speicher, _ = monat
    zugang, _ = speicher.zugang_anlegen("schluessel", "Claude Code am iMac")
    p = ids(speicher, "personen", n=1)
    name = speicher.db.execute("SELECT name FROM personen WHERE id = ?", (p[0],)).fetchone()[0]
    speicher.lesen_protokollieren(zugang, "person_lesen", {"personen": p})
    speicher.lesen_protokollieren(zugang, "notiz_schreiben", {"personen": p})
    for _ in range(22):
        speicher.lesen_protokollieren(zugang, "heute_lesen", {"termine": ids(speicher, "termine", n=2)})
    async with seite(dienst, browser, groesse=RECHNER, angemeldet=True, pfad="/#/einstellungen/zugaenge") as s:
        kart = s.locator(".einstellungen-inhalt .karte", has=s.locator("b", has_text="Claude Code am iMac")).first
        await kart.get_by_role("button", name=t("web.protokoll.knopf"), exact=True).click()
        blatt = s.locator("dialog.protokoll-blatt")
        await blatt.wait_for()
        await blatt.locator(".eintrag").first.wait_for()
        assert await blatt.locator(".eintrag").count() == 20  # eine Seite
        await blatt.get_by_role("button", name=t("web.protokoll.aelter"), exact=True).click()
        await expect(blatt.locator(".eintrag")).to_have_count(24)
        assert await blatt.get_by_role("button", name=t("web.protokoll.aelter"), exact=True).count() == 0
        text = await blatt.inner_text()
        assert name in text and t("web.protokoll.schrieb") in text  # Name statt Nummer, Marke bei Schreibendem
        assert text.count(t("web.protokoll.schrieb")) == 1
        await s.keyboard.press("Escape")
        await blatt.wait_for(state="detached")


@pytest.mark.parametrize("browser", BROWSER)
async def test_blatt_ohne_aufrufe_sagt_es(dienst, monat, browser):
    speicher, _ = monat
    speicher.zugang_anlegen("schluessel", "Claude Code am iMac")
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen/zugaenge") as s:
        await s.get_by_role("button", name=t("web.protokoll.knopf"), exact=True).click()
        await s.locator("dialog.protokoll-blatt").get_by_text(t("web.protokoll.leer")).wait_for()
