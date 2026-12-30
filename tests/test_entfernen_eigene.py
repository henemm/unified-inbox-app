"""„Aus Inbox entfernen“ ist sichtbar, wo nichts schützt, auch ohne fremdes Gegenüber (#736). Alle Daten sind erfunden."""
import pytest

from test_lernen_regeln import ANNA, BRANDT, ICH, IDA, KRUMM, bereich, kennung, mail, welt, _vor  # noqa: F401

pytestmark = pytest.mark.ablehnen

_NR = iter(range(1, 10_000))


def formular(s, konto, betreff="Neue Anfrage 1001"):
    """Eine eigene Mail ohne fremden Empfänger, die der Eingang annimmt (Kontaktformular mit fremder Antwortadresse)."""
    nr = next(_NR)
    return s.rohnachricht_aufnehmen(konto, {
        "kennung": f"<f{nr}@formular.example>", "unterhaltung": {"kennung": f"formular-{nr}", "titel": betreff, "art": "direkt"},
        "zeit": _vor(days=1), "richtung": "ausgehend", "von": {"art": "mail", "wert": ICH[1], "name": ICH[0]}, "an": [],
        "antwort_an": ["kundin@fremd.example"], "betreff": betreff, "text": "Geheimer Nachrichtentext quark"})


def offen(s, u):
    return s.unterhaltung(u)["entfernbar"]


def test_ohne_gegenueber_offen_entfernt_nur_diese_und_ruecknehmbar(welt):
    s, k = welt
    erste, zweite = formular(s, k["mail"])["unterhaltung"], formular(s, k["mail"], "Neue Anfrage 1002")["unterhaltung"]
    vorher = bereich(s, erste), bereich(s, zweite)
    assert offen(s, erste) == "offen"
    h = s.handgriff("nicht_persoenlich", erste)
    assert "regel" not in h and s.regeln() == []
    assert (bereich(s, erste), bereich(s, zweite)) == ("rundschreiben", vorher[1])
    assert formular(s, k["mail"], "Neue Anfrage 1003")["aufgenommen"]  # echte Anfragen werden nie ausgesperrt
    s.handgriff_zuruecknehmen(h["id"])
    assert bereich(s, erste) == vorher[0]


def test_ungeschuetzter_absender_offen_geschuetzter_dahinter(welt):
    s, k = welt
    assert offen(s, mail(s, k["mail"], BRANDT)) == "offen"
    u = mail(s, k["mail"], IDA)
    s.person_anlegen({"name": IDA[0], "kennungen": [kennung(IDA)]})
    assert offen(s, u) == "mehr"
    beantwortet = mail(s, k["mail"], ANNA, faden="anna")
    mail(s, k["mail"], ANNA, faden="anna", ausgehend=True)
    assert offen(s, beantwortet) == "mehr" and offen(s, mail(s, k["mail"], ANNA)) == "mehr"
    fest = mail(s, k["mail"], KRUMM)
    s.handgriff("doch_persoenlich", fest)
    assert offen(s, fest) == "mehr"
