"""Kurzfassung in der Zeile des Eingangs (docs/specs/fast/eingang-kurzfassung.md, #175). Alle Daten sind erfunden."""
import pytest

from inbox import regeln, texte, texte_de, texte_en
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.speicher import Speicher
from test_dienst import MIT, SCHLUESSEL

PROTOKOLL = "[INFO] ==== Backup gestartet ====\n[INFO] Sichere /daten\n[INFO] Freier Speicher 700 GB\n[INFO] ==== fertig ===="
FEHLER = "2026-12-25 02:41:07 [ERROR] Ping heimserver fehlgeschlagen (3 von 3)\n2026-12-25 02:41:08 [INFO] Prüfung wiederholt in 60 s"


def kurz(titel="", text="", kanal="mail", richtung="eingehend", art="direkt"):
    return regeln.kurzfassung(titel, text, kanal, richtung, art)


def test_protokoll_ohne_fehler():  # AC-1
    k = kurz("Sicherung Heimserver", PROTOKOLL, art="automatisch")
    assert (k["art"], k["zeilen"], k["fehler"], k["text"], k["marke"]) == ("protokoll", 4, 0, "", "")


def test_protokoll_mit_fehler_nennt_die_erste_fehlerzeile_und_die_marke():  # AC-1
    k = kurz("Überwachung", FEHLER, art="automatisch")
    assert (k["art"], k["zeilen"], k["fehler"], k["marke"]) == ("protokoll", 2, 1, "fehler")
    assert k["text"] == "Ping heimserver fehlgeschlagen (3 von 3)"


def test_protokoll_fehlerzeile_ohne_text():  # AC-1, Adversary F001: kein hängender Gedankenstrich
    k = kurz("x", "[error]\n[info]", art="automatisch")
    assert (k["art"], k["zeilen"], k["fehler"], k["text"], k["marke"]) == ("protokoll", 2, 1, "", "fehler")
    k = kurz("x", "[ERROR]\n[ERROR] Platte voll\n[INFO] weiter", art="automatisch")
    assert (k["fehler"], k["text"]) == (2, "Platte voll")  # die erste Fehlerzeile mit Text
    for texte_ in (texte_de.TEXTE, texte_en.TEXTE):
        assert "–" not in texte_["web.kurz.protokoll_fehler_ohne_text"]


def test_protokoll_mit_stufen_in_einer_zeile():  # AC-1
    k = kurz("Sicherung", " ".join(PROTOKOLL.split("\n")), art="automatisch")
    assert (k["art"], k["zeilen"], k["fehler"]) == ("protokoll", 4, 0)


def test_normaler_text_mit_info_ist_kein_protokoll():  # AC-1
    k = kurz("Hallo", "Info: Treffen am Dienstag.\nBitte Bescheid geben.")
    assert k["art"] == "mail"


def test_kurzer_chat_wortlich_langer_gekuerzt():  # AC-2
    assert kurz(text="Hast du kurz Zeit?", kanal="signal")["text"] == "Hast du kurz Zeit?"
    lang = kurz(text="Wort " * 80, kanal="whatsapp")
    assert lang["art"] == "chat" and len(lang["text"]) <= 140 and lang["text"].endswith("…")


def test_mail_betreff_und_erster_satz_ohne_anrede_und_zitat():  # AC-2
    text = "Hallo Robin,\n\nanbei das Angebot. Es gilt bis Freitag.\n> Alter Text. Zitiert."
    assert kurz("Angebot Dachstuhl", text)["text"] == "Angebot Dachstuhl · anbei das Angebot."


def test_mail_ohne_text_oder_mit_gleichem_satz_zeigt_den_betreff_einmal():  # AC-2
    assert kurz("Einladung Grillabend", "")["text"] == "Einladung Grillabend"
    assert kurz("Einladung Grillabend", "Einladung Grillabend")["text"] == "Einladung Grillabend"


def test_marken():  # AC-3
    assert kurz("Backup fehlgeschlagen", "Siehe Anhang.", art="automatisch")["marke"] == "fehler"
    assert kurz("Fehler im Plan", "Siehe Anhang.", art="direkt")["marke"] == ""
    assert kurz("Termin", "Kannst du am Dienstag?", art="direkt")["marke"] == "frage"
    assert kurz("Termin", "Kannst du am Dienstag?", art="direkt", richtung="ausgehend")["marke"] == ""
    assert kurz("Newsletter", "Kennst du schon unser Angebot?", art="rundschreiben")["marke"] == ""


@pytest.fixture
def welt():
    s = Speicher(":memory:")
    konto = s.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "mail"})["id"]
    s.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    n = s.rohnachricht_aufnehmen(konto, {
        "kennung": "<k1@test.example>", "unterhaltung": {"kennung": "faden-1", "titel": "Angebot Dachstuhl", "art": "direkt"},
        "zeit": "2026-12-20T10:00:00Z", "von": {"art": "mail", "wert": "jonas@albrecht-holzbau.example", "name": "Jonas Albrecht"},
        "an": [{"art": "mail", "wert": "robin@keller.example"}], "betreff": "Angebot Dachstuhl", "text": "Anbei das Angebot. Gilt bis Freitag."})
    yield s, konto, n["unterhaltung"], n["nachricht"]
    s.schliessen()


def zeile(s, u):
    return next(x for x in s.unterhaltungen()["unterhaltungen"] if x["id"] == u)["kurzfassung"]


def test_kurzfassung_von_claude_erscheint_und_verschwindet_nach_stimmt_nicht(welt):  # AC-4
    s, _, u, n = welt
    assert zeile(s, u)["claude"] is None and zeile(s, u)["regel"]["text"] == "Angebot Dachstuhl · Anbei das Angebot."
    e = s.einordnung_setzen("zusammenfassung", {"unterhaltung": u}, "", "Schickt das Angebot, gilt bis Freitag.", [n])
    assert zeile(s, u)["claude"] == {"id": e["id"], "text": "Schickt das Angebot, gilt bis Freitag."}
    s.einordnung_verwerfen(e["id"])
    assert zeile(s, u)["claude"] is None


def test_kurzfassung_von_claude_fehlt_bei_fuer_claude_ausgenommenem_beleg(welt):  # AC-4
    s, konto, u, n = welt
    s.einordnung_setzen("zusammenfassung", {"unterhaltung": u}, "", "Schickt das Angebot.", [n])
    s.konto_nicht_fuer_claude(konto, True)
    assert zeile(s, u)["claude"] is None


def test_messung(welt):  # AC-5
    s, konto, u, n = welt
    assert s.kurzfassung_messung() == {"zeilen": 1, "mit_claude": 0, "verworfen": 0, "anteil_claude": 0.0, "anteil_stimmt_nicht": 0.0}
    e = s.einordnung_setzen("zusammenfassung", {"unterhaltung": u}, "", "Schickt das Angebot.", [n])
    assert s.kurzfassung_messung()["anteil_claude"] == 1.0
    s.einordnung_verwerfen(e["id"])
    m = s.kurzfassung_messung()
    assert (m["mit_claude"], m["verworfen"], m["anteil_claude"], m["anteil_stimmt_nicht"]) == (0, 1, 0.0, 1.0)


async def test_route_und_antwortform(aiohttp_client, welt):  # AC-4, AC-5
    s, *_ = welt
    dienst = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), s))
    b = await (await dienst.get("/api/eingang/bereiche", headers=MIT)).json()
    zeilen = b["wartet"]["unterhaltungen"] + b["persoenlich_neu"]["unterhaltungen"]  # je nach Datum wartet sie schon
    assert zeilen[0]["kurzfassung"]["regel"]["art"] == "mail"
    m = await dienst.get("/api/eingang/kurzfassung?tage=30", headers=MIT)
    assert m.status == 200 and (await m.json())["zeilen"] == 1
    assert (await dienst.get("/api/eingang/kurzfassung")).status == 401


def test_texte_in_beiden_sprachen():
    for schluessel in ("web.kurz.von_claude", "web.kurz.aus_regeln", "web.kurz.stimmt_nicht", "web.kurz.marke_frage",
                       "web.kurz.marke_fehler", "web.kurz.protokoll_ok", "web.kurz.protokoll_fehler"):
        assert schluessel in texte_de.TEXTE and schluessel in texte_en.TEXTE, schluessel
