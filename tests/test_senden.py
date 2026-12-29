"""Senden einer Antwort auf eine E-Mail (inbox/senden.py) gegen den Test-SMTP-Server (tests/smtp_server.py).

Die Kennungen AC-… verweisen auf docs/specs/feature/antworten-senden-email.md. Alle Namen und Adressen sind erfunden.
"""
import email
import email.policy
import hashlib
import sqlite3

import pytest

import beispiel
from inbox import abruf_mail, einstellungen, mail, senden
from inbox.einstellungen import Postfach, SmtpZugang
from inbox.regeln import Fehler
from smtp_server import SmtpServer

ANNA = "anna@beispiel.example"
KENNUNG = "<a1@beispiel.example>"
FRUEHER = "<a0@beispiel.example>"
TEXT = "Hallo Anna,\n\ngern am Donnerstag um zehn.\n\nRobin"
VON_CLAUDE = {"art": "claude", "zeit": "2026-12-24T09:00:00Z", "belege": [1]}


def zugang(smtp: SmtpZugang | None = SmtpZugang(host="smtp.example.org", port=465, benutzer="robin", passwort="geheim-erfunden"),
           **mehr) -> Postfach:
    return Postfach(kurzname="mail-privat", host="imap.example.org", benutzer="robin", passwort="geheim-erfunden",
                    adressen=(beispiel.ICH_PRIVAT,), bezeichnung="Mail privat", smtp=smtp, **mehr)


def rohmail(betreff="Termin", kennung=KENNUNG, von=f"Anna Beispiel <{ANNA}>", reply_to="", references=FRUEHER) -> bytes:
    kopf = [f"From: {von}", f"To: Robin Keller <{beispiel.ICH_PRIVAT}>", f"Subject: {betreff}",
            "Date: Tue, 22 Dec 2026 10:00:00 +0100", f"Message-ID: {kennung}"]
    if references:
        kopf += [f"References: {references}", f"In-Reply-To: {references}"]
    if reply_to:
        kopf.append(f"Reply-To: {reply_to}")
    kopf += ["MIME-Version: 1.0", "Content-Type: text/plain; charset=utf-8"]
    return ("\r\n".join(kopf) + "\r\n\r\nPasst dir Donnerstag?\r\n").encode("utf-8")


@pytest.fixture
def server():
    s = SmtpServer().starten()
    yield s
    s.stoppen()


@pytest.fixture
def konto(speicher):
    return abruf_mail.konto_einrichten(speicher, zugang())


def aufnehmen(speicher, konto, daten: bytes, gesendet: bool = False) -> int:
    speicher.abschnitt_aufnehmen(konto, [mail.rohnachricht(daten, gesendet=gesendet)])
    kennung = mail.rohnachricht(daten)["kennung"]
    return speicher.db.execute("SELECT id FROM nachrichten WHERE quelle_kennung = ?", (kennung,)).fetchone()[0]


def antworten(speicher, server, nummer, schluessel="k-1", z=None, text=TEXT, herkunft=VON_CLAUDE, verbinden=None):
    return senden.antwort_senden(speicher, z or zugang(), nummer, text, herkunft=herkunft, geaendert=False,
                                 geraet="iPhone von Robin", einmal_schluessel=schluessel,
                                 verbinden=verbinden or server.verbinden)


def empfangen(server) -> email.message.EmailMessage:
    assert len(server.mails) == 1
    return email.message_from_bytes(server.mails[0]["daten"], policy=email.policy.default)


def ausgang(speicher) -> list:
    return speicher.db.execute("SELECT * FROM ausgang ORDER BY id").fetchall()


# ---- Empfänger, Text, Kopfzeilen (AC-1 bis AC-4) -------------------------------------------------------------------

def test_empfaenger_und_text(speicher, konto, server):  # AC-1
    nummer = aufnehmen(speicher, konto, rohmail())
    eintrag = antworten(speicher, server, nummer)
    assert eintrag["ergebnis"] == "gesendet"
    assert server.mails[0]["an"] == [ANNA]
    assert server.mails[0]["von"] == beispiel.ICH_PRIVAT
    m = empfangen(server)
    assert m["To"].addresses[0].addr_spec == ANNA and len(m["To"].addresses) == 1
    assert m["Cc"] is None and m["Bcc"] is None
    assert not m.is_multipart() and m.get_content_type() == "text/plain"
    assert m.get_content().replace("\r\n", "\n").rstrip("\n") == TEXT


def test_reply_to_wird_ignoriert(speicher, konto, server):  # AC-2
    nummer = aufnehmen(speicher, konto, rohmail(reply_to="Fremd <fremd@andere.example>"))
    antworten(speicher, server, nummer)
    assert server.mails[0]["an"] == [ANNA]
    assert "fremd@andere.example" not in "\n".join(speicher.db.iterdump())


def test_kopfzeilen(speicher, konto, server):  # AC-3
    nummer = aufnehmen(speicher, konto, rohmail())
    eintrag = antworten(speicher, server, nummer)
    m = empfangen(server)
    assert m["In-Reply-To"] == KENNUNG
    verweise = m["References"].split()
    assert verweise[-1] == KENNUNG and FRUEHER in verweise
    eigene = m["Message-ID"]
    assert eigene.startswith("<") and eigene.endswith("@" + beispiel.ICH_PRIVAT.split("@")[1] + ">")
    assert eigene not in (KENNUNG, FRUEHER)
    assert eintrag["message_id"] == eigene


@pytest.mark.parametrize("betreff, erwartet", [("Termin", "Re: Termin"), ("RE: Termin", "RE: Termin"), ("re: Termin", "re: Termin"),
                                                  ("AW: Termin", "AW: Termin"), ("Aw: Termin", "Aw: Termin")])  # #626: kein „Re: AW:“
def test_re_regel(speicher, konto, server, betreff, erwartet):  # AC-4
    nummer = aufnehmen(speicher, konto, rohmail(betreff=betreff))
    eintrag = antworten(speicher, server, nummer)
    assert empfangen(server)["Subject"] == erwartet
    assert eintrag["betreff"] == erwartet


# ---- Ergebnisse, Einmal-Schlüssel, Protokoll (AC-5 bis AC-7) -------------------------------------------------------

def test_server_fehler_als_ergebnis(speicher, konto, server):  # AC-5
    nummer = aufnehmen(speicher, konto, rohmail())
    server.abgelehnt = {ANNA}
    assert antworten(speicher, server, nummer, schluessel="k-abgelehnt")["ergebnis"] == "abgelehnt"
    server.abgelehnt = set()
    server.fehlercode = 554
    fehler = antworten(speicher, server, nummer, schluessel="k-fehler")
    assert fehler["ergebnis"] == "fehler" and fehler["fehlertext"]

    def weg(_zugang):
        raise ConnectionRefusedError("kein Server")
    assert antworten(speicher, server, nummer, schluessel="k-weg", verbinden=weg)["ergebnis"] == "fehler"
    assert server.mails == []
    assert [z["ergebnis"] for z in ausgang(speicher)] == ["abgelehnt", "fehler", "fehler"]

    # Einige von mehreren Empfängern abgelehnt: die Übermittlung meldet „teilweise“.
    server.fehlercode = None
    server.abgelehnt = {"zwei@beispiel.example"}
    nachricht = email.message.EmailMessage(policy=email.policy.SMTP)
    nachricht["From"], nachricht["To"], nachricht["Subject"] = beispiel.ICH_PRIVAT, ANNA, "Probe"
    nachricht.set_content("Probe")
    ergebnis, _ = senden.uebermitteln(zugang().smtp, nachricht, beispiel.ICH_PRIVAT, [ANNA, "zwei@beispiel.example"],
                                      verbinden=server.verbinden)
    assert ergebnis == "teilweise"
    assert server.mails[0]["an"] == [ANNA]


def test_gleicher_einmal_schluessel_sendet_nicht(speicher, konto, server):  # AC-6
    nummer = aufnehmen(speicher, konto, rohmail())
    erster = antworten(speicher, server, nummer, schluessel="k-1")
    zweiter = antworten(speicher, server, nummer, schluessel="k-1")
    assert len(server.mails) == 1
    assert len(ausgang(speicher)) == 1
    assert zweiter == erster


def test_protokoll_hat_alle_felder(speicher, konto, server):  # AC-7
    nummer = aufnehmen(speicher, konto, rohmail())
    vorher = []

    def verbinden(z):
        vorher.extend((dict(r)["ergebnis"], len(server.mails)) for r in ausgang(speicher))
        return server.verbinden(z)

    eintrag = antworten(speicher, server, nummer, verbinden=verbinden)
    assert vorher == [("offen", 0)]  # der Eintrag stand schon, bevor der Server die Mail bekam
    assert eintrag["zeit"] and eintrag["konto"] == "mail-privat"
    assert eintrag["an_name"] == "Anna Beispiel" and eintrag["an_adresse"] == ANNA
    assert eintrag["betreff"] == "Re: Termin"
    assert eintrag["herkunft"] == VON_CLAUDE
    assert eintrag["geaendert"] is False and eintrag["geraet"] == "iPhone von Robin"
    assert eintrag["ergebnis"] == "gesendet" and eintrag["einmal_schluessel"] == "k-1"
    assert eintrag["pruefwert"] == hashlib.sha256(TEXT.encode("utf-8")).hexdigest()
    assert eintrag["message_id"] == empfangen(server)["Message-ID"]
    assert TEXT not in "|".join(str(v) for v in dict(ausgang(speicher)[0]).values())  # der Text steht nicht im Protokoll
    assert speicher.ausgang_holen(eintrag["nummer"]) == eintrag

    betreiber = antworten(speicher, server, nummer, schluessel="k-2", herkunft={"art": "betreiber"})
    assert betreiber["herkunft"] == {"art": "betreiber"}


# ---- Schutz des Protokolls (AC-8, AC-9) ----------------------------------------------------------------------------

def _eintrag(speicher, schluessel="k-p") -> dict:
    return speicher.ausgang_anlegen({"einmal_schluessel": schluessel, "konto": "mail-privat", "an_name": "Anna Beispiel",
                                     "an_adresse": ANNA, "betreff": "Re: Termin", "herkunft": {"art": "betreiber"},
                                     "geaendert": True, "geraet": "Mac von Robin", "pruefwert": "0" * 64,
                                     "message_id": "<x1@keller.example>"})


def test_protokoll_unveraenderlich(speicher):  # AC-8
    eintrag = _eintrag(speicher)
    assert eintrag["ergebnis"] == "offen"
    nr = eintrag["nummer"]
    for sql in ("DELETE FROM ausgang WHERE id = ?", "UPDATE ausgang SET betreff = 'anders' WHERE id = ?",
                "UPDATE ausgang SET an_adresse = 'x@y.example' WHERE id = ?", "UPDATE ausgang SET geraet = 'anders' WHERE id = ?"):
        with pytest.raises(sqlite3.DatabaseError):
            speicher.db.execute(sql, (nr,))
    assert speicher.ausgang_holen(nr) == eintrag

    fertig = speicher.ausgang_ergebnis(nr, "gesendet")  # von „offen“ auf einen Endwert: erlaubt
    assert fertig["ergebnis"] == "gesendet"
    with pytest.raises((sqlite3.DatabaseError, Fehler)):
        speicher.ausgang_ergebnis(nr, "fehler", "später")
    with pytest.raises(sqlite3.DatabaseError):
        speicher.db.execute("UPDATE ausgang SET ergebnis = 'offen' WHERE id = ?", (nr,))
    with pytest.raises(sqlite3.DatabaseError):
        speicher.db.execute("DELETE FROM ausgang")
    assert speicher.ausgang_holen(nr) == fertig


def test_protokoll_ueberlebt_loeschen_von_konto_person_unterhaltung(speicher, konto, server):  # AC-9
    nummer = aufnehmen(speicher, konto, rohmail())
    zweite = aufnehmen(speicher, konto, rohmail(betreff="Anderes", kennung="<b1@beispiel.example>", references=""))
    person = speicher.person_anlegen({"name": "Anna Beispiel", "kennungen": [{"art": "mail", "wert": ANNA}]})["id"]
    eintrag = antworten(speicher, server, nummer)
    db = speicher.db
    u1 = db.execute("SELECT unterhaltung_id FROM nachrichten WHERE id = ?", (nummer,)).fetchone()[0]
    u2 = db.execute("SELECT unterhaltung_id FROM nachrichten WHERE id = ?", (zweite,)).fetchone()[0]
    # Unterhaltungen vereinen: die Nachrichten der einen wandern in die andere, die leere fällt weg.
    db.execute("UPDATE nachrichten SET unterhaltung_id = ? WHERE unterhaltung_id = ?", (u2, u1))
    db.execute("DELETE FROM unterhaltungen WHERE id = ?", (u1,))
    db.execute("DELETE FROM personen WHERE id = ?", (person,))
    db.execute("DELETE FROM unterhaltungen WHERE id = ?", (u2,))
    db.execute("DELETE FROM konten WHERE id = ?", (konto,))
    assert speicher.ausgang_holen(eintrag["nummer"]) == eintrag
    assert len(ausgang(speicher)) == 1


# ---- Aufnahme in die Unterhaltung (AC-10) --------------------------------------------------------------------------

def test_gesendete_mail_in_unterhaltung(speicher, konto, server):  # AC-10
    nummer = aufnehmen(speicher, konto, rohmail())
    eintrag = antworten(speicher, server, nummer)
    unterhaltung = speicher.nachricht(nummer)["unterhaltung"]
    nachrichten = speicher.nachrichten(unterhaltung, anzahl=50)["nachrichten"]
    gesendet = [n for n in nachrichten if n["richtung"] == "ausgehend"]
    assert len(gesendet) == 1 and gesendet[0]["text"].rstrip() == TEXT
    assert speicher.db.execute("SELECT quelle_kennung FROM nachrichten WHERE id = ?", (gesendet[0]["id"],)).fetchone()[0] \
        == eintrag["message_id"]
    # Der spätere Abruf derselben Mail aus „Gesendet“ legt sie nicht noch einmal an.
    speicher.abschnitt_aufnehmen(konto, [mail.rohnachricht(server.mails[0]["daten"], gesendet=True)])
    assert len(speicher.nachrichten(unterhaltung, anzahl=50)["nachrichten"]) == len(nachrichten)


# ---- Einstellungen (AC-11) -----------------------------------------------------------------------------------------

POSTFACH = {"INBOX_POSTFAECHER": "mail-privat", "INBOX_POSTFACH_MAIL_PRIVAT_HOST": "imap.example.org",
            "INBOX_POSTFACH_MAIL_PRIVAT_BENUTZER": "robin", "INBOX_POSTFACH_MAIL_PRIVAT_PASSWORT": "imap-geheim-erfunden",
            "INBOX_POSTFACH_MAIL_PRIVAT_ADRESSEN": beispiel.ICH_PRIVAT}


def test_ohne_smtp_nur_lesen_und_rueckfall(speicher, konto, server):  # AC-11
    ohne = einstellungen.laden(POSTFACH).postfaecher[0]
    assert ohne.smtp is None
    nummer = aufnehmen(speicher, konto, rohmail())
    with pytest.raises(Fehler) as fehler:
        antworten(speicher, server, nummer, z=ohne)
    assert fehler.value.code == "nur_lesen"  # #124: eigener Fehler statt „postfach“
    assert ausgang(speicher) == [] and server.mails == []

    mit = einstellungen.laden({**POSTFACH, "INBOX_POSTFACH_MAIL_PRIVAT_SMTP_HOST": "smtp.example.org"}).postfaecher[0]
    assert mit.smtp == SmtpZugang(host="smtp.example.org", port=465, benutzer="robin", passwort="imap-geheim-erfunden")
    assert "imap-geheim-erfunden" not in repr(mit.smtp) and "imap-geheim-erfunden" not in repr(mit)

    eigen = einstellungen.laden({**POSTFACH, "INBOX_POSTFACH_MAIL_PRIVAT_SMTP_HOST": "smtp.example.org",
                                 "INBOX_POSTFACH_MAIL_PRIVAT_SMTP_PORT": "587", "INBOX_POSTFACH_MAIL_PRIVAT_SMTP_BENUTZER": "versand",
                                 "INBOX_POSTFACH_MAIL_PRIVAT_SMTP_PASSWORT": "smtp-geheim-erfunden"}).postfaecher[0]
    assert eigen.smtp == SmtpZugang(host="smtp.example.org", port=587, benutzer="versand", passwort="smtp-geheim-erfunden")

    with pytest.raises(Fehler):
        einstellungen.laden({**POSTFACH, "INBOX_POSTFACH_MAIL_PRIVAT_SMTP_HOST": "smtp.example.org",
                             "INBOX_POSTFACH_MAIL_PRIVAT_SMTP_PORT": "nein"})


# ---- Kopf-Injektion (AC-12) ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("betreff", ["Termin\r\nBcc: boese@andere.example", "Termin\nBcc: boese@andere.example"])
def test_zeilenumbruch_im_kopf_abgelehnt(speicher, konto, server, betreff):  # AC-12
    nummer = aufnehmen(speicher, konto, rohmail())
    # Der gespeicherte Betreff und Name enthalten einen Umbruch (so, wie sie aus einer anderen Quelle kommen könnten).
    speicher.db.execute("UPDATE nachrichten SET betreff = ? WHERE id = ?", (betreff, nummer))
    with pytest.raises(Fehler):
        antworten(speicher, server, nummer)
    speicher.db.execute("UPDATE nachrichten SET betreff = 'Termin' WHERE id = ?", (nummer,))
    speicher.db.execute("UPDATE kennungen SET name = ? WHERE art = 'mail' AND wert = ?", ("Anna\rBcc: boese@andere.example", ANNA))
    with pytest.raises(Fehler):
        antworten(speicher, server, nummer, schluessel="k-2")
    assert server.mails == [] and ausgang(speicher) == []
    assert not any(b.upper().startswith("RCPT") and "boese" in b for b in server.befehle)


# ---- Nachträge aus der Gegenprüfung (Klarstellungen der Spec) ------------------------------------------------------

def test_ersetzen_entfernt_keinen_eintrag(speicher, konto, server):  # AC-8 (Klarstellung: auch kein Ersetzen)
    nummer = aufnehmen(speicher, konto, rohmail())
    eintrag = antworten(speicher, server, nummer)
    offen = _eintrag(speicher, schluessel="k-offen")
    spalten = "(id, einmal_schluessel, zeit, konto, an_adresse, herkunft, geaendert, geraet, pruefwert)"
    for sql, werte in ((f"REPLACE INTO ausgang {spalten} VALUES (?, 'k-neu', 'z', 'x', 'x@y.example', '{{}}', 0, 'g', 'p')",
                        (eintrag["nummer"],)),
                       (f"INSERT OR REPLACE INTO ausgang {spalten} VALUES (NULL, ?, 'z', 'x', 'x@y.example', '{{}}', 0, 'g', 'p')",
                        ("k-1",)),
                       ("UPDATE OR REPLACE ausgang SET einmal_schluessel = 'k-1' WHERE id = ?", (offen["nummer"],)),
                       ("UPDATE OR REPLACE ausgang SET id = ? WHERE id = ?", (eintrag["nummer"], offen["nummer"]))):
        with pytest.raises(sqlite3.DatabaseError):
            speicher.db.execute(sql, werte)
    assert speicher.ausgang_holen(eintrag["nummer"]) == eintrag
    assert speicher.ausgang_holen(offen["nummer"]) == offen
    assert len(ausgang(speicher)) == 2


def test_unerwarteter_fehler_beim_senden_setzt_fehler(speicher, konto, server):  # AC-5 (Klarstellung)
    nummer = aufnehmen(speicher, konto, rohmail())

    class Kaputt:
        def send_message(self, *args, **kwargs):
            raise ValueError("unerwartet")

        def quit(self):
            pass

        def close(self):
            pass

    with pytest.raises(ValueError):
        antworten(speicher, server, nummer, schluessel="k-kaputt", verbinden=lambda _z: Kaputt())
    eintrag = speicher.ausgang_holen(einmal_schluessel="k-kaputt")
    assert eintrag["ergebnis"] == "fehler" and eintrag["fehlertext"]
    assert "geheim" not in eintrag["fehlertext"]
