"""Anmeldung mit Passkey (docs/specs/feature/anmeldung.md): Prüfung der Antworten, Aufgaben, Kopplungs-Codes, Sitzungen.

Gegen den Test-Passkey aus tests/passkey.py, ohne Netz; die Zeit stellt eine einstellbare Uhr vor. Alle Namen sind erfunden.
"""
import hashlib
import logging
import re

import pytest

from inbox.anmeldung import Anmeldung, cbor_lesen
from inbox.regeln import Fehler
from passkey import ADRESSE, ANWESEND, GEPRUEFT, MIT_SCHLUESSEL, Passkey, Uhr, b64d, b64e, cbor, client_daten

GERAET = "Testgerät Fuchs"


@pytest.fixture
def uhr():
    return Uhr()


@pytest.fixture
def anmeldung(speicher, uhr):
    return Anmeldung(speicher, ADRESSE, uhr=uhr)


def abgelehnt(aufruf, *angaben, **benannt):
    """Jede Abweisung ist dieselbe: `anmeldung`, nie ein anderer oder interner Fehler."""
    with pytest.raises(Fehler) as fehler:
        aufruf(*angaben, **benannt)
    assert fehler.value.code == "anmeldung", fehler.value.code


def aufgabe_anlegen(a: Anmeldung, name: str = GERAET) -> str:
    return a.aufgabe_anlegen(a.code_ausstellen()["code"], name)["aufgabe"]


def angelegt(a: Anmeldung, pk: Passkey, name: str = GERAET) -> str:
    """Legt den Passkey mit frischem Code an und gibt den Wert der neuen Sitzung zurück."""
    return a.anlegen(pk.anlegen(aufgabe_anlegen(a, name)))


def anmelden(a: Anmeldung, pk: Passkey, **verfaelscht) -> str:
    return a.anmelden(pk.anmelden(a.aufgabe_anmelden()["aufgabe"], **verfaelscht))


def zeilen(speicher, tabelle: str) -> int:
    return speicher.db.execute(f"SELECT COUNT(*) FROM {tabelle}").fetchone()[0]


# ---- Prüfung der Antworten (AC-1 bis AC-4) ---------------------------------------------------------------------------

def test_anlegen_mit_gueltiger_antwort_gelingt(anmeldung, speicher):
    pk = Passkey()
    sitzung = angelegt(anmeldung, pk)
    assert isinstance(sitzung, str) and len(sitzung) >= 40
    zeile = speicher.db.execute("SELECT name, zaehler, entzogen FROM passkeys").fetchone()
    assert (zeile["name"], zeile["zaehler"]) == (GERAET, 0) and not zeile["entzogen"]
    assert anmeldung.sitzung_pruefen(sitzung) is not None


@pytest.mark.parametrize("verfaelscht", [
    {"typ": "webauthn.get"},
    {"herkunft": "https://fremd.example"},
    {"herkunft": "http://inbox.example"},
    {"herkunft": ADRESSE + ":8443"},
    {"quer": True},
    {"rp_id": "fremd.example"},
    {"flags": GEPRUEFT | MIT_SCHLUESSEL},  # nicht anwesend
    {"flags": ANWESEND | MIT_SCHLUESSEL},  # nicht geprüft (kein Face ID, kein Code)
    {"flags": ANWESEND | GEPRUEFT},  # kein Schlüssel dabei
], ids=lambda v: next(iter(v)) + "=" + str(next(iter(v.values()))))
def test_anlegen_lehnt_jede_abweichung_ab(anmeldung, speicher, verfaelscht):
    pk = Passkey()
    abgelehnt(anmeldung.anlegen, pk.anlegen(aufgabe_anlegen(anmeldung), **verfaelscht))
    assert zeilen(speicher, "passkeys") == 0 and zeilen(speicher, "sitzungen") == 0


@pytest.mark.parametrize("cose", [
    {"alg": -257},  # RS256
    {"alg": -8},  # EdDSA
    {"crv": 2},  # P-384
    {"kty": 1},
    {"punkt": (bytes(32), bytes(32))},  # kein Punkt auf der Kurve
    {"punkt": (b"\x01" * 31, b"\x01" * 32)},  # falsche Länge
], ids=lambda v: next(iter(v)))
def test_anlegen_nimmt_nur_es256_auf_p256(anmeldung, speicher, cose):
    pk = Passkey()
    abgelehnt(anmeldung.anlegen, pk.anlegen(aufgabe_anlegen(anmeldung), cose=pk.cose(**cose)))
    assert zeilen(speicher, "passkeys") == 0


def test_anlegen_mit_fremder_aufgabe_wird_abgelehnt(anmeldung):
    aufgabe_anlegen(anmeldung)
    abgelehnt(anmeldung.anlegen, Passkey().anlegen(b64e(b"\x00" * 32)))


def test_anmelden_mit_gueltiger_antwort_gelingt(anmeldung):
    pk = Passkey()
    angelegt(anmeldung, pk)
    sitzung = anmelden(anmeldung, pk)
    assert anmeldung.sitzung_pruefen(sitzung) is not None


@pytest.mark.parametrize("verfaelscht", [
    {"typ": "webauthn.create"},
    {"herkunft": "https://fremd.example"},
    {"quer": True},
    {"rp_id": "fremd.example"},
    {"flags": GEPRUEFT},
    {"flags": ANWESEND},
], ids=lambda v: next(iter(v)) + "=" + str(next(iter(v.values()))))
def test_anmelden_lehnt_jede_abweichung_ab(anmeldung, speicher, verfaelscht):
    pk = Passkey()
    angelegt(anmeldung, pk)
    vorher = zeilen(speicher, "sitzungen")
    abgelehnt(anmelden, anmeldung, pk, **verfaelscht)
    assert zeilen(speicher, "sitzungen") == vorher


def test_anmelden_prueft_die_unterschrift_mit_dem_gespeicherten_schluessel(anmeldung):
    pk, fremd = Passkey(), Passkey()
    angelegt(anmeldung, pk)
    abgelehnt(anmelden, anmeldung, pk, unterschreiber=fremd.schluessel)  # richtige Kennung, falscher Schlüssel
    abgelehnt(anmelden, anmeldung, fremd)  # unbekannter Passkey
    abgelehnt(anmelden, anmeldung, fremd, kennung=pk.kennung)


def test_anmelden_mit_verfaelschter_unterschrift_wird_abgelehnt(anmeldung):
    pk = Passkey()
    angelegt(anmeldung, pk)
    antwort = pk.anmelden(anmeldung.aufgabe_anmelden()["aufgabe"])
    antwort["response"]["signature"] = b64e(b"\x30\x06\x02\x01\x01\x02\x01\x01")
    abgelehnt(anmeldung.anmelden, antwort)


def test_zaehler_null_bleibt_erlaubt_wie_bei_icloud(anmeldung, speicher):
    pk = Passkey(zaehler_steigt=False)
    angelegt(anmeldung, pk)
    for _ in range(3):
        anmelden(anmeldung, pk)
    assert speicher.db.execute("SELECT zaehler FROM passkeys").fetchone()[0] == 0


def test_zaehler_muss_steigen_und_wird_gespeichert(anmeldung, speicher):
    # AC-3: Ist einer der Zähler nicht 0, muss der neue größer sein; gleich oder kleiner fällt durch.
    pk = Passkey()
    angelegt(anmeldung, pk)
    anmelden(anmeldung, pk, zaehler=5)
    assert speicher.db.execute("SELECT zaehler FROM passkeys").fetchone()[0] == 5
    abgelehnt(anmelden, anmeldung, pk, zaehler=5)
    abgelehnt(anmelden, anmeldung, pk, zaehler=4)
    abgelehnt(anmelden, anmeldung, pk, zaehler=0)  # zurück auf 0 ist auch verdächtig (kopierter Schlüssel)
    assert speicher.db.execute("SELECT zaehler FROM passkeys").fetchone()[0] == 5
    anmelden(anmeldung, pk, zaehler=6)
    assert speicher.db.execute("SELECT zaehler FROM passkeys").fetchone()[0] == 6


def test_cbor_leser_liest_was_webauthn_braucht():
    wert = {"fmt": "none", "attStmt": {}, "authData": b"\x01\x02", 1: 2, -7: [0, 23, 24, 255, 256, 65536, -1, -25]}
    assert cbor_lesen(cbor(wert)) == wert


@pytest.mark.parametrize("roh", [
    b"", b"\xff", b"\x9f\x01\xff",  # unbestimmte Länge
    b"\xf9\x3c\x00", b"\xfb" + bytes(8), b"\xf5",  # Gleitkomma, wahr/falsch
    b"\xc1\x01",  # Kennzeichen (Tag)
    b"\x5a\xff\xff\xff\xff", b"\x7a\x00\x10\x00\x00ab",  # Länge größer als der Rest
    b"\x1b" + b"\xff" * 8, b"\x1c", b"\x1d", b"\x1e",  # 64 Bit und reservierte Längen
    b"\x81" * 12 + b"\x00",  # zu tief verschachtelt
    b"\xa1" * 12 + b"\x00\x00",
    b"\x63\xff\xfe\xfd",  # Text, der kein UTF-8 ist
    b"\xa1\x80\x00",  # Liste als Schlüssel (nicht hashbar)
    b"\xbb" + b"\xff" * 8, b"\x9b" + b"\xff" * 8,  # riesige Anzahl
], ids=lambda r: r[:6].hex() or "leer")
def test_cbor_leser_lehnt_kaputtes_ab(roh):
    abgelehnt(cbor_lesen, roh)


def test_jede_kuerzung_der_antwort_ist_eine_abweisung_kein_absturz(anmeldung):
    # AC-4: Jede abgeschnittene Fassung einer gültigen Antwort führt zu `anmeldung`, nie zu einem anderen Fehler.
    pk = Passkey()
    roh = b64d(pk.anlegen(b64e(bytes(32)))["response"]["attestationObject"])
    for laenge in range(len(roh)):
        abgelehnt(anmeldung.anlegen, pk.anlegen(aufgabe_anlegen(anmeldung), objekt=roh[:laenge]))
    angelegt(anmeldung, pk)  # ungekürzt gelingt dieselbe Antwort


def test_fehlende_felder_und_falsche_formen_sind_eine_abweisung(anmeldung):
    pk = Passkey()
    angelegt(anmeldung, pk)
    aufgabe = anmeldung.aufgabe_anmelden()["aufgabe"]
    gut = pk.anmelden(aufgabe)
    kaputt = [None, [], "text", {}, {"id": gut["id"]}, {"id": gut["id"], "response": "x"},
              {"id": gut["id"], "response": {}},
              {**gut, "id": 7},
              {**gut, "response": {**gut["response"], "clientDataJSON": "§§§"}},
              {**gut, "response": {**gut["response"], "clientDataJSON": b64e(b"kein json")}},
              {**gut, "response": {**gut["response"], "clientDataJSON": b64e(b"[1, 2]")}},
              {**gut, "response": {**gut["response"], "clientDataJSON": b64e(client_daten("webauthn.get", 7))}},
              {**gut, "response": {**gut["response"], "authenticatorData": b64e(b"\x00" * 36)}},
              {**gut, "response": {**gut["response"], "authenticatorData": None}},
              {**gut, "response": {**gut["response"], "signature": ""}},
              {**gut, "response": {k: v for k, v in gut["response"].items() if k != "signature"}}]
    for antwort in kaputt:
        abgelehnt(anmeldung.anmelden, antwort)
    for antwort in (None, {}, {"id": "x", "response": {"clientDataJSON": gut["response"]["clientDataJSON"]}},
                    pk.anlegen(aufgabe_anlegen(anmeldung), objekt=cbor({"fmt": "none", "attStmt": {}})),
                    pk.anlegen(aufgabe_anlegen(anmeldung), objekt=cbor({"fmt": "none", "authData": "text"})),
                    pk.anlegen(aufgabe_anlegen(anmeldung), objekt=cbor([1, 2, 3])),
                    pk.anlegen(aufgabe_anlegen(anmeldung), cose={1: 2}),
                    pk.anlegen(aufgabe_anlegen(anmeldung), cose={1: 2, 3: -7, -1: 1, -2: "x", -3: "y"})):
        abgelehnt(anmeldung.anlegen, antwort)


# ---- Aufgaben (AC-5 bis AC-7) ---------------------------------------------------------------------------------------

def test_aufgabe_gilt_nur_einmal_auch_nach_fehlschlag(anmeldung):
    pk = Passkey()
    angelegt(anmeldung, pk)
    aufgabe = anmeldung.aufgabe_anmelden()["aufgabe"]
    abgelehnt(anmeldung.anmelden, pk.anmelden(aufgabe, unterschreiber=Passkey().schluessel))
    abgelehnt(anmeldung.anmelden, pk.anmelden(aufgabe))  # die richtige Antwort kommt zu spät: Aufgabe verbraucht
    aufgabe = anmeldung.aufgabe_anmelden()["aufgabe"]
    antwort = pk.anmelden(aufgabe)
    anmeldung.anmelden(antwort)
    abgelehnt(anmeldung.anmelden, antwort)  # Wiederholung derselben Antwort


def test_aufgabe_verfaellt_nach_zwei_minuten(anmeldung, uhr):
    pk = Passkey()
    angelegt(anmeldung, pk)
    aufgabe = anmeldung.aufgabe_anmelden()["aufgabe"]
    uhr.vor(seconds=119)
    anmeldung.anmelden(pk.anmelden(aufgabe))
    aufgabe = anmeldung.aufgabe_anmelden()["aufgabe"]
    uhr.vor(seconds=121)
    abgelehnt(anmeldung.anmelden, pk.anmelden(aufgabe))


def test_aufgabe_taugt_nur_fuer_ihren_zweck(anmeldung):
    pk, neu = Passkey(), Passkey()
    angelegt(anmeldung, pk)
    zum_anmelden = anmeldung.aufgabe_anmelden()["aufgabe"]
    abgelehnt(anmeldung.anlegen, neu.anlegen(zum_anmelden))
    zum_anlegen = aufgabe_anlegen(anmeldung)
    abgelehnt(anmeldung.anmelden, pk.anmelden(zum_anlegen))


def test_aufgaben_je_weg_begrenzt_ohne_verdraengung(anmeldung, speicher, uhr):
    """AC-1 (#109): GIVEN eine Anmeldung der Web-App hat ihre Aufgabe bekommen
    WHEN danach über die Claude-App-Seite und die Web-App mehr Aufgaben angefordert werden, als die Obergrenze zulässt
    THEN gelingt die Anmeldung mit der ersten Aufgabe weiter, und überzählige neue Aufgaben werden abgelehnt."""
    pk = Passkey()
    angelegt(anmeldung, pk)
    erste = anmeldung.aufgabe_anmelden()["aufgabe"]  # Weg der Web-App (Vorgabe)
    for _ in range(1000):
        anmeldung.aufgabe_anmelden(weg="oauth")
    abgelehnt(anmeldung.aufgabe_anmelden, weg="oauth")  # Obergrenze des Wegs `oauth` erreicht
    for _ in range(999):
        anmeldung.aufgabe_anmelden(weg="web")
    abgelehnt(anmeldung.aufgabe_anmelden, weg="web")  # 1000 offene Aufgaben über die Web-App, die erste eingeschlossen
    assert zeilen(speicher, "aufgaben") == 2000
    aufgabe_anlegen(anmeldung)  # jeder Zweck hat seine eigene Obergrenze
    anmeldung.anmelden(pk.anmelden(erste))  # nichts wurde verdrängt
    anmeldung.aufgabe_anmelden(weg="web")  # die verbrauchte Aufgabe macht Platz
    uhr.vor(seconds=121)
    anmeldung.aufgabe_anmelden(weg="oauth")  # abgelaufene fallen weg


def test_aufgabe_taugt_nur_fuer_ihren_weg(anmeldung):
    """AC-2 (#109): GIVEN eine Aufgabe, die über einen Weg entstand
    WHEN sie über den anderen Weg eingelöst wird
    THEN lehnt der Dienst ab, und die Aufgabe ist verbraucht."""
    pk = Passkey()
    angelegt(anmeldung, pk)
    von_claude = anmeldung.aufgabe_anmelden(weg="oauth")["aufgabe"]
    abgelehnt(anmeldung.anmelden, pk.anmelden(von_claude))  # Anmeldung der Web-App mit einer Aufgabe der Claude-App
    abgelehnt(anmeldung.bestaetigen, pk.anmelden(von_claude), weg="oauth")  # verbraucht
    von_web = anmeldung.aufgabe_anmelden(weg="web")["aufgabe"]
    abgelehnt(anmeldung.bestaetigen, pk.anmelden(von_web), weg="oauth")
    abgelehnt(anmeldung.anmelden, pk.anmelden(von_web))  # verbraucht
    anmeldung.bestaetigen(pk.anmelden(anmeldung.aufgabe_anmelden(weg="oauth")["aufgabe"]), weg="oauth")
    anmeldung.anmelden(pk.anmelden(anmeldung.aufgabe_anmelden(weg="web")["aufgabe"]))


def test_bestehende_aufgaben_gelten_nach_der_neuen_stufe_als_web(tmp_path, monkeypatch, uhr):
    """AC-1/AC-2 (#109), Migrationsstufe: GIVEN eine Datei der Stufe 13 mit einer offenen Aufgabe
    WHEN der Dienst sie mit der neuen Stufe öffnet
    THEN trägt die Aufgabe den Weg `web` und taugt für die Anmeldung der Web-App."""
    from inbox import speicher as speicher_modul
    from inbox.speicher import Speicher

    pfad = str(tmp_path / "inbox.sqlite")
    roh = [b"\x07" * 32, b"\x08" * 32]
    with monkeypatch.context() as m:
        m.setattr(speicher_modul, "SCHEMA", speicher_modul.SCHEMA[:13])
        alt = Speicher(pfad)
        assert "weg" not in {z[1] for z in alt.db.execute("PRAGMA table_info(aufgaben)")}
        alt.db.executemany("INSERT INTO aufgaben (wert, zweck, code_id, name, bis) VALUES (?, 'anmelden', NULL, NULL, ?)",
                           [(hashlib.sha256(r).hexdigest(), "2026-12-23T09:02:00Z") for r in roh])
        alt.db.commit()
        alt.schliessen()
    neu = Speicher(pfad)
    try:
        assert neu.db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA) >= 14
        assert [z[0] for z in neu.db.execute("SELECT weg FROM aufgaben")] == ["web", "web"]
        a, pk = Anmeldung(neu, ADRESSE, uhr=uhr), Passkey()
        angelegt(a, pk)
        abgelehnt(a.bestaetigen, pk.anmelden(b64e(roh[0])), weg="oauth")
        a.anmelden(pk.anmelden(b64e(roh[1])))
    finally:
        neu.schliessen()


def test_aufgabe_ist_zufaellig_und_lang_genug(anmeldung):
    werte = {anmeldung.aufgabe_anmelden()["aufgabe"] for _ in range(20)}
    assert len(werte) == 20
    assert all(len(b64d(w)) == 32 for w in werte)


def test_aufgabe_nennt_den_vertrauenspartner(anmeldung):
    assert anmeldung.aufgabe_anmelden()["rp_id"] == "inbox.example"


# ---- Kopplungs-Code (AC-8 bis AC-11, Teil Kommandozeile in test_dienst.py) ----------------------------------------

def test_code_hat_acht_ziffern_und_gilt_zehn_minuten(anmeldung, speicher, uhr):
    # AC-5 (#109): acht Ziffern statt sechs.
    code = anmeldung.code_ausstellen()
    assert re.fullmatch(r"\d{8}", code["code"])
    assert code["bis"] == "2026-12-23T09:10:00Z"
    gespeichert = speicher.db.execute("SELECT pruefwert FROM kopplungscodes").fetchone()[0]
    assert code["code"] not in str(gespeichert)
    pruefwert = hashlib.sha256(code["code"].encode()).hexdigest()
    assert gespeichert in (pruefwert, bytes.fromhex(pruefwert))


def test_code_ist_einmal_verwendbar_und_verfaellt(anmeldung, uhr):
    code = anmeldung.code_ausstellen()["code"]
    anmeldung.aufgabe_anlegen(code, GERAET)
    abgelehnt(anmeldung.aufgabe_anlegen, code, GERAET)
    code = anmeldung.code_ausstellen()["code"]
    uhr.vor(minutes=10, seconds=1)
    abgelehnt(anmeldung.aufgabe_anlegen, code, GERAET)


def test_code_braucht_einen_geraetenamen(anmeldung):
    for name in ("", " ", "x" * 61, None, 7):
        abgelehnt(anmeldung.aufgabe_anlegen, anmeldung.code_ausstellen()["code"], name)
    anmeldung.aufgabe_anlegen(anmeldung.code_ausstellen()["code"], "x" * 60)
    anmeldung.aufgabe_anlegen(anmeldung.code_ausstellen()["code"], "A")


def test_falscher_code_und_falsche_formen(anmeldung):
    """AC-5 (#109): GIVEN ein offener Code mit acht Ziffern WHEN etwas anderes als acht Ziffern kommt, auch sein Anfang
    mit sechs Ziffern, THEN lehnt der Dienst ab; der Code selbst gilt danach weiter."""
    code = anmeldung.code_ausstellen()["code"]
    for falsch in ("", "12345", "1234567", "123456789", "abcdefgh", None, 12345678, "１２３４５６７８", code[:6], code[:7],
                   code + "0", " " + code):
        abgelehnt(anmeldung.aufgabe_anlegen, falsch, GERAET)
    anmeldung.aufgabe_anlegen(code, GERAET, herkunft="192.0.2.10")  # die bisherige Herkunft ist nach fünf Fehlern gesperrt


FREMD, BETREIBER = "198.51.100.66", "192.0.2.10"


def _falscher(*richtige: str) -> str:
    return next(c for c in (f"{n:08d}" for n in range(100)) if c not in richtige)


def test_fehlversuche_sperren_nur_die_eigene_herkunft(anmeldung, uhr):
    """AC-3 (#109): GIVEN ein gültiger Kopplungs-Code des Betreibers
    WHEN eine fremde Herkunft fünfmal und mehr einen falschen Code eingibt
    THEN ist nur diese Herkunft zehn Minuten gesperrt (Ablehnung wie bei einem falschen Code), und der Code des
    Betreibers gelingt von seiner Herkunft weiter."""
    erster, zweiter, dritter = (anmeldung.code_ausstellen()["code"] for _ in range(3))
    falsch = _falscher(erster, zweiter, dritter)
    for _ in range(4):
        abgelehnt(anmeldung.aufgabe_anlegen, falsch, GERAET, herkunft=FREMD)
    anmeldung.aufgabe_anlegen(erster, GERAET, herkunft=FREMD)  # nach vier Fehlern ist die Herkunft noch frei
    abgelehnt(anmeldung.aufgabe_anlegen, falsch, GERAET, herkunft=FREMD)  # der fünfte
    for _ in range(20):
        abgelehnt(anmeldung.aufgabe_anlegen, falsch, GERAET, herkunft=FREMD)  # und weiter
    abgelehnt(anmeldung.aufgabe_anlegen, zweiter, GERAET, herkunft=FREMD)  # gesperrt: auch ein richtiger Code nicht
    anmeldung.aufgabe_anlegen(dritter, GERAET, herkunft=BETREIBER)  # der Betreiber kommt durch
    noch_einer = "198.51.100.67"  # eine zweite fremde Herkunft, zur selben Zeit gesperrt
    for _ in range(5):
        abgelehnt(anmeldung.aufgabe_anlegen, falsch, GERAET, herkunft=noch_einer)
    uhr.vor(minutes=9, seconds=59)
    abgelehnt(anmeldung.aufgabe_anlegen, anmeldung.code_ausstellen()["code"], GERAET, herkunft=noch_einer)
    uhr.vor(seconds=2)
    anmeldung.aufgabe_anlegen(anmeldung.code_ausstellen()["code"], GERAET, herkunft=FREMD)  # nach zehn Minuten wieder frei


def test_nach_500_falschen_codes_insgesamt_verfallen_alle_offenen(anmeldung):
    """AC-4 (#109): GIVEN offene Kopplungs-Codes
    WHEN insgesamt 500 falsche Eingaben aus beliebigen Herkünften eingehen
    THEN verfallen alle offenen Codes, und der Zähler beginnt neu."""
    erster, zweiter = anmeldung.code_ausstellen()["code"], anmeldung.code_ausstellen()["code"]
    falsch = _falscher(erster, zweiter)
    for n in range(500):  # jede Herkunft höchstens zweimal: keine wird gesperrt
        abgelehnt(anmeldung.aufgabe_anlegen, falsch, GERAET, herkunft=f"198.51.100.{n // 2}")
    abgelehnt(anmeldung.aufgabe_anlegen, erster, GERAET, herkunft=BETREIBER)
    abgelehnt(anmeldung.aufgabe_anlegen, zweiter, GERAET, herkunft=BETREIBER)
    neuer = anmeldung.code_ausstellen()["code"]
    falsch = _falscher(neuer)
    for n in range(499):  # der Zähler hat neu begonnen: 499 reichen nicht
        abgelehnt(anmeldung.aufgabe_anlegen, falsch, GERAET, herkunft=f"203.0.113.{n // 2}")
    anmeldung.aufgabe_anlegen(neuer, GERAET, herkunft=BETREIBER)


def test_fehlversuchs_zaehler_bleibt_begrenzt(anmeldung):
    """AC-10 (#109): GIVEN mehr als 10 000 verschiedene Herkünfte
    WHEN sie nacheinander einen falschen Code eingeben
    THEN hat die Zähltabelle höchstens 10 000 Einträge, und eine Herkunft wird nach fünf Fehlern weiter gesperrt."""
    code = anmeldung.code_ausstellen()["code"]
    falsch = _falscher(code)
    for n in range(10_500):
        abgelehnt(anmeldung.aufgabe_anlegen, falsch, GERAET, herkunft=f"2001:db8:{n:x}::/64")
        if n % 500 == 499:  # alle 500 Fehler verfallen die Codes; ein neuer hält den Rest am Laufen
            code = anmeldung.code_ausstellen()["code"]
    assert len(anmeldung.fehlversuche) <= 10_000
    for _ in range(5):
        abgelehnt(anmeldung.aufgabe_anlegen, falsch, GERAET, herkunft=FREMD)
    abgelehnt(anmeldung.aufgabe_anlegen, code, GERAET, herkunft=FREMD)
    assert len(anmeldung.fehlversuche) <= 10_000
    anmeldung.aufgabe_anlegen(code, GERAET, herkunft=BETREIBER)


def test_aufgabe_zum_anlegen_traegt_den_geraetenamen_bis_zum_passkey(anmeldung, speicher):
    pk = Passkey()
    angelegt(anmeldung, pk, name="Tablet Igel")
    assert speicher.db.execute("SELECT name FROM passkeys").fetchone()[0] == "Tablet Igel"


# ---- Anlegen, Bestätigen, Abmelden ---------------------------------------------------------------------------------

def test_derselbe_passkey_wird_nicht_zweimal_angelegt(anmeldung, speicher):
    pk = Passkey()
    angelegt(anmeldung, pk)
    abgelehnt(angelegt, anmeldung, pk)
    assert zeilen(speicher, "passkeys") == 1


def test_bestaetigen_prueft_ohne_neue_sitzung(anmeldung, speicher):
    # Für die Bestätigungsseite des Konnektors (#54): Passkey prüfen, aber keine Sitzung anlegen.
    pk = Passkey()
    angelegt(anmeldung, pk)
    vorher = zeilen(speicher, "sitzungen")
    nummer = anmeldung.bestaetigen(pk.anmelden(anmeldung.aufgabe_anmelden()["aufgabe"]))
    assert nummer == speicher.db.execute("SELECT id FROM passkeys").fetchone()[0]
    assert zeilen(speicher, "sitzungen") == vorher
    abgelehnt(anmeldung.bestaetigen, pk.anmelden(anmeldung.aufgabe_anmelden()["aufgabe"], unterschreiber=Passkey().schluessel))


def test_abmelden_beendet_nur_diese_sitzung(anmeldung):
    pk = Passkey()
    erste = angelegt(anmeldung, pk)
    zweite = anmelden(anmeldung, pk)
    anmeldung.abmelden(erste)
    assert anmeldung.sitzung_pruefen(erste) is None
    assert anmeldung.sitzung_pruefen(zweite) is not None
    anmeldung.abmelden(erste)  # zweimal abmelden schadet nicht
    anmeldung.abmelden("gibt-es-nicht")


# ---- Sitzungen (AC-17) --------------------------------------------------------------------------------------------

def test_sitzung_pruefen_kennt_nur_echte_werte(anmeldung):
    sitzung = angelegt(anmeldung, Passkey())
    for wert in ("", None, sitzung[:-1], sitzung + "x", sitzung.upper() if sitzung != sitzung.upper() else sitzung.lower(),
                 "\udcff", "ä" * 43):
        assert anmeldung.sitzung_pruefen(wert) is None, wert


def test_sitzung_verfaellt_nach_vierzehn_tagen_ohne_gebrauch(anmeldung, uhr):
    sitzung = angelegt(anmeldung, Passkey())
    uhr.vor(days=13, hours=23)
    assert anmeldung.sitzung_pruefen(sitzung) is not None  # Gebrauch verlängert
    uhr.vor(days=13, hours=23)
    assert anmeldung.sitzung_pruefen(sitzung) is not None
    uhr.vor(days=14, seconds=1)
    assert anmeldung.sitzung_pruefen(sitzung) is None
    uhr.vor(seconds=-2)  # auch ein späterer Gebrauch belebt sie nicht wieder
    assert anmeldung.sitzung_pruefen(sitzung) is None


def test_sitzung_endet_spaetestens_neunzig_tage_nach_der_anmeldung(anmeldung, uhr):
    sitzung = angelegt(anmeldung, Passkey())
    for _ in range(6):
        uhr.vor(days=13)
        assert anmeldung.sitzung_pruefen(sitzung) is not None  # 78 Tage, regelmäßig benutzt
    uhr.vor(days=12)
    assert anmeldung.sitzung_pruefen(sitzung) is not None  # 90 Tage genau
    uhr.vor(seconds=1)
    assert anmeldung.sitzung_pruefen(sitzung) is None


def test_gebrauch_wird_hoechstens_stuendlich_geschrieben(anmeldung, speicher, uhr):
    sitzung = angelegt(anmeldung, Passkey())

    def zuletzt():
        return speicher.db.execute("SELECT zuletzt FROM sitzungen").fetchone()[0]

    anfang = zuletzt()
    uhr.vor(minutes=59)
    stand = speicher.stand()
    anmeldung.sitzung_pruefen(sitzung)
    assert zuletzt() == anfang
    assert speicher.stand() == stand  # bloßes Lesen zählt den Stand der Daten nicht weiter
    uhr.vor(minutes=2)
    anmeldung.sitzung_pruefen(sitzung)
    assert zuletzt() != anfang


# ---- Geräte (AC-22, AC-23) -----------------------------------------------------------------------------------------

def test_geraete_nennen_nur_was_zu_sehen_sein_darf(anmeldung, uhr):
    erstes, zweites = Passkey(), Passkey()
    sitzung = angelegt(anmeldung, erstes, name="Telefon Dachs")
    uhr.vor(hours=2)
    angelegt(anmeldung, zweites, name="Laptop Marder")
    liste = anmeldung.geraete(sitzung)
    assert [g["name"] for g in liste] == ["Telefon Dachs", "Laptop Marder"]
    for g in liste:
        assert set(g) == {"nummer", "name", "angelegt", "zuletzt", "entzogen", "aktuell"}
    assert [g["aktuell"] for g in liste] == [True, False]
    assert liste[0]["angelegt"] == "2026-12-23T09:00:00Z" and liste[1]["angelegt"] == "2026-12-23T11:00:00Z"
    assert all(g["entzogen"] is None for g in liste)
    text = str(liste)
    for pk in (erstes, zweites):
        assert pk.id not in text and pk.kennung.hex() not in text
        assert f"{pk.schluessel.public_key().public_numbers().x:064x}" not in text
    assert all(g["aktuell"] is False for g in anmeldung.geraete())


def test_entziehen_beendet_alle_sitzungen_nur_dieses_geraets(anmeldung, uhr):
    erstes, zweites = Passkey(), Passkey()
    a1 = angelegt(anmeldung, erstes)
    a2 = anmelden(anmeldung, erstes)
    b = angelegt(anmeldung, zweites)
    nummer = next(g["nummer"] for g in anmeldung.geraete(a1) if g["aktuell"])
    anmeldung.entziehen(nummer)
    assert anmeldung.sitzung_pruefen(a1) is None and anmeldung.sitzung_pruefen(a2) is None
    assert anmeldung.sitzung_pruefen(b) is not None
    abgelehnt(anmelden, anmeldung, erstes)
    abgelehnt(anmeldung.bestaetigen, erstes.anmelden(anmeldung.aufgabe_anmelden()["aufgabe"]))
    anmelden(anmeldung, zweites)
    eintrag = next(g for g in anmeldung.geraete() if g["nummer"] == nummer)
    assert eintrag["entzogen"] == "2026-12-23T09:00:00Z"
    with pytest.raises(Fehler) as f:
        anmeldung.entziehen(99999)
    assert f.value.code == "unbekannt"


# ---- Ohne Adresse der Instanz (AC-21) ------------------------------------------------------------------------------

def test_ohne_adresse_lehnt_jede_anmeldung_ab(speicher, uhr):
    ohne = Anmeldung(speicher, "", uhr=uhr)
    code = ohne.code_ausstellen()["code"]  # die Kommandozeile braucht die Adresse nicht
    abgelehnt(ohne.aufgabe_anmelden)
    abgelehnt(ohne.aufgabe_anlegen, code, GERAET)
    abgelehnt(ohne.anmelden, Passkey().anmelden(b64e(bytes(32))))
    abgelehnt(ohne.anlegen, Passkey().anlegen(b64e(bytes(32))))


# ---- Geheimnisse (AC-24) ------------------------------------------------------------------------------------------

def test_keine_geheimnisse_im_klartext_in_datenbank_und_protokoll(anmeldung, speicher, caplog):
    pk = Passkey()
    with caplog.at_level(logging.DEBUG):
        code = anmeldung.code_ausstellen()["code"]
        aufgabe = anmeldung.aufgabe_anlegen(code, GERAET)["aufgabe"]
        erste = anmeldung.anlegen(pk.anlegen(aufgabe))
        offen = anmeldung.aufgabe_anmelden()["aufgabe"]  # bleibt offen liegen
        zweite = anmelden(anmeldung, pk)
        neuer_code = anmeldung.code_ausstellen()["code"]
    geheim = [erste, zweite, aufgabe, offen, b64d(aufgabe).hex(), b64d(offen).hex()]
    abzug = "\n".join(speicher.db.iterdump())
    protokoll = "\n".join(e.getMessage() for e in caplog.records)
    for wert in geheim:
        assert wert not in abzug and wert.upper() not in abzug and wert not in protokoll, wert
    for wert in (code, neuer_code):
        assert not re.search(r"(?<!\d)" + wert + r"(?!\d)", protokoll)
        rows = speicher.db.execute("SELECT pruefwert FROM kopplungscodes").fetchall()
        assert all(wert != str(r[0]) for r in rows)
    pruefwerte = {str(r[0]) for r in speicher.db.execute("SELECT pruefwert FROM sitzungen")}
    assert erste not in pruefwerte and zweite not in pruefwerte
