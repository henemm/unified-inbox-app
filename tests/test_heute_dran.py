"""Karte „Heute dran“ (Issue #576): wird bei jedem Aufruf aus dem aktuellen Stand berechnet (Fristen der Vorgänge, Zusagen, Termine).
Alle Daten sind erfunden."""
import pytest

from inbox.speicher import Speicher

JETZT = "2026-12-28T10:00:00Z"  # 11:00 Uhr in Berlin
TAG = "2026-12-28"
GEGEN = {"art": "mail", "wert": "jonas@albrecht-holzbau.example", "name": "Jonas Albrecht"}


def nachricht(speicher, kennung: str, zeit: str = "2026-12-27T08:12:00Z") -> dict:
    if not [k for k in speicher.konten() if k["kanal"] == "mail"]:
        speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "Mail"})
    konto = next(k["id"] for k in speicher.konten() if k["kanal"] == "mail")
    return speicher.rohnachricht_aufnehmen(konto, {
        "kennung": kennung, "unterhaltung": {"kennung": "faden:" + kennung, "titel": "Gauben " + kennung, "art": "direkt", "beteiligte": [GEGEN]},
        "zeit": zeit, "richtung": "eingehend", "von": GEGEN, "an": [], "text": "Können Sie die Mehrkosten freigeben?"})


def punkt(speicher, frist: str | None, text: str = "Mehrkosten freigeben", kennung: str = "m1") -> dict:
    n = nachricht(speicher, kennung)
    v = speicher.vorgang_anlegen("Lindenhof " + kennung, [n["nachricht"]], anlass="Baustelle")["id"]
    speicher.punkt_schreiben(v, "offen", text, [n["nachricht"]], frist=frist)
    return {"vorgang": v, "nachricht": n["nachricht"], "unterhaltung": n["unterhaltung"]}


def zusage(speicher, bis: str | None, kennung: str = "z1", text: str = "Entwurf der Einladung schicken") -> dict:
    n = nachricht(speicher, kennung)
    speicher.einordnung_setzen("zusage", {"unterhaltung": n["unterhaltung"]}, "von_mir", text, [n["nachricht"]],
                               angaben={"bis": bis} if bis else None)
    return n


def termin(speicher, kennung: str, beginn: str, ende: str, **kw) -> int:
    if not [k for k in speicher.konten() if k["kanal"] == "kalender"]:
        speicher.konto_anlegen({"kanal": "kalender", "kurzname": "kal", "bezeichnung": "Kalender"})
    konto = next(k["id"] for k in speicher.konten() if k["kanal"] == "kalender")
    roh = {"kennung": kennung + "@kalender.example", "titel": "Termin " + kennung, "beginn": beginn, "ende": ende, "teilnehmer": [GEGEN], **kw}
    return speicher.termin_aufnehmen(konto, roh)["termin"]


def dran(speicher) -> dict:
    return speicher.heute_dran(jetzt=JETZT)


def test_ohne_anlass_keine_zeilen(speicher):
    assert dran(speicher) == {"tag": TAG, "anzahl": 0, "zeilen": []}


def test_frist_heute_und_ueberfaellig_zaehlen_morgen_nicht(speicher):
    punkt(speicher, "2026-12-28", "Heute fällig", "a")
    punkt(speicher, "2026-12-24", "Längst fällig", "b")
    punkt(speicher, "2026-12-29", "Morgen fällig", "c")
    punkt(speicher, None, "Ohne Frist", "d")
    x = dran(speicher)
    assert [(z["art"], z["text"], z["stufe"]) for z in x["zeilen"]] == [("frist", "Längst fällig", "ueberfaellig"), ("frist", "Heute fällig", "heute")]
    assert x["anzahl"] == 2


def test_frist_fuehrt_zur_nachricht_des_belegs(speicher):
    p = punkt(speicher, TAG)
    (z,) = dran(speicher)["zeilen"]
    assert z["ziel"] == {"unterhaltung": p["unterhaltung"], "nachricht": p["nachricht"]}
    assert z["beleg"]["von"] == "Jonas Albrecht" and z["beleg"]["zeit"] == "2026-12-27T08:12:00Z"


def test_erledigter_vorgang_zaehlt_nicht(speicher):
    p = punkt(speicher, TAG)
    speicher.db.execute("UPDATE vorgaenge SET stand = 'erledigt' WHERE id = ?", (p["vorgang"],))
    assert dran(speicher)["anzahl"] == 0


def test_zusage_mit_datum_heute_oder_frueher_ohne_datum_nicht(speicher):
    zusage(speicher, TAG, "a", "Heute zugesagt")
    zusage(speicher, "2026-12-30", "b", "Später zugesagt")
    zusage(speicher, None, "c", "Ohne Datum zugesagt")
    (z,) = dran(speicher)["zeilen"]
    assert (z["art"], z["text"], z["stufe"]) == ("zusage", "Heute zugesagt", "heute")


def test_abgehakte_zusage_verschwindet_ohne_morgenlauf(speicher):
    n = zusage(speicher, TAG)
    assert dran(speicher)["anzahl"] == 1
    speicher.zusage_abhaken(speicher.zusagen()[0]["id"], True)
    assert dran(speicher)["anzahl"] == 0
    assert n


def test_nur_der_naechste_termin_von_heute_laufende_zaehlt_vergangene_nicht(speicher):
    termin(speicher, "frueh", "2026-12-28T07:00:00Z", "2026-12-28T08:00:00Z")  # 08:00 Berlin, vorbei
    termin(speicher, "laeuft", "2026-12-28T09:30:00Z", "2026-12-28T10:30:00Z")  # läuft jetzt
    termin(speicher, "spaet", "2026-12-28T14:30:00Z", "2026-12-28T15:30:00Z")
    termin(speicher, "morgen", "2026-12-29T14:30:00Z", "2026-12-29T15:30:00Z")
    (z,) = dran(speicher)["zeilen"]
    assert (z["art"], z["text"], z["beginn"]) == ("termin", "Termin laeuft", "2026-12-28T09:30:00Z")


def test_reihenfolge_frist_zusage_termin_und_zahl_nennt_alle(speicher):
    termin(speicher, "t", "2026-12-28T14:30:00Z", "2026-12-28T15:30:00Z")
    zusage(speicher, TAG, "z")
    for i in range(4):
        punkt(speicher, TAG, f"Frist {i}", f"f{i}")
    x = dran(speicher)
    assert [z["art"] for z in x["zeilen"]] == ["frist"] * 4 + ["zusage", "termin"]
    assert x["anzahl"] == 6


def test_neue_frist_erscheint_sofort(speicher):
    assert dran(speicher)["anzahl"] == 0
    punkt(speicher, TAG)
    assert dran(speicher)["anzahl"] == 1


def test_tag_gilt_in_der_zeitzone_der_instanz(speicher):
    punkt(speicher, "2026-12-29")
    assert speicher.heute_dran(jetzt="2026-12-28T23:30:00Z")["anzahl"] == 1  # 00:30 Uhr am 29.12. in Berlin
    assert speicher.heute_dran(jetzt="2026-12-28T22:30:00Z")["anzahl"] == 0


def test_erledigt_an_der_unterhaltung_nimmt_die_frist_aus_der_karte(speicher):  # #714
    p = punkt(speicher, "2026-12-27", "Gespräch zugesagt, Uhrzeit fehlt")
    assert dran(speicher)["anzahl"] == 1
    speicher.handgriff("erledigt", p["unterhaltung"])
    assert dran(speicher) == {"tag": TAG, "anzahl": 0, "zeilen": []}
    speicher.unterhaltung_erledigt(p["unterhaltung"], False)  # „Wieder offen“ holt den Anlass zurück
    assert dran(speicher)["anzahl"] == 1


def test_erledigt_an_der_unterhaltung_nimmt_die_zusage_aus_der_karte(speicher):  # #714
    n = zusage(speicher, TAG)
    speicher.handgriff("erledigt", n["unterhaltung"])
    assert dran(speicher)["anzahl"] == 0


def test_neue_nachricht_nach_erledigt_holt_den_anlass_zurueck(speicher):  # #714
    p = punkt(speicher, TAG)
    speicher.handgriff("erledigt", p["unterhaltung"])
    konto = next(k["id"] for k in speicher.konten() if k["kanal"] == "mail")
    speicher.rohnachricht_aufnehmen(konto, {
        "kennung": "m1-neu", "unterhaltung": {"kennung": "faden:m1", "titel": "Gauben m1", "art": "direkt", "beteiligte": [GEGEN]},
        "zeit": "2026-12-28T09:00:00Z", "richtung": "eingehend", "von": GEGEN, "an": [], "text": "Und, wie sieht es aus?"})
    assert dran(speicher)["anzahl"] == 1


def test_erledigt_an_anderer_unterhaltung_laesst_die_frist_stehen(speicher):  # #714
    punkt(speicher, TAG, kennung="a")
    konto = next(k["id"] for k in speicher.konten() if k["kanal"] == "mail")
    fremd = {"art": "mail", "wert": "lea@sonnenhof.example", "name": "Lea Sonnenhof"}
    andere = speicher.rohnachricht_aufnehmen(konto, {
        "kennung": "b", "unterhaltung": {"kennung": "faden:b", "titel": "Anderes", "art": "direkt", "beteiligte": [fremd]},
        "zeit": "2026-12-27T09:00:00Z", "richtung": "eingehend", "von": fremd, "an": [], "text": "Kurze Frage"})
    speicher.handgriff("erledigt", andere["unterhaltung"])
    assert dran(speicher)["anzahl"] == 1
