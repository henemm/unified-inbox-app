"""Der Eingang lehnt Automatisches ab (#704): Was die festen Regeln als automatisch erkennen, kommt gar nicht in die App.
Schutz: Unterhaltungen, in denen der Betreiber geschrieben hat, bestätigte Kontakte und als persönlich festgelegte Absender.
Alle Daten sind erfunden."""
import pytest

from inbox import regeln
from inbox.speicher import Speicher

pytestmark = pytest.mark.ablehnen


# ---- Regeln ohne Modell --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("kanal, art, wert, betreff, text, erwartet", [
    # Sicherheitsmeldung per Mail (Anlass im Auftrag: neues vertrautes Gerät)
    ("mail", "mail", "konto@kontoschutz.example", "Neues vertrautes Gerät in deinem Konto",
     "Hallo Robin, ein neues Gerät wurde als vertrauenswürdig hinzugefügt.", "sicherheit"),
    ("mail", "mail", "konto@kontoschutz.example", "Security alert", "A new sign-in to your account was detected.", "sicherheit"),
    ("mail", "mail", "hilfe@kontoschutz.example", "Dein Passwort wurde geändert", "Das Passwort für dein Konto wurde soeben geändert.",
     "sicherheit"),
    # Einmalcodes
    ("mail", "mail", "hallo@signdienst.example", "Ihr Bestätigungscode", "482913 ist Ihr Code für die Anmeldung.", "einmalcode"),
    ("mail", "mail", "hallo@signdienst.example", "Willkommen", "Your verification code is 482913.", "einmalcode"),
    ("imessage", "telefon", "+4915112345678", "", "Dein Bestätigungscode lautet 482913. Nicht weitergeben.", "einmalcode"),
    ("imessage", "telefon", "+4915112345678", "", "G-482913 ist dein Bestätigungscode.", "einmalcode"),
    # SMS-Absender ohne Nummer (Name oder Kurzwahl)
    ("imessage", "imessage", "SignDienst", "", "Ihre SignDienst TAN: 123456", "sms_ohne_nummer"),
    ("imessage", "imessage", "82222", "", "Ihr Paket kommt heute.", "sms_ohne_nummer"),
])
def test_automatisches_wird_erkannt(kanal, art, wert, betreff, text, erwartet):
    assert regeln.automatisch_erkannt(kanal, art, wert, betreff, text) == erwartet


@pytest.mark.parametrize("kanal, art, wert, betreff, text", [
    # Persönliches mit Zahlen fällt nicht heraus
    ("mail", "mail", "jonas@werkstatt-falk.example", "Rechnung 2026-1187 für den Umbau",
     "Hallo Robin, anbei die Rechnung, Betrag 4.250 Euro, Kundennummer 102938. Viele Grüße, Jonas"),
    ("mail", "mail", "ida.sommer@sommer-familie.example", "Neues Handy",
     "Hab ein neues Gerät, schick mir die Fotos bitte nochmal. Code vom Gartentor ist übrigens 4711."),
    ("whatsapp", "telefon", "+4915112345678", "", "Treffen um 1930 am Tor, der Code für die Tür ist 4711"),
    ("imessage", "telefon", "+4915112345678", "", "Ich hab ein neues Gerät und mein Passwort geändert, schreib mir hier"),
    ("signal", "signal", "a1b2c3d4-0000-4000-8000-123456789abc", "", "Bin gleich da"),
    ("imessage", "mail", "ida.sommer@sommer-familie.example", "", "Bis morgen!"),
    ("imessage", "imessage", "chat123456789", "", "Hallo"),
])
def test_persoenliches_wird_nicht_erkannt(kanal, art, wert, betreff, text):
    assert regeln.automatisch_erkannt(kanal, art, wert, betreff, text) == ""


def test_code_weit_hinten_in_einer_langen_mail_zaehlt_nicht():
    text = "Hallo Robin, " + "wie besprochen schicke ich dir die Unterlagen. " * 10 + "Der Code ist 482913, dein Jonas"
    assert regeln.automatisch_erkannt("mail", "mail", "jonas@werkstatt-falk.example", "Unterlagen", text) == ""


# ---- Eingang --------------------------------------------------------------------------------------------------------

@pytest.fixture
def post(speicher):
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"})
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    return speicher, konto["id"]


def mail(nr, von="konto@kontoschutz.example", betreff="Neues vertrautes Gerät in deinem Konto",
         text="Ein neues Gerät wurde deinem Konto hinzugefügt.", art="direkt", verweise=(), **mehr) -> dict:
    return {"kennung": f"<m{nr}@beispiel.example>", "unterhaltung": {"titel": betreff, "art": art}, "verweise": list(verweise),
            "zeit": f"2026-12-29T10:{nr:02d}:00+01:00", "von": {"art": "mail", "wert": von, "name": ""},
            "an": [{"art": "mail", "wert": "robin@keller.example"}], "betreff": betreff, "text": text, **mehr}


def anzahl(s, tabelle):
    return s.db.execute(f"SELECT COUNT(*) FROM {tabelle}").fetchone()[0]


def test_sicherheitsmeldung_kommt_nicht_in_die_app(post):
    s, konto = post
    vorher = (s.stand(), anzahl(s, "kennungen"), anzahl(s, "unterhaltungen"))
    ergebnis = s.rohnachricht_aufnehmen(konto, mail(1))
    assert ergebnis == {"aufgenommen": False, "grund": "automatisch", "nachricht": None, "unterhaltung": None}
    # nichts gespeichert: keine Nachricht, keine Kennung des Absenders, keine leere Unterhaltung, auch nicht in der Suche
    assert anzahl(s, "nachrichten") == 0 and (s.stand(), anzahl(s, "kennungen"), anzahl(s, "unterhaltungen")) == vorher
    assert not s.suche("vertrautes")["treffer"]


@pytest.mark.parametrize("art", ["automatisch", "rundschreiben"])
def test_was_die_mailregeln_automatisch_nennen_kommt_nicht_in_die_app(post, art):
    s, konto = post
    ergebnis = s.rohnachricht_aufnehmen(konto, mail(1, von="news@laden.example", betreff="Angebote der Woche",
                                                    text="Nur heute 20 Prozent", art=art))
    assert ergebnis["grund"] == "automatisch" and anzahl(s, "nachrichten") == 0


def test_tan_sms_ohne_nummer_kommt_nicht_in_die_app(speicher):
    konto = speicher.konto_anlegen({"kanal": "imessage", "kurzname": "imessage", "bezeichnung": "iMessage"})["id"]
    roh = {"kennung": "sms-1", "unterhaltung": {"kennung": "SignDienst", "titel": "", "art": "direkt", "beteiligte": [
        {"art": "imessage", "wert": "SignDienst"}]}, "zeit": "2026-12-29T10:00:00+01:00", "richtung": "eingehend",
        "von": {"art": "imessage", "wert": "SignDienst"}, "text": "Ihre SignDienst TAN: 123456"}
    assert speicher.rohnachricht_aufnehmen(konto, roh)["grund"] == "automatisch"
    assert anzahl(speicher, "nachrichten") == anzahl(speicher, "unterhaltungen") == 0


def test_persoenliche_mail_mit_zahlen_bleibt(post):
    s, konto = post
    ergebnis = s.rohnachricht_aufnehmen(konto, mail(1, von="jonas@werkstatt-falk.example", betreff="Rechnung 2026-1187",
                                                    text="Hallo Robin, anbei die Rechnung, Betrag 4.250 Euro. Gruß Jonas"))
    assert ergebnis["aufgenommen"] is True and ergebnis["grund"] == ""


def test_eigene_nachricht_wird_nie_abgelehnt(post):
    s, konto = post
    eigene = mail(1, von="robin@keller.example", betreff="Dein Code", text="482913 ist dein Code für das Gartentor",
                  an=[{"art": "mail", "wert": "ida.sommer@sommer-familie.example"}])
    assert s.rohnachricht_aufnehmen(konto, eigene)["aufgenommen"] is True


def test_mail_nur_an_mich_kommt_nicht_in_die_app(post):
    s, konto = post
    bericht = mail(1, von="robin@keller.example", betreff="Sicherung erledigt", text="Alle Dateien gesichert.", art="an_mich",
                   an=[{"art": "mail", "wert": "robin@keller.example"}])
    assert s.rohnachricht_aufnehmen(konto, bericht)["grund"] == "automatisch" and anzahl(s, "nachrichten") == 0


def test_schutz_wo_ich_geschrieben_habe_bleibt_auch_automatisches(post):
    s, konto = post
    eigene = mail(1, von="robin@keller.example", betreff="Termin", text="Hallo Ida, passt Freitag?",
                  an=[{"art": "mail", "wert": "ida.sommer@sommer-familie.example"}])
    s.rohnachricht_aufnehmen(konto, eigene)
    abwesend = mail(2, von="ida.sommer@sommer-familie.example", betreff="Automatische Antwort: Termin", art="automatisch",
                    text="Ich bin bis 5. Januar nicht im Büro.", verweise=["<m1@beispiel.example>"], automatisch=True)
    assert s.rohnachricht_aufnehmen(konto, abwesend)["aufgenommen"] is True


def test_schutz_bestaetigter_kontakt_bleibt(post):
    s, konto = post
    s.person_anlegen({"name": "Jonas Falk", "kennungen": [{"art": "mail", "wert": "jonas@werkstatt-falk.example"}]})
    code = mail(1, von="jonas@werkstatt-falk.example", betreff="Dein Code fürs Portal", text="482913 ist dein Code.")
    assert s.rohnachricht_aufnehmen(konto, code)["aufgenommen"] is True


def test_schutz_als_persoenlich_festgelegter_absender_bleibt(post):
    s, konto = post
    s.absender_persoenlich({"art": "mail", "wert": "konto@kontoschutz.example"}, True)
    assert s.rohnachricht_aufnehmen(konto, mail(1))["aufgenommen"] is True


def test_angelernter_absenderfilter_lehnt_kuenftig_ab(post):
    s, konto = post
    erste = s.rohnachricht_aufnehmen(konto, mail(1, von="info@verein-beispiel.example", betreff="Einladung Sommerfest",
                                                 text="Liebe Mitglieder, wir laden ein."))
    assert erste["aufgenommen"] is True
    griff = s.handgriff("nicht_persoenlich", erste["unterhaltung"])
    s.regel_anlegen(griff["id"], {"art": "mail", "wert": "info@verein-beispiel.example"})
    zweite = s.rohnachricht_aufnehmen(konto, mail(2, von="info@verein-beispiel.example", betreff="Protokoll",
                                                  text="Anbei das Protokoll."))
    assert zweite["grund"] == "automatisch" and anzahl(s, "nachrichten") == 1


def test_angelernter_domainfilter_lehnt_kuenftig_ab(post):
    s, konto = post
    s.rohnachricht_aufnehmen(konto, mail(1, von="team@reisen-beispiel.example", betreff="Ihre Reise", text="Hallo"))
    s.regel_muster_anlegen({"art": "domain", "wert": "reisen-beispiel.example"})
    zweite = s.rohnachricht_aufnehmen(konto, mail(2, von="angebote@reisen-beispiel.example", betreff="Neu", text="Hallo"))
    assert zweite["grund"] == "automatisch"


def test_im_betrieb_ist_ablehnen_eingeschaltet():
    assert Speicher.automatisches_ablehnen is True


# ---- Ganzer Weg einer Mail, wie der Abrufer sie liefert -------------------------------------------------------------

def rfc(nr: int, von: str, betreff: str, text: str, koepfe: str = "", an: str = "Robin Keller <robin@keller.example>") -> bytes:
    return (f"From: {von}\r\nTo: {an}\r\nSubject: {betreff}\r\nDate: Tue, 29 Dec 2026 10:{nr:02d}:00 +0100\r\n"
            f"Message-ID: <r{nr}@beispiel.example>\r\n{koepfe}MIME-Version: 1.0\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n{text}\r\n"
            ).encode("utf-8")


def test_abruf_lehnt_sicherheitsmeldung_und_liste_ab_und_behaelt_persoenliches(post):
    from inbox import mail as mail_modul
    s, konto = post
    eigene = ("robin@keller.example",)
    mails = [
        rfc(1, "Kontoschutz <konto@kontoschutz.example>", "Security alert: new trusted device added to your account",
            "A new trusted device was added to your account."),
        rfc(2, "'Ida Sommer' via Nachbarschaft <nachbarn@listen.example>", "[group] Act Now: 6 Verified Leads",
            "Hallo zusammen", koepfe="List-Id: <nachbarn.listen.example>\r\nList-Unsubscribe: <mailto:weg@listen.example>\r\n"),
        rfc(3, "Robin Keller <robin@keller.example>", "Sicherung erledigt", "Alle Dateien gesichert."),
        rfc(4, "Jonas Falk <jonas@werkstatt-falk.example>", "Rechnung 2026-1187", "Hallo Robin, anbei die Rechnung. Gruß Jonas"),
    ]
    ergebnis = s.abschnitt_aufnehmen(konto, [mail_modul.rohnachricht(m, eigene=eigene) for m in mails])
    assert [e["grund"] for e in ergebnis["ergebnisse"]] == ["automatisch", "automatisch", "automatisch", ""]
    assert ergebnis["aufgenommen"] == 1 and anzahl(s, "nachrichten") == anzahl(s, "unterhaltungen") == 1
