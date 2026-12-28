"""Gruppen zum Entscheiden (#404): Was eine Gruppenkarte braucht, auch ohne gespeicherte Nachrichten. Alle Daten sind erfunden."""
import json

import pytest

import beispiel
from inbox import abruf_beeper, annahme_imessage
from inbox.regeln import Fehler

ANNA = "+491713920081"
BEN = "+491713920082"
CARLA = "+491713920083"


@pytest.fixture
def konten(speicher):
    return {"imessage": annahme_imessage.konto_einrichten(speicher),
            "whatsapp": abruf_beeper.konto_einrichten(speicher, "whatsapp")}


def karte(speicher, kennung):
    nummer = speicher.db.execute("SELECT id FROM unterhaltungen WHERE quelle_kennung = ?", (kennung,)).fetchone()[0]
    return next(g for g in speicher.gruppen() if g["id"] == nummer)


def test_karte_nennt_kanal_personen_zuletzt_und_mitglieder(speicher, konten):
    speicher.person_anlegen({"name": "Anna Berg", "kennungen": [{"art": "telefon", "wert": ANNA}]})
    speicher.gruppe_melden(konten["imessage"], {
        "kennung": "chat-ohne-namen", "titel": "", "zuletzt": "2026-12-20T18:00:00+01:00",
        "mitglieder": [{"art": "imessage", "wert": ANNA}, {"art": "imessage", "wert": BEN, "name": "Ben aus der Quelle"},
                       {"art": "imessage", "wert": CARLA}, {"art": "fax", "wert": "0815"}, {"art": "imessage", "wert": ""}]})
    g = karte(speicher, "chat-ohne-namen")
    assert (g["kanal"], g["personen"], g["zuletzt"], g["ausgewaehlt"]) == ("imessage", 4, "2026-12-20T17:00:00Z", None)
    # Person vor dem Namen der Quelle, sonst die Nummer selbst; Unbrauchbares fällt weg.
    assert g["mitglieder"] == ["Anna Berg", "Ben aus der Quelle", CARLA]


def test_unentschiedene_gruppe_erzeugt_keine_beteiligten_und_keine_personen(speicher, konten):
    personen = speicher.db.execute("SELECT COUNT(*) FROM personen").fetchone()[0]
    speicher.gruppe_melden(konten["imessage"], {"kennung": "chat-still", "titel": "Still",
                                                "mitglieder": [{"art": "imessage", "wert": ANNA}]})
    assert speicher.db.execute("SELECT COUNT(*) FROM beteiligte").fetchone()[0] == 0
    assert speicher.db.execute("SELECT COUNT(*) FROM personen").fetchone()[0] == personen
    assert speicher.db.execute("SELECT COUNT(*) FROM kennungen WHERE wert = ?", (ANNA,)).fetchone()[0] == 0


def test_eigene_kennung_ist_kein_mitglied_und_zuletzt_zaehlt_die_juengste(speicher, konten):
    speicher.eigene_kennung_anlegen({"art": "telefon", "wert": beispiel.ICH_TELEFON})
    melden = lambda **mehr: speicher.gruppe_melden(konten["imessage"], {"kennung": "chat-x", "titel": "X", **mehr})  # noqa: E731
    melden(mitglieder=[{"art": "imessage", "wert": beispiel.ICH_TELEFON}, {"art": "imessage", "wert": ANNA}],
           zuletzt="2026-12-20T10:00:00Z")
    melden(zuletzt="2026-12-01T10:00:00Z")  # älter: bleibt beim Jüngsten, Mitglieder bleiben
    g = karte(speicher, "chat-x")
    assert (g["mitglieder"], g["personen"], g["zuletzt"]) == ([ANNA], 2, "2026-12-20T10:00:00Z")
    melden(mitglieder=[{"art": "imessage", "wert": BEN}], personen=7)
    g = karte(speicher, "chat-x")
    assert (g["mitglieder"], g["personen"]) == ([BEN], 7)
    with pytest.raises(Fehler):
        melden(personen=0)


def test_reihenfolge_unentschiedene_zuletzt_aktiv_zuerst_ohne_aktivitaet_am_ende(speicher, konten):
    k = konten["imessage"]
    speicher.gruppe_melden(k, {"kennung": "a", "titel": "", "mitglieder": [{"art": "imessage", "wert": ANNA}]})
    speicher.gruppe_melden(k, {"kennung": "b", "titel": "Bastelkreis", "zuletzt": "2026-12-01T10:00:00Z"})
    speicher.gruppe_melden(k, {"kennung": "c", "titel": "", "zuletzt": "2026-12-24T10:00:00Z"})
    entschieden = speicher.gruppe_melden(k, {"kennung": "d", "titel": "Aaa entschieden", "zuletzt": "2026-12-27T10:00:00Z"})
    speicher.gruppe_waehlen(entschieden["id"], False)
    titel = [(g["titel"], g["zuletzt"]) for g in speicher.gruppen()]
    assert titel == [("", "2026-12-24T10:00:00Z"), ("Bastelkreis", "2026-12-01T10:00:00Z"), ("", None),
                     ("Aaa entschieden", "2026-12-27T10:00:00Z")]


def test_claude_bekommt_keine_mitglieder(speicher, konten):
    g = speicher.gruppe_melden(konten["imessage"], {"kennung": "chat-c", "titel": "C", "mitglieder": [{"art": "imessage", "wert": ANNA}]})
    speicher.gruppe_waehlen(g["id"], True)
    assert all("mitglieder" not in g for g in speicher.gruppen(fuer_claude=True))


def test_gewaehlte_gruppe_ohne_angaben_nimmt_die_gespeicherten_beteiligten(speicher, konten):
    g = speicher.gruppe_melden(konten["whatsapp"], {"kennung": "wa-g", "titel": "Chor"})
    speicher.gruppe_waehlen(g["id"], True)
    speicher.rohnachricht_aufnehmen(konten["whatsapp"], {
        "kennung": "m1", "zeit": "2026-12-22T09:00:00Z", "text": "Probe am Donnerstag",
        "von": {"art": "telefon", "wert": ANNA, "name": "Anna Berg"},
        "unterhaltung": {"kennung": "wa-g", "titel": "Chor", "art": "gruppe",
                         "beteiligte": [{"art": "telefon", "wert": ANNA, "name": "Anna Berg"}, {"art": "telefon", "wert": BEN, "name": "Ben Kurz"}]}})
    g = karte(speicher, "wa-g")
    assert (sorted(g["mitglieder"]), g["personen"], g["zuletzt"]) == (["Anna Berg", "Ben Kurz"], 3, "2026-12-22T09:00:00Z")


def test_direkter_chat_ueber_unentschiedener_leerer_gruppe_wird_eingelesen(speicher, konten):
    k = konten["whatsapp"]
    speicher.gruppe_melden(k, {"kennung": "mia", "titel": "Mia & Mia"})
    roh = {"kennung": "n1", "zeit": "2026-12-27T09:00:00Z", "text": "Hast du meine Nachricht?", "von": {"art": "telefon", "wert": ANNA},
           "unterhaltung": {"kennung": "mia", "titel": "Mia & Mia", "art": "direkt", "beteiligte": [{"art": "telefon", "wert": ANNA}]}}
    assert speicher.rohnachricht_aufnehmen(k, roh)["aufgenommen"] is True
    assert speicher.gruppen() == []
    # Über eine entschiedene Gruppe bestimmt der Betreiber: Sie bleibt Gruppe.
    g = speicher.gruppe_melden(k, {"kennung": "nein", "titel": "Nein"})
    speicher.gruppe_waehlen(g["id"], False)
    ergebnis = speicher.rohnachricht_aufnehmen(k, {**roh, "kennung": "n2", "unterhaltung": {**roh["unterhaltung"], "kennung": "nein"}})
    assert ergebnis["grund"] == "gruppe_nicht_ausgewaehlt"


def test_schema_stufe_59_hebt_alte_datenbank_an(tmp_path):
    from inbox import speicher as speicher_modul
    pfad = tmp_path / "alt.db"
    with pytest.MonkeyPatch.context() as m:
        m.setattr(speicher_modul, "SCHEMA", speicher_modul.SCHEMA[:58])
        alt = speicher_modul.Speicher(str(pfad))
        konto = annahme_imessage.konto_einrichten(alt)
        alt.gruppe_melden(konto, {"kennung": "alt", "titel": "Alt"})
        assert alt.gruppen()[0]["mitglieder"] == []
        alt.db.close()
    neu = speicher_modul.Speicher(str(pfad))
    neu.gruppe_melden(konto, {"kennung": "alt", "titel": "Alt", "mitglieder": [{"art": "imessage", "wert": ANNA}]})
    assert neu.gruppen()[0]["mitglieder"] == [ANNA]
    assert json.loads(neu.db.execute("SELECT gruppe_angaben FROM unterhaltungen").fetchone()[0])["personen"] == 2


# ---- Quellen -------------------------------------------------------------------------------------------------------

def test_imessage_stapel_meldet_gruppe_mit_teilnehmern_und_zeit(speicher, konten):
    from test_annahme_imessage import apple, zeile
    annahme_imessage._einliefern(speicher, konten["imessage"], [
        zeile(1, "eins", chat_identifier="chat-g", style=43, participants=[ANNA, BEN], handle=ANNA, date=apple("2026-12-20T10:00:00+00:00")),
        zeile(2, "zwei", chat_identifier="chat-g", style=43, participants=[ANNA, BEN, CARLA], handle=BEN, date=apple("2026-12-21T10:00:00+00:00"))])
    g = karte(speicher, "chat-g")
    assert (g["mitglieder"], g["personen"], g["zuletzt"], g["anzahl"]) == ([ANNA, BEN, CARLA], 4, "2026-12-21T10:00:00Z", 0)


async def test_imessage_gruppenliste_ohne_nachrichten(aiohttp_client, speicher, konten):
    from test_annahme_imessage import MIT, apple, einstellungen
    client = await aiohttp_client(annahme_imessage.app_bauen(einstellungen(), speicher, konten["imessage"]))
    antwort = await client.post(annahme_imessage.GRUPPEN, headers=MIT, json={"gruppen": [
        {"chat_identifier": "chat-alt", "display_name": "", "participants": [ANNA, BEN], "date": apple("2026-11-02T08:00:00+00:00")},
        {"chat_identifier": "", "display_name": "kaputt", "participants": [], "date": 1}]})
    assert antwort.status == 200 and await antwort.json() == {"gemeldet": 1}
    g = karte(speicher, "chat-alt")
    assert (g["mitglieder"], g["personen"], g["zuletzt"], g["titel"]) == ([ANNA, BEN], 3, "2026-11-02T08:00:00Z", "")
    assert speicher.db.execute("SELECT COUNT(*) FROM nachrichten").fetchone()[0] == 0
    assert (await client.post(annahme_imessage.GRUPPEN, headers=MIT, json={"gruppen": "x"})).status == 400
    assert (await client.post(annahme_imessage.GRUPPEN, headers=MIT, json={"gruppen": [{}] * 501})).status == 413


def test_beeper_chat_mit_zweimal_derselben_person_ist_direkt():
    ich = {"id": "@ich", "fullName": "Robin", "isSelf": True}
    mia = lambda n: {"id": f"@mia{n}", "fullName": "Mia Sommer", "phoneNumber": f"+49171392009{n}"}  # noqa: E731
    chat = lambda *andere, **mehr: {"type": "group", "participants": {"items": [ich, *andere], **mehr}}  # noqa: E731
    assert abruf_beeper._gruppe(chat(mia(1), mia(2))) is False
    assert abruf_beeper._gruppe(chat(mia(1), {"id": "@x", "fullName": "Mia sommer "})) is False
    assert abruf_beeper._gruppe(chat(mia(1), {"id": "@ida", "fullName": "Ida"})) is True
    assert abruf_beeper._gruppe(chat(mia(1), {"id": "@o", "fullName": ""})) is True
    assert abruf_beeper._gruppe(chat(mia(1), mia(2), hasMore=True)) is True
    assert abruf_beeper._gruppe(chat()) is True
    assert abruf_beeper._gruppe({"type": "single"}) is False
