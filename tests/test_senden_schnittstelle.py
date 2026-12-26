"""Senden einer Antwort über die Schnittstelle, nur mit Sitzung, mit Ablage in „Gesendet“ (Issue #124).

Die Kennungen AC-… verweisen auf docs/specs/fast/antworten-senden-schnittstelle.md. Gesendet wird an den Test-SMTP-Server
(tests/smtp_server.py), abgelegt im nachgestellten Postfach (tests/postfach.py). Alle Namen und Adressen sind erfunden.
"""
import ast
import email
import email.policy
import asyncio
import sqlite3
import threading
from pathlib import Path

import pytest

import beispiel
from inbox import abruf_mail, einstellungen, konnektor, mail, texte
from inbox.dienst import ANMELDUNG, SPEICHER, app_bauen
from inbox.einstellungen import Einstellungen, Postfach, SmtpZugang
from inbox.regeln import Fehler
from passkey import ADRESSE, Passkey, Uhr
from postfach import BENUTZER, PASSWORT, Postfach as ImapServer
from smtp_server import SmtpServer
from test_dienst import MIT, SCHLUESSEL
from test_dienst_anmeldung import geraet_anlegen, schicken
from test_senden import ANNA, POSTFACH, TEXT, VON_CLAUDE, aufnehmen, rohmail

PAKET = Path(konnektor.__file__).parent


def zugang(kurzname="mail-privat", smtp_host="smtp.example.org", ablegen="auto", mit_smtp=True) -> Postfach:
    smtp = SmtpZugang(host=smtp_host, port=465, benutzer="robin", passwort="geheim-erfunden", ablegen=ablegen) if mit_smtp else None
    return Postfach(kurzname=kurzname, host="imap.example.org", benutzer=BENUTZER, passwort=PASSWORT,
                    adressen=(beispiel.ICH_PRIVAT,), bezeichnung="Mail privat", smtp=smtp)


@pytest.fixture
def smtp():
    s = SmtpServer().starten()
    yield s
    s.stoppen()


@pytest.fixture
def imap():
    p = ImapServer()
    p.ordner_anlegen("Sent", ("\\HasNoChildren", "\\Sent"))
    p.starten()
    yield p
    p.stoppen()


@pytest.fixture
def bauen(speicher, aiohttp_client, smtp, imap):  # Speicher zuerst: er wird nach dem Dienst geschlossen
    """Baut den Dienst mit diesen Postfächern; liefert (Client, Nummer der Nachricht, auf die geantwortet wird)."""
    async def dienst(*postfaecher: Postfach):
        postfaecher = postfaecher or (zugang(),)
        client = await aiohttp_client(app_bauen(
            Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE, postfaecher=postfaecher, mail_takt=3600),
            speicher, verbinden=imap.verbinden, smtp_verbinden=smtp.verbinden, uhr=Uhr()))
        konto = abruf_mail.konto_einrichten(speicher, postfaecher[0])
        return client, aufnehmen(speicher, konto, rohmail())
    return dienst


def koerper(schluessel="k-1", text=TEXT, herkunft=VON_CLAUDE) -> dict:
    daten = {"einmal_schluessel": schluessel, "herkunft": herkunft, "geaendert": False}
    if text is not None:
        daten["text"] = text
    return daten


def pfad(nummer) -> str:
    return f"/api/nachrichten/{nummer}/antwort"


def ausgang(speicher) -> list:
    return speicher.db.execute("SELECT * FROM ausgang ORDER BY id").fetchall()


def appends(imap) -> list:
    return [e for e in imap.protokoll if e["befehl"] == "APPEND"]


async def sitzung(client) -> str:
    return await geraet_anlegen(client, Passkey(), name="Telefon Dachs")


# ---- Zugang (AC-1 bis AC-3) ----------------------------------------------------------------------------------------

async def test_schluessel_der_instanz_und_ohne_zugang_abgelehnt(bauen, speicher, smtp):  # AC-1
    client, nummer = await bauen()
    antwort = await schicken(client, pfad(nummer), koerper(), koepfe=MIT)
    assert antwort.status == 403
    assert (await antwort.json())["fehler"] == "nur_sitzung"
    ohne = await schicken(client, pfad(nummer), koerper())
    assert ohne.status == 401 and (await ohne.json())["fehler"] == "anmeldung"
    assert smtp.mails == [] and ausgang(speicher) == []


def _importe(datei: Path) -> set[str]:
    """Namen der Module des Pakets, die eine Datei importiert (`from . import x`, `from .x import y`, `inbox.x`)."""
    namen = set()
    for knoten in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
        if isinstance(knoten, ast.ImportFrom):
            if knoten.level == 1 and knoten.module is None:
                namen |= {a.name for a in knoten.names}
            elif knoten.level == 1:
                namen.add(knoten.module.split(".")[0])
            elif knoten.module == "inbox":
                namen |= {a.name for a in knoten.names}
            elif (knoten.module or "").startswith("inbox."):
                namen.add(knoten.module.split(".")[1])
        elif isinstance(knoten, ast.Import):
            namen |= {a.name.split(".")[1] for a in knoten.names if a.name.startswith("inbox.")}
    return {n for n in namen if (PAKET / f"{n}.py").exists()}


async def test_konnektor_kann_nicht_senden(bauen, speicher, smtp):  # AC-2
    client, nummer = await bauen()
    _, konnektor_schluessel = speicher.zugang_anlegen("schluessel", "Claude Code am iMac")
    antwort = await schicken(client, pfad(nummer), koerper(), koepfe={"Authorization": "Bearer " + konnektor_schluessel})
    assert antwort.status == 401 and (await antwort.json())["fehler"] == "anmeldung"
    assert smtp.mails == [] and ausgang(speicher) == []
    # antwort_vorbereiten/antwort_entwerfen (#178) legen nur Entwürfe ab; senden kann kein Werkzeug
    assert not any("send" in name for name in konnektor.WERKZEUGE)
    # Auch mittelbar holt sich der Konnektor das Senden nicht.
    erreicht, offen = set(), ["konnektor"]
    while offen:
        name = offen.pop()
        if name not in erreicht:
            erreicht.add(name)
            offen.extend(_importe(PAKET / f"{name}.py"))
    assert "senden" not in erreicht and "dienst" not in erreicht


@pytest.mark.parametrize("herkunft", [None, "https://fremd.example"])
async def test_fremder_origin_abgelehnt(bauen, speicher, smtp, herkunft):  # AC-3
    client, nummer = await bauen()
    wert = await sitzung(client)
    antwort = await schicken(client, pfad(nummer), koerper(), sitzung=wert, koepfe={"Origin": herkunft})
    assert antwort.status == 401 and (await antwort.json())["fehler"] == "anmeldung"
    assert smtp.mails == [] and ausgang(speicher) == []


# ---- Senden und Ablage (AC-4 bis AC-8) ----------------------------------------------------------------------------

async def test_senden_mit_sitzung_geraet_aus_passkey(bauen, speicher, smtp):  # AC-4
    client, nummer = await bauen()
    wert = await sitzung(client)
    await geraet_anlegen(client, Passkey(), name="Rechner Fuchs")  # ein zweites Gerät: genannt wird das der Sitzung
    antwort = await schicken(client, pfad(nummer), koerper(), sitzung=wert)
    assert antwort.status == 200, await antwort.text()
    eintrag = (await antwort.json())["ausgang"]
    assert eintrag["ergebnis"] == "gesendet" and eintrag["geraet"] == "Telefon Dachs"
    assert len(smtp.mails) == 1 and smtp.mails[0]["an"] == [ANNA]
    assert speicher.ausgang_holen(eintrag["nummer"]) == eintrag


async def test_kopie_in_gesendet(bauen, speicher, smtp, imap):  # AC-5
    client, nummer = await bauen()
    antwort = await schicken(client, pfad(nummer), koerper(), sitzung=await sitzung(client))
    eintrag = (await antwort.json())["ausgang"]
    assert eintrag["ergebnis"] == "gesendet" and eintrag["ablage"] == "abgelegt" and eintrag["ablage_text"] == ""
    abgelegt = imap.ordner["Sent"].nachrichten
    assert len(abgelegt) == 1 and "\\Seen" in abgelegt[0].kennzeichen
    kopie = email.message_from_bytes(abgelegt[0].daten, policy=email.policy.default)
    gesendet = email.message_from_bytes(smtp.mails[0]["daten"], policy=email.policy.default)
    assert kopie["Message-ID"] == gesendet["Message-ID"] == eintrag["message_id"]
    assert kopie.get_content().replace("\r\n", "\n").rstrip("\n") == TEXT
    # Ein späterer Abruf findet die Kopie, legt aber keine zweite Nachricht an.
    konto = abruf_mail.konto_einrichten(speicher, zugang())
    await abruf_mail.abrufen(speicher, konto, zugang(), verbinden=imap.verbinden)
    kennung = mail.rohnachricht(abgelegt[0].daten)["kennung"]
    assert speicher.db.execute("SELECT COUNT(*) FROM nachrichten WHERE quelle_kennung = ?", (kennung,)).fetchone()[0] == 1


@pytest.mark.parametrize("ursache", ["abgelehnt", "kein_ordner"])
async def test_ablage_scheitert_senden_bleibt_erfolgt(bauen, speicher, smtp, imap, ursache):  # AC-6
    if ursache == "abgelehnt":
        imap.ablage_ablehnen = True
    else:
        del imap.ordner["Sent"]
    client, nummer = await bauen()
    antwort = await schicken(client, pfad(nummer), koerper(), sitzung=await sitzung(client))
    assert antwort.status == 200, await antwort.text()
    eintrag = (await antwort.json())["ausgang"]
    assert eintrag["ergebnis"] == "gesendet" and eintrag["ablage"] == "fehler" and eintrag["ablage_text"]
    assert len(smtp.mails) == 1
    assert all(n.nachrichten == [] for name, n in imap.ordner.items() if name != "INBOX")
    assert PASSWORT not in eintrag["ablage_text"] and BENUTZER not in eintrag["ablage_text"]


@pytest.mark.parametrize("smtp_host, ablegen, erwartet", [
    ("smtp.example.org", "nein", "keine"), ("smtp.gmail.com", "auto", "keine"), ("smtp.office365.com", "auto", "keine"),
    ("smtp.gmail.com", "ja", "abgelegt"), ("smtp.example.org", "ja", "abgelegt")])
async def test_ablegen_einstellung(bauen, speicher, smtp, imap, smtp_host, ablegen, erwartet):  # AC-7
    client, nummer = await bauen(zugang(smtp_host=smtp_host, ablegen=ablegen))
    antwort = await schicken(client, pfad(nummer), koerper(), sitzung=await sitzung(client))
    eintrag = (await antwort.json())["ausgang"]
    assert eintrag["ergebnis"] == "gesendet" and eintrag["ablage"] == erwartet
    assert len(appends(imap)) == (1 if erwartet == "abgelegt" else 0)


def test_ablegen_einstellung_lesen():  # AC-7 (Einstellungen)
    mit = {**POSTFACH, "INBOX_POSTFACH_MAIL_PRIVAT_SMTP_HOST": "smtp.example.org"}
    assert einstellungen.laden(mit).postfaecher[0].smtp.ablegen == "auto"
    for wert in ("auto", "ja", "nein"):
        geladen = einstellungen.laden({**mit, "INBOX_POSTFACH_MAIL_PRIVAT_SMTP_ABLEGEN": wert})
        assert geladen.postfaecher[0].smtp.ablegen == wert
    with pytest.raises(Fehler) as fehler:
        einstellungen.laden({**mit, "INBOX_POSTFACH_MAIL_PRIVAT_SMTP_ABLEGEN": "vielleicht"})
    assert fehler.value.code == "postfach"


async def test_ohne_senden_keine_ablage(bauen, speicher, smtp, imap):  # AC-8
    smtp.abgelehnt = {ANNA}
    client, nummer = await bauen()
    antwort = await schicken(client, pfad(nummer), koerper(), sitzung=await sitzung(client))
    eintrag = (await antwort.json())["ausgang"]
    assert eintrag["ergebnis"] == "abgelehnt" and eintrag["ablage"] == "keine"
    assert appends(imap) == [] and imap.ordner["Sent"].nachrichten == []


# ---- Fehler, Schutz, Einmal-Schlüssel (AC-9 bis AC-11) ------------------------------------------------------------

async def test_fehlertexte(bauen, speicher, smtp):  # AC-9
    client, nummer = await bauen(zugang(), zugang(kurzname="mail-lesen", mit_smtp=False))
    lesen = aufnehmen(speicher, abruf_mail.konto_einrichten(speicher, zugang(kurzname="mail-lesen", mit_smtp=False)),
                      rohmail(kennung="<l1@beispiel.example>"))
    wert = await sitzung(client)
    for ziel, daten, code, status in ((lesen, koerper(), "nur_lesen", 409), (999999, koerper(), "unbekannt", 404),
                                      (nummer, koerper(text=None), "eingabe", 400)):
        for sprache in ("de", "en"):
            antwort = await schicken(client, pfad(ziel), daten, sitzung=wert, koepfe={"Accept-Language": sprache})
            inhalt = await antwort.json()
            assert antwort.status == status and inhalt["fehler"] == code, (code, inhalt)
            assert inhalt["meldung"] == texte.text(sprache, "fehler." + code, postfach="mail-lesen")
    assert texte.text("de", "fehler.nur_sitzung") != texte.text("en", "fehler.nur_sitzung")
    assert texte.text("de", "fehler.nur_lesen", postfach="x") != texte.text("en", "fehler.nur_lesen", postfach="x")
    assert smtp.mails == [] and ausgang(speicher) == []


def _eintrag(speicher) -> dict:
    return speicher.ausgang_anlegen({"einmal_schluessel": "k-p", "konto": "mail-privat", "an_name": "Anna Beispiel",
                                     "an_adresse": ANNA, "betreff": "Re: Termin", "herkunft": {"art": "betreiber"},
                                     "geaendert": True, "geraet": "Telefon Dachs", "pruefwert": "0" * 64,
                                     "message_id": "<x1@keller.example>"})


def test_protokoll_ablage_unveraenderlich(speicher):  # AC-10
    eintrag = _eintrag(speicher)
    assert eintrag["ablage"] == "offen" and eintrag["ablage_text"] == ""
    nr = eintrag["nummer"]
    gesendet = speicher.ausgang_ergebnis(nr, "gesendet")
    assert gesendet["ablage"] == "offen"  # nach dem Senden steht die Ablage noch aus
    fertig = speicher.ausgang_ablage(nr, "fehler", "antwort")
    assert fertig["ablage"] == "fehler" and fertig["ablage_text"] == "antwort" and fertig["ergebnis"] == "gesendet"
    for sql in ("UPDATE ausgang SET ablage = 'abgelegt' WHERE id = ?", "UPDATE ausgang SET ablage = 'offen' WHERE id = ?",
                "UPDATE ausgang SET ablage_text = '' WHERE id = ?", "UPDATE ausgang SET ergebnis = 'fehler' WHERE id = ?",
                "UPDATE ausgang SET fehlertext = 'später' WHERE id = ?", "UPDATE ausgang SET geraet = 'anders' WHERE id = ?",
                "DELETE FROM ausgang WHERE id = ?"):
        with pytest.raises(sqlite3.DatabaseError):
            speicher.db.execute(sql, (nr,))
    with pytest.raises((sqlite3.DatabaseError, Fehler)):
        speicher.ausgang_ablage(nr, "abgelegt")
    assert speicher.ausgang_holen(nr) == fertig

    # Scheitert das Senden, steht die Ablage gleich mit dem Ergebnis auf „keine“.
    zweiter = speicher.ausgang_anlegen({**{k: v for k, v in eintrag.items() if k in (
        "konto", "an_name", "an_adresse", "betreff", "herkunft", "geaendert", "geraet", "pruefwert")}, "einmal_schluessel": "k-q"})
    assert speicher.ausgang_ergebnis(zweiter["nummer"], "fehler", "554")["ablage"] == "keine"
    with pytest.raises(sqlite3.DatabaseError):
        speicher.db.execute("UPDATE ausgang SET ablage = 'abgelegt' WHERE id = ?", (zweiter["nummer"],))


async def test_einmal_schluessel_ueber_route(bauen, speicher, smtp, imap):  # AC-11
    client, nummer = await bauen()
    wert = await sitzung(client)
    erste = await schicken(client, pfad(nummer), koerper(schluessel="k-route"), sitzung=wert)
    zweite = await schicken(client, pfad(nummer), koerper(schluessel="k-route"), sitzung=wert)
    assert erste.status == zweite.status == 200
    assert (await zweite.json()) == (await erste.json())
    assert len(smtp.mails) == 1 and len(ausgang(speicher)) == 1 and len(appends(imap)) == 1


async def test_ablage_speichern_scheitert_route_meldet_gesendet(bauen, speicher, smtp, imap, monkeypatch):  # F-A
    def kaputt(*_args, **_kwargs):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(speicher, "ausgang_ablage", kaputt)
    client, nummer = await bauen()
    antwort = await schicken(client, pfad(nummer), koerper(), sitzung=await sitzung(client))
    assert antwort.status == 200, await antwort.text()
    eintrag = (await antwort.json())["ausgang"]
    assert eintrag["ergebnis"] == "gesendet" and eintrag["ablage"] == "offen"
    assert len(smtp.mails) == 1


def test_ablage_nur_nach_ergebnis(speicher):  # F-B
    nr = _eintrag(speicher)["nummer"]
    # Solange das Ergebnis offen ist, lässt sich die Ablage nicht vorwegnehmen.
    for sql in ("UPDATE ausgang SET ablage = 'abgelegt' WHERE id = ?", "UPDATE ausgang SET ablage = 'keine' WHERE id = ?",
                "UPDATE ausgang SET ablage_text = 'x' WHERE id = ?"):
        with pytest.raises(sqlite3.DatabaseError):
            speicher.db.execute(sql, (nr,))
    with pytest.raises((sqlite3.DatabaseError, Fehler)):
        speicher.ausgang_ablage(nr, "abgelegt")
    assert speicher.ausgang_holen(nr)["ablage"] == "offen"
    # Mit dem Ergebnis zugleich darf sie wechseln (Nicht-gesendet: keine), danach auch einzeln.
    assert speicher.ausgang_ergebnis(nr, "gesendet")["ablage"] == "offen"
    assert speicher.ausgang_ablage(nr, "abgelegt")["ablage"] == "abgelegt"


async def test_gleichzeitige_wiederholung_bekommt_laeuft(bauen, speicher, smtp, imap, monkeypatch):  # #143 (1)
    from inbox import senden as senden_modul
    echt, frei, begonnen = senden_modul.uebermitteln, threading.Event(), threading.Event()

    def haltend(*args, **kwargs):
        begonnen.set()
        assert frei.wait(10)
        return echt(*args, **kwargs)
    monkeypatch.setattr(senden_modul, "uebermitteln", haltend)
    client, nummer = await bauen()
    wert = await sitzung(client)
    erste = asyncio.ensure_future(schicken(client, pfad(nummer), koerper(schluessel="k-lauf"), sitzung=wert))
    assert await asyncio.to_thread(begonnen.wait, 10)
    zweite = await schicken(client, pfad(nummer), koerper(schluessel="k-lauf"), sitzung=wert)
    assert zweite.status == 409 and zweite.headers["Retry-After"] == "2"
    assert (await zweite.json())["fehler"] == "laeuft" and "ausgang" not in await zweite.json()
    frei.set()
    erste = await erste
    assert erste.status == 200 and (await erste.json())["ausgang"]["ergebnis"] == "gesendet"
    dritte = await schicken(client, pfad(nummer), koerper(schluessel="k-lauf"), sitzung=wert)
    assert dritte.status == 200 and (await dritte.json()) == (await erste.json())
    assert len(smtp.mails) == 1 and len(ausgang(speicher)) == 1


def test_ablage_passt_zum_ergebnis(speicher):  # #143 (2), mit rohem SQL
    nr = _eintrag(speicher)["nummer"]
    for ergebnis in ("abgelehnt", "teilweise", "fehler"):
        for ablage in ("abgelegt", "fehler", "offen"):
            with pytest.raises(sqlite3.DatabaseError):
                speicher.db.execute("UPDATE ausgang SET ergebnis = ?, ablage = ? WHERE id = ?", (ergebnis, ablage, nr))
    assert speicher.ausgang_holen(nr)["ergebnis"] == "offen"
    speicher.db.execute("UPDATE ausgang SET ergebnis = 'abgelehnt', ablage = 'keine' WHERE id = ?", (nr,))
    assert speicher.ausgang_holen(nr)["ablage"] == "keine"
    # Ein gesendeter Eintrag darf weiter abgelegt werden.
    zweiter = speicher.ausgang_anlegen({"einmal_schluessel": "k-z", "konto": "mail-privat", "an_name": "Anna Beispiel",
                                        "an_adresse": ANNA, "betreff": "Re: x", "herkunft": {"art": "betreiber"},
                                        "geaendert": False, "geraet": "Telefon Dachs", "pruefwert": "0" * 64, "message_id": "<z@k.example>"})
    speicher.ausgang_ergebnis(zweiter["nummer"], "gesendet")
    assert speicher.ausgang_ablage(zweiter["nummer"], "abgelegt")["ablage"] == "abgelegt"
