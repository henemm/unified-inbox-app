"""Der Speicher: Schema, Handlungen, Lesen in Abschnitten, Suche, Ausnahmen für Claude. Alle Daten sind erfunden."""
import inspect
import sqlite3

import pytest

from inbox import speicher as speicher_modul
from inbox.regeln import Fehler
from inbox.speicher import Speicher


def fehler(code):
    return pytest.raises(Fehler, match=f"^{code}$")


def inhalt(s: Speicher) -> dict:
    """Alle Zeilen aller Tabellen: zum Vergleich „hat sich wirklich nichts geändert?“."""
    tabellen = [z[0] for z in s.db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'volltext_%'")]
    return {t: [tuple(z) for z in s.db.execute(f"SELECT * FROM {t} ORDER BY 1, 2")] for t in tabellen}


@pytest.fixture
def post(speicher):
    """Ein Postfach mit eigener Adresse: (Speicher, Nummer des Kontos)."""
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"})
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    return speicher, konto["id"]


def roh(nr=1, **mehr) -> dict:
    """Eine erfundene Rohnachricht, wie ein Abrufer sie liefert."""
    return {"kennung": f"<n{nr}@sommer-familie.example>", "unterhaltung": {"kennung": "faden-1", "titel": "Papas 70.", "art": "direkt"},
            "zeit": f"2026-11-03T19:{nr:02d}:00+01:00", "von": {"art": "mail", "wert": "Ida.Sommer@Sommer-Familie.example", "name": "Ida Sommer"},
            "an": [{"art": "mail", "wert": "Robin@Keller.example"}], "betreff": "Papas 70.", "text": f"Nachricht {nr}", **mehr}


# ---- Schema (AC-08 bis AC-10) --------------------------------------------------------------------------------------

def test_neue_datenbank_steht_auf_der_letzten_stufe_mit_allen_tabellen(speicher):
    assert speicher.db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA) >= 4
    tabellen = {z[0] for z in speicher.db.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'view')")}
    assert {"stand", "konten", "unterhaltungen", "nachrichten", "empfaenger", "anhaenge", "personen", "merkmale", "kennungen",
            "beteiligte", "termine", "teilnehmer", "herkunft", "einordnungen", "belege", "verlauf", "volltext",
            "vorschlaege", "vorschlag_belege", "zusammenfuehrungen", "signaturen", "wartend", "verborgene_personen", "verweise", "linkedin_kontakte"} <= tabellen
    assert speicher.db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert speicher.bereit() is True and speicher.stand() == 0


def test_kennzeichen_aus_adr_0002(speicher):
    def spalten(tabelle):
        return {z["name"]: z for z in speicher.db.execute(f"PRAGMA table_info({tabelle})")}

    assert spalten("konten")["nicht_fuer_claude"]["dflt_value"] == "0"
    assert spalten("personen")["nicht_fuer_claude"]["dflt_value"] == "0"
    gruppe = spalten("unterhaltungen")["gruppe_ausgewaehlt"]
    assert gruppe["notnull"] == 0 and gruppe["dflt_value"] is None  # leer heißt: noch nicht entschieden


def test_datei_wird_wieder_geoeffnet_ohne_dass_eine_stufe_zweimal_laeuft(tmp_path):
    pfad = str(tmp_path / "inbox.sqlite")
    s = Speicher(pfad)
    konto = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"})
    s.rohnachricht_aufnehmen(konto["id"], roh())
    stand = s.stand()
    s.schliessen()
    s = Speicher(pfad)  # liefe Stufe 1 noch einmal, scheiterte das an den vorhandenen Tabellen
    assert s.stand() == stand and len(s.konten()) == 1 and s.suche("nachricht")["treffer"]
    assert s.db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    s.schliessen()
    roh_db = sqlite3.connect(pfad)
    assert roh_db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA)
    roh_db.close()


def test_eine_gescheiterte_stufe_hinterlaesst_nichts(tmp_path, monkeypatch):
    pfad = str(tmp_path / "inbox.sqlite")
    monkeypatch.setattr(speicher_modul, "SCHEMA", speicher_modul.SCHEMA + ("CREATE TABLE neu (id INTEGER); CREATE TABLE konten (id INTEGER);",))
    with pytest.raises(sqlite3.OperationalError):
        Speicher(pfad)
    db = sqlite3.connect(pfad)
    # Die Stufen davor stehen, die kaputte letzte ist ganz zurückgenommen.
    assert db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA) - 1
    assert not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'neu'").fetchone()
    db.close()


# ---- Konten (AC-11, AC-22) -----------------------------------------------------------------------------------------

def test_konto_anlegen_und_lesen(speicher):
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "  Mail privat "})
    assert konto == {"id": konto["id"], "kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat",
                     "nicht_fuer_claude": False, "fuer_meets": True, "zustand": "neu", "zustand_seit": None, "zustand_grund": "", "letzter_abruf": None}
    beirat = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-beirat", "bezeichnung": "Mail Beirat", "nicht_fuer_claude": True})
    assert [k["kurzname"] for k in speicher.konten()] == ["mail-privat", "mail-beirat"]
    assert [k["kurzname"] for k in speicher.konten(fuer_claude=True)] == ["mail-privat"]
    assert speicher.konto(beirat["id"])["nicht_fuer_claude"] is True
    assert speicher.stand() == 2
    verlauf = [tuple(z) for z in speicher.db.execute("SELECT wer, gegenstand, gegenstand_id, art FROM verlauf ORDER BY id")]
    assert verlauf == [("ich", "konto", konto["id"], "angelegt"), ("ich", "konto", beirat["id"], "angelegt")]


def test_konto_prueft_die_angaben(speicher):
    gut = {"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"}
    speicher.konto_anlegen(gut)
    for aenderung, code in (({"kanal": "fax"}, "kanal"), ({"kurzname": "Mail Privat"}, "kurzname"), ({"bezeichnung": " "}, "bezeichnung"),
                            ({"bezeichnung": "x" * 81}, "bezeichnung"), ({"nicht_fuer_claude": "ja"}, "eingabe"),
                            ({"passwort": "geheim"}, "eingabe"), ({}, "kurzname_vergeben")):
        with fehler(code):
            speicher.konto_anlegen({**gut, "kurzname": "mail-zwei", **aenderung} if aenderung else gut)
    with fehler("eingabe"):
        speicher.konto_anlegen(["mail"])
    with fehler("unbekannt"):
        speicher.konto(99)
    assert len(speicher.konten()) == 1 and speicher.stand() == 1  # nichts Halbes bleibt zurück


# ---- Rohnachricht aufnehmen (AC-12 bis AC-14) ----------------------------------------------------------------------

def test_rohnachricht_legt_alles_an_in_einheitlicher_schreibweise(post):
    s, konto = post
    ergebnis = s.rohnachricht_aufnehmen(konto, roh(
        an=[{"art": "mail", "wert": "Robin@Keller.example", "name": "Robin"}, {"art": "telefon", "wert": "0171 3920042", "name": "Papa", "rolle": "kopie"}],
        anhaenge=[{"name": "Einladung.pdf", "art": "application/pdf", "groesse": 20480}], original="INBOX/17", adresse="message://n1",
        termin_kennung="fest@kalender.example"))
    assert ergebnis == {"aufgenommen": True, "grund": "", "nachricht": ergebnis["nachricht"], "unterhaltung": ergebnis["unterhaltung"]}
    kopf = s.unterhaltung(ergebnis["unterhaltung"])
    assert (kopf["titel"], kopf["art"], kopf["anzahl"], kopf["konto"]["kanal"]) == ("Papas 70.", "direkt", 1, "mail")
    assert kopf["erste_zeit"] == kopf["letzte_zeit"] == "2026-11-03T18:01:00Z"
    assert kopf["letzte"] == {"id": ergebnis["nachricht"], "zeit": "2026-11-03T18:01:00Z", "richtung": "eingehend", "auszug": "Nachricht 1",
                            "adresse": "message://n1"}
    # Beteiligt sind die anderen, nicht die eigene Adresse.
    assert [(b["art"], b["wert"], b["name"]) for b in kopf["beteiligte"]] == [
        ("mail", "ida.sommer@sommer-familie.example", "Ida Sommer"), ("telefon", "+491713920042", "Papa")]
    assert kopf["beteiligte_anzahl"] == 2
    (nachricht,) = s.nachrichten(ergebnis["unterhaltung"])["nachrichten"]
    ida = s.personen()[0]["id"]  # aus der Absenderin ist von selbst eine Person geworden (Paket 3)
    assert nachricht["von"] == {"art": "mail", "wert": "ida.sommer@sommer-familie.example", "name": "Ida Sommer", "eigen": False,
                                "person": {"id": ida, "name": "Ida Sommer", "rufname": None}}
    assert [(e["wert"], e["rolle"], e["eigen"]) for e in nachricht["an"]] == [("robin@keller.example", "an", True), ("+491713920042", "kopie", False)]
    assert nachricht["anhaenge"] == [{"name": "Einladung.pdf", "art": "application/pdf", "groesse": 20480}]
    assert (nachricht["betreff"], nachricht["text"], nachricht["adresse"], nachricht["termin_kennung"], nachricht["gekuerzt"]) == (
        "Papas 70.", "Nachricht 1", "message://n1", "fest@kalender.example", False)


def test_dieselbe_rohnachricht_zweimal_aendert_nichts(post):
    # AC-13
    s, konto = post
    erste = s.rohnachricht_aufnehmen(konto, roh())
    vorher, stand = inhalt(s), s.stand()
    # Dieselbe Kennung der Quelle, selbst mit anderem Inhalt und neuem Namen: Die Nachricht gilt als schon da.
    for nochmal in (roh(), roh(text="anderer Text", von={"art": "mail", "wert": "ida.sommer@sommer-familie.example", "name": "Ida S."},
                            an=[{"art": "mail", "wert": "neu@keller.example"}])):
        assert s.rohnachricht_aufnehmen(konto, nochmal) == {
            "aufgenommen": False, "grund": "doppelt", "nachricht": erste["nachricht"], "unterhaltung": erste["unterhaltung"]}
    assert inhalt(s) == vorher and s.stand() == stand
    assert len(s.suche("nachricht")["treffer"]) == 1 and not s.suche("anderer", anzahl=5)["treffer"]
    # In einem anderen Konto ist dieselbe Kennung eine andere Nachricht.
    zweites = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-arbeit", "bezeichnung": "Mail Büro"})["id"]
    assert s.rohnachricht_aufnehmen(zweites, roh())["aufgenommen"] is True


def test_richtung_aus_eigenen_kennungen_oder_von_der_quelle(post):
    # AC-14
    s, konto = post
    von_mir = roh(2, von={"art": "mail", "wert": "ROBIN@keller.example"}, an=[{"art": "mail", "wert": "ida.sommer@sommer-familie.example"}])
    u = s.rohnachricht_aufnehmen(konto, roh(1))["unterhaltung"]
    s.rohnachricht_aufnehmen(konto, von_mir)
    assert [n["richtung"] for n in s.nachrichten(u)["nachrichten"]] == ["eingehend", "ausgehend"]
    assert [b["wert"] for b in s.unterhaltung(u)["beteiligte"]] == ["ida.sommer@sommer-familie.example"]
    # Ein Chat-Netzwerk weiß selbst, was von mir ist; dann gilt seine Angabe.
    chat = s.konto_anlegen({"kanal": "linkedin", "kurzname": "linkedin", "bezeichnung": "LinkedIn"})["id"]
    u2 = s.rohnachricht_aufnehmen(chat, {"kennung": "c1", "zeit": "2026-11-02T10:00:00+01:00", "richtung": "ausgehend",
                                         "von": {"art": "linkedin", "wert": "robin-keller-erfunden"}, "text": "Sehr gern."})["unterhaltung"]
    assert s.nachrichten(u2)["nachrichten"][0]["richtung"] == "ausgehend"
    with fehler("richtung"):
        s.rohnachricht_aufnehmen(chat, {"kennung": "c2", "zeit": "2026-11-02T10:00:00Z", "richtung": "quer", "von": {"art": "linkedin", "wert": "x"}})


def test_eigene_kennung(post):
    s, _ = post
    stand = s.stand()
    assert s.eigene_kennung_anlegen({"art": "mail", "wert": " Robin@Keller.example "})["wert"] == "robin@keller.example"
    assert s.stand() == stand  # zweimal dasselbe ändert nichts
    s.person_anlegen({"name": "Ida Sommer", "kennungen": [{"art": "telefon", "wert": "0171 3920017"}]})
    with fehler("kennung_vergeben"):
        s.eigene_kennung_anlegen({"art": "telefon", "wert": "+49 171 3920017"})
    with fehler("telefonnummer"):
        s.eigene_kennung_anlegen({"art": "telefon", "wert": "171"})


def test_rohnachricht_prueft_die_angaben_und_hinterlaesst_nichts_halbes(post):
    s, konto = post
    vorher, stand = inhalt(s), s.stand()
    for aenderung, code in (({"kennung": ""}, "eingabe"), ({"zeit": "2026-11-03T19:00:00"}, "zeitpunkt"), ({"zeit": None}, "zeitpunkt"),
                            ({"von": {"art": "mail", "wert": "kein"}}, "mailadresse"), ({"von": "Ida"}, "eingabe"),
                            ({"unterhaltung": []}, "eingabe"), ({"text": 0}, "eingabe"), ({"text": False}, "eingabe"),
                            ({"anhaenge": [{"name": "a", "groesse": 10 ** 30}]}, "eingabe"), ({"kennung": "x" * 1001}, "eingabe"),
                            ({"unterhaltung": {"kennung": "f", "beteiligte": [{"art": "fax", "wert": "1"}]}}, "kennung_art"),
                            ({"an": [{"art": "telefon", "wert": "12"}]}, "telefonnummer"), ({"an": "ida"}, "eingabe"),
                            ({"an": [{"art": "mail", "wert": "a@b.example", "rolle": "chef"}]}, "eingabe"),
                            ({"unterhaltung": {"kennung": "f", "art": "klatsch"}}, "unterhaltung_art"),
                            ({"anhaenge": [{"name": "a", "groesse": -1}]}, "eingabe"), ({"anhaenge": [{"inhalt": "…"}]}, "eingabe"),
                            ({"text": 5}, "eingabe"), ({"farbe": "rot"}, "eingabe")):
        with fehler(code):
            s.rohnachricht_aufnehmen(konto, roh(**aenderung))
    for nummer in (99, 0, -1, 10 ** 30, "1", True, None):
        with fehler("unbekannt"):
            s.rohnachricht_aufnehmen(nummer, roh())
    kalender = s.konto_anlegen({"kanal": "kalender", "kurzname": "kalender", "bezeichnung": "Kalender"})["id"]
    with fehler("konto_kanal"):
        s.rohnachricht_aufnehmen(kalender, roh())
    vorher["konten"] = inhalt(s)["konten"]
    vorher["verlauf"] = inhalt(s)["verlauf"]
    assert {t: z for t, z in inhalt(s).items() if t != "stand"} == {t: z for t, z in vorher.items() if t != "stand"}
    assert s.stand() == stand + 1  # nur das Kalender-Konto


def test_lange_texte_werden_gekuerzt_und_gekennzeichnet(post, monkeypatch):
    s, konto = post
    monkeypatch.setattr(speicher_modul, "TEXT_HOECHSTENS", 20)
    u = s.rohnachricht_aufnehmen(konto, roh(text="Sehr langer Text, der nicht ganz passt"))["unterhaltung"]
    (nachricht,) = s.nachrichten(u)["nachrichten"]
    assert nachricht["text"] == "Sehr langer Text, de" and nachricht["gekuerzt"] is True


def test_ohne_angabe_ist_jede_nachricht_ihre_eigene_unterhaltung(post):
    s, konto = post
    a = s.rohnachricht_aufnehmen(konto, {"kennung": "<a@x.example>", "zeit": "2026-11-03T08:00:00Z", "von": {"art": "mail", "wert": "a@x.example"}})
    b = s.rohnachricht_aufnehmen(konto, {"kennung": "<b@x.example>", "zeit": "2026-11-03T09:00:00Z", "von": {"art": "mail", "wert": "a@x.example"}})
    assert a["unterhaltung"] != b["unterhaltung"] and s.unterhaltung(a["unterhaltung"])["art"] == "direkt"


# ---- Gruppen (AC-15, AC-22) ----------------------------------------------------------------------------------------

def test_nur_ausgewaehlte_gruppen_werden_gespeichert(speicher):
    s = speicher
    konto = s.konto_anlegen({"kanal": "whatsapp", "kurzname": "whatsapp", "bezeichnung": "WhatsApp"})["id"]

    def aus_gruppe(nr):
        return {"kennung": f"g:{nr}", "unterhaltung": {"kennung": "gruppe-hof", "titel": "Hofgemeinschaft", "art": "gruppe"},
                "zeit": f"2026-11-05T08:0{nr}:00+01:00", "von": {"art": "telefon", "wert": "0171 3920063", "name": "Frau Petersen"},
                "text": f"Laub kehren {nr}"}

    # Noch nicht entschieden: Die Gruppe wird bekannt, die Nachricht nicht gespeichert, auch keine Kennung des Absenders.
    erste = s.rohnachricht_aufnehmen(konto, aus_gruppe(1))
    assert erste == {"aufgenommen": False, "grund": "gruppe_nicht_ausgewaehlt", "nachricht": None, "unterhaltung": erste["unterhaltung"]}
    gruppe = erste["unterhaltung"]
    assert s.gruppen() == [{"id": gruppe, "konto": konto, "kanal": "whatsapp", "titel": "Hofgemeinschaft", "anzahl": 0, "ausgewaehlt": None,
                            "abgewaehlt_am": None, "personen": None, "zuletzt": None, "mitglieder": []}]
    assert s.db.execute("SELECT COUNT(*) FROM nachrichten").fetchone()[0] == s.db.execute("SELECT COUNT(*) FROM kennungen").fetchone()[0] == 0
    assert s.unterhaltungen()["unterhaltungen"] == [] and not s.suche("laub")["treffer"]
    with fehler("unbekannt"):
        s.unterhaltung(gruppe)  # ohne Nachrichten steht sie nicht im Eingang
    stand = s.stand()
    assert s.rohnachricht_aufnehmen(konto, aus_gruppe(1))["grund"] == "gruppe_nicht_ausgewaehlt" and s.stand() == stand

    # Abgelehnt: weiterhin nichts.
    assert s.gruppe_waehlen(gruppe, False)["ausgewaehlt"] is False
    assert s.rohnachricht_aufnehmen(konto, aus_gruppe(2))["aufgenommen"] is False

    # Ausgewählt: Ab jetzt wird gespeichert; was vorher kam, bleibt draußen, bis der Abruf es erneut liefert.
    assert s.gruppe_waehlen(gruppe, True)["ausgewaehlt"] is True
    stand = s.stand()
    assert s.gruppe_waehlen(gruppe, True)["ausgewaehlt"] is True and s.stand() == stand  # dieselbe Wahl ändert nichts
    assert s.rohnachricht_aufnehmen(konto, aus_gruppe(3))["aufgenommen"] is True
    assert s.rohnachricht_aufnehmen(konto, aus_gruppe(1))["aufgenommen"] is True
    kopf = s.unterhaltung(gruppe)
    assert (kopf["art"], kopf["gruppe_ausgewaehlt"], kopf["anzahl"]) == ("gruppe", True, 2)
    # Wieder abgewählt: Gespeichertes bleibt, Neues kommt nicht mehr dazu.
    s.gruppe_waehlen(gruppe, False)
    assert s.rohnachricht_aufnehmen(konto, aus_gruppe(4))["aufgenommen"] is False and s.unterhaltung(gruppe)["anzahl"] == 2
    verlauf = [tuple(z) for z in s.db.execute("SELECT wer, art, angaben FROM verlauf WHERE gegenstand = 'unterhaltung' ORDER BY id")]
    assert verlauf == [("ich", "gruppe_gewaehlt", '{"ausgewaehlt": false}'), ("ich", "gruppe_gewaehlt", '{"ausgewaehlt": true}'),
                       ("ich", "gruppe_gewaehlt", '{"ausgewaehlt": false}')]


def test_gruppe_melden_und_waehlen_pruefen(speicher):
    s = speicher
    konto = s.konto_anlegen({"kanal": "signal", "kurzname": "signal", "bezeichnung": "Signal"})["id"]
    gruppe = s.gruppe_melden(konto, {"kennung": "g1", "titel": "Laufgruppe"})
    assert gruppe == {"id": gruppe["id"], "konto": konto, "kanal": "signal", "titel": "Laufgruppe", "anzahl": 0, "ausgewaehlt": None,
                      "abgewaehlt_am": None, "personen": None, "zuletzt": None, "mitglieder": []}
    stand = s.stand()
    assert s.gruppe_melden(konto, {"kennung": "g1", "titel": "Laufgruppe"}) == gruppe and s.stand() == stand
    direkt = s.rohnachricht_aufnehmen(konto, {"kennung": "d1", "zeit": "2026-11-05T08:00:00Z", "von": {"art": "telefon", "wert": "0171 3920017"}})
    for nummer, wahl, code in ((direkt["unterhaltung"], True, "unbekannt"), (99, True, "unbekannt"), (gruppe["id"], "ja", "eingabe"),
                               (gruppe["id"], None, "eingabe")):
        with fehler(code):
            s.gruppe_waehlen(nummer, wahl)
    kalender = s.konto_anlegen({"kanal": "kalender", "kurzname": "kalender", "bezeichnung": "Kalender"})["id"]
    with fehler("konto_kanal"):
        s.gruppe_melden(kalender, {"kennung": "g2", "titel": "Kalendergruppe"})


# ---- Lesen in Abschnitten (AC-16, AC-17) ---------------------------------------------------------------------------

def test_unterhaltungen_in_abschnitten_jede_genau_einmal(monat):
    s, _ = monat
    alle = s.unterhaltungen(anzahl=200)
    assert alle["weiter"] is None and len(alle["unterhaltungen"]) > 20
    zeiten = [(u["letzte_zeit"], u["id"]) for u in alle["unterhaltungen"]]
    assert zeiten == sorted(zeiten, reverse=True)  # neueste zuerst
    gesammelt, marke, runden = [], None, 0
    while True:
        abschnitt = s.unterhaltungen(vor=marke, anzahl=4)
        gesammelt += abschnitt["unterhaltungen"]
        marke, runden = abschnitt["weiter"], runden + 1
        if marke is None:
            break
        assert len(abschnitt["unterhaltungen"]) == 4
    assert gesammelt == alle["unterhaltungen"] and runden == -(-len(gesammelt) // 4)
    # Passt die Zahl genau auf, gibt es keine Marke ins Leere.
    assert s.unterhaltungen(anzahl=len(gesammelt))["weiter"] is None


def test_unterhaltungen_filtern(monat):
    s, nummern = monat
    alle = s.unterhaltungen(anzahl=200)["unterhaltungen"]
    for kanal in ("mail", "whatsapp", "signal", "imessage", "linkedin"):
        gefiltert = s.unterhaltungen(kanal=kanal, anzahl=200)["unterhaltungen"]
        assert gefiltert == [u for u in alle if u["konto"]["kanal"] == kanal] and gefiltert
    for art in ("direkt", "gruppe", "rundschreiben", "automatisch"):
        gefiltert = s.unterhaltungen(art=art, anzahl=200)["unterhaltungen"]
        assert gefiltert == [u for u in alle if u["art"] == art] and gefiltert
    buero = nummern["konten"]["mail-arbeit"]
    assert s.unterhaltungen(konto=buero, art="automatisch")["unterhaltungen"] == [
        u for u in alle if u["konto"]["id"] == buero and u["art"] == "automatisch"]
    assert s.unterhaltungen(kanal="kalender")["unterhaltungen"] == []
    for angaben, code in (({"kanal": "fax"}, "kanal"), ({"art": "klatsch"}, "unterhaltung_art"), ({"anzahl": 0}, "anzahl"),
                          ({"anzahl": 201}, "anzahl"), ({"anzahl": "5"}, "anzahl"), ({"anzahl": True}, "anzahl"),
                          ({"vor": "gestern"}, "marke"), ({"vor": 5}, "marke"), ({"vor": "2026-11-03T08:00:00Z~x"}, "marke")):
        with fehler(code):
            s.unterhaltungen(**angaben)


def test_nachrichten_in_abschnitten_jede_genau_einmal(post):
    s, konto = post
    for nr in (3, 1, 7, 5, 2, 6, 4):  # durcheinander aufgenommen, zeitlich gelesen
        u = s.rohnachricht_aufnehmen(konto, roh(nr))["unterhaltung"]
    # Zwei Nachrichten in derselben Sekunde: Die Nummer entscheidet, keine geht verloren.
    s.rohnachricht_aufnehmen(konto, roh(8, zeit="2026-11-03T19:07:00+01:00"))
    alle = s.nachrichten(u, anzahl=200)
    assert [n["text"] for n in alle["nachrichten"]] == [f"Nachricht {nr}" for nr in (1, 2, 3, 4, 5, 6, 7, 8)] and alle["weiter"] is None
    juengste = s.nachrichten(u, anzahl=3)
    assert [n["text"] for n in juengste["nachrichten"]] == ["Nachricht 6", "Nachricht 7", "Nachricht 8"]  # jüngster Abschnitt, zeitlich
    mitte = s.nachrichten(u, vor=juengste["weiter"], anzahl=3)
    assert [n["text"] for n in mitte["nachrichten"]] == ["Nachricht 3", "Nachricht 4", "Nachricht 5"]
    aelteste = s.nachrichten(u, vor=mitte["weiter"], anzahl=3)
    assert [n["text"] for n in aelteste["nachrichten"]] == ["Nachricht 1", "Nachricht 2"] and aelteste["weiter"] is None
    kopf = s.unterhaltung(u)
    assert (kopf["erste_zeit"], kopf["letzte_zeit"], kopf["anzahl"]) == ("2026-11-03T18:01:00Z", "2026-11-03T18:07:00Z", 8)
    assert kopf["letzte"]["auszug"] == "Nachricht 8"
    for nummer, angaben, code in ((99, {}, "unbekannt"), ("1", {}, "unbekannt"), (u, {"anzahl": 0}, "anzahl"), (u, {"vor": "x"}, "marke")):
        with fehler(code):
            s.nachrichten(nummer, **angaben)


# ---- Volltextsuche (AC-18) -----------------------------------------------------------------------------------------

def test_suche_findet_ueber_betreff_und_text(monat):
    s, _ = monat

    def betreffe(text, **mehr):
        return [t["betreff"] or t["auszug"] for t in s.suche(text, **mehr)["treffer"]]

    assert betreffe("Dachstuhl") == ["Einladung: Baubesprechung Lindenhof", "Re: Angebot Dachstuhl Lindenhof",
                                     "Re: Angebot Dachstuhl Lindenhof", "Angebot Dachstuhl Lindenhof"]  # neueste zuerst
    assert betreffe("DACHSTUHL") == betreffe("dachstuhl") == betreffe("dachst")  # Großschreibung egal, Wortanfang genügt
    assert betreffe("stuhl") == []  # Wortmitte nicht
    assert betreffe("gauben mehrkosten") == ["Protokoll Baubesprechung Lindenhof"]  # alle Wörter müssen vorkommen
    assert betreffe("gauben zebra") == []
    assert len(betreffe("stadtbücherei")) == len(betreffe("stadtbucherei")) == len(betreffe("STADTBÜCH")) == 2  # ü findet sich auch als u
    assert betreffe("stadtbuecherei") == []  # „ue“ ist kein „ü“
    assert betreffe("Öffnungszeiten") == betreffe("offnungszeiten") != []
    assert betreffe("rouladen") == ["Schön! Dann gibt es Rouladen."]  # Chats ohne Betreff
    assert betreffe("48213") == ["Ihre Bestellung 48213 ist unterwegs"]
    treffer = s.suche("Uhrmacher")["treffer"][0]
    assert treffer["unterhaltung"]["konto"]["kanal"] == "signal" and treffer["richtung"] == "ausgehend" and treffer["von"]["eigen"] is True
    assert "Wochenmarkt" in treffer["auszug"]
    assert s.nachrichten(treffer["unterhaltung"]["id"])["nachrichten"][1]["id"] == treffer["nachricht"]


def test_suche_mit_sonderzeichen_ist_nie_ein_datenbankfehler(monat):
    s, _ = monat
    for eingabe in ('"', "lindenhof*", "lindenhof OR", "NEAR(a b)", "betreff:angebot", "a AND", "(((", "x' OR 1=1 --", "^angebot",
                    "angebot -dachstuhl", "{betreff text}: x", "\x00angebot", "🙂 angebot", "lindenhof\\", "%"):
        try:
            ergebnis = s.suche(eingabe)
        except Fehler as f:
            assert f.code == "suche_leer", eingabe
        else:
            assert isinstance(ergebnis["treffer"], list), eingabe
    assert [t["betreff"] for t in s.suche('"angebot" -dachstuhl*')["treffer"]] == [t["betreff"] for t in s.suche("angebot dachstuhl")["treffer"]]
    for leer in ("", "  ", "***"):
        with fehler("suche_leer"):
            s.suche(leer)
    with fehler("suche_lang"):
        s.suche("a b c d e f g h i j k")


def test_suche_in_abschnitten(monat):
    s, _ = monat
    alle = s.suche("keller", anzahl=200)["treffer"]
    assert len(alle) >= 5 and [(t["zeit"], t["nachricht"]) for t in alle] == sorted(((t["zeit"], t["nachricht"]) for t in alle), reverse=True)
    gesammelt, marke = [], None
    while True:
        abschnitt = s.suche("keller", vor=marke, anzahl=2)
        gesammelt += abschnitt["treffer"]
        marke = abschnitt["weiter"]
        if marke is None:
            break
    assert gesammelt == alle
    with fehler("anzahl"):
        s.suche("keller", anzahl=0)


def test_volltext_folgt_den_nachrichten(post):
    s, konto = post
    s.rohnachricht_aufnehmen(konto, roh(1, text="Zimtsterne backen"))
    assert len(s.suche("zimtsterne")["treffer"]) == 1
    s.db.execute("DELETE FROM konten WHERE id = ?", (konto,))  # entfernt über die Verweise auch die Nachrichten
    assert s.db.execute("SELECT COUNT(*) FROM nachrichten").fetchone()[0] == 0
    assert s.suche("zimtsterne")["treffer"] == []
    assert s.db.execute("INSERT INTO volltext (volltext, rank) VALUES ('integrity-check', 1)") is not None  # Index und Tabelle stimmen überein


# ---- Ausnahmen für Claude (AC-19) ----------------------------------------------------------------------------------

def test_fuer_claude_fehlt_alles_ausgenommene(monat):
    s, nummern = monat
    # Die Felder wichtig (#207) und bewertung (#293) gibt es nur für den Betreiber; verglichen wird ohne es.
    alle = [{k: v for k, v in u.items() if k not in ("wichtig", "bewertung", "claude_sieht", "vorgang", "entwurf_bereit")} for u in s.unterhaltungen(anzahl=200)["unterhaltungen"]]
    claude = s.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]
    fehlt = [u for u in alle if u not in claude]
    # Es fehlen genau: das Konto „Mail Beirat“ und die Unterhaltungen mit Dr. Helene Voss (Mail und Signal).
    assert sorted((u["konto"]["bezeichnung"], u["titel"]) for u in fehlt) == [
        ("Mail Beirat", "Vertraulich: Protokoll der Beiratssitzung"), ("Mail privat", "Unterlagen für die Steuererklärung 2025"), ("Signal", "")]
    assert [u for u in alle if u in claude] == claude  # der Rest unverändert und in derselben Ordnung
    for u in fehlt:
        assert s.unterhaltung(u["id"])["id"] == u["id"]
        for lesen in (s.unterhaltung, s.nachrichten):
            with fehler("unbekannt"):
                lesen(u["id"], fuer_claude=True)
    # Auch die Suche und das Blättern verraten nichts.
    for wort in ("Pachtvertrag", "Spendenquittungen", "Belege", "Beiratssitzung", "Voss"):
        assert s.suche(wort)["treffer"] and s.suche(wort, fuer_claude=True)["treffer"] == [], wort
    assert len(s.suche("Keller", anzahl=200, fuer_claude=True)["treffer"]) < len(s.suche("Keller", anzahl=200)["treffer"])
    gesammelt, marke = [], None
    while True:
        abschnitt = s.unterhaltungen(vor=marke, anzahl=3, fuer_claude=True)
        gesammelt += abschnitt["unterhaltungen"]
        marke = abschnitt["weiter"]
        if marke is None:
            break
    assert gesammelt == claude
    # Konten, Personen und Termine.
    assert {k["kurzname"] for k in s.konten()} - {k["kurzname"] for k in s.konten(fuer_claude=True)} == {"mail-beirat"}
    assert {p["name"] for p in s.personen()} - {p["name"] for p in s.personen(fuer_claude=True)} == {"Dr. Helene Voss", "Karin Oswald"}  # Karin Oswald kommt nur im ausgenommenen Konto vor
    with fehler("unbekannt"):
        s.person(nummern["personen"]["Dr. Helene Voss"], fuer_claude=True)
    assert s.person(nummern["personen"]["Jonas Albrecht"], fuer_claude=True)["name"] == "Jonas Albrecht"
    assert {t["titel"] for t in s.termine()} - {t["titel"] for t in s.termine(fuer_claude=True)} == {"Besprechung Steuererklärung"}


def test_ausnahme_gilt_auch_fuer_gruppen_und_veranstalter(speicher):
    s = speicher
    chat = s.konto_anlegen({"kanal": "whatsapp", "kurzname": "whatsapp", "bezeichnung": "WhatsApp"})["id"]
    kalender = s.konto_anlegen({"kanal": "kalender", "kurzname": "kalender", "bezeichnung": "Kalender"})["id"]
    geheim = s.konto_anlegen({"kanal": "kalender", "kurzname": "kalender-beirat", "bezeichnung": "Kalender Beirat", "nicht_fuer_claude": True})["id"]
    gruppe = s.gruppe_melden(chat, {"kennung": "g", "titel": "Hausgemeinschaft"})["id"]
    s.gruppe_waehlen(gruppe, True)
    for nr, nummer in ((1, "0171 3920063"), (2, "0176 04069077")):
        s.rohnachricht_aufnehmen(chat, {"kennung": f"g:{nr}", "unterhaltung": {"kennung": "g", "art": "gruppe"}, "zeit": f"2026-11-05T08:0{nr}:00Z",
                                        "von": {"art": "telefon", "wert": nummer}, "text": "Treppenhaus"})
    s.termin_aufnehmen(kalender, {"kennung": "t1", "titel": "Sprechstunde", "beginn": "2026-11-20T10:00:00+01:00",
                                  "veranstalter": {"art": "telefon", "wert": "+49 176 04069077"}})
    s.termin_aufnehmen(geheim, {"kennung": "t2", "titel": "Beiratssitzung", "beginn": "2026-11-21", "ganztags": True})
    assert len(s.unterhaltungen(fuer_claude=True)["unterhaltungen"]) == 1 and len(s.termine(fuer_claude=True)) == 1
    # Sobald eine Beteiligte „Nicht für Claude“ ist, fehlt die ganze Gruppe; ebenso der Termin, den sie veranstaltet.
    s.person_anlegen({"name": "Dr. Helene Voss", "nicht_fuer_claude": True, "kennungen": [{"art": "telefon", "wert": "0176 04069077"}]})
    assert s.unterhaltungen(fuer_claude=True)["unterhaltungen"] == [] and s.suche("Treppenhaus", fuer_claude=True)["treffer"] == []
    assert s.termine(fuer_claude=True) == [] and [t["titel"] for t in s.termine()] == ["Sprechstunde", "Beiratssitzung"]
    assert len(s.unterhaltungen()["unterhaltungen"]) == 1 and len(s.suche("Treppenhaus")["treffer"]) == 2


# ---- Personen (nur Ablage) -----------------------------------------------------------------------------------------

def test_person_anlegen_mit_kennungen(post):
    s, konto = post
    u = s.rohnachricht_aufnehmen(konto, roh())["unterhaltung"]
    person = s.person_anlegen({"name": " Ida Sommer ", "kennungen": [{"art": "mail", "wert": "IDA.Sommer@sommer-familie.example"},
                                                                    {"art": "telefon", "wert": "0171 3920017"}]})
    grunddaten = {"id": person["id"], "name": "Ida Sommer", "notiz": "", "nicht_fuer_claude": False, "merkmale": [], "kennungen": [
        {"art": "mail", "wert": "ida.sommer@sommer-familie.example", "name": "Ida Sommer", "stand": "bestaetigt"},
        {"art": "telefon", "wert": "+491713920017", "name": "", "stand": "bestaetigt"}]}
    assert {feld: person[feld] for feld in grunddaten} == grunddaten
    # Die schon aufgenommene Nachricht zeigt jetzt die Person.
    assert s.nachrichten(u)["nachrichten"][0]["von"]["person"] == {"id": person["id"], "name": "Ida Sommer", "rufname": None}
    assert s.unterhaltung(u)["beteiligte"][0]["person"] == {"id": person["id"], "name": "Ida Sommer", "rufname": None}
    assert s.personen() == [grunddaten] and s.person(person["id"]) == person
    # Die Person, die beim Aufnehmen von selbst entstanden war, ist in der festgelegten aufgegangen.
    assert [tuple(z) for z in s.db.execute("SELECT wer, art FROM verlauf WHERE gegenstand = 'person' ORDER BY id")] == [
        ("dienst", "entstanden"), ("ich", "zusammengefuehrt"), ("ich", "zusammengefuehrt"), ("ich", "angelegt")]
    stand = s.stand()
    for daten, code in (({"name": ""}, "name"), ({"name": "Ida", "kennungen": [{"art": "telefon", "wert": "+491713920017"}]}, "kennung_vergeben"),
                        ({"name": "Ich", "kennungen": [{"art": "mail", "wert": "robin@keller.example"}]}, "kennung_eigen"),
                        ({"name": "Ida", "kennungen": [{"art": "mail", "wert": "neu@sommer-familie.example"}, {"art": "fax", "wert": "1"}]}, "kennung_art"),
                        ({"name": "Ida", "alter": 40}, "eingabe"), ({"name": "Ida", "kennungen": "viele"}, "eingabe")):
        with fehler(code):
            s.person_anlegen(daten)
    assert [p["name"] for p in s.personen()] == ["Ida Sommer"] and s.stand() == stand  # nichts Halbes, auch keine neue Kennung
    assert not s.db.execute("SELECT 1 FROM kennungen WHERE wert = 'neu@sommer-familie.example'").fetchone()
    with fehler("unbekannt"):
        s.person(99)


def test_vorgeschlagene_zuordnung_ist_noch_nicht_wirksam(post):
    s, konto = post
    u = s.rohnachricht_aufnehmen(konto, roh())["unterhaltung"]
    person = s.person_anlegen({"name": "Ida Sommer"})
    s.db.execute("UPDATE kennungen SET person_id = ?, stand = 'vorgeschlagen' WHERE wert = 'ida.sommer@sommer-familie.example'", (person["id"],))
    assert s.nachrichten(u)["nachrichten"][0]["von"]["person"] is None  # erst nach Bestätigung (Paket 3)


# ---- Termine (AC-20) -----------------------------------------------------------------------------------------------

def test_termin_aufnehmen_aktualisieren_und_lesen(speicher):
    s = speicher
    kalender = s.konto_anlegen({"kanal": "kalender", "kurzname": "kalender-arbeit", "bezeichnung": "Kalender Büro"})["id"]
    roh_termin = {"kennung": "baubesprechung@albrecht-holzbau.example", "titel": "Baubesprechung", "beginn": "2026-11-12T14:00:00+01:00",
                  "ende": "2026-11-12T15:30:00+01:00", "ort": "Lindenhof 3", "veranstalter": {"art": "mail", "wert": "Jonas.Albrecht@albrecht-holzbau.example", "name": "Jonas Albrecht"},
                  "teilnehmer": [{"art": "mail", "wert": "robin.keller@buero-keller.example"}, {"art": "mail", "wert": "mehmet@yilmaz-elektro.example"}]}
    neu = s.termin_aufnehmen(kalender, roh_termin)
    assert neu == {"aufgenommen": True, "grund": "", "termin": neu["termin"]}
    (termin,) = s.termine()
    assert termin == {"id": neu["termin"], "kennung": "baubesprechung@albrecht-holzbau.example", "titel": "Baubesprechung",
                      "beginn": "2026-11-12T13:00:00Z", "ende": "2026-11-12T14:30:00Z", "ganztags": False, "ort": "Lindenhof 3",
                      "konto": {"id": kalender, "kanal": "kalender", "bezeichnung": "Kalender Büro", "fuer_meets": True},
                      "veranstalter": {"art": "mail", "wert": "jonas.albrecht@albrecht-holzbau.example", "name": "Jonas Albrecht", "eigen": False, "person": None},
                      "teilnehmer": termin["teilnehmer"], "folge": "", "herkunft": [], "herkunft_stufe": "unbekannt",
                      "extern": True, "teilnehmer_unbekannt": False, "teilnehmer_woher": [], "abwesend": []}
    assert [t["wert"] for t in termin["teilnehmer"]] == ["robin.keller@buero-keller.example", "mehmet@yilmaz-elektro.example"]
    vorher, stand = inhalt(s), s.stand()
    assert s.termin_aufnehmen(kalender, roh_termin) == {"aufgenommen": False, "grund": "unveraendert", "termin": neu["termin"]}
    assert inhalt(s) == vorher and s.stand() == stand
    # Verschoben und ein Teilnehmer weniger: derselbe Termin, neue Angaben.
    verschoben = {**roh_termin, "beginn": "2026-11-13T09:00:00+01:00", "ende": "2026-11-13T10:00:00+01:00", "teilnehmer": roh_termin["teilnehmer"][:1]}
    assert s.termin_aufnehmen(kalender, verschoben) == {"aufgenommen": True, "grund": "geaendert", "termin": neu["termin"]}
    (termin,) = s.termine()
    assert (termin["beginn"], len(termin["teilnehmer"]), s.stand()) == ("2026-11-13T08:00:00Z", 1, stand + 1)
    # Nur die Teilnehmer ändern sich: Auch das ist eine Änderung.
    dazu = {**verschoben, "teilnehmer": roh_termin["teilnehmer"]}
    assert s.termin_aufnehmen(kalender, dazu)["grund"] == "geaendert" and len(s.termine()[0]["teilnehmer"]) == 2
    assert s.termin_aufnehmen(kalender, dazu)["grund"] == "unveraendert" and s.stand() == stand + 2
    assert s.termin_aufnehmen(kalender, verschoben)["grund"] == "geaendert" and s.stand() == stand + 3
    # Ganztägig, ohne Ende: ein Tag.
    s.termin_aufnehmen(kalender, {"kennung": "abgabe", "titel": "Abgabe", "beginn": "2026-11-13", "ganztags": True})
    assert [(t["titel"], t["beginn"], t["ende"], t["ganztags"]) for t in s.termine()] == [
        ("Abgabe", "2026-11-13", "2026-11-13", True), ("Baubesprechung", "2026-11-13T08:00:00Z", "2026-11-13T09:00:00Z", False)]
    assert [t["titel"] for t in s.termine(von="2026-11-13", bis="2026-11-13")] == ["Abgabe", "Baubesprechung"]
    assert s.termine(von="2026-11-14") == [] and s.termine(bis="2026-11-12") == []
    post = s.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "Mail"})["id"]
    for konto, aenderung, code in ((post, {}, "konto_kanal"), (99, {}, "unbekannt"), (kalender, {"beginn": "2026-11-12T14:00:00"}, "zeitpunkt"),
                                   (kalender, {"ende": "2026-11-12T13:00:00+01:00"}, "zeitraum"), (kalender, {"ganztags": True}, "datum"),
                                   (kalender, {"kennung": " "}, "eingabe"), (kalender, {"wiederholung": "wöchentlich"}, "eingabe"),
                                   (kalender, {"teilnehmer": [{"art": "mail", "wert": "kein"}]}, "mailadresse")):
        with fehler(code):
            s.termin_aufnehmen(konto, {**roh_termin, **aenderung})
    for angaben in ({"von": "13.11.2026"}, {"bis": "2026-11-13T00:00:00Z"}):
        with fehler("datum"):
            s.termine(**angaben)


# ---- Stand (AC-21) -------------------------------------------------------------------------------------------------

def test_stand_zaehlt_nur_wirksame_aenderungen(post):
    s, konto = post
    stand = s.stand()
    s.rohnachricht_aufnehmen(konto, roh(1))
    assert s.stand() == stand + 1
    s.rohnachricht_aufnehmen(konto, roh(1))
    with fehler("zeitpunkt"):
        s.rohnachricht_aufnehmen(konto, roh(2, zeit="kaputt"))
    s.unterhaltungen(), s.suche("nachricht"), s.konten(), s.personen(), s.termine(), s.gruppen()
    assert s.stand() == stand + 1
    s.rohnachricht_aufnehmen(konto, roh(2))
    assert s.stand() == stand + 2


# ---- Nachgetragen nach der unabhängigen Prüfung -------------------------------------------------------------------

def test_abschnittsgrenze_mitten_in_gleichen_zeitpunkten(speicher):
    # AC-16 bis AC-18: Die Marke trägt Zeitpunkt UND Nummer. Liegt die Grenze zwischen Einträgen derselben Sekunde,
    # geht trotzdem keiner verloren und keiner kommt doppelt.
    s = speicher
    konto = s.konto_anlegen({"kanal": "signal", "kurzname": "signal", "bezeichnung": "Signal"})["id"]
    for nr in range(1, 8):  # sieben Chats, jeder mit einer Nachricht in derselben Sekunde
        s.rohnachricht_aufnehmen(konto, {"kennung": f"n{nr}", "unterhaltung": {"kennung": f"chat{nr}"}, "zeit": "2026-11-05T08:00:00Z",
                                         "von": {"art": "telefon", "wert": f"01713920{nr:03d}"}, "text": f"Gleichzeitig {nr}"})
    for nr in range(8, 15):  # und sieben Nachrichten derselben Sekunde in einem Chat
        s.rohnachricht_aufnehmen(konto, {"kennung": f"n{nr}", "unterhaltung": {"kennung": "chat1"}, "zeit": "2026-11-05T09:00:00Z",
                                         "von": {"art": "telefon", "wert": "01713920001"}, "text": f"Gleichzeitig {nr}"})

    def alles(lesen, schluessel, **angaben):
        gesammelt, marke = [], None
        while True:
            abschnitt = lesen(vor=marke, anzahl=3, **angaben)
            gesammelt += abschnitt[schluessel]
            marke = abschnitt["weiter"]
            if marke is None:
                return gesammelt

    assert len({u["letzte_zeit"] for u in s.unterhaltungen()["unterhaltungen"][1:]}) == 1
    assert [u["id"] for u in alles(s.unterhaltungen, "unterhaltungen")] == [1, 7, 6, 5, 4, 3, 2]
    chat1 = s.unterhaltungen()["unterhaltungen"][0]["id"]
    nachrichten = alles(lambda **a: s.nachrichten(chat1, **a), "nachrichten")
    assert sorted(n["text"] for n in nachrichten) == sorted(f"Gleichzeitig {nr}" for nr in (1, *range(8, 15))) and len(nachrichten) == 8
    treffer = alles(lambda **a: s.suche("gleichzeitig", **a), "treffer")
    assert sorted(t["nachricht"] for t in treffer) == list(range(1, 15))


def test_geaenderte_nachricht_aendert_den_volltext(post):
    # Der Auslöser für Änderungen: gebraucht, sobald ein Paket Betreff oder Text nachträglich berichtigt.
    s, konto = post
    nummer = s.rohnachricht_aufnehmen(konto, roh(1, text="Zimtsterne backen"))["nachricht"]
    s.db.execute("UPDATE nachrichten SET text = 'Vanillekipferl backen' WHERE id = ?", (nummer,))
    assert s.suche("zimtsterne")["treffer"] == [] and len(s.suche("vanillekipferl")["treffer"]) == 1
    s.db.execute("INSERT INTO volltext (volltext, rank) VALUES ('integrity-check', 1)")


def test_verlauf_nennt_wer_wann_was(speicher):
    # AC-22
    import re
    from datetime import datetime, timezone
    s = speicher
    vorher = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    konto = s.konto_anlegen({"kanal": "whatsapp", "kurzname": "whatsapp", "bezeichnung": "WhatsApp", "nicht_fuer_claude": True})["id"]
    s.person_anlegen({"name": "Ida Sommer"})
    s.gruppe_waehlen(s.gruppe_melden(konto, {"kennung": "g", "titel": "Familie"})["id"], True)
    s.eigene_kennung_anlegen({"art": "telefon", "wert": "0171 3920001"})
    zeilen = [dict(z) for z in s.db.execute("SELECT * FROM verlauf ORDER BY id")]
    assert [(z["wer"], z["gegenstand"], z["art"]) for z in zeilen] == [
        ("ich", "konto", "angelegt"), ("ich", "person", "angelegt"), ("ich", "unterhaltung", "gruppe_gewaehlt"), ("ich", "kennung", "eigen")]
    assert zeilen[0]["angaben"] == '{"kanal": "whatsapp", "nicht_fuer_claude": true}'  # auch die Ausnahme für Claude steht im Verlauf
    for z in zeilen:
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", z["am"]) and z["am"] >= vorher and z["gegenstand_id"] > 0


def test_jede_lesende_methode_kennt_die_ausnahmen_fuer_claude():
    # Wer eine neue lesende Methode schreibt, muss sich zu „Nicht für Claude“ verhalten; sonst scheitert dieser Test.
    schreibend = {"unterhaltung_geoeffnet", "konto_anlegen", "konto_nicht_fuer_claude", "konto_fuer_meets", "abgewaehlte_gruppen_loeschen", "eigene_kennung_anlegen", "person_anlegen", "gruppe_melden", "chat_direkt_melden", "gruppe_waehlen", "absender_persoenlich",
                  "rohnachricht_aufnehmen", "abschnitt_aufnehmen", "vorlaeufige_uebernehmen", "konto_zustand_setzen", "termin_aufnehmen", "termine_abgleichen", "herkunft_entscheiden", "herkunft_vorschlagen", "buchungslinks_bewerten", "schliessen", "person_aendern", "personen_abgleichen",
                  "zusammenfuehren_vorschlagen", "vorschlag_beurteilen", "vorschlag_entscheiden", "personen_zusammenfuehren", "zusammenfuehrung_zuruecknehmen", "sichere_zusammenfuehren", "nachpruefung_oeffnen",
                  "kennung_zuordnen", "kennung_loesen", "kennung_loesen_zuruecknehmen", "person_vergessen", "unterhaltung_wartend", "unterhaltung_erledigt", "linkedin_kontakte_aufnehmen", "linkedin_einladungen_aufnehmen",
                  "linkedin_entscheiden", "linkedin_person_anlegen", "linkedin_person_zuruecknehmen", "linkedin_nachschlagen", "linkedin_nachschlagen_entscheiden", "veranstaltung_ablehnen", "veranstaltung_ablehnen_zuruecknehmen", "nachschlagen", "nachschlagen_entscheiden", "einordnung_setzen", "einordnung_verwerfen", "einordnung_wiederherstellen", "woher_schreiben", "woher_setzen", "hinweis_antworten", "regel_vorschlaege_ermitteln", "regel_vorschlag_machen", "regel_vorschlag_uebernehmen", "regel_vorschlag_ablehnen", "zusage_erledigen", "zusage_abhaken", "ueberblick_setzen",
                  "zugang_anlegen", "zugang_pruefen", "zugang_widerrufen", "lesen_protokollieren",
                  "code_anlegen", "code_einloesen", "codes_verwerfen", "aufgabe_anlegen",
                  "aufgabe_verbrauchen", "passkey_anlegen", "passkey_benutzt", "passkey_entziehen", "sitzung_anlegen",
                  "sitzung_benutzt", "sitzung_beenden", "programm_anlegen", "oauth_code_anlegen", "oauth_code_verbrauchen",
                  "oauth_codes_verwerfen", "oauth_zugang_anlegen", "oauth_erneuern", "ausgang_anlegen", "ausgang_ergebnis",
                  "ausgang_ablage",
                  "stil_ermitteln", "stil_alle", "stil_aendern", "stil_zuruecksetzen",
                  "push_schluessel", "push_abo_setzen", "push_abo_entfernen", "push_abo_verwerfen", "meldung_anlegen", "meldung_quittieren",
                  "entwurf_anlegen", "entwurf_aendern", "entwurf_verwerfen", "entwurf_wiederherstellen", "entwurf_gesendet",
                  "handgriff", "handgriff_zuruecknehmen", "regel_anlegen", "regel_muster_anlegen", "regel_zuruecknehmen", "antworten_aendern", "schreibzustand_setzen",
                  "schreibzustand_loeschen", "schreibzustand_entfernen",
                  "mitteilung_anlass_setzen", "mitteilung_merker_setzen", "kurz_wuenschen", "kurz_ablegen", "kurz_entfernen", "vorschlag_messung_ablegen", "claude_vorschlaege_aufraeumen", "bewertung_setzen",
                     "bewertung_versuch", "bewertung_lauf_vermerken", "bewertung_gelesen", "bewertung_verwerfen",
                     "vorgang_anlegen", "vorgang_zuordnen", "vorgang_zuordnung_zurueck", "vorgang_ab_hier", "vorgang_herausnahme_zurueck", "vorgang_zustand_setzen", "vorgang_zustand_waehlen", "vorgang_wahl_zurueck", "vorgang_warten", "nachfassen_versuch", "vorgang_erledigt_fragen", "vorgang_erledigt_antwort", "extrakt_setzen", "akte_schreiben", "akte_leeren", "akte_aendern", "akte_zurueck", "akte_zurueck_aufheben", "vorschlag_uebernehmen", "vorschlag_verwerfen", "vorgang_geoeffnet", "punkt_schreiben", "punkt_aendern", "punkt_zurueck", "punkt_oeffnen", "punkt_oeffnen_aufheben",
                  "vorgang_umbenennen", "vorgaenge_zusammenlegen", "vorgang_vorschlagen", "vorgang_getrennt_lassen",
                  "geraeteprotokoll_ablegen", "geraeteprotokoll_aufraeumen", "hinweis_geben", "hinweis_zuruecknehmen", "hinweis_vormerken", "hinweis_lauf",
                  "hinweis_vorschlagen", "firma_hinweis_vorschlagen", "firma_hinweis_geben", "unterhaltung_hinweis_vorschlagen", "unterhaltung_hinweis_geben", "vorgang_hinweis_vorschlagen", "vorgang_hinweis_geben", "hinweis_uebernehmen", "hinweis_verwerfen", "hinweis_rueckgaengig", "beurteilung_versuch",
                  "texte_ersetzen", "firma_anlegen", "firma_umbenennen", "firma_bezug_aendern", "firma_adressen_setzen", "firma_person_zuordnen",
                  "firma_person_loesen", "firma_rolle_setzen", "firma_zuruecknehmen", "firmen_zusammenlegen", "firma_fragen_suchen", "namen_bereinigen", "firma_frage_beurteilen", "firma_frage_entscheiden", "firma_frage_zuruecknehmen", "firma_beurteilung_versuch", "firma_lauf_setzen"}
    # Verraten nichts über Konten, Personen oder Nachrichten; `konto_marke` ist nur für den Abrufer da, die Passkeys und
    # Sitzungen nur für die Anmeldung (inbox/anmeldung.py), `codes_offen` nur für die Gesamtgrenze der Fehlversuche (#109).
    # `stil_messen` liefert nur Zahlen (Treffer, Versuche, Quote); `antworten_lesen` nur den Schalter des Setups (#182);
    # `kurzfassung_messung` nur Zahlen (Zeilen, mit Claude, verworfen, Anteile) für den Betreiber (#175), keinen Text,
    # keine Nummer, keinen Beleg. `schreibzustand(e)` nur für den Schreibpfad des Kalenders (#76): Adresse, ETag, Prüfwert,
    # Zeit und Fehlercode, kein Text und kein Name.
    ohne_inhalt = {"geraeteprotokoll", "stand", "bereit", "konto_marke", "passkey", "passkeys", "sitzung", "programm", "codes_offen", "stil_messen", "push_abos",
                   "antworten_lesen", "kurzfassung_messung", "schreibzustand", "schreibzustaende",
                   "mitteilung_anlaesse", "mitteilung_merker", "mitteilung_lage",
                   # Wächter der Mitteilungen (#523): nur Nummern von Vorgängen und Beginnzeiten, nie über den Konnektor erreichbar
                   "mitteilung_vorgaenge", "mitteilung_termine",
                   # Text der Mitteilung (#732): nur für die Geräte des Betreibers, ungefiltert, nie über den Konnektor erreichbar
                   "mitteilung_nachricht",
                   # Zusammenfassungen dafür (#732): Nummern und Ja/Nein; der Text nur für die Geräte des Betreibers
                   "kurz_moeglich", "kurz_offen", "kurz_lesen",
                       # Eingangslauf (#292): Nummern, Zeitpunkte und Zahlen; die Warteschlange enthält schon nur, was Claude sehen darf
                       "bewertung_offen", "bewertung_aelteste_offene", "bewertung_wiederholungen", "bewertung_aktuell", "bewertung_aufgegeben",
                       # Wissensschicht (#308): nur Nummern von Nachrichten, die Claude sehen darf
                       "extrakte_neu_zu_schreiben",
                       # Seiten für den Betreiber (#332): bewusst ungefiltert (er sieht auch „Nicht für Claude“), nie über den Konnektor erreichbar
                       # (tests/test_vorgaenge_web.py prüft das); Claude liest nur über vorgaenge, akten und akte mit fuer_claude
                       "vorgaenge_seite", "vorgang_seite", "vorgang_chat", "person_akte_seite", "vorgang_vorschlaege",
                       # Zustand je Vorgang (#419): für die Seiten des Betreibers ungefiltert; Claude liest ihn nur über vorgang_zustaende_der_unterhaltung (mit fuer_claude)
                       "vorgang_zustand", "vorgang_erledigt_frage",
                       # Entwürfe nachholen (#342): nur Nummern sichtbarer Mails, ein Versuchsvermerk und ein Ja/Nein
                       "entwurf_nachholen_offen", "nachfassen_entwurf_offen", "entwurf_nachholen_versuch", "entwurf_von_claude_da",
                       # Abruf von Beeper (#355): ob eine Gruppe eingelesen wird und der Zeitpunkt ihrer jüngsten Nachricht, kein Text
                       "gruppe_stand",
                       # LinkedIn über Beeper (#8): interner Abgleich der beiden Abrufe, ohne Text, nie über den Konnektor erreichbar
                       "direkte_nachrichten_um",
                       # Hinweise des Betreibers (#353): nur zu Personen, die Claude sehen darf (tests/test_hinweise.py)
                       "hinweise_faellig", "hinweis_vorher",  # #678: frühere Hinweise samt Antwort, ebenso nur zu sichtbaren Personen
                       # Abwägen (#388): offene Paare nur, wenn Claude beide Personen und die Belege sehen darf (Nummern, Gründe); Ja/Nein; nur Zahlen
                       "beurteilung_offen", "beurteilt", "firma_beurteilung_offen", "firma_beurteilt", "beurteilung_zahlen", "nachpruefung_zahlen",
                       # „Was gerade läuft“ nach dem Zusammenlegen (#741): nur Nummern von Firmen mit einem für Claude sichtbaren Ansprechpartner; Ja/Nein
                       "firma_lauf_neu_offen", "firma_lauf_neu_fertig",
                       # Lesekopie für den Vorrat (#414): nur eine zweite Verbindung, kein Inhalt (sie filtert selbst wie das Original)
                       "lesekopie", "lesekopie_moeglich",
                   # Inbox nur Persönliches (#716): nur Ja/Nein, für Vorrat und Mitteilungen des Betreibers
                   "inbox_bleibt"}
    oeffentlich = {name for name, wert in vars(Speicher).items() if inspect.isfunction(wert) and not name.startswith("_")}
    assert schreibend | ohne_inhalt <= oeffentlich
    for name in oeffentlich - schreibend - ohne_inhalt:
        parameter = inspect.signature(getattr(Speicher, name)).parameters
        assert "fuer_claude" in parameter and parameter["fuer_claude"].default is False, name


def test_personen_in_laesst_ausgenommene_fuer_claude_weg(speicher):
    s = speicher
    offen = s.konto_anlegen({"kanal": "signal", "kurzname": "signal", "bezeichnung": "Signal"})["id"]
    geheim = s.konto_anlegen({"kanal": "whatsapp", "kurzname": "whatsapp", "bezeichnung": "WhatsApp", "nicht_fuer_claude": True})["id"]
    for konto, kennung, nummer in ((offen, "u1", "0176 11111111"), (offen, "u2", "0176 22222222"), (geheim, "u3", "0176 33333333")):
        s.rohnachricht_aufnehmen(konto, {"kennung": "n" + kennung, "unterhaltung": {"kennung": kennung, "art": "direkt"}, "zeit": "2026-11-05T08:00:00Z",
                                         "von": {"art": "telefon", "wert": nummer}, "text": "Hallo"})
    anna = s.person_anlegen({"name": "Anna Beispiel", "kennungen": [{"art": "telefon", "wert": "0176 11111111"}]})["id"]
    bert = s.person_anlegen({"name": "Bert Beispiel", "nicht_fuer_claude": True, "kennungen": [{"art": "telefon", "wert": "0176 22222222"}]})["id"]
    cora = s.person_anlegen({"name": "Cora Beispiel", "kennungen": [{"art": "telefon", "wert": "0176 33333333"}]})["id"]
    alle = [u["id"] for u in s.unterhaltungen()["unterhaltungen"]]
    assert s.personen_in(alle) == sorted([anna, bert, cora])
    # Bert ist ausgenommen, Cora schreibt nur über ein ausgenommenes Konto: beide fehlen für Claude.
    assert s.personen_in(alle, fuer_claude=True) == [anna]


def test_gruppen_und_konto_fuer_claude(speicher):
    s = speicher
    offen = s.konto_anlegen({"kanal": "whatsapp", "kurzname": "whatsapp", "bezeichnung": "WhatsApp"})["id"]
    geheim = s.konto_anlegen({"kanal": "signal", "kurzname": "signal-beirat", "bezeichnung": "Signal Beirat", "nicht_fuer_claude": True})["id"]
    familie = s.gruppe_melden(offen, {"kennung": "g1", "titel": "Familie"})["id"]
    s.gruppe_melden(geheim, {"kennung": "g2", "titel": "Beirat intern"})
    assert [g["titel"] for g in s.gruppen()] == ["Beirat intern", "Familie"]
    assert s.gruppen(fuer_claude=True) == []  # noch nicht entschieden: für Claude gibt es die Gruppe nicht
    s.gruppe_waehlen(familie, True)
    assert [g["titel"] for g in s.gruppen(fuer_claude=True)] == ["Familie"]
    assert s.konto(geheim)["bezeichnung"] == "Signal Beirat" and s.konto(offen, fuer_claude=True)["id"] == offen
    with fehler("unbekannt"):
        s.konto(geheim, fuer_claude=True)
    # Schreibt eine ausgenommene Person in der Gruppe mit, fehlt für Claude auch die Gruppe in der Liste.
    s.rohnachricht_aufnehmen(offen, {"kennung": "n1", "unterhaltung": {"kennung": "g1", "art": "gruppe"}, "zeit": "2026-11-05T08:00:00Z",
                                     "von": {"art": "telefon", "wert": "0176 04069077"}, "text": "Hallo"})
    s.person_anlegen({"name": "Dr. Helene Voss", "nicht_fuer_claude": True, "kennungen": [{"art": "telefon", "wert": "0176 04069077"}]})
    assert s.gruppen(fuer_claude=True) == [] and len(s.gruppen()) == 2


def test_ausnahme_greift_schon_bevor_die_person_selbst_schreibt(speicher):
    # Befund der Prüfung: eine eigene Chat-Nachricht ohne Empfänger an eine ausgenommene Person. Der Abrufer nennt die
    # Beteiligten des Chats; damit ist die Unterhaltung von der ersten Nachricht an für Claude verborgen.
    s = speicher
    konto = s.konto_anlegen({"kanal": "signal", "kurzname": "signal", "bezeichnung": "Signal"})["id"]
    s.person_anlegen({"name": "Dr. Helene Voss", "nicht_fuer_claude": True, "kennungen": [{"art": "telefon", "wert": "0176 04069077"}]})
    chat = {"kennung": "chat-helene", "titel": "Helene Voss", "beteiligte": [{"art": "telefon", "wert": "+49 176 04069077", "name": "Helene Voss"}]}
    u = s.rohnachricht_aufnehmen(konto, {"kennung": "n1", "unterhaltung": chat, "zeit": "2026-11-05T08:00:00Z", "richtung": "ausgehend",
                                         "von": {"art": "signal", "wert": "mein-profil-erfunden"}, "text": "Die Belege sind unterwegs."})["unterhaltung"]
    kopf = s.unterhaltung(u)
    # Beteiligt ist die Person aus dem Chat, nicht mein eigenes Profil (die Quelle sagt selbst: von mir).
    assert [(b["wert"], b["person"]["name"]) for b in kopf["beteiligte"]] == [("+4917604069077", "Dr. Helene Voss")]
    assert s.unterhaltungen(fuer_claude=True)["unterhaltungen"] == [] and s.suche("Belege", fuer_claude=True)["treffer"] == []
    with fehler("unbekannt"):
        s.nachrichten(u, fuer_claude=True)
    # Auch eine nur vorgeschlagene Zuordnung zu einer ausgenommenen Person verbirgt (im Zweifel wird nicht ausgeliefert).
    u2 = s.rohnachricht_aufnehmen(konto, {"kennung": "n2", "zeit": "2026-11-05T09:00:00Z", "von": {"art": "telefon", "wert": "0171 3920063"},
                                          "text": "Rückruf erbeten"})["unterhaltung"]
    assert [x["id"] for x in s.unterhaltungen(fuer_claude=True)["unterhaltungen"]] == [u2]
    s.db.execute("UPDATE kennungen SET person_id = 1, stand = 'vorgeschlagen' WHERE wert = '+491713920063'")
    assert s.unterhaltungen(fuer_claude=True)["unterhaltungen"] == [] and s.unterhaltung(u2)["beteiligte"][0]["person"] is None


def test_nachricht_ohne_absender_und_mit_unlesbaren_zeichen(post):
    # Was echte Postfächer liefern: kein brauchbarer Absender, nicht lesbare Bytes, überlange Betreffzeilen.
    s, konto = post
    kaputt = "Unzustellbar \udcff\x00 Ende"
    ergebnis = s.rohnachricht_aufnehmen(konto, {"kennung": "<bounce@keller.example>", "zeit": "2026-11-05T08:00:00Z", "von": None,
                                               "an": [{"art": "mail", "wert": "robin@keller.example", "name": "x" * 500}],
                                               "betreff": "B" * 3000, "text": kaputt, "anhaenge": [{"name": "n" * 900, "art": "a" * 300}]})
    assert ergebnis["aufgenommen"] is True
    (nachricht,) = s.nachrichten(ergebnis["unterhaltung"])["nachrichten"]
    assert nachricht["von"] is None and nachricht["richtung"] == "eingehend" and nachricht["text"] == "Unzustellbar \ufffd\ufffd Ende"
    assert len(nachricht["betreff"]) == 1000 and len(nachricht["anhaenge"][0]["name"]) == 300 and len(nachricht["an"][0]["name"]) == 200
    assert s.unterhaltung(ergebnis["unterhaltung"])["beteiligte"] == []
    (treffer,) = s.suche("unzustellbar")["treffer"]
    assert treffer["von"] is None and s.suche("unzustellbar", fuer_claude=True)["treffer"] == [treffer]


def test_zeitpunkte_weit_weg_bringen_das_blaettern_nicht_durcheinander(post):
    # Befund der Prüfung: Ein Jahr unter 1000 bekam drei Stellen, sortierte als neueste und brach das Blättern.
    s, konto = post
    for nr, zeit in ((1, "0999-01-01T00:00:00Z"), (2, "2026-11-05T08:00:00Z"), (3, "2999-12-31T23:59:59Z")):
        u = s.rohnachricht_aufnehmen(konto, roh(nr, zeit=zeit))["unterhaltung"]
    gesammelt, marke = [], None
    while True:
        abschnitt = s.nachrichten(u, vor=marke, anzahl=1)
        gesammelt += abschnitt["nachrichten"]
        marke = abschnitt["weiter"]
        if marke is None:
            break
    assert [n["zeit"] for n in gesammelt] == ["2999-12-31T23:59:59Z", "2026-11-05T08:00:00Z", "0999-01-01T00:00:00Z"]


def test_serientermine_ueberschreiben_sich_nicht(speicher):
    # Befund der Prüfung: Die Termine einer Serie teilen ihre Kennung; `folge` hält sie auseinander.
    s = speicher
    kalender = s.konto_anlegen({"kanal": "kalender", "kurzname": "kalender", "bezeichnung": "Kalender"})["id"]
    serie = {"kennung": "teamrunde@buero-keller.example", "titel": "Teamrunde"}
    for folge, tag in (("2026-11-02", "02"), ("2026-11-09", "09")):
        assert s.termin_aufnehmen(kalender, {**serie, "folge": folge, "beginn": f"2026-11-{tag}T09:00:00+01:00"})["grund"] == ""
    assert [(t["kennung"], t["folge"], t["beginn"]) for t in s.termine()] == [
        ("teamrunde@buero-keller.example", "2026-11-02", "2026-11-02T08:00:00Z"), ("teamrunde@buero-keller.example", "2026-11-09", "2026-11-09T08:00:00Z")]
    # Ein einzelner Termin der Serie wird verschoben; die anderen bleiben.
    assert s.termin_aufnehmen(kalender, {**serie, "folge": "2026-11-09", "beginn": "2026-11-10T09:00:00+01:00"})["grund"] == "geaendert"
    assert [t["beginn"] for t in s.termine()] == ["2026-11-02T08:00:00Z", "2026-11-10T08:00:00Z"]
    assert s.termin_aufnehmen(kalender, {**serie, "folge": "2026-11-02", "beginn": "2026-11-02T09:00:00+01:00"})["grund"] == "unveraendert"


def test_stille_annahmen_sind_geschlossen(post, tmp_path):
    s, konto = post
    direkt = s.rohnachricht_aufnehmen(konto, roh())
    # Eine vorhandene direkte Unterhaltung lässt sich nicht zur Gruppe erklären.
    with fehler("unterhaltung_art"):
        s.gruppe_melden(konto, {"kennung": "faden-1", "titel": "Papas 70."})
    assert s.gruppen() == [] and s.unterhaltung(direkt["unterhaltung"])["art"] == "direkt"
    # Dieselbe Nummer in zwei Schreibweisen ist eine Kennung, kein Widerspruch.
    person = s.person_anlegen({"name": "Wolfgang Sommer", "kennungen": [{"art": "telefon", "wert": "0171 3920042"}, {"art": "telefon", "wert": "+49 171 39200-42"}]})
    assert [k["wert"] for k in person["kennungen"]] == ["+491713920042"]
    # Kurzname und Marke bis zum letzten Zeichen geprüft.
    with fehler("kurzname"):
        s.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat\n", "bezeichnung": "Mail"})
    with fehler("marke"):
        s.unterhaltungen(vor="2026-11-03T18:01:00Z~1\n")
    # Eine Datei von einem neueren Programm wird nicht angefasst.
    pfad = str(tmp_path / "neuer.sqlite")
    db = sqlite3.connect(pfad)
    db.execute(f"PRAGMA user_version = {len(speicher_modul.SCHEMA) + 1}")
    db.close()
    with fehler("schema_neuer"):
        Speicher(pfad)
    db = sqlite3.connect(pfad)
    assert db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA) + 1 and not db.execute("SELECT name FROM sqlite_master").fetchall()
    db.close()


def test_richtung_der_quelle_gilt(post):
    # AC-14: Sagt die Quelle „eingehend“, bleibt es dabei, auch wenn der Absender eine eigene Adresse ist (Mail an mich selbst).
    s, konto = post
    s.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    selbst = {"von": {"art": "mail", "wert": "robin@keller.example"}, "an": [{"art": "mail", "wert": "robin@keller.example"}]}
    u = s.rohnachricht_aufnehmen(konto, roh(1, **selbst, richtung="eingehend"))["unterhaltung"]
    s.rohnachricht_aufnehmen(konto, roh(2, **selbst))
    assert [n["richtung"] for n in s.nachrichten(u)["nachrichten"]] == ["eingehend", "ausgehend"]


def test_abgewaehlte_gruppe_nichts_neues_und_nichts_mehr_fuer_claude(speicher):
    # Entscheidung „Gruppe wieder abwählen“: sofort nichts Neues, Claude bekommt nichts mehr, der Zeitpunkt ist vermerkt;
    # die alten Nachrichten liegen noch da (das Löschen nach 30 Tagen folgt mit den Chat-Kanälen), ein Ja nimmt alles zurück.
    s = speicher
    konto = s.konto_anlegen({"kanal": "whatsapp", "kurzname": "whatsapp", "bezeichnung": "WhatsApp"})["id"]
    gruppe = s.gruppe_melden(konto, {"kennung": "g1", "titel": "Laufgruppe"})["id"]

    def nachricht(nr):
        return s.rohnachricht_aufnehmen(konto, {"kennung": f"n{nr}", "unterhaltung": {"kennung": "g1", "art": "gruppe"},
                                               "zeit": f"2026-11-05T08:0{nr}:00Z", "von": {"art": "telefon", "wert": "0171 3920063"},
                                               "text": f"Treffpunkt Stadtpark {nr}"})

    s.gruppe_waehlen(gruppe, True)
    assert nachricht(1)["aufgenommen"] and s.gruppen()[0]["abgewaehlt_am"] is None
    assert len(s.suche("stadtpark", fuer_claude=True)["treffer"]) == 1 and s.unterhaltung(gruppe, fuer_claude=True)["id"] == gruppe

    ab = s.gruppe_waehlen(gruppe, False)
    assert ab["ausgewaehlt"] is False and ab["abgewaehlt_am"] == s.db.execute("SELECT am FROM verlauf ORDER BY id DESC").fetchone()[0]
    assert nachricht(2) == {"aufgenommen": False, "grund": "gruppe_nicht_ausgewaehlt", "nachricht": None, "unterhaltung": gruppe}
    # Für mich liegen die alten Nachrichten noch da, für Claude ist die Gruppe weg.
    assert len(s.nachrichten(gruppe)["nachrichten"]) == 1 and len(s.suche("stadtpark")["treffer"]) == 1
    assert s.suche("stadtpark", fuer_claude=True)["treffer"] == [] and s.unterhaltungen(fuer_claude=True)["unterhaltungen"] == []
    assert s.gruppen(fuer_claude=True) == []
    for lesen in (s.unterhaltung, s.nachrichten):
        with fehler("unbekannt"):
            lesen(gruppe, fuer_claude=True)
    zeitpunkt = ab["abgewaehlt_am"]
    assert s.gruppe_waehlen(gruppe, False)["abgewaehlt_am"] == zeitpunkt  # dieselbe Wahl noch einmal: die Frist läuft weiter

    zurueck = s.gruppe_waehlen(gruppe, True)
    assert zurueck["ausgewaehlt"] is True and zurueck["abgewaehlt_am"] is None
    assert nachricht(3)["aufgenommen"] and len(s.suche("stadtpark", fuer_claude=True)["treffer"]) == 2


# ---- Paket 2 (E-Mail): Fäden, Abschnitt mit Marke, Zustand (docs/specs/feature/email.md) ---------------------------

@pytest.fixture
def konto(speicher):
    """Ein Mail-Konto ohne eigene Adressen: (Speicher, Nummer des Kontos)."""
    return speicher, speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"})["id"]


def brief(kennung, verweise=(), minute=0, titel="Angebot", art="direkt", von="jonas.albrecht@albrecht-holzbau.example", **mehr) -> dict:
    """Eine erfundene Mail, wie der Mail-Abrufer sie liefert: mit Verweisen statt einer Faden-Kennung."""
    return {"kennung": kennung, "verweise": list(verweise), "unterhaltung": {"titel": titel, "art": art},
            "zeit": f"2026-11-03T10:{minute:02d}:00+01:00", "von": {"art": "mail", "wert": von},
            "an": [{"art": "mail", "wert": "robin@keller.example"}], "betreff": titel, "text": f"Text {kennung}", **mehr}


def test_faden_ueber_verweise(konto):
    # AC-16
    s, k = konto
    a = s.rohnachricht_aufnehmen(k, brief("<a>"))
    b = s.rohnachricht_aufnehmen(k, brief("<b>", ["<a>"], 1))
    c = s.rohnachricht_aufnehmen(k, brief("<c>", ["<a>", "<b>"], 2))
    d = s.rohnachricht_aufnehmen(k, brief("<d>", ["<c>"], 3))  # nur der unmittelbare Vorgänger (In-Reply-To)
    fremd = s.rohnachricht_aufnehmen(k, brief("<x>", [], 4))  # gleicher Titel, kein Verweis
    assert a["unterhaltung"] == b["unterhaltung"] == c["unterhaltung"] == d["unterhaltung"] != fremd["unterhaltung"]
    u = s.unterhaltung(a["unterhaltung"])
    assert (u["anzahl"], u["erste_zeit"], u["letzte_zeit"]) == (4, "2026-11-03T09:00:00Z", "2026-11-03T09:03:00Z")
    assert s.db.execute("SELECT quelle_kennung FROM unterhaltungen WHERE id = ?", (a["unterhaltung"],)).fetchone()[0] == "faden:<a>"
    assert s.rohnachricht_aufnehmen(k, brief("<c>", ["<x>"], 9))["grund"] == "doppelt"  # dieselbe noch einmal ändert auch den Faden nicht
    assert s.unterhaltung(fremd["unterhaltung"])["anzahl"] == 1


def test_antwort_vor_der_ersten_mail_und_ueber_konten_hinweg(konto):
    s, k = konto
    antwort = s.rohnachricht_aufnehmen(k, brief("<b>", ["<a>"], 5, titel="Angebot"))
    erste = s.rohnachricht_aufnehmen(k, brief("<a>", [], 0))
    assert erste["unterhaltung"] == antwort["unterhaltung"] and s.unterhaltung(erste["unterhaltung"])["anzahl"] == 2
    # Ein anderes Konto hat seine eigenen Fäden, auch bei denselben Kennungen.
    anderes = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-arbeit", "bezeichnung": "Mail Büro"})["id"]
    dort = s.rohnachricht_aufnehmen(anderes, brief("<c>", ["<a>", "<b>"], 6))
    assert dort["unterhaltung"] != erste["unterhaltung"] and s.unterhaltung(dort["unterhaltung"])["konto"]["id"] == anderes


def test_getrennte_faeden_werden_eins_wenn_eine_mail_sie_verbindet(konto):
    """Der Eingang wird vor „Gesendet“ abgeholt: Zwei Antworten beziehen sich auf eigene Mails, die noch fehlen."""
    s, k = konto
    s.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    erste = s.rohnachricht_aufnehmen(k, brief("<a>", [], 0))
    spaet = s.rohnachricht_aufnehmen(k, brief("<c>", ["<b>"], 2, titel="Rückfrage", von="mehmet@yilmaz-elektro.example"))
    notiz = s.rohnachricht_aufnehmen(k, brief("<e>", ["<d>"], 4, titel="Abwesend", art="automatisch"))
    assert len({erste["unterhaltung"], spaet["unterhaltung"], notiz["unterhaltung"]}) == 3
    stand = s.stand()
    meine = s.rohnachricht_aufnehmen(k, brief("<b>", ["<a>"], 1, von="robin@keller.example"))  # verbindet die ersten beiden
    assert meine["unterhaltung"] == erste["unterhaltung"] and s.stand() == stand + 1
    with pytest.raises(Fehler, match="^unbekannt$"):
        s.unterhaltung(spaet["unterhaltung"])
    u = s.unterhaltung(erste["unterhaltung"])
    assert (u["anzahl"], u["titel"], u["art"], u["letzte_zeit"]) == (3, "Angebot", "direkt", "2026-11-03T09:02:00Z")
    assert sorted(b["wert"] for b in u["beteiligte"]) == ["jonas.albrecht@albrecht-holzbau.example", "mehmet@yilmaz-elektro.example"]
    assert [n["betreff"] for n in s.nachrichten(u["id"])["nachrichten"]] == ["Angebot", "Angebot", "Rückfrage"]
    # Und die dritte: Es bleibt die Unterhaltung mit der ältesten Nachricht, mit ihrer Art.
    s.rohnachricht_aufnehmen(k, brief("<d>", ["<a>", "<b>", "<c>"], 3, von="robin@keller.example"))
    u = s.unterhaltung(erste["unterhaltung"])
    assert (u["anzahl"], u["art"]) == (5, "direkt") and len(s.unterhaltungen()["unterhaltungen"]) == 1
    assert s.db.execute("SELECT COUNT(DISTINCT unterhaltung_id), COUNT(*) FROM verweise").fetchone()[:] == (1, 5)
    assert len(s.suche("Text")["treffer"]) == 5 and {t["unterhaltung"]["id"] for t in s.suche("Text")["treffer"]} == {u["id"]}
    # Eine spätere Antwort auf die Mail aus dem aufgelösten Faden findet die vereinte Unterhaltung.
    assert s.rohnachricht_aufnehmen(k, brief("<f>", ["<e>"], 5))["unterhaltung"] == u["id"]


def test_verweise_grenzen(konto):
    s, k = konto
    with pytest.raises(Fehler, match="^eingabe$"):  # Faden-Kennung und Verweise zugleich
        s.rohnachricht_aufnehmen(k, {**brief("<a>"), "unterhaltung": {"kennung": "faden-1"}})
    for falsch in ("<a>", [1], [""], ["x" * 1001]):
        with pytest.raises(Fehler, match="^eingabe$"):
            s.rohnachricht_aufnehmen(k, {**brief("<a>"), "verweise": falsch})
    assert s.unterhaltungen()["unterhaltungen"] == [] and s.stand() == 1
    viele = [f"<v{n}>" for n in range(500)]
    lang = s.rohnachricht_aufnehmen(k, brief("<lang>", ["<" + "w" * 950 + ">"] + viele, 1))
    assert s.db.execute("SELECT COUNT(*) FROM verweise").fetchone()[0] == speicher_modul.VERWEISE_HOECHSTENS + 1
    assert len(s.db.execute("SELECT quelle_kennung FROM unterhaltungen").fetchone()[0]) == 6 + 64  # überlange Wurzel als Prüfwert
    assert s.rohnachricht_aufnehmen(k, brief("<n>", ["<v499>"], 2))["unterhaltung"] == lang["unterhaltung"]
    ohne = s.rohnachricht_aufnehmen(k, {"kennung": "<ohne>", "verweise": [], "zeit": "2026-11-03T10:00:00+01:00"})  # ohne Angabe zur Unterhaltung
    assert s.unterhaltung(ohne["unterhaltung"])["art"] == "direkt"


def test_abschnitt_mit_marke_ist_alles_oder_nichts(konto):
    # AC-06
    s, k = konto
    assert s.konto_marke(k) == {}
    ergebnis = s.abschnitt_aufnehmen(k, [brief("<a>"), brief("<b>", ["<a>"], 1), brief("<a>")], {"eingang": {"nummer": 2}})
    assert (ergebnis["aufgenommen"], ergebnis["doppelt"]) == (2, 1) and [e["grund"] for e in ergebnis["ergebnisse"]] == ["", "", "doppelt"]
    assert s.konto_marke(k) == {"eingang": {"nummer": 2}} and s.stand() == 2  # eine Änderung für den ganzen Abschnitt
    stand = s.stand()
    with pytest.raises(Fehler, match="^zeitpunkt$"):
        s.abschnitt_aufnehmen(k, [brief("<c>", [], 2), {**brief("<d>"), "zeit": "2026-11-03T10:00:00"}, brief("<e>", [], 3)], {"eingang": {"nummer": 5}})
    assert s.konto_marke(k) == {"eingang": {"nummer": 2}} and s.stand() == stand
    assert s.db.execute("SELECT COUNT(*) FROM nachrichten").fetchone()[0] == 2 and s.suche("Text")["treffer"].__len__() == 2
    # Nur die Marke, nur Nachrichten, nichts von beidem.
    assert s.abschnitt_aufnehmen(k, [], {"eingang": {"nummer": 9}})["aufgenommen"] == 0 and s.konto_marke(k)["eingang"]["nummer"] == 9
    assert s.stand() == stand + 1
    assert s.abschnitt_aufnehmen(k, [], {"eingang": {"nummer": 9}})["ergebnisse"] == [] and s.stand() == stand + 1  # dieselbe Marke: keine Änderung
    assert s.abschnitt_aufnehmen(k, [brief("<f>", [], 5)])["aufgenommen"] == 1 and s.konto_marke(k)["eingang"]["nummer"] == 9
    for falsch in ("marke", [1], {"x": float("nan")}, {"x": object()}, {"x": "y" * 20_000}):
        with pytest.raises(Fehler, match="^eingabe$"):
            s.abschnitt_aufnehmen(k, [], falsch)
    with pytest.raises(Fehler, match="^eingabe$"):
        s.abschnitt_aufnehmen(k, "keine Liste")
    kalender = s.konto_anlegen({"kanal": "kalender", "kurzname": "kalender", "bezeichnung": "Kalender"})["id"]
    with pytest.raises(Fehler, match="^konto_kanal$"):
        s.abschnitt_aufnehmen(kalender, [], {})
    with pytest.raises(Fehler, match="^unbekannt$"):
        s.konto_marke(999)


def test_zustand_eines_kontos(konto, monkeypatch):
    # AC-18
    s, k = konto
    uhr = iter(f"2026-12-01T12:{minute:02d}:00Z" for minute in range(60))
    monkeypatch.setattr(speicher_modul, "_jetzt", lambda: next(uhr))
    stand = s.stand()
    gestoert = s.konto_zustand_setzen(k, "gestoert", "verbindung")
    assert (gestoert["zustand"], gestoert["zustand_grund"], gestoert["zustand_seit"], gestoert["letzter_abruf"]) == ("gestoert", "verbindung", "2026-12-01T12:00:00Z", None)
    assert s.stand() == stand + 1
    assert s.konto_zustand_setzen(k, "gestoert", "verbindung") == gestoert and s.stand() == stand + 1
    anders = s.konto_zustand_setzen(k, "gestoert", "anmeldung")
    assert (anders["zustand_grund"], anders["zustand_seit"]) == ("anmeldung", "2026-12-01T12:00:00Z") and s.stand() == stand + 2
    laeuft = s.konto_zustand_setzen(k, "laeuft")
    assert (laeuft["zustand"], laeuft["zustand_grund"]) == ("laeuft", "") and laeuft["zustand_seit"] > anders["zustand_seit"]
    assert laeuft["letzter_abruf"] > laeuft["zustand_seit"] and s.stand() == stand + 3
    wieder = s.konto_zustand_setzen(k, "laeuft")
    assert wieder["letzter_abruf"] > laeuft["letzter_abruf"] and wieder["zustand_seit"] == laeuft["zustand_seit"] and s.stand() == stand + 3
    angehalten = s.konto_zustand_setzen(k, "angehalten")
    assert angehalten["zustand"] == "angehalten" and angehalten["letzter_abruf"] == wieder["letzter_abruf"]
    for zustand, grund in (("neu", ""), ("kaputt", ""), ("gestoert", ""), ("gestoert", "wetter"), ("laeuft", "verbindung"), ("angehalten", "intern")):
        with pytest.raises(Fehler, match="^zustand$"):
            s.konto_zustand_setzen(k, zustand, grund)
    with pytest.raises(Fehler, match="^unbekannt$"):
        s.konto_zustand_setzen(999, "laeuft")
    assert s.konto(k) == angehalten


def test_neue_stufen_kommen_zu_einer_datei_der_stufe_1_dazu(tmp_path):
    pfad = str(tmp_path / "inbox.sqlite")
    db = sqlite3.connect(pfad, isolation_level=None)
    db.executescript("BEGIN;" + speicher_modul.SCHEMA[0] + "PRAGMA user_version = 1; COMMIT;")
    db.execute("INSERT INTO konten (kanal, kurzname, bezeichnung, erstellt) VALUES ('mail', 'mail-privat', 'Mail privat', '2026-11-01T00:00:00Z')")
    db.close()
    s = Speicher(pfad)  # eine Datei aus Paket 1 wird angehoben, ihre Daten bleiben
    assert s.db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA) and len(s.konten()) == 1
    assert s.rohnachricht_aufnehmen(1, brief("<a>"))["aufgenommen"] is True
    s.schliessen()


# Befunde der unabhängigen Prüfung zu Paket 2

def test_art_und_titel_des_fadens_kommen_von_der_aeltesten_mail(konto):
    """Meine Frage liegt nur in „Gesendet“ und wird nach der Abwesenheitsnotiz und der Antwort abgeholt."""
    s, k = konto
    notiz = s.rohnachricht_aufnehmen(k, brief("<n>", ["<frage>"], 5, titel="Automatische Antwort: Frage zum Dach", art="automatisch"))
    s.rohnachricht_aufnehmen(k, brief("<a>", ["<frage>"], 9, titel="Frage zum Dach"))
    assert s.unterhaltung(notiz["unterhaltung"])["art"] == "automatisch"
    s.rohnachricht_aufnehmen(k, {**brief("<frage>", [], 0, titel="Frage zum Dach", von="robin@keller.example"), "richtung": "ausgehend"})
    u = s.unterhaltung(notiz["unterhaltung"])
    assert (u["art"], u["titel"], u["anzahl"]) == ("direkt", "Frage zum Dach", 3)
    # Eine spätere Mail ändert daran nichts mehr, auch keine ältere ohne Titel den Titel.
    s.rohnachricht_aufnehmen(k, brief("<r>", ["<a>"], 20, titel="Werbung", art="rundschreiben"))
    assert s.unterhaltung(u["id"])["art"] == "direkt" and s.unterhaltung(u["id"])["titel"] == "Frage zum Dach"


def test_dieselbe_mail_aus_gesendet_macht_sie_zu_meiner(konto):
    s, k = konto
    zweit, ida = "bauherr@lindenhof-projekt.example", "ida.sommer@sommer-familie.example"
    an = [{"art": "mail", "wert": ida}]
    im_eingang = s.rohnachricht_aufnehmen(k, {**brief("<m>", von=zweit), "an": an, "richtung": "eingehend"})
    u = s.unterhaltung(im_eingang["unterhaltung"])
    assert sorted(b["wert"] for b in u["beteiligte"]) == [zweit, ida] and u["letzte"]["richtung"] == "eingehend"
    stand = s.stand()
    nochmal = s.rohnachricht_aufnehmen(k, {**brief("<m>", von=zweit), "an": an, "richtung": "ausgehend"})  # jetzt aus „Gesendet“
    assert (nochmal["aufgenommen"], nochmal["grund"], nochmal["nachricht"]) == (False, "doppelt", im_eingang["nachricht"]) and s.stand() == stand + 1
    u = s.unterhaltung(im_eingang["unterhaltung"])
    assert [b["wert"] for b in u["beteiligte"]] == [ida] and u["letzte"]["richtung"] == "ausgehend" and u["anzahl"] == 1
    # Noch einmal, oder später wieder aus dem Eingang: Es bleibt dabei.
    for richtung in ("ausgehend", "eingehend"):
        s.rohnachricht_aufnehmen(k, {**brief("<m>", von=zweit), "an": an, "richtung": richtung})
    assert s.stand() == stand + 1 and s.nachrichten(u["id"])["nachrichten"][0]["richtung"] == "ausgehend"
    # Schreibt die Adresse in der Unterhaltung auch als Gegenüber, bleibt sie Beteiligter.
    s.rohnachricht_aufnehmen(k, {**brief("<x>", von="jonas.albrecht@albrecht-holzbau.example"), "richtung": "eingehend"})
    s.rohnachricht_aufnehmen(k, {**brief("<y>", ["<x>"], 1, von="jonas.albrecht@albrecht-holzbau.example"), "richtung": "eingehend"})
    faden = s.rohnachricht_aufnehmen(k, {**brief("<y>", ["<x>"], 1, von="jonas.albrecht@albrecht-holzbau.example"), "richtung": "ausgehend"})
    assert "jonas.albrecht@albrecht-holzbau.example" in [b["wert"] for b in s.unterhaltung(faden["unterhaltung"])["beteiligte"]]


def test_eigene_adresse_als_absender_im_eingang_ist_nicht_von_mir(post):
    """Der Absender einer Mail lässt sich fälschen. Nennt der Abrufer die Richtung, gilt sie, nicht der Absender."""
    s, k = post
    ergebnis = s.rohnachricht_aufnehmen(k, {**brief("<f>", von="robin@keller.example"), "richtung": "eingehend",
                                             "an": [{"art": "mail", "wert": "ida.sommer@sommer-familie.example"}]})
    n = s.nachrichten(ergebnis["unterhaltung"])["nachrichten"][0]
    assert n["richtung"] == "eingehend" and n["von"]["eigen"] is True
    # Ohne Angabe des Abrufers (Chats ohne eigene Auskunft) entscheidet weiter die eigene Kennung.
    ohne = s.rohnachricht_aufnehmen(k, brief("<g>", von="robin@keller.example"))
    assert s.nachrichten(ohne["unterhaltung"])["nachrichten"][0]["richtung"] == "ausgehend"


def test_beim_vereinen_wandert_auch_der_verlauf(konto):
    s, k = konto
    erste = s.rohnachricht_aufnehmen(k, brief("<a>", [], 0))
    spaet = s.rohnachricht_aufnehmen(k, brief("<c>", ["<b>"], 2))
    with s._schreiben():
        s._vermerken("ich", "unterhaltung", spaet["unterhaltung"], "probe")
    s.rohnachricht_aufnehmen(k, brief("<b>", ["<a>"], 1))
    assert s.db.execute("SELECT gegenstand_id FROM verlauf WHERE art = 'probe'").fetchone()[0] == erste["unterhaltung"]
    assert s.db.execute("PRAGMA foreign_key_check").fetchall() == []


# ---- Überblick ablegen und lesen (Issue #84, docs/specs/fast/ueberblick-ablegen.md) ---------------------------------

@pytest.fixture
def tageslage(speicher):
    """Erfundene Nachrichten aus drei Konten (privat, Büro, Laufgruppe): (Speicher, Nummern, Konten, Gruppe)."""
    s = speicher
    privat = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"})["id"]
    buero = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-buero", "bezeichnung": "Mail Büro"})["id"]
    chat = s.konto_anlegen({"kanal": "whatsapp", "kurzname": "whatsapp", "bezeichnung": "WhatsApp"})["id"]
    s.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    gruppe = s.gruppe_melden(chat, {"kennung": "g1", "titel": "Laufgruppe"})["id"]
    s.gruppe_waehlen(gruppe, True)
    n = {"ida_1": s.rohnachricht_aufnehmen(privat, roh(1))["nachricht"],
         "ida_2": s.rohnachricht_aufnehmen(privat, roh(2))["nachricht"],
         "jonas": s.rohnachricht_aufnehmen(privat, roh(3, unterhaltung={"kennung": "faden-2", "titel": "Carport", "art": "direkt"},
                                                       von={"art": "mail", "wert": "jonas@albrecht-holzbau.example", "name": "Jonas Albrecht"}))["nachricht"],
         "lea": s.rohnachricht_aufnehmen(buero, roh(4, unterhaltung={"kennung": "faden-3", "titel": "Quartal", "art": "direkt"},
                                                    von={"art": "mail", "wert": "lea.brandt@werkhof.example", "name": "Lea Brandt"}))["nachricht"],
         "lauf": s.rohnachricht_aufnehmen(chat, {"kennung": "n5", "unterhaltung": {"kennung": "g1", "art": "gruppe"},
                                                 "zeit": "2026-11-05T08:05:00Z", "von": {"art": "telefon", "wert": "0171 3920063"},
                                                 "text": "Treffpunkt Stadtpark"})["nachricht"]}
    assert all(n.values())
    return s, n, {"privat": privat, "buero": buero}, gruppe


def _tagesaussagen(n) -> list[dict]:
    return [{"abschnitt": "Familie", "text": "Ida plant den 70. Geburtstag", "belege": [n["ida_1"], n["ida_2"]]},
            {"abschnitt": "Haus", "text": "Angebot für den Carport liegt vor", "belege": [n["jonas"]]},
            {"text": "Lauftreff am Samstag im Stadtpark", "belege": [n["lauf"]]},
            {"abschnitt": "Familie", "text": "Antwort an Ida steht aus", "belege": [n["ida_2"]]},
            {"abschnitt": "Büro", "text": "Quartalszahlen bis Freitag", "belege": [n["lea"]]}]


def _gelesen(x) -> list[tuple]:
    return [(a["name"], [(s["text"], s["belege"]) for s in a["aussagen"]]) for a in x["abschnitte"]]


def test_ueberblick_ablegen_und_lesen_mit_abschnitten_und_belegen(tageslage):
    # AC-1
    s, n, _, _ = tageslage
    x = s.ueberblick_setzen("2026-12-24", _tagesaussagen(n))
    erwartet = [("Familie", [("Ida plant den 70. Geburtstag", sorted([n["ida_1"], n["ida_2"]])), ("Antwort an Ida steht aus", [n["ida_2"]])]),
                ("Haus", [("Angebot für den Carport liegt vor", [n["jonas"]])]),
                ("", [("Lauftreff am Samstag im Stadtpark", [n["lauf"]])]),
                ("Büro", [("Quartalszahlen bis Freitag", [n["lea"]])])]
    assert _gelesen(x) == erwartet and x["tag"] == "2026-12-24" and x["fehlen"] == 0 and x["wer"] == "claude"
    for fuer_claude in (True, False):
        gelesen = s.ueberblick("2026-12-24", fuer_claude=fuer_claude)
        assert _gelesen(gelesen) == erwartet and gelesen["fehlen"] == 0
    z = s.db.execute("SELECT * FROM einordnungen WHERE art = 'ueberblick'").fetchall()
    assert [(e["wert"], e["stand"], e["wer"]) for e in z] == [("2026-12-24", "gilt", "claude")]
    assert s.db.execute("SELECT COUNT(*) FROM ueberblick_aussagen").fetchone()[0] == 5
    assert s.db.execute("SELECT COUNT(*) FROM verlauf WHERE gegenstand = 'einordnung' AND art = 'gesetzt'").fetchone()[0] == 1


def test_ueberblick_ohne_oder_mit_falschem_beleg_speichert_nichts(tageslage):
    # AC-2
    s, n, konten, _ = tageslage
    s.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id = ?", (konten["buero"],))
    vorher = inhalt(s)
    gut = {"abschnitt": "Familie", "text": "Ida plant den 70. Geburtstag", "belege": [n["ida_1"]]}
    for belege, code in (([], "beleg_fehlt"), (None, "beleg_fehlt"), ([999999], "beleg_unbekannt"), (["x"], "beleg_unbekannt"),
                         ([n["ida_2"], n["lea"]], "beleg_unbekannt")):
        schlecht = {"text": "Ohne tragfähigen Beleg"} if belege is None else {"text": "Ohne tragfähigen Beleg", "belege": belege}
        with fehler(code):
            s.ueberblick_setzen("2026-12-24", [gut, schlecht])
    assert inhalt(s) == vorher


def test_ueberblick_fuer_claude_ohne_nachtraeglich_ausgenommenes(tageslage):
    # AC-3
    s, n, konten, gruppe = tageslage
    s.ueberblick_setzen("2026-12-24", _tagesaussagen(n))
    s.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id = ?", (konten["buero"],))  # Konto
    x = s.ueberblick("2026-12-24", fuer_claude=True)
    assert x["fehlen"] == 1 and [a["name"] for a in x["abschnitte"]] == ["Familie", "Haus", ""]
    s.gruppe_waehlen(gruppe, False)  # Unterhaltung (Gruppe abgewählt)
    x = s.ueberblick("2026-12-24", fuer_claude=True)
    assert x["fehlen"] == 2 and [a["name"] for a in x["abschnitte"]] == ["Familie", "Haus"]
    jonas = next(p["id"] for p in s.personen() if p["name"] == "Jonas Albrecht")
    s.person_aendern(jonas, {"nicht_fuer_claude": True})  # Person
    x = s.ueberblick(fuer_claude=True)
    assert x["fehlen"] == 3 and _gelesen(x) == [("Familie", [("Ida plant den 70. Geburtstag", sorted([n["ida_1"], n["ida_2"]])),
                                                             ("Antwort an Ida steht aus", [n["ida_2"]])])]
    verraten = repr(x)
    for wort in ("Carport", "Haus", "Stadtpark", "Büro", "Quartal"):
        assert wort not in verraten
    assert not {n["jonas"], n["lea"], n["lauf"]} & {b for a in x["abschnitte"] for y in a["aussagen"] for b in y["belege"]}
    alles = s.ueberblick("2026-12-24")  # für mich bleibt alles da
    assert alles["fehlen"] == 0 and len([y for a in alles["abschnitte"] for y in a["aussagen"]]) == 5


def test_ueberblick_ersetzt_nur_denselben_tag(tageslage):
    # AC-4
    s, n, _, _ = tageslage
    assert s.ueberblick() is None and s.ueberblick(fuer_claude=True) is None and s.ueberblick("2026-12-24") is None
    s.ueberblick_setzen("2026-12-23", [{"text": "Gestern war ruhig", "belege": [n["ida_1"]]}])
    s.ueberblick_setzen("2026-12-24", [{"text": "Erster Entwurf", "belege": [n["ida_1"]]}])
    s.ueberblick_setzen("2026-12-24", [{"text": "Zweiter Entwurf", "belege": [n["ida_2"]]}])
    assert _gelesen(s.ueberblick("2026-12-24", fuer_claude=True)) == [("", [("Zweiter Entwurf", [n["ida_2"]])])]
    assert _gelesen(s.ueberblick("2026-12-23", fuer_claude=True)) == [("", [("Gestern war ruhig", [n["ida_1"]])])]
    assert s.ueberblick(fuer_claude=True)["tag"] == "2026-12-24"
    s.ueberblick_setzen("2026-12-23", [{"text": "Gestern doch nicht ruhig", "belege": [n["ida_1"]]}])
    assert s.ueberblick()["tag"] == "2026-12-24"  # der neueste Tag, nicht der zuletzt geschriebene
    stand = [(z["wert"], z["stand"]) for z in s.db.execute("SELECT * FROM einordnungen WHERE art = 'ueberblick' ORDER BY id")]
    assert stand == [("2026-12-23", "ersetzt"), ("2026-12-24", "ersetzt"), ("2026-12-24", "gilt"), ("2026-12-23", "gilt")]
    assert s.db.execute("SELECT COUNT(*) FROM verlauf WHERE gegenstand = 'einordnung' AND art = 'ersetzt'").fetchone()[0] == 2


def test_ueberblick_prueft_die_eingaben(tageslage):
    # AC-5
    s, n, _, _ = tageslage
    vorher = inhalt(s)
    gut = {"text": "Ida plant den 70. Geburtstag", "belege": [n["ida_1"]]}
    for tag in ("2026-02-30", "heute", "24.12.2026", 20261224, None):
        with fehler("eingabe"):
            s.ueberblick_setzen(tag, [gut])
    for aussagen in ([], None, gut, [gut] * 31, [{**gut, "text": "x" * 501}], [{**gut, "abschnitt": "x" * 81}],
                     [{**gut, "belege": [n["ida_1"]] * 21}], [{**gut, "text": "   "}], [{**gut, "text": None}],
                     [{**gut, "farbe": "rot"}], ["nur Text"], [{**gut, "abschnitt": 7}]):
        with fehler("eingabe"):
            s.ueberblick_setzen("2026-12-24", aussagen)
    with fehler("eingabe"):
        s.ueberblick_setzen("2026-12-24", [gut], wer="ich")
    with fehler("eingabe"):
        s.ueberblick("gestern")
    assert inhalt(s) == vorher
    assert len(s.ueberblick_setzen("2026-12-24", [gut] * 30)["abschnitte"][0]["aussagen"]) == 30  # die Grenze selbst geht


def test_bestehende_datenbank_bekommt_die_ueberblick_stufe_ohne_verlust(tmp_path, monkeypatch):
    # AC-7
    stufe = next(i for i, sql in enumerate(speicher_modul.SCHEMA) if "ueberblick_aussagen" in sql)
    pfad = str(tmp_path / "inbox.sqlite")
    with monkeypatch.context() as m:
        m.setattr(speicher_modul, "SCHEMA", speicher_modul.SCHEMA[:stufe])
        alt = Speicher(pfad)
        konto = alt.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"})["id"]
        nachricht = alt.rohnachricht_aufnehmen(konto, roh())["nachricht"]
        assert alt.db.execute("PRAGMA user_version").fetchone()[0] == stufe
        alt.schliessen()
    s = Speicher(pfad)
    assert s.db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA)
    assert len(s.konten()) == 1 and s.suche("nachricht")["treffer"]
    x = s.ueberblick_setzen("2026-12-24", [{"text": "Ida plant den 70. Geburtstag", "belege": [nachricht]}])
    assert _gelesen(x) == [("", [("Ida plant den 70. Geburtstag", [nachricht])])]
    s.schliessen()


def test_abwahl_zeitpunkt_gleich_verlauf_auch_bei_sekundenwechsel(speicher, monkeypatch):
    # Regression (#665): läuft die Uhr zwischen Abwahl und Verlaufseintrag um eine Sekunde weiter, müssen beide dennoch
    # denselben Zeitpunkt tragen (früher wackelte der Test oben an der Sekundengrenze).
    s = speicher
    konto = s.konto_anlegen({"kanal": "whatsapp", "kurzname": "whatsapp", "bezeichnung": "WhatsApp"})["id"]
    gruppe = s.gruppe_melden(konto, {"kennung": "g1", "titel": "Laufgruppe"})["id"]
    s.gruppe_waehlen(gruppe, True)
    sekunde = iter(range(10, 60))
    monkeypatch.setattr(speicher_modul, "_jetzt", lambda: f"2026-11-05T08:00:{next(sekunde):02d}Z")
    ab = s.gruppe_waehlen(gruppe, False)
    assert ab["abgewaehlt_am"] == s.db.execute("SELECT am FROM verlauf ORDER BY id DESC").fetchone()[0]
