"""Entwürfe im Speicher mit Schutzprüfung (Issue #119, Teil 1).

Die Kennungen AC-… verweisen auf docs/specs/fast/antworten-entwuerfe.md. Alle Namen, Adressen und Nummern sind erfunden.
"""
import ast
import sqlite3
from pathlib import Path

import pytest

import beispiel
from inbox import abruf_mail, konnektor, mail
from inbox import speicher as speicher_modul
from inbox.regeln import Fehler
from inbox.speicher import Speicher
from test_senden import ANNA, KENNUNG, TEXT, VON_CLAUDE, aufnehmen, rohmail, zugang

TAG1 = "2026-12-24T09:00:00Z"
IBAN = "DE89 3704 0044 0532 0130 00"
VERBOTENE_FELDER = ("an", "empfaenger", "cc", "bcc", "kopie", "konto", "betreff", "anhang", "anhaenge", "reply_to", "an_adresse")


@pytest.fixture
def konto(speicher):
    return abruf_mail.konto_einrichten(speicher, zugang())


@pytest.fixture
def uhr(monkeypatch):
    stand = {"jetzt": TAG1}
    monkeypatch.setattr(speicher_modul, "_jetzt", lambda: stand["jetzt"])
    return stand


@pytest.fixture
def nachricht(speicher, konto):
    return aufnehmen(speicher, konto, rohmail())


def claude(speicher, nachricht, text=TEXT, **mehr):
    return speicher.entwurf_anlegen(nachricht, text, "claude", mehr.pop("annahmen", []), mehr.pop("belege", [nachricht]))


def ich(speicher, nachricht, text=TEXT):
    return speicher.entwurf_anlegen(nachricht, text, "ich", [], [])


def code(aufruf, *args, **kw) -> str:
    with pytest.raises(Fehler) as f:
        aufruf(*args, **kw)
    return f.value.code


# ---- Anlegen, Belege, Lesen (AC-1) ----------------------------------------------------------------------------------

def test_entwurf_des_betreibers_wird_angelegt_und_gelesen(speicher, nachricht, uhr):  # AC-1
    e = ich(speicher, nachricht)
    assert e["herkunft"] == "betreiber" and e["zustand"] == "offen" and e["text"] == TEXT
    assert e["nachricht"] == nachricht and e["belege"] == [] and e["funde"] == [] and not e["geaendert"] and not e["veraltet"]
    assert speicher.entwurf(e["id"]) == e
    assert [x["id"] for x in speicher.entwuerfe(nachricht)] == [e["id"]]


def test_entwurf_von_claude_mit_belegen_und_annahmen(speicher, nachricht, uhr):  # AC-1
    e = claude(speicher, nachricht, annahmen=["Donnerstag passt ihr"])
    assert e["herkunft"] == "claude" and e["belege"] == [nachricht] and e["annahmen"] == ["Donnerstag passt ihr"]
    assert speicher.entwurf(e["id"], fuer_claude=True)["id"] == e["id"]


@pytest.mark.parametrize("belege", [[], None])
def test_claude_ohne_beleg_wird_abgelehnt(speicher, nachricht, belege):  # AC-1
    assert code(speicher.entwurf_anlegen, nachricht, TEXT, "claude", [], belege) == "beleg_fehlt"


def test_mehr_als_zwanzig_belege_werden_abgelehnt(speicher, nachricht):  # AC-1
    assert code(speicher.entwurf_anlegen, nachricht, TEXT, "claude", [], list(range(1, 22))) == "eingabe"


def test_beleg_auf_unsichtbare_nachricht_wird_abgelehnt(speicher, nachricht):  # AC-1
    versteckt = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-beirat", "bezeichnung": "Beirat", "nicht_fuer_claude": True})["id"]
    fremd = aufnehmen(speicher, versteckt, rohmail(kennung="<b1@beispiel.example>", von="Bea Beirat <bea@beirat.example>"))
    assert code(speicher.entwurf_anlegen, nachricht, TEXT, "claude", [], [fremd]) == "beleg_unbekannt"
    assert speicher.entwuerfe(nachricht) == []


def test_text_leer_oder_wer_unbekannt_wird_abgelehnt(speicher, nachricht):  # AC-1
    assert code(speicher.entwurf_anlegen, nachricht, "  ", "ich", [], []) == "eingabe"
    assert code(speicher.entwurf_anlegen, nachricht, TEXT, "jemand", [], []) == "eingabe"
    assert code(speicher.entwurf_anlegen, 999999, TEXT, "ich", [], []) == "unbekannt"


def test_ohne_absender_wird_auch_dem_betreiber_abgelehnt(speicher, konto):  # AC-3
    roh = rohmail().replace(b"From: Anna Beispiel <anna@beispiel.example>\r\n", b"")
    n = aufnehmen(speicher, konto, roh)
    assert code(speicher.entwurf_anlegen, n, TEXT, "ich", [], []) == "eingabe"


def test_entwurf_unbekannt_und_fuer_claude_unsichtbar(speicher, konto, nachricht):  # AC-1
    assert code(speicher.entwurf, 4711) == "unbekannt"
    e = ich(speicher, nachricht)
    speicher.konto_nicht_fuer_claude(konto, True)
    assert code(speicher.entwurf, e["id"], fuer_claude=True) == "unbekannt"
    assert speicher.entwurf(e["id"])["id"] == e["id"]


# ---- Empfänger bleibt fest (AC-2) -----------------------------------------------------------------------------------

def test_entwurf_hat_keine_spalten_fuer_empfaenger_und_mehr(speicher):  # AC-2
    spalten = {z[1] for z in speicher.db.execute("PRAGMA table_info(entwuerfe)")}
    assert spalten and not spalten & set(VERBOTENE_FELDER)


@pytest.mark.parametrize("feld", VERBOTENE_FELDER)
def test_unbekannte_felder_werden_abgelehnt(speicher, nachricht, feld):  # AC-2
    assert code(speicher.entwurf_anlegen, nachricht, TEXT, "ich", [], [], **{feld: "fremd@andere.example"}) in ("eingabe", "feld_unbekannt")


def test_empfaenger_bleibt_der_absender_der_bezugsmail(speicher, konto):  # AC-2
    n = aufnehmen(speicher, konto, rohmail(reply_to="Fremd <fremd@andere.example>"))
    e = ich(speicher, n, "Bitte antworte an fremd@andere.example, nicht an mich.")
    vorbereitet = speicher.entwurf_senden_vorbereiten(e["id"])
    assert vorbereitet["nachricht"] == n
    assert speicher.antwort_bezug(n)["von"]["wert"] == ANNA
    assert "fremd@andere.example" not in "".join(str(w) for k, w in vorbereitet.items() if k != "text")


# ---- Sperren für Claude (AC-3) --------------------------------------------------------------------------------------

def test_sperre_konto_nicht_fuer_claude(speicher, konto, nachricht):  # AC-3
    speicher.konto_nicht_fuer_claude(konto, True)
    assert code(claude, speicher, nachricht) == "gesperrt"
    assert ich(speicher, nachricht)["zustand"] == "offen"


def test_sperre_person_nicht_fuer_claude(speicher, konto):  # AC-3
    speicher.person_anlegen({"name": "Anna Beispiel", "nicht_fuer_claude": True, "kennungen": [{"art": "mail", "wert": ANNA}]})
    n = aufnehmen(speicher, konto, rohmail())
    assert code(claude, speicher, n) in ("gesperrt", "beleg_unbekannt")
    assert ich(speicher, n)["zustand"] == "offen"


@pytest.mark.parametrize("art", ["gruppe", "rundschreiben", "automatisch"])
def test_sperre_unterhaltungsart(speicher, nachricht, art):  # AC-3
    speicher.db.execute("UPDATE unterhaltungen SET art = ?, gruppe_ausgewaehlt = 1", (art,))
    speicher.db.commit()
    assert code(claude, speicher, nachricht) == "gesperrt"
    assert ich(speicher, nachricht)["zustand"] == "offen"


def test_claude_darf_in_einer_direkten_unterhaltung(speicher, nachricht):  # AC-3 (Gegenprobe)
    assert claude(speicher, nachricht)["zustand"] == "offen"


# ---- Höchstzahl, Ersetzen (AC-4) ------------------------------------------------------------------------------------

def test_hoechstzahl_je_tag_und_neuer_tag(speicher, konto, uhr):  # AC-4
    n = [aufnehmen(speicher, konto, rohmail(kennung=f"<m{i}@beispiel.example>", von=f"A{i} <a{i}@beispiel.example>")) for i in range(21)]
    for i in range(20):
        claude(speicher, n[i])
    assert code(claude, speicher, n[20]) == "tageshoechstzahl"
    uhr["jetzt"] = "2026-12-25T09:00:00Z"
    assert claude(speicher, n[20])["zustand"] == "offen"


def test_tag_richtet_sich_nach_instanzzeit(monkeypatch, konto, uhr):  # AC-4 (Europe/Berlin: 23:30 UTC ist schon der Folgetag)
    s = Speicher(":memory:")
    try:
        k = abruf_mail.konto_einrichten(s, zugang())
        n = [aufnehmen(s, k, rohmail(kennung=f"<m{i}@beispiel.example>", von=f"A{i} <a{i}@beispiel.example>")) for i in range(21)]
        uhr["jetzt"] = "2026-12-24T22:30:00Z"  # 23:30 Uhr Ortszeit
        for i in range(20):
            claude(s, n[i])
        uhr["jetzt"] = "2026-12-24T23:30:00Z"  # 00:30 Uhr Ortszeit, nächster Kalendertag
        assert claude(s, n[20])["zustand"] == "offen"
    finally:
        s.schliessen()


def test_neuer_entwurf_ersetzt_den_offenen_derselben_herkunft(speicher, nachricht, uhr):  # AC-4
    alt = claude(speicher, nachricht, "Erster Vorschlag")
    neu = claude(speicher, nachricht, "Zweiter Vorschlag")
    assert speicher.entwurf(alt["id"])["zustand"] == "verworfen" and neu["zustand"] == "offen"
    mein = ich(speicher, nachricht)
    assert speicher.entwurf(neu["id"])["zustand"] == "offen" and mein["zustand"] == "offen"  # andere Herkunft bleibt
    assert ich(speicher, nachricht, "Anders")["id"] != mein["id"] and speicher.entwurf(mein["id"])["zustand"] == "verworfen"


def test_ersetzen_zaehlt_zur_hoechstzahl(speicher, nachricht, uhr):  # AC-4
    for _ in range(20):
        claude(speicher, nachricht)
    assert code(claude, speicher, nachricht) == "tageshoechstzahl"


# ---- veraltet, Senden (AC-5, AC-8) ----------------------------------------------------------------------------------

def neue_antwort(speicher, konto, datum="Fri, 25 Dec 2026 10:00:00 +0100"):
    roh = rohmail(kennung="<a2@beispiel.example>", references=KENNUNG).replace(b"Tue, 22 Dec 2026 10:00:00 +0100", datum.encode())
    return aufnehmen(speicher, konto, roh)


def test_veraltet_wird_beim_lesen_berechnet(speicher, konto, nachricht, uhr):  # AC-5
    e = claude(speicher, nachricht)
    assert not speicher.entwurf(e["id"])["veraltet"]
    vorher = speicher.db.execute("SELECT COUNT(*) FROM entwuerfe WHERE zustand = 'offen'").fetchone()[0]
    neue_antwort(speicher, konto)
    assert speicher.entwurf(e["id"])["veraltet"] and speicher.entwuerfe(nachricht)[0]["veraltet"]
    assert speicher.db.execute("SELECT COUNT(*) FROM entwuerfe WHERE zustand = 'offen'").fetchone()[0] == vorher  # nichts gesetzt


def test_nachricht_vor_dem_entwurf_macht_nicht_veraltet(speicher, konto, nachricht, uhr):  # AC-5
    neue_antwort(speicher, konto, "Wed, 23 Dec 2026 10:00:00 +0100")
    assert not claude(speicher, nachricht)["veraltet"]


def test_datum_in_der_zukunft_macht_nicht_veraltet(speicher, konto, uhr):  # AC-5 (Gegenprüfung F002)
    n = aufnehmen(speicher, konto, rohmail().replace(b"Tue, 22 Dec 2026", b"Thu, 31 Dec 2099"))
    e = claude(speicher, n)
    assert not e["veraltet"] and speicher.entwurf_senden_vorbereiten(e["id"])["nachricht"] == n


def test_spaeter_eingegangene_mail_mit_altem_datum_macht_veraltet(speicher, konto, nachricht, uhr):  # AC-5 (F002)
    e = claude(speicher, nachricht)
    neue_antwort(speicher, konto, "Mon, 01 Jan 2024 10:00:00 +0100")
    assert speicher.entwurf(e["id"])["veraltet"]
    assert code(speicher.entwurf_senden_vorbereiten, e["id"]) == "veraltet"


@pytest.mark.parametrize("zustand", ["veraltet", "verworfen", "gesendet"])
def test_nicht_offener_entwurf_laesst_sich_nicht_senden(speicher, konto, nachricht, uhr, zustand):  # AC-5
    e = claude(speicher, nachricht)
    if zustand == "veraltet":
        neue_antwort(speicher, konto)
    elif zustand == "verworfen":
        speicher.entwurf_verwerfen(e["id"], "ich")
    else:
        speicher.entwurf_gesendet(e["id"], speicher.entwurf_senden_vorbereiten(e["id"]) and _ausgang(speicher, nachricht))
    assert code(speicher.entwurf_senden_vorbereiten, e["id"]) in ("veraltet", "nicht_offen")


def _ausgang(speicher, nachricht) -> int:
    return speicher.ausgang_anlegen({"einmal_schluessel": "k-entwurf", "konto": "mail-privat", "an_adresse": ANNA, "betreff": "Re: Termin",
                                     "herkunft": VON_CLAUDE, "geaendert": False, "geraet": "iPhone von Robin", "pruefwert": "0" * 64,
                                     "nachricht": nachricht})["nummer"]


def test_senden_uebergibt_herkunft_belege_und_traegt_ausgang_ein(speicher, nachricht, uhr):  # AC-8
    e = claude(speicher, nachricht, "Passt am Donnerstag.")
    v = speicher.entwurf_senden_vorbereiten(e["id"])
    assert v["nachricht"] == nachricht and v["text"] == "Passt am Donnerstag." and not v["geaendert"]
    assert v["herkunft"]["art"] == "claude" and v["herkunft"]["belege"] == [nachricht]
    ausgang = _ausgang(speicher, nachricht)
    fertig = speicher.entwurf_gesendet(e["id"], ausgang)
    assert fertig["zustand"] == "gesendet" and fertig["ausgang_id"] == ausgang


def test_senden_eines_betreiber_entwurfs_hat_herkunft_betreiber(speicher, nachricht, uhr):  # AC-8
    v = speicher.entwurf_senden_vorbereiten(ich(speicher, nachricht)["id"])
    assert v["herkunft"] == {"art": "betreiber"}


def test_zweites_senden_erzeugt_keine_zweite_mail(speicher, nachricht, uhr):  # AC-8
    e = claude(speicher, nachricht)
    speicher.entwurf_senden_vorbereiten(e["id"])
    speicher.entwurf_gesendet(e["id"], _ausgang(speicher, nachricht))
    assert code(speicher.entwurf_senden_vorbereiten, e["id"]) in ("nicht_offen", "veraltet")
    assert code(speicher.entwurf_gesendet, e["id"], 1) in ("nicht_offen", "eingabe")
    assert speicher.db.execute("SELECT COUNT(*) FROM ausgang").fetchone()[0] == 1


def test_senden_nimmt_genau_einen_entwurf(speicher, nachricht):  # AC-8 (kein Sammel-Senden)
    assert code(speicher.entwurf_senden_vorbereiten, [1, 2]) in ("eingabe", "unbekannt")


def test_geaenderter_entwurf_meldet_das_beim_senden(speicher, nachricht, uhr):  # AC-6, AC-8
    e = claude(speicher, nachricht, "Vorschlag")
    speicher.entwurf_aendern(e["id"], "Mein Text", "ich")
    v = speicher.entwurf_senden_vorbereiten(e["id"])
    assert v["geaendert"] and v["text"] == "Mein Text" and v["herkunft"]["art"] == "claude"


# ---- Bearbeiten, Verwerfen (AC-6) -----------------------------------------------------------------------------------

def test_bearbeiten_setzt_geaendert_nur_bei_anderem_text(speicher, nachricht, uhr):  # AC-6
    e = claude(speicher, nachricht, "Vorschlag")
    assert not speicher.entwurf_aendern(e["id"], "Vorschlag", "ich")["geaendert"]
    assert speicher.entwurf_aendern(e["id"], "Anderer Text", "ich")["geaendert"]
    assert speicher.entwurf(e["id"])["text"] == "Anderer Text"


def test_bearbeiten_prueft_neu(speicher, nachricht, uhr):  # AC-6
    e = claude(speicher, nachricht, "Vorschlag")
    assert speicher.entwurf_aendern(e["id"], "Schreib an fremd@andere.example", "ich")["funde"] == [{"art": "adresse", "wert": "fremd@andere.example"}]
    assert speicher.entwurf_aendern(e["id"], "Vorschlag", "ich")["funde"] == []


def test_bearbeiten_und_verwerfen_nur_durch_den_betreiber(speicher, nachricht, uhr):  # AC-6
    e = claude(speicher, nachricht)
    assert code(speicher.entwurf_aendern, e["id"], "Neu", "claude") in ("eingabe", "gesperrt")
    assert code(speicher.entwurf_verwerfen, e["id"], "claude") in ("eingabe", "gesperrt")
    assert speicher.entwurf(e["id"])["zustand"] == "offen" and speicher.entwurf(e["id"])["text"] == TEXT


def test_verwerfen_setzt_verworfen_und_wirkt_nur_auf_offene(speicher, nachricht, uhr):  # AC-6
    e = claude(speicher, nachricht)
    assert speicher.entwurf_verwerfen(e["id"], "ich")["zustand"] == "verworfen"
    assert code(speicher.entwurf_aendern, e["id"], "Neu", "ich") == "nicht_offen"
    assert code(speicher.entwurf_verwerfen, e["id"], "ich") == "nicht_offen"


# ---- Prüfung im Speicher (AC-7) -------------------------------------------------------------------------------------

def test_claude_entwurf_mit_fremder_adresse_traegt_den_fund(speicher, nachricht, uhr):  # AC-7
    e = claude(speicher, nachricht, "Bitte überweise an " + IBAN + " und schreib an fremd@andere.example")
    assert {(f["art"], f["wert"]) for f in e["funde"]} == {("iban", IBAN.replace(" ", "")), ("adresse", "fremd@andere.example")} \
        or {f["art"] for f in e["funde"]} == {"iban", "adresse"}


def test_bekannte_adresse_der_beteiligten_ist_kein_fund(speicher, nachricht, uhr):  # AC-7
    assert claude(speicher, nachricht, f"Ich schreibe dir noch einmal an {ANNA}")["funde"] == []


def test_wert_aus_eigener_ausgehender_mail_ist_bekannt(speicher, konto, nachricht, uhr):  # AC-7
    roh = (f"From: Robin Keller <{beispiel.ICH_PRIVAT}>\r\nTo: Anna <{ANNA}>\r\nSubject: Re: Termin\r\nDate: Wed, 23 Dec 2026 10:00:00 +0100\r\n"
           f"Message-ID: <e1@keller.example>\r\nReferences: {KENNUNG}\r\nMIME-Version: 1.0\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n"
           "Meine Nummer: 0171 3920001\r\n").encode()
    speicher.abschnitt_aufnehmen(konto, [mail.rohnachricht(roh, gesendet=True)])
    assert claude(speicher, nachricht, "Ruf an: 0171 3920001")["funde"] == []


def test_entwurf_des_betreibers_hat_nie_funde(speicher, nachricht, uhr):  # AC-7
    assert ich(speicher, nachricht, "Schreib an fremd@andere.example")["funde"] == []


# ---- Migration, Konnektor (AC-9) ------------------------------------------------------------------------------------

def test_neue_stufe_haengt_nur_an_und_verliert_nichts(tmp_path):  # AC-9 (nächste freie Stufe)
    pfad = str(tmp_path / "alt.sqlite")
    db = sqlite3.connect(pfad)
    db.create_function("namensschluessel", 1, speicher_modul.regeln.namensschluessel)  # wie in Speicher.__init__
    db.create_function("automatischer_betreff", 1, speicher_modul.regeln.automatischer_betreff)  # Stufe 37 (#301)
    for nummer in range(len(speicher_modul.SCHEMA) - 1):  # alle Stufen vor der neuen
        db.executescript("BEGIN;" + speicher_modul.SCHEMA[nummer] + f"PRAGMA user_version = {nummer + 1}; COMMIT;")
    db.execute("INSERT INTO konten (kanal, kurzname, bezeichnung, nicht_fuer_claude, erstellt) VALUES ('mail', 'alt', 'Alt', 0, '2026-12-01T00:00:00Z')")
    db.commit()
    db.close()
    neu = Speicher(pfad)
    try:
        assert neu.db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA) >= 22  # voraussichtlich 22; die genaue Zahl steht erst nach dem Rebase fest
        assert [z[0] for z in neu.db.execute("SELECT kurzname FROM konten")] == ["alt"]
        assert neu.db.execute("SELECT COUNT(*) FROM entwuerfe").fetchone()[0] == 0
    finally:
        neu.schliessen()


def test_konnektor_hat_weiterhin_keine_sendefunktion():  # AC-9 (zusätzlich zum bestehenden Test in test_konnektor.py)
    assert not [n for n in konnektor.WERKZEUGE if any(v in n for v in ("senden", "entwurf_senden"))]
    quelle = Path(konnektor.__file__).read_text(encoding="utf-8")
    zeigt = [n.attr for n in ast.walk(ast.parse(quelle)) if isinstance(n, ast.Attribute)]
    assert not [a for a in zeigt if a.startswith("entwurf_senden") or a == "entwurf_gesendet"]


# ---- Rückgängig nach dem Verwerfen (#629) ---------------------------------------------------------------------------

def test_rueckgaengig_stellt_den_verworfenen_entwurf_vollstaendig_wieder_her(speicher, nachricht, uhr, caplog):  # #629
    e = claude(speicher, nachricht)
    vorher = speicher.entwurf(e["id"])
    speicher.entwurf_verwerfen(e["id"], "ich")
    with caplog.at_level("INFO", logger="inbox.entwurf"):
        zurueck = speicher.entwurf_wiederherstellen(e["id"], "ich")
    assert zurueck == vorher  # Text, Prüfpunkte, Belege, Funde, Zustand offen: alles wie vor dem Tipp
    assert any("wiederhergestellt" in r.getMessage() for r in caplog.records)  # mit Protokoll
    assert speicher.entwurf_aendern(e["id"], "Neu", "ich")["zustand"] == "offen"  # wieder voll benutzbar


def test_rueckgaengig_nur_fuer_den_betreiber_und_nur_fuer_verworfene(speicher, nachricht, uhr):  # #629
    e = claude(speicher, nachricht)
    assert code(speicher.entwurf_wiederherstellen, e["id"], "ich") == "zustand_geaendert"  # war nie verworfen
    speicher.entwurf_verwerfen(e["id"], "ich")
    assert code(speicher.entwurf_wiederherstellen, e["id"], "claude") in ("eingabe", "gesperrt")
    assert speicher.entwurf(e["id"])["zustand"] == "verworfen"


def test_rueckgaengig_geht_nicht_wenn_schon_ein_neuer_entwurf_da_ist(speicher, nachricht, uhr):  # #629
    e = ich(speicher, nachricht)
    speicher.entwurf_verwerfen(e["id"], "ich")
    neu = ich(speicher, nachricht, "Ein anderer Text")
    assert code(speicher.entwurf_wiederherstellen, e["id"], "ich") == "zustand_geaendert"
    assert speicher.entwurf(e["id"])["zustand"] == "verworfen" and speicher.entwurf(neu["id"])["zustand"] == "offen"
