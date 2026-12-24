"""Abgleich von Personen aus Mails und Terminen mit LinkedIn-Kontakten (docs/context/proben/abgleich.py). Alle Daten sind erfunden."""
import sys
from pathlib import Path

import pytest

import beispiel
import postfach as pf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "docs/context/proben"))
import abgleich as ab  # noqa: E402
import linkedin  # noqa: E402
import quellen  # noqa: E402

ICAL = ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nSUMMARY:Kaffee mit Jonas Albrecht\\, Lindenhof\r\nORGANIZER;CN=Robin Keller:mailto:robin@keller.example\r\n"
        "ATTENDEE;PARTSTAT=ACCEPTED;CN=\"Sommer, \r\n Ida\";ROLE=X:mailto:IDA@example.org\r\nATTENDEE;CN=Raum:mailto:raum@example.org\r\n"
        "END:VEVENT\r\nBEGIN:VEVENT\r\nSUMMARY:Zahnarzt\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
WERTE = {"INBOX_POSTFAECHER": "privat", linkedin.SCHLUESSEL: "erfunden"}


def kontakt(vor, nach):
    return {"First Name": vor, "Last Name": nach}


def zahlen(adressen, *kontakte, eigene=(), ich=""):
    adressen = {w: ab.Adresse({n}) for w, n in adressen.items()}
    alle = ab.abgleichen(adressen, ab.Kontakte([kontakt(*k) for k in kontakte]), set(eigene), ich)["alle"]
    return {k: v for k, v in alle.items() if v}


@pytest.mark.parametrize("name, adresse, stufe", [
    ("Müller, Jörg", "a@example.org", "genau"), ("Dr. Jörg Müller", "a@example.org", "genau"),
    ("Joerg Mueller", "a@example.org", "aehnlich"), ("Jörg Peter Müller", "a@example.org", "aehnlich"),
    ("", "joerg.mueller@example.org", "aehnlich"), ("", "ida.sommer@example.org", "genau_ueber_adresse"),
    ("Jon Winter", "a@example.org", "mehrdeutig"), ("Jörg Winter", "a@example.org", "kein_kontakt"),
    ("Jörg", "a@example.org", "ohne_vollen_namen"), ("", "j.mueller@example.org", "ohne_vollen_namen")])
def test_stufen(name, adresse, stufe):
    kontakte = (("Jörg", "Müller"), ("Ida", "Sommer"), ("Jon", "Winter"), ("Jon", "Winter"))
    assert zahlen({adresse: name}, *kontakte) == {"personen": 1, stufe: 1}


def test_eine_person_mit_zwei_adressen_zaehlt_einmal_und_ich_gar_nicht():
    adressen = {"ida@a.example": "Ida Sommer", "ida@b.example": "Sommer, Ida", "ich@a.example": "", "ich@b.example": "Robin Keller"}
    assert zahlen(adressen, ("Ida", "Sommer"), eigene={"ich@a.example"}, ich="keller robin") == {"personen": 1, "genau": 1}


@pytest.fixture
def server():
    p = pf.beispiel_postfach()
    p.starten()
    yield p
    p.stoppen()


@pytest.fixture
def quellen_ersatz(monkeypatch, server):
    """Ein Postfach (nachgestellter Server), ein Kalender und die LinkedIn-Bereiche."""
    zugang = ab.einstellungen.Postfach(kurzname="privat", host="imap.example.org", benutzer=pf.BENUTZER, passwort=pf.PASSWORT,
                                       adressen=(beispiel.ICH_PRIVAT, beispiel.ICH_ARBEIT))
    monkeypatch.setattr(ab.einstellungen, "laden", lambda w: type("E", (), {"postfaecher": (zugang,)}))
    monkeypatch.setattr(quellen, "kalender_laden", lambda w: ["kalender"])
    monkeypatch.setattr(quellen, "ical_texte", lambda k, jetzt: [ICAL])
    bestand = {"CONNECTIONS": [kontakt("Jonas", "Albrecht"), kontakt("Ida", "Sommer")], "PROFILE": [kontakt("Robin", "Keller")]}
    monkeypatch.setattr(linkedin, "bestand", lambda token, bereich: (bestand[bereich], 1))
    monkeypatch.setattr(linkedin, "aenderungen", lambda token, jetzt: [])
    return server


def test_messung_liest_nur_koepfe_und_nennt_nur_zahlen(quellen_ersatz):
    server, vorher = quellen_ersatz, quellen_ersatz.zustand()
    w = ab.messen(WERTE, pf.JETZT, server.verbinden)
    assert w["gestoert"] == {} and w["Änderungen"]["ereignisse"] == 0
    # Jonas (beide Richtungen), Ida (nur gesendet) und Mehmet; Rundschreiben und automatische Absender zählen nicht.
    alle, beide = w["Mails"]["alle"], w["Mails"]["beide_richtungen"]
    assert alle["genau"] == 2 and alle["kein_kontakt"] >= 1 and (beide["personen"], beide["genau"]) == (2, 1)
    assert w["Termine"] == {"titel": 2, "titel_nennt_kontakt": 1, "beteiligte": {
        "personen": 2, "genau": 1, "genau_ueber_adresse": 0, "aehnlich": 0, "mehrdeutig": 0, "kein_kontakt": 0, "ohne_vollen_namen": 1}}
    for inhalt in ("Jonas", "Ida", "Keller", "example", "Zahnarzt", "albrecht"):
        assert inhalt not in repr(w)
    holen = [e["angaben"] for e in server.protokoll if e["befehl"] == "UID FETCH"]
    assert holen and all(h.endswith("(UID BODY.PEEK[HEADER])") for h in holen)
    assert server.zustand() == vorher and set(server.befehle()) <= {"CAPABILITY", "LOGIN", "LIST", "EXAMINE", "UID SEARCH", "UID FETCH", "LOGOUT"}


def test_gestoerte_quelle_wird_genannt_ohne_text(quellen_ersatz, monkeypatch):
    def kaputt(*a):
        raise RuntimeError("Dachstuhl")
    monkeypatch.setattr(quellen, "ical_texte", kaputt)
    w = ab.messen(WERTE, pf.JETZT, quellen_ersatz.verbinden)
    assert w["gestoert"] == {"Kalender 1": "RuntimeError"} and w["Mails"]["alle"]["genau"] == 2 and "Dachstuhl" not in repr(w)
