"""Terminserien auflösen (inbox/kalender.py und inbox/serien.py, Issue #17, AC-1 bis AC-9). Alle Daten sind erfunden."""
from datetime import datetime, timezone

import pytest

from tests.test_kalender import BERLIN, kalender, termin

UID = "hoffest@lindenhof.example"


def zeitraum(von: str, bis: str):
    return (datetime.fromisoformat(von).replace(tzinfo=timezone.utc), datetime.fromisoformat(bis).replace(tzinfo=timezone.utc))


def lesen(text: str, von: str = "2027-03-01", bis: str = "2027-12-31") -> dict:
    from inbox.kalender import termine_lesen
    a, b = zeitraum(von, bis)
    ergebnis = termine_lesen(text, BERLIN, a, b)
    assert set(ergebnis) == {"termine", "uebergangen"}
    return ergebnis


def serie(*zeilen: str, beginn: str = "DTSTART;TZID=Europe/Berlin:20270301T090000", dauer: str = "DTEND;TZID=Europe/Berlin:20270301T100000",
          **kw) -> list[dict]:
    ergebnis = lesen(kalender(termin("SUMMARY:Stallrunde", beginn, *([dauer] if dauer else []), *zeilen)), **kw)
    assert ergebnis["uebergangen"] == 0
    return ergebnis["termine"]


def starts(eintraege: list[dict]) -> list[str]:
    return [t["beginn"] for t in eintraege]


# ---- AC-1 ------------------------------------------------------------------------------------------------------------

def test_ac1_woechentlich_ueber_die_sommerzeit():
    e = serie("RRULE:FREQ=WEEKLY", von="2027-03-01", bis="2027-04-06")
    assert starts(e) == ["2027-03-01T08:00:00Z", "2027-03-08T08:00:00Z", "2027-03-15T08:00:00Z", "2027-03-22T08:00:00Z",
                         "2027-03-29T07:00:00Z", "2027-04-05T07:00:00Z"]
    assert e[0]["ende"] == "2027-03-01T09:00:00Z" and e[-1]["ende"] == "2027-04-05T08:00:00Z"
    assert [t["folge"] for t in e] == starts(e) and {t["kennung"] for t in e} == {UID}
    assert {t["titel"] for t in e} == {"Stallrunde"}


def test_ac1_zeitraum_schneidet_zu_und_ueberschneidung_zaehlt():
    e = serie("RRULE:FREQ=DAILY", von="2027-03-03T08:30:00", bis="2027-03-05T08:00:00")
    # 03.03. 08:00–09:00 überschneidet sich noch; 05.03. 08:00 liegt nicht mehr im Zeitraum (bis ist ausschließlich)
    assert starts(e) == ["2027-03-03T08:00:00Z", "2027-03-04T08:00:00Z"]


def test_ac1_ohne_zeitraum_bleibt_der_stamm_aus():
    from inbox.kalender import termine_lesen
    assert termine_lesen(kalender(termin("DTSTART:20270301T090000Z", "RRULE:FREQ=DAILY")), BERLIN) == {"termine": [], "uebergangen": 0}


# ---- AC-2 ------------------------------------------------------------------------------------------------------------

def test_ac2_count_zaehlt_den_beginn_mit():
    assert len(serie("RRULE:FREQ=WEEKLY;COUNT=3")) == 3


@pytest.mark.parametrize("until", ["20270315T080000Z", "20270315", "20270315T090000"])
def test_ac2_until_schliesst_den_letzten_tag_ein(until):
    assert starts(serie(f"RRULE:FREQ=WEEKLY;UNTIL={until}")) == ["2027-03-01T08:00:00Z", "2027-03-08T08:00:00Z", "2027-03-15T08:00:00Z"]


def test_ac2_until_vor_dem_letzten_termin_schliesst_ihn_aus():
    assert len(serie("RRULE:FREQ=WEEKLY;UNTIL=20270315T075959Z")) == 2


def test_ac2_interval():
    assert starts(serie("RRULE:FREQ=WEEKLY;INTERVAL=2;COUNT=3")) == ["2027-03-01T08:00:00Z", "2027-03-15T08:00:00Z", "2027-03-29T07:00:00Z"]


# ---- AC-3 ------------------------------------------------------------------------------------------------------------

def test_ac3_exdate_in_mehreren_formen():
    e = serie("RRULE:FREQ=DAILY;COUNT=6", "EXDATE;TZID=Europe/Berlin:20270302T090000", "EXDATE:20270303T080000Z,20270304T080000Z",
              "EXDATE;VALUE=DATE:20270305")
    assert starts(e) == ["2027-03-01T08:00:00Z", "2027-03-06T08:00:00Z"]


def test_ac3_rdate_fuegt_hinzu_und_exdate_gilt_auch_dafuer():
    e = serie("RRULE:FREQ=WEEKLY;COUNT=2", "RDATE;TZID=Europe/Berlin:20270303T120000,20270304T120000", "EXDATE:20270304T110000Z")
    assert starts(e) == ["2027-03-01T08:00:00Z", "2027-03-03T11:00:00Z", "2027-03-08T08:00:00Z"]
    assert e[1]["ende"] == "2027-03-03T12:00:00Z"


def test_ac3_rdate_ohne_regel():
    e = serie("RDATE:20270310T080000Z", von="2027-03-01", bis="2027-04-01")
    assert starts(e) == ["2027-03-01T08:00:00Z", "2027-03-10T08:00:00Z"]


# ---- AC-4 ------------------------------------------------------------------------------------------------------------

def test_ac4_geaenderter_einzeltermin_ersetzt_den_regulaeren_und_steht_im_speicher(speicher):
    konto = speicher.konto_anlegen({"kanal": "kalender", "kurzname": "hofkalender", "bezeichnung": "Hofkalender"})["id"]
    text = kalender(
        termin("SUMMARY:Stallrunde", "DTSTART;TZID=Europe/Berlin:20270301T090000", "DTEND;TZID=Europe/Berlin:20270301T100000",
               "RRULE:FREQ=WEEKLY;COUNT=4", uid=UID),
        termin("SUMMARY:Stallrunde später", "RECURRENCE-ID;TZID=Europe/Berlin:20270308T090000",
               "DTSTART;TZID=Europe/Berlin:20270308T140000", "DTEND;TZID=Europe/Berlin:20270308T150000", uid=UID),
        termin("SUMMARY:Stallrunde", "RECURRENCE-ID;TZID=Europe/Berlin:20270315T090000", "DTSTART;TZID=Europe/Berlin:20270315T090000",
               "STATUS:CANCELLED", uid=UID))
    ergebnis = lesen(text)
    assert ergebnis["uebergangen"] == 0
    for t in ergebnis["termine"]:
        speicher.termin_aufnehmen(konto, t)
    assert [(t["titel"], t["beginn"]) for t in speicher.termine()] == [
        ("Stallrunde", "2027-03-01T08:00:00Z"), ("Stallrunde später", "2027-03-08T13:00:00Z"), ("Stallrunde", "2027-03-22T08:00:00Z")]
    # Zweiter Lauf: nichts ändert sich.
    assert {speicher.termin_aufnehmen(konto, t)["grund"] for t in ergebnis["termine"]} == {"unveraendert"}
    assert len(speicher.termine()) == 3


def test_ac4_verschobener_einzeltermin_ausserhalb_des_zeitraums_laesst_den_regulaeren_wegfallen():
    text = kalender(
        termin("DTSTART:20270301T080000Z", "DTEND:20270301T090000Z", "RRULE:FREQ=DAILY;COUNT=3"),
        termin("RECURRENCE-ID:20270302T080000Z", "DTSTART:20270902T080000Z", "DTEND:20270902T090000Z"))
    assert starts(lesen(text, von="2027-03-01", bis="2027-03-10")["termine"]) == ["2027-03-01T08:00:00Z", "2027-03-03T08:00:00Z"]


# ---- AC-5 ------------------------------------------------------------------------------------------------------------

def tage(e: list[dict]) -> list[str]:
    return [t["beginn"][5:10] for t in e]


def test_ac5_monatlich_am_selben_tag_und_der_31_entfaellt():
    e = serie("RRULE:FREQ=MONTHLY", beginn="DTSTART;VALUE=DATE:20270131", dauer="", bis="2027-08-01")
    assert [t["beginn"] for t in e] == ["2027-03-31", "2027-05-31", "2027-07-31"]


def test_ac5_letzter_tag_zweiter_dienstag_letzter_freitag():
    kw = dict(von="2027-03-01", bis="2027-06-01", beginn="DTSTART;VALUE=DATE:20270301", dauer="")
    assert tage(serie("RRULE:FREQ=MONTHLY;BYMONTHDAY=-1", **kw)) == ["03-31", "04-30", "05-31"]
    assert tage(serie("RRULE:FREQ=MONTHLY;BYDAY=2TU", **kw)) == ["03-09", "04-13", "05-11"]
    assert tage(serie("RRULE:FREQ=MONTHLY;BYDAY=-1FR", **kw)) == ["03-26", "04-30", "05-28"]


def test_ac5_letzter_werktag_mit_bysetpos():
    e = serie("RRULE:FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1", beginn="DTSTART;VALUE=DATE:20270301", dauer="",
              von="2027-03-01", bis="2027-06-01")
    assert tage(e) == ["03-31", "04-30", "05-31"]  # der Beginn (Montag, 1.3.) passt nicht zur Regel und fehlt


def test_ac5_jaehrlich_mit_bymonth():
    e = serie("RRULE:FREQ=YEARLY;BYMONTH=6;COUNT=3", beginn="DTSTART;VALUE=DATE:20270615", dauer="", von="2027-01-01", bis="2031-01-01")
    assert [t["beginn"] for t in e] == ["2027-06-15", "2028-06-15", "2029-06-15"]


# ---- AC-6 ------------------------------------------------------------------------------------------------------------

def test_ac6_taeglich_ueber_fruehjahr_und_herbst():
    e = serie("RRULE:FREQ=DAILY", von="2027-03-26", bis="2027-03-30")
    assert starts(e) == ["2027-03-26T08:00:00Z", "2027-03-27T08:00:00Z", "2027-03-28T07:00:00Z", "2027-03-29T07:00:00Z"]
    e = serie("RRULE:FREQ=DAILY", von="2027-10-29", bis="2027-11-02")
    assert starts(e) == ["2027-10-29T07:00:00Z", "2027-10-30T07:00:00Z", "2027-10-31T08:00:00Z", "2027-11-01T08:00:00Z"]


def test_ac6_mehrere_wochentage():
    e = serie("RRULE:FREQ=WEEKLY;BYDAY=MO,WE", von="2027-03-01", bis="2027-03-11")
    assert starts(e) == ["2027-03-01T08:00:00Z", "2027-03-03T08:00:00Z", "2027-03-08T08:00:00Z", "2027-03-10T08:00:00Z"]


def test_ac6_luecke_der_umstellung_und_doppelte_stunde():
    # 02:30 gibt es am 28.3.2027 nicht (Lücke): Versatz vor der Lücke, also 01:30 UTC = 03:30 Sommerzeit.
    e = serie("RRULE:FREQ=DAILY", beginn="DTSTART;TZID=Europe/Berlin:20270327T023000", dauer="", von="2027-03-27", bis="2027-03-30")
    assert starts(e) == ["2027-03-27T01:30:00Z", "2027-03-28T01:30:00Z", "2027-03-29T00:30:00Z"]
    # 02:30 gibt es am 31.10.2027 zweimal: die erste.
    e = serie("RRULE:FREQ=DAILY", beginn="DTSTART;TZID=Europe/Berlin:20271030T023000", dauer="", von="2027-10-30", bis="2027-11-02")
    assert starts(e) == ["2027-10-30T00:30:00Z", "2027-10-31T00:30:00Z", "2027-11-01T01:30:00Z"]


# ---- AC-7 ------------------------------------------------------------------------------------------------------------

def test_ac7_ganztaegig_ohne_verschiebung_und_mehrtaegig_behaelt_die_laenge():
    e = serie("RRULE:FREQ=WEEKLY;COUNT=3", beginn="DTSTART;VALUE=DATE:20270325", dauer="DTEND;VALUE=DATE:20270328",
              von="2027-03-01", bis="2027-06-01")
    assert [(t["beginn"], t["ende"], t["ganztags"]) for t in e] == [
        ("2027-03-25", "2027-03-27", True), ("2027-04-01", "2027-04-03", True), ("2027-04-08", "2027-04-10", True)]
    assert [t["folge"] for t in e] == ["2027-03-25", "2027-04-01", "2027-04-08"]


# ---- AC-8 ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("regel", ["FREQ=HOURLY", "FREQ=WEEKLY;BYWEEKNO=3", "FREQ=DAILY;BYHOUR=9", "FREQ=YEARLY;BYDAY=1MO",
                                   "FREQ=NIE", "COUNT=3", "FREQ=WEEKLY;INTERVAL=0", "FREQ=WEEKLY;COUNT=x"])
def test_ac8_unbekannte_oder_kaputte_regel_uebergeht_nur_diesen_stamm(regel):
    text = kalender(termin("SUMMARY:Kaputt", "DTSTART:20270301T080000Z", f"RRULE:{regel}", uid="kaputt@lindenhof.example"),
                    termin("SUMMARY:Einzeln", "DTSTART:20270302T080000Z", uid="einzeln@lindenhof.example"))
    ergebnis = lesen(text)
    assert ergebnis["uebergangen"] == 1 and [t["titel"] for t in ergebnis["termine"]] == ["Einzeln"]


def test_ac8_zu_viele_einzeltermine_uebergeht_den_stamm():
    text = kalender(termin("DTSTART:20270301T080000Z", "RRULE:FREQ=DAILY"))
    ergebnis = lesen(text, von="2027-03-01", bis="2032-03-01")
    assert ergebnis == {"termine": [], "uebergangen": 1}


def test_ac8_weit_zurueckliegender_beginn_rechnet_nicht_endlos():
    ergebnis = lesen(kalender(termin("DTSTART:19700101T080000Z", "RRULE:FREQ=DAILY")), von="2027-03-01", bis="2027-03-03")
    assert ergebnis["uebergangen"] == 0 and len(ergebnis["termine"]) == 2


# ---- AC-9 ------------------------------------------------------------------------------------------------------------

def test_ac9_serie_im_speicher_und_zweiter_lauf_aendert_nichts(speicher):
    konto = speicher.konto_anlegen({"kanal": "kalender", "kurzname": "hofkalender", "bezeichnung": "Hofkalender"})["id"]
    termine = serie("RRULE:FREQ=WEEKLY;COUNT=5", "ATTENDEE:mailto:ole@lindenhof.example", "LOCATION:Stall 3")
    assert [speicher.termin_aufnehmen(konto, t)["aufgenommen"] for t in termine] == [True] * 5
    assert len(speicher.termine()) == 5 and {t["ort"] for t in speicher.termine()} == {"Stall 3"}
    assert {speicher.termin_aufnehmen(konto, t)["grund"] for t in termine} == {"unveraendert"}
    assert len(speicher.termine()) == 5
