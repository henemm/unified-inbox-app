"""Der Job nach dem Abruf eines Google-Kalenders (inbox/parallel_job.py, Teil 2 von #76) gegen einen nachgestellten Dienst.

Die Kennungen AC-… beschreiben das Verhalten aus docs/specs/feature/termin-angaben-google-parallel.md. Alle Termine, Namen und
Adressen sind erfunden.
"""
import asyncio
from datetime import datetime, timezone

import pytest

from inbox import abruf_kalender, einstellungen, google_kalender, notiz_job, parallel_job, schreiben_google
from inbox.einstellungen import Kalender
from inbox.speicher import Speicher
from tests.google_schreiben import PFAD, GoogleSchreiben

JETZT = datetime(2026, 6, 10, 12, tzinfo=timezone.utc)
ICH = {"art": "mail", "wert": "robin@keller.example"}
JONAS = {"art": "mail", "wert": "jonas@lindenhof.example", "name": "Jonas Albrecht"}
LEA = {"art": "mail", "wert": "lea@hafen.example", "name": "Lea Brandt"}
WOHER = "bekannt seit März über LinkedIn"
UID = "b-1@google.com"


def orig(uid=UID, beginn="2026-06-12T10:00:00+02:00", ende="2026-06-12T11:00:00+02:00", gaeste=("jonas@lindenhof.example",), **mehr):
    koerper = {"kind": "calendar#event", "id": uid.split("@")[0], "status": "confirmed", "iCalUID": uid, "sequence": 0, "summary": "Besprechung",
               "start": {"dateTime": beginn, "timeZone": "Europe/Berlin"}, "end": {"dateTime": ende, "timeZone": "Europe/Berlin"},
               "organizer": {"email": "robin@keller.example", "self": True},
               "attendees": [{"email": "robin@keller.example", "self": True, "responseStatus": "accepted"},
                             *({"email": g, "responseStatus": "accepted"} for g in gaeste)]}
    return {**koerper, **mehr}


def zustaende(welt, konto):
    """Die Schreibzustände der Termine (ohne den Zustand des Kalenders selbst)."""
    return [z for z in welt.s.schreibzustaende(konto) if z["kennung"] != "__parallel__"]


def instanz(tag, stunde="10", uid="s-1@google.com"):
    return orig(uid, f"2026-06-{tag}T{stunde}:00:00+02:00", f"2026-06-{tag}T{int(stunde) + 1}:00:00+02:00", id=f"s-1_202606{tag}",
                recurringEventId="s-1", originalStartTime={"dateTime": f"2026-06-{tag}T{stunde}:00:00+02:00", "timeZone": "Europe/Berlin"})


class Welt:
    """Ein nachgestellter Google-Dienst, ein Speicher mit eigener Adresse und Personen, ein Kalender-Konto."""

    def __init__(self, tmp_path, monkeypatch):
        self.g, self.s, self.nr = GoogleSchreiben(), Speicher(str(tmp_path / "t.sqlite")), 0
        monkeypatch.setattr(google_kalender, "TOKEN_ADRESSE", self.g.adresse + "/token")
        self.s.eigene_kennung_anlegen(ICH)
        self.post = self.s.konto_anlegen({"kanal": "mail", "kurzname": "mail-a", "bezeichnung": "Mail A"})["id"]
        self.jonas = self.person(JONAS, "Angebot Carport")
        self.s.woher_setzen(self.jonas, WOHER)

    def person(self, von, titel):
        self.nr += 1
        self.s.rohnachricht_aufnehmen(self.post, {
            "kennung": f"<m{self.nr}@lindenhof.example>", "unterhaltung": {"kennung": f"d{self.nr}", "titel": titel, "art": "direkt"},
            "zeit": "2026-05-01T09:00:00+02:00", "von": von, "an": [ICH], "betreff": titel, "text": "Bis bald."})
        return next(p["id"] for p in self.s.personen() if any(k["wert"] == von["wert"] for k in p["kennungen"]))

    def zugang(self, parallel=True):
        return Kalender("kal-dienst", "google", self.g.adresse + PFAD, bezeichnung="Kalender Dienst", zeitzone="Europe/Berlin",
                        client_id="123-erfunden.apps.googleusercontent.com", client_geheimnis="erfundenes-geheimnis", erneuerung="1//erfunden",
                        parallel=parallel)

    def lauf(self, parallel=True, jetzt=JETZT):
        """Abruf und danach der Job, wie im Dienst."""
        zugang = self.zugang(parallel)
        konto = abruf_kalender.konto_einrichten(self.s, zugang)
        zahlen = asyncio.run(parallel_job.abrufen(self.s, konto, zugang, jetzt=jetzt))
        return konto, zahlen

    def parallele(self):
        return {k: e for k, e in self.g.ereignisse.items() if e["status"] != "cancelled" and "inbox_parallel" in e.get("extendedProperties", {}).get("private", {})}

    def schreibende(self, *verben):
        return [a for a in self.g.schreibende() if not verben or a[0] in verben]


@pytest.fixture
def welt(tmp_path, monkeypatch):
    w = Welt(tmp_path, monkeypatch)
    yield w
    w.g.schliessen()
    w.s.schliessen()


def test_ac1_ein_termin_mit_bekannter_person_bekommt_einen_stummen_parallel_termin_das_original_bleibt(welt):
    welt.g.quelle = [orig()]
    vorher = dict(welt.g.quelle[0])
    welt.lauf()
    (ereignis_id, e), = welt.parallele().items()
    assert ereignis_id == schreiben_google.kennung(UID, "")
    assert e["summary"] == "ⓘ Jonas Albrecht" and "attendees" not in e
    assert (e["start"]["dateTime"], e["end"]["dateTime"]) == ("2026-06-12T08:00:00Z", "2026-06-12T08:15:00Z")
    assert f"Jonas Albrecht · {WOHER} · zuletzt: Angebot Carport" in e["description"]
    assert welt.g.quelle[0] == vorher and [a[0] for a in welt.g.schreibende()] == ["POST"]


def test_ac1_der_abruf_uebernimmt_den_parallel_termin_nie_als_termin(welt):
    welt.g.quelle = [orig()]
    welt.lauf()
    welt.lauf()
    assert [t["titel"] for t in welt.s.termine()] == ["Besprechung"]


def test_ac2_zweiter_lauf_schreibt_nichts_und_legt_keine_dublette_an(welt):
    welt.g.quelle = [orig()]
    welt.lauf()
    welt.lauf()
    assert len(welt.schreibende()) == 1 and len(welt.parallele()) == 1


def test_ac3_verschiebt_der_organisator_folgt_der_parallel_termin_mit_gleicher_kennung(welt):
    welt.g.quelle = [orig()]
    welt.lauf()
    welt.g.quelle = [orig(beginn="2026-06-12T14:30:00+02:00", ende="2026-06-12T15:30:00+02:00")]
    welt.lauf()
    (ereignis_id, e), = welt.parallele().items()
    assert e["start"]["dateTime"] == "2026-06-12T12:30:00Z"
    assert [a[0] for a in welt.schreibende()] == ["POST", "PATCH"]


@pytest.mark.parametrize("wie", ["abgesagt", "abgelehnt"])
def test_ac3_absage_oder_ablehnung_loescht_den_parallel_termin(welt, wie):
    welt.g.quelle = [orig()]
    welt.lauf()
    if wie == "abgesagt":
        welt.g.quelle = []  # Google liefert abgesagte Termine nicht mehr
    else:
        welt.g.quelle = [orig(attendees=[{"email": "robin@keller.example", "self": True, "responseStatus": "declined"},
                                         {"email": "jonas@lindenhof.example", "responseStatus": "accepted"}])]
    welt.lauf()
    assert welt.parallele() == {} and [a[0] for a in welt.schreibende()] == ["POST", "DELETE"]


def test_ac4_serie_je_instanz_ein_eigener_parallel_termin_faellt_eine_weg_faellt_nur_ihrer(welt):
    welt.g.quelle = [instanz("12"), instanz("19")]
    welt.lauf()
    assert len(welt.parallele()) == 2
    welt.g.quelle = [instanz("12")]
    welt.lauf()
    assert list(welt.parallele()) == [schreiben_google.kennung("s-1@google.com", welt.s.termine()[0]["folge"])]


def test_ac5_ohne_bekannte_person_nur_intern_ganztags_oder_ausser_fenster_entsteht_nichts(welt):
    welt.g.quelle = [orig("a-1@google.com", gaeste=("unbekannt@irgendwo.example",)), orig("a-2@google.com", gaeste=()),
                     orig("a-3@google.com", start={"date": "2026-06-12"}, end={"date": "2026-06-13"}),
                     orig("a-4@google.com", beginn="2026-07-20T10:00:00+02:00", ende="2026-07-20T11:00:00+02:00")]
    welt.lauf()
    assert welt.g.schreibende() == [] and welt.parallele() == {}


def test_ac5_nicht_fuer_claude_und_vergessen_erscheinen_nie_nur_mit_ihnen_verschwindet_der_parallel_termin(welt):
    lea = welt.person(LEA, "Fahrplan")
    welt.g.quelle = [orig(gaeste=("jonas@lindenhof.example", "lea@hafen.example"))]
    welt.lauf()
    assert "Lea Brandt" in welt.parallele()[schreiben_google.kennung(UID, "")]["summary"]
    welt.s.person_aendern(lea, {"nicht_fuer_claude": True})
    welt.lauf()
    e = welt.parallele()[schreiben_google.kennung(UID, "")]
    assert "Lea" not in e["summary"] + e["description"]
    welt.s.person_vergessen(welt.jonas)
    welt.lauf()
    assert welt.parallele() == {}


def test_ac5_ein_konto_nicht_fuer_claude_wird_nie_beschrieben(welt):
    konto = abruf_kalender.konto_einrichten(welt.s, welt.zugang())
    welt.s.konto_nicht_fuer_claude(konto, True)
    welt.g.quelle = [orig()]
    welt.lauf()
    assert welt.g.schreibende() == []


def test_ac6_vom_betreiber_geloeschter_parallel_termin_bleibt_geloescht(welt):
    welt.g.quelle = [orig()]
    welt.lauf()
    welt.g.ereignisse[schreiben_google.kennung(UID, "")]["status"] = "cancelled"  # Betreiber löscht ihn
    welt.g.quelle = [orig(beginn="2026-06-12T14:00:00+02:00", ende="2026-06-12T15:00:00+02:00")]
    for _ in range(3):
        welt.lauf()
    assert welt.parallele() == {} and [a[0] for a in welt.schreibende()] == ["POST"]


def test_ac6_vom_betreiber_geaendert_wird_nicht_mehr_ueberschrieben_und_als_stoerung_gezaehlt(welt):
    welt.g.quelle = [orig()]
    konto, _ = welt.lauf()
    e = welt.g.ereignisse[schreiben_google.kennung(UID, "")]
    e["summary"], e["etag"] = "Von Hand umbenannt", '"von-hand"'
    welt.g.quelle = [orig(beginn="2026-06-12T14:00:00+02:00", ende="2026-06-12T15:00:00+02:00")]
    welt.lauf()
    welt.lauf()
    assert e["summary"] == "Von Hand umbenannt" and [a[0] for a in welt.schreibende()] == ["POST"]
    assert notiz_job.notiz_fehler(welt.s, konto) == 1


def test_ac7_vergangene_termine_werden_nicht_angefasst_ihr_parallel_termin_bleibt_als_verlauf(welt):
    welt.g.quelle = [orig()]
    konto, _ = welt.lauf()
    welt.lauf(jetzt=datetime(2026, 6, 13, 12, tzinfo=timezone.utc))
    assert len(welt.parallele()) == 1 and [a[0] for a in welt.schreibende()] == ["POST"]
    assert zustaende(welt, konto) == []


def test_ac8_schalter_nein_entfernt_alle_parallel_termine_auch_ohne_zustand_fremde_bleiben(welt):
    welt.g.quelle = [orig(), orig("a-2@google.com", beginn="2026-06-13T10:00:00+02:00", ende="2026-06-13T11:00:00+02:00")]
    konto, _ = welt.lauf()
    welt.g.fremd("zahnarzt-1")
    assert len(welt.parallele()) == 2
    for z in welt.s.schreibzustaende(konto):  # Zustand der Termine verloren: die Suche über den Merker findet sie trotzdem
        if z["kennung"] != "__parallel__":
            welt.s.schreibzustand_entfernen(konto, z["kennung"], z["folge"])
    welt.lauf(parallel=False)
    assert welt.parallele() == {} and len(welt.schreibende("DELETE")) == 2 and welt.g.ereignisse["zahnarzt-1"]["status"] == "confirmed"
    assert zustaende(welt, konto) == []


def test_ac8_schalter_nein_ohne_je_eingeschaltet_zu_sein_fragt_google_nichts(welt):
    welt.g.quelle = [orig()]
    welt.lauf(parallel=False)
    assert [a for a in welt.g.anfragen if a[0] != "GET" or "privateExtendedProperty" in a[1]] == []


def test_ac9_nur_parallel_termine_werden_geschrieben_nie_ein_fremder(welt):
    welt.g.fremd("zahnarzt-1")
    welt.g.quelle = [orig(), welt.g.ereignisse["zahnarzt-1"]]
    welt.lauf()
    welt.g.quelle = []
    welt.lauf()
    for verb, pfad, _, koerper in welt.g.schreibende():
        assert verb == "POST" and koerper["id"].startswith("ui") or schreiben_google.kennung(UID, "") in pfad
    assert welt.g.ereignisse["zahnarzt-1"]["summary"] == "Zahnarzt" and welt.g.ereignisse["zahnarzt-1"]["status"] == "confirmed"


def test_ac10_fehlende_berechtigung_laesst_den_abruf_gruen_und_legt_nach_behebung_an(welt):
    welt.g.status["POST"] = 403
    welt.g.quelle = [orig()]
    konto, _ = welt.lauf()
    assert [t["titel"] for t in welt.s.termine()] == ["Besprechung"]
    assert [z["fehler"] for z in zustaende(welt, konto)] == ["recht"] and notiz_job.notiz_fehler(welt.s, konto) == 1
    del welt.g.status["POST"]
    welt.lauf()
    assert len(welt.parallele()) == 1 and [z["fehler"] for z in zustaende(welt, konto)] == [""]


def test_ac10_ein_unerwarteter_fehler_im_job_laesst_den_abruf_gruen(welt, monkeypatch):
    def kaputt(*a, **k):
        raise RuntimeError("erfunden")
    monkeypatch.setattr(parallel_job, "_wunsch", kaputt)
    welt.g.quelle = [orig()]
    welt.lauf()
    assert [t["titel"] for t in welt.s.termine()] == ["Besprechung"]


def test_ac11_schalter_ist_je_kalender_einstellbar_vorgabe_nein():
    def lesen(parallel, art="google"):
        u = {"INBOX_KALENDER": "kal-dienst", "INBOX_KALENDER_KAL_DIENST_ART": art, "INBOX_KALENDER_KAL_DIENST_CLIENT_ID": "i",
             "INBOX_KALENDER_KAL_DIENST_CLIENT_GEHEIMNIS": "g", "INBOX_KALENDER_KAL_DIENST_ERNEUERUNG": "e"}
        if parallel is not None:
            u["INBOX_KALENDER_KAL_DIENST_PARALLEL"] = parallel
        return einstellungen._kalender(u)[0].parallel
    assert (lesen(None), lesen("nein"), lesen("ja")) == (False, False, True)
    with pytest.raises(einstellungen.Fehler):
        lesen("vielleicht")


def test_ac12_aus_und_wieder_an_legt_neu_an_ohne_in_jedem_lauf_ins_leere_zu_greifen(welt):
    welt.g.quelle = [orig()]
    welt.lauf()
    welt.lauf(parallel=False)
    assert welt.parallele() == {}
    for _ in range(3):
        welt.lauf()
    (ereignis_id, e), = welt.parallele().items()
    assert e["summary"] == "ⓘ Jonas Albrecht" and ereignis_id != schreiben_google.kennung(UID, "")
    assert [a[0] for a in welt.schreibende()] == ["POST", "DELETE", "POST"]  # kein Fehlschlag, keine Wiederholung


def test_ac12_faellt_die_person_weg_und_kommt_wieder_entsteht_der_parallel_termin_neu(welt):
    welt.g.quelle = [orig()]
    welt.lauf()
    welt.g.quelle = [orig(gaeste=("unbekannt@irgendwo.example",))]
    welt.lauf()
    assert welt.parallele() == {}
    welt.g.quelle = [orig()]
    for _ in range(3):
        welt.lauf()
    assert len(welt.parallele()) == 1 and [a[0] for a in welt.schreibende()] == ["POST", "DELETE", "POST"]
    welt.g.quelle = [orig(gaeste=("unbekannt@irgendwo.example",))]  # und ein zweites Mal
    welt.lauf()
    welt.g.quelle = [orig()]
    welt.lauf()
    assert len(welt.parallele()) == 1


def test_ac8_schalter_nein_entfernt_auch_wenn_nur_vergangene_parallel_termine_stehen(welt):
    welt.g.quelle = [orig()]
    konto, _ = welt.lauf()
    welt.lauf(jetzt=datetime(2026, 6, 13, 12, tzinfo=timezone.utc))  # der Termin ist vorbei, sein Zustand abgelegt
    assert len(welt.parallele()) == 1
    welt.lauf(parallel=False, jetzt=datetime(2026, 6, 13, 12, tzinfo=timezone.utc))
    assert welt.parallele() == {}


def test_ac7_nach_laengerer_pause_wird_kein_vergangener_parallel_termin_geloescht(welt):
    welt.g.quelle = [orig()]
    welt.lauf()
    welt.lauf(jetzt=datetime(2026, 6, 20, 12, tzinfo=timezone.utc))  # der Dienst stand eine Woche
    assert len(welt.parallele()) == 1 and [a[0] for a in welt.schreibende()] == ["POST"]


def test_ac2_bei_verlorenem_zustand_wird_ein_gleicher_termin_uebernommen_ein_geaenderter_nie_ueberschrieben(welt):
    welt.g.quelle = [orig(), orig("a-2@google.com", beginn="2026-06-13T10:00:00+02:00", ende="2026-06-13T11:00:00+02:00")]
    konto, _ = welt.lauf()
    welt.g.ereignisse[schreiben_google.kennung("a-2@google.com", "")]["summary"] = "Von Hand umbenannt"
    for z in welt.s.schreibzustaende(konto):
        if z["kennung"] != "__parallel__":
            welt.s.schreibzustand_entfernen(konto, z["kennung"], z["folge"])
    welt.lauf()
    welt.lauf()
    assert {a[0] for a in welt.schreibende()} == {"POST"} and len(welt.parallele()) == 2  # nichts überschrieben, nichts doppelt
    zustand = {z["kennung"]: z["fehler"] for z in zustaende(welt, konto)}
    assert zustand[UID] == "" and zustand["a-2@google.com"] == "veraendert"
