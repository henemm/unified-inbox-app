"""Frage „Dieselbe Person?“ im geöffneten Eintrag (#547, Möglichkeit A, Epic #80).

Doppelt steht in der Inbox nur, wer als zwei Personen angelegt ist (Beispielmonat: Mehmet Yilmaz mit Mail-Adresse und WhatsApp-Nummer,
seine Signatur nennt die Nummer). Der geöffnete Eintrag fragt dann „Dieselbe Person?“ mit Ja und Nein; Ja nutzt denselben Ablauf wie der
Vorschlag auf der Seite Personen (`/api/vorschlaege/{id}/annehmen`), danach steht die Person in einer Zeile. Alle Daten sind erfunden.
"""
import pytest

from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import eingang, monat  # noqa: F401 – monat ist eine Fixture

FRAGE = ".unterhaltung .dieselbe-person"


@pytest.fixture
def beurteilt(monat):
    """Wie auf der Seite Personen (#388): Der Eintrag fragt erst, wenn Claude den Vorschlag beurteilt hat und im Zweifel ist."""
    speicher, _ = monat
    for v in speicher.vorschlaege(fuer_claude=True):
        speicher.vorschlag_beurteilen(v["id"], "zweifel", "Es fehlt ein Beleg.", [])
    return monat


def mehmet(speicher) -> dict:
    """Seine beiden Unterhaltungen (Mail-Faden, WhatsApp-Chat) und der offene Vorschlag, die beiden zusammenzuführen."""
    nummern = {}
    for u in speicher.unterhaltungen(anzahl=200)["unterhaltungen"]:
        if u["art"] == "direkt" and any((b["person"] or {}).get("name") == "Mehmet Yilmaz" and not b["eigen"] for b in u["beteiligte"]):
            nummern.setdefault(u["konto"]["kanal"], u["id"])
    assert {"mail", "whatsapp"} <= set(nummern)
    vorschlag = next(v for v in speicher.vorschlaege() if "Mehmet Yilmaz" in [p["name"] for p in v["personen"]])
    return {**nummern, "vorschlag": vorschlag}


def jonas_unterhaltung(speicher) -> int:
    for u in speicher.unterhaltungen(anzahl=200)["unterhaltungen"]:
        if u["art"] == "direkt" and any((b["person"] or {}).get("name") == "Jonas Albrecht" and not b["eigen"] for b in u["beteiligte"]):
            return u["id"]
    raise AssertionError("Jonas Albrecht fehlt im Beispielmonat")


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
@pytest.mark.parametrize("kanal", ["whatsapp", "mail"])
async def test_frage_steht_im_geoeffneten_eintrag_beider_personen(dienst, beurteilt, browser, groesse, kanal):
    speicher, _ = beurteilt
    m = mehmet(speicher)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/unterhaltung/{m[kanal]}") as s:
        await s.wait_for_selector(FRAGE)
        frage = s.locator(FRAGE)
        assert await frage.count() == 1
        text = await frage.inner_text()
        assert "Mehmet Yilmaz" in text and t("web.dieselbe.frage_ende") in text
        assert await frage.get_by_role("button", name=t("web.dieselbe.ja"), exact=True).count() == 1
        assert await frage.get_by_role("button", name=t("web.dieselbe.nein"), exact=True).count() == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_vorschlag_keine_frage(dienst, monat, browser):
    speicher, _ = monat
    async with seite(dienst, browser, angemeldet=True, pfad=f"/#/unterhaltung/{jonas_unterhaltung(speicher)}") as s:
        await s.wait_for_selector(".unterhaltung .nachrichten > *")
        assert await s.locator(FRAGE).count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_ja_fuehrt_zusammen_wie_unter_personen_und_die_person_steht_in_einer_zeile(dienst, beurteilt, browser):
    speicher, _ = beurteilt
    m = mehmet(speicher)
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        vorher = await s.locator('li[data-unterhaltung] .karte-name', has_text="Mehmet Yilmaz").count()
        assert vorher == 2  # heute: zwei Zeilen
        await s.goto(dienst[0] + f"/#/unterhaltung/{m['whatsapp']}")
        await s.wait_for_selector(FRAGE)
        await s.locator(FRAGE).get_by_role("button", name=t("web.dieselbe.ja"), exact=True).click()
        await s.wait_for_selector(FRAGE, state="detached")
        assert not [v for v in speicher.vorschlaege() if v["id"] == m["vorschlag"]["id"]]  # entschieden, nicht mehr offen
        assert speicher.vorschlaege(stand="angenommen")  # derselbe Stand wie nach „Ja“ unter Personen
        await s.locator('.unterhaltung a[href="#/eingang"]').first.click()  # zurück, wie du es tust
        await eingang(s)
        await s.wait_for_function("() => [...document.querySelectorAll('li[data-unterhaltung] .karte-name')].filter((n) => n.textContent.includes('Mehmet Yilmaz')).length === 1")


@pytest.mark.parametrize("browser", BROWSER)
async def test_nein_verwirft_und_die_frage_kommt_nicht_wieder(dienst, beurteilt, browser):
    speicher, _ = beurteilt
    m = mehmet(speicher)
    async with seite(dienst, browser, angemeldet=True, pfad=f"/#/unterhaltung/{m['mail']}") as s:
        await s.wait_for_selector(FRAGE)
        await s.locator(FRAGE).get_by_role("button", name=t("web.dieselbe.nein"), exact=True).click()
        await s.wait_for_selector(FRAGE, state="detached")
        assert not [v for v in speicher.vorschlaege() if v["id"] == m["vorschlag"]["id"]]
        await s.reload()
        await s.wait_for_selector(".unterhaltung .nachrichten > *")
        assert await s.locator(FRAGE).count() == 0


def _wartet(speicher) -> set[int]:
    return {u["id"] for u in speicher.wartet_auf_mich(anzahl=200)["unterhaltungen"]}


def test_braucht_dich_nach_dem_zusammenfuehren_wie_bei_jeder_zusammengefuehrten_person(monat):
    """Folge für „Braucht dich“ (Auflage des Leitstands): Was nach der Antwort „Ja“ aus „Wartet auf dich“ fällt, fällt auch bei einer Person, die
    auf anderem Weg zusammengeführt wurde (hier: von Hand unter Personen), und aus demselben Grund (die neueste zählende Nachricht des ganzen
    Verlaufs ist die Antwort des Betreibers auf dem anderen Dienst). Ginge es nur über den Weg im Eintrag, wäre das ein Fehler."""
    speicher, _ = monat
    m = mehmet(speicher)
    vorher = _wartet(speicher)
    speicher.vorschlag_entscheiden(m["vorschlag"]["id"], True)
    verloren = vorher - _wartet(speicher)
    for u in verloren:  # jede, die herausfällt, gehört zu einem Verlauf, dessen neueste Nachricht von dir kommt
        verlauf = speicher._verlauf_ids(u)
        neueste = speicher.db.execute(
            "SELECT richtung FROM nachrichten WHERE unterhaltung_id IN (" + ",".join("?" * len(verlauf)) + ") ORDER BY zeit DESC, id DESC LIMIT 1",
            verlauf).fetchone()
        assert neueste["richtung"] == "ausgehend", "fällt heraus, obwohl die neueste Nachricht des Verlaufs nicht von dir ist"
    assert not _wartet(speicher) - vorher  # und es kommt nichts hinzu, was vorher nicht wartete


@pytest.mark.parametrize("browser", BROWSER)
async def test_ja_laesst_die_sammeladresse_eigen_wie_die_karte_unter_personen(dienst, monat, browser):  # #415, Entwurf A gilt auch hier
    from datetime import date, timedelta

    from test_oberflaeche_personen import _niko
    speicher, _ = monat
    tag = (date.today() - timedelta(days=3)).isoformat()
    persoenlich, support, portal = "niko@berger-design.example", "support@berger-design.example", "berger-design@hilfe-portal.example"
    for nummer, (adresse, text) in enumerate(((persoenlich, "Anbei die Entwürfe."), (support, "Ihr Ticket ist eingegangen."), (portal, "Neue Antwort."))):
        _niko(speicher, adresse, text, "niko-" + str(nummer), f"{tag}T09:1{nummer}:00+01:00")
    von = {a: next(p["id"] for p in speicher.personen() if any(k["wert"] == a for k in p["kennungen"])) for a in (persoenlich, support, portal)}
    speicher.personen_zusammenfuehren(von[support], von[portal])
    (v,) = [v for v in speicher.vorschlaege(fuer_claude=True) if {p["id"] for p in v["personen"]} == {von[persoenlich], von[support]}]
    speicher.vorschlag_beurteilen(v["id"], "zweifel", "Gleicher Name, aber support@ ist eine Sammeladresse.", [])
    eintrag = next(u["id"] for u in speicher.unterhaltungen(anzahl=200)["unterhaltungen"]
                   if any((b["person"] or {}).get("id") == von[persoenlich] and not b["eigen"] for b in u["beteiligte"]))
    async with seite(dienst, browser, angemeldet=True, pfad=f"/#/unterhaltung/{eintrag}") as s:
        await s.wait_for_selector(FRAGE)
        await s.locator(FRAGE).get_by_role("button", name=t("web.dieselbe.ja"), exact=True).click()
        await s.wait_for_selector(FRAGE, state="detached")
    niko = next(p for p in speicher.personen() if any(k["wert"] == persoenlich for k in p["kennungen"]))
    assert sorted(k["wert"] for k in niko["kennungen"]) == sorted([persoenlich, portal])  # die Sammeladresse bleibt eigener Kontakt
