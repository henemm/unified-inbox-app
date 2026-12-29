"""Wer eine LinkedIn-Verbindung angefragt hat (Issue #687): Abruf von INVITATIONS, Merken, Nachtragen, Anzeige an der Person.
Alle Namen, Profile und Notizen sind erfunden."""
import json

import pytest

from inbox import abruf_linkedin as al
from test_abruf_linkedin import JETZT, PROFILE, TOKEN, li, lauf, konto, server, kontakte  # noqa: F401  (Ersatz-Server und Fixtures)


def einladung(richtung, gegenueber, tag="12/23/25, 10:15 PM", text=""):
    ich = PROFILE + "robin-beispiel"
    von, an = (ich, PROFILE + gegenueber) if richtung == "OUTGOING" else (PROFILE + gegenueber, ich)
    return {"From": "x", "To": "y", "Sent At": tag, "Message": text, "Direction": richtung, "inviterProfileUrl": von, "inviteeProfileUrl": an}


def gemerkt(speicher) -> dict:
    return {z["profil"]: (z["richtung"], z["gesendet_am"], z["notiz"]) for z in speicher.db.execute("SELECT * FROM linkedin_einladungen")}


def test_einladungen_aus_dem_bestand():
    zeilen = [{k.lower(): v for k, v in e.items()} for e in (
        einladung("INCOMING", "ida-sommer", "12/23/25, 10:15 PM", "Hallo Robin,\n  bis bald!"),
        einladung("OUTGOING", "jonas-albrecht", "2026-11-03 09:00:00 UTC"),
        einladung("OUTGOING", "mehmet-yilmaz", "kein Datum"),
        einladung("SIDEWAYS", "unbekannt"),
        {**einladung("INCOMING", "ohne-profil"), "inviterprofileurl": ""})]
    assert al._einladungen(zeilen) == {"ida-sommer": ("person", "2025-12-23", "Hallo Robin, bis bald!"),
                                       "jonas-albrecht": ("ich", "2026-11-03", ""), "mehmet-yilmaz": ("ich", "", "")}


async def test_nachtragen_und_bleiben(li, server, speicher, konto):
    server.bestand["INVITATIONS"] = [[einladung("INCOMING", "ida-sommer", text="Hallo Robin"), einladung("OUTGOING", "jonas-albrecht")]]
    assert await lauf(li, speicher, konto) == ""
    erwartet = {"ida-sommer": ("person", "2025-12-23", "Hallo Robin"), "jonas-albrecht": ("ich", "2025-12-23", "")}
    assert gemerkt(speicher) == erwartet
    server.bestand["INVITATIONS"] = []  # LinkedIn hat sie nach rund sechs Monaten gelöscht
    assert await lauf(li, speicher, konto) == "" and gemerkt(speicher) == erwartet
    server.bestand["INVITATIONS"] = [[einladung("OUTGOING", "ida-sommer", "01/02/26, 08:00 AM", "andere Notiz")]]  # nie überschreiben
    assert await lauf(li, speicher, konto) == "" and gemerkt(speicher) == erwartet


async def test_ausfall_der_einladungen_stoert_den_rest_nicht(li, server, speicher, konto):
    server.bei[("INVITATIONS", 0)] = (200, json.dumps({"elements": "kaputt"}), {})
    assert await lauf(li, speicher, konto) == ""
    assert gemerkt(speicher) == {} and kontakte(speicher)


async def test_nur_lesen(li, server, speicher, konto):
    server.bestand["INVITATIONS"] = [[einladung("INCOMING", "ida-sommer")]]
    await lauf(li, speicher, konto)
    assert {a["methode"] for a in server.aufrufe} == {"GET"}


async def test_anzeige_an_der_person(li, server, speicher, konto):
    server.bestand["INVITATIONS"] = [[einladung("INCOMING", "ida-sommer", text="Hallo Robin")]]
    await lauf(li, speicher, konto)
    person = speicher.rohnachricht_aufnehmen(konto, {
        "kennung": "k1", "unterhaltung": {"kennung": "f1", "art": "direkt", "beteiligte": [{"art": "linkedin", "wert": "ida-sommer", "name": "Ida Sommer"}]},
        "zeit": "2026-06-02T10:00:00Z", "richtung": "eingehend", "von": {"art": "linkedin", "wert": "ida-sommer", "name": "Ida Sommer"}, "text": "Hi"})
    z = speicher.db.execute("SELECT person_id FROM kennungen WHERE wert = 'ida-sommer'").fetchone()[0]
    eintrag, = speicher.person(z)["linkedin"]
    assert eintrag["anfrage"] == {"richtung": "person", "am": "2025-12-23", "notiz": "Hallo Robin"}
    assert eintrag["verbunden_am"] == "2024-05-03"
