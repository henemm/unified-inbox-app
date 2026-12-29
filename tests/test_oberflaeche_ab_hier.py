"""„Ab hier gehört nichts mehr dazu“ vom Weg des Betreibers aus (#616): Im Chat mit einer Bekannten entstand im Mai ein Vorgang; im Dezember
ordnet der Eingangslauf die Weihnachtsgrüße und alles danach über die Auszüge demselben Vorgang zu. Der Betreiber öffnet die Unterhaltung,
tippt auf den ersten Gruß und trennt dort. An der Trennstelle erscheint eine Linie mit „Rückgängig“, die nach kurzer Zeit verschwindet; die
Nachrichten bleiben im Chat, die Marke „Vorgang“ fällt weg, und was danach kommt, gehört auch nicht mehr dazu. Alle Daten sind erfunden."""
import itertools

import pytest

from inbox.regeln import Fehler
from test_oberflaeche import BROWSER, HANDY, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import monat  # noqa: F401 – monat ist eine Fixture
from test_oberflaeche_gehoert_nicht_dazu import NAME, _bild, _zeit

_nr = itertools.count(1)
LINIE = ".trennstelle"


def _nachricht(speicher, konto: int, text: str, tage: int) -> int:
    mira = {"art": "telefon", "wert": "+4915209990072", "name": "Mira Kessler"}
    roh = {"kennung": f"w616-{next(_nr)}", "zeit": _zeit(tage), "betreff": "", "text": text, "anhaenge": [], "richtung": "eingehend",
           "unterhaltung": {"kennung": "chat-mira-616", "art": "direkt", "beteiligte": [mira]}, "von": mira}
    return speicher.rohnachricht_aufnehmen(konto, roh)["nachricht"]


@pytest.fixture
def chat(monat):
    speicher, _ = monat
    konto = speicher.konto_anlegen({"kanal": "whatsapp", "kurzname": "wa616", "bezeichnung": "WhatsApp"})["id"]
    mai = [_nachricht(speicher, konto, "Hast du die Unterlagen für den Mietvertrag Gartenstraße 7 schon?", 220),
           _nachricht(speicher, konto, "Den Mietvertrag unterschreibe ich am Freitag.", 219)]
    v = speicher.vorgang_anlegen(NAME, mai)["id"]
    for n in mai:
        speicher.extrakt_setzen(n, "Zum Mietvertrag.", vorgang=v)
    dezember = [_nachricht(speicher, konto, "Frohe Weihnachten euch allen!", 5), _nachricht(speicher, konto, "Kommt ihr Silvester vorbei?", 4)]
    for n in dezember:
        speicher.extrakt_setzen(n, "Privat.", vorgang=v)   # der Eingangslauf hat sie falsch dem Vorgang aus dem Mai zugeordnet
    return speicher, konto, v, speicher.nachricht(mai[0])["unterhaltung"], mai, dezember


async def _knopf(s, nachricht: int, text: str):
    """Tipp auf die Nachricht: unter ihr erscheinen Datum und Knöpfe; gibt den gesuchten Knopf zurück."""
    karte = s.locator(f'.detail [data-id="{nachricht}"]')
    await karte.wait_for()
    if not await karte.locator(".genau-zusatz").count():
        await karte.locator(".text").first.click()
    return karte.get_by_role("button", name=text, exact=True)


@pytest.mark.parametrize("browser", BROWSER)
async def test_ab_hier_in_der_unterhaltung_mit_rueckgaengig(dienst, chat, browser):
    speicher, konto, v, u, mai, dezember = chat
    gruss = dezember[0]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/unterhaltung/{u}") as s:
        marke = s.locator(".detail .marke.vorgang")
        await marke.wait_for()
        # Die älteste Nachricht des Vorgangs hat nur „Gehört nicht dazu“: ab ihr bliebe nichts im Vorgang.
        assert await (await _knopf(s, mai[0], t("web.vorgaenge.ab_hier"))).count() == 0
        assert await (await _knopf(s, mai[0], t("web.vorgaenge.gehoert_nicht_dazu"))).count() == 1
        knopf = await _knopf(s, gruss, t("web.vorgaenge.ab_hier"))
        await _bild(s, "616-1-unterhaltung-tipp.png", browser)
        await knopf.click()

        linie = s.locator(f".detail {LINIE}")
        await linie.wait_for()
        assert NAME in await linie.inner_text()
        # die Linie steht an der Trennstelle: direkt unter dem ersten Gruß (das Neueste steht oben)
        assert await s.locator(f'.detail [data-id="{gruss}"] + {LINIE}').count() == 1
        await marke.wait_for(state="detached")
        assert speicher.unterhaltung(u)["vorgang"] is None
        assert set(dezember).isdisjoint(speicher.vorgang_nachrichten_ids(v))
        await _bild(s, "616-2-unterhaltung-linie.png", browser)

        await linie.get_by_role("button", name=t("web.handgriff.rueckgaengig")).click()   # Rückgängig stellt alles her
        await linie.wait_for(state="detached")
        await marke.wait_for()
        assert set(dezember) <= set(speicher.vorgang_nachrichten_ids(v))

        await (await _knopf(s, gruss, t("web.vorgaenge.ab_hier"))).click()               # erneut trennen und die Linie ausblenden lassen
        await linie.wait_for()
        await linie.wait_for(state="detached", timeout=15000)
        for n in mai + dezember:                                                           # der Chat bleibt vollständig
            assert await s.locator(f'.detail [data-id="{n}"]').count() == 1
        assert await marke.count() == 0
        await _bild(s, "616-3-unterhaltung-nachher.png", browser)

    spaeter = _nachricht(speicher, konto, "Guten Rutsch!", 1)                              # was danach kommt, gehört auch nicht dazu
    with pytest.raises(Fehler) as f:                                                       # der nächste Eingangslauf ordnet es nicht zu
        speicher.extrakt_setzen(spaeter, "Privat.", vorgang=v)
    assert f.value.code == "zuordnung_zurueckgenommen"
    speicher.extrakt_setzen(spaeter, "Privat.")
    assert spaeter not in speicher.vorgang_nachrichten_ids(v)
    assert set(speicher.vorgang_nachrichten_ids(v)) == set(mai)


@pytest.mark.parametrize("browser", BROWSER)
async def test_ab_hier_in_der_zeitleiste_blass_dann_weg(dienst, chat, browser):
    speicher, _, v, _, mai, dezember = chat
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        leiste = s.locator('[data-abschnitt="zeitleiste"]')
        await leiste.locator(f'[data-id="{dezember[1]}"]').wait_for()
        await (await _knopf(s, dezember[0], t("web.vorgaenge.ab_hier"))).click()
        linie = leiste.locator(LINIE)
        await linie.wait_for()
        for n in dezember:                                                                 # sofort blass, noch zu sehen
            await leiste.locator(f'li.abgetrennt [data-id="{n}"]').wait_for()
        assert await leiste.locator(f'li.abgetrennt [data-id="{mai[1]}"]').count() == 0
        await _bild(s, "616-4-vorgang-blass.png", browser)
        await linie.wait_for(state="detached", timeout=15000)                              # dann blenden sie mit der Linie aus
        await s.wait_for_function("(id) => !document.querySelector(`[data-abschnitt=zeitleiste] [data-id=\"${id}\"]`)", arg=str(dezember[1]))
        for n in mai:
            await leiste.locator(f'[data-id="{n}"]').wait_for()
        await _bild(s, "616-5-vorgang-nachher.png", browser)
    assert set(speicher.vorgang_nachrichten_ids(v)) == set(mai)
