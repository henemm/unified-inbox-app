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
    ("mail", "mail", "sicherheit@kontoschutz.example", "Dein Passwort wurde geändert", "Das Passwort für dein Konto wurde soeben geändert.",
     "sicherheit"),
    # Einmalcodes
    ("mail", "mail", "konto@signdienst.example", "Ihr Bestätigungscode", "482913 ist Ihr Code für die Anmeldung.", "einmalcode"),
    ("mail", "mail", "verify@signdienst.example", "Willkommen", "Your verification code is 482913.", "einmalcode"),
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


# ---- Gegenprüfung (#704): Menschen, die über Codes, Geräte und Konten schreiben, bleiben -----------------------------

@pytest.mark.parametrize("kanal, wert, betreff, text", [
    # Chat von einer Nummer: Türcodes, PINs, Zimmernummern, Jahreszahlen
    ("whatsapp", "+4915112345678", "", "Dein Code für die Haustür ist 4711"),
    ("signal", "+4915112345678", "", "Deine PIN für die neue Karte ist 1234, hab sie dir notiert"),
    ("imessage", "+4915112345678", "", "Dein Code in Zeile 1234 hat einen Bug"),
    ("whatsapp", "+4915112345678", "", "Zimmer 1234 ist dein Zimmer, WLAN-Passwort hängt an der Tür"),
    ("whatsapp", "+4915112345678", "", "Your code for the gate is 2580, valid until Sunday"),
    ("whatsapp", "+4915112345678", "", "Die TAN 2024 hab ich nicht mehr, gültig ist die neue Liste"),
    ("whatsapp", "+4915112345678", "", "Hi, ich bin Ihre Vermieterin. Der Sicherheitscode für das Tor: 0815 2"),
    ("whatsapp", "+4915112345678", "", "Hallo, Ihr Code für die Schlüsselbox lautet 4711. Viel Spaß in der Wohnung!"),
    ("whatsapp", "+4915112345678", "", "Der Sicherheitscode für das Tor lautet 4711"),
    # Mail von Menschen an Firmen- und Vereinsadressen
    ("mail", "kollege@firma.example", "Re: PR 1234", "Your code in PR 1234 looks good, merging."),
    ("mail", "kollege@firma.example", "Code-Review", "Hi, dein Code in Zeile 2048 hat einen Fehler."),
    ("mail", "kollege@firma.example", "Dein Code-Review bis 2026?", "Hallo"),
    ("mail", "kollege@firma.example", "Seminar", "Ihr Code für das Seminar 2026: siehe Anhang"),
    ("mail", "kollege@firma.example", "TAN", "Die TAN 2025 für das Formular habe ich dir per SMS geschickt"),
    ("mail", "papa@familie-sommer.example", "Bank", "Deine PIN 1234 hab ich geändert"),
    ("mail", "friend@company.example", "Lunch", "Your code 4711 for the door, see you at 12"),
    ("mail", "kollege@firma.example", "Tor", "Der Sicherheitscode für das Tor ist 4711"),
    ("mail", "vorstand@verein-beispiel.example", "Neue Anmeldung für das Sommerfest", "Hallo, Lisa hat sich angemeldet."),
    ("mail", "info@verein-beispiel.example", "Neue Anmeldung für das Sommerfest", "Hallo, Lisa hat sich angemeldet."),
    ("mail", "kollegin@firma.example", "Hilfe", "Ich habe mein Passwort geändert und kann mich nicht mehr anmelden, kannst du helfen?"),
    ("mail", "papa@familie-sommer.example", "Neues Handy", "Hab ein neues Gerät, wie kann ich mich bei WhatsApp anmelden?"),
    ("mail", "it@firma.example", "Laptop", "Hallo, dein neues Gerät ist da. Bitte melde dich mit deinem Account an."),
    ("mail", "freund@familie-sommer.example", "Handwerker", "Ist der Handwerker vertrauenswürdig? Gefunden über mein Konto bei Hammer."),
    ("mail", "freund@familie-sommer.example", "Zwei-Faktor", "Wie richte ich Zwei-Faktor für mein Konto ein? Gruß Papa"),
    ("mail", "friend@company.example", "password reset", "Hey, can you do a password reset for my account? thx"),
    # Zweite Gegenprüfung: Nachnamen mit „auth“, „konto“, „alert“ und Sammeladressen, hinter denen Menschen schreiben
    ("mail", "peter.krauth@firma-falk.example", "Tür", "Hallo Robin, dein Code für die Tür ist 48291. Gruß Peter"),
    ("mail", "m.gauthier@atelier.example", "Laptop", "Hallo, dein neues Gerät liegt bereit, dein Account ist eingerichtet."),
    ("mail", "info@hausverwaltung-falk.example", "Schlüsselbox", "Ihr PIN-Code lautet 48291. Viele Grüße, Frau Falk"),
    ("mail", "team@firma.example", "Laptop", "Hallo, dein neues Gerät (Laptop) ist da, dein Account ist eingerichtet. Gruß Jonas aus der IT"),
    ("mail", "hilfe@verein-beispiel.example", "Zugang", "Hallo, ich habe dein Passwort zurückgesetzt, das Konto geht wieder. Gruß Ida"),
    ("mail", "kontakt@praxis-sommer.example", "Termin", "Ihr Code 482913 für das Online-Formular, viele Grüße"),
    ("mail", "konto@verein-beispiel.example", "Kasse", "Neues Gerät für die Kasse, das Vereinskonto bleibt gleich."),
    ("whatsapp", "+4915112345678", "", "Kannst du mir den Bestätigungscode schicken? Meiner lautet 54321"),
    ("whatsapp", "+4915112345678", "", "Mein Login-Code für Netflix lautet 48291, gültig 10 min"),
])
def test_menschen_mit_codes_und_konten_bleiben(kanal, wert, betreff, text):
    art = "mail" if kanal == "mail" else "telefon"
    assert regeln.automatisch_erkannt(kanal, art, wert, betreff, text) == ""


@pytest.mark.parametrize("kanal, art, wert, betreff, text", [
    ("mail", "mail", "no-reply.konto@signdienst.example", "Willkommen", "Ihr SignDienst-Code: 48291"),
    ("mail", "mail", "account@signdienst.example", "Anmeldung", "Your login code is 4729, it expires in 10 minutes."),
    ("whatsapp", "telefon", "+4915112345678", "", "482913 is your verification code. Do not share it."),
    ("whatsapp", "telefon", "+4915112345678", "", "Ihr Sicherheitscode lautet 52817"),
])
def test_dienste_mit_codes_werden_weiter_erkannt(kanal, art, wert, betreff, text):
    assert regeln.automatisch_erkannt(kanal, art, wert, betreff, text) == "einmalcode"


@pytest.mark.parametrize("wert", ["peter.krauth@firma-falk.example", "m.gauthier@atelier.example", "jana.rauth@beispiel.example",
                                  "kontopoulos@beispiel.example", "kontor@beispiel.example", "author@verlag.example",
                                  "signinger@beispiel.example", "malerteam@beispiel.example", "info@verein-beispiel.example"])
def test_menschen_und_sammeladressen_sind_kein_dienst(wert):
    assert regeln.dienst_absender("mail", wert) is False


@pytest.mark.parametrize("wert", ["security@konto.example", "konto@kontoschutz.example", "account-security@dienst.example",
                                  "no-reply@dienst.example", "verify@dienst.example", "login.alerts@dienst.example"])
def test_kontodienste_sind_dienst(wert):
    assert regeln.dienst_absender("mail", wert) is True


def test_listenmail_eines_bekannten_kontakts_bleibt_draussen(post):
    """Prüffall 2 des PO: Listen (List-Id) mit Personennamen kommen nicht herein, auch wenn die Listenadresse schon ein vom Dienst
    angelegter Kontakt ist; der Schutz bekannter Kontakte gilt nur für Rundmails ohne Listen-Kennzeichen (Blindkopie)."""
    from inbox import mail as mail_modul
    s, konto = post
    eigene = ("robin@keller.example",)
    s.rohnachricht_aufnehmen(konto, mail(1, von="nachbarn@listen.example", betreff="Frage", text="Hallo Robin"))
    assert s.db.execute("SELECT stand FROM kennungen WHERE wert = 'nachbarn@listen.example'").fetchone()[0] == "sicher"
    liste = rfc(2, "'Ida Sommer' via Nachbarschaft <nachbarn@listen.example>", "[group] Act Now: 6 Verified Leads", "Hallo zusammen",
                koepfe="List-Id: <nachbarn.listen.example>\r\n")
    roh = mail_modul.rohnachricht(liste, eigene=eigene)
    assert roh.get("liste") is True
    assert s.rohnachricht_aufnehmen(konto, roh)["grund"] == "automatisch"


def test_bekannter_kontakt_im_rundschreiben_schuetzt(post):
    """Vor #704 blieb ein Rundschreiben mit einem bekannten Kontakt persönlich (#191), auch wenn der Dienst die Person selbst
    angelegt hat (Stand „sicher“)."""
    s, konto = post
    s.rohnachricht_aufnehmen(konto, mail(1, von="ida.sommer@sommer-familie.example", betreff="Hallo", text="Hallo Robin, wie geht's?"))
    einladung = mail(2, von="ida.sommer@sommer-familie.example", betreff="Einladung Geburtstag", text="Ihr seid alle eingeladen",
                     art="rundschreiben")
    assert s.rohnachricht_aufnehmen(konto, einladung)["aufgenommen"] is True


def test_vom_dienst_angelegter_kontakt_einer_sammeladresse_schuetzt_nicht(post):
    s, konto = post
    s.rohnachricht_aufnehmen(konto, mail(1, von="info@laden.example", betreff="Ihre Bestellung", text="Danke für die Bestellung"))
    assert s.db.execute("SELECT stand FROM kennungen WHERE wert = 'info@laden.example'").fetchone()[0] == "sicher"
    werbung = mail(2, von="info@laden.example", betreff="Angebote der Woche", text="Nur heute 20 Prozent", art="rundschreiben")
    assert s.rohnachricht_aufnehmen(konto, werbung)["grund"] == "automatisch"


def test_vom_dienst_angelegter_kontakt_schuetzt_keine_tan_sms(speicher):
    konto = speicher.konto_anlegen({"kanal": "imessage", "kurzname": "imessage", "bezeichnung": "iMessage"})["id"]
    speicher.automatisches_ablehnen = False  # Bestand aus der Zeit vor #704: die SMS-Absenderin wurde ein Kontakt
    def sms(nr, text):
        return {"kennung": f"sms-{nr}", "unterhaltung": {"kennung": "SignDienst", "titel": "", "art": "direkt", "beteiligte": [
            {"art": "imessage", "wert": "SignDienst"}]}, "zeit": f"2026-12-29T10:0{nr}:00+01:00", "richtung": "eingehend",
            "von": {"art": "imessage", "wert": "SignDienst"}, "text": text}
    speicher.rohnachricht_aufnehmen(konto, sms(1, "Willkommen bei SignDienst"))
    speicher.automatisches_ablehnen = True
    assert speicher.rohnachricht_aufnehmen(konto, sms(2, "Ihre SignDienst TAN: 123456"))["grund"] == "automatisch"


def test_antworten_auf_abgelehnte_listenmails_bleiben_draussen(post):
    """Was abgelehnt wird, hinterlässt keine Kennung: Ein Kommentar, der auf die abgelehnte Erstmail verweist, ist trotzdem
    automatisch (dritte Gegenprüfung). Antworten auf eigene Mails schützt der Abruf, der „Gesendet“ zuerst holt."""
    from inbox import mail as mail_modul
    s, konto = post
    eigene = ("robin@keller.example",)
    kopf = "List-Id: <hinweise.plattform.example>\r\nList-Unsubscribe: <mailto:weg@plattform.example>\r\n"
    erst = rfc(1, "Plattform <hinweise@plattform.example>", "[projekt] Neuer Eintrag", "Ein neuer Eintrag", koepfe=kopf)
    kommentar = rfc(2, "Plattform <hinweise@plattform.example>", "Re: [projekt] Neuer Eintrag", "Ein Kommentar",
                    koepfe=kopf + "References: <r1@beispiel.example>\r\nIn-Reply-To: <r1@beispiel.example>\r\n")
    meldung = rfc(3, "Kontoschutz <konto@kontoschutz.example>", "Re: Neues Gerät in deinem Konto", "Ein neues Gerät in deinem Konto.",
                  koepfe="References: <frueher@kontoschutz.example>\r\n")
    ergebnis = s.abschnitt_aufnehmen(konto, [mail_modul.rohnachricht(m, eigene=eigene) for m in (erst, kommentar, meldung)])
    assert [e["grund"] for e in ergebnis["ergebnisse"]] == ["automatisch"] * 3 and anzahl(s, "nachrichten") == 0


def test_mail_ohne_lesbaren_absender_wird_nicht_abgelehnt(post):
    """Eine kaputte Mail ohne Absender und Empfänger fehlt nie stillschweigend (Mail-Spezifikation, AC-14)."""
    from inbox import mail as mail_modul
    s, konto = post
    roh = mail_modul.rohnachricht(b"Subject: nur Kopf\r\n\r\n", eigene=("robin@keller.example",))
    assert s.rohnachricht_aufnehmen(konto, roh)["aufgenommen"] is True


def test_bestaetigter_kontakt_in_kopie_schuetzt(post):
    s, konto = post
    s.person_anlegen({"name": "Jonas Falk", "kennungen": [{"art": "mail", "wert": "jonas@werkstatt-falk.example"}]})
    s.rohnachricht_aufnehmen(konto, mail(1, von="team@reisen-beispiel.example", betreff="Ihre Reise", text="Hallo"))
    s.regel_muster_anlegen({"art": "domain", "wert": "reisen-beispiel.example"})
    assert s.rohnachricht_aufnehmen(konto, mail(2, von="team@reisen-beispiel.example", betreff="Neu", text="Hallo"))["grund"] == "automatisch"
    mit_freund = mail(3, von="team@reisen-beispiel.example", betreff="Eure Reise", text="Hallo zusammen",
                      an=[{"art": "mail", "wert": "robin@keller.example"},
                          {"art": "mail", "wert": "jonas@werkstatt-falk.example", "rolle": "kopie"}])
    assert s.rohnachricht_aufnehmen(konto, mit_freund)["aufgenommen"] is True


def test_doch_persoenlich_schuetzt_den_faden(post):
    s, konto = post
    erste = s.rohnachricht_aufnehmen(konto, mail(1, von="info@laden.example", betreff="Frage", text="Hallo Robin"))
    s.handgriff("doch_persoenlich", erste["unterhaltung"])
    zweite = s.rohnachricht_aufnehmen(konto, mail(2, von="info@laden.example", betreff="Re: Frage", text="Angebote",
                                                  art="rundschreiben", verweise=["<m1@beispiel.example>"]))
    assert zweite["aufgenommen"] is True


@pytest.fixture
def chat(speicher):
    return speicher, speicher.konto_anlegen({"kanal": "whatsapp", "kurzname": "wa", "bezeichnung": "WhatsApp"})["id"]


def chatnachricht(nr, text, richtung=None, art="direkt", faden="4915112345678@s.whatsapp.net", von="4915112345678@s.whatsapp.net"):
    roh = {"kennung": f"w{nr}", "unterhaltung": {"kennung": faden, "art": art}, "zeit": f"2026-12-29T10:{nr:02d}:00+01:00", "text": text}
    if richtung:
        roh["richtung"] = richtung
    else:
        roh["von"] = {"art": "whatsapp", "wert": von}
    return roh


def test_chat_mit_eigener_nachricht_davor_schuetzt(chat):
    s, konto = chat
    s.rohnachricht_aufnehmen(konto, chatnachricht(1, "Wie lautet der Code?", richtung="ausgehend"))
    assert s.rohnachricht_aufnehmen(konto, chatnachricht(2, "Dein Bestätigungscode lautet 482913"))["aufgenommen"] is True


def test_gruppe_bleibt_beim_bisherigen_grund(chat):
    s, konto = chat
    ergebnis = s.rohnachricht_aufnehmen(konto, chatnachricht(1, "Dein Bestätigungscode lautet 482913", art="gruppe", faden="g1@g.us"))
    assert ergebnis["grund"] == "gruppe_nicht_ausgewaehlt"
    # Auch mit ungültigem Absender entscheidet die abgewählte Gruppe, wie vor #704
    s.gruppe_waehlen(ergebnis["unterhaltung"], False)
    kaputt = chatnachricht(2, "Hallo", faden="g1@g.us", von="")
    del kaputt["unterhaltung"]["art"]
    assert s.rohnachricht_aufnehmen(konto, kaputt)["grund"] == "gruppe_nicht_ausgewaehlt"


def test_abschnitt_neueste_zuerst_sieht_die_eigene_frage(chat):
    """Beeper liefert je Chat die neueste Nachricht zuerst: Die eigene Frage im selben Abschnitt schützt die Antwort trotzdem."""
    s, konto = chat
    frage = chatnachricht(1, "Schick mir bitte den Login-Code fürs Portal", richtung="ausgehend")
    antwort = chatnachricht(2, "Der Login-Code lautet 48291, gültig bis heute Abend")
    ergebnis = s.abschnitt_aufnehmen(konto, [antwort, frage])
    assert [e["aufgenommen"] for e in ergebnis["ergebnisse"]] == [True, True]
    assert [n["text"] for n in s.db.execute("SELECT text FROM nachrichten ORDER BY zeit")] == [frage["text"], antwort["text"]]


@pytest.mark.parametrize("aendern", [
    lambda roh: roh.update(unterhaltung={"titel": "x", "art": "an_mich"}, von={"art": "mail", "wert": "kein-at"}),
    lambda roh: roh["von"].update(name=123),
    lambda roh: roh["von"].update(rolle="an"),
    lambda roh: roh["unterhaltung"].update(art="quatsch"),
    lambda roh: roh.update(an=[{"art": "mail", "wert": "kein-at"}]),
])
def test_ungueltige_angaben_melden_den_fehler_wie_vorher(post, aendern):
    from inbox.regeln import Fehler
    s, konto = post
    roh = mail(1, von="news@laden.example", betreff="Angebote", text="Nur heute", art="rundschreiben")
    aendern(roh)
    with pytest.raises(Fehler):
        s.rohnachricht_aufnehmen(konto, roh)


# ---- „Von mir nur an mich“ über alle eigenen Adressen der Instanz (#736) ---------------------------------------------

@pytest.mark.parametrize("richtung", [None, "ausgehend"])
def test_mail_an_eine_andere_eigene_adresse_wird_abgelehnt(post, richtung):
    s, konto = post
    s.eigene_kennung_anlegen({"art": "mail", "wert": "robin@buero.example"})
    roh = mail(1, von="robin@keller.example", betreff="Bericht", text="Alles gut", an=[{"art": "mail", "wert": "robin@buero.example"}])
    if richtung:
        roh["richtung"] = richtung
    assert s.rohnachricht_aufnehmen(konto, roh)["grund"] == "automatisch" and anzahl(s, "nachrichten") == 0


@pytest.mark.parametrize("an", [["ida@sommer.example"], ["robin@buero.example", "ida@sommer.example"], []])
def test_eigene_mail_an_andere_bleibt(post, an):
    s, konto = post
    s.eigene_kennung_anlegen({"art": "mail", "wert": "robin@buero.example"})
    roh = mail(1, von="robin@keller.example", betreff="Frage", text="Kommst du?", an=[{"art": "mail", "wert": a} for a in an])
    assert s.rohnachricht_aufnehmen(konto, roh)["aufgenommen"]


def test_bestand_an_eigene_adressen_verschwindet_aus_der_inbox(tmp_path, monkeypatch):
    import inbox.speicher as modul
    pfad = str(tmp_path / "inbox.sqlite")
    with monkeypatch.context() as m:
        m.setattr(modul, "SCHEMA", modul.SCHEMA[:71])
        alt = Speicher(pfad)
        alt.automatisches_ablehnen = False
        konto = alt.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"})["id"]
        for adresse in ("robin@keller.example", "robin@buero.example"):
            alt.eigene_kennung_anlegen({"art": "mail", "wert": adresse})
        faelle = {"ohne": [], "eigen": ["robin@buero.example"], "fremd": ["ida@sommer.example"]}
        for nr, (name, an) in enumerate(faelle.items()):
            alt.rohnachricht_aufnehmen(konto, mail(nr, von="robin@keller.example", betreff=name, text="x",
                                                   an=[{"art": "mail", "wert": a} for a in an]))
        alt.db.close()
    neu = Speicher(pfad)
    assert dict(neu.db.execute("SELECT titel, art FROM unterhaltungen")) == {"ohne": "an_mich", "eigen": "an_mich", "fremd": "direkt"}
    assert anzahl(neu, "nachrichten") == 3  # nichts gelöscht


def test_antwort_eines_anderen_holt_eine_notiz_an_mich_zurueck(speicher):
    s = speicher
    s.automatisches_ablehnen = False
    konto = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"})["id"]
    s.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    erste = mail(1, von="robin@keller.example", art="an_mich", betreff="Plan", text="x")
    s.rohnachricht_aufnehmen(konto, erste)
    s.rohnachricht_aufnehmen(konto, mail(2, von="ida@sommer.example", betreff="Re: Plan", text="y", verweise=[erste["kennung"]]))
    assert [z[0] for z in s.db.execute("SELECT art FROM unterhaltungen")] == ["direkt"]


def test_kontaktformular_an_eine_andere_eigene_adresse_bleibt(post):
    s, konto = post
    s.eigene_kennung_anlegen({"art": "mail", "wert": "robin@buero.example"})
    roh = mail(1, von="robin@keller.example", betreff="Anfrage", text="Habt ihr Zeit?",
               an=[{"art": "mail", "wert": "robin@buero.example"}], antwort_an=["kunde@fremd.example"])
    assert s.rohnachricht_aufnehmen(konto, roh)["aufgenommen"]


def test_eigene_antwort_an_andere_holt_eine_notiz_an_mich_zurueck(speicher):
    s = speicher
    s.automatisches_ablehnen = False
    konto = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"})["id"]
    s.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    erste = mail(1, von="robin@keller.example", art="an_mich", betreff="Plan", text="x")
    s.rohnachricht_aufnehmen(konto, erste)
    s.rohnachricht_aufnehmen(konto, mail(2, von="robin@keller.example", betreff="Re: Plan", text="y", verweise=[erste["kennung"]],
                                         an=[{"art": "mail", "wert": "ida@sommer.example"}]))
    assert [z[0] for z in s.db.execute("SELECT art FROM unterhaltungen")] == ["direkt"]
