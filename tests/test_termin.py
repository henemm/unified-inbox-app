"""Paket 6e: ein einzelner Termin mit Herkunft, Vorgeschichte je Teilnehmer und Offenem rund um den Termin.
Alle Daten sind erfunden."""
import pytest

from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler

SCHLUESSEL = "beispiel-schluessel-fuer-tests"
MIT = {"Authorization": f"Bearer {SCHLUESSEL}"}
JETZT = "2026-11-30T12:00:00+01:00"


def fehler(code):
    return pytest.raises(Fehler, match=f"^{code}$")


@pytest.fixture
def welt(speicher):
    """Mail und Signal; Ida (Mail und Signal) und Ben (nur Mail) sind eingeladen, dazu ich. Ida hat zuerst per Mail geschrieben,
    später per Signal; auf Ida warte ich, auf mich wartet Ben."""
    s = speicher
    mail = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-a", "bezeichnung": "Mail A"})["id"]
    signal = s.konto_anlegen({"kanal": "signal", "kurzname": "sig-a", "bezeichnung": "Signal A"})["id"]
    kalender = s.konto_anlegen({"kanal": "kalender", "kurzname": "kal-a", "bezeichnung": "Kalender A"})["id"]
    s.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    ida = {"art": "mail", "wert": "ida.sommer@lindenhof.example", "name": "Ida Sommer"}
    ben = {"art": "mail", "wert": "ben.wolf@lindenhof.example", "name": "Ben Wolf"}
    ich = {"art": "mail", "wert": "robin@keller.example"}

    def mail_von(nr, von, an, zeit, text, **mehr):
        return s.rohnachricht_aufnehmen(mail, {
            "kennung": f"<m{nr}@lindenhof.example>", "unterhaltung": {"kennung": f"f{nr}", "titel": "Hoffest", "art": "direkt"},
            "zeit": zeit, "von": von, "an": [an], "betreff": "Hoffest", "text": text, **mehr})

    mail_von(1, ida, ich, "2026-10-01T09:00:00+02:00", "Hallo Robin.")
    mail_von(2, ida, ich, "2026-11-05T09:00:00+01:00", "Einladung zum Hoffest.", termin_kennung="hoffest-1")
    mail_von(3, ich, ida, "2026-11-20T09:00:00+01:00", "Kommst du am Samstag?")
    mail_von(4, ben, ich, "2026-11-10T09:00:00+01:00", "Kann ich etwas mitbringen?")
    termin = s.termin_aufnehmen(kalender, {
        "kennung": "hoffest-1", "titel": "Hoffest", "beginn": "2026-12-05T15:00:00+01:00", "ende": "2026-12-05T18:00:00+01:00",
        "teilnehmer": [ich, ida, ben]})["termin"]
    return s, termin


def teilnehmer(t, wert):
    return next(k for k in t["teilnehmer"] if k["wert"] == wert)


def test_termin_liefert_denselben_kopf_wie_die_liste(welt):
    s, termin = welt
    t = s.termin(termin, jetzt=JETZT)
    kopf = next(x for x in s.termine() if x["id"] == termin)
    assert {k: v for k, v in t.items() if k in kopf and k != "teilnehmer"} == {k: v for k, v in kopf.items() if k != "teilnehmer"}
    assert t["herkunft_stufe"] == "sicher" and len(t["herkunft"]) == 1


def test_je_teilnehmer_seit_wann_kanaele_zuletzt(welt):
    s, termin = welt
    t = s.termin(termin, jetzt=JETZT)
    ida = teilnehmer(t, "ida.sommer@lindenhof.example")["kontakt"]
    assert ida["erster"] == "2026-10-01T07:00:00Z" and ida["letzter"] == "2026-11-20T08:00:00Z"
    assert ida["kanaele"] == ["mail"] and ida["unterhaltungen"] == 3
    ben = teilnehmer(t, "ben.wolf@lindenhof.example")["kontakt"]
    assert ben["erster"] == ben["letzter"] == "2026-11-10T08:00:00Z" and ben["unterhaltungen"] == 1


def test_eigene_kennung_hat_keinen_kontakt(welt):
    s, termin = welt
    assert teilnehmer(s.termin(termin, jetzt=JETZT), "robin@keller.example")["kontakt"] is None


def test_offenes_rund_um_den_termin(welt):
    s, termin = welt
    offen = s.termin(termin, jetzt=JETZT)["offen"]

    def mit(liste):
        return {k["wert"] for u in liste for k in u["beteiligte"]} - {"robin@keller.example"}
    # Idas Fäden bilden einen Verlauf (#382): seine neueste zählende Nachricht ist meine, er wartet nicht mehr auf mich
    assert mit(offen["wartet_auf_mich"]) == {"ben.wolf@lindenhof.example"}
    assert len(offen["wartet_auf_mich"]) == 1
    assert mit(offen["ich_warte"]) == {"ida.sommer@lindenhof.example"}


def test_unbekannter_und_abgesagter_termin(welt):
    s, termin = welt
    with fehler("unbekannt"):
        s.termin(9999)
    s.db.execute("UPDATE termine SET abgesagt = 1 WHERE id = ?", (termin,))
    with fehler("unbekannt"):
        s.termin(termin)


def test_fuer_claude_fehlt_was_ausgenommen_ist(welt):
    s, termin = welt
    ida = s.db.execute("SELECT person_id FROM kennungen WHERE wert = 'ida.sommer@lindenhof.example'").fetchone()[0]
    s.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE kanal = 'mail'")
    t = s.termin(termin, fuer_claude=True, jetzt=JETZT)
    assert t["herkunft"] == [] and all(k["kontakt"] in (None, {"erster": None, "letzter": None, "kanaele": [], "unterhaltungen": 0})
                                       for k in t["teilnehmer"])
    assert t["offen"] == {"wartet_auf_mich": [], "ich_warte": []} and ida


def test_verborgene_person_macht_den_termin_fuer_claude_unbekannt(welt):
    s, termin = welt
    s.db.execute("UPDATE kennungen SET verborgen = 1 WHERE wert = 'ben.wolf@lindenhof.example'")
    with fehler("unbekannt"):
        s.termin(termin, fuer_claude=True)


async def test_schnittstelle_liefert_den_termin(aiohttp_client, welt):
    s, termin = welt
    client = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), s))
    antwort = await client.get(f"/api/termine/{termin}", headers=MIT)
    assert antwort.status == 200
    t = (await antwort.json())["termin"]
    assert t["id"] == termin and "offen" in t and teilnehmer(t, "ida.sommer@lindenhof.example")["kontakt"]["kanaele"] == ["mail"]
    assert (await client.get("/api/termine/9999", headers=MIT)).status == 404


def test_beleg_nennt_absender_und_kanal(welt):  # #50
    s, termin = welt
    beleg = s.termin(termin, jetzt=JETZT)["herkunft"][0]["nachricht"]
    assert beleg["kanal"] == "mail" and beleg["richtung"] == "eingehend"
    assert (beleg["von"]["name"], beleg["von"]["wert"], beleg["von"]["eigen"]) == ("Ida Sommer", "ida.sommer@lindenhof.example", False)
    assert s.termine()[0]["herkunft"][0]["nachricht"]["von"]["name"] == "Ida Sommer"  # Liste und Termin über dieselbe Methode


def test_beleg_eigene_nachricht_und_fehlender_absender(welt):  # #50
    s, termin = welt
    s.db.execute("UPDATE nachrichten SET absender_id = (SELECT id FROM kennungen WHERE eigen = 1) WHERE termin_kennung = 'hoffest-1'")
    von = s.termin(termin, jetzt=JETZT)["herkunft"][0]["nachricht"]["von"]
    assert von["eigen"] is True
    s.db.execute("UPDATE nachrichten SET absender_id = NULL WHERE termin_kennung = 'hoffest-1'")
    assert s.termin(termin, jetzt=JETZT)["herkunft"][0]["nachricht"]["von"] is None


def test_beleg_absender_aus_ausgenommener_quelle_fehlt_fuer_claude(welt):  # #50
    s, termin = welt
    assert "Ida Sommer" in str(s.termin(termin, fuer_claude=True, jetzt=JETZT)["herkunft"])
    s.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE kanal = 'mail'")
    assert s.termin(termin, fuer_claude=True, jetzt=JETZT)["herkunft"] == []
    assert all(x["herkunft"] == [] for x in s.termine(fuer_claude=True))
    assert s.termin(termin, jetzt=JETZT)["herkunft"][0]["nachricht"]["von"]["name"] == "Ida Sommer"  # die Web-App sieht es weiter
