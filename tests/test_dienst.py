"""Die Schnittstelle: Gesundheit, Zugang, Lesen der Beispieldaten, Fehler in zwei Sprachen. Alle Daten sind erfunden."""
import asyncio
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

import beispiel
from inbox import einstellungen as einstellungen_modul
from inbox import texte
from inbox.dienst import app_bauen, schluessel_passt
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler
from inbox.speicher import Speicher

SCHLUESSEL = "nur-fuer-tests-erfunden-0123456789abcdef"
MIT = {"Authorization": "Bearer " + SCHLUESSEL}
WURZEL = Path(__file__).resolve().parent.parent
PFADE = ("/api/stand", "/api/konten", "/api/unterhaltungen", "/api/unterhaltungen/1", "/api/unterhaltungen/1/nachrichten",
         "/api/suche?q=lindenhof", "/api/personen", "/api/gruppen", "/api/termine", "/api/personen/1", "/api/personen/1/verlauf",
         "/api/merkmale", "/api/vorschlaege", "/api/offen/wartet-auf-mich", "/api/offen/ich-warte", "/api/unterhaltungen?person=1", "/api/heute", "/api/vorrat?stand=1")


@pytest.fixture
async def dienst(aiohttp_client, monat):
    speicher, _ = monat
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), speicher))


async def lesen(dienst, pfad, status=200, **koepfe):
    antwort = await dienst.get(pfad, headers={**MIT, **koepfe})
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


# ---- Gesundheit und Zugang (AC-01 bis AC-03) -----------------------------------------------------------------------

async def test_gesundheit_ist_offen_und_verraet_nichts(dienst):
    antwort = await dienst.get("/api/gesundheit")
    assert antwort.status == 200 and await antwort.json() == {"ok": True}
    assert antwort.headers["Cache-Control"] == "no-store" and antwort.headers["X-Content-Type-Options"] == "nosniff"
    koepfe = json.dumps(dict(antwort.headers)).lower()
    assert "inbox" not in koepfe and "aiohttp" not in koepfe and "python" not in koepfe  # auch nicht, womit er gebaut ist
    assert (await dienst.post("/api/gesundheit")).status == 401  # offen ist nur das Lesen


async def test_ohne_schluessel_ist_die_antwort_auf_alles_dieselbe(dienst):
    erwartet = {"fehler": "anmeldung", "meldung": texte.text("de", "fehler.anmeldung")}
    koerper = set()
    for pfad in PFADE + ("/index.html", "/api", "/api/gibt-es-nicht", "/api/unterhaltungen/99999", "/api/unterhaltungen/x", "/mcp", "/.env"):
        for koepfe in ({}, {"Authorization": "Bearer falsch"}, {"Authorization": SCHLUESSEL}, {"Authorization": "Bearer " + SCHLUESSEL + "x"},
                       {"Authorization": "bearer " + SCHLUESSEL}, {"Authorization": "Bearer "}, {"X-Inbox-Schluessel": SCHLUESSEL}):
            antwort = await dienst.get(pfad, headers=koepfe)
            assert antwort.status == 401, (pfad, koepfe)
            assert await antwort.json() == erwartet
            assert antwort.headers["Cache-Control"] == "no-store"
            koerper.add(await antwort.read())
    assert len(koerper) == 1
    for methode in ("post", "put", "patch", "delete"):
        assert (await getattr(dienst, methode)("/api/konten")).status == 401
    assert (await dienst.get("/api/konten?schluessel=" + SCHLUESSEL)).status == 401  # nie in der Adresse


async def test_ohne_eingestellten_schluessel_bleibt_alles_zu(aiohttp_client, monat):
    speicher, _ = monat
    zu = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:"), speicher))
    assert (await zu.get("/api/gesundheit")).status == 200
    for pfad in PFADE:
        for koepfe in ({}, {"Authorization": "Bearer "}, {"Authorization": "Bearer"}, {"Authorization": ""}, MIT):
            assert (await zu.get(pfad, headers=koepfe)).status == 401, (pfad, koepfe)


def test_schluessel_passt_nur_genau_und_nie_ohne_schluessel():
    assert schluessel_passt(SCHLUESSEL, "Bearer " + SCHLUESSEL) is True
    for kopf in ("", "Bearer", "Bearer ", SCHLUESSEL, "bearer " + SCHLUESSEL, "Bearer " + SCHLUESSEL + " ", "Bearer  " + SCHLUESSEL,
                 "Bearer " + SCHLUESSEL[:-1], "Bearer \udcff\udcfe", "Bearer " + SCHLUESSEL + "\udcff", "Bearer ä"):
        assert schluessel_passt(SCHLUESSEL, kopf) is False, kopf
        assert schluessel_passt("", kopf) is False, kopf  # ohne eingestellten Schlüssel passt auch der leere nicht


async def roh_fragen(dienst, zeilen: bytes) -> tuple[int, dict]:
    """Eine Anfrage Byte für Byte, für alles, was ein gewöhnliches Programm gar nicht erst senden würde."""
    leser, schreiber = await asyncio.open_connection(dienst.server.host, dienst.server.port)
    schreiber.write(zeilen + b"Host: inbox.example\r\nConnection: close\r\n\r\n")
    await schreiber.drain()
    antwort = await asyncio.wait_for(leser.read(), 5)
    schreiber.close()
    kopf, _, koerper = antwort.partition(b"\r\n\r\n")
    return int(kopf.split()[1]), json.loads(koerper)


async def test_auch_seltsame_anfragen_bekommen_ohne_schluessel_dieselbe_antwort(dienst):
    # AC-02, Befund der Prüfung: Ein Kopf mit Bytes, die kein Text sind, ließ den Vergleich abstürzen (500); auf den Kopf
    # `Expect` antwortete die Bibliothek schon vor der Prüfung des Zugangs (417).
    erwartet = (401, {"fehler": "anmeldung", "meldung": texte.text("de", "fehler.anmeldung")})
    for zeilen in (b"GET /api/konten HTTP/1.1\r\nAuthorization: Bearer \xff\xfe\r\n",
                   b"GET /api/konten HTTP/1.1\r\nAuthorization: Bearer " + SCHLUESSEL.encode() + b"\xff\r\n",
                   b"GET /api/konten HTTP/1.1\r\nExpect: quatsch\r\n",
                   b"GET /api/gibt-es-nicht HTTP/1.1\r\nExpect: 100-continue\r\n",
                   b"GET /api/gibt-es-nicht HTTP/1.1\r\nExpect: quatsch\r\n",
                   b"DELETE /api/konten HTTP/1.1\r\nExpect: quatsch\r\n",
                   b"POST /api/gesundheit HTTP/1.1\r\nExpect: quatsch\r\nContent-Length: 0\r\n",
                   b"GET /api/konten HTTP/1.1\r\nAccept-Language: \xff\xfe\r\n"):
        assert await roh_fragen(dienst, zeilen) == erwartet, zeilen
    mit = b"Authorization: Bearer " + SCHLUESSEL.encode() + b"\r\n"
    status, daten = await roh_fragen(dienst, b"GET /api/konten HTTP/1.1\r\nExpect: quatsch\r\n" + mit)
    assert status == 200 and len(daten["konten"]) == len(beispiel.KONTEN)
    assert (await roh_fragen(dienst, b"GET /api/gesundheit HTTP/1.1\r\nExpect: quatsch\r\n")) == (200, {"ok": True})
    unbekannt = (404, {"fehler": "unbekannt", "meldung": texte.text("de", "fehler.unbekannt")})
    for zeile in (b"GET /api/gibt-es-nicht HTTP/1.1\r\n", b"DELETE /api/konten HTTP/1.1\r\n", b"POST /api/gesundheit HTTP/1.1\r\nContent-Length: 0\r\n"):
        assert await roh_fragen(dienst, zeile + b"Expect: quatsch\r\n" + mit) == unbekannt, zeile


async def test_unerwarteter_fehler_verraet_nichts(dienst, monat, monkeypatch, caplog):
    # Geht im Dienst etwas schief, gibt es eine feste Antwort; ins Protokoll kommt die Art des Fehlers, nie sein Text.
    speicher, _ = monat

    def kaputt(*a, **k):
        raise RuntimeError("Dachstuhl: Inhalt einer Nachricht, " + SCHLUESSEL)

    monkeypatch.setattr(speicher, "suche", kaputt)
    with caplog.at_level("DEBUG"):
        antwort = await dienst.get("/api/suche?q=dachstuhl", headers={**MIT, "Accept-Language": "en"})
        assert antwort.status == 500 and await antwort.json() == {"fehler": "intern", "meldung": texte.text("en", "fehler.intern")}
        assert antwort.headers["Cache-Control"] == "no-store"
        ohne = await dienst.get("/api/suche?q=dachstuhl")
        assert ohne.status == 401  # der Zugang wird weiter zuerst geprüft
    # Das Zugriffslog schreibt nur der Testaufbau; im Betrieb ist es abgeschaltet (siehe Test des Starts).
    protokoll = "\n".join(f"{e.name} {e.getMessage()} {e.exc_text or ''}" for e in caplog.records if e.name != "aiohttp.access")
    assert "inbox.dienst" in protokoll and "RuntimeError" in protokoll
    assert "achstuhl" not in protokoll and SCHLUESSEL not in protokoll and "Traceback" not in protokoll


def test_einstellungen_aus_der_umgebung():
    # AC-07 und die Vorgaben
    vorgabe = einstellungen_modul.laden({})
    assert vorgabe == Einstellungen() and (vorgabe.host, vorgabe.schluessel, vorgabe.landesvorwahl) == ("127.0.0.1", "", "49")
    e = einstellungen_modul.laden({"INBOX_DATEN": "/srv/inbox/daten/inbox.sqlite", "INBOX_HOST": "127.0.0.1", "INBOX_PORT": "9001",
                                   "INBOX_ADRESSE": "https://inbox.example.org/", "INBOX_SCHLUESSEL": SCHLUESSEL, "INBOX_LANDESVORWAHL": "43",
                                   "INBOX_ANTWORTFRIST_STUNDEN": "48", "INBOX_OFFEN_TAGE": "30",
                                   "ANDERES_PORT": "1"})
    assert e == Einstellungen(daten="/srv/inbox/daten/inbox.sqlite", host="127.0.0.1", port=9001, adresse="https://inbox.example.org",
                              schluessel=SCHLUESSEL, landesvorwahl="43", antwortfrist_stunden=48, offen_tage=30)
    for umgebung, code in (({"INBOX_SCHLUESSEL": "kurz"}, "schluessel_kurz"), ({"INBOX_SCHLUESSEL": "x" * 31}, "schluessel_kurz"),
                           ({"INBOX_PORT": "achtzig"}, "port"), ({"INBOX_PORT": "0"}, "port"), ({"INBOX_PORT": "65536"}, "port"),
                           ({"INBOX_PORT": "-1"}, "port"), ({"INBOX_PORT": "٨٠"}, "port"), ({"INBOX_LANDESVORWAHL": "+49"}, "landesvorwahl"),
                           ({"INBOX_LANDESVORWAHL": "049"}, "landesvorwahl"), ({"INBOX_ANTWORTFRIST_STUNDEN": "0"}, "antwortfrist"),
                           ({"INBOX_ANTWORTFRIST_STUNDEN": "bald"}, "antwortfrist"), ({"INBOX_OFFEN_TAGE": "-3"}, "offen_tage"),
                           ({"INBOX_OFFEN_TAGE": "99999"}, "offen_tage")):
        with pytest.raises(Fehler, match=f"^{code}$"):
            einstellungen_modul.laden(umgebung)
    assert einstellungen_modul.laden({"INBOX_SCHLUESSEL": "x" * 32}).schluessel == "x" * 32


def test_vorlage_der_einstellungen_nennt_jede_einstellung_und_keinen_echten_wert():
    vorlage = (WURZEL / "betrieb" / "einstellungen.beispiel").read_text(encoding="utf-8")
    zeilen = dict(z.split("=", 1) for z in vorlage.splitlines() if z and not z.startswith("#"))
    quelltext = (WURZEL / "inbox" / "einstellungen.py").read_text(encoding="utf-8")
    import re
    assert set(zeilen) == set(re.findall(r'"(INBOX_[A-Z_]+)"', quelltext)) >= {"INBOX_DATEN", "INBOX_HOST", "INBOX_PORT", "INBOX_ADRESSE"}
    assert zeilen["INBOX_SCHLUESSEL"] == "" and zeilen["INBOX_ADRESSE"].endswith(".example.org")
    geladen = einstellungen_modul.laden(zeilen)  # die Vorlage lässt sich laden, wie sie ist
    assert geladen.port == Einstellungen().port and geladen.schluessel == "" and geladen.postfaecher == ()
    # Die Angaben je Postfach stehen als Beispiel in Kommentaren (ein Postfach gibt es in der Vorlage nicht).
    beispiele = dict(z[2:].split("=", 1) for z in vorlage.splitlines() if z.startswith("# INBOX_"))
    assert set(beispiele) == {"INBOX_POSTFACH_MAIL_PRIVAT_" + angabe for angabe in einstellungen_modul.POSTFACH_ANGABEN} | {
        "INBOX_KALENDER_KAL_PRIVAT_" + angabe for angabe in einstellungen_modul.KALENDER_ANGABEN}
    assert beispiele["INBOX_POSTFACH_MAIL_PRIVAT_HOST"].endswith(".example.org") and beispiele["INBOX_POSTFACH_MAIL_PRIVAT_PASSWORT"].startswith("<")
    # Auch mit dem Beispiel-Postfach lässt sich die Vorlage laden.
    postfach, = einstellungen_modul.laden({**zeilen, **beispiele, "INBOX_POSTFAECHER": "mail-privat"}).postfaecher
    assert (postfach.kurzname, postfach.port, postfach.adressen, postfach.bezeichnung) == ("mail-privat", 993, ("ich@example.org",), "Mail privat")
    kalender, = einstellungen_modul.laden({**zeilen, **beispiele, "INBOX_KALENDER": "kal-privat"}).kalender
    assert (kalender.kurzname, kalender.art, kalender.zeitzone) == ("kal-privat", "caldav", "Europe/Berlin")


# ---- Lesen der Beispieldaten (AC-04) -------------------------------------------------------------------------------

async def test_schnittstelle_liefert_den_beispielmonat(dienst, monat):
    speicher, nummern = monat
    assert (await lesen(dienst, "/api/stand")) == {"stand": speicher.stand()}
    konten = (await lesen(dienst, "/api/konten"))["konten"]
    assert [k["kurzname"] for k in konten] == [k[1] for k in beispiel.KONTEN] and konten == speicher.konten()
    assert (await lesen(dienst, "/api/personen"))["personen"] == speicher.personen()
    assert (await lesen(dienst, "/api/gruppen"))["gruppen"] == speicher.gruppen()
    termine = (await lesen(dienst, "/api/termine"))["termine"]
    assert termine == speicher.termine() and len(termine) == 6
    woche = (await lesen(dienst, "/api/termine?von=2026-11-09&bis=2026-11-15"))["termine"]
    assert [t["titel"] for t in woche] == ["Kontrolle in der Zahnarztpraxis am Park", "Baubesprechung Lindenhof"]


async def test_heute_liefert_dasselbe_wie_der_speicher(dienst, monat):
    """AC-5: Anmeldung wie bei den übrigen Wegen (PFADE oben), keine Parameter, gleiche Angaben wie Speicher.heute."""
    speicher, _ = monat
    antwort = await lesen(dienst, "/api/heute")
    assert antwort == speicher.heute() and set(antwort) == {"tag", "morgen", "zeitzone", "wartet_auf_mich", "ich_warte", "zusagen", "termine", "quellen", "meldungen"}
    assert antwort["zeitzone"] == "Europe/Berlin"


async def test_heute_alle_hebt_die_grenze_einer_liste_auf(dienst, monat):
    """#91 AC-11: `alle=ich_warte` bzw. `alle=zusagen` wie Speicher.heute(alle=…)."""
    speicher, _ = monat
    for name in ("ich_warte", "zusagen"):
        assert await lesen(dienst, "/api/heute?alle=" + name) == speicher.heute(alle=name)


def test_einstellung_zeitzone_aus_der_umgebung():
    """AC-8: INBOX_ZEITZONE, Vorgabe Europe/Berlin; eine ungültige verhindert den Start."""
    assert Einstellungen().zeitzone == "Europe/Berlin" and einstellungen_modul.laden({}).zeitzone == "Europe/Berlin"
    assert einstellungen_modul.laden({"INBOX_ZEITZONE": "Europe/Vienna"}).zeitzone == "Europe/Vienna"
    for falsch in ("Nowhere/Land", "mitte", "../etc/passwd"):
        with pytest.raises(Fehler, match="^zeitzone$"):
            einstellungen_modul.laden({"INBOX_ZEITZONE": falsch})


async def test_unterhaltungen_und_nachrichten_in_abschnitten(dienst, monat):
    speicher, nummern = monat
    alle = speicher.unterhaltungen(anzahl=200)["unterhaltungen"]
    gesammelt, pfad = [], "/api/unterhaltungen?anzahl=7"
    while True:
        abschnitt = await lesen(dienst, pfad)
        gesammelt += abschnitt["unterhaltungen"]
        if abschnitt["weiter"] is None:
            break
        pfad = "/api/unterhaltungen?anzahl=7&vor=" + abschnitt["weiter"]
    assert gesammelt == alle
    assert (await lesen(dienst, "/api/unterhaltungen"))["unterhaltungen"] == speicher.unterhaltungen()["unterhaltungen"]
    signal = await lesen(dienst, "/api/unterhaltungen?kanal=signal&art=direkt")
    assert [u["konto"]["kanal"] for u in signal["unterhaltungen"]] == ["signal", "signal"]
    buero = await lesen(dienst, f"/api/unterhaltungen?konto={nummern['konten']['mail-arbeit']}&anzahl=200")
    assert buero["unterhaltungen"] and all(u["konto"]["bezeichnung"] == "Mail Büro" for u in buero["unterhaltungen"])
    # Eine Unterhaltung mit ihren Nachrichten, auch die aus dem Konto „Nicht für Claude“: Die Web-Schnittstelle zeigt alles.
    (faden,) = [u for u in alle if u["titel"] == "Angebot Dachstuhl Lindenhof"]
    assert (await lesen(dienst, f"/api/unterhaltungen/{faden['id']}"))["unterhaltung"] == {**faden, "eintraege": [], "entwuerfe": []}  # + Einträge von Claude (#82), Entwürfe (#120)
    juengste = await lesen(dienst, f"/api/unterhaltungen/{faden['id']}/nachrichten?anzahl=2")
    assert [n["richtung"] for n in juengste["nachrichten"]] == ["ausgehend", "eingehend"]
    aeltere = await lesen(dienst, f"/api/unterhaltungen/{faden['id']}/nachrichten?anzahl=2&vor={juengste['weiter']}")
    assert [n["betreff"] for n in aeltere["nachrichten"]] == ["Angebot Dachstuhl Lindenhof"] and aeltere["weiter"] is None
    assert aeltere["nachrichten"][0]["anhaenge"][0]["name"] == "Angebot-Lindenhof.pdf"
    (beirat,) = [u for u in alle if u["konto"]["bezeichnung"] == "Mail Beirat"]
    assert len((await lesen(dienst, f"/api/unterhaltungen/{beirat['id']}/nachrichten"))["nachrichten"]) == 2


async def test_personen_ueber_die_schnittstelle(dienst, monat):
    # Paket 3, AC-23: nur lesend; was die Schnittstelle liefert, ist genau, was der Speicher liefert.
    speicher, nummern = monat
    jonas = nummern["personen"]["Jonas Albrecht"]
    speicher.person_aendern(jonas, {"merkmale": ["Handwerk"], "notiz": "Zimmerer"})
    assert (await lesen(dienst, f"/api/personen/{jonas}"))["person"] == speicher.person(jonas)
    assert (await lesen(dienst, f"/api/personen/{jonas}/verlauf?anzahl=1")) == speicher.verlauf(jonas, anzahl=1)
    assert (await lesen(dienst, "/api/personen?merkmal=Handwerk"))["personen"] == speicher.personen(merkmal="Handwerk")
    assert (await lesen(dienst, "/api/merkmale"))["merkmale"] == [{"merkmal": "Handwerk", "anzahl": 1}]
    geschichte = await lesen(dienst, f"/api/unterhaltungen?person={jonas}&anzahl=2")
    assert geschichte == speicher.unterhaltungen(person=jonas, anzahl=2) and len(geschichte["unterhaltungen"]) == 2
    assert (await lesen(dienst, "/api/vorschlaege"))["vorschlaege"] == speicher.vorschlaege(nur_beurteilte=True)
    for v in speicher.vorschlaege(fuer_claude=True):  # #388: der Betreiber sieht erst, was Claude beurteilt hat und im Zweifel ist
        speicher.vorschlag_beurteilen(v["id"], "zweifel", "Es fehlt ein Beleg.", [])
    vorschlaege = (await lesen(dienst, "/api/vorschlaege"))["vorschlaege"]
    assert vorschlaege == speicher.vorschlaege(nur_beurteilte=True) and {v["grund"] for v in vorschlaege} == {"gleicher_name", "signatur"}
    assert (await lesen(dienst, f"/api/vorschlaege?stand=verworfen&person={jonas}"))["vorschlaege"] == []
    for pfad in ("/api/offen/wartet-auf-mich", "/api/offen/ich-warte", f"/api/offen/ich-warte?person={jonas}&anzahl=5"):
        antwort = await lesen(dienst, pfad)
        assert set(antwort) == {"unterhaltungen", "weiter"}
    assert (await lesen(dienst, "/api/offen/wartet-auf-mich")) == speicher.wartet_auf_mich()
    # Die Web-Schnittstelle zeigt auch die Person mit „Nicht für Claude“.
    assert (await lesen(dienst, f"/api/personen/{nummern['personen']['Dr. Helene Voss']}"))["person"]["nicht_fuer_claude"] is True
    for pfad, status, code in (("/api/personen/99999", 404, "unbekannt"), ("/api/personen/x", 404, "unbekannt"),
                               ("/api/personen/99999/verlauf", 404, "unbekannt"), ("/api/unterhaltungen?person=99999", 404, "unbekannt"),
                               ("/api/unterhaltungen?person=x", 400, "eingabe"), ("/api/vorschlaege?stand=vielleicht", 400, "eingabe"),
                               ("/api/vorschlaege?person=x", 400, "eingabe"), ("/api/offen/ich-warte?person=99999", 404, "unbekannt"),
                               ("/api/offen/wartet-auf-mich?jetzt=2026-01-01", 400, "eingabe"), ("/api/merkmale?x=1", 400, "eingabe"),
                               (f"/api/personen/{jonas}?fuer_claude=1", 400, "eingabe"), ("/api/personen?merkmal=A&merkmal=B", 400, "eingabe")):
        assert (await lesen(dienst, pfad, status))["fehler"] == code, pfad
    # Schreiben geht über die Schnittstelle noch nicht (das kommt mit der Anmeldung, Paket 4).
    stand = speicher.stand()
    for methode in ("post", "put", "patch", "delete"):
        antwort = await getattr(dienst, methode)(f"/api/personen/{jonas}", headers=MIT, json={"notiz": "x"})
        assert antwort.status == 404
    assert speicher.stand() == stand


async def test_suche_ueber_die_schnittstelle(dienst, monat):
    speicher, _ = monat
    treffer = await lesen(dienst, "/api/suche?q=Wochenmarkt")
    assert treffer == speicher.suche("Wochenmarkt") and treffer["treffer"][0]["unterhaltung"]["konto"]["kanal"] == "signal"
    assert (await lesen(dienst, "/api/suche?q=stadtb%C3%BCcherei%20zebra"))["treffer"] == []
    assert len((await lesen(dienst, "/api/suche?q=stadtb%C3%BCcherei%20lesenacht"))["treffer"]) == 2
    erste = await lesen(dienst, "/api/suche?q=keller&anzahl=3")
    zweite = await lesen(dienst, "/api/suche?q=keller&anzahl=3&vor=" + erste["weiter"])
    assert [t["nachricht"] for t in erste["treffer"] + zweite["treffer"]] == [t["nachricht"] for t in speicher.suche("keller", anzahl=6)["treffer"]]
    # Sonderzeichen sind nur Zeichen: Gesucht wird der Wortanfang „or“ (Ordner, in Ordnung), kein Befehl an die Suche.
    assert await lesen(dienst, "/api/suche?q=%22%20OR%20%2A") == speicher.suche("or") != {"treffer": [], "weiter": None}


# ---- Fehler (AC-05) ------------------------------------------------------------------------------------------------

async def test_fehler_mit_kennung_und_text_in_der_sprache_der_anfrage(dienst):
    for pfad, status, code, angaben in (
            ("/api/unterhaltungen/99999", 404, "unbekannt", {}), ("/api/unterhaltungen/99999/nachrichten", 404, "unbekannt", {}),
            ("/api/unterhaltungen/abc", 404, "unbekannt", {}), ("/api/unterhaltungen/-1", 404, "unbekannt", {}),
            ("/api/gibt-es-nicht", 404, "unbekannt", {}), ("/index.html", 404, "unbekannt", {}),
            ("/api/unterhaltungen?anzahl=0", 400, "anzahl", {"hoechstens": 200}), ("/api/unterhaltungen?anzahl=201", 400, "anzahl", {"hoechstens": 200}),
            ("/api/unterhaltungen?anzahl=viele", 400, "eingabe", {}), ("/api/unterhaltungen?vor=gestern", 400, "marke", {}),
            ("/api/unterhaltungen?kanal=fax", 400, "kanal", {}), ("/api/unterhaltungen?art=klatsch", 400, "unterhaltung_art", {}),
            ("/api/unterhaltungen?konto=x", 400, "eingabe", {}), ("/api/unterhaltungen?farbe=rot", 400, "eingabe", {}),
            ("/api/unterhaltungen?anzahl=5&anzahl=6", 400, "eingabe", {}), ("/api/konten?x=1", 400, "eingabe", {}),
            ("/api/suche", 400, "suche_leer", {}), ("/api/suche?q=", 400, "suche_leer", {}), ("/api/suche?q=%2A%2A", 400, "suche_leer", {}),
            ("/api/suche?q=a+b+c+d+e+f+g+h+i+j+k", 400, "suche_lang", {"woerter": 10}), ("/api/termine?von=morgen", 400, "datum", {}),
            ("/api/heute?x=1", 400, "eingabe", {}), ("/api/heute?tag=2026-12-24", 400, "eingabe", {}),
            ("/api/heute?alle=sonstwas", 400, "eingabe", {}), ("/api/heute?alle=zusagen&alle=ich_warte", 400, "eingabe", {})):
        for sprache in ("de", "en"):
            antwort = await lesen(dienst, pfad, status, **{"Accept-Language": sprache})
            assert antwort == {"fehler": code, "meldung": texte.text(sprache, "fehler." + code, **angaben)}, pfad
    assert (await lesen(dienst, "/api/unterhaltungen/99999", 404, **{"Accept-Language": "fr-FR, en;q=0.8"}))["meldung"] == "This does not exist (any more)."
    assert (await lesen(dienst, "/api/unterhaltungen/99999", 404))["meldung"] == "Das gibt es nicht (mehr)."
    for methode in ("post", "put", "delete"):  # die Schnittstelle liest nur
        antwort = await getattr(dienst, methode)("/api/unterhaltungen", headers=MIT)
        assert antwort.status == 404 and (await antwort.json())["fehler"] == "unbekannt"


# ---- Der Dienst als Prozess (AC-06) --------------------------------------------------------------------------------

def freier_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def holen(adresse: str, schluessel: str | None = None):
    anfrage = urllib.request.Request(adresse, headers={"Authorization": "Bearer " + schluessel} if schluessel else {})
    try:
        with urllib.request.urlopen(anfrage, timeout=5) as antwort:
            return antwort.status, json.loads(antwort.read())
    except urllib.error.HTTPError as f:
        return f.code, json.loads(f.read())


def test_python_m_inbox_startet_und_liefert_die_beispieldaten(tmp_path):
    pfad = str(tmp_path / "beispiel.sqlite")
    speicher = Speicher(pfad)
    beispiel.anlegen(speicher)
    anzahl = len(speicher.unterhaltungen(anzahl=200)["unterhaltungen"])
    speicher.schliessen()
    port = freier_port()
    umgebung = {**{k: v for k, v in os.environ.items() if not k.startswith("INBOX_")}, "INBOX_DATEN": pfad, "INBOX_PORT": str(port),
                "INBOX_SCHLUESSEL": SCHLUESSEL}
    prozess = subprocess.Popen([sys.executable, "-m", "inbox"], cwd=WURZEL, env=umgebung, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        basis, ende = f"http://127.0.0.1:{port}", time.monotonic() + 20
        while True:
            try:
                assert holen(basis + "/api/gesundheit") == (200, {"ok": True})
                break
            except (urllib.error.URLError, ConnectionError):
                assert prozess.poll() is None and time.monotonic() < ende, "Dienst ist nicht gestartet"
                time.sleep(0.1)
        assert holen(basis + "/api/unterhaltungen")[0] == 401
        status, daten = holen(basis + "/api/unterhaltungen?anzahl=200", SCHLUESSEL)
        assert status == 200 and len(daten["unterhaltungen"]) == anzahl and daten["weiter"] is None
        status, daten = holen(basis + "/api/suche?q=Dachstuhl", SCHLUESSEL)
        assert status == 200 and len(daten["treffer"]) == 4
        # Auch eine Anfrage, die kein gültiges HTTP ist, hinterlässt weder Suchwort noch Schlüssel im Protokoll.
        with socket.create_connection(("127.0.0.1", port), timeout=5) as roh:
            roh.sendall(b"GET /api/suche?q=Dachstuhl HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer " + SCHLUESSEL.encode()
                        + b"\r\nDas ist keine Kopfzeile Dachstuhl\r\n\r\n")
            assert roh.recv(4096).split()[1] == b"400"
        assert holen(basis + "/api/gesundheit") == (200, {"ok": True})
    finally:
        prozess.terminate()
        ausgabe = prozess.communicate(timeout=10)[0].decode()
    assert "Dachstuhl" not in ausgabe and SCHLUESSEL not in ausgabe and "/api/suche" not in ausgabe  # kein Zugriffslog, keine Inhalte


def test_start_lehnt_falsche_einstellungen_und_angaben_ab(tmp_path):
    sauber = {k: v for k, v in os.environ.items() if not k.startswith("INBOX_")}
    for umgebung, angaben, text in (({"INBOX_SCHLUESSEL": "zu-kurz"}, [], texte.text("de", "fehler.schluessel_kurz", zeichen=32)),
                                    ({"INBOX_PORT": "achtzig"}, [], texte.text("de", "fehler.port")),
                                    ({"INBOX_PORT": "99999"}, [], texte.text("de", "fehler.port")),
                                    ({"INBOX_DATEN": str(tmp_path / "gibt-es-nicht" / "inbox.sqlite")}, [], texte.text("de", "betrieb.daten")),
                                    ({}, ["beispiel"], texte.text("de", "betrieb.aufruf"))):
        lauf = subprocess.run([sys.executable, "-m", "inbox", *angaben], cwd=WURZEL, capture_output=True, text=True, timeout=20,
                              env={**sauber, "INBOX_DATEN": str(tmp_path / "nie.sqlite"), **umgebung})
        assert lauf.returncode != 0 and text in lauf.stderr and "Traceback" not in lauf.stderr
    assert not (tmp_path / "nie.sqlite").exists()  # vor dem Abbruch wurde nichts angelegt


async def test_speicher_wird_mit_dem_dienst_geschlossen(aiohttp_client, tmp_path):
    client = await aiohttp_client(app_bauen(Einstellungen(daten=str(tmp_path / "inbox.sqlite"), schluessel=SCHLUESSEL, landesvorwahl="43", antwortfrist_stunden=48, offen_tage=30)))
    from inbox.dienst import SPEICHER
    speicher = client.app[SPEICHER]
    assert speicher.landesvorwahl == "43" and (await lesen(client, "/api/konten")) == {"konten": []}
    await client.close()
    await asyncio.sleep(0)
    with pytest.raises(Exception):
        speicher.stand()


# ---- Postfächer in den Einstellungen (docs/specs/feature/email.md, AC-19) ------------------------------------------

POSTFACH = {"INBOX_POSTFAECHER": "mail-privat, buero", "INBOX_POSTFACH_MAIL_PRIVAT_HOST": "imap.example.org",
            "INBOX_POSTFACH_MAIL_PRIVAT_BENUTZER": "robin", "INBOX_POSTFACH_MAIL_PRIVAT_PASSWORT": " erfundenes-passwort-1 ",
            "INBOX_POSTFACH_MAIL_PRIVAT_ADRESSEN": "Robin@Keller.example, r.keller@keller.example,robin@keller.example",
            "INBOX_POSTFACH_BUERO_HOST": "post.buero-keller.example", "INBOX_POSTFACH_BUERO_PORT": "1993",
            "INBOX_POSTFACH_BUERO_BENUTZER": "robin.keller@buero-keller.example", "INBOX_POSTFACH_BUERO_PASSWORT": "erfundenes-passwort-2",
            "INBOX_POSTFACH_BUERO_BEZEICHNUNG": "Mail Büro", "INBOX_POSTFACH_BUERO_GESENDET": "Gesendete Objekte"}


def test_postfaecher_aus_der_umgebung():
    e = einstellungen_modul.laden({**POSTFACH, "INBOX_MAIL_RUECKBLICK": "6", "INBOX_MAIL_TAKT": "300"})
    privat, buero = e.postfaecher
    assert privat == einstellungen_modul.Postfach(kurzname="mail-privat", host="imap.example.org", benutzer="robin", passwort=" erfundenes-passwort-1 ",
                                                  port=993, adressen=("robin@keller.example", "r.keller@keller.example"), bezeichnung="mail-privat")
    assert (buero.port, buero.bezeichnung, buero.gesendet, buero.adressen) == (1993, "Mail Büro", "Gesendete Objekte", ())
    assert (e.mail_rueckblick, e.mail_takt) == (6, 300)
    vorgabe = einstellungen_modul.laden({})
    assert (vorgabe.postfaecher, vorgabe.mail_rueckblick, vorgabe.mail_takt) == ((), 24, 60)
    assert "passwort" not in repr(e) and "erfundenes-passwort" not in repr(e)  # das Passwort steht in keiner Ausgabe


@pytest.mark.parametrize("aenderung, code, postfach", [
    ({"INBOX_POSTFACH_MAIL_PRIVAT_PASSWORT": ""}, "postfach", "mail-privat"),
    ({"INBOX_POSTFACH_MAIL_PRIVAT_HOST": ""}, "postfach", "mail-privat"),
    ({"INBOX_POSTFACH_MAIL_PRIVAT_HOST": "imap example org"}, "postfach", "mail-privat"),
    ({"INBOX_POSTFACH_MAIL_PRIVAT_HOST": "imaps://imap.example.org"}, "postfach", "mail-privat"),
    ({"INBOX_POSTFACH_MAIL_PRIVAT_HOST": "imap.example.org:993"}, "postfach", "mail-privat"),
    ({"INBOX_POSTFACH_MAIL_PRIVAT_PASSWORT": "   "}, "postfach", "mail-privat"),
    ({"INBOX_POSTFACH_BUERO_BENUTZER": " "}, "postfach", "buero"),
    ({"INBOX_POSTFACH_BUERO_PORT": "0"}, "postfach", "buero"),
    ({"INBOX_POSTFACH_BUERO_PORT": "imaps"}, "postfach", "buero"),
    ({"INBOX_POSTFACH_MAIL_PRIVAT_ADRESSEN": "robin@keller.example, keine adresse"}, "postfach", "mail-privat"),
    ({"INBOX_POSTFACH_BUERO_BEZEICHNUNG": "x" * 81}, "postfach", "buero"),
    ({"INBOX_POSTFAECHER": "mail-privat,neu"}, "postfach", "neu"),  # genannt, aber ohne Angaben
    ({"INBOX_POSTFAECHER": "Mail_Privat"}, "postfach_name", None),
    ({"INBOX_POSTFAECHER": "buero,buero"}, "postfach_name", None),
    ({"INBOX_MAIL_RUECKBLICK": "0"}, "mail_rueckblick", None), ({"INBOX_MAIL_RUECKBLICK": "zwei Jahre"}, "mail_rueckblick", None),
    ({"INBOX_MAIL_TAKT": "5"}, "mail_takt", None), ({"INBOX_MAIL_TAKT": "100000"}, "mail_takt", None),
])
def test_falsche_angaben_zu_postfaechern(aenderung, code, postfach):
    with pytest.raises(Fehler, match=f"^{code}$") as f:
        einstellungen_modul.laden({**POSTFACH, **aenderung})
    assert f.value.angaben == ({"postfach": postfach} if postfach else {})
    for sprache in ("de", "en"):
        meldung = texte.text(sprache, "fehler." + code, **f.value.angaben)
        assert "erfundenes-passwort" not in meldung and (postfach is None or f"„{postfach}“" in meldung or f"“{postfach}”" in meldung)


def test_start_mit_unvollstaendigem_postfach_nennt_das_postfach_nie_das_passwort(tmp_path):
    sauber = {k: v for k, v in os.environ.items() if not k.startswith("INBOX_")}
    umgebung = {**sauber, **POSTFACH, "INBOX_DATEN": str(tmp_path / "nie.sqlite"), "INBOX_POSTFACH_BUERO_HOST": ""}
    lauf = subprocess.run([sys.executable, "-m", "inbox"], cwd=WURZEL, capture_output=True, text=True, timeout=20, env=umgebung)
    assert lauf.returncode != 0 and texte.text("de", "fehler.postfach", postfach="buero") in lauf.stderr
    assert "erfundenes-passwort" not in lauf.stderr + lauf.stdout and "Traceback" not in lauf.stderr and not (tmp_path / "nie.sqlite").exists()
