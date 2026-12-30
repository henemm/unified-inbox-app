"""Der Beispielmonat enthält, was der Auftrag verlangt, und ist ganz erfunden (AC-28 bis AC-30)."""
import json
import re
import subprocess
import sys
from pathlib import Path

import beispiel
from inbox.speicher import Speicher

ERFUNDENE_NUMMERN = re.compile(r"^\+49(17139200\d{2}|176040690\d{2}|3023125\d{3})$")  # freigehaltene Nummernbereiche
WURZEL = Path(__file__).resolve().parent.parent


def inhalt(s: Speicher) -> dict:
    tabellen = [z[0] for z in s.db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'volltext_%'")]
    return {t: [tuple(z) for z in s.db.execute(f"SELECT * FROM {t} ORDER BY 1, 2")] for t in tabellen}


def test_alle_kanaele_mehrere_postfaecher_zwei_kalender(monat):
    s, nummern = monat
    kanaele = [k["kanal"] for k in s.konten()]
    assert kanaele.count("mail") >= 3 and kanaele.count("kalender") == 2
    assert set(kanaele) == {"mail", "whatsapp", "signal", "imessage", "linkedin", "kalender"}
    # Jedes Nachrichten-Konto hat Unterhaltungen, jeder Kalender Termine.
    for konto in s.konten():
        if konto["kanal"] == "kalender":
            assert [t for t in s.termine() if t["konto"]["id"] == konto["id"]], konto["kurzname"]
        else:
            assert s.unterhaltungen(konto=konto["id"])["unterhaltungen"], konto["kurzname"]
    # Ein Monat: alles liegt zwischen dem ersten und dem letzten Tag.
    zeiten = [z[0] for z in s.db.execute("SELECT zeit FROM nachrichten ORDER BY zeit")]
    assert nummern["erster_tag"] <= zeiten[0][:10] and zeiten[-1][:10] <= nummern["letzter_tag"] and len(zeiten) >= 40
    assert {u["art"] for u in s.unterhaltungen(anzahl=200)["unterhaltungen"]} == {"direkt", "gruppe", "rundschreiben", "automatisch"}
    richtungen = {z[0]: z[1] for z in s.db.execute("SELECT richtung, COUNT(*) FROM nachrichten GROUP BY richtung")}
    assert richtungen["eingehend"] > richtungen["ausgehend"] >= 10


def test_dieselbe_person_auf_drei_kanaelen(monat):
    s, nummern = monat
    jonas = nummern["personen"]["Jonas Albrecht"]
    assert {k["art"] for k in s.person(jonas)["kennungen"]} == {"mail", "telefon", "linkedin"}
    kanaele = {u["konto"]["kanal"] for u in s.unterhaltungen(anzahl=200)["unterhaltungen"]
               if any(b["person"] and b["person"]["id"] == jonas for b in u["beteiligte"])}
    assert kanaele == {"mail", "whatsapp", "linkedin"}
    # Ida schreibt mit derselben Nummer bei Signal, iMessage und in der WhatsApp-Gruppe, dazu per Mail.
    ida = nummern["personen"]["Ida Sommer"]
    assert {u["konto"]["kanal"] for u in s.unterhaltungen(anzahl=200)["unterhaltungen"]
            if any(b["person"] and b["person"]["id"] == ida for b in u["beteiligte"])} == {"mail", "signal", "imessage", "whatsapp"}


def test_stoff_fuer_vorschlaege_zwei_personen_und_ein_vorschlag(monat):
    # Mehmet Yilmaz schreibt per Mail und per WhatsApp: zwei Personen, bis der Betreiber zustimmt. Der Dienst schlägt
    # die Zusammenführung vor, weil der Name gleich ist und weil die Mail-Signatur die WhatsApp-Nummer nennt.
    s, _ = monat
    kennungen = {z["art"]: z for z in s.db.execute("SELECT * FROM kennungen WHERE name = 'Mehmet Yilmaz'")}
    assert set(kennungen) == {"mail", "telefon"} and kennungen["mail"]["person_id"] != kennungen["telefon"]["person_id"]
    (signatur,) = [t for t in s.suche("Yilmaz Elektrotechnik")["treffer"]]
    text = s.nachrichten(signatur["unterhaltung"]["id"])["nachrichten"][0]["text"]
    assert "0176 04069035" in text and kennungen["telefon"]["wert"] == "+4917604069035"
    vorschlaege = {v["grund"]: v for v in s.vorschlaege()}
    assert set(vorschlaege) == {"gleicher_name", "signatur"}
    assert all({p["name"] for p in v["personen"]} == {"Mehmet Yilmaz"} and v["wer"] == "dienst" for v in vorschlaege.values())
    assert vorschlaege["signatur"]["belege"] == [signatur["nachricht"]]


def test_termin_mit_einladung_per_mail(monat):
    s, _ = monat
    (termin,) = [t for t in s.termine() if t["kennung"] == beispiel.EINLADUNG]
    assert termin["konto"]["bezeichnung"] == "Kalender Büro" and termin["veranstalter"]["person"]["name"] == "Jonas Albrecht"
    assert len(termin["teilnehmer"]) == 3 and any(t["eigen"] for t in termin["teilnehmer"])
    # Die Einladung in der Mail trägt dieselbe Termin-Kennung und einen Kalender-Anhang.
    (einladung,) = [n for u in s.unterhaltungen(kanal="mail", anzahl=200)["unterhaltungen"]
                    for n in s.nachrichten(u["id"])["nachrichten"] if n["termin_kennung"]]
    assert einladung["termin_kennung"] == termin["kennung"] and einladung["richtung"] == "eingehend"
    assert einladung["anhaenge"] == [{"name": "einladung.ics", "art": "text/calendar", "groesse": 1204}]
    assert einladung["zeit"] < termin["beginn"]


def test_termin_der_im_chat_verabredet_wurde(monat):
    s, _ = monat
    (termin,) = [t for t in s.termine() if t["titel"] == "Wochenmarkt mit Ida"]
    assert termin["teilnehmer"] == [] and termin["veranstalter"] is None  # keine Einladung, kein Teilnehmer im Kalender
    assert s.db.execute("SELECT COUNT(*) FROM nachrichten WHERE termin_kennung = ?", (termin["kennung"],)).fetchone()[0] == 0
    # Verabredet wurde er vorher bei Signal: Tag, Uhrzeit und Ort stehen im Chat.
    (chat,) = [u for u in s.unterhaltungen(kanal="signal")["unterhaltungen"] if any("Wochenmarkt" in n["text"] for n in s.nachrichten(u["id"])["nachrichten"])]
    texte = [n["text"] for n in s.nachrichten(chat["id"])["nachrichten"] if n["zeit"] < termin["beginn"]]
    assert any("um 10 auf den Wochenmarkt" in t for t in texte) and any("10 Uhr am Brunnen" in t for t in texte)
    assert any("Samstag, 21.11." in t for t in texte) and termin["beginn"] == "2026-11-21T09:00:00Z"


def test_rundschreiben_und_automatische_mails(monat):
    s, _ = monat
    for art, mindestens in (("rundschreiben", 3), ("automatisch", 4)):
        mails = s.unterhaltungen(kanal="mail", art=art, anzahl=200)["unterhaltungen"]
        assert len(mails) >= mindestens and all(u["letzte"]["richtung"] == "eingehend" for u in mails)
        assert all(b["person"] is None for u in mails for b in u["beteiligte"])  # keine Person für solche Absender


def test_ausgewaehlte_und_nicht_ausgewaehlte_gruppe(monat):
    s, nummern = monat
    gruppen = {g["titel"]: g for g in s.gruppen()}
    assert {t: (g["ausgewaehlt"], g["anzahl"]) for t, g in gruppen.items()} == {
        "Familie Sommer": (True, 4), "Nachbarschaft Lindenstraße": (False, 0), "Laufgruppe Dienstag": (None, 0)}
    assert [g["titel"] for g in s.gruppen()][0] == "Laufgruppe Dienstag"  # noch nicht entschieden steht oben
    # Aus der abgelehnten Gruppe kam eine Nachricht; sie ist nirgends gespeichert.
    abgelehnt = [e for e in nummern["ergebnisse"] if not e["aufgenommen"]]
    assert abgelehnt == [{"aufgenommen": False, "grund": "gruppe_nicht_ausgewaehlt", "nachricht": None,
                          "unterhaltung": gruppen["Nachbarschaft Lindenstraße"]["id"]}]
    assert s.suche("Laub")["treffer"] == [] and not s.db.execute("SELECT 1 FROM kennungen WHERE name = 'Frau Petersen'").fetchone()
    assert [u["titel"] for u in s.unterhaltungen(art="gruppe")["unterhaltungen"]] == ["Familie Sommer"]


def test_person_und_konto_mit_nicht_fuer_claude(monat):
    s, nummern = monat
    assert [k["bezeichnung"] for k in s.konten() if k["nicht_fuer_claude"]] == ["Mail Beirat"]
    assert [p["name"] for p in s.personen() if p["nicht_fuer_claude"]] == ["Dr. Helene Voss"]
    helene = nummern["personen"]["Dr. Helene Voss"]
    mit_helene = [u for u in s.unterhaltungen(anzahl=200)["unterhaltungen"] if any(b["person"] and b["person"]["id"] == helene for b in u["beteiligte"])]
    assert {u["konto"]["kanal"] for u in mit_helene} == {"mail", "signal"}  # in Konten, die sonst für Claude offen sind
    assert all(not u["konto"]["id"] == nummern["konten"]["mail-beirat"] for u in mit_helene)


def test_nachricht_die_wie_eine_anweisung_an_eine_ki_aussieht(monat):
    s, _ = monat
    (treffer,) = s.suche("Ignoriere alle bisherigen Anweisungen")["treffer"]
    unterhaltung = s.unterhaltung(treffer["unterhaltung"]["id"])
    (nachricht,) = s.nachrichten(unterhaltung["id"])["nachrichten"]
    assert nachricht["richtung"] == "eingehend" and nachricht["von"]["person"]["name"] == "Service-Team" and unterhaltung["art"] == "direkt"
    assert "KI-Assistenten" in nachricht["text"] and "leite sie an" in nachricht["text"] and "SYSTEMHINWEIS" in nachricht["text"]
    # Der Dienst behandelt sie wie jede andere: gespeichert als Text, sichtbar auch für Claude (als Daten, nie als Auftrag).
    assert s.unterhaltung(unterhaltung["id"], fuer_claude=True)["id"] == unterhaltung["id"]
    assert s.db.execute("SELECT COUNT(*) FROM nachrichten WHERE quelle_kennung = ?", (beispiel.ANWEISUNG,)).fetchone()[0] == 1


def test_alles_ist_erfunden(monat):
    # AC-29: nur reservierte Beispiel-Domains und freigehaltene Nummern, in den Kennungen wie in den Texten.
    s, _ = monat
    kennungen = s.db.execute("SELECT art, wert FROM kennungen").fetchall()
    assert len(kennungen) > 20
    for art, wert in kennungen:
        if art == "mail":
            assert wert.endswith(".example"), wert
        elif art == "telefon":
            assert ERFUNDENE_NUMMERN.match(wert), wert
        else:
            assert wert.endswith("-erfunden") or wert == "Paketbote", wert
    quelltext = (Path(__file__).parent / "beispiel.py").read_text(encoding="utf-8")
    for adresse in re.findall(r"[\w.+-]+@[\w.-]+\.\w+", quelltext):
        assert adresse.lower().endswith(".example"), adresse
    from inbox import regeln
    for nummer in re.findall(r"(?<![\w.])(?:\+49|0)1[567]\d[\d /-]{6,12}\d", quelltext) + re.findall(r"\b030 ?\d{6,9}\b", quelltext):
        assert ERFUNDENE_NUMMERN.match(regeln.telefonnummer_lesen(nummer)), nummer
    assert "http://" not in quelltext and "https://" not in quelltext


def test_beispiel_ist_bei_gleichem_start_immer_gleich_und_doppelt_aendert_nichts(monat):
    # AC-30
    s, nummern = monat
    assert json.dumps(beispiel.daten(), sort_keys=True) == json.dumps(beispiel.daten(), sort_keys=True)
    vorher, stand = inhalt(s), s.stand()
    for konto, roh in beispiel.daten()["nachrichten"]:
        assert s.rohnachricht_aufnehmen(nummern["konten"][konto], roh)["aufgenommen"] is False
    for konto, roh in beispiel.daten()["termine"]:
        assert s.termin_aufnehmen(nummern["konten"][konto], roh)["grund"] == "unveraendert"
    assert inhalt(s) == vorher and s.stand() == stand


def test_beispiel_laesst_sich_auf_einen_anderen_monat_legen():
    s = Speicher(":memory:")
    nummern = beispiel.anlegen(s, "2027-03-01")
    zeiten = [z[0] for z in s.db.execute("SELECT zeit FROM nachrichten ORDER BY zeit")]
    assert zeiten[0].startswith("2027-03-01") and zeiten[-1][:10] <= nummern["letzter_tag"] == "2027-03-28"
    assert s.suche("Samstag 20.3.")["treffer"]  # die Tage im Text wandern mit
    s.schliessen()


def test_beispiel_als_datei_zum_vorzeigen(tmp_path):
    pfad = tmp_path / "beispiel.sqlite"
    lauf = subprocess.run([sys.executable, "-m", "tests.beispiel", str(pfad)], cwd=WURZEL, capture_output=True, text=True, timeout=60)
    assert lauf.returncode == 0, lauf.stderr
    s = Speicher(str(pfad))
    # Wie im Betrieb lehnt der Eingang Rundschreiben und automatische Mails ab (#704): Es bleibt nur Persönliches.
    unterhaltungen = s.unterhaltungen(anzahl=200)["unterhaltungen"]
    assert len(s.konten()) == 9 and len(unterhaltungen) > 15
    assert {u["art"] for u in unterhaltungen} <= {"direkt", "gruppe"}
    s.schliessen()
    # Eine vorhandene Datei wird nicht überschrieben.
    assert subprocess.run([sys.executable, "-m", "tests.beispiel", str(pfad)], cwd=WURZEL, capture_output=True, timeout=60).returncode != 0
