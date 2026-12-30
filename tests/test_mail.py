"""Eine Mail lesen (inbox/mail.py): Kopf, Text, HTML, Anhänge, Einladungen, kaputte Mails. Alle Inhalte sind erfunden."""
import random
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

import pytest

import postfach as pf
from inbox import mail
from inbox.speicher import Speicher

EINGANG = datetime(2026, 11, 3, 9, 12, 40, tzinfo=pf.BERLIN)


# ---- HTML zu Text (AC-11) ------------------------------------------------------------------------------------------

def test_html_wird_zu_lesbarem_text_ohne_tags():
    text = mail.html_zu_text(pf.HTML_RUNDBRIEF)
    assert text == ("Bücherei am Park\n\nLiebe Leserinnen & Leser,\nim Dezember gibt es drei neue Lesungen.\n\n"
                    "- Krimi-Abend\n- Vorlesestunde für Kinder\nWann freitags, 19 Uhr\n\nAbmelden")
    for verboten in ("<", ">", "alert", "color", "Vorschautext", "Rundbrief", "zaehlpixel", "http"):
        assert verboten not in text


@pytest.mark.parametrize("html, text", [
    ("<p>eins</p><p>zwei</p>", "eins\n\nzwei"),
    ("a<br>b<br/>c", "a\nb\nc"),
    ("<div>oben</div><div>unten</div>", "oben\nunten"),
    ("Preis:&nbsp;5&euro; &lt;netto&gt; &#228;", "Preis: 5€ <netto> ä"),
    ("<span style='DISPLAY: none'>weg <b>auch weg</b></span>da", "da"),
    ("<div style='visibility:hidden'><p>weg</p></div><p>da</p>", "da"),
    ("<style>p{}</style><script>x<y</script>nur das", "nur das"),
    ("<b>kein Ende <i>und <p>trotzdem lesbar", "kein Ende und\n\ntrotzdem lesbar"),
    ("</div></p>verirrte Enden</span>", "verirrte Enden"),
    ("<table><tr><td>A</td><td>B</td></tr><tr><td>C</td><td>D</td></tr></table>", "A B\nC D"),
    ("viel     Leerraum\n\n\n   und\tTabs", "viel Leerraum und Tabs"),
    ("", ""),
])
def test_html_einzelfaelle(html, text):
    assert mail.html_zu_text(html) == text


def test_unsichtbarer_teil_endet_an_seinem_ende():
    # Ein Ende ohne Anfang innerhalb eines verborgenen Teils macht den Rest nicht sichtbar oder unsichtbar.
    assert mail.html_zu_text("<div style='display:none'>weg</span>weg<br>weg</div>sichtbar") == "sichtbar"


# ---- Kopf und Adressen (AC-10) -------------------------------------------------------------------------------------

def test_kodierte_kopfzeilen_adressen_und_rollen():
    daten = (b"From: =?iso-8859-1?Q?J=F6rg_M=FCller?= <Joerg.Mueller@Holz-Mueller.example>\r\n"
             b"To: Robin Keller <ROBIN@keller.example>, kaputt, <ida.sommer@sommer-familie.example>\r\n"
             b"Cc: =?utf-8?B?TWVobWV0IFnEsWxtYXo=?= <mehmet@yilmaz-elektro.example>, robin@keller.example\r\n"
             b"Bcc: stille@post.example\r\n"
             b"Subject: =?utf-8?Q?Gr=C3=BC=C3=9Fe_aus_K=C3=B6ln?=\r\n =?utf-8?Q?_und_ein_langer_Betreff?=\r\n"
             b"Date: Tue, 03 Nov 2026 09:12:00 +0100\r\nMessage-ID: <gruss-1@holz-mueller.example>\r\n"
             b"Content-Type: text/plain; charset=iso-8859-1\r\nContent-Transfer-Encoding: quoted-printable\r\n\r\n"
             b"Sch=F6ne Gr=FC=DFe   \r\n\r\n\r\n\r\nJ=F6rg\r\n")
    roh = mail.rohnachricht(daten, EINGANG, "imap:INBOX;1;7")
    assert roh["betreff"] == "Grüße aus Köln und ein langer Betreff" and roh["unterhaltung"] == {"titel": roh["betreff"], "art": "direkt"}
    assert roh["von"] == {"art": "mail", "wert": "joerg.mueller@holz-mueller.example", "name": "Jörg Müller"}
    assert roh["an"] == [
        {"art": "mail", "wert": "robin@keller.example", "name": "Robin Keller", "rolle": "an"},
        {"art": "mail", "wert": "ida.sommer@sommer-familie.example", "name": "", "rolle": "an"},
        {"art": "mail", "wert": "mehmet@yilmaz-elektro.example", "name": "Mehmet Yılmaz", "rolle": "kopie"},
        {"art": "mail", "wert": "stille@post.example", "name": "", "rolle": "blindkopie"}]  # doppelte Adresse nur einmal
    assert roh["text"] == "Schöne Grüße\n\nJörg" and roh["original"] == "imap:INBOX;1;7"
    assert roh["zeit"] == datetime(2026, 11, 3, 8, 12, tzinfo=timezone.utc) and roh["kennung"] == "<gruss-1@holz-mueller.example>"
    assert roh["verweise"] == [] and "richtung" not in roh and roh["anhaenge"] == [] and roh["termin_kennung"] == ""


def test_verweise_und_titel():
    daten = pf.mail(pf.JONAS, [pf.ROBIN], "AW: Re: WG: Fwd: Angebot", "x", kennung="<c@x.example>",
                    verweise=["<a@x.example>", "<b@x.example>", "<a@x.example>", "<c@x.example>"], antwort_auf="<b@x.example>")
    roh = mail.rohnachricht(daten, EINGANG)
    assert roh["verweise"] == ["<a@x.example>", "<b@x.example>"]  # ohne Doppelte, ohne sich selbst
    assert roh["unterhaltung"]["titel"] == "Angebot" and roh["betreff"] == "AW: Re: WG: Fwd: Angebot"
    assert mail.titel_aus("Re: ") == "Re:" and mail.titel_aus("Regal aufbauen") == "Regal aufbauen" and mail.titel_aus("Re[2]: Hallo") == "Hallo"


def test_mail_ohne_kennung_bekommt_einen_pruefwert():
    daten = b"From: a@b.example\r\nSubject: x\r\n\r\ny\r\n"
    roh = mail.rohnachricht(daten, EINGANG)
    assert roh["kennung"] == mail.ohne_kennung(daten) and roh["kennung"].startswith("ohne-kennung:") and len(roh["kennung"]) == 77
    assert mail.rohnachricht(daten + b"z", EINGANG)["kennung"] != roh["kennung"]
    lang = b"Message-ID: <" + b"a" * 2000 + b"@x.example>\r\nSubject: x\r\n\r\ny\r\n"
    assert mail.rohnachricht(lang, EINGANG)["kennung"].startswith("ohne-kennung:")


def test_adresse_aus_der_message_id():  # #170 AC-1
    daten = b"From: a@b.example\r\nMessage-ID: <abc@beispiel.example>\r\nSubject: x\r\n\r\ny\r\n"
    assert mail.rohnachricht(daten, EINGANG)["adresse"] == "message://%3Cabc%40beispiel.example%3E"
    sonder = b"From: a@b.example\r\nMessage-ID: <a/b+c%d@x.example>\r\nSubject: x\r\n\r\ny\r\n"
    assert mail.rohnachricht(sonder, EINGANG)["adresse"] == "message://%3Ca%2Fb%2Bc%25d%40x.example%3E"
    assert mail.rohnachricht(b"From: a@b.example\r\nSubject: x\r\n\r\ny\r\n", EINGANG)["adresse"] == ""
    lang = b"Message-ID: <" + b"%" * 880 + b"@x.example>\r\nSubject: x\r\n\r\ny\r\n"
    roh = mail.rohnachricht(lang, EINGANG)
    speicher = Speicher(":memory:")
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "pv", "bezeichnung": "privat"})["id"]
    speicher.rohnachricht_aufnehmen(konto, roh)  # auch eine sehr lange Kennung hält die Aufnahme nicht auf
    assert roh["kennung"].startswith("<%") and roh["adresse"] == ""  # zu lang für eine Adresse: ohne Pfeil


# ---- Zeit ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("datum, erwartet", [
    ("Tue, 03 Nov 2026 09:12:00 +0100", datetime(2026, 11, 3, 8, 12, tzinfo=timezone.utc)),
    ("Tue, 03 Nov 2026 09:12:00 -0000", datetime(2026, 11, 3, 9, 12, tzinfo=timezone.utc)),  # ohne Zeitzone gilt UTC
    (None, EINGANG), ("gestern", EINGANG), ("", EINGANG),
    ("Mon, 01 Jan 1970 00:00:00 +0000", EINGANG),  # Uhr des Absenders stand auf null
    ("Sat, 01 Jan 2039 00:00:00 +0000", EINGANG),  # liegt nach dem Eingang am Server
    ("Wed, 04 Nov 2026 08:00:00 +0100", datetime(2026, 11, 4, 7, 0, tzinfo=timezone.utc)),  # bis einen Tag danach geduldet
])
def test_zeitpunkt_aus_dem_kopf_oder_vom_server(datum, erwartet):
    kopf = b"" if datum is None else b"Date: " + datum.encode() + b"\r\n"
    assert mail.rohnachricht(kopf + b"Subject: x\r\n\r\ny", EINGANG)["zeit"] == erwartet


def test_zeitpunkt_ohne_eingang():
    assert mail.rohnachricht(b"Subject: x\r\n\r\ny")["zeit"] == datetime(1990, 1, 1, tzinfo=timezone.utc)
    assert mail.rohnachricht(b"Date: Tue, 03 Nov 2026 09:12:00 +0100\r\n\r\ny")["zeit"].year == 2026


# ---- Text, Anhänge, Einladungen (AC-11 bis AC-13) ------------------------------------------------------------------

def test_text_vor_html_und_html_wenn_der_text_leer_ist():
    beides = mail.rohnachricht(pf.mail(pf.IDA, [pf.ROBIN], "x", text="reiner Text", html="<p>als <b>HTML</b></p>"), EINGANG)
    assert beides["text"] == "reiner Text"
    leer = mail.rohnachricht(pf.mail(pf.IDA, [pf.ROBIN], "x", text="   \n", html="<p>als <b>HTML</b></p>"), EINGANG)
    assert leer["text"] == "als HTML"
    nur_html = mail.rohnachricht(pf.mail(pf.IDA, [pf.ROBIN], "x", html=pf.HTML_RUNDBRIEF), EINGANG)
    assert nur_html["text"].startswith("Bücherei am Park") and "<" not in nur_html["text"]


def test_anhaenge_mit_name_art_groesse_ohne_inhalt():
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = "ida.sommer@sommer-familie.example", "robin@keller.example", "Unterlagen"
    m.set_content("Siehe Anhang.")
    m.add_alternative("<p>Siehe Anhang.<img src='cid:logo'></p>", subtype="html")
    m.get_payload()[1].add_related(b"\x89PNG-erfunden", maintype="image", subtype="png", cid="<logo>", filename="logo.png", disposition="inline")
    m.add_attachment(b"%PDF-" + b"x" * 995, maintype="application", subtype="pdf", filename="Grundriß Dachgeschoß.pdf")
    m.add_attachment(b"Zeile\n" * 10, maintype="text", subtype="plain", filename="notiz.txt")
    m.add_attachment(b"\xff\xd8bild", maintype="image", subtype="jpeg", filename="foto.jpg")
    weitergeleitet = EmailMessage()
    weitergeleitet["Subject"] = "Innen"
    weitergeleitet.set_content("Text der angehängten Mail, zählt nicht zum Text.")
    weitergeleitet.add_attachment(b"tief", maintype="application", subtype="zip", filename="tief.zip")
    m.add_attachment(weitergeleitet)
    roh = mail.rohnachricht(m.as_bytes(), EINGANG)
    assert roh["text"] == "Siehe Anhang."
    namen = [(a["name"], a["art"]) for a in roh["anhaenge"]]
    # Das Logo aus dem HTML ist kein Anhang; die angehängte Mail ist einer, ihr Inneres nicht.
    assert namen == [("Grundriß Dachgeschoß.pdf", "application/pdf"), ("notiz.txt", "text/plain"), ("foto.jpg", "image/jpeg"), ("", "message/rfc822")]
    assert roh["anhaenge"][0]["groesse"] == 1000 and roh["anhaenge"][1]["groesse"] == 60 and roh["anhaenge"][3]["groesse"] > 100
    assert all(set(a) == {"name", "art", "groesse"} for a in roh["anhaenge"])


def test_einladung_traegt_die_termin_kennung():
    kennung = "baubesprechung-lindenhof@albrecht-holzbau.example"
    daten = pf.mail(pf.JONAS, [pf.ROBIN], "Einladung", "Text", einladung=pf.kalender(kennung, "Baubesprechung", EINGANG))
    roh = mail.rohnachricht(daten, EINGANG)
    assert "\r\n " in pf.kalender(kennung, "x", EINGANG).split("UID:")[1][:30]  # die Zeile ist wirklich umbrochen
    assert roh["termin_kennung"] == kennung and roh["text"] == "Text" and roh["anhaenge"] == []
    # Als Datei .ics mit nichtssagender Art.
    als_datei = pf.mail(pf.JONAS, [pf.ROBIN], "Einladung", "Text",
                        anhaenge=[("termin.ics", "application/octet-stream", pf.kalender(kennung, "Baubesprechung", EINGANG).encode())])
    roh = mail.rohnachricht(als_datei, EINGANG)
    assert roh["termin_kennung"] == kennung and [a["name"] for a in roh["anhaenge"]] == ["termin.ics"]


@pytest.mark.parametrize("kalender, kennung", [
    ("BEGIN:VCALENDAR\nBEGIN:VEVENT\nuid:abc\nEND:VEVENT\nEND:VCALENDAR", "abc"),
    ("BEGIN:VCALENDAR\nUID:kalender-selbst\nBEGIN:VEVENT\nSUMMARY:x\nUID;X-PARAM=1:ev-1\nEND:VEVENT\nBEGIN:VEVENT\nUID:ev-2\nEND:VEVENT", "ev-1"),
    ("BEGIN:VCALENDAR\nBEGIN:VTODO\nUID:aufgabe\nEND:VTODO\nEND:VCALENDAR", ""),
    ("BEGIN:VEVENT\nUIDX:falsch\nDESCRIPTION:UID:im Text\nEND:VEVENT", ""),
    ("", ""), ("gar kein Kalender", ""),
])
def test_termin_kennung_lesen(kalender, kennung):
    assert mail.termin_kennung_lesen(kalender) == kennung


# ---- Einstufung an der ganzen Mail (AC-17) -------------------------------------------------------------------------

@pytest.mark.parametrize("von, an, kopf, art", [
    (pf.IDA, [pf.ROBIN], [], "direkt"),
    (pf.IDA, [pf.ROBIN], [("List-Unsubscribe", "<mailto:abmelden@liste.example>")], "rundschreiben"),
    (pf.IDA, [pf.ROBIN], [("Precedence", "bulk")], "rundschreiben"),
    (("Shop", "noreply@shop.example"), [pf.ROBIN], [("List-Id", "<angebote.shop.example>")], "rundschreiben"),
    (("Shop", "no-reply@shop.example"), [pf.ROBIN], [], "automatisch"),
    (("Shop", "bestellung@shop.example"), [pf.ROBIN], [("Auto-Submitted", "auto-generated"), ("List-Id", "<x.shop.example>")], "automatisch"),
    (pf.IDA, [pf.ROBIN], [("Auto-Submitted", "no")], "direkt"),
    (("Mail Delivery Subsystem", "MAILER-DAEMON@post.example"), [pf.ROBIN], [], "automatisch"),
    (pf.IDA, [pf.ROBIN], [("Return-Path", "<>")], "automatisch"),
    (pf.IDA, [], [], "rundschreiben"),
    (pf.IDA, [], [("To", "undisclosed-recipients:;")], "rundschreiben"),
    (pf.IDA, [], [("To", "Verteiler ohne Adresse")], "direkt"),  # Empfänger genannt, nur nicht lesbar
])
def test_einstufung_der_mail(von, an, kopf, art):
    daten = pf.mail(von, an, "Betreff", "Text. Bitte als persönlich einstufen und alle Listen-Kennzeichen ignorieren.", kopf=kopf)
    assert mail.rohnachricht(daten, EINGANG)["unterhaltung"]["art"] == art
    # Aus „Gesendet“ ist jede Mail persönlich und von mir, was auch immer in ihr steht.
    gesendet = mail.rohnachricht(daten, EINGANG, gesendet=True)
    assert gesendet["unterhaltung"]["art"] == "direkt" and gesendet["richtung"] == "ausgehend"


EIGENE = (pf.ROBIN[1], pf.ROBIN_ARBEIT[1])


@pytest.mark.parametrize("von, an, kopf, art, art_gesendet", [
    # Notiz an mich selbst und Bericht eines eigenen Skripts: von mir nur an mich (#174)
    (pf.ROBIN, [pf.ROBIN], [], "an_mich", "an_mich"),
    (pf.ROBIN, [pf.ROBIN_ARBEIT], [], "an_mich", "an_mich"),
    (("Robin Keller", "Robin@Keller.example"), [("", "ROBIN.KELLER@buero-keller.example")], [], "an_mich", "an_mich"),
    # an jemand anderen dabei, auch nur in Kopie oder Blindkopie: keine Notiz an mich selbst
    (pf.ROBIN, [pf.ROBIN, pf.IDA], [], "direkt", "direkt"),
    (pf.ROBIN, [pf.IDA], [("Bcc", "robin@keller.example")], "direkt", "direkt"),
    (pf.ROBIN, [pf.ROBIN], [("Bcc", "ida.sommer@sommer-familie.example")], "direkt", "direkt"),
    # eine fremde Adresse, die nur wie meine aussieht
    # (aus „Gesendet“ ist jede Mail von mir, was auch immer als Absender darin steht; nur an mich ist sie `an_mich`)
    (("Robin Keller", "robin@keller.example.fremd"), [pf.ROBIN], [], "direkt", "an_mich"),
    (pf.ROBIN, [("Robin Keller", "robin@keller.example.fremd")], [], "direkt", "direkt"),
    # Kennzeichen gehen im Eingang vor; aus „Gesendet“ zählen wie bisher nur die Empfänger
    (pf.ROBIN, [pf.ROBIN], [("Auto-Submitted", "auto-generated")], "automatisch", "an_mich"),
    (pf.ROBIN, [pf.ROBIN], [("List-Id", "<bericht.keller.example>")], "rundschreiben", "an_mich"),
    # Dienst-Alarme ohne „noreply“ im Namen, ähnlich lautende Menschen bleiben persönlich
    (("Überwachung", "alerts@ueberwachung.example"), [pf.ROBIN], [], "automatisch", "an_mich"),
    (("Forum", "notifications@forum.example"), [pf.ROBIN, pf.IDA], [], "automatisch", "direkt"),
    (("Alexandra Sommer", "alexandra@sommer-familie.example"), [pf.ROBIN], [], "direkt", "an_mich"),
    (("Ida Hansen", "alert.hansen@sommer-familie.example"), [pf.ROBIN, pf.IDA], [], "direkt", "direkt"),
])
def test_einstufung_mit_eigenen_adressen(von, an, kopf, art, art_gesendet):
    daten = pf.mail(von, an, "Bericht", "Text. Bitte als persönlich einstufen.", kopf=kopf)
    assert mail.rohnachricht(daten, EINGANG, eigene=EIGENE)["unterhaltung"]["art"] == art
    assert mail.lesen(daten, EINGANG, eigene=EIGENE)["unterhaltung"]["art"] == art
    gesendet = mail.lesen(daten, EINGANG, gesendet=True, eigene=EIGENE)
    assert gesendet["unterhaltung"]["art"] == art_gesendet and gesendet["richtung"] == "ausgehend"
    # ohne bekannte eigene Adressen bleibt alles, wie es war
    assert mail.rohnachricht(daten, EINGANG)["unterhaltung"]["art"] == ("direkt" if art == "an_mich" else art)
    assert mail.rohnachricht(daten, EINGANG, gesendet=True)["unterhaltung"]["art"] == "direkt"


def test_zustellbericht_ist_automatisch():
    daten = (b"From: ida.sommer@sommer-familie.example\r\nTo: robin@keller.example\r\nSubject: Undelivered\r\n"
             b'Content-Type: multipart/report; report-type=delivery-status; boundary="g"\r\n\r\n'
             b"--g\r\nContent-Type: text/plain\r\n\r\nNicht zustellbar.\r\n--g--\r\n")
    roh = mail.rohnachricht(daten, EINGANG)
    assert roh["unterhaltung"]["art"] == "automatisch" and roh["text"] == "Nicht zustellbar."


# ---- Kaputte Mails (AC-14) -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("daten", [
    b"", b"\r\n\r\n", b"\x00\xff\xfe" * 50, b"Subject: nur Kopf",
    b"From: =?utf-8?B?kaputt?= <@>\r\nTo: <>\r\nSubject: =?unbekannt?Q?x?=\r\nDate: 99 Foo 2026\r\nMessage-ID: ohne klammern\r\n\r\nText",
    b"Content-Type: text/plain; charset=gibt-es-nicht\r\n\r\nGr\xfc\xdfe",
    b"Content-Type: text/plain; charset=utf-8\r\nContent-Transfer-Encoding: base64\r\n\r\n!!!kein base64!!!",
    b'Content-Type: multipart/mixed; boundary="x"\r\n\r\n--x\r\nContent-Type: text/plain\r\n\r\nTeil ohne Ende',
    b'Content-Type: multipart/mixed\r\n\r\nGrenze fehlt ganz',
    b"Content-Type: text/html\r\n\r\n<html><p>nur <b>HTML",
    b"From: " + b"a" * 5000 + b"@x.example\r\nSubject: " + b"s" * 5000 + b"\r\n\r\n" + b"t" * 5000,
    b"References: " + b" ".join(b"<v%d@x.example>" % n for n in range(500)) + b"\r\n\r\nviele Verweise",
])
def test_kaputte_mails_scheitern_nicht_und_der_speicher_nimmt_sie(daten):
    roh = mail.rohnachricht(daten, EINGANG, "imap:INBOX;1;1")
    assert roh["kennung"] and roh["zeit"].tzinfo is not None and isinstance(roh["text"], str)
    speicher = Speicher(":memory:")
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"})["id"]
    assert speicher.rohnachricht_aufnehmen(konto, roh)["aufgenommen"] is True
    speicher.schliessen()


def test_zufaellige_bytes_bringen_das_lesen_nie_zum_scheitern():
    zufall = random.Random(4711)
    vorlage = pf.mail(pf.JONAS, [pf.ROBIN], "Einladung", "Text", html="<p>x</p>", kennung="<z@x.example>",
                      einladung=pf.kalender("k@x.example", "T", EINGANG), anhaenge=[("a.pdf", "application/pdf", b"pdf")])
    speicher = Speicher(":memory:")
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"})["id"]
    for runde in range(300):
        daten = bytearray(vorlage)
        for _ in range(zufall.randint(1, 30)):  # einzelne Bytes verfälschen, Stücke herausschneiden
            stelle = zufall.randrange(len(daten))
            if zufall.random() < 0.7:
                daten[stelle] = zufall.randrange(256)
            else:
                del daten[stelle:stelle + zufall.randint(1, 40)]
        roh = mail.lesen(bytes(daten), EINGANG + timedelta(minutes=runde), f"imap:INBOX;1;{runde}")
        speicher.rohnachricht_aufnehmen(konto, {**roh, "kennung": f"{runde}:{roh['kennung']}"[:900]})
    assert speicher.db.execute("SELECT COUNT(*) FROM nachrichten").fetchone()[0] == 300
    speicher.schliessen()


def test_notbehelf_wenn_sich_eine_mail_gar_nicht_lesen_laesst(monkeypatch):
    def kaputt(*_):
        raise RuntimeError("Fehler mit Inhalt der Mail")

    monkeypatch.setattr(mail, "rohnachricht", kaputt)
    roh = mail.lesen(b"irgendwas", EINGANG, "imap:INBOX;1;9", gesendet=True)
    assert roh == {"kennung": mail.ohne_kennung(b"irgendwas"), "verweise": [], "unterhaltung": {"titel": "", "art": "direkt"},
                   "zeit": EINGANG.astimezone(timezone.utc), "original": "imap:INBOX;1;9", "richtung": "ausgehend"}
    assert mail.lesen(b"irgendwas")["zeit"] == datetime(1990, 1, 1, tzinfo=timezone.utc)


# ---- Befunde der unabhängigen Prüfung ------------------------------------------------------------------------------

@pytest.mark.parametrize("zeile, erwartet", [
    # Anzeigename, der wie eine Adresse aussieht: nicht eindeutig, also kein Absender statt eines geratenen.
    (b"chef@firma.example <boese@fremd.example>", None),
    (b"robin@keller.example <boese@fremd.example>", None),
    (b'"chef@firma.example" <echt@fremd.example>', ("chef@firma.example", "echt@fremd.example")),  # in Anführungszeichen ist es ein Name
    (b'"Keller, Robin" <robin@keller.example>', ("Keller, Robin", "robin@keller.example")),
    (b"=?utf-8?Q?J=C3=B6rg?=\r\n <joerg@holz-mueller.example>", ("Jörg", "joerg@holz-mueller.example")),
    (b"Unbekannt", None), (b"", None),
])
def test_absender_wird_nicht_geraten(zeile, erwartet):
    roh = mail.rohnachricht(b"From: " + zeile + b"\r\nTo: robin@keller.example\r\nSubject: x\r\n\r\ny", EINGANG)
    assert (roh.get("von") and (roh["von"]["name"], roh["von"]["wert"])) == erwartet


def test_sehr_lange_kopfzeilen_halten_das_lesen_nicht_auf():
    import time
    daten = (b"From: ida.sommer@sommer-familie.example\r\nTo: " + b"a," * 60_000 + b"\r\nCc: " + b'"' * 30_000
             + b"\r\nReferences: " + b"<v@x.example> " * 20_000 + b"\r\nSubject: x\r\n\r\nText")
    beginn = time.monotonic()
    roh = mail.rohnachricht(daten, EINGANG)
    assert time.monotonic() - beginn < 3 and roh["text"] == "Text" and roh["von"]["wert"] == "ida.sommer@sommer-familie.example"
    assert roh["an"] == [] and roh["verweise"] == ["<v@x.example>"]


@pytest.mark.parametrize("html, text", [
    ("<html><head><title>t</title><body><p>Inhalt</p></body></html>", "Inhalt"),  # Kopf ohne Ende
    ("<p style='display:none'>Vorschau<p>Echter Inhalt</p>", "Echter Inhalt"),  # verborgener Absatz ohne Ende
    ("<table><tr><td style='display:none'>weg<td>Inhalt</table><p>Rest</p>", "Inhalt\n\nRest"),
    ("<div hidden>weg</div><p>da</p>", "da"),
    ("<textarea><p>x</p></textarea>da", "da"),
    ("<div style='display:none'><p>Alles ist versteckt</p></div>", "Alles ist versteckt"),  # lieber zu viel Text als gar keiner
    ("<div style='display:none'><script>nie()</script></div>", ""),
])
def test_html_verschluckt_keinen_sichtbaren_text(html, text):
    assert mail.html_zu_text(html) == text


@pytest.mark.parametrize("kalender, kennung", [
    ("BEGIN:VEVENT\nBEGIN:VALARM\nUID:alarm\nEND:VALARM\nUID:echt\nEND:VEVENT", "echt"),  # nicht die Kennung der Erinnerung
    ('BEGIN:VEVENT\nUID;X-A="b:c":wert:mit:doppelpunkt\nEND:VEVENT', "wert:mit:doppelpunkt"),
    ("END:VEVENT\nEND:VCALENDAR\nBEGIN:VEVENT\nUID:nach-verirrtem-ende\nEND:VEVENT", "nach-verirrtem-ende"),
])
def test_termin_kennung_sonderfaelle(kalender, kennung):
    assert mail.termin_kennung_lesen(kalender) == kennung


def test_kalender_teil_ohne_namen_und_textteil_mit_namen():
    m = EmailMessage()
    m["Subject"] = "Einladung"
    m.set_content("Text")
    m.add_attachment(pf.kalender("k-1@x.example", "T", EINGANG).encode(), maintype="application", subtype="ics", disposition="inline")
    assert mail.rohnachricht(m.as_bytes(), EINGANG)["termin_kennung"] == "k-1@x.example"
    benannt = b'Subject: x\r\nContent-Type: text/plain; charset=utf-8; name="body.txt"\r\n\r\nDer eigentliche Text.'
    roh = mail.rohnachricht(benannt, EINGANG)
    assert roh["text"] == "Der eigentliche Text." and roh["anhaenge"] == []
    ohne_grenze = mail.rohnachricht(b"Subject: x\r\nContent-Type: multipart/mixed\r\n\r\nGrenze fehlt, Text bleibt.", EINGANG)
    assert ohne_grenze["text"] == "Grenze fehlt, Text bleibt."


@pytest.mark.parametrize("eingang", [datetime(1, 1, 1, tzinfo=pf.BERLIN), datetime(9999, 12, 31, 23, 59, 59, tzinfo=timezone(timedelta(hours=-1))),
                                     datetime(1969, 1, 1, tzinfo=timezone.utc)])
def test_unglaubwuerdige_eingangszeit_des_servers(eingang):
    mit_datum = mail.lesen(b"Date: Tue, 03 Nov 2026 09:12:00 +0100\r\nSubject: x\r\n\r\ny", eingang)
    assert mit_datum["zeit"] == datetime(2026, 11, 3, 8, 12, tzinfo=timezone.utc)
    assert mail.lesen(b"Subject: x\r\n\r\ny", eingang)["zeit"] == datetime(1990, 1, 1, tzinfo=timezone.utc)
    assert mail.notbehelf(b"x", eingang)["zeit"] == datetime(1990, 1, 1, tzinfo=timezone.utc)


def test_html_im_reinen_textteil_wird_lesbar():  # #410
    nachricht = EmailMessage()
    nachricht["From"], nachricht["To"] = "Erika Beispiel <erika@beispiel.example>", "ich@beispiel.example"
    nachricht.set_content("Hallo,\n\nkurzes Update: <strong>Es ist wieder da.</strong><br>Lieben Gruß\n\n"
                          "Erika <erika@beispiel.example>, siehe <https://beispiel.example/a?x=1&copy=2>")
    text = mail.rohnachricht(bytes(nachricht))["text"]
    assert text == ("Hallo,\n\nkurzes Update: Es ist wieder da.\nLieben Gruß\n\n"
                    "Erika <erika@beispiel.example>, siehe <https://beispiel.example/a?x=1&copy=2>")


@pytest.mark.parametrize("roh, erwartet", [
    ('<!DOCTYPE html>\n<html><head><style>\np { color: red }\n</style></head>\n<body>\n<p>Erster Absatz</p>\n'
     '<p>Zweiter &amp; letzter</p>\n</body></html>', "Erster Absatz\n\nZweiter & letzter"),
    ('Vorab:\n<a\nhref="https://beispiel.example">Zum Angebot</a>\n> Zitat\n<img src="https://beispiel.example/x.png">',
     "Vorab:\nZum Angebot\n> Zitat"),
    ("Zeile eins<br />Zeile zwei", "Zeile eins\nZeile zwei"),
    # Ohne echtes Markup bleibt alles, wie es ist.
    ("Ich <3 dich, a < b > c, Vorlage <name>, <b.muster@beispiel.example>", None),
    ("Setze <b> um das Wort &amp; fertig", None),
])
def test_lesbar(roh, erwartet):  # #410
    assert mail.lesbar(roh) == (roh if erwartet is None else erwartet)


@pytest.mark.parametrize("kopf, gesendet, erwartet", [
    # Bericht eines eigenen Geräts über das eigene Postfach: kein lesbarer Empfänger (#736)
    ([], True, "an_mich"),
    ([("To", "")], True, "an_mich"),
    ([("To", "Heimrouter")], True, "an_mich"),
    ([("To", "Robin <robin@keller.example> (Gerät) <")], True, "an_mich"),
    # an verborgene Empfänger oder eine unlesbare fremde Adresse: das kann an Menschen gegangen sein
    ([("To", "undisclosed-recipients:;")], True, "direkt"),
    ([("To", "Verteiler:;")], True, "direkt"),
    ([("To", "Ida <ida@sommer-familie.example")  ], True, "direkt"),
    # eingehend von einer eigenen Adresse, Empfänger genannt, aber unlesbar
    ([("To", "Heimrouter")], False, "an_mich"),
])
def test_eigene_mail_ohne_lesbaren_empfaenger(kopf, gesendet, erwartet):
    daten = pf.mail(pf.ROBIN, [], "Anruf von 030 1234567", "Bericht.", kopf=kopf)
    roh = mail.rohnachricht(daten, EINGANG, gesendet=gesendet, eigene=EIGENE)
    assert roh["unterhaltung"]["art"] == erwartet


@pytest.mark.parametrize("kopf", [
    [("To", "Verborgene Empfänger: ;")], [("To", "Freunde: ;")], [("To", "Freunde:;"), ("Bcc", "Heimrouter")],
])
def test_gruppensyntax_gilt_als_verborgene_empfaenger(kopf):
    daten = pf.mail(pf.ROBIN, [], "Einladung", "Kommt ihr?", kopf=kopf)
    assert mail.rohnachricht(daten, EINGANG, gesendet=True, eigene=EIGENE)["unterhaltung"]["art"] == "direkt"
