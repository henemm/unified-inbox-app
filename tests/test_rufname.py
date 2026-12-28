"""Personen mit dem Namen, mit dem der Betreiber sie anspricht (#534, Möglichkeit A): Vorname bei Personen, die er duzt;
gesiezt oder nie geschrieben bleibt der volle Name.

Alle Daten sind erfunden (Beispielmonat von Robin Keller, tests/beispiel.py).

Schnittstelle, auf die sich diese Tests stützen:
- `inbox.regeln.vorname(name)` → der Vorname ohne Titel, oder None, wenn der Name keinen hergibt.
- Jede Person, wie sie mit einer Kennung nach außen geht, trägt `rufname`: der Vorname, wenn der Betreiber sie duzt,
  sonst None. Du oder Sie: was er auf der Seite der Person einstellt, sonst seine eigenen Nachrichten an sie (Mails und
  Chats), sonst Du, wenn sie in einer Gruppe ist, in der er selbst schreibt.
"""
import pytest

import beispiel
from inbox import regeln
from inbox.speicher import Speicher


# ---- Vorname aus dem vollen Namen -----------------------------------------------------------------------------------

@pytest.mark.parametrize("name, erwartet", [
    ("Ida Sommer", "Ida"),
    ("Dr. Ida Brandt", "Ida"),
    ("Prof. Dr. med. Hans-Peter Klein", "Hans-Peter"),
    ("Yilmaz, Mehmet", "Mehmet"),
    ("Papa", "Papa"),
    ("Dr.-Ing. Ida Brandt", "Ida"),
    ("Dipl.-Ing. Jonas Albrecht", "Jonas"),
    ("Smith, John, Jr.", "John"),
    ("A. Müller", None),             # nur ein Anfangsbuchstabe
    ("3M Deutschland", None),
    ("Herr Albrecht", None),          # nur Anrede und Nachname: kein Vorname
    ("ida@sommer-familie.example", None),
    ("+49 171 3920017", None),
    ("", None),
    ("  ", None),
])
def test_vorname(name, erwartet):
    assert regeln.vorname(name) == erwartet


# ---- Rufname im Beispielmonat ---------------------------------------------------------------------------------------

@pytest.fixture
def speicher():
    s = Speicher(":memory:")
    beispiel.anlegen(s)
    yield s
    s.schliessen()


def rufnamen(speicher) -> dict:
    """Voller Name → Rufname aller Personen, die in den Unterhaltungen vorkommen."""
    ergebnis = {}
    for u in speicher.unterhaltungen(anzahl=200)["unterhaltungen"]:
        for b in u["beteiligte"] + ([u["gegenueber"]] if u["gegenueber"] else []):
            if b["person"]:
                ergebnis[b["person"]["name"]] = b["person"]["rufname"]
    return ergebnis


def test_geduzt_aus_mail_mit_du(speicher):
    # „Hallo Ida, … schicke dir vorher den Entwurf“
    assert rufnamen(speicher)["Ida Sommer"] == "Ida"


def test_geduzt_aus_anrede_mit_vorname(speicher):
    # „Liebe Karin, ich stimme zu …“: kein du/Sie im Text, aber die Anrede mit dem Vornamen
    assert rufnamen(speicher)["Karin Oswald"] == "Karin"


def test_gesiezt_bleibt_voller_name(speicher):
    namen = rufnamen(speicher)
    assert namen["Dr. Helene Voss"] is None   # „Sehr geehrte Frau Dr. Voss“, „an Sie gegangen“
    assert namen["Jonas Albrecht"] is None    # „Hallo Herr Albrecht“
    assert namen["Mehmet Yilmaz"] is None     # im Chat: „Schicke ich Ihnen gleich per Mail.“


def test_gruppe_in_der_ich_schreibe_heisst_du(speicher):
    # Familie Sommer: Robin schreibt „Bin dabei und bringe den Nachtisch mit.“ Wolfgang und Renate hat er sonst nie geschrieben.
    namen = rufnamen(speicher)
    assert namen["Wolfgang Sommer"] == "Wolfgang"
    assert namen["Renate Sommer"] == "Renate"


def test_nie_geschrieben_bleibt_voller_name(speicher):
    assert rufnamen(speicher)["Svenja Thal"] is None


def test_einstellung_der_person_geht_vor(speicher):
    jonas = next(p["id"] for p in speicher.personen() if p["name"] == "Jonas Albrecht")
    speicher.stil_aendern(jonas, "du_sie", "du")
    assert rufnamen(speicher)["Jonas Albrecht"] == "Jonas"
    ida = next(p["id"] for p in speicher.personen() if p["name"] == "Ida Sommer")
    speicher.stil_aendern(ida, "du_sie", "sie")
    assert rufnamen(speicher)["Ida Sommer"] is None


def test_neue_eigene_nachricht_zaehlt_sofort(speicher):
    konto = next(k["id"] for k in speicher.konten() if k["kurzname"] == "whatsapp")
    svenja = ("telefon", "+491713920077", "Svenja Thal")
    for nr, wer, richtung, text in ((1, svenja, "eingehend", "Hast du kurz Zeit?"),
                                     (2, None, "ausgehend", "Klar, ruf dich gleich an. Wie geht es dir?")):
        von = {"art": svenja[0], "wert": svenja[1], "name": svenja[2]} if wer else {"art": "telefon", "wert": beispiel.ICH_TELEFON, "name": beispiel.ICH}
        an = [{"art": "telefon", "wert": beispiel.ICH_TELEFON, "name": beispiel.ICH}] if wer else [{"art": svenja[0], "wert": svenja[1], "name": svenja[2]}]
        speicher.rohnachricht_aufnehmen(konto, {"kennung": f"wa-chat-svenja:{nr}", "unterhaltung": {"kennung": "wa-chat-svenja", "art": "direkt"},
                                                "zeit": f"2026-12-0{nr}T10:00:00+01:00", "richtung": richtung, "von": von, "an": an, "text": text})
    namen = [b["person"]["rufname"] for u in speicher.unterhaltungen(anzahl=200)["unterhaltungen"]
             if u["konto"]["kanal"] == "whatsapp" for b in u["beteiligte"] if b["person"] and b["person"]["name"] == "Svenja Thal"]
    assert namen and set(namen) == {"Svenja"}


# ---- Claude bekommt den Rufnamen mitgeteilt -------------------------------------------------------------------------

async def test_konnektor_nennt_rufnamen_nur_bei_geduzten(aiohttp_client, speicher):
    from inbox.dienst import app_bauen
    from inbox.einstellungen import Einstellungen
    from inbox import texte
    schluessel = "nur-fuer-tests-erfunden-0123456789abcdef"
    _, konnektor_schluessel = speicher.zugang_anlegen("schluessel", "Claude Code am iMac")
    dienst = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=schluessel), speicher))
    familie = next(u["id"] for u in speicher.unterhaltungen(anzahl=200)["unterhaltungen"] if u["titel"] == "Familie Sommer")
    jonas = next(u["id"] for u in speicher.unterhaltungen(anzahl=200)["unterhaltungen"]
                 if u["konto"]["kanal"] == "whatsapp" and u["gegenueber"] and u["gegenueber"]["person"]
                 and u["gegenueber"]["person"]["name"] == "Jonas Albrecht")
    texte_ = []
    for nummer in (familie, jonas):
        antwort = await dienst.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "unterhaltung_lesen", "arguments": {"unterhaltung": nummer}}}, headers={"Authorization": "Bearer " + konnektor_schluessel})
        texte_.append("\n".join(t["text"] for t in (await antwort.json())["result"]["content"]))
    assert "Wolfgang Sommer (Person " in texte_[0] and ", Rufname: Wolfgang)" in texte_[0]
    assert "Rufname" not in texte_[1] and "Jonas Albrecht (Person " in texte_[1]
    for sprache in ("de", "en"):
        assert "Ida S." in texte.text(sprache, "konnektor.anweisung")


def test_umbenennen_ermittelt_neu(speicher):
    # Hieß Karin zuerst wie ihre Adresse, erkennt „Liebe Karin“ erst nach dem Namen
    karin = next(p["id"] for p in speicher.personen() if p["name"] == "Karin Oswald")
    speicher.db.execute("UPDATE personen SET name = 'k.oswald@beirat-lindenau.example', ansprache = NULL WHERE id = ?", (karin,))
    with speicher._schreiben() as db:
        db.execute("UPDATE personen SET name = 'Karin Oswald' WHERE id = ?", (karin,))
    assert rufnamen(speicher)["Karin Oswald"] == "Karin"


def test_aenderungen_an_unterhaltung_und_beteiligten_ermitteln_neu(speicher):
    renate = next(p["id"] for p in speicher.personen() if p["name"] == "Renate Sommer")
    for sql in ("UPDATE unterhaltungen SET art = art WHERE titel = 'Familie Sommer'",
                "DELETE FROM beteiligte WHERE kennung_id IN (SELECT id FROM kennungen WHERE person_id = %d)" % renate,
                "UPDATE nachrichten SET zeit = zeit WHERE unterhaltung_id = (SELECT id FROM unterhaltungen WHERE titel = 'Familie Sommer')"):
        speicher.db.execute("UPDATE personen SET ansprache_neu = 0")
        speicher.db.execute("BEGIN")
        speicher.db.execute(sql)
        assert speicher.db.execute("SELECT ansprache_neu FROM personen WHERE id = ?", (renate,)).fetchone()[0] == 1, sql
        speicher.db.execute("ROLLBACK")
