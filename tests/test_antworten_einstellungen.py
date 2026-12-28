"""Setup-Abschnitt „Antworten“ (Issue #182, Teil von #9): Schalter „Claude bereitet Antworten vor“, Senden je Mail-Konto,
Speicher, Web-Schnittstelle und Textkatalog. Spec: docs/specs/fast/antworten-setup-abschnitt.md.

Alle Daten sind erfunden; Rechner und Postfächer liegen unter der reservierten Endung `.example`.

Schnittstelle, auf die sich diese Tests stützen:
- Schema-Stufe 27 legt `app_einstellungen (schluessel, wert, geaendert)` an.
- `Speicher.antworten_lesen(wer=…)` → {"vorbereiten": bool}; ohne gespeicherten Wert gilt „an“.
- `Speicher.antworten_aendern(vorbereiten=…, wer=…)` schreibt den Wert und vermerkt ihn im Verlauf; beide nur für „ich“.
- `GET /api/antworten` → {"vorbereiten": bool, "konten": [{"kurzname", "name", "senden"}]} (nur Mail-Konten).
- `POST /api/antworten/aendern` mit genau {"vorbereiten": true|false}, sonst 400.
"""
import json
from pathlib import Path

import pytest

from inbox import speicher as speicher_modul
from inbox import texte
from inbox.dienst import ANMELDUNG, app_bauen
from inbox.einstellungen import Einstellungen, Postfach, SmtpZugang
from inbox.regeln import Fehler
from inbox.speicher import Speicher
from passkey import Passkey
from test_dienst import MIT, SCHLUESSEL

ADRESSE = "https://posteingang.example"
APP_JS = Path(texte.__file__).parent / "oberflaeche" / "app.js"

SMTP_BENUTZER = "robin-versand-erfunden"
SMTP_PASSWORT = "smtp-passwort-erfunden-4711"
SMTP_HOST = "smtp.keller-versand.example"
IMAP_PASSWORT = "imap-passwort-erfunden-0815"


def keine_verbindung(zugang):
    """Statt IMAP: Der Abruf scheitert sofort und liest nichts ein (der Stil bleibt, wie der Test ihn anlegt)."""
    raise OSError("im Test keine Verbindung")

# Wortlaut aus der Freigabe vom 24.12.2026 (#9, Zeile „Setup“); neue Schlüssel dieses Abschnitts.
FREIGABE = {
    "web.antworten.titel": "Antworten",
    "web.antworten.vorbereiten": "Claude bereitet Antworten vor",
    "web.antworten.vorbereiten_satz": "Jeden Morgen für Mails, die auf dich warten. Gesendet wird nur durch deinen Tipp.",
    "web.antworten.senden_eingerichtet": "Senden eingerichtet",
    "web.antworten.nur_lesen": "nur lesen",
    "web.antworten.senden_einrichten": "Von Konten mit „nur lesen“ kannst du noch nicht senden. Bitte Claude Code auf deinem Server, den Postausgang einzurichten.",
    "web.antworten.stil_allgemein": "Dein Stil allgemein",
    "web.antworten.neue_kontakte": "Für neue Kontakte",
}
# Schon vorhanden (#121) und hier wiederverwendet; der Wortlaut muss derselbe bleiben.
WIEDERVERWENDET = {
    "web.stil.allgemein": "Gilt, bis du einer Person zweimal geschrieben hast.",
    "web.stil.unterschrift": "Unterschrift",
    "web.stil.aendern": "Ändern",
}


def postfach(kurzname: str, bezeichnung: str, mit_smtp: bool) -> Postfach:
    smtp = SmtpZugang(host=SMTP_HOST, port=465, benutzer=SMTP_BENUTZER, passwort=SMTP_PASSWORT) if mit_smtp else None
    return Postfach(kurzname=kurzname, host="imap.keller-versand.example", benutzer="robin-lesen-erfunden",
                    passwort=IMAP_PASSWORT, bezeichnung=bezeichnung, smtp=smtp)


def konten_anlegen(speicher) -> None:
    """Zwei Mail-Konten (eines mit SMTP in den Einstellungen, eines ohne) und ein Konto eines anderen Kanals."""
    speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"})
    speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-verein", "bezeichnung": "Mail Verein"})
    speicher.konto_anlegen({"kanal": "whatsapp", "kurzname": "whatsapp", "bezeichnung": "WhatsApp"})


def einstellungen(daten: str = ":memory:") -> Einstellungen:
    return Einstellungen(daten=daten, schluessel=SCHLUESSEL, adresse=ADRESSE, mail_takt=3600,
                         postfaecher=(postfach("mail-privat", "Mail privat", True), postfach("mail-verein", "Mail Verein", False)))


@pytest.fixture
async def dienst(aiohttp_client, speicher):
    konten_anlegen(speicher)
    app = app_bauen(einstellungen(), speicher, verbinden=keine_verbindung)
    return await aiohttp_client(app), speicher, app


async def lesen(client, status=200, koepfe=MIT):
    antwort = await client.get("/api/antworten", headers=koepfe)
    assert antwort.status == status, await antwort.text()
    return await antwort.json() if status == 200 else None


async def aendern(client, daten, status=200):
    antwort = await client.post("/api/antworten/aendern", json=daten, headers=MIT)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


def verlauf(speicher) -> int:
    return speicher.db.execute("SELECT COUNT(*) FROM verlauf").fetchone()[0]


# ---- Speicher und Schema ---------------------------------------------------------------------------------------------

def test_stufe_27_legt_app_einstellungen_an(speicher):
    assert len(speicher_modul.SCHEMA) >= 27  # spätere Stufen hängen sich an (#76: Stufe 28, #27: Stufe 29)
    assert "app_einstellungen" in speicher_modul.SCHEMA[26]
    spalten = {z[1] for z in speicher.db.execute("PRAGMA table_info(app_einstellungen)")}
    assert spalten == {"schluessel", "wert", "geaendert"}


def test_bestehende_datenbank_der_stufe_26_bekommt_stufe_27_ohne_verlust(tmp_path, monkeypatch):
    stufe = next(i for i, sql in enumerate(speicher_modul.SCHEMA) if "app_einstellungen" in sql)
    assert stufe == 26
    pfad = str(tmp_path / "inbox.sqlite")
    with monkeypatch.context() as m:
        m.setattr(speicher_modul, "SCHEMA", speicher_modul.SCHEMA[:stufe])
        alt = Speicher(pfad)
        konten_anlegen(alt)
        assert alt.db.execute("PRAGMA user_version").fetchone()[0] == 26
        alt.schliessen()
    s = Speicher(pfad)
    try:
        assert s.db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA) >= 27
        assert len(s.konten()) == 3
        assert s.antworten_lesen(wer="ich") == {"vorbereiten": True}
        s.antworten_aendern(vorbereiten=False, wer="ich")
        assert s.antworten_lesen(wer="ich") == {"vorbereiten": False}
    finally:
        s.schliessen()


def test_vorgabe_ist_an(speicher):  # AC-1
    assert speicher.antworten_lesen(wer="ich") == {"vorbereiten": True}


def test_aendern_schreibt_und_vermerkt(speicher):  # AC-2
    vorher = verlauf(speicher)
    speicher.antworten_aendern(vorbereiten=False, wer="ich")
    assert speicher.antworten_lesen(wer="ich") == {"vorbereiten": False}
    assert verlauf(speicher) == vorher + 1
    zeile = speicher.db.execute("SELECT wer FROM verlauf ORDER BY id DESC LIMIT 1").fetchone()
    assert zeile[0] == "ich"
    zeile = speicher.db.execute("SELECT wert, geaendert FROM app_einstellungen WHERE schluessel = 'antworten_vorbereiten'").fetchone()
    assert zeile is not None and zeile[1]
    speicher.antworten_aendern(vorbereiten=True, wer="ich")
    assert speicher.antworten_lesen(wer="ich") == {"vorbereiten": True}


def test_nur_der_betreiber_liest_und_aendert(speicher):  # AC-3 (Speicher)
    for wer in ("claude", "konnektor"):
        with pytest.raises(Fehler) as f:
            speicher.antworten_lesen(wer=wer)
        assert f.value.code == "nur_ich"
        with pytest.raises(Fehler) as f:
            speicher.antworten_aendern(vorbereiten=False, wer=wer)
        assert f.value.code == "nur_ich"
    assert speicher.antworten_lesen(wer="ich") == {"vorbereiten": True}


def test_wert_uebersteht_neues_oeffnen_der_datenbank(tmp_path):  # AC-2
    pfad = str(tmp_path / "inbox.sqlite")
    s = Speicher(pfad)
    s.antworten_aendern(vorbereiten=False, wer="ich")
    s.schliessen()
    s = Speicher(pfad)
    assert s.antworten_lesen(wer="ich") == {"vorbereiten": False}
    s.antworten_aendern(vorbereiten=True, wer="ich")
    s.schliessen()
    s = Speicher(pfad)
    try:
        assert s.antworten_lesen(wer="ich") == {"vorbereiten": True}
    finally:
        s.schliessen()


# ---- Web-Schnittstelle -----------------------------------------------------------------------------------------------

async def test_web_vorgabe_an(dienst):  # AC-1
    client, _, _ = dienst
    assert (await lesen(client))["vorbereiten"] is True


async def test_web_aus_und_wieder_an(dienst):  # AC-2
    client, speicher, _ = dienst
    await aendern(client, {"vorbereiten": False})
    assert (await lesen(client))["vorbereiten"] is False
    assert speicher.antworten_lesen(wer="ich") == {"vorbereiten": False}
    await aendern(client, {"vorbereiten": True})
    assert (await lesen(client))["vorbereiten"] is True
    assert speicher.antworten_lesen(wer="ich") == {"vorbereiten": True}


async def test_web_wert_uebersteht_neustart_des_dienstes(aiohttp_client, tmp_path):  # AC-2
    pfad = str(tmp_path / "inbox.sqlite")
    s = Speicher(pfad)
    konten_anlegen(s)
    client = await aiohttp_client(app_bauen(einstellungen(pfad), s, verbinden=keine_verbindung))
    await aendern(client, {"vorbereiten": False})
    await client.close()  # schließt auch den Speicher
    client = await aiohttp_client(app_bauen(einstellungen(pfad), Speicher(pfad), verbinden=keine_verbindung))
    assert (await lesen(client))["vorbereiten"] is False
    await aendern(client, {"vorbereiten": True})
    await client.close()
    client = await aiohttp_client(app_bauen(einstellungen(pfad), Speicher(pfad), verbinden=keine_verbindung))
    assert (await lesen(client))["vorbereiten"] is True


async def test_ohne_sitzung_abgelehnt(dienst):  # AC-3
    client, speicher, _ = dienst
    await lesen(client, status=401, koepfe={})
    await lesen(client, status=401, koepfe={"Authorization": "Bearer falsch-erfunden-0000000000000000"})
    antwort = await client.post("/api/antworten/aendern", json={"vorbereiten": False})
    assert antwort.status == 401
    assert speicher.antworten_lesen(wer="ich") == {"vorbereiten": True}


async def test_schreibend_nur_mit_passender_herkunft(dienst):  # AC-3
    client, speicher, app = dienst
    anmeldung = app[ANMELDUNG]
    aufgabe = anmeldung.aufgabe_anlegen(anmeldung.code_ausstellen()["code"], "Telefon Dachs")["aufgabe"]
    sitzung = anmeldung.anlegen(Passkey().anlegen(aufgabe, herkunft=ADRESSE, rp_id=anmeldung.rp_id))
    keks = {"__Host-sitzung": sitzung}
    for koepfe in ({}, {"Origin": "https://boese.example"}, {"Origin": "null"}):  # fremde Seiten ändern nichts
        antwort = await client.post("/api/antworten/aendern", json={"vorbereiten": False}, headers=koepfe, cookies=keks)
        assert antwort.status == 401
        assert speicher.antworten_lesen(wer="ich") == {"vorbereiten": True}
    antwort = await client.get("/api/antworten", cookies=keks)  # lesend genügt die Sitzung
    assert antwort.status == 200 and (await antwort.json())["vorbereiten"] is True
    antwort = await client.post("/api/antworten/aendern", json={"vorbereiten": False}, headers={"Origin": ADRESSE}, cookies=keks)
    assert antwort.status == 200
    assert speicher.antworten_lesen(wer="ich") == {"vorbereiten": False}


@pytest.mark.parametrize("koerper", [{}, {"vorbereiten": False, "x": 1}, {"vorbereiten": "nein"}, {"vorbereiten": "false"},
                                     {"vorbereiten": 0}, {"vorbereiten": None}, [False], None],
                         ids=["fehlt", "zusatz", "text", "text-false", "zahl", "null", "liste", "leer"])
async def test_falscher_koerper_400_und_wert_unveraendert(dienst, koerper):  # AC-4
    client, speicher, _ = dienst
    speicher.antworten_aendern(vorbereiten=False, wer="ich")
    vorher = verlauf(speicher)
    await aendern(client, koerper, status=400)
    assert speicher.antworten_lesen(wer="ich") == {"vorbereiten": False}
    assert verlauf(speicher) == vorher
    assert (await lesen(client))["vorbereiten"] is False


async def test_konten_nur_mail_mit_senden_ja_nein(dienst):  # AC-5
    client, _, _ = dienst
    antwort = await client.get("/api/antworten", headers=MIT)
    assert antwort.status == 200
    roh = await antwort.text()
    daten = json.loads(roh)
    assert set(daten) == {"vorbereiten", "konten"}
    assert sorted(daten["konten"], key=lambda k: k["kurzname"]) == [
        {"kurzname": "mail-privat", "name": "Mail privat", "senden": True},
        {"kurzname": "mail-verein", "name": "Mail Verein", "senden": False},
    ]
    for geheim in (SMTP_PASSWORT, SMTP_BENUTZER, SMTP_HOST, IMAP_PASSWORT, "robin-lesen-erfunden", "imap.keller-versand.example"):
        assert geheim not in roh  # nur ja/nein je Konto, nie Zugangsdaten


async def test_konten_ohne_postfach_in_den_einstellungen_nur_lesen(aiohttp_client, speicher):  # AC-5
    konten_anlegen(speicher)
    client = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), speicher))
    daten = await lesen(client)
    assert sorted((k["kurzname"], k["senden"]) for k in daten["konten"]) == [("mail-privat", False), ("mail-verein", False)]


async def test_ohne_mail_konto_keine_konten(aiohttp_client, speicher):  # AC-5
    speicher.konto_anlegen({"kanal": "whatsapp", "kurzname": "whatsapp", "bezeichnung": "WhatsApp"})
    client = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), speicher))
    assert await lesen(client) == {"vorbereiten": True, "konten": []}


# ---- AC-10: Textkatalog ----------------------------------------------------------------------------------------------

def test_texte_im_katalog_wortlich_und_englisch():  # AC-10
    de, en = texte.KATALOGE["de"], texte.KATALOGE["en"]
    for schluessel, wortlaut in {**FREIGABE, **WIEDERVERWENDET}.items():
        assert de.get(schluessel) == wortlaut, schluessel
        assert en.get(schluessel, "").strip(), schluessel
        assert en[schluessel] != wortlaut, schluessel  # wirklich übersetzt


def test_kein_sichtbarer_text_im_code():  # AC-10
    code = APP_JS.read_text(encoding="utf-8")
    for schluessel in FREIGABE:
        assert schluessel in code, schluessel  # die Seite nutzt jeden neuen Text
    for schluessel in ("web.antworten.vorbereiten", "web.antworten.vorbereiten_satz", "web.antworten.senden_eingerichtet",
                       "web.antworten.senden_einrichten", "web.antworten.stil_allgemein", "web.antworten.neue_kontakte"):
        assert FREIGABE[schluessel] not in code, schluessel
