"""#451: Ein Termin, den jemand über den Buchungslink des Betreibers gebucht hat, bekommt die Mail mit dem Link als vermutete
Herkunft (feste Regel als Nulllinie, Grundlage `buchungslink`). Alle Daten sind erfunden."""
import pytest

from inbox import morgen, regeln
from inbox.__main__ import _herkunft_befehl
from inbox.regeln import Fehler

ICH = {"art": "mail", "wert": "robin@keller.example", "name": "Robin Keller"}
JONAS = {"art": "mail", "wert": "jonas@beispiel.example", "name": "Jonas Beispiel"}
LENA = {"art": "mail", "wert": "lena@muster.example", "name": "Lena Muster"}
LINK = "Lass uns gerne sprechen: https://calendar.app.google/AbCdEf12345 – such dir einen Termin aus."
TITEL = "25min mit Robin (Jonas Beispiel)"
nr = iter(range(1, 1000))


def mail(post, s, zeit="2026-12-16T08:00:00Z", text=LINK, an=(JONAS,), von=ICH, richtung="ausgehend"):
    n = next(nr)
    return s.rohnachricht_aufnehmen(post, {
        "kennung": f"<b{n}@keller.example>", "unterhaltung": {"kennung": f"intro-{n}", "titel": "Intro Jonas und Robin", "art": "direkt"},
        "zeit": zeit, "richtung": richtung, "von": von, "an": list(an), "betreff": "Re: Intro Jonas und Robin", "text": text})["nachricht"]


@pytest.fixture
def welt(speicher):
    s = speicher
    s.eigene_kennung_anlegen(ICH)
    post = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-a", "bezeichnung": "Mail A"})["id"]
    kal = s.konto_anlegen({"kanal": "kalender", "kurzname": "kal-a", "bezeichnung": "Kalender A"})["id"]

    def termin(titel=TITEL, beginn="2027-01-07T10:30:00Z", kennung=None, **mehr):
        roh = {"kennung": kennung or f"buchung-{next(nr)}", "titel": titel, "beginn": beginn, "ende": beginn.replace("10:30", "10:55"),
               "veranstalter": ICH, "teilnehmer": [ICH, JONAS], **mehr}
        return s.termin_aufnehmen(kal, roh)["termin"]
    return s, post, termin


def herkunft(s, termin):
    return [(h["nachricht"]["id"], h["stufe"], h["grundlage"], h["wer"]) for h in s.termin(termin)["herkunft"]]


def test_buchungslink_ergibt_vermutete_herkunft_mit_beleg(welt):
    s, post, termin = welt
    beleg = mail(post, s)
    t = termin()
    assert herkunft(s, t) == [(beleg, "vermutet", "buchungslink", "dienst")]
    assert s.termin(t)["herkunft_stufe"] == "vermutet"
    assert next(x for x in s.termine(fuer_claude=True) if x["id"] == t)["herkunft_stufe"] == "vermutet"


def test_die_letzte_mail_mit_link_vor_dem_termin_zaehlt(welt):
    s, post, termin = welt
    mail(post, s, zeit="2026-12-10T08:00:00Z")
    spaeter = mail(post, s, zeit="2026-12-17T19:00:00Z", text="Hier noch einmal: calendly.com/robin-keller/25min")
    mail(post, s, zeit="2027-01-08T08:00:00Z")  # nach dem Termin
    assert [h[0] for h in herkunft(s, termin())] == [spaeter]


@pytest.mark.parametrize("fall", ["ohne_link", "andere_person", "rundmail", "eingehend", "nach_dem_termin", "zu_alt",
                                  "titel_ohne_namen", "serie", "fremder_veranstalter"])
def test_ohne_alle_merkmale_bleibt_die_herkunft_unbekannt(welt, fall):
    s, post, termin = welt
    viele = [JONAS] + [{"art": "mail", "wert": f"person{i}@muster.example"} for i in range(3)]
    angaben = {"ohne_link": {"text": "Lass uns gerne sprechen, wann passt es dir?"}, "andere_person": {"an": [LENA]},
               "rundmail": {"an": viele}, "eingehend": {"von": JONAS, "an": [ICH], "richtung": "eingehend"},
               "nach_dem_termin": {"zeit": "2027-01-08T08:00:00Z"}, "zu_alt": {"zeit": "2026-08-01T08:00:00Z"}}.get(fall, {})
    mail(post, s, **angaben)
    mehr = {"titel_ohne_namen": {"titel": "25min mit Robin"}, "serie": {"folge": "2027-01-07T10:30:00Z"},
            "fremder_veranstalter": {"veranstalter": LENA}}.get(fall, {})
    t = termin(**mehr)
    assert herkunft(s, t) == [] and s.termin(t)["herkunft_stufe"] == "unbekannt"


def test_sichere_und_verworfene_herkunft_bleiben(welt):
    s, post, termin = welt
    beleg = mail(post, s)
    t = termin(kennung="buchung-fest")
    h = s.termin(t)["herkunft"][0]["id"]
    s.herkunft_entscheiden(h, bestaetigen=False)
    assert s.buchungslinks_bewerten()["neu"] == 0
    assert herkunft(s, t) == []  # verworfen kommt nicht wieder
    einladung = s.rohnachricht_aufnehmen(post, {
        "kennung": "<einladung@keller.example>", "unterhaltung": {"kennung": "einl", "titel": "Einladung", "art": "direkt"},
        "zeit": "2026-12-18T08:00:00Z", "von": JONAS, "an": [ICH], "betreff": "Einladung", "text": "Bis dann.", "termin_kennung": "buchung-zwei"})
    t2 = termin(kennung="buchung-zwei")
    assert herkunft(s, t2) == [(einladung["nachricht"], "sicher", "einladung", "dienst")]  # eine Einladung genügt, keine Vermutung dazu
    assert beleg


def test_bestand_neu_bewerten_findet_spaeter_aufgenommene_mails(welt):
    s, post, termin = welt
    t = termin()
    assert herkunft(s, t) == []
    beleg = mail(post, s)  # die Mail kam erst nach dem Termin in die Datenbank (anderes Konto, späterer Abruf)
    assert s.buchungslinks_bewerten() == {"termine": 1, "neu": 1, "unbekannt_vorher": 1, "unbekannt_nachher": 0}
    assert herkunft(s, t) == [(beleg, "vermutet", "buchungslink", "dienst")]
    assert s.buchungslinks_bewerten()["neu"] == 0  # zweimal ändert nichts
    assert "1" in _herkunft_befehl(s, ["buchungslink"])
    with pytest.raises(Fehler):
        _herkunft_befehl(s, ["anders"])


def test_bestaetigen_geht_wie_bei_jeder_vermutung(welt):
    s, post, termin = welt
    mail(post, s)
    t = termin()
    s.herkunft_entscheiden(s.termin(t)["herkunft"][0]["id"], bestaetigen=True)
    assert s.termin(t)["herkunft_stufe"] == "bestaetigt"


@pytest.mark.parametrize("text, ja", [
    ("https://calendar.app.google/AbC123", True), ("calendar.google.com/calendar/u/0/appointments/schedules/AcZ", True),
    ("https://calendly.com/robin/30min", True), ("https://cal.com/robin", True), ("https://zcal.co/robin", True),
    ("https://savvycal.com/robin/chat", True), ("https://tidycal.com/robin/15", True), ("https://meetings.hubspot.com/robin", True),
    ("https://outlook.office.com/bookwithme/user/abc", True), ("https://robin.youcanbook.me", True),
    ("https://www.local.com/robin", False), ("https://calendar.google.com/calendar/event?eid=abc", False), ("Ruf mich an", False)])
def test_buchungslinks_der_bekannten_dienste(text, ja):
    assert regeln.buchungslink(text) is ja


@pytest.mark.parametrize("titel, ja", [("25min (Jonas Beispiel)", True), ("Kennenlernen (jonas beispiel, Firma)", True),
                                       ("Seite (Joanna Meier)", False), ("Seite", False), ("", False)])
def test_name_der_buchenden_person_in_der_klammer(titel, ja):
    assert regeln.gebucht_von(titel, ["Jonas Beispiel"]) is ja
    assert regeln.gebucht_von("Seite (Joanna Meier)", ["Ann"]) is False


def test_beginn_im_jahr_eins_bricht_nichts_ab(welt):
    s, post, termin = welt
    t = termin(beginn="0001-01-02T10:30:00Z")
    assert herkunft(s, t) == [] and s.buchungslinks_bewerten()["neu"] == 0


def test_morgen_sitzung_vermutet_herkunft_von_selbst():
    assert "herkunft_vorschlagen" in morgen.WERKZEUGE
    assert "herkunft_vorschlagen" in morgen.ANWEISUNG and "buchungslink" not in morgen.WERKZEUGE
