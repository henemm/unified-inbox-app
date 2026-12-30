"""„Nicht persönlich“ legt sofort einen Filter an (#717): ohne Rückfrage, mit Rückgängig. Geschützt sind bestätigte
Kontakte, Unterhaltungen mit eigener Antwort und als persönlich festgelegte Absender. Alle Daten sind erfunden."""
import pytest

from test_eingang_ordnung import _alle_ids
from test_lernen_regeln import (ANNA, BRANDT, ICH, IDA, JONAS, KRUMM, LENA, _vor, bereich, kennung, mail, welt,  # noqa: F401
                                zahl_der_regeln)

pytestmark = pytest.mark.ablehnen

DIENST = ("Buchdienst Eingang", "eingang@buchdienst.example")


def kommt_an(s, konto, von, **mehr) -> bool:
    vorher = s.db.execute("SELECT COUNT(*) FROM nachrichten").fetchone()[0]
    mail(s, konto, von, **mehr)
    return s.db.execute("SELECT COUNT(*) FROM nachrichten").fetchone()[0] > vorher


def weiterleiten(s, konto, an=DIENST, faden=None):
    return mail(s, konto, an, faden=faden, ausgehend=True, betreff="Fwd: Eingangsrechnung")


def test_ein_tipp_filtert_den_absender(welt):
    s, k = welt
    u = mail(s, k["mail"], BRANDT)
    h = s.handgriff("nicht_persoenlich", u)
    assert h["regel"]["id"] == s.regeln()[0]["id"] and "regel_angebot" not in h
    assert bereich(s, u) == "rundschreiben"
    assert not kommt_an(s, k["mail"], BRANDT)
    assert kommt_an(s, k["mail"], KRUMM)


def test_ruecknahme_nimmt_den_filter_weg(welt):
    s, k = welt
    u = mail(s, k["mail"], BRANDT)
    h = s.handgriff("nicht_persoenlich", u)
    s.handgriff_zuruecknehmen(h["id"])
    assert s.regeln() == [] and kommt_an(s, k["mail"], BRANDT)


def test_filterliste_nimmt_den_filter_weg(welt):
    s, k = welt
    h = s.handgriff("nicht_persoenlich", mail(s, k["mail"], BRANDT))
    s.regel_zuruecknehmen(h["regel"]["id"])
    assert kommt_an(s, k["mail"], BRANDT)


def test_zweiter_tipp_legt_keinen_zweiten_filter_an(welt):
    s, k = welt
    u = mail(s, k["mail"], BRANDT)
    s.handgriff("nicht_persoenlich", u)
    s.db.execute("UPDATE handgriffe SET zeit = '2026-12-01T10:00:00Z'")  # nicht im selben Zug
    zweiter = s.handgriff("nicht_persoenlich", u)
    assert "regel" not in zweiter and zahl_der_regeln(s) == 1
    s.handgriff_zuruecknehmen(zweiter["id"])
    assert zahl_der_regeln(s) == 1 and len(s.regeln()) == 1


# ---- Schutz ----------------------------------------------------------------------------------------------------------

def kein_filter(s, k, u, wer):
    h = s.handgriff("nicht_persoenlich", u)
    assert "regel" not in h and s.regeln() == []
    assert kommt_an(s, k["mail"], wer)


def test_bestaetigter_kontakt_wird_nie_gefiltert(welt):
    s, k = welt
    u = mail(s, k["mail"], IDA)
    s.person_anlegen({"name": IDA[0], "kennungen": [kennung(IDA)]})
    kein_filter(s, k, u, IDA)


def test_bestaetigter_kontakt_in_kopie_verhindert_den_filter(welt):
    s, k = welt
    s.person_anlegen({"name": IDA[0], "kennungen": [kennung(IDA)]})
    u = s.rohnachricht_aufnehmen(k["mail"], {
        "kennung": "<kopie@lernen.example>", "unterhaltung": {"kennung": "kopie", "art": "direkt"},
        "zeit": "2026-12-20T10:00:00+01:00", "von": {"art": "mail", "wert": BRANDT[1]},
        "an": [{"art": "mail", "wert": ICH[1]}, {"art": "mail", "wert": IDA[1], "rolle": "kopie"}], "text": "x"})["unterhaltung"]
    kein_filter(s, k, u, BRANDT)


def test_eigene_antwort_im_faden_verhindert_den_filter(welt):
    s, k = welt
    u = mail(s, k["mail"], ANNA, faden="anna")
    mail(s, k["mail"], ANNA, faden="anna", ausgehend=True)
    kein_filter(s, k, u, ANNA)


def test_eigene_antwort_in_einer_anderen_unterhaltung_verhindert_den_filter(welt):
    s, k = welt
    mail(s, k["mail"], JONAS, faden="alt")
    mail(s, k["mail"], JONAS, faden="alt", ausgehend=True)
    kein_filter(s, k, mail(s, k["mail"], JONAS, faden="neu"), JONAS)


def test_als_persoenlich_festgelegt_wird_beim_ersten_tipp_nicht_gefiltert(welt):
    s, k = welt
    u = mail(s, k["mail"], LENA)
    s.handgriff("doch_persoenlich", u)
    kein_filter(s, k, u, LENA)


def test_mehrere_absender_in_einer_unterhaltung_bleiben_ungefiltert(welt):
    s, k = welt
    u = mail(s, k["mail"], BRANDT, faden="zwei")
    mail(s, k["mail"], KRUMM, faden="zwei")
    kein_filter(s, k, u, KRUMM)


# ---- Eigene Weiterleitungen ohne Antwort -----------------------------------------------------------------------------

def test_weiterleitung_ein_tipp_und_kuenftige_kommen_nicht_mehr(welt):
    s, k = welt
    alt, u = weiterleiten(s, k["mail"]), weiterleiten(s, k["mail"])
    h = s.handgriff("nicht_persoenlich", u)
    assert h["regel"] and s.regeln()[0]["betrifft"] == 2
    assert bereich(s, alt) == "rundschreiben"
    assert not kommt_an(s, k["mail"], DIENST, ausgehend=True, betreff="Fwd: Eingangsrechnung")
    assert not kommt_an(s, k["mail"], DIENST)  # auch die Eingangsbestätigung des Dienstes
    assert kommt_an(s, k["mail"], KRUMM, ausgehend=True)  # Weiterleitungen an andere bleiben
    s.handgriff_zuruecknehmen(h["id"])
    assert kommt_an(s, k["mail"], DIENST, ausgehend=True)


def test_weiterleitung_an_den_dienst_und_an_andere_bleibt(welt):
    s, k = welt
    s.handgriff("nicht_persoenlich", weiterleiten(s, k["mail"]))
    antwort = s.rohnachricht_aufnehmen(k["mail"], {
        "kennung": "<beide@lernen.example>", "unterhaltung": {"kennung": "beide", "art": "direkt"},
        "zeit": "2026-12-20T10:00:00+01:00", "richtung": "ausgehend", "von": {"art": "mail", "wert": ICH[1]},
        "an": [{"art": "mail", "wert": DIENST[1]}, {"art": "mail", "wert": JONAS[1]}], "text": "x"})
    assert antwort["aufgenommen"]


def test_filter_aus_eingehendem_haelt_eigene_mails_nicht_auf(welt):
    s, k = welt
    s.handgriff("nicht_persoenlich", mail(s, k["mail"], BRANDT))
    assert kommt_an(s, k["mail"], BRANDT, ausgehend=True)


def test_weiterleitung_an_bestaetigten_kontakt_wird_nicht_gefiltert(welt):
    s, k = welt
    u = weiterleiten(s, k["mail"], an=IDA)
    s.person_anlegen({"name": IDA[0], "kennungen": [kennung(IDA)]})
    assert "regel" not in s.handgriff("nicht_persoenlich", u)
    assert kommt_an(s, k["mail"], IDA, ausgehend=True)


def test_weiterleitung_an_dialogpartner_wird_nicht_gefiltert(welt):
    s, k = welt
    mail(s, k["mail"], ANNA, faden="dialog")
    mail(s, k["mail"], ANNA, faden="dialog", ausgehend=True)
    assert "regel" not in s.handgriff("nicht_persoenlich", weiterleiten(s, k["mail"], an=ANNA))
    assert kommt_an(s, k["mail"], ANNA, ausgehend=True)


# ---- Nichts geht verloren (Gegenprüfung) -----------------------------------------------------------------------------

def test_neue_mail_ohne_weiterleitung_und_antwort_darauf_bleiben(welt):
    s, k = welt
    u = mail(s, k["mail"], JONAS, ausgehend=True, betreff="Kurze Frage")
    assert "regel" not in s.handgriff("nicht_persoenlich", u)


def test_nach_weiterleitungsfilter_kommt_neue_eigene_mail_und_die_antwort_an(welt):
    s, k = welt
    s.handgriff("nicht_persoenlich", weiterleiten(s, k["mail"], an=JONAS))
    assert kommt_an(s, k["mail"], JONAS, faden="frage", ausgehend=True, betreff="Kurze Frage")
    assert kommt_an(s, k["mail"], JONAS, faden="frage", betreff="Re: Kurze Frage")
    assert kommt_an(s, k["mail"], JONAS, betreff="Noch etwas")  # seit dem Gespräch ruht der Filter


def test_antwort_auf_abgelehnte_weiterleitung_bleibt(welt):
    s, k = welt
    s.handgriff("nicht_persoenlich", weiterleiten(s, k["mail"], an=JONAS))
    assert not kommt_an(s, k["mail"], JONAS, faden="weg", ausgehend=True, betreff="Fwd: Eingangsrechnung")
    antwort = s.rohnachricht_aufnehmen(k["mail"], {
        "kennung": "<antwort@lernen.example>", "unterhaltung": {"art": "direkt"},
        "verweise": ["<abgelehnt@lernen.example>"], "betreff": "Re: Fwd: Eingangsrechnung",
        "zeit": "2026-12-20T10:00:00+01:00", "von": {"art": "mail", "wert": JONAS[1]},
        "an": [{"art": "mail", "wert": ICH[1]}], "text": "Danke, eine Frage dazu"})
    assert antwort["aufgenommen"]


def test_spaeter_angeschriebener_absender_wird_nicht_mehr_abgelehnt(welt):
    s, k = welt
    s.handgriff("nicht_persoenlich", mail(s, k["mail"], BRANDT))
    mail(s, k["mail"], BRANDT, ausgehend=True, betreff="Ihr Angebot")
    assert kommt_an(s, k["mail"], BRANDT)


def test_wer_schon_angeschrieben_wurde_wird_nicht_gefiltert(welt):
    s, k = welt
    s.rohnachricht_aufnehmen(k["mail"], {
        "kennung": "<zwei@lernen.example>", "unterhaltung": {"kennung": "zwei-an", "art": "rundschreiben"},
        "zeit": "2026-12-19T10:00:00+01:00", "richtung": "ausgehend", "von": {"art": "mail", "wert": ICH[1]},
        "an": [{"art": "mail", "wert": KRUMM[1]}, {"art": "mail", "wert": JONAS[1]}], "text": "x"})
    kein_filter(s, k, mail(s, k["mail"], KRUMM, faden="rein"), KRUMM)


def eingang(s, konto, von, betreff, **mehr):
    """Eine eingehende Mail mit freien Angaben (Verweise, `gesendet_fehlt`)."""
    return s.rohnachricht_aufnehmen(konto, {
        "kennung": f"<{betreff}@lernen.example>".replace(" ", "-"), "unterhaltung": {"art": "direkt"}, "verweise": [],
        "betreff": betreff, "zeit": "2026-12-20T10:00:00+01:00", "von": {"art": "mail", "wert": von[1]},
        "an": [{"art": "mail", "wert": ICH[1]}], "text": "x", **mehr})["aufgenommen"]


def test_antwort_bleibt_wenn_gesendet_nicht_lesbar_ist(welt):
    s, k = welt
    s.handgriff("nicht_persoenlich", mail(s, k["mail"], BRANDT))
    assert eingang(s, k["mail"], BRANDT, "Re: Frage", verweise=["<meine@lernen.example>"], gesendet_fehlt=True)


def test_nach_absenderfilter_zaehlt_auch_eine_weiterleitung_als_anschreiben(welt):
    s, k = welt
    s.handgriff("nicht_persoenlich", mail(s, k["mail"], BRANDT))
    mail(s, k["mail"], BRANDT, ausgehend=True, betreff="Fwd: Plan")
    assert kommt_an(s, k["mail"], BRANDT, betreff="Zu deiner Mail")


def test_antwort_eines_dritten_aendert_die_art_des_filters_nicht(welt):
    s, k = welt
    u = weiterleiten(s, k["mail"], an=JONAS)
    s.handgriff("nicht_persoenlich", u)
    faden = s.db.execute("SELECT quelle_kennung FROM unterhaltungen WHERE id = ?", (u,)).fetchone()[0]
    mail(s, k["mail"], KRUMM, faden=faden)
    assert eingang(s, k["mail"], JONAS, "Frage dazu", verweise=["<abgelehnt@lernen.example>"])


def test_antwortbetreff_ohne_verweise_kommt_beim_weiterleitungsfilter_an(welt):
    s, k = welt
    s.handgriff("nicht_persoenlich", weiterleiten(s, k["mail"], an=JONAS))
    assert eingang(s, k["mail"], JONAS, "AW: Fwd: Eingangsrechnung")
    assert not eingang(s, k["mail"], JONAS, "Eingangsrechnung")


# ---- Was der Filter durchlässt, steht auch in der Inbox (seit #716 gibt es keinen anderen Ort) ------------------------

def in_inbox(s, unterhaltung: int) -> bool:
    return s.verlauf_vertreter(unterhaltung) in _alle_ids(s.bereiche(anzahl=200)["ordnung"])


def neu_eingegangen(s) -> int:
    return s.db.execute("SELECT unterhaltung_id FROM nachrichten ORDER BY id DESC LIMIT 1").fetchone()[0]


def test_neu_angeschrieben_antwort_und_neue_themen_stehen_in_der_inbox(welt):
    s, k = welt
    alt = mail(s, k["mail"], BRANDT)
    s.handgriff("nicht_persoenlich", alt)
    mail(s, k["mail"], BRANDT, faden="angebot", ausgehend=True, betreff="Ihr Angebot")
    antwort = mail(s, k["mail"], BRANDT, faden="angebot", betreff="Re: Ihr Angebot")
    thema = mail(s, k["mail"], BRANDT, betreff="Noch etwas")
    assert in_inbox(s, antwort) and in_inbox(s, thema)


def test_antwort_auf_abgelehnte_weiterleitung_steht_in_der_inbox(welt):
    s, k = welt
    s.handgriff("nicht_persoenlich", weiterleiten(s, k["mail"], an=JONAS))
    assert eingang(s, k["mail"], JONAS, "AW: Fwd: Eingangsrechnung", zeit=_vor(days=1))
    assert in_inbox(s, neu_eingegangen(s))


def test_gefilterter_im_eigenen_gespraech_blendet_es_nicht_aus(welt):
    s, k = welt
    s.handgriff("nicht_persoenlich", mail(s, k["mail"], BRANDT))
    u = mail(s, k["mail"], KRUMM, faden="gespraech")
    mail(s, k["mail"], KRUMM, faden="gespraech", ausgehend=True)
    s.db.execute("UPDATE unterhaltungen SET art = 'direkt' WHERE id = ?", (u,))
    mail(s, k["mail"], BRANDT, faden="gespraech")
    assert in_inbox(s, u)


def test_gefiltertes_bleibt_draussen(welt):
    s, k = welt
    u = mail(s, k["mail"], BRANDT)
    assert in_inbox(s, u)
    s.handgriff("nicht_persoenlich", u)
    assert not in_inbox(s, u)
