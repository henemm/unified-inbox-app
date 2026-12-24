"""Zugänge gewählter Quellen in die Einstellungen der Instanz übertragen (betrieb/zugaenge_uebernehmen.py).

Die Kennungen AC-… verweisen auf docs/specs/fast/echte-quellen.md. Alle Daten sind erfunden; gearbeitet wird nur mit
Dateien in tmp_path.
"""
import os
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "betrieb"))
import zugaenge_uebernehmen as zu  # noqa: E402

ZUGAENGE = """INBOX_POSTFAECHER=mail-privat,mail-verein
INBOX_POSTFACH_MAIL_PRIVAT_HOST=imap.example.org
INBOX_POSTFACH_MAIL_PRIVAT_PORT=993
INBOX_POSTFACH_MAIL_PRIVAT_BENUTZER=robin.keller@example.org
INBOX_POSTFACH_MAIL_PRIVAT_PASSWORT=erfundenes Passwort 7!
INBOX_POSTFACH_MAIL_PRIVAT_ADRESSEN=robin.keller@example.org
INBOX_POSTFACH_MAIL_PRIVAT_BEZEICHNUNG=Mail privat
INBOX_POSTFACH_MAIL_PRIVAT_SMTP_HOST=smtp.example.org
INBOX_POSTFACH_MAIL_PRIVAT_SMTP_PASSWORT=smtp-geheim-42
INBOX_POSTFACH_MAIL_VEREIN_HOST=imap.verein.example
INBOX_POSTFACH_MAIL_VEREIN_PORT=993
INBOX_POSTFACH_MAIL_VEREIN_BENUTZER=kassenwart
INBOX_POSTFACH_MAIL_VEREIN_PASSWORT=vereins-passwort-9
INBOX_POSTFACH_MAIL_VEREIN_ADRESSEN=kasse@verein.example
INBOX_POSTFACH_MAIL_VEREIN_BEZEICHNUNG=Verein
INBOX_KALENDER=privat,familie
INBOX_KALENDER_PRIVAT_ART=caldav
INBOX_KALENDER_PRIVAT_ADRESSE=https://caldav.example.org/
INBOX_KALENDER_PRIVAT_BENUTZER=robin.keller@example.org
INBOX_KALENDER_PRIVAT_PASSWORT=kalender-geheim-5
INBOX_KALENDER_PRIVAT_TITEL=Privat
INBOX_KALENDER_FAMILIE_ART=abo
INBOX_KALENDER_FAMILIE_ADRESSE=https://kalender.example.org/abo/geheim-abc123.ics
INBOX_LINKEDIN=eigenes
INBOX_LINKEDIN_EIGENES_TOKEN=linkedin-schluessel-0815
INBOX_LINKEDIN_EIGENES_BEZEICHNUNG=LinkedIn
"""
EINSTELLUNGEN = """# Einstellungen einer erfundenen Instanz
INBOX_DATEN=/srv/inbox/daten/inbox.sqlite
INBOX_ADRESSE=https://inbox.example.org
INBOX_CLAUDE_BEFEHL=aus

# Postfächer
INBOX_POSTFAECHER=
INBOX_ZEITZONE=Europe/Berlin
"""
GEHEIM = ("PASSWORT", "BENUTZER", "ADRESSE", "TOKEN", "HOST")


def werte(text: str) -> dict:
    return dict(z.split("=", 1) for z in text.splitlines() if "=" in z and not z.startswith("#"))


def dateien(tmp_path, zugaenge=ZUGAENGE):
    z, e = tmp_path / "zugaenge.env", tmp_path / "einstellungen.env"
    z.write_text(zugaenge, "utf-8")
    e.write_text(EINSTELLUNGEN, "utf-8")
    e.chmod(0o640)
    return z, e


def sicherungen(tmp_path) -> list[Path]:
    return sorted(tmp_path.glob("einstellungen.env.vorher-*"))


def test_ein_postfach_und_ein_kalender(tmp_path):  # AC-7
    z, e = dateien(tmp_path)
    assert zu.main([str(z), str(e), "--postfach", "mail-privat", "--kalender", "familie"]) == 0
    neu, quelle = werte(e.read_text("utf-8")), werte(ZUGAENGE)
    lese = {f"INBOX_POSTFACH_MAIL_PRIVAT_{a}" for a in ("HOST", "PORT", "BENUTZER", "PASSWORT", "ADRESSEN", "BEZEICHNUNG")}
    kalender = {"INBOX_KALENDER_FAMILIE_ART", "INBOX_KALENDER_FAMILIE_ADRESSE"}
    assert set(neu) - set(werte(EINSTELLUNGEN)) == lese | kalender | {"INBOX_KALENDER"}
    assert {n: neu[n] for n in lese | kalender} == {n: quelle[n] for n in lese | kalender}
    assert neu["INBOX_POSTFAECHER"] == "mail-privat" and neu["INBOX_KALENDER"] == "familie"
    assert not [n for n in neu if "SMTP" in n]
    uebertragen = lese | kalender | {"INBOX_KALENDER", "INBOX_POSTFAECHER"}
    uebrige = [z for z in e.read_text("utf-8").splitlines(keepends=True) if z.split("=", 1)[0] not in uebertragen]
    assert uebrige == [z for z in EINSTELLUNGEN.splitlines(keepends=True) if not z.startswith("INBOX_POSTFAECHER=")]
    assert stat.S_IMODE(os.stat(e).st_mode) == 0o600
    sicherung, = sicherungen(tmp_path)
    assert sicherung.read_text("utf-8") == EINSTELLUNGEN and stat.S_IMODE(os.stat(sicherung).st_mode) == 0o600


def test_naechstes_postfach_ohne_doppel_und_wiederholbar(tmp_path):  # AC-8
    z, e = dateien(tmp_path)
    assert zu.main([str(z), str(e), "--postfach", "mail-privat", "--kalender", "familie"]) == 0
    assert zu.main([str(z), str(e), "--postfach", "mail-verein"]) == 0
    assert werte(e.read_text("utf-8"))["INBOX_POSTFAECHER"] == "mail-privat,mail-verein"
    stand = e.read_bytes()
    assert zu.main([str(z), str(e), "--postfach", "mail-verein"]) == 0
    assert zu.main([str(z), str(e), "--postfach", "mail-privat", "--kalender", "familie"]) == 0
    assert e.read_bytes() == stand and len(sicherungen(tmp_path)) == 4
    assert e.read_text("utf-8").count("INBOX_POSTFACH_MAIL_PRIVAT_HOST=") == 1


def test_fehlender_kurzname_oder_ungueltige_angabe_aendert_nichts(tmp_path):  # AC-9
    z, e = dateien(tmp_path)
    assert zu.main([str(z), str(e), "--postfach", "mail-privat", "mail-arbeit"]) == 1
    assert zu.main([str(z), str(e), "--kalender", "dienst"]) == 1
    assert zu.main([str(z), str(e)]) == 1
    z.write_text(ZUGAENGE.replace("MAIL_VEREIN_PORT=993", "MAIL_VEREIN_PORT=neunhundert"), "utf-8")
    assert zu.main([str(z), str(e), "--postfach", "mail-verein"]) == 1
    assert e.read_text("utf-8") == EINSTELLUNGEN and sicherungen(tmp_path) == []
    assert stat.S_IMODE(os.stat(e).st_mode) == 0o640


def test_kein_wert_in_der_ausgabe(tmp_path, capsys):  # AC-10
    z, e = dateien(tmp_path)
    assert zu.main([str(z), str(e), "--postfach", "mail-privat", "mail-verein", "--kalender", "privat", "familie", "--linkedin"]) == 0
    neu = werte(e.read_text("utf-8"))
    assert neu["INBOX_LINKEDIN_TOKEN"] == "linkedin-schluessel-0815" and not [n for n in neu if "LINKEDIN_EIGENES" in n]
    assert zu.main([str(z), str(e), "--postfach", "mail-fehlt"]) == 1
    z.write_text(ZUGAENGE.replace("MAIL_PRIVAT_HOST=imap.example.org", "MAIL_PRIVAT_HOST=imap://kaputt"), "utf-8")
    assert zu.main([str(z), str(e), "--postfach", "mail-privat"]) == 1
    ausgabe = capsys.readouterr().out
    assert "Postfach mail-privat: 6 Angaben" in ausgabe and "Kalender familie: 2 Angaben" in ausgabe and "LinkedIn: 1 Angabe" in ausgabe
    geheim = {w for n, w in werte(ZUGAENGE).items() if any(g in n for g in GEHEIM)} | {"imap://kaputt"}
    assert [w for w in geheim if w in ausgabe] == []
