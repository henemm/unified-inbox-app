"""Meldungen bei gehäuften Fehlanmeldungen und neuen Zugängen: Speicher und Zähler (docs/specs/fast/meldung-haeufung-zugaenge.md,
Issue #177). Alle Daten sind erfunden; Herkünfte nur aus den Dokumentationsnetzen (192.0.2.0/24, 198.51.100.0/24, 2001:db8::/32).

Schnittstelle, auf die sich diese Tests stützen (die Implementierung übernimmt die Namen):

  inbox/bremse.py
    HAEUFUNG_FEHLER = 5                       Fehlanmeldungen derselben Herkunft, ab denen gemeldet wird
    HAEUFUNG_FENSTER = 600                    Zeitfenster in Sekunden (10 Minuten)
    kurzwert(herkunft) -> str                 SHA-256 der Herkunft, die ersten 12 Hex-Zeichen (Schlüssel zum Entprellen)
    Haeufung(fehler, fenster_sekunden)        Zähler im Arbeitsspeicher, je Herkunft (Muster wie `Fehlversuche`)
      .fehler(herkunft, jetzt: float) -> int  zählt einen Fehler und gibt die Zahl der Fehler im Fenster zurück (mit diesem)

  inbox/speicher.py (neue Schemastufe, Tabelle `sicherheitsmeldungen`:
                     id, anlass, schluessel, anzahl, angelegt, zuletzt, quittiert)
    meldung_anlegen(anlass, schluessel, anzahl=1, jetzt=None) -> int
        anlass `fehlanmeldungen` oder `neuer_zugang` (sonst Fehler `eingabe`). Gibt es zu Anlass und Schlüssel schon eine
        offene Meldung, zählt sie um eins hoch und setzt `zuletzt`; sonst entsteht eine neue mit `anzahl`. Nummer zurück.
    meldungen_offen(fuer_claude=False) -> list[dict]
        offene Meldungen, neueste zuerst, je {id, anlass, anzahl, bezeichnung, zuletzt}; `fuer_claude` lehnt mit `nur_ich` ab.
    meldung_quittieren(meldung_id, jetzt=None) -> None
        setzt `quittiert`; unbekannte Nummer: Fehler `unbekannt`; schon quittiert: ohne Wirkung.
    oauth_zugang_anlegen(...)  legt zusätzlich eine Meldung `neuer_zugang` an (Schlüssel: Zugangsnummer).
    heute()["meldungen"]       == meldungen_offen(); `heute(fuer_claude=True)` hat keinen Schlüssel `meldungen`.
"""
import hashlib

import pytest

from inbox import bremse
from inbox import speicher as speicher_modul
from inbox.regeln import Fehler
from inbox.speicher import Speicher
from test_konnektor import _sichtbar, _verborgene_nachricht

FELDER = {"id", "anlass", "anzahl", "bezeichnung", "zuletzt"}
T1, T2, T3 = "2026-12-25T13:30:00Z", "2026-12-25T13:31:00Z", "2026-12-25T13:32:00Z"
KURZ_A, KURZ_B = "0123456789ab", "ba9876543210"


def _claude_zugang(speicher, bezeichnung="Claude Beispiel-App", jetzt=T3, nummer=1) -> int:
    """Ein Zugang der Claude-App, wie ihn der Austausch eines Codes anlegt (inbox/oauth.py)."""
    return speicher.oauth_zugang_anlegen(f"programm-{nummer}", bezeichnung, f"pruefwert-zugang-{nummer}", "2026-12-25T14:32:00Z",
                                         f"pruefwert-erneuerung-{nummer}", "2027-01-25T13:32:00Z", jetzt)


def _zeilen(speicher):
    return [dict(z) for z in speicher.db.execute("SELECT * FROM sicherheitsmeldungen ORDER BY id")]


# ---- Zähler: Schwelle und Fenster (AC-1, AC-3, AC-4) ------------------------------------------------------------------

def test_schwelle_und_fenster_stehen_fest():
    assert bremse.HAEUFUNG_FEHLER == 5
    assert bremse.HAEUFUNG_FENSTER == 600  # zehn Minuten, in Sekunden


def test_haeufung_zaehlt_je_herkunft_bis_zur_schwelle():
    # AC-1, AC-3
    h = bremse.Haeufung(bremse.HAEUFUNG_FEHLER, bremse.HAEUFUNG_FENSTER)
    eine, andere = "192.0.2.11", "192.0.2.12"
    assert [h.fehler(eine, 1000.0 + n) for n in range(4)] == [1, 2, 3, 4]
    assert [h.fehler(andere, 1010.0 + n) for n in range(4)] == [1, 2, 3, 4]  # getrennt gezählt
    assert h.fehler(eine, 1020.0) == 5


def test_haeufung_vergisst_fehler_ausserhalb_des_fensters():
    # AC-4
    h = bremse.Haeufung(bremse.HAEUFUNG_FEHLER, bremse.HAEUFUNG_FENSTER)
    herkunft = "198.51.100.30"
    for n in range(4):
        h.fehler(herkunft, 1000.0 + n)
    spaeter = 1003.0 + bremse.HAEUFUNG_FENSTER + 1
    assert h.fehler(herkunft, spaeter) == 1  # die vier frühen liegen außerhalb des Fensters
    assert [h.fehler(herkunft, spaeter + n) for n in range(1, 5)] == [2, 3, 4, 5]


def test_kurzwert_ist_sha256_ohne_adresse():
    # AC-8
    for herkunft in ("192.0.2.15", "2001:db8:77:1::/64"):
        wert = bremse.kurzwert(herkunft)
        assert wert == hashlib.sha256(herkunft.encode()).hexdigest()[:12]
        assert herkunft not in wert
    assert bremse.kurzwert("192.0.2.15") != bremse.kurzwert("192.0.2.16")


# ---- Speicher: Anlegen, Entprellen, Quittieren (AC-2, AC-5, AC-6, AC-7) ---------------------------------------------

def test_meldung_anlegen_und_offen_lesen(speicher):
    # AC-1
    nummer = speicher.meldung_anlegen("fehlanmeldungen", KURZ_A, anzahl=5, jetzt=T1)
    (m,) = speicher.meldungen_offen()
    assert set(m) == FELDER
    assert m == {"id": nummer, "anlass": "fehlanmeldungen", "anzahl": 5, "bezeichnung": None, "zuletzt": T1}
    (zeile,) = _zeilen(speicher)
    assert (zeile["schluessel"], zeile["angelegt"], zeile["quittiert"]) == (KURZ_A, T1, None)


def test_unbekannter_anlass_wird_abgelehnt(speicher):
    with pytest.raises(Fehler) as f:
        speicher.meldung_anlegen("irgendwas", KURZ_A, jetzt=T1)
    assert f.value.code == "eingabe"
    assert speicher.meldungen_offen() == []


def test_entprellen_zaehlt_die_offene_meldung_hoch(speicher):
    # AC-2
    nummer = speicher.meldung_anlegen("fehlanmeldungen", KURZ_A, anzahl=5, jetzt=T1)
    assert speicher.meldung_anlegen("fehlanmeldungen", KURZ_A, anzahl=5, jetzt=T2) == nummer
    assert speicher.meldung_anlegen("fehlanmeldungen", KURZ_A, jetzt=T3) == nummer
    (m,) = speicher.meldungen_offen()
    assert (m["id"], m["anzahl"], m["zuletzt"]) == (nummer, 7, T3)
    (zeile,) = _zeilen(speicher)
    assert zeile["angelegt"] == T1  # der Anfang bleibt


def test_andere_herkunft_oder_anderer_anlass_ist_eine_eigene_meldung(speicher):
    # AC-3
    a = speicher.meldung_anlegen("fehlanmeldungen", KURZ_A, anzahl=5, jetzt=T1)
    b = speicher.meldung_anlegen("fehlanmeldungen", KURZ_B, anzahl=5, jetzt=T2)
    assert a != b and len(speicher.meldungen_offen()) == 2


def test_neueste_zuerst(speicher):
    alt = speicher.meldung_anlegen("fehlanmeldungen", KURZ_A, anzahl=5, jetzt=T1)
    neu = speicher.meldung_anlegen("fehlanmeldungen", KURZ_B, anzahl=5, jetzt=T2)
    assert [m["id"] for m in speicher.meldungen_offen()] == [neu, alt]


def test_neuer_zugang_der_claude_app_meldet_sich_mit_bezeichnung(speicher):
    # AC-5
    zugang = _claude_zugang(speicher)
    (m,) = speicher.meldungen_offen()
    assert m == {"id": m["id"], "anlass": "neuer_zugang", "anzahl": 1, "bezeichnung": "Claude Beispiel-App", "zuletzt": T3}
    (zeile,) = _zeilen(speicher)
    assert zeile["schluessel"] == str(zugang)
    _claude_zugang(speicher, "Claude Zweite-App", nummer=2)
    assert [m["bezeichnung"] for m in speicher.meldungen_offen()] == ["Claude Zweite-App", "Claude Beispiel-App"]


def test_schluessel_zugang_des_betreibers_meldet_nicht(speicher):
    # AC-5
    speicher.zugang_anlegen("schluessel", "Claude Code am iMac")
    assert speicher.meldungen_offen() == []
    assert _zeilen(speicher) == []


def test_quittieren_schliesst_und_die_naechste_haeufung_meldet_neu(speicher):
    # AC-6, AC-7
    alt = speicher.meldung_anlegen("fehlanmeldungen", KURZ_A, anzahl=5, jetzt=T1)
    speicher.meldung_quittieren(alt, jetzt=T2)
    assert speicher.meldungen_offen() == []
    (zeile,) = _zeilen(speicher)
    assert zeile["quittiert"] == T2
    speicher.meldung_quittieren(alt, jetzt=T3)  # schon quittiert: ohne Wirkung
    assert _zeilen(speicher)[0]["quittiert"] == T2
    neu = speicher.meldung_anlegen("fehlanmeldungen", KURZ_A, anzahl=5, jetzt=T3)
    assert neu != alt
    (m,) = speicher.meldungen_offen()
    assert (m["id"], m["anzahl"], m["zuletzt"]) == (neu, 5, T3)


def test_quittieren_unbekannter_nummer(speicher):
    # AC-7
    for nummer in (1, 999):
        with pytest.raises(Fehler) as f:
            speicher.meldung_quittieren(nummer)
        assert f.value.code == "unbekannt"


def test_claude_sieht_keine_meldungen(speicher):
    # AC-7
    speicher.meldung_anlegen("fehlanmeldungen", KURZ_A, anzahl=5, jetzt=T1)
    _claude_zugang(speicher)
    with pytest.raises(Fehler) as f:
        speicher.meldungen_offen(fuer_claude=True)
    assert f.value.code == "nur_ich"
    assert "meldungen" not in speicher.heute(fuer_claude=True)
    assert speicher.heute()["meldungen"] == speicher.meldungen_offen()
    assert len(speicher.heute()["meldungen"]) == 2


def test_in_der_datenbank_steht_nur_der_kurzwert(speicher):
    # AC-8
    herkunft = "192.0.2.15"
    speicher.meldung_anlegen("fehlanmeldungen", bremse.kurzwert(herkunft), anzahl=5, jetzt=T1)
    inhalt = "\n".join(speicher.db.iterdump())
    assert bremse.kurzwert(herkunft) in inhalt and herkunft not in inhalt


# ---- Schemastufe (AC-11) ----------------------------------------------------------------------------------------

def test_bestehende_datenbank_bekommt_die_meldungsstufe_ohne_verlust(tmp_path, monkeypatch):
    # AC-11
    stufe = next((i for i, sql in enumerate(speicher_modul.SCHEMA) if "sicherheitsmeldungen" in sql), None)
    assert stufe is not None, "keine Schemastufe mit der Tabelle sicherheitsmeldungen"
    pfad = str(tmp_path / "inbox.sqlite")
    with monkeypatch.context() as m:
        m.setattr(speicher_modul, "SCHEMA", speicher_modul.SCHEMA[:stufe])
        alt = Speicher(pfad)
        alt.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"})
        alt.zugang_anlegen("schluessel", "Claude Code am iMac")
        assert alt.db.execute("PRAGMA user_version").fetchone()[0] == stufe
        alt.schliessen()
    s = Speicher(pfad)
    try:
        assert s.db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA)
        assert len(s.konten()) == 1 and [z["bezeichnung"] for z in s.zugaenge()] == ["Claude Code am iMac"]
        assert s.meldungen_offen() == []  # der alte Zugang meldet nicht nachträglich
        s.meldung_anlegen("fehlanmeldungen", KURZ_A, anzahl=5, jetzt=T1)
        assert len(s.meldungen_offen()) == 1
    finally:
        s.schliessen()


# ---- F002 (B6): nur sichtbare verworfene Einträge blockieren (AC-10) ----------------------------------------------

def test_unsichtbarer_verworfener_eintrag_blockiert_kein_neues_anlegen(monat):
    # AC-10
    speicher, _ = monat
    u, n = _sichtbar(speicher)
    alt = speicher.einordnung_setzen("einschaetzung", {"unterhaltung": u}, "wichtig", "Frist", n[:1])
    speicher.einordnung_verwerfen(alt["id"])
    with pytest.raises(Fehler) as f:  # sichtbar verworfen: blockiert wie bisher
        speicher.einordnung_setzen("einschaetzung", {"unterhaltung": u}, "wichtig", "Frist", n[:1])
    assert f.value.code == "verworfen_bekannt"
    # Ein Beleg gehört nachträglich zu einem für Claude ausgenommenen Konto: der Eintrag ist für Claude unsichtbar.
    speicher.db.execute("INSERT INTO belege (einordnung_id, nachricht_id) VALUES (?, ?)", (alt["id"], _verborgene_nachricht(speicher)))
    neu = speicher.einordnung_setzen("einschaetzung", {"unterhaltung": u}, "wichtig", "Frist", n[:1])
    assert neu["id"] != alt["id"]
    stand = dict(speicher.db.execute("SELECT id, stand FROM einordnungen WHERE id IN (?, ?)", (alt["id"], neu["id"])).fetchall())
    assert stand == {alt["id"]: "verworfen", neu["id"]: "gilt"}  # der unsichtbare bleibt unverändert
