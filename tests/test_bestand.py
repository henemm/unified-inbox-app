"""Automatischen Bestand entfernen (#718): Was vor #704 aufgenommen wurde und der Eingang heute ablehnt, geht; im Zweifel bleibt es.
Alle Daten sind erfunden."""
import sqlite3
import tempfile
from contextlib import closing

import pytest

from inbox import bestand
from inbox.regeln import Fehler
from inbox.speicher import Speicher

from test_automatisch_ablehnen import anzahl, mail

pytestmark = pytest.mark.ablehnen
ICH = "robin@keller.example"
IDA = "ida.sommer@sommer-familie.example"


@pytest.fixture
def post(speicher):
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"})
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": ICH})
    return speicher, konto["id"]


def frueher(s, konto, roh) -> int:
    """Nimmt eine Nachricht auf wie vor #704; Antwort: ihre Unterhaltung."""
    s.automatisches_ablehnen = False
    try:
        ergebnis = s.rohnachricht_aufnehmen(konto, roh)
    finally:
        del s.automatisches_ablehnen
    assert ergebnis["aufgenommen"]
    return ergebnis["unterhaltung"]


def letzte(s, konto) -> int:
    """Etwas Persönliches mit der höchsten Nummer, damit diese Regel die Fälle davor nicht berührt."""
    return frueher(s, konto, mail(59, von="jonas@werkstatt-falk.example", betreff="Umbau", text="Hallo Robin, passt Montag?"))


def nummern(s) -> set:
    return {z[0] for z in s.db.execute("SELECT id FROM unterhaltungen")}


def grund(s, u) -> str:
    """Warum eine einzelne Unterhaltung bleibt (sie muss die einzige gehaltene sein)."""
    ergebnis = bestand.pruefen(s)
    assert u not in dict(ergebnis["entfernen"]) and sum(ergebnis["gehalten"].values()) == 1
    return next(iter(ergebnis["gehalten"]))


def sichern(s, ziel):
    with closing(sqlite3.connect(ziel)) as z:
        s.db.backup(z)


def entfernen(s) -> dict:
    """Entfernt mit einer frischen Sicherung, wie im Betrieb."""
    with tempfile.TemporaryDirectory() as ordner:
        sichern(s, ordner + "/sicherung.sqlite")
        return bestand.entfernen(s, ordner + "/sicherung.sqlite")


RUND = dict(von="news@laden.example", betreff="Angebote der Woche", text="Nur heute 20 Prozent", art="rundschreiben")
AUTO = dict(von="noreply@bahnhof.example", betreff="Ihre Buchung", text="Danke für die Buchung.", art="automatisch", automatisch=True)


@pytest.mark.parametrize("roh, regel", [
    (RUND, "rundschreiben"), (AUTO, "automatisch"), ({}, "sicherheit"),
    (dict(betreff="Ihr Bestätigungscode", text="482913 ist Ihr Code für die Anmeldung."), "einmalcode"),
    (dict(von=ICH, betreff="Sicherung erledigt", text="Alles gesichert.", art="an_mich"), "an_mich"),
])
def test_was_der_eingang_ablehnt_geht_und_kommt_nicht_wieder(post, roh, regel):
    s, konto = post
    weg = frueher(s, konto, mail(1, **roh))
    bleibt = letzte(s, konto)
    ergebnis = entfernen(s)
    assert ergebnis["entfernen"] == [(weg, regel)] and ergebnis["nachrichten"] == 1
    assert nummern(s) == {bleibt} and anzahl(s, "nachrichten") == 1
    assert s.rohnachricht_aufnehmen(konto, mail(1, **roh))["grund"] == "automatisch"  # der nächste Abruf holt es nicht zurück
    assert entfernen(s)["entfernen"] == [] and s.db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_sms_ohne_nummer_geht_und_die_nachricht_eines_menschen_bleibt(speicher):
    s, konto = speicher, speicher.konto_anlegen({"kanal": "imessage", "kurzname": "imessage", "bezeichnung": "iMessage"})["id"]

    def sms(nr, art, wert, text):
        return {"kennung": f"sms-{nr}", "unterhaltung": {"kennung": wert, "titel": "", "art": "direkt", "beteiligte": [{"art": art, "wert": wert}]},
                "zeit": f"2026-12-29T10:0{nr}:00+01:00", "richtung": "eingehend", "von": {"art": art, "wert": wert}, "text": text}
    weg = frueher(s, konto, sms(1, "imessage", "SignDienst", "Ihre SignDienst TAN: 123456"))
    frueher(s, konto, sms(2, "imessage", "SignDienst", "Ihr Paket kommt heute"))
    bleibt = frueher(s, konto, sms(3, "telefon", "+4915112345678", "Bin gleich da"))
    assert entfernen(s)["entfernen"] == [(weg, "sms_ohne_nummer")] and nummern(s) == {bleibt}


def test_pruefen_aendert_nichts(post):
    s, konto = post
    frueher(s, konto, mail(1, **RUND)), letzte(s, konto)
    vorher = list(s.db.iterdump())
    assert len(bestand.pruefen(s)["entfernen"]) == 1 and list(s.db.iterdump()) == vorher


# ---- Angelernte Filter ----------------------------------------------------------------------------------------------

def test_filter_trifft_den_bestand_und_ueberlebt_das_entfernen(post):
    s, konto = post
    verein = dict(von="info@verein-beispiel.example", betreff="Sommerfest", text="Liebe Mitglieder, wir laden ein.")
    weg = frueher(s, konto, mail(1, **verein))
    letzte(s, konto)
    griff = s.handgriff("nicht_persoenlich", weg)
    s.regel_anlegen(griff["id"], {"art": "mail", "wert": verein["von"]})
    assert entfernen(s)["entfernen"] == [(weg, "filter")]
    assert s.rohnachricht_aufnehmen(konto, mail(2, **verein))["grund"] == "automatisch"


def test_filter_laesst_eine_antwort_auf_unbekanntes_stehen(post):
    s, konto = post
    weg = frueher(s, konto, mail(1, von="team@reisen-beispiel.example", betreff="Re: Anfrage", text="Gern!", verweise=["<fehlt@beispiel.example>"]))
    letzte(s, konto)
    s.regel_muster_anlegen({"art": "domain", "wert": "reisen-beispiel.example"})
    assert grund(s, weg) == "verweis_unbekannt"


# ---- Schutz ---------------------------------------------------------------------------------------------------------

def test_bestaetigter_kontakt_bleibt(post):
    s, konto = post
    u = frueher(s, konto, mail(1, **RUND))
    letzte(s, konto)
    s.person_anlegen({"name": "Laden", "kennungen": [{"art": "mail", "wert": RUND["von"]}]})
    assert grund(s, u) == "bestaetigter_kontakt"


def test_abwesenheitsnotiz_im_eigenen_faden_bleibt(post):
    s, konto = post
    u = frueher(s, konto, mail(1, von=ICH, betreff="Termin", text="Passt Freitag?", an=[{"art": "mail", "wert": IDA}]))
    frueher(s, konto, mail(2, von=IDA, betreff="Automatische Antwort: Termin", art="automatisch", text="Nicht im Büro.",
                           verweise=["<m1@beispiel.example>"], automatisch=True))
    letzte(s, konto)
    assert bestand.pruefen(s)["entfernen"] == [] and u in nummern(s)


def test_wem_ich_geschrieben_habe_dessen_automatisches_bleibt(post):
    s, konto = post
    frueher(s, konto, mail(1, von=ICH, betreff="Frage", text="Hallo", an=[{"art": "mail", "wert": AUTO["von"]}]))
    u = frueher(s, konto, mail(2, **AUTO))
    letzte(s, konto)
    assert grund(s, u) == "angeschrieben"


def test_als_persoenlich_festgelegter_absender_bleibt(post):
    s, konto = post
    u = frueher(s, konto, mail(1, **RUND))
    letzte(s, konto)
    s.absender_persoenlich({"art": "mail", "wert": RUND["von"]}, True)
    assert grund(s, u) == "schutz_des_eingangs"


@pytest.mark.parametrize("art, mehr, name", [("doch_persoenlich", {}, "schutz_des_eingangs"), ("wichtig", {}, "wichtig"),
                                             ("spaeter", {"bis": "2027-01-04T08:00:00+01:00"}, "spaeter")])
def test_handgriffe_des_betreibers_halten(post, art, mehr, name):
    s, konto = post
    u = frueher(s, konto, mail(1, **RUND))
    letzte(s, konto)
    s.handgriff(art, u, **mehr)
    assert grund(s, u) == name


def test_gepflegter_kontakt_bleibt_auch_unbestaetigt(post):
    s, konto = post
    u = frueher(s, konto, mail(1))  # Sicherheitsmeldung der Art „direkt“: Der Dienst hat dazu selbst einen Kontakt angelegt
    letzte(s, konto)
    assert dict(bestand.pruefen(s)["entfernen"]) == {u: "sicherheit"} and bestand.pruefen(s)["mit_kontakt"]["regeln"] == {"sicherheit": 1}
    person = s.db.execute("SELECT person_id FROM kennungen WHERE wert = 'konto@kontoschutz.example'").fetchone()[0]
    s.db.execute("UPDATE personen SET notiz = 'Zugang gehört Ida' WHERE id = ?", (person,))
    assert grund(s, u) == "gepflegter_kontakt" and bestand.pruefen(s)["mit_kontakt"]["gehalten"] == {"gepflegter_kontakt": 1}


def test_gruppe_bleibt(speicher):
    s, konto = speicher, speicher.konto_anlegen({"kanal": "imessage", "kurzname": "imessage", "bezeichnung": "iMessage"})["id"]
    g = s.gruppe_melden(konto, {"kennung": "g1", "titel": "Nachbarn"})
    s.gruppe_waehlen(g["id"] if isinstance(g, dict) else g, True)
    s.rohnachricht_aufnehmen(konto, {"kennung": "g-1", "unterhaltung": {"kennung": "g1", "titel": "Nachbarn", "art": "gruppe"},
                                     "zeit": "2026-12-29T10:00:00+01:00", "richtung": "eingehend",
                                     "von": {"art": "imessage", "wert": "SignDienst"}, "text": "Ihre TAN: 123456"})
    assert anzahl(s, "nachrichten") == 1 and bestand.pruefen(s)["entfernen"] == []


def test_gemischter_faden_bleibt_ganz(post):
    s, konto = post
    u = frueher(s, konto, mail(1, von="buero@praxis-falk.example", betreff="Automatische Antwort: Termin", text="Wir sind im Urlaub.",
                               art="automatisch", automatisch=True))
    assert frueher(s, konto, mail(2, von="buero@praxis-falk.example", betreff="Ihr Termin", text="Freitag passt, bis dann!",
                                  verweise=["<m1@beispiel.example>"])) == u
    letzte(s, konto)
    assert grund(s, u) == "nicht_jede_nachricht"
    entfernen(s)
    assert anzahl(s, "nachrichten") == 3


def test_hoechste_nummer_bleibt_damit_nummern_nicht_neu_vergeben_werden(post):
    s, konto = post
    weg, hoechste = frueher(s, konto, mail(1, **RUND)), frueher(s, konto, mail(2, **AUTO))
    assert entfernen(s)["gehalten"] == {"hoechste_nummer": 1} and nummern(s) == {hoechste} and weg != hoechste


VORGANG = "INSERT INTO vorgaenge (id, name, wer, erstellt) VALUES (1, 'Reise', 'claude', '2026-12-29')"
TERMIN = ("INSERT INTO termine (id, konto_id, quelle_kennung, folge, titel, beginn, ende, aufgenommen, geaendert)"
          " SELECT 1, MIN(id), 't1', '', 'Fest', '2026-12-30', '2026-12-30', '', '' FROM konten")
EINORDNUNG = "INSERT INTO einordnungen (id, art, unterhaltung_id, wer, am) VALUES (1, 'notiz', "


@pytest.mark.parametrize("name, befehle", [
    ("vom_betreiber", ["INSERT INTO wartend VALUES (:u, :n, '', 'ich')"]),
    ("vom_betreiber", ["INSERT INTO person_hinweise (unterhaltung_id, text, am) VALUES (:u, 'Bitte merken', '')"]),
    ("vom_betreiber", [EINORDNUNG + ":u, 'ich', '')"]),
    ("vom_betreiber", [EINORDNUNG + "NULL, 'ich', '')", "INSERT INTO belege VALUES (1, :n)"]),
    ("vom_betreiber", ["INSERT INTO handgriffe (zeit, art, unterhaltung_id) VALUES ('', 'original_antworten', :u)"]),
    ("vom_betreiber", ["INSERT INTO ausgang (einmal_schluessel, zeit, konto, an_adresse, herkunft, geaendert, geraet, pruefwert, unterhaltung)"
                       " VALUES ('a', '', '', '', 'betreiber', 0, '', '', :u)"]),
    ("vom_betreiber", ["INSERT INTO entwuerfe (unterhaltung_id, nachricht_id, herkunft, text, zeit) VALUES (:u, :n, 'betreiber', 'Hallo', '')"]),
    ("vom_betreiber", ["INSERT INTO entwuerfe (unterhaltung_id, nachricht_id, herkunft, text, zeit, geaendert) VALUES (:u, :n, 'claude', 'Hallo', '', 1)"]),
    ("vom_betreiber", [VORGANG, "INSERT INTO vorgang_herausnahmen (vorgang_id, nachricht_id, unterhaltung_id, ab_zeit, art, vorher, wer, am)"
                       " VALUES (1, :n, :u, '', 'eine', '', 'ich', '')"]),
    ("vom_betreiber", [TERMIN, "INSERT INTO herkunft (termin_id, nachricht_id, stufe, wer, am) VALUES (1, :n, 'sicher', 'ich', '')"]),
    ("vorgang_oder_akte", [VORGANG, "INSERT INTO vorgang_belege VALUES (1, :n)"]),
    ("vorgang_oder_akte", [VORGANG, "INSERT INTO vorgang_zuordnungen (vorgang_id, nachricht_id, wer, am) VALUES (1, :n, 'claude', '')"]),
    ("vorgang_oder_akte", [VORGANG, "INSERT INTO vorgang_zustaende (vorgang_id, zustand, seit, wer, am) VALUES (1, 'ruht', '', 'ich', '')",
                           "INSERT INTO vorgang_zustand_belege VALUES (1, :n)"]),
    ("vorgang_oder_akte", [VORGANG, "INSERT INTO akten (id, art, vorgang_id, fassung, text, wer, am) VALUES (1, 'vorgang', 1, 1, 'Text', 'ich', '')",
                           "INSERT INTO akte_belege (akte_id, nachricht_id) VALUES (1, :n)"]),
])
def test_was_am_bestand_haengt_haelt_ihn(post, name, befehle):
    s, konto = post
    u = frueher(s, konto, mail(1, **RUND))
    letzte(s, konto)
    n = s.db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id = ?", (u,)).fetchone()[0]
    assert dict(bestand.pruefen(s)["entfernen"]) == {u: "rundschreiben"}
    for sql in befehle:
        s.db.execute(sql, {"u": u, "n": n})
    assert grund(s, u) == name


def test_punkt_des_betreibers_am_vorgang_bleibt_sichtbar(post):
    s, konto = post
    for nr in (1, 2):
        frueher(s, konto, mail(nr, **{**AUTO, "von": f"noreply@bahnhof{nr}.example"}))
    n, m = [z[0] for z in s.db.execute("SELECT id FROM nachrichten ORDER BY id")]
    letzte(s, konto)
    v = s.vorgang_anlegen("Reise", [n, m])["id"]
    s.punkt_schreiben(v, "offen", "Ticket prüfen", [n])
    reihe, fassung = s.db.execute("SELECT reihe, fassung FROM vorgang_punkte").fetchone()
    s.punkt_aendern(v, reihe, "Ida braucht auch ein Ticket", fassung)
    entfernen(s)
    assert [p["text"] for p in s._punkte_seite(v)] == ["Ida braucht auch ein Ticket"]


@pytest.mark.parametrize("erste", [RUND, AUTO])
def test_persoenliche_mail_vom_selben_absender_im_faden_haelt_ihn(post, erste):
    s, konto = post
    u = frueher(s, konto, mail(1, **{**erste, "von": "kim@atelier-beispiel.example"}, liste=erste is RUND))
    zweite = mail(2, von="kim@atelier-beispiel.example", betreff="Re: Dein Bild", text="Dein Bild liegt noch bei mir, wann holst du es ab?",
                  verweise=["<m1@beispiel.example>"])
    assert s.rohnachricht_aufnehmen(konto, zweite)["unterhaltung"] == u  # der Eingang nimmt sie heute auf
    letzte(s, konto)
    assert grund(s, u) == "nicht_jede_nachricht"


def test_rundmail_an_verborgene_empfaenger_von_bekanntem_kontakt_bleibt(post):
    s, konto = post
    frueher(s, konto, mail(1, von=IDA, betreff="Hallo", text="Bis bald!"))  # Der Dienst legt den Kontakt selbst an
    verborgen = frueher(s, konto, mail(2, von=IDA, betreff="Einladung", text="Ihr Lieben, wir feiern!", art="rundschreiben", an=[]))
    offen = frueher(s, konto, mail(3, von=IDA, betreff="Vereinspost", text="An alle", art="rundschreiben"))
    letzte(s, konto)
    assert dict(bestand.pruefen(s)["entfernen"]) == {offen: "rundschreiben"}
    assert bestand.pruefen(s)["gehalten"] == {"schutz_des_eingangs": 1} and verborgen in nummern(s)


def test_bewertung_ohne_verbliebenen_beleg_geht_mit_eine_andere_bleibt(post):
    s, konto = post
    weg = frueher(s, konto, mail(1, **RUND))
    bleibt = frueher(s, konto, mail(2, von=IDA, betreff="Fest", text="Kommst du?"))
    auch = letzte(s, konto)
    n = s.db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id = ?", (weg,)).fetchone()[0]
    for nummer, u in ((1, bleibt), (2, auch)):  # die zweite hatte schon vorher keinen Beleg und bleibt darum unberührt
        s.db.execute("INSERT INTO bewertungen (id, unterhaltung_id, kurzfassung, einschaetzung, wichtig, grund, bis_nachricht, wer, am)"
                     " VALUES (?, ?, 'x', 'zur_kenntnis', 0, 'x', ?, 'claude', '')", (nummer, u, n))
    s.db.execute("INSERT INTO bewertung_belege (bewertung_id, nachricht_id) VALUES (1, ?)", (n,))
    entfernen(s)
    assert [z[0] for z in s.db.execute("SELECT id FROM bewertungen")] == [2]


# ---- Abhängiges und Zurückholen --------------------------------------------------------------------------------------

@pytest.fixture
def datei(tmp_path):
    """Eine Datenbank als Datei mit je einer Unterhaltung, die geht (samt Bewertung, Anhang, Erledigt), und einer, die bleibt."""
    s = Speicher(str(tmp_path / "inbox.sqlite"))
    konto = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"})["id"]
    s.eigene_kennung_anlegen({"art": "mail", "wert": ICH})
    weg = frueher(s, konto, mail(1, **RUND, anhaenge=[{"name": "angebot.pdf", "art": "application/pdf", "groesse": 10}]))
    zweite = frueher(s, konto, mail(2, **AUTO))
    bleibt = letzte(s, konto)
    n = s.db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id = ?", (weg,)).fetchone()[0]
    s.bewertung_setzen(weg, {"kurzfassung": "Werbung", "einschaetzung": "rundschreiben", "wichtig": False, "grund": "Werbung", "kernpunkte": []},
                       [n])
    s.handgriff("erledigt", zweite)
    yield s, konto, weg, zweite, bleibt, str(tmp_path / "bis-20270129.sqlite")
    s.schliessen()


INHALT = ("unterhaltungen", "nachrichten", "empfaenger", "anhaenge", "beteiligte", "verweise", "signaturen", "erledigt", "bewertungen",
          "bewertung_belege", "bewertung_unterhaltungen", "handgriffe", "extrakte", "kennungen", "personen")


def inhalt(s) -> dict:
    return {t: sorted(map(repr, map(tuple, s.db.execute(f"SELECT * FROM {t}")))) for t in INHALT}


def test_zurueckholen_stellt_den_vorigen_stand_her_und_laesst_neues_stehen(datei):
    s, konto, weg, zweite, bleibt, sicherung = datei
    vorher = inhalt(s)
    assert vorher["bewertungen"] and vorher["anhaenge"] and vorher["erledigt"]
    sichern(s, sicherung)
    assert {u for u, _ in entfernen(s)["entfernen"]} == {weg, zweite}
    assert not s.suche("Angebote")["treffer"] and anzahl(s, "bewertungen") == anzahl(s, "erledigt") == anzahl(s, "anhaenge") == 0
    assert bestand.zurueckholen(s, sicherung) == {"unterhaltungen": 2, "nachrichten": 2}
    assert inhalt(s) == vorher and s.suche("Angebote")["treffer"]
    assert bestand.zurueckholen(s, sicherung) == {"unterhaltungen": 0, "nachrichten": 0}
    # noch einmal, mit Neuem dazwischen und nur eine der beiden
    sichern(s, sicherung)
    entfernen(s)
    neu = frueher(s, konto, mail(58, von=IDA, betreff="Fest", text="Kommst du?"))
    assert bestand.zurueckholen(s, sicherung, [zweite]) == {"unterhaltungen": 1, "nachrichten": 1}
    assert nummern(s) == {zweite, bleibt, neu} and s.db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_zurueckholen_neben_wieder_eingetroffenem_und_vergebenen_nummern(datei):
    s, konto, weg, zweite, bleibt, sicherung = datei
    sichern(s, sicherung)
    entfernen(s)
    s.db.execute("DELETE FROM unterhaltungen WHERE id = ?", (bleibt,))  # alle Nummern frei: Neues bekommt die alten
    neu = frueher(s, konto, mail(58, von=IDA, betreff="Fest", text="Kommst du?"))
    assert neu == weg
    wieder = frueher(s, konto, mail(2, **AUTO))
    assert bestand.zurueckholen(s, sicherung) == {"unterhaltungen": 2, "nachrichten": 1}
    je = {tuple(z) for z in s.db.execute("SELECT n.betreff, u.titel, u.anzahl FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id")}
    assert je == {("Fest", "Fest", 1), (RUND["betreff"], RUND["betreff"], 1), (AUTO["betreff"], AUTO["betreff"], 1)} and wieder in nummern(s)


def test_zurueckholen_mit_falscher_datei_aendert_nichts(datei, tmp_path):
    s, _, weg, _, _, sicherung = datei
    sichern(s, sicherung)
    entfernen(s)
    vorher = inhalt(s)
    (tmp_path / "text.txt").write_text("keine Datenbank, nur Text")
    sichern(s, str(tmp_path / "nachher.sqlite"))  # eine Sicherung, in der schon alles fehlt
    for falsch in ("fehlt.sqlite", "text.txt", "nachher.sqlite"):
        with pytest.raises(Fehler):
            bestand.zurueckholen(s, str(tmp_path / falsch))
    with pytest.raises(Fehler):
        bestand.zurueckholen(s, sicherung, [weg, 999])
    assert inhalt(s) == vorher


def test_nach_zwei_laeufen_holt_jede_sicherung_das_ihre(datei, tmp_path):
    s, konto, weg, zweite, bleibt, erste_sicherung = datei
    sichern(s, erste_sicherung)
    entfernen(s)
    dritte = frueher(s, konto, mail(57, **{**RUND, "von": "post@markt.example"}))
    frueher(s, konto, mail(58, von=IDA, betreff="Fest", text="Kommst du?"))
    zweite_sicherung = str(tmp_path / "zweite.sqlite")
    sichern(s, zweite_sicherung)
    assert dict(entfernen(s)["entfernen"]) == {dritte: "rundschreiben"}
    assert bestand.zurueckholen(s, erste_sicherung)["unterhaltungen"] == 2 and dritte not in nummern(s)
    assert bestand.zurueckholen(s, erste_sicherung)["unterhaltungen"] == 0
    assert bestand.zurueckholen(s, zweite_sicherung)["unterhaltungen"] == 1 and {weg, zweite, dritte} <= nummern(s)


def test_aeltere_sicherung_holt_nicht_was_ein_spaeterer_lauf_mit_mehr_nachrichten_entfernte(datei, tmp_path):
    s, konto, weg, zweite, _, erste_sicherung = datei
    faden = frueher(s, konto, mail(3, von=IDA, betreff="Fest", text="Kommst du?"))
    frueher(s, konto, mail(4, von="jonas@werkstatt-falk.example", betreff="Rechnung", text="Hallo Robin, anbei."))
    sichern(s, erste_sicherung)
    assert {u for u, _ in entfernen(s)["entfernen"]} == {weg, zweite}
    assert frueher(s, konto, mail(5, von=IDA, betreff="Re: Fest", text="Und?", verweise=["<m3@beispiel.example>"])) == faden
    frueher(s, konto, mail(6, von="jonas@werkstatt-falk.example", betreff="Nachtrag", text="Hallo Robin, noch etwas."))
    s.handgriff("nicht_persoenlich", faden)
    zweite_sicherung = str(tmp_path / "zweite.sqlite")
    sichern(s, zweite_sicherung)
    ergebnis = entfernen(s)
    assert dict(ergebnis["entfernen"]) == {faden: "filter"} and ergebnis["nachrichten"] == 2
    with pytest.raises(Fehler):
        bestand.zurueckholen(s, erste_sicherung, [faden])  # dort fehlt die zweite Nachricht
    assert bestand.zurueckholen(s, erste_sicherung)["unterhaltungen"] == 2 and faden not in nummern(s)
    assert bestand.zurueckholen(s, zweite_sicherung) == {"unterhaltungen": 1, "nachrichten": 2}


def test_aeltere_sicherung_holt_nicht_was_seither_abgehakt_wurde(datei, tmp_path):
    s, konto, _, _, _, erste_sicherung = datei
    hoechste = frueher(s, konto, mail(3, **{**RUND, "von": "post@markt.example"}))  # bleibt beim ersten Lauf wegen ihrer Nummer
    sichern(s, erste_sicherung)
    assert hoechste not in dict(entfernen(s)["entfernen"])
    s.handgriff("erledigt", hoechste)
    frueher(s, konto, mail(58, von=IDA, betreff="Fest", text="Kommst du?"))
    zweite_sicherung = str(tmp_path / "zweite.sqlite")
    sichern(s, zweite_sicherung)
    assert set(dict(entfernen(s)["entfernen"])) == {hoechste}
    assert bestand.zurueckholen(s, erste_sicherung)["unterhaltungen"] == 2 and hoechste not in nummern(s)
    assert bestand.zurueckholen(s, zweite_sicherung)["unterhaltungen"] == 1
    assert s.db.execute("SELECT 1 FROM erledigt WHERE unterhaltung_id = ?", (hoechste,)).fetchone()


@pytest.mark.parametrize("nummer_neu_vergeben", [False, True])
def test_vergessene_person_haelt_das_zurueckholen_nicht_auf(datei, nummer_neu_vergeben):
    s, konto, weg, zweite, _, sicherung = datei
    meldung = frueher(s, konto, mail(3))  # Sicherheitsmeldung: Der Dienst legt dazu selbst einen Kontakt an
    letzter = frueher(s, konto, mail(58, von="jonas@werkstatt-falk.example", betreff="Rechnung", text="Hallo Robin, anbei."))
    n, person = s.db.execute("SELECT n.id, k.person_id FROM nachrichten n JOIN kennungen k ON k.id = n.absender_id"
                             " WHERE n.unterhaltung_id = ?", (meldung,)).fetchone()
    s.extrakt_setzen(n, "Neue Anmeldung", person)
    sichern(s, sicherung)
    assert meldung in dict(entfernen(s)["entfernen"]) and letzter in nummern(s)
    s.person_vergessen(person)
    if nummer_neu_vergeben:
        s.db.execute("INSERT INTO personen (id, name, erstellt, geaendert) VALUES (?, 'Jemand anderes', '2027-01-05', '2027-01-05')", (person,))
    assert bestand.zurueckholen(s, sicherung)["unterhaltungen"] == 3
    assert [tuple(z) for z in s.db.execute("SELECT text, person_id FROM extrakte")] == [("Neue Anmeldung", None)]


def test_ohne_gueltige_sicherung_dieses_standes_geht_nichts(datei, tmp_path):
    s, konto, *_, sicherung = datei
    sichern(s, sicherung)
    (tmp_path / "text.txt").write_text("keine Datenbank, nur Text")
    sichern(s, str(tmp_path / "luecke.sqlite"))
    with closing(sqlite3.connect(tmp_path / "luecke.sqlite")) as z, z:
        z.execute("DELETE FROM anhaenge")
    (tmp_path / "verweis.sqlite").symlink_to(tmp_path / "inbox.sqlite")
    vorher = inhalt(s)
    for falsch in ("fehlt.sqlite", "text.txt", "luecke.sqlite", "inbox.sqlite", "verweis.sqlite"):
        with pytest.raises(Fehler, match="bestand_sicherung"):
            bestand.entfernen(s, str(tmp_path / falsch))
    assert inhalt(s) == vorher
    s.handgriff("wichtig", datei[4])  # seither geändert: Die Sicherung ist nicht mehr der jetzige Stand
    with pytest.raises(Fehler, match="bestand_sicherung"):
        bestand.entfernen(s, sicherung)
    assert len(entfernen(s)["entfernen"]) == 2


def test_wem_ich_im_original_geantwortet_habe_dessen_uebriges_bleibt(post):
    s, konto = post
    beantwortet, weitere = frueher(s, konto, mail(1, **AUTO)), frueher(s, konto, mail(2, **{**AUTO, "betreff": "Ihre Fahrkarte"}))
    letzte(s, konto)
    assert set(dict(bestand.pruefen(s)["entfernen"])) == {beantwortet, weitere}
    s.db.execute("INSERT INTO handgriffe (zeit, art, unterhaltung_id) VALUES ('', 'original_antworten', ?)", (beantwortet,))
    ergebnis = bestand.pruefen(s)
    assert ergebnis["entfernen"] == [] and ergebnis["gehalten"] == {"vom_betreiber": 2}


def test_scheitert_etwas_bleibt_alles(datei, monkeypatch):
    s, *_ = datei
    vorher = inhalt(s)
    echt, rufe = s._nachrichten_loeschen, []

    def bricht(nummer):
        rufe.append(nummer)
        if len(rufe) == 2:
            raise RuntimeError("Abbruch")
        return echt(nummer)
    monkeypatch.setattr(s, "_nachrichten_loeschen", bricht)
    with pytest.raises(RuntimeError):
        entfernen(s)
    assert len(rufe) == 2 and inhalt(s) == vorher


def test_befehl_nennt_nur_zahlen(datei):
    s, *_, sicherung = datei
    sichern(s, sicherung)
    pruefen, entfernen = bestand.kommando(s, ["pruefen"]), bestand.kommando(s, ["entfernen", sicherung])
    assert "Zu entfernen: 2 (" in pruefen and "rundschreiben 1" in pruefen and "2 mit 2 Nachrichten entfernt" in entfernen
    assert "laden.example" not in pruefen + entfernen and "Angebote" not in pruefen + entfernen
    assert bestand.kommando(s, ["zurueckholen", sicherung]).startswith("2 Unterhaltungen mit 2 Nachrichten")
    for falsch in ([], ["zurueckholen"], ["zurueckholen", sicherung, "x"], ["entfernen"]):
        with pytest.raises(SystemExit):
            bestand.kommando(s, falsch)


def test_eigene_mail_ohne_empfaenger_wird_nie_geloescht(speicher):
    speicher.automatisches_ablehnen = False
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"})["id"]
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    for nr, art in enumerate(["an_mich", "direkt"]):
        speicher.rohnachricht_aufnehmen(konto, {
            "kennung": f"<o{nr}@erfunden.example>", "zeit": f"2026-12-2{nr}T10:00:00Z", "richtung": "ausgehend",
            "unterhaltung": {"kennung": f"f{nr}", "titel": "x", "art": art}, "betreff": "x", "text": "x", "an": [],
            "von": {"art": "mail", "wert": "robin@keller.example"}})
    speicher.automatisches_ablehnen = True
    assert bestand.pruefen(speicher)["entfernen"] == []
