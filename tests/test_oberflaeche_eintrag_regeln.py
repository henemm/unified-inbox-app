"""Handlungsregeln des geöffneten Eintrags aus docs/design.md für jede Art (#715): Erledigt und Später stehen offen, seltene
Handgriffe hinter ⋯; „✦ Stimmt nicht“ liegt nur hinter ⋯ (BED-13). Geprüft an Einzelunterhaltung, Gruppe, Mail, „Zur Kenntnis“,
mit und ohne Vorgang und mit „Warum“, damit eine Regel nicht nur am Beispiel eines Tickets gilt. Alle Daten sind erfunden."""
import pytest

from test_bewertung import _antwort_unterhaltung
from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import monat  # noqa: F401 – monat ist eine Fixture
from test_oberflaeche_ordnung import ANTWORT, bewerten


def _eingang(speicher):
    return speicher.eingang(anzahl=200)["unterhaltungen"]


def _einzel(speicher):
    return next(u["id"] for u in _eingang(speicher) if u["art"] == "direkt" and u["konto"]["kanal"] != "mail"
                and len([b for b in u["beteiligte"] if not b["eigen"]]) == 1)


def _gruppe(speicher):
    return next(u["id"] for u in _eingang(speicher) if u["art"] == "gruppe")


def _mail(speicher):
    return next(u["id"] for u in _eingang(speicher) if u["konto"]["kanal"] == "mail")


def _mit_vorgang(speicher, nummer):
    belege = [n["id"] for n in speicher.nachrichten(nummer, anzahl=200)["nachrichten"]][:2]
    speicher.vorgang_anlegen("Beispielvorgang Gartenhaus", belege, anlass="Erfundener Anlass für den Test")
    return nummer


def _faelle():
    """(Name, Aufbau): Aufbau liefert die Nummer der Unterhaltung und ob sie einen Stand von Claude trägt."""
    def einzel(s):
        return _einzel(s), False

    def einzel_stand(s):
        ziel, _ = _antwort_unterhaltung(s)
        bewerten(s, ziel, "antwort_auf_dich", kurz="Antwort mit zwei Rückfragen.", antwort=ANTWORT)
        return ziel, True

    def gruppe(s):
        return _gruppe(s), False

    def gruppe_kenntnis(s):
        ziel = _gruppe(s)
        bewerten(s, ziel, "zur_kenntnis", kurz="Einladung an die ganze Gruppe.")
        return ziel, True

    def mail_kenntnis(s):
        ziel = _mail(s)
        bewerten(s, ziel, "zur_kenntnis", kurz="Rundbrief zur Kenntnis.")
        return ziel, True

    def vorgang_ohne_stand(s):
        return _mit_vorgang(s, _einzel(s)), False

    def vorgang_mit_stand(s):
        ziel = _mit_vorgang(s, _einzel(s))
        bewerten(s, ziel, "wartet_auf_dich", kurz="Wartet auf deine Zusage.")
        return ziel, True

    return [einzel, einzel_stand, gruppe, gruppe_kenntnis, mail_kenntnis, vorgang_ohne_stand, vorgang_mit_stand]


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
@pytest.mark.parametrize("aufbau", _faelle(), ids=lambda f: f.__name__)
async def test_handlungsregeln_je_eintragsart(dienst, monat, browser, groesse, aufbau):
    speicher, _ = monat
    ziel, mit_stand = aufbau(speicher)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/unterhaltung/{ziel}") as s:
        detail = s.locator(".detail")
        await detail.locator(".nachricht").first.wait_for()
        if mit_stand:
            await detail.locator("section.bewertung").wait_for()
        leiste = detail.locator(".handgriffe")
        # Häufige Handlungen offen: Erledigt und Später, genau einmal.
        for art in ("erledigt", "spaeter"):
            knopf = leiste.locator(f'button[data-art="{art}"]')
            assert await knopf.count() == 1 and await knopf.is_visible(), art
        # Kein „Stimmt nicht“ offen sichtbar, nirgends im Eintrag.
        offen = [x for x in await detail.get_by_role("button").all_inner_texts() if "Stimmt nicht" in x]
        assert offen == []
        if not mit_stand:
            assert await leiste.locator("details.mehr button", has_text="Stimmt nicht").count() == 0
            return
        stimmt = leiste.locator("details.mehr button", has_text=t("web.bewertung.stimmt_nicht"))
        # Mit Stand von Claude: „Warum“ steht da, „✦ Einschätzung von Claude stimmt nicht“ liegt hinter ⋯ (Wortlaut: Entscheidung
        # des Betreibers vom 30.12.2026, #715).
        assert await detail.locator("section.bewertung .warum").first.is_visible()
        assert t("web.bewertung.stimmt_nicht") == "✦ Einschätzung von Claude stimmt nicht"
        assert await stimmt.count() == 1 and await stimmt.is_hidden()
        await leiste.locator("details.mehr > summary").click()
        assert await stimmt.is_visible()
