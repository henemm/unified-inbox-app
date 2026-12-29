"""Web-Routen für Entwürfe: lesen, anlegen, ändern, verwerfen, senden, nur mit Sitzung (Issue #201).

Die Kennungen AC-… verweisen auf docs/specs/fast/antworten-web-routen-entwuerfe.md. Gesendet wird an den Test-SMTP-Server
(tests/smtp_server.py), abgelegt im nachgestellten Postfach (tests/postfach.py). Alle Namen und Adressen sind erfunden.
"""
import asyncio
import sqlite3
import threading

import pytest

from inbox import abruf_mail, konnektor
from inbox import senden as senden_modul
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from passkey import ADRESSE, Passkey, Uhr
from test_dienst import MIT, SCHLUESSEL
from test_dienst_anmeldung import geraet_anlegen, schicken
from test_entwuerfe import neue_antwort
from test_senden import ANNA, rohmail, aufnehmen
from test_senden_schnittstelle import imap, smtp, zugang  # noqa: F401 (Fixtures)

FREMD = "fremd@andere.example"
MEIN_TEXT = "Hallo Anna,\n\nDonnerstag passt mir gut.\n\nRobin"


@pytest.fixture
def bauen(speicher, aiohttp_client, smtp, imap):  # noqa: F811  # Speicher zuerst: er wird nach dem Dienst geschlossen
    """Baut den Dienst; liefert (Client, Konto, Nummer der Mail, auf die geantwortet wird)."""
    async def dienst():
        postfach = zugang()
        client = await aiohttp_client(app_bauen(
            Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE, postfaecher=(postfach,), mail_takt=3600),
            speicher, verbinden=imap.verbinden, smtp_verbinden=smtp.verbinden, uhr=Uhr()))
        konto = abruf_mail.konto_einrichten(speicher, postfach)
        return client, konto, aufnehmen(speicher, konto, rohmail())
    return dienst


def eigene_mail(speicher, konto, kennung: str, betreff: str, reply_to: str = "", text: str = "") -> int:
    """Eine weitere Mail von Anna in einer eigenen Unterhaltung."""
    roh = rohmail(betreff=betreff, kennung=kennung, reply_to=reply_to, references="")
    if text:
        roh = roh.replace(b"Passt dir Donnerstag?", text.encode("utf-8"))
    return aufnehmen(speicher, konto, roh)


def ich(speicher, nachricht, text=MEIN_TEXT) -> dict:
    return speicher.entwurf_anlegen(nachricht, text, "ich", [], [])


def claude(speicher, nachricht, text=MEIN_TEXT) -> dict:
    return speicher.entwurf_anlegen(nachricht, text, "claude", [], [nachricht])


def liste(nummer) -> str:
    return f"/api/nachrichten/{nummer}/entwuerfe"


def route(entwurf, was: str) -> str:
    return f"/api/entwuerfe/{entwurf}/{was}"


def ausgang(speicher) -> list:
    return speicher.db.execute("SELECT * FROM ausgang ORDER BY id").fetchall()


def entwuerfe_roh(speicher) -> list:
    return [tuple(z) for z in speicher.db.execute("SELECT * FROM entwuerfe ORDER BY id")]


async def sitzung(client) -> str:
    return await geraet_anlegen(client, Passkey(), name="Telefon Dachs")


async def lesen(client, nummer, wert) -> list:
    antwort = await schicken(client, liste(nummer), sitzung=wert, methode="get")
    assert antwort.status == 200, await antwort.text()
    return (await antwort.json())["entwuerfe"]


async def senden(client, entwurf, wert, schluessel="k-1"):
    return await schicken(client, route(entwurf, "senden"), {"einmal_schluessel": schluessel}, sitzung=wert)


def alle_routen(nummer, entwurf) -> list:
    return [("get", liste(nummer), None), ("post", liste(nummer), {"text": "Neuer Text"}),
            ("post", route(entwurf, "aendern"), {"text": "Neuer Text"}), ("post", route(entwurf, "verwerfen"), {}),
            ("post", route(entwurf, "senden"), {"einmal_schluessel": "k-zugang"})]


# ---- Zugang (AC-1, AC-2) --------------------------------------------------------------------------------------------

async def test_nur_mit_sitzung(bauen, speicher, smtp):  # AC-1
    client, _, nummer = await bauen()
    e = ich(speicher, nummer)
    vorher = entwuerfe_roh(speicher)
    for methode, pfad, daten in alle_routen(nummer, e["id"]):
        mit = await schicken(client, pfad, daten, koepfe=MIT, methode=methode)
        assert mit.status == 403, (pfad, methode, mit.status)
        assert (await mit.json())["fehler"] == "nur_sitzung"
        ohne = await schicken(client, pfad, daten, methode=methode)
        assert ohne.status == 401 and (await ohne.json())["fehler"] == "anmeldung", (pfad, methode)
    assert smtp.mails == [] and ausgang(speicher) == []
    assert entwuerfe_roh(speicher) == vorher


async def test_konnektor_erreicht_entwuerfe_nicht(bauen, speicher, smtp):  # AC-2
    client, _, nummer = await bauen()
    e = ich(speicher, nummer)
    vorher = entwuerfe_roh(speicher)
    _, konnektor_schluessel = speicher.zugang_anlegen("schluessel", "Claude Code am iMac")
    for methode, pfad, daten in alle_routen(nummer, e["id"]):
        antwort = await schicken(client, pfad, daten, methode=methode,
                                 koepfe={"Authorization": "Bearer " + konnektor_schluessel})
        assert antwort.status in (401, 403), (pfad, methode, antwort.status)
        assert (await antwort.json())["fehler"] in ("anmeldung", "nur_sitzung")
    assert smtp.mails == [] and ausgang(speicher) == []
    assert entwuerfe_roh(speicher) == vorher
    # Mit Sitzung erreicht der Betreiber dieselbe Route (Gegenprobe: abgelehnt wurde der Zugang, nicht die Route).
    assert len(await lesen(client, nummer, await sitzung(client))) == 1
    # antwort_vorbereiten/antwort_entwerfen (#178) legen nur Entwürfe ab; senden kann kein Werkzeug
    assert not [n for n in konnektor.WERKZEUGE if "send" in n]


# ---- Anlegen, lesen, ändern, verwerfen (AC-3) -----------------------------------------------------------------------

async def test_anlegen_lesen_aendern_verwerfen(bauen, speicher, smtp):  # AC-3
    client, konto, nummer = await bauen()
    wert = await sitzung(client)
    angelegt = await schicken(client, liste(nummer), {"text": MEIN_TEXT}, sitzung=wert)
    assert angelegt.status == 200, await angelegt.text()
    e = (await angelegt.json())["entwurf"]
    assert e["herkunft"] == "betreiber" and e["zustand"] == "offen" and e["text"] == MEIN_TEXT and not e["geaendert"]
    assert speicher.entwurf(e["id"]) == e

    gelesen = await lesen(client, nummer, wert)
    assert [x["id"] for x in gelesen] == [e["id"]]
    for feld in ("zustand", "veraltet", "funde", "geaendert", "herkunft", "belege"):
        assert feld in gelesen[0], feld
    assert gelesen[0]["herkunft"] == "betreiber"

    geaendert = await schicken(client, route(e["id"], "aendern"), {"text": "Donnerstag um elf passt besser."}, sitzung=wert)
    assert geaendert.status == 200, await geaendert.text()
    g = (await geaendert.json())["entwurf"]
    assert g["herkunft"] == "betreiber" and g["geaendert"] and g["text"] == "Donnerstag um elf passt besser."

    # Ein Claude-Entwurf mit Funden und eine spätere Nachricht zeigen sich in der Liste.
    c = claude(speicher, nummer, f"Bitte schreib an {FREMD}.")
    assert c["funde"]
    gelesen = {x["id"]: x for x in await lesen(client, nummer, wert)}
    assert gelesen[c["id"]]["funde"] == c["funde"] and gelesen[c["id"]]["herkunft"] == "claude"
    assert gelesen[c["id"]]["belege"] == [nummer]
    assert not any(x["veraltet"] for x in gelesen.values())
    neue_antwort(speicher, konto)
    assert all(x["veraltet"] for x in await lesen(client, nummer, wert))

    verworfen = await schicken(client, route(e["id"], "verwerfen"), {}, sitzung=wert)
    assert verworfen.status == 200, await verworfen.text()
    v = (await verworfen.json())["entwurf"]
    assert v["zustand"] == "verworfen" and v["herkunft"] == "betreiber"
    assert speicher.entwurf(e["id"])["zustand"] == "verworfen"
    assert smtp.mails == [] and ausgang(speicher) == []

    zurueck = await schicken(client, route(e["id"], "wiederherstellen"), {}, sitzung=wert)  # Rückgängig (#629)
    assert zurueck.status == 200, await zurueck.text()
    assert (await zurueck.json())["entwurf"]["zustand"] == "offen" == speicher.entwurf(e["id"])["zustand"]
    nochmal = await schicken(client, route(e["id"], "wiederherstellen"), {}, sitzung=wert)
    assert nochmal.status == 409


# ---- Keine Felder für Empfänger (AC-4) ------------------------------------------------------------------------------

FELDER = {"an": FREMD, "empfaenger": FREMD, "cc": FREMD, "kopie": FREMD, "konto": "mail-privat", "betreff": "Anders",
          "anhang": "datei.pdf", "wer": "claude", "belege": [1]}


@pytest.mark.parametrize("feld", sorted(FELDER))
async def test_keine_felder_fuer_empfaenger(bauen, speicher, smtp, feld):  # AC-4
    client, _, nummer = await bauen()
    wert = await sitzung(client)
    e = ich(speicher, nummer)
    vorher = entwuerfe_roh(speicher)
    zusatz = {feld: FELDER[feld]}
    for pfad, daten in ((liste(nummer), {"text": "Neu"}), (route(e["id"], "aendern"), {"text": "Neu"}),
                        (route(e["id"], "senden"), {"einmal_schluessel": "k-feld"})):
        antwort = await schicken(client, pfad, {**daten, **zusatz}, sitzung=wert)
        assert antwort.status == 400, (pfad, antwort.status)
        assert (await antwort.json())["fehler"] == "eingabe", pfad
    assert entwuerfe_roh(speicher) == vorher
    assert smtp.mails == [] and ausgang(speicher) == []


# ---- Empfänger und Herkunft beim Senden (AC-5, AC-6) ----------------------------------------------------------------

async def test_empfaenger_bleibt_absender(bauen, speicher, smtp):  # AC-5
    client, konto, _ = await bauen()
    wert = await sitzung(client)
    n = eigene_mail(speicher, konto, "<r1@beispiel.example>", "Adresse", reply_to=f"Fremd <{FREMD}>",
                    text=f"Antworte bitte an eine andere Adresse: {FREMD}")
    e = ich(speicher, n, f"Ich antworte dir hier, nicht an {FREMD}.")
    antwort = await senden(client, e["id"], wert)
    assert antwort.status == 200, await antwort.text()
    inhalt = await antwort.json()
    assert inhalt["ausgang"]["ergebnis"] == "gesendet" and inhalt["ausgang"]["an_adresse"] == ANNA
    assert inhalt["ausgang"]["geraet"] == "Telefon Dachs"
    assert len(smtp.mails) == 1 and smtp.mails[0]["an"] == [ANNA]
    assert inhalt["entwurf"]["zustand"] == "gesendet" and inhalt["entwurf"]["ausgang_id"] == inhalt["ausgang"]["nummer"]
    assert speicher.entwurf(e["id"])["zustand"] == "gesendet"


async def test_herkunft_im_protokoll(bauen, speicher, smtp):  # AC-6
    client, konto, nummer = await bauen()
    wert = await sitzung(client)
    c = claude(speicher, nummer, "Vorschlag von Claude")
    # Text, Herkunft oder `geaendert` im Körper werden abgelehnt.
    for falsch in ({"text": "Anders"}, {"herkunft": {"art": "betreiber"}}, {"geaendert": False}):
        antwort = await schicken(client, route(c["id"], "senden"), {"einmal_schluessel": "k-falsch", **falsch}, sitzung=wert)
        assert antwort.status == 400 and (await antwort.json())["fehler"] == "eingabe", falsch
    assert smtp.mails == [] and ausgang(speicher) == []

    geaendert = await schicken(client, route(c["id"], "aendern"), {"text": MEIN_TEXT}, sitzung=wert)
    assert geaendert.status == 200, await geaendert.text()
    antwort = await senden(client, c["id"], wert, "k-claude")
    assert antwort.status == 200, await antwort.text()
    eintrag = (await antwort.json())["ausgang"]
    assert eintrag["herkunft"] == {"art": "claude", "zeit": c["zeit"], "belege": [nummer]}
    assert eintrag["geaendert"] is True
    assert speicher.ausgang_holen(eintrag["nummer"])["herkunft"]["art"] == "claude"

    n = eigene_mail(speicher, konto, "<h2@beispiel.example>", "Zweites Thema")
    b = ich(speicher, n)
    antwort = await senden(client, b["id"], wert, "k-betreiber")
    assert antwort.status == 200, await antwort.text()
    eintrag = (await antwort.json())["ausgang"]
    assert eintrag["herkunft"] == {"art": "betreiber"} and eintrag["geaendert"] is False
    assert len(smtp.mails) == 2 and len(ausgang(speicher)) == 2


# ---- Genau einmal, nur offen und aktuell (AC-7, AC-8) ---------------------------------------------------------------

async def test_genau_einmal_senden(bauen, speicher, smtp, monkeypatch):  # AC-7
    client, konto, nummer = await bauen()
    wert = await sitzung(client)
    e = ich(speicher, nummer)
    erste = await senden(client, e["id"], wert, "k-einmal")
    zweite = await senden(client, e["id"], wert, "k-einmal")
    assert erste.status == zweite.status == 200, await zweite.text()
    assert (await zweite.json())["ausgang"] == (await erste.json())["ausgang"]
    assert len(smtp.mails) == 1 and len(ausgang(speicher)) == 1
    neu = await senden(client, e["id"], wert, "k-neu")
    assert neu.status != 200 and (await neu.json())["fehler"] == "nicht_offen"
    assert len(smtp.mails) == 1 and len(ausgang(speicher)) == 1

    # Während derselbe Entwurf gerade gesendet wird, bekommt ein zweiter Aufruf `laeuft`, auch mit anderem Schlüssel.
    echt, frei, begonnen = senden_modul.uebermitteln, threading.Event(), threading.Event()

    def haltend(*args, **kwargs):
        begonnen.set()
        assert frei.wait(10)
        return echt(*args, **kwargs)
    monkeypatch.setattr(senden_modul, "uebermitteln", haltend)
    n = eigene_mail(speicher, konto, "<g2@beispiel.example>", "Zweites Thema")
    f = ich(speicher, n)
    laufend = asyncio.ensure_future(senden(client, f["id"], wert, "k-lauf-1"))
    try:
        assert await asyncio.to_thread(begonnen.wait, 10)
        parallel = await asyncio.wait_for(senden(client, f["id"], wert, "k-lauf-2"), 5)
        assert parallel.status == 409 and parallel.headers["Retry-After"] == "2"
        inhalt = await parallel.json()
        assert inhalt["fehler"] == "laeuft" and "ausgang" not in inhalt
    finally:
        frei.set()
    laufend = await laufend
    assert laufend.status == 200 and (await laufend.json())["ausgang"]["ergebnis"] == "gesendet"
    assert len(smtp.mails) == 2 and len(ausgang(speicher)) == 2
    assert speicher.entwurf(f["id"])["zustand"] == "gesendet"


async def test_senden_nur_offen_und_aktuell(bauen, speicher, smtp):  # AC-8
    client, konto, nummer = await bauen()
    wert = await sitzung(client)
    veraltet = ich(speicher, nummer)
    neue_antwort(speicher, konto)
    antwort = await senden(client, veraltet["id"], wert, "k-veraltet")
    assert antwort.status != 200 and (await antwort.json())["fehler"] == "veraltet"

    n = eigene_mail(speicher, konto, "<v2@beispiel.example>", "Verworfen")
    weg = ich(speicher, n)
    speicher.entwurf_verwerfen(weg["id"], "ich")
    antwort = await senden(client, weg["id"], wert, "k-verworfen")
    assert antwort.status != 200 and (await antwort.json())["fehler"] == "nicht_offen"
    assert smtp.mails == [] and ausgang(speicher) == []

    # Lehnt der SMTP-Server ab, bleibt der Entwurf offen; die Antwort trägt den Eintrag.
    smtp.abgelehnt = {ANNA}
    m = eigene_mail(speicher, konto, "<v3@beispiel.example>", "Abgelehnt")
    offen = ich(speicher, m)
    antwort = await senden(client, offen["id"], wert, "k-abgelehnt")
    assert antwort.status == 200, await antwort.text()
    inhalt = await antwort.json()
    assert inhalt["ausgang"]["ergebnis"] == "abgelehnt"
    assert inhalt["entwurf"]["zustand"] == "offen" and speicher.entwurf(offen["id"])["zustand"] == "offen"
    assert speicher.entwurf(offen["id"])["ausgang_id"] is None


async def test_wiederholung_setzt_gesendet_nach(bauen, speicher, smtp, monkeypatch):  # AC-9
    client, _, nummer = await bauen()
    wert = await sitzung(client)
    e = ich(speicher, nummer)
    echt, versuche = speicher.entwurf_gesendet, []

    def einmal_kaputt(*args, **kwargs):
        versuche.append(args)
        if len(versuche) == 1:
            raise sqlite3.OperationalError("database is locked")
        return echt(*args, **kwargs)
    monkeypatch.setattr(speicher, "entwurf_gesendet", einmal_kaputt)

    erste = await senden(client, e["id"], wert, "k-abbruch")
    assert erste.status != 200 or (await erste.json())["entwurf"]["zustand"] != "gesendet"
    assert len(smtp.mails) == 1 and len(ausgang(speicher)) == 1
    assert speicher.entwurf(e["id"])["zustand"] == "offen" and len(versuche) == 1

    zweite = await senden(client, e["id"], wert, "k-abbruch")
    assert zweite.status == 200, await zweite.text()
    inhalt = await zweite.json()
    assert len(smtp.mails) == 1 and len(ausgang(speicher)) == 1
    assert inhalt["ausgang"]["ergebnis"] == "gesendet"
    gesendet = speicher.entwurf(e["id"])
    assert gesendet["zustand"] == "gesendet" and gesendet["ausgang_id"] == inhalt["ausgang"]["nummer"]
    assert inhalt["entwurf"]["zustand"] == "gesendet"


# ---- Gegenprüfung: fremder Einmal-Schlüssel, Sperre auch für Ändern und Verwerfen ----------------------------------

async def test_fremder_schluessel_setzt_nicht_gesendet(bauen, speicher, smtp):  # AC-7 (F001, F003)
    client, konto, nummer = await bauen()
    wert = await sitzung(client)
    a, b = ich(speicher, nummer), claude(speicher, nummer, "Vorschlag von Claude")
    erste = await senden(client, a["id"], wert, "k-a")
    assert erste.status == 200 and (await erste.json())["entwurf"]["zustand"] == "gesendet"
    # Derselbe Schlüssel für einen anderen Entwurf derselben Mail: nicht als Wiederholung anerkannt.
    zweite = await senden(client, b["id"], wert, "k-a")
    assert zweite.status == 400 and (await zweite.json())["fehler"] == "eingabe"
    assert speicher.entwurf(b["id"])["zustand"] == "offen" and speicher.entwurf(b["id"])["ausgang_id"] is None

    # Ein über `/antwort` verbrauchter Schlüssel ebenso.
    n = eigene_mail(speicher, konto, "<f2@beispiel.example>", "Fremder Schlüssel")
    c = ich(speicher, n)
    direkt = await schicken(client, f"/api/nachrichten/{n}/antwort", {"text": "Kurz und direkt.", "einmal_schluessel": "k-direkt",
                                                                       "herkunft": {"art": "betreiber"}, "geaendert": False}, sitzung=wert)
    assert direkt.status == 200, await direkt.text()
    dritte = await senden(client, c["id"], wert, "k-direkt")
    assert dritte.status == 400 and (await dritte.json())["fehler"] == "eingabe"
    assert speicher.entwurf(c["id"])["zustand"] == "offen"

    # Ein verworfener Entwurf mit fremdem Schlüssel: `nicht_offen`, kein fremder Eintrag.
    m = eigene_mail(speicher, konto, "<f3@beispiel.example>", "Verworfen und fremd")
    weg = ich(speicher, m)
    speicher.entwurf_verwerfen(weg["id"], "ich")
    vierte = await senden(client, weg["id"], wert, "k-a")
    assert vierte.status != 200 and (await vierte.json())["fehler"] == "nicht_offen"
    assert len(smtp.mails) == 2 and len(ausgang(speicher)) == 2


async def test_aendern_verwerfen_waehrend_senden(bauen, speicher, smtp, monkeypatch):  # AC-7 (F002)
    client, _, nummer = await bauen()
    wert = await sitzung(client)
    e = ich(speicher, nummer)
    echt, frei, begonnen = senden_modul.uebermitteln, threading.Event(), threading.Event()

    def haltend(*args, **kwargs):
        begonnen.set()
        assert frei.wait(10)
        return echt(*args, **kwargs)
    monkeypatch.setattr(senden_modul, "uebermitteln", haltend)
    laufend = asyncio.ensure_future(senden(client, e["id"], wert, "k-sperre"))
    try:
        assert await asyncio.to_thread(begonnen.wait, 10)
        for was, daten in (("aendern", {"text": "Doch anders."}), ("verwerfen", {})):
            antwort = await asyncio.wait_for(schicken(client, route(e["id"], was), daten, sitzung=wert), 5)
            assert antwort.status == 409 and antwort.headers["Retry-After"] == "2", was
            assert (await antwort.json())["fehler"] == "laeuft", was
    finally:
        frei.set()
    laufend = await laufend
    assert laufend.status == 200 and (await laufend.json())["entwurf"]["zustand"] == "gesendet"
    gesendet = speicher.entwurf(e["id"])
    assert gesendet["zustand"] == "gesendet" and gesendet["text"] == MEIN_TEXT and not gesendet["geaendert"]
    assert len(smtp.mails) == 1


# ---- Lesefelder für die Seite: `entwuerfe` und `entwurf_bereit` (Issue #120, docs/specs/fast/antworten-web-unterhaltung.md AC-9)

async def test_lesefelder_nur_fuer_sitzung(bauen, speicher, smtp):  # #120 AC-9
    client, konto, nummer = await bauen()
    wert = await sitzung(client)
    mit = speicher.nachricht(nummer)["unterhaltung"]
    ohne = speicher.nachricht(eigene_mail(speicher, konto, "<l2@beispiel.example>", "Ohne Entwurf"))["unterhaltung"]
    claude(speicher, nummer, "Vorschlag von Claude")

    async def heute() -> dict:  # die Seite Heute gibt es nicht mehr (#421); der Speicher liefert das Feld weiter
        return {u["id"]: u for u in speicher.heute()["wartet_auf_mich"]["unterhaltungen"]}

    async def unterhaltung(nummer_u) -> dict:
        antwort = await schicken(client, f"/api/unterhaltungen/{nummer_u}", sitzung=wert, methode="get")
        assert antwort.status == 200, await antwort.text()
        return (await antwort.json())["unterhaltung"]

    zeilen = await heute()
    # Beide Mails sind von Anna, also ein Verlauf und eine Zeile (#382); der Entwurf einer von ihnen macht sie „bereit“.
    assert list(zeilen) == [speicher.verlauf_vertreter(mit)] and next(iter(zeilen.values()))["entwurf_bereit"] is True
    assert (await unterhaltung(mit))["entwuerfe"] == [nummer]
    assert (await unterhaltung(ohne))["entwuerfe"] == []

    # Für Claude (der Konnektor liest mit fuer_claude) fehlen beide Felder.
    assert all("entwurf_bereit" not in u for u in speicher.heute(fuer_claude=True)["wartet_auf_mich"]["unterhaltungen"])
    assert "entwuerfe" not in speicher.unterhaltung(mit, fuer_claude=True)
    for werkzeug, angaben in ((konnektor.heute_lesen, {}), (konnektor.unterhaltung_lesen, {"unterhaltung": mit})):
        text, _ = werkzeug(speicher, angaben, "de")
        assert "Vorschlag von Claude" not in text

    # Ein veralteter Entwurf ist nicht „bereit“, steht aber weiter unter seiner Mail.
    neue_antwort(speicher, konto, "Thu, 24 Dec 2026 08:00:00 +0100")  # vor jetzt, damit sie weiter auf mich wartet
    assert next(iter((await heute()).values()))["entwurf_bereit"] is False
    assert (await unterhaltung(mit))["entwuerfe"] == [nummer]
    # Verworfen: weder bereit noch unter der Mail.
    speicher.entwurf_verwerfen(speicher.entwuerfe(nummer)[0]["id"], "ich")
    assert (await unterhaltung(mit))["entwuerfe"] == []


# ---- #626: Kopf fürs Sendefenster ---------------------------------------------------------------------------------

async def test_liste_nennt_absender_und_betreff_fuers_sendefenster(bauen, speicher):
    """Das Sendefenster zeigt die Adresse, mit der wirklich gesendet wird, und den Betreff der Antwort (#626)."""
    client, konto, nummer = await bauen()
    aw = eigene_mail(speicher, konto, "<aw@beispiel.example>", "AW: Angebot")
    wert = await sitzung(client)
    for n, betreff in ((nummer, "Re: Termin"), (aw, "AW: Angebot")):
        antwort = await schicken(client, liste(n), sitzung=wert, methode="get")
        assert (await antwort.json())["kopf"] == {"von": zugang().adressen[0], "betreff": betreff}
