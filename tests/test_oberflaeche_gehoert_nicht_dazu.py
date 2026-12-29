"""„Gehört nicht dazu“ vom Weg des Betreibers aus (#615): Eine Bekannte schreibt zu Weihnachten in einem Chat, in dem im Mai ein Vorgang
entstand; der Eingangslauf ordnet den Gruß über den Auszug dem Vorgang aus dem Mai zu (so entstehen die meisten Zuordnungen im Betrieb,
nicht über `vorgang_zuordnen`). Der Betreiber sieht das in der Inbox-Zeile am Handy, nimmt die Nachricht heraus, und danach ist sie
überall weg und kommt nach einem neuen Eingangslauf nicht wieder. Alle Daten sind erfunden."""
import itertools
import os
from datetime import datetime, timedelta, timezone

import pytest

from inbox.regeln import Fehler
from test_oberflaeche import BROWSER, HANDY, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import ZEILEN, eingang, monat  # noqa: F401 – monat ist eine Fixture

NAME = "Mietvertrag Gartenstraße 7"
GRUSS = "Frohe Weihnachten euch allen und einen guten Rutsch!"
_nr = itertools.count(1)


def _bild(s, name, browser):
    """Mit GEHOERT_BILDER (Ordner) legt der erste Browser Bilder der Schritte ab, als Beleg fürs Issue."""
    ordner = os.environ.get("GEHOERT_BILDER")
    return s.screenshot(path=os.path.join(ordner, name)) if ordner and browser == BROWSER[0] else _nichts()


async def _nichts():
    return None


def _zeit(tage: int, stunde: int = 10) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=tage)).replace(hour=stunde, minute=0, second=0, microsecond=0).isoformat()


def chat_nachricht(speicher, konto: int, text: str, tage: int, ausgehend: bool = False) -> int:
    """Eine Chat-Nachricht, wie der Abrufer sie liefert, im Chat mit der erfundenen Mira Kessler."""
    mira = {"art": "telefon", "wert": "+4915209990071", "name": "Mira Kessler"}
    roh = {"kennung": f"w615-{next(_nr)}", "zeit": _zeit(tage), "betreff": "", "text": text, "anhaenge": [],
           "richtung": "ausgehend" if ausgehend else "eingehend",
           "unterhaltung": {"kennung": "chat-mira-615", "art": "direkt", "beteiligte": [mira]},
           "von": {"art": "telefon", "wert": "+4915209990001"} if ausgehend else mira}
    return speicher.rohnachricht_aufnehmen(konto, roh)["nachricht"]


@pytest.fixture
def weihnachtsgruss(monat):
    """Der Chat mit Mira: im Mai zwei Nachrichten zum Mietvertrag (Vorgang mit Auszügen, Akte und Punkt, wie der Eingangslauf sie anlegt),
    zu Weihnachten ein Gruß, dessen Auszug der Eingangslauf mit dem Vorgang aus dem Mai geschrieben hat."""
    speicher, _ = monat
    konto = speicher.konto_anlegen({"kanal": "whatsapp", "kurzname": "wa615", "bezeichnung": "WhatsApp"})["id"]
    speicher.eigene_kennung_anlegen({"art": "telefon", "wert": "+4915209990001"})
    mai = [chat_nachricht(speicher, konto, "Hast du die Unterlagen für den Mietvertrag Gartenstraße 7 schon?", 220),
           chat_nachricht(speicher, konto, "Den Mietvertrag unterschreibe ich am Freitag.", 219)]
    v = speicher.vorgang_anlegen(NAME, mai)["id"]
    speicher.extrakt_setzen(mai[0], "Fragt nach den Unterlagen zum Mietvertrag.", vorgang=v)
    speicher.extrakt_setzen(mai[1], "Unterschreibt den Mietvertrag am Freitag.", vorgang=v)
    gruss = chat_nachricht(speicher, konto, GRUSS, 4)
    speicher.extrakt_setzen(gruss, "Wünscht frohe Weihnachten.", vorgang=v)   # der Eingangslauf: „mit Vorgang, wenn sie klar dazugehören“
    speicher.akte_schreiben("vorgang", v, "**Stand:** Mietvertrag unterschrieben, Mira meldet sich zu Weihnachten.", mai + [gruss])
    speicher.punkt_schreiben(v, "vereinbart", "Unterschrift am Freitag", [mai[1], gruss])
    u = speicher.nachricht(gruss)["unterhaltung"]
    return speicher, v, u, mai, gruss


@pytest.mark.parametrize("browser", BROWSER)
async def test_gehoert_nicht_dazu_vom_eintrag_aus_und_danach_ueberall_weg(dienst, weihnachtsgruss, browser):
    speicher, v, u, mai, gruss = weihnachtsgruss
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        zeile = s.locator(ZEILEN).filter(has=s.locator(f'a[href="#/unterhaltung/{u}"]'))
        marke = zeile.locator(".hinweis[data-hinweis='vorgang']")
        await marke.wait_for()                                    # so sieht der Betreiber die falsche Zuordnung
        await _bild(s, "1-eingang-vorher.png", browser)
        await marke.click()
        await s.wait_for_function("(h) => location.hash === h", arg=f"#/vorgaenge/{v}")
        leiste = s.locator('[data-abschnitt="zeitleiste"]')
        karte = leiste.locator(f'[data-id="{gruss}"]')
        await karte.wait_for()
        await karte.locator(".text").first.click()
        await karte.scroll_into_view_if_needed()
        await _bild(s, "2-vorgang-gehoert-nicht-dazu.png", browser)
        await karte.get_by_role("button", name=t("web.vorgaenge.gehoert_nicht_dazu")).click()
        await s.wait_for_function("(id) => !document.querySelector(`[data-abschnitt=zeitleiste] [data-id=\"${id}\"]`)", arg=str(gruss),
                                  timeout=15000)   # nach der Linie mit „Rückgängig“ (#616)
        assert GRUSS not in await s.locator(".detail").inner_text()

        await s.goto(s.url.split("#")[0] + "#/eingang")             # zurück in die Inbox: der Eintrag nennt den Vorgang nicht mehr
        await eingang(s)
        await zeile.wait_for()
        assert await zeile.locator(".hinweis[data-hinweis='vorgang']").count() == 0
        await _bild(s, "3-eingang-nachher.png", browser)
        await s.goto(s.url.split("#")[0] + f"#/unterhaltung/{u}")    # und die Unterhaltung auch nicht
        await s.locator(f'.detail [data-id="{gruss}"]').wait_for()
        assert await s.locator(".detail .marke.vorgang").count() == 0

    seite_v = speicher.vorgang_seite(v)
    assert gruss not in {n["id"] for n in seite_v["chat"]["nachrichten"]}
    assert gruss not in seite_v["belege"] and gruss not in seite_v["akte"]["belege"]
    assert all(gruss not in p["belege"] for p in seite_v["punkte"])
    assert speicher.unterhaltung(u)["vorgang"] is None

    # Der nächste Eingangslauf: Der Auszug mit dem Vorgang, die Zuordnung und neue Belege mit dem Gruß lehnt der Dienst ab.
    for versuch in (lambda: speicher.extrakt_setzen(gruss, "Wünscht frohe Weihnachten.", vorgang=v),
                    lambda: speicher.vorgang_zuordnen(v, gruss, [mai[0]], "Gleicher Chat."),
                    lambda: speicher.akte_schreiben("vorgang", v, "**Stand:** wieder mit Gruß.", mai + [gruss]),
                    lambda: speicher.punkt_schreiben(v, "offen", "Antwort auf den Gruß", [gruss])):
        with pytest.raises(Fehler) as f:
            versuch()
        assert f.value.code == "zuordnung_zurueckgenommen"
    speicher.extrakt_setzen(gruss, "Wünscht frohe Weihnachten.")      # ohne Vorgang bleibt der Auszug erlaubt
    assert speicher.unterhaltung(u)["vorgang"] is None
    assert gruss not in speicher.vorgang_nachrichten_ids(v)
    assert {"art": "vorgang", "gegenstand": v} in [{k: a[k] for k in ("art", "gegenstand")} for a in speicher.akten_neuschreiben()]
