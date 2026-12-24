"""Kalenderdaten lesen (inbox/kalender.py, Issue #75, AC-1 bis AC-9). Alle Kalenderdaten sind erfunden, ohne Netz."""
import time

import pytest

import inbox.speicher as speicher_modul
from inbox import regeln
from inbox.mail import termin_kennung_lesen
from inbox.speicher import Speicher

BERLIN = "Europe/Berlin"


def lesen(text: str, zeitzone: str = BERLIN) -> dict:
    # Erst hier geladen: So schlägt ohne das Modul jeder Test einzeln fehl, nicht die ganze Datei.
    from inbox.kalender import termine_lesen
    ergebnis = termine_lesen(text, zeitzone)
    assert set(ergebnis) == {"termine", "uebergangen"}
    return ergebnis


def termin(*zeilen: str, uid: str = "hoffest@lindenhof.example") -> str:
    return "\r\n".join(["BEGIN:VEVENT", *([f"UID:{uid}"] if uid else []), *zeilen, "END:VEVENT"])


def kalender(*termine: str, kopf: tuple = ()) -> str:
    return "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Beispiel//Kalender//DE", *kopf, *termine,
                        "END:VCALENDAR", ""])


def einer(*zeilen: str, kopf: tuple = (), zeitzone: str = BERLIN) -> dict:
    ergebnis = lesen(kalender(termin(*zeilen), kopf=kopf), zeitzone)
    assert ergebnis["uebergangen"] == 0 and len(ergebnis["termine"]) == 1
    return ergebnis["termine"][0]


def zeiten(eintrag: dict) -> tuple[str, str]:
    """Beginn und Ende so, wie der Speicher sie ablegt."""
    form = regeln.tag_lesen if eintrag.get("ganztags") else regeln.zeitpunkt_lesen
    return form(eintrag["beginn"]), form(eintrag["ende"])


def adressen(eintrag: dict) -> list[str]:
    return [t["wert"] for t in eintrag["teilnehmer"]]


@pytest.fixture
def konto(speicher) -> int:
    return speicher.konto_anlegen({"kanal": "kalender", "kurzname": "hofkalender", "bezeichnung": "Hofkalender"})["id"]


def aufnehmen(speicher, konto: int, text: str) -> list[dict]:
    """Jeder gelesene Eintrag geht unverändert in den Speicher."""
    return [speicher.termin_aufnehmen(konto, eintrag) for eintrag in lesen(text)["termine"]]


# ---- AC-1 ------------------------------------------------------------------------------------------------------------

def test_ac1_termin_steht_mit_allen_angaben_im_speicher(speicher, konto):
    text = kalender(termin(
        "SUMMARY:Hoffest planen", "LOCATION:Scheune Lindenhof",
        "DTSTART;TZID=Europe/Berlin:20260714T100000", "DTEND;TZID=Europe/Berlin:20260714T113000",
        "ORGANIZER;CN=Mara Beispiel:mailto:Mara@Lindenhof.example",
        'ATTENDEE;CN="Beispiel, Ole";PARTSTAT=ACCEPTED:mailto:ole@lindenhof.example',
        "ATTENDEE;CN=Ida Muster:MAILTO:ida@muster.example"))
    assert [a["aufgenommen"] for a in aufnehmen(speicher, konto, text)] == [True]
    (t,) = speicher.termine()
    assert t["kennung"] == "hoffest@lindenhof.example" and t["folge"] == ""
    assert (t["titel"], t["ort"]) == ("Hoffest planen", "Scheune Lindenhof")
    assert (t["beginn"], t["ende"], t["ganztags"]) == ("2026-07-14T08:00:00Z", "2026-07-14T09:30:00Z", False)
    assert (t["veranstalter"]["art"], t["veranstalter"]["wert"]) == ("mail", "mara@lindenhof.example")
    assert sorted(k["wert"] for k in t["teilnehmer"]) == ["ida@muster.example", "ole@lindenhof.example"]
    namen = {z["wert"]: z["name"] for z in speicher.db.execute("SELECT wert, name FROM kennungen")}
    assert namen == {"mara@lindenhof.example": "Mara Beispiel", "ole@lindenhof.example": "Beispiel, Ole",
                     "ida@muster.example": "Ida Muster"}


# ---- AC-2 ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("beginn, ende, erwartet", [
    ("DTSTART;TZID=Europe/Berlin:20260714T100000", "DTEND;TZID=Europe/Berlin:20260714T110000",
     ("2026-07-14T08:00:00Z", "2026-07-14T09:00:00Z")),  # Sommerzeit
    ("DTSTART;TZID=Europe/Berlin:20260114T100000", "DTEND;TZID=Europe/Berlin:20260114T110000",
     ("2026-01-14T09:00:00Z", "2026-01-14T10:00:00Z")),  # Winterzeit
    ("DTSTART;TZID=Europe/Berlin:20260328T220000", "DTEND;TZID=Europe/Berlin:20260329T100000",
     ("2026-03-28T21:00:00Z", "2026-03-29T08:00:00Z")),  # über die Umstellung hinweg
    ('DTSTART;TZID="America/New_York":20260714T100000', "DTEND;TZID=Europe/Berlin:20260714T170000",
     ("2026-07-14T14:00:00Z", "2026-07-14T15:00:00Z")),  # Zone in Anführungszeichen, zwei verschiedene Zonen
    ("DTSTART:20260714T100000Z", "DTEND:20260714T110000Z", ("2026-07-14T10:00:00Z", "2026-07-14T11:00:00Z")),  # UTC
])
def test_ac2_zeiten_mit_zone_und_in_utc(beginn, ende, erwartet):
    assert zeiten(einer(beginn, ende)) == erwartet


def test_ac2_zeit_ohne_zone_nimmt_die_des_kalenders_sonst_den_parameter():
    zeilen = ("DTSTART:20260714T100000", "DTEND:20260714T110000")
    assert zeiten(einer(*zeilen))[0] == "2026-07-14T08:00:00Z"
    assert zeiten(einer(*zeilen, zeitzone="America/New_York"))[0] == "2026-07-14T14:00:00Z"
    assert zeiten(einer(*zeilen, kopf=("X-WR-TIMEZONE:America/New_York",)))[0] == "2026-07-14T14:00:00Z"


@pytest.mark.parametrize("zone", ["Mond/Krater", "Europe", "../Europe/Berlin", "localtime"])
def test_ac2_unbekannte_zone_uebergeht_nur_diesen_termin(zone):
    ergebnis = lesen(kalender(
        termin("SUMMARY:Unklar", f"DTSTART;TZID={zone}:20260714T100000", uid="unklar@lindenhof.example"),
        termin("SUMMARY:Klar", "DTSTART;TZID=Europe/Berlin:20260714T100000", uid="klar@lindenhof.example")))
    assert [t["titel"] for t in ergebnis["termine"]] == ["Klar"]
    assert ergebnis["uebergangen"] == 1


# ---- AC-3 ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("zeilen, erwartet", [
    (("DTSTART;VALUE=DATE:20260714", "DTEND;VALUE=DATE:20260716"), ("2026-07-14", "2026-07-15")),
    (("DTSTART;VALUE=DATE:20260714", "DTEND;VALUE=DATE:20260715"), ("2026-07-14", "2026-07-14")),
    (("DTSTART;VALUE=DATE:20260714",), ("2026-07-14", "2026-07-14")),
    (("DTSTART;VALUE=DATE:20260714", "DURATION:P2D"), ("2026-07-14", "2026-07-15")),
])
def test_ac3_ganztaegig_endet_am_letzten_tag_selbst(zeilen, erwartet):
    eintrag = einer(*zeilen)
    assert eintrag["ganztags"] is True and zeiten(eintrag) == erwartet


@pytest.mark.parametrize("zeilen, ende", [
    ((), "2026-07-14T08:00:00Z"),
    (("DURATION:PT1H30M",), "2026-07-14T09:30:00Z"),
    (("DURATION:P1DT2H",), "2026-07-15T10:00:00Z"),
    (("DURATION:P1W",), "2026-07-21T08:00:00Z"),
])
def test_ac3_mit_uhrzeit_ohne_ende_oder_mit_dauer(zeilen, ende):
    eintrag = einer("DTSTART;TZID=Europe/Berlin:20260714T100000", *zeilen)
    assert zeiten(eintrag) == ("2026-07-14T08:00:00Z", ende)


def test_ac3_dauer_in_tagen_zaehlt_nach_ortszeit_und_ende_vor_beginn_ist_kaputt():
    # In der Nacht zum 29.03.2026 beginnt die Sommerzeit: Ein Tag nach Ortszeit hat dort 23 Stunden.
    beginn = "DTSTART;TZID=Europe/Berlin:20260328T100000"
    assert zeiten(einer(beginn, "DURATION:P1D"))[1] == "2026-03-29T08:00:00Z"
    assert zeiten(einer(beginn, "DURATION:PT24H"))[1] == "2026-03-29T09:00:00Z"
    ergebnis = lesen(kalender(
        termin("DTSTART:20260714T100000Z", "DTEND:20260714T090000Z", uid="uhrzeit@lindenhof.example"),
        termin("DTSTART;VALUE=DATE:20260714", "DTEND;VALUE=DATE:20260713", uid="tage@lindenhof.example")))
    assert ergebnis == {"termine": [], "uebergangen": 2}


# ---- AC-4 ------------------------------------------------------------------------------------------------------------

def test_ac4_umbruch_und_maskierte_zeichen():
    eintrag = einer("DTSTART:20260714T100000Z", "SUMMARY:Obst\\, Gemüse\\; Bl", " umen im Ordner C:\\\\neu",
                    "LOCATION:Tor 2\\, Hof\\nSeiten", "\teingang", "ATTENDEE;CN=Ole Beispiel:mailto:ole@linden", " hof.example")
    assert eintrag["titel"] == "Obst, Gemüse; Blumen im Ordner C:\\neu"
    assert " ".join(eintrag["ort"].split()) == "Tor 2, Hof Seiteneingang"
    assert adressen(eintrag) == ["ole@lindenhof.example"]


def test_ac4_erinnerung_im_termin_verfaelscht_nichts():
    erinnerung = ("BEGIN:VALARM", "UID:erinnerung@lindenhof.example", "ACTION:EMAIL", "TRIGGER:-PT15M", "DURATION:PT5M",
                  "SUMMARY:Gleich geht es los", "LOCATION:Nirgendwo", "ATTENDEE:mailto:wecker@lindenhof.example",
                  "END:VALARM")
    eintrag = einer(*erinnerung, "SUMMARY:Hoffest planen", "LOCATION:Scheune", "DTSTART:20260714T100000Z", *erinnerung)
    assert (eintrag["kennung"], eintrag["titel"], eintrag["ort"]) == ("hoffest@lindenhof.example", "Hoffest planen", "Scheune")
    assert zeiten(eintrag) == ("2026-07-14T10:00:00Z", "2026-07-14T10:00:00Z") and adressen(eintrag) == []


# ---- AC-5 ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("zeile, erwartet", [
    ("UID:hoffest@lindenhof.example", "hoffest@lindenhof.example"),
    ("UID:Gross-Klein_0A@Lindenhof.example", "Gross-Klein_0A@Lindenhof.example"),
    ("UID:lange-kennung-\r\n 0815@linden\r\n\thof.example", "lange-kennung-0815@lindenhof.example"),
    ('UID;X-QUELLE="a:b;c":hoffest@lindenhof.example', "hoffest@lindenhof.example"),
    ("uid:  mit   leerraum@lindenhof.example  ", "mit leerraum@lindenhof.example"),
    ("UID:teil\\,eins\\;zwei:drei@lindenhof.example", "teil\\,eins\\;zwei:drei@lindenhof.example"),
    ("UID:" + "a" * 1200, "a" * 1000),
    ("UID:hoffest@lindenhof.example\u2028zusatz", "hoffest@lindenhof.example"),
])
def test_ac5_kennung_ist_zeichengleich_mit_der_aus_der_mail(zeile, erwartet):
    text = kalender(termin(zeile, "SUMMARY:Hoffest", "DTSTART:20260714T100000Z", uid=""))
    (eintrag,) = lesen(text)["termine"]
    assert eintrag["kennung"] == termin_kennung_lesen(text) == erwartet


# ---- AC-6 ------------------------------------------------------------------------------------------------------------

def test_ac6_geaenderte_einzeltermine_einer_serie(speicher, konto):
    stamm = termin("SUMMARY:Stallrunde", "DTSTART;TZID=Europe/Berlin:20260706T090000", "RRULE:FREQ=WEEKLY")
    text = kalender(
        stamm,
        termin("SUMMARY:Stallrunde später", "RECURRENCE-ID;TZID=Europe/Berlin:20260713T090000",
               "DTSTART;TZID=Europe/Berlin:20260713T140000"),
        termin("SUMMARY:Stallrunde am Dienstag", "RECURRENCE-ID;TZID=Europe/Berlin:20260720T090000",
               "DTSTART;TZID=Europe/Berlin:20260721T090000"))
    assert lesen(text)["uebergangen"] == 0
    aufnehmen(speicher, konto, text)
    assert [(t["kennung"], t["folge"], t["titel"], t["beginn"]) for t in speicher.termine()] == [
        ("hoffest@lindenhof.example", "2026-07-13T07:00:00Z", "Stallrunde später", "2026-07-13T12:00:00Z"),
        ("hoffest@lindenhof.example", "2026-07-20T07:00:00Z", "Stallrunde am Dienstag", "2026-07-21T07:00:00Z")]


def test_ac6_folge_ganztaegig_ist_der_tag():
    eintrag = einer("RECURRENCE-ID;VALUE=DATE:20260713", "DTSTART;VALUE=DATE:20260714")
    assert eintrag["folge"] == "2026-07-13" and eintrag["beginn"] == "2026-07-14"


def test_ac6_stamm_mit_rdate_wird_ausgelassen():
    ergebnis = lesen(kalender(termin("DTSTART:20260706T090000Z", "RDATE:20260713T090000Z")))
    assert ergebnis == {"termine": [], "uebergangen": 0}


# ---- AC-7 ------------------------------------------------------------------------------------------------------------

def test_ac7_absage_blendet_aus_und_behaelt_den_termin(speicher, konto):
    def text(*zusatz):
        return kalender(termin("SUMMARY:Hoffest", "DTSTART:20260714T100000Z",
                               "ATTENDEE:mailto:ole@lindenhof.example", *zusatz))

    (neu,) = aufnehmen(speicher, konto, text("STATUS:CONFIRMED"))
    vorher = speicher.termine()
    assert [t["id"] for t in vorher] == [neu["termin"]]

    (abgesagt,) = aufnehmen(speicher, konto, text("STATUS:CANCELLED"))
    assert abgesagt == {"aufgenommen": True, "grund": "geaendert", "termin": neu["termin"]}
    assert speicher.termine() == [] and speicher.termine(fuer_claude=True) == []
    assert speicher.db.execute("SELECT id, titel FROM termine").fetchall()[0]["titel"] == "Hoffest"
    assert speicher.db.execute("SELECT count(*) FROM teilnehmer WHERE termin_id = ?", (neu["termin"],)).fetchone()[0] == 1
    (nochmal,) = aufnehmen(speicher, konto, text("STATUS:CANCELLED"))
    assert nochmal["grund"] == "unveraendert"

    aufnehmen(speicher, konto, text())
    assert speicher.termine() == vorher  # derselbe Termin, dieselbe Nummer, alle Angaben


def test_ac7_verknuepfung_mit_nachricht_ueberlebt_die_absage(monat):
    s, _ = monat
    (t,) = [t for t in s.termine() if t["kennung"] == "baubesprechung-lindenhof@albrecht-holzbau.example"]
    nachricht = s.db.execute("SELECT id FROM nachrichten WHERE termin_kennung = ?", (t["kennung"],)).fetchone()[0]
    assert t["herkunft_stufe"] == "sicher" and t["herkunft"][0]["nachricht"]["id"] == nachricht  # seit 6d legt der Dienst sie selbst an
    aufnehmen(s, t["konto"]["id"], kalender(termin("DTSTART:20260714T100000Z", "STATUS:CANCELLED", uid=t["kennung"])))
    assert t["id"] not in [x["id"] for x in s.termine()]
    assert s.db.execute("SELECT count(*) FROM herkunft WHERE termin_id = ?", (t["id"],)).fetchone()[0] == 1


# ---- AC-8 ------------------------------------------------------------------------------------------------------------

def test_ac8_nur_personen_mit_adresse_werden_teilnehmer(speicher, konto):
    text = kalender(termin(
        "SUMMARY:Hoffest", "DTSTART:20260714T100000Z",
        "ORGANIZER;CN=Hofkalender:mailto:abc123@group.calendar.google.com",
        "ATTENDEE;CUTYPE=ROOM;CN=Scheune:mailto:scheune@lindenhof.example",
        "ATTENDEE;CUTYPE=RESOURCE;CN=Beamer:mailto:beamer@lindenhof.example",
        "ATTENDEE;CUTYPE=INDIVIDUAL;CN=Saal:mailto:c_saal@resource.calendar.google.com",
        "ATTENDEE;CN=Ohne Adresse:urn:uuid:00000000-0000-0000-0000-000000000000",
        "ATTENDEE;CN=Kaputt:mailto:keine-adresse",
        "ATTENDEE;CN=Ida Muster;EMAIL=ida@muster.example:/100200300/principal/",
        "ATTENDEE;CUTYPE=INDIVIDUAL;CN=Ole Beispiel:mailto:ole@lindenhof.example"))
    ergebnis = lesen(text)
    assert ergebnis["uebergangen"] == 0
    (eintrag,) = ergebnis["termine"]
    assert adressen(eintrag) == ["ida@muster.example", "ole@lindenhof.example"]
    assert eintrag["teilnehmer"][0]["name"] == "Ida Muster"
    assert eintrag.get("veranstalter") is None
    assert [a["aufgenommen"] for a in aufnehmen(speicher, konto, text)] == [True]


# ---- AC-9 ------------------------------------------------------------------------------------------------------------

def test_ac9_kaputte_eintraege_werden_gezaehlt_der_rest_gelesen(speicher, konto):
    text = kalender(
        termin("SUMMARY:Erster", "DTSTART:20260714T100000Z", uid="erster@lindenhof.example"),
        termin("SUMMARY:Ohne Kennung", "DTSTART:20260714T100000Z", uid=""),
        termin("SUMMARY:Kaputtes Datum", "DTSTART:20261399T100000Z", uid="kaputt@lindenhof.example"),
        termin("SUMMARY:Kein Datum", "DTSTART:irgendwann", uid="wort@lindenhof.example"),
        termin("SUMMARY:Ohne Beginn", uid="leer@lindenhof.example"),
        termin("SUMMARY:Letzter", "DTSTART;VALUE=DATE:20260715", uid="letzter@lindenhof.example"))
    assert lesen(text)["uebergangen"] == 4
    assert [a["aufgenommen"] for a in aufnehmen(speicher, konto, text)] == [True, True]
    vorher, stand = speicher.termine(), speicher.db.total_changes
    assert [t["titel"] for t in vorher] == ["Erster", "Letzter"]
    assert [a["grund"] for a in aufnehmen(speicher, konto, text)] == ["unveraendert", "unveraendert"]
    assert speicher.termine() == vorher and speicher.db.total_changes == stand


def test_ac9_leerer_oder_fremder_text_ergibt_keine_termine():
    for text in ("", "kein Kalender", kalender()):
        assert lesen(text) == {"termine": [], "uebergangen": 0}


# ---- Festlegungen: fremde Inhalte, Grenzen, Doppelte -------------------------------------------------------------------

def test_fremde_inhalte_werden_gekuerzt_und_gesaeubert(speicher, konto):
    text = kalender(termin("SUMMARY:" + "T" * 5000, "LOCATION:" + "O" * 5000, "DTSTART:20260714T100000Z",
                           f"ORGANIZER;CN={'V' * 5000}:mailto:mara@lindenhof.example",
                           f"ATTENDEE;CN={'N' * 5000}:mailto:ole@lindenhof.example"),
                    termin("SUMMARY:Hof\x00fest\x07", "DTSTART:20260715T100000Z", uid="zeichen@lindenhof.example"))
    lang, zeichen = lesen(text)["termine"]
    assert lang["titel"] == "T" * 500 and lang["ort"] == "O" * 500
    assert lang["veranstalter"]["name"] == "V" * 200 and lang["teilnehmer"][0]["name"] == "N" * 200
    assert "\x00" not in zeichen["titel"] and "\x07" not in zeichen["titel"]
    assert [a["aufgenommen"] for a in aufnehmen(speicher, konto, text)] == [True, True]


def test_hoechstens_500_teilnehmer(speicher, konto):
    gaeste = [f"gast{n}@muster.example" for n in range(600)]
    text = kalender(termin("DTSTART:20260714T100000Z", *(f"ATTENDEE:mailto:{g}" for g in gaeste)))
    assert adressen(lesen(text)["termine"][0]) == gaeste[:500]
    aufnehmen(speicher, konto, text)
    assert len(speicher.termine()[0]["teilnehmer"]) == 500


@pytest.mark.parametrize("folgen, gewinnt", [
    (("SEQUENCE:10", "SEQUENCE:9"), "Eintrag 0"),  # Zahl, nicht Text
    (("SEQUENCE:1", "SEQUENCE:2"), "Eintrag 1"),
    (("SEQUENCE:3", "SEQUENCE:3"), "Eintrag 1"),  # Gleichstand: der spätere
    (("SEQUENCE:1", "X-LEER:"), "Eintrag 0"),  # ohne Angabe gilt 0
])
def test_doppelte_eintraege_die_hoehere_sequence_gilt(folgen, gewinnt):
    text = kalender(*(termin(f"SUMMARY:Eintrag {n}", "DTSTART:20260714T100000Z", f) for n, f in enumerate(folgen)))
    assert [t["titel"] for t in lesen(text)["termine"]] == [gewinnt]


@pytest.mark.parametrize("zeile", [
    "A" * 200_000,
    "A" + " " * 200_000,
    "A;" + " " * 200_000,
    "A" + ";B" * 100_000,
    'A;B="' + "c" * 200_000,
    'A;B="c"' * 30_000,
    "ATTENDEE;EMAIL=a" + " " * 200_000 + "b:urn:x",
    "ATTENDEE:" + " " * 200_000 + "b",
    "DURATION:P" + "1" * 200_000,
    "SEQUENCE:" + " " * 200_000 + "x",
], ids=range(10))
def test_grosse_kaputte_zeilen_kosten_kaum_zeit(zeile):
    text = kalender(termin("DTSTART:20260714T100000Z", "DTEND:20260714T110000Z", "SUMMARY:Hoffest", zeile))
    start = time.perf_counter()
    ergebnis = lesen(text)
    assert time.perf_counter() - start < 1
    assert [t["titel"] for t in ergebnis["termine"]] == ["Hoffest"]


def test_viele_kalenderzeilen_und_viele_termine_kosten_kaum_zeit():
    text = kalender(*(termin("DTSTART:20260714T100000", uid=f"{n}@lindenhof.example") for n in range(3000)),
                    kopf=("X-A:b",) * 20_000 + ("X-WR-TIMEZONE:America/New_York",))
    start = time.perf_counter()
    ergebnis = lesen(text)
    assert time.perf_counter() - start < 2
    assert len(ergebnis["termine"]) == 3000 and ergebnis["termine"][-1]["beginn"] == "2026-07-14T14:00:00Z"


def test_ende_vor_beginn_erst_nach_der_umrechnung_wird_uebergangen(speicher, konto):
    # 02:30 gibt es am 29.03.2026 nicht; umgerechnet liegt der Beginn hinter dem Ende um 03:00.
    text = kalender(
        termin("DTSTART;TZID=Europe/Berlin:20260329T023000", "DTEND;TZID=Europe/Berlin:20260329T030000"),
        termin("SUMMARY:Danach", "DTSTART;TZID=Europe/Berlin:20260329T040000", uid="danach@lindenhof.example"))
    assert lesen(text)["uebergangen"] == 1
    aufnehmen(speicher, konto, text)
    assert [t["titel"] for t in speicher.termine()] == ["Danach"]


def test_kennzeichen_am_textanfang_verwirft_die_zone_des_kalenders_nicht():
    text = "\ufeff" + kalender(termin("DTSTART:20260714T100000"), kopf=("X-WR-TIMEZONE:America/New_York",))
    assert zeiten(lesen(text)["termine"][0])[0] == "2026-07-14T14:00:00Z"


# ---- Definition of Done: bestehende Datenbank ----------------------------------------------------------------------------

def test_bestehende_datenbank_wird_ohne_verlust_gehoben(tmp_path):
    assert len(speicher_modul.SCHEMA) >= 9, "Stufe 9 (abgesagt) fehlt"
    pfad = str(tmp_path / "bestand.db")
    with pytest.MonkeyPatch.context() as m:
        m.setattr(speicher_modul, "SCHEMA", speicher_modul.SCHEMA[:8])
        alt = Speicher(pfad)
        konto = alt.konto_anlegen({"kanal": "kalender", "kurzname": "hofkalender", "bezeichnung": "Hofkalender"})["id"]
        # Direkt geschrieben, wie es das Programm vor der neuen Stufe tat.
        alt.db.execute("INSERT INTO kennungen (id, art, wert, name, erstellt) VALUES (900, 'mail', 'ole@lindenhof.example', 'Ole', '2026-07-01T00:00:00Z')")
        alt.db.execute("INSERT INTO termine (id, konto_id, quelle_kennung, titel, beginn, ende, ort, veranstalter_id, aufgenommen, geaendert)"
                       " VALUES (70, ?, 'hoffest@lindenhof.example', 'Hoffest', '2026-07-14T10:00:00Z', '2026-07-14T11:00:00Z', 'Scheune', 900,"
                       " '2026-07-01T00:00:00Z', '2026-07-01T00:00:00Z')", (konto,))
        alt.db.execute("INSERT INTO teilnehmer (termin_id, kennung_id) VALUES (70, 900)")
        alt.db.commit()
        spalten = "id, konto_id, quelle_kennung, folge, titel, beginn, ende, ganztags, ort, veranstalter_id, aufgenommen, geaendert"
        vorher = tuple(alt.db.execute(f"SELECT {spalten} FROM termine").fetchone())
        assert alt.db.execute("PRAGMA user_version").fetchone()[0] == 8
        alt.schliessen()

    neu = Speicher(pfad)
    try:
        assert neu.db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA)
        assert [tuple(z) for z in neu.db.execute(f"SELECT {spalten} FROM termine")] == [vorher]
        (t,) = neu.termine()  # gilt nicht als abgesagt
        assert t["id"] == 70 and [k["wert"] for k in t["teilnehmer"]] == ["ole@lindenhof.example"]
    finally:
        neu.schliessen()


# ---- #111: Zusage der Teilnehmer (docs/specs/fast/teilnehmer-zusage.md) ---------------------------------------------

def zusagen(eintrag: dict) -> dict:
    """Zusage je Adresse, wie sie gelesen oder gespeichert ist."""
    return {t["wert"]: t["zusage"] for t in eintrag["teilnehmer"]}


def test_ac1_zusage_aus_partstat_auch_klein_geschrieben():
    # AC-1 (#111): ACCEPTED, DECLINED, TENTATIVE und NEEDS-ACTION, Groß-/Kleinschreibung egal.
    eintrag = einer(
        "DTSTART:20260714T100000Z",
        "ATTENDEE;CN=Ole Beispiel;PARTSTAT=ACCEPTED:mailto:ole@beispiel.test",
        "ATTENDEE;CN=Ida Muster;PARTSTAT=DECLINED:mailto:ida@muster.example",
        "ATTENDEE;CN=Ben Wolf;PARTSTAT=TENTATIVE:mailto:ben@beispiel.test",
        "ATTENDEE;CN=Lea Kurz;PARTSTAT=NEEDS-ACTION:mailto:lea@muster.example",
        "ATTENDEE;PARTSTAT=accepted:mailto:jo@beispiel.test",
        "ATTENDEE;PARTSTAT=Declined:mailto:kim@muster.example",
        "ATTENDEE;partstat=tentative:mailto:tom@beispiel.test",
        'ATTENDEE;PARTSTAT="needs-action":mailto:uta@muster.example')
    assert zusagen(eintrag) == {
        "ole@beispiel.test": "zugesagt", "ida@muster.example": "abgesagt", "ben@beispiel.test": "vielleicht",
        "lea@muster.example": "offen", "jo@beispiel.test": "zugesagt", "kim@muster.example": "abgesagt",
        "tom@beispiel.test": "vielleicht", "uta@muster.example": "offen"}


def test_ac1_doppelte_adresse_behaelt_die_zusage_des_ersten_eintrags():
    # AC-1 (#111), Festlegung „Einlesen“: Bei doppelter Adresse gilt der erste Eintrag samt dessen Zusage.
    eintrag = einer("DTSTART:20260714T100000Z",
                    "ATTENDEE;CN=Ole Beispiel;PARTSTAT=DECLINED:mailto:ole@beispiel.test",
                    "ATTENDEE;CN=Ole B.;PARTSTAT=ACCEPTED:mailto:Ole@Beispiel.test")
    assert eintrag["teilnehmer"] == [{"art": "mail", "wert": "ole@beispiel.test", "name": "Ole Beispiel", "zusage": "abgesagt"}]


@pytest.mark.parametrize("zeile", [
    "ATTENDEE;CN=Ole Beispiel:mailto:ole@beispiel.test",  # ohne PARTSTAT
    "ATTENDEE;CN=Ole Beispiel;PARTSTAT=DELEGATED:mailto:ole@beispiel.test",
    "ATTENDEE;CN=Ole Beispiel;PARTSTAT=COMPLETED:mailto:ole@beispiel.test",
    "ATTENDEE;CN=Ole Beispiel;PARTSTAT=X-VIELLEICHT:mailto:ole@beispiel.test",
    "ATTENDEE;CN=Ole Beispiel;PARTSTAT=:mailto:ole@beispiel.test",
    "ATTENDEE;CN=Ole Beispiel;PARTSTAT=zugesagt:mailto:ole@beispiel.test",  # der gespeicherte Wert ist keine Angabe des Kalenders
])
def test_ac2_ohne_oder_mit_anderem_partstat_ist_die_zusage_unbekannt(zeile):
    # AC-2 (#111): Zusage None, der Teilnehmer bleibt sonst unverändert erhalten.
    eintrag = einer("DTSTART:20260714T100000Z", zeile)
    assert eintrag["teilnehmer"] == [{"art": "mail", "wert": "ole@beispiel.test", "name": "Ole Beispiel", "zusage": None}]
    assert eintrag["veranstalter"] is None


def test_ac2_veranstalter_bekommt_keine_zusage_und_raeume_bleiben_draussen():
    # AC-2 (#111), Festlegung „Einlesen“: Die Regeln zu Räumen bleiben, der Veranstalter trägt keine Zusage.
    eintrag = einer("DTSTART:20260714T100000Z",
                    "ORGANIZER;CN=Mara Beispiel;PARTSTAT=ACCEPTED:mailto:mara@beispiel.test",
                    "ATTENDEE;CUTYPE=ROOM;CN=Raum Blau;PARTSTAT=ACCEPTED:mailto:raum-blau@beispiel.test",
                    "ATTENDEE;CN=Ida Muster;PARTSTAT=TENTATIVE:mailto:ida@muster.example")
    assert eintrag["veranstalter"] == {"art": "mail", "wert": "mara@beispiel.test", "name": "Mara Beispiel"}
    assert zusagen(eintrag) == {"ida@muster.example": "vielleicht"}


def _hoffest(**mehr) -> dict:
    """Ein Termin, wie ihn ein Kalender liefert, mit Zusagen je Teilnehmer."""
    return {"kennung": "hoffest@beispiel.test", "titel": "Hoffest", "beginn": "2026-07-14T10:00:00Z",
            "ende": "2026-07-14T11:00:00Z",
            "teilnehmer": [{"art": "mail", "wert": "ole@beispiel.test", "name": "Ole Beispiel", "zusage": "zugesagt"},
                           {"art": "mail", "wert": "ida@muster.example", "name": "Ida Muster", "zusage": "abgesagt"},
                           {"art": "mail", "wert": "ben@beispiel.test", "name": "Ben Wolf", "zusage": "vielleicht"},
                           {"art": "mail", "wert": "lea@muster.example", "name": "Lea Kurz", "zusage": "offen"},
                           {"art": "mail", "wert": "jo@beispiel.test", "name": "Jo Berg", "zusage": None},
                           {"art": "mail", "wert": "kim@muster.example", "name": "Kim Kurz"}],
            **mehr}


ERWARTET = {"ole@beispiel.test": "zugesagt", "ida@muster.example": "abgesagt", "ben@beispiel.test": "vielleicht",
            "lea@muster.example": "offen", "jo@beispiel.test": None, "kim@muster.example": None}


def test_ac3_gespeicherte_zusage_liefern_termine_und_termin(speicher, konto):
    # AC-3 (#111): Jeder Teilnehmer liefert seine Zusage, ohne Angabe None; die übrigen Felder bleiben gleich.
    neu = speicher.termin_aufnehmen(konto, _hoffest())
    assert neu == {"aufgenommen": True, "grund": "", "termin": neu["termin"]}
    (t,) = speicher.termine()
    assert zusagen(t) == ERWARTET
    assert all(set(k) == {"art", "wert", "name", "eigen", "person", "zusage"} for k in t["teilnehmer"])
    einzeln = speicher.termin(neu["termin"])
    assert zusagen(einzeln) == ERWARTET
    assert all(set(k) == {"art", "wert", "name", "eigen", "person", "zusage", "kontakt"} for k in einzeln["teilnehmer"])


def test_ac3_zusage_aus_dem_kalendertext_steht_im_speicher(speicher, konto):
    # AC-3 (#111): Was termine_lesen liefert, geht unverändert in den Speicher und kommt mit der Zusage zurück.
    text = kalender(termin("SUMMARY:Hoffest", "DTSTART:20260714T100000Z",
                           "ATTENDEE;CN=Ole Beispiel;PARTSTAT=ACCEPTED:mailto:ole@beispiel.test",
                           "ATTENDEE;CN=Ida Muster;PARTSTAT=DELEGATED:mailto:ida@muster.example",
                           "ATTENDEE;CN=Ben Wolf:mailto:ben@beispiel.test"))
    assert [a["aufgenommen"] for a in aufnehmen(speicher, konto, text)] == [True]
    (t,) = speicher.termine()
    assert zusagen(t) == {"ole@beispiel.test": "zugesagt", "ida@muster.example": None, "ben@beispiel.test": None}


def test_ac4_nur_eine_geaenderte_zusage_ergibt_geaendert(speicher, konto, monkeypatch):
    # AC-4 (#111): Neue Zusage → geaendert (Zeitpunkt geaendert neu), alles gleich → unveraendert.
    monkeypatch.setattr(speicher_modul, "_jetzt", lambda: "2026-07-01T08:00:00Z")
    nummer = speicher.termin_aufnehmen(konto, _hoffest())["termin"]
    stand = speicher.stand()
    monkeypatch.setattr(speicher_modul, "_jetzt", lambda: "2026-07-02T08:00:00Z")
    assert speicher.termin_aufnehmen(konto, _hoffest()) == {"aufgenommen": False, "grund": "unveraendert", "termin": nummer}
    assert speicher.stand() == stand

    anders = _hoffest()
    anders["teilnehmer"][0] = {**anders["teilnehmer"][0], "zusage": "abgesagt"}
    assert speicher.termin_aufnehmen(konto, anders) == {"aufgenommen": True, "grund": "geaendert", "termin": nummer}
    assert speicher.stand() == stand + 1
    assert speicher.db.execute("SELECT geaendert FROM termine WHERE id = ?", (nummer,)).fetchone()[0] == "2026-07-02T08:00:00Z"
    assert zusagen(speicher.termine()[0]) == {**ERWARTET, "ole@beispiel.test": "abgesagt"}
    assert zusagen(speicher.termin(nummer)) == {**ERWARTET, "ole@beispiel.test": "abgesagt"}
    assert speicher.termin_aufnehmen(konto, anders)["grund"] == "unveraendert"

    # Von einer Zusage zu „unbekannt“ ist ebenfalls eine Änderung.
    unbekannt = _hoffest()
    unbekannt["teilnehmer"][1] = {**unbekannt["teilnehmer"][1], "zusage": None}
    assert speicher.termin_aufnehmen(konto, unbekannt)["grund"] == "geaendert"
    assert zusagen(speicher.termine()[0]) == {**ERWARTET, "ida@muster.example": None}


@pytest.mark.parametrize("wert", ["ja", "ACCEPTED", "accepted", "Zugesagt", "delegiert", "", 1, True, ["zugesagt"]])
def test_ac6_ungueltige_zusage_wird_mit_eingabe_abgelehnt(speicher, konto, wert):
    # AC-6 (#111): Nur die vier Werte oder None; sonst Fehler eingabe, und nichts wird gespeichert.
    from inbox.regeln import Fehler
    roh = _hoffest()
    roh["teilnehmer"][0] = {**roh["teilnehmer"][0], "zusage": wert}
    stand = speicher.stand()
    with pytest.raises(Fehler, match="^eingabe$"):
        speicher.termin_aufnehmen(konto, roh)
    assert speicher.termine() == [] and speicher.stand() == stand
    # Gegenprobe: Mit den gültigen Werten (und None) nimmt er denselben Termin an.
    assert speicher.termin_aufnehmen(konto, _hoffest())["aufgenommen"] is True


def test_ac6_die_datenbank_laesst_keinen_ungueltigen_wert_zu(speicher, konto):
    # AC-6 (#111): Die Spalte teilnehmer.zusage ist per CHECK abgesichert.
    import sqlite3
    speicher.termin_aufnehmen(konto, _hoffest())
    with pytest.raises(sqlite3.IntegrityError):
        speicher.db.execute("UPDATE teilnehmer SET zusage = 'ja'")
    speicher.db.rollback()
    assert sorted(z[0] for z in speicher.db.execute("SELECT DISTINCT zusage FROM teilnehmer WHERE zusage IS NOT NULL")) == [
        "abgesagt", "offen", "vielleicht", "zugesagt"]


def test_ac6_bestehende_teilnehmer_bleiben_beim_hochstufen_mit_unbekannter_zusage(tmp_path):
    # AC-6 (#111): Eine Datei der Stufe vor der Zusage (laut Spec 15) wird hochgestuft; Teilnehmer bleiben, Zusage NULL.
    import re
    stufe = next((i for i, sql in enumerate(speicher_modul.SCHEMA)
                  if re.search(r"teilnehmer\s+ADD\s+COLUMN\s+zusage\b", sql, re.I)), None)
    assert stufe is not None, "Stufe mit der Spalte teilnehmer.zusage fehlt"
    pfad = str(tmp_path / "bestand.db")
    with pytest.MonkeyPatch.context() as m:
        m.setattr(speicher_modul, "SCHEMA", speicher_modul.SCHEMA[:stufe])
        alt = Speicher(pfad)
        assert "zusage" not in {z[1] for z in alt.db.execute("PRAGMA table_info(teilnehmer)")}
        konto = alt.konto_anlegen({"kanal": "kalender", "kurzname": "hofkalender", "bezeichnung": "Hofkalender"})["id"]
        # Direkt geschrieben, wie es das Programm vor der neuen Stufe tat.
        alt.db.executemany("INSERT INTO kennungen (id, art, wert, name, erstellt) VALUES (?, 'mail', ?, ?, '2026-07-01T00:00:00Z')",
                           [(900, "ole@beispiel.test", "Ole Beispiel"), (901, "ida@muster.example", "Ida Muster")])
        alt.db.execute("INSERT INTO termine (id, konto_id, quelle_kennung, titel, beginn, ende, ort, veranstalter_id, aufgenommen, geaendert)"
                       " VALUES (70, ?, 'hoffest@beispiel.test', 'Hoffest', '2026-07-14T10:00:00Z', '2026-07-14T11:00:00Z', 'Scheune', NULL,"
                       " '2026-07-01T00:00:00Z', '2026-07-01T00:00:00Z')", (konto,))
        alt.db.execute("INSERT INTO teilnehmer (termin_id, kennung_id, quelle) VALUES (70, 900, 'kalender')")
        alt.db.execute("INSERT INTO teilnehmer (termin_id, kennung_id, quelle) VALUES (70, 901, 'einladung')")
        alt.db.commit()
        vorher = sorted(tuple(z) for z in alt.db.execute("SELECT termin_id, kennung_id, quelle FROM teilnehmer"))
        assert alt.db.execute("PRAGMA user_version").fetchone()[0] == stufe
        alt.schliessen()

    neu = Speicher(pfad)
    try:
        assert neu.db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA) > stufe
        assert sorted(tuple(z) for z in neu.db.execute("SELECT termin_id, kennung_id, quelle FROM teilnehmer")) == vorher
        assert [z[0] for z in neu.db.execute("SELECT zusage FROM teilnehmer")] == [None, None]
        (t,) = neu.termine()
        assert t["id"] == 70 and zusagen(t) == {"ole@beispiel.test": None, "ida@muster.example": None}
        assert zusagen(neu.termin(70)) == {"ole@beispiel.test": None, "ida@muster.example": None}
    finally:
        neu.schliessen()
