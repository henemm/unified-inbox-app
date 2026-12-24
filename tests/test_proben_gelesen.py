"""Probe „Gelesen-Zustand“ (docs/context/proben/gelesen.py) gegen das nachgestellte Postfach (tests/postfach.py).

Die Kennungen AC-… verweisen auf docs/specs/fast/echte-quellen.md. Alle Daten sind erfunden.
"""
import imaplib
import json
import os
import stat
import sys
from pathlib import Path

import pytest

import postfach as pf
from inbox import abruf_mail
from inbox.einstellungen import Postfach as Zugang
from inbox.speicher import Speicher

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "docs/context/proben"))
import gelesen  # noqa: E402

ERLAUBT = {"CAPABILITY", "LOGIN", "LIST", "EXAMINE", "UID FETCH", "LOGOUT"}  # CAPABILITY schickt imaplib von selbst
EIGENER_ORDNER = "Rechnungen Lindenhof"  # leer
UMGEBUNG = {"INBOX_POSTFAECHER": "mail-privat", "INBOX_POSTFACH_MAIL_PRIVAT_HOST": "imap.example.org",
            "INBOX_POSTFACH_MAIL_PRIVAT_BENUTZER": pf.BENUTZER, "INBOX_POSTFACH_MAIL_PRIVAT_PASSWORT": pf.PASSWORT}


@pytest.fixture
def server():
    """Beispiel-Postfach mit einem leeren eigenen Ordner, einer gelesenen und markierten Mail; „Archiv“ ist nicht wählbar."""
    p = pf.beispiel_postfach()
    p.ordner_anlegen(EIGENER_ORDNER)
    p.ordner["INBOX"].nachrichten[1].kennzeichen |= {"\\Seen", "\\Flagged"}
    p.starten()
    yield p
    p.stoppen()


def stand(server, datei: Path) -> Path:
    gelesen.stand(datei, umgebung=UMGEBUNG, verbinden=server.verbinden)
    return datei


def zahlen(ergebnis: dict) -> dict:
    return ergebnis["postfaecher"]["mail-privat"]


def test_stand_liest_nur_kennzeichen_und_aendert_nichts(server, tmp_path):  # AC-1
    vorher = server.zustand()
    stand(server, tmp_path / "stand.json")
    befehle = set(server.befehle())
    assert befehle <= ERLAUBT and {"LOGIN", "LIST", "EXAMINE", "UID FETCH", "LOGOUT"} <= befehle
    geholt = [e["angaben"] for e in server.protokoll if e["befehl"] == "UID FETCH"]
    assert geholt and all(a == "1:* (UID FLAGS)" for a in geholt)
    geoeffnet = {e["angaben"].strip('"') for e in server.protokoll if e["befehl"] == "EXAMINE"}
    assert geoeffnet == set(server.ordner)  # der nicht wählbare Ordner bleibt zu
    assert len(geholt) == sum(1 for o in server.ordner.values() if o.nachrichten)  # leere Ordner ohne FETCH
    assert server.zustand() == vorher


def test_neue_mail_ist_keine_abweichung(server, tmp_path):  # AC-2
    vorher = stand(server, tmp_path / "vorher.json")
    server.ablegen("INBOX", pf.mail(pf.JONAS, [pf.ROBIN], "Termin Gaube", "Passt Dienstag?"), pf.JETZT)
    ergebnis = gelesen.vergleich(vorher, stand(server, tmp_path / "nachher.json"))
    assert ergebnis["urteil"] == "GLEICH" and ergebnis["ende"] == 0 and ergebnis["zeilen"][-1] == "GLEICH"
    z = zahlen(ergebnis)
    assert z["neu"] == 1 and z["geaendert"] == z["verschwunden"] == z["neu_nummeriert"] == z["ordner_fehlen"] == 0
    assert z["ordner"] == len(server.ordner) and z["nachrichten"] == sum(len(o.nachrichten) for o in server.ordner.values()) - 1


def test_gelesen_markiert_und_geloescht_ist_abweichung(server, tmp_path):  # AC-3
    vorher = stand(server, tmp_path / "vorher.json")
    eingang = server.ordner["INBOX"].nachrichten
    eingang[2].kennzeichen.add("\\Seen")
    del eingang[3]
    ergebnis = gelesen.vergleich(vorher, stand(server, tmp_path / "nachher.json"))
    assert ergebnis["urteil"] == "ABWEICHUNG" and ergebnis["ende"] == 1
    z = zahlen(ergebnis)
    assert z["geaendert"] == 1 and z["verschwunden"] == 1 and z["neu"] == 0
    assert z["ungelesen_nachher"] == z["ungelesen_vorher"] - 1


async def test_abruf_des_dienstes_ist_gleich_lesen_mit_select_nicht(server, tmp_path):  # AC-4
    speicher = Speicher(str(tmp_path / "inbox.sqlite"))
    zugang = Zugang(kurzname="mail-privat", host="imap.example.org", benutzer=pf.BENUTZER, passwort=pf.PASSWORT)
    konto = abruf_mail.konto_einrichten(speicher, zugang)
    vorher = stand(server, tmp_path / "vorher.json")
    ergebnis = await abruf_mail.abrufen(speicher, konto, zugang, verbinden=server.verbinden, jetzt=pf.JETZT)
    assert ergebnis["aufgenommen"] > 0
    nachher = stand(server, tmp_path / "nachher.json")
    assert gelesen.vergleich(vorher, nachher)["urteil"] == "GLEICH"
    speicher.schliessen()

    imap = server.verbinden()  # ein Abruf, der nicht nur liest: SELECT und FETCH ohne PEEK
    imap.login(pf.BENUTZER, pf.PASSWORT)
    imap.select("INBOX")
    imap.uid("FETCH", "1:*", "(BODY[])")
    imap.logout()
    ergebnis = gelesen.vergleich(nachher, stand(server, tmp_path / "danach.json"))
    assert ergebnis["urteil"] == "ABWEICHUNG" and ergebnis["ende"] == 1 and zahlen(ergebnis)["geaendert"] > 0


def test_recent_ist_keine_abweichung(server, tmp_path):  # Befund der Gegenprüfung: \Recent setzt jeder fremde SELECT
    vorher = stand(server, tmp_path / "vorher.json")
    server.ordner["INBOX"].nachrichten[2].kennzeichen.add("\\Recent")
    server.ordner["INBOX"].nachrichten[3].kennzeichen.add("\\RECENT")
    ergebnis = gelesen.vergleich(vorher, stand(server, tmp_path / "nachher.json"))
    assert ergebnis["urteil"] == "GLEICH" and ergebnis["ende"] == 0 and zahlen(ergebnis)["geaendert"] == 0


def test_neu_nummerierter_und_fehlender_ordner(server, tmp_path):  # AC-5
    vorher = stand(server, tmp_path / "vorher.json")
    server.ordner["Sent Messages"].gueltigkeit += 1
    del server.ordner["Entw&APw-rfe"]
    ergebnis = gelesen.vergleich(vorher, stand(server, tmp_path / "nachher.json"))
    z = zahlen(ergebnis)
    assert z["neu_nummeriert"] == 1 and z["ordner_fehlen"] == 1 and z["geaendert"] == z["verschwunden"] == 0
    assert ergebnis["urteil"] == "ABWEICHUNG" and ergebnis["ende"] == 1


def test_keine_namen_in_ausgabe_und_stand_datei(server, tmp_path, capsys, monkeypatch):  # AC-6
    falsch = "anderes erfundenes Passwort 3?"
    umgebung = {**UMGEBUNG, "INBOX_POSTFAECHER": "mail-privat,mail-verein", "INBOX_POSTFACH_MAIL_VEREIN_HOST": "imap.verein.example",
                "INBOX_POSTFACH_MAIL_VEREIN_BENUTZER": "kassenwart", "INBOX_POSTFACH_MAIL_VEREIN_PASSWORT": falsch}
    for name, wert in umgebung.items():
        monkeypatch.setenv(name, wert)
    vorher, nachher = tmp_path / "vorher.json", tmp_path / "nachher.json"
    assert gelesen.main(["stand", str(vorher)], verbinden=server.verbinden) == 0
    server.ordner["INBOX"].nachrichten[0].kennzeichen.add("\\Answered")
    assert gelesen.main(["stand", str(nachher), "--name", "mail-privat", "mail-verein"], verbinden=server.verbinden) == 0
    assert gelesen.main(["vergleich", str(vorher), str(nachher)]) == 1
    ausgabe = capsys.readouterr().out
    assert "mail-privat:" in ausgabe and "gestört (anmeldung)" in ausgabe and "ABWEICHUNG" in ausgabe
    verboten = [*server.ordner, "Archiv", "Entwürfe", "Sent", pf.BENUTZER, pf.PASSWORT, "kassenwart", falsch, "imap.example.org",
                "imap.verein.example", "Seen", "Flagged", "Answered", "Deleted", "Draft"]
    for datei in (vorher, nachher):
        assert stat.S_IMODE(os.stat(datei).st_mode) == 0o600
        text = datei.read_text("utf-8")
        assert json.loads(text)["postfaecher"]["mail-privat"]["ordner"]
        assert [w for w in verboten if w in text] == []
    assert [w for w in verboten if w in ausgabe] == []
