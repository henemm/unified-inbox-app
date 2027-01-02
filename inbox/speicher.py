"""Datenhaltung in SQLite und alle Handlungen.

`Speicher` ist die eine Stelle, über die gelesen und geschrieben wird: Abrufer, Web-Schnittstelle und Konnektor
rufen dieselben Methoden auf. Neue Fähigkeiten kommen zuerst hierher, dann in die Türen.

Lesende Methoden kennen `fuer_claude`: Mit `True` fehlt alles, was als „Nicht für Claude“ markiert ist (Konto oder
Person), auch in Suche und Zählungen. Der Konnektor ruft immer so auf, die Web-Schnittstelle nie.
"""
from __future__ import annotations

import asyncio
import copy
import hashlib
import hmac
import itertools
import json
import logging
import re
import secrets
import sqlite3
import unicodedata
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import entwurf_pruefung, regeln, stil as stilregeln
from .regeln import Fehler

CHAT_ERSTE = 5  # so viele Nachrichten zeigt die Zeitleiste eines Vorgangs zuerst (#574)
ABSCHNITT_VORGABE = 50  # so viele Einträge liefert ein Abschnitt, wenn nichts anderes verlangt ist
ABSCHNITT_HOECHSTENS = 200
TERMINE_PERSON_HOECHSTENS = 100  # so viele Termine einer Person liefert `termine(person=…)` höchstens auf einmal
HEUTE_WARTET = 10  # so viele wartende Unterhaltungen nennt „Heute“ (die Zahl aller steht daneben)
HEUTE_ZUSAGEN = 10  # so viele offene Zusagen nennt „Heute“ (die Zahl aller steht daneben)
TEXT_HOECHSTENS = 200_000  # längere Texte werden beim Aufnehmen gekürzt (Kennzeichen `gekuerzt`); das Original bleibt an der Quelle
AUSZUG_ZEICHEN = 160  # Länge des Anrisses der letzten Nachricht in der Liste der Unterhaltungen
STIL_MAILS_HOECHSTENS = 30  # so viele der letzten gesendeten Mails zählen für ein Stilprofil
STIL_MINDESTENS = 2  # ab so vielen Mails an eine Person gilt ihr eigenes Profil
BELEGE_HOECHSTENS = 20  # so viele Nachrichten hält ein Vorschlag höchstens als Beleg fest
TAGE_HOECHSTENS = 3650  # so weit reicht der Zeitraum im Eingang höchstens zurück
BETEILIGTE_HOECHSTENS = 8  # so viele Beteiligte nennt die Liste je Unterhaltung; die Zahl aller steht daneben
MITGLIEDER_HOECHSTENS = 50  # so viele Mitglieder merkt sich eine Gruppe für ihre Karte (#404); die Zahl aller steht daneben
ZUGANG_ARTEN = ("schluessel", "claude_app")  # eigener Schlüssel (Claude Code) oder Anmeldung aus der Claude-App
GRUPPE_FRIST_TAGE = 30  # so lange bleiben die Nachrichten einer abgewählten Gruppe, bis sie gelöscht werden
LESEPROTOKOLL_TAGE = 90  # so lange bleibt ein Eintrag im Leseprotokoll
LESEPROTOKOLL_ARTEN = ("unterhaltungen", "nachrichten", "personen", "termine", "konten")
EINSCHAETZUNGEN = ("wichtig", "kann_warten", "erledigt")
# Handgriffe im Eingang, die das Protokoll festhält (#192). Wirkung haben nur erledigt, doch_persoenlich, nicht_persoenlich
# und wichtig (#207: der Absender steht oben in seinem Bereich, solange der Eintrag gilt).
HANDGRIFF_ARTEN = ("erledigt", "spaeter", "nicht_persoenlich", "doch_persoenlich", "wichtig", "original_antworten", "stimmt_nicht")
EINORDNUNG_TEXT = 500  # so lang darf der Text einer Einordnung von Claude höchstens sein
# Worauf sich eine Einordnung von Claude beziehen kann, je Art.
HINWEIS_VERSUCHE = 6  # danach gilt ein Hinweis als nicht eingearbeitet (#353)
HINWEIS_PAUSE = 10  # Minuten bis zum nächsten Versuch, falls ein Lauf ohne Abschluss abbricht
HINWEIS_VERLAUF = 10  # so viele Hinweise samt Antwort zeigt die Seite der Person (#678)
HINWEIS_VORHER = 3  # so viele frühere Hinweise samt Antwort bekommt Claude mit, damit er eine Antwort auf seine Rückfrage versteht
HINWEIS_ORTE = ("person_id", "firma_id", "vorgang_id", "unterhaltung_id")  # woran ein Hinweis an Claude hängen kann (#680, #681, #682)
EINORDNUNG_BEZUEGE = {"einschaetzung": ("unterhaltung",), "zusammenfassung": ("unterhaltung", "person"),
                      "notiz": ("person",), "merkmal": ("person",), "zusage": ("unterhaltung", "person"),
                      "woher": ("person",)}
# Bewertung von Claude beim Eingang (#291): erlaubte Werte und Längen.
BEWERTUNG_KURZ = 160  # Zeichen der Kurzfassung (ein Satz)
BEWERTUNG_HINWEIS = 240  # Zeichen des Hinweises „Gut zu wissen“ (#309), ein Satz in einer Zeile
BEWERTUNG_EINSCHAETZUNGEN = ("wartet_auf_dich", "antwort_auf_dich", "zur_kenntnis", "rundschreiben", "meldung", "meldung_braucht_dich")
BEWERTUNG_AUTOMATISCH = ("rundschreiben", "meldung", "meldung_braucht_dich")  # steht nur ausnahmsweise in der Inbox (#716)
BEWERTUNG_KERNPUNKTE = ("frage", "bitte", "frist", "termin", "zusage", "anhang")  # frist braucht ein Datum
BEWERTUNG_TERMIN_STAENDE = ("vorgeschlagen", "vereinbart", "verschoben")
BEWERTUNG_KERNPUNKTE_HOECHSTENS = 8
BEWERTUNG_PUNKT = 200  # Zeichen je Kernpunkt und je Angabe der Antwort-Bewertung
BEWERTUNG_RUHE = 120  # Sekunden Ruhe in einer Unterhaltung, bevor der Eingangslauf sie bewertet (#292)
VORGANG_AUSZUEGE = 6  # jüngste Nachrichten aus den weiteren Unterhaltungen eines Vorgangs, die `bewertung_lesen` zeigt (#417)
BEWERTUNG_RUECKBLICK_TAGE = 3  # Nachrichten, die länger als so viele Tage vor dem Lauf aufgenommen wurden, holt er nicht nach
BEWERTUNG_ABSTAND = 120  # Sekunden bis zum zweiten Versuch; er verdoppelt sich je Misserfolg
BEWERTUNG_ABSTAND_HOECHSTENS = 3600  # danach alle Stunde, bis die Unterhaltung aus dem Rückblick fällt oder die Obergrenze erreicht ist
BEWERTUNG_VERGEBLICH_HOECHSTENS = 6  # so oft liest Claude, ohne etwas abzulegen, dann ist Schluss bis zur nächsten Nachricht (rund eine Stunde, #316)
BEWERTUNG_VERSUCHE_TAEGLICH = 72  # bei Störungen (Claude oder Konnektor nicht erreichbar) stündlich bis hierhin, rund drei Tage, danach einmal am Tag …
BEWERTUNG_VERSUCHE_HOECHSTENS = 102  # … bis hierhin, rund einen Monat: Ein Ausfall schreibt nichts ab, was keinen Rückblick hat (#356), und endlos wird nichts wiederholt
# Wissensschicht (#295, ADR 0005): Extrakt je Nachricht und Vorgänge.
EXTRAKT_TEXT = 300  # Zeichen eines Extrakts (ein bis zwei Sätze)
VORGANG_NAME = 80  # Zeichen des Namens eines Vorgangs
DOPPELTE_HOECHSTENS = 20  # so viele Paare doppelter Vorgänge liest Claude je Lauf (#337)
VORGANG_ANLASS = 200  # Zeichen des Anlasses, mit dem ein Vorgang schon auf eine einzige Nachricht hin entsteht
ZUORDNUNG_GRUND = 300  # Zeichen der Begründung einer Zuordnung zu einem Vorgang (#418)
ZUSTAENDE = ("du", "andere", "ruht")  # was Claude setzen darf (#419); „erledigt“ setzt nur der Betreiber
ZUSTAND_GRUND = 300  # Zeichen der Begründung eines Zustands oder der Frage „Erledigt?“
AKTE_TEXT = 6000  # Zeichen einer Akte (Markdown)
BELEG_SATZ = 200  # Zeichen des Satzes von Claude je Beleg einer Akte (#597)
AKTE_ARTEN = ("person", "vorgang")
PUNKT_TEXT = 500  # Zeichen eines Punkts unter „Vereinbart“ oder „Offen“ am Vorgang (#423)
PUNKT_ARTEN = ("vereinbart", "offen")
PUNKTE_HOECHSTENS = 30  # so viele geltende Punkte trägt ein Vorgang
UNTERHALTUNG_NEU_TAGE = 7  # „neu“ (grüner Punkt) einer nie geöffneten Unterhaltung: eingehende Nachrichten dieser letzten Tage (#591)
VORGANG_NEU_TAGE = 7  # „neu“ in der Liste Vorgänge: eingehende Nachrichten dieser letzten Tage, solange der Vorgang nie geöffnet wurde (sonst ab der Lesemarke, #333)
VORGANG_MINDEST_BELEGE = 2  # ohne ausdrücklichen Anlass braucht ein neuer Vorgang so viele verschiedene Nachrichten
ANTWORT_BEANTWORTET = ("ja", "teilweise", "nein")
ANTWORT_REAKTIONEN = ("zusage", "absage", "rueckfrage", "info", "abwesend", "zustellfehler", "eingangsbestaetigung")
ANTWORT_AM_ZUG = ("du", "andere", "niemand")
ZUSAGE_RICHTUNGEN = ("von_mir", "an_mich")  # wer etwas zugesagt hat: ich selbst oder die andere Seite
ZUSAGEN_HOECHSTENS = 20  # so viele offene Zusagen von Claude hält ein Bezug höchstens
OHNE_WOHER_HOECHSTENS = 15  # so viele Personen ohne Woher-Text bekommt Claude je Morgen-Sitzung höchstens
OHNE_WOHER_NEU_TAGE = 7  # wessen erster Kontakt so viele Tage zurückliegt, kommt in der Auswahl zuerst
UEBERBLICK_AUSSAGEN = 30  # so viele Aussagen hat ein Überblick höchstens
FIRMA_LAUF_PUNKTE = 8  # so viele Punkte hat „Was gerade läuft“ an einer Firma höchstens (#656)
UEBERBLICK_ABSCHNITT = 80  # so lang darf der Name eines Abschnitts im Überblick höchstens sein
VERTRETUNG_NAME = 80  # Zeichen des Namens einer Vertretung in der Bewertung (#294)
ENTWURF_TEXT = 20_000  # so lang darf der Text eines Entwurfs höchstens sein
_LOG = logging.getLogger("inbox.entwurf")
ENTWURF_PRUEFPUNKTE = 3  # so viele inhaltliche Prüfpunkte behält ein Entwurf von Claude höchstens (#627)
ENTWURF_ANNAHMEN = 20  # so viele Annahmen trägt ein Entwurf höchstens, je höchstens EINORDNUNG_TEXT Zeichen
ENTWUERFE_JE_TAG = 20  # so viele Entwürfe darf Claude je Kalendertag der Instanzzeit anlegen (Ersetzen zählt mit)
NACHHOLEN_RESERVE = 5  # davon bleiben immer frei für neue Post: der nachgeholte Bestand nimmt nur, was darüber liegt (#342)
NACHHOLEN_ABSTAND = 3600  # Sekunden bis zum nächsten Versuch, wenn ein Nachholen keinen Entwurf ergab
BEURTEILEN_ABSTAND = 3600  # Sekunden bis zum nächsten Versuch, wenn ein Abwägen kein Urteil ergab (#388)
BEURTEILEN_VERSUCHE = 3  # so oft wägt der Lauf ein Paar ab, dann gibt er auf (das Paar bleibt ein Vorschlag an den Betreiber)
NACHFASSEN_WERKTAGE = 5  # ohne Zusage ist Nachfassen so viele Werktage nach der letzten Nachricht des Betreibers fällig; „Noch warten“ schiebt um ebenso viele (#422)
NACHFASSEN_NACH_ZUSAGE = 1  # mit Zusage: so viele Werktage nach dem zugesagten Tag
NACHHOLEN_VERSUCHE = 3  # so oft versucht der Lauf es je Mail, dann gibt er auf (die Mail bleibt ohne Entwurf, der Betreiber kann selbst entwerfen lassen)

# Jede Stufe hebt das Schema um eins an (PRAGMA user_version); neue Stufen nur anhängen, eine alte nie ändern.
SCHEMA = (
    # Stufe 1 (Grundgerüst): alle Tabellen aus docs/datenmodell.md mit den Kennzeichen aus ADR 0002. Tabellen für
    # Passkeys, Sitzungen, Konnektor-Zugänge und das Leseprotokoll kommen mit Web-App und Konnektor.
    """
    -- Der Stand zählt bei jeder wirksamen Änderung weiter („gibt es Neues?“).
    CREATE TABLE stand (id INTEGER PRIMARY KEY CHECK (id = 1), nummer INTEGER NOT NULL);
    INSERT INTO stand (id, nummer) VALUES (1, 0);

    -- Konto: eine angebundene Quelle. Zugangsdaten stehen nie hier, sondern unter dem Kurznamen in den Einstellungen
    -- der Instanz. `marke` gehört dem Abrufer (Form je Quelle, als JSON); zustand: neu, laeuft, gestoert, angehalten.
    CREATE TABLE konten (
        id INTEGER PRIMARY KEY, kanal TEXT NOT NULL, kurzname TEXT NOT NULL UNIQUE, bezeichnung TEXT NOT NULL,
        nicht_fuer_claude INTEGER NOT NULL DEFAULT 0,
        zustand TEXT NOT NULL DEFAULT 'neu', zustand_seit TEXT, zustand_grund TEXT NOT NULL DEFAULT '',
        marke TEXT NOT NULL DEFAULT '', letzter_abruf TEXT, erstellt TEXT NOT NULL);

    -- Person: entsteht aus Kennungen (Paket 3). `notiz` ist die freie Notiz des Betreibers.
    CREATE TABLE personen (
        id INTEGER PRIMARY KEY, name TEXT NOT NULL, notiz TEXT NOT NULL DEFAULT '',
        nicht_fuer_claude INTEGER NOT NULL DEFAULT 0, erstellt TEXT NOT NULL, geaendert TEXT NOT NULL);
    CREATE TABLE merkmale (
        person_id INTEGER NOT NULL REFERENCES personen(id) ON DELETE CASCADE, merkmal TEXT NOT NULL,
        PRIMARY KEY (person_id, merkmal)) WITHOUT ROWID;

    -- Kennung: Adresse, Nummer oder Profil in einheitlicher Schreibweise; gehört zu höchstens einer Person.
    -- stand der Zuordnung: '' (keine), sicher, bestaetigt, vorgeschlagen. eigen = 1: gehört dem Betreiber selbst.
    -- name: der Anzeigename, den die Quelle zuerst genannt hat.
    CREATE TABLE kennungen (
        id INTEGER PRIMARY KEY, art TEXT NOT NULL, wert TEXT NOT NULL, name TEXT NOT NULL DEFAULT '',
        person_id INTEGER REFERENCES personen(id) ON DELETE SET NULL, stand TEXT NOT NULL DEFAULT '',
        eigen INTEGER NOT NULL DEFAULT 0, erstellt TEXT NOT NULL, UNIQUE (art, wert));
    CREATE INDEX kennungen_person ON kennungen(person_id);

    -- Unterhaltung: Gesprächsfaden (Mail) oder Chat in einem Konto. art: direkt, gruppe, rundschreiben, automatisch, an_mich.
    -- gruppe_ausgewaehlt nur bei Gruppen: leer = noch nicht entschieden, 1 = einlesen, 0 = nicht einlesen.
    -- abgewaehlt_am: seit wann eine Gruppe auf „nicht einlesen“ steht (sonst leer). 30 Tage danach werden ihre
    -- gespeicherten Nachrichten gelöscht (docs/offene-entscheidungen.md, „Gruppe wieder abwählen“).
    CREATE TABLE unterhaltungen (
        id INTEGER PRIMARY KEY, konto_id INTEGER NOT NULL REFERENCES konten(id) ON DELETE CASCADE,
        quelle_kennung TEXT NOT NULL, titel TEXT NOT NULL DEFAULT '', art TEXT NOT NULL,
        gruppe_ausgewaehlt INTEGER, abgewaehlt_am TEXT NOT NULL DEFAULT '',
        erste_zeit TEXT, letzte_zeit TEXT, anzahl INTEGER NOT NULL DEFAULT 0,
        erstellt TEXT NOT NULL, UNIQUE (konto_id, quelle_kennung));
    CREATE INDEX unterhaltungen_zeit ON unterhaltungen(letzte_zeit, id);

    -- Nachricht: quelle_kennung macht „nicht doppelt“. original: Verweis des Abrufers auf das Original an der Quelle;
    -- adresse: zum Öffnen in der Original-App; termin_kennung: Kennung des Termins, wenn die Nachricht eine Einladung trägt.
    -- absender_id ist leer, wenn die Quelle keinen brauchbaren Absender nennt (etwa eine Unzustellbarkeits-Meldung).
    CREATE TABLE nachrichten (
        id INTEGER PRIMARY KEY, konto_id INTEGER NOT NULL REFERENCES konten(id) ON DELETE CASCADE,
        unterhaltung_id INTEGER NOT NULL REFERENCES unterhaltungen(id) ON DELETE CASCADE,
        quelle_kennung TEXT NOT NULL, zeit TEXT NOT NULL, richtung TEXT NOT NULL,
        absender_id INTEGER REFERENCES kennungen(id),
        betreff TEXT NOT NULL DEFAULT '', text TEXT NOT NULL DEFAULT '', gekuerzt INTEGER NOT NULL DEFAULT 0,
        original TEXT NOT NULL DEFAULT '', adresse TEXT NOT NULL DEFAULT '', termin_kennung TEXT NOT NULL DEFAULT '',
        aufgenommen TEXT NOT NULL, UNIQUE (konto_id, quelle_kennung));
    CREATE INDEX nachrichten_unterhaltung ON nachrichten(unterhaltung_id, zeit, id);
    CREATE INDEX nachrichten_zeit ON nachrichten(zeit, id);
    CREATE INDEX nachrichten_absender ON nachrichten(absender_id);
    CREATE INDEX nachrichten_termin ON nachrichten(termin_kennung) WHERE termin_kennung != '';
    CREATE TABLE empfaenger (
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE,
        kennung_id INTEGER NOT NULL REFERENCES kennungen(id), rolle TEXT NOT NULL DEFAULT 'an',
        PRIMARY KEY (nachricht_id, kennung_id)) WITHOUT ROWID;
    CREATE INDEX empfaenger_kennung ON empfaenger(kennung_id);
    -- Anhang: nur Name, Art und Größe; der Inhalt wird nicht gespeichert.
    CREATE TABLE anhaenge (
        id INTEGER PRIMARY KEY, nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE,
        name TEXT NOT NULL DEFAULT '', art TEXT NOT NULL DEFAULT '', groesse INTEGER);
    CREATE INDEX anhaenge_nachricht ON anhaenge(nachricht_id);
    -- Wer an einer Unterhaltung beteiligt ist (Absender und Empfänger, ohne die eigenen Kennungen zur Zeit der
    -- Aufnahme): für den Kopf der Unterhaltung, die Kontakt-Geschichte und die Ausnahmen für Claude.
    CREATE TABLE beteiligte (
        unterhaltung_id INTEGER NOT NULL REFERENCES unterhaltungen(id) ON DELETE CASCADE,
        kennung_id INTEGER NOT NULL REFERENCES kennungen(id),
        PRIMARY KEY (unterhaltung_id, kennung_id)) WITHOUT ROWID;
    CREATE INDEX beteiligte_kennung ON beteiligte(kennung_id);

    -- Volltext über Betreff und Text; die Auslöser halten ihn im Gleichschritt mit den Nachrichten.
    CREATE VIRTUAL TABLE volltext USING fts5(
        betreff, text, content='nachrichten', content_rowid='id', tokenize='unicode61 remove_diacritics 2');
    CREATE TRIGGER nachrichten_volltext_neu AFTER INSERT ON nachrichten BEGIN
        INSERT INTO volltext (rowid, betreff, text) VALUES (new.id, new.betreff, new.text);
    END;
    CREATE TRIGGER nachrichten_volltext_weg AFTER DELETE ON nachrichten BEGIN
        INSERT INTO volltext (volltext, rowid, betreff, text) VALUES ('delete', old.id, old.betreff, old.text);
    END;
    CREATE TRIGGER nachrichten_volltext_anders AFTER UPDATE OF betreff, text ON nachrichten BEGIN
        INSERT INTO volltext (volltext, rowid, betreff, text) VALUES ('delete', old.id, old.betreff, old.text);
        INSERT INTO volltext (rowid, betreff, text) VALUES (new.id, new.betreff, new.text);
    END;

    -- Termin aus einem Kalender-Konto; quelle_kennung ist die Termin-Kennung des Kalenders (dieselbe, die eine Einladung
    -- per Mail trägt). Die Termine einer Serie teilen sie; `folge` unterscheidet sie dann (leer bei einzelnen Terminen).
    -- Zeiten in UTC, bei ganztägigen Terminen Tage (JJJJ-MM-TT, das Ende ist der letzte Tag selbst).
    CREATE TABLE termine (
        id INTEGER PRIMARY KEY, konto_id INTEGER NOT NULL REFERENCES konten(id) ON DELETE CASCADE,
        quelle_kennung TEXT NOT NULL, folge TEXT NOT NULL DEFAULT '', titel TEXT NOT NULL DEFAULT '',
        beginn TEXT NOT NULL, ende TEXT NOT NULL, ganztags INTEGER NOT NULL DEFAULT 0, ort TEXT NOT NULL DEFAULT '',
        veranstalter_id INTEGER REFERENCES kennungen(id), aufgenommen TEXT NOT NULL, geaendert TEXT NOT NULL,
        UNIQUE (konto_id, quelle_kennung, folge));
    CREATE INDEX termine_beginn ON termine(beginn, id);
    CREATE INDEX termine_kennung ON termine(quelle_kennung);
    CREATE TABLE teilnehmer (
        termin_id INTEGER NOT NULL REFERENCES termine(id) ON DELETE CASCADE,
        kennung_id INTEGER NOT NULL REFERENCES kennungen(id),
        PRIMARY KEY (termin_id, kennung_id)) WITHOUT ROWID;
    CREATE INDEX teilnehmer_kennung ON teilnehmer(kennung_id);
    -- Herkunft: Verbindung zwischen Termin und Nachricht. stufe: sicher, vermutet, bestaetigt, verworfen;
    -- wer: dienst, claude, ich.
    CREATE TABLE herkunft (
        id INTEGER PRIMARY KEY, termin_id INTEGER NOT NULL REFERENCES termine(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE,
        stufe TEXT NOT NULL, grundlage TEXT NOT NULL DEFAULT '', wer TEXT NOT NULL, am TEXT NOT NULL,
        UNIQUE (termin_id, nachricht_id));
    CREATE INDEX herkunft_nachricht ON herkunft(nachricht_id);

    -- Was Claude oder der Betreiber einordnet, getrennt von den Tatsachen. art: einschaetzung, zusage,
    -- zusammenfassung, ueberblick, …; worauf es sich bezieht, steht in höchstens einer der drei Spalten.
    -- stand: gilt, vorgeschlagen, verworfen, ersetzt; wer: claude, ich. Ohne Beleg nimmt der Dienst nichts von Claude an.
    CREATE TABLE einordnungen (
        id INTEGER PRIMARY KEY, art TEXT NOT NULL,
        unterhaltung_id INTEGER REFERENCES unterhaltungen(id) ON DELETE CASCADE,
        person_id INTEGER REFERENCES personen(id) ON DELETE CASCADE,
        termin_id INTEGER REFERENCES termine(id) ON DELETE CASCADE,
        wert TEXT NOT NULL DEFAULT '', text TEXT NOT NULL DEFAULT '', angaben TEXT NOT NULL DEFAULT '{}',
        stand TEXT NOT NULL DEFAULT 'gilt', wer TEXT NOT NULL, am TEXT NOT NULL);
    CREATE INDEX einordnungen_unterhaltung ON einordnungen(unterhaltung_id);
    CREATE INDEX einordnungen_person ON einordnungen(person_id);
    CREATE INDEX einordnungen_termin ON einordnungen(termin_id);
    CREATE TABLE belege (
        einordnung_id INTEGER NOT NULL REFERENCES einordnungen(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE,
        PRIMARY KEY (einordnung_id, nachricht_id)) WITHOUT ROWID;
    CREATE INDEX belege_nachricht ON belege(nachricht_id);

    -- Verlauf: wer hat wann was geändert. gegenstand: konto, person, kennung, unterhaltung, einordnung, …
    CREATE TABLE verlauf (
        id INTEGER PRIMARY KEY, am TEXT NOT NULL, wer TEXT NOT NULL, gegenstand TEXT NOT NULL,
        gegenstand_id INTEGER NOT NULL, art TEXT NOT NULL, angaben TEXT NOT NULL DEFAULT '{}');
    CREATE INDEX verlauf_gegenstand ON verlauf(gegenstand, gegenstand_id, id);
    """,
    # Stufe 2 (Personen, Paket 3): Vorschläge, Zusammenführungen, Signaturen, „ich warte“.
    """
    -- aufgegangen_in: Diese Person wurde mit einer anderen zusammengeführt und ruht, bis das zurückgenommen wird. Ihre
    -- Zeile bleibt unverändert stehen (Name, Notiz, Merkmale), nur ihre Kennungen gehören solange der anderen.
    -- namensschluessel: woran zwei Namen als gleich gelten (regeln.namensschluessel); leer, wenn der Name zu wenig hergibt.
    ALTER TABLE personen ADD COLUMN aufgegangen_in INTEGER REFERENCES personen(id) ON DELETE CASCADE;
    ALTER TABLE personen ADD COLUMN namensschluessel TEXT NOT NULL DEFAULT '';
    UPDATE personen SET namensschluessel = namensschluessel(name);
    CREATE INDEX personen_namensschluessel ON personen(namensschluessel) WHERE namensschluessel != '';
    CREATE INDEX personen_aufgegangen ON personen(aufgegangen_in) WHERE aufgegangen_in IS NOT NULL;
    -- verborgen: Die Kennung gehörte einer Person mit „Nicht für Claude“, die vergessen wurde. Ihre Nachrichten bleiben
    -- für Claude verborgen, auch ohne Person.
    ALTER TABLE kennungen ADD COLUMN verborgen INTEGER NOT NULL DEFAULT 0;

    -- Vorschlag, zwei Personen zusammenzuführen (person_a < person_b). grund: gleicher_name, signatur, adresse_aehnlich,
    -- claude, getrennt; stand: offen, angenommen, verworfen; wer: dienst, claude, ich. Wirksam wird nichts, bevor der
    -- Betreiber zustimmt. Ein verworfenes Paar wird nicht wieder vorgeschlagen. text: Begründung von Claude.
    CREATE TABLE vorschlaege (
        id INTEGER PRIMARY KEY, person_a INTEGER NOT NULL REFERENCES personen(id) ON DELETE CASCADE,
        person_b INTEGER NOT NULL REFERENCES personen(id) ON DELETE CASCADE, grund TEXT NOT NULL,
        stand TEXT NOT NULL DEFAULT 'offen', wer TEXT NOT NULL, am TEXT NOT NULL, entschieden_am TEXT NOT NULL DEFAULT '',
        text TEXT NOT NULL DEFAULT '', UNIQUE (person_a, person_b, grund), CHECK (person_a < person_b));
    CREATE INDEX vorschlaege_b ON vorschlaege(person_b);
    CREATE TABLE vorschlag_belege (
        vorschlag_id INTEGER NOT NULL REFERENCES vorschlaege(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE,
        PRIMARY KEY (vorschlag_id, nachricht_id)) WITHOUT ROWID;
    CREATE INDEX vorschlag_belege_nachricht ON vorschlag_belege(nachricht_id);

    -- Zusammenführung: quelle ist in ziel aufgegangen. abbild (JSON) hält fest, was zum Zurücknehmen nötig ist: die
    -- Kennungen der Quelle mit ihrem Stand und das Ziel unmittelbar vorher und nachher. kennzeichen_fest: Der
    -- Betreiber hat „Nicht für Claude“ seither ausdrücklich gesetzt; dann bleibt es beim Trennen stehen.
    CREATE TABLE zusammenfuehrungen (
        id INTEGER PRIMARY KEY, ziel_id INTEGER NOT NULL REFERENCES personen(id) ON DELETE CASCADE,
        quelle_id INTEGER NOT NULL REFERENCES personen(id) ON DELETE CASCADE, am TEXT NOT NULL, wer TEXT NOT NULL,
        abbild TEXT NOT NULL, kennzeichen_fest INTEGER NOT NULL DEFAULT 0, zurueckgenommen_am TEXT NOT NULL DEFAULT '');
    CREATE INDEX zusammenfuehrungen_ziel ON zusammenfuehrungen(ziel_id);
    CREATE INDEX zusammenfuehrungen_quelle ON zusammenfuehrungen(quelle_id);

    -- Telefonnummern, die eine eingehende Nachricht in ihren letzten Zeilen nennt (die Signatur): Grundlage für den
    -- Vorschlag „die Signatur nennt eine bekannte Nummer“, gleich in welcher Reihenfolge Mail und Chat eintreffen.
    CREATE TABLE signaturen (
        wert TEXT NOT NULL, nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE,
        PRIMARY KEY (wert, nachricht_id)) WITHOUT ROWID;
    CREATE INDEX signaturen_nachricht ON signaturen(nachricht_id);

    -- „Ich warte“ von Hand: gilt für die Nachricht, die beim Markieren die letzte war; eine neuere hebt es auf.
    CREATE TABLE wartend (
        unterhaltung_id INTEGER PRIMARY KEY REFERENCES unterhaltungen(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE, am TEXT NOT NULL, wer TEXT NOT NULL);

    -- Wen Claude nicht sieht: Personen mit „Nicht für Claude“, und im Zweifel auch die, für die ein offener Vorschlag
    -- sagt, sie könnten eine solche Person sein.
    CREATE VIEW verborgene_personen AS
        SELECT id FROM personen WHERE nicht_fuer_claude = 1
        UNION SELECT v.person_a FROM vorschlaege v JOIN personen p ON p.id = v.person_b WHERE v.stand = 'offen' AND p.nicht_fuer_claude = 1
        UNION SELECT v.person_b FROM vorschlaege v JOIN personen p ON p.id = v.person_a WHERE v.stand = 'offen' AND p.nicht_fuer_claude = 1;
    """,
    # Stufe 3 (E-Mail): Gesprächsfäden. Eine Mail nennt keine Faden-Kennung, sondern die Kennungen der Mails, auf die sie
    # sich bezieht. Hier steht je Konto, zu welcher Unterhaltung eine Nachrichten-Kennung gehört: die der gespeicherten
    # Mails und die aller Mails, auf die sie verweisen (auch solcher, die noch nicht abgeholt sind).
    """
    CREATE TABLE verweise (
        konto_id INTEGER NOT NULL REFERENCES konten(id) ON DELETE CASCADE, kennung TEXT NOT NULL,
        unterhaltung_id INTEGER NOT NULL REFERENCES unterhaltungen(id) ON DELETE CASCADE,
        PRIMARY KEY (konto_id, kennung)) WITHOUT ROWID;
    CREATE INDEX verweise_unterhaltung ON verweise(unterhaltung_id);
    """,
    # Stufe 4 (LinkedIn): die eigenen Kontakte, auch ohne jede Nachricht. Sie sind keine Personen; den Abgleich macht #36.
    # profil: einheitliche Schreibweise wie in `kennungen.wert`; verbunden_am: Tag (JJJJ-MM-TT) oder leer.
    """
    CREATE TABLE linkedin_kontakte (
        konto_id INTEGER NOT NULL REFERENCES konten(id) ON DELETE CASCADE, profil TEXT NOT NULL, name TEXT NOT NULL,
        verbunden_am TEXT NOT NULL, PRIMARY KEY (konto_id, profil)) WITHOUT ROWID;
    """,
    # Stufe 5 (Abgleich mit LinkedIn, #36): Gespeichert werden nur Entscheidungen, Treffer werden beim Lesen berechnet.
    # linkedin_abgelehnt: „Nein“ zu einem Kontakt ohne eigene Person (hat er eine, gilt das Paar als verworfen).
    """
    ALTER TABLE linkedin_kontakte ADD COLUMN namensschluessel TEXT NOT NULL DEFAULT '';
    UPDATE linkedin_kontakte SET namensschluessel = namensschluessel(name);
    CREATE INDEX linkedin_kontakte_schluessel ON linkedin_kontakte(namensschluessel);
    CREATE TABLE linkedin_abgelehnt (
        person_id INTEGER NOT NULL REFERENCES personen(id) ON DELETE CASCADE, profil TEXT NOT NULL,
        PRIMARY KEY (person_id, profil)) WITHOUT ROWID;
    """,
    # Stufe 6 („Wer ist das?“, #37): eine Zeile je Suche im Internet. stand: laeuft, ungeprueft, bestaetigt oder verworfen;
    # ergebnis: das geprüfte Ergebnis als JSON (leer, solange die Suche läuft oder wenn sie abgelehnt wurde).
    """
    CREATE TABLE nachschlagen (
        id INTEGER PRIMARY KEY, person_id INTEGER NOT NULL REFERENCES personen(id) ON DELETE CASCADE, am TEXT NOT NULL,
        name TEXT NOT NULL, firma TEXT NOT NULL, stand TEXT NOT NULL, ergebnis TEXT NOT NULL DEFAULT '', wer TEXT NOT NULL);
    CREATE INDEX nachschlagen_person ON nachschlagen(person_id, stand);
    """,
    # Stufe 7 (Konnektor, #51): Zugänge für Claude und das Leseprotokoll. Vom Schlüssel steht nur sein SHA-256-Hash hier.
    # Das Leseprotokoll hält je Werkzeugaufruf die Nummern des Gelieferten fest (JSON-Listen), nie Text, Betreff oder Namen.
    """
    CREATE TABLE konnektor_zugaenge (
        id INTEGER PRIMARY KEY, art TEXT NOT NULL CHECK (art IN ('schluessel', 'claude_app')), bezeichnung TEXT NOT NULL,
        schluessel_hash TEXT NOT NULL UNIQUE, angelegt TEXT NOT NULL, zuletzt TEXT, widerrufen TEXT);
    CREATE TABLE leseprotokoll (
        id INTEGER PRIMARY KEY, zugang INTEGER NOT NULL REFERENCES konnektor_zugaenge(id) ON DELETE CASCADE,
        zeit TEXT NOT NULL, werkzeug TEXT NOT NULL, unterhaltungen TEXT NOT NULL, nachrichten TEXT NOT NULL,
        personen TEXT NOT NULL, termine TEXT NOT NULL, konten TEXT NOT NULL);
    CREATE INDEX leseprotokoll_zeit ON leseprotokoll(zeit);
    CREATE INDEX leseprotokoll_zugang ON leseprotokoll(zugang);
    """,
    # Stufe 8 (Anmeldung mit Passkey, #56): Geheimnisse (Code, Sitzung, Aufgabe) stehen nie im Klartext hier, nur ihr
    # Prüfwert (SHA-256). Zeiten wie überall als JJJJ-MM-TTThh:mm:ssZ; entzogen und beendet sind leer, solange es gilt.
    """
    CREATE TABLE passkeys (
        id INTEGER PRIMARY KEY, kennung TEXT NOT NULL UNIQUE, x TEXT NOT NULL, y TEXT NOT NULL, zaehler INTEGER NOT NULL,
        name TEXT NOT NULL, angelegt TEXT NOT NULL, zuletzt TEXT NOT NULL, entzogen TEXT);
    CREATE TABLE kopplungscodes (id INTEGER PRIMARY KEY, pruefwert TEXT NOT NULL, bis TEXT NOT NULL);
    CREATE TABLE aufgaben (
        id INTEGER PRIMARY KEY, wert TEXT NOT NULL UNIQUE, zweck TEXT NOT NULL CHECK (zweck IN ('anmelden', 'anlegen')),
        code_id INTEGER, name TEXT, bis TEXT NOT NULL);
    CREATE TABLE sitzungen (
        id INTEGER PRIMARY KEY, pruefwert TEXT NOT NULL UNIQUE, passkey_id INTEGER NOT NULL REFERENCES passkeys(id) ON DELETE CASCADE,
        angelegt TEXT NOT NULL, zuletzt TEXT NOT NULL, beendet TEXT);
    CREATE INDEX sitzungen_passkey ON sitzungen(passkey_id);
    """,
    # Stufe 9 (Kalender, #75): Ein an der Quelle abgesagter Termin bleibt samt Verknüpfungen gespeichert, `termine()`
    # liefert ihn nicht.
    """
    ALTER TABLE termine ADD COLUMN abgesagt INTEGER NOT NULL DEFAULT 0;
    """,
    # Stufe 10 (Anmeldung der Claude-App, #54): angemeldete Programme und Codes nach OAuth. Code, Zugangs- und
    # Erneuerungsschlüssel stehen nur als Prüfwert (SHA-256) hier. gilt_bis leer = unbefristet (Schlüssel für Claude Code);
    # client_id verbindet einen Zugang der Claude-App mit dem Programm, das ihn bekam.
    """
    CREATE TABLE oauth_programme (
        client_id TEXT PRIMARY KEY, name TEXT NOT NULL, redirect_uri TEXT NOT NULL, angelegt TEXT NOT NULL);
    CREATE TABLE oauth_codes (
        pruefwert TEXT PRIMARY KEY, client_id TEXT NOT NULL, redirect_uri TEXT NOT NULL, code_challenge TEXT NOT NULL,
        passkey_id INTEGER NOT NULL, bis TEXT NOT NULL);
    ALTER TABLE konnektor_zugaenge ADD COLUMN gilt_bis TEXT;
    ALTER TABLE konnektor_zugaenge ADD COLUMN erneuerung_hash TEXT;
    ALTER TABLE konnektor_zugaenge ADD COLUMN erneuerung_bis TEXT;
    ALTER TABLE konnektor_zugaenge ADD COLUMN client_id TEXT;
    """,
    # Stufe 11 (Überblick, #84): Der Überblick eines Tags ist eine Einordnung der Art `ueberblick` ohne Bezug (Tag in
    # `wert`); seine Aussagen stehen hier in der geschriebenen Reihenfolge (reihe), jede mit eigenen Belegen.
    # abschnitt: Überschrift, unter der die Aussage steht; leer heißt lose.
    """
    CREATE TABLE ueberblick_aussagen (
        id INTEGER PRIMARY KEY, einordnung_id INTEGER NOT NULL REFERENCES einordnungen(id) ON DELETE CASCADE,
        reihe INTEGER NOT NULL, abschnitt TEXT NOT NULL DEFAULT '', text TEXT NOT NULL);
    CREATE INDEX ueberblick_aussagen_einordnung ON ueberblick_aussagen(einordnung_id, reihe);
    CREATE TABLE ueberblick_belege (
        aussage_id INTEGER NOT NULL REFERENCES ueberblick_aussagen(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE,
        PRIMARY KEY (aussage_id, nachricht_id)) WITHOUT ROWID;
    CREATE INDEX ueberblick_belege_nachricht ON ueberblick_belege(nachricht_id);
    """,
    # Stufe 12 (Herkunft von Terminen, #19): Woher ein Teilnehmer stammt. `kalender`: aus den Daten des Kalenders (der
    # Abruf ersetzt diese); `einladung`: aus einer Einladungs-Mail mit derselben Termin-Kennung (bleibt beim Abruf).
    """
    ALTER TABLE teilnehmer ADD COLUMN quelle TEXT NOT NULL DEFAULT 'kalender';
    """,
    # Stufe 13 (Wartezeiten, #81): „Wartet auf dich“ von Hand abgehakt. Gilt für die Nachricht, die beim Abhaken die
    # letzte war; die nächste eingehende Nachricht hebt es auf (wie bei `wartend`).
    """
    CREATE TABLE erledigt (
        unterhaltung_id INTEGER PRIMARY KEY REFERENCES unterhaltungen(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE, am TEXT NOT NULL, wer TEXT NOT NULL);
    """,
    # Stufe 14 („Persönlich“, #83): Absender, die der Betreiber dauerhaft als persönlich festgelegt hat. Sie hängen an der
    # Kennung, nicht an einer Nachricht; darum gelten sie rückwirkend, für neue Nachrichten und nach erneutem Einlesen.
    """
    CREATE TABLE persoenliche_absender (
        kennung_id INTEGER PRIMARY KEY REFERENCES kennungen(id) ON DELETE CASCADE, am TEXT NOT NULL, wer TEXT NOT NULL);
    """,
    # Stufe 15 (Anmeldung robuster, #109): Über welchen Weg eine Aufgabe entstand (`web` Seite der Web-App, `oauth`
    # Bestätigungsseite der Claude-App). Jeder Weg hat seine eigene Obergrenze; bestehende Aufgaben gelten als `web`.
    """
    ALTER TABLE aufgaben ADD COLUMN weg TEXT NOT NULL DEFAULT 'web' CHECK (weg IN ('web', 'oauth'));
    CREATE INDEX aufgaben_weg ON aufgaben(weg, zweck);
    """,
    # Stufe 16 (Ausgangs-Protokoll, #117): Jede Sendung, bevor sie losgeht. Ohne Fremdschlüssel und mit Werten statt
    # Verweisen, damit das Löschen von Konto, Person oder Unterhaltung den Eintrag nicht mitreißt. Die Trigger verhindern
    # jedes Löschen; ändern lassen sich nur Ergebnis, Fehlertext und Message-ID, und nur solange das Ergebnis „offen“ ist.
    """
    CREATE TABLE ausgang (
        id INTEGER PRIMARY KEY, einmal_schluessel TEXT NOT NULL UNIQUE, zeit TEXT NOT NULL, konto TEXT NOT NULL,
        an_name TEXT NOT NULL DEFAULT '', an_adresse TEXT NOT NULL, betreff TEXT NOT NULL DEFAULT '', herkunft TEXT NOT NULL,
        geaendert INTEGER NOT NULL, geraet TEXT NOT NULL, pruefwert TEXT NOT NULL, message_id TEXT NOT NULL DEFAULT '',
        unterhaltung INTEGER, nachricht INTEGER, fehlertext TEXT NOT NULL DEFAULT '',
        ergebnis TEXT NOT NULL DEFAULT 'offen' CHECK (ergebnis IN ('offen', 'gesendet', 'abgelehnt', 'teilweise', 'fehler')));
    CREATE TRIGGER ausgang_nie_loeschen BEFORE DELETE ON ausgang BEGIN SELECT RAISE(ABORT, 'ausgang_unveraenderlich'); END;
    -- REPLACE löscht bei einem Konflikt still die alte Zeile, ohne dass der DELETE-Trigger feuert; darum bricht ein
    -- Einfügen mit schon vergebener Nummer oder schon vergebenem Einmal-Schlüssel hier ab.
    CREATE TRIGGER ausgang_nie_ersetzen BEFORE INSERT ON ausgang
    WHEN EXISTS (SELECT 1 FROM ausgang WHERE id = NEW.id OR einmal_schluessel = NEW.einmal_schluessel)
    BEGIN SELECT RAISE(ABORT, 'ausgang_unveraenderlich'); END;
    CREATE TRIGGER ausgang_nur_ergebnis BEFORE UPDATE ON ausgang
    WHEN OLD.ergebnis != 'offen' OR NEW.id IS NOT OLD.id OR NEW.einmal_schluessel IS NOT OLD.einmal_schluessel
        OR NEW.zeit IS NOT OLD.zeit OR NEW.konto IS NOT OLD.konto OR NEW.an_name IS NOT OLD.an_name
        OR NEW.an_adresse IS NOT OLD.an_adresse OR NEW.betreff IS NOT OLD.betreff OR NEW.herkunft IS NOT OLD.herkunft
        OR NEW.geaendert IS NOT OLD.geaendert OR NEW.geraet IS NOT OLD.geraet OR NEW.pruefwert IS NOT OLD.pruefwert
        OR NEW.unterhaltung IS NOT OLD.unterhaltung OR NEW.nachricht IS NOT OLD.nachricht
    BEGIN SELECT RAISE(ABORT, 'ausgang_unveraenderlich'); END;
    """,
    # Stufe 17 (Zusage der Teilnehmer, #111): Wie ein Teilnehmer auf den Termin geantwortet hat, laut Kalender. NULL heißt
    # unbekannt (der Kalender nennt nichts, oder die Zeile stammt aus einer Einladungs-Mail); der nächste Abruf füllt sie.
    """
    ALTER TABLE teilnehmer ADD COLUMN zusage TEXT CHECK (zusage IS NULL OR zusage IN ('zugesagt', 'abgesagt', 'vielleicht', 'offen'));
    """,
    # Stufe 18 (Senden über die Schnittstelle, #124): Ob die Kopie einer Sendung im Ordner „Gesendet“ liegt, getrennt vom
    # Ergebnis des Sendens. `ablage`: offen, abgelegt, fehler (Grund in `ablage_text`) oder keine. Der Trigger erlaubt
    # die Ergebnisfelder nur, solange das Ergebnis „offen“ ist, die Ablagefelder nur, solange die Ablage „offen“ ist und
    # das Ergebnis nicht mehr (zugleich mit dem Ergebnis also erlaubt); alles Übrige bleibt unveränderlich. Frühere
    # Einträge wurden nie abgelegt: `keine`.
    """
    ALTER TABLE ausgang ADD COLUMN ablage TEXT NOT NULL DEFAULT 'offen' CHECK (ablage IN ('offen', 'abgelegt', 'fehler', 'keine'));
    ALTER TABLE ausgang ADD COLUMN ablage_text TEXT NOT NULL DEFAULT '';
    DROP TRIGGER ausgang_nur_ergebnis;
    UPDATE ausgang SET ablage = 'keine';
    CREATE TRIGGER ausgang_nur_ergebnis BEFORE UPDATE ON ausgang
    WHEN (OLD.ergebnis != 'offen' AND (NEW.ergebnis IS NOT OLD.ergebnis OR NEW.fehlertext IS NOT OLD.fehlertext
                                       OR NEW.message_id IS NOT OLD.message_id))
        OR ((OLD.ablage != 'offen' OR NEW.ergebnis = 'offen') AND (NEW.ablage IS NOT OLD.ablage OR NEW.ablage_text IS NOT OLD.ablage_text))
        OR NEW.id IS NOT OLD.id OR NEW.einmal_schluessel IS NOT OLD.einmal_schluessel
        OR NEW.zeit IS NOT OLD.zeit OR NEW.konto IS NOT OLD.konto OR NEW.an_name IS NOT OLD.an_name
        OR NEW.an_adresse IS NOT OLD.an_adresse OR NEW.betreff IS NOT OLD.betreff OR NEW.herkunft IS NOT OLD.herkunft
        OR NEW.geaendert IS NOT OLD.geaendert OR NEW.geraet IS NOT OLD.geraet OR NEW.pruefwert IS NOT OLD.pruefwert
        OR NEW.unterhaltung IS NOT OLD.unterhaltung OR NEW.nachricht IS NOT OLD.nachricht
    BEGIN SELECT RAISE(ABORT, 'ausgang_unveraenderlich'); END;
    """,
    # Stufe 19 (Härtung der Senden-Schnittstelle, #143): Ablage und Ergebnis müssen zusammenpassen. Was nicht gesendet
    # wurde (abgelehnt, teilweise, fehler), steht nie als abgelegt oder mit Ablagefehler im Protokoll, sondern auf `keine`.
    """
    DROP TRIGGER ausgang_nur_ergebnis;
    CREATE TRIGGER ausgang_nur_ergebnis BEFORE UPDATE ON ausgang
    WHEN (NEW.ergebnis IN ('abgelehnt', 'teilweise', 'fehler') AND NEW.ablage != 'keine')
        OR (OLD.ergebnis != 'offen' AND (NEW.ergebnis IS NOT OLD.ergebnis OR NEW.fehlertext IS NOT OLD.fehlertext
                                       OR NEW.message_id IS NOT OLD.message_id))
        OR ((OLD.ablage != 'offen' OR NEW.ergebnis = 'offen') AND (NEW.ablage IS NOT OLD.ablage OR NEW.ablage_text IS NOT OLD.ablage_text))
        OR NEW.id IS NOT OLD.id OR NEW.einmal_schluessel IS NOT OLD.einmal_schluessel
        OR NEW.zeit IS NOT OLD.zeit OR NEW.konto IS NOT OLD.konto OR NEW.an_name IS NOT OLD.an_name
        OR NEW.an_adresse IS NOT OLD.an_adresse OR NEW.betreff IS NOT OLD.betreff OR NEW.herkunft IS NOT OLD.herkunft
        OR NEW.geaendert IS NOT OLD.geaendert OR NEW.geraet IS NOT OLD.geraet OR NEW.pruefwert IS NOT OLD.pruefwert
        OR NEW.unterhaltung IS NOT OLD.unterhaltung OR NEW.nachricht IS NOT OLD.nachricht
    BEGIN SELECT RAISE(ABORT, 'ausgang_unveraenderlich'); END;
    """,
    # Stufe 20 (Stilprofil, #118): je Person (leer: allgemein) und Merkmal eine Zeile, aus allen gesendeten Mails (Sicht
    # des Betreibers). wert, mails, zuletzt: ermittelt; aenderung, geaendert: vom Betreiber geändert. Herkunft:
    # `geaendert`, wenn eine Änderung da ist, sonst `ermittelt`. Was Claude sieht, rechnet `stil` beim Lesen, damit es
    # jeder Änderung von „Nicht für Claude“ sofort folgt.
    """
    CREATE TABLE stilprofile (
        id INTEGER PRIMARY KEY, person_id INTEGER REFERENCES personen(id) ON DELETE CASCADE,
        merkmal TEXT NOT NULL, wert TEXT, mails INTEGER NOT NULL DEFAULT 0,
        zuletzt TEXT, aenderung TEXT, geaendert TEXT);
    CREATE UNIQUE INDEX stilprofile_eins ON stilprofile(coalesce(person_id, 0), merkmal);
    """,
    # Stufe 21 (alter Erneuerungsschlüssel, #110): Der zuletzt ersetzte Erneuerungsschlüssel (nur als Prüfwert) und der
    # Zeitpunkt dieser Erneuerung. `erneuert` wird beim ersten Gebrauch des neuen Zugangsschlüssels geleert; nur solange
    # es gesetzt ist, darf der alte Schlüssel kurz nach der Erneuerung noch einmal vorgelegt werden.
    """
    ALTER TABLE konnektor_zugaenge ADD COLUMN vorher_hash TEXT;
    ALTER TABLE konnektor_zugaenge ADD COLUMN erneuert TEXT;
    """,
    # Stufe 22 (Web-Push, #26): das VAPID-Schlüsselpaar des Dienstes (eine Zeile, privater Teil als base64url) und die
    # Abos der Geräte; je Passkey höchstens eines, jeder Endpunkt nur einmal. Wird ein Gerät entzogen, fallen seine Abos weg.
    """
    CREATE TABLE push_schluessel (id INTEGER PRIMARY KEY CHECK (id = 1), privat TEXT NOT NULL, angelegt TEXT NOT NULL);
    CREATE TABLE push_abos (
        id INTEGER PRIMARY KEY, passkey_id INTEGER NOT NULL UNIQUE REFERENCES passkeys(id) ON DELETE CASCADE,
        endpoint TEXT NOT NULL UNIQUE, p256dh TEXT NOT NULL, auth TEXT NOT NULL, angelegt TEXT NOT NULL);
    CREATE TRIGGER push_abos_entzug AFTER UPDATE OF entzogen ON passkeys WHEN NEW.entzogen IS NOT NULL
    BEGIN DELETE FROM push_abos WHERE passkey_id = NEW.id; END;
    """,
    # Stufe 23 (Sicherheitsmeldungen, #177): gehäufte Fehlanmeldungen (Schlüssel: Kurzwert der Herkunft, nie die Adresse)
    # und neue Zugänge der Claude-App (Schlüssel: Zugangsnummer). Je Anlass und Schlüssel höchstens eine offene Meldung.
    """
    CREATE TABLE sicherheitsmeldungen (
        id INTEGER PRIMARY KEY, anlass TEXT NOT NULL CHECK (anlass IN ('fehlanmeldungen', 'neuer_zugang')),
        schluessel TEXT NOT NULL, anzahl INTEGER NOT NULL, angelegt TEXT NOT NULL, zuletzt TEXT NOT NULL, quittiert TEXT);
    CREATE UNIQUE INDEX sicherheitsmeldungen_offen ON sicherheitsmeldungen(anlass, schluessel) WHERE quittiert IS NULL;
    """,
    # Stufe 24 (Entwürfe, #119): ein Entwurf unter der beantworteten Mail. herkunft: betreiber oder claude; annahmen,
    # belege und funde als JSON; zustand: offen, verworfen, gesendet; geaendert = 1: vor dem Senden geändert. Es gibt
    # bewusst keine Spalten für Empfänger, Kopie, Konto, Betreff oder Anhang: Empfänger ist immer der Absender der
    # beantworteten Mail. Je Mail und Herkunft ein offener Entwurf; veraltet: Nachricht mit id > bis_nachricht (beim Anlegen).
    """
    CREATE TABLE entwuerfe (
        id INTEGER PRIMARY KEY, unterhaltung_id INTEGER NOT NULL REFERENCES unterhaltungen(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE,
        herkunft TEXT NOT NULL CHECK (herkunft IN ('betreiber', 'claude')), text TEXT NOT NULL,
        annahmen TEXT NOT NULL DEFAULT '[]', belege TEXT NOT NULL DEFAULT '[]', zeit TEXT NOT NULL, bis_nachricht INTEGER NOT NULL DEFAULT 0,
        zustand TEXT NOT NULL DEFAULT 'offen' CHECK (zustand IN ('offen', 'verworfen', 'gesendet')),
        geaendert INTEGER NOT NULL DEFAULT 0, funde TEXT NOT NULL DEFAULT '[]', ausgang_id INTEGER REFERENCES ausgang(id));
    CREATE UNIQUE INDEX entwuerfe_ein_offener ON entwuerfe(nachricht_id, herkunft) WHERE zustand = 'offen';
    CREATE INDEX entwuerfe_tag ON entwuerfe(herkunft, zeit);
    """,
    # Stufe 25 (Protokoll der Handgriffe, #192): je Handgriff im Eingang ein Eintrag mit Zeit, Art, Absender, Konto, Kanal,
    # Betreff-Muster (regeln.betreff_muster, nie der Betreff selbst, nie Nachrichtentext) und ob geantwortet wurde.
    # wirkung = 1: der Handgriff hat etwas geändert, das die Rücknahme wieder aufhebt. Zurückgenommen wird nur markiert
    # (zurueck), nie gelöscht; verschwinden Unterhaltung, Kennung oder Konto, bleibt der Eintrag mit leerem Verweis.
    """
    CREATE TABLE handgriffe (
        id INTEGER PRIMARY KEY, zeit TEXT NOT NULL,
        art TEXT NOT NULL CHECK (art IN ('erledigt', 'spaeter', 'nicht_persoenlich', 'doch_persoenlich', 'wichtig', 'original_antworten', 'stimmt_nicht')),
        unterhaltung_id INTEGER REFERENCES unterhaltungen(id) ON DELETE SET NULL,
        absender_id INTEGER REFERENCES kennungen(id) ON DELETE SET NULL,
        konto_id INTEGER REFERENCES konten(id) ON DELETE SET NULL, kanal TEXT NOT NULL DEFAULT '',
        betreff_muster TEXT NOT NULL DEFAULT '', geantwortet INTEGER NOT NULL DEFAULT 0,
        wirkung INTEGER NOT NULL DEFAULT 0, zurueck TEXT);
    CREATE INDEX handgriffe_zeit ON handgriffe(zeit, id);
    CREATE INDEX handgriffe_unterhaltung ON handgriffe(unterhaltung_id);
    CREATE INDEX handgriffe_absender ON handgriffe(absender_id);
    """,
    # Stufe 26 (Später mit Wiedervorlage, #206): ein Später trägt, bis wann die Unterhaltung zurückgestellt ist (bis, UTC),
    # und ob sie nur zurückkommen soll, wenn keine Antwort kommt (ohne_antwort). Bei anderen Arten leer bzw. 0.
    """
    ALTER TABLE handgriffe ADD COLUMN bis TEXT;
    ALTER TABLE handgriffe ADD COLUMN ohne_antwort INTEGER NOT NULL DEFAULT 0;
    """,
    # Stufe 27 (Setup „Antworten“, #182): Einstellungen der App, die der Betreiber in der Oberfläche setzt (Schlüssel, Wert
    # als Text, Zeit der letzten Änderung). Fehlt ein Schlüssel, gilt die Vorgabe der lesenden Methode.
    """
    CREATE TABLE app_einstellungen (schluessel TEXT PRIMARY KEY, wert TEXT NOT NULL, geaendert TEXT NOT NULL);
    """,
    # Stufe 28 (Angaben zur Person im Termin, #76): Schreibzustand je Termin eines Kalender-Kontos (Kennung und folge
    # wie in `termine`): Adresse und ETag an der Quelle, Prüfwert des geschriebenen Abschnitts, Zeit, letzter Fehler.
    # Ohne Fremdschlüssel auf `termine`, damit der Zustand einen an der Quelle entfernten Termin überdauert.
    """
    CREATE TABLE schreibzustaende (
        konto_id INTEGER NOT NULL REFERENCES konten(id) ON DELETE CASCADE, kennung TEXT NOT NULL, folge TEXT NOT NULL,
        adresse TEXT NOT NULL DEFAULT '', etag TEXT NOT NULL DEFAULT '', pruefwert TEXT NOT NULL DEFAULT '',
        zeit TEXT NOT NULL, fehler TEXT NOT NULL DEFAULT '', PRIMARY KEY (konto_id, kennung, folge));
    """,
    # Stufe 29 (Mitteilungen, #27): „Sofort melden“ an der Person. NULL heißt aus (Vorgabe: niemand); sonst die höchste
    # Nachrichtennummer beim Einschalten, damit nur Nachrichten melden, die danach kommen.
    """
    ALTER TABLE personen ADD COLUMN sofort_melden INTEGER;
    """,
    # Stufe 30 (Absender-Regel „Immer für diesen Absender“, #245): entsteht nur durch ausdrückliche Wahl des Betreibers, mit
    # dem begründenden „Nicht persönlich“ als Beleg (handgriff_id). Aufgehoben wird nur markiert (aufgehoben), nie gelöscht;
    # hebt ein „Doch persönlich“ sie auf, steht dessen Handgriff in aufgehoben_durch. Nie Nachrichtentext.
    """
    CREATE TABLE absender_regeln (
        id INTEGER PRIMARY KEY, kennung_id INTEGER NOT NULL REFERENCES kennungen(id) ON DELETE CASCADE,
        ziel TEXT NOT NULL DEFAULT 'rundschreiben' CHECK (ziel IN ('rundschreiben')), zeit TEXT NOT NULL,
        handgriff_id INTEGER REFERENCES handgriffe(id) ON DELETE SET NULL, aufgehoben TEXT,
        aufgehoben_durch INTEGER REFERENCES handgriffe(id) ON DELETE SET NULL);
    CREATE INDEX absender_regeln_kennung ON absender_regeln(kennung_id, aufgehoben);
    """,
    # Stufe 31 (Regelarten „Domain“ und „Betreff-Muster“, #269): absender_regeln trägt zusätzlich art und muster; kennung_id ist
    # nur bei art 'absender' gesetzt, muster nur sonst. Die Tabelle wird neu gebaut (SQLite kann die NOT-NULL-Bedingung nicht
    # lösen); die bestehenden Zeilen bleiben unverändert.
    """
    CREATE TABLE absender_regeln_neu (
        id INTEGER PRIMARY KEY, art TEXT NOT NULL DEFAULT 'absender' CHECK (art IN ('absender', 'domain', 'betreff')),
        kennung_id INTEGER REFERENCES kennungen(id) ON DELETE CASCADE, muster TEXT,
        ziel TEXT NOT NULL DEFAULT 'rundschreiben' CHECK (ziel IN ('rundschreiben')), zeit TEXT NOT NULL,
        handgriff_id INTEGER REFERENCES handgriffe(id) ON DELETE SET NULL, aufgehoben TEXT,
        aufgehoben_durch INTEGER REFERENCES handgriffe(id) ON DELETE SET NULL,
        CHECK ((art = 'absender' AND kennung_id IS NOT NULL AND muster IS NULL)
            OR (art != 'absender' AND kennung_id IS NULL AND muster IS NOT NULL)));
    INSERT INTO absender_regeln_neu (id, kennung_id, ziel, zeit, handgriff_id, aufgehoben, aufgehoben_durch)
        SELECT id, kennung_id, ziel, zeit, handgriff_id, aufgehoben, aufgehoben_durch FROM absender_regeln;
    DROP TABLE absender_regeln;
    ALTER TABLE absender_regeln_neu RENAME TO absender_regeln;
    CREATE INDEX absender_regeln_kennung ON absender_regeln(kennung_id, aufgehoben);
    """,
    # Stufe 32 (Vorschläge für Regeln, #270): Muster-Vorschläge von den Regeln (Nulllinie) oder von Claude; wirksam wird erst die
    # Regel, die der Betreiber beim Übernehmen anlegt (regel_id). Belege sind Nachrichten, nie Text; ein Nein bleibt (abgelehnt).
    """
    CREATE TABLE regel_vorschlaege (
        id INTEGER PRIMARY KEY, art TEXT NOT NULL CHECK (art IN ('domain', 'betreff')), muster TEXT NOT NULL,
        herkunft TEXT NOT NULL CHECK (herkunft IN ('regeln', 'claude')),
        zustand TEXT NOT NULL DEFAULT 'wartend' CHECK (zustand IN ('wartend', 'uebernommen', 'abgelehnt')),
        zeit TEXT NOT NULL, entschieden TEXT, regel_id INTEGER REFERENCES absender_regeln(id) ON DELETE SET NULL);
    CREATE TABLE regel_vorschlag_belege (
        vorschlag_id INTEGER NOT NULL REFERENCES regel_vorschlaege(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE, PRIMARY KEY (vorschlag_id, nachricht_id));
    """,
    # Stufe 33 (Messung der Vorschläge, #271): je Lauf eine Zeile, die neueste gilt. Zwei Spalten, die Regeln (Nulllinie) und Claude:
    # wie viele Korrekturen entfallen wären und wie viele Unterhaltungen fälschlich weggeräumt worden wären; claude_besser ist der
    # Schalter, ob Vorschläge von Claude erscheinen. Gespeichert sind nur Zahlen und die Muster von Claude, nie Nachrichtentext.
    """
    CREATE TABLE vorschlag_messungen (
        id INTEGER PRIMARY KEY, zeit TEXT NOT NULL, tage INTEGER NOT NULL, korrekturen INTEGER NOT NULL,
        regeln_entfallen INTEGER NOT NULL, regeln_falsch INTEGER NOT NULL, claude_entfallen INTEGER NOT NULL, claude_falsch INTEGER NOT NULL,
        claude_besser INTEGER NOT NULL CHECK (claude_besser IN (0, 1)), claude_muster TEXT NOT NULL DEFAULT '[]');
    """,
    # Stufe 34 (Automatische Antwort zählt nicht als Antwort, #286): Die Einstufung „automatisch“ (Einstufung wie AC-17 in
    # docs/specs/feature/email.md) bleibt an der Nachricht. Schon gespeicherte Nachrichten stehen auf 0: Ihre Kopfzeilen
    # liegen nicht mehr vor.
    """
    ALTER TABLE nachrichten ADD COLUMN automatisch INTEGER NOT NULL DEFAULT 0;
    """,
    # Stufe 35 (Claude beim Eingang, Bewertung im Dienst, #291): je Unterhaltung höchstens eine geltende Bewertung von Claude
    # (Kurzfassung, Einschätzung, Kernpunkte, bei Antworten auf den Betreiber die Bewertung der Antwort), frühere bleiben als
    # Fassung (stand ersetzt). kernpunkte und antwort sind JSON; bis_nachricht ist die neueste Nachricht, die die Bewertung
    # kannte. Belege sind Nachrichten dieser Unterhaltung, nie Text.
    """
    CREATE TABLE bewertungen (
        id INTEGER PRIMARY KEY, unterhaltung_id INTEGER NOT NULL REFERENCES unterhaltungen(id) ON DELETE CASCADE,
        kurzfassung TEXT NOT NULL, einschaetzung TEXT NOT NULL, wichtig INTEGER NOT NULL CHECK (wichtig IN (0, 1)),
        grund TEXT NOT NULL, kernpunkte TEXT NOT NULL DEFAULT '[]', antwort TEXT, bis_nachricht INTEGER NOT NULL,
        stand TEXT NOT NULL DEFAULT 'gilt' CHECK (stand IN ('gilt', 'ersetzt', 'verworfen')), wer TEXT NOT NULL, am TEXT NOT NULL);
    CREATE INDEX bewertungen_unterhaltung ON bewertungen(unterhaltung_id, stand);
    CREATE TABLE bewertung_belege (
        bewertung_id INTEGER NOT NULL REFERENCES bewertungen(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE,
        PRIMARY KEY (bewertung_id, nachricht_id)) WITHOUT ROWID;
    CREATE INDEX bewertung_belege_nachricht ON bewertung_belege(nachricht_id);
    """,
    # Stufe 36 (Claude beim Eingang, Eingangslauf, #292): Was der Eingangslauf über misslungene Versuche merkt, damit er mit
    # wachsendem Abstand wiederholt (nie für immer: nach BEWERTUNG_RUECKBLICK_TAGE fällt die Unterhaltung heraus). Die Warteschlange selbst ist abgeleitet (neue
    # eingehende Nachricht nach bis_nachricht der geltenden Bewertung), sie braucht keine Tabelle. nachricht ist die höchste
    # eingehende Nachricht beim letzten Versuch: Kommt eine neue, beginnt die Zählung von vorn. Nie Inhalte.
    """
    CREATE TABLE bewertung_versuche (
        unterhaltung_id INTEGER PRIMARY KEY REFERENCES unterhaltungen(id) ON DELETE CASCADE,
        nachricht INTEGER NOT NULL, versuche INTEGER NOT NULL, letzter TEXT NOT NULL, naechster TEXT NOT NULL);
    """,
    # Stufe 37 (Bestand der automatischen Antworten, #301): Stufe 34 ließ alle schon gespeicherten Nachrichten auf 0, ihre
    # Kopfzeilen liegen nicht mehr vor. Eingehende Nachrichten mit dem Vorsatz einer automatischen Antwort im Betreff
    # (`regeln.automatischer_betreff`) werden nachträglich eingestuft; was nur an Kopfzeilen erkennbar wäre, bleibt 0.
    """
    UPDATE nachrichten SET automatisch = 1 WHERE richtung = 'eingehend' AND automatisch = 0 AND automatischer_betreff(betreff);
    """,
    # Stufe 38 (Wissensschicht 1/6, Extrakte und Vorgänge, #306 von #295; ADR 0005): Vorgänge (Themen über mehrere Unterhaltungen)
    # mit den Nachrichten, auf die sich ihre Anlage stützt (Verweise, nie Text), und je Nachricht höchstens ein geltender
    # Extrakt von Claude (ein bis zwei Sätze, Person und Vorgang), frühere bleiben als Fassung (stand ersetzt). Ein neuer
    # Vorgang braucht zwei verschiedene Belege oder einen Anlass (Regel im Speicher, nicht hier).
    """
    CREATE TABLE vorgaenge (
        id INTEGER PRIMARY KEY, name TEXT NOT NULL, stand TEXT NOT NULL DEFAULT 'offen' CHECK (stand IN ('offen', 'erledigt')),
        anlass TEXT NOT NULL DEFAULT '', wer TEXT NOT NULL, erstellt TEXT NOT NULL);
    CREATE TABLE vorgang_belege (
        vorgang_id INTEGER NOT NULL REFERENCES vorgaenge(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE,
        PRIMARY KEY (vorgang_id, nachricht_id)) WITHOUT ROWID;
    CREATE INDEX vorgang_belege_nachricht ON vorgang_belege(nachricht_id);
    CREATE TABLE extrakte (
        id INTEGER PRIMARY KEY, nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE, text TEXT NOT NULL,
        person_id INTEGER REFERENCES personen(id) ON DELETE SET NULL, vorgang_id INTEGER REFERENCES vorgaenge(id) ON DELETE SET NULL,
        stand TEXT NOT NULL DEFAULT 'gilt' CHECK (stand IN ('gilt', 'ersetzt', 'verworfen')), wer TEXT NOT NULL, am TEXT NOT NULL);
    CREATE INDEX extrakte_nachricht ON extrakte(nachricht_id, stand);
    CREATE INDEX extrakte_vorgang ON extrakte(vorgang_id, stand);
    CREATE INDEX extrakte_person ON extrakte(person_id, stand);
    """,
    # Stufe 39 (Wissensschicht 2/6, Akten, #307 von #295; ADR 0005): je Person und je Vorgang höchstens eine geltende Akte
    # (Markdown); jede Fassung nennt ihre Belege (Verweise auf Nachrichten, nie Text), frühere Fassungen bleiben (stand ersetzt).
    """
    CREATE TABLE akten (
        id INTEGER PRIMARY KEY, art TEXT NOT NULL CHECK (art IN ('person', 'vorgang')),
        person_id INTEGER REFERENCES personen(id) ON DELETE CASCADE, vorgang_id INTEGER REFERENCES vorgaenge(id) ON DELETE CASCADE,
        fassung INTEGER NOT NULL, text TEXT NOT NULL, stand TEXT NOT NULL DEFAULT 'gilt' CHECK (stand IN ('gilt', 'ersetzt')),
        wer TEXT NOT NULL, am TEXT NOT NULL,
        CHECK ((art = 'person' AND person_id IS NOT NULL AND vorgang_id IS NULL) OR (art = 'vorgang' AND vorgang_id IS NOT NULL AND person_id IS NULL)));
    CREATE UNIQUE INDEX akten_gilt_person ON akten(person_id) WHERE stand = 'gilt' AND person_id IS NOT NULL;
    CREATE UNIQUE INDEX akten_gilt_vorgang ON akten(vorgang_id) WHERE stand = 'gilt' AND vorgang_id IS NOT NULL;
    CREATE INDEX akten_person ON akten(person_id, fassung);
    CREATE INDEX akten_vorgang ON akten(vorgang_id, fassung);
    CREATE TABLE akte_belege (
        akte_id INTEGER NOT NULL REFERENCES akten(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE,
        PRIMARY KEY (akte_id, nachricht_id)) WITHOUT ROWID;
    CREATE INDEX akte_belege_nachricht ON akte_belege(nachricht_id);
    """,
    # Stufe 40 (Akten bei Zusammenführung, #315 von #295; ADR 0005): Akten, die neu zu schreiben sind, weil eine Person in einer anderen
    # aufging und die geltende Akte nicht alle Belege kennt. Die Vormerkung gilt, solange ihre Fassung die geltende ist; das Neuschreiben
    # (`akte_schreiben`) erledigt sie von selbst. grund: `zusammenfuehrung`, `zuordnung_zurueck` (#615).
    """
    CREATE TABLE akten_neuschreiben (
        akte_id INTEGER PRIMARY KEY REFERENCES akten(id) ON DELETE CASCADE, grund TEXT NOT NULL, am TEXT NOT NULL);
    """,
    # Stufe 41 (Wissensschicht 3/6, #308): Wird eine Nachricht gelöscht (etwa die einer abgewählten Gruppe nach der Frist), fällt
    # ihre Verweiszeile weg, und die Akte sähe wieder unbeanstandet aus. Darum merkt sich die Akte das (`neu` = 1): Für Claude
    # unsichtbar, zum Neuschreiben vorgemerkt; die nächste Fassung beginnt mit 0.
    """
    ALTER TABLE akten ADD COLUMN neu INTEGER NOT NULL DEFAULT 0;
    CREATE TRIGGER akte_beleg_geloescht BEFORE DELETE ON nachrichten
    BEGIN
        UPDATE akten SET neu = 1 WHERE stand = 'gilt' AND id IN (SELECT akte_id FROM akte_belege WHERE nachricht_id = OLD.id);
    END;
    """,
    # Stufe 42 (Wissensschicht 4/6, #309): Die Bewertung bekommt das optionale Feld `hinweis` („Gut zu wissen“, Entwurf A aus #293):
    # ein Satz, den Claude aus Akten und früheren Nachrichten beisteuert; ohne Hinweis NULL (die Seite blendet ihn dann aus).
    """
    ALTER TABLE bewertungen ADD COLUMN hinweis TEXT;
    """,
    # Stufe 43 (#321): Dasselbe wie Stufe 41 für Vorgänge. Fällt ein Beleg weg, sähe der Vorgang für Claude wieder unbeanstandet aus,
    # auch wenn er sich auf Ausgenommenes stützte; darum merkt er sich das (`neu` = 1) und bleibt für Claude unsichtbar. Der Betreiber
    # sieht ihn weiter; der Name ist für Claude wieder frei (`vorgang_anlegen` beginnt neu).
    """
    ALTER TABLE vorgaenge ADD COLUMN neu INTEGER NOT NULL DEFAULT 0;
    CREATE TRIGGER vorgang_beleg_geloescht BEFORE DELETE ON nachrichten
    BEGIN
        UPDATE vorgaenge SET neu = 1 WHERE id IN (SELECT vorgang_id FROM vorgang_belege WHERE nachricht_id = OLD.id);
    END;
    """,
    # Stufe 44 (Antworten bewerten, Entwurf vorab, #294 von #287): Die Bewertung darf zwei Angaben mehr tragen: `spaeter_bis` (Tag, bis
    # zu dem Claude „Später“ vorschlägt, etwa zwei Werktage nach der Rückkehr eines Abwesenden) und `vertretung` ({name, text}: Entwurf
    # an die genannte Vertretung, nur zum Kopieren, nie zum Senden).
    """
    ALTER TABLE bewertungen ADD COLUMN spaeter_bis TEXT;
    ALTER TABLE bewertungen ADD COLUMN vertretung TEXT;
    """,
    # Stufe 45 (Seite Vorgänge, #333 von #296): Lesemarke je Vorgang = Zeitpunkt, an dem der Betreiber ihn zuletzt geöffnet hat.
    # Sie liegt nur hier, nie an den Quellen; „neu“ zählt eingehende Nachrichten danach.
    """
    ALTER TABLE vorgaenge ADD COLUMN gelesen TEXT;
    """,
    # Stufe 46 (Vorgänge pflegen, #335 von #296; ADR 0005): `aufgegangen_in` = dieser Vorgang wurde in einen anderen gelegt (die Zeile
    # bleibt, nichts wird gelöscht). `vorgang_merknamen` sind frühere Namen, unter denen Claude nichts Neues anlegt. `vorgang_vorschlaege`
    # sind Claudes Vorschläge, zwei Vorgänge zusammenzulegen (vorgang_a ist die kleinere Nummer); entscheiden kann nur der Betreiber.
    """
    ALTER TABLE vorgaenge ADD COLUMN aufgegangen_in INTEGER REFERENCES vorgaenge(id) ON DELETE CASCADE;
    CREATE TABLE vorgang_merknamen (
        vorgang_id INTEGER NOT NULL REFERENCES vorgaenge(id) ON DELETE CASCADE, name TEXT NOT NULL,
        PRIMARY KEY (vorgang_id, name)) WITHOUT ROWID;
    CREATE TABLE vorgang_vorschlaege (
        id INTEGER PRIMARY KEY, vorgang_a INTEGER NOT NULL REFERENCES vorgaenge(id) ON DELETE CASCADE,
        vorgang_b INTEGER NOT NULL REFERENCES vorgaenge(id) ON DELETE CASCADE, text TEXT NOT NULL,
        stand TEXT NOT NULL DEFAULT 'offen' CHECK (stand IN ('offen', 'getrennt', 'zusammengelegt')), wer TEXT NOT NULL, am TEXT NOT NULL,
        UNIQUE (vorgang_a, vorgang_b));
    CREATE TABLE vorgang_vorschlag_belege (
        vorschlag_id INTEGER NOT NULL REFERENCES vorgang_vorschlaege(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE,
        PRIMARY KEY (vorschlag_id, nachricht_id)) WITHOUT ROWID;
    """,
    # Stufe 47 (#353): Hinweise des Betreibers an Claude zu einer Person. `geaendert`: welche Texte Claude daraufhin schrieb.
    """
    CREATE TABLE person_hinweise (
        id INTEGER PRIMARY KEY, person_id INTEGER NOT NULL REFERENCES personen(id) ON DELETE CASCADE, text TEXT NOT NULL,
        stand TEXT NOT NULL DEFAULT 'offen' CHECK (stand IN ('offen', 'erledigt', 'nicht_eingearbeitet')),
        geaendert TEXT NOT NULL DEFAULT '[]', am TEXT NOT NULL, versuche INTEGER NOT NULL DEFAULT 0, naechster TEXT NOT NULL DEFAULT '');
    CREATE INDEX person_hinweise_person ON person_hinweise(person_id);
    """,
    # Stufe 48 (#361, ADR 0004 Grundsatz 9): Warum der Dienst zwei Personen zusammengeführt hat. grund: nennt (eine nennt Adresse,
    # Profil oder Nummer der anderen), firma (gleiche Firmenadresse mit dem Namen), zusatzadresse (dasselbe Postfach); ohne Zeile
    # hat der Betreiber entschieden. Die Belege sind Nachrichten, nie Text. Eigene Tabellen, damit die Stufe wiederholbar ist.
    """
    CREATE TABLE IF NOT EXISTS zusammenfuehrung_gruende (
        zusammenfuehrung_id INTEGER PRIMARY KEY REFERENCES zusammenfuehrungen(id) ON DELETE CASCADE, grund TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS zusammenfuehrung_belege (
        zusammenfuehrung_id INTEGER NOT NULL REFERENCES zusammenfuehrungen(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE,
        PRIMARY KEY (zusammenfuehrung_id, nachricht_id)) WITHOUT ROWID;
    """,
    # Stufe 49 (Akte: Vorschlag von Claude, #336 von #296): Hat der Betreiber die Akte geändert (`akten.wer` = `ich`), überschreibt Claude sie
    # nie; was er schreiben würde, liegt als Vorschlag daneben. `verworfen` hält zugleich den Text einer abgelehnten Fassung („Stimmt
    # nicht“) oder eines verworfenen Vorschlags fest: Derselbe Text kommt von Claude nicht noch einmal.
    """
    CREATE TABLE akte_vorschlaege (
        id INTEGER PRIMARY KEY AUTOINCREMENT, akte_id INTEGER NOT NULL REFERENCES akten(id) ON DELETE CASCADE, text TEXT NOT NULL,
        stand TEXT NOT NULL DEFAULT 'offen' CHECK (stand IN ('offen', 'uebernommen', 'verworfen')), am TEXT NOT NULL);
    CREATE UNIQUE INDEX akte_vorschlag_offen ON akte_vorschlaege(akte_id) WHERE stand = 'offen';
    CREATE TABLE akte_vorschlag_belege (
        vorschlag_id INTEGER NOT NULL REFERENCES akte_vorschlaege(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE,
        PRIMARY KEY (vorschlag_id, nachricht_id)) WITHOUT ROWID;
    """,
    # Stufe 50 (#387, Teil 3a von #361): Claude beurteilt ein Paar. urteil: '' (nicht beurteilt) oder zweifel (stand bleibt offen);
    # bei verschieden steht der stand auf verschieden. urteil_text: Claudes Begründung. text der Zusammenführung: Claudes Grund.
    """
    ALTER TABLE vorschlaege ADD COLUMN urteil TEXT NOT NULL DEFAULT '';
    ALTER TABLE vorschlaege ADD COLUMN urteil_text TEXT NOT NULL DEFAULT '';
    ALTER TABLE zusammenfuehrung_gruende ADD COLUMN text TEXT NOT NULL DEFAULT '';
    """,
    # Stufe 51 (Bewertung über den ganzen Verlauf, #381 von #356): Welche Unterhaltungen eine Bewertung kannte. Nur was sie kannte, gilt als
    # von ihr gedeckt, und nur wenn alle noch für Claude sichtbar sind, sieht Claude sie. Ältere Bewertungen kannten ihre eigene.
    """
    CREATE TABLE bewertung_unterhaltungen (
        bewertung_id INTEGER NOT NULL REFERENCES bewertungen(id) ON DELETE CASCADE,
        unterhaltung_id INTEGER NOT NULL REFERENCES unterhaltungen(id) ON DELETE CASCADE,
        PRIMARY KEY (bewertung_id, unterhaltung_id)) WITHOUT ROWID;
    CREATE INDEX bewertung_unterhaltungen_unterhaltung ON bewertung_unterhaltungen(unterhaltung_id);
    INSERT INTO bewertung_unterhaltungen (bewertung_id, unterhaltung_id) SELECT id, unterhaltung_id FROM bewertungen;
    """,
    # Stufe 52 (#412): Welche Konten für Meets zählen (Vorgabe des Betreibers). Vorgabe 1: alle zählen, eine Instanz bleibt unverändert.
    """
    ALTER TABLE konten ADD COLUMN fuer_meets INTEGER NOT NULL DEFAULT 1;
    """,
    # Stufe 53 (Vorgänge 2, #418 von #426): Eine Nachricht gehört einem Vorgang zu (`stand` gilt) oder gehörte ihm nicht (`zurueckgenommen`:
    # der Betreiber hat „Gehört nicht dazu“ getippt; Zurückgenommenes kommt nie wieder). `grund` ist Claudes Begründung, die Belege sind
    # Nachrichten (nie Text); `wer` ist claude oder ich.
    """
    CREATE TABLE vorgang_zuordnungen (
        id INTEGER PRIMARY KEY, vorgang_id INTEGER NOT NULL REFERENCES vorgaenge(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE, grund TEXT NOT NULL DEFAULT '',
        stand TEXT NOT NULL DEFAULT 'gilt' CHECK (stand IN ('gilt', 'zurueckgenommen')), wer TEXT NOT NULL, am TEXT NOT NULL,
        UNIQUE (vorgang_id, nachricht_id));
    CREATE INDEX vorgang_zuordnungen_nachricht ON vorgang_zuordnungen(nachricht_id);
    CREATE TABLE vorgang_zuordnung_belege (
        zuordnung_id INTEGER NOT NULL REFERENCES vorgang_zuordnungen(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE,
        PRIMARY KEY (zuordnung_id, nachricht_id)) WITHOUT ROWID;
    """,
    # Stufe 54 (Vorgänge 7, #423 von #426; ADR 0005): „Vereinbart“ und „Offen“ am Vorgang. Ein Punkt ist eine Reihe von Fassungen (`reihe` =
    # Nummer der ersten); höchstens eine gilt. Stand: gilt, ersetzt (durch eine spätere), verworfen („Stimmt nicht“: der Text kommt von
    # Claude nicht noch einmal) oder beendet (Claude hat den Punkt mit Beleg abgeschlossen). frist: Tag JJJJ-MM-TT oder NULL; wer: claude oder ich.
    """
    CREATE TABLE vorgang_punkte (
        id INTEGER PRIMARY KEY, vorgang_id INTEGER NOT NULL REFERENCES vorgaenge(id) ON DELETE CASCADE, reihe INTEGER NOT NULL,
        fassung INTEGER NOT NULL, art TEXT NOT NULL CHECK (art IN ('vereinbart', 'offen')), text TEXT NOT NULL, frist TEXT,
        stand TEXT NOT NULL DEFAULT 'gilt' CHECK (stand IN ('gilt', 'ersetzt', 'verworfen', 'beendet')), wer TEXT NOT NULL, am TEXT NOT NULL,
        UNIQUE (reihe, fassung));
    CREATE UNIQUE INDEX vorgang_punkt_gilt ON vorgang_punkte(reihe) WHERE stand = 'gilt';
    CREATE INDEX vorgang_punkte_vorgang ON vorgang_punkte(vorgang_id, stand);
    CREATE TABLE vorgang_punkt_belege (
        punkt_id INTEGER NOT NULL REFERENCES vorgang_punkte(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE,
        PRIMARY KEY (punkt_id, nachricht_id)) WITHOUT ROWID;
    CREATE INDEX vorgang_punkt_belege_nachricht ON vorgang_punkt_belege(nachricht_id);
    """,
    # Stufe 55 (Vorgänge 3, #419 von #426): Zustand je Vorgang. Eine Zeile je Vorgang, wenn Claude (mit Belegen) oder der Betreiber ihn gewählt
    # hat; ohne Zeile gilt die feste Regel (letzte zählende Nachricht vom Betreiber → andere sind dran). `bis` = zugesagt bis (andere) oder
    # ruht bis (ruht). Dazu die Frage „Erledigt?“, die Claude stellt und der Betreiber beantwortet; Claude setzt nie selbst „erledigt“.
    """
    CREATE TABLE vorgang_zustaende (
        vorgang_id INTEGER PRIMARY KEY REFERENCES vorgaenge(id) ON DELETE CASCADE,
        zustand TEXT NOT NULL CHECK (zustand IN ('du', 'andere', 'ruht', 'erledigt')), seit TEXT NOT NULL, bis TEXT,
        grund TEXT NOT NULL DEFAULT '', wer TEXT NOT NULL CHECK (wer IN ('claude', 'ich')), am TEXT NOT NULL);
    CREATE TABLE vorgang_zustand_belege (
        vorgang_id INTEGER NOT NULL REFERENCES vorgaenge(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE,
        PRIMARY KEY (vorgang_id, nachricht_id)) WITHOUT ROWID;
    CREATE TABLE vorgang_erledigt_fragen (
        id INTEGER PRIMARY KEY, vorgang_id INTEGER NOT NULL REFERENCES vorgaenge(id) ON DELETE CASCADE, grund TEXT NOT NULL,
        stand TEXT NOT NULL DEFAULT 'offen' CHECK (stand IN ('offen', 'ja', 'noch_offen')), am TEXT NOT NULL, entschieden TEXT);
    CREATE UNIQUE INDEX vorgang_erledigt_fragen_offen ON vorgang_erledigt_fragen(vorgang_id) WHERE stand = 'offen';
    CREATE TABLE vorgang_erledigt_frage_belege (
        frage_id INTEGER NOT NULL REFERENCES vorgang_erledigt_fragen(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE,
        PRIMARY KEY (frage_id, nachricht_id)) WITHOUT ROWID;
    """,
    # 56 (#467): Die von der Regel „firma“ zusammengeführten Personen werden einmal nachgeprüft: Der Eingangslauf macht die Zusammenführung
    # rückgängig und legt das Paar Claude vor (bestehendes Abwägen, #388).
    """
    CREATE TABLE IF NOT EXISTS zusammenfuehrung_nachpruefung (
        zusammenfuehrung_id INTEGER PRIMARY KEY REFERENCES zusammenfuehrungen(id) ON DELETE CASCADE,
        person_a INTEGER NOT NULL, person_b INTEGER NOT NULL,
        stand TEXT NOT NULL DEFAULT 'offen' CHECK (stand IN ('offen', 'geoeffnet', 'nicht_pruefbar')));
    INSERT OR IGNORE INTO zusammenfuehrung_nachpruefung (zusammenfuehrung_id, person_a, person_b)
        SELECT m.id, MIN(m.ziel_id, m.quelle_id), MAX(m.ziel_id, m.quelle_id) FROM zusammenfuehrungen m
        WHERE m.wer = 'dienst' AND m.zurueckgenommen_am = ''
          AND EXISTS (SELECT 1 FROM zusammenfuehrung_gruende g WHERE g.zusammenfuehrung_id = m.id AND g.grund = 'firma');
    """,
    # Stufe 57 (Fahrtenschreiber der Web-App, #444 von #436): Was die Seite auf dem Gerät über ihre Anfragen und Verbindungswechsel
    # mitgeschrieben hat, nur Technik (inbox/geraeteprotokoll.py): `geraet` ist eine zufällige Kennung des Browsers (nie eine Person),
    # `s` die Nummer der Zeile auf dem Gerät (dieselbe Zeile zweimal geschickt ergibt eine), `t` die Zeit dort in Millisekunden,
    # `empfangen` die Zeit des Dienstes. Die Zeilen fallen nach 7 Tagen weg.
    """
    CREATE TABLE geraeteprotokoll (
        id INTEGER PRIMARY KEY, geraet TEXT NOT NULL, s INTEGER NOT NULL, t INTEGER NOT NULL, art TEXT NOT NULL,
        daten TEXT NOT NULL, empfangen TEXT NOT NULL, UNIQUE (geraet, s));
    CREATE INDEX geraeteprotokoll_empfangen ON geraeteprotokoll(empfangen);
    """,
    # Stufe 58 (Vorgänge 6, #422 von #426): „Noch warten“ beim Nachfassen. Eine Zeile je Vorgang: ab diesem Tag (`ab`) ist Nachfassen wieder
    # fällig; sie gilt, bis eine zählende Nachricht nach `am` kommt (dann beginnt die Wartezeit neu).
    """
    CREATE TABLE IF NOT EXISTS vorgang_nachfassen (
        vorgang_id INTEGER PRIMARY KEY REFERENCES vorgaenge(id) ON DELETE CASCADE, ab TEXT NOT NULL, am TEXT NOT NULL);
    """,
    # Stufe 59 (#404): Was die Quelle über eine Gruppe weiß, auch ohne Nachrichten, damit der Betreiber entscheiden kann (JSON):
    # mitglieder [{art, wert, name}] ohne mich, personen (Zahl samt mir), zuletzt (letzte Aktivität). Bewusst nicht in `beteiligte`:
    # Eine unentschiedene Gruppe erzeugt so keine Personen, keine Kontakt-Geschichte und keine Vorschläge.
    """
    ALTER TABLE unterhaltungen ADD COLUMN gruppe_angaben TEXT NOT NULL DEFAULT '{}';
    """,
    # Stufe 60 (#534): Du oder Sie je Person aus den eigenen Nachrichten (ermittelt, ohne die Einstellung auf der Seite der
    # Person), damit Geduzte mit dem Vornamen erscheinen. `ansprache_neu`: muss neu ermittelt werden; die Auslöser setzen es,
    # wenn sich etwas ändert, worauf es sich stützt, und `_ansprache_nachziehen` rechnet es am Ende jeder Änderung.
    """
    ALTER TABLE personen ADD COLUMN ansprache TEXT;
    ALTER TABLE personen ADD COLUMN ansprache_neu INTEGER NOT NULL DEFAULT 1;
    CREATE INDEX personen_ansprache_neu ON personen(ansprache_neu) WHERE ansprache_neu = 1;
    CREATE TRIGGER ansprache_kennung AFTER UPDATE OF person_id, stand ON kennungen BEGIN
        UPDATE personen SET ansprache_neu = 1 WHERE id IN (OLD.person_id, NEW.person_id); END;
    CREATE TRIGGER ansprache_beteiligt AFTER INSERT ON beteiligte BEGIN
        UPDATE personen SET ansprache_neu = 1 WHERE id = (SELECT person_id FROM kennungen WHERE id = NEW.kennung_id); END;
    CREATE TRIGGER ansprache_empfaenger AFTER INSERT ON empfaenger BEGIN
        UPDATE personen SET ansprache_neu = 1 WHERE id = (SELECT person_id FROM kennungen WHERE id = NEW.kennung_id); END;
    CREATE TRIGGER ansprache_gesendet AFTER INSERT ON nachrichten WHEN NEW.richtung = 'ausgehend' BEGIN
        UPDATE personen SET ansprache_neu = 1 WHERE id IN (SELECT kn.person_id FROM beteiligte b JOIN kennungen kn ON kn.id = b.kennung_id
            WHERE b.unterhaltung_id = NEW.unterhaltung_id); END;
    CREATE TRIGGER ansprache_geaendert AFTER UPDATE OF richtung, text ON nachrichten BEGIN
        UPDATE personen SET ansprache_neu = 1 WHERE id IN (SELECT kn.person_id FROM beteiligte b JOIN kennungen kn ON kn.id = b.kennung_id
            WHERE b.unterhaltung_id = NEW.unterhaltung_id); END;
    CREATE TRIGGER ansprache_geloescht AFTER DELETE ON nachrichten WHEN OLD.richtung = 'ausgehend' BEGIN
        UPDATE personen SET ansprache_neu = 1 WHERE id IN (SELECT kn.person_id FROM beteiligte b JOIN kennungen kn ON kn.id = b.kennung_id
            WHERE b.unterhaltung_id = OLD.unterhaltung_id); END;
    CREATE TRIGGER ansprache_verschoben AFTER UPDATE OF zeit, unterhaltung_id ON nachrichten WHEN NEW.richtung = 'ausgehend' BEGIN
        UPDATE personen SET ansprache_neu = 1 WHERE id IN (SELECT kn.person_id FROM beteiligte b JOIN kennungen kn ON kn.id = b.kennung_id
            WHERE b.unterhaltung_id IN (OLD.unterhaltung_id, NEW.unterhaltung_id)); END;
    CREATE TRIGGER ansprache_art AFTER UPDATE OF art ON unterhaltungen BEGIN
        UPDATE personen SET ansprache_neu = 1 WHERE id IN (SELECT kn.person_id FROM beteiligte b JOIN kennungen kn ON kn.id = b.kennung_id
            WHERE b.unterhaltung_id = NEW.id); END;
    CREATE TRIGGER ansprache_nicht_beteiligt AFTER DELETE ON beteiligte BEGIN
        UPDATE personen SET ansprache_neu = 1 WHERE id = (SELECT person_id FROM kennungen WHERE id = OLD.kennung_id); END;
    CREATE TRIGGER ansprache_kein_empfaenger AFTER DELETE ON empfaenger BEGIN
        UPDATE personen SET ansprache_neu = 1 WHERE id = (SELECT person_id FROM kennungen WHERE id = OLD.kennung_id); END;
    CREATE TRIGGER ansprache_name AFTER UPDATE OF name ON personen BEGIN
        UPDATE personen SET ansprache_neu = 1 WHERE id = NEW.id; END;
    """,
    # Stufe 61 (#597, Umbau Design Schritt 8b): der Satz von Claude je Beleg einer Akte-Fassung („Sie sagt den Termin zu.“). Gehört zu genau
    # einer Nachricht der Fassung; NULL bei Fassungen vor dieser Stufe (die Seite zeigt dann nichts).
    """
    ALTER TABLE akte_belege ADD COLUMN satz TEXT;
    """,
    # Stufe 62 (#591, Umbau Design): Lesemarke je Unterhaltung = Zeitpunkt, an dem der Betreiber sie zuletzt geöffnet hat. Sie liegt nur hier,
    # nie an den Quellen; der grüne Punkt am Datum steht, solange eine eingehende Nachricht danach kam.
    """
    ALTER TABLE unterhaltungen ADD COLUMN gelesen TEXT;
    """,
    # Stufe 63 (#616): Was der Betreiber aus einem Vorgang genommen hat, mit dem Stand davor für „Rückgängig“ (`vorher`, JSON). `art` eine:
    # „Gehört nicht dazu“ für `nachricht_id`; ab_hier: diese und jede spätere Nachricht der Unterhaltung (ab `ab_zeit`), auch künftige.
    # Zurückgenommen (`zurueck_am`) gilt die Zeile nicht mehr.
    """
    CREATE TABLE vorgang_herausnahmen (
        id INTEGER PRIMARY KEY, vorgang_id INTEGER NOT NULL REFERENCES vorgaenge(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE,
        unterhaltung_id INTEGER NOT NULL REFERENCES unterhaltungen(id) ON DELETE CASCADE, ab_zeit TEXT NOT NULL,
        art TEXT NOT NULL CHECK (art IN ('eine', 'ab_hier')), vorher TEXT NOT NULL, wer TEXT NOT NULL, am TEXT NOT NULL,
        zurueck_am TEXT NOT NULL DEFAULT '');
    CREATE INDEX vorgang_herausnahmen_vorgang ON vorgang_herausnahmen(vorgang_id, zurueck_am);
    """,
    # Stufe 64 (#653, Firmen von #639): Eine Firma mit Bezug (beteiligt, dienstleister, kunde, sonstiges), ihren Adressen (Domains, je Domain höchstens eine
    # Firma) und den Personen mit Rolle (eine Person kann zu mehreren Firmen gehören). `firma_aenderungen` ist das Protokoll jeder Handlung mit dem Stand
    # davor und danach (JSON) für „Rückgängig“; es hängt bewusst nicht an der Firma, denn das Zurücknehmen von „Angelegt“ löscht die Firma.
    """
    CREATE TABLE firmen (
        id INTEGER PRIMARY KEY, name TEXT NOT NULL,
        bezug TEXT NOT NULL CHECK (bezug IN ('beteiligt', 'dienstleister', 'kunde', 'sonstiges')),
        wer TEXT NOT NULL, erstellt TEXT NOT NULL, geaendert TEXT NOT NULL);
    CREATE TABLE firma_adressen (
        domain TEXT PRIMARY KEY, firma_id INTEGER NOT NULL REFERENCES firmen(id) ON DELETE CASCADE) WITHOUT ROWID;
    CREATE INDEX firma_adressen_firma ON firma_adressen(firma_id);
    CREATE TABLE firma_personen (
        firma_id INTEGER NOT NULL REFERENCES firmen(id) ON DELETE CASCADE,
        person_id INTEGER NOT NULL REFERENCES personen(id) ON DELETE CASCADE, rolle TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (firma_id, person_id)) WITHOUT ROWID;
    CREATE INDEX firma_personen_person ON firma_personen(person_id);
    CREATE TABLE firma_aenderungen (
        id INTEGER PRIMARY KEY, firma_id INTEGER NOT NULL, art TEXT NOT NULL, vorher TEXT NOT NULL, nachher TEXT NOT NULL,
        wer TEXT NOT NULL, am TEXT NOT NULL, zurueck_am TEXT NOT NULL DEFAULT '');
    CREATE INDEX firma_aenderungen_firma ON firma_aenderungen(firma_id, zurueck_am);
    """,
    # Stufe 65 (#648): Jede Wahl des Zustands durch den Betreiber mit dem Stand davor und danach (JSON) für „Rückgängig“: `vorher` {zeile,
    # belege, stand, fragen (durch „erledigt“ mit Ja beantwortet)}, `nachher` {zeile, stand}. Zurückgenommen (`zurueck_am`) gilt sie nicht mehr.
    """
    CREATE TABLE vorgang_zustand_wahlen (
        id INTEGER PRIMARY KEY, vorgang_id INTEGER NOT NULL REFERENCES vorgaenge(id) ON DELETE CASCADE, zustand TEXT NOT NULL,
        vorher TEXT NOT NULL, nachher TEXT NOT NULL, am TEXT NOT NULL, zurueck_am TEXT NOT NULL DEFAULT '');
    CREATE INDEX vorgang_zustand_wahlen_vorgang ON vorgang_zustand_wahlen(vorgang_id);
    """,
    # Stufe 66 (#655): „Eine Firma?“ je Firmenadresse (Domain) höchstens einmal, mit Namensvorschlag (`name`) und dem Namen aus der Signatur
    # nach fester Regel (`signatur`). `stand` offen, nein (auch nach „Rückgängig“) oder angelegt (`firma_id`); `urteil` zweifel mit `text`, wenn
    # Claude unsicher ist. Die Personen ergeben sich jedes Mal neu aus der Domain, die Belege stehen fest.
    """
    CREATE TABLE firma_fragen (
        id INTEGER PRIMARY KEY, domain TEXT NOT NULL UNIQUE, name TEXT NOT NULL, signatur TEXT NOT NULL DEFAULT '',
        stand TEXT NOT NULL DEFAULT 'offen' CHECK (stand IN ('offen', 'nein', 'angelegt')), urteil TEXT NOT NULL DEFAULT '',
        text TEXT NOT NULL DEFAULT '', wer TEXT NOT NULL DEFAULT '', firma_id INTEGER, am TEXT NOT NULL, entschieden_am TEXT NOT NULL DEFAULT '');
    CREATE TABLE firma_frage_belege (
        frage_id INTEGER NOT NULL REFERENCES firma_fragen(id) ON DELETE CASCADE,
        nachricht_id INTEGER NOT NULL REFERENCES nachrichten(id) ON DELETE CASCADE, PRIMARY KEY (frage_id, nachricht_id)) WITHOUT ROWID;
    """,
    # Stufe 67 (#687): Wer eine LinkedIn-Verbindung angefragt hat. Eine Zeile je Profil des Gegenübers: `richtung` ich (ich habe angefragt)
    # oder person, `gesendet_am` Tag (JJJJ-MM-TT) oder leer, `notiz` der Text der Anfrage. LinkedIn hält Einladungen nur rund sechs
    # Monate; was hier steht, bleibt auch, wenn es dort verschwindet (nie löschen, nie überschreiben).
    """
    CREATE TABLE linkedin_einladungen (
        konto_id INTEGER NOT NULL REFERENCES konten(id) ON DELETE CASCADE, profil TEXT NOT NULL,
        richtung TEXT NOT NULL CHECK (richtung IN ('ich', 'person')), gesendet_am TEXT NOT NULL DEFAULT '', notiz TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (konto_id, profil)) WITHOUT ROWID;
    """,
    # Stufe 68 (#678): Claudes kurze Antwort auf einen Hinweis des Betreibers (was er getan hat, warum nicht, oder eine Rückfrage), damit
    # aus den Hinweisen zu einer Person ein kleiner Verlauf wird. Was Claude daraufhin schreiben will, liegt als `vorschlag` bereit (Liste
    # {art, text, belege, saetze}); erst der Betreiber übernimmt (`entscheidung` uebernommen, was dabei entstand in `uebernommen`) oder verwirft.
    """
    ALTER TABLE person_hinweise ADD COLUMN antwort TEXT NOT NULL DEFAULT '';
    ALTER TABLE person_hinweise ADD COLUMN rueckfrage INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE person_hinweise ADD COLUMN antwort_am TEXT NOT NULL DEFAULT '';
    ALTER TABLE person_hinweise ADD COLUMN vorschlag TEXT NOT NULL DEFAULT '[]';
    ALTER TABLE person_hinweise ADD COLUMN entscheidung TEXT NOT NULL DEFAULT '';
    ALTER TABLE person_hinweise ADD COLUMN uebernommen TEXT NOT NULL DEFAULT '{}';
    """,
    # Stufe 69 (#700): „Nein“ des Betreibers zu „Vom {Veranstaltung} am {Tag}?“ an einer Person; die Frage kommt dann nicht wieder.
    """
    CREATE TABLE veranstaltung_abgelehnt (
        person_id INTEGER NOT NULL REFERENCES personen(id) ON DELETE CASCADE,
        termin_id INTEGER NOT NULL REFERENCES termine(id) ON DELETE CASCADE, PRIMARY KEY (person_id, termin_id)) WITHOUT ROWID;
    """,
    # Stufe 70 (#680): Hinweise auch zu einer Firma, im selben Nummernraum wie die zu einer Person, damit Übernehmen, Verwerfen und
    # Rückgängig für beide gelten. Genau eins von `person_id` und `firma_id` ist gesetzt; die Tabelle wird neu gebaut (SQLite kann die
    # NOT-NULL-Bedingung nicht lösen), die bestehenden Zeilen bleiben unverändert. Mit der Firma geht auch ihr Verlauf.
    """
    CREATE TABLE person_hinweise_neu (
        id INTEGER PRIMARY KEY, person_id INTEGER REFERENCES personen(id) ON DELETE CASCADE,
        firma_id INTEGER REFERENCES firmen(id) ON DELETE CASCADE, text TEXT NOT NULL,
        stand TEXT NOT NULL DEFAULT 'offen' CHECK (stand IN ('offen', 'erledigt', 'nicht_eingearbeitet')),
        geaendert TEXT NOT NULL DEFAULT '[]', am TEXT NOT NULL, versuche INTEGER NOT NULL DEFAULT 0, naechster TEXT NOT NULL DEFAULT '',
        antwort TEXT NOT NULL DEFAULT '', rueckfrage INTEGER NOT NULL DEFAULT 0, antwort_am TEXT NOT NULL DEFAULT '',
        vorschlag TEXT NOT NULL DEFAULT '[]', entscheidung TEXT NOT NULL DEFAULT '', uebernommen TEXT NOT NULL DEFAULT '{}',
        CHECK ((person_id IS NULL) != (firma_id IS NULL)));
    INSERT INTO person_hinweise_neu (id, person_id, text, stand, geaendert, am, versuche, naechster, antwort, rueckfrage, antwort_am,
                                     vorschlag, entscheidung, uebernommen)
        SELECT id, person_id, text, stand, geaendert, am, versuche, naechster, antwort, rueckfrage, antwort_am, vorschlag, entscheidung,
               uebernommen FROM person_hinweise;
    DROP TABLE person_hinweise;
    ALTER TABLE person_hinweise_neu RENAME TO person_hinweise;
    CREATE INDEX person_hinweise_person ON person_hinweise(person_id);
    CREATE INDEX person_hinweise_firma ON person_hinweise(firma_id);
    """,
    # Stufe 71 (#681 Vorgang, #682 Unterhaltung): Hinweise auch zu einem Vorgang oder einer Unterhaltung, im selben Nummernraum. Genau
    # eine der vier Stellen ist gesetzt; die Tabelle wird wie in Stufe 70 neu gebaut, die bestehenden Zeilen bleiben unverändert. Mit dem
    # Vorgang bzw. der Unterhaltung geht auch ihr Verlauf.
    """
    CREATE TABLE person_hinweise_neu (
        id INTEGER PRIMARY KEY, person_id INTEGER REFERENCES personen(id) ON DELETE CASCADE,
        firma_id INTEGER REFERENCES firmen(id) ON DELETE CASCADE, vorgang_id INTEGER REFERENCES vorgaenge(id) ON DELETE CASCADE,
        unterhaltung_id INTEGER REFERENCES unterhaltungen(id) ON DELETE CASCADE, text TEXT NOT NULL,
        stand TEXT NOT NULL DEFAULT 'offen' CHECK (stand IN ('offen', 'erledigt', 'nicht_eingearbeitet')),
        geaendert TEXT NOT NULL DEFAULT '[]', am TEXT NOT NULL, versuche INTEGER NOT NULL DEFAULT 0, naechster TEXT NOT NULL DEFAULT '',
        antwort TEXT NOT NULL DEFAULT '', rueckfrage INTEGER NOT NULL DEFAULT 0, antwort_am TEXT NOT NULL DEFAULT '',
        vorschlag TEXT NOT NULL DEFAULT '[]', entscheidung TEXT NOT NULL DEFAULT '', uebernommen TEXT NOT NULL DEFAULT '{}',
        CHECK ((person_id IS NOT NULL) + (firma_id IS NOT NULL) + (vorgang_id IS NOT NULL) + (unterhaltung_id IS NOT NULL) = 1));
    INSERT INTO person_hinweise_neu (id, person_id, firma_id, text, stand, geaendert, am, versuche, naechster, antwort, rueckfrage,
                                     antwort_am, vorschlag, entscheidung, uebernommen)
        SELECT id, person_id, firma_id, text, stand, geaendert, am, versuche, naechster, antwort, rueckfrage, antwort_am, vorschlag,
               entscheidung, uebernommen FROM person_hinweise;
    DROP TABLE person_hinweise;
    ALTER TABLE person_hinweise_neu RENAME TO person_hinweise;
    CREATE INDEX person_hinweise_person ON person_hinweise(person_id);
    CREATE INDEX person_hinweise_firma ON person_hinweise(firma_id);
    CREATE INDEX person_hinweise_vorgang ON person_hinweise(vorgang_id);
    CREATE INDEX person_hinweise_unterhaltung ON person_hinweise(unterhaltung_id);
    """,
    # Stufe 72 (#736): Mail-Unterhaltungen, die nur aus eigenen Nachrichten ohne fremden Empfänger bestehen (Berichte eigener Geräte,
    # Notizen an eine andere eigene Adresse), gelten als „an mich“ und stehen nicht mehr in der Inbox. Gelöscht wird nichts; was der
    # Betreiber auf Später gelegt, als wichtig, persönlich oder wartend markiert hat, bleibt.
    """
    UPDATE unterhaltungen SET art = 'an_mich' WHERE art = 'direkt' AND anzahl > 0
      AND konto_id IN (SELECT id FROM konten WHERE kanal = 'mail')
      AND NOT EXISTS (SELECT 1 FROM nachrichten n LEFT JOIN kennungen k ON k.id = n.absender_id
                      WHERE n.unterhaltung_id = unterhaltungen.id AND n.richtung != 'ausgehend' AND coalesce(k.eigen, 0) = 0)
      AND NOT EXISTS (SELECT 1 FROM nachrichten n JOIN empfaenger e ON e.nachricht_id = n.id JOIN kennungen k ON k.id = e.kennung_id
                      WHERE n.unterhaltung_id = unterhaltungen.id AND k.eigen = 0)
      AND NOT EXISTS (SELECT 1 FROM handgriffe h WHERE h.unterhaltung_id = unterhaltungen.id AND h.zurueck IS NULL
                      AND h.art IN ('spaeter', 'wichtig', 'doch_persoenlich'))
      AND NOT EXISTS (SELECT 1 FROM wartend w WHERE w.unterhaltung_id = unterhaltungen.id AND w.wer = 'ich');
    """,
    # Stufe 73 (#741): Eine Firma kann in einer anderen aufgegangen sein (`aufgegangen_in`). Ihre Zeile, ihre Ansprechpartner und ihr
    # Claude-Verlauf bleiben für „Rückgängig“ stehen, sie zeigt sich aber nirgends mehr; ihre Nummer führt zur bleibenden. Bewusst ohne
    # CASCADE: Eine bleibende Firma lässt sich nicht löschen, solange eine andere in ihr steckt.
    """
    ALTER TABLE firmen ADD COLUMN aufgegangen_in INTEGER REFERENCES firmen(id);
    CREATE INDEX firmen_aufgegangen ON firmen(aufgegangen_in);
    """,
    # Stufe 74 (#316): Der Eingangslauf gibt nach einer Obergrenze auf. `vergeblich` zählt die Versuche, in denen Claude gelesen, aber nichts
    # abgelegt hat, `grund` ist der des letzten Versuchs (fester Code, nie Inhalte), `verlauf` die Unterhaltungen, für die er galt (JSON). Die Tabelle hält nur Merker und entsteht neu: Was
    # bisher hing, bekommt damit einen frischen Versuch.
    """
    DROP TABLE IF EXISTS bewertung_versuche;
    CREATE TABLE bewertung_versuche (
        unterhaltung_id INTEGER PRIMARY KEY REFERENCES unterhaltungen(id) ON DELETE CASCADE,
        nachricht INTEGER NOT NULL, verlauf TEXT NOT NULL DEFAULT '', versuche INTEGER NOT NULL, vergeblich INTEGER NOT NULL DEFAULT 0, grund TEXT NOT NULL DEFAULT '',
        letzter TEXT NOT NULL, naechster TEXT NOT NULL);
    """,
    # Stufe 75 (#770): „Wer ist das?“ zu einem LinkedIn-Kontakt ohne Person, je Suche eine Zeile wie in `nachschlagen`. Sie hängt am
    # Profil und wird nie verschoben: Gehört das Profil einer Person, liest `_nachgeschlagen` sie dort mit.
    """
    CREATE TABLE linkedin_nachschlagen (
        id INTEGER PRIMARY KEY, profil TEXT NOT NULL, am TEXT NOT NULL,
        name TEXT NOT NULL, firma TEXT NOT NULL, stand TEXT NOT NULL, ergebnis TEXT NOT NULL DEFAULT '', wer TEXT NOT NULL);
    CREATE INDEX linkedin_nachschlagen_profil ON linkedin_nachschlagen(profil, stand);
    """,
    # Stufe 76 (#777): Namen früher Vergessener aus den Hinweisen an Claude, so wie `_hinweise_ohne` es seither beim Vergessen tut. Nur
    # was eindeutig ist: Die Nummer gibt es nicht mehr; oder wer sie trägt, entstand erst nach dem Hinweis (nicht erst nach Claudes
    # Antwort: auch während des Laufs wird vergessen) und hieß laut Verlauf nie so, wie dort steht; oder der Eintrag einer übernommenen
    # Umbenennung fehlt im Verlauf der Person, denn der geht nur mit ihr.
    """
    CREATE TEMP TABLE hinweis_umbenannt_weg AS
        SELECT h.id AS hinweis, e.key AS stelle, json_extract(e.value, '$[0]') AS nummer FROM person_hinweise h JOIN json_each(h.uebernommen, '$.namen') e
        WHERE NOT EXISTS (SELECT 1 FROM verlauf v WHERE v.gegenstand = 'person' AND v.gegenstand_id = json_extract(e.value, '$[0]') AND v.art = 'umbenannt'
                          AND json_extract(v.angaben, '$.alt') = json_extract(e.value, '$[1]') AND json_extract(v.angaben, '$.neu') = json_extract(e.value, '$[2]'));
    CREATE TEMP TABLE hinweis_weg AS
        WITH stellen AS (
            SELECT h.id AS hinweis, e.key AS stelle, h.am AS bis, json_extract(e.value, '$.art') AS art,
                   coalesce(json_extract(e.value, '$.alt'), json_extract(e.value, '$.text')) AS name,
                   json_extract(e.value, iif(json_extract(e.value, '$.art') = 'zusammenfuehren', '$.andere', '$.person')) AS nummer
            FROM person_hinweise h JOIN json_each(h.vorschlag) e
            WHERE json_extract(e.value, '$.art') IN ('person', 'rolle', 'loesen', 'person_name', 'zusammenfuehren'))
        SELECT s.hinweis, s.stelle, s.nummer FROM stellen s LEFT JOIN personen p ON p.id = s.nummer
        WHERE p.id IS NULL OR EXISTS (SELECT 1 FROM hinweis_umbenannt_weg w WHERE w.hinweis = s.hinweis AND w.nummer = s.nummer)
           OR p.erstellt > s.bis AND NOT EXISTS (
                SELECT 1 FROM (SELECT p.name AS n UNION ALL SELECT json_extract(v.angaben, '$.alt') FROM verlauf v
                               WHERE v.gegenstand = 'person' AND v.gegenstand_id = p.id AND v.art = 'umbenannt')
                WHERE n = s.name OR s.art IN ('person', 'rolle') AND substr(s.name, 1, length(n) + 3) = n || ' · ');
    UPDATE person_hinweise SET vorschlag = (
        SELECT json_group_array(json(CASE
            WHEN NOT EXISTS (SELECT 1 FROM hinweis_weg WHERE hinweis = person_hinweise.id AND stelle = e.key) THEN e.value
            WHEN json_extract(e.value, '$.art') = 'zusammenfuehren' THEN json_set(e.value, '$.text', '', '$.belege', json('[]'), '$.andere', NULL)
            ELSE json_object('art', json_extract(e.value, '$.art'), 'person', NULL, 'text', '') END))
        FROM (SELECT key, value FROM json_each(person_hinweise.vorschlag) ORDER BY key) e)
      WHERE id IN (SELECT hinweis FROM hinweis_weg);
    UPDATE person_hinweise SET uebernommen = json_set(uebernommen, '$.namen', json((
        SELECT json_group_array(json(iif(EXISTS (SELECT 1 FROM hinweis_umbenannt_weg WHERE hinweis = person_hinweise.id AND stelle = e.key), '[null,"",""]', e.value)))
        FROM (SELECT key, value FROM json_each(person_hinweise.uebernommen, '$.namen') ORDER BY key) e)))
      WHERE id IN (SELECT hinweis FROM hinweis_umbenannt_weg);
    UPDATE person_hinweise SET uebernommen = json_set(uebernommen, '$.paare', json((
        SELECT json_group_array(json(e.value)) FROM json_each(person_hinweise.uebernommen, '$.paare') e
        WHERE NOT EXISTS (SELECT 1 FROM hinweis_weg WHERE hinweis = person_hinweise.id AND nummer IN (json_extract(e.value, '$[0]'), json_extract(e.value, '$[1]'))))))
      WHERE id IN (SELECT hinweis FROM hinweis_weg) AND json_type(uebernommen, '$.paare') IS NOT NULL;
    DROP TABLE hinweis_weg;
    DROP TABLE hinweis_umbenannt_weg;
    """,
    # Stufe 77 (#784): Nummern werden nicht mehr neu vergeben. `nummern` hält je Tabelle aus `NUMMERN_EINMALIG` die höchste, die eine gelöschte
    # Zeile trug; `Speicher._nummer_neu` zählt darüber weiter. Die Tabellen selbst bleiben unberührt (AUTOINCREMENT verlangte, `personen` und
    # alles, was mit ON DELETE CASCADE daran hängt, neu zu bauen). Anfangs zählen auch Nummern, auf die nur noch ein Merkbuch verweist.
    """
    CREATE TABLE IF NOT EXISTS nummern (tabelle TEXT PRIMARY KEY, hoechste INTEGER NOT NULL) WITHOUT ROWID;
    INSERT OR IGNORE INTO nummern (tabelle, hoechste)
        SELECT 'personen', coalesce(max(n), 0) FROM (
            SELECT gegenstand_id AS n FROM verlauf WHERE gegenstand IN ('person', 'vergessen')
            UNION ALL SELECT e.value FROM verlauf v, json_each(v.angaben) e WHERE v.gegenstand = 'person' AND e.key IN ('mit', 'neu') AND e.type = 'integer'
            UNION ALL SELECT json_extract(e.value, '$.id') FROM verlauf v, json_each(v.angaben, '$.zeilen.personen') e WHERE v.gegenstand = 'kennung'
            UNION ALL SELECT json_extract(vorher, '$.person') FROM firma_aenderungen
            UNION ALL SELECT json_extract(nachher, '$.person') FROM firma_aenderungen
            UNION ALL SELECT json_extract(e.value, '$[0]') FROM firma_aenderungen a, json_each(a.vorher, '$.zeilen') e
            UNION ALL SELECT json_extract(e.value, '$[0]') FROM firma_aenderungen a, json_each(a.vorher, '$.personen') e
            UNION ALL SELECT json_extract(e.value, '$.person') FROM person_hinweise h, json_each(h.vorschlag) e
            UNION ALL SELECT json_extract(e.value, '$.andere') FROM person_hinweise h, json_each(h.vorschlag) e
            UNION ALL SELECT max(json_extract(e.value, '$[0]'), json_extract(e.value, '$[1]')) FROM person_hinweise h, json_each(h.uebernommen, '$.paare') e)
        UNION ALL SELECT 'zusammenfuehrungen', coalesce(max(n), 0) FROM (
            SELECT json_extract(angaben, '$.zusammenfuehrung') AS n FROM verlauf WHERE gegenstand = 'person'
            UNION ALL SELECT json_extract(uebernommen, '$.seit_namen[1]') FROM person_hinweise
            UNION ALL SELECT e.value FROM person_hinweise h, json_each(h.uebernommen, '$.zusammenfuehrungen') e)
        UNION ALL SELECT 'vorschlaege', coalesce(max(n), 0) FROM (
            SELECT json_extract(e.value, '$[0]') AS n FROM zusammenfuehrungen z, json_each(z.abbild, '$.vorschlaege') e
            UNION ALL SELECT json_extract(e.value, '$.id') FROM verlauf v, json_each(v.angaben, '$.zeilen.vorschlaege') e WHERE v.gegenstand = 'kennung'
            UNION ALL SELECT json_extract(uebernommen, '$.seit_namen[0]') FROM person_hinweise
            UNION ALL SELECT json_extract(f.value, '$.id') FROM person_hinweise h, json_each(h.uebernommen, '$.paare') e, json_each(e.value, '$[2]') f)
        UNION ALL SELECT 'einordnungen', coalesce(max(n), 0) FROM (
            SELECT gegenstand_id AS n FROM verlauf WHERE gegenstand = 'einordnung'
            UNION ALL SELECT CAST(e.key AS INTEGER) FROM person_hinweise h, json_each(h.uebernommen, '$.einordnungen') e
            UNION ALL SELECT json_extract(e.value, '$[0]') FROM zusammenfuehrungen z, json_each(z.abbild, '$.woher') e)
        UNION ALL SELECT 'akten', coalesce(max(n), 0) FROM (
            SELECT gegenstand_id AS n FROM verlauf WHERE gegenstand = 'akte'
            UNION ALL SELECT CAST(e.key AS INTEGER) FROM person_hinweise h, json_each(h.uebernommen, '$.akten') e)
        UNION ALL SELECT 'person_hinweise', coalesce(max(e.value), 0) FROM zusammenfuehrungen z, json_each(z.abbild, '$.hinweise') e
        UNION ALL SELECT 'firma_aenderungen', coalesce(max(e.value), 0) FROM person_hinweise h, json_each(h.uebernommen, '$.firma') e
        UNION ALL SELECT 'nachschlagen', 0
        UNION ALL SELECT 'linkedin_nachschlagen', 0;
    CREATE TRIGGER IF NOT EXISTS personen_nummer AFTER DELETE ON personen BEGIN
        UPDATE nummern SET hoechste = old.id WHERE tabelle = 'personen' AND hoechste < old.id; END;
    CREATE TRIGGER IF NOT EXISTS zusammenfuehrungen_nummer AFTER DELETE ON zusammenfuehrungen BEGIN
        UPDATE nummern SET hoechste = old.id WHERE tabelle = 'zusammenfuehrungen' AND hoechste < old.id; END;
    CREATE TRIGGER IF NOT EXISTS vorschlaege_nummer AFTER DELETE ON vorschlaege BEGIN
        UPDATE nummern SET hoechste = old.id WHERE tabelle = 'vorschlaege' AND hoechste < old.id; END;
    CREATE TRIGGER IF NOT EXISTS einordnungen_nummer AFTER DELETE ON einordnungen BEGIN
        UPDATE nummern SET hoechste = old.id WHERE tabelle = 'einordnungen' AND hoechste < old.id; END;
    CREATE TRIGGER IF NOT EXISTS akten_nummer AFTER DELETE ON akten BEGIN
        UPDATE nummern SET hoechste = old.id WHERE tabelle = 'akten' AND hoechste < old.id; END;
    CREATE TRIGGER IF NOT EXISTS person_hinweise_nummer AFTER DELETE ON person_hinweise BEGIN
        UPDATE nummern SET hoechste = old.id WHERE tabelle = 'person_hinweise' AND hoechste < old.id; END;
    CREATE TRIGGER IF NOT EXISTS firma_aenderungen_nummer AFTER DELETE ON firma_aenderungen BEGIN
        UPDATE nummern SET hoechste = old.id WHERE tabelle = 'firma_aenderungen' AND hoechste < old.id; END;
    CREATE TRIGGER IF NOT EXISTS nachschlagen_nummer AFTER DELETE ON nachschlagen BEGIN
        UPDATE nummern SET hoechste = old.id WHERE tabelle = 'nachschlagen' AND hoechste < old.id; END;
    CREATE TRIGGER IF NOT EXISTS linkedin_nachschlagen_nummer AFTER DELETE ON linkedin_nachschlagen BEGIN
        UPDATE nummern SET hoechste = old.id WHERE tabelle = 'linkedin_nachschlagen' AND hoechste < old.id; END;
    """,
    # Stufe 78 (Hinweis an Terminen mit Abwesenden, #330 von #287): `abwesend_bis` = letzter Tag einer Abwesenheit laut automatischer Antwort.
    """
    ALTER TABLE bewertungen ADD COLUMN abwesend_bis TEXT;
    """,
)
# Tabellen, deren Nummern sich Merkbücher (Verlauf, Protokoll der Firmen, Abbilder, Hinweise) ohne Fremdschlüssel merken und deren Zeilen mit
# einer Person gehen können (#784). Jedes Einfügen nennt die Nummer aus `Speicher._nummer_neu`, sonst vergäbe SQLite eine gelöschte neu.
NUMMERN_EINMALIG = ("personen", "zusammenfuehrungen", "vorschlaege", "einordnungen", "akten", "person_hinweise", "firma_aenderungen",
                    "nachschlagen", "linkedin_nachschlagen")  # die letzten beiden merkt sich die laufende Suche
# Arten eines Vorschlags zu einem Hinweis, die jemand anderen nennen als die Person des Hinweises, und wo dessen Nummer steht (#777).
_HINWEIS_PERSON = {"person": "person", "rolle": "person", "loesen": "person", "person_name": "person", "zusammenfuehren": "andere"}
VERANSTALTUNG_TAGE = 3  # so viele Tage nach einer Veranstaltung zählen neue LinkedIn-Verbindungen zu ihr (#700)
VERANSTALTUNG_UMFELD = 30  # Tage davor und danach, aus denen die übliche Zahl neuer Verbindungen kommt
VERANSTALTUNG_MINDESTENS = 5  # so viele Verbindungen braucht eine Häufung mindestens, und das Dreifache des Üblichen
FIRMA_FRAGE_WARTEN = timedelta(days=1)  # so lange hat Claude Zeit, dann sieht der Betreiber die Frage auch ohne Urteil (#655)
FIRMA_ANGELEGT_TAGE = 14  # so lange steht eine von Claude angelegte Firma unter „Firma angelegt“
FIRMA_BEZUEGE = ("beteiligt", "dienstleister", "kunde", "sonstiges")  # Bezug einer Firma zum Betreiber (#653)
_DOMAIN = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}")
ANSPRACHE_NACHRICHTEN = 20  # so viele eigene Nachrichten an eine Person zählen für Du oder Sie (die neuesten, #534)
MITTEILUNG_ANLAESSE = ("nachricht", "wichtig", "vorgang", "nachfassen", "termin", "ueberblick", "quelle")  # je ein Schalter unter Setup (#27, #523)
MITTEILUNG_FRISCH = timedelta(hours=2)  # ältere Nachrichten (nachgeholter Bestand) melden sich nicht (#523)
SPAETER_HOECHSTENS_TAGE = 366  # „Später“ höchstens ein Jahr voraus, auch über einen Schalttag (#206)
ZUSAGEN = ("zugesagt", "abgesagt", "vielleicht", "offen")  # Zusage eines Teilnehmers; None heißt unbekannt
AUSGANG_ERGEBNISSE = ("gesendet", "abgelehnt", "teilweise", "fehler")  # Endwerte; davor steht jeder Eintrag auf „offen“
AUSGANG_ABLAGEN = ("abgelegt", "fehler", "keine")  # Endwerte der Ablage in „Gesendet“; davor „offen“

_MARKE = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)~(\d{1,18})$")
VORLAEUFIG = "beeper:"  # so beginnt `original`, solange eine LinkedIn-Nachricht nur von Beeper stammt (#8)
_ROH_FELDER = {"kennung", "unterhaltung", "zeit", "von", "an", "richtung", "betreff", "text", "original", "adresse",
               "anhaenge", "termin_kennung", "verweise", "automatisch", "liste", "gesendet_fehlt",
               "antwort_an"}
VERWEISE_HOECHSTENS = 100  # so viele Verweise einer Mail zählen für den Faden (die ersten und die letzten)
MARKE_HOECHSTENS = 20_000  # Zeichen der Marke eines Kontos als JSON
_TERMIN_FELDER = {"kennung", "folge", "titel", "beginn", "ende", "ganztags", "ort", "veranstalter", "teilnehmer",
                  "abgesagt"}
_GROESSTE_ZAHL = 2 ** 63 - 1  # mehr fasst eine Spalte nicht
# Ausnahmen für Claude als Bedingung; erwartet die Namen u (unterhaltungen) und k (konten) in der Abfrage.
# Aus Gruppen bekommt Claude nur, was ausgewählt ist: Nach einer Abwahl liegen die alten Nachrichten noch 30 Tage hier.
_FUER_CLAUDE = (
    " AND k.nicht_fuer_claude = 0 AND NOT (u.art = 'gruppe' AND u.gruppe_ausgewaehlt IS NOT 1) AND NOT EXISTS (SELECT 1 FROM beteiligte b JOIN kennungen bk ON bk.id = b.kennung_id"
    " WHERE b.unterhaltung_id = u.id AND (bk.verborgen = 1 OR bk.person_id IN (SELECT id FROM verborgene_personen)))")
_FUER_CLAUDE_TERMIN = (
    " AND k.nicht_fuer_claude = 0 AND NOT EXISTS (SELECT 1 FROM kennungen tk"
    " WHERE (tk.verborgen = 1 OR tk.person_id IN (SELECT id FROM verborgene_personen)) AND (tk.id = t.veranstalter_id OR tk.id IN"
    " (SELECT kennung_id FROM teilnehmer WHERE termin_id = t.id)))")
# Meets (#93, erwartet die Namen t und k; #412: nur Konten, die für Meets zählen): nur einmalige Termine aus einem Buchungslink (#166), mit einer externen Kennung oder ganz
# (#412: Termine ganz ohne bekannte Beteiligte zählen nicht mehr, das waren vor allem eigene Erinnerungen).
_EXTERN_TERMIN = (
    " AND t.folge = '' AND k.fuer_meets = 1 AND (ist_buchung(t.titel) OR EXISTS (SELECT 1 FROM kennungen ek WHERE ist_extern(ek.art, ek.wert, ek.eigen) AND (ek.id = t.veranstalter_id"
    " OR ek.id IN (SELECT kennung_id FROM teilnehmer WHERE termin_id = t.id)))"
    ")")
# „Persönlich“ (erwartet den Namen u): direkt, eine ausgewählte Gruppe oder eine Unterhaltung (außer Gruppen), in der ein vom
# Betreiber als persönlich festgelegter Absender geschrieben hat; die Festlegung geht den Regeln der Einstufung vor.
_FESTGELEGT = (" EXISTS (SELECT 1 FROM nachrichten pn JOIN persoenliche_absender pa ON pa.kennung_id = pn.absender_id"
               " WHERE pn.unterhaltung_id = u.id)")
_PERSOENLICH = ("(u.art = 'direkt' OR (u.art = 'gruppe' AND u.gruppe_ausgewaehlt IS 1) OR (u.art != 'gruppe' AND" + _FESTGELEGT + "))")
# „Nicht persönlich“ für genau diese eine Unterhaltung (#251, erwartet den Namen u): ein geltender Handgriff, auch ohne
# festgelegten Absender. Eine Festlegung als persönlich (doch_persoenlich) geht ihm vor. Braucht die Tabelle handgriffe.
_MARKE_NP = (" EXISTS (SELECT 1 FROM handgriffe nh WHERE nh.unterhaltung_id = u.id AND nh.art = 'nicht_persoenlich'"
             " AND nh.zurueck IS NULL)")
_PERSOENLICH_MARKE = ("((u.art != 'gruppe' AND" + _FESTGELEGT + ") OR (NOT" + _MARKE_NP
                      + " AND (u.art = 'direkt' OR (u.art = 'gruppe' AND u.gruppe_ausgewaehlt IS 1))))")
_WIRKSAM = "('sicher', 'bestaetigt')"
# Ein bekannter Kontakt ist beteiligt (erwartet den Namen u): eine fremde Kennung mit Person. Er bleibt persönlich (#191).
_BEKANNT = (" EXISTS (SELECT 1 FROM beteiligte bb JOIN kennungen bk ON bk.id = bb.kennung_id WHERE bb.unterhaltung_id = u.id"
            " AND bk.eigen = 0 AND bk.person_id IS NOT NULL AND bk.stand IN " + _WIRKSAM + ")")
# Zusatzspalten für die Bereiche des Eingangs (erwartet den Namen u): persönlicher Bereich und letzte Nachricht.
_LETZTE_SPALTE = (" (SELECT n.id FROM nachrichten n WHERE n.unterhaltung_id = u.id"
                  " ORDER BY n.zeit DESC, n.id DESC LIMIT 1) AS letzte_id")
_BEREICH_SPALTEN = (", (u.art NOT IN ('automatisch', 'an_mich', 'rundschreiben') OR" + _FESTGELEGT + " OR" + _BEKANNT
                    + ") AS persoenlich_bereich, 0 AS marke_np," + _LETZTE_SPALTE)
_BEREICH_SPALTEN_MARKE = (", (" + _FESTGELEGT + " OR (NOT" + _MARKE_NP + " AND (u.art NOT IN ('automatisch', 'an_mich', 'rundschreiben') OR"
                          + _BEKANNT + "))) AS persoenlich_bereich," + _MARKE_NP + " AS marke_np," + _LETZTE_SPALTE)
# Bekannter Kontakt für Absender-Regeln (#245, erwartet den Namen u): eine fremde Kennung, deren Person der Betreiber bestätigt
# hat. Die Person, die der Dienst aus jedem Absender von selbst anlegt (stand `sicher`), zählt hier nicht, sonst ginge keine Regel.
_KONTAKT = (" EXISTS (SELECT 1 FROM beteiligte bb JOIN kennungen bk ON bk.id = bb.kennung_id WHERE bb.unterhaltung_id = u.id"
            " AND bk.eigen = 0 AND bk.person_id IS NOT NULL AND bk.stand = 'bestaetigt')")
# Absender-Regel (#245, erwartet den Namen u): In der Unterhaltung (außer Gruppen und Meldungen) hat ein Absender mit geltender
# Regel geschrieben, und weder eine Festlegung noch ein bekannter Kontakt halten sie persönlich; dann steht sie unter „Rundschreiben“.
# Muster-Regeln (Domain, Betreff-Muster, #269) greifen in einer Unterhaltung mit passender eingehender Nachricht, in der der
# Betreiber nicht geantwortet hat; Art und Muster kommen als SQL-Ausdruck (Spalte oder Platzhalter).
_OHNE_ANTWORT = " NOT EXISTS (SELECT 1 FROM nachrichten an WHERE an.unterhaltung_id = u.id AND an.richtung = 'ausgehend')"


def _muster_passt(art: str, muster: str) -> str:
    return (" EXISTS (SELECT 1 FROM nachrichten mn LEFT JOIN kennungen mk ON mk.id = mn.absender_id WHERE mn.unterhaltung_id = u.id"
            f" AND mn.richtung = 'eingehend' AND CASE {art} WHEN 'domain' THEN muster_domain(mk.art, mk.wert, {muster})"
            f" ELSE muster_betreff(mn.betreff, {muster}) END)")


_MUSTER_GILT = (" EXISTS (SELECT 1 FROM absender_regeln mr WHERE mr.aufgehoben IS NULL AND mr.art != 'absender' AND"
                + _OHNE_ANTWORT + " AND" + _muster_passt("mr.art", "mr.muster") + ")")
# Filter an eine Empfängeradresse (#717): angelegt an einer Unterhaltung aus eigenen Mails ohne Antwort (steht am Beleg, ohne
# eigene Spalte: Dort kam nie etwas von dieser Adresse). Nur solche Filter gelten auch für eigene Mails, und nur in Unterhaltungen ohne Eingehendes.
_AN_FILTER = (" SELECT ef.kennung_id FROM absender_regeln ef JOIN handgriffe eh ON eh.id = ef.handgriff_id"
              " WHERE ef.aufgehoben IS NULL AND ef.kennung_id IS NOT NULL"
              " AND EXISTS (SELECT 1 FROM nachrichten en WHERE en.unterhaltung_id = eh.unterhaltung_id)"
              " AND NOT EXISTS (SELECT 1 FROM nachrichten en WHERE en.unterhaltung_id = eh.unterhaltung_id AND en.richtung = 'eingehend'"
              " AND en.absender_id = ef.kennung_id)")
# Betreff-Anfänge einer Weiterleitung: Nur die lehnt ein solcher Filter ab, alles andere an die Adresse ist Schriftwechsel.
_WEITERLEITUNG = ("fwd:", "fw:", "wg:", "wtr:")
_ANTWORT_VORSATZ = ("re:", "aw:", "antw:")
_KEINE_WEITERLEITUNG = " AND NOT (" + " OR ".join(f"lower(ltrim(COALESCE(a.betreff, ''))) LIKE '{v}%'" for v in _WEITERLEITUNG) + ")"
_NUR_EIGENE = " NOT EXISTS (SELECT 1 FROM nachrichten ne WHERE ne.unterhaltung_id = u.id AND ne.richtung = 'eingehend')"
_AN_FILTER_GILT = (" (" + _NUR_EIGENE + " AND EXISTS (SELECT 1 FROM nachrichten fn JOIN empfaenger fe ON fe.nachricht_id = fn.id"
                   " WHERE fn.unterhaltung_id = u.id AND fe.kennung_id IN (" + _AN_FILTER + ")))")


def _absender_wirkt(kennung: str) -> str:
    """Wann die Regel eines Absenders eine Unterhaltung `u` aus der Inbox nimmt (#717): nie ein Gespräch mit eigener Nachricht und
    nie, wenn er inzwischen angeschrieben wurde. Ein Filter an eine Empfängeradresse nimmt nichts Eingehendes: Was von dort kommt,
    hat der Eingang bewusst durchgelassen. Dieselbe Bedingung wie im Eingang (`Speicher._filter_ruht`)."""
    return (" AND " + kennung + " NOT IN (" + _AN_FILTER + ")"
            " AND NOT EXISTS (SELECT 1 FROM nachrichten ga WHERE ga.unterhaltung_id = u.id AND ga.richtung = 'ausgehend')"
            " AND NOT EXISTS (SELECT 1 FROM nachrichten sa JOIN empfaenger se ON se.nachricht_id = sa.id"
            " WHERE sa.richtung = 'ausgehend' AND se.kennung_id = " + kennung + ")"
            " AND NOT EXISTS (SELECT 1 FROM nachrichten da JOIN nachrichten de ON de.unterhaltung_id = da.unterhaltung_id"
            " WHERE da.richtung = 'ausgehend' AND de.richtung = 'eingehend' AND de.absender_id = " + kennung + ")")


_REGEL_GILT = (" ((EXISTS (SELECT 1 FROM nachrichten rn JOIN absender_regeln ar ON ar.kennung_id = rn.absender_id"
               " WHERE rn.unterhaltung_id = u.id AND ar.aufgehoben IS NULL" + _absender_wirkt("ar.kennung_id") + ") OR" + _MUSTER_GILT + " OR" + _AN_FILTER_GILT
               + ") AND NOT" + _FESTGELEGT
               + " AND NOT" + _KONTAKT + ")")
_REGEL_SPALTE = ", (u.art NOT IN ('gruppe', 'automatisch', 'an_mich') AND" + _REGEL_GILT + ") AS regel_bereich"
# Eine Kennung, die Claude sehen darf: Sie kommt in mindestens einer Unterhaltung vor, die Claude sehen darf.
# Erwartet den Namen kn (kennungen).
_KENNUNG_FUER_CLAUDE = (
    " AND EXISTS (SELECT 1 FROM beteiligte pb JOIN unterhaltungen u ON u.id = pb.unterhaltung_id JOIN konten k ON k.id = u.konto_id"
    " WHERE pb.kennung_id = kn.id AND u.anzahl > 0" + _FUER_CLAUDE + ")")
# Eine Person, die Claude sehen darf: nicht verborgen und mit mindestens einer solchen Kennung. Erwartet den Namen p.
_PERSON_FUER_CLAUDE = (
    " AND p.id NOT IN (SELECT id FROM verborgene_personen) AND EXISTS (SELECT 1 FROM kennungen kn"
    " WHERE kn.person_id = p.id AND kn.stand IN " + _WIRKSAM + _KENNUNG_FUER_CLAUDE + ")")
# Eine Kennung kn in keiner Unterhaltung, deren Person nicht verborgen ist: nur aus LinkedIn aufgenommen (#770).
_NUR_AUFGENOMMEN = (" (NOT EXISTS (SELECT 1 FROM kennungen ak JOIN beteiligte ab ON ab.kennung_id = ak.id WHERE ak.person_id = kn.person_id)"
                    " AND kn.person_id NOT IN (SELECT id FROM verborgene_personen))")
# Ein Hinweis h (mit LEFT JOIN personen p), den Claude bearbeiten darf: zu einer Firma (#680) oder zu einer Person, die Claude sehen darf.
_HINWEIS_FUER_CLAUDE = " AND (h.person_id IS NULL OR (1" + _PERSON_FUER_CLAUDE + "))"
# Ein Hinweis h zu einer Unterhaltung (#682), die Claude sehen darf.
_HINWEIS_UNTERHALTUNG_FUER_CLAUDE = (" AND h.unterhaltung_id IN (SELECT u.id FROM unterhaltungen u JOIN konten k ON k.id = u.konto_id"
                                     " WHERE u.anzahl > 0" + _FUER_CLAUDE + ")")
# Unterhaltungen, an denen eine Person beteiligt ist; erwartet den Namen u und die Nummer der Person als Wert. Als Liste von der
# Person aus (Index über ihre Kennungen), nicht als Prüfung je Unterhaltung: Die prüfte alle Unterhaltungen der Instanz, je Person
# rund 5 ms, und der Eingang fragt das für jede Person seiner Zeilen; das hielt den Dienst über 20 s an (#435).
_MIT_PERSON = (" AND u.id IN (SELECT pb.unterhaltung_id FROM beteiligte pb JOIN kennungen pk ON pk.id = pb.kennung_id"
               " WHERE pk.person_id = ? AND pk.stand IN " + _WIRKSAM + ")")


def _schluessel_hash(schluessel: str) -> str:
    # „surrogatepass“: Ein Schlüssel aus einem Kopf, der kein gültiger Text ist, darf die Prüfung nicht zum Absturz bringen.
    return hashlib.sha256(schluessel.encode("utf-8", "surrogatepass")).hexdigest()


def _minuten_spaeter(jetzt: str, minuten: int) -> str:
    return (datetime.strptime(jetzt, "%Y-%m-%dT%H:%M:%SZ") + timedelta(minutes=minuten)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _jetzt() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _wahr(wert, code: str = "eingabe") -> int:
    if not isinstance(wert, bool):
        raise Fehler(code)
    return int(wert)


def _nur(daten, erlaubt) -> dict:
    """Eingabe muss ein Objekt sein und darf nur bekannte Felder tragen (Tippfehler fallen so auf)."""
    if not isinstance(daten, dict) or set(daten) - set(erlaubt):
        raise Fehler("eingabe")
    return daten


def _feld_lesen(feld: str, regel: str, wert, laenge: int, *, einzeilig: bool = False) -> str:
    """Ein Textfeld der Bewertung; bei Ablehnung nennt der Fehler Feld, Regel und die gelieferte Länge (nie den Inhalt), damit Claude
    es im selben Lauf verbessern kann (#316)."""
    try:
        text = regeln.text_lesen(wert, laenge, "eingabe", pflicht=True)
    except Fehler:
        gelesen = len(wert) if isinstance(wert, str) else 0
        raise Fehler("bewertung_feld", feld=feld, regel=regel + (f"; geliefert waren {gelesen}" if gelesen > laenge else "")) from None
    if einzeilig and "\n" in text:
        raise Fehler("bewertung_feld", feld=feld, regel=regel)
    return text


def _feld_fassen(feld: str, lesen, wert, regel: str):
    try:
        return lesen(wert)
    except Fehler as f:
        if f.code != "eingabe":
            raise
        raise Fehler("bewertung_feld", feld=feld, regel=regel) from None


def _pruefpunkt_lesen(wert) -> dict:
    """Ein Prüfpunkt: ein Satz (früher nur so) oder {text, stelle}; `stelle` ist ein wörtlicher Ausschnitt des Entwurfs (#627)."""
    if isinstance(wert, str):
        wert = {"text": wert}
    if not isinstance(wert, dict) or "text" not in wert or set(wert) - {"text", "stelle"}:
        raise Fehler("eingabe")
    stelle = regeln.text_lesen(wert.get("stelle"), EINORDNUNG_TEXT, "eingabe")
    return {"text": regeln.text_lesen(wert["text"], EINORDNUNG_TEXT, "eingabe", pflicht=True), "stelle": stelle or None}


def _pruefpunkte_waehlen(punkte: list[dict], text: str) -> tuple[list[dict], list[tuple[str, dict]]]:
    """Höchstens ENTWURF_PRUEFPUNKTE Punkte zum Inhalt; Pannen-Sätze und der Rest gehen nur ins Protokoll. Eine Textstelle
    bleibt nur, wenn sie wörtlich im Entwurf steht."""
    behalten, weg = [], []
    for p in punkte:
        grund = "panne" if regeln.ist_panne(p["text"]) else "zuviel" if len(behalten) >= ENTWURF_PRUEFPUNKTE else ""
        if grund:
            weg.append((grund, p))
        else:
            behalten.append({**p, "stelle": p["stelle"] if p["stelle"] and p["stelle"] in text else None})
    return behalten, weg


def _pruefpunkte_aus(gespeichert: str) -> dict:
    """`pruefpunkte` mit Textstelle und, wie bisher, `annahmen` als Sätze; alte Entwürfe tragen nur Sätze."""
    punkte = [p if isinstance(p, dict) else {"text": p, "stelle": None} for p in json.loads(gespeichert)]
    return {"annahmen": [p["text"] for p in punkte], "pruefpunkte": punkte}


def _liste(wert) -> list:
    if wert is None:
        return []
    if not isinstance(wert, list):
        raise Fehler("eingabe")
    return wert


def _markierter_auszug(text: str, anfang: str, ende: str) -> str:
    """Auszug mit Leerraum wie bisher; mit Markierung wird jede Fundstelle zu U+0002 … U+0003, fremde solche Zeichen entfallen."""
    if not anfang:
        return " ".join(text.split())
    teile = re.split(f"({re.escape(anfang)}|{re.escape(ende)})", text)
    ergebnis = "".join("\x02" if t == anfang else "\x03" if t == ende else t.replace("\x02", "").replace("\x03", "") for t in teile)
    return " ".join(ergebnis.split())


def _anzahl(wert) -> int:
    if isinstance(wert, bool) or not isinstance(wert, int) or not 1 <= wert <= ABSCHNITT_HOECHSTENS:
        raise Fehler("anzahl", hoechstens=ABSCHNITT_HOECHSTENS)
    return wert


def _begrenzt(liste: list, anzahl: int) -> dict:
    anzahl = _anzahl(anzahl)
    return {"treffer": liste[:anzahl], "mehr": len(liste) > anzahl}


def _fundstellen(woerter: list[str], felder: dict[str, list]) -> list[str] | None:
    """Stehen alle Wörter (Vergleichstext) in einem der Felder? Dann die Namen der Felder mit Treffern, sonst None."""
    texte = {name: [regeln.vergleichstext(w) for w in werte if w] for name, werte in felder.items()}
    stellen = [name for name, werte in texte.items() if any(wort in w for wort in woerter for w in werte)]
    if not all(any(wort in w for werte in texte.values() for w in werte) for wort in woerter):
        return None
    return stellen


def _marke_lesen(wert) -> tuple[str, int] | None:
    """Marke zum Weiterblättern: Zeitpunkt und Nummer des letzten gelieferten Eintrags."""
    if wert is None:
        return None
    m = _MARKE.fullmatch(wert) if isinstance(wert, str) else None
    if not m:
        raise Fehler("marke")
    return m.group(1), int(m.group(2))


def _marke(zeit: str, nummer: int) -> str:
    return f"{zeit}~{nummer}"


def _auszug(text: str) -> str:
    kurz = " ".join(text.split())
    return kurz if len(kurz) <= AUSZUG_ZEICHEN else kurz[:AUSZUG_ZEICHEN - 1].rstrip() + "…"


def _paare(links: list[dict], rechts: list[dict], felder: tuple, naehe: timedelta) -> list[tuple[dict, dict]]:
    """Ordnet eins zu eins zu, was in `felder` gleich ist und höchstens `naehe` auseinanderliegt: in zeitlicher Folge, zuerst
    möglichst viele Paare, dann möglichst kleiner Abstand."""
    gruppen, ergebnis = {}, []
    for seite, liste in enumerate((links, rechts)):
        for n in sorted(liste, key=lambda n: n["zeit"]):
            gruppen.setdefault(tuple(n[f] for f in felder), ([], []))[seite].append(n)
    for a, b in gruppen.values():
        zeile = [(0, 0.0, ())] * (len(b) + 1)  # bestes Ergebnis (Zahl, -Abstand, Paare) für die ersten i links und j rechts
        for x in a:
            neu = [zeile[0]]
            for j, y in enumerate(b):
                wahl, abstand = [zeile[j + 1], neu[j]], abs(x["zeit"] - y["zeit"])
                if abstand <= naehe:
                    zahl, summe, paare = zeile[j]
                    wahl.append((zahl + 1, summe - abstand.total_seconds(), (*paare, (x, y))))
                neu.append(max(wahl, key=lambda w: w[:2]))
            zeile = neu
        ergebnis += zeile[-1][2]
    return ergebnis


class Speicher:
    # Der Eingang lehnt Automatisches ab (#704). Abschaltbar nur für Tests, die solche Nachrichten brauchen: Vor #704
    # Gespeichertes gibt es weiter, soweit es geschützt ist (#718).
    automatisches_ablehnen = True

    def __init__(self, pfad: str, landesvorwahl: str = "49", antwortfrist_stunden: int = 24, offen_tage: int = 90,
                 zeitzone: str = "Europe/Berlin", warte_stunden: int = 48, eigene_domaenen: tuple[str, ...] = (),
                 buchungstitel: tuple[str, ...] = (), veranstaltung_woerter: tuple[str, ...] = (),
                 veranstaltung_ausschluss: tuple[str, ...] = (), veranstaltung_kalender: tuple[str, ...] = ()):
        try:
            self.zeitzone = ZoneInfo(zeitzone)  # Zeitzone der Instanz: „heute“ und die Tagesgrenzen (gespeichert wird in UTC)
        except (KeyError, ValueError, OSError):
            raise Fehler("zeitzone") from None
        self.landesvorwahl = landesvorwahl
        self.antwortfrist_stunden = antwortfrist_stunden  # ab wann eine unbeantwortete Nachricht „wartet auf mich“ ist
        self.warte_stunden = warte_stunden  # ab wann eine unbeantwortete eigene Nachricht „Du wartest“ ist
        self.offen_tage = offen_tage  # ältere letzte Nachrichten gelten nicht mehr als offen
        self.eigene_domaenen = frozenset(d.lower() for d in eigene_domaenen)  # Mail-Adressen dieser Domänen gelten als eigen (#93)
        self.buchungstitel = tuple(b.lower() for b in buchungstitel)  # Titelanfänge der Buchungslinks: immer extern (#166)
        # Veranstaltungen für „Woher du sie kennst“ (#700): Wörter im Titel (leer: aus), ausschließende Wörter, Kalender (leer: alle)
        self.veranstaltung_woerter = tuple(w.lower() for w in veranstaltung_woerter)
        self.veranstaltung_ausschluss = tuple(w.lower() for w in veranstaltung_ausschluss)
        self.veranstaltung_kalender = tuple(veranstaltung_kalender)
        self._neu = (pfad, landesvorwahl, antwortfrist_stunden, offen_tage, zeitzone, warte_stunden, eigene_domaenen, buchungstitel,
                     veranstaltung_woerter, veranstaltung_ausschluss, veranstaltung_kalender)
        self._gelesen: dict[int, int] = {}  # Unterhaltung -> höchste gelesene Nachricht (#292)
        self._merk: dict = {}  # gemerkte Verlaufs-Antworten; gelten nur für den Stand `_merk_stand` (#414)
        self._merk_stand: int | None = None
        self._geduzt_merk: tuple = (None, frozenset())  # Geduzte während einer Änderung, je Stand von total_changes (#534)
        self._stand_fest = False  # in einem lesenden Abruf (`_ein_abruf`): den Stand nicht je Frage neu lesen (#447)
        self._abruf: dict | None = None  # Gemerktes nur für diesen einen Abruf (`_ein_abruf`, #447)
        self.linkedin_sperre = asyncio.Lock()  # die beiden LinkedIn-Abrufe speichern nacheinander, nie ineinander (#8)
        self.db = sqlite3.connect(pfad, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.create_function("namensschluessel", 1, regeln.namensschluessel, deterministic=True)
        self.db.create_function("ist_extern", 3, self._ist_extern, deterministic=True)
        self.db.create_function("ist_buchung", 1, self._ist_buchung, deterministic=True)
        self.db.create_function("muster_domain", 3, regeln.muster_passt_domain, deterministic=True)
        self.db.create_function("muster_betreff", 2, regeln.muster_passt_betreff, deterministic=True)
        self.db.create_function("automatischer_betreff", 1, regeln.automatischer_betreff, deterministic=True)
        self.db.execute("PRAGMA foreign_keys = ON")
        if pfad != ":memory:":
            self.db.execute("PRAGMA journal_mode = WAL")
        self._schema()

    def schliessen(self) -> None:
        self.db.close()

    def lesekopie(self) -> "Speicher | None":
        """Eine zweite Verbindung auf dieselbe Datei, mit denselben Einstellungen, für lange Abfragen in einem eigenen Thread (#414).
        Sie gehört dem Thread, der sie aufruft. Eine Datenbank im Arbeitsspeicher gibt es nur einmal: dann nichts."""
        return Speicher(*self._neu) if self.lesekopie_moeglich() else None

    def lesekopie_moeglich(self) -> bool:
        return self._neu[0] != ":memory:"

    def _ist_extern(self, art: str, wert: str, eigen) -> bool:
        """Extern ist eine Kennung, die nicht eigen ist und, bei einer Mail-Adresse, nicht zu einer eigenen Domäne gehört."""
        return not eigen and not (art == "mail" and wert.rpartition("@")[2].lower() in self.eigene_domaenen)

    def _ist_buchung(self, titel) -> bool:
        """Ein Buchungstermin beginnt mit einem der Titelanfänge der Buchungslinks (ohne Groß- und Kleinschreibung, #166)."""
        return bool(self.buchungstitel) and (titel or "").lower().startswith(self.buchungstitel)

    # ---- Grundlagen -------------------------------------------------------------------------------------------

    def _schema(self) -> None:
        stufe = self.db.execute("PRAGMA user_version").fetchone()[0]
        if stufe > len(SCHEMA):  # die Datei kommt von einem neueren Programm; ein älteres würde sie falsch lesen
            self.db.close()
            raise Fehler("schema_neuer")
        for nummer in range(stufe, len(SCHEMA)):
            self.db.executescript("BEGIN;" + SCHEMA[nummer] + f"PRAGMA user_version = {nummer + 1}; COMMIT;")
        self._nummern = len(SCHEMA) >= 77  # ohne Stufe 77 (nur in Tests mit verkürztem Schema) vergibt SQLite die Nummern (#784)
        self._ansprache = len(SCHEMA) >= 60  # ohne Stufe 60 (nur in Tests mit verkürztem Schema) kein Rufname (#534)
        if self._ansprache and self.db.execute("SELECT 1 FROM personen WHERE ansprache_neu = 1 LIMIT 1").fetchone():
            self.db.execute("BEGIN IMMEDIATE")  # nach dem Anheben auf Stufe 60 einmal für alle Personen
            try:
                self._ansprache_nachziehen()
            except BaseException:
                self.db.execute("ROLLBACK")
                raise
            self.db.execute("COMMIT")
        self._abwesenheit = any(r[1] == "abwesend_bis" for r in self.db.execute("PRAGMA table_info(bewertungen)"))  # Stufe 78 (#330)
        self._vorab = any(r[1] == "spaeter_bis" for r in self.db.execute("PRAGMA table_info(bewertungen)"))  # Stufe 44 (#294), sonst keine Angaben für „Später bis“ und Vertretung
        self._nachfassen_ok = len(SCHEMA) >= 58  # ohne Stufe 58 (nur in Tests mit verkürztem Schema) kein „Noch warten“ beim Nachfassen (#422)
        self._nachpruefung = len(SCHEMA) >= 56  # ohne Stufe 56 (nur in Tests mit verkürztem Schema) keine Nachprüfung (#467)
        self._vzustand = len(SCHEMA) >= 55  # ohne Stufe 55 (nur in Tests mit verkürztem Schema) kein Zustand je Vorgang (#419)
        self._zuordnung = len(SCHEMA) >= 53  # ohne Stufe 53 (nur in Tests mit verkürztem Schema) keine Zuordnung zu Vorgängen (#418)
        self._punkte = len(SCHEMA) >= 54  # ohne Stufe 54 (nur in Tests mit verkürztem Schema) keine Punkte „Vereinbart“ und „Offen“ (#423)
        self._hinweise = len(SCHEMA) >= 47  # ohne Stufe 47 (nur in Tests mit verkürztem Schema) keine Hinweise an Claude (#353)
        self._hinweis_antwort = len(SCHEMA) >= 68  # ohne Stufe 68 (nur in Tests mit verkürztem Schema) keine Antwort von Claude darauf (#678)
        self._firma_hinweise = len(SCHEMA) >= 70  # ohne Stufe 70 (nur in Tests mit verkürztem Schema) keine Hinweise zu einer Firma (#680)
        self._vorgang_hinweise = len(SCHEMA) >= 71  # ohne Stufe 71 (verkürztes Schema in Tests) keine Hinweise zu Vorgang oder Unterhaltung (#681, #682)
        self._firma_aufgehen = len(SCHEMA) >= 73  # ohne Stufe 73 (verkürztes Schema in Tests) gehen keine Firmen ineinander auf (#741)
        self._hinweis = len(SCHEMA) >= 42  # ohne Stufe 42 (nur in Tests mit verkürztem Schema) kein Hinweis in der Bewertung (#309)
        self._lesemarke_unterhaltung = len(SCHEMA) >= 62  # ohne Stufe 62 (verkürztes Schema in Tests) keine Lesemarke je Unterhaltung (#591)
        self._schnitt = len(SCHEMA) >= 63  # ohne Stufe 63 (verkürztes Schema in Tests) kein „Ab hier gehört nichts mehr dazu“ (#616)
        self._wahl_zurueck = len(SCHEMA) >= 65  # ohne Stufe 65 (verkürztes Schema in Tests) kein „Rückgängig“ nach einer Wahl des Zustands (#648)
        self._lesemarke = len(SCHEMA) >= 45  # ohne Stufe 45 (nur in Tests mit verkürztem Schema) keine Lesemarke der Vorgänge (#333)
        self._wissen = len(SCHEMA) >= 38  # ohne Stufe 38 (nur in Tests mit verkürztem Schema) weder Vorgang noch Auszug in der Anzeige (#310)
        self._akten_neu = len(SCHEMA) >= 40  # ohne Stufe 40 (nur in Tests mit verkürztem Schema) keine Akten bei Zusammenführung (#315)
        self._abgleich = len(SCHEMA) >= 5  # ohne Stufe 5 (nur in Tests mit verkürztem Schema) kein Abgleich mit LinkedIn
        self._handgriffe = len(SCHEMA) >= 25  # ohne Stufe 25 (nur in Tests mit verkürztem Schema) kein Protokoll der Handgriffe
        self._spaeter = len(SCHEMA) >= 26  # ohne Stufe 26 (nur in Tests mit verkürztem Schema) kein Später mit Wiedervorlage
        self._zaehlt = " AND automatisch = 0" if len(SCHEMA) >= 34 else ""  # automatische Nachrichten zählen nicht als Antwort (#286)
        self._absender_regeln = len(SCHEMA) >= 31  # ohne Stufe 31 (nur in Tests mit verkürztem Schema) keine Regeln
        self._bewertungen = len(SCHEMA) >= 35  # ohne Stufe 35 (nur in Tests mit verkürztem Schema) keine Bewertungen (#291)

    class _Schreiben:
        """Eine Änderung als Ganzes: alles oder nichts. Hat sie etwas bewirkt, zählt der Stand eins weiter."""

        def __init__(self, speicher: "Speicher"):
            self.speicher = speicher

        def __enter__(self):
            self.speicher._stand_fest, self.speicher._abruf = False, None  # nach der Änderung gilt ein neuer Stand (#447)
            self.speicher._geduzt_merk = (None, frozenset())
            self.innen = self.speicher.db.in_transaction  # innerhalb einer Änderung (Vorschlag aus einem Hinweis, #678): ein Sicherungspunkt
            self.speicher.db.execute("SAVEPOINT innen" if self.innen else "BEGIN IMMEDIATE")
            self.vorher = self.speicher.db.total_changes
            return self.speicher.db

        def __exit__(self, art, wert, spur):
            db = self.speicher.db
            if self.innen:
                db.execute("RELEASE innen" if art is None else "ROLLBACK TO innen")
                if art is not None:
                    db.execute("RELEASE innen")
            elif art is None:
                if db.total_changes != self.vorher:
                    self.speicher._ansprache_nachziehen()
                    db.execute("UPDATE stand SET nummer = nummer + 1 WHERE id = 1")
                db.execute("COMMIT")
            else:
                db.execute("ROLLBACK")
            return False

    def _schreiben(self) -> "Speicher._Schreiben":
        return Speicher._Schreiben(self)

    def _eins(self, sql: str, *werte):
        zeile = self.db.execute(sql, werte).fetchone()
        if zeile is None:
            raise Fehler("unbekannt")
        return zeile

    def _nummer(self, wert) -> int:
        if isinstance(wert, bool) or not isinstance(wert, int) or not 0 < wert <= _GROESSTE_ZAHL:
            raise Fehler("unbekannt")
        return wert

    def _vermerken(self, wer: str, gegenstand: str, nummer: int, art: str, *, am: str | None = None, **angaben) -> None:
        """Eintrag im Verlauf; nur innerhalb einer Änderung aufrufen. `am`: der Zeitpunkt, den die Änderung selbst schon
        verwendet hat (sonst läge ein Sekundenwechsel dazwischen)."""
        self.db.execute("INSERT INTO verlauf (am, wer, gegenstand, gegenstand_id, art, angaben) VALUES (?, ?, ?, ?, ?, ?)",
                        (am or _jetzt(), wer, gegenstand, nummer, art, json.dumps(angaben, ensure_ascii=False)))

    def _nummer_neu(self, tabelle: str) -> int | None:
        """Die nächste Nummer einer Tabelle aus `NUMMERN_EINMALIG`, nie eine, die schon jemand trug (#784); nur innerhalb einer Änderung. Ohne
        Stufe 77 (nur in Tests mit verkürztem Schema) nichts: dann vergibt SQLite sie."""
        if not self._nummern:
            return None
        return self.db.execute(f"SELECT max((SELECT coalesce(max(id), 0) FROM {tabelle}), (SELECT hoechste FROM nummern WHERE tabelle = ?)) + 1",
                               (tabelle,)).fetchone()[0]

    def stand(self) -> int:
        """Zähler, der bei jeder wirksamen Änderung weiterzählt."""
        return self.db.execute("SELECT nummer FROM stand WHERE id = 1").fetchone()[0]

    def bereit(self) -> bool:
        """Antwortet die Datenbank? (Für die Gesundheitsprüfung.)"""
        return self.db.execute("SELECT 1").fetchone()[0] == 1

    # ---- Kennungen --------------------------------------------------------------------------------------------

    def _kennung(self, angabe, code: str = "eingabe") -> sqlite3.Row:
        """Kennung zu einer Angabe {art, wert, name}; legt sie an, wenn es sie noch nicht gibt."""
        angabe = _nur(angabe, {"art", "wert", "name"})
        art, wert = regeln.kennung_lesen(angabe.get("art"), angabe.get("wert"), self.landesvorwahl)
        name = regeln.text_lesen(angabe.get("name"), 200, code, kuerzen=True)
        zeile = self.db.execute("SELECT * FROM kennungen WHERE art = ? AND wert = ?", (art, wert)).fetchone()
        if zeile is None:
            nummer = self.db.execute("INSERT INTO kennungen (art, wert, name, eigen, erstellt) VALUES (?, ?, ?, ?, ?)",
                                     (art, wert, name, int(self._eigene_grundform(art, wert) is not None), _jetzt())).lastrowid
        elif name and not zeile["name"]:
            self.db.execute("UPDATE kennungen SET name = ? WHERE id = ?", (name, zeile["id"]))
            nummer = zeile["id"]
        else:
            return zeile
        return self.db.execute("SELECT * FROM kennungen WHERE id = ?", (nummer,)).fetchone()

    def _eigene_grundform(self, art: str, wert: str) -> sqlite3.Row | None:
        """Die eigene Adresse, deren Zusatzadresse (`name+etwas@…`) das ist; sonst nichts. Eine solche gilt selbst als eigene (#368)."""
        if art != "mail" or (grundform := regeln.adresse_grundform(wert)) == wert:
            return None
        return self.db.execute("SELECT * FROM kennungen WHERE art = 'mail' AND wert = ? AND eigen = 1", (grundform,)).fetchone()

    def _kennung_aus(self, z, vorsatz: str = "") -> dict | None:
        """Kennung, wie sie nach außen geht; die Person nur, wenn die Zuordnung wirksam ist, mit Rufnamen (#534)."""
        if z[vorsatz + "art"] is None:  # Nachricht ohne Absender
            return None
        person = None
        if z[vorsatz + "person_id"] is not None and z[vorsatz + "stand"] in ("sicher", "bestaetigt"):
            nummer, name = z[vorsatz + "person_id"], z[vorsatz + "person_name"]
            person = {"id": nummer, "name": name, "rufname": self._rufname(nummer, name)}
        return {"art": z[vorsatz + "art"], "wert": z[vorsatz + "wert"], "name": z[vorsatz + "name"],
                "eigen": bool(z[vorsatz + "eigen"]), "person": person}

    _KENNUNG_SPALTEN = ("kn.art, kn.wert, kn.name, kn.eigen, kn.stand, kn.person_id, p.name AS person_name"
                        " FROM kennungen kn LEFT JOIN personen p ON p.id = kn.person_id")

    def eigene_kennung_anlegen(self, angabe: dict, wer: str = "ich") -> dict:
        """Legt fest, dass eine Adresse oder Nummer dem Betreiber selbst gehört; daraus ergibt sich die Richtung
        später aufgenommener Nachrichten. Zweimal dasselbe ändert nichts."""
        self._nur_ich(wer)
        with self._schreiben():
            kennung = self._kennung(_nur(angabe, {"art", "wert", "name"}))
            if kennung["person_id"] is not None:
                # Die Adresse kam schon in Nachrichten vor, und aus ihr ist von selbst eine Person entstanden: Die war ich
                # selbst und verschwindet. Eine Person, an der schon etwas festgelegt ist, wird nicht stillschweigend gelöscht.
                person = self._selbst_entstanden(kennung["person_id"])
                if person is None or self.db.execute("SELECT COUNT(*) FROM kennungen WHERE person_id = ?", (person["id"],)).fetchone()[0] != 1:
                    raise Fehler("kennung_vergeben")
                self.db.execute("UPDATE kennungen SET person_id = NULL, stand = '' WHERE id = ?", (kennung["id"],))
                self.db.execute("DELETE FROM verlauf WHERE gegenstand = 'person' AND gegenstand_id IN"
                                " (SELECT ? UNION SELECT id FROM personen WHERE aufgegangen_in = ?)", (person["id"], person["id"]))
                self._firma_protokoll_ohne({person["id"]})
                self._hinweise_ohne({person["id"]})
                self.db.execute("DELETE FROM personen WHERE id = ?", (person["id"],))
            if not kennung["eigen"]:
                self.db.execute("UPDATE kennungen SET eigen = 1 WHERE id = ?", (kennung["id"],))
                self._vermerken(wer, "kennung", kennung["id"], "eigen")
        return {"art": kennung["art"], "wert": kennung["wert"], "name": kennung["name"], "eigen": True, "person": None}

    # ---- Konten -----------------------------------------------------------------------------------------------

    @staticmethod
    def _konto_aus(z) -> dict:
        return {"id": z["id"], "kanal": z["kanal"], "kurzname": z["kurzname"], "bezeichnung": z["bezeichnung"],
                "nicht_fuer_claude": bool(z["nicht_fuer_claude"]), "fuer_meets": "fuer_meets" not in z.keys() or bool(z["fuer_meets"]),  # alte Stufen kennen das Merkmal nicht
                 "zustand": z["zustand"],
                "zustand_seit": z["zustand_seit"], "zustand_grund": z["zustand_grund"], "letzter_abruf": z["letzter_abruf"]}

    def konto_anlegen(self, daten: dict, wer: str = "ich") -> dict:
        self._nur_ich(wer)
        daten = _nur(daten, {"kanal", "kurzname", "bezeichnung", "nicht_fuer_claude"})
        if daten.get("kanal") not in regeln.KANAELE:
            raise Fehler("kanal")
        kurzname = regeln.kurzname_lesen(daten.get("kurzname"))
        bezeichnung = regeln.text_lesen(daten.get("bezeichnung"), 80, "bezeichnung", pflicht=True)
        ausnahme = _wahr(daten.get("nicht_fuer_claude", False))
        with self._schreiben() as db:
            if db.execute("SELECT 1 FROM konten WHERE kurzname = ?", (kurzname,)).fetchone():
                raise Fehler("kurzname_vergeben")
            nummer = db.execute("INSERT INTO konten (kanal, kurzname, bezeichnung, nicht_fuer_claude, erstellt) VALUES (?, ?, ?, ?, ?)",
                                (daten["kanal"], kurzname, bezeichnung, ausnahme, _jetzt())).lastrowid
            self._vermerken(wer, "konto", nummer, "angelegt", kanal=daten["kanal"], nicht_fuer_claude=bool(ausnahme))
        return self.konto(nummer)

    def konto(self, konto_id: int, fuer_claude: bool = False) -> dict:
        bedingung = " AND nicht_fuer_claude = 0" if fuer_claude else ""
        return self._konto_aus(self._eins("SELECT * FROM konten WHERE id = ?" + bedingung, self._nummer(konto_id)))

    def konten(self, fuer_claude: bool = False) -> list[dict]:
        bedingung = " WHERE nicht_fuer_claude = 0" if fuer_claude else ""
        return [self._konto_aus(z) for z in self.db.execute("SELECT * FROM konten" + bedingung + " ORDER BY id")]

    def konto_nicht_fuer_claude(self, konto_id: int, ausgenommen: bool, wer: str = "ich") -> dict:
        """Setzt oder nimmt die Ausnahme „Nicht für Claude“ eines Kontos. Sie wirkt sofort: Alle Abfragen für Claude
        prüfen das Konto bei jedem Aufruf."""
        self._nur_ich(wer)
        wert = _wahr(ausgenommen)
        with self._schreiben() as db:
            z = self._eins("SELECT * FROM konten WHERE id = ?", self._nummer(konto_id))
            if z["nicht_fuer_claude"] != wert:
                db.execute("UPDATE konten SET nicht_fuer_claude = ? WHERE id = ?", (wert, z["id"]))
                self._vermerken(wer, "konto", z["id"], "nicht_fuer_claude", nicht_fuer_claude=bool(wert))
        return self.konto(z["id"])

    def konto_fuer_meets(self, konto_id: int, zaehlt: bool, wer: str = "ich") -> dict:
        """Legt fest, ob die Termine dieses Kontos für Meets (und Heute) zählen (#412); mit Eintrag im Verlauf."""
        self._nur_ich(wer)
        wert = _wahr(zaehlt)
        with self._schreiben() as db:
            z = self._eins("SELECT * FROM konten WHERE id = ?", self._nummer(konto_id))
            if z["fuer_meets"] != wert:
                db.execute("UPDATE konten SET fuer_meets = ? WHERE id = ?", (wert, z["id"]))
                self._vermerken(wer, "konto", z["id"], "fuer_meets", fuer_meets=bool(wert))
        return self.konto(z["id"])

    def konto_marke(self, konto_id: int) -> dict:
        """Die Marke des Abrufers: bis wohin er die Quelle abgeholt hat (Form je Quelle). Leer vor dem ersten Abruf.
        Sie verrät nichts über Inhalte und ist nur für den Abrufer da, nie für eine Tür nach außen."""
        marke = self._eins("SELECT marke FROM konten WHERE id = ?", self._nummer(konto_id))["marke"]
        return json.loads(marke) if marke else {}

    def konto_zustand_setzen(self, konto_id: int, zustand: str, grund: str = "") -> dict:
        """Hält fest, wie es um den Abruf eines Kontos steht: `laeuft`, `gestoert` (mit Grund) oder `angehalten`.

        `zustand_seit` ändert sich nur, wenn der Zustand wechselt: Ein gestörtes Konto bleibt „gestört seit“ dem ersten
        Fehlversuch, auch wenn der Grund wechselt. `laeuft` hält zusätzlich den Zeitpunkt des Abrufs fest; das allein
        zählt den Stand nicht weiter (sonst gäbe es jede Minute scheinbar Neues)."""
        if zustand not in regeln.KONTO_ZUSTAENDE or zustand == "neu":
            raise Fehler("zustand")
        if (grund not in regeln.ZUSTAND_GRUENDE) if zustand == "gestoert" else (grund != ""):
            raise Fehler("zustand")
        with self._schreiben() as db:
            konto = self._eins("SELECT * FROM konten WHERE id = ?", self._nummer(konto_id))
            if (konto["zustand"], konto["zustand_grund"]) != (zustand, grund):
                seit = konto["zustand_seit"] if konto["zustand"] == zustand else _jetzt()
                db.execute("UPDATE konten SET zustand = ?, zustand_grund = ?, zustand_seit = ? WHERE id = ?",
                           (zustand, grund, seit, konto["id"]))
        if zustand == "laeuft":
            self.db.execute("UPDATE konten SET letzter_abruf = ? WHERE id = ?", (_jetzt(), konto["id"]))
        return self.konto(konto["id"])

    # ---- Personen (Paket 3, docs/specs/feature/personen.md) ---------------------------------------------------------
    # Personen entstehen von selbst aus Absendern und Empfängern. Was der Dienst nur vermutet, schlägt er vor; wirksam
    # wird es erst, wenn der Betreiber zustimmt. Ändern, zuordnen, zusammenführen, trennen und vergessen darf nur er.

    @staticmethod
    def _nur_ich(wer: str) -> None:
        if wer != "ich":
            raise Fehler("nur_ich")

    def _person_zeile(self, person_id, fuer_claude: bool = False) -> sqlite3.Row:
        """Eine Person, die es gibt (nicht in einer anderen aufgegangen) und die der Fragende sehen darf."""
        return self._eins("SELECT p.* FROM personen p WHERE p.id = ? AND p.aufgegangen_in IS NULL"
                          + (_PERSON_FUER_CLAUDE if fuer_claude else ""), self._nummer(person_id))

    def _merkmale(self, person_id: int) -> list[str]:
        return [m[0] for m in self.db.execute("SELECT merkmal FROM merkmale WHERE person_id = ? ORDER BY merkmal COLLATE NOCASE, merkmal",
                                              (person_id,))]

    def person_anlegen(self, daten: dict, wer: str = "ich") -> dict:
        """Legt eine Person mit festgelegten Kennungen an (Stand der Zuordnung: bestätigt)."""
        self._nur_ich(wer)
        daten = _nur(daten, {"name", "kennungen", "nicht_fuer_claude"})
        name = regeln.text_lesen(daten.get("name"), 120, "name", pflicht=True)
        ausnahme = _wahr(daten.get("nicht_fuer_claude", False))
        with self._schreiben() as db:
            jetzt = _jetzt()
            nummer = db.execute("INSERT INTO personen (id, name, namensschluessel, nicht_fuer_claude, erstellt, geaendert) VALUES (?, ?, ?, ?, ?, ?)",
                                (self._nummer_neu("personen"), name, regeln.namensschluessel(name), ausnahme, jetzt, jetzt)).lastrowid
            for angabe in _liste(daten.get("kennungen")):
                kennung = self._kennung(angabe)
                if kennung["eigen"]:
                    raise Fehler("kennung_eigen")
                if kennung["person_id"] == nummer:  # dieselbe Kennung zweimal genannt, etwa in zwei Schreibweisen
                    continue
                if kennung["person_id"] is not None:
                    self._uebernehmen(nummer, kennung["person_id"], wer)
                    continue
                self._kennung_geben(nummer, kennung)
            self._vermerken(wer, "person", nummer, "angelegt", nicht_fuer_claude=bool(ausnahme))
            self._vorschlaege_suchen(nummer)
        return self.person(nummer)

    def _kennung_geben(self, person_id: int, kennung: sqlite3.Row) -> None:
        """Der Betreiber gibt einer Person eine Kennung (Stand: bestätigt). Trägt die Kennung noch den Vermerk einer
        vergessenen Person „Nicht für Claude“, geht er an die Person über: Dort ist er sichtbar und lässt sich aufheben."""
        self.db.execute("UPDATE kennungen SET person_id = ?, stand = 'bestaetigt', verborgen = 0 WHERE id = ?", (person_id, kennung["id"]))
        if kennung["verborgen"]:
            self.db.execute("UPDATE personen SET nicht_fuer_claude = 1 WHERE id = ?", (person_id,))

    def _uebernehmen(self, person_id: int, andere_id: int, wer: str) -> None:
        """Der Betreiber nennt für eine Person eine Kennung, die schon eine andere Person hat. Ist jene nur von selbst
        entstanden und hat er an ihr noch nichts festgelegt, geht sie in dieser auf (wie jede Zusammenführung lässt sich
        das zurücknehmen). Sonst wird abgelehnt: Zwei gepflegte Personen führt er ausdrücklich zusammen."""
        andere = self._selbst_entstanden(andere_id)
        if andere is None:
            raise Fehler("kennung_vergeben")
        self._zusammenfuehren(self.db.execute("SELECT * FROM personen WHERE id = ?", (person_id,)).fetchone(), andere, wer)

    def _selbst_entstanden(self, person_id: int) -> sqlite3.Row | None:
        """Die Person, wenn sie nur von selbst entstanden ist und der Betreiber an ihr noch nichts festgelegt hat
        (keine bestätigte Kennung, keine Notiz, kein Merkmal, kein Kennzeichen, kein eigener Name, keine Zusammenführung);
        sonst nichts."""
        db = self.db
        person = db.execute("SELECT * FROM personen WHERE id = ? AND aufgegangen_in IS NULL AND notiz = '' AND nicht_fuer_claude = 0",
                            (person_id,)).fetchone()
        if (person is None
                or db.execute("SELECT 1 FROM kennungen WHERE person_id = ? AND stand != 'sicher'", (person_id,)).fetchone()
                or db.execute("SELECT 1 FROM merkmale WHERE person_id = ?", (person_id,)).fetchone()
                or db.execute("SELECT 1 FROM zusammenfuehrungen WHERE ziel_id = ? AND zurueckgenommen_am = ''", (person_id,)).fetchone()
                or db.execute("SELECT 1 FROM verlauf WHERE gegenstand = 'person' AND gegenstand_id = ? AND art = 'umbenannt' AND wer = 'ich'",
                              (person_id,)).fetchone()):
            return None
        return person

    def _person_aus(self, z, fuer_claude: bool = False) -> dict:
        kennungen = self.db.execute("SELECT kn.art, kn.wert, kn.name, kn.stand FROM kennungen kn WHERE kn.person_id = ?"
                                    + (_KENNUNG_FUER_CLAUDE if fuer_claude else "") + " ORDER BY kn.art, kn.wert", (z["id"],))
        return {"id": z["id"], "name": z["name"], "notiz": z["notiz"], "nicht_fuer_claude": bool(z["nicht_fuer_claude"]),
                "merkmale": self._merkmale(z["id"]), "kennungen": [dict(k) for k in kennungen]}

    def person(self, person_id: int, fuer_claude: bool = False) -> dict:
        """Eine Person mit dem, was das Mini-CRM zu ihr rechnet: `kontakt` (erster und letzter Kontakt, Kanäle, Anzahl
        der Unterhaltungen), `woher` (erster Kontakt als Nachricht und der geltende Woher-Text), `offen` (Zahl der Unterhaltungen, in denen sie auf mich wartet oder ich auf sie),
        `zusammengefuehrt` (Personen, die in ihr aufgegangen sind, zum Wieder-Trennen) und die Zahl offener Vorschläge."""
        z = self._person_zeile(person_id, fuer_claude)
        nummer, claude = z["id"], (_FUER_CLAUDE if fuer_claude else "")
        eigene = "(SELECT id FROM kennungen WHERE person_id = ? AND stand IN " + _WIRKSAM + ")"
        von_u = " FROM unterhaltungen u JOIN konten k ON k.id = u.konto_id WHERE u.anzahl > 0"
        # Kontakt: direkte Unterhaltungen mit ihr ganz, aus Gruppen und allem anderen nur, was sie selbst geschrieben hat.
        direkt = self.db.execute("SELECT MIN(u.erste_zeit), MAX(u.letzte_zeit)" + von_u + " AND u.art = 'direkt'" + _MIT_PERSON + claude,
                                 (nummer,)).fetchone()
        selbst = self.db.execute("SELECT MIN(n.zeit), MAX(n.zeit) FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
                                 " JOIN konten k ON k.id = u.konto_id WHERE n.absender_id IN " + eigene + claude, (nummer,)).fetchone()
        zeiten = [t for t in (*direkt, *selbst) if t]
        kanaele = [k[0] for k in self.db.execute("SELECT DISTINCT k.kanal" + von_u + _MIT_PERSON + claude + " ORDER BY k.kanal", (nummer,))]
        anzahl = self.db.execute("SELECT COUNT(*)" + von_u + _MIT_PERSON + claude, (nummer,)).fetchone()[0]
        jetzt = _jetzt()
        aufgegangen = self.db.execute(
            "SELECT m.id, m.am, m.abbild, m.wer, COALESCE(g.grund, '') AS grund, COALESCE(g.text, '') AS text, q.id AS person_id, q.name FROM zusammenfuehrungen m"
            " JOIN personen q ON q.id = m.quelle_id LEFT JOIN zusammenfuehrung_gruende g ON g.zusammenfuehrung_id = m.id"
            " WHERE m.ziel_id = ? AND m.zurueckgenommen_am = '' ORDER BY m.id DESC", (nummer,)).fetchall()  # neueste zuerst: nur sie lässt sich trennen
        return {**self._person_aus(z, fuer_claude), **({} if fuer_claude else {"sofort_melden": z["sofort_melden"] is not None}),
                "kontakt": {"erster": min(zeiten) if zeiten else None, "letzter": max(zeiten) if zeiten else None,
                            "kanaele": kanaele, "unterhaltungen": anzahl},
                "woher": (woher := self._mit_verweisen([self._woher(nummer, fuer_claude)], fuer_claude)[0]),
                "offen": {welche: sum(1 for _ in self._offen_zeilen(welche, nummer, jetzt, None, fuer_claude))
                          for welche in ("wartet_auf_mich", "ich_warte")},
                "zusammengefuehrt": [] if fuer_claude else [{"id": m["id"], "am": m["am"], "person": {"id": m["person_id"], "name": m["name"]},
                                                             "kennungen": self._mitgekommen(nummer, m["abbild"]), "wer": m["wer"], "grund": m["grund"], "text": m["text"],
                                                             "belege": self._zusammenfuehrung_belege(m["id"])} for m in aufgegangen],
                "vorschlaege": len(self.vorschlaege(person=nummer, fuer_claude=fuer_claude, nur_beurteilte=True)),
                "linkedin": (linkedin := self._linkedin(z, fuer_claude)), **self._nachgeschlagen(z, fuer_claude),
                **({} if fuer_claude else {"veranstaltung": self._veranstaltung(nummer, woher, linkedin), "eintraege": self._mit_verweisen(self.eintraege(person=nummer)),
                                           "zusammenfassungen": self._mit_verweisen(self._zusammenfassungen(nummer)), "hinweis": self._hinweis_zu(nummer),
                                           "claude_verlauf": self._hinweis_verlauf(nummer)})}

    def _veranstaltung(self, person_id: int, woher: dict, linkedin: list[dict]) -> dict | None:
        """„Vom Gründerabend am 17. Nov.?“ (#700): Steht noch nicht da, woher ich sie kenne, und kam ihre LinkedIn-Anfrage am Tag eines
        Termins aus den gewählten Kalendern (ohne gewählte Kalender: aus) oder danach, die Verbindung höchstens drei Tage danach, und kamen in diesen Tagen auffällig viele Verbindungen,
        dann die jüngste solche Veranstaltung: {termin, titel, tag, abstand (Tage von der Veranstaltung bis zur Anfrage)}, sonst None."""
        if not self.veranstaltung_kalender or woher["text"]:
            return None
        tage = sorted((k["anfrage"]["am"], k["verbunden_am"]) for k in linkedin
                      if k["stand"] == "bestaetigt" and k.get("anfrage", {}).get("am") and k["verbunden_am"])
        if not tage:
            return None
        anfrage, verbunden = date.fromisoformat(tage[0][0][:10]), date.fromisoformat(tage[0][1][:10])
        zeilen = self.db.execute(
            "SELECT t.id, t.titel, t.beginn, t.ganztags FROM termine t JOIN konten k ON k.id = t.konto_id WHERE k.kanal = 'kalender'"
            " AND t.folge = '' AND t.abgesagt = 0 AND t.beginn >= ? AND t.beginn < ? AND k.kurzname IN (SELECT value FROM json_each(?))"
            + " AND NOT EXISTS (SELECT 1 FROM veranstaltung_abgelehnt a WHERE a.person_id = ? AND a.termin_id = t.id)",
            (str(verbunden - timedelta(days=VERANSTALTUNG_TAGE + 1)), str(anfrage + timedelta(days=2)),
             json.dumps(self.veranstaltung_kalender), person_id)).fetchall()
        treffer = []
        for t in zeilen:
            titel = t["titel"].lower()
            woerter = self.veranstaltung_woerter
            if (woerter and not any(w in titel for w in woerter)) or any(w in titel for w in self.veranstaltung_ausschluss):
                continue
            tag = (date.fromisoformat(t["beginn"][:10]) if t["ganztags"]
                   else datetime.fromisoformat(t["beginn"].replace("Z", "+00:00")).astimezone(self.zeitzone).date())
            if tag <= anfrage and verbunden <= tag + timedelta(days=VERANSTALTUNG_TAGE) and self._verbindungen_gehaeuft(tag):
                treffer.append((tag, t["beginn"], t["id"], t["titel"]))
        if not treffer:
            return None
        tag, _, termin, titel = max(treffer)
        return {"termin": termin, "titel": titel, "tag": str(tag), "abstand": (anfrage - tag).days}

    def _verbindungen_gehaeuft(self, tag: date) -> bool:
        """Kamen am Tag und in den drei Tagen danach mindestens fünf neue LinkedIn-Verbindungen und mindestens dreimal so viele,
        wie im Umfeld (30 Tage davor und danach) in vier Tagen üblich sind?"""
        def zahl(von: date, bis: date) -> int:
            return self.db.execute("SELECT COUNT(DISTINCT profil) FROM linkedin_kontakte WHERE verbunden_am >= ? AND verbunden_am <= ?",
                                   (str(von), str(bis) + "~")).fetchone()[0]
        n, ende = VERANSTALTUNG_TAGE, VERANSTALTUNG_UMFELD
        haeufung = zahl(tag, tag + timedelta(days=n))
        umfeld = zahl(tag - timedelta(days=ende), tag - timedelta(days=1)) + zahl(tag + timedelta(days=n + 1), tag + timedelta(days=n + ende))
        return haeufung >= VERANSTALTUNG_MINDESTENS and haeufung * 2 * ende >= 3 * umfeld * (n + 1)

    def veranstaltung_ablehnen(self, person_id: int, termin_id: int, wer: str = "ich") -> dict:
        """„Nein“ zu „Vom … am …?“: Diese Veranstaltung wird der Person nicht mehr vorgeschlagen. Antwort: die Person."""
        return self._veranstaltung_merken(person_id, termin_id, wer, True)

    def veranstaltung_ablehnen_zuruecknehmen(self, person_id: int, termin_id: int, wer: str = "ich") -> dict:
        """Rückgängig zu `veranstaltung_ablehnen`: Die Frage gilt wieder wie vorher. Antwort: die Person."""
        return self._veranstaltung_merken(person_id, termin_id, wer, False)

    def _veranstaltung_merken(self, person_id: int, termin_id: int, wer: str, nein: bool) -> dict:
        self._nur_ich(wer)
        with self._schreiben() as db:
            nummer = self._person_zeile(person_id)["id"]
            termin = self._eins("SELECT id FROM termine WHERE id = ?", self._nummer(termin_id))["id"]
            if nein:
                db.execute("INSERT OR IGNORE INTO veranstaltung_abgelehnt (person_id, termin_id) VALUES (?, ?)", (nummer, termin))
            else:
                db.execute("DELETE FROM veranstaltung_abgelehnt WHERE person_id = ? AND termin_id = ?", (nummer, termin))
        return self.person(nummer)

    def _mit_verweisen(self, liste: list[dict], fuer_claude: bool = False) -> list[dict]:
        """Für das Blatt „Worauf sich … stützt“ (#638): jeder Eintrag von Claude an der Seite der Person trägt zusätzlich `beleg_verweise`
        (Dienst, Absender, Text je Nachricht). Für Claude bleibt alles, wie es ist."""
        if fuer_claude:
            return liste
        return [{**e, "beleg_verweise": self._beleg_verweise([b["id"] for b in e["belege"]]) if e.get("belege") else []} for e in liste]

    def _zusammenfuehrung_belege(self, zusammenfuehrung_id: int) -> list[dict]:
        """Die Nachrichten, auf die sich eine Zusammenführung stützt, mit Zeit, Kanal und Unterhaltung für den Verweis (#361)."""
        return [dict(b) for b in self.db.execute(
            "SELECT n.id, n.zeit, n.unterhaltung_id AS unterhaltung, k.kanal FROM zusammenfuehrung_belege zb JOIN nachrichten n ON n.id = zb.nachricht_id"
            " JOIN unterhaltungen u ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id WHERE zb.zusammenfuehrung_id = ? ORDER BY n.id",
            (zusammenfuehrung_id,))]

    def zusammenfuehrungen(self, tage: int = 14, fuer_claude: bool = False) -> list[dict]:
        """Was der Dienst oder Claude in den letzten `tage` Tagen selbst zusammengeführt hat und noch gilt, neueste zuerst (Seite
        Personen, #361 Entwurf A). Was der Betreiber selbst zusammengeführt hat, fehlt; Claude bekommt nichts davon."""
        if fuer_claude:
            return []
        seit = (datetime.now(timezone.utc) - timedelta(days=tage)).strftime("%Y-%m-%dT%H:%M:%SZ")
        zeilen = self.db.execute(
            "SELECT m.id, m.am, m.wer, COALESCE(g.grund, '') AS grund, COALESCE(g.text, '') AS text, p.id AS person_id, p.name FROM zusammenfuehrungen m"
            " JOIN personen p ON p.id = m.ziel_id LEFT JOIN zusammenfuehrung_gruende g ON g.zusammenfuehrung_id = m.id"
            " WHERE m.zurueckgenommen_am = '' AND m.wer <> 'ich' AND m.am >= ? AND p.aufgegangen_in IS NULL ORDER BY m.am DESC, m.id DESC",
            (seit,)).fetchall()
        return [{"id": z["id"], "am": z["am"], "wer": z["wer"], "grund": z["grund"], "text": z["text"],
                 "person": {"id": z["person_id"], "name": z["name"], "arten": [a[0] for a in self.db.execute(
                     "SELECT DISTINCT art FROM kennungen WHERE person_id = ? AND stand IN " + _WIRKSAM + " ORDER BY art", (z["person_id"],))]}}
                for z in zeilen]

    def _mitgekommen(self, person_id: int, abbild: str) -> list[dict]:
        """Die Kennungen, die mit einer Zusammenführung kamen und noch bei der Person sind: Trennen an einer davon nimmt die
        Zusammenführung zurück (#361)."""
        nummern = [k[0] for k in json.loads(abbild)["kennungen"]]
        return [dict(k) for k in self.db.execute(
            "SELECT art, wert FROM kennungen WHERE person_id = ? AND id IN (" + ",".join("?" * len(nummern)) + ") ORDER BY art, wert",
            (person_id, *nummern))] if nummern else []

    def _kontakt_nachricht(self, person_id: int, fuer_claude: bool, neueste: bool = False) -> dict | None:
        """Die älteste (oder neueste) Nachricht, die eine Person betrifft, mit derselben Abgrenzung wie `kontakt`: direkte
        Unterhaltungen mit ihr ganz, sonst nur, was sie selbst geschrieben hat. Termine zählen nicht. Ohne Nachricht None.
        Erst ihre Nachrichten, dann die Reihenfolge (`+n.zeit`): Über den Index der Zeit prüfte SQLite sonst alle Nachrichten der
        Instanz der Reihe nach, je Person bis zu 16 ms, für den Vorrat 358-mal (#432)."""
        richtung = " DESC" if neueste else ""
        z = self.db.execute(
            "SELECT n.id, n.zeit, n.richtung, k.kanal FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
            " JOIN konten k ON k.id = u.konto_id WHERE n.id IN (SELECT n.id FROM nachrichten n JOIN unterhaltungen u"
            " ON u.id = n.unterhaltung_id WHERE u.art = 'direkt'" + _MIT_PERSON + " UNION ALL SELECT id FROM nachrichten WHERE absender_id IN"
            " (SELECT id FROM kennungen WHERE person_id = ? AND stand IN " + _WIRKSAM + "))" + (_FUER_CLAUDE if fuer_claude else "")
            + " ORDER BY +n.zeit" + richtung + ", n.id" + richtung + " LIMIT 1", (person_id, person_id)).fetchone()
        return z and {"zeit": z["zeit"], "kanal": z["kanal"], "nachricht": z["id"], "wer": "ich" if z["richtung"] == "ausgehend" else "person"}

    def _woher(self, person_id: int, fuer_claude: bool, erster: bool = True) -> dict:
        """„Woher du sie kennst“: `erster` (Nulllinie) und der geltende Text (von Claude oder vom Betreiber) mit Herkunft,
        Nummer und Belegen; `hinweis_am`, wenn Claude ihn aus einem Hinweis des Betreibers schrieb (seine Aussage, #640). Für Claude fehlt ein Text von Claude, sobald einer seiner Belege ausgenommen ist. Ohne `erster`
        bleibt der erste Kontakt leer: Termine brauchen nur den Text, und die Suche danach ist teuer (#459)."""
        leer = {"erster": self._kontakt_nachricht(person_id, fuer_claude) if erster else None, "text": None, "herkunft": None,
                "id": None, "belege": []}
        z = self.db.execute("SELECT id, text, wer, am, angaben FROM einordnungen WHERE art = 'woher' AND person_id = ? AND stand = 'gilt'"
                            " ORDER BY id DESC LIMIT 1", (person_id,)).fetchone()
        if not z:
            return leer
        belege = [{"id": b[0], "zeit": b[1], "unterhaltung": b[2]} for b in self.db.execute(
            "SELECT n.id, n.zeit, n.unterhaltung_id FROM belege b JOIN nachrichten n ON n.id = b.nachricht_id JOIN unterhaltungen u"
            " ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id WHERE b.einordnung_id = ?"
            + (_FUER_CLAUDE if fuer_claude else "") + " ORDER BY n.zeit, n.id", (z["id"],))]
        if fuer_claude and len(belege) != self.db.execute("SELECT COUNT(*) FROM belege WHERE einordnung_id = ?", (z["id"],)).fetchone()[0]:
            return leer
        h = self._hinweise and self.db.execute("SELECT am FROM person_hinweise WHERE id = ?",
                                               (json.loads(z["angaben"] or "{}").get("hinweis"),)).fetchone()
        return {**leer, "text": z["text"], "herkunft": z["wer"], "id": z["id"], "am": z["am"], "hinweis_am": h["am"] if h else None,
                "belege": belege}

    def ohne_woher(self, fuer_claude: bool = False) -> list[dict]:
        """Für die Morgen-Sitzung: bis zu OHNE_WOHER_HOECHSTENS Personen ohne geltenden Woher-Text, die mindestens eine
        Nachricht haben, je {id, name, erster, letzter, termin}. Zuerst die mit bevorstehendem Termin (frühester zuerst,
        `termin` = {id, beginn}, sonst None, #235), dann die mit erstem Kontakt in den letzten OHNE_WOHER_NEU_TAGE
        Tagen (neuester zuerst), danach die übrigen nach letztem Kontakt, neueste zuerst."""
        mit_text = {z[0] for z in self.db.execute("SELECT person_id FROM einordnungen WHERE art = 'woher' AND stand = 'gilt'")}
        jetzt = datetime.now(timezone.utc)
        grenze = (jetzt - timedelta(days=OHNE_WOHER_NEU_TAGE)).strftime("%Y-%m-%dT%H:%M:%SZ")
        termine = self._naechste_termine(jetzt.strftime("%Y-%m-%dT%H:%M:%SZ"), fuer_claude)
        liste = []
        for p in self.personen(fuer_claude=fuer_claude):
            erster = None if p["id"] in mit_text else self._kontakt_nachricht(p["id"], fuer_claude)
            if erster:
                letzter = self._kontakt_nachricht(p["id"], fuer_claude, neueste=True)
                liste.append({"id": p["id"], "name": p["name"], "erster": erster, "letzter": letzter["zeit"],
                              "termin": termine.get(p["id"])})
        vorn = sorted((p for p in liste if p["termin"]), key=lambda p: (p["termin"]["beginn"], p["termin"]["id"]))
        liste = [p for p in liste if not p["termin"]]
        neu = sorted((p for p in liste if p["erster"]["zeit"] >= grenze), key=lambda p: p["erster"]["zeit"], reverse=True)
        rest = sorted((p for p in liste if p["erster"]["zeit"] < grenze), key=lambda p: p["letzter"], reverse=True)
        return (vorn + neu + rest)[:OHNE_WOHER_HOECHSTENS]

    def _naechste_termine(self, jetzt: str, fuer_claude: bool) -> dict[int, dict]:
        """Je Person mit wirksamer, nicht eigener Kennung als Teilnehmer ihr frühester bevorstehender, nicht abgesagter
        Termin als {id, beginn} (#235). Für Claude zählen Termine nach der Ausnahmeregel der Termine nicht."""
        termine: dict[int, dict] = {}
        for z in self.db.execute(
                "SELECT pk.person_id, t.id, t.beginn FROM termine t JOIN konten k ON k.id = t.konto_id"
                " JOIN teilnehmer tt ON tt.termin_id = t.id JOIN kennungen pk ON pk.id = tt.kennung_id"
                " WHERE t.abgesagt = 0 AND pk.eigen = 0 AND pk.person_id IS NOT NULL AND pk.stand IN " + _WIRKSAM
                + " AND ((t.ganztags = 1 AND substr(t.beginn, 1, 10) >= ?) OR (t.ganztags = 0 AND t.beginn >= ?))"
                + (_FUER_CLAUDE_TERMIN if fuer_claude else "") + " ORDER BY t.beginn, t.id", (jetzt[:10], jetzt)):
            termine.setdefault(z["person_id"], {"id": z["id"], "beginn": z["beginn"]})
        return termine

    def _zusammenfassungen(self, person_id: int) -> list[dict]:
        """Für die Seite der Person (nur der Betreiber): geltende Zusammenfassungen von Claude mit Text und Belegen (Nummer, Zeit, Unterhaltung)."""
        ergebnis = []
        for e in self.einordnungen(person=person_id):
            if e["art"] != "zusammenfassung":
                continue
            zeiten = {z[0]: z[1:] for z in self.db.execute("SELECT id, zeit, unterhaltung_id FROM nachrichten WHERE id IN"
                                                           " (SELECT nachricht_id FROM belege WHERE einordnung_id = ?)", (e["id"],))}
            ergebnis.append({"id": e["id"], "text": e["text"], "am": e["am"], "herkunft": e["wer"],
                             "belege": [{"id": b, "zeit": zeiten[b][0], "unterhaltung": zeiten[b][1]} for b in e["belege"]]})
        return ergebnis

    def personen(self, merkmal: str | None = None, fuer_claude: bool = False) -> list[dict]:
        """Alle Personen nach Namen; mit `merkmal` nur die, die es tragen."""
        sql, werte = "SELECT p.* FROM personen p WHERE p.aufgegangen_in IS NULL" + (_PERSON_FUER_CLAUDE if fuer_claude else ""), []
        if merkmal is not None:
            sql, werte = sql + " AND EXISTS (SELECT 1 FROM merkmale m WHERE m.person_id = p.id AND m.merkmal = ?)", [merkmal]
        zeilen = self.db.execute(sql + " ORDER BY p.name COLLATE NOCASE, p.id", werte).fetchall()
        return [self._person_aus(z, fuer_claude) for z in zeilen]

    def personen_in(self, unterhaltungen: list[int], fuer_claude: bool = False) -> list[int]:
        """Nummern der Personen (ohne die in anderen aufgegangenen), die in den genannten Unterhaltungen beteiligt sind.
        Für Claude fehlen ausgenommene Personen und Personen, die nur in ausgenommenen Unterhaltungen vorkommen."""
        zeilen = self.db.execute(
            "SELECT DISTINCT p.id FROM kennungen kn JOIN beteiligte b ON b.kennung_id = kn.id JOIN personen p ON p.id = kn.person_id"
            " JOIN unterhaltungen u ON u.id = b.unterhaltung_id JOIN konten k ON k.id = u.konto_id"
            " WHERE kn.stand IN " + _WIRKSAM + " AND p.aufgegangen_in IS NULL AND b.unterhaltung_id IN (SELECT value FROM json_each(?))"
            + (_PERSON_FUER_CLAUDE + _FUER_CLAUDE if fuer_claude else "") + " ORDER BY p.id", (json.dumps(unterhaltungen),))
        return [z[0] for z in zeilen]

    def personen_liste(self, suche: str | None = None, fuer_claude: bool = False, nach_kontakt: bool = False) -> list[dict]:
        """Für die Seite „Personen“: je Person Name, Kanäle und Zeit des letzten Kontakts (direkte Unterhaltungen), von A bis Z
        nach dem Namen, wie er dasteht (deutsche Ordnung, #652); mit `nach_kontakt` nach letztem Kontakt (so ordnet
        die Suche ihre Treffer, auch im Vorrat). `suche` trifft Namen und Kennungen (ohne Groß und Klein)."""
        text = (suche or "").strip().casefold()
        liste = self._nach_kontakt([p for p in self.personen(fuer_claude=fuer_claude) if not text or text in p["name"].casefold()
                                    or any(text in k["wert"].casefold() for k in p["kennungen"])], fuer_claude)
        return liste if nach_kontakt else sorted(liste, key=lambda p: (regeln.name_ordnung(p["name"]), p["id"]))

    def _nach_kontakt(self, personen: list[dict], fuer_claude: bool) -> list[dict]:
        """Je Person {id, name, kanaele, letzter} aus den direkten Unterhaltungen; nach letztem Kontakt, wer keinen hat,
        danach in der mitgegebenen Reihenfolge (so ordnet die Suche ihre Treffer)."""
        kontakte: dict[int, list] = {}
        for z in self.db.execute(
                "SELECT pk.person_id, u.letzte_zeit, k.kanal FROM kennungen pk JOIN beteiligte b ON b.kennung_id = pk.id"
                " JOIN unterhaltungen u ON u.id = b.unterhaltung_id JOIN konten k ON k.id = u.konto_id"
                " WHERE pk.stand IN " + _WIRKSAM + " AND u.anzahl > 0 AND u.art = 'direkt'" + (_FUER_CLAUDE if fuer_claude else "")):
            kontakte.setdefault(z["person_id"], []).append((z["letzte_zeit"], z["kanal"]))
        liste = []
        for p in personen:
            eigene = kontakte.get(p["id"], [])
            liste.append({"id": p["id"], "name": p["name"], "kanaele": sorted({k for _, k in eigene}),
                          "letzter": max((z for z, _ in eigene), default=None)})
        # Wer Kontakt hat, nach dem letzten zuerst; die ohne Kontakt danach, nach Namen (personen() liefert sie schon so).
        mit = sorted((p for p in liste if p["letzter"]), key=lambda p: p["letzter"], reverse=True)
        return mit + [p for p in liste if not p["letzter"]]

    def merkmale(self, fuer_claude: bool = False) -> list[dict]:
        """Alle benutzten Merkmale mit der Zahl der Personen, die sie tragen (zum Auswählen und Filtern)."""
        zeilen = self.db.execute("SELECT m.merkmal, COUNT(*) AS anzahl FROM merkmale m JOIN personen p ON p.id = m.person_id"
                                 " WHERE p.aufgegangen_in IS NULL" + (_PERSON_FUER_CLAUDE if fuer_claude else "")
                                 + " GROUP BY m.merkmal ORDER BY m.merkmal COLLATE NOCASE, m.merkmal")
        return [{"merkmal": z["merkmal"], "anzahl": z["anzahl"]} for z in zeilen]

    def person_aendern(self, person_id: int, daten: dict, wer: str = "ich") -> dict:
        """Ändert Name, Notiz, Merkmale, „Nicht für Claude“ oder „Sofort melden“; nur genannte Felder. Ohne Änderung geschieht nichts."""
        self._nur_ich(wer)
        daten = _nur(daten, {"name", "notiz", "merkmale", "nicht_fuer_claude", "sofort_melden"})
        with self._schreiben() as db:
            z = self._person_zeile(person_id)
            nummer, geaendert = z["id"], False
            if "name" in daten:
                name = regeln.text_lesen(daten["name"], 120, "name", pflicht=True)
                if name != z["name"]:
                    db.execute("UPDATE personen SET name = ?, namensschluessel = ? WHERE id = ?", (name, regeln.namensschluessel(name), nummer))
                    self._vermerken(wer, "person", nummer, "umbenannt", alt=z["name"], neu=name)
                    geaendert = True
            if "notiz" in daten:
                notiz = regeln.notiz_lesen(daten["notiz"], len(z["notiz"]))
                if notiz != z["notiz"]:
                    db.execute("UPDATE personen SET notiz = ? WHERE id = ?", (notiz, nummer))
                    self._vermerken(wer, "person", nummer, "notiz")  # der Text einer Notiz steht nie im Verlauf
                    geaendert = True
            if "merkmale" in daten:
                bisher = self._merkmale(nummer)
                neu = regeln.merkmale_lesen(daten["merkmale"], [m[0] for m in db.execute("SELECT DISTINCT merkmal FROM merkmale")], len(bisher))
                dazu, weg = [m for m in neu if m not in bisher], [m for m in bisher if m not in neu]
                if dazu or weg:
                    db.executemany("DELETE FROM merkmale WHERE person_id = ? AND merkmal = ?", [(nummer, m) for m in weg])
                    db.executemany("INSERT INTO merkmale (person_id, merkmal) VALUES (?, ?)", [(nummer, m) for m in dazu])
                    self._vermerken(wer, "person", nummer, "merkmale", dazu=dazu, weg=weg)
                    geaendert = True
            if "nicht_fuer_claude" in daten:
                ausnahme = _wahr(daten["nicht_fuer_claude"])
                if ausnahme != z["nicht_fuer_claude"]:
                    db.execute("UPDATE personen SET nicht_fuer_claude = ? WHERE id = ?", (ausnahme, nummer))
                    self._vermerken(wer, "person", nummer, "nicht_fuer_claude", wert=bool(ausnahme))
                    geaendert = True
                if ausnahme:  # ausdrücklich gesetzt: bleibt auch stehen, wenn eine Zusammenführung zurückgenommen wird
                    db.execute("UPDATE zusammenfuehrungen SET kennzeichen_fest = 1 WHERE ziel_id = ? AND zurueckgenommen_am = ''"
                               " AND kennzeichen_fest = 0", (nummer,))
            if "sofort_melden" in daten:
                melden = _wahr(daten["sofort_melden"])
                if melden != (z["sofort_melden"] is not None):
                    ab = db.execute("SELECT COALESCE(MAX(id), 0) FROM nachrichten").fetchone()[0] if melden else None
                    db.execute("UPDATE personen SET sofort_melden = ? WHERE id = ?", (ab, nummer))
                    self._vermerken(wer, "person", nummer, "sofort_melden", wert=bool(melden))
                    geaendert = True
            if geaendert:
                db.execute("UPDATE personen SET geaendert = ? WHERE id = ?", (_jetzt(), nummer))
                if "name" in daten:
                    self._vorschlaege_suchen(nummer)
        return self.person(nummer)

    # ---- Personen entstehen von selbst ------------------------------------------------------------------------------

    def _person_entsteht(self, kennung: sqlite3.Row) -> int:
        name, jetzt = self._quellname(kennung) or kennung["wert"], _jetzt()
        nummer = self.db.execute("INSERT INTO personen (id, name, namensschluessel, erstellt, geaendert) VALUES (?, ?, ?, ?, ?)",
                                 (self._nummer_neu("personen"), name, regeln.namensschluessel(name), jetzt, jetzt)).lastrowid
        self.db.execute("UPDATE kennungen SET person_id = ?, stand = 'sicher' WHERE id = ?", (nummer, kennung["id"]))
        self._vermerken("dienst", "person", nummer, "entstanden", kennung={"art": kennung["art"], "wert": kennung["wert"]})
        return nummer

    @staticmethod
    def _quellname(kennung) -> str:
        """Der Name aus der Quelle ohne angehängten Firmennamen (#747); an der Kennung bleibt er, wie er kam."""
        return regeln.ohne_firmenzusatz(kennung["name"], (), [kennung["wert"]] if kennung["art"] == "mail" else ())

    def namen_bereinigen(self) -> dict:
        """Eingangslauf: trennt angehängte Firmennamen von den Namen der Personen (#747, `regeln.ohne_firmenzusatz`), auch wenn ihre Firma
        erst später entstand oder anders heißt. Namen, die der Betreiber gesetzt hat, bleiben. Der Name aus der Quelle bleibt an der
        Kennung, der alte im Verlauf. Zusammengeführt wird dadurch nichts; gleiche Namen werden wie sonst Vorschläge. Antwort: {bereinigt}."""
        db = self.db
        personen = db.execute("SELECT id, name, aufgegangen_in FROM personen").fetchall()
        in_ = {p["id"]: p["aufgegangen_in"] for p in personen}

        def bleibende(nummer: int) -> int:  # Adressen und Firmen einer aufgegangenen Person stehen an der bleibenden
            while in_.get(nummer) is not None:
                nummer = in_[nummer]
            return nummer
        firmen, adressen = {}, {}
        for person, name in db.execute("SELECT fp.person_id, f.name FROM firma_personen fp JOIN firmen f ON f.id = fp.firma_id WHERE f.aufgegangen_in IS NULL"):
            firmen.setdefault(bleibende(person), []).append(name)
        for person, wert in db.execute("SELECT person_id, wert FROM kennungen WHERE art = 'mail' AND person_id IS NOT NULL AND stand IN " + _WIRKSAM):
            adressen.setdefault(person, []).append(wert)
        fest = {z[0] for z in db.execute("SELECT gegenstand_id FROM verlauf WHERE gegenstand = 'person' AND wer = 'ich' AND art IN ('umbenannt', 'angelegt')")}
        neu = [(p["id"], p["name"], name) for p in personen if p["id"] not in fest and (name := regeln.ohne_firmenzusatz(
            p["name"], firmen.get(bleibende(p["id"]), ()), adressen.get(bleibende(p["id"]), ()))) != p["name"]]
        if not neu:
            return {"bereinigt": 0}
        anzahl = 0
        with self._schreiben():
            for nummer, alt, name in neu:
                if not db.execute("UPDATE personen SET name = ?, namensschluessel = ?, geaendert = ? WHERE id = ? AND name = ?",
                                  (name, regeln.namensschluessel(name), _jetzt(), nummer, alt)).rowcount:
                    continue  # inzwischen anders benannt
                self._vermerken("dienst", "person", nummer, "umbenannt", alt=alt, neu=name)
                self._vorschlaege_suchen(nummer)
                anzahl += 1
        return {"bereinigt": anzahl}

    def _kontakte(self, unterhaltung_art: str, kennung_ids: list[int], nachricht_id: int | None = None,
                  absender_id: int | None = None, text: str = "") -> int:
        """Nach dem Aufnehmen einer Nachricht: Aus den Beteiligten werden Personen, soweit die Regeln es vorsehen, und
        der Dienst sucht Gründe für Vorschläge. Gibt die Zahl neuer Personen zurück. Nur innerhalb einer Änderung."""
        if unterhaltung_art not in regeln.KONTAKT_ARTEN:
            return 0
        neue, betroffen = [], set()
        for kennung_id in dict.fromkeys(kennung_ids):
            z = self.db.execute("SELECT kn.*, p.name AS person_name FROM kennungen kn LEFT JOIN personen p ON p.id = kn.person_id"
                                " WHERE kn.id = ?", (kennung_id,)).fetchone()
            if regeln.person_entsteht(unterhaltung_art, z["art"], z["wert"], bool(z["eigen"]), z["stand"], z["person_id"] is not None):
                neue.append(self._person_entsteht(z))
            elif z["person_id"] is not None and z["stand"] == "sicher" and z["name"] and z["person_name"] == z["wert"]:
                # Die Person hieß bisher wie ihre Adresse, weil die Quelle keinen Namen nannte; jetzt gibt es einen.
                self.db.execute("UPDATE personen SET name = ?, namensschluessel = ?, geaendert = ? WHERE id = ?",
                                (name := self._quellname(z), regeln.namensschluessel(name), _jetzt(), z["person_id"]))
                self._vermerken("dienst", "person", z["person_id"], "umbenannt", alt=z["wert"], neu=name)
                betroffen.add(z["person_id"])
        if nachricht_id is not None and absender_id is not None:
            nummern = regeln.signatur_nummern(text, self.landesvorwahl)
            self.db.executemany("INSERT OR IGNORE INTO signaturen (wert, nachricht_id) VALUES (?, ?)", [(n, nachricht_id) for n in nummern])
            absender = self.db.execute("SELECT person_id FROM kennungen WHERE id = ? AND stand IN " + _WIRKSAM, (absender_id,)).fetchone()
            if absender and absender["person_id"] is not None:  # nur diese eine Nachricht prüfen, nicht alle des Absenders
                for nummer in nummern:
                    z = self.db.execute("SELECT person_id FROM kennungen WHERE art = 'telefon' AND wert = ? AND person_id IS NOT NULL"
                                        " AND stand IN " + _WIRKSAM, (nummer,)).fetchone()
                    if z:
                        self._vorschlag(absender["person_id"], z["person_id"], "signatur", belege=[nachricht_id])
        for person_id in dict.fromkeys(neue + sorted(betroffen)):
            self._vorschlaege_suchen(person_id)
        return len(neue)

    def personen_abgleichen(self) -> dict:
        """Holt für vorhandene Daten nach, was sonst beim Aufnehmen geschieht: Personen aus Beteiligten, Nummern aus
        Signaturen, Vorschläge. Gedacht für Daten aus der Zeit vor diesem Paket; ein zweiter Lauf ändert nichts."""
        with self._schreiben() as db:
            vorher = db.execute("SELECT COUNT(*) FROM vorschlaege").fetchone()[0]
            neue = 0
            for art in regeln.KONTAKT_ARTEN:
                ids = [z[0] for z in db.execute(
                    "SELECT DISTINCT b.kennung_id FROM beteiligte b JOIN unterhaltungen u ON u.id = b.unterhaltung_id"
                    " WHERE u.art = ? AND u.anzahl > 0 ORDER BY b.kennung_id", (art,))]
                neue += self._kontakte(art, ids)
            eingehend = db.execute(
                "SELECT n.id, n.text FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
                " WHERE n.richtung = 'eingehend' AND n.absender_id IS NOT NULL AND u.art IN ('direkt', 'gruppe')").fetchall()
            for n in eingehend:
                db.executemany("INSERT OR IGNORE INTO signaturen (wert, nachricht_id) VALUES (?, ?)",
                               [(nummer, n["id"]) for nummer in regeln.signatur_nummern(n["text"], self.landesvorwahl)])
            for z in db.execute("SELECT id FROM personen WHERE aufgegangen_in IS NULL ORDER BY id").fetchall():
                self._vorschlaege_suchen(z["id"])
            return {"personen": neue, "vorschlaege": db.execute("SELECT COUNT(*) FROM vorschlaege").fetchone()[0] - vorher}

    # ---- Vorschläge -------------------------------------------------------------------------------------------------

    def _vorschlag(self, person_1: int, person_2: int, grund: str, wer: str = "dienst", belege=(), text: str = "") -> int | None:
        """Hält fest, dass zwei Personen dieselbe sein könnten. Nichts wird dadurch wirksam. Ein Paar, das der Betreiber
        schon verworfen hat, wird nicht wieder vorgeschlagen (dann kommt nichts zurück)."""
        a, b = sorted((person_1, person_2))
        if a == b or self.db.execute("SELECT COUNT(*) FROM personen WHERE id IN (?, ?) AND aufgegangen_in IS NULL", (a, b)).fetchone()[0] != 2:
            return None
        if self.db.execute("SELECT 1 FROM vorschlaege WHERE person_a = ? AND person_b = ? AND stand IN ('verworfen', 'verschieden')", (a, b)).fetchone():
            return None  # auch ein Paar, das Claude als verschieden zur Seite gelegt hat (#387)
        z = self.db.execute("SELECT id, stand FROM vorschlaege WHERE person_a = ? AND person_b = ? AND grund = ?", (a, b, grund)).fetchone()
        if z is None:
            nummer = self.db.execute("INSERT INTO vorschlaege (id, person_a, person_b, grund, wer, am, text) VALUES (?, ?, ?, ?, ?, ?, ?)",
                                     (self._nummer_neu("vorschlaege"), a, b, grund, wer, _jetzt(), text)).lastrowid
        elif z["stand"] != "offen":
            return None
        else:
            nummer = z["id"]
        for nachricht in belege:  # wenige Belege genügen; nicht jede weitere Mail mit derselben Signatur ist einer
            if self.db.execute("SELECT COUNT(*) FROM vorschlag_belege WHERE vorschlag_id = ?", (nummer,)).fetchone()[0] >= BELEGE_HOECHSTENS:
                break
            self.db.execute("INSERT OR IGNORE INTO vorschlag_belege (vorschlag_id, nachricht_id) VALUES (?, ?)", (nummer, nachricht))
        return nummer

    def _vorschlaege_suchen(self, person_id: int) -> None:
        """Sucht Gründe, diese Person mit einer anderen zusammenzuführen (docs/datenmodell.md): gleicher Name, eine
        Signatur nennt eine bekannte Nummer, Mailadressen unterscheiden sich nur im Zusatz hinter „+“."""
        db = self.db
        p = db.execute("SELECT * FROM personen WHERE id = ? AND aufgegangen_in IS NULL", (person_id,)).fetchone()
        if p is None:
            return
        if p["namensschluessel"]:
            for z in db.execute("SELECT id FROM personen WHERE namensschluessel = ? AND namensschluessel != '' AND id != ? AND aufgegangen_in IS NULL",
                                (p["namensschluessel"], person_id)).fetchall():
                self._vorschlag(person_id, z["id"], "gleicher_name")
        for k in db.execute("SELECT art, wert FROM kennungen WHERE person_id = ? AND stand IN " + _WIRKSAM, (person_id,)).fetchall():
            if k["art"] == "mail":
                grundform = regeln.adresse_grundform(k["wert"])
                lokal, _, domain = grundform.partition("@")
                for z in db.execute(
                        "SELECT wert, person_id FROM kennungen WHERE art = 'mail' AND person_id IS NOT NULL AND person_id != ?"
                        " AND stand IN " + _WIRKSAM + " AND (wert = ? OR (wert >= ? AND wert < ?))",
                        (person_id, grundform, lokal + "+", lokal + ",")).fetchall():  # „,“ folgt in der Ordnung auf „+“
                    if regeln.adresse_grundform(z["wert"]) == grundform:
                        self._vorschlag(person_id, z["person_id"], "adresse_aehnlich")
            elif k["art"] == "telefon":  # Wer nennt diese Nummer in seiner Signatur?
                for z in db.execute(
                        "SELECT s.nachricht_id, ak.person_id FROM signaturen s JOIN nachrichten n ON n.id = s.nachricht_id"
                        " JOIN kennungen ak ON ak.id = n.absender_id WHERE s.wert = ? AND ak.person_id IS NOT NULL"
                        " AND ak.person_id != ? AND ak.stand IN " + _WIRKSAM, (k["wert"], person_id)).fetchall():
                    self._vorschlag(person_id, z["person_id"], "signatur", belege=[z["nachricht_id"]])
        # Und umgekehrt: Nennt eine Signatur dieser Person die Nummer einer anderen?
        for z in db.execute(
                "SELECT s.nachricht_id, tk.person_id FROM kennungen ak JOIN nachrichten n ON n.absender_id = ak.id"
                " JOIN signaturen s ON s.nachricht_id = n.id JOIN kennungen tk ON tk.art = 'telefon' AND tk.wert = s.wert"
                " WHERE ak.person_id = ? AND ak.stand IN " + _WIRKSAM + " AND tk.person_id IS NOT NULL AND tk.person_id != ?"
                " AND tk.stand IN " + _WIRKSAM, (person_id, person_id)).fetchall():
            self._vorschlag(person_id, z["person_id"], "signatur", belege=[z["nachricht_id"]])
        self._linkedin_vorschlaege(p)

    # ---- Abgleich mit LinkedIn-Kontakten (#36): Treffer werden beim Lesen berechnet, gespeichert wird nur Entschiedenes ----

    _EIGENE_KONTAKTE = ("SELECT lk.* FROM kennungen kn JOIN linkedin_kontakte lk ON lk.profil = kn.wert JOIN konten k ON k.id = lk.konto_id"
                        " WHERE kn.art = 'linkedin' AND kn.person_id = ? AND kn.stand IN " + _WIRKSAM)

    def _kontakte_zum_namen(self, schluessel: str, claude: str = "") -> list[tuple[sqlite3.Row, str]]:
        """Kontakte (je Profil einer), deren Name genau oder ähnlich zum Namensschlüssel passt, mit dem Grund."""
        if not schluessel:
            return []
        zeilen, nach_wort = self._kontakte_nach_wort(claude)
        kandidaten = sorted({i for w in regeln.namenswoerter(schluessel) for i in nach_wort.get(w, ())})
        gefunden: dict[str, tuple] = {}
        for z in (zeilen[i] for i in kandidaten):
            if z["profil"] not in gefunden and (grund := regeln.namenstreffer(schluessel, z["namensschluessel"])):
                gefunden[z["profil"]] = (z, grund)
        return list(gefunden.values())

    def _kontakte_nach_wort(self, claude: str) -> tuple[list[sqlite3.Row], dict[str, list[int]]]:
        """Alle Kontakte mit Namensschlüssel (nach Profil geordnet) und je Wort ihre Stellen darin, je Stand einmal (#432): Ein Treffer
        teilt immer ein Wort mit dem Namen (`regeln.namenstreffer`), die übrigen Kontakte muss niemand mit ihm vergleichen."""
        karte = self._merkkarte()
        if karte is not None and ("lk", claude) in karte:
            return karte["lk", claude]
        zeilen = self.db.execute("SELECT lk.* FROM linkedin_kontakte lk JOIN konten k ON k.id = lk.konto_id WHERE lk.namensschluessel != ''"
                                 + claude + " ORDER BY lk.profil, lk.konto_id").fetchall()
        nach_wort: dict[str, list[int]] = {}
        for i, z in enumerate(zeilen):
            for w in regeln.namenswoerter(z["namensschluessel"]):
                nach_wort.setdefault(w, []).append(i)
        if karte is not None:
            karte["lk", claude] = (zeilen, nach_wort)
        return zeilen, nach_wort

    def _profil_person(self, profil: str) -> int | None:
        """Die Person, der das Profil schon gehört (aus Nachrichten oder zugeordnet), sonst nichts."""
        z = self.db.execute("SELECT person_id FROM kennungen WHERE art = 'linkedin' AND wert = ? AND person_id IS NOT NULL AND stand IN "
                            + _WIRKSAM, (profil,)).fetchone()
        return z["person_id"] if z else None

    def _linkedin_vorschlaege(self, p) -> None:
        """Grund `linkedin`: Der Name der Person passt zu einem Kontakt, dessen Profil schon eine andere Person hat. Wer
        selbst ein Profil hat, das ein Kontakt ist, bekommt keine Namensvermutung; geprüft wird dann umgekehrt."""
        if not self._abgleich:
            return
        eigene = self.db.execute(self._EIGENE_KONTAKTE, (p["id"],)).fetchall()
        if not eigene:
            for kontakt, _ in self._kontakte_zum_namen(p["namensschluessel"]):
                andere = self._profil_person(kontakt["profil"])
                if andere is not None and not self._linkedin_abgelehnt(p["id"], kontakt["profil"]):
                    self._vorschlag(p["id"], andere, "linkedin")
            return
        andere = self.db.execute(
            "SELECT id, namensschluessel FROM personen q WHERE namensschluessel != '' AND id != ? AND aufgegangen_in IS NULL AND NOT EXISTS"
            " (SELECT 1 FROM kennungen kn JOIN linkedin_kontakte lk ON lk.profil = kn.wert WHERE kn.art = 'linkedin' AND kn.person_id = q.id"
            " AND kn.stand IN " + _WIRKSAM + ")", (p["id"],)).fetchall()
        for kontakt in eigene:
            for q in andere:
                if (regeln.namenstreffer(q["namensschluessel"], kontakt["namensschluessel"])
                        and not self._linkedin_abgelehnt(q["id"], kontakt["profil"])):
                    self._vorschlag(p["id"], q["id"], "linkedin")

    def _linkedin(self, p, fuer_claude: bool) -> list[dict]:
        """Die LinkedIn-Kontakte einer Person: das eigene Profil, sonst die Treffer nach dem Namen mit ihrem Stand."""
        if not self._abgleich:
            return []
        claude = " AND k.nicht_fuer_claude = 0" if fuer_claude else ""

        def eintrag(k, stand: str, grund: str, mehrdeutig: bool) -> dict:
            return {"profil": k["profil"], "name": k["name"], "verbunden_am": k["verbunden_am"], "stand": stand, "grund": grund,
                    "mehrdeutig": mehrdeutig, **self._einladung(k["konto_id"], k["profil"])}
        eigene: dict[str, dict] = {}
        for k in self.db.execute(self._EIGENE_KONTAKTE + claude + " ORDER BY lk.profil, lk.konto_id", (p["id"],)):
            eigene.setdefault(k["profil"], {**eintrag(k, "bestaetigt", "eigen", False), "adresse": regeln.linkedin_profilverweis(k["profil"])})
        if eigene:
            return list(eigene.values())
        treffer = self._kontakte_zum_namen(p["namensschluessel"], claude)
        return [eintrag(k, "abgelehnt" if self._linkedin_abgelehnt(p["id"], k["profil"]) else "vermutet", grund, len(treffer) > 1)
                for k, grund in treffer]

    def _einladung(self, konto_id: int, profil: str) -> dict:
        """Wer angefragt hat (#687): `anfrage` {richtung ich/person, am, notiz}; fehlt der Schlüssel, ist nichts bekannt."""
        z = self.db.execute("SELECT * FROM linkedin_einladungen WHERE konto_id = ? AND profil = ?", (konto_id, profil)).fetchone()
        return {"anfrage": {"richtung": z["richtung"], "am": z["gesendet_am"], "notiz": z["notiz"]}} if z else {}

    def _linkedin_abgelehnt(self, person_id: int, profil: str) -> bool:
        """„Nein“ gilt: als Zeile in `linkedin_abgelehnt` (auch wenn das Profil erst danach eine eigene Person bekam) oder
        als verworfenes Paar mit der Person des Profils."""
        if self.db.execute("SELECT 1 FROM linkedin_abgelehnt WHERE person_id = ? AND profil = ?", (person_id, profil)).fetchone():
            return True
        andere = self._profil_person(profil)
        if andere is None:
            return False
        a, b = sorted((person_id, andere))
        return bool(self.db.execute("SELECT 1 FROM vorschlaege WHERE person_a = ? AND person_b = ? AND stand = 'verworfen'", (a, b)).fetchone())

    def linkedin_entscheiden(self, person_id: int, profil: str, ja: bool, wer: str = "ich") -> dict:
        """„Ja“ oder „Nein“ des Betreibers zu einem LinkedIn-Kontakt dieser Person. Ja: Hat das Profil schon eine
        eigene Person, geht sie in dieser auf (zurück mit `zusammenfuehrung_zuruecknehmen`), sonst wird das Profil
        zugeordnet (zurück mit `kennung_loesen`). Nein: Das Paar gilt als verworfen; ohne eigene Person wird die Ablehnung
        vermerkt. Ein späteres Ja ersetzt ein Nein. Antwort: die Person."""
        self._nur_ich(wer)
        ja = bool(_wahr(ja))
        art, profil = regeln.kennung_lesen("linkedin", profil, self.landesvorwahl)
        if art != "linkedin":
            raise Fehler("eingabe")
        with self._schreiben() as db:
            person = self._person_zeile(person_id)
            nummer = person["id"]
            kontakt = self._eins("SELECT * FROM linkedin_kontakte WHERE profil = ? ORDER BY konto_id LIMIT 1", profil)
            andere = self._profil_person(profil)
            if andere == nummer:
                if not ja:
                    raise Fehler("eingabe")  # das eigene Profil löst man mit `kennung_loesen`
            elif andere is not None and ja:
                db.execute("DELETE FROM linkedin_abgelehnt WHERE person_id = ? AND profil = ?", (nummer, profil))
                self._zusammenfuehren(person, self._person_zeile(andere), wer)
            elif andere is not None:
                self._vorschlag(nummer, andere, "linkedin", wer)
                a, b = sorted((nummer, andere))
                db.execute("UPDATE vorschlaege SET stand = 'verworfen', entschieden_am = ? WHERE person_a = ? AND person_b = ? AND stand = 'offen'",
                           (_jetzt(), a, b))
                self._vermerken(wer, "person", nummer, "vorschlag_verworfen", mit=andere)
                self._vermerken(wer, "person", andere, "vorschlag_verworfen", mit=nummer)
            elif ja:
                kennung = self._kennung({"art": "linkedin", "wert": profil, "name": kontakt["name"]})
                if kennung["eigen"]:
                    raise Fehler("kennung_eigen")
                db.execute("DELETE FROM linkedin_abgelehnt WHERE person_id = ? AND profil = ?", (nummer, profil))
                self._kennung_geben(nummer, kennung)
                db.execute("UPDATE personen SET geaendert = ? WHERE id = ?", (_jetzt(), nummer))
                self._vermerken(wer, "person", nummer, "kennung_zugeordnet", kennung={"art": "linkedin", "wert": profil})
                self._vorschlaege_suchen(nummer)
            elif db.execute("INSERT OR IGNORE INTO linkedin_abgelehnt (person_id, profil) VALUES (?, ?)", (nummer, profil)).rowcount:
                self._vermerken(wer, "person", nummer, "vorschlag_verworfen", profil=profil)
        return self.person(nummer)

    # ---- LinkedIn-Kontakte ohne Person (#770): in der Suche zu finden, ohne dass aus ihnen eine Person wird --------------

    def _linkedin_kontakt_aus(self, k) -> dict:
        """Was von einem Kontakt bekannt ist; `nachricht`: Sein Profil kommt in einer Unterhaltung vor (etwa einer Gruppe)."""
        da = self.db.execute("SELECT 1 FROM beteiligte b JOIN kennungen kn ON kn.id = b.kennung_id WHERE kn.art = 'linkedin' AND kn.wert = ?",
                             (k["profil"],)).fetchone()
        return {"profil": k["profil"], "name": k["name"], "verbunden_am": k["verbunden_am"], "nachricht": bool(da),
                **self._einladung(k["konto_id"], k["profil"])}

    def _personen_ohne_kontakt(self) -> dict[str, list[tuple[int, str]]]:
        """Je Namenswort die Personen (Nummer, Namensschlüssel) ohne eigenen LinkedIn-Kontakt, je Stand einmal: Nur an ihnen kann
        ein Kontakt als „vermutet“ stehen (`_linkedin`)."""
        karte = self._merkkarte()
        if karte is not None and "lk_personen" in karte:
            return karte["lk_personen"]
        nach_wort: dict[str, list[tuple[int, str]]] = {}
        for q in self.db.execute(
                "SELECT id, namensschluessel FROM personen WHERE namensschluessel != '' AND aufgegangen_in IS NULL AND id NOT IN"
                " (SELECT kn.person_id FROM kennungen kn JOIN linkedin_kontakte lk ON lk.profil = kn.wert WHERE kn.art = 'linkedin'"
                " AND kn.person_id IS NOT NULL AND kn.stand IN " + _WIRKSAM + ")"):
            for w in regeln.namenswoerter(q["namensschluessel"]):
                nach_wort.setdefault(w, []).append((q["id"], q["namensschluessel"]))
        if karte is not None:
            karte["lk_personen"] = nach_wort
        return nach_wort

    def _linkedin_vermutet(self, k, nur_gesperrte: bool = False) -> bool:
        """Steht der Kontakt schon als „vermutet“ an einer Person (`nur_gesperrte`: an einer, die Claude nicht sehen darf)? Ein
        „Falsche Person“ zählt nicht."""
        personen = self._personen_ohne_kontakt()
        kandidaten = {q for w in regeln.namenswoerter(k["namensschluessel"]) for q in personen.get(w, ())}
        return any(regeln.namenstreffer(schluessel, k["namensschluessel"]) and not self._linkedin_abgelehnt(nummer, k["profil"])
                   and (not nur_gesperrte or self._gesperrt(nummer)) for nummer, schluessel in kandidaten)

    def _linkedin_treffer(self, woerter: list[str], fuer_claude: bool, hoechstens: int) -> list[dict]:
        """LinkedIn-Kontakte ohne Person, in deren Name oder Profil alle Wörter stehen, nach Namen geordnet. Es fehlen das eigene
        Profil, Vergessene und wer schon an einer Person steht, auch nur vermutet. Ob jemand an einer Person steht, gilt für
        Claude genauso: Sonst verriete der bloße Kontakt eine Person „Nicht für Claude“. Personen ohne jede Unterhaltung sieht
        Claude nicht; ist ein Kontakt zu einer solchen geworden, bleibt er für Claude darum hier zu finden."""
        if not self._abgleich:
            return []
        gefunden: dict[str, sqlite3.Row] = {}
        for k in self.db.execute(
                "SELECT lk.* FROM linkedin_kontakte lk JOIN konten k ON k.id = lk.konto_id WHERE lk.profil NOT IN (SELECT kn.wert FROM"
                " kennungen kn WHERE kn.art = 'linkedin' AND (kn.eigen = 1 OR kn.stand = 'vergessen' OR (kn.person_id IS NOT NULL"
                " AND kn.stand IN " + _WIRKSAM + (" AND NOT" + _NUR_AUFGENOMMEN if fuer_claude else "") + ")))"
                + (" AND k.nicht_fuer_claude = 0" if fuer_claude else "") + " ORDER BY lk.konto_id"):
            if k["profil"] not in gefunden and _fundstellen(woerter, {"name": [k["name"]], "profil": [k["profil"]]}) is not None:
                gefunden[k["profil"]] = k
        geordnet = sorted(gefunden.values(), key=lambda k: (regeln.vergleichstext(k["name"]), k["profil"]))
        frei = (k for k in geordnet if not self._linkedin_vermutet(k))
        return [self._linkedin_kontakt_aus(k) for k in itertools.islice(frei, hoechstens)]

    def linkedin_suchen(self, text: str, anzahl: int = 20, fuer_claude: bool = False) -> dict:
        """Nur der Bereich `linkedin` von `suche_alles`: {treffer, mehr}. Nur lesen."""
        return _begrenzt(self._linkedin_treffer(regeln.vergleichswoerter(text), fuer_claude, _anzahl(anzahl) + 1), anzahl)

    def linkedin_kontakt(self, profil: str, fuer_claude: bool = False) -> dict:
        """Ein LinkedIn-Kontakt für seine Seite; `person` ist die Nummer der Person, der er schon gehört, sonst nichts. Das eigene
        Profil und Vergessene sind `unbekannt`, für Claude auch Kontakte aus einem verborgenen Konto und solche, die (auch nur
        vermutet) an einer Person stehen, die Claude nicht sehen darf. `nachgeschlagen` wie an der Person (#37), `nachschlagen` nennt
        die Suchwörter davor und ob es gesperrt ist. Nur lesen."""
        art, profil = regeln.kennung_lesen("linkedin", profil, self.landesvorwahl)
        k = self._eins("SELECT lk.* FROM linkedin_kontakte lk JOIN konten k ON k.id = lk.konto_id WHERE lk.profil = ? AND lk.profil NOT IN"
                       " (SELECT wert FROM kennungen WHERE art = 'linkedin' AND (eigen = 1 OR stand = 'vergessen'))"
                       + (" AND k.nicht_fuer_claude = 0" if fuer_claude else "") + " ORDER BY lk.konto_id LIMIT 1", profil)
        person = self._profil_person(profil)
        if fuer_claude:
            nur_aufgenommen = self.db.execute("SELECT 1 FROM kennungen kn WHERE kn.art = 'linkedin' AND kn.wert = ? AND" + _NUR_AUFGENOMMEN, (profil,))
            if person is not None and not nur_aufgenommen.fetchone():
                self._person_zeile(person, fuer_claude=True)
            elif self._linkedin_vermutet(k):
                raise Fehler("unbekannt")
        gesperrt = self._gesperrt(person) if person is not None else self._linkedin_gesperrt(k)
        return {**self._linkedin_kontakt_aus(k), "person": person, "adresse": regeln.linkedin_profilverweis(profil),
                "nachgeschlagen": self._nachgeschlagenes(*self._NACHGESCHLAGEN_PROFIL, profil),
                "nachschlagen": {"name": regeln.ohne_firmenzusatz(k["name"]) or k["name"], "firma": "", "gesperrt": gesperrt}}

    def _linkedin_gesperrt(self, k) -> bool:
        """Zu einem Kontakt ohne Person wird nicht nachgeschlagen, wenn ihn nur Konten „Nicht für Claude“ kennen oder er als
        „vermutet“ an einer verborgenen Person steht: Die Suche läuft über Claude."""
        sichtbar = self.db.execute("SELECT 1 FROM linkedin_kontakte lk JOIN konten k ON k.id = lk.konto_id WHERE lk.profil = ?"
                                   " AND k.nicht_fuer_claude = 0", (k["profil"],)).fetchone()
        return sichtbar is None or self._linkedin_vermutet(k, nur_gesperrte=True)

    # Wie oft eine Kennung schon vorkommt. Steigt die Zahl nach dem Aufnehmen, ist an ihr etwas geschehen.
    _KENNUNG_STELLEN = "SELECT " + " + ".join(f"(SELECT COUNT(*) FROM {t} WHERE {spalte} = :k)" for t, spalte in (
        ("nachrichten", "absender_id"), ("empfaenger", "kennung_id"), ("beteiligte", "kennung_id"), ("termine", "veranstalter_id"),
        ("teilnehmer", "kennung_id"), ("persoenliche_absender", "kennung_id"), ("handgriffe", "absender_id"), ("absender_regeln", "kennung_id")))

    def linkedin_person_anlegen(self, profil: str, wer: str = "ich") -> dict:
        """„In Contacts aufnehmen“ (#770): Aus einem LinkedIn-Kontakt wird eine Person mit fest zugeordnetem Profil. Gehört er schon
        einer, ändert sich nichts. Ein früheres „Falsche Person“ gilt auch gegen die neue Person. Der Vermerk im Verlauf hält
        den Stand davor fest, für „Rückgängig“. Antwort: {person (Nummer), neu}."""
        self._nur_ich(wer)
        with self._schreiben() as db:
            kontakt = self.linkedin_kontakt(profil)
            if kontakt["person"] is not None:
                return {"person": kontakt["person"], "neu": False}
            profil, jetzt = kontakt["profil"], _jetzt()
            name = regeln.ohne_firmenzusatz(kontakt["name"]) or kontakt["name"] or profil
            da = db.execute("SELECT * FROM kennungen WHERE art = 'linkedin' AND wert = ?", (profil,)).fetchone()
            kennung = da or self._kennung({"art": "linkedin", "wert": profil, "name": kontakt["name"]})
            nummer = db.execute("INSERT INTO personen (id, name, namensschluessel, erstellt, geaendert) VALUES (?, ?, ?, ?, ?)",
                                (self._nummer_neu("personen"), name, regeln.namensschluessel(name), jetzt, jetzt)).lastrowid
            self._kennung_geben(nummer, kennung)
            self._vermerken(wer, "person", nummer, "aufgenommen", kennung={"art": "linkedin", "wert": profil}, kennung_neu=da is None,
                            stellen=db.execute(self._KENNUNG_STELLEN, {"k": kennung["id"]}).fetchone()[0])
            db.execute("INSERT INTO vorschlaege (id, person_a, person_b, grund, stand, wer, am, entschieden_am)"
                       " SELECT :id - 1 + row_number() OVER (), min(person_id, :p), max(person_id, :p), 'linkedin', 'verworfen', :wer, :am, :am FROM linkedin_abgelehnt"
                       " WHERE profil = :profil", {"id": self._nummer_neu("vorschlaege"), "p": nummer, "wer": wer, "am": jetzt, "profil": profil})
            self._vorschlaege_suchen(nummer)
        return {"person": nummer, "neu": True}

    def linkedin_person_zuruecknehmen(self, person_id: int, wer: str = "ich") -> dict:
        """„Rückgängig“ nach „In Contacts aufnehmen“ (#770): Die Person verschwindet samt Verlauf und Vorschlägen, der Kontakt ist
        wieder nur ein Kontakt. Nur solange seither nichts an ihr oder dem Profil geschah, sonst `aufnehmen_zurueck`.
        Antwort: {profil}."""
        self._nur_ich(wer)
        with self._schreiben() as db:
            nummer = self._person_zeile(person_id)["id"]
            vermerk = db.execute("SELECT angaben FROM verlauf WHERE gegenstand = 'person' AND gegenstand_id = ? AND art = 'aufgenommen'",
                                 (nummer,)).fetchone()
            angaben = json.loads(vermerk["angaben"]) if vermerk else {}
            kennung = db.execute("SELECT id FROM kennungen WHERE art = 'linkedin' AND wert = ? AND person_id = ?",
                                 (angaben.get("kennung", {}).get("wert"), nummer)).fetchone()
            if kennung is None or db.execute(self._UNBERUEHRT, {"neu": nummer}).fetchone() \
                    or db.execute(self._KENNUNG_STELLEN, {"k": kennung["id"]}).fetchone()[0] != angaben["stellen"]:
                raise Fehler("aufnehmen_zurueck")
            if angaben["kennung_neu"]:
                db.execute("DELETE FROM kennungen WHERE id = ?", (kennung["id"],))
            else:
                db.execute("UPDATE kennungen SET person_id = NULL, stand = '' WHERE id = ?", (kennung["id"],))
            self._person_spurlos(nummer)
        return {"profil": angaben["kennung"]["wert"]}

    def _person_spurlos(self, nummer: int) -> None:
        """Löscht eine eben entstandene Person (nach `_UNBERUEHRT`) samt Verlauf und dem, was im Verlauf anderer und im Protokoll der
        Firmen einzeln auf sie verweist (nicht in der Liste beim Zusammenlegen, die nur mit Zeilen der Firma zusammen wirkt), denn ihre
        Nummer gibt es nicht mehr; Vorschläge hängen an ihr."""
        self.db.execute("DELETE FROM firma_aenderungen WHERE am >= (SELECT erstellt FROM personen WHERE id = :p)"
                        " AND :p IN (json_extract(vorher, '$.person'), json_extract(nachher, '$.person'))", {"p": nummer})
        self._hinweise_ohne({nummer})
        self.db.execute("DELETE FROM verlauf WHERE gegenstand = 'person' AND (gegenstand_id = ? OR json_extract(angaben, '$.mit') = ?)", (nummer, nummer))
        self.db.execute("DELETE FROM personen WHERE id = ?", (nummer,))

    # ---- „Wer ist das?“ (#37) -----------------------------------------------------------------------------------
    # Nachgeschlagen wird nur auf Tipp des Betreibers; hinaus gehen allein Name und Firma. Die Suche selbst ist eine
    # übergebene Funktion `suche(name, firma) -> (ergebnis, gelieferte_urls)`.

    def _gesperrt(self, nummer: int) -> bool:
        """Person mit „Nicht für Claude“ oder im Zweifel verborgen: Zu ihr wird nicht nachgeschlagen."""
        return bool(self.db.execute("SELECT 1 FROM verborgene_personen WHERE id = ?", (nummer,)).fetchone())

    def _vorschlag_nachschlagen(self, z, fuer_claude: bool = False) -> tuple[str, str]:
        """Name der Person und Firma aus ihrer ersten geschäftlichen Mailadresse (für Claude nur aus sichtbaren)."""
        for k in self.db.execute("SELECT kn.wert FROM kennungen kn WHERE kn.person_id = ? AND kn.art = 'mail' AND kn.stand IN " + _WIRKSAM
                                 + (_KENNUNG_FUER_CLAUDE if fuer_claude else "") + " ORDER BY kn.id", (z["id"],)):
            if firma := regeln.firma_aus_adresse(k["wert"]):
                return z["name"], firma
        return z["name"], ""

    def _nachgeschlagen(self, z, fuer_claude: bool) -> dict:
        """Felder für `person()`: das neueste nicht verworfene Ergebnis und der Suchverweis auf LinkedIn."""
        verweis = regeln.linkedin_suchverweis(*self._vorschlag_nachschlagen(z, fuer_claude))
        gefunden = None if fuer_claude and self._gesperrt(z["id"]) else self._nachgeschlagenes(*self._nachschlag_ort(z["id"], fuer_claude), z["id"])
        return {"nachgeschlagen": gefunden, "linkedin_suche": verweis}

    # Wo ein Ergebnis liegt: (Tabelle, Bedingung mit einem Wert). An der Person oder am LinkedIn-Profil (#770).
    _NACHGESCHLAGEN_PERSON = ("nachschlagen", "person_id = ?")
    _NACHGESCHLAGEN_PROFIL = ("linkedin_nachschlagen", "profil = ?")

    def _nachschlag_ort(self, nummer: int, fuer_claude: bool = False) -> tuple[str, str]:
        """Woher das Ergebnis an einer Person kommt: ihr eigenes, sonst das, was vor dem Aufnehmen an ihrem LinkedIn-Profil
        nachgeschlagen wurde (#770). Beides erwartet die Nummer der Person als Wert."""
        if self.db.execute("SELECT 1 FROM nachschlagen WHERE person_id = ? AND stand != 'verworfen'", (nummer,)).fetchone():
            return self._NACHGESCHLAGEN_PERSON
        return ("linkedin_nachschlagen", "profil IN (SELECT kn.wert FROM kennungen kn WHERE kn.person_id = ? AND kn.art = 'linkedin'"
                " AND kn.stand IN " + _WIRKSAM + (_KENNUNG_FUER_CLAUDE if fuer_claude else "") + ")")

    def _nachgeschlagenes(self, tabelle: str, wo: str, wert) -> dict | None:
        """Das neueste nicht verworfene Ergebnis an dieser Stelle."""
        n = self.db.execute(f"SELECT * FROM {tabelle} WHERE {wo} AND stand != 'verworfen' ORDER BY id DESC LIMIT 1", (wert,)).fetchone()
        if n is None:
            return None
        ergebnis = json.loads(n["ergebnis"]) if n["ergebnis"] else {}
        return {"stand": n["stand"], "am": n["am"], "suchwoerter": {"name": n["name"], "firma": n["firma"]},
                **{k: ergebnis.get(k) for k in regeln.NACHSCHLAGEN_ANGABEN}, "unklar": ergebnis.get("unklar", [])}

    def nachschlagen_vorschlag(self, person_id: int, fuer_claude: bool = False) -> dict:
        """Was beim Nachschlagen hinausginge (Name, Firma), der Suchverweis und ob die Person gesperrt ist. Schreibt nichts."""
        z = self._person_zeile(person_id, fuer_claude)
        name, firma = self._vorschlag_nachschlagen(z, fuer_claude)
        return {"name": name, "firma": firma, "linkedin_suche": regeln.linkedin_suchverweis(name, firma),
                "gesperrt": self._gesperrt(z["id"])}

    def nachschlagen(self, person_id: int, name: str, firma: str, suche, wer: str = "ich") -> dict:
        """Schlägt auf Tipp des Betreibers zu einer Person nach. Die Suche erhält nur Name und Firma; ihr Ergebnis wird
        geprüft und als `ungeprueft` gespeichert. Abgelehnt oder fehlgeschlagen: Die Zeile wird verworfen, der Fehler
        weitergegeben. Antwort: die Person."""
        self._nur_ich(wer)
        with self._schreiben() as db:
            nummer = self._person_zeile(person_id)["id"]
            if self._gesperrt(nummer):
                raise Fehler("gesperrt")
            zeile, name, firma = self._nachschlag_beginnen("nachschlagen", "person_id", nummer, name, firma, wer)
            self._vermerken(wer, "person", nummer, "nachgeschlagen", name=name, firma=firma)
        self._nachschlag_ablegen("nachschlagen", zeile, name, firma, suche)
        return self.person(nummer)

    def _nachschlag_beginnen(self, tabelle: str, spalte: str, wert, name, firma, wer: str) -> tuple[int, str, str]:
        """Prüft die Suchwörter und legt die Zeile der laufenden Suche an. Antwort: ihre Nummer und die geprüften Suchwörter."""
        if self.db.execute(f"SELECT 1 FROM {tabelle} WHERE {spalte} = ? AND stand = 'laeuft'", (wert,)).fetchone():
            raise Fehler("laeuft")
        name, firma = regeln.suchwoerter_lesen(name, firma)
        zeile = self.db.execute(f"INSERT INTO {tabelle} (id, {spalte}, am, name, firma, stand, wer) VALUES (?, ?, ?, ?, ?, 'laeuft', ?)",
                                (self._nummer_neu(tabelle), wert, _jetzt(), name, firma, wer)).lastrowid
        return zeile, name, firma

    def _nachschlag_ablegen(self, tabelle: str, zeile: int, name: str, firma: str, suche) -> None:
        """Sucht (außerhalb des Schreibens) und legt das geprüfte Ergebnis als `ungeprueft` ab; scheitert es, ist die Zeile verworfen."""
        try:
            ergebnis, urls = suche(name, firma)
            geprueft = regeln.ergebnis_pruefen(ergebnis, urls)
        except BaseException:
            with self._schreiben() as db:
                db.execute(f"UPDATE {tabelle} SET stand = 'verworfen' WHERE id = ?", (zeile,))
            raise
        with self._schreiben() as db:
            db.execute(f"UPDATE {tabelle} SET stand = 'ungeprueft', ergebnis = ? WHERE id = ?", (json.dumps(geprueft, ensure_ascii=False), zeile))

    def nachschlagen_entscheiden(self, person_id: int, passt: bool, wer: str = "ich") -> dict:
        """„Passt“ oder „Falsche Person“ des Betreibers zum neuesten ungeprüften Ergebnis; „Stimmt nicht“ (passt=False)
        nimmt ohne ungeprüftes Ergebnis das neueste bestätigte zurück (#89). Antwort: die Person."""
        self._nur_ich(wer)
        passt = bool(_wahr(passt))
        with self._schreiben() as db:
            nummer = self._person_zeile(person_id)["id"]
            self._nachschlag_entscheiden(*self._nachschlag_ort(nummer), nummer, passt)
            self._vermerken(wer, "person", nummer, "nachschlagen_bestaetigt" if passt else "nachschlagen_verworfen")
        return self.person(nummer)

    def _nachschlag_entscheiden(self, tabelle: str, wo: str, wert, passt: bool) -> None:
        """Entscheidet über genau das Ergebnis, das `_nachgeschlagenes` zeigt."""
        zeile = self._eins(f"SELECT id, stand FROM {tabelle} WHERE {wo} AND stand != 'verworfen' ORDER BY id DESC LIMIT 1", wert)
        if zeile["stand"] not in (("ungeprueft",) if passt else ("ungeprueft", "bestaetigt")):
            raise Fehler("unbekannt")
        self.db.execute(f"UPDATE {tabelle} SET stand = ? WHERE id = ?", ("bestaetigt" if passt else "verworfen", zeile["id"]))

    def linkedin_nachschlagen(self, profil: str, name: str, firma: str, suche, wer: str = "ich") -> dict:
        """Wie `nachschlagen`, zu einem LinkedIn-Kontakt (#770). Das Ergebnis liegt immer am Profil, auch wenn er während der Suche
        aufgenommen wurde: So geht es mit, und „Rückgängig“ bleibt möglich. Im Verlauf steht nichts, weil er kein Gegenstand mit Nummer ist. Wird er während der Suche vergessen, ist auch das Ergebnis weg. Antwort: der Kontakt."""
        self._nur_ich(wer)
        kontakt = self.linkedin_kontakt(profil)
        if kontakt["nachschlagen"]["gesperrt"]:
            raise Fehler("gesperrt")
        with self._schreiben():
            zeile, name, firma = self._nachschlag_beginnen("linkedin_nachschlagen", "profil", kontakt["profil"], name, firma, wer)
        self._nachschlag_ablegen("linkedin_nachschlagen", zeile, name, firma, suche)
        return self.linkedin_kontakt(profil)

    def linkedin_nachschlagen_entscheiden(self, profil: str, passt: bool, wer: str = "ich") -> dict:
        """Wie `nachschlagen_entscheiden`, zu einem LinkedIn-Kontakt (#770). Antwort: der Kontakt."""
        self._nur_ich(wer)
        passt = bool(_wahr(passt))
        with self._schreiben():
            kontakt = self.linkedin_kontakt(profil)
            if kontakt["person"] is None:
                self._nachschlag_entscheiden(*self._NACHGESCHLAGEN_PROFIL, kontakt["profil"], passt)
        if kontakt["person"] is not None:
            self.nachschlagen_entscheiden(kontakt["person"], passt, wer)
        return self.linkedin_kontakt(profil)

    def _vorschlag_aus(self, z, fuer_claude: bool) -> dict:
        belege = self.db.execute(
            "SELECT n.id FROM vorschlag_belege vb JOIN nachrichten n ON n.id = vb.nachricht_id JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
            " JOIN konten k ON k.id = u.konto_id WHERE vb.vorschlag_id = ?" + (_FUER_CLAUDE if fuer_claude else "") + " ORDER BY n.id", (z["id"],))
        nummern = [b[0] for b in belege]
        personen = [self._person_aus(self.db.execute("SELECT * FROM personen WHERE id = ?", (nummer,)).fetchone(), fuer_claude)
                    for nummer in (z["person_a"], z["person_b"])]
        for person in personen:  # je Adresse: Sammeladresse einer Firma? und, nur für den Betreiber, in wie vielen Unterhaltungen (#415)
            for k in person["kennungen"]:
                k["sammel"] = regeln.sammeladresse(k["art"], k["wert"])
                if not fuer_claude:
                    k["unterhaltungen"] = self.db.execute(
                        "SELECT COUNT(DISTINCT u.id) FROM beteiligte b JOIN kennungen kn ON kn.id = b.kennung_id JOIN unterhaltungen u ON u.id = b.unterhaltung_id"
                        " WHERE kn.person_id = ? AND kn.art = ? AND kn.wert = ? AND u.anzahl > 0", (person["id"], k["art"], k["wert"])).fetchone()[0]
        return {"id": z["id"], "grund": z["grund"], "stand": z["stand"], "wer": z["wer"], "am": z["am"], "text": z["text"],
                "urteil": z["urteil"], "urteil_text": z["urteil_text"], "personen": personen, "belege": nummern,
                "belege_verweise": self._vorschlag_verweise(nummern)}

    def _vorschlag_verweise(self, nachrichten: list[int]) -> list[dict]:
        """Zu den Belegen eines Vorschlags: Zeit, Kanal und Unterhaltung für den Verweis auf der Karte (#389)."""
        return [dict(b) for b in self.db.execute(
            "SELECT n.id, n.zeit, n.unterhaltung_id AS unterhaltung, k.kanal FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
            " JOIN konten k ON k.id = u.konto_id WHERE n.id IN (" + ",".join("?" * len(nachrichten)) + ") ORDER BY n.id", nachrichten)] if nachrichten else []

    # Ein offener Vorschlag steht in der Liste des Betreibers, wenn Claude im Zweifel ist, er von Claude selbst stammt oder Claude ihn nicht sehen darf.
    _BEURTEILT_SQL = (" AND (v.urteil = 'zweifel' OR v.wer = 'claude' OR NOT (EXISTS (SELECT 1 FROM personen p WHERE p.id = x.id" + _PERSON_FUER_CLAUDE
                      + ") AND EXISTS (SELECT 1 FROM personen p WHERE p.id = y.id" + _PERSON_FUER_CLAUDE + ")"
                      " AND (NOT EXISTS (SELECT 1 FROM vorschlag_belege vb WHERE vb.vorschlag_id = v.id) OR EXISTS (SELECT 1 FROM vorschlag_belege vb"
                      " JOIN nachrichten n ON n.id = vb.nachricht_id JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
                      " JOIN konten k ON k.id = u.konto_id WHERE vb.vorschlag_id = v.id" + _FUER_CLAUDE + "))))")

    def vorschlaege(self, stand: str = "offen", person: int | None = None, fuer_claude: bool = False, nummer: int | None = None,
                    nur_beurteilte: bool = False) -> list[dict]:
        """Vorschläge zum Zusammenführen: je Paar und Grund einer, mit beiden Personen und den Belegen (Nummern von
        Nachrichten). Entschieden wird je Paar (`vorschlag_entscheiden`). `nur_beurteilte` ist die Liste des Betreibers (#388): offene
        Vorschläge erreichen ihn erst, wenn Claude sie beurteilt hat und im Zweifel ist (`verschieden` steht in eigener Liste); Vorschläge
        von Claude selbst und solche, die Claude nicht beurteilen darf („Nicht für Claude“), bleiben sichtbar."""
        if stand not in regeln.VORSCHLAG_STAENDE:
            raise Fehler("eingabe")
        sql = ("SELECT v.* FROM vorschlaege v JOIN personen x ON x.id = v.person_a JOIN personen y ON y.id = v.person_b"
               " WHERE v.stand = ?")
        werte: list = [stand]
        if stand == "offen":  # entscheiden lässt sich nur über Personen, die es beide gibt (keine ruht in einer anderen)
            sql += " AND x.aufgegangen_in IS NULL AND y.aufgegangen_in IS NULL"
        if fuer_claude:
            for name in ("x", "y"):
                sql += " AND EXISTS (SELECT 1 FROM personen p WHERE p.id = " + name + ".id" + _PERSON_FUER_CLAUDE + ")"
        if nur_beurteilte and stand == "offen" and not fuer_claude:
            sql += self._BEURTEILT_SQL
        if person is not None:
            gesucht = self._person_zeile(person, fuer_claude)["id"]
            sql, werte = sql + " AND ? IN (v.person_a, v.person_b)", werte + [gesucht]
        if nummer is not None:
            sql, werte = sql + " AND v.id = ?", werte + [nummer]
        if fuer_claude:  # stützt sich ein Vorschlag nur auf Nachrichten, die Claude nicht sehen darf, gibt es ihn für Claude nicht
            sql += (" AND (NOT EXISTS (SELECT 1 FROM vorschlag_belege vb WHERE vb.vorschlag_id = v.id) OR EXISTS (SELECT 1 FROM vorschlag_belege vb"
                    " JOIN nachrichten n ON n.id = vb.nachricht_id JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
                    " JOIN konten k ON k.id = u.konto_id WHERE vb.vorschlag_id = v.id" + _FUER_CLAUDE + "))")
        return [self._vorschlag_aus(z, fuer_claude) for z in self.db.execute(sql + " ORDER BY v.id", werte).fetchall()]

    def zusammenfuehren_vorschlagen(self, person_a: int, person_b: int, daten: dict, wer: str = "claude") -> dict:
        """Claude schlägt vor, zwei Personen zusammenzuführen: nur mit Beleg (Nummern von Nachrichten, auf die sich die
        Vermutung stützt), nur für Personen und Nachrichten, die Claude sehen darf. Wirksam wird dadurch nichts."""
        if wer != "claude":
            raise Fehler("eingabe")
        daten = _nur(daten, {"text", "belege"})
        text = regeln.text_lesen(daten.get("text"), 500, "eingabe")
        belege = _liste(daten.get("belege"))
        if not belege:
            raise Fehler("beleg_fehlt")
        if len(belege) > 20:
            raise Fehler("eingabe")
        with self._schreiben() as db:
            a, b = sorted((self._person_zeile(person_a, True)["id"], self._person_zeile(person_b, True)["id"]))
            if a == b:
                raise Fehler("person_dieselbe")
            for nachricht in belege:
                if not db.execute("SELECT 1 FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id"
                                  " WHERE n.id = ?" + _FUER_CLAUDE, (self._nummer_oder(nachricht, "beleg_unbekannt"),)).fetchone():
                    raise Fehler("beleg_unbekannt")
            nummer = self._vorschlag(a, b, "claude", wer, belege, text)
            if nummer is None:
                raise Fehler("vorschlag_entschieden")
        return self._vorschlag_aus(self._eins("SELECT * FROM vorschlaege WHERE id = ?", nummer), True)

    def vorschlag_beurteilen(self, vorschlag_id, urteil, text, belege=(), wer: str = "claude") -> dict:
        """Claude beurteilt ein offenes Paar „Dieselbe Person?“ (#387, ADR 0004 Grundsatz 9): `dieselbe`, `verschieden` oder `zweifel`,
        mit Begründung (höchstens 500 Zeichen) und Belegen. Die Schranken stehen hier, nicht in der Anweisung an Claude: nie bei
        Personen mit „Nicht für Claude“, nie bei den eigenen Kennungen, nie bei einem verworfenen oder getrennten Paar (auch nicht über
        frühere Zusammenführungen hinweg), nie bei verschiedenen Namen, und `dieselbe` nur mit Belegen, die von beiden Personen
        stammen. `dieselbe` führt sofort zusammen (die ältere Person bleibt), `verschieden` legt das Paar zur Seite, `zweifel` hängt
        den Text an die Karte; beides lässt der Betreiber zu (Entscheiden bzw. „Doch dieselbe Person“). Antwort: {urteil, personen,
        zusammenfuehrung, belege}."""
        if wer != "claude" or urteil not in regeln.VORSCHLAG_URTEILE:
            raise Fehler("eingabe")
        text = regeln.text_lesen(text, 500, "eingabe", pflicht=True)
        belege = self._belege_lesen(belege) if (_liste(belege) or urteil == "dieselbe") else []
        with self._schreiben() as db:
            v = self._eins("SELECT * FROM vorschlaege WHERE id = ?", self._nummer(vorschlag_id))
            if not self.vorschlaege(stand=v["stand"], fuer_claude=True, nummer=v["id"]):
                raise Fehler("unbekannt")  # eine Person ist ausgenommen oder der Vorschlag stützt sich nur auf Verborgenes
            if v["stand"] != "offen":
                raise Fehler("vorschlag_entschieden")
            a, b = v["person_a"], v["person_b"]
            x, y = (self._person_zeile(n, True) for n in (a, b))
            if urteil == "dieselbe":  # nur das Zusammenführen hat Schranken; „verschieden“ und „zweifel“ sind immer erlaubt (#388)
                if self._ist_betreiber(a) or self._ist_betreiber(b) or self._einmal_verworfen(a, b) or not self._sammel_passt(a, b):
                    raise Fehler("beurteilung_gesperrt")
                gruende = {z[0] for z in db.execute("SELECT grund FROM vorschlaege WHERE person_a = ? AND person_b = ? AND stand = 'offen'", (a, b))}
                if not (regeln.namenstreffer(x["namensschluessel"], y["namensschluessel"]) or "linkedin" in gruende):
                    raise Fehler("beurteilung_name")
            self._belege_pruefen(db, belege)
            self._ohne_nachrichtennummern(db, text, belege, (a, b))
            if urteil == "dieselbe":
                if not all(db.execute("SELECT 1 FROM nachrichten n JOIN kennungen kn ON kn.id = n.absender_id WHERE kn.person_id = ?"
                                      " AND kn.stand IN " + _WIRKSAM + " AND n.id IN (" + ",".join("?" * len(belege)) + ")", (p, *belege)).fetchone()
                           for p in (a, b)):
                    raise Fehler("beurteilung_beleg")
                nummer = self._zusammenfuehren(x, y, "claude", "claude", belege, text)
            else:
                nummer = None
                db.execute("UPDATE vorschlaege SET urteil = ?, urteil_text = ?" + (", stand = 'verschieden', entschieden_am = ?" if urteil == "verschieden" else "")
                           + " WHERE person_a = ? AND person_b = ? AND stand = 'offen'",
                           (urteil, text, *((_jetzt(),) if urteil == "verschieden" else ()), a, b))
                for beleg in belege:
                    if db.execute("SELECT COUNT(*) FROM vorschlag_belege WHERE vorschlag_id = ?", (v["id"],)).fetchone()[0] >= BELEGE_HOECHSTENS:
                        break
                    db.execute("INSERT OR IGNORE INTO vorschlag_belege (vorschlag_id, nachricht_id) VALUES (?, ?)", (v["id"], beleg))
                if urteil == "verschieden":
                    self._vermerken(wer, "person", a, "als_verschieden", mit=b)
                    self._vermerken(wer, "person", b, "als_verschieden", mit=a)
        return {"urteil": urteil, "personen": [a, b], "zusammenfuehrung": nummer, "belege": belege}

    # ---- Abwägen im Eingangslauf (#388, Teil 3b von #361) -------------------------------------------------------------

    def beurteilung_offen(self, jetzt: str, anzahl: int) -> list[dict]:
        """Offene Paare „Dieselbe Person?“, die der Eingangslauf Claude zum Abwägen gibt: je Paar einer (älteste zuerst), nur wenn
        Claude beide Personen sehen darf, die Namen zueinander passen (beim Grund `linkedin` genügt der Kontaktname), keine Person der
        Betreiber ist, das Paar nie verworfen oder getrennt wurde und noch kein Urteil (auch kein Zweifel) vorliegt. Das sind
        genau die Paare, bei denen `vorschlag_beurteilen` nicht an einer Schranke scheitert. Paare, die zuletzt versucht wurden
        (Abstand) oder die Höchstzahl der Versuche erreicht haben, fehlen. Je Eintrag {vorschlag, personen, gruende}."""
        paare: dict[tuple[int, int], dict] = {}
        for z in self.db.execute(
                "SELECT v.id, v.person_a, v.person_b, v.grund, v.urteil FROM vorschlaege v JOIN personen x ON x.id = v.person_a JOIN personen y"
                " ON y.id = v.person_b WHERE v.stand = 'offen' AND x.aufgegangen_in IS NULL AND y.aufgegangen_in IS NULL ORDER BY v.id"):
            p = paare.setdefault((z["person_a"], z["person_b"]), {"zeilen": [], "gruende": [], "beurteilt": False})
            p["zeilen"].append(z["id"])
            p["gruende"].append(z["grund"])
            p["beurteilt"] = p["beurteilt"] or bool(z["urteil"])
        ergebnis: list[dict] = []
        for (a, b), p in paare.items():
            if len(ergebnis) >= anzahl:
                break
            if p["beurteilt"]:
                continue
            nummer = next((n for n in p["zeilen"] if self.vorschlaege(fuer_claude=True, nummer=n)), None)
            if nummer is None:
                continue
            versuch = self.db.execute("SELECT wert FROM app_einstellungen WHERE schluessel = ?", (f"beurteilen:{nummer}",)).fetchone()
            if versuch:
                anzahl_versuche, _, zuletzt = versuch[0].partition(";")
                if int(anzahl_versuche) >= BEURTEILEN_VERSUCHE or (
                        self._zeit_lesen(jetzt) - self._zeit_lesen(zuletzt)).total_seconds() < BEURTEILEN_ABSTAND:
                    continue
            ergebnis.append({"vorschlag": nummer, "personen": [a, b], "gruende": sorted(set(p["gruende"]))})
        return ergebnis

    def beurteilung_versuch(self, vorschlag: int, jetzt: str) -> None:
        """Der Eingangslauf vermerkt vor dem Lauf einen Versuch für dieses Paar (nur Zahl und Zeitpunkt)."""
        schluessel = f"beurteilen:{self._nummer(vorschlag)}"
        alt = self.db.execute("SELECT wert FROM app_einstellungen WHERE schluessel = ?", (schluessel,)).fetchone()
        wert = f"{int(alt[0].partition(';')[0]) + 1 if alt else 1};{jetzt}"
        self.db.execute("INSERT INTO app_einstellungen (schluessel, wert, geaendert) VALUES (?, ?, ?)"
                        " ON CONFLICT (schluessel) DO UPDATE SET wert = excluded.wert, geaendert = excluded.geaendert", (schluessel, wert, jetzt))

    def beurteilt(self, vorschlag: int) -> bool:
        """Ist über dieses Paar entschieden (zusammengeführt, zur Seite gelegt, Zweifel gemeldet, vom Betreiber entschieden)?
        Allein die Datenbank sagt es, nicht der Strom von `claude`."""
        z = self.db.execute("SELECT stand, urteil FROM vorschlaege WHERE id = ?", (self._nummer(vorschlag),)).fetchone()
        return z is None or z["stand"] != "offen" or bool(z["urteil"])

    def beurteilung_zahlen(self) -> dict:
        """Nur Zahlen für den Bericht (#388): Zusammenführungen nach fester Regel und von Claude, davon wieder getrennt (die Quote
        „getrennt“ ist das Gütezeichen), von Claude zur Seite gelegt, Zweifel, und die offenen Paare mit zwei bestehenden Personen."""
        d = self.db
        zaehl = lambda sql: d.execute(sql).fetchone()[0]  # noqa: E731
        wer = lambda w, getrennt: zaehl("SELECT COUNT(*) FROM zusammenfuehrungen WHERE wer = '" + w + "'"  # noqa: E731
                                        + (" AND zurueckgenommen_am != ''" if getrennt else ""))
        paare = "SELECT DISTINCT v.person_a, v.person_b FROM vorschlaege v JOIN personen x ON x.id = v.person_a JOIN personen y ON y.id = v.person_b" \
                " WHERE x.aufgegangen_in IS NULL AND y.aufgegangen_in IS NULL AND v.stand = "
        return {"regel": wer("dienst", False), "regel_getrennt": wer("dienst", True), "claude": wer("claude", False),
                "claude_getrennt": wer("claude", True),
                "verschieden": zaehl("SELECT COUNT(*) FROM (" + paare + "'verschieden')"),
                "zweifel": zaehl("SELECT COUNT(*) FROM (" + paare + "'offen' AND v.urteil = 'zweifel')"),
                "offen": zaehl("SELECT COUNT(*) FROM (" + paare + "'offen')"),
                "sichtbar": zaehl("SELECT COUNT(*) FROM (" + paare.replace("v.stand = ", "v.stand = 'offen'" + self._BEURTEILT_SQL + " AND 1 = ") + "1)")}

    def _sammel_domains(self, person_id: int) -> set[str] | None:
        """Die Mail-Domains der Person, wenn sie nur aus Sammeladressen einer Firma besteht (info@, support@, noreply@ …), sonst None."""
        adressen = [z[0] for z in self.db.execute("SELECT wert FROM kennungen WHERE person_id = ? AND art = 'mail' AND stand IN " + _WIRKSAM, (person_id,))]
        if adressen and all(regeln.sammeladresse("mail", w) for w in adressen):
            return {w.partition("@")[2] for w in adressen}
        return None

    def _sammel_passt(self, a: int, b: int) -> bool:
        """Darf `dieselbe` für dieses Paar ergehen? Eine Sammeladresse wird nie einer Person zugeschlagen; zwei Absender derselben Firma
        (nur Sammeladressen, dieselbe Firmen-Domain, kein Freemail) sind derselbe Firmen-Absender (#388)."""
        x, y = self._sammel_domains(a), self._sammel_domains(b)
        if x is None and y is None:
            return True
        return x is not None and y is not None and bool(x & y - set(regeln.FREEMAIL))

    def _nummer_oder(self, wert, code: str) -> int:
        try:
            return self._nummer(wert)
        except Fehler:
            raise Fehler(code) from None

    # ---- Einordnungen von Claude (Einschätzung, Zusammenfassung, Notiz, Merkmal, Zusage) --------------------------

    def _belege_lesen(self, belege) -> list[int]:
        """Belege einer Einordnung: Pflicht, höchstens BELEGE_HOECHSTENS Nummern, jede einmal."""
        belege = _liste(belege)
        if not belege:
            raise Fehler("beleg_fehlt")
        if len(belege) > BELEGE_HOECHSTENS:
            raise Fehler("eingabe")
        return list(dict.fromkeys(self._nummer_oder(b, "beleg_unbekannt") for b in belege))

    def _belege_pruefen(self, db, belege: list[int]) -> None:
        """Jeder Beleg muss eine Nachricht sein, die Claude sehen darf."""
        for nachricht in belege:
            if not db.execute("SELECT 1 FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id"
                              " WHERE n.id = ?" + _FUER_CLAUDE, (nachricht,)).fetchone():
                raise Fehler("beleg_unbekannt")

    def _ohne_nachrichtennummern(self, db, text: str, belege: list[int], personen: tuple[int, ...]) -> None:
        """Claudes Begründung nennt keine Nachrichtennummern (#588): Die Belege stehen als eigene Verweise an der Karte, im Satz
        sind ihre Nummern für den Betreiber nur Rauschen („In 5092 und 4770 …“). Abgelehnt wird eine Zahl, die die Nummer eines
        Belegs oder einer Nachricht aus einer Unterhaltung mit einer der beiden Personen ist; andere Zahlen (Tage, Mengen) bleiben."""
        zahlen = {int(z) for z in re.findall(r"\b\d{1,12}\b", text)}
        if zahlen & set(belege) or (zahlen and db.execute(
                "SELECT 1 FROM nachrichten n JOIN beteiligte bt ON bt.unterhaltung_id = n.unterhaltung_id JOIN kennungen kn ON kn.id = bt.kennung_id"
                " WHERE kn.person_id IN (" + ",".join("?" * len(personen)) + ") AND n.id IN (" + ",".join("?" * len(zahlen)) + ") LIMIT 1",
                (*personen, *zahlen)).fetchone()):
            raise Fehler("beurteilung_nummer")

    def _einordnung_wert(self, art: str, wert: str, angaben) -> tuple[str, str]:
        """Prüft den Wert je Art und die Zusatzangaben (nur bei der Zusage: `bis` als JJJJ-MM-TT); gibt (wert, angaben als JSON)."""
        if art in ("einschaetzung", "zusage") and wert not in (EINSCHAETZUNGEN if art == "einschaetzung" else ZUSAGE_RICHTUNGEN):
            raise Fehler("eingabe")
        if art == "merkmal":
            (wert,) = regeln.merkmale_lesen([wert], [m[0] for m in self.db.execute("SELECT DISTINCT merkmal FROM merkmale")])
        elif art not in ("einschaetzung", "zusage"):
            wert = ""
        angaben = angaben or {}
        if not isinstance(angaben, dict) or set(angaben) - ({"bis"} if art == "zusage" else set()):
            raise Fehler("eingabe")
        if angaben.get("bis") is not None:
            angaben = {"bis": regeln.tag_lesen(angaben["bis"])}
        return wert, json.dumps({k: v for k, v in angaben.items() if v is not None})

    @staticmethod
    def _sichtbar_fuer_claude(db, einordnung_id: int) -> bool:
        """Ob Claude die Einordnung sehen darf: kein Beleg nachträglich ausgenommen (wie bei `einordnungen`, #110)."""
        return not db.execute("SELECT 1 FROM belege bl WHERE bl.einordnung_id = ? AND NOT EXISTS (SELECT 1 FROM nachrichten n"
                              " JOIN unterhaltungen u ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id"
                              " WHERE n.id = bl.nachricht_id" + _FUER_CLAUDE + ")", (einordnung_id,)).fetchone()

    def _zusage_pruefen(self, db, spalte: str, nummer: int, wert: str, text: str) -> None:
        """Eine Zusage ersetzt nie eine frühere: Dubletten (gleiche Richtung, gleicher Text ohne Groß/Klein, offen) und mehr
        als ZUSAGEN_HOECHSTENS offene je Bezug lehnt der Dienst ab. Es zählen nur Zusagen, die Claude sehen darf."""
        offen = [z for z in db.execute(f"SELECT id, wert, text FROM einordnungen WHERE art = 'zusage' AND {spalte}_id = ?"
                                       " AND wer = 'claude' AND stand = 'gilt'", (nummer,)).fetchall()
                 if self._sichtbar_fuer_claude(db, z["id"])]
        if any(z["wert"] == wert and z["text"].casefold() == text.casefold() for z in offen):
            raise Fehler("zusage_doppelt")
        if len(offen) >= ZUSAGEN_HOECHSTENS:
            raise Fehler("zusagen_voll", anzahl=ZUSAGEN_HOECHSTENS)

    def _verworfenes_pruefen(self, db, art: str, spalte: str, nummer: int, wert: str, text: str, belege: list[int]) -> None:
        """Was der Betreiber verworfen hat, legt Claude aus derselben Nachricht nicht erneut an: gleiche Art und gleicher Bezug
        (bei Einschätzung und Merkmal auch gleicher Wert, bei der Zusage gleiche Richtung und gleicher Text) und mindestens
        ein gemeinsamer Beleg. Ein Woher-Text, den der Betreiber leer gespeichert hat (`frei`), sperrt keinen Beleg.
        Es zählen nur verworfene Einträge, die Claude sehen darf (F002)."""
        for z in db.execute(f"SELECT id, wert, text, angaben FROM einordnungen WHERE art = ? AND {spalte}_id = ? AND wer = 'claude'"
                            " AND stand = 'verworfen'", (art, nummer)).fetchall():
            if not self._sichtbar_fuer_claude(db, z["id"]):
                continue
            gleich = {"einschaetzung": z["wert"] == wert, "merkmal": z["wert"].casefold() == wert.casefold(),
                      "zusage": z["wert"] == wert and z["text"].casefold() == text.casefold(),
                      "woher": not json.loads(z["angaben"] or "{}").get("frei")}.get(art, True)
            if gleich and db.execute("SELECT 1 FROM belege WHERE einordnung_id = ? AND nachricht_id IN (" + ",".join("?" * len(belege)) + ")",
                                     (z["id"], *belege)).fetchone():
                raise Fehler("verworfen_bekannt")

    # ---- Hinweis des Betreibers an Claude (#353) ------------------------------------------------------------------

    def hinweis_geben(self, person_id: int, text, wer: str = "ich") -> dict:
        """Der Betreiber sagt Claude, was zu einer Person ergänzt oder richtiggestellt werden soll, auch als Antwort auf Claudes
        Rückfrage (#678: dann im selben Verlauf); ein noch offener früherer Hinweis ohne Änderung und ohne Antwort fällt weg. Nur für
        Personen, die Claude sehen darf."""
        self._nur_ich(wer)
        text = regeln.text_lesen(text, EINORDNUNG_TEXT, "eingabe", pflicht=True)
        with self._schreiben() as db:
            nummer = self._person_zeile(person_id, True)["id"]
            db.execute("DELETE FROM person_hinweise WHERE person_id = ? AND stand = 'offen' AND geaendert = '[]' AND antwort = '' AND vorschlag = '[]'", (nummer,))
            db.execute("UPDATE person_hinweise SET stand = 'erledigt' WHERE person_id = ? AND stand = 'offen'", (nummer,))
            db.execute("INSERT INTO person_hinweise (id, person_id, text, am) VALUES (?, ?, ?, ?)", (self._nummer_neu("person_hinweise"), nummer, text, _jetzt()))
        return self._hinweis_zu(nummer)

    def hinweis_zuruecknehmen(self, hinweis_id: int, wer: str = "ich") -> dict:
        """Nimmt einen offenen Hinweis zurück. Hat Claude daraufhin schon geschrieben, geht das nicht mehr: Er gilt dann als
        erledigt, damit die Änderung gekennzeichnet bleibt."""
        self._nur_ich(wer)
        with self._schreiben() as db:
            nummer = self._nummer(hinweis_id)
            weg = db.execute("DELETE FROM person_hinweise WHERE id = ? AND stand = 'offen' AND geaendert = '[]' AND antwort = '' AND vorschlag = '[]'", (nummer,)).rowcount
            db.execute("UPDATE person_hinweise SET stand = 'erledigt' WHERE id = ? AND stand = 'offen'", (nummer,))
        return {"zurueckgenommen": bool(weg)}

    @staticmethod
    def _hinweis_ort(z) -> tuple[str, int]:
        """Woran ein Hinweis hängt: (Spalte, Nummer), Spalte person_id, firma_id (#680), vorgang_id (#681) oder unterhaltung_id (#682)."""
        return next((sp, z[sp]) for sp in HINWEIS_ORTE if sp in z.keys() and z[sp] is not None)

    def _hinweis_fuer(self, z) -> dict | None:
        """Der jüngste Hinweis dort, wo der Hinweis `z` hängt (Person oder Firma)."""
        return self._hinweis_zu(*reversed(self._hinweis_ort(z)))

    def firma_hinweis_geben(self, firma_id: int, text, wer: str = "ich") -> dict:
        """Wie `hinweis_geben`, zu einer Firma (#680): Der Betreiber sagt Claude, was an der Firma zu ändern ist; ein noch offener früherer
        Hinweis ohne Antwort und ohne Vorschlag fällt weg."""
        self._nur_ich(wer)
        text = regeln.text_lesen(text, EINORDNUNG_TEXT, "eingabe", pflicht=True)
        if not self._firma_hinweise:
            raise Fehler("eingabe")
        with self._schreiben() as db:
            nummer = self._firma_zeile(firma_id)["id"]
            db.execute("DELETE FROM person_hinweise WHERE firma_id = ? AND stand = 'offen' AND geaendert = '[]' AND antwort = '' AND vorschlag = '[]'", (nummer,))
            db.execute("UPDATE person_hinweise SET stand = 'erledigt' WHERE firma_id = ? AND stand = 'offen'", (nummer,))
            db.execute("INSERT INTO person_hinweise (id, firma_id, text, am) VALUES (?, ?, ?, ?)", (self._nummer_neu("person_hinweise"), nummer, text, _jetzt()))
        return self._hinweis_zu(nummer, "firma_id")

    # Je Art eines Vorschlags an der Firma (#680): die Angaben, die Pflicht sind, und die, die es sonst noch geben darf.
    _FIRMA_HINWEIS_ARTEN = {"name": ({"name"}, set()), "bezug": ({"bezug"}, set()), "adresse": ({"adresse"}, set()),
                            "person": ({"person"}, {"rolle"}), "rolle": ({"person", "rolle"}, set()), "loesen": ({"person"}, set()),
                            "zusammenlegen": ({"firma"}, set()), "person_name": ({"person", "name"}, set())}

    def firma_hinweis_vorschlagen(self, hinweis_id, art: str, **angaben) -> dict:
        """Im Lauf zu einem offenen Hinweis an einer Firma (#680): Was Claude an der Firma ändern will (Name, Bezug, eine Adresse dazu,
        Ansprechpartner mit Rolle, Rolle, nicht mehr dabei, eine andere Firma geht darin auf, #741, ein Ansprechpartner heißt anders, #747), prüft der Dienst wie beim Ausführen (samt dem, was zu diesem Hinweis schon
        vorgeschlagen ist), legt es aber nur als Vorschlag ab; erst „Übernehmen“ führt es aus. Ein neuer Vorschlag an derselben Stelle
        ersetzt den früheren (gleiche Art; bei der Adresse dieselbe Domain, bei Personen dieselbe Person, beim Zusammenlegen dieselbe Firma)."""
        pflicht, kann = self._FIRMA_HINWEIS_ARTEN.get(art, (None, None))
        if pflicht is None or not pflicht <= set(angaben) <= pflicht | kann or not self._firma_hinweise:
            raise Fehler("eingabe")
        neu = {"art": art}
        if art == "name":
            neu["name"] = neu["text"] = regeln.text_lesen(angaben["name"], 120, "firma_name", pflicht=True)
        elif art == "bezug":
            if angaben["bezug"] not in FIRMA_BEZUEGE:
                raise Fehler("firma_bezug")
            neu["bezug"] = neu["text"] = angaben["bezug"]
        elif art == "adresse":
            neu["adresse"] = neu["text"] = self._firma_domain(angaben["adresse"])
        with self._schreiben() as db:
            z = db.execute("SELECT firma_id, vorschlag FROM person_hinweise WHERE id = ? AND stand = 'offen' AND firma_id IS NOT NULL",
                           (self._nummer(hinweis_id),)).fetchone()
            if not z:
                raise Fehler("eingabe")
            if "person" in pflicht:
                p = self._person_zeile(angaben["person"], True)  # nie mit einer Person, die Claude nicht sehen darf
                neu["person"], neu["erstellt"] = p["id"], p["erstellt"]
                neu["text"] = p["name"]
                if art == "person_name":
                    neu["name"], neu["alt"] = regeln.text_lesen(angaben["name"], 120, "name", pflicht=True), p["name"]
                    if neu["name"] == p["name"]:
                        raise Fehler("eingabe")
                    if not neu["name"].isprintable() or "→" in neu["name"]:  # die Karte zeigt „alt → neu“, nichts Unsichtbares
                        raise Fehler("name")
                    neu["text"] = f"{p['name']} → {neu['name']}"
                elif art != "loesen":
                    neu["rolle"] = regeln.text_lesen(angaben.get("rolle", ""), 120, "eingabe")
                    neu["text"] += f" · {neu['rolle']}" if neu["rolle"] else ""
            elif art == "zusammenlegen":
                neu.update(self._firma_andere(self._firma_zeile(angaben["firma"])["id"]))
            alt = self._hinweis_ohne_leere(z["vorschlag"])
            gleich = [i for i, v in enumerate(alt) if v["art"] == art and all(v.get(k) == neu.get(k) for k in ("adresse", "person", "firma"))]
            liste = [*alt[:gleich[0]], neu, *alt[gleich[0] + 1:]] if gleich else [*alt, neu]  # ersetzt an seinem Platz, die Reihenfolge bleibt
            if any(v["art"] == "zusammenlegen" for v in liste):  # Adressen zuerst: Nach ihnen hielte neue Post „Rückgängig“ auf (#741)
                liste.sort(key=lambda v: v["art"] != "adresse")
            self._firma_hinweis_sichtbar(liste)
            db.execute("SAVEPOINT probe")
            try:
                for v in liste:
                    self._firma_hinweis_anwenden(z["firma_id"], v)
            finally:
                db.execute("ROLLBACK TO probe")
                db.execute("RELEASE probe")
            db.execute("UPDATE person_hinweise SET vorschlag = ? WHERE id = ?", (json.dumps(liste, ensure_ascii=False), hinweis_id))
        return {"hinweis": hinweis_id, "art": art, "text": neu["text"]}

    def _firma_andere(self, firma: int) -> dict | None:
        """Die andere Firma eines Vorschlags „Zusammenlegen mit“ (#741), wie die Karte sie nennt; None, wenn es sie nicht mehr eigenständig gibt."""
        z = self.db.execute("SELECT id, erstellt FROM firmen WHERE id = ? AND aufgegangen_in IS NULL", (firma,)).fetchone()
        if z is None:
            return None
        f = self.firma(z["id"])
        return {"firma": f["id"], "erstellt": z["erstellt"], "text": " · ".join([f["name"], *f["adressen"]])}

    def _firma_hinweis_sichtbar(self, vorschlag: list[dict]) -> None:
        """Alle Personen eines Vorschlags darf Claude sehen. Geprüft vor der ersten Handlung: Ein neuer Name kann eine Frage „Dieselbe
        Person?“ mit jemandem „nicht für Claude“ auslösen und die Person verbergen; daran darf Claude nichts ablesen (#747)."""
        for v in vorschlag:
            if "person" in v:
                self._person_zeile(v["person"], True)

    def _firma_hinweis_anwenden(self, firma: int, v: dict) -> dict:
        """Führt eine Handlung eines Vorschlags an der Firma aus, über dieselben Methoden wie die Firmenseite (#680). Ob Claude die
        Personen sehen darf, prüft vorher `_firma_hinweis_sichtbar`."""
        if v["art"] == "name":
            return self.firma_umbenennen(firma, v["name"], wer="ich")
        if v["art"] == "bezug":
            return self.firma_bezug_aendern(firma, v["bezug"], wer="ich")
        if v["art"] == "adresse":
            adressen = self.firma(firma)["adressen"]
            if v["adresse"] in adressen:
                raise Fehler("firma_adresse_vergeben")
            return self.firma_adressen_setzen(firma, [*adressen, v["adresse"]], wer="ich")
        if v["art"] == "zusammenlegen":
            if self._firma_andere(v["firma"]) != {k: v[k] for k in ("firma", "erstellt", "text")}:
                raise Fehler("hinweis_geaendert")  # nicht mehr die, die auf der Karte steht: weg, aufgegangen, geändert oder Nummer neu vergeben
            return self.firmen_zusammenlegen(firma, v["firma"], wer="ich")
        p = self._person_zeile(v["person"])
        person = p["id"]
        if v["art"] == "person_name":  # nur Ansprechpartner dieser Firma, über dieselbe Methode wie an der Person (#747)
            self._firma_mitglied(firma, person)
            if p["name"] not in (v["alt"], v["name"]):
                raise Fehler("hinweis_geaendert")  # heißt inzwischen anders als auf der Karte
            return self.person_aendern(person, {"name": v["name"]}, wer="ich")
        if v["art"] == "person":
            return self.firma_person_zuordnen(firma, person, v["rolle"], wer="ich")
        if v["art"] == "rolle":
            return self.firma_rolle_setzen(firma, person, v["rolle"], wer="ich")
        return self.firma_person_loesen(firma, person, wer="ich")

    def unterhaltung_hinweis_geben(self, unterhaltung_id: int, text, wer: str = "ich") -> dict:
        """Wie `hinweis_geben`, zu einer Unterhaltung (#682), nur zu einer, die Claude sehen darf; ein noch offener früherer Hinweis ohne
        Antwort und ohne Vorschlag fällt weg."""
        self._nur_ich(wer)
        text = regeln.text_lesen(text, EINORDNUNG_TEXT, "eingabe", pflicht=True)
        if not self._vorgang_hinweise:
            raise Fehler("eingabe")
        with self._schreiben() as db:
            nummer = self._unterhaltung_zeile(unterhaltung_id, True)["id"]
            db.execute("DELETE FROM person_hinweise WHERE unterhaltung_id = ? AND stand = 'offen' AND geaendert = '[]' AND antwort = ''"
                       " AND vorschlag = '[]'", (nummer,))
            db.execute("UPDATE person_hinweise SET stand = 'erledigt' WHERE unterhaltung_id = ? AND stand = 'offen'", (nummer,))
            db.execute("INSERT INTO person_hinweise (id, unterhaltung_id, text, am) VALUES (?, ?, ?, ?)", (self._nummer_neu("person_hinweise"), nummer, text, _jetzt()))
        return self._hinweis_zu(nummer, "unterhaltung_id")

    # Je Art eines Vorschlags an der Unterhaltung (#682): die Angaben, die es geben muss. Erledigt und Später sind eine Stelle,
    # persönlich und nicht persönlich auch; ein neuer Vorschlag dort ersetzt den früheren an seinem Platz.
    _UNTERHALTUNG_HINWEIS_ARTEN = {"erledigt": set(), "spaeter": {"bis"}, "wartend": set(), "wichtig": set(), "persoenlich": set(),
                                   "nicht_persoenlich": set()}
    _UNTERHALTUNG_HINWEIS_STELLE = {"erledigt": "ablage", "spaeter": "ablage", "persoenlich": "persoenlich", "nicht_persoenlich": "persoenlich"}

    def unterhaltung_hinweis_vorschlagen(self, hinweis_id, art: str, **angaben) -> dict:
        """Im Lauf zu einem offenen Hinweis an einer Unterhaltung (#682): Was Claude mit der Unterhaltung tun will (erledigt, später bis,
        „Ich warte auf Antwort“, Absender wichtig, persönlich, nicht persönlich), prüft der Dienst wie beim Ausführen (samt dem, was zu
        diesem Hinweis schon vorgeschlagen ist), legt es aber nur als Vorschlag ab; erst „Übernehmen“ führt es aus."""
        if not isinstance(art, str) or self._UNTERHALTUNG_HINWEIS_ARTEN.get(art) != set(angaben) or not self._vorgang_hinweise:
            raise Fehler("eingabe")
        neu = {"art": art, "text": ""}
        if art == "spaeter":
            neu["bis"] = neu["text"] = self._spaeter_bis(angaben["bis"])
        with self._schreiben() as db:
            z = db.execute("SELECT unterhaltung_id, vorschlag FROM person_hinweise WHERE id = ? AND stand = 'offen' AND unterhaltung_id IS NOT NULL",
                           (self._nummer(hinweis_id),)).fetchone()
            if not z:
                raise Fehler("eingabe")
            u = self._unterhaltung_zeile(z["unterhaltung_id"], True)["id"]  # nie an einer Unterhaltung, die Claude nicht sehen darf
            stelle = self._UNTERHALTUNG_HINWEIS_STELLE.get(art, art)
            alt = json.loads(z["vorschlag"])
            gleich = [i for i, v in enumerate(alt) if self._UNTERHALTUNG_HINWEIS_STELLE.get(v["art"], v["art"]) == stelle]
            liste = [*alt[:gleich[0]], neu, *alt[gleich[0] + 1:]] if gleich else [*alt, neu]
            db.execute("SAVEPOINT probe")
            try:
                self._unterhaltung_hinweis_anwenden(u, liste)
            finally:
                db.execute("ROLLBACK TO probe")
                db.execute("RELEASE probe")
            db.execute("UPDATE person_hinweise SET vorschlag = ? WHERE id = ?", (json.dumps(liste, ensure_ascii=False), self._nummer(hinweis_id)))
        return {"hinweis": self._nummer(hinweis_id), "art": art, "text": neu["text"]}

    def _unterhaltung_hinweis_anwenden(self, u: int, liste: list[dict]) -> None:
        """Führt die Handlungen eines Vorschlags an der Unterhaltung aus, über dieselben Methoden wie die Seite (#682). Später zuletzt:
        Jeder weitere Handgriff löst ein geltendes Später ab."""
        for v in sorted(liste, key=lambda v: v["art"] == "spaeter"):
            if v["art"] == "wartend":
                self.unterhaltung_wartend(u, True, wer="ich")
            else:
                self.handgriff({"persoenlich": "doch_persoenlich"}.get(v["art"], v["art"]), u, wer="ich", bis=v.get("bis"))

    def _unterhaltung_hinweis_uebernehmen(self, z) -> None:
        """„Übernehmen“ für einen Hinweis zu einer Unterhaltung (#682). Der Hinweis merkt sich für „Rückgängig“ die neuen Handgriffe
        (jüngste zuerst), die Später, die sie abgelöst haben, und ob „Ich warte auf Antwort“ neu gilt; was schon galt, bleibt."""
        db = self.db
        try:
            u = self._unterhaltung_zeile(z["unterhaltung_id"], True)["id"]
        except Fehler:
            raise Fehler("hinweis_nicht_fuer_claude") from None  # wie an der Person (#702): danach gilt der Vorschlag nicht mehr
        seit = db.execute("SELECT COALESCE(MAX(id), 0) FROM handgriffe").fetchone()[0]
        offen = {h[0] for h in db.execute("SELECT id FROM handgriffe WHERE art = 'spaeter' AND zurueck IS NULL")}
        wartend = self.unterhaltung(u)["wartend"]
        self._unterhaltung_hinweis_anwenden(u, json.loads(z["vorschlag"]))
        neu = {"einordnungen": {}, "akten": {}, "geaendert": json.loads(z["geaendert"]),
               "handgriffe": [h[0] for h in db.execute("SELECT id FROM handgriffe WHERE id > ? ORDER BY id DESC", (seit,))],
               "abgeloest": [h[0] for h in db.execute("SELECT id FROM handgriffe WHERE art = 'spaeter' AND zurueck IS NOT NULL AND id <= ?", (seit,))
                             if h[0] in offen], "wartend": not wartend and self.unterhaltung(u)["wartend"], "unterhaltung": u}
        db.execute("UPDATE person_hinweise SET entscheidung = 'uebernommen', uebernommen = ? WHERE id = ?", (json.dumps(neu), z["id"]))

    def _unterhaltung_hinweis_zurueck(self, u: dict, wer: str) -> None:
        """„Rückgängig“ für einen übernommenen Hinweis an einer Unterhaltung (#682): die neuen Handgriffe zurück, abgelöste Später gelten
        wieder, „Ich warte auf Antwort“ fällt weg, wenn er es gesetzt hat. Hat der Betreiber inzwischen selbst etwas zurückgenommen, geht
        das nicht mehr; die umgebende Änderung nimmt dann alles zurück."""
        neu = u.get("handgriffe", [])
        if self.db.execute("SELECT 1 FROM handgriffe WHERE zurueck IS NOT NULL AND id IN (" + ",".join("?" * len(neu)) + ")", neu).fetchone():
            raise Fehler("hinweis_geaendert")  # der Betreiber hat inzwischen selbst etwas davon zurückgenommen
        for nummer in neu:  # was für den ganzen Verlauf in einem Zug gesetzt wurde, geht in einem Zug zurück (#382)
            if self.db.execute("SELECT zurueck FROM handgriffe WHERE id = ?", (nummer,)).fetchone()[0] is None:
                self.handgriff_zuruecknehmen(nummer, wer)
        self.db.executemany("UPDATE handgriffe SET zurueck = NULL WHERE id = ?", [(h,) for h in u.get("abgeloest", [])])
        if u.get("wartend"):
            self.unterhaltung_wartend(u["unterhaltung"], False, wer)

    def vorgang_hinweis_geben(self, vorgang_id: int, text, wer: str = "ich") -> dict:
        """Wie `hinweis_geben`, zu einem Vorgang (#681), den Claude sehen darf: Der Betreiber sagt Claude, was am Vorgang zu ändern ist; ein
        noch offener früherer Hinweis ohne Antwort und ohne Vorschlag fällt weg."""
        self._nur_ich(wer)
        text = regeln.text_lesen(text, EINORDNUNG_TEXT, "eingabe", pflicht=True)
        if not self._vorgang_hinweise:
            raise Fehler("eingabe")
        with self._schreiben() as db:
            nummer = self.vorgang(vorgang_id, fuer_claude=True)["id"]
            db.execute("DELETE FROM person_hinweise WHERE vorgang_id = ? AND stand = 'offen' AND geaendert = '[]' AND antwort = '' AND vorschlag = '[]'", (nummer,))
            db.execute("UPDATE person_hinweise SET stand = 'erledigt' WHERE vorgang_id = ? AND stand = 'offen'", (nummer,))
            db.execute("INSERT INTO person_hinweise (id, vorgang_id, text, am) VALUES (?, ?, ?, ?)", (self._nummer_neu("person_hinweise"), nummer, text, _jetzt()))
        return self._hinweis_zu(nummer, "vorgang_id")

    # Je Art eines Vorschlags am Vorgang (#681): Pflichtangaben und weitere erlaubte. Zusammenlegen fehlt, es lässt sich nicht zurücknehmen.
    _VORGANG_HINWEIS_ARTEN = {"zustand": ({"zustand"}, {"bis"}), "stand": ({"text"}, {"belege"}), "name": ({"name"}, set())}

    def vorgang_hinweis_vorschlagen(self, hinweis_id, art: str, **angaben) -> dict:
        """Im Lauf zu einem offenen Hinweis an einem Vorgang (#681): Zustand (du, andere, ruht mit `bis`, erledigt), „Stand heute“ (die Akte;
        ohne Akte nur mit Beleg) oder Name prüft der Dienst wie beim Ausführen (samt dem, was zu diesem Hinweis schon vorgeschlagen ist),
        legt es aber nur als Vorschlag ab; erst „Übernehmen“ führt es aus. Ein neuer Vorschlag gleicher Art ersetzt den früheren an seinem Platz."""
        pflicht, kann = self._VORGANG_HINWEIS_ARTEN.get(art, (None, None))
        if pflicht is None or not pflicht <= set(angaben) <= pflicht | kann or not self._vorgang_hinweise:
            raise Fehler("eingabe")
        neu = {"art": art}
        if art == "zustand":
            if angaben["zustand"] not in (*ZUSTAENDE, "erledigt"):
                raise Fehler("eingabe")
            neu |= {"text": angaben["zustand"], "zustand": angaben["zustand"], "bis": angaben.get("bis")}
        elif art == "stand":
            neu |= {"text": regeln.text_lesen(angaben["text"], AKTE_TEXT, "eingabe", pflicht=True), "belege": _liste(angaben.get("belege", []))}
        else:
            neu["name"] = neu["text"] = regeln.text_lesen(angaben["name"], VORGANG_NAME, "eingabe", pflicht=True)
        with self._schreiben() as db:
            z = db.execute("SELECT vorgang_id, vorschlag FROM person_hinweise WHERE id = ? AND stand = 'offen' AND vorgang_id IS NOT NULL",
                           (self._nummer(hinweis_id),)).fetchone()
            if not z:
                raise Fehler("eingabe")
            v = self.vorgang(z["vorgang_id"], fuer_claude=True)["id"]
            alt = json.loads(z["vorschlag"])
            gleich = [i for i, x in enumerate(alt) if x["art"] == art]
            liste = [*alt[:gleich[0]], neu, *alt[gleich[0] + 1:]] if gleich else [*alt, neu]
            db.execute("SAVEPOINT probe")
            try:
                for x in liste:
                    self._vorgang_hinweis_anwenden(v, x)
            finally:
                db.execute("ROLLBACK TO probe")
                db.execute("RELEASE probe")
            db.execute("UPDATE person_hinweise SET vorschlag = ? WHERE id = ?", (json.dumps(liste, ensure_ascii=False), hinweis_id))
        return {"hinweis": hinweis_id, "art": art, "text": neu["text"]}

    def _vorgang_hinweis_anwenden(self, v: int, x: dict) -> dict:
        """Führt eine Handlung eines Vorschlags am Vorgang aus, über dieselben Methoden wie die Vorgangsseite (#681). Antwort: was
        „Rückgängig“ dazu braucht."""
        if x["art"] == "name":
            vorher = self.vorgang(v)["name"]
            merk = bool(self.db.execute("SELECT 1 FROM vorgang_merknamen WHERE vorgang_id = ? AND name = ?", (v, x["name"])).fetchone())
            nachher = self.vorgang_umbenennen(v, x["name"])["name"]
            return {"art": "name", "vorher": vorher, "nachher": nachher, "merk": merk}
        if x["art"] == "zustand":
            return {"art": "zustand", "wahl": self.vorgang_zustand_waehlen(v, x["zustand"], x["bis"])["wahl"]["id"]}
        alt = self.db.execute("SELECT id FROM akten WHERE vorgang_id = ? AND stand = 'gilt'", (v,)).fetchone()
        if alt:  # die Akte bekommt eine neue Fassung mit ihren Belegen, wie beim Ändern auf der Seite
            self.akte_aendern("vorgang", v, x["text"])
        else:
            self.akte_schreiben("vorgang", v, x["text"], x["belege"])
        neu = self.db.execute("SELECT id FROM akten WHERE vorgang_id = ? AND stand = 'gilt'", (v,)).fetchone()[0]
        return {"art": "stand", "akte": neu, "vorher": alt and alt[0]}

    def _vorgang_hinweis_uebernehmen(self, z) -> None:
        """„Übernehmen“ für einen Hinweis zu einem Vorgang (#681): jede Handlung über die Methode der Vorgangsseite; was dabei entsteht,
        merkt sich der Hinweis für „Rückgängig“."""
        try:
            v = self.vorgang(z["vorgang_id"], fuer_claude=True)["id"]
        except Fehler as fehler:
            raise Fehler("hinweis_nicht_fuer_claude") from fehler  # wie an der Person (#702); verwerfen geht
        ops = [self._vorgang_hinweis_anwenden(v, x) for x in json.loads(z["vorschlag"])]
        neu = {"einordnungen": {}, "akten": {}, "geaendert": json.loads(z["geaendert"]), "vorgang": [v, ops]}
        self.db.execute("UPDATE person_hinweise SET entscheidung = 'uebernommen', uebernommen = ? WHERE id = ?", (json.dumps(neu), z["id"]))

    def _vorgang_hinweis_zurueck(self, v: int, ops: list[dict], wer: str) -> None:
        """Nimmt die Handlungen eines übernommenen Vorschlags am Vorgang zurück, jüngste zuerst (#681); hat sich seither etwas daran
        geändert, `hinweis_geaendert` (über `_hinweis_handlungen_zurueck`)."""
        db = self.db
        for op in reversed(ops):
            if op["art"] == "name":
                if self.vorgang(v)["name"] != op["nachher"]:
                    raise Fehler("hinweis_geaendert")
                self.vorgang_umbenennen(v, op["vorher"])
                if not op["merk"]:
                    db.execute("DELETE FROM vorgang_merknamen WHERE vorgang_id = ? AND name = ?", (v, op["nachher"]))
            elif op["art"] == "zustand":
                self.vorgang_wahl_zurueck(op["wahl"])
            else:
                a = self._akte_noch_in_kraft(op["akte"])
                if not a:
                    raise Fehler("hinweis_geaendert")
                if op["vorher"] is None:
                    db.execute("UPDATE akten SET stand = 'ersetzt' WHERE id = ?", (a["id"],))
                    self._vermerken(wer, "akte", a["id"], "zurueckgenommen")
                else:
                    alt = db.execute("SELECT * FROM akten WHERE id = ?", (op["vorher"],)).fetchone()
                    self._akte_neue_fassung(db, a, "vorgang_id", alt["text"], alt["wer"], [b[0] for b in db.execute(
                        "SELECT nachricht_id FROM akte_belege WHERE akte_id = ?", (alt["id"],))], "zurueckgenommen")

    def _hinweis_zu(self, person_id: int, spalte: str = "person_id") -> dict | None:
        """Der jüngste Hinweis zu einer Person (oder mit `spalte` firma_id zu einer Firma, #680), wie ihn die Seite zeigt."""
        if not self._hinweise:
            return None
        z = self.db.execute("SELECT id, text, stand, versuche, geaendert, " + ("antwort, vorschlag, entscheidung, uebernommen" if self._hinweis_antwort
                            else "'' AS antwort, '[]' AS vorschlag, '' AS entscheidung, '{}' AS uebernommen")
                            + f" FROM person_hinweise WHERE {spalte} = ?"
                            " ORDER BY stand = 'offen' DESC, id DESC LIMIT 1", (person_id,)).fetchone()
        return z and {**self._hinweis_ausgeben(z), "geaendert": json.loads(z["geaendert"]), "vorschlag": self._vorschlag_zeigen_hinweis(z["vorschlag"])}

    def _hinweis_ausgeben(self, z) -> dict:
        """Die Zeile eines Hinweises ohne das Merkbuch fürs „Rückgängig“. Hat der Betreiber übernommenen Text von Claude später abgelehnt,
        heißt die Entscheidung `nicht_umgesetzt` (#397). Das wird beim Lesen abgeleitet: Wird die Ablehnung zurückgenommen, gilt wieder
        `uebernommen`."""
        zeile = dict(z)
        uebernommen = zeile.pop("uebernommen")
        if zeile["entscheidung"] == "uebernommen" and self._uebernommenes_abgelehnt(json.loads(uebernommen)):
            zeile["entscheidung"] = "nicht_umgesetzt"
        return zeile

    def _uebernommenes_abgelehnt(self, u: dict) -> bool:
        """Ist ein Text, der durch „Übernehmen“ entstand, mit „Stimmt nicht“ oder „Verwerfen“ abgelehnt? Woher und Zusammenfassung stehen
        dann auf `verworfen`, ebenso der Vorschlag neben der eigenen Akte; eine Akte von Claude hinterlässt bei „Stimmt nicht“ ihren Text
        als verworfenen Vorschlag an einer späteren Fassung (oder an sich selbst, wenn nach dem Trennen keine andere da war, #766)."""
        def trifft(abfrage: str, nummern) -> bool:
            return bool(self.db.execute(abfrage + " IN (SELECT value FROM json_each(?))", (json.dumps([int(n) for n in nummern]),)).fetchone())
        return (trifft("SELECT 1 FROM einordnungen WHERE stand = 'verworfen' AND id", u.get("einordnungen", {}))
                or trifft("SELECT 1 FROM akte_vorschlaege WHERE stand = 'verworfen' AND id", u.get("akte_vorschlaege", []))
                or trifft("SELECT 1 FROM akten neu JOIN akten spaeter ON spaeter.person_id = neu.person_id AND spaeter.id >= neu.id"
                          " JOIN akte_vorschlaege v ON v.akte_id = spaeter.id AND v.stand = 'verworfen' AND v.text = neu.text"
                          " WHERE neu.wer = 'claude' AND NOT EXISTS (SELECT 1 FROM akten g WHERE g.person_id = neu.person_id"
                          " AND g.stand = 'gilt' AND g.text = neu.text) AND neu.id", u.get("akten", {})))

    @staticmethod
    def _vorschlag_zeigen_hinweis(vorschlag: str) -> list[dict]:
        """Was die Seite vom Vorschlag zeigt: je Stelle Art und Text (#678), beim Zustand am Vorgang auch `bis` (#681)."""
        return [{"art": v["art"], "text": v["text"], **({"bis": v["bis"]} if v["art"] == "zustand" and v.get("bis") else {})} for v in json.loads(vorschlag)]

    def _hinweis_verlauf(self, person_id: int, spalte: str = "person_id") -> list[dict]:
        """Die letzten HINWEIS_VERLAUF Hinweise zu einer Person (oder mit `spalte` firma_id zu einer Firma, #680) samt Claudes Antwort,
        neueste zuerst (#678), wie die Seite sie zeigt."""
        if not self._hinweis_antwort or (spalte == "firma_id" and not self._firma_hinweise) or (spalte in ("unterhaltung_id", "vorgang_id") and not self._vorgang_hinweise):
            return []
        orte = json.dumps(self._hinweis_orte(spalte, person_id))  # der jüngste eigene bleibt oben: an ihm hängt „Rückgängig“ (#741)
        return [{**self._hinweis_ausgeben(z), "rueckfrage": bool(z["rueckfrage"]), "geaendert": json.loads(z["geaendert"]),
                 "vorschlag": self._vorschlag_zeigen_hinweis(z["vorschlag"])} for z in self.db.execute(
            "SELECT id, text, am, stand, versuche, geaendert, antwort, rueckfrage, antwort_am, vorschlag, entscheidung, uebernommen FROM person_hinweise"
            " WHERE {spalte} IN (SELECT value FROM json_each(?)) ORDER BY id IS (SELECT MAX(id) FROM person_hinweise WHERE {spalte} = ?) DESC, id DESC"
            " LIMIT ?".format(spalte=spalte), (orte, person_id, HINWEIS_VERLAUF))]

    def _hinweis_orte(self, spalte: str, nummer: int) -> list[int]:
        """Wessen Hinweise zum Verlauf gehören: bei einer Firma auch die der in ihr aufgegangenen (#741), sonst nur die eigenen."""
        return self._firma_familie(self._firma_zeile(nummer)["id"]) if spalte == "firma_id" else [nummer]

    def hinweis_vorher(self, hinweis_id: int) -> list[dict]:
        """Für den Lauf: die HINWEIS_VORHER früheren Hinweise derselben Person (oder Firma, #680) mit Antwort, älteste zuerst, je {text,
        antwort, rueckfrage}."""
        z = self.db.execute("SELECT h.* FROM person_hinweise h LEFT JOIN personen p ON p.id = h.person_id WHERE h.id = ?"
                            + _HINWEIS_FUER_CLAUDE, (hinweis_id,)).fetchone()  # nur zu Personen, die Claude sehen darf
        if not z or not self._hinweis_antwort or not self._hinweis_unterhaltung_sichtbar(z):
            return []
        spalte, ort = self._hinweis_ort(z)
        return [{"text": v["text"], "antwort": v["antwort"], "rueckfrage": bool(v["rueckfrage"])} for v in reversed(self.db.execute(
            f"SELECT text, antwort, rueckfrage FROM person_hinweise WHERE {spalte} IN (SELECT value FROM json_each(?)) AND id < ? AND antwort != '' ORDER BY id DESC LIMIT ?",
            (json.dumps(self._hinweis_orte(spalte, ort)), hinweis_id, HINWEIS_VORHER)).fetchall())]

    def _hinweis_unterhaltung_sichtbar(self, z) -> bool:
        """Hängt der Hinweis an einer Unterhaltung (#682), darf Claude ihn nur bearbeiten, solange er sie sehen darf."""
        if "unterhaltung_id" not in z.keys() or z["unterhaltung_id"] is None:
            return True
        try:
            self._unterhaltung_zeile(z["unterhaltung_id"], True)
        except Fehler:
            return False
        return True

    def hinweis_antworten(self, hinweis_id, text, rueckfrage=False) -> dict:
        """Claudes kurze Antwort auf einen offenen Hinweis (#678): was er getan hat, warum nicht, oder eine Rückfrage. Einmal je Hinweis."""
        text = regeln.text_lesen(text, EINORDNUNG_TEXT, "eingabe", pflicht=True)
        if not isinstance(rueckfrage, bool):
            raise Fehler("eingabe")
        with self._schreiben() as db:
            z = db.execute("SELECT antwort FROM person_hinweise h LEFT JOIN personen p ON p.id = h.person_id WHERE h.id = ? AND h.stand = 'offen'"
                           " AND p.aufgegangen_in IS NULL" + _HINWEIS_FUER_CLAUDE, (self._nummer(hinweis_id),)).fetchone()
            if not z or not self._hinweis_unterhaltung_sichtbar(db.execute("SELECT * FROM person_hinweise WHERE id = ?", (self._nummer(hinweis_id),)).fetchone()):
                raise Fehler("eingabe")
            if z["antwort"]:
                raise Fehler("antwort_schon")
            db.execute("UPDATE person_hinweise SET antwort = ?, rueckfrage = ?, antwort_am = ? WHERE id = ?",
                       (text, int(rueckfrage), _jetzt(), self._nummer(hinweis_id)))
        return {"hinweis": self._nummer(hinweis_id), "rueckfrage": rueckfrage}

    def hinweis_vorschlagen(self, hinweis_id, art: str, person, text, belege, saetze=None, **mehr) -> dict:
        """Im Lauf zu einem offenen Hinweis (#678): Was Claude in Woher, Zusammenfassung oder Akte schreiben will, prüft der Dienst wie beim
        Schreiben (samt dem, was zu diesem Hinweis schon vorgeschlagen ist), legt es aber nur als Vorschlag ab; nichts gilt, bis der Betreiber
        übernimmt. Dazu kommen Handlungen (#679): ein Merkmal (`merkmal=`), die Person einer bestehenden Firma zuordnen (`firma=`, `rolle=`)
        und eine andere Person in ihr aufgehen lassen (`andere=`). Ein neuer Vorschlag an derselben Stelle ersetzt den früheren (beim Merkmal
        gleichen Namens, bei der Firma derselben Firma). Antwort: wie beim Schreiben."""
        neu = self._hinweis_vorschlag_lesen(art, person, text, belege, saetze, mehr)
        with self._schreiben() as db:
            z = db.execute("SELECT person_id, vorschlag FROM person_hinweise WHERE id = ? AND stand = 'offen' AND person_id IS NOT NULL",
                           (self._nummer(hinweis_id),)).fetchone()
            if not z:
                raise Fehler("eingabe")
            if art == "zusammenfuehren" and neu["andere"] == z["person_id"]:  # gleich, in welcher Reihenfolge Claude die beiden nennt
                neu["person"], neu["andere"] = neu["andere"], neu["person"]
            if art == "firma":
                neu["text"] = self._firma_zeile(neu["firma"])["name"] + (f" · {neu['rolle']}" if neu["rolle"] else "")
            elif art == "zusammenfuehren":
                andere = self._person_zeile(neu["andere"], True)
                neu["text"], neu["erstellt"] = andere["name"], andere["erstellt"]
            liste = [v for v in self._hinweis_ohne_leere(z["vorschlag"]) if not self._hinweis_gleiche_stelle(v, neu)]
            db.execute("SAVEPOINT probe")
            try:
                for v in [*liste, neu]:
                    ergebnis = self._hinweis_anwenden(hinweis_id, v)
            finally:
                db.execute("ROLLBACK TO probe")
                db.execute("RELEASE probe")
            if ergebnis.get("vorschlag") != "abgelehnt":
                db.execute("UPDATE person_hinweise SET vorschlag = ? WHERE id = ?", (json.dumps([*liste, neu], ensure_ascii=False), hinweis_id))
        return ergebnis

    def _hinweis_vorschlag_lesen(self, art: str, person, text, belege, saetze, mehr: dict) -> dict:
        """Prüft die Angaben eines Vorschlags zu einem Hinweis: je Art genau die, die dazugehören."""
        erlaubt = {"woher": set(), "zusammenfassung": set(), "akte": set(), "merkmal": {"merkmal"}, "firma": {"firma", "rolle"},
                   "zusammenfuehren": {"andere"}}
        if art not in erlaubt or not set(mehr) <= erlaubt[art] or (art != "akte" and saetze is not None):
            raise Fehler("eingabe")
        if art == "merkmal":
            if not isinstance(mehr.get("merkmal"), str):
                raise Fehler("eingabe")
            wert = self._einordnung_wert("merkmal", mehr["merkmal"], None)[0]
            return {"art": art, "person": person, "text": wert, "belege": belege, "merkmal": wert}
        if art == "firma":
            return {"art": art, "person": person, "text": "", "belege": belege, "firma": mehr.get("firma"),
                    "rolle": regeln.text_lesen(mehr.get("rolle", ""), 120, "eingabe")}
        if art == "zusammenfuehren":
            return {"art": art, "person": person, "text": "", "belege": belege, "andere": mehr.get("andere")}
        return {"art": art, "person": person, "text": text, "belege": belege, **({"saetze": saetze} if saetze is not None else {})}

    @staticmethod
    def _hinweis_gleiche_stelle(alt: dict, neu: dict) -> bool:
        if alt["art"] != neu["art"]:
            return False
        if neu["art"] == "merkmal":
            return alt["merkmal"].casefold() == neu["merkmal"].casefold()
        return neu["art"] != "firma" or alt["firma"] == neu["firma"]

    def _hinweis_anwenden(self, hinweis: int, v: dict) -> dict:
        """Wendet einen Vorschlag an, immer an der Person, zu der der Hinweis jetzt gehört (auch nach dem Zusammenführen), über dieselben
        Methoden wie die Web-App."""
        person = self.db.execute("SELECT person_id FROM person_hinweise WHERE id = ?", (hinweis,)).fetchone()[0]
        if v["person"] != person and not self.db.execute("SELECT 1 FROM personen WHERE id = ? AND aufgegangen_in = ?", (v["person"], person)).fetchone():
            raise Fehler("eingabe")  # nur die Person des Hinweises, oder eine, die inzwischen in ihr aufgegangen ist
        if v["art"] == "akte":
            return self.akte_schreiben("person", person, v["text"], v["belege"], hinweis=hinweis, saetze=v.get("saetze"))
        if v["art"] == "merkmal":
            return self.einordnung_setzen("merkmal", {"person": person}, v["merkmal"], "", [], hinweis=hinweis)
        if v["art"] in ("firma", "zusammenfuehren"):
            person = self._person_zeile(person, True)["id"]  # wie beim Schreiben: nur für eine Person, die Claude sehen darf
            self._hinweis_pruefen(self.db, hinweis, v["art"], "person", person)
            if v["art"] == "firma":
                return self.firma_person_zuordnen(self._firma_zeile(v["firma"])["id"], person, v["rolle"], wer="ich")
            andere = self._person_zeile(v["andere"], True)["id"]
            return self.personen_zusammenfuehren(person, andere, wer="ich")
        return self.einordnung_setzen(v["art"], {"person": person}, "", v["text"], v["belege"], hinweis=hinweis)

    def hinweis_uebernehmen(self, hinweis_id, wer: str = "ich") -> dict:
        """„Übernehmen“ (#678): Claudes Vorschlag zu einem Hinweis gilt, über dieselben Wege wie beim Schreiben (gilt inzwischen etwas,
        das dem widerspricht, lehnt der Dienst ab wie dort). Was dabei entsteht, merkt sich der Hinweis für „Rückgängig“."""
        self._nur_ich(wer)
        with self._schreiben() as db:
            z = self._hinweis_entscheidbar(db, hinweis_id, "")
            if not all(self._hinweis_person_noch(z, v) for v in json.loads(z["vorschlag"])):
                raise Fehler("hinweis_person_weg")  # vergessen; ihre Nummer trägt vielleicht jemand anderes (#777). Verwerfen geht
            spalte = self._hinweis_ort(z)[0]
            if spalte != "person_id":
                {"firma_id": self._firma_hinweis_uebernehmen, "unterhaltung_id": self._unterhaltung_hinweis_uebernehmen,
                 "vorgang_id": self._vorgang_hinweis_uebernehmen}[spalte](z)
                return self._hinweis_fuer(z)
            if db.execute("SELECT nicht_fuer_claude FROM personen WHERE id = ?", (z["person_id"],)).fetchone()[0]:
                raise Fehler("hinweis_nicht_fuer_claude")  # #702: nach „Nicht für Claude“ gilt der Vorschlag nicht mehr; verwerfen geht
            seit = db.execute("SELECT COALESCE(MAX(id), 0) FROM verlauf").fetchone()[0]
            seit_akte = db.execute("SELECT COALESCE(MAX(id), 0) FROM akte_vorschlaege").fetchone()[0]  # eine Akte des Betreibers bekommt nur einen Vorschlag
            seit_firma, seit_zusammen = (db.execute(f"SELECT COALESCE(MAX(id), 0) FROM {t}").fetchone()[0] for t in ("firma_aenderungen", "zusammenfuehrungen"))
            db.execute("UPDATE person_hinweise SET stand = 'offen' WHERE id = ?", (z["id"],))  # nur innerhalb dieser Änderung
            paare = [self._paar_stand(db, z["person_id"], v["andere"]) for v in json.loads(z["vorschlag"]) if v["art"] == "zusammenfuehren"]
            for v in json.loads(z["vorschlag"]):
                self._hinweis_anwenden(z["id"], v)
            neu = {"einordnungen": {}, "akten": {}, "geaendert": json.loads(z["geaendert"]), "akte_vorschlaege": [
                a[0] for a in db.execute("SELECT id FROM akte_vorschlaege WHERE id > ?", (seit_akte,))], "firma": [
                a[0] for a in db.execute("SELECT id FROM firma_aenderungen WHERE id > ? ORDER BY id DESC", (seit_firma,))], "zusammenfuehrungen": [
                a[0] for a in db.execute("SELECT id FROM zusammenfuehrungen WHERE id > ? ORDER BY id DESC", (seit_zusammen,))], "paare": paare}
            for g in db.execute("SELECT gegenstand, gegenstand_id, art, angaben FROM verlauf WHERE id > ? AND art IN ('gesetzt', 'ersetzt')", (seit,)):
                angaben = json.loads(g["angaben"])
                if g["gegenstand"] == "einordnung" and g["art"] == "gesetzt":
                    neu["einordnungen"][g["gegenstand_id"]] = angaben.get("ersetzt", [])
                elif g["gegenstand"] == "akte":
                    neu["akten"].setdefault(angaben["durch"] if g["art"] == "ersetzt" else g["gegenstand_id"], None)
                    if g["art"] == "ersetzt":
                        neu["akten"][angaben["durch"]] = g["gegenstand_id"]
            db.execute("UPDATE person_hinweise SET stand = ?, entscheidung = 'uebernommen', uebernommen = ? WHERE id = ?",
                       (z["stand"], json.dumps(neu), z["id"]))
        return self._hinweis_zu(z["person_id"])

    def _firma_hinweis_uebernehmen(self, z) -> None:
        """„Übernehmen“ für einen Hinweis zu einer Firma (#680): jede Handlung über dieselbe Methode wie die Firmenseite; die Änderungen der
        Firma merkt sich der Hinweis für „Rückgängig“ (jüngste zuerst)."""
        vorschlag = json.loads(z["vorschlag"])
        if any(self.db.execute("SELECT 1 FROM personen WHERE id = ? AND nicht_fuer_claude = 1", (v["person"],)).fetchone()
               for v in vorschlag if "person" in v):
            raise Fehler("hinweis_nicht_fuer_claude")  # wie an der Person (#702): danach gilt der Vorschlag nicht mehr; verwerfen geht
        self._firma_hinweis_sichtbar(vorschlag)
        seit, seit_verlauf, *seit_namen = (self.db.execute(f"SELECT COALESCE(MAX(id), 0) FROM {t}").fetchone()[0]
                                           for t in ("firma_aenderungen", "verlauf", "vorschlaege", "zusammenfuehrungen"))
        for v in vorschlag:
            self._firma_hinweis_anwenden(z["firma_id"], v)
        namen = [[g["gegenstand_id"], *(json.loads(g["angaben"])[k] for k in ("alt", "neu"))] for g in self.db.execute(
            "SELECT gegenstand_id, angaben FROM verlauf WHERE id > ? AND gegenstand = 'person' AND art = 'umbenannt'", (seit_verlauf,))]
        neu = {"einordnungen": {}, "akten": {}, "geaendert": json.loads(z["geaendert"]), "firma": [
            a[0] for a in self.db.execute("SELECT id FROM firma_aenderungen WHERE id > ? ORDER BY id DESC", (seit,))], "namen": namen, "seit_namen": seit_namen}
        self.db.execute("UPDATE person_hinweise SET entscheidung = 'uebernommen', uebernommen = ? WHERE id = ?", (json.dumps(neu), z["id"]))

    def hinweis_verwerfen(self, hinweis_id, wer: str = "ich") -> dict:
        """„Verwerfen“ (#678): Claudes Vorschlag zu einem Hinweis gilt nicht; nichts ändert sich."""
        self._nur_ich(wer)
        with self._schreiben() as db:
            z = self._hinweis_entscheidbar(db, hinweis_id, "")
            db.execute("UPDATE person_hinweise SET entscheidung = 'verworfen' WHERE id = ?", (z["id"],))
        return self._hinweis_fuer(z)

    def hinweis_rueckgaengig(self, hinweis_id, wer: str = "ich") -> dict:
        """„Rückgängig“ nach „Übernehmen“ oder „Verwerfen“ (#678): der Stand davor, der Vorschlag wartet wieder. Was Claude übernommen hat,
        weicht dem, was vorher galt; hat sich daran inzwischen etwas geändert, geht das nicht mehr (`hinweis_geaendert`)."""
        self._nur_ich(wer)
        with self._schreiben() as db:
            z = self._hinweis_entscheidbar(db, hinweis_id, None)
            u = json.loads(z["uebernommen"]) if z["entscheidung"] == "uebernommen" else {"einordnungen": {}, "akten": {}, "geaendert": json.loads(z["geaendert"])}
            self._hinweis_handlungen_zurueck(u, wer)
            self._unterhaltung_hinweis_zurueck(u, wer)
            for neu, ersetzt in u["einordnungen"].items():
                if not db.execute("UPDATE einordnungen SET stand = 'zurueck' WHERE id = ? AND stand = 'gilt'", (int(neu),)).rowcount:
                    raise Fehler("hinweis_geaendert")
                db.executemany("UPDATE einordnungen SET stand = 'gilt' WHERE id = ? AND stand = 'ersetzt'", [(e,) for e in ersetzt])
                self._vermerken(wer, "einordnung", int(neu), "zurueckgenommen", hinweis=z["id"])
            for v in u.get("akte_vorschlaege", []):
                if not db.execute("DELETE FROM akte_vorschlaege WHERE id = ? AND stand = 'offen'", (v,)).rowcount:
                    raise Fehler("hinweis_geaendert")
            for neu, alt in u["akten"].items():
                a = self._akte_noch_in_kraft(int(neu))
                if not a:
                    raise Fehler("hinweis_geaendert")
                if alt is None:
                    db.execute("UPDATE akten SET stand = 'ersetzt' WHERE id = ?", (a["id"],))
                    self._vermerken(wer, "akte", a["id"], "zurueckgenommen", hinweis=z["id"])
                else:
                    v = db.execute("SELECT * FROM akten WHERE id = ?", (alt,)).fetchone()
                    self._akte_neue_fassung(db, a, "person_id", v["text"], v["wer"], [b[0] for b in db.execute(
                        "SELECT nachricht_id FROM akte_belege WHERE akte_id = ?", (alt,))], "zurueckgenommen", hinweis=z["id"])
            db.execute("UPDATE person_hinweise SET entscheidung = '', uebernommen = '{}', geaendert = ? WHERE id = ?", (json.dumps(u["geaendert"]), z["id"]))
        return self._hinweis_fuer(z)

    def _hinweis_handlungen_zurueck(self, u: dict, wer: str) -> None:
        """Nimmt Zusammenführung und Firmenzuordnung eines übernommenen Vorschlags zurück, jüngste zuerst (#679). Hat sich seither daran
        etwas geändert, geht das nicht mehr; die umgebende Änderung nimmt dann alles zurück."""
        paare = [p[:2] for p in u.get("paare", [])]  # ohne die mit einer Vergessenen (`_hinweise_ohne`)
        try:
            for nummer in u.get("zusammenfuehrungen", []):
                m = self.db.execute("SELECT ziel_id, quelle_id FROM zusammenfuehrungen WHERE id = ?", (nummer,)).fetchone()
                if m is None or sorted(m) not in paare:  # ging mit der Vergessenen; vor Stufe 77 wurde die Nummer neu vergeben (#784)
                    raise Fehler("firma_zurueck_unmoeglich")
                self._zuruecknehmen(nummer, wer)
            for nummer in u.get("firma", []):
                self.firma_zuruecknehmen(nummer, wer)
            if u.get("namen"):
                self._namen_zurueck(u["namen"], *u["seit_namen"], wer)
            if "vorgang" in u:
                self._vorgang_hinweis_zurueck(*u["vorgang"], wer)
        except Fehler as fehler:
            if fehler.code == "firma_zurueck_unmoeglich":
                raise  # die Person gibt es nicht mehr (#777)
            raise Fehler("hinweis_geaendert") from fehler
        for a, b, zeilen in u.get("paare", []):  # das Paar „Dieselbe Person?“ wie vorher, nicht „getrennt“
            self.db.execute("DELETE FROM vorschlaege WHERE person_a = ? AND person_b = ? AND id NOT IN (" + ",".join("?" * len(zeilen)) + ")",
                            (a, b, *(x["id"] for x in zeilen)))
            self.db.executemany("UPDATE vorschlaege SET stand = :stand, entschieden_am = :entschieden_am, urteil = :urteil,"
                                " urteil_text = :urteil_text WHERE id = :id", zeilen)

    def _namen_zurueck(self, namen: list, seit_frage: int, seit_zusammen: int, wer: str) -> None:
        """Übernommene Namen von Ansprechpartnern zurück (#747), samt der seither offenen Fragen „Dieselbe Person?“, für die es nur wegen
        des neuen Namens einen Grund gab. Heißt jemand inzwischen anders, ist aufgegangen oder ging jemand gleichen Namens in ihm auf,
        geht das nicht mehr. Erst alle Namen, dann die Fragen: Dazwischen können zwei kurz gleich heißen."""
        db = self.db
        for person, alt, neu in namen:
            if not db.execute("SELECT 1 FROM verlauf WHERE gegenstand = 'person' AND gegenstand_id = ? AND art = 'umbenannt'"
                              " AND json_extract(angaben, '$.alt') = ? AND json_extract(angaben, '$.neu') = ?", (person, alt, neu)).fetchone():
                raise Fehler("firma_zurueck_unmoeglich")  # mit der Person ging ihr Verlauf; ihre Nummer trägt vielleicht jemand anderes (#777)
            if self._person_zeile(person)["name"] != neu or db.execute(
                    "SELECT 1 FROM zusammenfuehrungen z JOIN personen q ON q.id = z.quelle_id WHERE z.id > ? AND z.ziel_id = ?"
                    " AND z.zurueckgenommen_am = '' AND q.namensschluessel = ?", (seit_zusammen, person, regeln.namensschluessel(neu))).fetchone():
                raise Fehler("hinweis_geaendert")
        for person, alt, neu in namen:
            db.execute("UPDATE personen SET name = ?, namensschluessel = ?, geaendert = ? WHERE id = ?", (alt, regeln.namensschluessel(alt), _jetzt(), person))
            self._vermerken(wer, "person", person, "umbenannt", alt=neu, neu=alt)
        for person, _, _ in namen:
            db.execute("DELETE FROM vorschlaege WHERE id > ? AND stand = 'offen' AND grund = 'gleicher_name' AND ? IN (person_a, person_b) AND"
                       " (SELECT namensschluessel FROM personen WHERE id = person_a) != (SELECT namensschluessel FROM personen WHERE id = person_b)",
                       (seit_frage, person))
            self._vorschlaege_suchen(person)

    def _hinweise_ohne(self, personen: set[int]) -> None:
        """Nimmt Nummern, Namen und Rollen gleich gelöschter Personen aus Vorschlag und Merkbuch der Hinweise (#777), denn die gibt es
        nicht mehr. Die Stelle bleibt leer stehen: Was sie betraf, lässt sich nicht mehr übernehmen oder zurücknehmen."""
        if not self._hinweis_antwort:
            return

        def leer(v: dict) -> dict:
            if v["art"] == "zusammenfuehren":
                return {"art": v["art"], "person": v["person"], "text": "", "belege": [], "andere": None}
            return {"art": v["art"], "person": None, "text": ""}

        for h in self.db.execute("SELECT id, vorschlag, uebernommen FROM person_hinweise WHERE vorschlag != '[]'").fetchall():
            vorschlag, u = json.loads(h["vorschlag"]), json.loads(h["uebernommen"])
            neu = [leer(v) if v.get(_HINWEIS_PERSON.get(v["art"])) in personen else v for v in vorschlag]
            u_neu = dict(u)
            if "namen" in u:
                u_neu["namen"] = [[None, "", ""] if n[0] in personen else n for n in u["namen"]]
            if "paare" in u:  # mit Claudes Urteil in Worten
                u_neu["paare"] = [p for p in u["paare"] if not personen & set(p[:2])]
            if (neu, u_neu) != (vorschlag, u):
                self.db.execute("UPDATE person_hinweise SET vorschlag = ?, uebernommen = ? WHERE id = ?",
                                (json.dumps(neu, ensure_ascii=False), json.dumps(u_neu), h["id"]))

    @staticmethod
    def _hinweis_ohne_leere(vorschlag: str) -> list[dict]:
        """Der bisherige Vorschlag eines laufenden Hinweises ohne das, was jemanden betraf, der seither vergessen wurde (#777)."""
        return [v for v in json.loads(vorschlag) if v.get(_HINWEIS_PERSON.get(v["art"]), 0) is not None]

    def _hinweis_person_noch(self, z, v: dict) -> bool:
        """Gibt es, wen der Vorschlag `v` des Hinweises `z` nennt, noch? Wer erst danach entstand, trägt nur die Nummer (#777). Vorschläge von
        davor nennen nicht, wann die Person entstand; dann zählt Claudes Antwort, ohne Antwort der Hinweis."""
        if v["art"] not in _HINWEIS_PERSON:
            return True
        p = self.db.execute("SELECT erstellt FROM personen WHERE id = ?", (v[_HINWEIS_PERSON[v["art"]]],)).fetchone()
        return bool(p) and (p[0] == v["erstellt"] if "erstellt" in v else p[0] <= (z["antwort_am"] or z["am"]))

    @staticmethod
    def _paar_stand(db, person: int, andere: int) -> list:
        """Vor dem Übernehmen eines Zusammenführens (#679): [a, b, Stand der Zeilen des Paares], damit „Rückgängig“ ihn wiederherstellt."""
        a, b = sorted((person, andere))
        return [a, b, [dict(z) for z in db.execute("SELECT id, stand, entschieden_am, urteil, urteil_text FROM vorschlaege"
                                                    " WHERE person_a = ? AND person_b = ?", (a, b))]]

    def _hinweis_entscheidbar(self, db, hinweis_id, entscheidung: str | None):
        """Ein Hinweis mit Vorschlag, dessen Lauf vorbei ist; `entscheidung` '' (noch offen) oder None (schon entschieden)."""
        z = db.execute("SELECT * FROM person_hinweise WHERE id = ? AND stand != 'offen' AND vorschlag != '[]'", (self._nummer(hinweis_id),)).fetchone()
        if not z:
            raise Fehler("unbekannt")
        if (z["entscheidung"] == "") != (entscheidung == ""):
            raise Fehler("hinweis_geaendert")
        return z

    def hinweise_faellig(self, jetzt: str, anzahl: int) -> list[dict]:
        """Offene Hinweise, deren nächster Versuch fällig ist, älteste zuerst, je {nummer, person, text} oder zu einer Firma (#680)
        {nummer, firma, text}."""
        if not self._hinweise:
            return []
        zeilen = [dict(z) for z in self.db.execute(
            "SELECT h.id AS nummer, h.person_id AS person, h.text FROM person_hinweise h JOIN personen p ON p.id = h.person_id"
            " WHERE h.stand = 'offen' AND h.naechster <= ? AND p.aufgegangen_in IS NULL" + _PERSON_FUER_CLAUDE
            + " ORDER BY h.id LIMIT ?", (jetzt, anzahl))]
        for spalte, schluessel, bedingung in self._hinweis_faellig_orte():
            zeilen += [dict(z) for z in self.db.execute(
                f"SELECT h.id AS nummer, h.{spalte} AS {schluessel}, h.text FROM person_hinweise h WHERE h.{spalte} IS NOT NULL"
                f" AND h.stand = 'offen' AND h.naechster <= ?{bedingung} ORDER BY h.id LIMIT ?", (jetzt, anzahl))]
        return sorted(zeilen, key=lambda z: z["nummer"])[:anzahl]

    def _hinweis_faellig_orte(self) -> list[tuple[str, str, str]]:
        """Je Stelle außer der Person, an der ein Hinweis hängen kann: (Spalte, Schlüssel in `hinweise_faellig`, Bedingung an h, die
        Claude den Hinweis bearbeiten lässt). Vorgang (#681) und Unterhaltung (#682) tragen sich hier ein."""
        orte = [("firma_id", "firma", "")] if self._firma_hinweise else []
        if self._vorgang_hinweise:
            orte.append(("unterhaltung_id", "unterhaltung", _HINWEIS_UNTERHALTUNG_FUER_CLAUDE))
        if self._vorgang_hinweise:  # nur an einem Vorgang, den Claude sehen darf (#681)
            orte.append(("vorgang_id", "vorgang", " AND EXISTS (SELECT 1 FROM vorgaenge v WHERE v.id = h.vorgang_id AND v.aufgegangen_in IS NULL"
                         + self._VORGANG_SICHTBAR + ")"))
        return orte

    def hinweis_vormerken(self, hinweis_id: int, jetzt: str) -> bool:
        """Vor dem Lauf: Auch ein Absturz wiederholt ihn nicht sofort. False, wenn ihn inzwischen ein anderer Lauf übernommen hat
        (Durchgang und sofortiger Lauf nach der Eingabe, #678)."""
        with self._schreiben() as db:
            return bool(db.execute("UPDATE person_hinweise SET naechster = ? WHERE id = ? AND stand = 'offen' AND naechster <= ?",
                                   (_minuten_spaeter(jetzt, HINWEIS_PAUSE), hinweis_id, jetzt)).rowcount)

    def hinweis_lauf(self, hinweis_id: int, gelungen: bool, jetzt: str, person: int | None = None) -> str | None:
        """Nach dem Lauf: Hat Claude etwas geschrieben oder geantwortet, ist der Hinweis erledigt (auch wenn der Lauf danach scheiterte); lief
        er durch, ohne etwas zu schreiben, ist er nicht eingearbeitet; sonst folgt ein neuer Versuch mit wachsendem Abstand,
        nach HINWEIS_VERSUCHE ist Schluss. Wanderte er während des Laufs zu einer anderen Person (`person`: die des Laufs),
        läuft er dort erneut. Gibt den neuen Stand (None: inzwischen zurückgenommen)."""
        with self._schreiben() as db:
            z = db.execute("SELECT person_id, stand, geaendert, versuche, " + ("antwort || vorschlag AS antwort" if self._hinweis_antwort
                           else "'' AS antwort") + " FROM person_hinweise WHERE id = ?", (hinweis_id,)).fetchone()
            if not z or z["stand"] != "offen":
                return z and z["stand"]
            z = {**dict(z), "antwort": z["antwort"] not in ("", "[]")}  # eine Antwort oder ein Vorschlag (#678)
            if not json.loads(z["geaendert"]) and not z["antwort"] and person not in (None, z["person_id"]):
                db.execute("UPDATE person_hinweise SET naechster = '' WHERE id = ?", (hinweis_id,))
                return "offen"
            versuche = z["versuche"] + (not gelungen)
            stand = ("erledigt" if json.loads(z["geaendert"]) or z["antwort"] else
                     "nicht_eingearbeitet" if gelungen or versuche >= HINWEIS_VERSUCHE else "offen")
            db.execute("UPDATE person_hinweise SET stand = ?, versuche = ?, naechster = ? WHERE id = ?",
                       (stand, versuche, _minuten_spaeter(jetzt, min(5 * versuche, 60)) if stand == "offen" else "", hinweis_id))
        return stand

    def _hinweis_pruefen(self, db, hinweis: int, art: str, spalte: str, person: int) -> list[str]:
        """Ein Hinweis trägt nur Woher, Zusammenfassung, Akte und die Handlungen aus #679 der Person, für die er offen ist. Gibt, was schon
        geschrieben ist."""
        z = None
        if art in ("woher", "zusammenfassung", "akte", "merkmal", "firma", "zusammenfuehren") and spalte == "person":
            z = db.execute("SELECT geaendert FROM person_hinweise WHERE id = ? AND person_id = ? AND stand = 'offen'",
                           (self._nummer(hinweis), person)).fetchone()
        if not z:
            raise Fehler("eingabe")
        return json.loads(z["geaendert"])

    @staticmethod
    def _woher_einmal(db, person: int, woher: str | None, akte: str | None) -> None:
        """Woher und Akte aus demselben Hinweis sagen nie dasselbe (#640): sonst `woher_doppelt`, und Claude schreibt die Akte ohne den Satz."""
        name = db.execute("SELECT name FROM personen WHERE id = ?", (person,)).fetchone()[0]
        if woher and akte and regeln.wiederholt_aussage(akte, woher, name):
            raise Fehler("woher_doppelt")

    @staticmethod
    def _hinweis_geschrieben(db, hinweis: int, geschrieben: list[str], art: str) -> None:
        db.execute("UPDATE person_hinweise SET geaendert = ? WHERE id = ?", (json.dumps(list(dict.fromkeys([*geschrieben, art]))), hinweis))

    def einordnung_setzen(self, art: str, bezug: dict, wert: str, text: str, belege, wer: str = "claude",
                          angaben: dict | None = None, hinweis: int | None = None) -> dict:
        """Claude ordnet etwas ein: gilt sofort, nur mit Beleg (Nummern von Nachrichten, die Claude sehen darf) und nur
        für eine Unterhaltung oder Person, die Claude sehen darf. Bezug: {"unterhaltung": n} oder {"person": n}. Eine
        frühere Einordnung von Claude gleicher Art und gleichen Bezugs (beim Merkmal: gleichen Werts), die Claude sehen
        darf, wird ersetzt, eine
        Zusage (wert = Richtung, angaben = {"bis": …}) ersetzt nie; Einordnungen des Betreibers bleiben, wie sie sind.
        Notiz und Merkmale der Person selbst ändern sich nie. Einen Woher-Text schreibt Claude nur einmal: Gilt schon einer
        (von Claude oder vom Betreiber), lehnt der Dienst mit `schon_da` ab. Mit `hinweis` (offener Hinweis des Betreibers zu
        dieser Person, #353) gilt dessen Aussage als Beleg: `belege` darf leer sein, ein Woher-Text von Claude wird ersetzt und
        Verworfenes sperrt nicht; ein selbst geschriebener Woher-Text bleibt."""
        if wer != "claude" or art not in EINORDNUNG_BEZUEGE or not isinstance(bezug, dict) or len(bezug) != 1:
            raise Fehler("eingabe")
        (spalte, ziel), = bezug.items()
        if spalte not in EINORDNUNG_BEZUEGE[art]:
            raise Fehler("eingabe")
        text = regeln.text_lesen(text, EINORDNUNG_TEXT, "eingabe", pflicht=art in ("zusammenfassung", "notiz", "zusage", "woher"))
        wert, angaben = self._einordnung_wert(art, wert, angaben)
        belege = self._belege_lesen(belege) if hinweis is None or _liste(belege) else []
        with self._schreiben() as db:
            nummer = (self._unterhaltung_zeile(ziel, True) if spalte == "unterhaltung" else self._person_zeile(ziel, True))["id"]
            self._belege_pruefen(db, belege)
            geschrieben = None
            if hinweis is not None:
                geschrieben = self._hinweis_pruefen(db, hinweis, art, spalte, nummer)
                angaben = json.dumps({**json.loads(angaben), "hinweis": hinweis})
                if art == "woher" and "akte" in geschrieben:
                    self._woher_einmal(db, nummer, text, (db.execute(
                        "SELECT text FROM akten WHERE person_id = ? AND stand = 'gilt' AND wer = 'claude'", (nummer,)).fetchone() or [None])[0])
            if art == "woher" and db.execute("SELECT 1 FROM einordnungen WHERE art = 'woher' AND person_id = ? AND stand = 'gilt'"
                                             + (" AND wer = 'ich'" if hinweis is not None else ""), (nummer,)).fetchone():
                raise Fehler("schon_da")  # ein geltender Woher-Text bleibt; nur ein Hinweis darf den von Claude ersetzen
            if hinweis is None:
                self._verworfenes_pruefen(db, art, spalte, nummer, wert, text, belege)
            if art == "zusage":
                self._zusage_pruefen(db, spalte, nummer, wert, text)
            # Merkmale gelten ohne Groß- und Kleinschreibung als gleich (wie bei den Merkmalen der Person).
            ersetzt = [] if art == "zusage" else [
                z["id"] for z in db.execute(f"SELECT id, wert FROM einordnungen WHERE art = ? AND {spalte}_id = ? AND wer = 'claude'"
                                            " AND stand = 'gilt'", (art, nummer))
                if (art != "merkmal" or z["wert"].casefold() == wert.casefold()) and self._sichtbar_fuer_claude(db, z["id"])]
            db.executemany("UPDATE einordnungen SET stand = 'ersetzt' WHERE id = ?", [(alt,) for alt in ersetzt])
            neu = db.execute(f"INSERT INTO einordnungen (id, art, {spalte}_id, wert, text, angaben, stand, wer, am) VALUES (?, ?, ?, ?, ?, ?, 'gilt', ?, ?)",
                             (self._nummer_neu("einordnungen"), art, nummer, wert, text, angaben, wer, _jetzt())).lastrowid
            if hinweis is not None:  # was schon belegt war, bleibt belegt (und bleibt damit auch von Ausnahmen erfasst)
                belege = list(dict.fromkeys([*belege, *(z[0] for alt in ersetzt for z in db.execute(
                    "SELECT nachricht_id FROM belege WHERE einordnung_id = ?", (alt,)))]))
            db.executemany("INSERT INTO belege (einordnung_id, nachricht_id) VALUES (?, ?)", [(neu, b) for b in belege])
            for alt in ersetzt:
                self._vermerken(wer, "einordnung", alt, "ersetzt", durch=neu)
            self._vermerken(wer, "einordnung", neu, "gesetzt", ersetzt=ersetzt)
            if geschrieben is not None:
                self._hinweis_geschrieben(db, hinweis, geschrieben, art)
        return self.einordnungen(**{spalte: nummer}, fuer_claude=True)[-1]

    def woher_schreiben(self, person_id: int, text: str, belege, wer: str = "claude") -> dict:
        """Claude schreibt, woher der Betreiber eine Person kennt: einmalig und nur mit Beleg (`einordnung_setzen`)."""
        return self.einordnung_setzen("woher", {"person": person_id}, "", text, belege, wer=wer)

    def woher_setzen(self, person_id: int, text, wer: str = "ich") -> dict:
        """Der Betreiber schreibt selbst, woher er eine Person kennt: Sein Text ersetzt den geltenden (Stand `ersetzt`, er
        bleibt im Verlauf). Leer setzt den geltenden auf `verworfen` ohne Beleg-Sperre; das Feld ist wieder frei für Claude.
        Antwort: `woher` wie in `person()`."""
        self._nur_ich(wer)
        if not isinstance(text, str):
            raise Fehler("eingabe")  # null ist kein leerer Text: nur "" gibt das Feld frei
        text = regeln.text_lesen(text, EINORDNUNG_TEXT, "eingabe")
        with self._schreiben() as db:
            nummer = self._person_zeile(person_id)["id"]
            alt = [z[0] for z in db.execute("SELECT id FROM einordnungen WHERE art = 'woher' AND person_id = ? AND stand = 'gilt'", (nummer,))]
            if not text:
                db.executemany("UPDATE einordnungen SET stand = 'verworfen', angaben = '{\"frei\": true}' WHERE id = ?", [(a,) for a in alt])
                for a in alt:
                    self._vermerken(wer, "einordnung", a, "verworfen", frei=True)
            else:
                db.executemany("UPDATE einordnungen SET stand = 'ersetzt' WHERE id = ?", [(a,) for a in alt])
                neu = db.execute("INSERT INTO einordnungen (id, art, person_id, text, stand, wer, am) VALUES (?, 'woher', ?, ?, 'gilt', ?, ?)",
                                 (self._nummer_neu("einordnungen"), nummer, text, wer, _jetzt())).lastrowid
                for a in alt:
                    self._vermerken(wer, "einordnung", a, "ersetzt", durch=neu)
                self._vermerken(wer, "einordnung", neu, "gesetzt", ersetzt=alt)
        return self._woher(nummer, False)

    def zusagen(self, unterhaltung: int | None = None, person: int | None = None, fuer_claude: bool = False) -> list[dict]:
        """Offene Zusagen von Claude zu einer Unterhaltung oder Person (ohne Angabe: alle), älteste zuerst, je mit Bezug,
        Richtung (wert), `bis` (oder None) und Belegen. Für Claude fehlen sie wie die übrigen Einordnungen, sobald ihr Bezug
        oder ein Beleg ausgenommen ist."""
        if unterhaltung is not None or person is not None:
            bezuege = [("unterhaltung", unterhaltung) if unterhaltung is not None else ("person", person)]
        else:
            bezuege = [("unterhaltung", z[0]) if z[0] is not None else ("person", z[1]) for z in self.db.execute(
                "SELECT DISTINCT unterhaltung_id, person_id FROM einordnungen WHERE art = 'zusage' AND wer = 'claude' AND stand = 'gilt'")]
        ergebnis = [{**x, "unterhaltung": None, "person": None, spalte: nummer, "bis": x["angaben"].get("bis")}
                    for spalte, nummer in bezuege for x in self.einordnungen(**{spalte: nummer}, fuer_claude=fuer_claude)
                    if x["art"] == "zusage"]
        return sorted(ergebnis, key=lambda x: x["id"])

    def zusage_erledigen(self, zusage: int, belege, wer: str = "claude") -> dict:
        """Claude hakt eine eigene, offene Zusage ab, die Claude sehen darf, mit Beleg: Stand `erledigt`, die Belege werden
        ergänzt, der Verlauf vermerkt es. Fremde, erledigte, unbekannte und ausgenommene Zusagen gelten als unbekannt."""
        if wer != "claude":
            raise Fehler("eingabe")
        nummer = self._nummer(zusage)
        belege = self._belege_lesen(belege)
        with self._schreiben() as db:
            z = db.execute("SELECT unterhaltung_id, person_id FROM einordnungen WHERE id = ? AND art = 'zusage' AND wer = 'claude'"
                           " AND stand = 'gilt'", (nummer,)).fetchone()
            bezug = ({"unterhaltung": z[0]} if z[0] is not None else {"person": z[1]}) if z else {}
            if not bezug or nummer not in [x["id"] for x in self.zusagen(**bezug, fuer_claude=True)]:
                raise Fehler("unbekannt")
            self._belege_pruefen(db, belege)
            db.execute("UPDATE einordnungen SET stand = 'erledigt' WHERE id = ?", (nummer,))
            db.executemany("INSERT OR IGNORE INTO belege (einordnung_id, nachricht_id) VALUES (?, ?)", [(nummer, b) for b in belege])
            self._vermerken(wer, "einordnung", nummer, "erledigt", belege=belege)
        alle = [b[0] for b in self.db.execute("SELECT nachricht_id FROM belege WHERE einordnung_id = ? ORDER BY 1", (nummer,))]
        return {"id": nummer, **bezug, "belege": alle}

    def einordnungen(self, unterhaltung: int | None = None, person: int | None = None, fuer_claude: bool = False) -> list[dict]:
        """Gültige Einordnungen von Claude zu einer Unterhaltung oder Person, älteste zuerst, je mit den Nummern der
        Belege. Für Claude fehlt eine Einordnung ganz, sobald ihr Bezug oder einer ihrer Belege nachträglich ausgenommen
        ist (sie könnte sonst Ausgenommenes verraten). Ersetzte erscheinen nicht."""
        spalte, ziel = ("unterhaltung_id", unterhaltung) if unterhaltung is not None else ("person_id", person)
        if fuer_claude:
            try:
                (self._unterhaltung_zeile if unterhaltung is not None else self._person_zeile)(ziel, True)
            except Fehler:
                return []
        zeilen = self.db.execute("SELECT * FROM einordnungen WHERE " + spalte + " = ? AND wer = 'claude' AND stand = 'gilt'"
                                 " ORDER BY id", (self._nummer(ziel),)).fetchall()
        sql = ("SELECT n.id FROM belege b JOIN nachrichten n ON n.id = b.nachricht_id JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
               " JOIN konten k ON k.id = u.konto_id WHERE b.einordnung_id = ?" + (_FUER_CLAUDE if fuer_claude else "") + " ORDER BY n.id")
        ergebnis = []
        for z in zeilen:
            belege = [b[0] for b in self.db.execute(sql, (z["id"],))]
            if fuer_claude and len(belege) != self.db.execute("SELECT COUNT(*) FROM belege WHERE einordnung_id = ?", (z["id"],)).fetchone()[0]:
                continue
            ergebnis.append({"id": z["id"], "art": z["art"], "wert": z["wert"], "text": z["text"], "wer": z["wer"], "am": z["am"],
                             "angaben": json.loads(z["angaben"] or "{}"), "belege": belege})
        return ergebnis

    def einordnungen_zur_seite(self, unterhaltung_id: int, fuer_claude: bool = False) -> list[dict]:
        """Einschätzung und Zusammenfassung von Claude zu einer Unterhaltung für die Seite „Unterhaltung“, älteste zuerst,
        je mit Wert, Text und den Belegen (Nummer, Zeit und Unterhaltung der Nachricht). Der Betreiber sieht sie auch, wenn die Unterhaltung
        für Claude ausgenommen ist, Claude nicht (wie bei `einordnungen`); Zusagen gehören nicht hierher."""
        nummer = self._unterhaltung_zeile(unterhaltung_id, fuer_claude)["id"]
        ergebnis = []
        for e in self.einordnungen(unterhaltung=nummer, fuer_claude=fuer_claude):
            if e["art"] not in ("einschaetzung", "zusammenfassung"):
                continue
            zeiten = {z[0]: z[1:] for z in self.db.execute("SELECT id, zeit, unterhaltung_id FROM nachrichten WHERE id IN"
                                                           " (SELECT nachricht_id FROM belege WHERE einordnung_id = ?)", (e["id"],))}
            ergebnis.append({"id": e["id"], "art": e["art"], "wert": e["wert"], "text": e["text"], "am": e["am"],
                             "belege": [{"id": b, "zeit": zeiten[b][0], "unterhaltung": zeiten[b][1]} for b in e["belege"]]})
        return ergebnis

    # ---- Bewertung von Claude beim Eingang (#291) -------------------------------------------------------------------

    @staticmethod
    def _bewertung_kernpunkte(wert) -> list[dict]:
        """Kernpunkte: je {art, text} (frist: auch datum; termin: auch stand), höchstens BEWERTUNG_KERNPUNKTE_HOECHSTENS."""
        liste = _liste(wert)
        if len(liste) > BEWERTUNG_KERNPUNKTE_HOECHSTENS:
            raise Fehler("eingabe")
        ergebnis = []
        for p in liste:
            if not isinstance(p, dict) or p.get("art") not in BEWERTUNG_KERNPUNKTE or set(p) - {"art", "text", "datum", "stand"}:
                raise Fehler("eingabe")
            if ("datum" in p) != (p["art"] == "frist") or ("stand" in p and (p["art"] != "termin" or p["stand"] not in BEWERTUNG_TERMIN_STAENDE)):
                raise Fehler("eingabe")
            punkt = {"art": p["art"], "text": regeln.text_lesen(p.get("text"), BEWERTUNG_PUNKT, "eingabe", pflicht=True)}
            ergebnis.append(punkt | ({"datum": regeln.tag_lesen(p["datum"])} if "datum" in p else {}) | ({"stand": p["stand"]} if "stand" in p else {}))
        return ergebnis

    @staticmethod
    def _bewertung_antwort(wert) -> dict | None:
        """Bewertung einer Antwort auf den Betreiber: {beantwortet, reaktion, am_zug, naechster_schritt, offen (optional)}."""
        if wert is None:
            return None
        if not isinstance(wert, dict) or set(wert) - {"beantwortet", "reaktion", "am_zug", "offen", "naechster_schritt"}:
            raise Fehler("eingabe")
        for name, erlaubt in (("beantwortet", ANTWORT_BEANTWORTET), ("reaktion", ANTWORT_REAKTIONEN), ("am_zug", ANTWORT_AM_ZUG)):
            if wert.get(name) not in erlaubt:
                raise Fehler("eingabe")
        ergebnis = {k: wert[k] for k in ("beantwortet", "reaktion", "am_zug")}
        for name in ("offen", "naechster_schritt"):
            text = regeln.text_lesen(wert.get(name), BEWERTUNG_PUNKT, "eingabe", pflicht=name == "naechster_schritt")
            if text:
                ergebnis[name] = text
        return ergebnis

    def _bewertung_spaeter_bis(self, wert) -> str | None:
        """Der Tag, bis zu dem Claude „Später“ vorschlägt: JJJJ-MM-TT, nach heute und höchstens ein Jahr voraus."""
        if wert is None:
            return None
        regel = "ein Tag JJJJ-MM-TT nach heute, höchstens ein Jahr voraus"
        try:
            tag = datetime.strptime(wert, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            raise Fehler("bewertung_feld", feld="spaeter_bis", regel=regel) from None
        heute = datetime.fromisoformat(_jetzt()[:-1] + "+00:00").astimezone(self.zeitzone).date()
        if not heute < tag <= heute + timedelta(days=SPAETER_HOECHSTENS_TAGE):
            raise Fehler("bewertung_feld", feld="spaeter_bis", regel=regel)
        return tag.isoformat()

    @staticmethod
    def _bewertung_abwesend_bis(wert) -> str | None:
        """Letzter Tag einer Abwesenheit: JJJJ-MM-TT, höchstens ein Jahr voraus. Ein vergangener Tag gilt (er zeigt nur nichts)."""
        if wert is None:
            return None
        regel = "ein Tag JJJJ-MM-TT, höchstens ein Jahr voraus"
        try:
            tag = datetime.strptime(wert, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            raise Fehler("bewertung_feld", feld="abwesend_bis", regel=regel) from None
        if tag > date.fromisoformat(_jetzt()[:10]) + timedelta(days=SPAETER_HOECHSTENS_TAGE):
            raise Fehler("bewertung_feld", feld="abwesend_bis", regel=regel)
        return tag.isoformat()

    def _bewertung_vertretung(self, db, unterhaltung_id: int, wert) -> dict | None:
        """Entwurf an eine Vertretung: {name, text}. Er wird nie gesendet (es gibt keinen Weg an eine andere Adresse); die Seite bietet
        nur „Text kopieren“. Der Text läuft durch dieselbe Prüfung wie ein Entwurf (Angaben, die nirgends in der Unterhaltung stehen)."""
        if wert is None:
            return None
        regel = f"{{name, text}}: name höchstens {VERTRETUNG_NAME} Zeichen, text ein Entwurf ohne Angaben, die nicht in der Unterhaltung stehen"
        if not isinstance(wert, dict) or set(wert) != {"name", "text"}:
            raise Fehler("bewertung_feld", feld="vertretung", regel=regel)
        try:
            name = regeln.text_lesen(wert["name"], VERTRETUNG_NAME, "eingabe", pflicht=True)
            text = regeln.text_lesen(wert["text"], ENTWURF_TEXT, "eingabe", pflicht=True)
        except Fehler:
            raise Fehler("bewertung_feld", feld="vertretung", regel=regel) from None
        if "\n" in name or self._entwurf_funde(db, unterhaltung_id, text):
            raise Fehler("bewertung_feld", feld="vertretung", regel=regel)
        return {"name": name, "text": text}

    def _vertreter(self, ids: list[int]) -> int:
        """Die Unterhaltung, die einen Verlauf im Eingang vertritt (#382): die mit der neuesten zählenden Nachricht (automatische
        zählen nicht), sonst die mit der neuesten überhaupt. Der Vertreter gibt Kanal, Zeit und Ordnung der einen Zeile."""
        if len(ids) == 1:
            return ids[0]
        wo = "SELECT unterhaltung_id FROM nachrichten WHERE unterhaltung_id IN (" + ",".join("?" * len(ids)) + ")"
        z = (self.db.execute(wo + self._zaehlt + " ORDER BY zeit DESC, id DESC LIMIT 1", ids).fetchone()
             or self.db.execute(wo + " ORDER BY zeit DESC, id DESC LIMIT 1", ids).fetchone())
        return z[0]

    def _verlauf_von(self, z, fuer_claude: bool, merk: dict) -> tuple[int, list[int]]:
        """(Vertreter, alle Unterhaltungen) des Verlaufs, zu dem eine Zeile des Eingangs gehört (#382). Nur direkte Unterhaltungen
        mit einer Person haben einen; sonst steht die Unterhaltung für sich. `merk` hält das Ergebnis für die Dauer eines Laufs."""
        if z["art"] != "direkt":
            return z["id"], [z["id"]]
        if z["id"] not in merk:
            ids = [x["id"] for x in self._verlauf_zeilen(z["id"], fuer_claude)[1]]
            if z["id"] not in ids:
                ids = [z["id"]]
            vertreter = self._vertreter(ids)
            merk.update({i: (vertreter, ids) for i in ids})
        return merk[z["id"]]

    def _verlauf_ids(self, unterhaltung_id: int) -> list[int]:
        """Die Unterhaltungen des Verlaufs, zu dem eine gehört, soweit Claude sie sehen darf (#381); ohne Verlauf (oder für Claude
        ausgenommen) nur die Unterhaltung selbst."""
        try:
            _, zeilen = self._verlauf_zeilen(unterhaltung_id, True)
        except Fehler:
            return [unterhaltung_id]
        return [z["id"] for z in zeilen]

    def _vorgang_ids(self, ids: list[int]) -> list[int]:
        """Die weiteren Unterhaltungen der Vorgänge, in denen Nachrichten der Unterhaltungen `ids` als Beleg stehen (#417), soweit
        Claude Vorgang und Unterhaltung sehen darf; die Nummern aus `ids` selbst nicht, aufsteigend."""
        if not self._bewertungen or not ids:
            return []
        sql = ("SELECT DISTINCT n2.unterhaltung_id FROM vorgaenge v JOIN vorgang_belege a ON a.vorgang_id = v.id"
               " JOIN nachrichten na ON na.id = a.nachricht_id JOIN vorgang_belege b ON b.vorgang_id = v.id"
               " JOIN nachrichten n2 ON n2.id = b.nachricht_id JOIN unterhaltungen u ON u.id = n2.unterhaltung_id JOIN konten k ON k.id = u.konto_id"
               " WHERE v.aufgegangen_in IS NULL AND na.unterhaltung_id IN (" + ",".join("?" * len(ids)) + ")" + self._ohne_schnitt() + self._VORGANG_SICHTBAR + _FUER_CLAUDE)
        return sorted(z[0] for z in self.db.execute(sql, ids) if z[0] not in ids)

    def _ohne_schnitt(self) -> str:
        """SQL-Zusatz: Eine Unterhaltung `na`, die der Betreiber ab einer Nachricht vom Vorgang `v` getrennt hat, gehört für Claude nicht mehr
        zu ihm, auch wenn ihre früheren Nachrichten Belege bleiben (#616)."""
        return (" AND NOT EXISTS (SELECT 1 FROM vorgang_herausnahmen h WHERE h.vorgang_id = v.id AND h.unterhaltung_id = na.unterhaltung_id"
                " AND h.art = 'ab_hier' AND h.zurueck_am = '')") if self._schnitt else ""

    def _vorgang_neueste(self, ids: list[int]) -> int:
        """Die höchste Nachricht (ein- oder ausgehend: auch eine Antwort des Betreibers ändert, wer am Zug ist) in den weiteren Unterhaltungen
        der Vorgänge von `ids` (0 ohne Vorgang): Eine neue Nachricht dort macht die Bewertung von `ids` veraltet (#417)."""
        weitere = self._vorgang_ids(ids)
        if not weitere:
            return 0
        return self.db.execute("SELECT COALESCE(MAX(id), 0) FROM nachrichten WHERE unterhaltung_id IN ("
                               + ",".join("?" * len(weitere)) + ")", weitere).fetchone()[0]

    def vorgang_kontext(self, unterhaltung: int, anzahl: int = VORGANG_AUSZUEGE, fuer_claude: bool = False) -> list[dict]:
        """Die Vorgänge, zu denen die Unterhaltung (oder ihr Verlauf) gehört, für Claudes Bewertung (#417): je Vorgang {id, name, stand,
        unterhaltungen (die weiteren), nachrichten (die jüngsten `anzahl` aus ihnen, älteste zuerst)}. Für Claude nur, was er sehen darf."""
        ids = self._verlauf_ids(self._unterhaltung_zeile(unterhaltung, fuer_claude)["id"])
        sql = ("SELECT DISTINCT v.id FROM vorgaenge v JOIN vorgang_belege a ON a.vorgang_id = v.id JOIN nachrichten na ON na.id = a.nachricht_id"
               " WHERE v.aufgegangen_in IS NULL AND na.unterhaltung_id IN (" + ",".join("?" * len(ids)) + ")" + self._ohne_schnitt()
               + (self._VORGANG_SICHTBAR if fuer_claude else "") + " ORDER BY v.id")
        ergebnis = []
        for (nummer,) in self.db.execute(sql, ids).fetchall():
            v = self.vorgang(nummer, fuer_claude)
            weitere = self._vorgang_ids_von(v["belege"], ids, fuer_claude)
            if not weitere:
                continue
            zeilen = self.db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id IN (" + ",".join("?" * len(weitere)) + ")"
                                     " AND id NOT IN (SELECT value FROM json_each(?)) ORDER BY zeit DESC, id DESC LIMIT ?",
                                     (*weitere, json.dumps(sorted(self._zurueck_menge(self.db, nummer))), anzahl)).fetchall()
            ergebnis.append({"id": v["id"], "name": v["name"], "stand": v["stand"], "unterhaltungen": weitere,
                             "nachrichten": sorted(z[0] for z in zeilen)})
        return ergebnis

    def _vorgang_ids_von(self, belege: list[int], ohne: list[int], fuer_claude: bool) -> list[int]:
        """Die Unterhaltungen der Belege eines Vorgangs (für Claude nur die sichtbaren), ohne `ohne`."""
        sql = ("SELECT DISTINCT u.id FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id"
               " WHERE n.id IN (" + ",".join("?" * len(belege)) + ")" + (_FUER_CLAUDE if fuer_claude else ""))
        return sorted(z[0] for z in self.db.execute(sql, belege) if z[0] not in ohne)

    def bewertung_setzen(self, unterhaltung: int, angaben: dict, belege, wer: str = "claude") -> dict:
        """Claude bewertet eine Unterhaltung: Kurzfassung (ein Satz), Einschätzung, wichtig, Grund, Kernpunkte und, wenn der
        Betreiber in ihr geschrieben hat, die Bewertung der Antwort. Gilt sofort, nur mit Beleg (Nachrichten dieser
        Unterhaltung, die Claude sehen darf) und nur für eine Unterhaltung, die Claude sehen darf. Die frühere Bewertung wird
        ersetzt und bleibt als Fassung. Es löst nichts aus. Antwort: `bewertung`."""
        if wer != "claude" or not isinstance(angaben, dict) or set(angaben) - {"kurzfassung", "einschaetzung", "wichtig", "grund", "kernpunkte", "antwort", "hinweis",
                                                                              "spaeter_bis", "vertretung", "abwesend_bis"}:
            raise Fehler("eingabe")
        kurz = _feld_lesen("kurzfassung", f"ein Satz in einer Zeile, höchstens {BEWERTUNG_KURZ} Zeichen", angaben.get("kurzfassung"), BEWERTUNG_KURZ, einzeilig=True)
        grund = _feld_lesen("grund", f"höchstens {EINORDNUNG_TEXT} Zeichen", angaben.get("grund"), EINORDNUNG_TEXT)
        hinweis = None
        if angaben.get("hinweis") is not None:
            hinweis = _feld_lesen("hinweis", f"ein Satz in einer Zeile, höchstens {BEWERTUNG_HINWEIS} Zeichen", angaben["hinweis"], BEWERTUNG_HINWEIS, einzeilig=True)
        if angaben.get("einschaetzung") not in BEWERTUNG_EINSCHAETZUNGEN:
            raise Fehler("bewertung_feld", feld="einschaetzung", regel="eine von " + ", ".join(BEWERTUNG_EINSCHAETZUNGEN))
        if not isinstance(angaben.get("wichtig"), bool):
            raise Fehler("bewertung_feld", feld="wichtig", regel="wahr oder falsch")
        kernpunkte = _feld_fassen("kernpunkte", self._bewertung_kernpunkte, angaben.get("kernpunkte"),
                                  f"bis {BEWERTUNG_KERNPUNKTE_HOECHSTENS} Punkte mit art ({', '.join(BEWERTUNG_KERNPUNKTE)}) und text (höchstens "
                                  f"{BEWERTUNG_PUNKT} Zeichen); datum (JJJJ-MM-TT) nur und immer bei frist, stand nur bei termin; "
                                  "ist das Datum nicht bekannt, nimm art frage oder bitte")
        antwort = _feld_fassen("antwort", self._bewertung_antwort, angaben.get("antwort"),
                               f"beantwortet ({', '.join(ANTWORT_BEANTWORTET)}), reaktion ({', '.join(ANTWORT_REAKTIONEN)}), am_zug "
                               f"({', '.join(ANTWORT_AM_ZUG)}) und naechster_schritt (höchstens {BEWERTUNG_PUNKT} Zeichen) sind nötig, offen höchstens {BEWERTUNG_PUNKT} Zeichen")
        spaeter_bis = self._bewertung_spaeter_bis(angaben.get("spaeter_bis"))
        abwesend_bis = self._bewertung_abwesend_bis(angaben.get("abwesend_bis"))
        belege = self._belege_lesen(belege)
        with self._schreiben() as db:
            nummer = self._unterhaltung_zeile(unterhaltung, True)["id"]
            ids = self._verlauf_ids(nummer)  # die Bewertung gilt für den ganzen Verlauf der Person (#381)
            wo = "unterhaltung_id IN (" + ",".join("?" * len(ids)) + ")"
            self._belege_pruefen(db, belege)
            vertretung = self._bewertung_vertretung(db, nummer, angaben.get("vertretung"))
            beleg_ids = [*ids, *self._vorgang_ids(ids)]  # Belege dürfen auch aus den weiteren Unterhaltungen der Vorgänge kommen (#417)
            if db.execute("SELECT COUNT(*) FROM nachrichten WHERE unterhaltung_id IN (" + ",".join("?" * len(beleg_ids)) + ") AND id IN ("
                          + ",".join("?" * len(belege)) + ")", (*beleg_ids, *belege)).fetchone()[0] != len(belege):
                raise Fehler("beleg_unbekannt")  # ein Beleg aus einem anderen Verlauf bewertet diesen nicht
            if antwort and not db.execute(f"SELECT 1 FROM nachrichten WHERE {wo} AND richtung = 'ausgehend'", ids).fetchone():
                raise Fehler("bewertung_antwort")
            bis = max(db.execute(f"SELECT MAX(id) FROM nachrichten WHERE {wo}", ids).fetchone()[0], self._vorgang_neueste(ids))
            bis = min(bis, self._gelesen.pop(min(ids), bis))  # was Claude gelesen hat; Neueres wartet auf die nächste Bewertung (#292)
            # abgelegt wird an der Unterhaltung mit der neuesten Nachricht des Verlaufs
            ziel = db.execute(f"SELECT unterhaltung_id FROM nachrichten WHERE {wo} ORDER BY zeit DESC, id DESC LIMIT 1", ids).fetchone()[0]
            alt = [z[0] for z in db.execute(f"SELECT id FROM bewertungen WHERE {wo} AND stand = 'gilt'", ids)]
            db.executemany("UPDATE bewertungen SET stand = 'ersetzt' WHERE id = ?", [(a,) for a in alt])
            neu = db.execute("INSERT INTO bewertungen (unterhaltung_id, kurzfassung, einschaetzung, wichtig, grund, kernpunkte, antwort,"
                             " bis_nachricht, stand, wer, am" + (", hinweis" if self._hinweis else "") + (", spaeter_bis, vertretung" if self._vorab else "")
                             + ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'gilt', ?, ?" + (", ?" if self._hinweis else "") + (", ?, ?" if self._vorab else "") + ")",
                             (ziel, kurz, angaben["einschaetzung"], int(angaben["wichtig"]), grund,
                              json.dumps(kernpunkte, ensure_ascii=False), antwort and json.dumps(antwort, ensure_ascii=False),
                              bis, wer, _jetzt(), *((hinweis,) if self._hinweis else ()),
                              *((spaeter_bis, vertretung and json.dumps(vertretung, ensure_ascii=False)) if self._vorab else ()))).lastrowid
            if abwesend_bis and self._abwesenheit:
                db.execute("UPDATE bewertungen SET abwesend_bis = ? WHERE id = ?", (abwesend_bis, neu))
            db.executemany("INSERT INTO bewertung_belege (bewertung_id, nachricht_id) VALUES (?, ?)", [(neu, b) for b in belege])
            db.executemany("INSERT INTO bewertung_unterhaltungen (bewertung_id, unterhaltung_id) VALUES (?, ?)", [(neu, i) for i in ids])
            for a in alt:
                self._vermerken(wer, "bewertung", a, "ersetzt", durch=neu)
            self._vermerken(wer, "bewertung", neu, "gesetzt", ersetzt=alt, unterhaltung=ziel)
        return self.bewertung(ziel, fuer_claude=True)

    def bewertung_verwerfen(self, bewertung_id: int, wer: str = "ich") -> dict:
        """„Stimmt nicht“ (#293): Der Betreiber nimmt die geltende Bewertung von Claude zurück (Stand `verworfen`). Sie gilt dann
        nicht mehr, Claude liest sie nicht mehr, der Verlauf vermerkt es. Ersetzte, verworfene und unbekannte gelten als unbekannt."""
        self._nur_ich(wer)
        nummer = self._nummer(bewertung_id)
        with self._schreiben() as db:
            z = db.execute("SELECT unterhaltung_id FROM bewertungen WHERE id = ? AND stand = 'gilt'", (nummer,)).fetchone()
            if not z:
                raise Fehler("unbekannt")
            db.execute("UPDATE bewertungen SET stand = 'verworfen' WHERE id = ?", (nummer,))
            self._vermerken(wer, "bewertung", nummer, "verworfen", unterhaltung=z["unterhaltung_id"])
        return {"id": nummer}

    def _bewertung_aktuell(self, unterhaltung_id: int) -> dict | None:
        """Die geltende Bewertung für die Anzeige (#293), nur wenn sie alle Unterhaltungen des Verlaufs kannte und dessen neueste
        Nachricht; sonst zeigt die Seite die Fassung aus festen Regeln, bis Claude neu bewertet hat."""
        if not self._bewertungen:
            return None
        karte = self._gemerkt()  # je Abruf einmal: die Bereiche fragen sie je Zeile mehrfach ab (#447)
        if karte is None or type(unterhaltung_id) is not int:
            return self._bewertung_pruefen(unterhaltung_id)
        if ("ba", unterhaltung_id) not in karte:
            karte["ba", unterhaltung_id] = self._bewertung_pruefen(unterhaltung_id)
        b = karte["ba", unterhaltung_id]
        return b and copy.deepcopy(b)

    def _bewertung_pruefen(self, unterhaltung_id: int) -> dict | None:
        ids = self._verlauf_ids(unterhaltung_id)
        b = self.bewertung(unterhaltung_id, _ids=ids)
        if not b:
            return None
        wo = ",".join("?" * len(ids))
        neueste = self.db.execute(f"SELECT MAX(id) FROM nachrichten WHERE unterhaltung_id IN ({wo})", ids).fetchone()[0]
        kannte = self._bewertung_kannte(b["id"])
        neueste = max(neueste or 0, self._vorgang_neueste(ids))  # eine neue Nachricht in einem Vorgang der Unterhaltung macht sie veraltet (#417)
        return b if b["bis_nachricht"] >= neueste and set(ids) <= kannte else None

    def _bewertung_kannte(self, bewertung_id: int) -> set[int]:
        """Die Unterhaltungen, aus denen eine Bewertung entstand (#381), ohne solche, die sie nur als Gruppe kannte und die seither direkte
        Chats sind (#774)."""
        return {z[0] for z in self.db.execute(
            "SELECT bu.unterhaltung_id FROM bewertung_unterhaltungen bu WHERE bu.bewertung_id = ?1 AND NOT EXISTS (SELECT 1 FROM verlauf v"
            " WHERE v.gegenstand = 'unterhaltung' AND v.gegenstand_id = bu.unterhaltung_id AND v.art = 'direkt_geworden'"
            # auch die Zeit: Nummern gelöschter Bewertungen vergibt SQLite neu
            " AND json_extract(v.angaben, '$.bis_bewertung') >= ?1 AND v.am >= (SELECT am FROM bewertungen WHERE id = ?1))", (bewertung_id,))}

    def _getrennt_seither(self, kannte: set[int], ids: list[int]) -> bool:
        """Kannte eine Bewertung Unterhaltungen, die nicht mehr zum Verlauf `ids` gehören (#356: Personen getrennt, Kennung gelöst)? Sie
        beschreibt dann auch eine andere Person. Ausgenommene zählen weiter dazu: Maßgeblich ist der Verlauf, wie der Betreiber ihn sieht."""
        return not kannte <= set(ids) and not kannte <= {z["id"] for z in self._verlauf_zeilen(ids[0], False)[1]}

    def verlauf_hoechste(self, unterhaltung: int, fuer_claude: bool = False) -> int:
        """Die höchste Nachrichtennummer im Verlauf der Unterhaltung (#381), für die Marke „gelesen“; es zählen nur Unterhaltungen, die Claude sehen darf."""
        ids = self._verlauf_ids(unterhaltung)
        eigene = self.db.execute("SELECT COALESCE(MAX(id), 0) FROM nachrichten WHERE unterhaltung_id IN (" + ",".join("?" * len(ids)) + ")", ids).fetchone()[0]
        return max(eigene, self._vorgang_neueste(ids))  # auch, was Claude aus den Vorgängen liest (#417)

    def bewertung_gelesen(self, unterhaltung: int, nachricht: int) -> None:
        """Merkt, bis zu welcher Nachricht Claude eine Unterhaltung gelesen hat (`bewertung_lesen`, erste Seite). Die nächste
        Bewertung dieser Unterhaltung gilt nur bis dorthin: Kommt zwischen Lesen und Schreiben eine Nachricht an, bleibt die
        Unterhaltung in der Warteschlange. Nur im Arbeitsspeicher (nach einem Neustart gilt wieder die höchste Nummer)."""
        schluessel = min(self._verlauf_ids(unterhaltung))  # je Verlauf (#381)
        self._gelesen.pop(schluessel, None)
        self._gelesen[schluessel] = nachricht
        while len(self._gelesen) > 1000:
            self._gelesen.pop(next(iter(self._gelesen)))

    def bewertung_fakten(self, unterhaltung: int, fuer_claude: bool = False) -> dict:
        """Was die festen Regeln über eine Unterhaltung wissen, als Grundlage für Claudes Bewertung: {art, wartend, ausgehend (der
        Betreiber hat in ihr geschrieben), automatisch (die letzte eingehende Nachricht ist eine automatische Antwort),
        kurzfassung_regel (Text, fremder Inhalt)}. Eine für Claude ausgenommene Unterhaltung gilt als unbekannt."""
        u = self._unterhaltung_aus(self._unterhaltung_zeile(unterhaltung, fuer_claude), fuer_claude)
        ids = self._verlauf_ids(u["id"])  # „du hast geschrieben“ und „automatisch“ gelten für den ganzen Verlauf (#381)
        wo = "unterhaltung_id IN (" + ",".join("?" * len(ids)) + ")"
        letzte = self.db.execute(f"SELECT automatisch FROM nachrichten WHERE {wo} AND richtung = 'eingehend'"
                                 " ORDER BY zeit DESC, id DESC LIMIT 1", ids).fetchone()
        return {"art": u["art"], "wartend": u["wartend"], "kurzfassung_regel": u["kurzfassung"]["regel"]["text"],
                "ausgehend": bool(self.db.execute(f"SELECT 1 FROM nachrichten WHERE {wo} AND richtung = 'ausgehend'", ids).fetchone()),
                "automatisch": bool(letzte and letzte["automatisch"])}

    def bewertung(self, unterhaltung: int, fuer_claude: bool = False, _ids: list[int] | None = None) -> dict | None:
        """Die geltende Bewertung einer Unterhaltung oder nichts, auch nichts, wenn sie einen inzwischen getrennten Verlauf beschreibt (#356). Für Claude fehlt sie, sobald die Unterhaltung oder einer ihrer
        Belege nachträglich ausgenommen ist (sie könnte sonst Ausgenommenes verraten); der Betreiber sieht sie weiter."""
        try:
            nummer = self._unterhaltung_zeile(unterhaltung, fuer_claude)["id"]
        except Fehler:
            if fuer_claude:
                return None  # ausgenommen: für Claude gibt es sie nicht
            raise
        ids = _ids or self._verlauf_ids(nummer)  # die geltende Bewertung des Verlaufs, abgelegt an einer seiner Unterhaltungen (#381)
        if not any(self._kann_haben("bewertet", i) for i in ids):
            return None
        z = self.db.execute("SELECT * FROM bewertungen WHERE unterhaltung_id IN (" + ",".join("?" * len(ids)) + ") AND stand = 'gilt'"
                            " ORDER BY id DESC LIMIT 1", ids).fetchone()
        if z is None or self._getrennt_seither(self._bewertung_kannte(z["id"]), ids):
            return None
        sql = ("SELECT b.nachricht_id FROM bewertung_belege b JOIN nachrichten n ON n.id = b.nachricht_id JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
               " JOIN konten k ON k.id = u.konto_id WHERE b.bewertung_id = ?" + (_FUER_CLAUDE if fuer_claude else "") + " ORDER BY b.nachricht_id")
        belege = [b[0] for b in self.db.execute(sql, (z["id"],))]
        if not belege or (fuer_claude and len(belege) != self.db.execute("SELECT COUNT(*) FROM bewertung_belege WHERE bewertung_id = ?",
                                                                         (z["id"],)).fetchone()[0]):
            return None  # ohne Beleg gilt keine Bewertung (etwa nachdem die Nachrichten einer Gruppe gelöscht wurden)
        if fuer_claude and self.db.execute(  # eine Unterhaltung des Verlaufs, die sie kannte, ist nachträglich ausgenommen (#381)
                "SELECT COUNT(*) FROM bewertung_unterhaltungen bu JOIN unterhaltungen u ON u.id = bu.unterhaltung_id JOIN konten k ON k.id = u.konto_id"
                " WHERE bu.bewertung_id = ?" + _FUER_CLAUDE, (z["id"],)).fetchone()[0] != self.db.execute(
                "SELECT COUNT(*) FROM bewertung_unterhaltungen WHERE bewertung_id = ?", (z["id"],)).fetchone()[0]:
            return None
        return {"id": z["id"], "unterhaltung": z["unterhaltung_id"], "kurzfassung": z["kurzfassung"], "einschaetzung": z["einschaetzung"],
                "wichtig": bool(z["wichtig"]), "grund": z["grund"], "kernpunkte": json.loads(z["kernpunkte"]),
                "antwort": json.loads(z["antwort"]) if z["antwort"] else None, "hinweis": z["hinweis"] if self._hinweis and not fuer_claude else None,  # stützt sich auf keinen Beleg: für Claude nie (#309)
                "spaeter_bis": z["spaeter_bis"] if self._vorab else None, "vertretung": json.loads(z["vertretung"]) if self._vorab and z["vertretung"] else None,
                "abwesend_bis": z["abwesend_bis"] if self._abwesenheit else None, "bis_nachricht": z["bis_nachricht"],
                "belege": belege, "wer": z["wer"], "am": z["am"]}

    # ---- Wissensschicht: Vorgänge und Extrakte (#306, ADR 0005) ----------------------------------------------------

    _VORGANG_SICHTBAR = (" AND NOT EXISTS (SELECT 1 FROM vorgang_belege vb WHERE vb.vorgang_id = v.id AND NOT EXISTS (SELECT 1 FROM nachrichten n"
                         " JOIN unterhaltungen u ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id WHERE n.id = vb.nachricht_id" + _FUER_CLAUDE + "))"
                         " AND EXISTS (SELECT 1 FROM vorgang_belege vb WHERE vb.vorgang_id = v.id) AND v.neu = 0")

    def _vorgang_aus(self, z) -> dict:
        belege = [b[0] for b in self.db.execute("SELECT nachricht_id FROM vorgang_belege WHERE vorgang_id = ? ORDER BY nachricht_id", (z["id"],))]
        return {"id": z["id"], "name": z["name"], "stand": z["stand"], "anlass": z["anlass"], "belege": belege, "wer": z["wer"],
                "angelegt": z["erstellt"]}

    def vorgang(self, vorgang_id: int, fuer_claude: bool = False) -> dict:
        """Ein Vorgang. Für Claude fehlt er (`unbekannt`), sobald einer seiner Belege ausgenommen ist; der Betreiber sieht ihn weiter."""
        z = self._eins("SELECT v.* FROM vorgaenge v WHERE v.id = ? AND v.aufgegangen_in IS NULL" + (self._VORGANG_SICHTBAR if fuer_claude else ""), self._nummer(vorgang_id))
        return self._vorgang_aus(z)

    def vorgaenge(self, fuer_claude: bool = False) -> list[dict]:
        """Alle Vorgänge, die ältesten zuerst, mit Anlagedatum."""
        return [self._vorgang_aus(z) for z in self.db.execute(
            "SELECT v.* FROM vorgaenge v WHERE v.aufgegangen_in IS NULL" + (self._VORGANG_SICHTBAR if fuer_claude else "") + " ORDER BY v.id")]

    def vorgang_anlegen(self, name: str, belege, anlass: str = "", wer: str = "claude") -> dict:
        """Claude legt einen Vorgang an. Er braucht mindestens `VORGANG_MINDEST_BELEGE` verschiedene Nachrichten, die Claude sehen
        darf, oder einen ausdrücklichen `anlass` (`vorgang_anlass`); der Name ist einmalig, Groß- und Kleinschreibung zählt nicht
        (`vorgang_vorhanden`). Es löst nichts aus. Antwort: `vorgang`."""
        if wer != "claude":
            raise Fehler("eingabe")
        name = regeln.text_lesen(name, VORGANG_NAME, "eingabe", pflicht=True)
        anlass = regeln.text_lesen(anlass, VORGANG_ANLASS, "eingabe")
        if "\n" in name:
            raise Fehler("eingabe")
        belege = self._belege_lesen(belege)
        with self._schreiben() as db:
            self._belege_pruefen(db, belege)
            if len(belege) < VORGANG_MINDEST_BELEGE and not anlass:
                raise Fehler("vorgang_anlass")
            # nur unter den Vorgängen, die Claude sehen darf: sonst verriete die Ablehnung einen ausgenommenen Namen
            sichtbar = "v.aufgegangen_in IS NULL" + self._VORGANG_SICHTBAR
            if any(z[0].casefold() == name.casefold() for z in db.execute(
                    f"SELECT v.name FROM vorgaenge v WHERE {sichtbar} UNION ALL"
                    f" SELECT m.name FROM vorgang_merknamen m JOIN vorgaenge v ON v.id = m.vorgang_id WHERE {sichtbar}")):
                raise Fehler("vorgang_vorhanden")
            nummer = db.execute("INSERT INTO vorgaenge (name, anlass, wer, erstellt) VALUES (?, ?, ?, ?)", (name, anlass, wer, _jetzt())).lastrowid
            db.executemany("INSERT INTO vorgang_belege (vorgang_id, nachricht_id) VALUES (?, ?)", [(nummer, b) for b in sorted(belege)])
            self._vermerken(wer, "vorgang", nummer, "angelegt", belege=sorted(belege))
        return self.vorgang(nummer)

    # ---- Vorgänge pflegen (#335): Umbenennen, Zusammenlegen und Getrennt-Lassen nur der Betreiber, Vorschlagen nur Claude ----

    def _name_lesen(self, name, *eigene: int) -> str:
        """Ein Name, den der Betreiber vergibt: einzeilig und bei keinem anderen Vorgang in Gebrauch (`vorgang_vorhanden`)."""
        name = regeln.text_lesen(name, VORGANG_NAME, "eingabe", pflicht=True)
        if "\n" in name:
            raise Fehler("eingabe")
        for z in self.db.execute("SELECT id, name FROM vorgaenge WHERE aufgegangen_in IS NULL"):
            if z["id"] not in eigene and z["name"].casefold() == name.casefold():
                raise Fehler("vorgang_vorhanden")
        return name

    def _merken(self, vorgang_id: int, namen, gilt: str) -> None:
        """Frühere Namen am Vorgang festhalten; der geltende ist keiner. Nur innerhalb einer Änderung aufrufen."""
        self.db.executemany("INSERT OR IGNORE INTO vorgang_merknamen (vorgang_id, name) VALUES (?, ?)", [(vorgang_id, n) for n in namen])
        for z in self.db.execute("SELECT name FROM vorgang_merknamen WHERE vorgang_id = ?", (vorgang_id,)).fetchall():
            if z["name"].casefold() == gilt.casefold():
                self.db.execute("DELETE FROM vorgang_merknamen WHERE vorgang_id = ? AND name = ?", (vorgang_id, z["name"]))

    def vorgang_umbenennen(self, vorgang_id: int, name) -> dict:
        """Der Betreiber benennt einen Vorgang um; der alte Name bleibt als Merkname. Antwort: `vorgang`."""
        with self._schreiben() as db:
            v = self.vorgang(vorgang_id)
            name = self._name_lesen(name, v["id"])
            db.execute("UPDATE vorgaenge SET name = ? WHERE id = ?", (name, v["id"]))
            self._merken(v["id"], [v["name"]], name)
            self._vermerken("ich", "vorgang", v["id"], "umbenannt", vorher=v["name"], name=name)
        return self.vorgang(v["id"])

    def vorgaenge_zusammenlegen(self, ziel: int, quelle: int, name=None) -> dict:
        """Der Betreiber legt `quelle` in `ziel`: Belege, Auszüge und Akten wandern, der Name der Quelle (und ein ersetzter des Ziels)
        bleibt als Merkname, die geltende Akte steht zum Neuschreiben an. Gelöscht wird nichts. Antwort: der Vorgang `ziel`."""
        with self._schreiben() as db:
            z, q = self.vorgang(ziel), self.vorgang(quelle)
            if z["id"] == q["id"]:
                raise Fehler("eingabe")
            # sähe Claude nur einen von beiden, verschwände er mit dem anderen, und seine Auszüge verlören beim Neuschreiben den Vorgang
            if len({bool(self.db.execute("SELECT 1 FROM vorgaenge v WHERE v.id = ?" + self._VORGANG_SICHTBAR, (i,)).fetchone())
                    for i in (z["id"], q["id"])}) > 1:
                raise Fehler("vorgang_gemischt")
            name = z["name"] if name is None else self._name_lesen(name, z["id"], q["id"])
            ids = (z["id"], q["id"])
            db.execute("INSERT OR IGNORE INTO vorgang_belege (vorgang_id, nachricht_id)"
                       " SELECT ?, nachricht_id FROM vorgang_belege WHERE vorgang_id = ?", ids)
            extrakte = [e[0] for e in db.execute("SELECT id FROM extrakte WHERE vorgang_id = ?", (q["id"],))]
            db.execute("UPDATE extrakte SET vorgang_id = ? WHERE vorgang_id = ?", ids)
            if self._vzustand:  # die Wahl des Betreibers und eine offene Frage „Erledigt?“ der Quelle gehen mit, wenn das Ziel keine eigene hat (#419)
                db.execute("UPDATE OR IGNORE vorgang_zustaende SET vorgang_id = ? WHERE vorgang_id = ? AND wer = 'ich' AND zustand != 'erledigt'", ids)
                db.execute("UPDATE OR IGNORE vorgang_erledigt_fragen SET vorgang_id = ? WHERE vorgang_id = ? AND stand = 'offen'", ids)
            if self._zuordnung:  # Zurückgenommenes bleibt zurückgenommen (#418)
                db.execute("UPDATE vorgang_zuordnungen SET stand = 'zurueckgenommen' WHERE vorgang_id = ? AND nachricht_id IN"
                           " (SELECT nachricht_id FROM vorgang_zuordnungen WHERE vorgang_id = ? AND stand = 'zurueckgenommen')", ids)
                db.execute("UPDATE OR IGNORE vorgang_zuordnungen SET vorgang_id = ? WHERE vorgang_id = ?", ids)
                if self._schnitt:  # was der Betreiber herausgenommen hat, bleibt draußen, samt Schnitt und Rückgängig (#616)
                    db.execute("UPDATE vorgang_herausnahmen SET vorgang_id = ? WHERE vorgang_id = ?", ids)
                for n in self._zurueck_menge(db, z["id"]):
                    weg = [e[0] for e in db.execute("SELECT id FROM extrakte WHERE vorgang_id = ? AND nachricht_id = ?", (z["id"], n))]
                    db.execute("UPDATE extrakte SET vorgang_id = NULL WHERE id IN (SELECT value FROM json_each(?))", (json.dumps(weg),))
                    beleg = db.execute("DELETE FROM vorgang_belege WHERE vorgang_id = ? AND nachricht_id = ? AND (SELECT COUNT(*) FROM vorgang_belege"
                                       " WHERE vorgang_id = ?) > 1", (z["id"], n, z["id"])).rowcount
                    self._herausnahme_ergaenzen(db, z["id"], n, weg, [n] if beleg else [])
            akten = self._vorgang_akten_zusammenlegen(*ids)
            if self._punkte:
                db.execute("UPDATE vorgang_punkte SET vorgang_id = ? WHERE vorgang_id = ?", ids)
            # offen gewinnt; die ältere Lesemarke, damit nichts Neues verschwindet; ausgenommene Belege halten Claude weiter fern
            # nie geöffnet zählt wie in der Liste: neu ist, was in den letzten Tagen kam
            grenze = (datetime.now(timezone.utc) - timedelta(days=VORGANG_NEU_TAGE)).strftime("%Y-%m-%dT%H:%M:%SZ")
            db.execute("UPDATE vorgaenge SET name = ?, (stand, gelesen, neu) = (SELECT MAX(stand), CASE WHEN COUNT(gelesen) > 0"
                       " THEN MIN(COALESCE(gelesen, ?)) END, MAX(neu) FROM vorgaenge WHERE id IN (?, ?)) WHERE id = ?", (name, grenze, *ids, z["id"]))
            merknamen = [m[0] for m in db.execute("SELECT name FROM vorgang_merknamen WHERE vorgang_id = ?", (q["id"],))]
            self._merken(z["id"], [z["name"], q["name"], *merknamen], name)
            self._vorgang_vorschlaege_umhaengen(*ids)
            if self._vorgang_hinweise:  # der Claude-Verlauf geht mit (#681)
                db.execute("UPDATE person_hinweise SET vorgang_id = ? WHERE vorgang_id = ?", ids)
            db.execute("UPDATE vorgaenge SET aufgegangen_in = ? WHERE id = ?", ids)
            self._vermerken("ich", "vorgang", z["id"], "zusammengelegt", quelle=q["id"], name=q["name"], belege=q["belege"],
                            extrakte=extrakte, akten=akten, vorher=z["name"])
        return self.vorgang(z["id"])

    def _vorgang_akten_zusammenlegen(self, ziel: int, quelle: int) -> list[int]:
        """Alle Fassungen der Quelle hängen danach am Ziel, neu gezählt nach Zeit; die geltende (die des Ziels; die der Quelle, wenn das
        Ziel keine hat oder nur sie für Claude sichtbar ist) ist die höchste, die andere geltende steht gleich darunter. Die geltende
        wird zum Neuschreiben vorgemerkt. Antwort: die gewanderten Akten. Nur innerhalb einer Änderung."""
        db = self.db
        gewandert = [a[0] for a in db.execute("SELECT id FROM akten WHERE vorgang_id = ?", (quelle,))]
        gilt = {v: db.execute("SELECT id FROM akten WHERE vorgang_id = ? AND stand = 'gilt'", (v,)).fetchone() for v in (ziel, quelle)}
        sichtbar = {v: a and db.execute("SELECT 1 FROM akten a WHERE a.id = ?" + self._AKTE_SICHTBAR, (a["id"],)).fetchone() for v, a in gilt.items()}
        weicht = None
        if gilt[ziel] and gilt[quelle]:
            weicht = gilt[ziel if sichtbar[quelle] and not sichtbar[ziel] else quelle]["id"]
            db.execute("UPDATE akten SET stand = 'ersetzt' WHERE id = ?", (weicht,))
        db.execute("UPDATE akten SET vorgang_id = ? WHERE vorgang_id = ?", (ziel, quelle))
        alle = db.execute("SELECT id, stand FROM akten WHERE vorgang_id = ? ORDER BY stand = 'gilt', id IS ?, am, id", (ziel, weicht)).fetchall()
        db.executemany("UPDATE akten SET fassung = ? WHERE id = ?", [(n, a["id"]) for n, a in enumerate(alle, 1)])
        if alle and alle[-1]["stand"] == "gilt":
            db.execute("INSERT OR REPLACE INTO akten_neuschreiben (akte_id, grund, am) VALUES (?, 'zusammenfuehrung', ?)", (alle[-1]["id"], _jetzt()))
        return gewandert

    def _vorgang_vorschlaege_umhaengen(self, ziel: int, quelle: int) -> None:
        """Der Vorschlag zu diesem Paar ist erledigt; offene und getrennt gelassene der Quelle gelten für das Ziel weiter („Getrennt
        lassen“ geht vor). Nur innerhalb einer Änderung aufrufen."""
        db = self.db
        db.execute("UPDATE vorgang_vorschlaege SET stand = 'zusammengelegt' WHERE vorgang_a = ? AND vorgang_b = ?", sorted((ziel, quelle)))
        for z in db.execute("SELECT * FROM vorgang_vorschlaege WHERE stand != 'zusammengelegt' AND ? IN (vorgang_a, vorgang_b)", (quelle,)).fetchall():
            paar = sorted((ziel, z["vorgang_b"] if z["vorgang_a"] == quelle else z["vorgang_a"]))
            db.execute("INSERT INTO vorgang_vorschlaege (vorgang_a, vorgang_b, text, stand, wer, am) VALUES (?, ?, ?, ?, ?, ?)"
                       " ON CONFLICT (vorgang_a, vorgang_b) DO UPDATE SET stand = 'getrennt' WHERE excluded.stand = 'getrennt'",
                       (*paar, z["text"], z["stand"], z["wer"], z["am"]))
            db.execute("INSERT OR IGNORE INTO vorgang_vorschlag_belege (vorschlag_id, nachricht_id) SELECT p.id, b.nachricht_id"
                       " FROM vorgang_vorschlaege p, vorgang_vorschlag_belege b WHERE p.vorgang_a = ? AND p.vorgang_b = ? AND b.vorschlag_id = ?",
                       (*paar, z["id"]))
            db.execute("UPDATE vorgang_vorschlaege SET stand = 'zusammengelegt' WHERE id = ?", (z["id"],))

    def vorgang_vorschlagen(self, vorgang: int, anderer: int, text: str, belege, wer: str = "claude") -> int:
        """Claude schlägt vor, zwei Vorgänge zusammenzulegen (Begründung und Belege sind Pflicht); zusammengelegt wird nichts. Zum
        selben Paar gibt es nur einen Vorschlag, nach „Getrennt lassen“ keinen mehr (`vorschlag_abgelehnt`). Antwort: seine Nummer."""
        if wer != "claude":
            raise Fehler("eingabe")
        text = regeln.text_lesen(text, VORGANG_ANLASS, "eingabe", pflicht=True)
        belege = self._belege_lesen(belege)
        with self._schreiben() as db:
            paar = sorted(self.vorgang(v, fuer_claude=True)["id"] for v in (vorgang, anderer))
            if paar[0] == paar[1]:
                raise Fehler("eingabe")
            self._belege_pruefen(db, belege)
            alt = db.execute("SELECT id, stand FROM vorgang_vorschlaege WHERE vorgang_a = ? AND vorgang_b = ?", paar).fetchone()
            if alt and alt["stand"] == "getrennt":
                raise Fehler("vorschlag_abgelehnt")
            if alt and db.execute("SELECT 1 FROM vorgang_vorschlag_belege WHERE vorschlag_id = ?", (alt["id"],)).fetchone():
                return alt["id"]
            if alt:  # alle Belege sind gelöscht: mit den neuen wird er wieder sichtbar
                nummer = alt["id"]
                db.execute("UPDATE vorgang_vorschlaege SET text = ?, am = ? WHERE id = ?", (text, _jetzt(), nummer))
            else:
                nummer = db.execute("INSERT INTO vorgang_vorschlaege (vorgang_a, vorgang_b, text, wer, am) VALUES (?, ?, ?, ?, ?)",
                                    (*paar, text, wer, _jetzt())).lastrowid
            db.executemany("INSERT INTO vorgang_vorschlag_belege (vorschlag_id, nachricht_id) VALUES (?, ?)", [(nummer, b) for b in sorted(belege)])
            self._vermerken(wer, "vorgang", paar[0], "vorschlag", anderer=paar[1], belege=sorted(belege))
        return nummer

    def vorgang_vorschlaege(self) -> list[dict]:
        """Die offenen Vorschläge für die Seite, nur für den Betreiber: [{id, text, vorgaenge: [{id, name}] (der ältere zuerst),
        belege: [{nachricht, unterhaltung}]}]. Ohne verbliebenen Beleg fehlt ein Vorschlag."""
        ergebnis = []
        for z in self.db.execute("SELECT p.id, p.text, a.id AS a_id, a.name AS a_name, b.id AS b_id, b.name AS b_name FROM vorgang_vorschlaege p"
                                 " JOIN vorgaenge a ON a.id = p.vorgang_a JOIN vorgaenge b ON b.id = p.vorgang_b"
                                 " WHERE p.stand = 'offen' AND a.aufgegangen_in IS NULL AND b.aufgegangen_in IS NULL ORDER BY p.id").fetchall():
            belege = [{"nachricht": b["id"], "unterhaltung": b["unterhaltung_id"]} for b in self.db.execute(
                "SELECT n.id, n.unterhaltung_id FROM vorgang_vorschlag_belege vb JOIN nachrichten n ON n.id = vb.nachricht_id"
                " WHERE vb.vorschlag_id = ? ORDER BY n.id", (z["id"],))]
            if belege:
                ergebnis.append({"id": z["id"], "text": z["text"], "belege": belege,
                                 "vorgaenge": [{"id": z["a_id"], "name": z["a_name"]}, {"id": z["b_id"], "name": z["b_name"]}]})
        return ergebnis

    def vorgang_doppelte(self, fuer_claude: bool = False, hoechstens: int = DOPPELTE_HOECHSTENS) -> list[dict]:
        """Die Regel (Nulllinie, ohne Modell) für doppelte Vorgänge (#337): zwei offene Vorgänge mit mindestens einer gemeinsamen Person
        (aus den Unterhaltungen ihrer Belege) und ähnlichem Namen (`regeln.vorgang_namen_aehnlich`). Paare, zu denen es schon einen
        Vorschlag gibt (offen, getrennt gelassen oder zusammengelegt), fehlen: Abgelehntes kommt nie wieder. Liefert
        [{a: {id, name, anlass, belege}, b: {...}, personen: [{id, name}]}], der ältere Vorgang zuerst, höchstens `hoechstens`."""
        vorgaenge = [v for v in self.vorgaenge(fuer_claude) if v["stand"] == "offen"]
        bekannt = {(z[0], z[1]) for z in self.db.execute("SELECT vorgang_a, vorgang_b FROM vorgang_vorschlaege")}
        personen = {v["id"]: set(self.personen_in([r[0] for r in self.db.execute(
            "SELECT DISTINCT n.unterhaltung_id FROM vorgang_belege b JOIN nachrichten n ON n.id = b.nachricht_id WHERE b.vorgang_id = ?",
            (v["id"],))], fuer_claude)) for v in vorgaenge}
        namen = {}
        ergebnis = []
        for i, a in enumerate(vorgaenge):
            for b in vorgaenge[i + 1:]:
                gemeinsam = personen[a["id"]] & personen[b["id"]]
                if gemeinsam and (a["id"], b["id"]) not in bekannt and regeln.vorgang_namen_aehnlich(a["name"], b["name"]):
                    for p in gemeinsam - namen.keys():
                        namen[p] = self.db.execute("SELECT name FROM personen WHERE id = ?", (p,)).fetchone()[0]
                    ergebnis.append({"a": {k: a[k] for k in ("id", "name", "anlass", "belege")}, "b": {k: b[k] for k in ("id", "name", "anlass", "belege")},
                                     "personen": [{"id": p, "name": namen[p]} for p in sorted(gemeinsam)]})
                    if len(ergebnis) >= hoechstens:
                        return ergebnis
        return ergebnis

    def vorgang_getrennt_lassen(self, vorschlag_id: int) -> None:
        """Der Betreiber will die beiden getrennt lassen; der Vorschlag kommt nicht wieder."""
        with self._schreiben() as db:
            z = self._eins("SELECT * FROM vorgang_vorschlaege WHERE id = ?", self._nummer(vorschlag_id))
            if z["stand"] != "offen":
                raise Fehler("vorschlag_entschieden")
            db.execute("UPDATE vorgang_vorschlaege SET stand = 'getrennt' WHERE id = ?", (z["id"],))
            self._vermerken("ich", "vorgang", z["vorgang_a"], "getrennt_gelassen", anderer=z["vorgang_b"])

    # ---- Zuordnung neuer Nachrichten zu Vorgängen (#418): Claude ordnet mit Beleg zu, der Betreiber nimmt zurück ----

    # die Nachrichten ab einem geltenden Schnitt „Ab hier gehört nichts mehr dazu“ (#616), auch die erst später gekommenen
    _SCHNITT = ("SELECT n.id FROM vorgang_herausnahmen h JOIN nachrichten n ON n.unterhaltung_id = h.unterhaltung_id"
                " AND (n.zeit > h.ab_zeit OR (n.zeit = h.ab_zeit AND n.id >= h.nachricht_id))"
                " WHERE h.vorgang_id = ? AND h.art = 'ab_hier' AND h.zurueck_am = ''")

    def _zurueckgenommen(self, db, vorgang: int, nachricht: int) -> bool:
        if db.execute("SELECT 1 FROM vorgang_zuordnungen WHERE vorgang_id = ? AND nachricht_id = ? AND stand = 'zurueckgenommen'",
                      (vorgang, nachricht)).fetchone():
            return True
        return self._schnitt and db.execute(self._SCHNITT + " AND n.id = ?", (vorgang, nachricht)).fetchone() is not None

    def _zurueck_menge(self, db, vorgang: int) -> set[int]:
        """Die Nachrichten, die der Betreiber aus dem Vorgang genommen hat (#615), auch ab einem Schnitt (#616)."""
        if not self._zuordnung:
            return set()
        menge = {z[0] for z in db.execute("SELECT nachricht_id FROM vorgang_zuordnungen WHERE vorgang_id = ? AND stand = 'zurueckgenommen'", (vorgang,))}
        return menge | ({z[0] for z in db.execute(self._SCHNITT, (vorgang,))} if self._schnitt else set())

    def _nicht_zurueckgenommen(self, db, vorgang: int, belege) -> None:
        """Neue Belege für Akte und Punkte eines Vorgangs dürfen keine Nachricht sein, die der Betreiber herausgenommen hat (#615)."""
        if set(belege) & self._zurueck_menge(db, vorgang):
            raise Fehler("zuordnung_zurueckgenommen")

    def _vorgang_nachrichten(self, db, vorgang: int, fuer_claude: bool = False) -> set[int]:
        """Die Nachrichten, die im Vorgang stehen: Belege der Anlage, Zuordnungen und Auszüge mit dem Vorgang; Zurückgenommene nicht.
        Für Claude nur die, die er sehen darf."""
        zeilen = list(db.execute("SELECT nachricht_id FROM vorgang_belege WHERE vorgang_id = ?"
                                 " UNION SELECT nachricht_id FROM extrakte WHERE vorgang_id = ? AND stand = 'gilt'", (vorgang, vorgang)))
        if self._zuordnung:
            zeilen += db.execute("SELECT nachricht_id FROM vorgang_zuordnungen WHERE vorgang_id = ? AND stand = 'gilt'", (vorgang,)).fetchall()
        ids = {z[0] for z in zeilen} - self._zurueck_menge(db, vorgang)
        if fuer_claude and ids:
            ids = {z[0] for z in db.execute("SELECT n.id FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id"
                                            " WHERE n.id IN (SELECT value FROM json_each(?))" + _FUER_CLAUDE, (json.dumps(sorted(ids)),))}
        return ids

    def vorgang_zuordnen(self, vorgang: int, nachricht: int, belege, grund: str, wer: str = "claude") -> dict:
        """Claude ordnet eine Nachricht einem Vorgang zu, auch aus einem anderen Kanal, Konto oder von einer anderen Person. Der Grund
        sagt in einem Satz woran (höchstens `ZUORDNUNG_GRUND` Zeichen); die Belege müssen Nachrichten sein, die Claude sehen darf, und
        mindestens eine davon steht schon im Vorgang (`zuordnung_beleg`). Was der Betreiber zurückgenommen hat, kommt nie wieder
        (`zuordnung_zurueckgenommen`). Ein vorhandener Auszug der Nachricht wandert in den Vorgang. Wiederholen ersetzt Grund und
        Belege. Gilt sofort, ändert nichts an den Quellen. Antwort: {vorgang, nachricht, belege, grund, wer, am}."""
        if wer != "claude" or not self._zuordnung:
            raise Fehler("eingabe")
        grund = regeln.text_lesen(grund, ZUORDNUNG_GRUND, "eingabe", pflicht=True)
        if "\n" in grund:
            raise Fehler("eingabe")
        nachricht = self._nummer_oder(nachricht, "beleg_unbekannt")
        belege = self._belege_lesen(belege)
        with self._schreiben() as db:
            vorgang = self.vorgang(vorgang, fuer_claude=True)["id"]
            self._belege_pruefen(db, [nachricht, *belege])
            if self._zurueckgenommen(db, vorgang, nachricht):
                raise Fehler("zuordnung_zurueckgenommen")
            if not (set(belege) - {nachricht}) & self._vorgang_nachrichten(db, vorgang, True):
                raise Fehler("zuordnung_beleg")
            belege = sorted({nachricht, *belege})
            am = _jetzt()
            db.execute("INSERT INTO vorgang_zuordnungen (vorgang_id, nachricht_id, grund, stand, wer, am) VALUES (?, ?, ?, 'gilt', ?, ?)"
                       " ON CONFLICT (vorgang_id, nachricht_id) DO UPDATE SET grund = excluded.grund, wer = excluded.wer, am = excluded.am",
                       (vorgang, nachricht, grund, wer, am))
            nummer = db.execute("SELECT id FROM vorgang_zuordnungen WHERE vorgang_id = ? AND nachricht_id = ?", (vorgang, nachricht)).fetchone()[0]
            db.execute("DELETE FROM vorgang_zuordnung_belege WHERE zuordnung_id = ?", (nummer,))
            db.executemany("INSERT INTO vorgang_zuordnung_belege (zuordnung_id, nachricht_id) VALUES (?, ?)", [(nummer, b) for b in belege])
            db.execute("INSERT OR IGNORE INTO vorgang_belege (vorgang_id, nachricht_id) VALUES (?, ?)", (vorgang, nachricht))
            db.execute("UPDATE extrakte SET vorgang_id = ? WHERE nachricht_id = ? AND stand = 'gilt' AND vorgang_id IS NULL", (vorgang, nachricht))
            self._vermerken(wer, "vorgang", vorgang, "zugeordnet", nachricht=nachricht, belege=belege)
        return {"vorgang": vorgang, "nachricht": nachricht, "belege": belege, "grund": grund, "wer": wer, "am": am}

    def vorgang_nachrichten_ids(self, vorgang_id: int, fuer_claude: bool = False) -> set[int]:
        """Die Nummern der Nachrichten eines Vorgangs (#425); für Claude nur die sichtbaren, und ein unsichtbarer Vorgang fehlt (`unbekannt`)."""
        return self._vorgang_nachrichten(self.db, self.vorgang(vorgang_id, fuer_claude)["id"], fuer_claude)

    def vorgang_nachrichten_seite(self, vorgang_id: int, vor: int | None = None, anzahl: int = 40, zeichen: int = 30000, fuer_claude: bool = False) -> dict:
        """Die Nachrichten eines Vorgangs über alle Kanäle (#425, für die Frage an Claude): {nachrichten (zeitlich geordnet), weiter (Nummer
        oder None), gesamt}. Die jüngsten kommen zuerst; `vor` (aus `weiter`) führt zu den älteren. Der Text einer Seite bleibt unter `zeichen`
        (die jüngste ist immer dabei). Für Claude nur Nachrichten, die er sehen darf; ein Vorgang, den er nicht sehen darf, fehlt (`unbekannt`)."""
        v = self.vorgang(vorgang_id, fuer_claude)
        ids = self._vorgang_nachrichten(self.db, v["id"], fuer_claude)
        zeilen = sorted((self.nachricht(i, fuer_claude) for i in ids), key=lambda n: (n["zeit"], n["id"]), reverse=True)
        if vor is not None:
            stelle = next((i for i, n in enumerate(zeilen) if n["id"] == vor), None)
            zeilen = zeilen[stelle + 1:] if stelle is not None else []
        seite, summe = [], 0
        for n in zeilen:
            if seite and (len(seite) >= anzahl or summe + len(n["text"] or "") > zeichen):
                break
            seite.append(n)
            summe += len(n["text"] or "")
        weiter = seite[-1]["id"] if len(seite) < len(zeilen) else None
        return {"nachrichten": seite[::-1], "weiter": weiter, "gesamt": len(ids)}

    def vorgang_chat(self, vorgang_id: int, vor: int | None = None, anzahl: int = 30) -> dict:
        """Die Zeitleiste des Vorgangs als Chat (#574, nur für den Betreiber): die zugeordneten Originalnachrichten über alle Kanäle,
        je mit dem `kanal` ihres Kontos, wie `vorgang_nachrichten_seite` ({nachrichten (zeitlich geordnet), weiter, gesamt})."""
        seite = self.vorgang_nachrichten_seite(vorgang_id, vor, anzahl)
        for n in seite["nachrichten"]:
            n["kanal"] = self.db.execute("SELECT k.kanal FROM unterhaltungen u JOIN konten k ON k.id = u.konto_id WHERE u.id = ?", (n["unterhaltung"],)).fetchone()[0]
        return seite

    def vorgang_zuordnung_zurueck(self, vorgang: int, nachricht: int) -> dict:
        """„Gehört nicht dazu“ (nur der Betreiber): Die Nachricht verlässt den Vorgang; ihr Auszug bleibt, aber ohne Vorgang. Sie kommt
        nie wieder hinein (`zuordnung_zurueckgenommen`), und die Regel schlägt sie nicht mehr vor. Der letzte Beleg eines Vorgangs bleibt
        stehen, damit er bestehen bleibt. Stützt sich die geltende Akte auf die Nachricht, ist sie zum Neuschreiben vorgemerkt (#615); auf der
        Seite fehlt die Nachricht unter den Belegen von Akte und Punkten. Unbekannt, wenn die Nachricht nicht im Vorgang steht.
        Antwort: `vorgang_seite` mit `herausnahme` {id (für „Rückgängig“, #616), anzahl}."""
        with self._schreiben() as db:
            v = self.vorgang(vorgang)
            nachricht = self._nummer(nachricht)
            if nachricht not in self._vorgang_nachrichten(db, v["id"]):
                raise Fehler("unbekannt")
            z = db.execute("SELECT stand, grund, wer, am FROM vorgang_zuordnungen WHERE vorgang_id = ? AND nachricht_id = ?", (v["id"], nachricht)).fetchone()
            db.execute("INSERT INTO vorgang_zuordnungen (vorgang_id, nachricht_id, stand, wer, am) VALUES (?, ?, 'zurueckgenommen', 'ich', ?)"
                       " ON CONFLICT (vorgang_id, nachricht_id) DO UPDATE SET stand = 'zurueckgenommen', wer = 'ich', am = excluded.am", (v["id"], nachricht, _jetzt()))
            vorher = self._aus_vorgang_nehmen(db, v["id"], [nachricht], "zuordnung_zurueck") | {"zuordnung": dict(z) if z else None}
            nummer = self._herausnahme_merken(db, v["id"], nachricht, "eine", vorher)
            self._vermerken("ich", "vorgang", v["id"], "zuordnung_zurueck", nachricht=nachricht)
        return self.vorgang_seite(v["id"]) | {"herausnahme": {"id": nummer, "anzahl": 1}}

    def vorgang_ab_hier(self, vorgang: int, nachricht: int) -> dict:
        """„Ab hier gehört nichts mehr dazu“ (#616, nur der Betreiber): Die Nachricht und alle späteren ihrer Unterhaltung verlassen den Vorgang
        wie bei „Gehört nicht dazu“, auch die, die erst noch kommen; die früheren bleiben. Bliebe nichts im Vorgang, lehnt der Dienst ab
        (`vorgang_leer`); unbekannt, wenn die Nachricht nicht im Vorgang steht. Die Akte ist bei Bedarf zum Neuschreiben vorgemerkt
        (`grund` schnitt). Antwort: `vorgang_seite` mit `herausnahme` {id (für „Rückgängig“), anzahl (so viele Nachrichten verließen ihn)}."""
        if not (self._schnitt and self._zuordnung):
            raise Fehler("eingabe")
        with self._schreiben() as db:
            v = self.vorgang(vorgang)
            nachricht = self._nummer(nachricht)
            stand = self._vorgang_nachrichten(db, v["id"])
            if nachricht not in stand:
                raise Fehler("unbekannt")
            z = db.execute("SELECT unterhaltung_id, zeit FROM nachrichten WHERE id = ?", (nachricht,)).fetchone()
            ab = stand & {r[0] for r in db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id = ? AND (zeit > ? OR (zeit = ? AND id >= ?))",
                                                   (z["unterhaltung_id"], z["zeit"], z["zeit"], nachricht))}
            if not stand - ab:
                raise Fehler("vorgang_leer")
            nummer = self._herausnahme_merken(db, v["id"], nachricht, "ab_hier", self._aus_vorgang_nehmen(db, v["id"], sorted(ab), "schnitt"))
            self._vermerken("ich", "vorgang", v["id"], "ab_hier", nachricht=nachricht, nachrichten=sorted(ab))
        return self.vorgang_seite(v["id"]) | {"herausnahme": {"id": nummer, "anzahl": len(ab)}}

    def vorgang_herausnahme_zurueck(self, herausnahme: int) -> dict:
        """„Rückgängig“ nach „Gehört nicht dazu“ oder „Ab hier gehört nichts mehr dazu“ (#616, nur der Betreiber): stellt Belege, Auszüge,
        Zuordnung und Akte wie davor her; die Nachrichten sind wieder frei. Nur die neueste geltende Herausnahme eines Vorgangs
        (`herausnahme_spaeter`); eine schon zurückgenommene ist unbekannt. Antwort: `vorgang_seite`."""
        if not self._schnitt:
            raise Fehler("unbekannt")
        with self._schreiben() as db:
            h = db.execute("SELECT * FROM vorgang_herausnahmen WHERE id = ? AND zurueck_am = ''", (self._nummer(herausnahme),)).fetchone()
            if h is None:
                raise Fehler("unbekannt")
            if db.execute("SELECT 1 FROM vorgang_herausnahmen WHERE vorgang_id = ? AND id > ? AND zurueck_am = ''", (h["vorgang_id"], h["id"])).fetchone():
                raise Fehler("herausnahme_spaeter")
            v, vorher = h["vorgang_id"], json.loads(h["vorher"])
            db.executemany("INSERT OR IGNORE INTO vorgang_belege (vorgang_id, nachricht_id) VALUES (?, ?)", [(v, b) for b in vorher["belege"]])
            db.execute("UPDATE extrakte SET vorgang_id = ? WHERE vorgang_id IS NULL AND id IN (SELECT value FROM json_each(?))", (v, json.dumps(vorher["extrakte"])))
            if vorher["akte"]:
                db.execute("DELETE FROM akten_neuschreiben WHERE akte_id = ?", (vorher["akte"],))
            if h["art"] == "eine" and vorher["zuordnung"] is None:
                db.execute("DELETE FROM vorgang_zuordnungen WHERE vorgang_id = ? AND nachricht_id = ?", (v, h["nachricht_id"]))
            elif h["art"] == "eine":
                db.execute("UPDATE vorgang_zuordnungen SET stand = :stand, grund = :grund, wer = :wer, am = :am WHERE vorgang_id = :v AND nachricht_id = :n",
                           vorher["zuordnung"] | {"v": v, "n": h["nachricht_id"]})
            db.execute("UPDATE vorgang_herausnahmen SET zurueck_am = ? WHERE id = ?", (_jetzt(), h["id"]))
            self._vermerken("ich", "vorgang", v, "herausnahme_zurueck", herausnahme=h["id"], nachricht=h["nachricht_id"])
        return self.vorgang_seite(v)

    def _aus_vorgang_nehmen(self, db, vorgang: int, nachrichten: list[int], grund: str) -> dict:
        """Nimmt Nachrichten aus dem Vorgang (#615, #616): ihre Belege fallen weg (der letzte des Vorgangs bleibt, damit er besteht), ihre
        Auszüge verlieren den Vorgang, und stützt sich die geltende Akte auf eine von ihnen, ist sie zum Neuschreiben vorgemerkt (`grund`).
        Antwort: der Stand davor für „Rückgängig“ {belege, extrakte, akte (nur eine hier neu gesetzte Vormerkung)}."""
        liste, belege = json.dumps(sorted(nachrichten)), []
        for (b,) in db.execute("SELECT nachricht_id FROM vorgang_belege WHERE vorgang_id = ? AND nachricht_id IN (SELECT value FROM json_each(?))",
                               (vorgang, liste)).fetchall():
            if db.execute("SELECT COUNT(*) FROM vorgang_belege WHERE vorgang_id = ?", (vorgang,)).fetchone()[0] > 1:
                db.execute("DELETE FROM vorgang_belege WHERE vorgang_id = ? AND nachricht_id = ?", (vorgang, b))
                belege.append(b)
        extrakte = [e[0] for e in db.execute("SELECT id FROM extrakte WHERE vorgang_id = ? AND nachricht_id IN (SELECT value FROM json_each(?))", (vorgang, liste))]
        db.execute("UPDATE extrakte SET vorgang_id = NULL WHERE id IN (SELECT value FROM json_each(?))", (json.dumps(extrakte),))
        akte = None
        z = self._akten_neu and db.execute("SELECT a.id FROM akten a JOIN akte_belege b ON b.akte_id = a.id WHERE a.vorgang_id = ? AND a.stand = 'gilt'"
                                           " AND b.nachricht_id IN (SELECT value FROM json_each(?))", (vorgang, liste)).fetchone()
        # die Akte stützt sich auf eine der Nachrichten: Claude schreibt sie neu (#615); eine frühere Vormerkung bleibt, wie sie ist
        if z and not db.execute("SELECT 1 FROM akten_neuschreiben WHERE akte_id = ?", (z[0],)).fetchone():
            akte = z[0]
            db.execute("INSERT INTO akten_neuschreiben (akte_id, grund, am) VALUES (?, ?, ?)", (z[0], grund, _jetzt()))
        return {"belege": belege, "extrakte": extrakte, "akte": akte}

    def _herausnahme_ergaenzen(self, db, vorgang: int, nachricht: int, extrakte: list[int], belege: list[int]) -> None:
        """Beim Zusammenlegen hält eine geltende Herausnahme Nachrichten des hineingelegten Vorgangs draußen (#616): Was dabei wegfällt,
        kommt in ihren Stand davor, damit „Rückgängig“ auch das zurückholt (die neueste, die die Nachricht trifft)."""
        if not (self._schnitt and (extrakte or belege)):
            return
        h = db.execute("SELECT id, vorher FROM vorgang_herausnahmen h WHERE vorgang_id = :v AND zurueck_am = '' AND ((art = 'eine' AND nachricht_id = :n)"
                       " OR (art = 'ab_hier' AND EXISTS (SELECT 1 FROM nachrichten n WHERE n.id = :n AND n.unterhaltung_id = h.unterhaltung_id"
                       " AND (n.zeit > h.ab_zeit OR (n.zeit = h.ab_zeit AND n.id >= h.nachricht_id))))) ORDER BY id DESC LIMIT 1",
                       {"v": vorgang, "n": nachricht}).fetchone()
        if h is None:
            return
        vorher = json.loads(h["vorher"])
        vorher["extrakte"] = sorted(set(vorher["extrakte"]) | set(extrakte))
        vorher["belege"] = sorted(set(vorher["belege"]) | set(belege))
        db.execute("UPDATE vorgang_herausnahmen SET vorher = ? WHERE id = ?", (json.dumps(vorher), h["id"]))

    def _herausnahme_merken(self, db, vorgang: int, nachricht: int, art: str, vorher: dict) -> int | None:
        if not self._schnitt:
            return None
        z = db.execute("SELECT unterhaltung_id, zeit FROM nachrichten WHERE id = ?", (nachricht,)).fetchone()
        return db.execute("INSERT INTO vorgang_herausnahmen (vorgang_id, nachricht_id, unterhaltung_id, ab_zeit, art, vorher, wer, am)"
                          " VALUES (?, ?, ?, ?, ?, ?, 'ich', ?)", (vorgang, nachricht, z[0], z[1], art, json.dumps(vorher), _jetzt())).lastrowid

    def _nachricht_fuer_regel(self, nachricht: int) -> dict:
        z = self.db.execute("SELECT betreff, text FROM nachrichten WHERE id = ?", (nachricht,)).fetchone()
        return {"betreff": z["betreff"] or "", "text": z["text"] or "",
                "anhaenge": [dict(a) for a in self.db.execute("SELECT name, groesse FROM anhaenge WHERE nachricht_id = ?", (nachricht,))]}

    def _vorgang_personen(self, v: dict, fuer_claude: bool) -> set[int]:
        """Die Personen, die in den Unterhaltungen der Nachrichten eines Vorgangs vorkommen (aufgegangene als die bleibende)."""
        stand = sorted(self._vorgang_nachrichten(self.db, v["id"], fuer_claude))
        unterhaltungen = sorted({r[0] for r in self.db.execute("SELECT unterhaltung_id FROM nachrichten WHERE id IN (SELECT value FROM json_each(?))",
                                                               (json.dumps(stand),))})
        return {self._person_bleibend(p) for p in self.personen_in(unterhaltungen, fuer_claude)}

    def vorgang_zuordnung_kandidaten(self, nachricht: int, fuer_claude: bool = False) -> list[dict]:
        """Die Regel (Nulllinie, ohne Modell) für die Zuordnung (#418): Zu welchen offenen Vorgängen gehört die eingehende Nachricht,
        die noch in keinem steht? Absender ist eine Person, die schon in einem Vorgang vorkommt (aus den Unterhaltungen seiner
        Nachrichten, auch anderer Kanäle), und die Nachricht bezieht sich auf eine seiner Nachrichten (`regeln.zuordnung_bezug`).
        Zurückgenommenes fehlt. Liefert [{vorgang: {id, name}, bezug, beleg}], der stärkste Bezug und die jüngste Nachricht je Vorgang."""
        nachricht = self._nummer(nachricht)
        z = self.db.execute("SELECT n.richtung, n.unterhaltung_id, kn.person_id FROM nachrichten n LEFT JOIN kennungen kn ON kn.id = n.absender_id"
                            " WHERE n.id = ?", (nachricht,)).fetchone()
        if not self._zuordnung or z is None or z["richtung"] != "eingehend" or z["person_id"] is None:
            return []
        absender = self._person_bleibend(z["person_id"])
        if self.db.execute("SELECT 1 FROM extrakte WHERE nachricht_id = ? AND stand = 'gilt' AND vorgang_id IS NOT NULL", (nachricht,)).fetchone() \
                or self.db.execute("SELECT 1 FROM vorgang_belege WHERE nachricht_id = ?", (nachricht,)).fetchone():
            return []
        neu = self._nachricht_fuer_regel(nachricht)
        ergebnis = []
        for v in self.vorgaenge(fuer_claude):
            if v["stand"] != "offen" or self._zurueckgenommen(self.db, v["id"], nachricht):
                continue
            if absender not in self._vorgang_personen(v, fuer_claude):
                continue
            besser = None
            for m in sorted(self._vorgang_nachrichten(self.db, v["id"], fuer_claude), reverse=True):
                bezug = regeln.zuordnung_bezug(neu, self._nachricht_fuer_regel(m))
                if bezug and (besser is None or regeln.ZUORDNUNG_BEZUEGE.index(bezug) < regeln.ZUORDNUNG_BEZUEGE.index(besser[0])):
                    besser = (bezug, m)
            if besser:
                ergebnis.append({"vorgang": {"id": v["id"], "name": v["name"]}, "bezug": besser[0], "beleg": besser[1]})
        return ergebnis

    def vorgang_zuordnung_vorschlaege(self, unterhaltung: int, fuer_claude: bool = False, hoechstens: int = 20) -> list[dict]:
        """Die Regel (`vorgang_zuordnung_kandidaten`) für die jüngsten eingehenden Nachrichten der Unterhaltung und ihres Verlaufs (#418):
        [{nachricht, vorgang: {id, name}, bezug, beleg}], die jüngste Nachricht zuerst."""
        ids = self._verlauf_ids(self._unterhaltung_zeile(unterhaltung, fuer_claude)["id"])
        zeilen = self.db.execute("SELECT id FROM nachrichten WHERE richtung = 'eingehend' AND unterhaltung_id IN (" + ",".join("?" * len(ids))
                                 + ") ORDER BY zeit DESC, id DESC LIMIT ?", (*ids, hoechstens)).fetchall()
        return [{"nachricht": z[0], **k} for z in zeilen for k in self.vorgang_zuordnung_kandidaten(z[0], fuer_claude)]

    def vorgang_zuordnung_offen(self, unterhaltung: int, fuer_claude: bool = False, hoechstens: int = 20, vorgaenge: int = 40) -> dict:
        """Was Claude beim Zuordnen (#418) braucht: `nachrichten` = die jüngsten eingehenden Nachrichten der Unterhaltung und ihres Verlaufs,
        die noch in keinem Vorgang stehen, und `vorgaenge` = die offenen Vorgänge [{id, name}], die jüngsten zuerst (höchstens `vorgaenge`),
        `gleiche_person` = je Nachricht die Vorgänge, in denen ihr Absender schon vorkommt. Ohne Nachrichten ohne Vorgang bleibt alles leer."""
        if not self._zuordnung:
            return {"nachrichten": [], "vorgaenge": [], "gleiche_person": []}
        ids = self._verlauf_ids(self._unterhaltung_zeile(unterhaltung, fuer_claude)["id"])
        zeilen = self.db.execute(
            "SELECT n.id FROM nachrichten n WHERE n.richtung = 'eingehend' AND n.unterhaltung_id IN (" + ",".join("?" * len(ids)) + ")"
            " AND NOT EXISTS (SELECT 1 FROM vorgang_belege b WHERE b.nachricht_id = n.id)"
            " AND NOT EXISTS (SELECT 1 FROM extrakte e WHERE e.nachricht_id = n.id AND e.stand = 'gilt' AND e.vorgang_id IS NOT NULL)"
            " ORDER BY n.zeit DESC, n.id DESC LIMIT ?", (*ids, hoechstens)).fetchall()
        offene = [v for v in self.vorgaenge(fuer_claude) if v["stand"] == "offen"][::-1][:vorgaenge] if zeilen else []
        personen = {v["id"]: self._vorgang_personen(v, fuer_claude) for v in offene}
        absender = {z[0]: z[1] for z in self.db.execute(
            "SELECT n.id, kn.person_id FROM nachrichten n JOIN kennungen kn ON kn.id = n.absender_id WHERE n.id IN (SELECT value FROM json_each(?))",
            (json.dumps([z[0] for z in zeilen]),))}
        gleiche = [{"nachricht": n, "vorgaenge": [v["id"] for v in offene if self._person_bleibend(absender[n]) in personen[v["id"]]]}
                   for n in sorted(absender) if absender[n] is not None]
        return {"nachrichten": sorted(z[0] for z in zeilen), "vorgaenge": [{"id": v["id"], "name": v["name"]} for v in offene],
                "gleiche_person": [g for g in gleiche if g["vorgaenge"]]}

    # ---- Zustand je Vorgang (#419): du bist dran · andere sind dran · ruht · erledigt ----

    def _heute(self, jetzt: str) -> str:
        """Der Tag der Instanz (nicht der UTC-Tag) zum Zeitpunkt `jetzt`, JJJJ-MM-TT."""
        return datetime.fromisoformat(jetzt[:-1] + "+00:00").astimezone(self.zeitzone).date().isoformat()

    def _zustand_nachrichten(self, db, vorgang: int, fuer_claude: bool = False) -> list[int]:
        """Die Nachrichten, nach denen der Zustand sich richtet: die des Vorgangs und, damit eine Antwort im selben Mail-Faden sofort zählt, auch
        die übrigen Nachrichten der Mail-Unterhaltungen, in denen er Nachrichten hat (Chats sind keine Fäden: dort zählt nur, was im Vorgang steht).
        Zurückgenommenes zählt nie."""
        ids = self._vorgang_nachrichten(db, vorgang, fuer_claude)
        if ids:
            ids |= {z[0] for z in db.execute(
                "SELECT n.id FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id"
                " WHERE k.kanal = 'mail' AND n.unterhaltung_id IN (SELECT unterhaltung_id FROM nachrichten WHERE id IN (SELECT value FROM json_each(?)))",
                (json.dumps(sorted(ids)),))}
            ids -= self._zurueck_menge(db, vorgang)
        return sorted(ids)

    def _zustand_regel(self, db, v: dict, jetzt: str, fuer_claude: bool = False) -> dict:
        """Die feste Regel (Nulllinie, ohne Modell): Ist die letzte zählende Nachricht des Vorgangs (nicht automatisch, nicht in der
        Zukunft) vom Betreiber, sind andere dran, sonst er; ohne Nachricht er. Antwort: {zustand, seit}."""
        z = db.execute("SELECT zeit, richtung FROM nachrichten WHERE id IN (SELECT value FROM json_each(?)) AND zeit <= ?" + self._zaehlt
                       + " ORDER BY zeit DESC, id DESC LIMIT 1", (json.dumps(self._zustand_nachrichten(db, v["id"], fuer_claude)), jetzt)).fetchone()
        if z is None:
            return {"zustand": "du", "seit": v["angelegt"]}
        return {"zustand": "andere" if z["richtung"] == "ausgehend" else "du", "seit": z["zeit"]}

    def _neuer_als(self, db, vorgang: int, am: str, jetzt: str, fuer_claude: bool = False) -> bool:
        """Kam nach `am` eine zählende Nachricht in den Vorgang (nach Zeit oder nach Aufnahme)? Dann ist eine frühere Wahl überholt."""
        return db.execute("SELECT 1 FROM nachrichten WHERE id IN (SELECT value FROM json_each(?)) AND zeit <= ? AND (zeit > ? OR COALESCE(aufgenommen, zeit) > ?)"
                          + self._zaehlt + " LIMIT 1", (json.dumps(self._zustand_nachrichten(db, vorgang, fuer_claude)), jetzt, am, am)).fetchone() is not None

    def vorgang_zustand(self, vorgang: int, jetzt: str | None = None, fuer_claude: bool = False) -> dict:
        """Wie `_vorgang_zustand_roh`, dazu `seit_tage` (#497): ganze Kalendertage zwischen `seit` und `jetzt`, gezählt in der Zeitzone der
        Instanz (nicht UTC, nicht die des Geräts), nie negativ. Die Oberfläche zeigt damit „seit heute“ / „seit n Tagen“."""
        jetzt = jetzt or _jetzt()
        z = self._vorgang_zustand_roh(vorgang, jetzt, fuer_claude)
        z["seit_tage"] = max(0, (date.fromisoformat(self._heute(jetzt)) - date.fromisoformat(self._heute(z["seit"]))).days) if z["seit"] else 0
        return z

    def _vorgang_zustand_roh(self, vorgang: int, jetzt: str, fuer_claude: bool = False) -> dict:
        """Der Zustand des Vorgangs für den Betreiber: {zustand (du, andere, ruht, erledigt), seit, bis, wer (regel, claude, ich), grund,
        belege, regel (was die feste Regel sagt)}. Reihenfolge: erledigt; eine Wahl (Claude oder Betreiber): „ruht“ bis zu seinem Tag, „du“ und
        „andere“ solange keine zählende Nachricht danach kam; sonst die Regel. Der Betreiber überschreibt Claude; Claude nie den Betreiber."""
        v = self.vorgang(vorgang, fuer_claude)
        regel = self._zustand_regel(self.db, v, jetzt, fuer_claude)
        z = self.db.execute("SELECT * FROM vorgang_zustaende WHERE vorgang_id = ?", (v["id"],)).fetchone() if self._vzustand else None
        belege = lambda: [b[0] for b in self.db.execute("SELECT nachricht_id FROM vorgang_zustand_belege WHERE vorgang_id = ? ORDER BY nachricht_id", (v["id"],))]  # noqa: E731
        if v["stand"] == "erledigt":
            seit = z["am"] if z and z["zustand"] == "erledigt" else v["angelegt"]
            return {"zustand": "erledigt", "seit": seit, "bis": None, "wer": z["wer"] if z and z["zustand"] == "erledigt" else "ich", "grund": "", "belege": [], "regel": regel["zustand"]}
        if z and z["zustand"] != "erledigt":
            gilt = self._heute(jetzt) <= z["bis"] if z["zustand"] == "ruht" else not self._neuer_als(self.db, v["id"], z["am"], jetzt, fuer_claude)
            if gilt:
                return {"zustand": z["zustand"], "seit": z["seit"], "bis": z["bis"], "wer": z["wer"], "grund": z["grund"],
                        "belege": belege() if z["wer"] == "claude" else [], "regel": regel["zustand"]}
        return {"zustand": regel["zustand"], "seit": regel["seit"], "bis": None, "wer": "regel", "grund": "", "belege": [], "regel": regel["zustand"]}

    def _nachfassen(self, v: dict, z: dict, jetzt: str) -> dict | None:
        """Wann Nachfassen fällig ist (#422, feste Regel ohne Modell): nur wenn andere dran sind. Mit Zusage einen Werktag nach dem zugesagten
        Tag, sonst `NACHFASSEN_WERKTAGE` Werktage nach `seit`; hat der Betreiber „Noch warten“ getippt und kam danach nichts Neues, gilt der spätere
        Tag. Antwort {ab (Tag), faellig, zusage} oder nichts."""
        if z["zustand"] != "andere":
            return None
        ab = regeln.werktage_nach(z["bis"], NACHFASSEN_NACH_ZUSAGE) if z["bis"] else regeln.werktage_nach(self._heute(z["seit"]), NACHFASSEN_WERKTAGE)
        warten = self.db.execute("SELECT ab, am FROM vorgang_nachfassen WHERE vorgang_id = ?", (v["id"],)).fetchone() if self._nachfassen_ok else None
        if warten and not self._neuer_als(self.db, v["id"], warten["am"], jetzt):
            ab = max(ab, warten["ab"])
        return {"ab": ab, "faellig": self._heute(jetzt) >= ab, "zusage": bool(z["bis"])}

    def vorgang_warten(self, vorgang: int, jetzt: str | None = None) -> dict:
        """Der Betreiber tippt „Noch warten“: Ist Nachfassen fällig, rückt es um `NACHFASSEN_WERKTAGE` Werktage ab heute (`eingabe`, wenn es nicht
        fällig ist). Kommt vorher eine Nachricht, beginnt die Wartezeit ohnehin neu. Antwort: `vorgang_seite`."""
        jetzt = jetzt or _jetzt()
        v = self.vorgang(vorgang)
        z = self.vorgang_zustand(v["id"], jetzt) if self._nachfassen_ok else None
        f = self._nachfassen(v, z, jetzt) if z else None
        if not f or not f["faellig"]:
            raise Fehler("eingabe")
        ab = regeln.werktage_nach(self._heute(jetzt), NACHFASSEN_WERKTAGE)
        with self._schreiben() as db:
            db.execute("INSERT INTO vorgang_nachfassen (vorgang_id, ab, am) VALUES (?, ?, ?)"
                       " ON CONFLICT (vorgang_id) DO UPDATE SET ab = excluded.ab, am = excluded.am", (v["id"], ab, jetzt))
            self._vermerken("ich", "vorgang", v["id"], "nachfassen_warten", ab=ab)
        return self.vorgang_seite(v["id"], jetzt)

    def nachfassen_entwurf_offen(self, jetzt: str, anzahl: int) -> list[dict]:
        """Vorgänge, für die der Eingangslauf einen Nachfass-Entwurf vorab anlegen soll (#422): Nachfassen ist fällig, Claude darf den Vorgang sehen,
        und es gibt eine Nachricht, auf die sich der Entwurf bezieht (die jüngste eingehende persönliche Nachricht des Vorgangs, die Claude sehen darf,
        nicht automatisch). Kein Entwurf, wenn dort ein Entwurf des Betreibers offen ist oder Claude seit der letzten Nachricht des Betreibers schon
        einen angelegt hat (auch einen verworfenen: was der Betreiber verwarf, legt Claude nicht neu an), nach `NACHHOLEN_VERSUCHE` Versuchen oder
        im Abstand, und nie mehr, als das Tageslimit über der Reserve für neue Post frei lässt. Je Eintrag {vorgang, unterhaltung, nachricht}."""
        frei = ENTWUERFE_JE_TAG - NACHHOLEN_RESERVE - self._entwuerfe_heute(self.db)
        if min(anzahl, frei) <= 0 or not self._nachfassen_ok:
            return []
        ergebnis = []
        for v in self.vorgaenge():
            z = self.vorgang_zustand(v["id"], jetzt)
            f = self._nachfassen(v, z, jetzt) if v["stand"] != "erledigt" else None
            if not f or not f["faellig"]:
                continue
            try:
                self.vorgang(v["id"], fuer_claude=True)
            except Fehler:
                continue
            ids = self._zustand_nachrichten(self.db, v["id"], True)
            # der Entwurf geht in die Unterhaltung, in der der Betreiber zuletzt geschrieben hat (nicht in eine andere des Vorgangs)
            o = self.db.execute("SELECT unterhaltung_id FROM nachrichten WHERE id IN (SELECT value FROM json_each(?)) AND richtung = 'ausgehend'"
                                " AND zeit <= ?" + self._zaehlt + " ORDER BY zeit DESC, id DESC LIMIT 1", (json.dumps(ids), jetzt)).fetchone()
            a = self.db.execute(
                "SELECT n.id, n.unterhaltung_id, kn.art AS von_art, kn.wert AS von_wert FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
                " JOIN konten k ON k.id = u.konto_id LEFT JOIN kennungen kn ON kn.id = n.absender_id WHERE n.id IN (SELECT value FROM json_each(?))"
                " AND n.richtung = 'eingehend' AND u.art = 'direkt' AND n.zeit <= ? AND (? IS NULL OR n.unterhaltung_id = ?)" + self._zaehlt + _FUER_CLAUDE
                + " ORDER BY n.zeit DESC, n.id DESC LIMIT 1", (json.dumps(ids), jetzt, o and o[0], o and o[0])).fetchone()
            if not a or not a["von_wert"] or regeln.automatischer_absender(a["von_art"], a["von_wert"]):
                continue
            if self.db.execute("SELECT 1 FROM entwuerfe WHERE nachricht_id = ? AND (zustand = 'offen' OR (herkunft = 'claude' AND zeit >= ?))",
                               (a["id"], z["seit"])).fetchone():
                continue
            versuch = self.db.execute("SELECT wert FROM app_einstellungen WHERE schluessel = ?", (f"nachfassen:{v['id']}",)).fetchone()
            if versuch:
                zahl, _, rest = versuch[0].partition(";")
                zuletzt, _, seit = rest.partition(";")
                if seit == z["seit"] and (int(zahl) >= NACHHOLEN_VERSUCHE or (
                        self._zeit_lesen(jetzt) - self._zeit_lesen(zuletzt)).total_seconds() < NACHHOLEN_ABSTAND):
                    continue
            ergebnis.append({"vorgang": v["id"], "unterhaltung": a["unterhaltung_id"], "nachricht": a["id"], "seit": z["seit"]})
        return ergebnis[:min(anzahl, frei)]

    def nachfassen_versuch(self, vorgang: int, jetzt: str) -> None:
        """Der Eingangslauf vermerkt vor dem Lauf einen Versuch für dieses Nachfassen (Zahl, Zeitpunkt, Stand der Wartezeit; kein Verlauf)."""
        seit = self.vorgang_zustand(vorgang, jetzt)["seit"]
        schluessel = f"nachfassen:{self._nummer(vorgang)}"
        alt = self.db.execute("SELECT wert FROM app_einstellungen WHERE schluessel = ?", (schluessel,)).fetchone()
        zahl = int(alt[0].partition(";")[0]) if alt and alt[0].endswith(";" + seit) else 0
        self.db.execute("INSERT INTO app_einstellungen (schluessel, wert, geaendert) VALUES (?, ?, ?)"
                        " ON CONFLICT (schluessel) DO UPDATE SET wert = excluded.wert, geaendert = excluded.geaendert", (schluessel, f"{zahl + 1};{jetzt};{seit}", jetzt))

    def vorgang_zustand_setzen(self, vorgang: int, zustand: str, belege, grund: str, bis=None, wer: str = "claude") -> dict:
        """Claude setzt den Zustand eines Vorgangs mit Beleg: `du`, `andere` (optional `bis` = zugesagt bis, JJJJ-MM-TT) oder `ruht` (mit `bis`,
        nicht in der Vergangenheit). „erledigt“ gibt es nicht (`eingabe`): dafür legt Claude nur die Frage `vorgang_erledigt_fragen` ab. Die
        Belege müssen Nachrichten sein, die Claude sehen darf, mindestens eine steht im Vorgang (`zuordnung_beleg`). Hat der Betreiber den
        Zustand gewählt und gilt seine Wahl noch, bleibt sie (`zustand_gewaehlt`); ist der Vorgang erledigt, auch (`erledigt_schon`).
        Gilt sofort, ändert nichts an den Quellen. Antwort: der Zustand wie `vorgang_zustand`."""
        if wer != "claude" or not self._vzustand or zustand not in ZUSTAENDE:
            raise Fehler("eingabe")
        grund = regeln.text_lesen(grund, ZUSTAND_GRUND, "eingabe", pflicht=True)
        if "\n" in grund:
            raise Fehler("eingabe")
        belege = self._belege_lesen(belege)
        jetzt = _jetzt()
        bis = regeln.tag_lesen(bis, "eingabe") if bis is not None else None
        if (zustand == "ruht" and (bis is None or bis < self._heute(jetzt))) or (zustand == "du" and bis is not None) or (bis is not None and bis < self._heute(jetzt)):
            raise Fehler("eingabe")
        with self._schreiben() as db:
            v = self.vorgang(vorgang, fuer_claude=True)
            if v["stand"] == "erledigt":
                raise Fehler("erledigt_schon")
            self._belege_pruefen(db, belege)
            if not set(belege) & self._vorgang_nachrichten(db, v["id"], True):
                raise Fehler("zuordnung_beleg")
            alt = db.execute("SELECT wer FROM vorgang_zustaende WHERE vorgang_id = ?", (v["id"],)).fetchone()
            if alt and alt["wer"] == "ich" and self.vorgang_zustand(v["id"], jetzt)["wer"] == "ich":
                raise Fehler("zustand_gewaehlt")
            regel = self._zustand_regel(db, v, jetzt)
            seit = jetzt
            if zustand != "ruht":  # seit wann: die Nachricht, mit der es begann (ausgehend → andere dran, eingehend → du), sonst jetzt
                z = db.execute("SELECT zeit, richtung FROM nachrichten WHERE id IN (SELECT value FROM json_each(?)) AND zeit <= ?" + self._zaehlt
                               + " ORDER BY zeit DESC, id DESC LIMIT 1", (json.dumps(self._zustand_nachrichten(db, v["id"])), jetzt)).fetchone()
                if z and (z["richtung"] == "ausgehend") == (zustand == "andere"):
                    seit = z["zeit"]
            db.execute("INSERT INTO vorgang_zustaende (vorgang_id, zustand, seit, bis, grund, wer, am) VALUES (?, ?, ?, ?, ?, 'claude', ?)"
                       " ON CONFLICT (vorgang_id) DO UPDATE SET zustand = excluded.zustand, seit = excluded.seit, bis = excluded.bis,"
                       " grund = excluded.grund, wer = 'claude', am = excluded.am", (v["id"], zustand, seit, bis, grund, jetzt))
            db.execute("DELETE FROM vorgang_zustand_belege WHERE vorgang_id = ?", (v["id"],))
            db.executemany("INSERT INTO vorgang_zustand_belege (vorgang_id, nachricht_id) VALUES (?, ?)", [(v["id"], b) for b in sorted(belege)])
            self._vermerken(wer, "vorgang", v["id"], "zustand_gesetzt", zustand=zustand, regel=regel["zustand"], bis=bis, belege=sorted(belege))
        return self.vorgang_zustand(v["id"], jetzt)

    def vorgang_zustand_waehlen(self, vorgang: int, zustand: str, bis=None) -> dict:
        """Der Betreiber wählt den Zustand mit einem Tipp: `du`, `andere` (optional `bis`), `ruht` (mit `bis`), `erledigt` oder `regel`
        (die Wahl zurücknehmen; die feste Regel gilt wieder). Seine Wahl gilt; Claude überschreibt sie nicht. „erledigt“ beantwortet eine
        offene Frage „Erledigt?“ mit Ja; jeder andere Zustand öffnet einen erledigten Vorgang wieder. Antwort: `vorgang_seite` mit `wahl` {id}
        (für „Rückgängig“, `vorgang_wahl_zurueck`, #648)."""
        if not self._vzustand or zustand not in (*ZUSTAENDE, "erledigt", "regel"):
            raise Fehler("eingabe")
        jetzt = _jetzt()
        bis = regeln.tag_lesen(bis, "eingabe") if bis is not None else None
        if (zustand == "ruht" and (bis is None or bis < self._heute(jetzt))) or (zustand in ("du", "erledigt", "regel") and bis is not None) or (bis is not None and bis < self._heute(jetzt)):
            raise Fehler("eingabe")
        with self._schreiben() as db:
            v = self.vorgang(vorgang)
            vorher = self._zustand_bild(db, v["id"], mit_belegen=True)
            db.execute("DELETE FROM vorgang_zustand_belege WHERE vorgang_id = ?", (v["id"],))
            if zustand == "regel":
                db.execute("DELETE FROM vorgang_zustaende WHERE vorgang_id = ?", (v["id"],))
            else:
                db.execute("INSERT INTO vorgang_zustaende (vorgang_id, zustand, seit, bis, grund, wer, am) VALUES (?, ?, ?, ?, '', 'ich', ?)"
                           " ON CONFLICT (vorgang_id) DO UPDATE SET zustand = excluded.zustand, seit = excluded.seit, bis = excluded.bis,"
                           " grund = '', wer = 'ich', am = excluded.am", (v["id"], zustand, jetzt, bis, jetzt))
            db.execute("UPDATE vorgaenge SET stand = ? WHERE id = ?", ("erledigt" if zustand == "erledigt" else "offen", v["id"]))
            if zustand == "erledigt":
                vorher["fragen"] = [r[0] for r in db.execute("SELECT id FROM vorgang_erledigt_fragen WHERE vorgang_id = ? AND stand = 'offen'", (v["id"],))]
                db.execute("UPDATE vorgang_erledigt_fragen SET stand = 'ja', entschieden = ? WHERE vorgang_id = ? AND stand = 'offen'", (jetzt, v["id"]))
            nummer = db.execute("INSERT INTO vorgang_zustand_wahlen (vorgang_id, zustand, vorher, nachher, am) VALUES (?, ?, ?, ?, ?)",
                                (v["id"], zustand, json.dumps(vorher), json.dumps(self._zustand_bild(db, v["id"])), jetzt)).lastrowid if self._wahl_zurueck else None
            self._vermerken("ich", "vorgang", v["id"], "zustand_gewaehlt", zustand=zustand, bis=bis)
        return self.vorgang_seite(v["id"], jetzt) | {"wahl": {"id": nummer}}

    def _zustand_bild(self, db, vorgang: int, mit_belegen: bool = False) -> dict:
        """Was eine Wahl des Zustands ändert (#648): die Zeile in `vorgang_zustaende` (oder nichts), der Stand des Vorgangs, auf Wunsch die Belege."""
        z = db.execute("SELECT zustand, seit, bis, grund, wer, am FROM vorgang_zustaende WHERE vorgang_id = ?", (vorgang,)).fetchone()
        bild = {"zeile": dict(z) if z else None, "stand": db.execute("SELECT stand FROM vorgaenge WHERE id = ?", (vorgang,)).fetchone()[0]}
        if mit_belegen:
            bild |= {"belege": [r[0] for r in db.execute("SELECT nachricht_id FROM vorgang_zustand_belege WHERE vorgang_id = ? ORDER BY 1", (vorgang,))], "fragen": []}
        return bild

    def vorgang_wahl_zurueck(self, wahl: int) -> dict:
        """„Rückgängig“ nach einer Wahl des Zustands (#648, nur der Betreiber, einmal): stellt Zustand, seit, bis, Grund, wer, wann und Belege wie
        davor her (oder wieder die feste Regel), dazu den Stand des Vorgangs und eine durch „erledigt“ beantwortete Frage „Erledigt?“. Hat sich
        seither etwas geändert (neue Wahl, Claude, Stand), bleibt alles, wie es ist (`zustand_geaendert`); eine zurückgenommene oder fremde
        Nummer ist `unbekannt`. Antwort: `vorgang_seite`."""
        if not self._wahl_zurueck:
            raise Fehler("unbekannt")
        with self._schreiben() as db:
            w = db.execute("SELECT * FROM vorgang_zustand_wahlen WHERE id = ? AND zurueck_am = ''", (self._nummer(wahl),)).fetchone()
            if w is None:
                raise Fehler("unbekannt")
            v, vorher = w["vorgang_id"], json.loads(w["vorher"])
            if (db.execute("SELECT 1 FROM vorgang_zustand_wahlen WHERE vorgang_id = ? AND id > ?", (v, w["id"])).fetchone()
                    or db.execute("SELECT aufgegangen_in FROM vorgaenge WHERE id = ?", (v,)).fetchone()[0] is not None  # zusammengelegt
                    or self._zustand_bild(db, v) != json.loads(w["nachher"])):
                raise Fehler("zustand_geaendert")
            db.execute("DELETE FROM vorgang_zustaende WHERE vorgang_id = ?", (v,))
            db.execute("DELETE FROM vorgang_zustand_belege WHERE vorgang_id = ?", (v,))
            if vorher["zeile"]:
                db.execute("INSERT INTO vorgang_zustaende (vorgang_id, zustand, seit, bis, grund, wer, am) VALUES (:v, :zustand, :seit, :bis, :grund, :wer, :am)",
                           vorher["zeile"] | {"v": v})
            db.execute("INSERT INTO vorgang_zustand_belege (vorgang_id, nachricht_id) SELECT ?, id FROM nachrichten WHERE id IN (SELECT value FROM json_each(?))",
                       (v, json.dumps(vorher["belege"])))
            db.execute("UPDATE vorgaenge SET stand = ? WHERE id = ?", (vorher["stand"], v))
            db.execute("UPDATE vorgang_erledigt_fragen SET stand = 'offen', entschieden = NULL WHERE stand = 'ja' AND id IN (SELECT value FROM json_each(?))"
                       " AND NOT EXISTS (SELECT 1 FROM vorgang_erledigt_fragen WHERE vorgang_id = ? AND stand = 'offen')", (json.dumps(vorher["fragen"]), v))
            db.execute("UPDATE vorgang_zustand_wahlen SET zurueck_am = ? WHERE id = ?", (_jetzt(), w["id"]))
            self._vermerken("ich", "vorgang", v, "zustand_zurueck", wahl=w["id"], zustand=w["zustand"])
        return self.vorgang_seite(v)

    def vorgang_erledigt_fragen(self, vorgang: int, belege, grund: str, wer: str = "claude") -> dict:
        """Claude legt die Frage „Erledigt?“ ab (er setzt nie selbst „erledigt“): `grund` in einem Satz, die Belege müssen Nachrichten sein, die
        Claude sehen darf, mindestens eine steht im Vorgang (`zuordnung_beleg`). Eine offene Frage wird ersetzt. Hat der Betreiber „Noch offen“
        gewählt, fragt Claude erst wieder, wenn danach eine zählende Nachricht kam (`erledigt_frage_beantwortet`); ein erledigter Vorgang
        braucht keine Frage (`erledigt_schon`). Antwort: {vorgang, grund, belege, am}."""
        if wer != "claude" or not self._vzustand:
            raise Fehler("eingabe")
        grund = regeln.text_lesen(grund, ZUSTAND_GRUND, "eingabe", pflicht=True)
        if "\n" in grund:
            raise Fehler("eingabe")
        belege = self._belege_lesen(belege)
        jetzt = _jetzt()
        with self._schreiben() as db:
            v = self.vorgang(vorgang, fuer_claude=True)
            if v["stand"] == "erledigt":
                raise Fehler("erledigt_schon")
            self._belege_pruefen(db, belege)
            if not set(belege) & self._vorgang_nachrichten(db, v["id"], True):
                raise Fehler("zuordnung_beleg")
            letzte = db.execute("SELECT entschieden FROM vorgang_erledigt_fragen WHERE vorgang_id = ? AND stand = 'noch_offen' ORDER BY id DESC LIMIT 1", (v["id"],)).fetchone()
            if letzte and not self._neuer_als(db, v["id"], letzte["entschieden"], jetzt):
                raise Fehler("erledigt_frage_beantwortet")
            db.execute("DELETE FROM vorgang_erledigt_fragen WHERE vorgang_id = ? AND stand = 'offen'", (v["id"],))
            nummer = db.execute("INSERT INTO vorgang_erledigt_fragen (vorgang_id, grund, am) VALUES (?, ?, ?)", (v["id"], grund, jetzt)).lastrowid
            db.executemany("INSERT INTO vorgang_erledigt_frage_belege (frage_id, nachricht_id) VALUES (?, ?)", [(nummer, b) for b in sorted(belege)])
            self._vermerken(wer, "vorgang", v["id"], "erledigt_gefragt", belege=sorted(belege))
        return {"vorgang": v["id"], "grund": grund, "belege": sorted(belege), "am": jetzt}

    def vorgang_erledigt_frage(self, vorgang: int) -> dict | None:
        """Die offene Frage „Erledigt?“ des Vorgangs: {id, grund, belege, am} oder nichts."""
        if not self._vzustand:
            return None
        z = self.db.execute("SELECT * FROM vorgang_erledigt_fragen WHERE vorgang_id = ? AND stand = 'offen'", (vorgang,)).fetchone()
        if z is None:
            return None
        return {"id": z["id"], "grund": z["grund"], "am": z["am"], "belege": [{"nachricht": r["nachricht_id"], "unterhaltung": r["unterhaltung_id"]} for r in self.db.execute(
            "SELECT b.nachricht_id, n.unterhaltung_id FROM vorgang_erledigt_frage_belege b JOIN nachrichten n ON n.id = b.nachricht_id WHERE b.frage_id = ? ORDER BY b.nachricht_id", (z["id"],))]}

    def vorgang_erledigt_antwort(self, vorgang: int, antwort: str) -> dict:
        """Der Betreiber antwortet auf „Erledigt?“: `ja` (der Vorgang ist erledigt) oder `offen` („Noch offen“; Claude fragt erst nach einer
        neuen Nachricht wieder). Ohne offene Frage `unbekannt`. Antwort: `vorgang_seite`."""
        if antwort not in ("ja", "offen"):
            raise Fehler("eingabe")
        v = self.vorgang(vorgang)
        frage = self.vorgang_erledigt_frage(v["id"])
        if frage is None:
            raise Fehler("unbekannt")
        if antwort == "ja":
            return self.vorgang_zustand_waehlen(v["id"], "erledigt")
        jetzt = _jetzt()
        with self._schreiben() as db:
            db.execute("UPDATE vorgang_erledigt_fragen SET stand = 'noch_offen', entschieden = ? WHERE id = ?", (jetzt, frage["id"]))
            self._vermerken("ich", "vorgang", v["id"], "erledigt_offen")
        return self.vorgang_seite(v["id"], jetzt)

    def vorgang_zustaende_der_unterhaltung(self, unterhaltung: int, fuer_claude: bool = False) -> list[dict]:
        """Die Vorgänge, zu denen die Unterhaltung (oder ihr Verlauf) gehört, mit ihrem Zustand für Claudes Bewertung (#419): je Vorgang
        {id, name, zustand, seit, bis, wer, regel, frage (offen)}; leer ohne Stufe 55. Für Claude nur, was er sehen darf."""
        if not self._vzustand:
            return []
        ids = self._verlauf_ids(self._unterhaltung_zeile(unterhaltung, fuer_claude)["id"])
        sql = ("SELECT DISTINCT v.id FROM vorgaenge v JOIN vorgang_belege a ON a.vorgang_id = v.id JOIN nachrichten na ON na.id = a.nachricht_id"
               " WHERE v.aufgegangen_in IS NULL AND v.stand = 'offen' AND na.unterhaltung_id IN (" + ",".join("?" * len(ids)) + ")"
               + (self._VORGANG_SICHTBAR if fuer_claude else "") + " ORDER BY v.id")
        ergebnis = []
        for (nummer,) in self.db.execute(sql, ids).fetchall():
            z = self.vorgang_zustand(nummer, fuer_claude=fuer_claude)
            ergebnis.append({"id": nummer, "name": self.vorgang(nummer)["name"], **{k: z[k] for k in ("zustand", "seit", "bis", "wer", "regel")},
                             "frage": self.vorgang_erledigt_frage(nummer) is not None})
        return ergebnis

    def extrakt_setzen(self, nachricht: int, text: str, person: int | None = None, vorgang: int | None = None, wer: str = "claude") -> dict:
        """Claude legt den Extrakt einer Nachricht ab (ein bis zwei Sätze, höchstens `EXTRAKT_TEXT` Zeichen), mit Person und Vorgang,
        die Claude sehen darf. Beleg ist die Nachricht selbst (`beleg_unbekannt`, wenn Claude sie nicht sehen darf). Der frühere
        Extrakt wird ersetzt und bleibt als Fassung. Es löst nichts aus. Antwort: `extrakt`."""
        if wer != "claude":
            raise Fehler("eingabe")
        text = regeln.text_lesen(text, EXTRAKT_TEXT, "eingabe", pflicht=True)
        nachricht = self._nummer_oder(nachricht, "beleg_unbekannt")
        with self._schreiben() as db:
            self._belege_pruefen(db, [nachricht])
            person_id = self._person_zeile(person, True)["id"] if person is not None else None
            vorgang_id = self.vorgang(vorgang, fuer_claude=True)["id"] if vorgang is not None else None
            if self._zuordnung:
                if vorgang_id is not None and self._zurueckgenommen(db, vorgang_id, nachricht):
                    raise Fehler("zuordnung_zurueckgenommen")
                if vorgang_id is None:  # eine geltende Zuordnung bleibt, auch wenn der Auszug neu geschrieben wird (#418), nicht nach einem Schnitt (#616)
                    z = db.execute("SELECT vorgang_id FROM vorgang_zuordnungen WHERE nachricht_id = ? AND stand = 'gilt' ORDER BY id DESC LIMIT 1", (nachricht,)).fetchone()
                    vorgang_id = z[0] if z and not self._zurueckgenommen(db, z[0], nachricht) else None
            alt = [z[0] for z in db.execute("SELECT id FROM extrakte WHERE nachricht_id = ? AND stand = 'gilt'", (nachricht,))]
            db.executemany("UPDATE extrakte SET stand = 'ersetzt' WHERE id = ?", [(a,) for a in alt])
            neu = db.execute("INSERT INTO extrakte (nachricht_id, text, person_id, vorgang_id, stand, wer, am) VALUES (?, ?, ?, ?, 'gilt', ?, ?)",
                             (nachricht, text, person_id, vorgang_id, wer, _jetzt())).lastrowid
            for a in alt:
                self._vermerken(wer, "extrakt", a, "ersetzt", durch=neu)
            self._vermerken(wer, "extrakt", neu, "gesetzt", ersetzt=alt, nachricht=nachricht)
        return self.extrakt(nachricht, fuer_claude=True)

    def _person_bleibend(self, person_id: int) -> int:
        """Die Person, in der eine zusammengeführte aufgegangen ist (der Kette nach); eine, die es noch gibt, bleibt sie selbst (#310)."""
        for _ in range(20):
            z = self.db.execute("SELECT aufgegangen_in FROM personen WHERE id = ?", (person_id,)).fetchone()
            if z is None or z[0] is None:
                break
            person_id = z[0]
        return person_id

    def extrakt(self, nachricht: int, fuer_claude: bool = False) -> dict | None:
        """Der geltende Extrakt einer Nachricht oder nichts. Für Claude fehlt er, wenn die Nachricht ausgenommen ist; ein
        ausgenommener Vorgang oder eine ausgenommene Person fehlt darin (`None`). {id, nachricht, text, person, vorgang, stand, wer, am}."""
        nachricht = self._nummer(nachricht)
        if fuer_claude:
            try:
                self._belege_pruefen(self.db, [nachricht])
            except Fehler:
                return None
        z = self.db.execute("SELECT * FROM extrakte WHERE nachricht_id = ? AND stand = 'gilt' ORDER BY id DESC LIMIT 1", (nachricht,)).fetchone()
        if z is None:
            return None
        person = vorgang = None
        if z["person_id"] is not None:
            try:
                p = self._person_zeile(self._person_bleibend(z["person_id"]), fuer_claude)
                person = {"id": p["id"], "name": p["name"]}
            except Fehler:
                pass
        if z["vorgang_id"] is not None:
            try:
                v = self.vorgang(z["vorgang_id"], fuer_claude)
                vorgang = {"id": v["id"], "name": v["name"]}
            except Fehler:
                pass
        return {"id": z["id"], "nachricht": nachricht, "text": z["text"], "person": person, "vorgang": vorgang, "stand": z["stand"],
                "wer": z["wer"], "am": z["am"]}

    # ---- Wissensschicht: Akten (#307, ADR 0005) -----------------------------------------------------------------------

    _AKTE_SICHTBAR = (" AND NOT EXISTS (SELECT 1 FROM akte_belege ab WHERE ab.akte_id = a.id AND NOT EXISTS (SELECT 1 FROM nachrichten n"
                      " JOIN unterhaltungen u ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id WHERE n.id = ab.nachricht_id" + _FUER_CLAUDE + "))"
                      " AND EXISTS (SELECT 1 FROM akte_belege ab WHERE ab.akte_id = a.id) AND a.neu = 0")

    def _akte_gegenstand(self, art: str, gegenstand, fuer_claude: bool) -> tuple[int, str]:
        """Person oder Vorgang, zu dem die Akte gehört, und sein Name; für Claude `unbekannt`, wenn Claude ihn nicht sehen darf."""
        if art not in AKTE_ARTEN:
            raise Fehler("eingabe")
        if art == "person":
            p = self._person_zeile(gegenstand, fuer_claude)
            return p["id"], p["name"]
        v = self.vorgang(gegenstand, fuer_claude)
        return v["id"], v["name"]

    def _akte_aus(self, z, name: str, mit_text: bool = True) -> dict:
        belege = [b[0] for b in self.db.execute("SELECT nachricht_id FROM akte_belege WHERE akte_id = ? ORDER BY nachricht_id", (z["id"],))]
        gegenstand = z["person_id"] if z["art"] == "person" else z["vorgang_id"]
        ergebnis = {"art": z["art"], "gegenstand": gegenstand, "name": name, "fassung": z["fassung"], "stand": z["stand"],
                    "belege": belege, "wer": z["wer"], "am": z["am"]}
        if mit_text:
            ergebnis["text"] = z["text"]
        return ergebnis

    def _akte_erste(self, art: str, gegenstand: int, fuer_claude: bool = False) -> str:
        """Anlagezeitpunkt = erste Fassung; für Claude die erste, die Claude sehen darf (sonst verriete er eine ausgenommene)."""
        spalte = "person_id" if art == "person" else "vorgang_id"
        return self.db.execute(f"SELECT MIN(a.am) FROM akten a WHERE a.{spalte} = ?" + (self._AKTE_SICHTBAR if fuer_claude else ""), (gegenstand,)).fetchone()[0]

    def akte(self, art: str, gegenstand, fuer_claude: bool = False) -> dict:
        """Die geltende Akte einer Person oder eines Vorgangs samt früherer Fassungen (neueste zuerst): {art, gegenstand, name, fassung,
        stand, text, belege, wer, am, angelegt, fassungen: [{fassung, stand, text, belege, wer, am}]}. Für Claude fehlt sie (`unbekannt`),
        wenn Person oder Vorgang oder einer ihrer Belege ausgenommen ist; frühere Fassungen mit ausgenommenem Beleg fehlen einzeln.
        Der Betreiber sieht alles."""
        gegenstand, name = self._akte_gegenstand(art, gegenstand, fuer_claude)
        spalte = "person_id" if art == "person" else "vorgang_id"
        sicht = self._AKTE_SICHTBAR if fuer_claude else ""
        zeilen = self.db.execute(f"SELECT a.* FROM akten a WHERE a.{spalte} = ?" + sicht + " ORDER BY a.fassung DESC", (gegenstand,)).fetchall()
        if not zeilen or zeilen[0]["stand"] != "gilt":
            raise Fehler("unbekannt")
        ergebnis = self._akte_aus(zeilen[0], name)
        ergebnis["angelegt"] = self._akte_erste(art, gegenstand, fuer_claude)
        ergebnis["fassungen"] = [{k: v for k, v in self._akte_aus(z, name).items() if k not in ("art", "gegenstand", "name")} for z in zeilen[1:]]
        if fuer_claude:  # Claude zählt nur Fassungen, die er sehen darf: Die echte Nummer verriete eine ausgeblendete
            ergebnis["fassung"] = len(zeilen)
            for i, f in enumerate(ergebnis["fassungen"]):
                f["fassung"] = len(zeilen) - 1 - i
        return ergebnis

    def akten(self, art: str | None = None, suche: str | None = None, fuer_claude: bool = False) -> list[dict]:
        """Die geltenden Akten ohne Text (Name, Fassung, Anlage- und Änderungsdatum), nach Name; `suche` findet Groß- und Kleinschreibung
        ungeachtet im Namen und im Text; `art` schränkt auf Person oder Vorgang ein. Für Claude nur, was Claude sehen darf."""
        if art is not None and art not in AKTE_ARTEN:
            raise Fehler("eingabe")
        suche = regeln.text_lesen(suche, 120, "eingabe").casefold() if suche else ""
        ergebnis = []
        merknamen: dict[int, list[str]] = {}
        for m in self.db.execute("SELECT vorgang_id, name FROM vorgang_merknamen") if suche and len(SCHEMA) >= 46 else ():
            merknamen.setdefault(m["vorgang_id"], []).append(m["name"])
        for z in self.db.execute("SELECT a.* FROM akten a WHERE a.stand = 'gilt'" + (" AND a.art = ?" if art else "")
                                 + (self._AKTE_SICHTBAR if fuer_claude else "") + " ORDER BY a.id", (art,) if art else ()):
            try:
                gegenstand, name = self._akte_gegenstand(z["art"], z["person_id"] if z["art"] == "person" else z["vorgang_id"], fuer_claude)
            except Fehler:
                continue
            if suche and not any(suche in x.casefold() for x in (name, z["text"], *merknamen.get(z["vorgang_id"], ()))):
                continue
            eintrag = self._akte_aus(z, name, mit_text=False)
            eintrag["angelegt"] = self._akte_erste(z["art"], gegenstand, fuer_claude)
            if fuer_claude:
                spalte = "person_id" if z["art"] == "person" else "vorgang_id"
                eintrag["fassung"] = self.db.execute(f"SELECT COUNT(*) FROM akten a WHERE a.{spalte} = ?" + self._AKTE_SICHTBAR, (gegenstand,)).fetchone()[0]
            ergebnis.append(eintrag)
        return sorted(ergebnis, key=lambda e: (e["name"].casefold(), e["art"]))

    # ---- Seiten Vorgänge und Akten, nur lesend für den Betreiber (#332, Teil von #296) ------------------------------------

    def _wissen_zeilen(self, bedingung: str, wert) -> list:
        """Geltende Extrakte mit Nachricht, Kanal und Absender, neueste zuerst (für den Betreiber ungefiltert)."""
        return self.db.execute(
            "SELECT e.id AS extrakt_id, e.text, e.person_id, e.vorgang_id, e.wer AS extrakt_wer, e.am AS extrakt_am, n.id AS nachricht_id,"
            " n.unterhaltung_id, n.zeit, n.richtung, n.automatisch, k.kanal, k.bezeichnung AS konto, kn.art AS von_art, kn.wert AS von_wert,"
            " kn.name AS von_name, kn.eigen AS von_eigen, kn.stand AS von_stand, kn.person_id AS von_person_id, p.name AS von_person_name"
            " FROM extrakte e JOIN nachrichten n ON n.id = e.nachricht_id JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
            " JOIN konten k ON k.id = u.konto_id LEFT JOIN kennungen kn ON kn.id = n.absender_id LEFT JOIN personen p ON p.id = kn.person_id"
            " WHERE e.stand = 'gilt' AND " + bedingung + " ORDER BY n.zeit DESC, n.id DESC", wert).fetchall()

    def _zeitleiste_eintrag(self, z) -> dict:
        person = None
        if z["person_id"] is not None:
            b = self.db.execute("SELECT id, name FROM personen WHERE id = ?", (self._person_bleibend(z["person_id"]),)).fetchone()
            person = b and {"id": b["id"], "name": b["name"], "rufname": self._rufname(b["id"], b["name"])}
        return {"extrakt": z["extrakt_id"], "nachricht": z["nachricht_id"], "unterhaltung": z["unterhaltung_id"], "zeit": z["zeit"],
                "richtung": z["richtung"], "automatisch": bool(z["automatisch"]), "kanal": z["kanal"], "konto": z["konto"],
                "von": self._kennung_aus(z, "von_"), "text": z["text"], "person": person, "wer": z["extrakt_wer"], "am": z["extrakt_am"],
                "zuordnung": self._zuordnung_zu(z["vorgang_id"], z["nachricht_id"])}

    def _zuordnung_zu(self, vorgang: int | None, nachricht: int) -> dict | None:
        """Wie die Nachricht in den Vorgang kam, wenn Claude sie zugeordnet hat (#418): {grund, belege, wer, am}; sonst nichts."""
        if not self._zuordnung or vorgang is None:
            return None
        z = self.db.execute("SELECT * FROM vorgang_zuordnungen WHERE vorgang_id = ? AND nachricht_id = ? AND stand = 'gilt'", (vorgang, nachricht)).fetchone()
        if z is None:
            return None
        return {"grund": z["grund"], "wer": z["wer"], "am": z["am"],
                "belege": [b[0] for b in self.db.execute("SELECT nachricht_id FROM vorgang_zuordnung_belege WHERE zuordnung_id = ? ORDER BY nachricht_id", (z["id"],))]}

    def _am_zug_und_frist(self, unterhaltungen, jetzt: str) -> tuple[dict, dict | None]:
        """Wer bei den Unterhaltungen am Zug ist („du“ wie die Marke „Braucht dich“, #754; „andere“ nach der Antwortbewertung) und
        die nächste Frist, die noch nicht verstrichen ist."""
        zug, frist, gezaehlt, verlaeufe, merk = {"du": 0, "andere": 0}, None, set(), set(), {}
        geschuetzt, heute = self._inbox_geschuetzt(), jetzt[:10]
        for u in sorted(unterhaltungen):
            ids = self._verlauf_von(self._unterhaltung_zeile(u, False), False, merk)[1]
            z = self._neueste_zeile(ids)
            if z["id"] not in verlaeufe:  # ein Verlauf zählt einmal
                verlaeufe.add(z["id"])
                zug["du"] += self._wartet_auf_dich_jetzt(z, ids, geschuetzt, False, jetzt)
            b = self._bewertung_aktuell(u)  # eine veraltete Bewertung zählt nicht (wie in der übrigen Anzeige)
            if not b or b["id"] in gezaehlt:  # die Bewertung eines Verlaufs zählt einmal (#381)
                continue
            gezaehlt.add(b["id"])
            zug["andere"] += bool(b["antwort"] and b["antwort"]["am_zug"] == "andere")
            for k in b["kernpunkte"]:
                if k["art"] == "frist" and k.get("datum", "") >= heute and (frist is None or k["datum"] < frist["datum"]):
                    frist = {"datum": k["datum"], "text": k["text"], "unterhaltung": u}
        return zug, frist

    def _erledigt_pruefen(self, v: dict, jetzt: str) -> dict:
        """Kam nach „erledigt“ eine zählende Nachricht in den Vorgang, holt sie ihn zurück (#456): er ist wieder offen, der Zustand folgt der Regel."""
        if v["stand"] != "erledigt" or not self._vzustand:
            return v
        z = self.db.execute("SELECT am FROM vorgang_zustaende WHERE vorgang_id = ? AND zustand = 'erledigt'", (v["id"],)).fetchone()
        if z is None or not self._neuer_als(self.db, v["id"], z["am"], jetzt):
            return v
        with self._schreiben() as db:
            db.execute("DELETE FROM vorgang_zustaende WHERE vorgang_id = ? AND zustand = 'erledigt'", (v["id"],))
            db.execute("UPDATE vorgaenge SET stand = 'offen' WHERE id = ?", (v["id"],))
            self._vermerken("ich", "vorgang", v["id"], "zustand_gewaehlt", zustand="regel", bis=None)
        return self.vorgang(v["id"])

    def _vorgang_zeile(self, v: dict, jetzt: str) -> dict:
        """Eine Zeile der Liste Vorgänge: Name, neu, Am Zug, nächste Frist, letzte Änderung; für den Betreiber ungefiltert."""
        v = self._erledigt_pruefen(v, jetzt)
        zeilen = self._wissen_zeilen("e.vorgang_id = ?", (v["id"],))
        grenze = (datetime.fromisoformat(jetzt.replace("Z", "+00:00")) - timedelta(days=VORGANG_NEU_TAGE)).strftime("%Y-%m-%dT%H:%M:%SZ")
        gelesen = self.db.execute("SELECT gelesen FROM vorgaenge WHERE id = ?", (v["id"],)).fetchone()[0] if self._lesemarke else None
        erledigt = v["stand"] == "erledigt"
        zug, frist = ({"du": 0, "andere": 0}, None) if erledigt else self._am_zug_und_frist(
            {z["unterhaltung_id"] for z in zeilen} | {r[0] for r in self.db.execute(
                "SELECT n.unterhaltung_id FROM vorgang_belege b JOIN nachrichten n ON n.id = b.nachricht_id WHERE b.vorgang_id = ?", (v["id"],))}, jetzt)
        akte = self.db.execute("SELECT am FROM akten WHERE vorgang_id = ? AND stand = 'gilt'", (v["id"],)).fetchone()
        try:
            claude = bool(self.vorgang(v["id"], fuer_claude=True))
        except Fehler:
            claude = False
        zustand = self.vorgang_zustand(v["id"], jetzt) if self._vzustand else None
        return {"id": v["id"], "name": v["name"], "stand": v["stand"], "angelegt": v["angelegt"], "fuer_claude": claude,
                "nachrichten": len(zeilen), "unterhaltungen": len({z["unterhaltung_id"] for z in zeilen}),
                "neu": sum(1 for z in zeilen if z["richtung"] == "eingehend" and z["zeit"] <= jetzt and (z["zeit"] > gelesen if gelesen else z["zeit"] >= grenze)),
                "am_zug": zug, "naechste_frist": frist,
                "zustand": zustand, "erledigt_frage": self.vorgang_erledigt_frage(v["id"]),
                "nachfassen": self._nachfassen(v, zustand, jetzt) if zustand and not erledigt else None,
                "entwurf": self._vorgang_entwurf(sorted(self._vorgang_nachrichten(self.db, v["id"]))),
                "letzte_aenderung": max([z["zeit"] for z in zeilen] + [z["extrakt_am"] for z in zeilen] + ([akte["am"]] if akte else []) + [v["angelegt"]])}

    @staticmethod
    def _liste_ordnen(zeilen: list[dict]) -> list[dict]:
        """Erst die, bei denen der Betreiber am Zug ist, darin die nächste Frist zuerst, sonst die jüngste Änderung."""
        zeilen = sorted(zeilen, key=lambda z: z["letzte_aenderung"], reverse=True)
        zeilen.sort(key=lambda z: z["naechste_frist"]["datum"] if z["naechste_frist"] else "9999")
        zeilen.sort(key=lambda z: z["am_zug"]["du"] == 0)
        return zeilen

    def vorgaenge_seite(self, jetzt: str | None = None) -> list[dict]:
        """Die Liste für die Seite Vorgänge (#332), nur für den Betreiber (er sieht auch, was Claude nicht sehen darf; `fuer_claude`
        sagt es). Je Zeile {id, name, stand, angelegt, nachrichten, unterhaltungen, neu (eingehende Nachrichten der letzten
        `VORGANG_NEU_TAGE` Tage), am_zug {du, andere}, naechste_frist {datum, text, unterhaltung} oder nichts, letzte_aenderung}.
        Ein erledigter Vorgang hat weder Am Zug noch Frist. Nichts Schreibendes, kein Weg für Claude."""
        jetzt = jetzt or _jetzt()
        return self._liste_ordnen([self._vorgang_zeile(v, jetzt) for v in self.vorgaenge()])

    def vorgang_geoeffnet(self, vorgang_id: int, jetzt: str | None = None) -> dict:
        """Der Betreiber hat den Vorgang geöffnet (#333): setzt die Lesemarke, ab der „neu“ zählt. Sie liegt nur im Speicher; an den
        Quellen wird nichts markiert. Unbekannt: `unbekannt`. Antwort: die Zeile wie in der Liste."""
        v = self.vorgang(vorgang_id)
        jetzt = jetzt or _jetzt()
        with self._schreiben() as db:
            db.execute("UPDATE vorgaenge SET gelesen = ? WHERE id = ?", (jetzt, v["id"]))
        return self._vorgang_zeile(self.vorgang(vorgang_id), jetzt)

    def _akte_oder_nichts(self, art: str, gegenstand: int) -> dict | None:
        try:
            return self.akte(art, gegenstand)
        except Fehler:
            return None  # es gibt noch keine geltende Akte

    def beleg_verweise(self, belege: list[int], fuer_claude: bool = False) -> list[dict]:
        """Zu jedem Beleg die Unterhaltung (für die Seiten des Betreibers, #425); Claude bekommt sie nie (`nur_ich`)."""
        self._nicht_fuer_claude(fuer_claude)
        return self._beleg_verweise(belege)

    def _beleg_verweise(self, belege: list[int], vorgang: int | None = None, akte: int | None = None) -> list[dict]:
        """Zu jedem Beleg die Unterhaltung, damit die Seite ihn verlinken kann (#334), dazu Dienst, Richtung, Absender, Betreff und Text für das
        Blatt „Worauf sich der Stand stützt“ (#572); für den Betreiber, ungefiltert. Mit `vorgang` dazu `zuordnung_grund`: Claudes Grund, warum
        die Nachricht zum Vorgang gehört (leer, wenn es keinen gibt, #574). Mit `akte` (Nummer der geltenden Fassung) dazu `satz`: Claudes Satz
        zu dieser Nachricht (leer bei Fassungen vor Stufe 61 und ohne Satz, #597)."""
        saetze = {r[0]: r[1] for r in self.db.execute("SELECT nachricht_id, satz FROM akte_belege WHERE akte_id = ? AND satz IS NOT NULL", (akte,))} if akte else {}
        gruende = {}
        if vorgang is not None and self._zuordnung:
            gruende = {r[0]: r[1] for r in self.db.execute("SELECT nachricht_id, grund FROM vorgang_zuordnungen WHERE vorgang_id = ? AND stand = 'gilt'", (vorgang,))}
        return [{**v, "satz": saetze.get(v["nachricht"], ""), **({"zuordnung_grund": gruende.get(v["nachricht"], "")} if vorgang is not None else {})} for v in [{"nachricht": r["id"], "unterhaltung": r["unterhaltung_id"], "zeit": r["zeit"], "kanal": r["kanal"], "richtung": r["richtung"],
                 "von": self._kennung_aus(r, "von_"), "betreff": r["betreff"], "text": r["text"]} for r in self.db.execute(
            "SELECT n.id, n.unterhaltung_id, n.zeit, n.richtung, n.betreff, n.text, k.kanal, kn.art AS von_art, kn.wert AS von_wert, kn.name AS von_name,"
            " kn.eigen AS von_eigen, kn.stand AS von_stand, kn.person_id AS von_person_id, p.name AS von_person_name"
            " FROM nachrichten n JOIN konten k ON k.id = n.konto_id LEFT JOIN kennungen kn ON kn.id = n.absender_id LEFT JOIN personen p ON p.id = kn.person_id"
            " WHERE n.id IN (SELECT value FROM json_each(?)) ORDER BY n.id", (json.dumps(sorted(set(belege))),))]]

    def _akte_fuer_seite(self, akte: dict) -> None:
        """Ergänzt die geltende Akte für die Seite (Person und Vorgang gleich, #334, #336, #397): offener Vorschlag von Claude, ob „Stimmt nicht“
        geht, und zu jedem Beleg die Unterhaltung."""
        akte["vorschlag"] = self._vorschlag_zeigen(akte)
        akte["zurueck_moeglich"] = akte["wer"] == "claude" and bool(akte["fassungen"]) and not self._zurueck_gesetzt(
            self.db, self.db.execute("SELECT id FROM akten WHERE stand = 'gilt' AND art = ? AND COALESCE(person_id, vorgang_id) = ?", (akte["art"], akte["gegenstand"])).fetchone())
        akte["beleg_verweise"] = self._beleg_verweise([*akte["belege"], *(akte["vorschlag"]["belege"] if akte["vorschlag"] else ())],
                                                      akte["gegenstand"] if akte["art"] == "vorgang" else None,
                                                      self.db.execute("SELECT id FROM akten WHERE stand = 'gilt' AND art = ? AND COALESCE(person_id, vorgang_id) = ?", (akte["art"], akte["gegenstand"])).fetchone()[0])

    def vorgang_seite(self, vorgang_id: int, jetzt: str | None = None) -> dict:
        """Ein Vorgang für die Seite (#332), nur für den Betreiber: die Zeile der Liste, dazu `anlass`, `belege`, die geltende `akte`
        mit früheren Fassungen (oder nichts), die `zeitleiste` (geltende Extrakte über alle Kanäle, neueste zuerst, je mit Nachricht
        als Beleg) und die `beteiligte` Personen. Unbekannt: `unbekannt`."""
        v = self.vorgang(vorgang_id)
        zeilen = self._wissen_zeilen("e.vorgang_id = ?", (v["id"],))
        beteiligte = {}
        for e in (self._zeitleiste_eintrag(z) for z in zeilen):
            if e["person"]:
                beteiligte.setdefault(e["person"]["id"], e["person"])
        nachrichten = sorted(self._vorgang_nachrichten(self.db, v["id"]))
        return {**self._vorgang_zeile(v, jetzt or _jetzt()), "anlass": v["anlass"], "belege": v["belege"],
                "akte": self._akte_fuer_vorgang_seite(v["id"]), "punkte": self._punkte_seite(v["id"]), "punkte_erledigt": self._punkte_erledigt(v["id"]), "zeitleiste": [self._zeitleiste_eintrag(z) for z in zeilen],
                "chat": self.vorgang_chat(v["id"], anzahl=CHAT_ERSTE),
                "beteiligte": sorted(beteiligte.values(), key=lambda p: p["name"].casefold()),
                "unterlagen": self._vorgang_unterlagen(nachrichten), "termine": self._vorgang_termine(nachrichten),
                "entwurf": self._vorgang_entwurf(nachrichten), "claude_verlauf": self._hinweis_verlauf(v["id"], "vorgang_id")}

    def _vorgang_entwurf(self, nachrichten: list[int]) -> dict | None:
        """Der neueste offene Entwurf zu einer Nachricht des Vorgangs (#420, für „Entwurf ansehen“): {id, unterhaltung, nachricht} oder nichts."""
        z = self.db.execute("SELECT id, unterhaltung_id, nachricht_id FROM entwuerfe WHERE zustand = 'offen' AND nachricht_id IN (SELECT value FROM json_each(?))"
                            " ORDER BY zeit DESC, id DESC LIMIT 1", (json.dumps(nachrichten),)).fetchone()
        return {"id": z["id"], "unterhaltung": z["unterhaltung_id"], "nachricht": z["nachricht_id"]} if z else None

    def _vorgang_unterlagen(self, nachrichten: list[int]) -> list[dict]:
        """Die Anhänge der Nachrichten eines Vorgangs (#424), neueste Nachricht zuerst, je mit Absender und Nachricht als Beleg; nur lesend,
        für den Betreiber ungefiltert. Der Inhalt wird nicht gespeichert, nur Name, Art und Größe."""
        return [{"name": z["name"], "art": z["art"], "groesse": z["groesse"], "nachricht": z["nachricht_id"], "unterhaltung": z["unterhaltung_id"],
                 "zeit": z["zeit"], "kanal": z["kanal"], "richtung": z["richtung"], "von": self._kennung_aus(z, "von_")}
                for z in self.db.execute(
                    "SELECT a.name, a.art, a.groesse, a.nachricht_id, n.unterhaltung_id, n.zeit, n.richtung, k.kanal, kn.art AS von_art, kn.wert AS von_wert,"
                    " kn.name AS von_name, kn.eigen AS von_eigen, kn.stand AS von_stand, kn.person_id AS von_person_id, p.name AS von_person_name"
                    " FROM anhaenge a JOIN nachrichten n ON n.id = a.nachricht_id JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
                    " JOIN konten k ON k.id = u.konto_id LEFT JOIN kennungen kn ON kn.id = n.absender_id LEFT JOIN personen p ON p.id = kn.person_id"
                    " WHERE a.nachricht_id IN (SELECT value FROM json_each(?)) ORDER BY n.zeit DESC, n.id DESC, a.id", (json.dumps(nachrichten),))]

    def _vorgang_termine(self, nachrichten: list[int]) -> list[dict]:
        """Die Termine, deren Herkunft (nicht verworfen) auf eine Nachricht des Vorgangs zeigt (#424), nach Beginn; je mit der Nachricht als Beleg
        (bei mehreren die erste) und der Stufe der Herkunft. Abgesagte fehlen wie sonst."""
        ergebnis = {}
        for z in self.db.execute(
                "SELECT t.id, t.titel, t.beginn, t.ende, t.ganztags, t.ort, k.bezeichnung, h.nachricht_id, h.stufe, n.unterhaltung_id"
                " FROM herkunft h JOIN termine t ON t.id = h.termin_id JOIN konten k ON k.id = t.konto_id JOIN nachrichten n ON n.id = h.nachricht_id"
                " WHERE t.abgesagt = 0 AND h.stufe != 'verworfen' AND h.nachricht_id IN (SELECT value FROM json_each(?))"
                " ORDER BY t.beginn, t.id, n.zeit, h.id", (json.dumps(nachrichten),)):
            ergebnis.setdefault(z["id"], {"id": z["id"], "titel": z["titel"], "beginn": z["beginn"], "ende": z["ende"], "ganztags": bool(z["ganztags"]),
                                          "ort": z["ort"], "konto": z["bezeichnung"], "nachricht": z["nachricht_id"], "unterhaltung": z["unterhaltung_id"], "stufe": z["stufe"]})
        return list(ergebnis.values())

    def _akte_fuer_vorgang_seite(self, vorgang: int) -> dict | None:
        akte = self._akte_oder_nichts("vorgang", vorgang)
        if akte:
            zurueck = self._zurueck_menge(self.db, vorgang)  # Herausgenommenes stützt die Akte nicht mehr, bis Claude sie neu schreibt (#615)
            akte["belege"] = [b for b in akte["belege"] if b not in zurueck]
            self._akte_fuer_seite(akte)
        return akte

    # ---- Vorgang: „Vereinbart“ und „Offen“, je Punkt mit Beleg und Fassungen (#423, Epic #426; ADR 0005) -----------------

    _PUNKT_SICHTBAR = (" AND NOT EXISTS (SELECT 1 FROM vorgang_punkt_belege pb WHERE pb.punkt_id = p.id AND NOT EXISTS (SELECT 1 FROM nachrichten n"
                       " JOIN unterhaltungen u ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id WHERE n.id = pb.nachricht_id" + _FUER_CLAUDE + "))"
                       " AND EXISTS (SELECT 1 FROM vorgang_punkt_belege pb WHERE pb.punkt_id = p.id)")

    def _punkt_aus(self, z) -> dict:
        belege = [b[0] for b in self.db.execute("SELECT nachricht_id FROM vorgang_punkt_belege WHERE punkt_id = ? ORDER BY nachricht_id", (z["id"],))]
        return {"punkt": z["reihe"], "fassung": z["fassung"], "art": z["art"], "text": z["text"], "frist": z["frist"], "stand": z["stand"],
                "belege": belege, "wer": z["wer"], "am": z["am"]}

    def vorgang_punkte(self, vorgang_id: int, fuer_claude: bool = False) -> list[dict]:
        """Die geltenden Punkte „Vereinbart“ und „Offen“ eines Vorgangs, in der Reihenfolge ihrer Anlage: {punkt, fassung, art, text, frist (Tag
        oder None), belege, wer, am}. Für Claude fehlt ein Punkt, sobald einer seiner Belege ausgenommen ist, und der ganze Vorgang, wenn Claude ihn
        nicht sehen darf (`unbekannt`)."""
        v = self.vorgang(vorgang_id, fuer_claude)
        if not self._punkte:
            return []
        return [self._punkt_aus(z) for z in self.db.execute(
            "SELECT p.* FROM vorgang_punkte p WHERE p.vorgang_id = ? AND p.stand = 'gilt'" + (self._PUNKT_SICHTBAR if fuer_claude else "") + " ORDER BY p.reihe", (v["id"],))]

    def _punkte_seite(self, vorgang: int) -> list[dict]:
        """Die Punkte für die Seite (nur Betreiber): dazu `fassungen` (alle anderen der Reihe, neueste zuerst), `verweise` (Beleg mit
        Unterhaltung) und `zurueck_moeglich` („Stimmt nicht“ gibt es nur bei Fassungen von Claude)."""
        zurueck = self._zurueck_menge(self.db, vorgang)  # Herausgenommenes fehlt unter den Belegen; ein Punkt ohne Beleg fehlt ganz (#615)
        ergebnis = [{**p, "belege": [b for b in p["belege"] if b not in zurueck]} for p in self.vorgang_punkte(vorgang)]
        ergebnis = [p for p in ergebnis if p["belege"]]
        for p in ergebnis:
            p["fassungen"] = [{k: v for k, v in self._punkt_aus(z).items() if k != "punkt"} for z in self.db.execute(
                "SELECT * FROM vorgang_punkte WHERE reihe = ? AND fassung != ? AND stand != 'beendet' ORDER BY fassung DESC", (p["punkt"], p["fassung"]))]
            p["verweise"] = self._beleg_verweise(p["belege"])
            p["zurueck_moeglich"] = p["wer"] == "claude"
        return ergebnis

    # Beendet ist ein Punkt, wenn seine neueste Fassung „beendet“ ist und keine gilt. Nach „Wieder öffnen“ gilt die Fassung davor wieder, die
    # beendete bleibt stehen: Ihre Belege sagen, womit Claude den Punkt nicht noch einmal beenden darf. Entfällt er danach durch
    # „Stimmt nicht“, steht keine ersetzte mehr darunter, und er gehört auch nicht zu den erledigten (#462).
    _PUNKT_BEENDET = (" AND p.stand = 'beendet' AND p.fassung = (SELECT MAX(x.fassung) FROM vorgang_punkte x WHERE x.reihe = p.reihe)"
                      " AND EXISTS (SELECT 1 FROM vorgang_punkte x WHERE x.reihe = p.reihe AND x.stand = 'ersetzt')"
                      " AND NOT EXISTS (SELECT 1 FROM vorgang_punkte x WHERE x.reihe = p.reihe AND x.stand = 'gilt')")

    def _punkte_erledigt(self, vorgang: int) -> list[dict]:
        """Von Claude beendete Punkte für die Seite (nur Betreiber, #462), zuletzt beendete zuerst; `verweise` sind die Nachrichten, mit denen
        Claude sie beendet hat. Ohne Beleg (herausgenommen, vergessen) fehlt der Punkt."""
        if not self._punkte:
            return []
        zurueck = self._zurueck_menge(self.db, vorgang)
        punkte = [self._punkt_aus(z) for z in self.db.execute(
            "SELECT p.* FROM vorgang_punkte p WHERE p.vorgang_id = ?" + self._PUNKT_BEENDET + " ORDER BY p.am DESC, p.id DESC", (vorgang,))]
        return [{**p, "verweise": self._beleg_verweise(belege)} for p in punkte if (belege := [b for b in p["belege"] if b not in zurueck])]

    def _punkt_geltend(self, db, vorgang: int, punkt, fuer_claude: bool) -> sqlite3.Row:
        z = db.execute("SELECT p.* FROM vorgang_punkte p WHERE p.reihe = ? AND p.vorgang_id = ? AND p.stand = 'gilt'"
                       + (self._PUNKT_SICHTBAR if fuer_claude else ""), (self._nummer(punkt), vorgang)).fetchone()
        if not z:
            raise Fehler("unbekannt")
        return z

    def _punkt_neu(self, db, vorgang: int, reihe: int | None, art: str, text: str, frist: str | None, stand: str, wer: str, belege: list[int]) -> int:
        """Eine neue Fassung (ohne `reihe`: ein neuer Punkt). Nur innerhalb einer Änderung; die frühere Fassung setzt der Aufrufer."""
        fassung = db.execute("SELECT MAX(fassung) + 1 FROM vorgang_punkte WHERE reihe = ?", (reihe,)).fetchone()[0] or 1
        nummer = db.execute("INSERT INTO vorgang_punkte (vorgang_id, reihe, fassung, art, text, frist, stand, wer, am) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (vorgang, reihe or 0, fassung, art, text, frist, stand, wer, _jetzt())).lastrowid
        if reihe is None:
            db.execute("UPDATE vorgang_punkte SET reihe = id WHERE id = ?", (nummer,))
        db.executemany("INSERT INTO vorgang_punkt_belege (punkt_id, nachricht_id) VALUES (?, ?)", [(nummer, b) for b in sorted(set(belege))])
        self._vermerken(wer, "punkt", nummer, stand if stand != "gilt" else "gesetzt", vorgang=vorgang, punkt=reihe or nummer, fassung=fassung, belege=sorted(set(belege)))
        return nummer

    def _punkt_text_pruefen(self, db, vorgang: int, text: str, art: str, frist: str | None, alt) -> None:
        """Claude schreibt nichts, was der Betreiber mit „Stimmt nicht“ abgelehnt hat (`punkt_abgelehnt`) oder was schon so dasteht
        (`punkt_vorhanden`); ein neuer Punkt füllt höchstens `PUNKTE_HOECHSTENS` geltende (`zu_viele`)."""
        def norm(x: str) -> str:
            return " ".join(re.sub(r"[\W_]+", " ", x.casefold()).split())
        gleich = norm(text)
        sichtbar = " AND p.stand IN ('gilt', 'verworfen')" + self._PUNKT_SICHTBAR  # was Claude nicht sehen darf, verrät kein Fehlercode
        for z in db.execute("SELECT p.reihe, p.stand, p.art, p.frist, p.text FROM vorgang_punkte p WHERE p.vorgang_id = ?" + sichtbar, (vorgang,)):
            if norm(z["text"]) != gleich:
                continue
            if z["stand"] == "verworfen":
                raise Fehler("punkt_abgelehnt")
            if not alt or alt["reihe"] != z["reihe"] or (z["art"], z["frist"]) == (art, frist):
                raise Fehler("punkt_vorhanden")
        if not alt and db.execute("SELECT COUNT(*) FROM vorgang_punkte p WHERE p.vorgang_id = ? AND p.stand = 'gilt'" + self._PUNKT_SICHTBAR, (vorgang,)).fetchone()[0] >= PUNKTE_HOECHSTENS:
            raise Fehler("zu_viele")

    def _punkt_beenden_pruefen(self, db, reihe: int, belege: list[int]) -> None:
        """Hat der Betreiber den Punkt wieder geöffnet, beendet Claude ihn nur mit einer Nachricht, die neuer ist als alle, mit denen es ihn
        schon einmal beendet hat (`punkt_wieder_offen`, #462)."""
        bisher = db.execute("SELECT MAX(n.zeit) FROM vorgang_punkte p JOIN vorgang_punkt_belege b ON b.punkt_id = p.id JOIN nachrichten n ON n.id = b.nachricht_id"
                            " WHERE p.reihe = ? AND p.stand = 'beendet'", (reihe,)).fetchone()[0]
        neueste = db.execute("SELECT MAX(zeit) FROM nachrichten WHERE id IN (SELECT value FROM json_each(?))", (json.dumps(belege),)).fetchone()[0]
        if bisher is not None and neueste <= bisher:
            raise Fehler("punkt_wieder_offen")

    def punkt_schreiben(self, vorgang, art: str, text, belege, frist=None, punkt=None, entfaellt: bool = False, wer: str = "claude") -> dict:
        """Claude hält am Vorgang etwas „Vereinbart“ oder „Offen“ fest (Text höchstens `PUNKT_TEXT` Zeichen, auf Wunsch `frist` als Tag JJJJ-MM-TT).
        Belege sind Pflicht (`beleg_fehlt`) und müssen Nachrichten sein, die Claude sehen darf (`beleg_unbekannt`). Mit `punkt` ersetzt es die
        Fassung eines eigenen Punkts (die frühere bleibt lesbar); eine Fassung des Betreibers überschreibt Claude nie (`punkt_betreiber`), und
        was der Betreiber mit „Stimmt nicht“ abgelehnt hat, kommt nicht wieder (`punkt_abgelehnt`). Mit `entfaellt` (nur mit `punkt`) schließt
        Claude den Punkt mit Beleg ab; nach „Wieder öffnen“ nur mit einer neueren Nachricht (`punkt_wieder_offen`). Es löst nichts aus. Antwort: {vorgang, punkt, fassung, art, stand}."""
        if wer != "claude" or art not in PUNKT_ARTEN or (entfaellt and punkt is None):
            raise Fehler("eingabe")
        text = None if entfaellt else regeln.text_lesen(text, PUNKT_TEXT, "eingabe", pflicht=True)
        frist = None if frist is None else regeln.tag_lesen(frist)
        belege = self._belege_lesen(belege)
        with self._schreiben() as db:
            nummer, _ = self._akte_gegenstand("vorgang", vorgang, True)
            self._belege_pruefen(db, belege)
            self._nicht_zurueckgenommen(db, nummer, belege)
            alt = None if punkt is None else self._punkt_geltend(db, nummer, punkt, True)
            if alt and alt["wer"] != "claude":
                raise Fehler("punkt_betreiber")
            if entfaellt:
                self._punkt_beenden_pruefen(db, alt["reihe"], belege)
            else:
                self._punkt_text_pruefen(db, nummer, text, art, frist, alt)
            if alt:
                db.execute("UPDATE vorgang_punkte SET stand = 'ersetzt' WHERE id = ?", (alt["id"],))
            stand = "beendet" if entfaellt else "gilt"
            neu = self._punkt_neu(db, nummer, alt["reihe"] if alt else None, alt["art"] if entfaellt else art, alt["text"] if entfaellt else text,
                                  alt["frist"] if entfaellt else frist, stand, wer, belege)
            z = db.execute("SELECT reihe, fassung FROM vorgang_punkte WHERE id = ?", (neu,)).fetchone()
        return {"vorgang": nummer, "punkt": z["reihe"], "fassung": z["fassung"], "art": art, "stand": stand}

    def punkt_aendern(self, vorgang, punkt, text, fassung: int | None = None) -> list[dict]:
        """Der Betreiber ändert den Text eines Punkts: eine neue Fassung von ihm mit Art, Frist und Belegen der bisherigen. Claude überschreibt
        sie nie. War die Seite nicht auf dem Stand (`fassung`), gilt der Klick nicht (`konflikt`). Antwort: die Punkte des Vorgangs."""
        text = regeln.text_lesen(text, PUNKT_TEXT, "eingabe", pflicht=True)
        with self._schreiben() as db:
            nummer, _ = self._akte_gegenstand("vorgang", vorgang, False)
            z = self._punkt_geltend(db, nummer, punkt, False)
            self._akte_noch_diese(z, fassung)
            db.execute("UPDATE vorgang_punkte SET stand = 'ersetzt' WHERE id = ?", (z["id"],))
            self._punkt_neu(db, nummer, z["reihe"], z["art"], text, z["frist"], "gilt", "ich",
                            [b[0] for b in db.execute("SELECT nachricht_id FROM vorgang_punkt_belege WHERE punkt_id = ?", (z["id"],))])
        return self.vorgang_punkte(nummer)

    def punkt_zurueck(self, vorgang, punkt, fassung: int | None = None) -> list[dict]:
        """„Stimmt nicht“ an einem Punkt von Claude: Die Fassung wird verworfen (ihr Text kommt von Claude nicht noch einmal), die vorige gilt
        wieder; gab es keine, entfällt der Punkt. Eine Fassung des Betreibers: `eingabe`. Antwort: die Punkte des Vorgangs."""
        with self._schreiben() as db:
            nummer, _ = self._akte_gegenstand("vorgang", vorgang, False)
            z = self._punkt_geltend(db, nummer, punkt, False)
            self._akte_noch_diese(z, fassung)
            if z["wer"] != "claude":
                raise Fehler("eingabe")
            vorige = db.execute("SELECT id, fassung FROM vorgang_punkte WHERE reihe = ? AND stand = 'ersetzt' AND fassung < ? ORDER BY fassung DESC LIMIT 1",
                                (z["reihe"], z["fassung"])).fetchone()
            db.execute("UPDATE vorgang_punkte SET stand = 'verworfen' WHERE id = ?", (z["id"],))
            if vorige:
                db.execute("UPDATE vorgang_punkte SET stand = 'gilt' WHERE id = ?", (vorige["id"],))
            self._vermerken("ich", "punkt", z["id"], "zurueckgenommen", vorgang=nummer, punkt=z["reihe"], fassung=z["fassung"], auf=vorige and vorige["fassung"])
        return self.vorgang_punkte(nummer)

    def _punkt_beendet(self, db, vorgang: int, punkt, fassung: int | None, offen: bool) -> tuple[sqlite3.Row, sqlite3.Row]:
        """Die beendete Fassung eines Punkts und die davor: geschlossen (`offen` = False) oder wieder geöffnet und seitdem unverändert."""
        z = db.execute("SELECT p.* FROM vorgang_punkte p WHERE p.reihe = ? AND p.vorgang_id = ? AND p.stand = 'beendet'"
                       " AND p.fassung = (SELECT MAX(x.fassung) FROM vorgang_punkte x WHERE x.reihe = p.reihe)", (self._nummer(punkt), vorgang)).fetchone()
        davor = z and db.execute("SELECT id, stand FROM vorgang_punkte WHERE reihe = ? AND stand IN ('gilt', 'ersetzt') ORDER BY fassung DESC LIMIT 1", (z["reihe"],)).fetchone()
        if not davor:
            raise Fehler("unbekannt")
        self._akte_noch_diese(z, fassung)
        if (davor["stand"] == "gilt") != offen:
            raise Fehler("konflikt")
        return z, davor

    def punkt_oeffnen(self, vorgang, punkt, fassung: int | None = None) -> list[dict]:
        """„Wieder öffnen“ an einem von Claude beendeten Punkt (#462): Die Fassung davor gilt wieder; `fassung` ist die beendete. Claude beendet
        ihn danach nur mit einer neueren Nachricht. Schon offen: `konflikt`. Antwort: die Punkte des Vorgangs."""
        return self._punkt_umstellen(vorgang, punkt, fassung, True)

    def punkt_oeffnen_aufheben(self, vorgang, punkt, fassung: int | None = None) -> list[dict]:
        """„Rückgängig“ nach „Wieder öffnen“: Der Punkt ist wieder erledigt wie zuvor. Hat ihn inzwischen jemand geändert: `unbekannt` oder `konflikt`."""
        return self._punkt_umstellen(vorgang, punkt, fassung, False)

    def _punkt_umstellen(self, vorgang, punkt, fassung: int | None, oeffnen: bool) -> list[dict]:
        with self._schreiben() as db:
            nummer, _ = self._akte_gegenstand("vorgang", vorgang, False)
            z, davor = self._punkt_beendet(db, nummer, punkt, fassung, not oeffnen)
            db.execute("UPDATE vorgang_punkte SET stand = ? WHERE id = ?", ("gilt" if oeffnen else "ersetzt", davor["id"]))
            self._vermerken("ich", "punkt", z["id"], "wieder_offen" if oeffnen else "wieder_beendet", vorgang=nummer, punkt=z["reihe"], fassung=z["fassung"])
        return self.vorgang_punkte(nummer)

    def person_akte_seite(self, person_id: int, jetzt: str | None = None) -> dict:
        """Die Akte an der Person für die Seite (#332), nur für den Betreiber: {person {id, name}, akte (oder nichts, mit früheren
        Fassungen), vorgaenge (Zeilen wie in der Liste, in denen die Person vorkommt), auszuege (geltende Extrakte zu ihr, neueste
        zuerst)}. Auch Extrakte von Personen, die in dieser aufgegangen sind, zählen. Unbekannt oder aufgegangen: `unbekannt`."""
        p = self._person_zeile(person_id)
        ids = [r[0] for r in self.db.execute(
            "WITH RECURSIVE w(id) AS (SELECT ? UNION SELECT q.id FROM personen q JOIN w ON q.aufgegangen_in = w.id) SELECT id FROM w", (p["id"],))]
        zeilen = self._wissen_zeilen("e.person_id IN (%s)" % ",".join("?" * len(ids)), ids)
        jetzt = jetzt or _jetzt()
        nummern = sorted({z["vorgang_id"] for z in zeilen if z["vorgang_id"] is not None})
        vorgaenge = [self._vorgang_zeile(self.vorgang(n), jetzt) for n in nummern]
        akte = self._akte_oder_nichts("person", p["id"])
        if akte:
            self._akte_fuer_seite(akte)
        return {"person": {"id": p["id"], "name": p["name"]}, "akte": akte,
                "vorgaenge": self._liste_ordnen(vorgaenge), "auszuege": [self._zeitleiste_eintrag(z) for z in zeilen]}

    def _saetze_lesen(self, saetze, belege: list[int]) -> dict[int, str]:
        """Die Sätze von Claude je Beleg (#597): {Nachricht: Satz}, jede Nachricht muss einer der Belege sein (sonst `beleg_fehlt`, der Satz
        gehört genau zu seiner Nachricht), höchstens `BELEG_SATZ` Zeichen (sonst `eingabe`); leere Sätze entfallen."""
        if saetze is None:
            return {}
        if not isinstance(saetze, dict):
            raise Fehler("eingabe")
        ergebnis = {}
        for schluessel, satz in saetze.items():
            nachricht = self._nummer_oder(int(schluessel) if isinstance(schluessel, str) and schluessel.isdigit() else schluessel, "beleg_fehlt")
            if nachricht not in belege:
                raise Fehler("beleg_fehlt")
            if satz := regeln.text_lesen(satz, BELEG_SATZ, "eingabe"):
                ergebnis[nachricht] = satz
        return ergebnis

    def akte_schreiben(self, art: str, gegenstand, text: str, belege, wer: str = "claude", hinweis: int | None = None, saetze=None) -> dict:
        """Claude schreibt die Akte einer Person oder eines Vorgangs (Markdown, höchstens `AKTE_TEXT` Zeichen). Belege sind Pflicht
        (`beleg_fehlt`) und müssen Nachrichten sein, die Claude sehen darf (`beleg_unbekannt`); Person und Vorgang müssen für Claude
        sichtbar sein. Die frühere Fassung wird ersetzt und bleibt lesbar. Mit `hinweis` (#353, nur Person) bleiben deren Belege
        erhalten, `belege` darf dann leer sein; ganz ohne Nachricht entsteht auch so keine Akte, und was schon unter „Woher“ steht,
        lehnt der Dienst ab (`woher_doppelt`, #640). Es löst nichts aus. Antwort: `akte`."""
        if wer != "claude":
            raise Fehler("eingabe")
        text = regeln.text_lesen(text, AKTE_TEXT, "eingabe", pflicht=True)
        belege = self._belege_lesen(belege) if hinweis is None or _liste(belege) else []
        with self._schreiben() as db:
            gegenstand, _ = self._akte_gegenstand(art, gegenstand, True)
            self._belege_pruefen(db, belege)
            if art == "vorgang":
                self._nicht_zurueckgenommen(db, gegenstand, belege)
            spalte = "person_id" if art == "person" else "vorgang_id"
            alt = db.execute(f"SELECT id, fassung, wer, text, art, person_id, vorgang_id FROM akten WHERE {spalte} = ? AND stand = 'gilt'", (gegenstand,)).fetchone()
            if hinweis is not None:
                geschrieben = self._hinweis_pruefen(db, hinweis, "akte", art, gegenstand)
                self._woher_einmal(db, gegenstand, self._woher(gegenstand, True, erster=False)["text"],  # was der Betreiber selbst schrieb, zählt nicht
                                   "\n".join(self._zusatz(alt["text"], text)) if alt and alt["wer"] == "ich" else text)
                belege = list(dict.fromkeys([*belege, *(z[0] for z in db.execute(
                    "SELECT n.id FROM akte_belege b JOIN nachrichten n ON n.id = b.nachricht_id JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
                    " JOIN konten k ON k.id = u.konto_id WHERE b.akte_id = ?" + _FUER_CLAUDE, (alt["id"] if alt else 0,)))]))
                if not belege:
                    raise Fehler("beleg_fehlt")
                self._hinweis_geschrieben(db, hinweis, geschrieben, "akte")
            saetze = self._saetze_lesen(saetze, belege)
            if alt and hinweis is not None:  # die bisherigen Belege bleiben, mit ihrem Satz
                saetze = {**{z[0]: z[1] for z in db.execute("SELECT nachricht_id, satz FROM akte_belege WHERE akte_id = ? AND satz IS NOT NULL", (alt["id"],))}, **saetze}
            if stand := (self._akte_vorschlagen(db, alt, text, belege) if alt else self._akte_abgelehnt(db, art, gegenstand, text)):
                # nichts von der Akte preisgeben: sie kann Belege haben, die Claude nicht (mehr) sehen darf
                return {"art": art, "gegenstand": gegenstand, "fassung": alt["fassung"] if alt else 0, "belege": [], "vorschlag": stand}
            if alt:
                db.execute("UPDATE akten SET stand = 'ersetzt' WHERE id = ?", (alt["id"],))
            fassung = db.execute(f"SELECT COALESCE(MAX(fassung), 0) + 1 FROM akten WHERE {spalte} = ?", (gegenstand,)).fetchone()[0]  # auch nach dem Leeren
            nummer = db.execute(f"INSERT INTO akten (id, art, {spalte}, fassung, text, stand, wer, am) VALUES (?, ?, ?, ?, ?, 'gilt', ?, ?)",
                                (self._nummer_neu("akten"), art, gegenstand, fassung, text, wer, _jetzt())).lastrowid
            db.executemany("INSERT INTO akte_belege (akte_id, nachricht_id, satz) VALUES (?, ?, ?)", [(nummer, b, saetze.get(b)) for b in sorted(belege)])
            if alt:
                self._vermerken(wer, "akte", alt["id"], "ersetzt", durch=nummer)
            self._vermerken(wer, "akte", nummer, "gesetzt", akte=art, fuer=gegenstand, fassung=fassung, belege=sorted(belege))
        return self.akte(art, gegenstand, fuer_claude=True)

    @staticmethod
    def _zusatz(alt_text: str, text: str) -> list[str]:
        """Die Zeilen des vorgeschlagenen Textes, die in der Fassung des Betreibers fehlen."""
        bekannt = {z.strip() for z in alt_text.splitlines()}
        return [z for z in text.splitlines() if z.strip() and z.strip() not in bekannt]

    @staticmethod
    def _akte_abgelehnt(db, art: str, gegenstand: int, text: str) -> str | None:
        """`abgelehnt`, wenn der Betreiber genau diesen Text hier schon abgelehnt hat, in jeder Fassung und auch ohne geltende Akte (#766)."""
        return "abgelehnt" if db.execute(
            "SELECT 1 FROM akte_vorschlaege v JOIN akten a ON a.id = v.akte_id WHERE a.art = ? AND COALESCE(a.person_id, a.vorgang_id) = ?"
            " AND v.stand = 'verworfen' AND v.text = ?", (art, gegenstand, text)).fetchone() else None

    @classmethod
    def _akte_vorschlagen(cls, db, alt, text: str, belege: list[int]) -> str | None:
        """Was wird aus dem Text, den Claude für die geltende Akte `alt` schreiben will (#336)? Eine Akte, die der Betreiber geändert hat,
        überschreibt Claude nie: Der Text liegt als Vorschlag daneben (`vorgelegt`, ein offener wird ersetzt). Ein Text, den der Betreiber
        schon abgelehnt hat (bei dieser Person oder diesem Vorgang, in jeder Fassung) oder der nichts hinzufügt, bleibt weg (`abgelehnt`).
        Sonst `None`: Claude schreibt seine Akte neu."""
        if cls._akte_abgelehnt(db, alt["art"], alt["person_id"] or alt["vorgang_id"], text) \
                or (alt["wer"] == "ich" and not cls._zusatz(alt["text"], text)):
            return "abgelehnt"
        if alt["wer"] != "ich":
            return None
        db.execute("DELETE FROM akte_vorschlaege WHERE akte_id = ? AND stand = 'offen'", (alt["id"],))
        nummer = db.execute("INSERT INTO akte_vorschlaege (akte_id, text, am) VALUES (?, ?, ?)", (alt["id"], text, _jetzt())).lastrowid
        db.executemany("INSERT INTO akte_vorschlag_belege (vorschlag_id, nachricht_id) VALUES (?, ?)", [(nummer, b) for b in sorted(belege)])
        return "vorgelegt"

    def _akte_geltend(self, db, art: str, gegenstand) -> tuple[sqlite3.Row, str]:
        """Die geltende Akte (Betreiber, sieht alles) und ihre Spalte; sonst `unbekannt`."""
        gegenstand, _ = self._akte_gegenstand(art, gegenstand, False)
        spalte = "person_id" if art == "person" else "vorgang_id"
        z = db.execute(f"SELECT * FROM akten WHERE {spalte} = ? AND stand = 'gilt'", (gegenstand,)).fetchone()
        if not z:
            raise Fehler("unbekannt")
        return z, spalte

    def _akte_neue_fassung(self, db, z, spalte: str, text: str, wer: str, belege: list[int], vermerk: str, **angaben) -> int:
        """Die geltende Akte `z` wird ersetzt; die neue Fassung zählt weiter (auch Claudes und die des Betreibers in einer Reihe).
        Offene Vorschläge zur alten Fassung entfallen."""
        db.execute("UPDATE akten SET stand = 'ersetzt' WHERE id = ?", (z["id"],))
        db.execute("DELETE FROM akte_vorschlaege WHERE akte_id = ? AND stand = 'offen'", (z["id"],))
        fassung = db.execute(f"SELECT MAX(fassung) + 1 FROM akten WHERE {spalte} = ?", (z[spalte],)).fetchone()[0]
        nummer = db.execute(f"INSERT INTO akten (id, art, {spalte}, fassung, text, stand, wer, am) VALUES (?, ?, ?, ?, ?, 'gilt', ?, ?)",
                            (self._nummer_neu("akten"), z["art"], z[spalte], fassung, text, wer, _jetzt())).lastrowid
        db.executemany("INSERT INTO akte_belege (akte_id, nachricht_id, satz) VALUES (?, ?, (SELECT satz FROM akte_belege WHERE akte_id = ? AND nachricht_id = ?))",
                       [(nummer, b, z["id"], b) for b in sorted(set(belege))])  # der Satz von Claude bleibt bei seiner Nachricht
        self._vermerken("ich", "akte", nummer, vermerk, akte=z["art"], fuer=z[spalte], fassung=fassung, **angaben)
        return nummer

    @staticmethod
    def _akte_noch_diese(z, fassung) -> None:
        """Die Seite zeigte eine bestimmte Fassung; hat Claude inzwischen eine neue geschrieben, gilt der Klick nicht (`konflikt`)."""
        if fassung is not None and z["fassung"] != fassung:
            raise Fehler("konflikt")

    def akte_aendern(self, art: str, gegenstand, text, fassung: int | None = None) -> dict:
        """Der Betreiber ändert die Akte (#336): eine neue Fassung von ihm, mit den Belegen der bisherigen. Claude überschreibt sie nie
        (`akte_schreiben` legt dann einen Vorschlag daneben). Ohne geltende Akte `unbekannt`. Antwort: `akte`."""
        text = regeln.text_lesen(text, AKTE_TEXT, "eingabe", pflicht=True)
        with self._schreiben() as db:
            z, spalte = self._akte_geltend(db, art, gegenstand)
            self._akte_noch_diese(z, fassung)
            self._akte_neue_fassung(db, z, spalte, text, "ich", [b[0] for b in db.execute("SELECT nachricht_id FROM akte_belege WHERE akte_id = ?", (z["id"],))], "geaendert")
        return self.akte(art, gegenstand)

    @staticmethod
    def _zurueck_gesetzt(db, z) -> bool:
        """Diese Fassung ist selbst ein „Stimmt nicht“ (sie trägt den abgelehnten Text); ein zweites ginge auf den abgelehnten zurück."""
        return bool(db.execute("SELECT 1 FROM akte_vorschlaege WHERE akte_id = ? AND stand = 'verworfen'", (z["id"],)).fetchone())

    def akte_zurueck(self, art: str, gegenstand, fassung: int | None = None) -> dict:
        """„Stimmt nicht“ (#336): Eine Akte von Claude geht auf die vorige Fassung zurück (als neue Fassung, die Nummern bleiben lückenlos);
        der abgelehnte Text kommt von Claude nicht noch einmal. Eine Fassung des Betreibers oder die erste: `eingabe`."""
        with self._schreiben() as db:
            z, spalte = self._akte_geltend(db, art, gegenstand)
            self._akte_noch_diese(z, fassung)
            vorige = db.execute(f"SELECT * FROM akten WHERE {spalte} = ? AND fassung < ? ORDER BY fassung DESC LIMIT 1", (z[spalte], z["fassung"])).fetchone()
            if z["wer"] != "claude" or not vorige or self._zurueck_gesetzt(db, z):
                raise Fehler("eingabe")
            belege = [b[0] for b in db.execute("SELECT nachricht_id FROM akte_belege WHERE akte_id = ?", (vorige["id"],))]
            nummer = self._akte_neue_fassung(db, z, spalte, vorige["text"], vorige["wer"], belege, "zurueckgenommen", auf=vorige["fassung"])
            db.execute("INSERT INTO akte_vorschlaege (akte_id, text, stand, am) VALUES (?, ?, 'verworfen', ?)", (nummer, z["text"], _jetzt()))
        return self.akte(art, gegenstand)

    def akte_zurueck_aufheben(self, art: str, gegenstand, fassung: int | None = None) -> dict:
        """„Rückgängig“ nach „Stimmt nicht“ an der Akte (#638): der abgelehnte Text gilt wieder, als neue Fassung von Claude mit den Belegen und
        Sätzen von damals. Nur, solange die „Stimmt nicht“-Fassung die geltende ist (sonst `konflikt`)."""
        with self._schreiben() as db:
            z, spalte = self._akte_geltend(db, art, gegenstand)
            self._akte_noch_diese(z, fassung)
            alt = db.execute(f"SELECT * FROM akten WHERE {spalte} = ? AND fassung = ?", (z[spalte], z["fassung"] - 1)).fetchone()
            v = db.execute("SELECT id, text FROM akte_vorschlaege WHERE akte_id = ? AND stand = 'verworfen'", (z["id"],)).fetchone()
            if not (z["wer"] == "claude" and alt and v):
                raise Fehler("eingabe")
            belege = [b[0] for b in db.execute("SELECT nachricht_id FROM akte_belege WHERE akte_id = ?", (alt["id"],))]
            nummer = self._akte_neue_fassung(db, z, spalte, v["text"], "claude", belege, "wiederhergestellt")
            db.execute("UPDATE akte_belege SET satz = (SELECT a.satz FROM akte_belege a WHERE a.akte_id = ? AND a.nachricht_id = akte_belege.nachricht_id)"
                       " WHERE akte_id = ?", (alt["id"], nummer))
            db.execute("DELETE FROM akte_vorschlaege WHERE id = ?", (v["id"],))
        return self.akte(art, gegenstand)

    def _akte_hin_und_her(self, akte_id: int) -> list[sqlite3.Row]:
        """Die Fassungen, die auf `akte_id` nur durch „Stimmt nicht“ und dessen „Rückgängig“ folgten, älteste zuerst (#766)."""
        folge, z = [], self.db.execute("SELECT * FROM akten WHERE id = ?", (akte_id,)).fetchone()
        while z and (z := self.db.execute("SELECT * FROM akten WHERE person_id IS ? AND vorgang_id IS ? AND fassung > ? ORDER BY fassung LIMIT 1",
                                          (z["person_id"], z["vorgang_id"], z["fassung"])).fetchone()):
            if not self.db.execute("SELECT 1 FROM verlauf WHERE gegenstand = 'akte' AND gegenstand_id = ? AND art IN ('zurueckgenommen',"
                                   " 'wiederhergestellt') AND json_extract(angaben, '$.fassung') IS NOT NULL", (z["id"],)).fetchone():
                break
            folge.append(z)
        return folge

    def _akte_noch_in_kraft(self, akte_id: int) -> sqlite3.Row | None:
        """Die geltende Fassung, wenn sie `akte_id` ist oder deren Text nach zurückgenommenem „Stimmt nicht“ wieder gilt (#766); sonst `None`."""
        z = self.db.execute("SELECT * FROM akten WHERE id = ?", (akte_id,)).fetchone()
        letzte = ([z] + self._akte_hin_und_her(akte_id))[-1]
        return letzte if z and letzte["stand"] == "gilt" and letzte["text"] == z["text"] else None

    def _vorschlag_zeigen(self, akte: dict) -> dict | None:
        """Der offene Vorschlag von Claude zur geltenden Akte: {id, am, zusatz (die Zeilen, die in der Fassung des Betreibers fehlen), belege};
        sonst `None`."""
        v = self.db.execute("SELECT v.* FROM akte_vorschlaege v JOIN akten a ON a.id = v.akte_id WHERE v.stand = 'offen' AND a.stand = 'gilt' AND a.art = ?"
                            " AND a.fassung = ? AND COALESCE(a.person_id, a.vorgang_id) = ?", (akte["art"], akte["fassung"], akte["gegenstand"])).fetchone()
        if not v:
            return None
        zusatz = "\n".join(self._zusatz(akte["text"], v["text"]))
        return {"id": v["id"], "am": v["am"], "zusatz": zusatz, "belege": [b[0] for b in self.db.execute(
            "SELECT nachricht_id FROM akte_vorschlag_belege WHERE vorschlag_id = ? ORDER BY nachricht_id", (v["id"],))]}

    def vorschlag_uebernehmen(self, vorschlag_id) -> dict:
        """Der Betreiber übernimmt den Vorschlag (#336): neue Fassung von ihm mit dem Text des Vorschlags und den Belegen beider.
        Kein offener Vorschlag: `unbekannt`. Antwort: `akte`."""
        with self._schreiben() as db:
            v = db.execute("SELECT v.*, a.art, a.person_id, a.vorgang_id FROM akte_vorschlaege v JOIN akten a ON a.id = v.akte_id"
                           " WHERE v.id = ? AND v.stand = 'offen' AND a.stand = 'gilt'", (self._nummer(vorschlag_id),)).fetchone()
            if not v:
                raise Fehler("unbekannt")
            z, spalte = self._akte_geltend(db, v["art"], v["person_id"] if v["art"] == "person" else v["vorgang_id"])
            belege = [b[0] for b in db.execute("SELECT nachricht_id FROM akte_belege WHERE akte_id = ? UNION SELECT nachricht_id FROM akte_vorschlag_belege"
                                               " WHERE vorschlag_id = ?", (z["id"], v["id"]))]
            db.execute("UPDATE akte_vorschlaege SET stand = 'uebernommen' WHERE id = ?", (v["id"],))
            text = (z["text"].rstrip() + "\n" + "\n".join(self._zusatz(z["text"], v["text"])))[:AKTE_TEXT]  # nur das Gezeigte, nie mehr
            self._akte_neue_fassung(db, z, spalte, text, "ich", belege, "uebernommen", vorschlag=v["id"])
        return self.akte(v["art"], v["person_id"] if v["art"] == "person" else v["vorgang_id"])

    def vorschlag_verwerfen(self, vorschlag_id) -> None:
        """Der Betreiber verwirft den Vorschlag (#336); derselbe Text kommt von Claude nicht noch einmal. Sonst `unbekannt`."""
        with self._schreiben() as db:
            if not db.execute("UPDATE akte_vorschlaege SET stand = 'verworfen' WHERE id = ? AND stand = 'offen'", (self._nummer(vorschlag_id),)).rowcount:
                raise Fehler("unbekannt")
            self._vermerken("ich", "akte", self._nummer(vorschlag_id), "vorschlag_verworfen")

    def akten_neu_zu_schreiben(self, fuer_claude: bool = False) -> list[dict]:
        """Die geltenden Akten, die Claude nicht mehr sehen darf, weil sich einer ihrer Belege nachträglich auf Ausgenommenes stützt
        (Konto, Person oder Unterhaltung wurde „Nicht für Claude“), während Person oder Vorgang selbst für Claude sichtbar sind:
        Sie stehen zum Neuschreiben ohne die ausgenommenen Belege an (`akte_schreiben`) oder zum Leeren (`akte_leeren`). Nur
        {art, gegenstand, name}: weder Fassung noch Belege noch Text noch Datum. Gehört die Akte zu einem ausgenommenen Gegenstand,
        fehlt sie hier (Claude erfährt nichts über ihn); sie bleibt dem Betreiber."""
        ergebnis = []
        for z in self.db.execute("SELECT a.* FROM akten a WHERE a.stand = 'gilt' AND a.wer = 'claude' AND a.id NOT IN (SELECT a.id FROM akten a WHERE 1 = 1"
                                 + self._AKTE_SICHTBAR + ") ORDER BY a.id"):
            try:
                gegenstand, name = self._akte_gegenstand(z["art"], z["person_id"] if z["art"] == "person" else z["vorgang_id"], fuer_claude)
            except Fehler:
                continue
            ergebnis.append({"art": z["art"], "gegenstand": gegenstand, "name": name})
        return sorted(ergebnis, key=lambda e: (e["name"].casefold(), e["art"]))

    def akte_leeren(self, art: str, gegenstand, wer: str = "claude") -> None:
        """Leert die geltende Akte, die zum Neuschreiben ansteht (`akten_neu_zu_schreiben`), statt sie neu zu schreiben: Sie gilt nicht
        mehr, die Fassungen bleiben für den Betreiber. Sonst `unbekannt`. Es löst nichts aus."""
        if wer != "claude":
            raise Fehler("eingabe")
        with self._schreiben() as db:
            gegenstand, _ = self._akte_gegenstand(art, gegenstand, True)
            if not any(e["art"] == art and e["gegenstand"] == gegenstand for e in self.akten_neu_zu_schreiben(True)):
                raise Fehler("unbekannt")
            spalte = "person_id" if art == "person" else "vorgang_id"
            alt = db.execute(f"SELECT id FROM akten WHERE {spalte} = ? AND stand = 'gilt'", (gegenstand,)).fetchone()
            db.execute("UPDATE akten SET stand = 'ersetzt' WHERE id = ?", (alt["id"],))
            self._vermerken(wer, "akte", alt["id"], "geleert", akte=art, fuer=gegenstand)

    def extrakte_neu_zu_schreiben(self) -> list[int]:
        """Nachrichten (Nummern), die Claude sehen darf und deren geltender Extrakt auf eine Person oder einen Vorgang zeigt, die
        Claude nachträglich nicht mehr sehen darf: Der Extrakt erscheint für Claude ohne sie und steht zum Neuschreiben an."""
        ergebnis = []
        for z in self.db.execute("SELECT nachricht_id, person_id, vorgang_id FROM extrakte WHERE stand = 'gilt'"
                                 " AND (person_id IS NOT NULL OR vorgang_id IS NOT NULL) ORDER BY nachricht_id"):
            x = self.extrakt(z["nachricht_id"], fuer_claude=True)
            if x is not None and ((z["person_id"] is not None and x["person"] is None) or (z["vorgang_id"] is not None and x["vorgang"] is None)):
                ergebnis.append(z["nachricht_id"])
        return sorted(set(ergebnis))

    # ---- Warteschlange des Eingangslaufs (#292) ---------------------------------------------------------------------

    @staticmethod
    def _zeit_lesen(zeit: str) -> datetime:
        return datetime.strptime(zeit, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)

    def _bewertung_kandidaten(self, jetzt: str) -> list[dict]:
        """Unterhaltungen, die Claude sehen darf und in denen eine eingehende Nachricht noch ohne Bewertung ist (neuer als
        `bis_nachricht` der geltenden Bewertung, aufgenommen innerhalb des Rückblicks), die älteste zuerst. Je Unterhaltung:
        {unterhaltung, art, seit (älteste solche Nachricht), letzte (jüngste), nachricht, versuche, naechster}; die Versuche
        zählen nur für den Stand, den der letzte Versuch kannte; was danach aufgegeben ist, fehlt (#316). Was unter „Wartet auf dich“ steht, gehört auch dann
        dazu, wenn es älter als der Rückblick ist (`bestand`): Der Eingangslauf holt den Bestand einmal nach, neue Post zuerst. Zuletzt stehen
        Verläufe ohne neue Nachricht, deren Zuschnitt sich geändert hat (`verlauf`, `_verlauf_kandidaten`)."""
        grenze = (self._zeit_lesen(jetzt) - timedelta(days=BEWERTUNG_RUECKBLICK_TAGE)).strftime("%Y-%m-%dT%H:%M:%SZ")
        erster = self.db.execute("SELECT wert FROM app_einstellungen WHERE schluessel = 'eingang_seit'").fetchone()
        if erster:  # Was vor dem ersten Durchgang aufgenommen wurde (Erstimport), ist nur Bestand, wenn es unter „Wartet auf dich“ steht
            grenze = max(grenze, erster[0])
        wartend = sorted({z["id"] for z in self._offen_fest("wartet_auf_mich", None, jetzt, None, False)})
        sql = ("SELECT u.id AS id, u.art AS art, MIN(n.aufgenommen) AS seit, MAX(n.aufgenommen) AS letzte, MAX(n.id) AS nachricht FROM unterhaltungen u"
               " JOIN konten k ON k.id = u.konto_id JOIN nachrichten n ON n.unterhaltung_id = u.id AND n.richtung = 'eingehend'"
               # Eine verworfene Bewertung („Stimmt nicht“, #293) deckt ihre Nachrichten weiter ab: Claude legt sie nicht neu an.
               " LEFT JOIN (SELECT bu.unterhaltung_id, MAX(b.bis_nachricht) AS bis_nachricht, MAX(b.id) AS id FROM bewertungen b"
               " JOIN bewertung_unterhaltungen bu ON bu.bewertung_id = b.id"  # gedeckt ist, was die Bewertung kannte (#381)
               " WHERE b.stand IN ('gilt', 'verworfen') GROUP BY bu.unterhaltung_id) b ON b.unterhaltung_id = u.id"
               " WHERE (b.id IS NULL OR n.id > b.bis_nachricht)"
               " AND (n.aufgenommen >= ? OR u.id IN (SELECT value FROM json_each(?)))" + _FUER_CLAUDE +
               " GROUP BY u.id ORDER BY seit, u.id")
        ergebnis, verlaeufe, merker = [], {}, {}
        zeilen = self.db.execute(sql, (grenze, json.dumps(wartend))).fetchall()
        zeilen += self._vorgang_kandidaten({z["id"] for z in zeilen})
        for z in zeilen:
            ids = tuple(self._verlauf_ids(z["id"]))
            if ids not in merker:
                merker[ids] = self._vorgang_neueste(ids), self._bewertung_merker(ids)
            neueste, v = merker[ids]
            if v and self._bewertung_aufgegeben(v):
                continue
            eintrag = {"unterhaltung": z["id"], "art": z["art"], "seit": z["seit"], "letzte": z["letzte"],
                       "bestand": z["seit"] < grenze,  # älter als der Rückblick: nur wegen „Wartet auf dich“ dabei
                       "verlauf": False,
                       "nachricht": max(z["nachricht"], neueste), "versuche": v["versuche"] if v else 0, "naechster": v["naechster"] if v else ""}
            if z["art"] != "direkt" or len(ids) < 2:
                ergebnis.append(eintrag)
            elif ids not in verlaeufe:  # ein Verlauf (#381): eine Aufgabe für alle seine Unterhaltungen
                verlaeufe[ids] = eintrag
                ergebnis.append(eintrag)
            else:  # die Aufgabe gehört der Unterhaltung mit der neuesten ungedeckten eingehenden Nachricht
                alt = verlaeufe[ids]
                neu = {**(eintrag if eintrag["nachricht"] > alt["nachricht"] else alt), "seit": min(alt["seit"], eintrag["seit"]),
                       "letzte": max(alt["letzte"], eintrag["letzte"])}
                neu["bestand"] = neu["seit"] < grenze
                alt.clear()
                alt.update(neu)
        schon = {i for z in zeilen for i in self._verlauf_ids(z["id"])}
        return sorted(ergebnis, key=lambda k: (k["seit"], k["unterhaltung"])) + self._verlauf_kandidaten(schon)

    def _verlauf_eingehend(self, ids: list[int]) -> int:
        """Der Stand, für den Versuche zählen: die höchste eingehende Nachricht des Verlaufs oder die neueste seiner Vorgänge (#417)."""
        return max(self.db.execute("SELECT COALESCE(MAX(id), 0) FROM nachrichten WHERE unterhaltung_id IN (" + ",".join("?" * len(ids))
                                   + ") AND richtung = 'eingehend'", ids).fetchone()[0], self._vorgang_neueste(ids))

    def _verlauf_kandidaten(self, schon: set[int]) -> list[dict]:
        """Verläufe, deren Zuschnitt sich seit ihrer letzten Bewertung geändert hat (#356): zusammengeführt (die Bewertung kannte nicht alle
        Unterhaltungen) oder getrennt (sie kannte auch solche, die nun zu einer anderen Person gehören), ohne dass eine neue Nachricht sie
        fällig macht. Ohne Rückblick: sonst bliebe die Bewertung veraltet. Die jüngsten zuerst, ohne Verläufe aus `schon`."""
        letzte = dict(self.db.execute("SELECT bu.unterhaltung_id, MAX(bu.bewertung_id) FROM bewertung_unterhaltungen bu"
                                      " JOIN unterhaltungen u ON u.id = bu.unterhaltung_id JOIN konten k ON k.id = u.konto_id WHERE 1 = 1" + _FUER_CLAUDE
                                      + " GROUP BY bu.unterhaltung_id").fetchall())
        ergebnis, gesehen = [], set(schon)
        for nummer in sorted(letzte):
            if nummer in gesehen:
                continue
            ids = self._verlauf_ids(nummer)
            doppelt = not gesehen.isdisjoint(ids)
            gesehen.update(ids)
            if doppelt:
                continue
            kannte = self._bewertung_kannte(max(letzte.get(i, 0) for i in ids))
            if set(ids) <= kannte and not self._getrennt_seither(kannte, ids) or self.bewertung_aktuell(nummer):
                continue  # was als bewertet gilt, darf nicht offen sein: Der Lauf hielte jeden Versuch für gelungen, ohne Ende (#316)
            n = self.db.execute("SELECT n.unterhaltung_id, n.aufgenommen, u.art FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
                                " WHERE n.unterhaltung_id IN (" + ",".join("?" * len(ids)) + ") AND n.richtung = 'eingehend'"
                                " ORDER BY n.id DESC LIMIT 1", ids).fetchone()
            if n is None:
                continue  # ohne eingehende Nachricht bewertet der Eingangslauf nichts
            v = self._bewertung_merker(ids)
            if v and self._bewertung_aufgegeben(v):
                continue  # #316
            ergebnis.append({"unterhaltung": n["unterhaltung_id"], "art": n["art"], "seit": n["aufgenommen"], "letzte": n["aufgenommen"],
                             "bestand": True, "verlauf": True, "nachricht": self._verlauf_eingehend(ids), "versuche": v["versuche"] if v else 0,
                             "naechster": v["naechster"] if v else ""})
        return sorted(ergebnis, key=lambda k: (k["seit"], k["unterhaltung"]), reverse=True)

    def _vorgang_kandidaten(self, schon: set[int]) -> list[dict]:
        """Unterhaltungen mit geltender Bewertung, in deren Vorgang (#417) danach eine eingehende Nachricht in einer anderen Unterhaltung
        aufgenommen wurde (ein- oder ausgehend, ohne Rückblick: sonst bliebe die Bewertung veraltet und käme nie wieder dran): Ihre Bewertung ist
        neu fällig. Zeilen wie die der Warteschlange."""
        sql = ("SELECT DISTINCT u.id FROM unterhaltungen u JOIN konten k ON k.id = u.konto_id JOIN bewertung_unterhaltungen bu ON bu.unterhaltung_id = u.id"
               " JOIN bewertungen b ON b.id = bu.bewertung_id AND b.stand IN ('gilt', 'verworfen')"
               " WHERE u.id IN (SELECT n.unterhaltung_id FROM vorgang_belege vb JOIN nachrichten n ON n.id = vb.nachricht_id)" + _FUER_CLAUDE)
        ergebnis = []
        for (nummer,) in self.db.execute(sql).fetchall():
            if nummer in schon:
                continue
            ids = self._verlauf_ids(nummer)
            weitere = self._vorgang_ids(ids)
            if not weitere:
                continue
            bis = self.db.execute("SELECT COALESCE(MAX(b.bis_nachricht), 0) FROM bewertungen b JOIN bewertung_unterhaltungen bu ON bu.bewertung_id = b.id"
                                  " WHERE bu.unterhaltung_id = ? AND b.stand IN ('gilt', 'verworfen')", (nummer,)).fetchone()[0]
            neu = self.db.execute("SELECT MIN(aufgenommen) AS seit, MAX(aufgenommen) AS letzte, MAX(id) AS nachricht FROM nachrichten"
                                  " WHERE id > ? AND unterhaltung_id IN (" + ",".join("?" * len(weitere)) + ")", (bis, *weitere)).fetchone()
            if neu["nachricht"] is None:
                continue
            ergebnis.append({"id": nummer, "art": self.db.execute("SELECT art FROM unterhaltungen WHERE id = ?", (nummer,)).fetchone()[0],
                             "seit": neu["seit"], "letzte": neu["letzte"], "nachricht": neu["nachricht"]})
        return ergebnis

    def bewertung_offen(self, jetzt: str, *, rundschreiben: bool = False, anzahl: int = 10, ruhe: int = BEWERTUNG_RUHE) -> list[dict]:
        """Was der Eingangslauf jetzt bewerten soll: Unterhaltungen (oder, mit `rundschreiben`, nur Rundschreiben), in denen seit
        `ruhe` Sekunden nichts Neues eingegangen ist und die nicht im Abstand nach einem Misserfolg warten. Älteste zuerst, höchstens `anzahl`. Je Eintrag {unterhaltung, art, seit, versuche, verlauf}."""
        spaet = (self._zeit_lesen(jetzt) - timedelta(seconds=ruhe)).strftime("%Y-%m-%dT%H:%M:%SZ")
        faellig = [k for k in self._bewertung_kandidaten(jetzt) if (k["art"] == "rundschreiben") is rundschreiben
                   and k["letzte"] <= spaet and k["naechster"] <= jetzt]
        faellig.sort(key=lambda k: (k["verlauf"], k["bestand"]))  # stabil: neue Post, Bestand, zuletzt neu zugeschnittene Verläufe (#356)
        return [{k: e[k] for k in ("unterhaltung", "art", "seit", "versuche", "verlauf")} for e in faellig[:max(anzahl, 0)]]

    def bewertung_lauf_vermerken(self, jetzt: str) -> None:
        """Der Eingangslauf vermerkt, dass er läuft (jeder Durchgang; der erste Zeitpunkt bleibt als `eingang_seit` stehen). Erst
        danach kann der Wächter einen Ausfall melden, und nur für die Zeit seit dem ersten Durchgang: Eine Instanz, auf der er nie
        eingeschaltet wurde, bleibt still, und ein beim Einschalten vorhandener Rückstand löst keine Meldung aus. Ohne Verlauf und
        ohne den Stand weiterzuzählen."""
        for schluessel in ("eingang_lauf", "eingang_seit"):
            self.db.execute("INSERT INTO app_einstellungen (schluessel, wert, geaendert) VALUES (?, ?, ?)"
                            " ON CONFLICT (schluessel) DO " + ("UPDATE SET wert = excluded.wert, geaendert = excluded.geaendert"
                                                              if schluessel == "eingang_lauf" else "NOTHING"), (schluessel, jetzt, jetzt))

    def bewertung_aelteste_offene(self, jetzt: str) -> str:
        """Seit wann die älteste offene Bewertung wartet, oder leer: die älteste Nachricht ohne Bewertung in einer persönlichen
        Unterhaltung, in der seit der Ruhezeit nichts Neues kam (eine Unterhaltung, die nie zur Ruhe kommt, ist kein Ausfall),
        auch im Abstand nach einem Misserfolg, nicht aber Rundschreiben (sie warten auf den Sammellauf); frühestens ab dem
        ersten Durchgang des Eingangslaufs, davor leer; der nachgeholte Bestand zählt nicht. Dem Wächter dient das als Ausfallmeldung."""
        erster = self.db.execute("SELECT wert FROM app_einstellungen WHERE schluessel = 'eingang_seit'").fetchone()
        if not erster:
            return ""
        spaet = (self._zeit_lesen(jetzt) - timedelta(seconds=BEWERTUNG_RUHE)).strftime("%Y-%m-%dT%H:%M:%SZ")
        seiten = [k["seit"] for k in self._bewertung_kandidaten(jetzt) if k["art"] != "rundschreiben" and not k["bestand"] and k["letzte"] <= spaet]
        return max(min(seiten), erster[0]) if seiten else ""

    def bewertung_wiederholungen(self, jetzt: str, rundschreiben: bool = False) -> int:
        """Wie viele Unterhaltungen warten nach einem Misserfolg auf den nächsten Versuch (persönliche, oder mit
        `rundschreiben` nur Rundschreiben). Solange es welche gibt, meldet der Eingangslauf der Überwachung keinen Erfolg. Neu
        zugeschnittene Verläufe (#356) zählen nicht: Sie fallen nie aus dem Rückblick, einer allein hielte die Meldung sonst dauernd an.
        Auch nicht, was nur noch täglich versucht wird (#316)."""
        return sum(1 for k in self._bewertung_kandidaten(jetzt) if (k["art"] == "rundschreiben") is rundschreiben and 0 < k["versuche"] < BEWERTUNG_VERSUCHE_TAEGLICH
                   and not k["verlauf"])

    def bewertung_aktuell(self, unterhaltung: int) -> bool:
        """Hat Claude den Verlauf der Unterhaltung nach seiner letzten eingehenden Nachricht bewertet, und kannte die Bewertung alle seine
        Unterhaltungen (#381)? Ohne Verlauf: die Unterhaltung nach ihrer letzten eingehenden Nachricht."""
        ids = self._verlauf_ids(unterhaltung)
        wo = ",".join("?" * len(ids))
        b = self.db.execute(f"SELECT id, bis_nachricht FROM bewertungen WHERE unterhaltung_id IN ({wo}) AND stand = 'gilt' ORDER BY id DESC LIMIT 1", ids).fetchone()
        hoechste = self.db.execute(f"SELECT MAX(id) FROM nachrichten WHERE unterhaltung_id IN ({wo}) AND richtung = 'eingehend'", ids).fetchone()[0]
        if b is not None and hoechste is not None:
            hoechste = max(hoechste, self._vorgang_neueste(ids))  # #417
        if b is None or hoechste is None or b["bis_nachricht"] < hoechste:
            return False
        kannte = self._bewertung_kannte(b["id"])
        return set(ids) <= kannte and not self._getrennt_seither(kannte, ids)

    def _bewertung_stand(self, ids) -> tuple[int, str]:
        """Wofür die Versuche eines Verlaufs gelten: seine höchste Nachricht (`_verlauf_eingehend`) und seine Unterhaltungen (JSON). Ändert
        sich eines davon (neue Nachricht, Personen zusammengeführt oder getrennt), beginnt die Zählung von vorn (#316)."""
        return self._verlauf_eingehend(list(ids)), json.dumps(sorted(ids))

    def _bewertung_merker(self, ids):
        """Der Merker über misslungene Versuche für den jetzigen Stand des Verlaufs, gleich an welcher seiner Unterhaltungen (#316), oder None."""
        return self.db.execute("SELECT * FROM bewertung_versuche WHERE unterhaltung_id IN (" + ",".join("?" * len(ids)) + ")"
                               " AND nachricht = ? AND verlauf = ? ORDER BY versuche DESC LIMIT 1", (*ids, *self._bewertung_stand(ids))).fetchone()

    @staticmethod
    def _bewertung_aufgegeben(merker) -> bool:
        return merker["vergeblich"] >= BEWERTUNG_VERGEBLICH_HOECHSTENS or merker["versuche"] >= BEWERTUNG_VERSUCHE_HOECHSTENS

    def bewertung_aufgegeben(self) -> dict[str, int]:
        """Wie viele Unterhaltungen (Verläufe) der Eingangslauf ohne Bewertung aufgegeben hat oder nur noch täglich versucht, je Grund des letzten
        Versuchs (#316). Nicht dabei: was inzwischen bewertet ist oder wieder ansteht, weil eine neue Nachricht kam."""
        gruende: dict[str, int] = {}
        for z in self.db.execute("SELECT * FROM bewertung_versuche ORDER BY unterhaltung_id").fetchall():
            ids = self._verlauf_ids(z["unterhaltung_id"])
            if (self._bewertung_aufgegeben(z) or z["versuche"] >= BEWERTUNG_VERSUCHE_TAEGLICH) and (z["nachricht"], z["verlauf"]) == self._bewertung_stand(ids) and not self.bewertung_aktuell(z["unterhaltung_id"]):
                gruende[z["grund"]] = gruende.get(z["grund"], 0) + 1
        return gruende

    def bewertung_versuch(self, unterhaltung: int, gelungen: bool, jetzt: str, grund: str = "", vergeblich: bool = False) -> dict:
        """Der Eingangslauf vermerkt einen Versuch. Gelungen löscht den Merker; sonst zählt er einen Versuch mehr, und der
        nächste ist erst nach einem wachsenden Abstand fällig (2 Minuten, verdoppelt je Misserfolg, höchstens 1 Stunde, ab BEWERTUNG_VERSUCHE_TAEGLICH 1 Tag).
        `vergeblich`: Claude hat gelesen, aber nichts abgelegt; davon gibt es höchstens BEWERTUNG_VERGEBLICH_HOECHSTENS, Versuche insgesamt
        höchstens BEWERTUNG_VERSUCHE_HOECHSTENS, danach ist die Unterhaltung mit `grund` aufgegeben, bis eine neue Nachricht kommt (#316).
        Ohne Verlauf und ohne den Stand weiterzuzählen (nur Zahlen und feste Codes, nie Inhalte). Antwort: {versuche, naechster, aufgegeben}."""
        nummer = self._nummer(unterhaltung)
        ids = self._verlauf_ids(nummer)  # die Versuche zählen je Verlauf, an der Unterhaltung, die die Warteschlange nennt (#381)
        wo = "IN (" + ",".join("?" * len(ids)) + ")"
        if gelungen:
            self.db.execute(f"DELETE FROM bewertung_versuche WHERE unterhaltung_id {wo}", ids)
            return {"versuche": 0, "naechster": "", "aufgegeben": False}
        alt = self._bewertung_merker(ids)
        neu = {"versuche": (alt["versuche"] if alt else 0) + 1, "vergeblich": (alt["vergeblich"] if alt else 0) + int(vergeblich)}
        abstand = min(BEWERTUNG_ABSTAND * 2 ** (neu["versuche"] - 1), BEWERTUNG_ABSTAND_HOECHSTENS)
        if neu["versuche"] >= BEWERTUNG_VERSUCHE_TAEGLICH:
            abstand = 24 * 3600
        naechster = (self._zeit_lesen(jetzt) + timedelta(seconds=abstand)).strftime("%Y-%m-%dT%H:%M:%SZ")
        nachricht, verlauf = self._bewertung_stand(ids)
        with self._still():
            self.db.execute(f"DELETE FROM bewertung_versuche WHERE unterhaltung_id {wo}", ids)  # je Verlauf nur ein Merker
            self.db.execute("INSERT INTO bewertung_versuche (unterhaltung_id, nachricht, verlauf, versuche, vergeblich, grund, letzter, naechster)"
                            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (nummer, nachricht, verlauf, neu["versuche"], neu["vergeblich"], grund, jetzt, naechster))
        return {"versuche": neu["versuche"], "naechster": naechster, "aufgegeben": self._bewertung_aufgegeben(neu)}

    def einordnung_verwerfen(self, einordnung_id: int, wer: str = "ich") -> dict:
        """„Stimmt nicht“: Der Betreiber nimmt einen geltenden Eintrag von Claude zurück (Einschätzung, Zusammenfassung, Notiz, Woher,
        Merkmal, Zusage; zu einer Unterhaltung oder Person). Er gilt dann nicht mehr (Stand `verworfen`), Claude liest ihn nicht
        mehr und legt ihn aus denselben Nachrichten nicht erneut an, der Verlauf vermerkt es. Alles andere (Überblick,
        Eigenes, Verworfenes, Unbekanntes) gilt als unbekannt."""
        self._nur_ich(wer)
        nummer = self._nummer(einordnung_id)
        with self._schreiben() as db:
            if not db.execute("SELECT 1 FROM einordnungen WHERE id = ? AND wer = 'claude' AND stand = 'gilt'"
                              " AND art IN ('einschaetzung', 'zusammenfassung', 'notiz', 'merkmal', 'zusage', 'woher')"
                              " AND (unterhaltung_id IS NOT NULL OR person_id IS NOT NULL)", (nummer,)).fetchone():
                raise Fehler("unbekannt")
            db.execute("UPDATE einordnungen SET stand = 'verworfen' WHERE id = ?", (nummer,))
            self._vermerken(wer, "einordnung", nummer, "verworfen")
        return {"id": nummer}

    def einordnung_wiederherstellen(self, einordnung_id: int, wer: str = "ich") -> dict:
        """„Rückgängig“ nach „Stimmt nicht“ (#638): ein verworfener Eintrag von Claude gilt wieder, genau wie vorher. Gilt inzwischen ein anderer
        Text derselben Art (Woher, Zusammenfassung), geht es nicht (`konflikt`); alles andere gilt als unbekannt."""
        self._nur_ich(wer)
        nummer = self._nummer(einordnung_id)
        with self._schreiben() as db:
            z = db.execute("SELECT art, person_id, unterhaltung_id FROM einordnungen WHERE id = ? AND wer = 'claude' AND stand = 'verworfen'"
                           " AND art IN ('einschaetzung', 'zusammenfassung', 'notiz', 'merkmal', 'zusage', 'woher')"
                           " AND (unterhaltung_id IS NOT NULL OR person_id IS NOT NULL)", (nummer,)).fetchone()
            if not z:
                raise Fehler("unbekannt")
            if z["art"] in ("woher", "zusammenfassung", "einschaetzung") and db.execute(
                    "SELECT 1 FROM einordnungen WHERE art = ? AND stand = 'gilt' AND person_id IS ? AND unterhaltung_id IS ?",
                    (z["art"], z["person_id"], z["unterhaltung_id"])).fetchone():
                raise Fehler("konflikt")
            db.execute("UPDATE einordnungen SET stand = 'gilt' WHERE id = ?", (nummer,))
            self._vermerken(wer, "einordnung", nummer, "wiederhergestellt")
        return {"id": nummer}

    def zusage_abhaken(self, zusage: int, erledigt: bool, wer: str = "ich") -> dict:
        """Der Betreiber hakt eine Zusage von Claude ab (Stand `erledigt`) oder öffnet sie wieder (`gilt`); auch wenn
        Claude Bezug oder Belege nicht sehen darf. Verworfene und fremde Zusagen gelten als unbekannt."""
        self._nur_ich(wer)
        nummer, erledigt = self._nummer(zusage), bool(_wahr(erledigt))
        with self._schreiben() as db:
            z = db.execute("SELECT unterhaltung_id, person_id, stand FROM einordnungen WHERE id = ? AND art = 'zusage' AND wer = 'claude'"
                           " AND stand IN ('gilt', 'erledigt')", (nummer,)).fetchone()
            if not z:
                raise Fehler("unbekannt")
            if erledigt != (z["stand"] == "erledigt"):
                spalte = "unterhaltung" if z["unterhaltung_id"] is not None else "person"
                if not erledigt and db.execute(f"SELECT COUNT(*) FROM einordnungen WHERE art = 'zusage' AND {spalte}_id = ? AND wer = 'claude'"
                                               " AND stand = 'gilt'", (z[spalte + "_id"],)).fetchone()[0] >= ZUSAGEN_HOECHSTENS:
                    raise Fehler("zusagen_voll", anzahl=ZUSAGEN_HOECHSTENS)
                db.execute("UPDATE einordnungen SET stand = ? WHERE id = ?", ("erledigt" if erledigt else "gilt", nummer))
                self._vermerken(wer, "einordnung", nummer, "abgehakt", wert=erledigt)
        return {"id": nummer, "erledigt": erledigt}

    def eintraege(self, unterhaltung: int | None = None, person: int | None = None, fuer_claude: bool = False) -> list[dict]:
        """Für den Betreiber: Zusagen (offene und abgehakte), Notizen und Merkmale, die Claude zu einer Unterhaltung oder
        Person angelegt hat, älteste zuerst. Jeder trägt `herkunft` (immer `claude`; die eigene Notiz und die Merkmale des
        Betreibers stehen an der Person) und die stützenden Nachrichten (Nummer, Zeit und Unterhaltung). Für Claude gibt es diese Sicht nicht
        (leer): Claude liest seine Einträge über `einordnungen` und `zusagen`."""
        if fuer_claude:
            return []
        spalte, ziel = ("unterhaltung_id", unterhaltung) if unterhaltung is not None else ("person_id", person)
        zeilen = self.db.execute("SELECT * FROM einordnungen WHERE " + spalte + " = ? AND wer = 'claude' AND art IN ('zusage', 'notiz', 'merkmal')"
                                 " AND stand IN ('gilt', 'erledigt') ORDER BY id", (ziel,)).fetchall()
        return [{"id": z["id"], "art": z["art"], "herkunft": "claude", "wert": z["wert"], "text": z["text"], "am": z["am"],
                 "erledigt": z["stand"] == "erledigt", "bis": json.loads(z["angaben"] or "{}").get("bis"),
                 "belege": [{"id": b[0], "zeit": b[1], "unterhaltung": b[2]} for b in self.db.execute(
                     "SELECT n.id, n.zeit, n.unterhaltung_id FROM belege b JOIN nachrichten n ON n.id = b.nachricht_id WHERE b.einordnung_id = ? ORDER BY n.id", (z["id"],))]}
                for z in zeilen]

    # ---- Überblick von Claude (je Tag, jede Aussage mit Beleg) -------------------------------------------------------

    def _aussage_lesen(self, aussage) -> tuple[str, str, list[int]]:
        """Eine Aussage des Überblicks prüfen: (Abschnitt, Text, Belege ohne Doppelte)."""
        aussage = _nur(aussage, {"text", "abschnitt", "belege"})
        text = regeln.text_lesen(aussage.get("text"), EINORDNUNG_TEXT, "eingabe", pflicht=True)
        abschnitt = regeln.text_lesen(aussage.get("abschnitt"), UEBERBLICK_ABSCHNITT, "eingabe")
        belege = _liste(aussage.get("belege"))
        if not belege:
            raise Fehler("beleg_fehlt")
        if len(belege) > BELEGE_HOECHSTENS:
            raise Fehler("eingabe")
        return abschnitt, text, list(dict.fromkeys(self._nummer_oder(b, "beleg_unbekannt") for b in belege))

    def ueberblick_setzen(self, tag: str, aussagen, wer: str = "claude") -> dict:
        """Claude legt den Überblick eines Tags (JJJJ-MM-TT) ab: 1 bis 30 Aussagen, jede mit Belegen (Nummern von
        Nachrichten, die Claude sehen darf). Gilt sofort und ersetzt den früheren Überblick von Claude für denselben Tag.
        Ist eine Aussage fehlerhaft, wird nichts gespeichert, auch nicht die übrigen."""
        if wer != "claude":
            raise Fehler("eingabe")
        tag = regeln.tag_lesen(tag, "eingabe")
        aussagen = _liste(aussagen)
        if not 1 <= len(aussagen) <= UEBERBLICK_AUSSAGEN:
            raise Fehler("eingabe")
        aussagen = [self._aussage_lesen(a) for a in aussagen]
        with self._schreiben() as db:
            for nachricht in dict.fromkeys(b for _, _, belege in aussagen for b in belege):
                if not db.execute("SELECT 1 FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id"
                                  " WHERE n.id = ?" + _FUER_CLAUDE, (nachricht,)).fetchone():
                    raise Fehler("beleg_unbekannt")
            ersetzt = [z[0] for z in db.execute("SELECT id FROM einordnungen WHERE art = 'ueberblick' AND wert = ? AND wer = 'claude'"
                                                " AND stand = 'gilt'", (tag,))]
            db.executemany("UPDATE einordnungen SET stand = 'ersetzt' WHERE id = ?", [(alt,) for alt in ersetzt])
            neu = db.execute("INSERT INTO einordnungen (id, art, wert, stand, wer, am) VALUES (?, 'ueberblick', ?, 'gilt', ?, ?)",
                             (self._nummer_neu("einordnungen"), tag, wer, _jetzt())).lastrowid
            for reihe, (abschnitt, text, belege) in enumerate(aussagen, 1):
                aussage = db.execute("INSERT INTO ueberblick_aussagen (einordnung_id, reihe, abschnitt, text) VALUES (?, ?, ?, ?)",
                                     (neu, reihe, abschnitt, text)).lastrowid
                db.executemany("INSERT INTO ueberblick_belege (aussage_id, nachricht_id) VALUES (?, ?)", [(aussage, b) for b in belege])
            for alt in ersetzt:
                self._vermerken(wer, "einordnung", alt, "ersetzt", durch=neu)
            self._vermerken(wer, "einordnung", neu, "gesetzt", ersetzt=ersetzt, tag=tag)
        return self.ueberblick(tag, fuer_claude=True)

    def ueberblick(self, tag: str | None = None, fuer_claude: bool = False, ausfuehrlich: bool = False) -> dict | None:
        """Der gültige Überblick von Claude für einen Tag, ohne Tag der des neuesten Tags; None, wenn es keinen gibt.
        Abschnitte in der Reihenfolge ihres ersten Auftretens (lose Aussagen unter dem Namen ""), Aussagen darin wie
        geschrieben. Für Claude fehlt jede Aussage, von der ein Beleg nachträglich ausgenommen ist; sie zählt nur in
        `fehlen`, und ein Abschnitt ohne sichtbare Aussage erscheint nicht. `ausfuehrlich` (Web-App): jeder Beleg als
        {id, unterhaltung, zeit} statt nur der Nummer."""
        sql = "SELECT * FROM einordnungen WHERE art = 'ueberblick' AND wer = 'claude' AND stand = 'gilt'"
        if tag is None:
            z = self.db.execute(sql + " ORDER BY wert DESC, id DESC LIMIT 1").fetchone()
        else:
            z = self.db.execute(sql + " AND wert = ? ORDER BY id DESC LIMIT 1", (regeln.tag_lesen(tag, "eingabe"),)).fetchone()
        if z is None:
            return None
        sichtbar = ("SELECT n.id, n.unterhaltung_id, n.zeit FROM ueberblick_belege b JOIN nachrichten n ON n.id = b.nachricht_id JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
                    " JOIN konten k ON k.id = u.konto_id WHERE b.aussage_id = ?" + (_FUER_CLAUDE if fuer_claude else "") + " ORDER BY n.id")
        abschnitte, fehlen = {}, 0
        for a in self.db.execute("SELECT * FROM ueberblick_aussagen WHERE einordnung_id = ? ORDER BY reihe", (z["id"],)).fetchall():
            belege = [({"id": b[0], "unterhaltung": b[1], "zeit": b[2]} if ausfuehrlich else b[0]) for b in self.db.execute(sichtbar, (a["id"],))]
            alle = self.db.execute("SELECT COUNT(*) FROM ueberblick_belege WHERE aussage_id = ?", (a["id"],)).fetchone()[0]
            if fuer_claude and (not belege or len(belege) != alle):
                fehlen += 1
                continue
            abschnitte.setdefault(a["abschnitt"], []).append({"text": a["text"], "belege": belege})
        return {"id": z["id"], "tag": z["wert"], "am": z["am"], "wer": z["wer"], "fehlen": fehlen,
                "abschnitte": [{"name": name, "aussagen": liste} for name, liste in abschnitte.items()]}

    def ausnahmen(self, fuer_claude: bool = False) -> dict:
        """Wie viel Claude wegen der Ausnahmen nicht sieht, nach festen Regeln gezählt: Konten mit „Nicht für Claude“ und
        Unterhaltungen, die für Claude nicht sichtbar sind (dieselbe Bedingung wie überall). Für Claude gibt es das nicht."""
        self._nicht_fuer_claude(fuer_claude)
        konten = self.db.execute("SELECT COUNT(*) FROM konten WHERE nicht_fuer_claude = 1").fetchone()[0]
        verborgen = self.db.execute("SELECT COUNT(*) FROM unterhaltungen u JOIN konten k ON k.id = u.konto_id WHERE NOT (1 = 1" + _FUER_CLAUDE + ")").fetchone()[0]
        return {"konten": konten, "unterhaltungen": verborgen}

    def vorschlag_entscheiden(self, vorschlag_id: int, annehmen: bool, ziel: int | None = None, wer: str = "ich", ohne=()) -> dict:
        """Der Betreiber stimmt zu oder verwirft. Zustimmen führt die beiden zusammen (`ziel` bleibt bestehen; ohne
        Angabe die ältere Person). Verwerfen gilt für das Paar: Es wird nicht wieder vorgeschlagen. `ohne` nennt Adressen
        ({art, wert}), die beim Zustimmen herausbleiben: Sie werden ein eigener Kontakt und mit der Person nicht wieder vorgeschlagen (#415).
        Antwort: {stand, person, zusammenfuehrung}; die letzten beiden nur nach dem Zustimmen."""
        self._nur_ich(wer)
        annehmen = bool(_wahr(annehmen))
        ohne = self._adressen_lesen(ohne)
        if ohne and not annehmen:
            raise Fehler("eingabe")
        with self._schreiben() as db:
            v = self._eins("SELECT * FROM vorschlaege WHERE id = ?", self._nummer(vorschlag_id))
            if v["stand"] != "offen" and not (v["stand"] == "verschieden" and annehmen):  # „Doch dieselbe Person“ (#389)
                raise Fehler("vorschlag_entschieden")
            a, b = self._person_zeile(v["person_a"]), self._person_zeile(v["person_b"])
            if not annehmen:
                if ziel is not None:
                    raise Fehler("eingabe")
                db.execute("UPDATE vorschlaege SET stand = 'verworfen', entschieden_am = ? WHERE person_a = ? AND person_b = ? AND stand = 'offen'",
                           (_jetzt(), a["id"], b["id"]))
                self._vermerken(wer, "person", a["id"], "vorschlag_verworfen", mit=b["id"])
                self._vermerken(wer, "person", b["id"], "vorschlag_verworfen", mit=a["id"])
                return {"stand": "verworfen", "person": None, "zusammenfuehrung": None}
            if ziel is not None and (isinstance(ziel, bool) or ziel not in (a["id"], b["id"])):
                raise Fehler("eingabe")
            bleibt, geht = (b, a) if ziel == b["id"] else (a, b)
            heraus = self._herausnehmen(a, b, ohne)
            neue = [self._kennung_abtrennen(person, kennung, wer, suchen=False) for person, kennung in heraus]
            nummer = self._zusammenfuehren(self._person_zeile(bleibt["id"]), self._person_zeile(geht["id"]), wer)
            for neu in filter(None, neue):  # auch mit der zusammengeführten Person kommt das Paar nicht wieder
                self._getrennt(bleibt["id"], neu, wer)
                self._vorschlaege_suchen(neu)
        return {"stand": "angenommen", "person": self.person(bleibt["id"]), "zusammenfuehrung": nummer}

    def _adressen_lesen(self, ohne) -> set[tuple[str, str]]:
        """Liste von {art, wert} in einheitlicher Schreibweise; alles andere ist ein Eingabefehler."""
        if not isinstance(ohne, (list, tuple)):
            raise Fehler("eingabe")
        gelesen = set()
        for angabe in ohne:
            angabe = _nur(angabe, {"art", "wert"})
            if not isinstance(angabe.get("art"), str) or not isinstance(angabe.get("wert"), str):
                raise Fehler("eingabe")
            try:
                gelesen.add(regeln.kennung_lesen(angabe["art"], angabe["wert"], self.landesvorwahl))
            except Fehler as fehler:
                raise Fehler("eingabe") from fehler
        return gelesen

    def _herausnehmen(self, a, b, ohne: set) -> list:
        """Die Kennungen aus `ohne` je Person (Zeile der Person, Zeile der Kennung). Jede muss zu `a` oder `b` gehören, und von beiden
        bleibt mindestens eine, sonst gäbe es nichts zusammenzuführen."""
        heraus = []
        for person in (a, b):
            kennungen = self.db.execute("SELECT * FROM kennungen WHERE person_id = ?", (person["id"],)).fetchall()
            weg = [k for k in kennungen if (k["art"], k["wert"]) in ohne]
            if weg and len(weg) == len(kennungen):
                raise Fehler("eingabe")
            heraus += [(person, k) for k in weg]
        if len(heraus) != len(ohne):
            raise Fehler("eingabe")
        return heraus

    # ---- Zusammenführen und Trennen ---------------------------------------------------------------------------------

    def _zustand(self, z) -> dict:
        return {"notiz": z["notiz"], "merkmale": self._merkmale(z["id"]), "nicht_fuer_claude": bool(z["nicht_fuer_claude"])}

    def _zusammenfuehren(self, ziel, quelle, wer: str, grund: str = "", belege=(), text: str = "") -> int:
        """`quelle` geht in `ziel` auf. Gelöscht wird nichts: Die Zeile der Quelle bleibt stehen, nur ihre Kennungen
        wandern. Was zum Zurücknehmen nötig ist, hält das Abbild fest; `grund`, `belege` und bei Claude `text` sagen, warum (#361, #387)."""
        db, jetzt = self.db, _jetzt()
        vorher = self._zustand(ziel)
        nachher = regeln.zusammenfuehren(vorher, self._zustand(quelle))
        woher = self._woher_zusammenfuehren(ziel["id"], quelle["id"], wer)
        hinweise = []
        if self._hinweise:  # der offene Hinweis geht mit und beim Trennen wieder zurück (#353)
            hinweise = [z[0] for z in db.execute("SELECT id FROM person_hinweise WHERE person_id = ? AND (stand = 'offen' OR (vorschlag != '[]'"
                                                 " AND entscheidung = ''))", (quelle["id"],))]  # auch ein Vorschlag, der noch wartet (#678)
            db.executemany("UPDATE person_hinweise SET person_id = ? WHERE id = ?", [(ziel["id"], h) for h in hinweise])
        kennungen = [[k["id"], k["stand"]] for k in db.execute("SELECT id, stand FROM kennungen WHERE person_id = ? ORDER BY id", (quelle["id"],))]
        # Was über die Quelle vermutet oder verworfen ist, gilt jetzt auch für das Ziel: Ein offener Vorschlag mit einer
        # dritten Person bleibt sichtbar (und verbirgt sie im Zweifel vor Claude), ein verworfenes Paar bleibt verworfen.
        # Die Zeilen der Quelle bleiben stehen; die Kopien am Ziel merkt sich das Abbild, damit das Zurücknehmen sie entfernt.
        kopien = []
        for v in db.execute("SELECT * FROM vorschlaege WHERE ? IN (person_a, person_b) AND stand IN ('offen', 'verworfen', 'verschieden')", (quelle["id"],)).fetchall():
            dritte = v["person_b"] if v["person_a"] == quelle["id"] else v["person_a"]
            a, b = sorted((ziel["id"], dritte))
            if dritte == ziel["id"] or db.execute("SELECT 1 FROM vorschlaege WHERE person_a = ? AND person_b = ? AND grund = ?",
                                                  (a, b, v["grund"])).fetchone():
                continue
            if v["stand"] == "offen" and db.execute("SELECT 1 FROM vorschlaege WHERE person_a = ? AND person_b = ? AND stand IN ('verworfen', 'verschieden')",
                                                    (a, b)).fetchone():
                continue  # was zwischen Ziel und der Dritten schon entschieden oder zur Seite gelegt ist, wird nicht wieder offen (#387)
            kopie = db.execute("INSERT INTO vorschlaege (id, person_a, person_b, grund, stand, wer, am, entschieden_am, text, urteil, urteil_text)"
                               " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                               (self._nummer_neu("vorschlaege"), a, b, v["grund"], v["stand"], v["wer"], v["am"], v["entschieden_am"], v["text"], v["urteil"], v["urteil_text"])).lastrowid
            db.execute("INSERT INTO vorschlag_belege (vorschlag_id, nachricht_id) SELECT ?, nachricht_id FROM vorschlag_belege WHERE vorschlag_id = ?",
                       (kopie, v["id"]))
            kopien.append([kopie, v["stand"]])
        akten = self._akten_uebernehmen(ziel["id"], quelle["id"], jetzt)
        nummer = db.execute("INSERT INTO zusammenfuehrungen (id, ziel_id, quelle_id, am, wer, abbild) VALUES (?, ?, ?, ?, ?, ?)",
                            (self._nummer_neu("zusammenfuehrungen"), ziel["id"], quelle["id"], jetzt, wer,
                             json.dumps({"vorher": vorher, "nachher": nachher, "kennungen": kennungen, "vorschlaege": kopien, "woher": woher,
                                         "akten": akten, "hinweise": hinweise},
                                        ensure_ascii=False))).lastrowid
        if grund:
            db.execute("INSERT INTO zusammenfuehrung_gruende (zusammenfuehrung_id, grund, text) VALUES (?, ?, ?)", (nummer, grund, text))
        db.executemany("INSERT OR IGNORE INTO zusammenfuehrung_belege (zusammenfuehrung_id, nachricht_id) VALUES (?, ?)",
                       [(nummer, b) for b in belege])
        db.execute("UPDATE kennungen SET person_id = ?, stand = CASE WHEN stand = 'vorgeschlagen' THEN stand ELSE 'bestaetigt' END"
                   " WHERE person_id = ?", (ziel["id"], quelle["id"]))
        db.execute("UPDATE personen SET aufgegangen_in = ? WHERE id = ?", (ziel["id"], quelle["id"]))
        db.execute("UPDATE personen SET notiz = ?, nicht_fuer_claude = ?, geaendert = ? WHERE id = ?",
                   (nachher["notiz"], nachher["nicht_fuer_claude"], jetzt, ziel["id"]))
        db.executemany("INSERT OR IGNORE INTO merkmale (person_id, merkmal) VALUES (?, ?)", [(ziel["id"], m) for m in nachher["merkmale"]])
        if ziel["sofort_melden"] is None and quelle["sofort_melden"] is not None:  # „Sofort melden“ bleibt an (#27)
            db.execute("UPDATE personen SET sofort_melden = ? WHERE id = ?", (quelle["sofort_melden"], ziel["id"]))
        a, b = sorted((ziel["id"], quelle["id"]))
        db.execute("UPDATE vorschlaege SET stand = 'angenommen', entschieden_am = ? WHERE person_a = ? AND person_b = ? AND stand IN ('offen', 'verschieden')",
                   (jetzt, a, b))
        self._vermerken(wer, "person", ziel["id"], "zusammengefuehrt", mit=quelle["id"], zusammenfuehrung=nummer, **({"grund": grund} if grund else {}))
        self._vermerken(wer, "person", quelle["id"], "zusammengefuehrt", mit=ziel["id"], zusammenfuehrung=nummer, **({"grund": grund} if grund else {}))
        return nummer

    # ---- Sichere Fälle führt der Dienst selbst zusammen (#361, ADR 0004 Grundsatz 9) --------------------------------

    def sichere_zusammenfuehren(self) -> dict:
        """Geht alle offenen Paare durch und führt zusammen, was nach festen Regeln sicher ist (`_sicherer_grund`); alles andere
        bleibt ein Vorschlag. Die ältere Person bleibt. Ein Paar, das der Betreiber verworfen oder getrennt hat, ist nie offen und
        kommt darum nie zusammen. Nach einer Zusammenführung können an der bleibenden Person neue Paare hängen; sie werden im
        selben Lauf geprüft. Antwort: {zusammengefuehrt} (Anzahl)."""
        anzahl, geprueft = 0, set()
        with self._schreiben() as db:
            while paare := [p for p in db.execute(
                    "SELECT DISTINCT v.person_a, v.person_b FROM vorschlaege v JOIN personen x ON x.id = v.person_a JOIN personen y"
                    " ON y.id = v.person_b WHERE v.stand = 'offen' AND x.aufgegangen_in IS NULL AND y.aufgegangen_in IS NULL ORDER BY 1, 2")
                    if tuple(p) not in geprueft]:
                for a, b in paare:
                    geprueft.add((a, b))
                    x, y = (db.execute("SELECT * FROM personen WHERE id = ? AND aufgegangen_in IS NULL", (n,)).fetchone() for n in (a, b))
                    if x is None or y is None or not (sicher := self._sicherer_grund(x, y)):
                        continue
                    self._zusammenfuehren(x, y, "dienst", *sicher)
                    anzahl += 1
        return {"zusammengefuehrt": anzahl}

    def _sicherer_grund(self, x, y) -> tuple[str, list[int]] | None:
        """(grund, belege), wenn das offene Paar x, y nach Regeln sicher dieselbe Person ist, sonst None. Sicher heißt: gleicher Name
        (beim Grund `linkedin` genügt der Name des Kontakts) und ein harter Beleg; nie bei einer Zusatzadresse der eigenen Adresse."""
        db, a, b = self.db, x["id"], y["id"]
        gruende = {z[0] for z in db.execute("SELECT grund FROM vorschlaege WHERE person_a = ? AND person_b = ? AND stand = 'offen'", (a, b))}
        treffer = regeln.namenstreffer(x["namensschluessel"], y["namensschluessel"])
        if (not (treffer or "linkedin" in gruende) or self._ist_betreiber(a) or self._ist_betreiber(b)
                or self._einmal_verworfen(a, b)):
            return None
        signatur = [z[0] for z in db.execute("SELECT vb.nachricht_id FROM vorschlag_belege vb JOIN vorschlaege v ON v.id = vb.vorschlag_id"
                                             " WHERE v.person_a = ? AND v.person_b = ? AND v.grund = 'signatur' ORDER BY 1 LIMIT 1", (a, b))]
        if treffer and signatur:  # die Signatur der einen nennt die Nummer der anderen
            return "nennt", signatur
        for von, an in ((a, b), (b, a)):  # eine nennt Mailadresse oder LinkedIn-Profil der anderen in einer eigenen Nachricht
            for k in db.execute("SELECT art, wert FROM kennungen WHERE person_id = ? AND art IN ('mail', 'linkedin') AND stand IN " + _WIRKSAM
                                + " ORDER BY id", (an,)).fetchall():
                such = k["wert"] if k["art"] == "mail" else "linkedin.com/in/" + k["wert"]
                for n in db.execute("SELECT n.id, n.text FROM nachrichten n JOIN kennungen kn ON kn.id = n.absender_id WHERE kn.person_id = ?"
                                    " AND kn.stand IN " + _WIRKSAM + " AND n.richtung = 'eingehend' AND instr(lower(n.text), lower(?)) > 0"
                                    " ORDER BY n.id", (von, such)):
                    if regeln.nennt_kennung(regeln.eigener_text(n["text"]), k["art"], k["wert"]):
                        return "nennt", [n["id"]]
        if treffer != "genau":
            return None
        adressen = [[z[0] for z in db.execute("SELECT wert FROM kennungen WHERE person_id = ? AND art = 'mail' AND stand IN " + _WIRKSAM, (p,))]
                    for p in (a, b)]
        for m1 in adressen[0]:
            for m2 in adressen[1]:
                if regeln.adresse_grundform(m1) == regeln.adresse_grundform(m2):
                    return "zusatzadresse", self._erste_nachrichten(a, b)
        # Gleiche Firmenadresse mit dem Namen darin ist kein harter Beleg mehr (#467): Vater und Sohn gleichen Namens im selben
        # Betrieb sehen genauso aus. Das Paar bleibt ein Vorschlag, den Claude beurteilt.
        return None

    def _einmal_verworfen(self, a: int, b: int) -> bool:
        """Hat der Betreiber je ein Paar verworfen oder getrennt (oder Claude es als verschieden zur Seite gelegt), das zwischen a (samt der Personen, die in a aufgegangen sind) und b
        (ebenso) liegt? Dann führt der Dienst die beiden nie zusammen, auch wenn das Paar a, b selbst noch offen ist."""
        gruppe = ("WITH RECURSIVE g(id) AS (SELECT ? UNION SELECT p.id FROM personen p JOIN g ON p.aufgegangen_in = g.id) SELECT id FROM g")
        x, y = ([z[0] for z in self.db.execute(gruppe, (n,))] for n in (a, b))
        return bool(self.db.execute(
            "SELECT 1 FROM vorschlaege WHERE stand IN ('verworfen', 'verschieden') AND ((person_a IN ({0}) AND person_b IN ({1})) OR (person_a IN ({1})"
            " AND person_b IN ({0})))".format(",".join("?" * len(x)), ",".join("?" * len(y))), (*x, *y, *x, *y)).fetchone())

    def _ist_betreiber(self, person_id: int) -> bool:
        """Trägt die Person eine eigene Kennung oder eine Zusatzadresse (`…+etwas@`) einer eigenen Adresse? Dann ist sie der
        Betreiber (#368) und wird nie zusammengeführt."""
        if self.db.execute("SELECT 1 FROM kennungen WHERE person_id = ? AND eigen = 1", (person_id,)).fetchone():
            return True
        return any(self._eigene_grundform("mail", w) is not None
                   for (w,) in self.db.execute("SELECT wert FROM kennungen WHERE person_id = ? AND art = 'mail'", (person_id,)))

    def _erste_nachrichten(self, *personen: int) -> list[int]:
        """Je Person die erste eigene Nachricht, als Beleg einer Zusammenführung nach der Adresse."""
        return [n for p in personen if (n := self.db.execute("SELECT MIN(n.id) FROM nachrichten n JOIN kennungen kn ON kn.id = n.absender_id"
                                                              " WHERE kn.person_id = ?", (p,)).fetchone()[0]) is not None]

    def _akten_uebernehmen(self, ziel_id: int, quelle_id: int, jetzt: str) -> dict:
        """Die Akte der aufgehenden Person wandert mit (#315, ADR 0005), samt Belegen und früheren Fassungen; gelöscht wird nichts.
        Hat nur die Quelle eine, wird ihre geltende Akte die des Ziels. Haben beide eine, bleibt die des Ziels gültig; die der Quelle
        wird als frühere Fassung angehängt, und die geltende Akte ist zum Neuschreiben vorgemerkt (der Eingangslauf erledigt es).
        Ausnahme (#397): Ist die Akte des Ziels von Claude und die der Quelle vom Betreiber, geht die des Betreibers vor; sie bleibt
        geltend, die von Claude wird frühere Fassung.
        Antwort für das Abbild: was zum Zurücknehmen nötig ist."""
        if not self._akten_neu:
            return {}
        db = self.db
        zeilen = db.execute("SELECT id, stand, fassung FROM akten WHERE person_id = ? ORDER BY fassung", (quelle_id,)).fetchall()
        if not zeilen:
            return {}
        ziel_gilt = db.execute("SELECT id, fassung, wer FROM akten WHERE person_id = ? AND stand = 'gilt'", (ziel_id,)).fetchone()
        basis = db.execute("SELECT COALESCE(MAX(fassung), 0) FROM akten WHERE person_id = ?", (ziel_id,)).fetchone()[0]
        abbild: dict = {"verschoben": [[z["id"], z["stand"], z["fassung"]] for z in zeilen],
                        "vorschlag_seit": db.execute("SELECT COALESCE(MAX(id), 0) FROM akte_vorschlaege").fetchone()[0]}
        if (ziel_gilt and ziel_gilt["wer"] == "claude"
                and db.execute("SELECT 1 FROM akten WHERE person_id = ? AND stand = 'gilt' AND wer = 'ich'", (quelle_id,)).fetchone()):
            db.execute("UPDATE akten SET stand = 'ersetzt' WHERE id = ?", (ziel_gilt["id"],))
            abbild["ziel_ersetzt"], ziel_gilt = ziel_gilt["id"], None
        for i, z in enumerate(zeilen, 1):
            db.execute("UPDATE akten SET person_id = ?, fassung = ?, stand = ? WHERE id = ?",
                       (ziel_id, basis + i, "ersetzt" if ziel_gilt else z["stand"], z["id"]))
        if ziel_gilt:  # die Akte des Ziels bleibt die geltende und hat die höchste Fassung
            neu = basis + len(zeilen) + 1
            db.execute("UPDATE akten SET fassung = ? WHERE id = ?", (neu, ziel_gilt["id"]))
            if ziel_gilt["wer"] == "claude":  # die Fassung des Betreibers schreibt Claude nie neu (#336)
                db.execute("INSERT OR REPLACE INTO akten_neuschreiben (akte_id, grund, am) VALUES (?, 'zusammenfuehrung', ?)", (ziel_gilt["id"], jetzt))
            abbild["ziel_gilt"] = [ziel_gilt["id"], ziel_gilt["fassung"], neu]
        return abbild

    def _akten_samt_ablehnung(self, akten: dict) -> list:
        """Beim Trennen: die mitgewanderten Fassungen [Nummer, Stand, Fassung] samt denen, die an der bleibenden Person nur durch „Stimmt
        nicht“ an ihnen (und dessen „Rückgängig“) entstanden; die letzte davon gilt (#766). Fiel die Ablehnung dort auf einen Text der
        Bleibenden zurück, bleibt dieser bei ihr: Die abgelehnte Fassung gilt dann nicht mehr und trägt die Ablehnung selbst."""
        zeilen = akten["verschoben"]
        gilt = next((z for z in zeilen if z[1] == "gilt"), None)
        folge = self._akte_hin_und_her(gilt[0]) if gilt and "ziel_gilt" not in akten else []
        if not folge:
            return zeilen
        texte = {self.db.execute("SELECT text FROM akten WHERE id = ?", (z[0],)).fetchone()[0] for z in zeilen}
        eigene = [f for f in folge if f["text"] in texte]
        ergebnis = [[n, "ersetzt", fassung] for n, _, fassung in zeilen] + [[f["id"], "ersetzt", gilt[2] + i] for i, f in enumerate(eigene, 1)]
        if folge[-1] in eigene:
            ergebnis[-1][1] = "gilt"
        else:
            self.db.execute("UPDATE akte_vorschlaege SET akte_id = ? WHERE akte_id = ? AND stand = 'verworfen'", (gilt[0], folge[-1]["id"]))
        return ergebnis

    def akten_neuschreiben(self, fuer_claude: bool = False) -> list[dict]:
        """Geltende Akten, die neu zu schreiben sind (nach einer Zusammenführung): [{art, gegenstand, name, grund, seit}], nach Anlage der
        Vormerkung. Für Claude nur, was Claude sehen darf."""
        if not self._akten_neu:
            return []
        ergebnis = []
        for z in self.db.execute("SELECT a.*, n.grund AS grund, n.am AS seit FROM akten_neuschreiben n JOIN akten a ON a.id = n.akte_id"
                                 " WHERE a.stand = 'gilt'" + (self._AKTE_SICHTBAR if fuer_claude else "") + " ORDER BY n.am, a.id"):
            try:
                gegenstand, name = self._akte_gegenstand(z["art"], z["person_id"] if z["art"] == "person" else z["vorgang_id"], fuer_claude)
            except Fehler:
                continue
            ergebnis.append({"art": z["art"], "gegenstand": gegenstand, "name": name, "grund": z["grund"], "seit": z["seit"]})
        return ergebnis

    def _woher_zusammenfuehren(self, ziel_id: int, quelle_id: int, wer: str) -> list:
        """Der Woher-Text der Quelle wandert mit: Hat das Ziel keinen, gilt er dort weiter. Sonst gilt der des Ziels, außer
        es ist ein Text von Claude und die Quelle hat einen vom Betreiber (der geht vor). Der andere bleibt als `ersetzt`
        im Verlauf des Ziels. Nichts wird gelöscht. Antwort für das Abbild: [Nummer, alte Person, alter Stand, neuer Stand]."""
        db = self.db
        q = db.execute("SELECT id, wer FROM einordnungen WHERE art = 'woher' AND person_id = ? AND stand = 'gilt' ORDER BY id DESC LIMIT 1",
                       (quelle_id,)).fetchone()
        if not q:
            return []
        z = db.execute("SELECT id, wer FROM einordnungen WHERE art = 'woher' AND person_id = ? AND stand = 'gilt' ORDER BY id DESC LIMIT 1",
                       (ziel_id,)).fetchone()
        abbild = []
        if z and z["wer"] == "claude" and q["wer"] == "ich":
            db.execute("UPDATE einordnungen SET stand = 'ersetzt' WHERE id = ?", (z["id"],))
            abbild.append([z["id"], ziel_id, "gilt", "ersetzt"])
            neu_stand = "gilt"
        else:
            neu_stand = "ersetzt" if z else "gilt"
        db.execute("UPDATE einordnungen SET person_id = ?, stand = ? WHERE id = ?", (ziel_id, neu_stand, q["id"]))
        abbild.append([q["id"], quelle_id, "gilt", neu_stand])
        if z:
            alt, neu = (z["id"], q["id"]) if neu_stand == "gilt" else (q["id"], z["id"])
            self._vermerken(wer, "einordnung", alt, "ersetzt", durch=neu)
        return abbild

    def personen_zusammenfuehren(self, ziel_id: int, quelle_id: int, wer: str = "ich") -> dict:
        """Zwei Personen werden eine: `ziel` bleibt, `quelle` geht darin auf. Antwort: {person, zusammenfuehrung}; mit
        der Nummer der Zusammenführung lässt sie sich vollständig zurücknehmen."""
        self._nur_ich(wer)
        with self._schreiben():
            ziel, quelle = self._person_zeile(ziel_id), self._person_zeile(quelle_id)
            if ziel["id"] == quelle["id"]:
                raise Fehler("person_dieselbe")
            nummer = self._zusammenfuehren(ziel, quelle, wer)
        return {"person": self.person(ziel["id"]), "zusammenfuehrung": nummer}

    def _getrennt(self, person_1: int, person_2: int, wer: str) -> None:
        """Hält fest, dass der Betreiber zwei Personen getrennt hat: Das Paar gilt als verworfen."""
        a, b = sorted((person_1, person_2))
        jetzt = _jetzt()
        self.db.execute("UPDATE vorschlaege SET stand = 'verworfen', entschieden_am = ? WHERE person_a = ? AND person_b = ?"
                        " AND stand != 'verworfen'", (jetzt, a, b))
        self.db.execute("INSERT OR IGNORE INTO vorschlaege (id, person_a, person_b, grund, stand, wer, am, entschieden_am)"
                        " VALUES (?, ?, ?, 'getrennt', 'verworfen', ?, ?, ?)", (self._nummer_neu("vorschlaege"), a, b, wer, jetzt, jetzt))

    def nachpruefung_oeffnen(self, anzahl: int) -> int:
        """Nachprüfung der Zusammenführungen nach der Regel „firma“ (#467): Nimmt bis zu `anzahl` davon zurück (neueste zuerst) und macht
        das Paar wieder zu einem offenen Vorschlag ohne Urteil; das Abwägen im Eingangslauf legt es Claude vor. Es wird erst weiter geöffnet,
        wenn alle schon geöffneten Paare ein Urteil haben. Ist die Zusammenführung nicht mehr rücknehmbar (später ist noch jemand in der
        Person aufgegangen), bleibt sie bestehen: `nicht_pruefbar`. Antwort: Anzahl der geöffneten Paare."""
        if not self._nachpruefung or self._nachpruefung_wartet():
            return 0
        geoeffnet = 0
        for nummer, a, b in [tuple(z) for z in self.db.execute(
                "SELECT zusammenfuehrung_id, person_a, person_b FROM zusammenfuehrung_nachpruefung WHERE stand = 'offen' ORDER BY 1 DESC LIMIT ?",
                (anzahl,))]:
            try:
                self._zuruecknehmen(nummer, "dienst")
            except Fehler:
                self.db.execute("UPDATE zusammenfuehrung_nachpruefung SET stand = 'nicht_pruefbar' WHERE zusammenfuehrung_id = ?", (nummer,))
                continue
            with self._schreiben() as db:  # das Paar ist nicht „getrennt“, sondern wieder offen
                db.execute("DELETE FROM vorschlaege WHERE person_a = ? AND person_b = ? AND grund = 'getrennt'", (a, b))
                db.execute("UPDATE vorschlaege SET stand = 'offen', urteil = '', urteil_text = '', entschieden_am = ''"
                           " WHERE person_a = ? AND person_b = ?", (a, b))
                if not db.execute("SELECT 1 FROM vorschlaege WHERE person_a = ? AND person_b = ?", (a, b)).fetchone():
                    self._vorschlag(a, b, "gleicher_name")
                db.execute("UPDATE zusammenfuehrung_nachpruefung SET stand = 'geoeffnet' WHERE zusammenfuehrung_id = ?", (nummer,))
            geoeffnet += 1
        return geoeffnet

    def _nachpruefung_wartet(self) -> bool:
        """Gibt es ein geöffnetes Paar der Nachprüfung, das noch kein Urteil hat (und noch offen ist)?"""
        return bool(self.db.execute(
            "SELECT 1 FROM zusammenfuehrung_nachpruefung n JOIN vorschlaege v ON v.person_a = n.person_a AND v.person_b = n.person_b"
            " WHERE n.stand = 'geoeffnet' AND v.stand = 'offen' AND v.urteil = '' LIMIT 1").fetchone())

    def nachpruefung_zahlen(self) -> dict:
        """Nur Zahlen (#467): noch zu prüfen, nicht prüfbar, und von den geöffneten Paaren: dieselbe (wieder zusammengeführt), verschieden,
        Zweifel, ohne Urteil, anders entschieden (etwa vom Betreiber)."""
        z = {"offen": 0, "nicht_pruefbar": 0, "dieselbe": 0, "verschieden": 0, "zweifel": 0, "ohne_urteil": 0, "anders": 0}
        if not self._nachpruefung:
            return z
        for stand, a, b in [tuple(r) for r in self.db.execute("SELECT stand, person_a, person_b FROM zusammenfuehrung_nachpruefung")]:
            if stand != "geoeffnet":
                z[stand] += 1
                continue
            staende = {(r[0], r[1]) for r in self.db.execute("SELECT stand, urteil FROM vorschlaege WHERE person_a = ? AND person_b = ?", (a, b))}
            z["dieselbe" if any(s == "angenommen" for s, _ in staende) else "verschieden" if any(s == "verschieden" for s, _ in staende)
              else "zweifel" if ("offen", "zweifel") in staende else "ohne_urteil" if ("offen", "") in staende else "anders"] += 1
        return z

    def _akte_ohne_fremden_text(self, akte_id: int, fremde: list) -> None:
        """Beim Trennen, wenn beide eine Akte hatten: Fiel „Stimmt nicht“ an der Akte der Bleibenden auf einen Text der anderen Person zurück
        (`fremde`: deren Fassungen), gilt dieser bei ihr nicht weiter; die Ablehnung bleibt an der abgelehnten Fassung (#766)."""
        folge = self._akte_hin_und_her(akte_id)
        if not folge or folge[-1]["stand"] != "gilt":
            return
        letzte, db = folge[-1], self.db
        eigene = {t for i, t in db.execute("SELECT id, text FROM akten WHERE person_id = ?", (letzte["person_id"],)) if i not in {f["id"] for f in folge}}
        if letzte["text"] not in eigene and any(
                db.execute("SELECT text FROM akten WHERE id = ?", (z[0],)).fetchone()[0] == letzte["text"] for z in fremde):
            db.execute("UPDATE akten SET stand = 'ersetzt' WHERE id = ?", (letzte["id"],))
            db.execute("UPDATE akte_vorschlaege SET akte_id = ? WHERE akte_id = ? AND stand = 'verworfen'", (akte_id, letzte["id"]))

    def zusammenfuehrung_zuruecknehmen(self, zusammenfuehrung_id: int, wer: str = "ich") -> dict:
        """Nimmt eine Zusammenführung vollständig zurück (nur der Betreiber, siehe `_zuruecknehmen`)."""
        self._nur_ich(wer)
        return self._zuruecknehmen(zusammenfuehrung_id, wer)

    def _zuruecknehmen(self, zusammenfuehrung_id: int, wer: str) -> dict:
        """Nimmt eine Zusammenführung vollständig zurück: Beide Personen stehen wieder da wie vorher, die Kennungen mit
        ihrem alten Stand. Was der Betreiber seither an der bleibenden Person geändert hat, bleibt bei ihr.
        Mehrere Zusammenführungen werden in umgekehrter Reihenfolge zurückgenommen. Antwort: {ziel, quelle}. `wer` ist der
        Betreiber oder, bei der Nachprüfung (#467), der Dienst."""
        with self._schreiben() as db:
            m = self._eins("SELECT * FROM zusammenfuehrungen WHERE id = ?", self._nummer(zusammenfuehrung_id))
            if m["zurueckgenommen_am"]:
                raise Fehler("zusammenfuehrung_zurueck")
            ziel = self._eins("SELECT * FROM personen WHERE id = ?", m["ziel_id"])
            # Erst die jüngere: wenn das Ziel selbst in einer anderen Person aufgegangen ist, oder wenn danach noch eine
            # weitere Person in ihm aufgegangen ist (sonst stimmte, was das Abbild über „vorher“ weiß, nicht mehr).
            if ziel["aufgegangen_in"] is not None or db.execute(
                    "SELECT 1 FROM zusammenfuehrungen WHERE ziel_id = ? AND id > ? AND zurueckgenommen_am = ''", (ziel["id"], m["id"])).fetchone():
                raise Fehler("zusammenfuehrung_reihenfolge")
            abbild, jetzt = json.loads(m["abbild"]), _jetzt()
            for kennung_id, stand in abbild["kennungen"]:  # nur, was noch beim Ziel liegt (eine Kennung kann inzwischen gelöst sein)
                db.execute("UPDATE kennungen SET person_id = ?, stand = ? WHERE id = ? AND person_id = ?",
                           (m["quelle_id"], stand, kennung_id, ziel["id"]))
            db.execute("UPDATE personen SET aufgegangen_in = NULL WHERE id = ?", (m["quelle_id"],))
            felder = regeln.trennen(self._zustand(ziel), abbild["vorher"], abbild["nachher"], bool(m["kennzeichen_fest"]))
            db.execute("UPDATE personen SET notiz = ?, nicht_fuer_claude = ?, geaendert = ? WHERE id = ?",
                       (felder["notiz"], felder["nicht_fuer_claude"], jetzt, ziel["id"]))
            db.executemany("DELETE FROM merkmale WHERE person_id = ? AND merkmal = ?",
                           [(ziel["id"], merkmal) for merkmal in self._merkmale(ziel["id"]) if merkmal not in felder["merkmale"]])
            if m["kennzeichen_fest"] and felder["nicht_fuer_claude"]:
                # Der Betreiber hat „Nicht für Claude“ gesetzt, als beide eine Person waren: Es gilt für beide weiter.
                db.execute("UPDATE personen SET nicht_fuer_claude = 1 WHERE id = ?", (m["quelle_id"],))
            for nummer, person, stand, neu in abbild.get("woher", []):  # Woher-Texte zurück, wenn seither nichts an ihnen geändert wurde
                db.execute("UPDATE einordnungen SET person_id = ?, stand = ? WHERE id = ? AND stand = ? AND person_id = ?",
                           (person, stand, nummer, neu, ziel["id"]))
            for hinweis in abbild.get("hinweise", []):
                db.execute("UPDATE person_hinweise SET person_id = ? WHERE id = ? AND person_id = ?", (m["quelle_id"], hinweis, ziel["id"]))
            akten = abbild.get("akten", {})  # Akten zurück: die der aufgehenden Person samt Fassungen, die des Ziels in seine alte Nummer
            if "verschoben" in akten:
                akten["verschoben"] = self._akten_samt_ablehnung(akten)
            for akte_id, stand, fassung in akten.get("verschoben", []):
                db.execute("UPDATE akten SET person_id = ?, fassung = ?, stand = ? WHERE id = ?", (m["quelle_id"], fassung, stand, akte_id))
            if "vorschlag_seit" in akten:  # seither Vorgeschlagenes kann aus Nachrichten der Bleibenden stammen und wandert nicht mit (#397)
                db.executemany("DELETE FROM akte_vorschlaege WHERE akte_id = ? AND stand = 'offen' AND id > ?",
                               [(z[0], akten["vorschlag_seit"]) for z in akten["verschoben"]])
            if "ziel_gilt" in akten:
                akte_id, alt, neu = akten["ziel_gilt"]
                db.execute("UPDATE akten SET fassung = ? WHERE id = ? AND stand = 'gilt' AND fassung = ?", (alt, akte_id, neu))
                db.execute("DELETE FROM akten_neuschreiben WHERE akte_id = ?", (akte_id,))
                self._akte_ohne_fremden_text(akte_id, akten["verschoben"])
            if "ziel_ersetzt" in akten:  # gilt wieder, außer bei der Bleibenden ist seither eine neue Fassung entstanden (#397)
                db.execute("UPDATE akten SET stand = 'gilt' WHERE id = ? AND stand = 'ersetzt' AND NOT EXISTS"
                           " (SELECT 1 FROM akten WHERE person_id = ? AND stand = 'gilt')", (akten["ziel_ersetzt"], ziel["id"]))
            for kopie, stand in abbild.get("vorschlaege", []):  # Kopien am Ziel, über die seither nicht entschieden wurde
                # Nur am Ziel: Die Nummer einer Kopie, die mit ihrer Person ging, kann ein fremder Vorschlag tragen (#368).
                db.execute("DELETE FROM vorschlaege WHERE id = ? AND stand = ? AND ? IN (person_a, person_b)", (kopie, stand, ziel["id"]))
            # Das Abbild wird nicht mehr gebraucht; es enthielte sonst weiter Notizen und Merkmale.
            db.execute("UPDATE zusammenfuehrungen SET zurueckgenommen_am = ?, abbild = '{}' WHERE id = ?", (jetzt, m["id"]))
            self._getrennt(ziel["id"], m["quelle_id"], wer)
            self._vermerken(wer, "person", ziel["id"], "getrennt", mit=m["quelle_id"], zusammenfuehrung=m["id"])
            self._vermerken(wer, "person", m["quelle_id"], "getrennt", mit=ziel["id"], zusammenfuehrung=m["id"])
        return {"ziel": self.person(ziel["id"]), "quelle": self.person(m["quelle_id"])}

    def kennung_zuordnen(self, person_id: int, angabe: dict, wer: str = "ich") -> dict:
        """Der Betreiber legt fest, dass eine Adresse, Nummer oder ein Profil zu dieser Person gehört (Stand:
        bestätigt). Gehört sie einer Person, die nur von selbst entstanden ist, geht diese in der genannten auf (das lässt
        sich zurücknehmen). Gehört sie einer Person, an der schon etwas festgelegt ist, wird abgelehnt: Dann sind die beiden
        ausdrücklich zusammenzuführen."""
        self._nur_ich(wer)
        with self._schreiben() as db:
            nummer = self._person_zeile(person_id)["id"]
            kennung = self._kennung(_nur(angabe, {"art", "wert", "name"}))
            if kennung["eigen"]:
                raise Fehler("kennung_eigen")
            if kennung["person_id"] is not None and kennung["person_id"] != nummer:
                self._uebernehmen(nummer, kennung["person_id"], wer)
            elif kennung["person_id"] != nummer or kennung["stand"] != "bestaetigt":
                self._kennung_geben(nummer, kennung)
                db.execute("UPDATE personen SET geaendert = ? WHERE id = ?", (_jetzt(), nummer))
                self._vermerken(wer, "person", nummer, "kennung_zugeordnet", kennung={"art": kennung["art"], "wert": kennung["wert"]})
                self._vorschlaege_suchen(nummer)
        return self.person(nummer)

    def _kennung_abtrennen(self, person, kennung, wer: str, suchen: bool = True) -> int | None:
        """Nimmt `kennung` aus `person` heraus (innerhalb einer Änderung). Kommt sie in persönlichen Unterhaltungen oder Gruppen vor,
        wird sie wieder ein eigener Kontakt, und das Paar gilt als getrennt. `suchen` sucht gleich Vorschläge für den neuen Kontakt.
        Der Vermerk im Verlauf hält den alten Stand und den neuen Kontakt fest, für „Rückgängig“ (#415). Antwort: Nummer der neuen Person oder None."""
        db, nummer, art, wert, neu = self.db, person["id"], kennung["art"], kennung["wert"], None
        db.execute("UPDATE kennungen SET person_id = NULL, stand = '' WHERE id = ?", (kennung["id"],))
        db.execute("UPDATE personen SET geaendert = ? WHERE id = ?", (_jetzt(), nummer))
        for z in db.execute("SELECT DISTINCT u.art FROM beteiligte b JOIN unterhaltungen u ON u.id = b.unterhaltung_id"
                            " WHERE b.kennung_id = ? AND u.anzahl > 0 AND u.art IN ('direkt', 'gruppe')", (kennung["id"],)).fetchall():
            if regeln.person_entsteht(z["art"], art, wert, False, "", False):
                neu = self._person_entsteht(db.execute("SELECT * FROM kennungen WHERE id = ?", (kennung["id"],)).fetchone())
                if person["nicht_fuer_claude"]:  # im Zweifel verborgen: Das Kennzeichen geht mit
                    db.execute("UPDATE personen SET nicht_fuer_claude = 1 WHERE id = ?", (neu,))
                self._getrennt(nummer, neu, wer)
                if suchen:
                    self._vorschlaege_suchen(neu)
                break
        self._vermerken(wer, "person", nummer, "kennung_geloest", kennung={"art": art, "wert": wert}, stand=kennung["stand"], neu=neu)
        return neu

    def kennung_loesen(self, person_id: int, angabe: dict, wer: str = "ich") -> dict:
        """Nimmt eine Kennung wieder aus einer Person heraus. Kommt sie in Unterhaltungen vor, wird sie wieder ein
        eigener Kontakt; dass die beiden dieselbe Person seien, gilt dann als verworfen. Antwort: {person, neu}."""
        self._nur_ich(wer)
        angabe = _nur(angabe, {"art", "wert"})
        art, wert = regeln.kennung_lesen(angabe.get("art"), angabe.get("wert"), self.landesvorwahl)
        with self._schreiben() as db:
            nummer = self._person_zeile(person_id)["id"]
            person = self._person_zeile(nummer)
            kennung = self._eins("SELECT * FROM kennungen WHERE art = ? AND wert = ? AND person_id = ?", art, wert, nummer)
            # Auch eine Kennung, die mit einer Zusammenführung kam (#415): Deren Zurücknehmen verschiebt nur, was noch beim Ziel liegt.
            neu = self._kennung_abtrennen(person, kennung, wer)
        return {"person": self.person(nummer), "neu": self.person(neu) if neu is not None else None}

    # Was an einem neuen Kontakt nach dem Abtrennen oder Aufnehmen (#770) nicht geschehen sein darf, damit „Rückgängig“ ihn ohne Verlust löscht.
    _UNBERUEHRT = ("SELECT 1 FROM personen p WHERE p.id = :neu AND (p.aufgegangen_in IS NOT NULL OR p.notiz != ''"
                   " OR EXISTS (SELECT 1 FROM personen a WHERE a.aufgegangen_in = p.id)"
                   " OR (SELECT COUNT(*) FROM kennungen WHERE person_id = p.id) != 1"
                   " OR EXISTS (SELECT 1 FROM zusammenfuehrungen WHERE :neu IN (ziel_id, quelle_id))"
                   + "".join(f" OR EXISTS (SELECT 1 FROM {t} WHERE person_id = p.id)" for t in ("merkmale", "einordnungen", "akten", "person_hinweise", "extrakte",
                                                                                               "nachschlagen", "veranstaltung_abgelehnt", "linkedin_abgelehnt"))
                   # Firmen: Was der Dienst selbst zugeordnet hat, zählt nicht; was der Betreiber tat und noch gilt, schon.
                   + " OR EXISTS (SELECT 1 FROM firma_personen f WHERE f.person_id = p.id AND NOT EXISTS (SELECT 1 FROM firma_aenderungen fa"
                   " WHERE fa.firma_id = f.firma_id AND fa.art = 'zugeordnet' AND fa.wer = 'dienst' AND json_extract(fa.nachher, '$.person') = p.id))"
                   " OR EXISTS (SELECT 1 FROM firma_aenderungen fa WHERE fa.wer != 'dienst' AND fa.zurueck_am = '' AND fa.am >= p.erstellt"
                   " AND p.id IN (json_extract(fa.vorher, '$.person'), json_extract(fa.nachher, '$.person')))"
                   + " OR EXISTS (SELECT 1 FROM stilprofile WHERE person_id = p.id AND coalesce(aenderung, '') != '')"
                   + " OR EXISTS (SELECT 1 FROM verlauf WHERE gegenstand = 'person' AND art NOT IN ('entstanden', 'aufgenommen')"
                   " AND (gegenstand_id = p.id OR json_extract(angaben, '$.mit') = p.id)))")

    def kennung_loesen_zuruecknehmen(self, person_id: int, angabe: dict, wer: str = "ich") -> dict:
        """„Rückgängig“ nach dem Abtrennen (#415): Die Kennung kommt mit ihrem alten Stand zur Person zurück, der dabei entstandene
        Kontakt verschwindet samt Verlauf und Vorschlägen. Nur solange seither nichts an ihm oder an der Kennung geschah, sonst
        `abtrennung_zurueck`. Antwort: die Person."""
        self._nur_ich(wer)
        angabe = _nur(angabe, {"art", "wert"})
        art, wert = regeln.kennung_lesen(angabe.get("art"), angabe.get("wert"), self.landesvorwahl)
        with self._schreiben() as db:
            nummer = self._person_zeile(person_id)["id"]
            vermerk = db.execute("SELECT id, angaben FROM verlauf WHERE gegenstand = 'person' AND gegenstand_id = ? AND art = 'kennung_geloest'"
                                 " AND json_extract(angaben, '$.kennung.art') = ? AND json_extract(angaben, '$.kennung.wert') = ?"
                                 " ORDER BY am DESC, id DESC LIMIT 1", (nummer, art, wert)).fetchone()
            angaben = json.loads(vermerk["angaben"]) if vermerk else {}
            kennung = db.execute("SELECT * FROM kennungen WHERE art = ? AND wert = ?", (art, wert)).fetchone()
            neu = angaben.get("neu")
            spaeter = vermerk and db.execute(  # seither an anderer Stelle zugeordnet oder gelöst: dieser Vermerk gilt nicht mehr
                "SELECT 1 FROM verlauf WHERE id > ? AND json_extract(angaben, '$.kennung.art') = ? AND json_extract(angaben, '$.kennung.wert') = ?"
                " LIMIT 1", (vermerk["id"], art, wert)).fetchone()
            if "stand" not in angaben or spaeter or kennung is None or kennung["person_id"] != neu or (neu is None and kennung["stand"] != "") \
                    or (neu is not None and db.execute(self._UNBERUEHRT, {"neu": neu}).fetchone()):
                raise Fehler("abtrennung_zurueck")
            db.execute("UPDATE kennungen SET person_id = ?, stand = ? WHERE id = ?", (nummer, angaben["stand"], kennung["id"]))
            if neu is not None:
                self._person_spurlos(neu)
            db.execute("DELETE FROM verlauf WHERE id = ?", (vermerk["id"],))
            db.execute("UPDATE personen SET geaendert = ? WHERE id = ?", (_jetzt(), nummer))
        return self.person(nummer)

    # ---- Firmen (#653, Konzept #639) ------------------------------------------------------------------------------------
    # Eine Stelle für Web-Schnittstelle und Konnektor. Jede Handlung steht im Protokoll `firma_aenderungen` und lässt sich genau einmal
    # vollständig zurücknehmen, die jüngste offene Handlung einer Firma zuerst. Anlegen darf auch Claude (Teil 4 von #639), alles andere nur der Betreiber.

    @staticmethod
    def _firma_domain(wert) -> str:
        """Eine Firmenadresse in einheitlicher Schreibweise (klein, ohne „@“ und Leerraum); kein Mailanbieter, der sagt nichts über die Firma."""
        text = regeln.text_lesen(wert, 253, "firma_adresse", pflicht=True).lower().lstrip("@")
        if not _DOMAIN.fullmatch(text) or text in regeln.FREEMAIL:
            raise Fehler("firma_adresse")
        return text

    def _firma_zeile(self, firma_id) -> sqlite3.Row:
        """Die Firma; ist sie in einer anderen aufgegangen (#741), die bleibende: alte Links und Verweise führen dorthin."""
        z = self._eins("SELECT * FROM firmen WHERE id = ?", self._nummer(firma_id))
        while self._firma_aufgehen and z["aufgegangen_in"] is not None:
            z = self._eins("SELECT * FROM firmen WHERE id = ?", z["aufgegangen_in"])
        return z

    def _firma_familie(self, firma: int) -> list[int]:
        """Die Firma und alle, die in ihr aufgegangen sind (#741)."""
        if not self._firma_aufgehen:
            return [firma]
        return [z[0] for z in self.db.execute("WITH RECURSIVE alle(id) AS (SELECT ? UNION SELECT f.id FROM firmen f JOIN alle ON f.aufgegangen_in = alle.id)"
                                              " SELECT id FROM alle", (firma,))]

    def _firma_vermerk(self, firma_id: int, art: str, vorher, nachher, wer: str) -> int:
        return self.db.execute("INSERT INTO firma_aenderungen (id, firma_id, art, vorher, nachher, wer, am) VALUES (?, ?, ?, ?, ?, ?, ?)",
                               (self._nummer_neu("firma_aenderungen"), firma_id, art, json.dumps(vorher, ensure_ascii=False), json.dumps(nachher, ensure_ascii=False), wer, _jetzt())).lastrowid

    def _firma_protokoll_ohne(self, personen: set[int]) -> None:
        """Nimmt die Nummern gleich gelöschter Personen aus dem Protokoll (#773), denn es gibt sie nicht mehr: einzeln steht dann nichts
        (null) und keine Rolle (freier Text über sie), aus den Listen [Person, Rolle] fällt die Zeile weg."""
        def ohne(stand: dict | None) -> dict | None:
            if not stand:
                return stand
            neu = {k: [z for z in w if z[0] not in personen] if k in ("personen", "zeilen") else w for k, w in stand.items()}
            if stand.get("person") in personen:
                neu["person"] = None
            if "rolle" in neu and (neu["person"] is None or neu.get("zeilen") != stand.get("zeilen")):
                neu["rolle"] = ""
            return neu

        for a in self.db.execute("SELECT id, vorher, nachher FROM firma_aenderungen").fetchall():
            alt = [json.loads(a["vorher"]), json.loads(a["nachher"])]
            neu = [ohne(stand) for stand in alt]
            if neu != alt:
                self.db.execute("UPDATE firma_aenderungen SET vorher = ?, nachher = ? WHERE id = ?",
                                (*(json.dumps(stand, ensure_ascii=False) for stand in neu), a["id"]))

    def _firma_person_noch(self, person: int | None, am: str) -> bool:
        """Gibt es die Person aus dem Protokoll noch? Wer erst nach der Handlung (`am`) entstand, trägt nur ihre Nummer (#773)."""
        return bool(self.db.execute("SELECT 1 FROM personen WHERE id = ? AND erstellt <= ?", (person, am)).fetchone())

    def _firma_adressen_schreiben(self, firma_id: int, domains: list[str]) -> None:
        self.db.execute("DELETE FROM firma_adressen WHERE firma_id = ?", (firma_id,))
        for domain in domains:
            if self.db.execute("SELECT 1 FROM firma_adressen WHERE domain = ?", (domain,)).fetchone():
                raise Fehler("firma_adresse_vergeben")
            self.db.execute("INSERT INTO firma_adressen (domain, firma_id) VALUES (?, ?)", (domain, firma_id))

    def _firma_domains_lesen(self, wert) -> list[str]:
        return sorted({self._firma_domain(d) for d in _liste(wert)})

    def _firma_person_pruefen(self, angabe) -> tuple[int, str]:
        angabe = _nur(angabe, {"person", "rolle"})
        return self._person_zeile(angabe.get("person"))["id"], regeln.text_lesen(angabe.get("rolle"), 120, "eingabe")

    def firma_anlegen(self, daten: dict, wer: str = "ich") -> dict:
        """Legt eine Firma an: {name, bezug, adressen[], personen[{person, rolle}]}. Antwort: {firma, aenderung}; mit der Nummer der Änderung
        lässt sich alles zusammen (samt Zuordnungen) zurücknehmen."""
        if wer not in ("ich", "claude"):
            raise Fehler("nur_ich")
        daten = _nur(daten, {"name", "bezug", "adressen", "personen"})
        name = regeln.text_lesen(daten.get("name"), 120, "firma_name", pflicht=True)
        bezug = daten.get("bezug", "sonstiges")
        if bezug not in FIRMA_BEZUEGE:
            raise Fehler("firma_bezug")
        domains = self._firma_domains_lesen(daten.get("adressen"))
        with self._schreiben():
            personen = [self._firma_person_pruefen(a) for a in _liste(daten.get("personen"))]
            if len({p for p, _ in personen}) != len(personen):
                raise Fehler("firma_person_schon")
            nummer, aenderung = self._firma_einfuegen(name, bezug, domains, personen, wer)
        return {"firma": self.firma(nummer), "aenderung": aenderung}

    def _firma_einfuegen(self, name: str, bezug: str, domains: list[str], personen: list[tuple[int, str]], wer: str) -> tuple[int, int]:
        """Legt die Firma innerhalb einer laufenden Änderung an: (Nummer der Firma, Nummer der Änderung „angelegt“)."""
        jetzt = _jetzt()
        nummer = self.db.execute("INSERT INTO firmen (name, bezug, wer, erstellt, geaendert) VALUES (?, ?, ?, ?, ?)", (name, bezug, wer, jetzt, jetzt)).lastrowid
        self._firma_adressen_schreiben(nummer, domains)
        self.db.executemany("INSERT INTO firma_personen (firma_id, person_id, rolle) VALUES (?, ?, ?)", [(nummer, p, r) for p, r in personen])
        return nummer, self._firma_vermerk(nummer, "angelegt", None, {"name": name, "bezug": bezug, "adressen": domains}, wer)

    def _firma_aendern(self, firma_id, art: str, vorher_nachher, wer: str) -> dict:
        """Gemeinsamer Rahmen der Handlungen: `vorher_nachher(zeile)` ändert und liefert (vorher, nachher) für das Protokoll."""
        self._nur_ich(wer)
        with self._schreiben() as db:
            zeile = self._firma_zeile(firma_id)
            vorher, nachher = vorher_nachher(zeile)
            db.execute("UPDATE firmen SET geaendert = ? WHERE id = ?", (_jetzt(), zeile["id"]))
            aenderung = self._firma_vermerk(zeile["id"], art, vorher, nachher, wer)
        return {"firma": self.firma(zeile["id"]), "aenderung": aenderung}

    def firma_umbenennen(self, firma_id: int, name, wer: str = "ich") -> dict:
        neu = regeln.text_lesen(name, 120, "firma_name", pflicht=True)

        def tun(z):
            self.db.execute("UPDATE firmen SET name = ? WHERE id = ?", (neu, z["id"]))
            return {"name": z["name"]}, {"name": neu}
        return self._firma_aendern(firma_id, "umbenannt", tun, wer)

    def firma_bezug_aendern(self, firma_id: int, bezug, wer: str = "ich") -> dict:
        if bezug not in FIRMA_BEZUEGE:
            raise Fehler("firma_bezug")

        def tun(z):
            self.db.execute("UPDATE firmen SET bezug = ? WHERE id = ?", (bezug, z["id"]))
            return {"bezug": z["bezug"]}, {"bezug": bezug}
        return self._firma_aendern(firma_id, "bezug", tun, wer)

    def firma_adressen_setzen(self, firma_id: int, adressen, wer: str = "ich") -> dict:
        """Setzt die Adressen (Domains) der Firma als Ganzes."""
        neu = self._firma_domains_lesen(adressen)

        def tun(z):
            alt = [d[0] for d in self.db.execute("SELECT domain FROM firma_adressen WHERE firma_id = ? ORDER BY domain", (z["id"],))]
            self._firma_adressen_schreiben(z["id"], neu)
            return {"adressen": alt}, {"adressen": neu}
        return self._firma_aendern(firma_id, "adressen", tun, wer)

    def firma_person_zuordnen(self, firma_id: int, person_id: int, rolle="", wer: str = "ich") -> dict:
        text = regeln.text_lesen(rolle, 120, "eingabe")

        def tun(z):
            person = self._person_zeile(person_id)["id"]
            if self.db.execute("SELECT 1 FROM firma_personen WHERE firma_id = ? AND person_id = ?", (z["id"], person)).fetchone():
                raise Fehler("firma_person_schon")
            self.db.execute("INSERT INTO firma_personen (firma_id, person_id, rolle) VALUES (?, ?, ?)", (z["id"], person, text))
            return None, {"person": person, "rolle": text}
        return self._firma_aendern(firma_id, "zugeordnet", tun, wer)

    def _firma_mitglied(self, firma: int, person_id) -> list[list]:
        """Die Zeilen eines Ansprechpartners, [Person, Rolle]: mehrere, wenn zusammengeführte Personen je eine haben (#741). Die erste
        (kleinste Nummer) zeigt `firma`."""
        person = self._firma_aktuell(self._nummer(person_id))
        zeilen = [list(m) for m in self.db.execute("SELECT person_id, rolle FROM firma_personen WHERE firma_id = ? ORDER BY person_id", (firma,)).fetchall()
                  if self._firma_aktuell(m[0]) == person]
        if not zeilen:
            raise Fehler("unbekannt")
        return zeilen

    def firma_person_loesen(self, firma_id: int, person_id: int, wer: str = "ich") -> dict:
        def tun(z):
            zeilen = self._firma_mitglied(z["id"], person_id)
            self.db.executemany("DELETE FROM firma_personen WHERE firma_id = ? AND person_id = ?", [(z["id"], person) for person, _ in zeilen])
            return {"person": self._firma_aktuell(zeilen[0][0]), "rolle": zeilen[0][1], "zeilen": zeilen}, None
        return self._firma_aendern(firma_id, "geloest", tun, wer)

    def firma_rolle_setzen(self, firma_id: int, person_id: int, rolle, wer: str = "ich") -> dict:
        text = regeln.text_lesen(rolle, 120, "eingabe")

        def tun(z):
            person, bisher = self._firma_mitglied(z["id"], person_id)[0]
            self.db.execute("UPDATE firma_personen SET rolle = ? WHERE firma_id = ? AND person_id = ?", (text, z["id"], person))
            return {"person": person, "rolle": bisher}, {"person": person, "rolle": text}
        return self._firma_aendern(firma_id, "rolle", tun, wer)

    def firmen_zusammenlegen(self, ziel: int, quelle: int, wer: str = "ich") -> dict:
        """Zwei Firmen werden eine (#741): `ziel` bleibt mit Name und Bezug (war der „sonstiges“, gilt der von `quelle`), `quelle` geht darin
        auf. Adressen und Ansprechpartner kommen zum Ziel, auch die, die Claude nicht sehen darf; ist jemand schon dabei, bleibt seine
        Rolle, eine leere wird gefüllt. Nichts wird gelöscht. Antwort: {firma, aenderung}."""
        def tun(z):
            q = self._firma_zeile(quelle)
            if q["id"] == z["id"]:
                raise Fehler("firma_dieselbe")
            db, ids = self.db, (z["id"], q["id"])
            adressen = [d[0] for d in db.execute("SELECT domain FROM firma_adressen WHERE firma_id = ? ORDER BY domain", (q["id"],))]
            db.execute("UPDATE firma_adressen SET firma_id = ? WHERE firma_id = ?", ids)
            vorher = {"bezug": z["bezug"], "personen": self._firma_personen_zusammenlegen(*ids)}
            if z["bezug"] == "sonstiges":
                db.execute("UPDATE firmen SET bezug = ? WHERE id = ?", (q["bezug"], z["id"]))
            lauf = self._firma_lauf_zusammenlegen(*ids)
            db.execute("UPDATE firmen SET aufgegangen_in = ? WHERE id = ?", ids)
            return vorher, {"quelle": q["id"], "adressen": adressen, "lauf": lauf}
        return self._firma_aendern(ziel, "zusammengelegt", tun, wer)

    def _firma_personen_zusammenlegen(self, ziel: int, quelle: int) -> list[list]:
        """Gibt dem Ziel die Ansprechpartner der Quelle dazu (deren eigene Zeilen bleiben stehen). Antwort: die des Ziels davor, [Person, Rolle]."""
        lesen = "SELECT person_id, rolle FROM firma_personen WHERE firma_id = ? ORDER BY person_id"
        vorher = [list(m) for m in self.db.execute(lesen, (ziel,))]
        dabei: dict[int, list] = {}
        for person, rolle in vorher:
            dabei.setdefault(self._firma_aktuell(person), [person, rolle])
        for person, rolle in self.db.execute(lesen, (quelle,)).fetchall():
            schon = dabei.setdefault(self._firma_aktuell(person), [person, rolle])
            if rolle and not schon[1]:
                self.db.execute("UPDATE firma_personen SET rolle = ? WHERE firma_id = ? AND person_id = ?", (rolle, ziel, schon[0]))
                schon[1] = rolle
            # Zusammengeführte Personen behalten je eine eigene Zeile, damit sie auch getrennt noch dabei sind; es zeigt sich die mit der
            # kleinsten Nummer, darum trägt eine kleinere die Rolle, die schon galt.
            self.db.execute("INSERT OR IGNORE INTO firma_personen (firma_id, person_id, rolle) VALUES (?, ?, ?)",
                            (ziel, person, schon[1] if person < schon[0] else rolle))
            schon[0] = min(schon[0], person)
        return vorher

    def _firma_lauf_zusammenlegen(self, ziel: int, quelle: int) -> dict:
        """„Was gerade läuft“: Hat nur die Quelle einen Stand, gilt er am Ziel weiter, bis Claude ihn für beide neu schreibt. Antwort für
        „Rückgängig“: der Stand des Ziels und der gewanderte der Quelle, je [Nummer, Zeitpunkt] (vor Stufe 77 wurden Nummern gelöschter Zeilen neu vergeben)."""
        gilt = {f: [list(z) for z in self.db.execute("SELECT id, am FROM einordnungen WHERE art = 'firma_lauf' AND wert = ? AND stand = 'gilt'", (str(f),))]
                for f in (ziel, quelle)}
        gewandert = [] if gilt[ziel] else gilt[quelle]
        self.db.executemany("UPDATE einordnungen SET wert = ? WHERE id = ?", [(str(ziel), nummer) for nummer, _ in gewandert])
        return {"ziel": gilt[ziel], "quelle": gewandert}

    def _firma_zusammenlegen_zurueck(self, ziel: int, aenderung: int, vorher: dict, nachher: dict) -> None:
        """Beide Firmen stehen wieder da wie vorher; nur innerhalb von `firma_zuruecknehmen`. Wen der Dienst seither über eine Firmenadresse
        zugeordnet hat, ordnet er im nächsten Durchgang der richtigen von beiden neu zu, außer der Betreiber hat das schon zurückgenommen;
        wer inzwischen vergessen ist, bleibt es, auch wenn seine Nummer vor Stufe 77 neu vergeben wurde."""
        db, quelle, lauf = self.db, nachher["quelle"], nachher["lauf"]
        seither = "FROM firma_aenderungen WHERE firma_id = ? AND id > ? AND wer = 'dienst' AND art = 'zugeordnet' AND zurueck_am"
        db.execute("DELETE FROM firma_personen WHERE firma_id = ? AND person_id IN (SELECT json_extract(nachher, '$.person') " + seither + " = '')",
                   (ziel, ziel, aenderung))
        db.execute("DELETE " + seither + " = ''", (ziel, aenderung))
        db.execute("INSERT INTO firma_aenderungen (id, firma_id, art, vorher, nachher, wer, am, zurueck_am)"
                   " SELECT ? - 1 + row_number() OVER (ORDER BY id), ?, art, vorher, nachher, wer, am, zurueck_am "
                   + seither + " != ''", (self._nummer_neu("firma_aenderungen"), quelle, ziel, aenderung))
        db.execute("UPDATE firmen SET aufgegangen_in = NULL, geaendert = ? WHERE id = ?", (_jetzt(), quelle))
        db.execute("UPDATE firmen SET bezug = ? WHERE id = ?", (vorher["bezug"], ziel))
        db.executemany("UPDATE firma_adressen SET firma_id = ? WHERE domain = ? AND firma_id = ?", [(quelle, d, ziel) for d in nachher["adressen"]])
        db.execute("DELETE FROM firma_personen WHERE firma_id = ? AND person_id NOT IN (SELECT value FROM json_each(?))",
                   (ziel, json.dumps([person for person, _ in vorher["personen"]])))
        db.executemany("UPDATE firma_personen SET rolle = ? WHERE firma_id = ? AND person_id = ?", [(rolle, ziel, person) for person, rolle in vorher["personen"]])
        db.execute("UPDATE einordnungen SET stand = 'ersetzt' WHERE art = 'firma_lauf' AND wert = ? AND stand = 'gilt'", (str(ziel),))
        db.executemany("UPDATE einordnungen SET stand = 'gilt', wert = ? WHERE id = ? AND am = ? AND art = 'firma_lauf' AND wert = ?",
                       [(str(f), nummer, am, str(ziel)) for f, staende in ((ziel, lauf["ziel"]), (quelle, lauf["quelle"])) for nummer, am in staende])

    def firma_zuruecknehmen(self, aenderung_id: int, wer: str = "ich") -> dict:
        """Nimmt eine Handlung vollständig zurück, genau einmal und nur die jüngste noch geltende der Firma (sonst `firma_reihenfolge`). Wen
        der Dienst seither von selbst zugeordnet hat, hält nur Adressen und Anlegen auf (#741): Von ihnen hängt die Zuordnung ab. Was jemanden
        betraf, den es nicht mehr gibt, hält nichts auf; Rolle und Lösen gehen dann nicht mehr zurück (`firma_zurueck_unmoeglich`, #773).
        Antwort: {firma, aenderung}; `firma` ist leer, wenn das Anlegen zurückgenommen wurde und die Firma damit weg ist."""
        self._nur_ich(wer)
        with self._schreiben() as db:
            a = self._eins("SELECT * FROM firma_aenderungen WHERE id = ?", self._nummer(aenderung_id))
            if a["zurueck_am"]:
                raise Fehler("firma_zurueck")
            if db.execute("SELECT 1 FROM firma_aenderungen WHERE firma_id = ? AND id > ? AND zurueck_am = ''"
                          " AND NOT (? IN ('umbenannt', 'bezug', 'rolle', 'zugeordnet', 'geloest', 'zusammengelegt') AND wer = 'dienst')"
                          " AND NOT (art IN ('rolle', 'zugeordnet', 'geloest') AND NOT EXISTS (SELECT 1 FROM personen p WHERE p.erstellt <= am"
                          " AND p.id IN (iif(json_type(vorher, '$.zeilen') IS NULL, json_extract(vorher, '$.person'), NULL), json_extract(nachher, '$.person'))"
                          " OR p.erstellt <= am AND p.id IN (SELECT json_extract(z.value, '$[0]') FROM json_each(vorher, '$.zeilen') z)))", (a["firma_id"], a["id"], a["art"])).fetchone() or self._firma_aufgegangen(a["firma_id"]):
                raise Fehler("firma_reihenfolge")
            fid, vorher, nachher = a["firma_id"], json.loads(a["vorher"]), json.loads(a["nachher"])
            if a["art"] == "angelegt":
                db.execute("DELETE FROM firmen WHERE id = ?", (fid,))
                db.execute("DELETE FROM einordnungen WHERE art = 'firma_lauf' AND wert = ?", (str(fid),))  # Punkte und Belege hängen daran
            else:
                self._firma_zeile(fid)
                if a["art"] == "umbenannt":
                    db.execute("UPDATE firmen SET name = ? WHERE id = ?", (vorher["name"], fid))
                elif a["art"] == "bezug":
                    db.execute("UPDATE firmen SET bezug = ? WHERE id = ?", (vorher["bezug"], fid))
                elif a["art"] == "adressen":
                    self._firma_adressen_schreiben(fid, vorher["adressen"])
                elif a["art"] == "rolle" and not self._firma_person_noch(vorher["person"], a["am"]):
                    raise Fehler("firma_zurueck_unmoeglich")  # die Person ist inzwischen vergessen, ihre Nummer trägt vielleicht jemand anderes
                elif a["art"] == "zugeordnet" and self._firma_person_noch(nachher["person"], a["am"]):
                    db.execute("DELETE FROM firma_personen WHERE firma_id = ? AND person_id = ?", (fid, nachher["person"]))
                elif a["art"] == "geloest":
                    zeilen = [(fid, person, rolle) for person, rolle in vorher.get("zeilen", [[vorher["person"], vorher["rolle"]]])
                              if self._firma_person_noch(person, a["am"])]
                    if not zeilen:
                        raise Fehler("firma_zurueck_unmoeglich")  # von denen, die gelöst wurden, gibt es niemanden mehr
                    db.executemany("INSERT INTO firma_personen (firma_id, person_id, rolle) VALUES (?, ?, ?)", zeilen)
                elif a["art"] == "rolle":
                    db.execute("UPDATE firma_personen SET rolle = ? WHERE firma_id = ? AND person_id = ?", (vorher["rolle"], fid, vorher["person"]))
                elif a["art"] == "zusammengelegt":
                    self._firma_zusammenlegen_zurueck(fid, a["id"], vorher, nachher)
                db.execute("UPDATE firmen SET geaendert = ? WHERE id = ?", (_jetzt(), fid))
            db.execute("UPDATE firma_aenderungen SET zurueck_am = ? WHERE id = ?", (_jetzt(), a["id"]))
        gibt = db.execute("SELECT 1 FROM firmen WHERE id = ?", (fid,)).fetchone()
        return {"firma": self.firma(fid) if gibt else None, "aenderung": a["id"]}

    def _firma_aufgegangen(self, firma: int) -> bool:
        return self._firma_aufgehen and bool(self.db.execute("SELECT 1 FROM firmen WHERE id = ? AND aufgegangen_in IS NOT NULL", (firma,)).fetchone())

    def _firma_aktuell(self, person_id: int) -> int:
        """Die Person, in der `person_id` heute steht (nach Zusammenführungen)."""
        while True:
            weiter = self.db.execute("SELECT aufgegangen_in FROM personen WHERE id = ?", (person_id,)).fetchone()
            if weiter is None or weiter[0] is None:
                return person_id
            person_id = weiter[0]

    def firma(self, firma_id: int, fuer_claude: bool = False) -> dict:
        """Eine Firma: {id, name, bezug, adressen[], personen[{id, name, rolle}]}, die Personen nach Namen. Wer in einer anderen Person aufgegangen
        ist, steht als diese da; für Claude fehlen Personen, die er nicht sehen darf."""
        z = self._firma_zeile(firma_id)
        personen: dict[int, dict] = {}
        for m in self.db.execute("SELECT person_id, rolle FROM firma_personen WHERE firma_id = ?", (z["id"],)):
            nummer = self._firma_aktuell(m["person_id"])
            if nummer in personen:
                continue
            try:
                p = self._person_zeile(nummer, fuer_claude)
            except Fehler:
                continue
            personen[nummer] = {"id": nummer, "name": p["name"], "rolle": m["rolle"]}
        return {"id": z["id"], "name": z["name"], "bezug": z["bezug"],
                "adressen": [d[0] for d in self.db.execute("SELECT domain FROM firma_adressen WHERE firma_id = ? ORDER BY domain", (z["id"],))],
                "personen": sorted(personen.values(), key=lambda p: (p["name"].casefold(), p["id"]))}

    def firmen(self, fuer_claude: bool = False) -> list[dict]:
        """Alle Firmen nach Namen (ohne Groß und Klein), ohne die, die in einer anderen aufgegangen sind (#741)."""
        return sorted((self.firma(z[0], fuer_claude) for z in self.db.execute("SELECT id FROM firmen").fetchall() if not self._firma_aufgegangen(z[0])), key=lambda f: (f["name"].casefold(), f["id"]))

    def person_firmen(self, person_id: int, fuer_claude: bool = False) -> list[dict]:
        """Die Firmen einer Person mit ihrer Rolle: [{id, name, bezug, rolle}], nach Namen. Für Claude leer, wenn er die Person nicht sehen darf."""
        try:
            nummer = self._person_zeile(person_id, fuer_claude)["id"]
        except Fehler:
            if fuer_claude:
                return []
            raise
        return [{"id": f["id"], "name": f["name"], "bezug": f["bezug"], "rolle": next(p["rolle"] for p in f["personen"] if p["id"] == nummer)}
                for f in self.firmen(fuer_claude) if any(p["id"] == nummer for p in f["personen"])]

    def _firma_wartende(self, fuer_claude: bool = False) -> set[int]:
        """Die Personen, auf deren Nachricht der Betreiber gerade antworten muss (Unterhaltungen unter „Wartet auf dich“)."""
        ids = [z["id"] for z in self._offen_zeilen("wartet_auf_mich", None, _jetzt(), None, fuer_claude)]
        if not ids:
            return set()
        return {z[0] for z in self.db.execute(
            "SELECT DISTINCT pk.person_id FROM beteiligte pb JOIN kennungen pk ON pk.id = pb.kennung_id WHERE pk.stand IN " + _WIRKSAM
            + " AND pk.person_id IS NOT NULL AND pb.unterhaltung_id IN (" + ",".join("?" * len(ids)) + ")", ids)}

    def firmen_liste(self, suche: str | None = None, fuer_claude: bool = False) -> list[dict]:
        """Für die Ansicht „Firmen“ (#654): je Firma Name, Bezug, Ansprechpartner (Namen), Zeit des letzten Kontakts mit einem von ihnen und
        ob dort jemand auf Antwort wartet; von A bis Z nach dem Namen. `suche` trifft Name und Firmenadresse (ohne Groß und Klein)."""
        text = (suche or "").strip().casefold()
        kontakt = {p["id"]: p["letzter"] for p in self._nach_kontakt(self.personen(fuer_claude=fuer_claude), fuer_claude)}
        wartend = self._firma_wartende(fuer_claude)
        liste = []
        for f in self.firmen(fuer_claude):
            if text and text not in f["name"].casefold() and not any(text in d for d in f["adressen"]):
                continue
            ids = [p["id"] for p in f["personen"]]
            liste.append({"id": f["id"], "name": f["name"], "bezug": f["bezug"], "ansprechpartner": [p["name"] for p in f["personen"]],
                          "letzter": max((kontakt[i] for i in ids if kontakt.get(i)), default=None), "wartet": any(i in wartend for i in ids)})
        return sorted(liste, key=lambda f: (regeln.name_ordnung(f["name"]), f["id"]))

    def firma_ansicht(self, firma_id: int, fuer_claude: bool = False) -> dict:
        """Die Seite einer Firma (#654): die Firma samt `unterhaltungen` (die drei letzten mit ihren Ansprechpartnern) und `vorgaenge`
        (offene Vorgänge, in deren Belegen Unterhaltungen der Ansprechpartner vorkommen; für Claude keine, die Liste ist nur für den Betreiber)."""
        f = self.firma(firma_id, fuer_claude)
        ids = [p["id"] for p in f["personen"]]
        unterhaltungen = {}
        for i in ids:
            for u in self.unterhaltungen(anzahl=3, person=i, fuer_claude=fuer_claude)["unterhaltungen"]:
                unterhaltungen[u["id"]] = u
        neueste = sorted(unterhaltungen.values(), key=lambda u: (u["letzte_zeit"], u["id"]), reverse=True)[:3]
        vorgaenge = []
        if ids and not fuer_claude:
            gehoert = {z[0] for z in self.db.execute(
                "SELECT DISTINCT b.vorgang_id FROM vorgang_belege b JOIN nachrichten n ON n.id = b.nachricht_id WHERE n.unterhaltung_id IN"
                " (SELECT pb.unterhaltung_id FROM beteiligte pb JOIN kennungen pk ON pk.id = pb.kennung_id WHERE pk.stand IN " + _WIRKSAM
                + " AND pk.person_id IN (" + ",".join("?" * len(ids)) + "))", ids)}
            vorgaenge = [{"id": v["id"], "name": v["name"], "am_zug": v["am_zug"]} for v in self.vorgaenge_seite()
                         if v["id"] in gehoert and v["stand"] == "offen"]
        nicht = [] if fuer_claude else sorted((z[0] for z in self.db.execute(
            "SELECT p.name FROM personen p WHERE p.id IN (SELECT id FROM verborgene_personen) AND p.id IN (" + ",".join("?" * len(ids)) + ")", ids)), key=str.casefold)
        return {"firma": f, "unterhaltungen": neueste, "vorgaenge": vorgaenge, "lauf": self.firma_lauf(f["id"], fuer_claude, ausfuehrlich=not fuer_claude),
                "nicht_fuer_claude": nicht, **({} if fuer_claude else {"claude_verlauf": self._hinweis_verlauf(f["id"], "firma_id")})}

    # ---- „Was gerade läuft“ an einer Firma (#656): Claude schreibt Punkte, jeder mit Belegen ----------------------------

    def firma_lauf_setzen(self, firma_id: int, punkte, wer: str = "claude") -> dict:
        """Claude legt „Was gerade läuft“ für eine Firma ab: 1 bis FIRMA_LAUF_PUNKTE Punkte {text, belege}. Jeder Beleg ist eine
        Nachricht, die Claude sehen darf (sonst `beleg_unbekannt`), aus einer Unterhaltung mit einem für Claude sichtbaren
        Ansprechpartner der Firma (sonst `beleg_firma`). Ersetzt den früheren Stand; ist ein Punkt fehlerhaft, bleibt alles, wie es war."""
        if wer != "claude":
            raise Fehler("eingabe")
        punkte = _liste(punkte)
        if not 1 <= len(punkte) <= FIRMA_LAUF_PUNKTE:
            raise Fehler("eingabe")
        punkte = [self._aussage_lesen(_nur(p, {"text", "belege"}))[1:] for p in punkte]
        with self._schreiben() as db:
            f = self.firma(firma_id, fuer_claude=True)
            ids = [p["id"] for p in f["personen"]]
            for nachricht in dict.fromkeys(b for _, belege in punkte for b in belege):
                z = db.execute("SELECT n.unterhaltung_id FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id"
                               " WHERE n.id = ?" + _FUER_CLAUDE, (nachricht,)).fetchone()
                if not z:
                    raise Fehler("beleg_unbekannt")
                if not ids or not db.execute(
                        "SELECT 1 FROM beteiligte pb JOIN kennungen pk ON pk.id = pb.kennung_id WHERE pb.unterhaltung_id = ? AND pk.stand IN " + _WIRKSAM
                        + " AND pk.person_id IN (" + ",".join("?" * len(ids)) + ")", (z[0], *ids)).fetchone():
                    raise Fehler("beleg_firma")
            ersetzt = [z[0] for z in db.execute("SELECT id FROM einordnungen WHERE art = 'firma_lauf' AND wert = ? AND stand = 'gilt'", (str(f["id"]),))]
            db.executemany("UPDATE einordnungen SET stand = 'ersetzt' WHERE id = ?", [(alt,) for alt in ersetzt])
            neu = db.execute("INSERT INTO einordnungen (id, art, wert, stand, wer, am) VALUES (?, 'firma_lauf', ?, 'gilt', ?, ?)",
                             (self._nummer_neu("einordnungen"), str(f["id"]), wer, _jetzt())).lastrowid
            for reihe, (text, belege) in enumerate(punkte, 1):
                punkt = db.execute("INSERT INTO ueberblick_aussagen (einordnung_id, reihe, text) VALUES (?, ?, ?)", (neu, reihe, text)).lastrowid
                db.executemany("INSERT INTO ueberblick_belege (aussage_id, nachricht_id) VALUES (?, ?)", [(punkt, b) for b in belege])
            self._vermerken(wer, "einordnung", neu, "gesetzt", ersetzt=ersetzt, firma=f["id"])
        return self.firma_lauf(f["id"], fuer_claude=True)

    def firma_lauf(self, firma_id: int, fuer_claude: bool = False, ausfuehrlich: bool = False) -> dict | None:
        """Der gültige Stand „Was gerade läuft“ einer Firma: {id, am, fehlen, punkte[{text, belege}]}, None ohne Stand. Ein Punkt, von
        dem ein Beleg nachträglich für Claude ausgenommen ist, fehlt in beiden Sichten und zählt nur in `fehlen`: Er stützt sich auf
        etwas, das Claude nicht mehr sehen darf. `ausfuehrlich` (Web-App): jeder Beleg als {id, unterhaltung, zeit, kanal}."""
        f = self._firma_zeile(firma_id)
        z = self.db.execute("SELECT * FROM einordnungen WHERE art = 'firma_lauf' AND wert = ? AND stand = 'gilt' ORDER BY id DESC LIMIT 1",
                            (str(f["id"]),)).fetchone()
        if z is None:
            return None
        sichtbar = ("SELECT n.id, n.unterhaltung_id, n.zeit, k.kanal FROM ueberblick_belege b JOIN nachrichten n ON n.id = b.nachricht_id"
                    " JOIN unterhaltungen u ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id WHERE b.aussage_id = ?" + _FUER_CLAUDE + " ORDER BY n.id")
        punkte, fehlen = [], 0
        for a in self.db.execute("SELECT * FROM ueberblick_aussagen WHERE einordnung_id = ? ORDER BY reihe", (z["id"],)).fetchall():
            belege = self.db.execute(sichtbar, (a["id"],)).fetchall()
            if not belege or len(belege) != self.db.execute("SELECT COUNT(*) FROM ueberblick_belege WHERE aussage_id = ?", (a["id"],)).fetchone()[0]:
                fehlen += 1
                continue
            punkte.append({"text": a["text"], "belege": [({"id": b[0], "unterhaltung": b[1], "zeit": b[2], "kanal": b[3]} if ausfuehrlich else b[0])
                                                         for b in belege]})
        return {"id": z["id"], "am": z["am"], "fehlen": fehlen, "punkte": punkte}

    def _firma_lauf_veraltet(self) -> dict[int, int]:
        """Firmen, deren „Was gerade läuft“ noch von vor dem Zusammenlegen ist (#741): {Firma: jüngstes solches Zusammenlegen}. Das sagt allein
        das Protokoll; ein neuer Stand oder „Rückgängig“ erledigt es von selbst."""
        ergebnis = {}
        for a in self.db.execute("SELECT id, firma_id, nachher FROM firma_aenderungen WHERE art = 'zusammengelegt' AND zurueck_am = '' ORDER BY id"):
            lauf = json.loads(a["nachher"])["lauf"]
            gilt = [list(z) for z in self.db.execute("SELECT id, am FROM einordnungen WHERE art = 'firma_lauf' AND wert = ? AND stand = 'gilt'",
                                                      (str(a["firma_id"]),))]
            if any(z in lauf["ziel"] + lauf["quelle"] for z in gilt):
                ergebnis[a["firma_id"]] = a["id"]
        return ergebnis

    def firma_lauf_neu_offen(self, jetzt: str, anzahl: int) -> list[dict]:
        """Was der Eingangslauf Claude zum Neuschreiben gibt (#741), je {firma, zusammenlegen}: nur Firmen, die schon einen Stand haben und
        mindestens einen Ansprechpartner, den Claude sehen darf; Abstand und Höchstzahl der Versuche wie beim Abwägen."""
        ergebnis = []
        for firma, aenderung in self._firma_lauf_veraltet().items():
            versuche, zuletzt = self._firma_versuche(aenderung, "firma_lauf_neu")
            if versuche >= BEURTEILEN_VERSUCHE or (zuletzt and (self._zeit_lesen(jetzt) - self._zeit_lesen(zuletzt)).total_seconds() < BEURTEILEN_ABSTAND):
                continue
            if self.firma(firma, fuer_claude=True)["personen"]:
                ergebnis.append({"firma": firma, "zusammenlegen": aenderung})
        return ergebnis[:anzahl]

    def firma_lauf_neu_fertig(self, firma: int) -> bool:
        return firma not in self._firma_lauf_veraltet()

    # ---- „Eine Firma?“ (#655, Teil 4 von #639) ----------------------------------------------------------------------------------
    # Die feste Regel findet Firmenadressen mit mindestens zwei Personen und stellt nur die Frage; anlegen tut sie nichts. Claude legt
    # klare Fälle mit Belegen von zwei Personen selbst an, unklare bleiben Frage an den Betreiber. Jemand Neues von der Adresse einer
    # bekannten Firma kommt gleich dazu. Alles lässt sich zurücknehmen.

    def _firma_domain_personen(self, domain: str) -> list[int]:
        """Die Personen hinter persönlichen Adressen der Domain (keine Sammeladresse, nicht der Betreiber), nach Nummer."""
        personen = {z["person_id"] for z in self.db.execute(
            "SELECT k.person_id, k.wert FROM kennungen k JOIN personen p ON p.id = k.person_id WHERE k.art = 'mail' AND k.eigen = 0"
            " AND k.stand IN " + _WIRKSAM + " AND p.aufgegangen_in IS NULL AND k.wert LIKE ?", ("%@" + domain,))
            if not regeln.sammeladresse("mail", z["wert"])}
        return sorted(p for p in personen if not self._ist_betreiber(p))

    def _firma_frage_belege(self, domain: str, personen: list[int]) -> list[int]:
        """Die ersten Nachrichten dieser Personen von Adressen der Domain, höchstens BELEGE_HOECHSTENS."""
        return [z[0] for z in self.db.execute(
            "SELECT n.id FROM nachrichten n JOIN kennungen k ON k.id = n.absender_id WHERE k.wert LIKE ? AND k.person_id IN ("
            + ",".join("?" * len(personen)) + ") ORDER BY n.id LIMIT ?", ("%@" + domain, *personen, BELEGE_HOECHSTENS))]

    def _firma_signatur(self, belege: list[int], domain: str) -> str:
        """Der Firmenname, den die Signaturen von mindestens zwei Personen gleich nennen (feste Regel), sonst leer."""
        namen: dict[str, tuple[str, set[int]]] = {}
        for z in self.db.execute("SELECT n.text, k.person_id FROM nachrichten n JOIN kennungen k ON k.id = n.absender_id WHERE n.id IN ("
                                 + ",".join("?" * len(belege)) + ")", belege):
            if name := regeln.signatur_firma(z["text"], domain):
                namen.setdefault(name.casefold(), (name, set()))[1].add(z["person_id"])
        passend = sorted((v for v in namen.values() if len(v[1]) >= 2), key=lambda v: -len(v[1]))
        return passend[0][0] if passend else ""

    def firma_fragen_suchen(self) -> dict:
        """Eingangslauf: stellt „Eine Firma?“ für neue Firmenadressen (mindestens zwei Personen, kein Mailanbieter, nicht die eigene
        Adresse, noch keine Firma und keine frühere Frage) und ordnet Neue von der Adresse einer Firma zu. Antwort: {fragen, zugeordnet}."""
        eigen = {w.partition("@")[2] for (w,) in self.db.execute("SELECT wert FROM kennungen WHERE eigen = 1 AND art = 'mail'")}
        bekannt = {d for (d,) in self.db.execute("SELECT domain FROM firma_adressen UNION SELECT domain FROM firma_fragen")}
        domains = {w.partition("@")[2].lower() for (w,) in self.db.execute(
            "SELECT wert FROM kennungen WHERE art = 'mail' AND eigen = 0 AND person_id IS NOT NULL AND stand IN " + _WIRKSAM)}
        fragen = 0
        with self._schreiben() as db:
            for domain in sorted(domains - eigen - bekannt):
                if domain in regeln.FREEMAIL or not regeln.firma_aus_adresse("x@" + domain) or not _DOMAIN.fullmatch(domain):
                    continue
                personen = self._firma_domain_personen(domain)
                if len(personen) < 2:
                    continue
                belege = self._firma_frage_belege(domain, personen)
                signatur = self._firma_signatur(belege, domain)
                nummer = db.execute("INSERT INTO firma_fragen (domain, name, signatur, wer, am) VALUES (?, ?, ?, 'dienst', ?)",
                                    (domain, signatur or regeln.firma_name_aus_domain(domain), signatur, _jetzt())).lastrowid
                db.executemany("INSERT INTO firma_frage_belege (frage_id, nachricht_id) VALUES (?, ?)", [(nummer, b) for b in belege])
                fragen += 1
            zugeordnet = self._firma_neue_zuordnen()
        return {"fragen": fragen, "zugeordnet": zugeordnet}

    def _firma_neue_zuordnen(self) -> int:
        """Ordnet Personen, die nach der Firma entstanden sind, über die Firmenadresse zu; wer einmal gelöst oder zugeordnet war, nicht wieder.
        Sind Firmen zusammengelegt (#741), zählt die jüngste von ihnen und was an jeder geschah."""
        anzahl = 0
        for domain, firma in self.db.execute("SELECT domain, firma_id FROM firma_adressen").fetchall():
            familie = json.dumps(self._firma_familie(firma))
            erstellt = self.db.execute("SELECT MAX(erstellt) FROM firmen WHERE id IN (SELECT value FROM json_each(?))", (familie,)).fetchone()[0]
            for person in self._firma_domain_personen(domain):
                if self.db.execute(
                        "SELECT 1 FROM personen p WHERE p.id = ? AND (p.erstellt < ? OR EXISTS (SELECT 1 FROM firma_personen WHERE firma_id = ? AND person_id = p.id)"
                        " OR EXISTS (SELECT 1 FROM firma_aenderungen WHERE firma_id IN (SELECT value FROM json_each(?)) AND art IN ('zugeordnet', 'geloest')"
                        " AND ? IN (json_extract(vorher, '$.person'), json_extract(nachher, '$.person'))))", (person, erstellt, firma, familie, person)).fetchone():
                    continue
                self.db.execute("INSERT INTO firma_personen (firma_id, person_id, rolle) VALUES (?, ?, '')", (firma, person))
                self._firma_vermerk(firma, "zugeordnet", None, {"person": person, "rolle": ""}, "dienst")
                anzahl += 1
        return anzahl

    def _firma_frage_claude_sieht(self, personen: list[int]) -> bool:
        try:
            for p in personen:
                self._person_zeile(p, True)
        except Fehler:
            return False
        return True

    def _firma_frage_aus(self, z: sqlite3.Row, fuer_claude: bool = False) -> dict:
        personen = []
        for p in self._firma_domain_personen(z["domain"]):
            try:
                personen.append({"id": p, "name": self._person_zeile(p, fuer_claude)["name"]})
            except Fehler:
                continue
        belege = [b[0] for b in self.db.execute("SELECT nachricht_id FROM firma_frage_belege WHERE frage_id = ? ORDER BY nachricht_id", (z["id"],))]
        return {"id": z["id"], "domain": z["domain"], "name": z["name"], "signatur": z["signatur"], "urteil": z["urteil"], "text": z["text"],
                "personen": sorted(personen, key=lambda p: (p["name"].casefold(), p["id"])), "belege": belege,
                "belege_verweise": self._vorschlag_verweise(belege)}

    def _firma_versuche(self, frage: int, art: str = "firma_beurteilen") -> tuple[int, str]:
        z = self.db.execute("SELECT wert FROM app_einstellungen WHERE schluessel = ?", (f"{art}:{frage}",)).fetchone()
        if not z:
            return 0, ""
        anzahl, _, zuletzt = z[0].partition(";")
        return int(anzahl), zuletzt

    def firma_fragen(self, fuer_claude: bool = False) -> list[dict]:
        """Die offenen Fragen „Eine Firma?“, älteste zuerst. Der Betreiber sieht eine, sobald Claude Zweifel hat, aufgegeben hat, sie nicht
        beurteilen darf oder FIRMA_FRAGE_WARTEN verstrichen ist; Claude sieht jede, bei der er alle Personen sehen darf."""
        grenze = (datetime.now(timezone.utc) - FIRMA_FRAGE_WARTEN).strftime("%Y-%m-%dT%H:%M:%SZ")
        liste = []
        for z in self.db.execute("SELECT * FROM firma_fragen WHERE stand = 'offen' ORDER BY id").fetchall():
            sieht = self._firma_frage_claude_sieht(self._firma_domain_personen(z["domain"]))
            if fuer_claude:
                zeigen = sieht
            else:
                zeigen = z["urteil"] == "zweifel" or not sieht or z["am"] < grenze or self._firma_versuche(z["id"])[0] >= BEURTEILEN_VERSUCHE
            if zeigen:
                liste.append(self._firma_frage_aus(z, fuer_claude))
        return liste

    def firma_beurteilung_offen(self, jetzt: str, anzahl: int) -> list[dict]:
        """Fragen, die der Eingangslauf Claude zum Abwägen gibt: offen, ohne Urteil, alle Personen für Claude sichtbar, mindestens zwei,
        nicht zuletzt versucht und nicht aufgegeben. Je Eintrag {frage, domain, personen, name, signatur}."""
        ergebnis = []
        for z in self.db.execute("SELECT * FROM firma_fragen WHERE stand = 'offen' AND urteil = '' ORDER BY id").fetchall():
            if len(ergebnis) >= anzahl:
                break
            personen = self._firma_domain_personen(z["domain"])
            versuche, zuletzt = self._firma_versuche(z["id"])
            if len(personen) < 2 or not self._firma_frage_claude_sieht(personen) or versuche >= BEURTEILEN_VERSUCHE or (
                    zuletzt and (self._zeit_lesen(jetzt) - self._zeit_lesen(zuletzt)).total_seconds() < BEURTEILEN_ABSTAND):
                continue
            ergebnis.append({"frage": z["id"], "domain": z["domain"], "personen": personen, "name": z["name"], "signatur": z["signatur"]})
        return ergebnis

    def firma_beurteilung_versuch(self, frage: int, jetzt: str, art: str = "firma_beurteilen") -> None:
        """Der Eingangslauf vermerkt vor dem Lauf einen Versuch für diese Frage (nur Zahl und Zeitpunkt); mit `art` „firma_lauf_neu“ für das
        Neuschreiben nach dem Zusammenlegen mit dieser Nummer (#741)."""
        nummer = self._nummer(frage)
        self.db.execute("INSERT INTO app_einstellungen (schluessel, wert, geaendert) VALUES (?, ?, ?) ON CONFLICT (schluessel) DO UPDATE"
                        " SET wert = excluded.wert, geaendert = excluded.geaendert",
                        (f"{art}:{nummer}", f"{self._firma_versuche(nummer, art)[0] + 1};{jetzt}", jetzt))

    def firma_beurteilt(self, frage: int) -> bool:
        """Ist über diese Frage entschieden (angelegt, Zweifel gemeldet, vom Betreiber beantwortet)? Allein die Datenbank sagt es."""
        z = self.db.execute("SELECT stand, urteil FROM firma_fragen WHERE id = ?", (self._nummer(frage),)).fetchone()
        return z is None or z["stand"] != "offen" or bool(z["urteil"])

    def _firma_frage_offen(self, frage) -> sqlite3.Row:
        z = self._eins("SELECT * FROM firma_fragen WHERE id = ?", self._nummer(frage))
        if z["stand"] != "offen":
            raise Fehler("firma_frage_entschieden")
        return z

    def _firma_aus_frage(self, z: sqlite3.Row, name, bezug, personen: list[int], wer: str) -> int:
        """Legt zur Frage die Firma mit allen Personen der Domain an und vermerkt sie an der Frage (innerhalb einer Änderung)."""
        name = regeln.text_lesen(z["name"] if name is None else name, 120, "firma_name", pflicht=True)
        bezug = "sonstiges" if bezug is None else bezug
        if bezug not in FIRMA_BEZUEGE:
            raise Fehler("firma_bezug")
        firma, _ = self._firma_einfuegen(name, bezug, [z["domain"]], [(p, "") for p in personen], wer)
        self.db.execute("UPDATE firma_fragen SET stand = 'angelegt', firma_id = ?, entschieden_am = ? WHERE id = ?", (firma, _jetzt(), z["id"]))
        return firma

    def firma_frage_beurteilen(self, frage, urteil, text, belege=(), name=None, bezug=None, wer: str = "claude") -> dict:
        """Claude beurteilt „Eine Firma?“: `firma` legt sie gleich an (nur mit Belegen von mindestens zwei Personen der Firmenadresse),
        `zweifel` legt die Frage mit dem Grund dem Betreiber vor. Begründung höchstens 500 Zeichen, ohne Nachrichtennummern.
        Antwort: {frage, urteil, firma}."""
        if wer != "claude":
            raise Fehler("nur_ich")
        if urteil not in ("firma", "zweifel"):
            raise Fehler("eingabe")
        text = regeln.text_lesen(text, 500, "eingabe", pflicht=True)
        belege = self._belege_lesen(belege) if (_liste(belege) or urteil == "firma") else []
        firma = None
        with self._schreiben() as db:
            z = self._firma_frage_offen(frage)
            if z["urteil"]:
                raise Fehler("firma_frage_entschieden")
            personen = self._firma_domain_personen(z["domain"])
            if not self._firma_frage_claude_sieht(personen):
                raise Fehler("unbekannt")
            self._belege_pruefen(db, belege)
            self._ohne_nachrichtennummern(db, text, belege, tuple(personen) or (0,))
            if urteil == "firma":
                von = [db.execute("SELECT k.person_id FROM nachrichten n JOIN kennungen k ON k.id = n.absender_id WHERE n.id = ? AND k.wert LIKE ?",
                                  (b, "%@" + z["domain"])).fetchone() for b in belege]
                if None in von or len({v[0] for v in von} & set(personen)) < 2 or any(v[0] not in personen for v in von):
                    raise Fehler("firma_beleg")
                firma = self._firma_aus_frage(z, name, bezug, personen, "claude")
                db.execute("DELETE FROM firma_frage_belege WHERE frage_id = ?", (z["id"],))
            db.execute("UPDATE firma_fragen SET urteil = ?, text = ?, wer = 'claude' WHERE id = ?", (urteil, text, z["id"]))
            db.executemany("INSERT OR IGNORE INTO firma_frage_belege (frage_id, nachricht_id) VALUES (?, ?)", [(z["id"], b) for b in belege])
        return {"frage": z["id"], "urteil": urteil, "firma": self.firma(firma) if firma else None}

    def firma_frage_entscheiden(self, frage, ja: bool, name=None, bezug=None, wer: str = "ich") -> dict:
        """Der Betreiber beantwortet „Eine Firma?“: „Firma anlegen“ (mit allen Personen der Adresse) oder „Nein“ (fragt nicht wieder).
        Antwort: {frage, firma}."""
        self._nur_ich(wer)
        firma = None
        with self._schreiben() as db:
            z = self._firma_frage_offen(frage)
            if ja:
                firma = self._firma_aus_frage(z, name, bezug, self._firma_domain_personen(z["domain"]), wer)
            else:
                db.execute("UPDATE firma_fragen SET stand = 'nein', entschieden_am = ? WHERE id = ?", (_jetzt(), z["id"]))
        return {"frage": z["id"], "firma": self.firma(firma) if firma else None}

    def firmen_angelegt(self, tage: int = FIRMA_ANGELEGT_TAGE, fuer_claude: bool = False) -> list[dict]:
        """Die Firmen, die Claude in den letzten `tage` Tagen angelegt hat, neueste zuerst: [{id (der Frage), firma, am, text, belege,
        belege_verweise}]."""
        grenze = (datetime.now(timezone.utc) - timedelta(days=tage)).strftime("%Y-%m-%dT%H:%M:%SZ")
        liste = []
        for z in self.db.execute("SELECT q.* FROM firma_fragen q JOIN firmen f ON f.id = q.firma_id WHERE q.stand = 'angelegt' AND f.wer = 'claude'"
                                 " AND q.entschieden_am >= ? ORDER BY q.entschieden_am DESC, q.id DESC", (grenze,)).fetchall():
            if self._firma_aufgegangen(z["firma_id"]):  # steckt jetzt in einer anderen (#741)
                continue
            belege = [b[0] for b in self.db.execute("SELECT nachricht_id FROM firma_frage_belege WHERE frage_id = ? ORDER BY nachricht_id", (z["id"],))]
            liste.append({"id": z["id"], "firma": self.firma(z["firma_id"], fuer_claude), "am": z["entschieden_am"], "text": z["text"], "belege": belege,
                          "belege_verweise": self._vorschlag_verweise(belege)})
        return liste

    def firma_frage_zuruecknehmen(self, frage, wer: str = "ich") -> dict:
        """„Rückgängig“ an einer angelegten Firma: Die Firma ist ganz weg (samt allem, was danach an ihr geschah), die Frage steht auf
        „Nein“ und kommt nicht wieder. Antwort: {frage}."""
        self._nur_ich(wer)
        with self._schreiben() as db:
            z = self._eins("SELECT * FROM firma_fragen WHERE id = ?", self._nummer(frage))
            if z["stand"] != "angelegt":
                raise Fehler("firma_frage_entschieden")
            if self._firma_aufgegangen(z["firma_id"]) or len(self._firma_familie(z["firma_id"])) > 1:
                raise Fehler("firma_reihenfolge")  # zusammengelegt (#741): erst das zurücknehmen
            db.execute("DELETE FROM firmen WHERE id = ?", (z["firma_id"],))
            db.execute("UPDATE firma_aenderungen SET zurueck_am = ? WHERE firma_id = ? AND zurueck_am = ''", (_jetzt(), z["firma_id"]))
            db.execute("UPDATE firma_fragen SET stand = 'nein' WHERE id = ?", (z["id"],))
        return {"frage": z["id"]}

    # ---- Verlauf und Vergessen --------------------------------------------------------------------------------------

    def verlauf(self, person: int, vor: str | None = None, anzahl: int = ABSCHNITT_VORGABE, fuer_claude: bool = False) -> dict:
        """Änderungsverlauf einer Person, neueste zuerst, in Abschnitten: {eintraege, weiter}. Jeder Eintrag nennt wer,
        wann, was (`art`) und die Angaben dazu; `mit` ist die Nummer einer anderen Person, `mit_name` ihr heutiger Name.
        Für Claude ohne Angaben und ohne Einträge über andere Personen."""
        anzahl, marke = _anzahl(anzahl), _marke_lesen(vor)
        sql, werte = "SELECT * FROM verlauf WHERE gegenstand = 'person' AND gegenstand_id = ?", [self._person_zeile(person, fuer_claude)["id"]]
        if marke:
            sql, werte = sql + " AND (am, id) < (?, ?)", werte + list(marke)
        zeilen = self.db.execute(sql + " ORDER BY am DESC, id DESC LIMIT ?", werte + [anzahl + 1]).fetchall()
        mehr, zeilen = len(zeilen) > anzahl, zeilen[:anzahl]
        eintraege = []
        for z in zeilen:
            angaben = json.loads(z["angaben"])
            if fuer_claude:
                # Claude erfährt, dass und wann sich etwas geändert hat, aber keine Einzelheiten: Alte Namen, Adressen
                # und andere Personen könnten aus Verborgenem stammen. Einträge über andere Personen fehlen ganz.
                if "mit" in angaben:
                    continue
                angaben = {}
            elif "mit" in angaben:
                andere = self.db.execute("SELECT name FROM personen WHERE id = ?", (angaben["mit"],)).fetchone()
                angaben["mit_name"] = andere["name"] if andere else None
            eintraege.append({"id": z["id"], "am": z["am"], "wer": z["wer"], "art": z["art"], "angaben": angaben})
        return {"eintraege": eintraege, "weiter": _marke(zeilen[-1]["am"], zeilen[-1]["id"]) if mehr else None}

    def person_vergessen(self, person_id: int, wer: str = "ich") -> dict:
        """„Person vergessen“: löscht die Person mit Notiz, Merkmalen, Einordnungen zur Person, Vorschlägen,
        Zusammenführungen (samt den Personen, die in ihr aufgegangen sind) und ihrem Verlauf. Die Nachrichten bleiben
        als Nachrichten ohne Kontakt: Ihre Kennungen haben keine Person mehr und bekommen von selbst keine neue."""
        self._nur_ich(wer)
        with self._schreiben() as db:
            nummer = self._person_zeile(person_id)["id"]
            alle = [z[0] for z in db.execute(
                "WITH RECURSIVE alle(id) AS (SELECT ? UNION SELECT p.id FROM personen p JOIN alle ON p.aufgegangen_in = alle.id)"
                " SELECT id FROM alle", (nummer,))]
            verborgen = db.execute("SELECT nicht_fuer_claude FROM personen WHERE id = ?", (nummer,)).fetchone()[0]
            db.execute("DELETE FROM linkedin_nachschlagen WHERE profil IN (SELECT wert FROM kennungen WHERE art = 'linkedin' AND person_id = ?)",
                       (nummer,))  # auch was vor dem Aufnehmen zu ihr nachgeschlagen wurde (#770)
            # War die Person „Nicht für Claude“, bleiben ihre Nachrichten das auch ohne sie: Der Vermerk wandert an die Kennungen.
            kennungen = db.execute("UPDATE kennungen SET person_id = NULL, stand = 'vergessen', verborgen = ? WHERE person_id = ?",
                                   (verborgen, nummer)).rowcount
            for n in alle:  # ihr eigener Verlauf und was im Verlauf anderer Personen auf sie verweist
                db.execute("DELETE FROM verlauf WHERE gegenstand = 'person' AND (gegenstand_id = ? OR json_extract(angaben, '$.mit') = ?)", (n, n))
            self._firma_protokoll_ohne(set(alle))
            self._hinweise_ohne(set(alle))
            db.execute("DELETE FROM personen WHERE id = ?", (nummer,))  # alles Übrige hängt daran und geht mit
            # Ohne Namen: nur dass und wann. Nicht unter „person“, denn die Nummer kann später eine andere Person tragen.
            self._vermerken(wer, "vergessen", nummer, "vergessen")
        return {"vergessen": True, "kennungen": kennungen}

    # ---- Stilprofil (Issue #118, docs/specs/fast/stilprofil.md) -------------------------------------------------------
    # Aus den gesendeten Mails nach Regeln (inbox/stil.py), je Person und allgemein. Ändern darf nur der Betreiber, und
    # das Ermitteln überschreibt seine Änderung nie. Wird eine Person gelöscht, geht ihr Profil mit (ON DELETE CASCADE).

    _STIL_MAILS = ("SELECT n.id, n.zeit, n.text FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
                   " JOIN konten k ON k.id = u.konto_id WHERE n.richtung = 'ausgehend' AND k.kanal = 'mail' AND n.text != ''")
    _STIL_AN = (" AND EXISTS (SELECT 1 FROM empfaenger e JOIN kennungen ek ON ek.id = e.kennung_id WHERE e.nachricht_id = n.id"
                " AND e.rolle = 'an' AND ek.person_id = ? AND ek.stand IN " + _WIRKSAM + ")")
    _STIL_ZEILE = " WHERE coalesce(person_id, 0) = ?"

    def _stil_quelle(self, person: int | None, fuer_claude: bool) -> list[tuple[dict, str]]:
        """Die letzten gesendeten Mails mit eigenem Text, alt nach neu, als (Merkmale, Zeit). Zitate zählen nicht; für
        Claude nur Mails, die Claude sehen darf."""
        sql = self._STIL_MAILS + (self._STIL_AN if person is not None else "") + (_FUER_CLAUDE if fuer_claude else "")
        mails = []
        for z in self.db.execute(sql + " ORDER BY n.zeit DESC, n.id DESC", () if person is None else (person,)):
            merkmale = stilregeln.merkmale(z["text"])
            if not merkmale["leer"]:
                mails.append((merkmale, z["zeit"]))
                if len(mails) == STIL_MAILS_HOECHSTENS:
                    break
        return mails[::-1]

    def antwort_vorlagen(self, nachricht_id: int, anzahl: int = 3, fuer_claude: bool = False) -> list[dict]:
        """Bis zu `anzahl` Mails des Betreibers, früher als die Mail, an ihren Absender (an seine Person, sonst an seine
        Kennung), neueste zuerst, mit vollem Text (Zitate bleiben stehen). Nur lesen (#178); für Claude ist eine verborgene
        Mail unbekannt, und es zählen nur Mails, die Claude sehen darf."""
        claude = _FUER_CLAUDE if fuer_claude else ""
        z = self._eins("SELECT n.id, n.zeit, n.absender_id, kn.person_id, kn.stand FROM nachrichten n"
                       " JOIN unterhaltungen u ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id"
                       " LEFT JOIN kennungen kn ON kn.id = n.absender_id WHERE n.id = ?" + claude, self._nummer(nachricht_id))
        if z["absender_id"] is None:
            return []
        if z["person_id"] is not None and z["stand"] in ("sicher", "bestaetigt"):
            an, wert = self._STIL_AN, z["person_id"]
        else:
            an, wert = (" AND EXISTS (SELECT 1 FROM empfaenger e WHERE e.nachricht_id = n.id AND e.rolle = 'an'"
                        " AND e.kennung_id = ?)"), z["absender_id"]
        sql = ("SELECT n.id, n.zeit, n.betreff, n.text, n.unterhaltung_id FROM nachrichten n"
               " JOIN unterhaltungen u ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id"
               # derselbe Kanal wie die Nachricht: bei einem Chat zählen frühere Chat-Nachrichten, bei einer Mail frühere Mails (#350)
               " WHERE n.richtung = 'ausgehend' AND k.kanal = (SELECT k2.kanal FROM nachrichten m JOIN konten k2 ON k2.id = m.konto_id WHERE m.id = ?)"
               " AND n.text != '' AND n.zeit < ?" + an + claude
               + " ORDER BY n.zeit DESC, n.id DESC LIMIT ?")
        return [{"id": r["id"], "zeit": r["zeit"], "betreff": r["betreff"], "text": r["text"], "unterhaltung": r["unterhaltung_id"]}
                for r in self.db.execute(sql, (z["id"], z["zeit"], wert, anzahl))]

    # ---- Du oder Sie je Person und Rufname (#534) ---------------------------------------------------------------------
    # Regel A: Wen der Betreiber duzt, der erscheint mit dem Vornamen; gesiezt oder nie geschrieben bleibt der volle Name.
    # Was er auf der Seite der Person unter „Du oder Sie“ einstellt, geht vor (gelesen beim Anzeigen); sonst zählen seine
    # eigenen Nachrichten an sie (Mails an sie, Chats im direkten Gespräch mit ihr); ohne Zeichen darin gilt Du, wenn sie in
    # einer Gruppe ist, in der er selbst schreibt (es sei denn, er siezt dort).
    # Beide Abfragen gehen von den Kennungen der Person aus (Indizes kennungen_person, empfaenger_kennung, beteiligte_kennung),
    # nicht von allen gesendeten Nachrichten: Beim ersten Start nach Stufe 60 laufen sie für jede Person einmal.
    _ANSPRACHE_AN = (
        "SELECT zeit, id, text FROM (SELECT n.zeit, n.id, n.text FROM kennungen ek JOIN empfaenger e ON e.kennung_id = ek.id"
        " JOIN nachrichten n ON n.id = e.nachricht_id WHERE ek.person_id = :p AND ek.stand IN " + _WIRKSAM + " AND e.rolle = 'an'"
        " AND n.richtung = 'ausgehend' AND n.text != ''"
        " UNION SELECT n.zeit, n.id, n.text FROM kennungen bk JOIN beteiligte b ON b.kennung_id = bk.id JOIN unterhaltungen u ON u.id = b.unterhaltung_id"
        " JOIN konten k ON k.id = u.konto_id JOIN nachrichten n ON n.unterhaltung_id = u.id WHERE bk.person_id = :p AND bk.stand IN " + _WIRKSAM
        + " AND u.art = 'direkt' AND k.kanal != 'mail' AND n.richtung = 'ausgehend' AND n.text != '')"
        " ORDER BY zeit DESC, id DESC LIMIT :n")
    _ANSPRACHE_GRUPPE = (
        "SELECT DISTINCT n.zeit, n.id, n.text FROM kennungen bk JOIN beteiligte b ON b.kennung_id = bk.id JOIN unterhaltungen u ON u.id = b.unterhaltung_id"
        " JOIN nachrichten n ON n.unterhaltung_id = u.id WHERE bk.person_id = :p AND bk.stand IN " + _WIRKSAM
        + " AND u.art = 'gruppe' AND n.richtung = 'ausgehend' ORDER BY n.zeit DESC, n.id DESC LIMIT :n")

    @staticmethod
    def _du_oder_sie(texte: list[str], vorname: str | None) -> str | None:
        """Mehrheit der Nachrichten (neueste zuerst; bei Gleichstand die neueste mit Zeichen). Ein Zeichen ist du oder Sie im
        Text, sonst eine Anrede mit dem Vornamen („Liebe Karin“, „Hallo Ida“)."""
        stimmen = []
        for text in texte:
            m = stilregeln.merkmale(text)
            wert = m["du_sie"]
            if wert is None and vorname and m["anredewort"] and (m["anrede"] or "")[len(m["anredewort"]):].split()[:1] == [vorname]:
                wert = "du"
            if wert:
                stimmen.append(wert)
        du, sie = stimmen.count("du"), stimmen.count("sie")
        return None if not stimmen else "du" if du > sie else "sie" if sie > du else stimmen[0]

    def _ansprache_ermitteln(self, person_id: int, name: str) -> str | None:
        werte = {"p": person_id, "n": ANSPRACHE_NACHRICHTEN}
        vorname = regeln.vorname(name)
        eigen = self._du_oder_sie([z["text"] for z in self.db.execute(self._ANSPRACHE_AN, werte)], vorname)
        if eigen:
            return eigen
        gruppe = [z["text"] for z in self.db.execute(self._ANSPRACHE_GRUPPE, werte)]
        return None if not gruppe else "sie" if self._du_oder_sie(gruppe, None) == "sie" else "du"

    def _ansprache_nachziehen(self) -> None:
        """Ermittelt Du oder Sie für jede Person neu, bei der sich seit dem letzten Mal etwas geändert hat; nur in einer Änderung."""
        if not self._ansprache:
            return
        for z in self.db.execute("SELECT id, name, aufgegangen_in FROM personen WHERE ansprache_neu = 1").fetchall():
            wert = None if z["aufgegangen_in"] is not None else self._ansprache_ermitteln(z["id"], z["name"])
            self.db.execute("UPDATE personen SET ansprache = ?, ansprache_neu = 0 WHERE id = ?", (wert, z["id"]))

    def _geduzt(self) -> frozenset[int]:
        """Die Personen, die der Betreiber duzt: seine Einstellung, sonst das Ermittelte. Gemerkt, solange der Stand gleich ist."""
        if not self._ansprache:
            return frozenset()
        karte = self._merkkarte()
        if karte is not None and "geduzt" in karte:
            return karte["geduzt"]
        if karte is None and self._geduzt_merk[0] == self.db.total_changes:  # in einer Änderung: bis zur nächsten Schreibstelle
            return self._geduzt_merk[1]
        geduzt = frozenset(z[0] for z in self.db.execute(
            "SELECT p.id FROM personen p LEFT JOIN stilprofile s ON s.person_id = p.id AND s.merkmal = 'du_sie'"
            " WHERE coalesce(s.aenderung, p.ansprache) = 'du'"))
        if karte is not None:
            karte["geduzt"] = geduzt
        else:
            self._geduzt_merk = (self.db.total_changes, geduzt)
        return geduzt

    def _rufname(self, person_id: int, name: str) -> str | None:
        """Der Vorname, wenn der Betreiber die Person duzt; sonst None (dann gilt der volle Name)."""
        return regeln.vorname(name) if person_id in self._geduzt() else None

    def _stil_ermittelt(self, person: int | None, fuer_claude: bool) -> dict:
        """Das ermittelte Profil frisch aus den Mails: {merkmal: (wert, mails, zuletzt)}."""
        mails = self._stil_quelle(person, fuer_claude)
        profil = stilregeln.profil_aus([m for m, _ in mails], person is not None)
        zuletzt = mails[-1][1] if mails else None
        return {merkmal: (profil[merkmal], len(mails), zuletzt) for merkmal in stilregeln.MERKMALE}

    def _stil_neu(self, person: int | None) -> None:
        """Rechnet ein Profil neu (Sicht des Betreibers); nur innerhalb einer Änderung. Änderungen bleiben stehen."""
        for merkmal, werte in self._stil_ermittelt(person, False).items():
            if not self.db.execute("UPDATE stilprofile SET wert = ?, mails = ?, zuletzt = ?" + self._STIL_ZEILE + " AND merkmal = ?",
                                   (*werte, person or 0, merkmal)).rowcount:
                self.db.execute("INSERT INTO stilprofile (person_id, merkmal, wert, mails, zuletzt) VALUES (?, ?, ?, ?, ?)",
                                (person, merkmal, *werte))

    def _stil_personen(self, nachrichten: list[int] | None = None) -> list[int]:
        """Personen, an die gesendete Mails gingen (alle oder an die genannten Nachrichten)."""
        sql = ("SELECT DISTINCT p.id FROM nachrichten n JOIN konten k ON k.id = n.konto_id JOIN empfaenger e ON e.nachricht_id = n.id"
               " JOIN kennungen ek ON ek.id = e.kennung_id JOIN personen p ON p.id = ek.person_id WHERE n.richtung = 'ausgehend'"
               " AND k.kanal = 'mail' AND e.rolle = 'an' AND ek.stand IN " + _WIRKSAM + " AND p.aufgegangen_in IS NULL")
        if nachrichten is None:
            return [z[0] for z in self.db.execute(sql + " ORDER BY p.id")]
        return [z[0] for z in self.db.execute(sql + " AND n.id IN (SELECT value FROM json_each(?)) ORDER BY p.id", (json.dumps(nachrichten),))]

    def stil_ermitteln(self, person: int | None = None) -> dict:
        """Rechnet das Profil einer Person (None: das allgemeine) aus den gesendeten Mails neu. Antwort wie `stil`."""
        with self._schreiben():
            nummer = None if person is None else self._person_zeile(person)["id"]
            self._stil_neu(nummer)
        return self.stil(nummer)

    def stil_alle(self) -> dict:
        """Rechnet die Profile aller Personen mit gesendeten Mails und das allgemeine neu. Antwort: {personen}."""
        with self._schreiben():
            personen = self._stil_personen()
            for person in personen:
                self._stil_neu(person)
            self._stil_neu(None)
        return {"personen": len(personen)}

    def _stil_nach_abruf(self, ergebnisse: list[dict]) -> None:
        """Nach neuen gesendeten Mails: Profile der Empfänger und das allgemeine neu, in derselben Änderung wie der Abruf."""
        neu = json.dumps([e["nachricht"] for e in ergebnisse if e["nachricht"] is not None])
        if not self.db.execute("SELECT 1 FROM nachrichten n JOIN konten k ON k.id = n.konto_id WHERE n.richtung = 'ausgehend'"
                               " AND k.kanal = 'mail' AND n.id IN (SELECT value FROM json_each(?))", (neu,)).fetchone():
            return
        for person in self._stil_personen(json.loads(neu)):
            self._stil_neu(person)
        self._stil_neu(None)

    def _stil_zeilen(self, person: int | None, fuer_claude: bool) -> dict:
        """Die Merkmale eines Profils. Für den Betreiber das gespeicherte, für Claude beim Lesen gerechnet (nur aus Mails,
        die Claude jetzt sehen darf); Änderungen des Betreibers gelten in beiden."""
        zeilen = {z["merkmal"]: z for z in self.db.execute("SELECT * FROM stilprofile" + self._STIL_ZEILE, (person or 0,))}
        ermittelt = self._stil_ermittelt(person, True) if fuer_claude else {
            m: (z["wert"], z["mails"], z["zuletzt"]) for m, z in zeilen.items()}
        merkmale = {}
        for merkmal in stilregeln.MERKMALE:
            a = zeilen.get(merkmal)
            wert, mails, zuletzt = ermittelt.get(merkmal, (None, 0, None))
            geaendert = a is not None and a["aenderung"] is not None
            merkmale[merkmal] = {"wert": a["aenderung"] if geaendert else wert, "herkunft": "geaendert" if geaendert else "ermittelt",
                                 "mails": mails, "zuletzt": zuletzt, "geaendert": a["geaendert"] if geaendert else None}
        return merkmale

    def stil(self, person: int | None = None, fuer_claude: bool = False) -> dict:
        """Stilprofil einer Person oder (None) das allgemeine: {person, gilt, mails, merkmale: {merkmal: {wert, herkunft,
        mails, zuletzt, geaendert}}}. Ab zwei Mails an die Person gilt ihr Profil (`gilt` = person), Merkmal für Merkmal,
        wo es einen Wert hat; sonst das allgemeine. Für Claude ist eine ausgenommene Person unbekannt, und das allgemeine
        Profil kommt nur aus Mails, die Claude sehen darf."""
        allgemein = self._stil_zeilen(None, fuer_claude)
        if person is None:
            return {"person": None, "gilt": "allgemein", "mails": max(e["mails"] for e in allgemein.values()), "merkmale": allgemein}
        nummer = self._person_zeile(person, fuer_claude)["id"]
        eigen = self._stil_zeilen(nummer, fuer_claude)
        mails = max(e["mails"] for e in eigen.values())
        gilt = "person" if mails >= STIL_MINDESTENS else "allgemein"
        merkmale = {m: eigen[m] if eigen[m]["herkunft"] == "geaendert" or (gilt == "person" and eigen[m]["wert"] is not None)
                    else allgemein[m] for m in stilregeln.MERKMALE}
        return {"person": nummer, "gilt": gilt, "mails": mails, "merkmale": merkmale}

    @staticmethod
    def _stil_wert(merkmal, wert) -> str:
        """Prüft eine Änderung: feste Werte für Du/Sie, Sprache und Länge, sonst Text bis 80 Zeichen (nicht leer)."""
        if not isinstance(merkmal, str) or merkmal not in stilregeln.MERKMALE:
            raise Fehler("eingabe")
        if merkmal in stilregeln.WERTE:
            if not isinstance(wert, str) or wert not in stilregeln.WERTE[merkmal]:
                raise Fehler("eingabe")
            return wert
        wert = regeln.text_lesen(wert, stilregeln.TEXT_HOECHSTENS, "eingabe", pflicht=True)
        if "\n" in wert:
            raise Fehler("eingabe")
        return wert

    def stil_aendern(self, person: int | None, merkmal: str, wert: str, wer: str = "ich") -> dict:
        """Der Betreiber legt ein Merkmal fest (Herkunft `geaendert`); das Ermitteln überschreibt es nie. Antwort wie `stil`."""
        self._nur_ich(wer)
        wert = self._stil_wert(merkmal, wert)
        with self._schreiben() as db:
            nummer = None if person is None else self._person_zeile(person)["id"]
            jetzt = _jetzt()
            if not db.execute("UPDATE stilprofile SET aenderung = ?, geaendert = ?" + self._STIL_ZEILE + " AND merkmal = ?",
                              (wert, jetzt, nummer or 0, merkmal)).rowcount:
                db.execute("INSERT INTO stilprofile (person_id, merkmal, aenderung, geaendert) VALUES (?, ?, ?, ?)",
                           (nummer, merkmal, wert, jetzt))
        return self.stil(nummer)

    def stil_zuruecksetzen(self, person: int | None = None, merkmal: str | None = None, wer: str = "ich") -> dict:
        """„Wie ermittelt“: entfernt die Änderung eines Merkmals (None: aller) und ermittelt neu. Antwort wie `stil`."""
        self._nur_ich(wer)
        if merkmal is not None and (not isinstance(merkmal, str) or merkmal not in stilregeln.MERKMALE):
            raise Fehler("eingabe")
        with self._schreiben() as db:
            nummer = None if person is None else self._person_zeile(person)["id"]
            db.execute("UPDATE stilprofile SET aenderung = NULL, geaendert = NULL" + self._STIL_ZEILE + (" AND merkmal = ?" if merkmal else ""),
                       (nummer or 0, *([merkmal] if merkmal else [])))
            self._stil_neu(nummer)
        return self.stil(nummer)

    @staticmethod
    def _stil_vorhersagen(bericht: dict, mail: dict, alle: list[dict], eigene: list[dict]) -> None:
        """Sagt Anredewort, Gruß und Du/Sie einer Mail aus dem Profil der früheren Mails voraus und zählt Treffer."""
        vorher = stilregeln.profil_aus(alle[-STIL_MAILS_HOECHSTENS:], person=False)
        if len(eigene) >= STIL_MINDESTENS:
            eigen = stilregeln.profil_aus(eigene[-STIL_MAILS_HOECHSTENS:], person=False)
            vorher = {m: eigen[m] if eigen[m] is not None else vorher[m] for m in vorher}
        for merkmal, wert in (("anrede", mail["anredewort"]), ("gruss", mail["gruss"]), ("du_sie", mail["du_sie"])):
            if vorher[merkmal] is not None:
                bericht[merkmal]["versuche"] += 1
                bericht[merkmal]["treffer"] += vorher[merkmal] == wert

    def stil_messen(self) -> dict:
        """Nulllinie der Regeln: geht die gesendeten Mails zeitlich durch und sagt jede aus den früheren voraus. Bericht je
        Merkmal (anrede, gruss, du_sie): {treffer, versuche, quote}; ohne Inhalte. Gemessen wird, wo das Profil einen Wert hatte."""
        an = dict(self.db.execute(
            "SELECT e.nachricht_id, min(ek.person_id) FROM empfaenger e JOIN kennungen ek ON ek.id = e.kennung_id WHERE e.rolle = 'an'"
            " AND ek.person_id IS NOT NULL AND ek.stand IN " + _WIRKSAM + " GROUP BY e.nachricht_id").fetchall())
        bericht = {m: {"treffer": 0, "versuche": 0} for m in ("anrede", "gruss", "du_sie")}
        alle: list[dict] = []
        je_person: dict[int, list[dict]] = {}
        for z in self.db.execute(self._STIL_MAILS + " ORDER BY n.zeit, n.id").fetchall():
            mail = stilregeln.merkmale(z["text"])
            if mail["leer"]:
                continue
            eigene = je_person.setdefault(an[z["id"]], []) if z["id"] in an else []
            self._stil_vorhersagen(bericht, mail, alle, eigene)
            alle.append(mail)
            eigene.append(mail)
        return {m: {**e, "quote": round(e["treffer"] / e["versuche"], 3) if e["versuche"] else None} for m, e in bericht.items()}

    # ---- Setup „Antworten“ (#182): ob Claude jeden Morgen Antworten vorbereitet ----------------------------------

    def antworten_lesen(self, wer: str = "ich") -> dict:
        """{"vorbereiten": bool}; ohne gespeicherten Wert gilt „an“."""
        self._nur_ich(wer)
        zeile = self.db.execute("SELECT wert FROM app_einstellungen WHERE schluessel = 'antworten_vorbereiten'").fetchone()
        return {"vorbereiten": zeile is None or zeile[0] == "an"}

    def antworten_aendern(self, vorbereiten: bool, wer: str = "ich") -> dict:
        """Schaltet das Vorbereiten an oder aus und vermerkt es im Verlauf. Antwort wie `antworten_lesen`."""
        self._nur_ich(wer)
        if not isinstance(vorbereiten, bool):
            raise Fehler("eingabe")
        with self._schreiben() as db:
            db.execute("INSERT INTO app_einstellungen (schluessel, wert, geaendert) VALUES ('antworten_vorbereiten', ?, ?)"
                       " ON CONFLICT (schluessel) DO UPDATE SET wert = excluded.wert, geaendert = excluded.geaendert",
                       ("an" if vorbereiten else "aus", _jetzt()))
            self._vermerken(wer, "einstellung", 0, "antworten_vorbereiten", vorbereiten=vorbereiten)
        return self.antworten_lesen(wer)

    # ---- Mitteilungen (#27): Schalter je Anlass und was der Wächter schon geprüft hat ------------------------------

    def mitteilung_anlaesse(self, wer: str = "ich") -> dict:
        """Je Anlass aus MITTEILUNG_ANLAESSE, ob er eine Mitteilung schickt; ohne gespeicherten Wert gilt „an“."""
        self._nur_ich(wer)
        werte = dict(self.db.execute("SELECT schluessel, wert FROM app_einstellungen WHERE schluessel IN (SELECT value FROM json_each(?))",
                                     (json.dumps(["mitteilung_" + a for a in (*MITTEILUNG_ANLAESSE, "person")]),)).fetchall())
        werte.setdefault("mitteilung_wichtig", werte.get("mitteilung_person", "an"))  # „person“ ging in „wichtig“ auf (#523): ein „aus“ bleibt aus
        return {a: werte.get("mitteilung_" + a, "an") == "an" for a in MITTEILUNG_ANLAESSE}

    def mitteilung_anlass_setzen(self, anlass, an, wer: str = "ich") -> dict:
        """Schaltet einen Anlass an oder aus und vermerkt es im Verlauf. Antwort wie mitteilung_anlaesse."""
        self._nur_ich(wer)
        if not isinstance(anlass, str) or anlass not in MITTEILUNG_ANLAESSE or not isinstance(an, bool):
            raise Fehler("eingabe")
        with self._schreiben() as db:
            db.execute("INSERT INTO app_einstellungen (schluessel, wert, geaendert) VALUES (?, ?, ?)"
                       " ON CONFLICT (schluessel) DO UPDATE SET wert = excluded.wert, geaendert = excluded.geaendert",
                       ("mitteilung_" + anlass, "an" if an else "aus", _jetzt()))
            self._vermerken(wer, "einstellung", 0, "mitteilung_" + anlass, an=an)
        return self.mitteilung_anlaesse(wer)

    def mitteilung_merker(self) -> dict | None:
        """Was der Wächter zuletzt geprüft hat; None vor seinem ersten Lauf."""
        zeile = self.db.execute("SELECT wert FROM app_einstellungen WHERE schluessel = 'mitteilung_merker'").fetchone()
        return json.loads(zeile[0]) if zeile else None

    def mitteilung_merker_setzen(self, merker: dict) -> None:
        """Ohne Verlauf und ohne den Stand weiterzuzählen: Der Wächter schreibt jede Minute."""
        self.db.execute("INSERT INTO app_einstellungen (schluessel, wert, geaendert) VALUES ('mitteilung_merker', ?, ?)"
                        " ON CONFLICT (schluessel) DO UPDATE SET wert = excluded.wert, geaendert = excluded.geaendert",
                        (json.dumps(merker), _jetzt()))

    def mitteilung_lage(self, nachricht_seit: int, jetzt: str | None = None, bewertung_seit: int = 0) -> dict:
        """Was der Wächter prüft, nur Nummern und Zeiten, nie ein Inhalt: der jüngste Tag mit geltendem Überblick von Claude, die höchste
        Nachrichtennummer, die neuen Nachrichten von Personen nach nachricht_seit (`neu`, #523, #732: {Unterhaltung: Nummern}),
        darunter die von Personen mit „sofort melden“ (`person`), die höchste Bewertungsnummer und die Nachrichten, deren
        Unterhaltung Claude nach bewertung_seit als wichtig eingestuft hat (`wichtig`, #523, {Unterhaltung: Nummern}), die gestörten Konten mit ihrem zustand_seit und seit wann die älteste offene
        Bewertung des Eingangslaufs wartet (#292). Neu zählt nur, was nicht älter als MITTEILUNG_FRISCH ist (kein nachgeholter Bestand)."""
        db = self.db
        jetzt = jetzt or _jetzt()
        frisch = (datetime.fromisoformat(jetzt.replace("Z", "+00:00")) - MITTEILUNG_FRISCH).strftime("%Y-%m-%dT%H:%M:%SZ")
        tag = db.execute("SELECT MAX(wert) FROM einordnungen WHERE art = 'ueberblick' AND wer = 'claude' AND stand = 'gilt'").fetchone()[0]
        hoechste = db.execute("SELECT COALESCE(MAX(id), 0) FROM nachrichten").fetchone()[0]
        def je_unterhaltung(zeilen) -> dict:
            ergebnis: dict = {}
            for unterhaltung, nummer in zeilen:
                ergebnis.setdefault(unterhaltung, []).append(nummer)
            return ergebnis

        person = je_unterhaltung(db.execute(
            "SELECT n.unterhaltung_id, n.id FROM nachrichten n JOIN kennungen k ON k.id = n.absender_id JOIN personen p ON p.id = k.person_id"
            " WHERE n.id > ? AND n.id <= ? AND n.richtung = 'eingehend' AND n.zeit >= ? AND k.stand IN " + _WIRKSAM +
            " AND p.aufgegangen_in IS NULL AND p.sofort_melden IS NOT NULL AND n.id > p.sofort_melden ORDER BY n.id",
            (nachricht_seit, hoechste, frisch)))
        neu = je_unterhaltung(db.execute(
            "SELECT n.unterhaltung_id, n.id FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
            " WHERE n.id > ? AND n.id <= ? AND n.richtung = 'eingehend' AND n.zeit >= ? AND u.art NOT IN ('automatisch', 'an_mich', 'rundschreiben')"
            + (" AND n.automatisch = 0" if self._zaehlt else "") + " ORDER BY n.id", (nachricht_seit, hoechste, frisch)))
        bewertung, wichtig = 0, {}
        if self._bewertungen:
            bewertung = db.execute("SELECT COALESCE(MAX(id), 0) FROM bewertungen").fetchone()[0]
            geschuetzt = self._inbox_geschuetzt()  # was nicht in der Inbox steht, meldet auch nicht als wichtig (#716)
            for b in db.execute("SELECT id, einschaetzung, bis_nachricht FROM bewertungen WHERE id > ? AND id <= ? AND wichtig = 1 AND stand = 'gilt'"
                                " ORDER BY id", (bewertung_seit, bewertung)).fetchall():
                z = self._wichtig_zu_melden(b["id"], b["bis_nachricht"], bewertung_seit, frisch)
                if z and (b["einschaetzung"] not in BEWERTUNG_AUTOMATISCH
                          or self.inbox_bleibt(z["unterhaltung_id"], geschuetzt, jetzt)):
                    wichtig[z["unterhaltung_id"]] = [z["id"]]
        gestoert = {str(z[0]): z[1] for z in db.execute("SELECT id, zustand_seit FROM konten WHERE zustand = 'gestoert'")}
        return {"ueberblick": tag or "", "nachricht": hoechste, "person": person, "gestoert": gestoert,
                "neu": neu, "bewertung": bewertung, "wichtig": wichtig,
                "bewertung_seit": self.bewertung_aelteste_offene(jetzt) if len(SCHEMA) >= 36 else ""}

    def _wichtig_zu_melden(self, bewertung: int, bis: int, bewertung_seit: int, frisch: str):
        """Die Nachricht, die eine als wichtig eingestufte Bewertung meldet (id, unterhaltung_id), oder None: die jüngste eingehende seit
        `frisch` (Älteres zählt nirgends mit, auch nicht als schon gemeldet) aus allen Unterhaltungen, die sie kannte, nie die eigene Antwort (#732), auch wenn die in einer anderen Unterhaltung steht.
        None auch, wenn sie nur neu zugeschnitten ist (#356): Keine eingehende Nachricht ist neuer, als die Bewertungen bis
        bewertung_seit kannten, und eine davon hat den Stand einer ihrer Unterhaltungen schon als wichtig gemeldet."""
        ids = self._bewertung_kannte(bewertung) | {z[0] for z in self.db.execute("SELECT unterhaltung_id FROM nachrichten WHERE id = ?", (bis,))}
        wo = ",".join("?" * len(ids))
        letzte = self.db.execute("SELECT MAX(id) AS id, unterhaltung_id FROM nachrichten WHERE unterhaltung_id IN (" + wo + ") AND id <= ?"
                                 " AND richtung = 'eingehend' AND zeit >= ? GROUP BY unterhaltung_id ORDER BY 1 DESC", (*ids, bis, frisch)).fetchall()
        if not letzte:
            return None
        bekannt: dict = {}
        gemeldet: dict = {}
        for z in self.db.execute("SELECT bu.unterhaltung_id AS u, b.bis_nachricht AS bis, b.wichtig, b.einschaetzung FROM bewertung_unterhaltungen bu"
                                 " JOIN bewertungen b ON b.id = bu.bewertung_id WHERE bu.unterhaltung_id IN (" + wo + ") AND b.id <= ?",
                                 (*ids, bewertung_seit)):
            bekannt[z["u"]] = max(bekannt.get(z["u"], 0), z["bis"])
            if z["wichtig"] and z["einschaetzung"] not in BEWERTUNG_AUTOMATISCH:  # Automatisches meldet meist nicht: lieber einmal doppelt als nie
                gemeldet[z["u"]] = max(gemeldet.get(z["u"], 0), z["bis"])
        nichts_neues = all(bekannt.get(n["unterhaltung_id"], 0) >= n["id"] for n in letzte)
        return None if nichts_neues and any(gemeldet.get(n["unterhaltung_id"], 0) >= n["id"] for n in letzte) else letzte[0]

    def mitteilung_vorgaenge(self, jetzt: str) -> dict:
        """Für den Wächter (#523), nur Nummern: die offenen Vorgänge, die bei mir liegen (`du`), und die, bei denen Nachfassen
        fällig ist (`nachfassen`)."""
        du, nachfassen = [], []
        if self._vzustand:
            for v in self.vorgaenge():
                if v["stand"] != "offen":
                    continue
                z = self.vorgang_zustand(v["id"], jetzt)
                if z["zustand"] == "du":
                    du.append(v["id"])
                f = self._nachfassen(v, z, jetzt)
                if f and f["faellig"]:
                    nachfassen.append(v["id"])
        return {"du": du, "nachfassen": nachfassen}

    def mitteilung_termine(self, von: str, bis: str) -> list[dict]:
        """Für den Wächter (#523, #732): jeder Termin mit Uhrzeit, der nach `von` und spätestens `bis` beginnt, als {id, titel,
        beginn (UTC), ort}; nicht abgesagt, nur aus Kalendern, die für Meets zählen; derselbe Termin aus zwei Kalendern einmal."""
        return [dict(z) for z in self.db.execute(
            "SELECT MIN(t.id) AS id, t.titel, t.beginn, t.ort FROM termine t JOIN konten k ON k.id = t.konto_id WHERE t.abgesagt = 0"
            " AND t.ganztags = 0 AND k.fuer_meets = 1 AND t.beginn > ? AND t.beginn <= ? GROUP BY t.titel, t.beginn ORDER BY t.beginn, id",
            (von, bis))]

    # Zusammenfassungen für Mitteilungen (inbox/kurz.py): eine Zeile je Nachricht, so schreiben Dienst und Lauf nie dieselbe.
    # „?“ heißt: noch offen.

    def kurz_moeglich(self) -> bool:
        """Ob der Eingangslauf je lief: Nur dann gibt es Claude, und nur dann lohnt das Warten."""
        return self.db.execute("SELECT 1 FROM app_einstellungen WHERE schluessel = 'eingang_seit'").fetchone() is not None

    def kurz_wuenschen(self, nachricht_id: int) -> None:
        self.db.execute("INSERT OR IGNORE INTO app_einstellungen (schluessel, wert, geaendert) VALUES (?, '?', ?)",
                        (f"kurz_{int(nachricht_id)}", _jetzt()))

    def kurz_offen(self) -> list[int]:
        return [int(z[0][5:]) for z in self.db.execute(
            "SELECT schluessel FROM app_einstellungen WHERE schluessel GLOB 'kurz_[0-9]*' AND wert = '?'")]

    def kurz_ablegen(self, nachricht_id: int, text: str) -> None:
        self.db.execute("UPDATE app_einstellungen SET wert = ?, geaendert = ? WHERE schluessel = ?",
                        (json.dumps(text), _jetzt(), f"kurz_{int(nachricht_id)}"))

    def kurz_lesen(self, nachricht_id: int) -> str | None:
        """Die Zusammenfassung; leer, wenn keine gelang; None, solange offen oder nicht gewünscht."""
        z = self.db.execute("SELECT wert FROM app_einstellungen WHERE schluessel = ?", (f"kurz_{int(nachricht_id)}",)).fetchone()
        return None if z is None or z[0] == "?" else json.loads(z[0])

    def kurz_entfernen(self, nachricht_id: int) -> None:
        self.db.execute("DELETE FROM app_einstellungen WHERE schluessel = ?", (f"kurz_{int(nachricht_id)}",))

    def mitteilung_nachricht(self, nachricht_id: int) -> dict:
        """Eine Nachricht für den Text der Mitteilung (#732), nur für den Betreiber: dazu `kanal` und bei Gruppen ihr Titel."""
        z = self._eins(self._NACHRICHT + " WHERE n.id = ?", nachricht_id)
        u = self.db.execute("SELECT u.art, u.titel, k.kanal FROM unterhaltungen u JOIN konten k ON k.id = u.konto_id WHERE u.id = ?",
                            (z["unterhaltung_id"],)).fetchone()
        return {**self._nachricht_aus(z), "kanal": u["kanal"], "gruppe": u["titel"] if u["art"] == "gruppe" else ""}

    # ---- Gruppen ----------------------------------------------------------------------------------------------
    # Der Abruf kennt die Liste der Gruppen; gespeichert werden nur Nachrichten aus ausgewählten Gruppen (ADR 0002).

    def gruppe_melden(self, konto_id: int, daten: dict) -> dict:
        """Macht eine Gruppe bekannt, ohne Nachrichten: Sie steht danach als „noch nicht entschieden“ da.

        Was die Quelle sonst über sie weiß, merkt sich die Gruppe für ihre Karte (#404): `mitglieder` [{art, wert, name}]
        ohne mich (ersetzt die bisherigen), `personen` (Zahl samt mir, sonst Mitglieder plus eins) und `zuletzt` (die
        jüngste Aktivität zählt). Unbrauchbare Mitglieder fallen weg; ohne Änderung wird nichts geschrieben."""
        daten = _nur(daten, {"kennung", "titel", "mitglieder", "personen", "zuletzt"})
        angaben = self._gruppe_angaben_lesen(daten)
        with self._schreiben() as db:
            konto = self._nachrichten_konto(konto_id)
            gruppe = self._unterhaltung(konto["id"], {**{k: daten[k] for k in ("kennung", "titel") if k in daten}, "art": "gruppe"})
            if gruppe["art"] != "gruppe" and not self._wieder_gruppe(gruppe["id"]):  # schon immer eine andere Unterhaltung
                raise Fehler("unterhaltung_art")
            if angaben:
                bisher = json.loads(gruppe["gruppe_angaben"] or "{}")
                neu = {**bisher, **angaben}
                if bisher.get("zuletzt") and angaben.get("zuletzt"):
                    neu["zuletzt"] = max(bisher["zuletzt"], angaben["zuletzt"])
                if neu != bisher:
                    db.execute("UPDATE unterhaltungen SET gruppe_angaben = ? WHERE id = ?", (json.dumps(neu, ensure_ascii=False), gruppe["id"]))
        return self._gruppe(gruppe["id"])

    def _gruppe_angaben_lesen(self, daten: dict) -> dict:
        angaben = {}
        if daten.get("mitglieder") is not None:
            mitglieder = {}
            for m in _liste(daten["mitglieder"]):
                try:
                    m = _nur(m, {"art", "wert", "name"})
                    art, wert = regeln.kennung_lesen(m.get("art"), m.get("wert"), self.landesvorwahl)
                    name = regeln.text_lesen(m.get("name"), 300, "eingabe", kuerzen=True)
                except Fehler:
                    continue
                if not self._eigen(art, wert):
                    mitglieder.setdefault((art, wert), name)
            angaben["mitglieder"] = [{"art": a, "wert": w, "name": n} for (a, w), n in list(mitglieder.items())[:MITGLIEDER_HOECHSTENS]]
            angaben["personen"] = len(mitglieder) + 1
        personen = daten.get("personen")
        if personen is not None:
            if isinstance(personen, bool) or not isinstance(personen, int) or not 1 <= personen <= _GROESSTE_ZAHL:
                raise Fehler("eingabe")
            angaben["personen"] = personen
        if daten.get("zuletzt") is not None:
            angaben["zuletzt"] = regeln.zeitpunkt_lesen(daten["zuletzt"])
        return angaben

    def _eigen(self, art: str, wert: str) -> bool:
        return self.db.execute("SELECT 1 FROM kennungen WHERE art = ? AND wert = ? AND eigen = 1", (art, wert)).fetchone() is not None

    def gruppe_stand(self, konto_id: int, kennung: str) -> tuple[bool, datetime | None]:
        """Ob die Gruppe zur Kennung der Quelle eingelesen wird (nur bei einem Ja) und der Zeitpunkt ihrer jüngsten
        gespeicherten Nachricht (leer: keine)."""
        z = self.db.execute("SELECT gruppe_ausgewaehlt, letzte_zeit FROM unterhaltungen WHERE konto_id = ? AND quelle_kennung = ?"
                            " AND art = 'gruppe'", (self._nummer(konto_id), kennung)).fetchone()
        return (bool(z and z["gruppe_ausgewaehlt"]), datetime.fromisoformat(z["letzte_zeit"]) if z and z["letzte_zeit"] else None)

    def direkte_nachrichten_um(self, konto_id: int, zeiten: list[datetime]) -> list[dict]:
        """Die gespeicherten Nachrichten direkter Unterhaltungen eines Kontos zu genau diesen Zeitpunkten, je mit Kennung der
        Unterhaltung (`faden`), eigener Kennung, Richtung, `original` und Gegenüber (#8). Damit erkennt ein zweiter Weg, was schon da ist."""
        zeilen = self.db.execute(
            "SELECT u.quelle_kennung AS faden, n.quelle_kennung AS kennung, n.zeit, n.richtung, n.original,"
            " (SELECT json_group_array(json_object('art', k.art, 'wert', k.wert, 'name', k.name)) FROM beteiligte b"
            "  JOIN kennungen k ON k.id = b.kennung_id WHERE b.unterhaltung_id = u.id AND k.eigen = 0) AS gegenueber"
            " FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id WHERE +n.konto_id = ? AND u.art = 'direkt'"
            " AND n.zeit IN (SELECT value FROM json_each(?))",
            (self._nummer(konto_id), json.dumps(sorted({regeln.zeitpunkt_lesen(z) for z in zeiten}))))
        return [{**dict(z), "gegenueber": json.loads(z["gegenueber"])} for z in zeilen]

    def vorlaeufige_uebernehmen(self, konto_id: int, amtliche: list[dict], naehe: timedelta) -> None:
        """Vor dem Aufnehmen, über den ganzen Durchgang: Was schon vorläufig vorliegt (`VORLAEUFIG`, #8), wird zur amtlichen
        Nachricht, statt dass eine zweite entsteht. In derselben direkten Unterhaltung und Richtung gehören zusammen: gleicher Text
        (Leerraum egal) mit höchstens `naehe` Abstand, danach, was in derselben Sekunde übrig bleibt (bearbeitet). Ein anderer Text
        zu anderer Zeit ist eine eigene Nachricht. Der amtliche Text gilt; die Zeit bleibt, damit Erledigtes nicht wieder auftaucht."""
        konto_id = self._nummer(konto_id)
        offen = [{**dict(z), "zeit": datetime.fromisoformat(z["zeit"]), "wort": " ".join(z["text"].split())} for z in self.db.execute(
            "SELECT n.id, n.zeit, n.richtung, n.text, u.quelle_kennung AS faden FROM nachrichten n JOIN unterhaltungen u"
            " ON u.id = n.unterhaltung_id WHERE n.konto_id = ? AND u.art = 'direkt' AND n.original LIKE ? ORDER BY n.zeit, n.id",
            (konto_id, VORLAEUFIG + "%"))]
        if not offen:
            return
        zeiten = {}
        for z in offen:
            zeiten.setdefault((z["faden"], z["richtung"]), []).append(z["zeit"])
        neu = {}
        for roh in amtliche:
            stelle = (roh["unterhaltung"]["kennung"], roh["richtung"])
            if any(abs(roh["zeit"] - zeit) <= naehe for zeit in zeiten.get(stelle, [])) and not self.db.execute(
                    "SELECT 1 FROM nachrichten WHERE konto_id = ? AND quelle_kennung = ? AND original NOT LIKE ?",
                    (konto_id, roh["kennung"], VORLAEUFIG + "%")).fetchone():
                text = regeln.lesbar(roh["text"])
                neu[roh["kennung"]] = {**roh, "faden": stelle[0], "text": text, "wort": " ".join(text[:TEXT_HOECHSTENS].split())}
        paare = _paare(offen, list(neu.values()), ("faden", "richtung", "wort"), naehe)
        vergeben = {z["id"] for z, _ in paare}, {roh["kennung"] for _, roh in paare}
        paare += _paare([z for z in offen if z["id"] not in vergeben[0]], [r for r in neu.values() if r["kennung"] not in vergeben[1]],
                        ("faden", "richtung"), timedelta(0))
        with self._schreiben() as db:
            werte = []
            for z, roh in paare:
                try:
                    von = roh["von"] and self._kennung(roh["von"])
                except regeln.Fehler:  # die amtliche nimmt der Speicher dann auch nicht auf: Die vorläufige bleibt
                    continue
                werte.append((roh["kennung"], roh["original"], roh["text"][:TEXT_HOECHSTENS], int(len(roh["text"]) > TEXT_HOECHSTENS),
                              von and von["id"], z["id"]))
            # Erst alle Kennungen frei machen: Bei gleichen Texten kann eine die bisherige Kennung der nächsten bekommen.
            db.executemany("UPDATE nachrichten SET quelle_kennung = ? WHERE id = ?", [(f"{VORLAEUFIG}{w[-1]}", w[-1]) for w in werte])
            db.executemany("UPDATE nachrichten SET quelle_kennung = ?, original = ?, text = ?, gekuerzt = ?, absender_id = ? WHERE id = ?", werte)

    def gruppe_waehlen(self, unterhaltung_id: int, ausgewaehlt: bool, wer: str = "ich") -> dict:
        """Entscheidet, ob eine Gruppe eingelesen wird. Nach einem Nein kommt nichts Neues hinzu, und Claude bekommt aus
        der Gruppe nichts mehr; die Unterhaltung merkt sich den Zeitpunkt. Das Löschen der schon gespeicherten Nachrichten
        nach 30 Tagen macht `abgewaehlte_gruppen_loeschen`; ein Ja davor nimmt die Abwahl zurück."""
        self._nur_ich(wer)
        wert = _wahr(ausgewaehlt)
        with self._schreiben() as db:
            z = self._eins("SELECT * FROM unterhaltungen WHERE id = ? AND art = 'gruppe'", self._nummer(unterhaltung_id))
            if z["gruppe_ausgewaehlt"] != wert:
                jetzt = _jetzt()
                db.execute("UPDATE unterhaltungen SET gruppe_ausgewaehlt = ?, abgewaehlt_am = ? WHERE id = ?",
                           (wert, "" if wert else jetzt, z["id"]))
                self._vermerken(wer, "unterhaltung", z["id"], "gruppe_gewaehlt", am=jetzt, ausgewaehlt=bool(wert))
        return self._gruppe(z["id"])

    _GRUPPE_SQL = "SELECT u.*, k.kanal FROM unterhaltungen u JOIN konten k ON k.id = u.konto_id WHERE u.art = 'gruppe'"

    def _gruppe(self, unterhaltung_id: int) -> dict:
        return self._gruppe_aus(self._eins(self._GRUPPE_SQL + " AND u.id = ?", unterhaltung_id))

    def _gruppe_aus(self, z) -> dict:
        """Karte einer Gruppe (#404): Kanal, Zahl der Personen samt mir, letzte Aktivität und die Namen der Mitglieder (die
        Person, sonst der Name der Kennung, sonst der der Quelle, sonst die Kennung selbst). Ohne Angaben der Quelle zählen
        die gespeicherten Beteiligten. Die Mitglieder bekommt Claude nicht."""
        wahl = z["gruppe_ausgewaehlt"]
        angaben = json.loads(z["gruppe_angaben"] or "{}") if "gruppe_angaben" in z.keys() else {}
        mitglieder = [self._mitglied_name(m) for m in angaben.get("mitglieder", [])]
        personen = angaben.get("personen")
        if not mitglieder:
            beteiligte = self._kennungen(" JOIN beteiligte b ON b.kennung_id = kn.id WHERE b.unterhaltung_id = ? AND kn.eigen = 0"
                                         " ORDER BY kn.id LIMIT ?", z["id"], MITGLIEDER_HOECHSTENS)
            mitglieder = [(b["person"] or {}).get("name") or b["name"] or b["wert"] for b in beteiligte]
            if personen is None and mitglieder:
                personen = self.db.execute("SELECT COUNT(*) FROM beteiligte WHERE unterhaltung_id = ?", (z["id"],)).fetchone()[0] + 1
        zuletzt = max(filter(None, (angaben.get("zuletzt"), z["letzte_zeit"])), default=None)
        return {"id": z["id"], "konto": z["konto_id"], "kanal": z["kanal"], "titel": z["titel"], "anzahl": z["anzahl"],
                "ausgewaehlt": None if wahl is None else bool(wahl), "abgewaehlt_am": z["abgewaehlt_am"] or None,
                "personen": personen, "zuletzt": zuletzt, "mitglieder": mitglieder}

    def _mitglied_name(self, m: dict) -> str:
        z = self.db.execute("SELECT " + self._KENNUNG_SPALTEN + " WHERE kn.art = ? AND kn.wert = ?", (m["art"], m["wert"])).fetchone()
        kennung = self._kennung_aus(z) if z else None
        return ((kennung and kennung["person"] and kennung["person"]["name"]) or (kennung and kennung["name"]) or m.get("name")
                or m["wert"])

    def gruppen(self, fuer_claude: bool = False) -> list[dict]:
        """Alle bekannten Gruppen mit ihrer Entscheidung: noch nicht entschiedene zuerst, darunter die zuletzt aktive zuerst
        (ohne bekannte Aktivität am Ende); die entschiedenen nach Namen (#404)."""
        zeilen = self.db.execute(self._GRUPPE_SQL + (_FUER_CLAUDE if fuer_claude else "") + " ORDER BY u.id")
        gruppen = sorted((self._gruppe_aus(z) for z in zeilen), key=lambda g: (g["titel"] or ", ".join(g["mitglieder"])).casefold())
        offen = sorted((g for g in gruppen if g["ausgewaehlt"] is None), key=lambda g: g["zuletzt"] or "", reverse=True)  # stabil
        gruppen = offen + [g for g in gruppen if g["ausgewaehlt"] is not None]
        if fuer_claude:
            gruppen = [{k: v for k, v in g.items() if k != "mitglieder"} for g in gruppen]
        return gruppen

    def abgewaehlte_gruppen_loeschen(self, jetzt: datetime | None = None) -> int:
        """Löscht die gespeicherten Nachrichten der Gruppen, die seit mindestens `GRUPPE_FRIST_TAGE` Tagen auf „nicht
        einlesen“ stehen, samt den Einordnungen, die sich nur auf sie stützen. Die Gruppe selbst bleibt (als Entscheidung
        „nicht einlesen“). Gibt die Zahl der geleerten Gruppen zurück; ein zweiter Lauf findet nichts mehr."""
        grenze = ((jetzt or datetime.now(timezone.utc)) - timedelta(days=GRUPPE_FRIST_TAGE)).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self._schreiben() as db:
            gruppen = [z[0] for z in db.execute("SELECT id FROM unterhaltungen WHERE art = 'gruppe' AND gruppe_ausgewaehlt = 0"
                                                " AND abgewaehlt_am != '' AND abgewaehlt_am <= ? AND anzahl > 0", (grenze,))]
            for gruppe in gruppen:
                geloescht = self._nachrichten_loeschen(gruppe)
                db.execute("UPDATE unterhaltungen SET anzahl = 0, erste_zeit = NULL, letzte_zeit = NULL WHERE id = ?", (gruppe,))
                self._vermerken("ich", "unterhaltung", gruppe, "gruppe_geleert", nachrichten=geloescht)
        return len(gruppen)

    def _nachrichten_loeschen(self, unterhaltung_id: int) -> int:
        """Löscht die Nachrichten einer Unterhaltung samt dem, was sich nur auf sie stützt; nur innerhalb einer Änderung aufrufen.
        Akten und Vorgänge merken sich den Verlust selbst (Stufen 41 und 43). Gibt die Zahl der gelöschten Nachrichten zurück."""
        db = self.db
        stuetzen = [z[0] for z in db.execute("SELECT DISTINCT b.einordnung_id FROM belege b JOIN nachrichten n"
                                             " ON n.id = b.nachricht_id WHERE n.unterhaltung_id = ?", (unterhaltung_id,))]
        aus_dieser = " IN (SELECT n.id FROM nachrichten n WHERE n.unterhaltung_id = ?)"
        aussagen = [z[0] for z in db.execute("SELECT DISTINCT aussage_id FROM ueberblick_belege WHERE nachricht_id" + aus_dieser, (unterhaltung_id,))]
        vorschlaege = [z[0] for z in db.execute("SELECT DISTINCT vorschlag_id FROM vorschlag_belege WHERE nachricht_id" + aus_dieser, (unterhaltung_id,))]
        geloescht = db.execute("DELETE FROM nachrichten WHERE unterhaltung_id = ?", (unterhaltung_id,)).rowcount
        # Was Claude aus diesen Nachrichten geschrieben hat, geht mit: Aussagen des Überblicks (samt leer gewordenem
        # Überblick) und die Texte der Vorschläge; ein offener Vorschlag ohne Beleg fällt ganz weg.
        db.executemany("DELETE FROM ueberblick_aussagen WHERE id = ?", [(a,) for a in aussagen])
        db.execute("DELETE FROM einordnungen WHERE art IN ('ueberblick', 'firma_lauf') AND NOT EXISTS"
                   " (SELECT 1 FROM ueberblick_aussagen WHERE einordnung_id = einordnungen.id)")
        for v in vorschlaege:
            db.execute("DELETE FROM vorschlaege WHERE id = ? AND stand = 'offen' AND NOT EXISTS"
                       " (SELECT 1 FROM vorschlag_belege WHERE vorschlag_id = ?)", (v, v))
            db.execute("UPDATE vorschlaege SET text = '' WHERE id = ?", (v,))
        db.execute("DELETE FROM einordnungen WHERE unterhaltung_id = ?", (unterhaltung_id,))
        db.execute("DELETE FROM bewertungen WHERE unterhaltung_id = ?", (unterhaltung_id,))  # die Bewertung stützt sich nur auf diese Nachrichten (#291)
        db.executemany("DELETE FROM einordnungen WHERE id = ? AND NOT EXISTS (SELECT 1 FROM belege WHERE einordnung_id = ?)",
                       [(e, e) for e in stuetzen])
        return geloescht

    # ---- Aufnehmen --------------------------------------------------------------------------------------------

    def _nachrichten_konto(self, konto_id) -> sqlite3.Row:
        konto = self._eins("SELECT * FROM konten WHERE id = ?", self._nummer(konto_id))
        if konto["kanal"] == "kalender":
            raise Fehler("konto_kanal")
        return konto

    def _unterhaltung(self, konto_id: int, angabe) -> sqlite3.Row:
        """Unterhaltung zu einer Angabe {kennung, titel, art}; legt sie an, wenn es sie noch nicht gibt."""
        angabe = _nur(angabe, {"kennung", "titel", "art", "beteiligte"})
        kennung = regeln.text_lesen(angabe.get("kennung"), 1000, "eingabe", pflicht=True)
        titel = regeln.text_lesen(angabe.get("titel"), 300, "eingabe", kuerzen=True)
        art = angabe.get("art", "direkt")
        if art not in regeln.UNTERHALTUNG_ARTEN:
            raise Fehler("unterhaltung_art")
        z = self.db.execute("SELECT * FROM unterhaltungen WHERE konto_id = ? AND quelle_kennung = ?", (konto_id, kennung)).fetchone()
        if z is not None and art == "direkt" and self._gruppe_war_keine(z, angabe.get("beteiligte")):
            z = self._gruppe_zu_direkt(z, titel)
        if z is None:
            nummer = self.db.execute("INSERT INTO unterhaltungen (konto_id, quelle_kennung, titel, art, erstellt) VALUES (?, ?, ?, ?, ?)",
                                     (konto_id, kennung, titel, art, _jetzt())).lastrowid
        elif titel and not z["titel"]:
            self.db.execute("UPDATE unterhaltungen SET titel = ? WHERE id = ?", (titel, z["id"]))
            nummer = z["id"]
        else:
            return z
        return self.db.execute("SELECT * FROM unterhaltungen WHERE id = ?", (nummer,)).fetchone()

    def _gruppe_war_keine(self, z, beteiligte) -> bool:
        """Die Quelle nennt den Chat `z` jetzt einen direkten mit `beteiligte`. Ist die gespeicherte Gruppe dann ein privater Chat (etwa
        eine „Gruppe“ aus mir und einer Person mit zwei Nummern, #404, #774)? Ist etwas entschieden oder gespeichert, nur wenn
        - der Titel aus zwei gleichen Hälften besteht („Mia & Mia“) oder die Quelle dieselbe Kennung oder Person mindestens zweimal
          nennt: Sonst kann es eine Gruppe mit eigenem Namen sein, in der nur noch eine Person ist oder zwei gleich heißen,
        - alle, die je darin geschrieben haben oder als Mitglied gemeldet waren, unter den jetzigen Beteiligten sind (dieselbe Kennung
          oder Person): Sonst sind andere ausgetreten,
        - nicht zwei verschiedene Personen dahinterstehen (zwei gleichen Namens). Eine abgewählte bleibt es immer."""
        if z["art"] != "gruppe" or z["gruppe_ausgewaehlt"] == 0:
            return False
        if z["gruppe_ausgewaehlt"] is None and not z["anzahl"]:
            return True
        jetzt = [k for b in _liste(beteiligte) if (k := self._kennung_nachschlagen(b)) and not (k[2] and k[2]["eigen"])]
        angaben = json.loads(z["gruppe_angaben"] or "{}") if "gruppe_angaben" in z.keys() else {}
        frueher = [(k["art"], k["wert"], k) for k in self.db.execute(
            "SELECT kn.* FROM beteiligte b JOIN kennungen kn ON kn.id = b.kennung_id WHERE b.unterhaltung_id = ? AND kn.eigen = 0", (z["id"],))]
        frueher += [k for m in angaben.get("mitglieder", []) if (k := self._kennung_nachschlagen(m)) and not (k[2] and k[2]["eigen"])]

        def person(k) -> int | None:
            return k[2]["person_id"] if k[2] and k[2]["stand"] in ("sicher", "bestaetigt") else None
        kennungen, personen = {k[:2] for k in jetzt}, {person(k) for k in jetzt} - {None}
        haelften = [h.strip().casefold() for h in z["titel"].split("&")]
        doppelt = len(haelften) == 2 and haelften[0] and haelften[0] == haelften[1]
        dieselbe = len(jetzt) > 1 and (len(kennungen) == 1 or len({person(k) for k in jetzt}) == 1 and bool(personen))
        return bool(jetzt) and bool(doppelt or dieselbe) and len(personen) < 2 and all(k[:2] in kennungen or person(k) in personen for k in frueher)

    def _gruppe_zu_direkt(self, z, titel: str) -> sqlite3.Row:
        """Macht aus einer Gruppe einen direkten Chat; nur innerhalb einer Änderung. Nachrichten, Handgriffe und Vorgänge hängen an der
        Unterhaltung und bleiben. Der Vermerk nennt die jüngste Bewertung: Alle bis dahin kannten den Chat nur als Gruppe, darum
        schätzt Claude seinen Verlauf neu ein (`_bewertung_kannte`, #774). Dazu Auswahl und Titel, für `_wieder_gruppe`."""
        db = self.db
        bis = db.execute("SELECT COALESCE(MAX(id), 0) FROM bewertungen").fetchone()[0] if self._bewertungen else 0
        db.execute("UPDATE unterhaltungen SET art = 'direkt', gruppe_ausgewaehlt = NULL, titel = CASE WHEN ?1 != '' THEN ?1 ELSE titel END"
                   " WHERE id = ?2", (titel, z["id"]))
        if self._bewertungen and len(SCHEMA) >= 36:
            db.execute("DELETE FROM bewertung_versuche WHERE unterhaltung_id = ?", (z["id"],))
        self._vermerken("dienst", "unterhaltung", z["id"], "direkt_geworden", bis_bewertung=bis, ausgewaehlt=z["gruppe_ausgewaehlt"], titel=z["titel"])
        return db.execute("SELECT * FROM unterhaltungen WHERE id = ?", (z["id"],)).fetchone()

    def _wieder_gruppe(self, unterhaltung_id: int) -> bool:
        """Die Quelle nennt einen Chat wieder Gruppe, den `_gruppe_zu_direkt` umgestellt hat (jemand ist beigetreten, #774): Er wird es
        wieder, mit Auswahl und Titel von damals, sonst ginge Neues verloren. Nein, wenn er nie eine Gruppe war; nur innerhalb einer Änderung."""
        v = self.db.execute("SELECT angaben FROM verlauf WHERE gegenstand = 'unterhaltung' AND gegenstand_id = ? AND art = 'direkt_geworden'"
                            " ORDER BY id DESC LIMIT 1", (unterhaltung_id,)).fetchone()
        if v is None:
            return False
        damals = json.loads(v["angaben"])
        self.db.execute("UPDATE unterhaltungen SET art = 'gruppe', gruppe_ausgewaehlt = ?, titel = ? WHERE id = ?",
                        (damals["ausgewaehlt"], damals["titel"], unterhaltung_id))
        self._vermerken("dienst", "unterhaltung", unterhaltung_id, "wieder_gruppe")
        return True

    def chat_direkt_melden(self, konto_id: int, daten: dict) -> bool:
        """Die Quelle führt den Chat {kennung, titel, beteiligte} als direkten, auch ohne neue Nachricht (#774): Steht er hier noch als
        Gruppe, wird er zum direkten Chat, wenn `_gruppe_war_keine` es zulässt. Legt nichts an. Antwort: ob sich etwas geändert hat."""
        daten = _nur(daten, {"kennung", "titel", "beteiligte"})
        sql = "SELECT * FROM unterhaltungen WHERE konto_id = ? AND quelle_kennung = ? AND art = 'gruppe'"
        werte = (self._nummer(konto_id), regeln.text_lesen(daten.get("kennung"), 1000, "eingabe", pflicht=True))
        titel = regeln.text_lesen(daten.get("titel"), 300, "eingabe", kuerzen=True)
        if self.db.execute(sql, werte).fetchone() is None:  # der Normalfall, ohne Änderung
            return False
        with self._schreiben() as db:
            z = db.execute(sql, werte).fetchone()
            if z is None or not self._gruppe_war_keine(z, daten.get("beteiligte")):
                return False
            self._gruppe_zu_direkt(z, titel)
        return True

    def rohnachricht_aufnehmen(self, konto_id: int, roh: dict) -> dict:
        """Nimmt eine Nachricht auf, wie ein Abrufer sie liefert. Dieselbe Nachricht zweimal ändert nichts.

        `roh`: kennung (der Quelle, eindeutig im Konto), unterhaltung {kennung, titel, art, beteiligte}, zeit (mit
        Zeitzone), von {art, wert, name} (leer, wenn die Quelle keinen brauchbaren Absender nennt), an [{art, wert, name,
        rolle}], richtung (nur wenn die Quelle sie selbst weiß; sonst ergibt sie sich aus den eigenen Kennungen),
        betreff, text, original, adresse, anhaenge [{name, art, groesse}], termin_kennung (bei einer Einladung),
        verweise (nur Mail: die Kennungen der Nachrichten, auf die sich diese bezieht, älteste zuerst), liste (nur Mail: ein
        Rundschreiben über eine Liste oder einen Massenversand, nicht bloß an verborgene Empfänger; #704), gesendet_fehlt (nur Mail: „Gesendet“ war
        in diesem Durchgang nicht lesbar; eine Mail mit Verweis auf eine unbekannte kann dann eine Antwort an mich sein).

        Mit `verweise` (auch einer leeren Liste) sucht der Speicher den Gesprächsfaden selbst: Die Nachricht kommt in die
        Unterhaltung, zu der ihre eigene Kennung oder einer ihrer Verweise schon gehört (der jüngste Verweis zählt
        zuerst), sonst beginnt sie eine neue. `unterhaltung` nennt dann keine Kennung, nur Titel und Art.

        `unterhaltung.beteiligte` [{art, wert, name}] nennt, wer außer mir im Chat ist. Ein Abrufer für Chats gibt das
        immer mit: Sonst wüsste der Dienst bei einer eigenen Nachricht ohne Empfänger nicht, an wen sie ging, und die
        Ausnahme „Nicht für Claude“ einer Person griffe erst, wenn sie selbst schreibt.

        Automatisches lehnt der Eingang ab (#704, `_automatisch_abgelehnt`): Es wird gar nicht gespeichert, auch keine Kennung
        und keine Unterhaltung.

        Antwort: {aufgenommen, grund, nachricht, unterhaltung}; grund ist leer, `doppelt`, `automatisch` (nichts gespeichert,
        nachricht und unterhaltung leer) oder `gruppe_nicht_ausgewaehlt` (dann ist nur die Gruppe bekannt, die Nachricht ist
        nicht gespeichert).
        """
        with self._schreiben():
            return self._aufnehmen(self._nachrichten_konto(konto_id), roh)

    def texte_ersetzen(self, konto_id: int, umwandeln) -> int:
        """Setzt bei Nachrichten eines Kontos den Text auf `umwandeln(text)`, wo das etwas ändert (Nacharbeit für
        Bestand, #402); ein leeres Ergebnis ändert nichts. Der Volltext zieht über seinen Auslöser mit. Antwort: Zahl der geänderten."""
        with self._schreiben() as db:
            zeilen = db.execute("SELECT id, text FROM nachrichten WHERE konto_id = ? AND text LIKE '%<%>%'", (konto_id,)).fetchall()
            neu = [(t, i) for i, alt in zeilen if (t := umwandeln(alt)) and t != alt]
            db.executemany("UPDATE nachrichten SET text = ? WHERE id = ?", neu)
        return len(neu)

    def abschnitt_aufnehmen(self, konto_id: int, rohnachrichten: list, marke: dict | None = None) -> dict:
        """Nimmt einen Abschnitt eines Abrufs auf: mehrere Rohnachrichten und die Marke, bis zu der die Quelle damit
        abgeholt ist, als eine Änderung. Alles oder nichts: Bricht der Dienst mittendrin ab, fehlt der ganze Abschnitt,
        und die alte Marke gilt; nach dem Neustart holt der Abrufer ihn noch einmal.

        Antwort: {aufgenommen, doppelt, ergebnisse} mit der Antwort von `rohnachricht_aufnehmen` je Nachricht."""
        rohnachrichten = _liste(rohnachrichten)
        if marke is not None:
            if not isinstance(marke, dict):
                raise Fehler("eingabe")
            try:
                marke_text = json.dumps(marke, ensure_ascii=False, sort_keys=True, allow_nan=False)
            except (TypeError, ValueError):
                raise Fehler("eingabe") from None
            if len(marke_text) > MARKE_HOECHSTENS:
                raise Fehler("eingabe")
        with self._schreiben() as db:
            konto = self._nachrichten_konto(konto_id)
            ergebnisse = [None] * len(rohnachrichten)
            for stelle in self._aelteste_zuerst(rohnachrichten):
                ergebnisse[stelle] = self._aufnehmen(konto, rohnachrichten[stelle])
            self._stil_nach_abruf(ergebnisse)  # neue gesendete Mails: Stilprofile neu (Issue #118)
            if marke is not None and marke_text != konto["marke"]:
                db.execute("UPDATE konten SET marke = ? WHERE id = ?", (marke_text, konto["id"]))
        return {"aufgenommen": sum(e["aufgenommen"] for e in ergebnisse),
                "doppelt": sum(e["grund"] == "doppelt" for e in ergebnisse), "ergebnisse": ergebnisse}

    @staticmethod
    def _aelteste_zuerst(rohnachrichten: list) -> list[int]:
        """Reihenfolge, in der ein Abschnitt aufgenommen wird: älteste Nachricht zuerst (Beeper liefert die neueste zuerst), damit
        eine eigene Nachricht schon da ist, wenn die Antwort darauf kommt (#704). Ist eine Zeit ungültig, bleibt die gelieferte
        Reihenfolge; der Fehler kommt dann beim Aufnehmen."""
        try:
            zeiten = [regeln.zeitpunkt_lesen(roh.get("zeit")) if isinstance(roh, dict) else None for roh in rohnachrichten]
        except Fehler:
            return list(range(len(rohnachrichten)))
        if None in zeiten:
            return list(range(len(rohnachrichten)))
        return sorted(range(len(rohnachrichten)), key=lambda stelle: zeiten[stelle])

    def linkedin_kontakte_aufnehmen(self, konto_id: int, kontakte: dict[str, tuple[str, str]]) -> None:
        """Merkt sich Kontakte: Profil -> (Name, Tag). Ein neuer Name ersetzt den alten; wer an der Quelle fehlt, bleibt.
        Gesucht wird nur für neue und geänderte Kontakte (#490): Alles andere fand die Suche schon beim letzten Abruf oder beim
        Aufnehmen der Person; der Bestand kommt jede Stunde gleich, und alles neu zu suchen hielt den Dienst rund 20 s an."""
        konto_id = self._nummer(konto_id)
        with self._schreiben() as db:
            bisher = {z["profil"]: (z["name"], z["verbunden_am"])
                      for z in db.execute("SELECT profil, name, verbunden_am FROM linkedin_kontakte WHERE konto_id = ?", (konto_id,))}
            neu = {profil: (name, tag) for profil, (name, tag) in kontakte.items() if bisher.get(profil) != (name, tag)}
            db.executemany("INSERT INTO linkedin_kontakte (konto_id, profil, name, verbunden_am, namensschluessel) VALUES (?, ?, ?, ?, ?)"
                           " ON CONFLICT DO UPDATE SET (name, verbunden_am, namensschluessel) ="
                           " (excluded.name, excluded.verbunden_am, excluded.namensschluessel)",
                           [(konto_id, profil, name, tag, regeln.namensschluessel(name)) for profil, (name, tag) in neu.items()])
            # Profile, die schon eine Person aus Nachrichten haben: Passt der Name zu einer anderen, ein Vorschlag.
            for z in db.execute("SELECT DISTINCT person_id FROM kennungen WHERE art = 'linkedin' AND person_id IS NOT NULL"
                                " AND stand IN " + _WIRKSAM + " AND wert IN (SELECT value FROM json_each(?))",
                                (json.dumps(list(neu)),)).fetchall():
                self._vorschlaege_suchen(z["person_id"])

    def linkedin_einladungen_aufnehmen(self, konto_id: int, einladungen: dict[str, tuple[str, str, str]]) -> int:
        """Merkt sich Einladungen: Profil des Gegenübers -> (Richtung, Tag, Notiz). Was schon steht, bleibt, wie es ist; nur eine
        fehlende Notiz oder ein fehlender Tag wird ergänzt (#687). Gibt die Zahl der neuen Profile zurück."""
        konto_id, neu = self._nummer(konto_id), 0
        with self._schreiben() as db:
            for profil, (richtung, tag, notiz) in einladungen.items():
                neu += not db.execute("SELECT 1 FROM linkedin_einladungen WHERE konto_id = ? AND profil = ?", (konto_id, profil)).fetchone()
                db.execute("INSERT INTO linkedin_einladungen (konto_id, profil, richtung, gesendet_am, notiz) VALUES (?, ?, ?, ?, ?)"
                           " ON CONFLICT DO UPDATE SET gesendet_am = IIF(gesendet_am = '', excluded.gesendet_am, gesendet_am),"
                           " notiz = IIF(notiz = '', excluded.notiz, notiz)", (konto_id, profil, richtung, tag, notiz))
        return neu

    def _faden(self, konto_id: int, kennung: str, verweise: list[str]):
        """Die Unterhaltung, zu der eine Mail nach ihren Verweisen gehört, oder nichts.

        Verbindet die Mail mehrere bisher getrennte Unterhaltungen, werden sie eine. Das kommt vor, weil die Ordner
        nacheinander abgeholt werden: Eine Antwort im Eingang bezieht sich auf eine eigene Mail, die erst später aus
        „Gesendet“ kommt. Es bleibt die Unterhaltung mit der ältesten Nachricht; die anderen gibt es danach nicht mehr."""
        gefunden = {}
        for bezug in [*reversed(verweise), kennung]:
            z = self.db.execute("SELECT u.* FROM verweise v JOIN unterhaltungen u ON u.id = v.unterhaltung_id"
                                " WHERE v.konto_id = ? AND v.kennung = ?", (konto_id, bezug)).fetchone()
            if z:
                gefunden.setdefault(z["id"], z)
        if len(gefunden) < 2:
            return next(iter(gefunden.values()), None)
        bleibt = min(gefunden.values(), key=lambda z: (z["erste_zeit"] or "9", z["id"]))["id"]
        db = self.db
        for weg in gefunden:
            if weg == bleibt:
                continue
            db.execute("UPDATE nachrichten SET unterhaltung_id = ? WHERE unterhaltung_id = ?", (bleibt, weg))
            db.execute("INSERT OR IGNORE INTO beteiligte (unterhaltung_id, kennung_id) SELECT ?, kennung_id FROM beteiligte"
                       " WHERE unterhaltung_id = ?", (bleibt, weg))
            db.execute("UPDATE verweise SET unterhaltung_id = ? WHERE unterhaltung_id = ?", (bleibt, weg))
            db.execute("UPDATE einordnungen SET unterhaltung_id = ? WHERE unterhaltung_id = ?", (bleibt, weg))
            db.execute("UPDATE verlauf SET gegenstand_id = ? WHERE gegenstand = 'unterhaltung' AND gegenstand_id = ?", (bleibt, weg))
            db.execute("UPDATE OR IGNORE wartend SET unterhaltung_id = ? WHERE unterhaltung_id = ?", (bleibt, weg))
            db.execute("UPDATE OR IGNORE erledigt SET unterhaltung_id = ? WHERE unterhaltung_id = ?", (bleibt, weg))
            if self._handgriffe:
                db.execute("UPDATE handgriffe SET unterhaltung_id = ? WHERE unterhaltung_id = ?", (bleibt, weg))
            db.execute("UPDATE unterhaltungen SET titel = ? WHERE id = ? AND titel = ''", (gefunden[weg]["titel"], bleibt))
            db.execute("DELETE FROM unterhaltungen WHERE id = ?", (weg,))
        db.execute("UPDATE unterhaltungen SET anzahl = (SELECT COUNT(*) FROM nachrichten WHERE unterhaltung_id = :u),"
                   " erste_zeit = (SELECT MIN(zeit) FROM nachrichten WHERE unterhaltung_id = :u),"
                   " letzte_zeit = (SELECT MAX(zeit) FROM nachrichten WHERE unterhaltung_id = :u) WHERE id = :u", {"u": bleibt})
        return db.execute("SELECT * FROM unterhaltungen WHERE id = ?", (bleibt,)).fetchone()

    def _aufnehmen(self, konto, roh) -> dict:
        """Eine Rohnachricht aufnehmen; nur innerhalb einer Änderung aufrufen."""
        roh = _nur(roh, _ROH_FELDER)
        # Kennungen müssen ganz passen (an ihnen hängt „nicht doppelt“); Inhalte fremder Herkunft werden notfalls gekürzt,
        # damit an einem überlangen Betreff keine ganze Nachricht scheitert.
        kennung = regeln.text_lesen(roh.get("kennung"), 1000, "eingabe", pflicht=True)
        zeit = regeln.zeitpunkt_lesen(roh.get("zeit"))
        richtung = roh.get("richtung")
        if richtung is not None and richtung not in regeln.RICHTUNGEN:
            raise Fehler("richtung")
        betreff = regeln.text_lesen(roh.get("betreff"), 1000, "eingabe", kuerzen=True)
        text = "" if roh.get("text") is None else roh["text"]
        if not isinstance(text, str):
            raise Fehler("eingabe")
        text = regeln.lesbar(text)
        gekuerzt = len(text) > TEXT_HOECHSTENS
        text = text[:TEXT_HOECHSTENS]
        original = regeln.text_lesen(roh.get("original"), 1000, "eingabe")
        adresse = regeln.text_lesen(roh.get("adresse"), 2000, "eingabe")
        termin_kennung = regeln.text_lesen(roh.get("termin_kennung"), 1000, "eingabe")
        automatisch = _wahr(roh.get("automatisch", False))
        liste = _wahr(roh.get("liste", False))
        _wahr(roh.get("gesendet_fehlt", False))
        anhaenge = []
        for anhang in _liste(roh.get("anhaenge")):
            anhang = _nur(anhang, {"name", "art", "groesse"})
            groesse = anhang.get("groesse")
            if groesse is not None and (isinstance(groesse, bool) or not isinstance(groesse, int) or not 0 <= groesse <= _GROESSTE_ZAHL):
                raise Fehler("eingabe")
            anhaenge.append((regeln.text_lesen(anhang.get("name"), 300, "eingabe", kuerzen=True),
                             regeln.text_lesen(anhang.get("art"), 100, "eingabe", kuerzen=True), groesse))
        empfaenger_roh = _liste(roh.get("an"))
        unterhaltung_roh = {"kennung": kennung} if roh.get("unterhaltung") is None else roh["unterhaltung"]
        im_chat_roh = _liste(_nur(unterhaltung_roh, {"kennung", "titel", "art", "beteiligte"}).get("beteiligte"))
        verweise = None
        if roh.get("verweise") is not None:
            if roh.get("unterhaltung") is not None and "kennung" in roh["unterhaltung"]:
                raise Fehler("eingabe")  # entweder nennt die Quelle den Faden selbst oder die Verweise, nicht beides
            verweise = list(dict.fromkeys(regeln.text_lesen(v, 1000, "eingabe", pflicht=True) for v in _liste(roh["verweise"])))
            if len(verweise) > VERWEISE_HOECHSTENS:
                verweise = verweise[:1] + verweise[1 - VERWEISE_HOECHSTENS:]
        db = self.db
        schon = db.execute("SELECT id, unterhaltung_id, richtung, absender_id FROM nachrichten WHERE konto_id = ? AND quelle_kennung = ?",
                           (konto["id"], kennung)).fetchone()
        if schon:
            if verweise is not None and richtung == "ausgehend" and schon["richtung"] != "ausgehend":
                # Dieselbe Mail lag schon im Eingang und kommt jetzt aus „Gesendet“: Sie ist von mir. Ihr Absender ist
                # dann kein Beteiligter mehr, außer er kommt in der Unterhaltung auch sonst vor.
                db.execute("UPDATE nachrichten SET richtung = 'ausgehend' WHERE id = ?", (schon["id"],))
                db.execute(
                    "DELETE FROM beteiligte WHERE unterhaltung_id = :u AND kennung_id = :k AND NOT EXISTS (SELECT 1 FROM nachrichten n"
                    " WHERE n.unterhaltung_id = :u AND ((n.absender_id = :k AND n.richtung = 'eingehend') OR EXISTS"
                    " (SELECT 1 FROM empfaenger e WHERE e.nachricht_id = n.id AND e.kennung_id = :k)))",
                    {"u": schon["unterhaltung_id"], "k": schon["absender_id"]})
            return {"aufgenommen": False, "grund": "doppelt", "nachricht": schon["id"], "unterhaltung": schon["unterhaltung_id"]}
        if self._automatisch_abgelehnt(konto, roh, unterhaltung_roh, kennung, verweise, richtung, betreff, text, automatisch, liste):
            return {"aufgenommen": False, "grund": "automatisch", "nachricht": None, "unterhaltung": None}
        if verweise is None:
            unterhaltung = self._unterhaltung(konto["id"], unterhaltung_roh)
        else:
            unterhaltung = self._faden(konto["id"], kennung, verweise)
            if unterhaltung is None:
                wurzel = verweise[0] if verweise else kennung
                if len(wurzel) > 900:
                    wurzel = hashlib.sha256(wurzel.encode("utf-8", "replace")).hexdigest()
                unterhaltung = self._unterhaltung(konto["id"], {**unterhaltung_roh, "kennung": "faden:" + wurzel})
        if unterhaltung["art"] == "gruppe" and not unterhaltung["gruppe_ausgewaehlt"]:
            return {"aufgenommen": False, "grund": "gruppe_nicht_ausgewaehlt", "nachricht": None, "unterhaltung": unterhaltung["id"]}
        absender = self._kennung(roh["von"]) if roh.get("von") is not None else None
        im_chat = [self._kennung(angabe) for angabe in im_chat_roh]
        empfaenger = {}
        for angabe in empfaenger_roh:
            angabe = dict(_nur(angabe, {"art", "wert", "name", "rolle"}))
            rolle = angabe.pop("rolle", "an")
            if rolle not in regeln.EMPFAENGER_ROLLEN:
                raise Fehler("eingabe")
            z = self._kennung(angabe)
            empfaenger.setdefault(z["id"], (z, rolle))
        # Nennt die Quelle selbst „von mir“, ist der Absender mein eigenes Profil dort und kein Beteiligter.
        von_mir = richtung == "ausgehend" or (richtung is None and bool(absender and absender["eigen"]))
        if richtung is None:
            richtung = "ausgehend" if von_mir else "eingehend"
        nummer = db.execute(
            "INSERT INTO nachrichten (konto_id, unterhaltung_id, quelle_kennung, zeit, richtung, absender_id, betreff, text,"
            " gekuerzt, original, adresse, termin_kennung, aufgenommen" + (", automatisch" if self._zaehlt else "") + ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?"
            + (", ?" if self._zaehlt else "") + ")",
            (konto["id"], unterhaltung["id"], kennung, zeit, richtung, absender and absender["id"], betreff, text, int(gekuerzt),
             original, adresse, termin_kennung, _jetzt()) + ((automatisch,) if self._zaehlt else ())).lastrowid
        for z, rolle in empfaenger.values():
            db.execute("INSERT INTO empfaenger (nachricht_id, kennung_id, rolle) VALUES (?, ?, ?)", (nummer, z["id"], rolle))
        if termin_kennung:
            self._einladungen_verknuepfen(nachricht_id=nummer)
        for name, art, groesse in anhaenge:
            db.execute("INSERT INTO anhaenge (nachricht_id, name, art, groesse) VALUES (?, ?, ?, ?)", (nummer, name, art, groesse))
        dabei = [z["id"] for z in ([] if von_mir or absender is None else [absender]) + [z for z, _ in empfaenger.values()] + im_chat
                 if not z["eigen"]]
        if unterhaltung["art"] == "an_mich" and unterhaltung["anzahl"] and dabei:  # ein anderer kommt dazu: ein Gespräch (#736)
            db.execute("UPDATE unterhaltungen SET art = 'direkt' WHERE id = ?", (unterhaltung["id"],))
        for kennung_id in dabei:
            db.execute("INSERT OR IGNORE INTO beteiligte (unterhaltung_id, kennung_id) VALUES (?, ?)", (unterhaltung["id"], kennung_id))
        # Paket 3: Aus den Beteiligten werden Personen, und der Dienst sucht Gründe für Vorschläge.
        self._kontakte(unterhaltung["art"], dabei, nummer, None if von_mir or absender is None else absender["id"], text)
        db.execute("UPDATE unterhaltungen SET anzahl = anzahl + 1, erste_zeit = min(coalesce(erste_zeit, ?), ?),"
                   " letzte_zeit = max(coalesce(letzte_zeit, ?), ?) WHERE id = ?", (zeit, zeit, zeit, zeit, unterhaltung["id"]))
        if verweise is not None:
            if unterhaltung["erste_zeit"] is not None and zeit < unterhaltung["erste_zeit"]:
                # Diese Mail ist älter als alles, was vom Faden schon da ist (etwa ältere Mails des Fadens im Eingang nach meiner Antwort aus „Gesendet“):
                # Art und Titel des Fadens kommen von seiner ersten Mail, nicht von der zuerst abgeholten.
                titel = regeln.text_lesen(unterhaltung_roh.get("titel"), 300, "eingabe", kuerzen=True)
                db.execute("UPDATE unterhaltungen SET art = ?, titel = CASE WHEN ? != '' THEN ? ELSE titel END WHERE id = ?",
                           (unterhaltung_roh.get("art", "direkt"), titel, titel, unterhaltung["id"]))
            db.executemany("INSERT OR IGNORE INTO verweise (konto_id, kennung, unterhaltung_id) VALUES (?, ?, ?)",
                           [(konto["id"], bezug, unterhaltung["id"]) for bezug in [kennung, *verweise]])
        return {"aufgenommen": True, "grund": "", "nachricht": nummer, "unterhaltung": unterhaltung["id"]}

    def _automatisch_abgelehnt(self, konto, roh, unterhaltung_roh, kennung, verweise, richtung, betreff, text, automatisch, liste) -> bool:
        """Lehnt der Eingang diese Nachricht als automatisch ab (#704)? Mails nur an mich (Art `an_mich`) immer, sonst nur eingehende
        Nachrichten außerhalb von Gruppen. Automatisch ist, was die Abrufer so nennen (Art `automatisch` oder `rundschreiben`,
        Kennzeichen `automatisch`), was die festen Regeln erkennen (`regeln.automatisch_erkannt`) und was ein angelernter Filter
        trifft (Absender, Domain, Betreff-Muster). Geschützt ist, was `_vor_ablehnen_geschuetzt` nennt; eine Antwort auf eine eigene
        Mail, weil der Mail-Abruf „Gesendet“ zuerst holt. Eine Mail ohne lesbaren Absender fehlt nie stillschweigend. Schreibt
        nichts: Was abgelehnt wird, hinterlässt keine Kennung und keine Unterhaltung."""
        if not self.automatisches_ablehnen:
            return False
        # Ungültige Angaben lehnt der Eingang nicht ab: Der gewohnte Weg entscheidet und meldet den Fehler wie vor #704.
        von = self._kennung_nachschlagen(roh["von"]) if roh.get("von") is not None else ("", "", None)
        weitere = [self._kennung_nachschlagen(angabe, rolle=True) for angabe in _liste(roh.get("an"))]
        weitere += [self._kennung_nachschlagen(angabe) for angabe in _liste(unterhaltung_roh.get("beteiligte"))]
        if von is None or None in weitere or unterhaltung_roh.get("art", "direkt") not in regeln.UNTERHALTUNG_ARTEN:
            return False
        if konto["kanal"] == "mail" and roh.get("von") is None:  # kaputte Mail: lieber zeigen als verlieren
            return False
        if unterhaltung_roh.get("art") == "an_mich":  # Mail von mir nur an mich: Bericht eines eigenen Skripts oder Notiz, kein Gespräch
            return True
        art, wert, absender = von
        von_mir = richtung == "ausgehend" or (richtung is None and bool(absender and absender["eigen"]))
        an = weitere[:len(_liste(roh.get("an")))]
        # „Von mir nur an mich“ gilt über alle eigenen Adressen der Instanz, nicht nur über die des einen Postfachs (#736).
        if konto["kanal"] == "mail" and von_mir and unterhaltung_roh.get("art", "direkt") == "direkt" and an and all(
                z is not None and z["eigen"] for _, _, z in an) and not self._fremde_antwortadresse(roh):
            return True
        if unterhaltung_roh.get("art") != "gruppe" and (richtung == "ausgehend" or (richtung is None and absender and absender["eigen"])):
            return self._an_gefilterte(konto, unterhaltung_roh, kennung, verweise, betreff, weitere)
        if richtung == "ausgehend" or unterhaltung_roh.get("art") == "gruppe":
            return False
        dabei = [z for z in [absender, *(z for _, _, z in weitere)] if z is not None and not z["eigen"] and z["person_id"] is not None]
        if any(z["stand"] == "bestaetigt" for z in dabei) or self._vor_ablehnen_geschuetzt(konto, unterhaltung_roh, kennung, verweise, absender):
            return False
        # Ein bekannter Kontakt, den der Dienst selbst angelegt hat (Stand „sicher“), hält eine Rundmail an verborgene Empfänger
        # persönlich wie im Bereich „Persönlich“ (#191), außer hinter ihm steht eine Sammeladresse. Listen und Massenversand (`liste`)
        # hält er nicht, gegen feste Regeln und angelernte Filter zählt nur ein bestätigter.
        bekannt = unterhaltung_roh.get("art") == "rundschreiben" and not liste and any(
            z["stand"] == "sicher" and not regeln.sammeladresse(z["art"], z["wert"]) for z in dabei)
        if (((automatisch or unterhaltung_roh.get("art") in ("automatisch", "rundschreiben")) and not bekannt)
                or regeln.automatisch_erkannt(konto["kanal"], art, wert, betreff, text)):
            # Ohne lesbares „Gesendet“ kann eine unbekannte Mail, auf die diese verweist, meine sein: dann entscheiden nur Filter.
            if not (roh.get("gesendet_fehlt") and self._verweist_auf_unbekanntes(konto, verweise)):
                return True
        if not self._absender_regeln:
            return False
        for r in self.db.execute("SELECT art, kennung_id, muster FROM absender_regeln WHERE aufgehoben IS NULL"):
            if ((r["art"] == "absender" and absender is not None and r["kennung_id"] == absender["id"]
                    and not self._filter_ruht(konto, absender["id"], verweise, betreff, bool(roh.get("gesendet_fehlt"))))
                    or (r["art"] == "domain" and regeln.muster_passt_domain(art, wert, r["muster"]))
                    or (r["art"] == "betreff" and regeln.muster_passt_betreff(betreff, r["muster"]))):
                return True
        return False

    def _angeschrieben(self, kennung_id: int, weiterleitungen: bool) -> bool:
        """Liegt eine eigene Mail an diese Kennung hier (ohne `weiterleitungen` zählen nur andere), oder lief mit ihr ein Gespräch
        (eine Unterhaltung mit ihr als Absender und eigener Nachricht)?"""
        return self.db.execute(
            "SELECT 1 FROM nachrichten a JOIN empfaenger e ON e.nachricht_id = a.id WHERE a.richtung = 'ausgehend' AND e.kennung_id = ?1"
            + ("" if weiterleitungen else _KEINE_WEITERLEITUNG)
            + " UNION ALL SELECT 1 FROM nachrichten a JOIN nachrichten e ON e.unterhaltung_id = a.unterhaltung_id"
            " WHERE a.richtung = 'ausgehend' AND e.richtung = 'eingehend' AND e.absender_id = ?1 LIMIT 1", (kennung_id,)).fetchone() is not None

    def _filter_ruht(self, konto, kennung_id: int, verweise, betreff, gesendet_fehlt: bool) -> bool:
        """Lehnt der Filter eines Absenders diese eingehende Mail trotzdem nicht ab? Ja, wenn er inzwischen angeschrieben wurde
        oder sie ohne lesbares „Gesendet“ auf eine Mail verweist, die hier nicht liegt. Beim Filter an eine Empfängeradresse zählen
        Weiterleitungen nicht als Anschreiben; dafür bleibt jede Antwort (Verweis auf Unbekanntes oder Antwort-Betreff)."""
        an_filter = self.db.execute("SELECT 1 WHERE ? IN (" + _AN_FILTER + ")", (kennung_id,)).fetchone() is not None
        if self._angeschrieben(kennung_id, not an_filter):
            return True
        if an_filter and (betreff or "").lstrip().lower().startswith(_ANTWORT_VORSATZ):
            return True
        return (an_filter or gesendet_fehlt) and self._verweist_auf_unbekanntes(konto, verweise)

    def _an_gefilterte(self, konto, unterhaltung_roh, kennung, verweise, betreff, weitere) -> bool:
        """Eine eigene Weiterleitung, deren fremde Empfänger alle „Nicht persönlich“ an einer Unterhaltung ohne Antwort bekommen haben (#717).
        Sie bleibt, sobald ein Empfänger bestätigter Kontakt oder festgelegt ist oder im Faden schon etwas Eingehendes liegt."""
        if not self._absender_regeln or konto["kanal"] != "mail" or not (betreff or "").lstrip().lower().startswith(_WEITERLEITUNG):
            return False
        fremde = [z for _, _, z in weitere if z is None or not z["eigen"]]
        gefiltert = {r[0] for r in self.db.execute(_AN_FILTER)}
        if not fremde or any(z is None or z["id"] not in gefiltert or (z["person_id"] is not None and z["stand"] == "bestaetigt")
                             for z in fremde):
            return False
        if any(self.db.execute("SELECT 1 FROM persoenliche_absender WHERE kennung_id = ?", (z["id"],)).fetchone()
               or self._angeschrieben(z["id"], False) for z in fremde):
            return False
        for u in self._bestehende(konto, unterhaltung_roh, kennung, verweise):
            if self.db.execute("SELECT 1 FROM nachrichten WHERE unterhaltung_id = ? AND richtung = 'eingehend'", (u["id"],)).fetchone():
                return False
        return True

    def _verweist_auf_unbekanntes(self, konto, verweise) -> bool:
        """Verweist die Mail auf mindestens eine Mail, die hier nicht liegt?"""
        return any(not self.db.execute("SELECT 1 FROM verweise WHERE konto_id = ? AND kennung = ?", (konto["id"], bezug)).fetchone()
                   for bezug in verweise or ())

    def _kennung_nachschlagen(self, angabe, rolle: bool = False):
        """Liest eine Kennung wie `_kennung`, ohne sie anzulegen: (art, wert, Zeile oder None); None, wenn die Angabe ungültig ist.
        Für eine noch unbekannte Zusatzadresse einer eigenen Adresse steht deren Zeile (#368).
        `rolle`: ein Empfänger, der zusätzlich seine Rolle nennen darf."""
        try:
            angabe = _nur(angabe, {"art", "wert", "name", "rolle"} if rolle else {"art", "wert", "name"})
            if angabe.get("rolle", "an") not in regeln.EMPFAENGER_ROLLEN:
                return None
            art, wert = regeln.kennung_lesen(angabe.get("art"), angabe.get("wert"), self.landesvorwahl)
            regeln.text_lesen(angabe.get("name"), 200, "eingabe", kuerzen=True)
        except Fehler:
            return None
        zeile = self.db.execute("SELECT * FROM kennungen WHERE art = ? AND wert = ?", (art, wert)).fetchone()
        return art, wert, zeile or self._eigene_grundform(art, wert)

    def _fremde_antwortadresse(self, roh) -> bool:
        """Soll die Antwort an jemand anderen gehen (Kontaktformular von der eigenen Adresse, #736)?"""
        for wert in _liste(roh.get("antwort_an")):
            z = self._kennung_nachschlagen({"art": "mail", "wert": wert})
            if z is not None and not (z[2] and z[2]["eigen"]):
                return True
        return False

    def _vor_ablehnen_geschuetzt(self, konto, unterhaltung_roh, kennung, verweise, absender) -> bool:
        """Was der Eingang nie als automatisch ablehnt (#704), neben bestätigten Kontakten: eigene und als persönlich festgelegte
        Absender, Gruppen und Unterhaltungen, in denen der Betreiber geschrieben oder „Doch persönlich“ gewählt hat."""
        db = self.db
        if absender is not None and (absender["eigen"] or db.execute("SELECT 1 FROM persoenliche_absender WHERE kennung_id = ?",
                                                                     (absender["id"],)).fetchone()):
            return True
        for u in self._bestehende(konto, unterhaltung_roh, kennung, verweise):
            if u["art"] == "gruppe" or db.execute("SELECT 1 FROM nachrichten WHERE unterhaltung_id = ? AND richtung = 'ausgehend'", (u["id"],)).fetchone():
                return True
            if self._handgriffe and db.execute("SELECT 1 FROM handgriffe WHERE unterhaltung_id = ? AND art = 'doch_persoenlich'"
                                               " AND zurueck IS NULL", (u["id"],)).fetchone():
                return True
        return False

    def _bestehende(self, konto, unterhaltung_roh, kennung, verweise) -> list:
        """Die schon gespeicherten Unterhaltungen (id, art), zu denen eine Rohnachricht gehört."""
        if verweise is None:
            quelle = regeln.text_lesen(unterhaltung_roh.get("kennung"), 1000, "eingabe", pflicht=True)
            return self.db.execute("SELECT id, art FROM unterhaltungen WHERE konto_id = ? AND quelle_kennung = ?", (konto["id"], quelle)).fetchall()
        return self.db.execute("SELECT DISTINCT u.id, u.art FROM verweise v JOIN unterhaltungen u ON u.id = v.unterhaltung_id"
                               " WHERE v.konto_id = ? AND v.kennung IN (SELECT value FROM json_each(?))",
                               (konto["id"], json.dumps([kennung, *verweise]))).fetchall()

    def termin_aufnehmen(self, konto_id: int, roh: dict) -> dict:
        """Nimmt einen Termin aus einem Kalender-Konto auf (nur Ablage; die Verknüpfung mit Nachrichten kommt mit Paket 6).

        `roh`: kennung (Termin-Kennung des Kalenders), folge (nur bei Serien: was diesen einen Termin der Serie
        kennzeichnet, etwa sein ursprünglicher Beginn), titel, beginn, ende (mit Zeitzone; bei ganztags=True Tage als
        JJJJ-MM-TT, das Ende ist der letzte Tag selbst), ort, veranstalter {art, wert, name}, teilnehmer [{art, wert, name, zusage}],
        abgesagt (bleibt gespeichert, `termine` liefert ihn nicht; ohne Angabe gilt er als nicht abgesagt). zusage: ZUSAGEN oder None.
        Derselbe Termin unverändert ändert nichts; mit anderen Angaben (auch nur einer anderen Zusage) wird er aktualisiert.
        Antwort: {aufgenommen, grund, termin}; grund ist leer (neu), `geaendert` oder `unveraendert`.
        """
        roh = _nur(roh, _TERMIN_FELDER)
        kennung = regeln.text_lesen(roh.get("kennung"), 1000, "eingabe", pflicht=True)
        folge = regeln.text_lesen(roh.get("folge"), 100, "eingabe")
        titel = regeln.text_lesen(roh.get("titel"), 500, "eingabe", kuerzen=True)
        ort = regeln.text_lesen(roh.get("ort"), 500, "eingabe", kuerzen=True)
        ganztags = _wahr(roh.get("ganztags", False))
        abgesagt = _wahr(roh.get("abgesagt", False))
        lesen = regeln.tag_lesen if ganztags else regeln.zeitpunkt_lesen
        beginn = lesen(roh.get("beginn"))
        ende = lesen(roh.get("ende")) if roh.get("ende") is not None else beginn
        if ende < beginn:
            raise Fehler("zeitraum")
        with self._schreiben() as db:
            konto = self._eins("SELECT * FROM konten WHERE id = ?", self._nummer(konto_id))
            if konto["kanal"] != "kalender":
                raise Fehler("konto_kanal")
            veranstalter = self._kennung(roh["veranstalter"])["id"] if roh.get("veranstalter") is not None else None
            teilnehmer = self._teilnehmer_angaben(roh.get("teilnehmer"))
            neu = (titel, beginn, ende, ganztags, ort, veranstalter, abgesagt)
            alt = db.execute("SELECT * FROM termine WHERE konto_id = ? AND quelle_kennung = ? AND folge = ?",
                             (konto["id"], kennung, folge)).fetchone()
            jetzt = _jetzt()
            if alt is None:
                nummer = db.execute(
                    "INSERT INTO termine (konto_id, quelle_kennung, folge, titel, beginn, ende, ganztags, ort, veranstalter_id, abgesagt, aufgenommen, geaendert)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (konto["id"], kennung, folge, *neu, jetzt, jetzt)).lastrowid
                grund = ""
            else:
                nummer = alt["id"]
                bisher = [tuple(z) for z in db.execute("SELECT kennung_id, zusage FROM teilnehmer WHERE termin_id = ? AND quelle = 'kalender' ORDER BY kennung_id", (nummer,))]
                if neu == tuple(alt[s] for s in ("titel", "beginn", "ende", "ganztags", "ort", "veranstalter_id", "abgesagt")) and bisher == teilnehmer:
                    return {"aufgenommen": False, "grund": "unveraendert", "termin": nummer}
                db.execute("UPDATE termine SET titel = ?, beginn = ?, ende = ?, ganztags = ?, ort = ?, veranstalter_id = ?, abgesagt = ?, geaendert = ?"
                           " WHERE id = ?", (*neu, jetzt, nummer))
                db.execute("DELETE FROM teilnehmer WHERE termin_id = ? AND quelle = 'kalender'", (nummer,))
                grund = "geaendert"
            db.executemany("INSERT INTO teilnehmer (termin_id, kennung_id, zusage) VALUES (?, ?, ?) ON CONFLICT (termin_id, kennung_id)"
                           " DO UPDATE SET quelle = 'kalender', zusage = excluded.zusage", [(nummer, k, z) for k, z in teilnehmer])
            self._einladungen_verknuepfen(termin_id=nummer)
            self._buchungslink_verknuepfen(nummer)
        return {"aufgenommen": True, "grund": grund, "termin": nummer}

    def _teilnehmer_angaben(self, angaben) -> list[tuple[int, str | None]]:
        """(Kennung, Zusage) je Teilnehmer eines Termins, nach Kennung sortiert; bei doppelter Kennung gilt die erste
        Angabe. Eine Zusage außerhalb von ZUSAGEN (None heißt unbekannt) lehnt er mit `eingabe` ab."""
        teilnehmer: dict[int, str | None] = {}
        for angabe in _liste(angaben):
            zusage = angabe.get("zusage") if isinstance(angabe, dict) else None
            if zusage is not None and zusage not in ZUSAGEN:
                raise Fehler("eingabe")
            if isinstance(angabe, dict):
                angabe = {k: v for k, v in angabe.items() if k != "zusage"}
            teilnehmer.setdefault(self._kennung(angabe)["id"], zusage)
        return sorted(teilnehmer.items())

    def _einladungen_verknuepfen(self, termin_id: int | None = None, nachricht_id: int | None = None) -> None:
        """Verbindet Termine und Nachrichten mit derselben Termin-Kennung (einer der beiden ist angegeben): Die Herkunft ist
        „sicher“ (Grundlage `einladung`, vom Dienst), und der Absender und die Empfänger der Mail sind Teilnehmer. Eine
        schon vorhandene Zeile (auch eine verworfene oder bestätigte) bleibt, nur eine vermutete wird sicher. Nur innerhalb
        einer Änderung aufrufen."""
        db = self.db
        paare = db.execute(
            "SELECT t.id AS termin, n.id AS nachricht, n.absender_id FROM termine t JOIN nachrichten n ON n.termin_kennung = t.quelle_kennung"
            " WHERE n.termin_kennung != '' AND (t.id = ? OR n.id = ?)", (termin_id, nachricht_id)).fetchall()
        jetzt = _jetzt()
        for p in paare:
            db.execute("INSERT INTO herkunft (termin_id, nachricht_id, stufe, grundlage, wer, am) VALUES (?, ?, 'sicher', 'einladung', 'dienst', ?)"
                       " ON CONFLICT (termin_id, nachricht_id) DO UPDATE SET stufe = 'sicher', grundlage = 'einladung', wer = 'dienst', am = excluded.am"
                       " WHERE herkunft.stufe = 'vermutet'", (p["termin"], p["nachricht"], jetzt))
            db.execute("INSERT OR IGNORE INTO teilnehmer (termin_id, kennung_id, quelle)"
                       " SELECT ?, kennung_id, 'einladung' FROM (SELECT ? AS kennung_id WHERE ? IS NOT NULL UNION"
                       " SELECT kennung_id FROM empfaenger WHERE nachricht_id = ?)", (p["termin"], p["absender_id"], p["absender_id"], p["nachricht"]))

    def _buchungslink_verknuepfen(self, termin_id: int) -> bool:
        """Feste Regel (#451, Nulllinie): Ein einmaliger Termin des Betreibers, dessen Titel in der Klammer am Ende den Namen
        eines Teilnehmers trägt (so legt eine Buchungsseite ihn an), bekommt als vermutete Herkunft (Grundlage `buchungslink`,
        vom Dienst) die letzte Mail des Betreibers an diese Person mit dem Link einer Buchungsseite, höchstens 120 Tage vor
        Beginn und an höchstens drei Personen außer ihm. Nur ohne andere Herkunft und ohne frühere Regel-Vermutung (auch keine verworfene).
        Nur innerhalb einer Änderung aufrufen. Antwort: ob eine Herkunft entstand."""
        db = self.db
        t = db.execute("SELECT t.* FROM termine t JOIN kennungen v ON v.id = t.veranstalter_id AND v.eigen = 1"
                       " WHERE t.id = ? AND t.folge = '' AND t.abgesagt = 0 AND t.ganztags = 0 AND NOT EXISTS"
                       " (SELECT 1 FROM herkunft h WHERE h.termin_id = t.id AND (h.stufe != 'verworfen' OR h.grundlage = 'buchungslink'))",
                       (termin_id,)).fetchone()
        if t is None:
            return False
        gebucht = [z["id"] for z in db.execute(
            "SELECT k.id, k.name, p.name AS person FROM teilnehmer x JOIN kennungen k ON k.id = x.kennung_id AND k.eigen = 0"
            " LEFT JOIN personen p ON p.id = k.person_id WHERE x.termin_id = ?", (termin_id,))
            if regeln.gebucht_von(t["titel"], (z["name"], z["person"]))]
        if not gebucht:
            return False
        try:
            frueheste = (datetime.fromisoformat(t["beginn"].replace("Z", "+00:00")) - timedelta(days=120)).strftime("%Y-%m-%dT%H:%M:%SZ")
        except (OverflowError, ValueError):  # ein Beginn in den ersten Tagen des Jahres 1
            return False
        marken = ",".join("?" * len(gebucht))
        for n in db.execute(
                "SELECT n.id, n.text FROM nachrichten n WHERE n.richtung = 'ausgehend' AND n.zeit < ? AND n.zeit >= ? AND n.id IN"
                " (SELECT e.nachricht_id FROM empfaenger e JOIN kennungen k ON k.id = e.kennung_id WHERE k.id IN (" + marken + ")"
                "  OR (k.stand IN ('sicher', 'bestaetigt') AND k.person_id IN (SELECT person_id FROM kennungen WHERE id IN (" + marken + "))))"
                " AND (SELECT COUNT(*) FROM empfaenger e JOIN kennungen k ON k.id = e.kennung_id WHERE e.nachricht_id = n.id AND k.eigen = 0) <= 3"
                " ORDER BY n.zeit DESC, n.id DESC", (t["beginn"], frueheste, *gebucht, *gebucht)):
            if regeln.buchungslink(n["text"]):
                db.execute("INSERT INTO herkunft (termin_id, nachricht_id, stufe, grundlage, wer, am) VALUES (?, ?, 'vermutet', 'buchungslink', 'dienst', ?)",
                           (termin_id, n["id"], _jetzt()))
                self._vermerken("dienst", "termin", termin_id, "herkunft_vermutet", nachricht=n["id"])
                return True
        return False

    def buchungslinks_bewerten(self) -> dict:
        """Wendet die Regel `buchungslink` auf alle Termine mit Beteiligten an (Bestand neu bewerten, #451); zweimal ändert
        nichts. Antwort (nur Zahlen): {termine, neu, unbekannt_vorher, unbekannt_nachher} über die nicht abgesagten Termine
        mit mindestens einem anderen Teilnehmer."""
        mit_anderen = ("FROM termine t WHERE t.abgesagt = 0 AND EXISTS (SELECT 1 FROM teilnehmer x JOIN kennungen k ON k.id = x.kennung_id"
                       " WHERE x.termin_id = t.id AND k.eigen = 0)")
        unbekannt = ("SELECT COUNT(*) " + mit_anderen +
                     " AND NOT EXISTS (SELECT 1 FROM herkunft h WHERE h.termin_id = t.id AND h.stufe != 'verworfen')")
        with self._schreiben() as db:
            nummern = [z[0] for z in db.execute("SELECT t.id " + mit_anderen)]
            vorher = db.execute(unbekannt).fetchone()[0]
            neu = sum(self._buchungslink_verknuepfen(n) for n in nummern)
            nachher = db.execute(unbekannt).fetchone()[0]
        return {"termine": len(nummern), "neu": neu, "unbekannt_vorher": vorher, "unbekannt_nachher": nachher}

    def herkunft_entscheiden(self, herkunft_id: int, bestaetigen: bool, wer: str = "ich") -> dict:
        """Der Betreiber bestätigt eine vermutete Herkunft oder verwirft eine vermutete, sichere oder bestätigte.
        Schon Verworfenes und zweimal Bestätigtes lehnt er ab (`herkunft_entschieden`), eine sichere braucht keine
        Bestätigung (`herkunft_stufe`). Verworfenes kommt nicht wieder, auch nicht durch eine neue Einladung. Antwort: {id, termin, stufe}."""
        self._nur_ich(wer)
        bestaetigen = bool(_wahr(bestaetigen))
        with self._schreiben() as db:
            h = self._eins("SELECT * FROM herkunft WHERE id = ?", self._nummer(herkunft_id))
            if h["stufe"] == "verworfen" or (bestaetigen and h["stufe"] == "bestaetigt"):
                raise Fehler("herkunft_entschieden")
            if bestaetigen and h["stufe"] != "vermutet":
                raise Fehler("herkunft_stufe")
            stufe = "bestaetigt" if bestaetigen else "verworfen"
            db.execute("UPDATE herkunft SET stufe = ?, wer = ?, am = ? WHERE id = ?", (stufe, wer, _jetzt(), h["id"]))
            self._vermerken(wer, "termin", h["termin_id"], "herkunft_" + stufe, nachricht=h["nachricht_id"])
        return {"id": h["id"], "termin": h["termin_id"], "stufe": stufe}

    def herkunft_vorschlagen(self, termin_id: int, belege, wer: str = "claude") -> dict:
        """Claude vermutet, dass Nachrichten der Anlass eines Termins sind: nur mit Beleg (Nummern von Nachrichten, die
        Claude sehen darf, sonst `beleg_fehlt` oder `beleg_unbekannt`; verborgene klingen wie nicht vorhandene) und nur für
        einen Termin, den Claude sehen darf. Neu entsteht die Stufe `vermutet`; eine vorhandene Herkunft (sicher, bestätigt,
        verworfen, schon vermutet) bleibt unverändert. Antwort: {termin, herkunft: [{id, nachricht, stufe, neu}]}."""
        if wer != "claude":
            raise Fehler("eingabe")
        belege = self._belege_lesen(belege)
        ergebnis = []
        with self._schreiben() as db:
            termin = self._eins("SELECT t.id FROM termine t JOIN konten k ON k.id = t.konto_id WHERE t.id = ?" + _FUER_CLAUDE_TERMIN,
                                self._nummer(termin_id))["id"]
            self._belege_pruefen(db, belege)
            for nachricht in belege:
                alt = db.execute("SELECT id, stufe FROM herkunft WHERE termin_id = ? AND nachricht_id = ?", (termin, nachricht)).fetchone()
                if alt is None:
                    nummer = db.execute("INSERT INTO herkunft (termin_id, nachricht_id, stufe, grundlage, wer, am) VALUES (?, ?, 'vermutet', 'vermutung', ?, ?)",
                                        (termin, nachricht, wer, _jetzt())).lastrowid
                    self._vermerken(wer, "termin", termin, "herkunft_vermutet", nachricht=nachricht)
                ergebnis.append({"id": nummer if alt is None else alt["id"], "nachricht": nachricht,
                                 "stufe": "vermutet" if alt is None else alt["stufe"], "neu": alt is None})
        return {"termin": termin, "herkunft": ergebnis}

    def _herkunft(self, termin_id: int, fuer_claude: bool) -> list[dict]:
        """Die Herkunft eines Termins ohne Verworfenes, mit der Nachricht als Beleg; für Claude nur aus Unterhaltungen, die er sehen darf."""
        sql = ("SELECT h.*, n.zeit, n.betreff, n.unterhaltung_id, n.richtung, k.kanal AS kanal, kn.art AS von_art, kn.wert AS von_wert,"
               " kn.name AS von_name, kn.eigen AS von_eigen, kn.stand AS von_stand, kn.person_id AS von_person_id, p.name AS von_person_name"
               " FROM herkunft h JOIN nachrichten n ON n.id = h.nachricht_id"
               " JOIN unterhaltungen u ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id"
               " LEFT JOIN kennungen kn ON kn.id = n.absender_id LEFT JOIN personen p ON p.id = kn.person_id"
               " WHERE h.termin_id = ? AND h.stufe != 'verworfen'" + (_FUER_CLAUDE if fuer_claude else "") + " ORDER BY n.zeit, h.id")
        return [{"id": z["id"], "stufe": z["stufe"], "grundlage": z["grundlage"], "wer": z["wer"], "am": z["am"],
                 "nachricht": {"id": z["nachricht_id"], "zeit": z["zeit"], "betreff": z["betreff"], "unterhaltung": z["unterhaltung_id"],
                               "kanal": z["kanal"], "richtung": z["richtung"], "von": self._kennung_aus(z, "von_")}}
                for z in self.db.execute(sql, (termin_id,))]

    def termine_abgleichen(self, konto_id: int, behalten: set[tuple[str, str]], von: str, bis: str) -> int:
        """Entfernt die Termine eines Kalender-Kontos, die zwischen `von` und `bis` (Zeitpunkte mit Zone) beginnen und an der
        Quelle nicht mehr stehen (`behalten`: Paare aus Kennung und folge). Was außerhalb des Zeitraums liegt, bleibt.
        Liefert die Zahl der entfernten Termine."""
        with self._schreiben() as db:
            konto = self._eins("SELECT * FROM konten WHERE id = ?", self._nummer(konto_id))
            if konto["kanal"] != "kalender":
                raise Fehler("konto_kanal")
            weg = [(z["id"],) for z in db.execute("SELECT id, quelle_kennung, folge FROM termine WHERE konto_id = ? AND beginn >= ? AND beginn < ?",
                                                    (konto["id"], regeln.zeitpunkt_lesen(von), regeln.zeitpunkt_lesen(bis)))
                   if (z["quelle_kennung"], z["folge"]) not in behalten]
            db.executemany("DELETE FROM termine WHERE id = ?", weg)
        return len(weg)

    _SCHREIBZUSTAND_FELDER = ("adresse", "etag", "pruefwert", "fehler")

    def schreibzustand(self, konto_id: int, kennung: str, folge: str) -> dict | None:
        """Schreibzustand eines Termins (#76): {kennung, folge, adresse, etag, pruefwert, zeit, fehler} oder None."""
        z = self.db.execute("SELECT * FROM schreibzustaende WHERE konto_id = ? AND kennung = ? AND folge = ?",
                            (self._nummer(konto_id), kennung, folge)).fetchone()
        return None if z is None else {s: z[s] for s in ("kennung", "folge", *self._SCHREIBZUSTAND_FELDER, "zeit")}

    def schreibzustaende(self, konto_id: int) -> list[dict]:
        """Alle Schreibzustände eines Kontos, nach Kennung und folge."""
        zeilen = self.db.execute("SELECT kennung, folge FROM schreibzustaende WHERE konto_id = ? ORDER BY kennung, folge",
                                 (self._nummer(konto_id),)).fetchall()
        return [self.schreibzustand(konto_id, z["kennung"], z["folge"]) for z in zeilen]

    def schreibzustand_setzen(self, konto_id: int, kennung: str, folge: str, **felder) -> None:
        """Setzt die genannten Felder (adresse, etag, pruefwert, fehler) und die Zeit; nicht genannte bleiben."""
        if not felder or set(felder) - set(self._SCHREIBZUSTAND_FELDER):
            raise Fehler("eingabe")
        werte = {s: regeln.text_lesen(w, 2000, "eingabe") for s, w in felder.items()}
        kennung = regeln.text_lesen(kennung, 1000, "eingabe", pflicht=True)
        folge = regeln.text_lesen(folge, 100, "eingabe")
        with self._schreiben() as db:
            konto = self._eins("SELECT * FROM konten WHERE id = ?", self._nummer(konto_id))
            if konto["kanal"] != "kalender":
                raise Fehler("konto_kanal")
            spalten = ", ".join(werte)
            db.execute(f"INSERT INTO schreibzustaende (konto_id, kennung, folge, zeit, {spalten}) VALUES (?, ?, ?, ?{', ?' * len(werte)})"
                       f" ON CONFLICT (konto_id, kennung, folge) DO UPDATE SET zeit = excluded.zeit"
                       + "".join(f", {s} = excluded.{s}" for s in werte), (konto["id"], kennung, folge, _jetzt(), *werte.values()))

    def schreibzustand_entfernen(self, konto_id: int, kennung: str, folge: str) -> None:
        """Löscht den Schreibzustand eines einzelnen Termins (etwa wenn der Termin an der Quelle verschwunden ist)."""
        with self._schreiben() as db:
            db.execute("DELETE FROM schreibzustaende WHERE konto_id = ? AND kennung = ? AND folge = ?", (self._nummer(konto_id), kennung, folge))

    def schreibzustand_loeschen(self, konto_id: int) -> None:
        """Löscht alle Schreibzustände eines Kontos (etwa wenn der Schalter auf nein steht)."""
        with self._schreiben() as db:
            db.execute("DELETE FROM schreibzustaende WHERE konto_id = ?", (self._nummer(konto_id),))

    # ---- Lesen ------------------------------------------------------------------------------------------------

    def _kennungen(self, sql: str, *werte) -> list[dict]:
        return [self._kennung_aus(z) for z in self.db.execute("SELECT " + self._KENNUNG_SPALTEN + sql, werte)]

    def _titel(self, unterhaltung_id: int, z) -> str:
        """Der Titel zum Anzeigen: Bei einem direkten Chat ist er der Name aus der Quelle, auch der ohne Firmenzusatz (#747)."""
        if z["art"] != "direkt" or z["kanal"] == "mail" or not z["titel"]:
            return z["titel"]
        p = self.db.execute("SELECT p.id, p.name FROM beteiligte b JOIN kennungen kn ON kn.id = b.kennung_id AND kn.eigen = 0 JOIN personen p"
                            " ON p.id = kn.person_id WHERE b.unterhaltung_id = ? AND kn.name = ? AND kn.stand IN " + _WIRKSAM, (unterhaltung_id, z["titel"])).fetchone()
        if p is None or p["name"] == z["titel"] or not z["titel"].strip("'\"„“").startswith(p["name"]):
            return z["titel"]
        firmen = [f["name"] for f in self.person_firmen(p["id"])]
        adressen = [k[0] for k in self.db.execute("SELECT wert FROM kennungen WHERE art = 'mail' AND person_id = ? AND stand IN " + _WIRKSAM, (p["id"],))]
        return p["name"] if regeln.ohne_firmenzusatz(z["titel"], firmen, adressen) == p["name"] else z["titel"]

    def _unterhaltung_aus(self, z, fuer_claude: bool = False, jetzt: str | None = None) -> dict:
        """Kopf einer Unterhaltung; `wichtig` (#207) nur für den Betreiber, nie für Claude."""
        beteiligte = self._kennungen(" JOIN beteiligte b ON b.kennung_id = kn.id WHERE b.unterhaltung_id = ?"
                                     " ORDER BY kn.id LIMIT ?", z["id"], BETEILIGTE_HOECHSTENS)
        anzahl = self.db.execute("SELECT COUNT(*) FROM beteiligte WHERE unterhaltung_id = ?", (z["id"],)).fetchone()[0]
        letzte = self.db.execute("SELECT id, zeit, richtung, betreff, text, adresse FROM nachrichten WHERE unterhaltung_id = ?"
                                 " ORDER BY zeit DESC, id DESC LIMIT 1", (z["id"],)).fetchone()
        zaehlt = letzte and self._bezug(z["id"])
        wahl = z["gruppe_ausgewaehlt"]
        return {
            "id": z["id"], "titel": self._titel(z["id"], z), "art": z["art"],
            "konto": {"id": z["konto_id"], "kanal": z["kanal"], "bezeichnung": z["bezeichnung"]},
            "gruppe_ausgewaehlt": None if wahl is None else bool(wahl), "persoenlich": self._persoenlich_grund(z),
            "erste_zeit": z["erste_zeit"], "letzte_zeit": z["letzte_zeit"], "anzahl": z["anzahl"],
            "beteiligte": beteiligte, "beteiligte_anzahl": anzahl, "gegenueber": self._gegenueber(z["id"]),
            "wartend": bool(zaehlt and self.db.execute("SELECT 1 FROM wartend WHERE unterhaltung_id = ? AND nachricht_id = ?",
                                                       (z["id"], zaehlt["id"])).fetchone()),
            "erledigt": bool(zaehlt and self._erledigt(z["id"], zaehlt["id"])),
            "spaeter": self._spaeter_marke(z["id"], jetzt),
            "letzte": letzte and {"id": letzte["id"], "zeit": letzte["zeit"], "richtung": letzte["richtung"],
                                  "auszug": _auszug(letzte["text"] or letzte["betreff"]), "adresse": letzte["adresse"]},
            "kurzfassung": {"regel": self._kurzfassung_regel(z, letzte, z["kanal"], jetzt),
                            "claude": self._kurzfassung_claude(z["id"])},
        } | ({} if fuer_claude else {"wichtig": self._wichtig(z["id"]), "bewertung": self._bewertung_aktuell(z["id"]),
                                   "entwurf_bereit": self._entwurf_bereit(z["id"]),
                                   "claude_sieht": self._claude_sieht(z["id"]), "vorgang": self._vorgang_marke(z["id"])})

    def _kurzfassung_regel(self, z, n, kanal: str, jetzt: str | None) -> dict:
        """`regeln.kurzfassung` aus der neuesten Nachricht `n`. Die Marke „frage“ verfällt wie „wartet auf dich“ nach `offen_tage`
        (#754); die Oberfläche bekommt nur dieses Ergebnis."""
        kurz = regeln.kurzfassung(z["titel"] or (n and n["betreff"]) or "", (n and n["text"]) or "", kanal,
                                  n["richtung"] if n else "eingehend", z["art"])
        if kurz["marke"] == "frage" and n["zeit"] < regeln.offen_seit(jetzt or _jetzt(), self.offen_tage):
            kurz["marke"] = ""
        return kurz

    def _vorgang_marke(self, unterhaltung_id: int) -> dict | None:
        """Die Marke „Vorgang“ für den Betreiber (#310): der Vorgang, den der neueste geltende Extrakt der Unterhaltung nennt. Nennt der
        neueste keinen, gibt es keine Marke (#615: ein Gruß zu Weihnachten zeigt nicht den Vorgang aus dem Mai). Nur was Claude sehen darf
        und was gilt (nicht ersetzt); sonst nichts. {id, name}."""
        if not self._wissen or not self._kann_haben("vorgang", unterhaltung_id):
            return None
        e = self.db.execute(
            "SELECT e.id, e.vorgang_id FROM extrakte e JOIN nachrichten n ON n.id = e.nachricht_id JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
            " JOIN konten k ON k.id = u.konto_id WHERE u.id = ? AND e.stand = 'gilt'" + _FUER_CLAUDE + " ORDER BY n.zeit DESC, n.id DESC, e.id DESC LIMIT 1",
            (unterhaltung_id,)).fetchone()
        if e is None or e["vorgang_id"] is None:
            return None
        z = self.db.execute("SELECT v.id, v.name FROM vorgaenge v WHERE v.id = ?" + self._VORGANG_SICHTBAR, (e["vorgang_id"],)).fetchone()
        return z and {"id": z["id"], "name": z["name"]}

    def _extrakt_anzeige(self, nachricht_id: int) -> dict | None:
        """Der Auszug einer Nachricht für den Betreiber (#310, ✦): der geltende Extrakt, nur wenn Claude die Nachricht sehen darf."""
        if not self._wissen:
            return None
        z = self.db.execute(
            "SELECT e.text FROM extrakte e JOIN nachrichten n ON n.id = e.nachricht_id JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
            " JOIN konten k ON k.id = u.konto_id WHERE e.nachricht_id = ? AND e.stand = 'gilt'" + _FUER_CLAUDE + " ORDER BY e.id DESC LIMIT 1",
            (nachricht_id,)).fetchone()
        return z and {"text": z["text"]}

    def _claude_sieht(self, unterhaltung_id: int) -> bool:
        """Darf Claude die Unterhaltung sehen (nicht ausgenommen)? Nur für den Betreiber, für den Hinweis in der Zeile (#293)."""
        try:
            self._unterhaltung_zeile(unterhaltung_id, True)
        except Fehler:
            return False
        return True

    def _gegenueber(self, unterhaltung_id: int) -> dict | None:
        """Wer in einer Unterhaltung das Gegenüber ist (#301): der Absender der letzten eingehenden Nachricht, sonst der
        Empfänger („an“) der letzten ausgehenden. Nicht die erste Beteiligte: In einer Mail mit Kopien käme sonst eine
        Person in Kopie zuerst. Dieselbe Form wie ein Eintrag in `beteiligte`; nichts, wenn niemand Fremdes dabei ist."""
        z = self.db.execute("SELECT " + self._KENNUNG_SPALTEN + " JOIN nachrichten n ON n.absender_id = kn.id WHERE n.unterhaltung_id = ?"
                            " AND n.richtung = 'eingehend' AND kn.eigen = 0 ORDER BY n.zeit DESC, n.id DESC LIMIT 1", (unterhaltung_id,)).fetchone()
        if z is None:
            z = self.db.execute("SELECT " + self._KENNUNG_SPALTEN + " JOIN empfaenger e ON e.kennung_id = kn.id"
                                " JOIN nachrichten n ON n.id = e.nachricht_id WHERE n.unterhaltung_id = ? AND n.richtung = 'ausgehend'"
                                " AND e.rolle = 'an' AND kn.eigen = 0 ORDER BY n.zeit DESC, n.id DESC, e.kennung_id LIMIT 1", (unterhaltung_id,)).fetchone()
        return self._kennung_aus(z) if z else None

    def _wichtig(self, unterhaltung_id: int) -> bool:
        """Hat der fremde Absender der Unterhaltung einen geltenden Handgriff „wichtig“ mit Wirkung (#207)?"""
        if not self._handgriffe:  # ältere Datenbank: noch ohne Protokoll
            return False
        karte = self._gemerkt()  # je Abruf einmal (#447)
        if karte is None or type(unterhaltung_id) is not int:
            return self._wichtig_suchen(unterhaltung_id)
        if ("w", unterhaltung_id) not in karte:
            karte["w", unterhaltung_id] = self._wichtig_suchen(unterhaltung_id)
        return karte["w", unterhaltung_id]

    def _wichtig_suchen(self, unterhaltung_id: int) -> bool:
        karte = self._gemerkt()
        if karte is not None:  # Absender mit geltendem „wichtig“ je Abruf einmal; ohne einen ist nichts wichtig (der Normalfall, #447)
            if "w*" not in karte:
                karte["w*"] = {z[0] for z in self.db.execute("SELECT DISTINCT absender_id FROM handgriffe WHERE art = 'wichtig'"
                                                             " AND absender_id IS NOT NULL AND zurueck IS NULL AND wirkung = 1")}
            if not karte["w*"]:
                return False
        try:  # die Zeile steht für den Verlauf (#382): wichtig ist sie, wenn es der Absender irgendeiner seiner Unterhaltungen ist
            ids = [z["id"] for z in self._verlauf_zeilen(unterhaltung_id, False)[1]] or [unterhaltung_id]
        except Fehler:
            ids = [unterhaltung_id]
        absender = self.db.execute("SELECT DISTINCT n.absender_id FROM nachrichten n JOIN kennungen kn ON kn.id = n.absender_id"
                                   " WHERE n.unterhaltung_id IN (" + ",".join("?" * len(ids)) + ") AND n.richtung = 'eingehend'"
                                   " AND kn.eigen = 0", ids).fetchall()
        return any(self._handgriff_offen("wichtig", absender=a[0], mit_wirkung=True) is not None for a in absender)

    def _kurzfassung_claude(self, unterhaltung_id: int) -> dict | None:
        """Die geltende Zusammenfassung von Claude zur Unterhaltung als {id, text} oder nichts (#175). Sie fehlt auch, wenn
        die Unterhaltung oder ein Beleg für Claude ausgenommen ist (Schutz wie bei `einordnungen`)."""
        e = next((e for e in reversed(self.einordnungen(unterhaltung=unterhaltung_id, fuer_claude=True))
                  if e["art"] == "zusammenfassung"), None)
        return e and {"id": e["id"], "text": e["text"]}

    def kurzfassung_messung(self, tage: int | None = None, jetzt: str | None = None) -> dict:
        """Messung der Kurzfassung (#175), nur für den Betreiber: Zeilen des Eingangs im Zeitraum (letzte Nachricht in den
        letzten `tage` Tagen, ohne `tage` alle), davon mit Kurzfassung von Claude und mit verworfener („Stimmt nicht“).
        `anteil_claude` = mit_claude / zeilen; `anteil_stimmt_nicht` = verworfen / Zeilen, zu denen Claude je eine
        Zusammenfassung geschrieben hat. `jetzt` nur für Proben."""
        _, seit = self._zeitraum(tage, jetzt)
        sql, werte = self._unterhaltung_filter(None, None, None, None, False, seit, None)
        zeilen = [z["id"] for z in self.db.execute(sql, werte)]
        mit_claude = verworfen = geschrieben = 0
        for nummer in zeilen:
            staende = {s[0] for s in self.db.execute("SELECT stand FROM einordnungen WHERE art = 'zusammenfassung'"
                                                     " AND unterhaltung_id = ? AND wer = 'claude'", (nummer,))}
            mit_claude += self._kurzfassung_claude(nummer) is not None
            verworfen += "verworfen" in staende
            geschrieben += bool(staende)
        return {"zeilen": len(zeilen), "mit_claude": mit_claude, "verworfen": verworfen,
                "anteil_claude": round(mit_claude / len(zeilen), 4) if zeilen else 0.0,
                "anteil_stimmt_nicht": round(verworfen / geschrieben, 4) if geschrieben else 0.0}

    def _persoenlich_grund(self, z) -> str | None:
        """Warum die Unterhaltung zu „Persönlich“ zählt (`direkt`, `gruppe`, `absender`) oder `None`, wenn sie ausgeblendet ist."""
        festgelegt = z["art"] != "gruppe" and self.db.execute("SELECT" + _FESTGELEGT.replace("u.id", "?"), (z["id"],)).fetchone()[0]
        if self._handgriffe and not festgelegt and self.db.execute(
                "SELECT" + _MARKE_NP.replace("u.id", "?"), (z["id"],)).fetchone()[0]:
            return None  # #251: für diese eine Unterhaltung von Hand aussortiert
        if z["art"] == "direkt":
            return "direkt"
        if z["art"] == "gruppe":
            return "gruppe" if z["gruppe_ausgewaehlt"] == 1 else None
        return "absender" if festgelegt else None

    def _erledigt(self, unterhaltung_id: int, nachricht_id: int) -> bool:
        """Ist „Wartet auf dich“ für diese letzte Nachricht von Hand abgehakt?"""
        if not self._kann_haben("erledigt", unterhaltung_id):
            return False
        return self.db.execute("SELECT 1 FROM erledigt WHERE unterhaltung_id = ? AND nachricht_id = ?",
                               (unterhaltung_id, nachricht_id)).fetchone() is not None

    _UNTERHALTUNG = ("SELECT u.*, k.kanal, k.bezeichnung FROM unterhaltungen u JOIN konten k ON k.id = u.konto_id"
                     " WHERE u.anzahl > 0")

    def _unterhaltung_filter(self, kanal, art, konto, person, fuer_claude, seit, persoenlich) -> tuple[str, list]:
        sql, werte = self._UNTERHALTUNG, []
        if kanal is not None:
            if kanal not in regeln.KANAELE:
                raise Fehler("kanal")
            sql, werte = sql + " AND k.kanal = ?", werte + [kanal]
        if art is not None:
            if art not in regeln.UNTERHALTUNG_ARTEN:
                raise Fehler("unterhaltung_art")
            sql, werte = sql + " AND u.art = ?", werte + [art]
        if konto is not None:
            sql, werte = sql + " AND u.konto_id = ?", werte + [self._nummer(konto)]
        if person is not None:
            sql, werte = sql + _MIT_PERSON, werte + [self._person_zeile(person, fuer_claude)["id"]]
        if seit is not None:
            sql, werte = sql + " AND u.letzte_zeit >= ?", werte + [seit]
        if persoenlich is not None:
            if not isinstance(persoenlich, bool):
                raise Fehler("eingabe")
            sql += (" AND " if persoenlich else " AND NOT ") + (_PERSOENLICH_MARKE if self._handgriffe else _PERSOENLICH)
        return sql + (_FUER_CLAUDE if fuer_claude else ""), werte

    def unterhaltungen(self, vor: str | None = None, anzahl: int = ABSCHNITT_VORGABE, kanal: str | None = None,
                       art: str | None = None, konto: int | None = None, person: int | None = None,
                       fuer_claude: bool = False, seit: str | None = None, persoenlich: bool | None = None) -> dict:
        """Unterhaltungen, neueste zuerst, in Abschnitten: {unterhaltungen, weiter}. `weiter` ist die Marke für den
        nächsten (älteren) Abschnitt oder leer, wenn es keinen gibt; sie kommt als `vor` wieder herein.
        Mit `person` ist es deren Kontakt-Geschichte: alle Unterhaltungen über alle Kanäle, an denen sie beteiligt ist.
        `persoenlich=True` zeigt nur „Persönlich“ (direkt, ausgewählte Gruppen, festgelegte Absender), `False` genau das
        Übrige, das dann ausgeblendet ist."""
        anzahl, marke = _anzahl(anzahl), _marke_lesen(vor)
        sql, werte = self._unterhaltung_filter(kanal, art, konto, person, fuer_claude, seit, persoenlich)
        if marke:
            sql, werte = sql + " AND (u.letzte_zeit, u.id) < (?, ?)", werte + list(marke)
        zeilen = self.db.execute(sql + " ORDER BY u.letzte_zeit DESC, u.id DESC LIMIT ?", werte + [anzahl + 1]).fetchall()
        mehr, zeilen = len(zeilen) > anzahl, zeilen[:anzahl]
        return {"unterhaltungen": [self._unterhaltung_aus(z, fuer_claude) for z in zeilen],
                "weiter": _marke(zeilen[-1]["letzte_zeit"], zeilen[-1]["id"]) if mehr else None}

    def eingang(self, vor: str | None = None, anzahl: int = ABSCHNITT_VORGABE, kanal: str | None = None,
                art: str | None = None, wartet: bool = False, tage: int | None = None, jetzt: str | None = None,
                fuer_claude: bool = False, persoenlich: bool | None = None) -> dict:
        """Der Eingang der Web-App: Unterhaltungen wie `unterhaltungen`, je mit `wartet_auf_dich` (die Regel von
        `regeln.offen`). `wartet` zeigt nur diese, `tage` nur Unterhaltungen mit letzter Nachricht in den letzten `tage`
        Tagen. Mit `wartet` blättert der Speicher selbst, bis der Abschnitt voll ist; `weiter` zeigt dann auf den letzten
        gelieferten Eintrag. `persoenlich` filtert wie bei `unterhaltungen`. `jetzt` nur für Proben."""
        anzahl = _anzahl(anzahl)
        if not isinstance(wartet, bool) or (tage is not None and (isinstance(tage, bool) or not isinstance(tage, int)
                                                                 or not 1 <= tage <= TAGE_HOECHSTENS)):
            raise Fehler("eingabe")
        jetzt = _jetzt() if jetzt is None else regeln.zeitpunkt_lesen(jetzt)
        seit = None if tage is None else regeln.offen_seit(jetzt, tage)
        liste, marke, merk = [], vor, {}
        if wartet:
            return self._eingang_wartend(anzahl, _marke_lesen(vor), jetzt, fuer_claude, (kanal, art, None, None, fuer_claude, seit, persoenlich))
        while True:
            seite = self.unterhaltungen(vor=marke, anzahl=anzahl, kanal=kanal,
                                        art=art, seit=seit, fuer_claude=fuer_claude, persoenlich=persoenlich)
            for u in seite["unterhaltungen"]:
                vertreter, ids = self._verlauf_von(u, fuer_claude, merk)  # eine Zeile je Verlauf (#382)
                if vertreter != u["id"]:
                    continue
                u["wartet_auf_dich"] = u["art"] == "direkt" and self._wartet(u["id"], u["letzte"], jetzt, ids)
                liste.append(u)
            marke = seite["weiter"]
            if not marke or len(liste) >= anzahl:
                break
        mehr, liste = len(liste) > anzahl, liste[:anzahl]
        return {"unterhaltungen": liste, "weiter": _marke(liste[-1]["letzte_zeit"], liste[-1]["id"]) if mehr else marke}

    def _eingang_wartend(self, anzahl: int, marke, jetzt: str, fuer_claude: bool, filter_: tuple) -> dict:
        """`eingang` mit `wartet`: nur ein Abschnitt aus `_wartende` (#754), ohne alle Unterhaltungen durchzublättern."""
        sql, werte = self._unterhaltung_filter(*filter_)
        passt = {z["id"] for z in self.db.execute(sql, werte)}
        zeilen = [z for z in self._wartende(jetzt, fuer_claude)
                  if z["id"] in passt and (not marke or (z["letzte_zeit"], z["id"]) < tuple(marke))]
        mehr, merk, liste = len(zeilen) > anzahl, {}, []
        for z in zeilen[:anzahl]:
            u = self._unterhaltung_aus(z, fuer_claude)
            u["wartet_auf_dich"] = u["art"] == "direkt" and self._wartet(u["id"], u["letzte"], jetzt, self._verlauf_von(u, fuer_claude, merk)[1])
            liste.append(u)
        return {"unterhaltungen": liste, "weiter": _marke(zeilen[anzahl - 1]["letzte_zeit"], zeilen[anzahl - 1]["id"]) if mehr else None}

    def _letzte_zaehlende(self, unterhaltung_id: int, ids: list[int] | None = None):
        """Die letzte Nachricht, die für Warten und Abhaken zählt: eine automatische Antwort ist keine Antwort (#286). Mit `ids`
        die des ganzen Verlaufs (#382)."""
        ids = ids or [unterhaltung_id]
        karte, schluessel = self._gemerkt(), ("lz", tuple(ids))
        if karte is not None and schluessel in karte:
            return karte[schluessel]
        letzte = self.db.execute("SELECT id, zeit, richtung, unterhaltung_id FROM nachrichten WHERE unterhaltung_id IN ("
                                 + ",".join("?" * len(ids)) + ")" + self._zaehlt + " ORDER BY zeit DESC, id DESC LIMIT 1", ids).fetchone()
        if karte is not None:
            karte[schluessel] = letzte
        return letzte

    def _bezug(self, unterhaltung_id: int):
        """Die Nachricht, auf die sich Abhaken und Warten beziehen: die letzte zählende, bei einer Unterhaltung nur mit
        automatischen Nachrichten (eine Meldung eines Dienstes) die letzte überhaupt (#360)."""
        return self._letzte_zaehlende(unterhaltung_id) or self.db.execute(
            "SELECT id, zeit, richtung FROM nachrichten WHERE unterhaltung_id = ? ORDER BY zeit DESC, id DESC LIMIT 1",
            (unterhaltung_id,)).fetchone()

    def _wartet(self, unterhaltung_id: int, letzte, jetzt: str, ids: list[int] | None = None) -> bool:
        """Wartet die letzte zählende Nachricht auf meine Antwort (die Regel von `regeln.offen`) und ist nicht abgehakt?
        `letzte` wird nicht gelesen; die zählende Nachricht holt die Methode selbst, mit `ids` aus dem ganzen Verlauf (#382)."""
        letzte = letzte and self._letzte_zaehlende(unterhaltung_id, ids)
        return bool(letzte and regeln.offen(letzte["richtung"], letzte["zeit"], "", False, jetzt, self.antwortfrist_stunden,
                                            self.offen_tage, self.warte_stunden) == "wartet_auf_mich"
                    and not self._erledigt(letzte["unterhaltung_id"], letzte["id"]) and not self._zurueckgestellt(unterhaltung_id, jetzt))

    # ---- „Braucht dich“: eine Regel für Marke, Listen und Zählungen (#754) ------------------------------------------

    def _braucht_dich(self, z, bereich: str, b: dict | None, jetzt: str | None) -> bool:
        """`brauchtDich` der Oberfläche (#750), dieselbe Regel: Eine geltende Bewertung entscheidet, mit `antwort` nur „du bist am
        Zug“, sonst die Einschätzung; eine aussortierte Direktnachricht bleibt ruhig (#749). Ohne sie gelten die festen Regeln
        (wartet auf dich, Frage an dich)."""
        if b:
            if self._ORDNUNG_CLAUDE[b["einschaetzung"]] is None and self._direktnachricht(z):
                return False
            if b["antwort"]:
                return b["antwort"]["am_zug"] == "du"
            return b["einschaetzung"] in ("wartet_auf_dich", "meldung_braucht_dich")
        return bereich == "wartet" or self._frage_an_dich(z, jetzt)

    def _frage_an_dich(self, z, jetzt: str | None) -> bool:
        """Die Marke „frage“ der festen Kurzfassung (`_kurzfassung_regel`) aus der neuesten Nachricht."""
        if z["art"] not in ("direkt", "gruppe"):
            return False
        n = self.db.execute("SELECT betreff, text, richtung, zeit FROM nachrichten WHERE unterhaltung_id = ? ORDER BY zeit DESC, id DESC LIMIT 1",
                            (z["id"],)).fetchone()
        if n is None:
            return False
        kanal = self._eins("SELECT kanal FROM konten WHERE id = ?", z["konto_id"])["kanal"]
        return self._kurzfassung_regel(z, n, kanal, jetzt)["marke"] == "frage"

    def _inbox_ziel(self, bereich: str, b: dict | None) -> str | None:
        """Die Gruppe nach Dringlichkeit; None: automatisch, steht nur in der Inbox, wenn `_inbox_bleibt` sie hält (#716)."""
        if bereich == "rundschreiben":
            return None
        return self._ORDNUNG_CLAUDE[b["einschaetzung"]] if b else self._ORDNUNG_REGELN[bereich]

    def _wartet_auf_dich_jetzt(self, z, ids: list[int], geschuetzt: set[int], fuer_claude: bool, jetzt: str) -> bool:
        """Steht die Zeile gerade in der Inbox (nicht zurückgestellt, abgehakt oder aussortiert) und braucht dich? `z` mit den
        Spalten aus `_bereich_spalten`."""
        if self._zurueckgestellt(z["id"], jetzt) or self._abgehakt(z["id"]):
            return False
        bereich, b = self._bereich(z, jetzt, ids), self._bewertung_aktuell(z["id"])
        return self._braucht_dich(z, bereich, b, jetzt) and (self._inbox_ziel(bereich, b) is not None
                                                      or self._inbox_bleibt(z, ids, geschuetzt, fuer_claude, jetzt))

    def _wartende(self, jetzt: str, fuer_claude: bool, person: int | None = None) -> list:
        """Alle Zeilen der Inbox, die gerade auf dich warten, neueste zuerst, je Verlauf eine (#382); je Abruf einmal gerechnet.
        Mit `person` nur die mit ihr, ohne die übrigen zu rechnen."""
        with self._ein_abruf():
            karte = self._gemerkt()
            schluessel = ("wd", jetzt, fuer_claude, person)
            if karte is not None and schluessel in karte:
                return karte[schluessel]
            for sicht in {fuer_claude, True}:
                self._zeilen_vorladen(sicht)
            sql, werte = self._unterhaltung_filter(None, None, None, None, fuer_claude, None, None)
            if person is not None:  # ohne `_person_zeile`: Für Claude Verborgenes fällt still heraus (Termin), statt „unbekannt“
                sql, werte = sql + _MIT_PERSON, werte + [person]
            sql = sql.replace(" FROM unterhaltungen u ", self._bereich_spalten() + " FROM unterhaltungen u ", 1)
            geschuetzt, merk, liste = self._inbox_geschuetzt(), {}, []
            for z in self.db.execute(sql + " ORDER BY u.letzte_zeit DESC, u.id DESC", werte).fetchall():
                vertreter, ids = self._verlauf_von(z, fuer_claude, merk)
                if vertreter == z["id"] and self._wartet_auf_dich_jetzt(z, ids, geschuetzt, fuer_claude, jetzt):
                    liste.append(z)
            if karte is not None:
                karte[schluessel] = liste
            return liste

    def _spaeter_marke(self, unterhaltung_id: int, jetzt: str | None = None) -> dict | None:
        """Das geltende Später einer Unterhaltung (#206): {handgriff, bis, ohne_antwort, wieder_da} oder nichts. Wieder da ist
        sie, sobald bis erreicht ist oder seit dem Setzen eine eingehende Nachricht ankam; berechnet beim Lesen, ohne Zeitgeber.
        Die Marke bleibt, bis ein weiterer Handgriff sie ablöst oder das Später zurückgenommen wird."""
        if not self._spaeter or not self._kann_haben("spaeter", unterhaltung_id):
            return None
        z = self.db.execute("SELECT id, zeit, bis, ohne_antwort FROM handgriffe WHERE unterhaltung_id = ? AND art = 'spaeter'"
                            " AND wirkung = 1 AND zurueck IS NULL ORDER BY id DESC LIMIT 1", (unterhaltung_id,)).fetchone()
        if z is None:
            return None
        neu = self.db.execute("SELECT 1 FROM nachrichten WHERE unterhaltung_id = ? AND richtung = 'eingehend' AND aufgenommen >= ?"
                              " LIMIT 1", (unterhaltung_id, z["zeit"])).fetchone()
        return {"handgriff": z["id"], "bis": z["bis"], "ohne_antwort": bool(z["ohne_antwort"]),
                "wieder_da": z["bis"] <= (jetzt or _jetzt()) or neu is not None}

    def _zurueckgestellt(self, unterhaltung_id: int, jetzt: str | None = None) -> bool:
        """Ist die Unterhaltung gerade zurückgestellt (ein geltendes Später, noch nicht wieder da)?"""
        marke = self._spaeter_marke(unterhaltung_id, jetzt)
        return bool(marke and not marke["wieder_da"])

    @staticmethod
    def _zeitraum(tage, jetzt) -> tuple[str, str | None]:
        """Prüft `tage` und liefert (jetzt, ältester Zeitpunkt des Zeitraums oder nichts)."""
        if tage is not None and (isinstance(tage, bool) or not isinstance(tage, int) or not 1 <= tage <= TAGE_HOECHSTENS):
            raise Fehler("eingabe")
        jetzt = _jetzt() if jetzt is None else regeln.zeitpunkt_lesen(jetzt)
        return jetzt, None if tage is None else regeln.offen_seit(jetzt, tage)

    def _bereich(self, z, jetzt: str, ids: list[int] | None = None) -> str:
        """In welchen Bereich des Eingangs eine Unterhaltung gehört, nur nach festen Regeln (#191)."""
        if z["persoenlich_bereich"] and not z["regel_bereich"]:
            return "wartet" if z["art"] == "direkt" and self._wartet(z["id"], z["letzte_id"], jetzt, ids) else "persoenlich_neu"
        if z["art"] == "rundschreiben" or z["marke_np"] or z["regel_bereich"]:
            return "rundschreiben"
        return "braucht_dich" if regeln.fehler_betreff(z["titel"]) and not self._abgehakt(z["id"]) else "nichts_zu_tun"

    def _ungesehen(self, ids: list[int], jetzt: str) -> bool:
        """Hat eine der Unterhaltungen (ein Verlauf, #382) eine eingehende Nachricht, die der Betreiber noch nicht gesehen hat (#591)?
        Seit der Lesemarke; ohne Marke (nie geöffnet) zählen die letzten `UNTERHALTUNG_NEU_TAGE` Tage. Wer zuletzt selbst geschrieben
        hat, hat gelesen (#782): Eine Unterhaltung zählt nur, wenn ihre letzte Nachricht eingehend ist, je Unterhaltung und nicht für
        den ganzen Verlauf; automatisch verschickte eigene Nachrichten sind keine Antwort (#286)."""
        if not self._lesemarke_unterhaltung:
            return False
        platz = ",".join("?" * len(ids))
        marke, letzte = self.db.execute(
            f"SELECT (SELECT MAX(gelesen) FROM unterhaltungen WHERE id IN ({platz})), (SELECT MAX((SELECT"
            " CASE n.richtung WHEN 'eingehend' THEN n.zeit END FROM nachrichten n WHERE n.unterhaltung_id = u.id AND n.zeit <= ?"
            " AND NOT (n.richtung = 'ausgehend' AND n.automatisch = 1) ORDER BY n.zeit DESC, n.id DESC LIMIT 1))"
            f" FROM unterhaltungen u WHERE u.id IN ({platz}))", (*ids, jetzt, *ids)).fetchone()
        if not letzte:
            return False
        grenze = (datetime.fromisoformat(jetzt.replace("Z", "+00:00")) - timedelta(days=UNTERHALTUNG_NEU_TAGE)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return letzte > marke if marke else letzte >= grenze

    def unterhaltung_geoeffnet(self, unterhaltung_id: int, jetzt: str | None = None) -> dict:
        """Der Betreiber hat die Unterhaltung geöffnet (#591): setzt die Lesemarke (im Verlauf einer Person die aller Unterhaltungen darin,
        weil die Liste eine Zeile je Verlauf zeigt). Sie liegt nur im Speicher; an den Quellen wird nichts als gelesen markiert.
        Unbekannt: `unbekannt`. Antwort: {id, gelesen}."""
        zeile = self._unterhaltung_zeile(unterhaltung_id, False)
        jetzt = jetzt or _jetzt()
        try:
            ids = [x["id"] for x in self._verlauf_zeilen(zeile["id"], False)[1]] if zeile["art"] == "direkt" else []
        except Fehler:
            ids = []
        ids = sorted({zeile["id"], *ids})
        with self._schreiben() as db:
            db.execute(f"UPDATE unterhaltungen SET gelesen = ? WHERE id IN ({','.join('?' * len(ids))})", (jetzt, *ids))
        return {"id": zeile["id"], "gelesen": jetzt}

    def _abgehakt(self, unterhaltung_id: int) -> bool:
        """Hat der Betreiber die letzte Nachricht dieser Unterhaltung mit Erledigt abgehakt? Eine neue Nachricht hebt es auf (#360)."""
        if not self._kann_haben("erledigt", unterhaltung_id):
            return False
        bezug = self._bezug(unterhaltung_id)
        return bool(bezug and self._erledigt(unterhaltung_id, bezug["id"]))

    def bereiche(self, anzahl: int = ABSCHNITT_VORGABE, kanal: str | None = None, tage: int | None = None,
                 jetzt: str | None = None, fuer_claude: bool = False) -> dict:
        """Der Eingang in Bereichen (#191): {wartet, persoenlich_neu, rundschreiben: {zahl, unterhaltungen},
        meldungen: {zahl, braucht_dich, nichts_zu_tun}, fehler}. Persönlich ist alles außer Meldungen (Art `automatisch`,
        `an_mich`) und Rundschreiben; bekannte Kontakte und festgelegte Absender bleiben persönlich. `fehler` sind die
        Meldungen mit einem Fehlerwort im Betreff; sie stehen in „Braucht dich“ und bleiben vollständig (nie gekürzt),
        bis sie aus dem Zeitraum fallen. Nichts wird ausgeblendet. Wichtige (#207) stehen in jedem Bereich zuerst, sonst
        bleibt die Zeitfolge; für Claude gibt es diese Unterscheidung nicht. `zahl` zählt den ganzen Bereich, die übrigen Listen
        sind je höchstens ein Abschnitt. Filter wie `eingang`."""
        with self._ein_abruf():  # Zehntausende gleiche Fragen: je Abruf einmal (#447)
            return self._bereiche_rechnen(anzahl, kanal, tage, jetzt, fuer_claude)

    def _bereiche_rechnen(self, anzahl, kanal, tage, jetzt, fuer_claude) -> dict:
        anzahl = _anzahl(anzahl)
        jetzt, seit = self._zeitraum(tage, jetzt)
        for sicht in {fuer_claude, True}:  # Verlauf und Bewertung je Zeile (für Claude sichtbar: #381)
            self._zeilen_vorladen(sicht)
        sql, werte = self._unterhaltung_filter(kanal, None, None, None, fuer_claude, seit, None)
        sql = sql.replace(" FROM unterhaltungen u ", self._bereich_spalten() + " FROM unterhaltungen u ", 1)
        teile = {name: [] for name in ("wartet", "persoenlich_neu", "braucht_dich", "nichts_zu_tun", "rundschreiben", "erledigt")}
        spaeter = []  # Zurückgestellte (#206): nur hier, nach bis aufsteigend
        merk = {}  # eine Zeile je Verlauf (#382): die Unterhaltung mit der neuesten Nachricht vertritt ihn
        for z in self.db.execute(sql + " ORDER BY u.letzte_zeit DESC, u.id DESC", werte).fetchall():
            vertreter, ids = self._verlauf_von(z, fuer_claude, merk)
            if vertreter != z["id"]:
                continue
            marke = self._spaeter_marke(z["id"], jetzt)
            if marke and not marke["wieder_da"]:
                spaeter.append((marke["bis"], z["id"], z))
            elif not fuer_claude and self._abgehakt(z["id"]):
                teile["erledigt"].append(z)  # abgehakt (#448): steht nicht mehr oben, bis eine neue Nachricht kommt
            else:
                teile[self._bereich(z, jetzt, ids)].append(z)
        teile["spaeter"] = [z for *_, z in sorted(spaeter, key=lambda e: e[:2])]
        if not fuer_claude:  # wichtige zuerst, untereinander und danach unverändert nach Zeit (stabil sortiert)
            for name in teile:
                teile[name].sort(key=lambda z: not self._wichtig(z["id"]))

        gebaut: dict[int, dict] = {}

        def aus(z) -> dict:  # jede Zeile einmal: sie steht in „Neueste“, ihrer Gruppe und ihrem Bereich (#447)
            if z["id"] not in gebaut:
                ids = merk[z["id"]][1] if z["id"] in merk else [z["id"]]
                gebaut[z["id"]] = self._unterhaltung_aus(z, fuer_claude, jetzt) | {"neu": not fuer_claude and self._ungesehen(ids, jetzt)}
            return gebaut[z["id"]]

        def abschnitt(name: str, bis: int | None = anzahl) -> list[dict]:
            return [aus(z) | {"wartet_auf_dich": name == "wartet"} for z in teile[name][:bis]]

        braucht_dich = abschnitt("braucht_dich", None)  # Fehler bleiben sichtbar: nie gekürzt
        def verlauf(z) -> list[int]:
            return merk[z["id"]][1] if z["id"] in merk else [z["id"]]

        geschuetzt = self._inbox_geschuetzt()
        ordnung = self._ordnung(teile, anzahl, fuer_claude, aus,
                                lambda z: self._inbox_bleibt(z, verlauf(z), geschuetzt, fuer_claude, jetzt),
                                lambda z: not fuer_claude and self._ungesehen(verlauf(z), jetzt), jetzt)
        return {"ordnung": ordnung, "wartet": {"zahl": len(teile["wartet"]), "unterhaltungen": abschnitt("wartet")},
                "persoenlich_neu": {"zahl": len(teile["persoenlich_neu"]), "unterhaltungen": abschnitt("persoenlich_neu")},
                "meldungen": {"zahl": len(teile["braucht_dich"]) + len(teile["nichts_zu_tun"]), "braucht_dich": braucht_dich,
                              "nichts_zu_tun": abschnitt("nichts_zu_tun")},
                "rundschreiben": {"zahl": len(teile["rundschreiben"]), "unterhaltungen": abschnitt("rundschreiben")},
                "fehler": braucht_dich, "spaeter": {"zahl": len(teile["spaeter"]), "unterhaltungen": abschnitt("spaeter")},
                "erledigt": {"zahl": len(teile["erledigt"]), "unterhaltungen": abschnitt("erledigt")}}

    # None: automatisch, steht nicht in der Inbox (#716)
    _ORDNUNG_CLAUDE = {"wartet_auf_dich": "braucht_dich", "antwort_auf_dich": "antworten", "zur_kenntnis": "zur_kenntnis",
                       "rundschreiben": None, "meldung": None, "meldung_braucht_dich": None}
    _ORDNUNG_REGELN = {"wartet": "braucht_dich", "persoenlich_neu": "uebrige", "braucht_dich": None, "nichts_zu_tun": None}

    def _betreiber_persoenlich(self, z) -> bool:
        """Hat der Betreiber den Absender als persönlich festgelegt („Doch persönlich“)? Claudes Einschätzung als Rundschreiben oder
        Meldung überstimmt das nicht."""
        if self._persoenlich_grund(z) == "absender":
            return True
        return z["art"] == "direkt" and bool(self.db.execute("SELECT" + _FESTGELEGT.replace("u.id", "?"), (z["id"],)).fetchone()[0])

    def _bereich_spalten(self) -> str:
        """Die Zusatzspalten, aus denen `_bereich` und `_inbox_bleibt` eine Unterhaltung einteilen."""
        return ((_BEREICH_SPALTEN_MARKE if self._handgriffe else _BEREICH_SPALTEN)
                + (_REGEL_SPALTE if self._absender_regeln else ", 0 AS regel_bereich"))

    def inbox_bleibt(self, unterhaltung_id: int, geschuetzt: set[int], jetzt: str) -> bool:
        """`_inbox_bleibt` für den Verlauf einer Unterhaltung, vertreten wie in der Inbox durch die neueste: für den Vorrat
        ohne Netz und die Mitteilungen (#716)."""
        ids = self._verlauf_ids(unterhaltung_id)
        return self._inbox_bleibt(self._neueste_zeile(ids), ids, geschuetzt, False, jetzt)

    def _neueste_zeile(self, ids: list[int]):
        """Die Unterhaltung, die einen Verlauf in der Inbox vertritt, mit den Spalten für `_bereich` und `_inbox_bleibt`."""
        return self.db.execute("SELECT u.*" + self._bereich_spalten() + f" FROM unterhaltungen u WHERE u.id IN ({','.join('?' * len(ids))})"
                               " ORDER BY u.letzte_zeit DESC, u.id DESC LIMIT 1", ids).fetchone()

    def _inbox_geschuetzt(self) -> set[int]:
        """Unterhaltungen, die eine Einstufung als automatisch nicht aus der Inbox nimmt, weil der Eingang sie auch nie ablehnt (#704):
        Der Betreiber hat selbst geschrieben, oder ein bestätigter Kontakt ist beteiligt."""
        return {z[0] for z in self.db.execute(
            "SELECT n.unterhaltung_id FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
            " WHERE n.richtung = 'ausgehend' AND u.art != 'an_mich'"
            " UNION SELECT bb.unterhaltung_id FROM beteiligte bb JOIN kennungen k ON k.id = bb.kennung_id"
            " WHERE k.eigen = 0 AND k.person_id IS NOT NULL AND k.stand = 'bestaetigt'")}

    def _inbox_bleibt(self, z, ids: list[int], geschuetzt: set[int], fuer_claude: bool, jetzt: str) -> bool:
        """Bleibt eine als automatisch eingestufte Unterhaltung trotzdem in der Inbox (#716)? Die Wahl des Betreibers geht vor:
        „Doch persönlich“ immer, „Nicht persönlich“ und gelernte Regeln nehmen sie heraus, „Wichtig“, ein fälliges „Später“
        der Schutz von `_inbox_geschuetzt` und eine Direktnachricht auf LinkedIn (#749) halten sie. Eine Betreff- oder Domain-Regel, die nur die neueste Unterhaltung
        eines Verlaufs trifft, nimmt eine geschützte ältere nicht mit."""
        if self._betreiber_persoenlich(z):
            return True
        if z["marke_np"]:
            return False
        if z["regel_bereich"]:
            return not geschuetzt.isdisjoint(set(ids) - {z["id"]}) and not self.db.execute(
                "SELECT 1 FROM nachrichten n JOIN absender_regeln r ON r.kennung_id = n.absender_id"
                " WHERE n.unterhaltung_id = ? AND r.aufgehoben IS NULL", (z["id"],)).fetchone()
        if not geschuetzt.isdisjoint(ids):
            return True
        marke = self._spaeter_marke(z["id"], jetzt)
        return bool(marke and marke["wieder_da"]) or (not fuer_claude and self._wichtig(z["id"])) or self._direktnachricht(z)

    def _direktnachricht(self, z) -> bool:
        """Eine direkte Unterhaltung auf LinkedIn (#749): Dort schreibt eine einzelne Person. Hält Claude sie für Werbung oder eine
        Meldung, bleibt sie trotzdem in der Inbox, ruhig unter „Zur Kenntnis“."""
        return z["art"] == "direkt" and self._eins("SELECT kanal FROM konten WHERE id = ?", z["konto_id"])["kanal"] == "linkedin"

    def _ordnung(self, teile: dict, anzahl: int, fuer_claude: bool, aus, bleibt, ungesehen=lambda z: False,
                 jetzt: str | None = None) -> dict:
        """Der Eingang nach Dringlichkeit (#293, Entwurf A): {braucht_dich, antworten, zur_kenntnis, uebrige}, je {zahl,
        unterhaltungen} (höchstens ein Abschnitt), dazu `neueste` (alles nach Zeit, #357). Nur Persönliches (#716): Was nach den
        festen Regeln oder nach Claude Rundschreiben oder Meldung ist, fehlt, außer `bleibt(z)` hält es. Maßgeblich ist die
        Einschätzung von Claude, solange sie die neueste Nachricht kannte; sonst, und für Rundschreiben nach Listen-Kennzeichen
        immer, die Einteilung aus festen Regeln. `zur_kenntnis` trägt `beispiele` (Kurzfassungen von Claude, höchstens 2) und
        `unbewertet` (Zeilen ohne Bewertung von Claude)."""
        gruppen: dict[str, list] = {name: [] for name in ("braucht_dich", "antworten", "zur_kenntnis", "uebrige")}
        for bereich in ("wartet", "persoenlich_neu", "braucht_dich", "nichts_zu_tun", "rundschreiben"):
            for z in teile[bereich]:
                name = bereich
                b = None if fuer_claude else self._bewertung_aktuell(z["id"])
                ziel = self._inbox_ziel(name, b)
                if ziel is None:
                    if not bleibt(z):
                        continue
                    if b and name != "rundschreiben" and self._direktnachricht(z):
                        name, ziel = "persoenlich_neu", "zur_kenntnis"  # ruhig, wartet nicht auf dich (#749)
                    else:
                        ziel = self._ORDNUNG_REGELN[name] if name != "rundschreiben" and self._ORDNUNG_REGELN[name] else "uebrige"
                if self._braucht_dich(z, bereich, b, jetzt):
                    ziel = "braucht_dich"
                elif ziel == "braucht_dich":  # nach fester Regel oder Einschätzung, aber du bist nicht am Zug (#754)
                    ziel = "zur_kenntnis"
                wichtig = not fuer_claude and bool(self._wichtig(z["id"]) or (b and b["wichtig"]))
                gruppen[ziel].append((z, b, name, wichtig))
        ergebnis = {}
        # „Neueste zuerst“ (#357): alle Gruppen in einer Liste streng nach Zeit, die Einordnung als Marke an der Zeile
        # (`einordnung`, `wichtig_claude`); die Gruppen unten bleiben die Ansicht nach Dringlichkeit.
        alle = sorted(((z, b, name, ziel) for ziel, es in gruppen.items() for z, b, name, _ in es),
                      key=lambda e: (e[0]["letzte_zeit"], e[0]["id"]), reverse=True)
        ergebnis["neueste"] = {"zahl": len(alle), "neu_zahl": sum(1 for z, *_ in alle if ungesehen(z)), "unterhaltungen": [
            aus(z) | {"wartet_auf_dich": name == "wartet"}
            | ({} if fuer_claude else {"einordnung": ziel, "wichtig_claude": bool(b and b["wichtig"])})
            for z, b, name, ziel in alle[:anzahl]]}
        for ziel, eintraege in gruppen.items():
            eintraege.sort(key=lambda e: (e[0]["letzte_zeit"], e[0]["id"]), reverse=True)
            eintraege.sort(key=lambda e: not e[3])  # wichtige zuerst, sonst die Zeitfolge (stabil)
            ergebnis[ziel] = {"zahl": len(eintraege), "unterhaltungen": [
                aus(z) | {"wartet_auf_dich": name == "wartet"} for z, _, name, _ in eintraege[:anzahl]]}
        zur_kenntnis = gruppen["zur_kenntnis"]
        ergebnis["zur_kenntnis"] |= {"beispiele": [b["kurzfassung"] for _, b, *_ in zur_kenntnis if b][:2],
                                     "unbewertet": sum(b is None for _, b, *_ in zur_kenntnis)}
        return ergebnis

    def ausgeblendet(self, kanal: str | None = None, art: str | None = None, wartet: bool = False, tage: int | None = None,
                     jetzt: str | None = None, fuer_claude: bool = False) -> dict:
        """Wie viele Unterhaltungen „Persönlich“ ausblendet: {ausgeblendet}. Dieselben Filter wie `eingang`; die Zahl
        ist die Länge der Liste, die `eingang(persoenlich=False)` mit denselben Filtern liefert."""
        if wartet:
            zahl, marke = 0, None
            while True:
                seite = self.eingang(vor=marke, anzahl=ABSCHNITT_HOECHSTENS, kanal=kanal, art=art, wartet=True, tage=tage,
                                     jetzt=jetzt, fuer_claude=fuer_claude, persoenlich=False)
                zahl, marke = zahl + len(seite["unterhaltungen"]), seite["weiter"]
                if not marke:
                    return {"ausgeblendet": zahl}
        if not isinstance(wartet, bool) or (tage is not None and (isinstance(tage, bool) or not isinstance(tage, int)
                                                                 or not 1 <= tage <= TAGE_HOECHSTENS)):
            raise Fehler("eingabe")
        seit = None if tage is None else regeln.offen_seit(_jetzt() if jetzt is None else regeln.zeitpunkt_lesen(jetzt), tage)
        sql, werte = self._unterhaltung_filter(kanal, art, None, None, fuer_claude, seit, False)
        merk = {}  # ein Verlauf zählt einmal (#382)
        return {"ausgeblendet": sum(1 for z in self.db.execute(sql, werte).fetchall() if self._verlauf_von(z, fuer_claude, merk)[0] == z["id"])}

    def absender_persoenlich(self, angabe: dict, persoenlich: bool, wer: str = "ich") -> dict:
        """Legt einen Absender dauerhaft als persönlich fest (`True`) oder hebt das auf (`False`). Die Festlegung geht
        den Regeln der Einstufung vor, gilt auch für ältere Nachrichten und bleibt bei neuen und beim erneuten Einlesen.
        Eigene Kennungen sind ausgeschlossen. Zweimal dasselbe ändert nichts. Antwort: {art, wert, persoenlich}."""
        self._nur_ich(wer)
        wert = _wahr(persoenlich)
        with self._schreiben() as db:
            kennung = self._kennung(_nur(angabe, {"art", "wert"}))
            if kennung["eigen"]:
                raise Fehler("eigene_kennung")
            if self._persoenlich_aendern(kennung["id"], wert, wer):  # protokolliert selbst (#192)
                if wert:  # hebt wie „Doch persönlich“ eine geltende Regel auf (#245)
                    eintrag = self._von_hand("doch_persoenlich", "nicht_persoenlich", absender=kennung["id"])
                    self._regel_doch("doch_persoenlich", kennung["id"], eintrag)
                else:
                    self._von_hand("nicht_persoenlich", "doch_persoenlich", absender=kennung["id"])
        return {"art": kennung["art"], "wert": kennung["wert"], "persoenlich": bool(wert)}

    def _persoenlich_aendern(self, kennung_id: int, persoenlich: bool, wer: str) -> bool:
        """Legt einen Absender fest oder hebt das auf; True, wenn sich etwas geändert hat. Nur innerhalb einer Änderung."""
        if persoenlich:
            sql, werte = "INSERT OR IGNORE INTO persoenliche_absender (kennung_id, am, wer) VALUES (?, ?, ?)", (kennung_id, _jetzt(), wer)
        else:
            sql, werte = "DELETE FROM persoenliche_absender WHERE kennung_id = ?", (kennung_id,)
        if not self.db.execute(sql, werte).rowcount:
            return False
        self._vermerken(wer, "kennung", kennung_id, "persoenlich", persoenlich=bool(persoenlich))
        return True

    def absender_persoenlich_liste(self, fuer_claude: bool = False) -> list[dict]:
        """Alle Absender, die der Betreiber als persönlich festgelegt hat. Claude bekommt sie nicht (Einstellung des Betreibers)."""
        if fuer_claude:
            return []
        return [{"art": z["art"], "wert": z["wert"]} for z in self.db.execute(
            "SELECT kn.art, kn.wert FROM persoenliche_absender pa JOIN kennungen kn ON kn.id = pa.kennung_id ORDER BY pa.am, kn.id")]

    def _unterhaltung_zeile(self, unterhaltung_id, fuer_claude: bool):
        karte = self._gemerkt()  # vorgeladen (`_zeilen_vorladen`); fehlt sie dort, wird gefragt (etwa eben erst angekommen)
        if karte is not None and type(unterhaltung_id) is int and ("u", unterhaltung_id, fuer_claude) in karte:
            return karte["u", unterhaltung_id, fuer_claude]
        return self._eins(self._UNTERHALTUNG + " AND u.id = ?" + (_FUER_CLAUDE if fuer_claude else ""), self._nummer(unterhaltung_id))

    def _zeilen_vorladen(self, fuer_claude: bool) -> None:
        """Lädt die Zeilen aller Unterhaltungen in einer Abfrage in die Merkkarte (#447): Die Bereiche fragen jede einzeln ab, für
        Claude je rund 230 µs (an der Instanz 10 000-mal), alle auf einmal brauchen 40 ms. Gilt nur in diesem Abruf (`_ein_abruf`)."""
        karte = self._gemerkt()
        if karte is None or ("u*", fuer_claude) in karte:
            return
        for z in self.db.execute(self._UNTERHALTUNG + (_FUER_CLAUDE if fuer_claude else "")):
            karte["u", z["id"], fuer_claude] = z
        if "pu" not in karte:  # je Person die Unterhaltungen, an denen sie beteiligt ist (wie `_MIT_PERSON`), für `_verlauf_suchen`
            karte["pu"] = {}
            for person, unterhaltung in self.db.execute("SELECT DISTINCT pk.person_id, pb.unterhaltung_id FROM beteiligte pb"
                                                        " JOIN kennungen pk ON pk.id = pb.kennung_id WHERE pk.person_id IS NOT NULL"
                                                        " AND pk.stand IN " + _WIRKSAM):
                karte["pu"].setdefault(person, []).append(unterhaltung)
        karte["u*", fuer_claude] = True

    def unterhaltung(self, unterhaltung_id: int, fuer_claude: bool = False, wartet: bool | None = None) -> dict:
        """Kopf einer Unterhaltung. Eine für Claude ausgenommene gibt es für Claude nicht (`unbekannt`). Für den Betreiber
        mit `entwuerfe`: die Mails mit einem offenen Entwurf, älteste zuerst (#120), und `wartet_auf_dich` nach der Regel des
        Eingangs für den ganzen Verlauf (#750); für Claude fehlen die Felder. `wartet`: diese Regel ist für den Verlauf schon
        gerechnet (Vorrat, spart die Abfragen)."""
        u = self._unterhaltung_aus(self._unterhaltung_zeile(unterhaltung_id, fuer_claude), fuer_claude)
        if not fuer_claude:
            u["entfernbar"] = self._entfernbar(u)
            if u["art"] == "direkt" and wartet is None:
                ids = self._verlauf_von(u, False, {})[1]  # der ganze Verlauf, wie im Eingang, auch für Claude Ausgenommenes
                wartet = self._bereich(self._neueste_zeile(ids), _jetzt(), ids) == "wartet"
            u["wartet_auf_dich"] = u["art"] == "direkt" and wartet
            u["entwuerfe"] = [z[0] for z in self.db.execute(
                "SELECT nachricht_id FROM entwuerfe WHERE unterhaltung_id = ? AND zustand = 'offen' GROUP BY nachricht_id"
                " ORDER BY nachricht_id", (u["id"],))]
            u["claude_verlauf"] = self._hinweis_verlauf(u["id"], "unterhaltung_id")  # Claude-Verlauf (#682), nur für den Betreiber
        return u

    def _entwurf_bereit(self, unterhaltung_id: int) -> bool:
        """Hat die Unterhaltung, im Verlauf eine von ihnen, einen offenen Entwurf ohne spätere Nachricht (#120, Marke in Today)?"""
        ids = self._verlauf_ids(unterhaltung_id)  # die Zeile des Eingangs steht für den ganzen Verlauf (#382)
        return self.db.execute("SELECT EXISTS (SELECT 1 FROM entwuerfe e WHERE e.unterhaltung_id IN (" + ",".join("?" * len(ids))
                               + ") AND e.zustand = 'offen' AND NOT EXISTS (SELECT 1 FROM nachrichten n WHERE n.unterhaltung_id = e.unterhaltung_id"
                               " AND n.id > e.bis_nachricht))", ids).fetchone()[0] == 1

    # ---- Offenes: „Wartet auf mich“ und „Ich warte“ (regeln.offen) -------------------------------------------------

    def _offen_zeilen(self, welche: str, person: int | None, jetzt: str, marke, fuer_claude: bool):
        """Die Zeilen der Listen „Wartet auf mich“ (wie die Marke „Braucht dich“, #754) und „Ich warte“, neueste zuerst."""
        if welche != "wartet_auf_mich":
            yield from self._offen_fest(welche, person, jetzt, marke, fuer_claude)
            return
        if person is not None and self._gemerkt() is not None:  # in einem Abruf (Vorrat fragt jede Person) einmal alle rechnen
            ihre = {z[0] for z in self.db.execute("SELECT u.id FROM unterhaltungen u WHERE 1" + _MIT_PERSON, (person,))}
            zeilen = [z for z in self._wartende(jetzt, fuer_claude) if z["id"] in ihre]
        else:
            zeilen = self._wartende(jetzt, fuer_claude, person)
        for z in zeilen:
            if not marke or (z["letzte_zeit"], z["id"]) < tuple(marke):
                yield z

    def _offen_fest(self, welche: str, person: int | None, jetzt: str, marke, fuer_claude: bool):
        """Direkte Unterhaltungen, an denen nach festen Regeln, gemessen an ihrer letzten Nachricht, etwas offen ist, neueste zuerst."""
        sql = ("SELECT u.*, k.kanal, k.bezeichnung, n.zeit AS n_zeit, n.text AS n_text, n.betreff AS n_betreff, w.nachricht_id AS markiert"
               " FROM unterhaltungen u JOIN konten k ON k.id = u.konto_id"
               " JOIN nachrichten n ON n.id = (SELECT id FROM nachrichten WHERE unterhaltung_id = u.id" + self._zaehlt
               + " ORDER BY zeit DESC, id DESC LIMIT 1)"
               " LEFT JOIN wartend w ON w.unterhaltung_id = u.id AND w.nachricht_id = n.id"
               " WHERE u.art = 'direkt' AND u.anzahl > 0 AND n.richtung = ? AND u.letzte_zeit >= ?"
               " AND NOT EXISTS (SELECT 1 FROM erledigt e WHERE e.unterhaltung_id = u.id AND e.nachricht_id = n.id)")
        werte: list = ["eingehend" if welche == "wartet_auf_mich" else "ausgehend", regeln.offen_seit(jetzt, self.offen_tage)]
        if person is not None:
            sql, werte = sql + _MIT_PERSON, werte + [person]
        if marke:
            sql, werte = sql + " AND (u.letzte_zeit, u.id) < (?, ?)", werte + list(marke)
        if fuer_claude:
            sql += _FUER_CLAUDE
        if welche == "wartet_auf_mich" and self._absender_regeln:  # Regel-Unterhaltungen stehen unter „Rundschreiben“ (#245)
            sql += " AND NOT" + _REGEL_GILT
        merk = {}
        for z in self.db.execute(sql + " ORDER BY u.letzte_zeit DESC, u.id DESC", werte).fetchall():
            if self._verlauf_von(z, fuer_claude, merk)[0] != z["id"]:
                continue  # ein Verlauf zählt einmal, und nur seine neueste zählende Nachricht entscheidet (#382)
            richtung = "eingehend" if welche == "wartet_auf_mich" else "ausgehend"
            if welche == "wartet_auf_mich" and self._zurueckgestellt(z["id"], jetzt):  # Später: zählt nicht mit (#206)
                continue
            if regeln.offen(richtung, z["n_zeit"], z["n_text"] or z["n_betreff"], z["markiert"] is not None, jetzt,
                            self.antwortfrist_stunden, self.offen_tage, self.warte_stunden) == welche:
                yield z

    def _offen(self, welche: str, vor, anzahl, person, jetzt, fuer_claude: bool) -> dict:
        anzahl, marke = _anzahl(anzahl), _marke_lesen(vor)
        jetzt = _jetzt() if jetzt is None else regeln.zeitpunkt_lesen(jetzt)
        if person is not None:
            person = self._person_zeile(person, fuer_claude)["id"]
        zeilen = []
        for z in self._offen_zeilen(welche, person, jetzt, marke, fuer_claude):
            zeilen.append(z)
            if len(zeilen) > anzahl:
                break
        mehr, zeilen = len(zeilen) > anzahl, zeilen[:anzahl]
        liste = [self._unterhaltung_aus(z, fuer_claude) for z in zeilen]
        if fuer_claude:  # Hinweis für Claude (#122): offener, nicht veralteter Entwurf, gleich von wem; sonst fehlt das Feld
            liste = [{**u, "entwurf_bereit": True} if self._entwurf_bereit(u["id"]) else u for u in liste]
        return {"unterhaltungen": liste, "weiter": _marke(zeilen[-1]["letzte_zeit"], zeilen[-1]["id"]) if mehr else None}

    def nummern_der_person(self, person_id: int, jetzt: str | None = None, fuer_claude: bool = False) -> dict:
        """Nur die Nummern, neueste zuerst: `unterhaltungen` wie `unterhaltungen(person=…)` und `offen` wie `wartet_auf_mich` und
        `ich_warte` mit `person`, nach denselben Regeln. Für den Vorrat (#432): Die Listen bauen jede Unterhaltung als ganze Zeile
        auf, an der Instanz rund 8 000-mal je Vorrat, von denen er nur die Nummer braucht. `jetzt` nur für Proben."""
        jetzt = _jetzt() if jetzt is None else regeln.zeitpunkt_lesen(jetzt)
        nummer = self._person_zeile(person_id, fuer_claude)["id"]
        sql, werte = self._unterhaltung_filter(None, None, None, nummer, fuer_claude, None, None)
        return {"unterhaltungen": [z["id"] for z in self.db.execute(sql + " ORDER BY u.letzte_zeit DESC, u.id DESC", werte)],
                "offen": {w: [z["id"] for z in self._offen_zeilen(w, nummer, jetzt, None, fuer_claude)]
                          for w in ("wartet_auf_mich", "ich_warte")}}

    def wartet_auf_mich(self, vor: str | None = None, anzahl: int = ABSCHNITT_VORGABE, person: int | None = None,
                        jetzt: str | None = None, fuer_claude: bool = False) -> dict:
        """Die Unterhaltungen der Inbox, die dich brauchen, nach derselben Regel wie die Marke „Braucht dich“ (#754):
        {unterhaltungen, weiter}, neueste zuerst. Mit `person` nur die mit ihr. `jetzt` (Zeitpunkt mit Zeitzone) nur für Proben."""
        return self._offen("wartet_auf_mich", vor, anzahl, person, jetzt, fuer_claude)

    def ich_warte(self, vor: str | None = None, anzahl: int = ABSCHNITT_VORGABE, person: int | None = None,
                  jetzt: str | None = None, fuer_claude: bool = False) -> dict:
        """Direkte Unterhaltungen, deren letzte Nachricht von mir ist und eine Frage enthält oder die ich als wartend
        markiert habe: {unterhaltungen, weiter}, neueste zuerst."""
        return self._offen("ich_warte", vor, anzahl, person, jetzt, fuer_claude)

    def unterhaltung_wartend(self, unterhaltung_id: int, wartend: bool, wer: str = "ich") -> dict:
        """Markiert, dass ich in dieser Unterhaltung auf eine Antwort warte (oder nimmt das zurück). Geht nur, wenn die
        letzte Nachricht von mir ist; die nächste Nachricht hebt die Markierung von selbst auf."""
        self._nur_ich(wer)
        wartend = bool(_wahr(wartend))
        with self._schreiben() as db:
            u = self._unterhaltung_zeile(unterhaltung_id, False)
            letzte = self._bezug(u["id"])
            gilt = db.execute("SELECT 1 FROM wartend WHERE unterhaltung_id = ? AND nachricht_id = ?", (u["id"], letzte["id"])).fetchone()
            if wartend and not gilt:
                if u["art"] != "direkt" or letzte["richtung"] != "ausgehend":
                    raise Fehler("wartend_nicht_moeglich")
                db.execute("INSERT OR REPLACE INTO wartend (unterhaltung_id, nachricht_id, am, wer) VALUES (?, ?, ?, ?)",
                           (u["id"], letzte["id"], _jetzt(), wer))
                self._vermerken(wer, "unterhaltung", u["id"], "wartend", wert=True)
            elif not wartend and gilt:
                db.execute("DELETE FROM wartend WHERE unterhaltung_id = ?", (u["id"],))
                self._vermerken(wer, "unterhaltung", u["id"], "wartend", wert=False)
        return self.unterhaltung(u["id"])

    def unterhaltung_erledigt(self, unterhaltung_id: int, erledigt: bool, wer: str = "ich") -> dict:
        """Hakt eine Unterhaltung von Hand ab (oder nimmt das zurück), gleich welcher Art und Richtung der letzten Nachricht (#448).
        Sie steht danach nicht mehr oben, sondern im Bereich „Erledigt“; bei einer Unterhaltung nur mit automatischen Nachrichten
        gilt die letzte überhaupt (#360). Jede neue Nachricht hebt das Abhaken von selbst auf."""
        self._nur_ich(wer)
        erledigt = bool(_wahr(erledigt))
        with self._schreiben():
            u = self._unterhaltung_zeile(unterhaltung_id, False)
            alle = self._verlauf_von(u, False, {})[1]  # die Zeile des Eingangs steht für den ganzen Verlauf (#382): alle gemeinsam
            geaendert = [self._erledigt_aendern(self._unterhaltung_zeile(i, False), erledigt, wer) for i in [u["id"]] + [i for i in alle if i != u["id"]]]
            if any(geaendert):  # protokolliert selbst; Zurücknehmen ist das Rückgängig (#192)
                if erledigt:
                    self._von_hand("erledigt", None, unterhaltung=u["id"])
                else:
                    self._von_hand(None, "erledigt", unterhaltung=u["id"])
        return self.unterhaltung(u["id"])

    def _erledigt_aendern(self, u, erledigt: bool, wer: str) -> bool:
        """Hakt ab oder nimmt das zurück; True, wenn sich etwas geändert hat. Nur innerhalb einer Änderung."""
        db = self.db
        letzte = self._bezug(u["id"])
        gilt = self._erledigt(u["id"], letzte["id"])
        if erledigt and not gilt:
            db.execute("INSERT OR REPLACE INTO erledigt (unterhaltung_id, nachricht_id, am, wer) VALUES (?, ?, ?, ?)",
                       (u["id"], letzte["id"], _jetzt(), wer))
        elif not erledigt and gilt:
            db.execute("DELETE FROM erledigt WHERE unterhaltung_id = ?", (u["id"],))
        else:
            return False
        self._vermerken(wer, "unterhaltung", u["id"], "erledigt", wert=erledigt)
        return True

    # ---- Protokoll der Handgriffe (#192) ------------------------------------------------------------------------
    # Was der Betreiber im Eingang tut, ohne Nachrichtentext: Grundlage für spätere Regeln. Öffnen und Lesen zählen nicht.

    _HANDGRIFF = ("SELECT h.*, kn.art AS absender_art, kn.wert AS absender_wert FROM handgriffe h"
                  " LEFT JOIN kennungen kn ON kn.id = h.absender_id")

    def _handgriff_aus(self, nummer: int) -> dict:
        z = self._eins(self._HANDGRIFF + " WHERE h.id = ?", nummer)
        absender = None if z["absender_art"] is None else {"art": z["absender_art"], "wert": z["absender_wert"]}
        return {"id": z["id"], "zeit": z["zeit"], "art": z["art"], "unterhaltung": z["unterhaltung_id"], "absender": absender,
                "konto": z["konto_id"], "kanal": z["kanal"], "betreff_muster": z["betreff_muster"],
                "geantwortet": bool(z["geantwortet"]), "zurueckgenommen": z["zurueck"],
                "bis": z["bis"] if self._spaeter else None, "ohne_antwort": bool(self._spaeter and z["ohne_antwort"])}

    def _absender_von(self, unterhaltung_id: int) -> int | None:
        """Der fremde Absender der letzten eingehenden Nachricht einer Unterhaltung."""
        z = self.db.execute("SELECT n.absender_id FROM nachrichten n JOIN kennungen kn ON kn.id = n.absender_id"
                            " WHERE n.unterhaltung_id = ? AND n.richtung = 'eingehend' AND kn.eigen = 0"
                            " ORDER BY n.zeit DESC, n.id DESC LIMIT 1", (unterhaltung_id,)).fetchone()
        return z and z[0]

    def _handgriff_eintragen(self, art: str, unterhaltung_id: int | None, absender_id: int | None, wirkung: bool,
                             bis: str | None = None, ohne_antwort: bool = False, zeit: str | None = None) -> int:
        """Schreibt einen Eintrag; nur innerhalb einer Änderung. Ohne Unterhaltung gilt die, in der der Absender zuletzt
        geschrieben hat. Vom Betreff bleibt nur das Muster der letzten Nachricht, vom Text nichts."""
        db = self.db
        if unterhaltung_id is None and absender_id is not None:
            z = db.execute("SELECT unterhaltung_id FROM nachrichten WHERE absender_id = ? ORDER BY zeit DESC, id DESC LIMIT 1",
                           (absender_id,)).fetchone()
            unterhaltung_id = z and z[0]
        if art == "erledigt" and unterhaltung_id is not None:  # ein neues Abhaken löst ein älteres, noch geltendes ab
            db.execute("UPDATE handgriffe SET zurueck = ? WHERE art = 'erledigt' AND unterhaltung_id = ? AND zurueck IS NULL",
                       (_jetzt(), unterhaltung_id))
        u = unterhaltung_id and db.execute(
            "SELECT u.konto_id, k.kanal, (SELECT betreff FROM nachrichten WHERE unterhaltung_id = u.id ORDER BY zeit DESC, id DESC"
            " LIMIT 1) AS betreff, EXISTS (SELECT 1 FROM nachrichten WHERE unterhaltung_id = u.id AND richtung = 'ausgehend')"
            " AS geantwortet FROM unterhaltungen u JOIN konten k ON k.id = u.konto_id WHERE u.id = ?", (unterhaltung_id,)).fetchone()
        if u:
            kanal = u["kanal"]
        else:  # ohne Unterhaltung: der Kanal folgt der Art der Kennung (mail ergibt mail)
            kennung = absender_id and db.execute("SELECT art FROM kennungen WHERE id = ?", (absender_id,)).fetchone()
            kanal = kennung["art"] if kennung else ""
        spalten = "zeit, art, unterhaltung_id, absender_id, konto_id, kanal, betreff_muster, geantwortet, wirkung"
        werte = [zeit or _jetzt(), art, unterhaltung_id, absender_id, u["konto_id"] if u else None, kanal,
                 regeln.betreff_muster(u["betreff"]) if u else "", int(bool(u and u["geantwortet"])), int(wirkung)]
        if self._spaeter:
            spalten, werte = spalten + ", bis, ohne_antwort", werte + [bis, int(ohne_antwort)]
        return db.execute(f"INSERT INTO handgriffe ({spalten}) VALUES ({', '.join('?' * len(werte))})", werte).lastrowid

    def _handgriff_offen(self, art: str, unterhaltung: int | None = None, absender: int | None = None,
                         mit_wirkung: bool = False) -> int | None:
        """Der jüngste geltende Eintrag dieser Art zum Absender (wenn genannt) oder zur Unterhaltung; mit_wirkung: nur
        einer, der etwas geändert hat."""
        spalte, wert = ("absender_id", absender) if absender is not None else ("unterhaltung_id", unterhaltung)
        z = self.db.execute(f"SELECT id FROM handgriffe WHERE art = ? AND {spalte} = ? AND zurueck IS NULL"
                            + (" AND wirkung = 1" if mit_wirkung else "") + " ORDER BY id DESC LIMIT 1", (art, wert)).fetchone()
        return z and z[0]

    def _von_hand(self, art: str | None, gegenteil: str | None, unterhaltung: int | None = None,
                  absender: int | None = None) -> int | None:
        """Abhaken und Aufheben von Hand: Gilt ein Eintrag des Gegenteils, der etwas geändert hat, ist das dessen Rückgängig
        und er wird als zurückgenommen markiert; sonst entsteht ein Eintrag mit Wirkung (seine Nummer kommt zurück). Nur
        innerhalb einer Änderung."""
        if not self._handgriffe:
            return None
        alt = gegenteil and self._handgriff_offen(gegenteil, unterhaltung, absender, mit_wirkung=True)
        if alt:
            self.db.execute("UPDATE handgriffe SET zurueck = ? WHERE id = ?", (_jetzt(), alt))
        elif art:
            return self._handgriff_eintragen(art, unterhaltung, absender, True)
        return None

    def handgriff(self, art, unterhaltung_id: int, wer: str = "ich", bis: str | None = None, ohne_antwort: bool = False) -> dict:
        """Ein Handgriff im Eingang (HANDGRIFF_ARTEN), nur vom Betreiber: genau ein Eintrag im Protokoll. erledigt hakt
        „Wartet auf dich“ ab, doch_persoenlich legt den Absender als persönlich fest, nicht_persoenlich hebt das auf;
        wichtig hebt den Absender hervor (#207); spaeter stellt die Unterhaltung bis `bis` zurück (Zeitpunkt mit Zeitzone, in der
        Zukunft, höchstens ein Jahr voraus; `ohne_antwort` nur, wenn die letzte Nachricht ausgehend ist, #206); die übrigen halten
        nur fest. nicht_persoenlich legt, wo nichts schützt, sofort den Filter an (#717, `regel` in der Antwort). Ist erledigt, doch_persoenlich oder wichtig schon so eingetragen, ändert sich nichts und der geltende Eintrag
        kommt zurück. Jeder weitere Handgriff löst ein geltendes Später ab."""
        self._nur_ich(wer)
        if not isinstance(art, str) or art not in HANDGRIFF_ARTEN:
            raise Fehler("handgriff_art")
        ohne_antwort = bool(_wahr(ohne_antwort))
        if art == "spaeter":
            bis = self._spaeter_bis(bis)
        elif bis is not None:
            raise Fehler("handgriff_bis")
        if ohne_antwort and art != "spaeter":
            raise Fehler("handgriff_ohne_antwort")
        with self._schreiben() as db:
            u = self._unterhaltung_zeile(unterhaltung_id, False)
            # Die Zeile des Eingangs steht für den ganzen Verlauf (#382): der Handgriff gilt für jede seiner Unterhaltungen, die ihn
            # zulässt (eine, in der er nicht geht, bleibt außen vor); die genannte kommt zuerst, ihr Eintrag kommt zurück.
            vertreter, alle = self._verlauf_von(u, False, {})
            ziele = [u["id"]] + [i for i in alle if i != u["id"]]
            zeit, ergebnis, erster, filter_neu = _jetzt(), None, None, None
            filterbar = art == "nicht_persoenlich" and self._filterbar(ziele)  # vorher: der Handgriff hebt eine Festlegung auf
            for nummer in ziele:
                db.execute("SAVEPOINT handgriff")
                try:
                    gesetzt = self._handgriff_setzen(art, self._unterhaltung_zeile(nummer, False), bis, ohne_antwort, wer, zeit)
                    ergebnis = ergebnis or gesetzt
                    if filterbar:
                        angelegt = self._filter_anlegen(nummer, gesetzt[0])
                        filter_neu = filter_neu or angelegt
                except Fehler as f:
                    db.execute("ROLLBACK TO handgriff")
                    erster = erster or f
                db.execute("RELEASE handgriff")
            if ergebnis is None:
                raise erster
        eintrag = self._handgriff_aus(ergebnis[0])
        if filter_neu:
            eintrag["regel"] = {"id": filter_neu}
        return eintrag

    def _handgriff_setzen(self, art: str, u, bis, ohne_antwort: bool, wer: str, zeit: str) -> tuple[int, int | None]:
        """Ein Handgriff an einer Unterhaltung, innerhalb einer Änderung: (Nummer des Eintrags, Absender)."""
        db = self.db
        if ohne_antwort:
            letzte = self._letzte_zaehlende(u["id"])
            if letzte is None or letzte["richtung"] != "ausgehend":
                raise Fehler("handgriff_ohne_antwort")
        if self._spaeter:  # jeder weitere Handgriff löst ein geltendes Später ab, ein erneutes Später ersetzt es
            db.execute("UPDATE handgriffe SET zurueck = ? WHERE art = 'spaeter' AND unterhaltung_id = ? AND zurueck IS NULL",
                       (zeit, u["id"]))
        absender, wirkung, alt = self._absender_von(u["id"]), art == "spaeter", None
        if art == "erledigt":
            wirkung = self._erledigt_aendern(u, True, wer)
            alt = None if wirkung else self._handgriff_offen(art, u["id"])
        elif art in ("doch_persoenlich", "nicht_persoenlich"):
            if absender is None and art == "doch_persoenlich":
                raise Fehler("handgriff_ohne_absender")
            wirkung = absender is not None and self._persoenlich_aendern(absender, art == "doch_persoenlich", wer)
            alt = None if wirkung or art == "nicht_persoenlich" else self._handgriff_offen(art, absender=absender)
        elif art == "wichtig":
            if absender is None:
                raise Fehler("handgriff_ohne_absender")
            alt = self._handgriff_offen(art, absender=absender, mit_wirkung=True)
            wirkung = alt is None
        nummer = alt or self._handgriff_eintragen(art, u["id"], absender, wirkung, bis, ohne_antwort, zeit)
        self._regel_doch(art, absender, nummer)
        return nummer, absender

    @staticmethod
    def _spaeter_bis(bis) -> str:
        """Prüft `bis` eines Später: Zeitpunkt mit Zeitzone, in der Zukunft, höchstens ein Jahr voraus; liefert UTC."""
        if not isinstance(bis, str):
            raise Fehler("handgriff_bis")
        try:
            utc = regeln.zeitpunkt_lesen(bis)
        except Fehler:
            raise Fehler("handgriff_bis") from None
        grenze = (datetime.now(timezone.utc) + timedelta(days=SPAETER_HOECHSTENS_TAGE)).strftime("%Y-%m-%dT%H:%M:%SZ")
        if not _jetzt() < utc <= grenze:
            raise Fehler("handgriff_bis")
        return utc

    def handgriff_zuruecknehmen(self, handgriff_id: int, wer: str = "ich") -> dict:
        """Nimmt einen Handgriff zurück: Seine Wirkung wird aufgehoben, der Eintrag bleibt als zurückgenommen stehen.
        Eine zweite Rücknahme lehnt der Speicher ab (handgriff_zurueck)."""
        self._nur_ich(wer)
        nummer = self._nummer(handgriff_id)
        with self._schreiben() as db:
            z = self._eins("SELECT * FROM handgriffe WHERE id = ?", nummer)
            if z["zurueck"] is not None:
                raise Fehler("handgriff_zurueck")
            weitere = []
            if z["unterhaltung_id"] is not None:  # was in einem Zug für den ganzen Verlauf gesetzt wurde, geht in einem Zug zurück (#382)
                try:
                    ids = self._verlauf_von(self._unterhaltung_zeile(z["unterhaltung_id"], False), False, {})[1]
                except Fehler:
                    ids = [z["unterhaltung_id"]]
                weitere = db.execute("SELECT * FROM handgriffe WHERE zeit = ? AND art = ? AND id != ? AND zurueck IS NULL"
                                     " AND unterhaltung_id IN (" + ",".join("?" * len(ids)) + ")", (z["zeit"], z["art"], nummer, *ids)).fetchall()
            for h in (z, *weitere):
                if h["wirkung"] and h["art"] == "erledigt" and h["unterhaltung_id"] is not None:
                    if db.execute("DELETE FROM erledigt WHERE unterhaltung_id = ?", (h["unterhaltung_id"],)).rowcount:
                        self._vermerken(wer, "unterhaltung", h["unterhaltung_id"], "erledigt", wert=False)
                elif h["wirkung"] and h["art"] in ("doch_persoenlich", "nicht_persoenlich") and h["absender_id"] is not None:
                    self._persoenlich_aendern(h["absender_id"], h["art"] == "nicht_persoenlich", wer)
                self._regel_nach_ruecknahme(h)
                db.execute("UPDATE handgriffe SET zurueck = ? WHERE id = ?", (_jetzt(), h["id"]))
        return self._handgriff_aus(nummer)

    def handgriffe(self, vor: str | None = None, anzahl: int = ABSCHNITT_VORGABE, art: str | None = None,
                   unterhaltung: int | None = None, zurueckgenommene: bool = False, fuer_claude: bool = False) -> dict:
        """Das Protokoll, neueste zuerst, in Abschnitten: {handgriffe, weiter}. Zurückgenommene nur mit zurueckgenommene.
        Nur für den Betreiber; Claude bekommt es nicht (nur_ich)."""
        self._nicht_fuer_claude(fuer_claude)
        anzahl, marke = _anzahl(anzahl), _marke_lesen(vor)
        if art is not None and (not isinstance(art, str) or art not in HANDGRIFF_ARTEN):
            raise Fehler("handgriff_art")
        sql, werte = "SELECT id, zeit FROM handgriffe WHERE 1", []
        if not _wahr(zurueckgenommene):
            sql += " AND zurueck IS NULL"
        if art is not None:
            sql, werte = sql + " AND art = ?", werte + [art]
        if unterhaltung is not None:
            sql, werte = sql + " AND unterhaltung_id = ?", werte + [self._nummer(unterhaltung)]
        if marke:
            sql, werte = sql + " AND (zeit, id) < (?, ?)", werte + list(marke)
        zeilen = self.db.execute(sql + " ORDER BY zeit DESC, id DESC LIMIT ?", werte + [anzahl + 1]).fetchall()
        mehr, zeilen = len(zeilen) > anzahl, zeilen[:anzahl]
        return {"handgriffe": [self._handgriff_aus(z["id"]) for z in zeilen],
                "weiter": _marke(zeilen[-1]["zeit"], zeilen[-1]["id"]) if mehr else None}

    # ---- Absender-Regeln „Immer für diesen Absender“ (#245) -------------------------------------------------------
    # Eine Regel entsteht nur durch ausdrückliche Wahl des Betreibers; ohne sie gilt „Nicht persönlich“ nur für die eine Mail.

    _REGEL_ZEILE = ("SELECT r.*, kn.art AS kennung_art, kn.wert, kn.name, h.zeit AS beleg_zeit, h.unterhaltung_id AS beleg_unterhaltung"
                    " FROM absender_regeln r LEFT JOIN kennungen kn ON kn.id = r.kennung_id LEFT JOIN handgriffe h ON h.id = r.handgriff_id")

    def _regel_aus(self, nummer: int) -> dict:
        z = self._eins(self._REGEL_ZEILE + " WHERE r.id = ?", nummer)
        belege = [] if z["beleg_zeit"] is None else [{"zeit": z["beleg_zeit"], "unterhaltung": z["beleg_unterhaltung"]}]
        if z["art"] == "absender":
            wirkung = (" (EXISTS (SELECT 1 FROM nachrichten rn WHERE rn.unterhaltung_id = u.id AND rn.absender_id = ?1"
                       + _absender_wirkt("?1") + ") OR (" + _NUR_EIGENE
                       + " AND ?1 IN (" + _AN_FILTER + ") AND EXISTS (SELECT 1 FROM nachrichten fn JOIN empfaenger fe ON fe.nachricht_id = fn.id"
                       " WHERE fn.unterhaltung_id = u.id AND fe.kennung_id = ?1)))")
            werte = (z["kennung_id"],)
        else:
            wirkung, werte = _muster_passt("?", "?") + " AND" + _OHNE_ANTWORT, (z["art"], z["muster"], z["muster"])
        betroffen = self.db.execute(
            "SELECT u.titel, u.letzte_zeit FROM unterhaltungen u WHERE u.art NOT IN ('gruppe', 'automatisch', 'an_mich') AND" + wirkung
            + " AND NOT" + _FESTGELEGT + " AND NOT" + _KONTAKT + " ORDER BY u.letzte_zeit DESC, u.id DESC", werte).fetchall()
        # betrifft/beispiele (#246): so viele Unterhaltungen stehen durch die Regel unter „Rundschreiben“; nur Titel und Zeit, kein Text.
        absender = {"art": z["kennung_art"], "wert": z["wert"], "name": z["name"]} if z["art"] == "absender" else None
        return {"id": z["id"], "art": z["art"], "muster": z["muster"], "absender": absender, "ziel": z["ziel"],
                "zeit": z["zeit"], "belege": belege, "aufgehoben": z["aufgehoben"], "betrifft": len(betroffen),
                "vorschlag": self._regel_vorschlag_zu(nummer),
                "beispiele": [{"titel": b["titel"], "zeit": b["letzte_zeit"]} for b in betroffen[:3]]}

    def _regelfaehig(self, kennung_id: int, ohne_regel: bool = True) -> bool:
        """Keine eigene Kennung, kein bekannter Kontakt (Person vom Betreiber bestätigt, wie _KONTAKT), nicht als persönlich
        festgelegt; mit ohne_regel gilt auch noch keine Regel für den Absender."""
        sql = ("SELECT 1 FROM kennungen kn WHERE kn.id = ? AND kn.eigen = 0 AND NOT (kn.person_id IS NOT NULL AND kn.stand = 'bestaetigt')"
               " AND NOT EXISTS (SELECT 1 FROM persoenliche_absender WHERE kennung_id = kn.id)")
        if ohne_regel:
            sql += " AND NOT EXISTS (SELECT 1 FROM absender_regeln WHERE kennung_id = kn.id AND aufgehoben IS NULL)"
        return self.db.execute(sql, (kennung_id,)).fetchone() is not None

    def _filterbar(self, unterhaltungen: list[int]) -> bool:
        """Schutz für den Filter aus „Nicht persönlich“ (#717), über alle Unterhaltungen der Zeile: kein Filter, wenn der Betreiber
        dort schon geantwortet hat (Eingehendes und Ausgehendes), ein bestätigter Kontakt beteiligt oder ein Beteiligter
        festgelegt ist. Nur innerhalb einer Änderung, vor dem Handgriff."""
        if not self._absender_regeln:
            return False
        ids = json.dumps(unterhaltungen)
        richtungen = self.db.execute("SELECT COUNT(DISTINCT richtung) FROM nachrichten WHERE unterhaltung_id IN"
                                     " (SELECT value FROM json_each(?))", (ids,)).fetchone()[0]
        return richtungen == 1 and not self.db.execute(
            "SELECT 1 FROM beteiligte b JOIN kennungen kn ON kn.id = b.kennung_id WHERE b.unterhaltung_id IN (SELECT value FROM json_each(?))"
            " AND kn.eigen = 0 AND ((kn.person_id IS NOT NULL AND kn.stand = 'bestaetigt')"
            " OR EXISTS (SELECT 1 FROM persoenliche_absender pa WHERE pa.kennung_id = kn.id))", (ids,)).fetchone()

    def _filter_anlegen(self, unterhaltung: int, handgriff: int) -> int | None:
        """Der Filter für das eine Gegenüber (nie in Gruppen): der Absender, bei nur eigenen Mails die Empfängeradresse. Keiner,
        wenn es schon einen gibt, mit dieser Kennung je ein Gespräch lief oder sie angeschrieben wurde (an eine Empfängeradresse
        zählen Weiterleitungen nicht). Nur innerhalb einer Änderung."""
        db = self.db
        u = db.execute("SELECT u.art, k.kanal FROM unterhaltungen u JOIN konten k ON k.id = u.konto_id WHERE u.id = ?", (unterhaltung,)).fetchone()
        if u["art"] == "gruppe":
            return None
        gegenueber = [z[0] for z in db.execute(
            "SELECT DISTINCT n.absender_id FROM nachrichten n JOIN kennungen kn ON kn.id = n.absender_id"
            " WHERE n.unterhaltung_id = ? AND n.richtung = 'eingehend' AND kn.eigen = 0", (unterhaltung,))]
        weiterleitungen_zaehlen = True
        if u["kanal"] == "mail" and not db.execute("SELECT 1 FROM nachrichten WHERE unterhaltung_id = ? AND richtung = 'eingehend'",
                                                   (unterhaltung,)).fetchone():
            weiterleitungen_zaehlen = False
            gegenueber = [z[0] for z in db.execute(
                "SELECT DISTINCT e.kennung_id FROM nachrichten n JOIN empfaenger e ON e.nachricht_id = n.id"
                " JOIN kennungen kn ON kn.id = e.kennung_id WHERE n.unterhaltung_id = ? AND kn.eigen = 0", (unterhaltung,))]
        if len(gegenueber) != 1 or not self._regelfaehig(gegenueber[0]) or self._angeschrieben(gegenueber[0], weiterleitungen_zaehlen):
            return None
        return db.execute("INSERT INTO absender_regeln (kennung_id, ziel, zeit, handgriff_id) VALUES (?, 'rundschreiben', ?, ?)",
                          (gegenueber[0], _jetzt(), handgriff)).lastrowid

    def _entfernbar(self, u: dict) -> str | None:
        """Wo steht „Aus Inbox entfernen“ (#736)? `offen` neben „Erledigt“, wenn nichts die Unterhaltung schützt, `mehr` hinter ⋯
        (bestätigter Kontakt, angeschrieben, festgelegt, mehrere fremde Beteiligte), None in Gruppen."""
        if u["art"] == "gruppe":
            return None
        fremde = [z[0] for z in self.db.execute(
            "SELECT kn.id FROM beteiligte b JOIN kennungen kn ON kn.id = b.kennung_id WHERE b.unterhaltung_id = ? AND kn.eigen = 0",
            (u["id"],))]
        offen = (u["art"] == "direkt" and len(fremde) <= 1 and self._filterbar(self._verlauf_ids(u["id"]))
                 and not any(self._angeschrieben(k, False) for k in fremde))
        return "offen" if offen else "mehr"

    def _regel_doch(self, art: str, absender: int | None, nummer: int | None) -> None:
        """„Doch persönlich“ hebt die geltende Regel des Absenders auf (aufgehoben_durch); nur innerhalb einer Änderung."""
        if art == "doch_persoenlich" and self._absender_regeln and absender is not None:
            self.db.execute("UPDATE absender_regeln SET aufgehoben = ?, aufgehoben_durch = ? WHERE kennung_id = ? AND aufgehoben IS NULL",
                            (_jetzt(), nummer, absender))

    def _regel_nach_ruecknahme(self, z) -> None:
        """Rücknahme eines Handgriffs: Das begründende „Nicht persönlich“ hebt seine Regel auf; die Rücknahme eines „Doch
        persönlich“ stellt die Regel wieder her, die es aufgehoben hat, solange ihr Beleg gilt und keine andere Regel für den
        Absender gilt. Nur innerhalb einer Änderung."""
        if not self._absender_regeln:
            return
        if z["art"] == "nicht_persoenlich":
            self.db.execute("UPDATE absender_regeln SET aufgehoben = ? WHERE handgriff_id = ? AND aufgehoben IS NULL", (_jetzt(), z["id"]))
        elif z["art"] == "doch_persoenlich":
            self.db.execute("UPDATE absender_regeln SET aufgehoben = NULL, aufgehoben_durch = NULL WHERE aufgehoben_durch = ?"
                            " AND handgriff_id IN (SELECT id FROM handgriffe WHERE zurueck IS NULL) AND NOT EXISTS (SELECT 1"
                            " FROM absender_regeln a WHERE a.kennung_id = absender_regeln.kennung_id AND a.aufgehoben IS NULL)", (z["id"],))

    def regel_anlegen(self, handgriff_id: int, absender: dict, wer: str = "ich") -> dict:
        """Legt auf ausdrückliche Wahl eine Regel an: Unterhaltungen (außer Gruppen), in denen der Absender geschrieben hat,
        stehen unter „Rundschreiben“, auch frühere und künftige. Geprüft wird nur der Beleg: ein geltendes „Nicht persönlich“
        in einer Unterhaltung, in der er geschrieben hat (sonst regel_ohne_handgriff), und ein regelfähiger Absender (sonst
        regel_absender). Gilt schon eine Regel für ihn, kommt sie zurück."""
        self._nur_ich(wer)
        angabe = _nur(absender, {"art", "wert"})
        art, wert = regeln.kennung_lesen(angabe.get("art"), angabe.get("wert"), self.landesvorwahl)
        if isinstance(handgriff_id, bool) or not isinstance(handgriff_id, int) or not 0 < handgriff_id <= _GROESSTE_ZAHL:
            raise Fehler("regel_ohne_handgriff")  # ein unbekannter oder ungültiger Handgriff ist kein Beleg
        nummer = handgriff_id
        with self._schreiben() as db:
            h = db.execute("SELECT * FROM handgriffe WHERE id = ?", (nummer,)).fetchone()
            kn = db.execute("SELECT id FROM kennungen WHERE art = ? AND wert = ?", (art, wert)).fetchone()
            if h is None or h["zurueck"] is not None or h["art"] != "nicht_persoenlich" or kn is None or not db.execute(
                    "SELECT 1 FROM nachrichten WHERE unterhaltung_id = ? AND absender_id = ?", (h["unterhaltung_id"], kn["id"])).fetchone():
                raise Fehler("regel_ohne_handgriff")
            if not self._regelfaehig(kn["id"], ohne_regel=False):
                raise Fehler("regel_absender")
            alt = db.execute("SELECT id FROM absender_regeln WHERE kennung_id = ? AND aufgehoben IS NULL", (kn["id"],)).fetchone()
            regel = alt[0] if alt else db.execute("INSERT INTO absender_regeln (kennung_id, ziel, zeit, handgriff_id)"
                                                  " VALUES (?, 'rundschreiben', ?, ?)", (kn["id"], _jetzt(), nummer)).lastrowid
        return self._regel_aus(regel)

    def regel_muster_anlegen(self, muster: dict, wer: str = "ich") -> dict:
        """Legt auf ausdrückliche Wahl eine Muster-Regel an (#269): alle Absender einer Domain oder ein Betreff-Muster. Unterhaltungen
        mit passender eingehender Nachricht stehen unter „Rundschreiben“ (nicht Gruppen und Meldungen), außer der Betreiber hat
        geantwortet, ein bekannter Kontakt ist beteiligt oder ein Absender ist als persönlich festgelegt. Ungültiges Muster:
        regel_muster; ein Muster, das keine Unterhaltung träfe: regel_leer. Gilt schon dieselbe Regel, kommt sie zurück."""
        self._nur_ich(wer)
        angabe = _nur(muster, {"art", "wert"})
        art, wert = regeln.muster_lesen(angabe.get("art"), angabe.get("wert"))
        with self._schreiben() as db:
            alt = [z[0] for z in db.execute("SELECT id FROM absender_regeln WHERE art = ? AND aufgehoben IS NULL"
                                            " AND muster = ?", (art, wert))] if art == "domain" else [
                z[0] for z in db.execute("SELECT id, muster FROM absender_regeln WHERE art = 'betreff' AND aufgehoben IS NULL")
                if z[1].casefold() == wert.casefold()]
            if alt:
                regel = alt[0]
            else:
                if not db.execute("SELECT 1 FROM unterhaltungen u WHERE u.art NOT IN ('gruppe', 'automatisch', 'an_mich') AND"
                                  + _muster_passt("?", "?") + " AND" + _OHNE_ANTWORT + " AND NOT" + _FESTGELEGT + " AND NOT" + _KONTAKT
                                  + " LIMIT 1", (art, wert, wert)).fetchone():
                    raise Fehler("regel_leer")
                regel = db.execute("INSERT INTO absender_regeln (art, muster, ziel, zeit) VALUES (?, ?, 'rundschreiben', ?)",
                                   (art, wert, _jetzt())).lastrowid
        return self._regel_aus(regel)

    def regel_zuruecknehmen(self, regel_id: int, wer: str = "ich") -> dict:
        """Hebt eine Regel auf (Rückgängig): Sie bleibt als aufgehoben stehen, die Unterhaltungen stehen wieder wie vorher.
        Eine zweite Rücknahme lehnt der Speicher ab (regel_zurueck)."""
        self._nur_ich(wer)
        nummer = self._nummer(regel_id)
        with self._schreiben() as db:
            if self._eins("SELECT aufgehoben FROM absender_regeln WHERE id = ?", nummer)["aufgehoben"] is not None:
                raise Fehler("regel_zurueck")
            db.execute("UPDATE absender_regeln SET aufgehoben = ? WHERE id = ?", (_jetzt(), nummer))
        return self._regel_aus(nummer)

    def regeln(self, fuer_claude: bool = False) -> list[dict]:
        """Die geltenden Regeln mit Absender, Ziel, Zeitpunkt und Beleg, neueste zuerst. Nur für den Betreiber (nur_ich)."""
        self._nicht_fuer_claude(fuer_claude)
        return [self._regel_aus(z[0]) for z in self.db.execute(
            "SELECT id FROM absender_regeln WHERE aufgehoben IS NULL ORDER BY zeit DESC, id DESC")]

    # ---- Vorschläge für Regeln (#270) --------------------------------------------------------------------------------
    # Domain und Betreff-Anfang als Vorschlag, entweder von den Regeln (Nulllinie, ohne Modell) oder von Claude über den Konnektor.
    # Wirksam wird nichts, bevor der Betreiber übernimmt; Claude kann nicht übernehmen. „Betrifft“ und „beantwortet“ rechnet der
    # Dienst nach denselben Bedingungen wie die Regel selbst. Ein Nein gilt auch später.

    _VORSCHLAG_ZUSTAENDE = ("wartend", "uebernommen", "abgelehnt")
    _KORREKTUR_ARTEN = ("nicht_persoenlich", "doch_persoenlich", "stimmt_nicht")
    _VORSCHLAG_BASIS = (" u.art NOT IN ('gruppe', 'automatisch', 'an_mich') AND NOT" + _FESTGELEGT + " AND NOT" + _KONTAKT)
    _VORSCHLAG_PASST = ("n.richtung = 'eingehend' AND CASE ? WHEN 'domain' THEN muster_domain(mk.art, mk.wert, ?)"
                        " ELSE muster_betreff(n.betreff, ?) END")
    # Alle eingehenden Nachrichten, einmal gelesen statt je Muster (#272); passend zugeordnet in _muster_zuordnen.
    _EINGEHEND = ("SELECT n.id, n.absender_id, n.unterhaltung_id AS u_id, n.betreff, mk.art AS k_art, mk.wert AS k_wert FROM nachrichten n"
                  " LEFT JOIN kennungen mk ON mk.id = n.absender_id WHERE n.richtung = 'eingehend' ORDER BY n.zeit DESC, n.id DESC")

    def _regel_vorschlag_zu(self, regel: int) -> dict | None:
        z = self.db.execute("SELECT id, herkunft FROM regel_vorschlaege WHERE regel_id = ?", (regel,)).fetchone()
        return {"id": z["id"], "herkunft": z["herkunft"]} if z else None

    def _vorschlag_unterhaltungen(self, fuer_claude: bool = False) -> dict:
        """Die Unterhaltungen, die ein Vorschlag erfassen darf, mit `offen` (ohne Antwort). Die Bedingungen werden je Unterhaltung
        einmal geprüft, nicht je Nachricht: Sonst wüchse die Arbeit mit dem Quadrat ihrer Länge (#272)."""
        return {z["id"]: z for z in self.db.execute(
            "SELECT u.id, u.titel, u.letzte_zeit, (" + _OHNE_ANTWORT + ") AS offen FROM unterhaltungen u JOIN konten k ON k.id = u.konto_id"
            " WHERE" + self._VORSCHLAG_BASIS + (_FUER_CLAUDE if fuer_claude else ""))}

    def _muster_zuordnen(self, muster: list[tuple[str, str]]) -> dict[tuple[str, str], list]:
        """Zu jedem Muster (art, wert) die passenden eingehenden Nachrichten, neueste zuerst, in einem Durchgang; was passt,
        entscheidet wie bei der Regel (regeln.muster_passt_domain und muster_passt_betreff)."""
        treffer = {m: [] for m in muster}
        domains, anfaenge = {}, {}
        for art, wert in treffer:
            if art == "domain":
                domains[wert] = (art, wert)
            else:
                anfaenge.setdefault(wert.casefold(), []).append((art, wert))
        if not treffer:
            return treffer
        laengen = {len(a) for a in anfaenge}
        for z in self.db.execute(self._EINGEHEND):
            adresse = (z["k_wert"] or "").lower() if z["k_art"] == "mail" else ""
            if "@" in adresse and (m := domains.get(adresse.rsplit("@", 1)[1])):
                treffer[m].append(z)
            if anfaenge:
                betreff = " ".join(unicodedata.normalize("NFC", z["betreff"] or "").split()).casefold()
                for laenge in laengen:
                    for m in anfaenge.get(betreff[:laenge], ()) if len(betreff) >= laenge else ():
                        treffer[m].append(z)
        return treffer

    def _vorschlag_bilanzen(self, muster: list[tuple[str, str]], fuer_claude: bool = False, unterhaltungen: dict | None = None) -> dict:
        """Was die Muster träfen, gerechnet aus den Daten, je (art, wert): Unterhaltungen ohne Antwort (betrifft), mit Antwort des
        Betreibers (beantwortet, sie bleiben), die passenden eingehenden Nachrichten der betroffenen (neueste zuerst) und deren
        Absender. Mit fuer_claude zählt nur, was Claude sehen darf."""
        if not muster:
            return {}
        if unterhaltungen is None:
            unterhaltungen = self._vorschlag_unterhaltungen(fuer_claude)
        return {m: self._bilanz_aus([z for z in zeilen if z["u_id"] in unterhaltungen], unterhaltungen)
                for m, zeilen in self._muster_zuordnen(muster).items()}

    @staticmethod
    def _bilanz_aus(zeilen: list, unterhaltungen: dict) -> dict:
        offen = [z for z in zeilen if unterhaltungen[z["u_id"]]["offen"]]
        betroffen = sorted({z["u_id"]: unterhaltungen[z["u_id"]] for z in offen}.values(), key=lambda u: (u["letzte_zeit"], u["id"]), reverse=True)
        return {"betrifft": len(betroffen), "beantwortet": len({z["u_id"] for z in zeilen if not unterhaltungen[z["u_id"]]["offen"]}),
                "nachrichten": [z["id"] for z in offen], "absender": len({z["absender_id"] for z in offen}),
                "freemail": sum(1 for z in offen if z["k_art"] == "mail" and z["k_wert"].rsplit("@", 1)[-1].lower() in regeln.FREEMAIL),
                "beispiele": [{"titel": u["titel"], "zeit": u["letzte_zeit"]} for u in betroffen[:3]]}

    def _vorschlag_bilanz(self, art: str, muster: str, fuer_claude: bool = False) -> dict:
        return self._vorschlag_bilanzen([(art, muster)], fuer_claude)[(art, muster)]

    @staticmethod
    def _vorschlag_grenzen(art: str, muster: str, bilanz: dict) -> None:
        """Die Untergrenze für jeden Vorschlag, von den Regeln wie von Claude: keine Freemail-Domain, genug Nachrichten von genug
        Absendern, und weniger beantwortete als betroffene Unterhaltungen."""
        if (art == "domain" and muster in regeln.FREEMAIL) or (art == "betreff" and bilanz["freemail"] * 2 > len(bilanz["nachrichten"])):
            raise Fehler("vorschlag_freemail")  # träfe vor allem einzelne Menschen
        if (len(bilanz["nachrichten"]) < regeln.VORSCHLAG_NACHRICHTEN_MINDEST or bilanz["absender"] < regeln.VORSCHLAG_ABSENDER_MINDEST):
            raise Fehler("vorschlag_zu_wenig")
        if bilanz["beantwortet"] >= bilanz["betrifft"]:
            raise Fehler("vorschlag_beantwortet")

    def _vorschlag_stand(self, art: str, muster: str) -> tuple[str | None, int | None]:
        """Was zu diesem Muster schon da ist: ('regel', None) bei geltender Regel; ('abgelehnt', Nummer), wenn der Betreiber Nein
        gesagt oder die übernommene Regel zurückgenommen hat (bei Betreff-Mustern gilt das auch für ein längeres oder kürzeres
        Muster, das mit demselben Anfang beginnt); ('wartend', Nummer) bei einem wartenden Vorschlag mit demselben Muster."""
        fall = muster.casefold()
        if any(z[0].casefold() == fall for z in self.db.execute("SELECT muster FROM absender_regeln WHERE art = ? AND aufgehoben IS NULL", (art,))):
            return "regel", None
        zeilen = self.db.execute("SELECT v.id, v.muster, v.zustand, r.aufgehoben FROM regel_vorschlaege v"
                                 " LEFT JOIN absender_regeln r ON r.id = v.regel_id WHERE v.art = ? ORDER BY v.id", (art,)).fetchall()
        for z in zeilen:
            alt = z["muster"].casefold()
            verwandt = alt == fall or (art == "betreff" and (alt.startswith(fall) or fall.startswith(alt)))
            if verwandt and (z["zustand"] == "abgelehnt" or (z["zustand"] == "uebernommen" and z["aufgehoben"] is not None)):
                return "abgelehnt", z["id"]
        for z in zeilen:
            if z["zustand"] == "wartend" and z["muster"].casefold() == fall:
                return "wartend", z["id"]
        return None, None

    def _vorschlag_ablegen(self, db, art: str, muster: str, herkunft: str, belege: list[int]) -> int:
        nummer = db.execute("INSERT INTO regel_vorschlaege (art, muster, herkunft, zeit) VALUES (?, ?, ?, ?)",
                            (art, muster, herkunft, _jetzt())).lastrowid
        db.executemany("INSERT INTO regel_vorschlag_belege (vorschlag_id, nachricht_id) VALUES (?, ?)", [(nummer, b) for b in belege])
        return nummer

    def _regel_vorschlag_aus(self, nummer: int, bilanz: dict | None = None) -> dict:
        z = self._eins("SELECT * FROM regel_vorschlaege WHERE id = ?", nummer)
        b = bilanz or self._vorschlag_bilanz(z["art"], z["muster"])
        return {"id": z["id"], "art": z["art"], "muster": z["muster"], "herkunft": z["herkunft"], "zustand": z["zustand"],
                "zeit": z["zeit"], "entschieden": z["entschieden"], "regel": z["regel_id"],
                "belege": [r[0] for r in self.db.execute("SELECT nachricht_id FROM regel_vorschlag_belege WHERE vorschlag_id = ?"
                                                         " ORDER BY nachricht_id", (nummer,))],
                "betrifft": b["betrifft"], "beantwortet": b["beantwortet"], "nachrichten": len(b["nachrichten"]),
                "absender": b["absender"], "beispiele": b["beispiele"]}

    def _regel_kandidaten(self) -> list[tuple[str, str, dict]]:
        """Was die Regeln (ohne Modell) vorschlagen würden, gerechnet aus den Daten und ohne etwas zu verändern: Gleiche Domain oder
        gleicher Betreff-Anfang bei mindestens 3 eingehenden Nachrichten von mindestens 2 Absendern in Unterhaltungen ohne Antwort,
        ohne bekannten Kontakt und ohne festgelegten Absender (ohne Gruppen und Meldungen), jeweils mit der Bilanz des Dienstes."""
        unterhaltungen = self._vorschlag_unterhaltungen()
        zeilen = [z for z in self.db.execute(self._EINGEHEND).fetchall()[::-1]  # ältester zuerst: dessen Schreibweise zählt
                  if z["u_id"] in unterhaltungen and unterhaltungen[z["u_id"]]["offen"]]
        domains, anfaenge = {}, {}
        for z in zeilen:
            if z["k_art"] == "mail" and "@" in z["k_wert"]:
                domains.setdefault(z["k_wert"].rsplit("@", 1)[1].lower(), []).append(z["absender_id"])
            woerter = " ".join((z["betreff"] or "").split())
            if woerter and not regeln._BETREFF_VORSATZ.match(woerter) and len(woerter.split(" ")[0]) >= regeln.BETREFF_ANFANG_MINDEST:
                anfaenge.setdefault(woerter.split(" ")[0].casefold(), []).append((woerter, z["absender_id"]))
        kandidaten = [("domain", d) for d, a in domains.items() if len(a) >= regeln.VORSCHLAG_NACHRICHTEN_MINDEST]
        for gruppe in anfaenge.values():
            anfang = regeln.betreff_anfang([b for b, _ in gruppe])
            if len(gruppe) >= regeln.VORSCHLAG_NACHRICHTEN_MINDEST and len(anfang) >= regeln.BETREFF_ANFANG_MINDEST:
                kandidaten.append(("betreff", anfang))
        lesbare = []
        for art, muster in sorted(kandidaten):
            try:
                lesbare.append(regeln.muster_lesen(art, muster))
            except Fehler:
                continue
        bilanzen = self._vorschlag_bilanzen(lesbare, unterhaltungen=unterhaltungen)
        gueltig = []
        for art, muster in lesbare:
            try:
                self._vorschlag_grenzen(art, muster, bilanzen[(art, muster)])
            except Fehler:
                continue
            gueltig.append((art, muster, bilanzen[(art, muster)]))
        return gueltig

    def regel_vorschlaege_ermitteln(self, wer: str = "ich") -> list[dict]:
        """Der regelbasierte Vorschlaggeber, die Nulllinie (ohne Modell), siehe _regel_kandidaten. Legt wartende Vorschläge an,
        soweit es zum Muster noch keine Regel und keinen wartenden oder abgelehnten Vorschlag gibt; liefert nur die neuen."""
        self._nur_ich(wer)
        kandidaten = self._regel_kandidaten()
        neu = []
        with self._schreiben() as db:
            for art, muster, bilanz in kandidaten:
                if self._vorschlag_stand(art, muster)[0] is None:
                    neu.append((self._vorschlag_ablegen(db, art, muster, "regeln", bilanz["nachrichten"][:BELEGE_HOECHSTENS]), bilanz))
        return [self._regel_vorschlag_aus(n, bilanz) for n, bilanz in neu]

    def regel_vorschlag_machen(self, art, wert, belege, wer: str = "claude") -> dict:
        """Claude schlägt eine Regel vor (Domain oder Betreff-Anfang): nur mit Belegen, Nachrichten, die Claude sehen darf, eingehend
        sind und selbst zum Muster passen; für Claude zählt, was Claude sieht. Dieselben Untergrenzen wie bei der Nulllinie.
        Wirksam wird nichts; die Zahlen rechnet der Dienst. Wartet schon ein Vorschlag mit dem Muster, kommt er zurück."""
        if wer != "claude":
            raise Fehler("eingabe")
        art, muster = regeln.muster_lesen(art, wert)
        belege = self._belege_lesen(belege)
        with self._schreiben() as db:
            self._belege_pruefen(db, belege)
            for nachricht in belege:
                z = db.execute("SELECT n.richtung, n.betreff, mk.art, mk.wert FROM nachrichten n LEFT JOIN kennungen mk ON mk.id = n.absender_id"
                               " WHERE n.id = ?", (nachricht,)).fetchone()
                if z["richtung"] != "eingehend" or not (regeln.muster_passt_domain(z["art"], z["wert"], muster) if art == "domain"
                                                        else regeln.muster_passt_betreff(z["betreff"], muster)):
                    raise Fehler("beleg_passt_nicht")
            stand, nummer = self._vorschlag_stand(art, muster)
            if stand == "regel":
                raise Fehler("regel_gilt")
            if stand == "abgelehnt":
                raise Fehler("vorschlag_abgelehnt")
            self._vorschlag_grenzen(art, muster, self._vorschlag_bilanz(art, muster, fuer_claude=True))  # auch bei einem wartenden
            if stand is None:
                nummer = self._vorschlag_ablegen(db, art, muster, "claude", belege)
        return self._regel_vorschlag_aus(nummer)

    def regel_vorschlaege(self, zustand: str | None = None, fuer_claude: bool = False) -> list[dict]:
        """Die Vorschläge für Regeln, neueste zuerst, nach Zustand gefiltert. Nur für den Betreiber (nur_ich)."""
        self._nicht_fuer_claude(fuer_claude)
        if zustand is not None and zustand not in self._VORSCHLAG_ZUSTAENDE:
            raise Fehler("eingabe")
        zeilen = self._sichtbare(self.db.execute(
            "SELECT id, art, muster, herkunft, zustand FROM regel_vorschlaege WHERE (? IS NULL OR zustand = ?) ORDER BY zeit DESC, id DESC",
            (zustand, zustand)).fetchall())
        bilanzen = self._vorschlag_bilanzen([(z["art"], z["muster"]) for z in zeilen])
        return [self._regel_vorschlag_aus(z["id"], bilanzen[(z["art"], z["muster"])]) for z in zeilen]

    def _wartender_vorschlag(self, nummer) -> sqlite3.Row:
        z = self._eins("SELECT * FROM regel_vorschlaege WHERE id = ?", self._nummer(nummer))
        if not self._sichtbare([z]):
            raise Fehler("unbekannt")  # was nicht erscheint, kann nicht entschieden werden
        if z["zustand"] != "wartend":
            raise Fehler("vorschlag_entschieden")
        return z

    def regel_vorschlag_uebernehmen(self, nummer, wer: str = "ich") -> dict:
        """Der Betreiber übernimmt: Die Regel entsteht (Beleg: dieser Vorschlag), der Vorschlag gilt als übernommen. Nur der
        Betreiber (nur_ich), nie Claude. Träfe das Muster nichts mehr, bleibt der Vorschlag wartend (regel_leer)."""
        self._nur_ich(wer)
        z = self._wartender_vorschlag(nummer)
        regel = self.regel_muster_anlegen({"art": z["art"], "wert": z["muster"]})
        with self._schreiben() as db:
            db.execute("UPDATE regel_vorschlaege SET zustand = 'uebernommen', entschieden = ?, regel_id = ? WHERE id = ?",
                       (_jetzt(), regel["id"], z["id"]))
        return self._regel_vorschlag_aus(z["id"])

    def regel_vorschlag_ablehnen(self, nummer, wer: str = "ich") -> dict:
        """Der Betreiber sagt Nein; derselbe Vorschlag kommt nie wieder (weder von den Regeln noch von Claude)."""
        self._nur_ich(wer)
        z = self._wartender_vorschlag(nummer)
        with self._schreiben() as db:
            db.execute("UPDATE regel_vorschlaege SET zustand = 'abgelehnt', entschieden = ? WHERE id = ?", (_jetzt(), z["id"]))
        return self._regel_vorschlag_aus(z["id"])

    def korrekturen(self, tage: int = 30, fuer_claude: bool = False) -> list[dict]:
        """Die Korrekturen des Betreibers der letzten `tage` Tage (Nicht persönlich, Doch persönlich, Stimmt nicht; nicht
        zurückgenommen), neueste zuerst, höchstens 50, mit Merkmalen der Unterhaltung (Domains der Absender, Anfang des Betreffs,
        ob beantwortet, ob ein bekannter Kontakt beteiligt ist) und den Nummern ihrer eingehenden Nachrichten. Mit fuer_claude
        nur Unterhaltungen, die Claude sehen darf."""
        if isinstance(tage, bool) or not isinstance(tage, int) or not 1 <= tage <= TAGE_HOECHSTENS:
            raise Fehler("eingabe")
        zeilen = self.db.execute(
            "SELECT h.id, h.art, h.zeit, h.geantwortet, u.id AS u_id, (" + _KONTAKT + ") AS kontakt FROM handgriffe h"
            " JOIN unterhaltungen u ON u.id = h.unterhaltung_id JOIN konten k ON k.id = u.konto_id WHERE h.zurueck IS NULL"
            " AND h.zeit >= ? AND h.art IN (" + ", ".join("?" * len(self._KORREKTUR_ARTEN)) + ")" + (_FUER_CLAUDE if fuer_claude else "")
            + " ORDER BY h.zeit DESC, h.id DESC LIMIT 50", (regeln.offen_seit(_jetzt(), tage), *self._KORREKTUR_ARTEN)).fetchall()
        liste = []
        for z in zeilen:
            nachrichten = self.db.execute(
                "SELECT n.id, n.betreff, mk.art, mk.wert FROM nachrichten n LEFT JOIN kennungen mk ON mk.id = n.absender_id"
                " WHERE n.unterhaltung_id = ? AND n.richtung = 'eingehend' ORDER BY n.id LIMIT 5", (z["u_id"],)).fetchall()
            domains = list(dict.fromkeys(n["wert"].rsplit("@", 1)[1].lower() for n in nachrichten if n["art"] == "mail" and "@" in n["wert"]))
            liste.append({"id": z["id"], "art": z["art"], "zeit": z["zeit"], "unterhaltung": z["u_id"], "geantwortet": bool(z["geantwortet"]),
                          "kontakt": bool(z["kontakt"]), "domains": domains, "nachrichten": [n["id"] for n in nachrichten],
                          "betreff_anfang": " ".join((nachrichten[0]["betreff"] or "").split()[:4]) if nachrichten else ""})
        return liste

    # ---- Messung der Vorschläge (#271) ---------------------------------------------------------------------------------
    # Rückblick auf die Korrekturen der letzten Tage: Was hätte ein Satz von Mustern abgenommen, und was hätte er fälschlich
    # weggeräumt? Zwei Spalten, die Regeln (Nulllinie, ohne Modell) und Claude, als Beobachtung; zurückgehalten wird von Claude nur,
    # was etwas fälschlich weggeräumt hätte (#297, _sichtbare).

    def _rueckblick(self, muster: list[tuple[str, str]], seit: str) -> dict:
        """Zählt für Muster (art, wert): `entfallen` = Unterhaltungen mit geltendem „Nicht persönlich“ im Zeitraum, in denen ein
        Muster auf eine eingehende Nachricht passt und die der Betreiber nicht beantwortet oder zurückgeholt hat; `falsch` =
        Unterhaltungen mit Treffer, die er beantwortet hat oder mit „Doch persönlich“ bzw. „Stimmt nicht“ zurückholte. Gruppen,
        Meldungen und bekannte Kontakte erfasst kein Muster."""
        treffer = {}
        for eines in self._rueckblick_treffer(muster, seit).values():
            treffer.update(eines)
        falsch = sum(1 for _, zurueck, antwort in treffer.values() if zurueck or antwort)
        return {"entfallen": sum(1 for np, zurueck, antwort in treffer.values() if np and not zurueck and not antwort), "falsch": falsch}

    def _rueckblick_treffer(self, muster: list[tuple[str, str]], seit: str) -> dict:
        """Je Muster die Unterhaltungen des Rückblicks: {u_id: (nicht persönlich, zurückgeholt, beantwortet)}."""
        if not muster:
            return {}
        lage = {z["id"]: (z["np"], z["zurueck"], z["antwort"]) for z in self.db.execute(
            "SELECT u.id, EXISTS (SELECT 1 FROM handgriffe h WHERE h.unterhaltung_id = u.id AND h.zurueck IS NULL AND h.zeit >= ?1"
            " AND h.art = 'nicht_persoenlich') AS np, EXISTS (SELECT 1 FROM handgriffe h WHERE h.unterhaltung_id = u.id"
            " AND h.zurueck IS NULL AND h.zeit >= ?1 AND h.art IN ('doch_persoenlich', 'stimmt_nicht')) AS zurueck,"
            " NOT" + _OHNE_ANTWORT + " AS antwort FROM unterhaltungen u WHERE u.art NOT IN ('gruppe', 'automatisch', 'an_mich')"
            " AND NOT" + _KONTAKT + " AND (EXISTS (SELECT 1 FROM nachrichten rn WHERE rn.unterhaltung_id = u.id AND rn.zeit >= ?1)"
            " OR EXISTS (SELECT 1 FROM handgriffe h WHERE h.unterhaltung_id = u.id AND h.zurueck IS NULL AND h.zeit >= ?1))", (seit,))}
        return {m: {z["u_id"]: lage[z["u_id"]] for z in zeilen if z["u_id"] in lage} for m, zeilen in self._muster_zuordnen(muster).items()}

    def vorschlag_messung_ablegen(self, claude, tage: int = 30, wer: str = "ich") -> dict:
        """Misst und hält fest (eine Zeile, die neueste gilt): `claude` sind die Muster (art, wert), die Claude in diesem Lauf ohne
        Fehler vorgeschlagen hat; die der Regeln rechnet der Dienst frisch (Nulllinie). Verändert keine Vorschläge und Regeln."""
        self._nur_ich(wer)
        if isinstance(tage, bool) or not isinstance(tage, int) or not 1 <= tage <= TAGE_HOECHSTENS:
            raise Fehler("eingabe")
        seit = regeln.offen_seit(_jetzt(), tage)
        eigene = []
        for art, wert in claude:
            try:
                eigene.append(regeln.muster_lesen(art, wert))
            except Fehler:
                continue
        eigene = list(dict.fromkeys(eigene))
        r = self._rueckblick([(a, m) for a, m, _ in self._regel_kandidaten()], seit)
        c = self._rueckblick(eigene, seit)
        korrekturen = self.db.execute(
            "SELECT COUNT(DISTINCT unterhaltung_id) FROM handgriffe WHERE art = 'nicht_persoenlich' AND zurueck IS NULL AND zeit >= ?", (seit,)).fetchone()[0]
        besser = c["entfallen"] > r["entfallen"] and c["falsch"] == 0
        with self._schreiben() as db:
            db.execute("INSERT INTO vorschlag_messungen (zeit, tage, korrekturen, regeln_entfallen, regeln_falsch, claude_entfallen, claude_falsch,"
                       " claude_besser, claude_muster) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (_jetzt(), tage, korrekturen, r["entfallen"], r["falsch"], c["entfallen"], c["falsch"], int(besser),
                        json.dumps(eigene, ensure_ascii=False)))
        return self.vorschlag_messung()

    def vorschlag_messung(self, fuer_claude: bool = False) -> dict | None:
        """Die neueste Messung der Vorschläge (beide Spalten, dazu ob Claude besser war) oder None, wenn noch nie gemessen wurde. Nur der Betreiber."""
        self._nicht_fuer_claude(fuer_claude)
        z = self.db.execute("SELECT * FROM vorschlag_messungen ORDER BY id DESC LIMIT 1").fetchone()
        if z is None:
            return None
        return {"zeit": z["zeit"], "tage": z["tage"], "korrekturen": z["korrekturen"],
                "regeln": {"entfallen": z["regeln_entfallen"], "falsch": z["regeln_falsch"]},
                "claude": {"entfallen": z["claude_entfallen"], "falsch": z["claude_falsch"]}, "claude_besser": bool(z["claude_besser"])}

    def _sichtbare(self, zeilen: list) -> list:
        """Vorschläge von Claude erscheinen neben denen der Regeln (#297, ADR 0004), ob sie mehr abnehmen oder nicht. Zurückgehalten
        wird nur ein wartender, dessen Muster nach derselben Rechnung wie die Messung in den letzten 30 Tagen etwas fälschlich
        weggeräumt hätte; gerechnet wird beim Lesen, eine neue Antwort oder ein „Doch persönlich“ zählt also sofort."""
        def zu_pruefen(z):
            return z["herkunft"] != "regeln" and z["zustand"] == "wartend"
        treffer = self._rueckblick_treffer([(z["art"], z["muster"]) for z in zeilen if zu_pruefen(z)], regeln.offen_seit(_jetzt(), 30))
        return [z for z in zeilen if not (zu_pruefen(z) and any(
            zurueck or antwort for _, zurueck, antwort in treffer[(z["art"], z["muster"])].values()))]

    def claude_vorschlaege_aufraeumen(self, wer: str = "ich") -> int:
        """Löscht die wartenden Vorschläge von Claude, die nicht erscheinen dürfen (sie hätte nie jemand gesehen und sie würden
        dasselbe Muster für die Regeln sperren). Liefert die Zahl der gelöschten."""
        self._nur_ich(wer)
        with self._schreiben() as db:
            wartend = db.execute("SELECT id, art, muster, herkunft, zustand FROM regel_vorschlaege WHERE herkunft = 'claude' AND zustand = 'wartend'").fetchall()
            sichtbar = {z["id"] for z in self._sichtbare(wartend)}
            nummern = [z["id"] for z in wartend if z["id"] not in sichtbar]
            for n in nummern:
                db.execute("DELETE FROM regel_vorschlag_belege WHERE vorschlag_id = ?", (n,))
                db.execute("DELETE FROM regel_vorschlaege WHERE id = ?", (n,))
        return len(nummern)

    def lernen_messung(self, tage: int = 30, fuer_claude: bool = False) -> dict:
        """Wie oft die Einordnung stimmt: Unterhaltungen mit Nachricht in den letzten `tage` Tagen, davon die mit einem
        geltenden nicht_persoenlich, doch_persoenlich oder stimmt_nicht im Zeitraum (korrigiert), anteil_richtig =
        1 − korrigiert/unterhaltungen (ohne Unterhaltungen None) und die Zahl geltender Regeln. Nur für den Betreiber."""
        self._nicht_fuer_claude(fuer_claude)
        if isinstance(tage, bool) or not isinstance(tage, int) or not 1 <= tage <= TAGE_HOECHSTENS:
            raise Fehler("eingabe")
        seit = regeln.offen_seit(_jetzt(), tage)
        z = self.db.execute(
            "SELECT COUNT(*) AS alle, COALESCE(SUM(EXISTS (SELECT 1 FROM handgriffe h WHERE h.unterhaltung_id = u.id"
            " AND h.zurueck IS NULL AND h.zeit >= ? AND h.art IN ('nicht_persoenlich', 'doch_persoenlich', 'stimmt_nicht'))), 0)"
            " AS korrigiert FROM unterhaltungen u WHERE EXISTS (SELECT 1 FROM nachrichten n WHERE n.unterhaltung_id = u.id"
            " AND n.zeit >= ?)", (seit, seit)).fetchone()
        geltend = self.db.execute("SELECT COUNT(*) FROM absender_regeln WHERE aufgehoben IS NULL").fetchone()[0]
        return {"tage": tage, "unterhaltungen": z["alle"], "korrigiert": z["korrigiert"],
                "anteil_richtig": 1 - z["korrigiert"] / z["alle"] if z["alle"] else None, "regeln": geltend,
                "vorschlaege": self.vorschlag_messung()}

    def _nachricht_aus(self, z, fuer_claude: bool = False) -> dict:
        return {
            "id": z["id"], "unterhaltung": z["unterhaltung_id"], "zeit": z["zeit"], "richtung": z["richtung"],
            "von": self._kennung_aus(z, "von_"),
            "an": [{**self._kennung_aus(e), "rolle": e["rolle"]} for e in self.db.execute(
                "SELECT e.rolle, " + self._KENNUNG_SPALTEN + " JOIN empfaenger e ON e.kennung_id = kn.id"
                " WHERE e.nachricht_id = ? ORDER BY kn.id", (z["id"],))],
            "betreff": z["betreff"], "text": z["text"], "gekuerzt": bool(z["gekuerzt"]), "adresse": z["adresse"],
            "auszug": regeln.auszug(z["text"], z["betreff"]),
            "termin_kennung": z["termin_kennung"], "automatisch": bool(z["automatisch"]) if "automatisch" in z.keys() else False,
            "anhaenge": [dict(a) for a in self.db.execute(
                "SELECT name, art, groesse FROM anhaenge WHERE nachricht_id = ? ORDER BY id", (z["id"],))],
        } | ({} if fuer_claude else {"extrakt": self._extrakt_anzeige(z["id"]), "vorgang": self._nachricht_vorgang(z)})

    def _nachricht_vorgang(self, z) -> dict | None:
        """Für die Seite (#616, nur der Betreiber): der Vorgang, in dem die Nachricht steht, {id, name, ab_hier (ob „Ab hier gehört nichts
        mehr dazu“ geht: es bliebe eine andere Nachricht im Vorgang)}; sonst None."""
        if not (self._wissen and self._schnitt):
            return None
        for g in self.db.execute("SELECT g.id, g.name FROM vorgaenge g WHERE g.aufgegangen_in IS NULL AND g.id IN (SELECT vorgang_id FROM vorgang_belege"
                                 " WHERE nachricht_id = :n UNION SELECT vorgang_id FROM extrakte WHERE nachricht_id = :n AND stand = 'gilt'"
                                 " UNION SELECT vorgang_id FROM vorgang_zuordnungen WHERE nachricht_id = :n AND stand = 'gilt') ORDER BY g.id",
                                 {"n": z["id"]}).fetchall():
            stand = self._vorgang_nachrichten(self.db, g["id"])
            if z["id"] in stand:
                bleibt = self.db.execute("SELECT 1 FROM nachrichten WHERE id IN (SELECT value FROM json_each(?)) AND NOT (unterhaltung_id = ?"
                                         " AND (zeit > ? OR (zeit = ? AND id >= ?))) LIMIT 1",
                                         (json.dumps(sorted(stand)), z["unterhaltung_id"], z["zeit"], z["zeit"], z["id"])).fetchone()
                return {"id": g["id"], "name": g["name"], "ab_hier": bleibt is not None}
        return None

    _NACHRICHT = ("SELECT n.*, kn.art AS von_art, kn.wert AS von_wert, kn.name AS von_name, kn.eigen AS von_eigen,"
                  " kn.stand AS von_stand, kn.person_id AS von_person_id, p.name AS von_person_name"
                  " FROM nachrichten n LEFT JOIN kennungen kn ON kn.id = n.absender_id LEFT JOIN personen p ON p.id = kn.person_id")

    def nachrichten(self, unterhaltung_id: int, vor: str | None = None, anzahl: int = ABSCHNITT_VORGABE,
                    fuer_claude: bool = False, zeichen: int | None = None) -> dict:
        """Nachrichten einer Unterhaltung in Abschnitten: {nachrichten, weiter}. Der jüngste Abschnitt kommt zuerst,
        darin stehen die Nachrichten in zeitlicher Folge; `weiter` führt zum nächstälteren Abschnitt. Mit `zeichen` bleibt
        der Text eines Abschnitts darunter (die jüngste Nachricht ist immer dabei); Älteres kommt mit `weiter` (#316)."""
        nummer = self._unterhaltung_zeile(unterhaltung_id, fuer_claude)["id"]
        return self._nachrichten_von([nummer], vor, anzahl, fuer_claude, zeichen)

    def _nachrichten_von(self, unterhaltungen: list[int], vor, anzahl, fuer_claude: bool, zeichen) -> dict:
        """Nachrichten mehrerer Unterhaltungen in einer Zeitfolge, in Abschnitten wie `nachrichten`."""
        anzahl, marke = _anzahl(anzahl), _marke_lesen(vor)
        sql, werte = self._NACHRICHT + " WHERE n.unterhaltung_id IN (" + ",".join("?" * len(unterhaltungen)) + ")", list(unterhaltungen)
        if marke:
            sql, werte = sql + " AND (n.zeit, n.id) < (?, ?)", werte + list(marke)
        zeilen = self.db.execute(sql + " ORDER BY n.zeit DESC, n.id DESC LIMIT ?", werte + [anzahl + 1]).fetchall()
        mehr, zeilen = len(zeilen) > anzahl, zeilen[:anzahl]
        if zeichen is not None:
            summe, behalten = 0, 0
            for z in zeilen:  # jüngste zuerst
                summe += len(z["text"]) + len(z["betreff"])
                if behalten and summe > zeichen:
                    break
                behalten += 1
            mehr, zeilen = mehr or behalten < len(zeilen), zeilen[:behalten]
        return {"nachrichten": [self._nachricht_aus(z, fuer_claude) for z in reversed(zeilen)],
                "weiter": _marke(zeilen[-1]["zeit"], zeilen[-1]["id"]) if mehr else None}

    # ---- Ein Verlauf je Person (#379, Teil 1 von #356) ----------------------------------------------------------------
    # Eine Ansicht, keine Ablage: Jede direkte Unterhaltung gehört dem Verlauf der Person, mit der sie begann. Gruppen,
    # Rundschreiben, automatische Mails und Mails an mich selbst gehören keinem Verlauf und stehen für sich.

    def _begonnen_mit(self, unterhaltung_id: int) -> int | None:
        """Die Person, mit der eine Unterhaltung begann: Absender der ersten Nachricht, wenn sie eingeht, sonst ihr erster
        Empfänger „an“; eigene Kennungen zählen nicht. Ohne wirksame Person dahinter: nichts. Die Antwort hängt nur von
        gespeicherten Daten ab; solange der Stand gleich bleibt (und keine Änderung läuft), wird sie nicht neu gesucht (#414)."""
        karte = self._merkkarte()
        if karte is None:
            return self._begonnen_mit_suchen(unterhaltung_id)
        if ("b", unterhaltung_id) not in karte:
            karte["b", unterhaltung_id] = self._begonnen_mit_suchen(unterhaltung_id)
        return karte["b", unterhaltung_id]

    def _merkkarte(self) -> dict | None:
        """Gemerkte Antworten der Verlaufs-Abfragen, solange der Stand gleich ist (jede wirksame Änderung zählt ihn weiter, auch die
        eines anderen Prozesses); während einer Änderung nichts. Ohne das baute jede der Tausenden Unterhaltungen einer Person
        beim Vorrat ihren ganzen Verlauf neu auf, und der Dienst stand über eine Minute (#414)."""
        if self.db.in_transaction:
            return None
        if self._stand_fest:
            return self._merk
        stand = self.stand()
        if self._merk_stand != stand:
            self._merk, self._merk_stand = {}, stand
        return self._merk

    _MENGEN = {"erledigt": "SELECT DISTINCT unterhaltung_id FROM erledigt",
               "bewertet": "SELECT DISTINCT unterhaltung_id FROM bewertungen WHERE stand = 'gilt'",
               "vorgang": "SELECT DISTINCT n.unterhaltung_id FROM extrakte e JOIN nachrichten n ON n.id = e.nachricht_id"
                          " WHERE e.stand = 'gilt' AND e.vorgang_id IS NOT NULL",
               "spaeter": "SELECT DISTINCT unterhaltung_id FROM handgriffe WHERE art = 'spaeter' AND wirkung = 1 AND zurueck IS NULL"}

    def _kann_haben(self, menge: str, unterhaltung_id) -> bool:
        """Kann die Unterhaltung einen Eintrag dieser Art haben? Nein nur, wenn sie sicher keinen hat: Die Unterhaltungen mit einem
        Eintrag stehen je Abruf einmal bereit (`_ein_abruf`, #447); die Bereiche fragen sonst je Zeile ab, fast immer ohne Treffer."""
        karte = self._gemerkt()
        if karte is None or type(unterhaltung_id) is not int:
            return True
        if ("m", menge) not in karte:
            karte["m", menge] = {z[0] for z in self.db.execute(self._MENGEN[menge])}
        return unterhaltung_id in karte["m", menge]

    def _gemerkt(self) -> dict | None:
        """Was ein lesender Abruf (`_ein_abruf`) für sich gemerkt hat; außerhalb eines Abrufs und während einer Änderung nichts."""
        return None if self.db.in_transaction else self._abruf

    @contextmanager
    def _ein_abruf(self):
        """Ein lesender Abruf mit Zehntausenden gleichen Fragen (die Bereiche, #447): Der Stand wird einmal zu Beginn gelesen statt
        bei jeder Frage an die Merkkarte, und was der Abruf je Unterhaltung erfragt, merkt er sich bis zu seinem Ende (`_gemerkt`).
        Eine Änderung mittendrin hebt beides auf (`_Schreiben`)."""
        if self._stand_fest or self._merkkarte() is None:
            yield
            return
        self._stand_fest, self._abruf = True, {}
        try:
            yield
        finally:
            self._stand_fest, self._abruf = False, None

    def _begonnen_mit_suchen(self, unterhaltung_id: int) -> int | None:
        z = self.db.execute(
            "SELECT k.person_id, k.stand FROM (SELECT n.zeit, n.id, 0 AS r, n.absender_id AS kennung FROM nachrichten n"
            " WHERE n.unterhaltung_id = ? AND n.richtung = 'eingehend' UNION ALL SELECT n.zeit, n.id, e.kennung_id, e.kennung_id"
            " FROM nachrichten n JOIN empfaenger e ON e.nachricht_id = n.id WHERE n.unterhaltung_id = ? AND n.richtung = 'ausgehend'"
            " AND e.rolle = 'an') x JOIN kennungen k ON k.id = x.kennung AND k.eigen = 0 ORDER BY x.zeit, x.id, x.r LIMIT 1",
            (unterhaltung_id, unterhaltung_id)).fetchone()
        return z["person_id"] if z and z["stand"] in ("sicher", "bestaetigt") else None

    def _verlauf_zeilen(self, unterhaltung_id, fuer_claude: bool) -> tuple[int | None, list]:
        """Person des Verlaufs und dessen Unterhaltungen (Zeilen), nach Beginn geordnet. In einem Abruf (`_ein_abruf`) je Unterhaltung
        einmal gesucht: Die Bereiche fragen ihn je Zeile für Bewertung, „wichtig“ und Kopf ab, sonst rund 25 000-mal (#447)."""
        karte = self._gemerkt()
        schluessel = ("z", unterhaltung_id, fuer_claude)
        if karte is not None and type(unterhaltung_id) is int and schluessel in karte:
            person, zeilen = karte[schluessel]
            return person, list(zeilen)
        person, zeilen = self._verlauf_suchen(unterhaltung_id, fuer_claude)
        if karte is not None and type(unterhaltung_id) is int:
            karte[schluessel] = (person, tuple(zeilen))
        return person, zeilen

    def _verlauf_suchen(self, unterhaltung_id, fuer_claude: bool) -> tuple[int | None, list]:
        zeile = self._unterhaltung_zeile(unterhaltung_id, fuer_claude)
        person = self._begonnen_mit(zeile["id"]) if zeile["art"] == "direkt" else None
        if person is None:
            return None, [zeile]
        karte = self._merkkarte()
        schluessel = ("v", person, fuer_claude)
        if karte is not None and schluessel in karte:
            return person, list(karte[schluessel])
        abruf = self._gemerkt()
        if abruf is not None and ("u", zeile["id"], fuer_claude) in abruf:  # vorgeladen: dieselbe Auswahl ohne Abfrage (#447); eine eben
            # angekommene Unterhaltung fehlt dort samt ihrer Zuordnung, ihr Verlauf wird gefragt
            kandidaten = sorted((abruf["u", i, fuer_claude] for i in abruf["pu"].get(person, ()) if ("u", i, fuer_claude) in abruf
                                 and abruf["u", i, fuer_claude]["art"] == "direkt"), key=lambda z: (z["erste_zeit"] or "", z["id"]))
        else:
            kandidaten = self.db.execute(self._UNTERHALTUNG + " AND u.art = 'direkt'" + _MIT_PERSON + (_FUER_CLAUDE if fuer_claude else "")
                                         + " ORDER BY u.erste_zeit, u.id", (person,)).fetchall()
        gehoeren = [z for z in kandidaten if self._begonnen_mit(z["id"]) == person]
        if karte is not None:
            karte[schluessel] = gehoeren
        return person, list(gehoeren)

    def personenverlauf(self, unterhaltung_id: int, fuer_claude: bool = False) -> dict:
        """Der Verlauf, zu dem eine Unterhaltung gehört: {person: {id, name} oder nichts, unterhaltungen: [{id, titel, art,
        konto: {id, kanal, bezeichnung}, erste_zeit, letzte_zeit, anzahl, mit: [{person, name}]}]}. `anzahl` ist die Zahl der
        Nachrichten (#527, „Unterhaltung · N Nachrichten“). `mit` sind die weiteren fremden
        Beteiligten. Ohne Verlauf (Gruppe, Rundschreiben, keine Person) steht nur die Unterhaltung selbst darin."""
        person, zeilen = self._verlauf_zeilen(unterhaltung_id, fuer_claude)
        name = person and self.db.execute("SELECT name FROM personen WHERE id = ?", (person,)).fetchone()["name"]
        return {"person": person and {"id": person, "name": name}, "unterhaltungen": [{
            "id": z["id"], "titel": self._titel(z["id"], z), "art": z["art"], "erste_zeit": z["erste_zeit"], "letzte_zeit": z["letzte_zeit"],
            "anzahl": z["anzahl"], "konto": {"id": z["konto_id"], "kanal": z["kanal"], "bezeichnung": z["bezeichnung"]},
            "mit": self._weitere_beteiligte(z["id"], person)} for z in zeilen]}

    def verlauf_vertreter(self, unterhaltung_id: int, fuer_claude: bool = False) -> int:
        """Die Unterhaltung, deren Zeile im Eingang den Verlauf der übergebenen Unterhaltung vertritt (#382): die mit der neuesten
        zählenden Nachricht des Verlaufs; ohne Verlauf die Unterhaltung selbst."""
        return self._verlauf_von(self._unterhaltung_zeile(unterhaltung_id, fuer_claude), fuer_claude, {})[0]

    def _weitere_beteiligte(self, unterhaltung_id: int, person: int | None) -> list[dict]:
        """Fremde Beteiligte außer der Person des Verlaufs, je Person einmal, in der Reihenfolge der Kennungen."""
        mit, gesehen = [], set()
        for z in self.db.execute("SELECT kn.id, kn.wert, kn.name, kn.stand, kn.person_id, p.name AS person_name FROM beteiligte b"
                                 " JOIN kennungen kn ON kn.id = b.kennung_id LEFT JOIN personen p ON p.id = kn.person_id"
                                 " WHERE b.unterhaltung_id = ? AND kn.eigen = 0 ORDER BY kn.id", (unterhaltung_id,)):
            wer = z["person_id"] if z["stand"] in ("sicher", "bestaetigt") else None
            if (person is not None and wer == person) or (wer or ("k", z["id"])) in gesehen:
                continue
            gesehen.add(wer or ("k", z["id"]))
            mit.append({"person": wer, "name": (wer and z["person_name"]) or z["name"] or z["wert"]})
        return mit

    def personenverlauf_nachrichten(self, unterhaltung_id: int, vor: str | None = None, anzahl: int = ABSCHNITT_VORGABE,
                                    fuer_claude: bool = False, zeichen: int | None = None) -> dict:
        """Nachrichten aller Unterhaltungen des Verlaufs in einer Zeitfolge, in Abschnitten wie `nachrichten`."""
        _, zeilen = self._verlauf_zeilen(unterhaltung_id, fuer_claude)
        return self._nachrichten_von([z["id"] for z in zeilen], vor, anzahl, fuer_claude, zeichen)

    def nachricht(self, nachricht_id: int, fuer_claude: bool = False) -> dict:
        """Eine Nachricht vollständig. Für Claude meldet sich eine aus ausgenommener Unterhaltung, ausgenommenem Konto
        oder mit ausgenommener Person wie eine unbekannte (`unbekannt`)."""
        sql = (self._NACHRICHT + " JOIN unterhaltungen u ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id"
               " WHERE n.id = ?" + (_FUER_CLAUDE if fuer_claude else ""))
        return self._nachricht_aus(self._eins(sql, self._nummer(nachricht_id)), fuer_claude)

    def suche(self, text: str, vor: str | None = None, anzahl: int = 20, fuer_claude: bool = False, markiert: bool = False) -> dict:
        """Volltextsuche über Betreff und Text aller Nachrichten: {treffer, weiter}, neueste zuerst.

        Jeder Treffer nennt Nachricht, Unterhaltung und einen Auszug rund um die Fundstelle. Mit `markiert` steht die
        Fundstelle zwischen U+0002 und U+0003; solche Zeichen aus dem Nachrichtentext selbst sind dann entfernt."""
        anfrage = regeln.suchanfrage(text)
        anfang, ende = (f"\x01{secrets.token_hex(8)}<", f">{secrets.token_hex(8)}\x01") if markiert else ("", "")
        anzahl, marke = _anzahl(anzahl), _marke_lesen(vor)
        sql = ("SELECT n.id, n.zeit, n.richtung, n.betreff, n.unterhaltung_id, u.titel, u.art, u.konto_id, k.kanal,"
               " k.bezeichnung, snippet(volltext, -1, ?, ?, '…', 24) AS auszug, kn.art AS von_art, kn.wert AS von_wert,"
               " kn.name AS von_name, kn.eigen AS von_eigen, kn.stand AS von_stand, kn.person_id AS von_person_id,"
               " p.name AS von_person_name"
               " FROM volltext JOIN nachrichten n ON n.id = volltext.rowid JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
               " JOIN konten k ON k.id = u.konto_id LEFT JOIN kennungen kn ON kn.id = n.absender_id"
               " LEFT JOIN personen p ON p.id = kn.person_id WHERE volltext MATCH ?")
        werte = [anfang, ende, anfrage]
        if marke:
            sql, werte = sql + " AND (n.zeit, n.id) < (?, ?)", werte + list(marke)
        if fuer_claude:
            sql += _FUER_CLAUDE
        zeilen = self.db.execute(sql + " ORDER BY n.zeit DESC, n.id DESC LIMIT ?", werte + [anzahl + 1]).fetchall()
        mehr, zeilen = len(zeilen) > anzahl, zeilen[:anzahl]
        treffer = [{
            "nachricht": z["id"], "zeit": z["zeit"], "richtung": z["richtung"], "betreff": z["betreff"],
            "auszug": _markierter_auszug(z["auszug"], anfang, ende), "von": self._kennung_aus(z, "von_"),
            "unterhaltung": {"id": z["unterhaltung_id"], "titel": self._titel(z["unterhaltung_id"], z), "art": z["art"],
                             "konto": {"id": z["konto_id"], "kanal": z["kanal"], "bezeichnung": z["bezeichnung"]}},
        } for z in zeilen]
        return {"treffer": treffer, "weiter": _marke(zeilen[-1]["zeit"], zeilen[-1]["id"]) if mehr else None}

    def suche_alles(self, text: str, anzahl: int = 20, fuer_claude: bool = False, markiert: bool = False,
                    jetzt: str | None = None) -> dict:
        """Ein Suchfeld für alles (#92): {nachrichten, personen, termine, linkedin}. `nachrichten` ist genau `suche` (erste Seite);
        Personen, Termine und LinkedIn-Kontakte ohne Person (#770) sind {treffer, mehr}, je höchstens `anzahl`. Jedes Wort muss in einem der durchsuchten Felder
        stehen, ohne Groß- und Kleinschreibung und ohne Akzente. Nur lesen. `jetzt` nur für Proben."""
        nachrichten = self.suche(text, anzahl=anzahl, fuer_claude=fuer_claude, markiert=markiert)
        woerter = regeln.vergleichswoerter(text)
        jetzt = _jetzt() if jetzt is None else regeln.zeitpunkt_lesen(jetzt)
        return {"nachrichten": nachrichten, "personen": _begrenzt(self._personen_treffer(woerter, fuer_claude), anzahl),
                "termine": _begrenzt(self._termin_treffer(woerter, fuer_claude, jetzt, _anzahl(anzahl) + 1), anzahl),
                "linkedin": self.linkedin_suchen(text, anzahl, fuer_claude)}

    def _personen_treffer(self, woerter: list[str], fuer_claude: bool) -> list[dict]:
        """Personen, in deren Namen, Kennungen (Wert und Name) und Merkmalen alle Wörter stehen; Namenstreffer zuerst."""
        gefunden = {}
        for p in self.personen(fuer_claude=fuer_claude):
            felder = {"name": [p["name"]], "kennung": [x for k in p["kennungen"] for x in (k["wert"], k["name"])],
                      "merkmal": p["merkmale"]}
            stellen = _fundstellen(woerter, felder)
            if stellen is not None:
                gefunden[p["id"]] = (p, stellen)
        treffer = [{**z, "gefunden_in": gefunden[z["id"]][1]}
                   for z in self._nach_kontakt([p for p, _ in gefunden.values()], fuer_claude)]
        return sorted(treffer, key=lambda z: "name" not in z["gefunden_in"])

    def _termin_treffer(self, woerter: list[str], fuer_claude: bool, jetzt: str, hoechstens: int) -> list[dict]:
        """Termine, in deren Titel, Ort, Veranstalter und Teilnehmern (Name und Wert) alle Wörter stehen; Kennungen
        vergessener Personen zählen nie. Kommende nach Beginn, dann die vergangenen, neueste zuerst; höchstens `hoechstens`.
        Gesucht wird in den Zeilen, ganz aufgebaut werden nur die Treffer, die zurückgehen (#459: vorher jeder Termin, 7,8 s)."""
        leute: dict[int, list] = {}
        for z in self.db.execute(
                "SELECT t.termin_id, kn.wert, kn.name FROM teilnehmer t JOIN kennungen kn ON kn.id = t.kennung_id WHERE kn.stand != 'vergessen'"
                " UNION ALL SELECT tm.id, kn.wert, kn.name FROM termine tm JOIN kennungen kn ON kn.id = tm.veranstalter_id"
                " WHERE kn.stand != 'vergessen'"):
            leute.setdefault(z[0], []).extend((z[1], z[2]))
        kommend, vergangen = [], []
        for z in self._termin_zeilen(fuer_claude=fuer_claude):
            if _fundstellen(woerter, {"titel": [z["titel"]], "ort": [z["ort"]], "leute": leute.get(z["id"], [])}) is None:
                continue
            ist_kommend = z["beginn"][:10] >= jetzt[:10] if z["ganztags"] else z["beginn"] >= jetzt
            (kommend if ist_kommend else vergangen).append(z)
        return [self._termin_aus(z, fuer_claude) for z in (kommend + vergangen[::-1])[:hoechstens]]  # Zeilen nach Beginn aufsteigend

    def termine(self, von: str | None = None, bis: str | None = None, fuer_claude: bool = False,
                beruehrt: tuple[str, str, str, str] | None = None, person: int | None = None, anzahl: int | None = None,
                absteigend: bool = False, extern: bool = False, konto: int | None = None) -> list[dict]:
        """Termine, deren Beginn im Zeitraum liegt (Tage als JJJJ-MM-TT, beide eingeschlossen), nach Beginn geordnet; abgesagte fehlen.
        Mit `konto` nur die dieses Kontos (für die Jobs nach dem Abruf, #490).
        `beruehrt` (erster Tag, letzter Tag, Anfang und Ende in UTC) nimmt stattdessen alle, die diesen Zeitraum berühren (Vorauswahl).
        Mit `person` nur die, bei denen eine wirksame Kennung dieser Person Teilnehmer ist (unbekannte Person: Fehler „unbekannt“);
        `absteigend` kehrt die Folge um, `anzahl` (1 bis TERMINE_PERSON_HOECHSTENS) begrenzt sie. Mit `extern` nur einmalige
        Termine (ohne `folge`), bei denen eine Kennung extern ist oder gar keine Beteiligten bekannt sind (#93)."""
        return [self._termin_aus(z, fuer_claude) for z in self._termin_zeilen(von, bis, fuer_claude, beruehrt, person, anzahl, absteigend, extern, konto)]

    def _termin_zeilen(self, von: str | None = None, bis: str | None = None, fuer_claude: bool = False,
                       beruehrt: tuple[str, str, str, str] | None = None, person: int | None = None, anzahl: int | None = None,
                       absteigend: bool = False, extern: bool = False, konto: int | None = None) -> list:
        """Die Zeilen zu `termine`, noch nicht aufgebaut."""
        if not isinstance(absteigend, bool) or not isinstance(extern, bool) or (anzahl is not None and (isinstance(anzahl, bool) or not isinstance(anzahl, int)
                                                                       or not 1 <= anzahl <= TERMINE_PERSON_HOECHSTENS)):
            raise Fehler("eingabe")
        sql, werte = "SELECT t.*, k.kanal, k.bezeichnung, k.fuer_meets FROM termine t JOIN konten k ON k.id = t.konto_id WHERE t.abgesagt = 0", []
        if person is not None:
            sql += (" AND EXISTS (SELECT 1 FROM teilnehmer tt JOIN kennungen tk ON tk.id = tt.kennung_id WHERE tt.termin_id = t.id"
                    " AND tk.person_id = ? AND tk.stand IN " + _WIRKSAM + ")")
            werte.append(self._person_zeile(person)["id"])  # für Claude filtert die Ausnahmeregel der Termine (wie ohne `person`)
        if beruehrt is not None:
            sql += (" AND ((t.ganztags = 1 AND substr(t.beginn, 1, 10) <= ? AND substr(COALESCE(t.ende, t.beginn), 1, 10) >= ?)"
                    " OR (t.ganztags = 0 AND t.beginn < ? AND (t.ende > ? OR (COALESCE(t.ende, t.beginn) <= t.beginn AND t.beginn >= ?))))")
            werte += [beruehrt[1], beruehrt[0], beruehrt[3], beruehrt[2], beruehrt[2]]
        if konto is not None:
            sql, werte = sql + " AND t.konto_id = ?", werte + [self._nummer(konto)]
        if von is not None:
            sql, werte = sql + " AND t.beginn >= ?", werte + [regeln.tag_lesen(von)]
        if bis is not None:
            sql, werte = sql + " AND t.beginn < ?", werte + [regeln.tag_lesen(bis) + "U"]  # „U“ liegt hinter „T…“
        if fuer_claude:
            sql += _FUER_CLAUDE_TERMIN
        if extern:
            sql += _EXTERN_TERMIN
        sql += " ORDER BY t.beginn DESC, t.id DESC" if absteigend else " ORDER BY t.beginn, t.id"
        if anzahl is not None:
            sql, werte = sql + " LIMIT ?", werte + [anzahl]
        return self.db.execute(sql, werte).fetchall()

    def _termin_aus(self, z, fuer_claude: bool) -> dict:
        veranstalter = self._kennungen(" WHERE kn.id = ?", z["veranstalter_id"])
        herkunft = self._herkunft(z["id"], fuer_claude)
        stufe = next((x for x in ("bestaetigt", "sicher", "vermutet") if any(h["stufe"] == x for h in herkunft)), "unbekannt")
        teilnehmer = self._kennungen(" JOIN teilnehmer t ON t.kennung_id = kn.id WHERE t.termin_id = ? ORDER BY kn.id", z["id"])
        zusagen = self.db.execute("SELECT t.zusage FROM teilnehmer t JOIN kennungen kn ON kn.id = t.kennung_id WHERE t.termin_id = ?"
                                  " ORDER BY kn.id", (z["id"],)).fetchall()
        for kennung, zeile in zip(teilnehmer, zusagen):
            kennung["zusage"] = zeile[0]
        leute = veranstalter + teilnehmer
        buchung = not z["folge"] and self._ist_buchung(z["titel"])  # einmaliger Termin aus einem Buchungslink (#166)
        return {
            "id": z["id"], "kennung": z["quelle_kennung"], "folge": z["folge"], "titel": z["titel"], "beginn": z["beginn"], "ende": z["ende"],
            "ganztags": bool(z["ganztags"]), "ort": z["ort"],
            "konto": {"id": z["konto_id"], "kanal": z["kanal"], "bezeichnung": z["bezeichnung"], "fuer_meets": bool(z["fuer_meets"])},
            "veranstalter": veranstalter[0] if veranstalter else None,
            "teilnehmer": teilnehmer, "herkunft": herkunft, "herkunft_stufe": stufe,
            "extern": buchung or any(self._ist_extern(k["art"], k["wert"], k["eigen"]) for k in leute),
            "teilnehmer_unbekannt": not leute and not buchung, "teilnehmer_woher": self._teilnehmer_woher(z["id"], fuer_claude),
            "abwesend": [] if fuer_claude else self._termin_abwesend(z, leute),
        }

    def _ortstag(self, zeit: str) -> str:
        return datetime.fromisoformat(zeit.replace("Z", "+00:00")).astimezone(self.zeitzone).date().isoformat()

    def _abwesende(self) -> list[dict]:
        """Wer laut geltender Bewertung abwesend ist (#330): Absender der jüngsten automatischen Nachricht unter den Belegen, mit den
        Kennungen seiner Person. Nichts bei Sammeladressen, Vergessenen und wenn die Person seither selbst wieder geschrieben hat."""
        karte = self._gemerkt()
        if karte is not None and "abwesende" in karte:
            return karte["abwesende"]
        heute, ergebnis = self._ortstag(_jetzt()), []
        kandidaten = self.db.execute("SELECT unterhaltung_id FROM bewertungen WHERE stand = 'gilt' AND abwesend_bis >= ?",
                                     (heute,)).fetchall() if self._abwesenheit else []
        for (unterhaltung,) in kandidaten:
            b = self.bewertung(unterhaltung)  # ohne Beleg oder nach dem Trennen eines Verlaufs gilt sie nicht
            if not b or not b["abwesend_bis"]:
                continue
            n = self.db.execute(
                "SELECT n.id, n.unterhaltung_id, n.zeit, k.id AS kennung, k.art, k.wert, k.person_id, k.stand FROM nachrichten n"
                " JOIN kennungen k ON k.id = n.absender_id AND k.eigen = 0 WHERE n.richtung = 'eingehend' AND n.automatisch = 1"
                " AND n.id IN (SELECT value FROM json_each(?)) ORDER BY n.zeit DESC, n.id DESC LIMIT 1", (json.dumps(b["belege"]),)).fetchone()
            if not n or n["stand"] == "vergessen" or regeln.sammeladresse(n["art"], n["wert"]):
                continue
            ids, adressen = [n["kennung"]], {(n["art"], n["wert"])}
            if n["person_id"] is not None and n["stand"] in ("sicher", "bestaetigt"):
                weitere = self.db.execute("SELECT id, art, wert FROM kennungen WHERE person_id = ? AND stand IN " + _WIRKSAM, (n["person_id"],)).fetchall()
                ids, adressen = [x["id"] for x in weitere], {(x["art"], x["wert"]) for x in weitere}
            if not self.db.execute("SELECT 1 FROM nachrichten WHERE richtung = 'eingehend' AND automatisch = 0 AND zeit > ?"
                                   " AND absender_id IN (SELECT value FROM json_each(?))", (n["zeit"], json.dumps(ids))).fetchone():
                ergebnis.append({"kennungen": adressen, "bis": b["abwesend_bis"], "vom": self._ortstag(n["zeit"]),
                                 "unterhaltung": n["unterhaltung_id"], "nachricht": n["id"]})
        if karte is not None:
            karte["abwesende"] = ergebnis
        return ergebnis

    def _termin_abwesend(self, z, leute: list[dict]) -> list[dict]:
        """Hinweise an einem Termin (#330): je abwesendem Beteiligten, dessen Abwesenheit den Tag des Termins umfasst."""
        abwesende = self._abwesende()
        if not abwesende:
            return []
        tag = z["beginn"][:10] if z["ganztags"] else self._ortstag(z["beginn"])
        ergebnis = {}
        for a in sorted(abwesende, key=lambda a: a["nachricht"], reverse=True):
            if a["vom"] <= tag <= a["bis"]:
                for wer in leute:
                    if (wer["art"], wer["wert"]) in a["kennungen"]:
                        ergebnis.setdefault(min(a["kennungen"]), {"wer": wer, **{k: a[k] for k in ("bis", "vom", "unterhaltung", "nachricht")}})
        return list(ergebnis.values())

    def _teilnehmer_woher(self, termin_id: int, fuer_claude: bool) -> list[dict]:
        """Je externem Teilnehmer (wirksame Kennung einer Person) mit geltendem Woher-Text {person, name, text, herkunft},
        nach Kennung geordnet, jede Person einmal (#235). Für Claude gelten die Regeln von `_woher`."""
        ergebnis, gesehen = [], set()
        for z in self.db.execute(
                "SELECT kn.art, kn.wert, kn.eigen, p.id, p.name FROM teilnehmer t JOIN kennungen kn ON kn.id = t.kennung_id"
                " JOIN personen p ON p.id = kn.person_id WHERE t.termin_id = ? AND kn.stand IN " + _WIRKSAM
                + " AND EXISTS (SELECT 1 FROM einordnungen e WHERE e.art = 'woher' AND e.person_id = p.id AND e.stand = 'gilt')"
                " ORDER BY kn.id", (termin_id,)).fetchall():
            if z["id"] in gesehen or not self._ist_extern(z["art"], z["wert"], z["eigen"]):
                continue
            gesehen.add(z["id"])
            woher = self._woher(z["id"], fuer_claude, erster=False)
            if woher["text"]:
                ergebnis.append({"person": z["id"], "name": z["name"], "text": woher["text"], "herkunft": woher["herkunft"]})
        return ergebnis

    def _kontakt(self, kennung_ids: list[int], fuer_claude: bool) -> dict:
        """Vorgeschichte mit einer Person (oder einer Kennung ohne Person), wie bei `person`: erster und letzter Kontakt,
        Kanäle, Zahl der Unterhaltungen. Direkte Unterhaltungen zählen ganz, aus Gruppen nur, was sie selbst geschrieben hat.
        Die Unterhaltungen als Liste von den Kennungen aus (wie `_MIT_PERSON`): Als Prüfung je Unterhaltung brauchte das je
        Teilnehmer rund 15 ms, für den Vorrat 182-mal (#432)."""
        marken = ", ".join("?" * len(kennung_ids))
        claude = _FUER_CLAUDE if fuer_claude else ""
        von_u = (" FROM unterhaltungen u JOIN konten k ON k.id = u.konto_id WHERE u.anzahl > 0 AND u.id IN (SELECT pb.unterhaltung_id"
                 " FROM beteiligte pb WHERE pb.kennung_id IN (" + marken + "))" + claude)
        direkt = self.db.execute("SELECT MIN(u.erste_zeit), MAX(u.letzte_zeit)" + von_u + " AND u.art = 'direkt'", kennung_ids).fetchone()
        selbst = self.db.execute("SELECT MIN(n.zeit), MAX(n.zeit) FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
                                 " JOIN konten k ON k.id = u.konto_id WHERE n.absender_id IN (" + marken + ")" + claude, kennung_ids).fetchone()
        zeiten = [x for x in (*direkt, *selbst) if x]
        return {"erster": min(zeiten) if zeiten else None, "letzter": max(zeiten) if zeiten else None,
                "kanaele": [x[0] for x in self.db.execute("SELECT DISTINCT k.kanal" + von_u + " ORDER BY k.kanal", kennung_ids)],
                "unterhaltungen": self.db.execute("SELECT COUNT(*)" + von_u, kennung_ids).fetchone()[0]}

    def termin(self, termin_id: int, jetzt: str | None = None, fuer_claude: bool = False) -> dict:
        """Ein einzelner (nicht abgesagter) Termin mit allem, was die Seite „Termin“ braucht: Kopf und Herkunft wie in `termine`;
        je Teilnehmer `kontakt` (erster und letzter Kontakt, Kanäle, Unterhaltungen; bei eigenen Kennungen None) und `offen`
        (Unterhaltungen mit den Teilnehmern, in denen sie auf mich warten oder ich auf sie). Für Claude gilt wie in `termine`:
        ein Termin mit ausgenommenem Konto oder verborgenem Teilnehmer ist unbekannt. `jetzt` nur für Proben."""
        z = self._eins("SELECT t.*, k.kanal, k.bezeichnung, k.fuer_meets FROM termine t JOIN konten k ON k.id = t.konto_id WHERE t.abgesagt = 0 AND t.id = ?"
                       + (_FUER_CLAUDE_TERMIN if fuer_claude else ""), self._nummer(termin_id))
        termin = self._termin_aus(z, fuer_claude)
        jetzt = _jetzt() if jetzt is None else regeln.zeitpunkt_lesen(jetzt)
        zeilen = self.db.execute("SELECT kn.id, kn.person_id, kn.stand, kn.eigen FROM kennungen kn JOIN teilnehmer t ON t.kennung_id = kn.id"
                                 " WHERE t.termin_id = ? ORDER BY kn.id", (z["id"],)).fetchall()
        personen = []
        for kennung, zeile in zip(termin["teilnehmer"], zeilen):
            if zeile["eigen"]:
                kennung["kontakt"] = None
                continue
            wirksam = zeile["person_id"] is not None and zeile["stand"] in ("sicher", "bestaetigt")
            ids = [x[0] for x in self.db.execute("SELECT id FROM kennungen WHERE person_id = ? AND stand IN " + _WIRKSAM + " ORDER BY id",
                                                 (zeile["person_id"],))] if wirksam else [zeile["id"]]
            kennung["kontakt"] = self._kontakt(ids, fuer_claude)
            if wirksam and zeile["person_id"] not in personen:
                personen.append(zeile["person_id"])
        termin["offen"] = {}
        for welche in ("wartet_auf_mich", "ich_warte"):
            gefunden = {u["id"]: u for p in personen for u in self._offen_zeilen(welche, p, jetzt, None, fuer_claude)}
            termin["offen"][welche] = [self._unterhaltung_aus(u, fuer_claude) for u in sorted(gefunden.values(), key=lambda u: (u["letzte_zeit"], u["id"]), reverse=True)]
        return termin

    def _heute_zusage(self, z: dict, fuer_claude: bool) -> dict:
        """Eine offene Zusage für „Heute“: Richtung, Text, `bis` und Bezug (Unterhaltung samt Person des Gegenübers oder nur Person)."""
        unterhaltung, person = None, None
        if z["unterhaltung"] is not None:
            unterhaltung = self.unterhaltung(z["unterhaltung"], fuer_claude)
            person = next((b["person"] for b in unterhaltung["beteiligte"] if b and not b["eigen"] and b["person"]), None)
        else:
            # Zusagen bleiben bei zusammengeführten Personen hängen: über `aufgegangen_in` zur Person, die es noch gibt.
            person_id, gesehen = z["person"], set()
            while person_id is not None and person_id not in gesehen:
                gesehen.add(person_id)
                zeile = self.db.execute("SELECT aufgegangen_in FROM personen WHERE id = ?", (person_id,)).fetchone()
                if zeile is None or zeile["aufgegangen_in"] is None:
                    break
                person_id = zeile["aufgegangen_in"]
            try:
                zeile = self._person_zeile(person_id, fuer_claude)
                person = {"id": zeile["id"], "name": zeile["name"]}
            except Fehler:
                person = None
        return {"id": z["id"], "richtung": z["wert"], "text": z["text"], "bis": z["bis"], "unterhaltung": unterhaltung, "person": person}

    def _heute_listen(self, jetzt: str, alle: str | None, fuer_claude: bool) -> dict:
        """„Du wartest“ und die offenen Zusagen für „Heute“: je höchstens 10, mit `alle` die genannte Liste ganz."""
        if alle not in (None, "ich_warte", "zusagen"):
            raise Fehler("eingabe")
        warte = list(self._offen_zeilen("ich_warte", None, jetzt, None, fuer_claude))
        grenze_w = len(warte) if alle == "ich_warte" else HEUTE_WARTET
        zusagen = sorted(self.zusagen(fuer_claude=fuer_claude), key=lambda x: (x["bis"] is None, x["bis"] or "", x["id"]))
        grenze_z = len(zusagen) if alle == "zusagen" else HEUTE_ZUSAGEN
        return {"ich_warte": {"anzahl": len(warte), "unterhaltungen": [self._unterhaltung_aus(z, fuer_claude) for z in warte[:grenze_w]],
                              "mehr": len(warte) > grenze_w},
                "zusagen": {"anzahl": len(zusagen), "eintraege": [self._heute_zusage(z, fuer_claude) for z in zusagen[:grenze_z]],
                            "mehr": len(zusagen) > grenze_z}}

    def _dran_beleg(self, nachricht: int | None) -> tuple[dict | None, dict | None]:
        """Für eine Zeile von „Heute dran“: (Ziel {unterhaltung, nachricht}, Herkunft {kanal, von, zeit}) der Nachricht; ohne sie (None, None)."""
        z = None if nachricht is None else self.db.execute(
            "SELECT n.id, n.unterhaltung_id, n.zeit, n.richtung, k.kanal, COALESCE(p.name, kn.name) AS von_name, kn.wert AS von_wert FROM nachrichten n"
            " JOIN konten k ON k.id = n.konto_id LEFT JOIN kennungen kn ON kn.id = n.absender_id"
            " LEFT JOIN personen p ON p.id = kn.person_id AND kn.stand IN " + _WIRKSAM + " WHERE n.id = ?", (nachricht,)).fetchone()
        if z is None:
            return None, None
        von = "" if z["richtung"] == "ausgehend" else (z["von_name"] or z["von_wert"] or "")
        return ({"unterhaltung": z["unterhaltung_id"], "nachricht": z["id"]},
                {"kanal": z["kanal"], "von": von, "zeit": z["zeit"], "eigene": z["richtung"] == "ausgehend"})

    def heute_dran(self, tag: str | None = None, jetzt: str | None = None, fuer_claude: bool = False) -> dict:
        """Die Karte „Heute dran“ oben in der Inbox (#576), bei jedem Aufruf aus dem aktuellen Stand berechnet, nur für den Betreiber:
        erst Fristen der Vorgänge (heute oder überfällig, überfällige zuerst), dann Zusagen mit Datum heute oder früher, dann der nächste
        Termin von heute (laufend oder noch bevorstehend, nicht ganztägig). Fristen und Zusagen, deren Unterhaltung (die des Belegs) von
        Hand abgehakt ist, fehlen, bis „Wieder offen“ oder eine neue Nachricht das Abhaken aufhebt (#714). Jede Zeile: {art, text, stufe (ueberfaellig|heute|termin),
        ziel, beleg}. `anzahl` nennt alle Zeilen. Ohne Anlass: keine Zeilen."""
        self._nicht_fuer_claude(fuer_claude)
        jetzt = _jetzt() if jetzt is None else regeln.zeitpunkt_lesen(jetzt)
        if tag is None:
            tag = datetime.fromisoformat(jetzt[:-1] + "+00:00").astimezone(self.zeitzone).date().isoformat()
        tag = regeln.tag_lesen(tag)

        def stufe(datum: str) -> str:
            return "ueberfaellig" if datum < tag else "heute"

        def abgehakt(ziel: dict | None) -> bool:  # „Erledigt“ an der Unterhaltung des Belegs nimmt den Anlass heraus (#714)
            u = ziel and ziel.get("unterhaltung")
            letzte = u and self._bezug(u)
            return bool(letzte and self._erledigt(u, letzte["id"]))

        zeilen = []
        fristen = self.db.execute(
            "SELECT p.id, p.text, p.frist, p.vorgang_id, (SELECT MIN(nachricht_id) FROM vorgang_punkt_belege WHERE punkt_id = p.id) AS beleg"
            " FROM vorgang_punkte p JOIN vorgaenge v ON v.id = p.vorgang_id WHERE p.stand = 'gilt' AND v.stand != 'erledigt'"
            " AND p.frist IS NOT NULL AND p.frist <= ? ORDER BY p.frist, p.id", (tag,)).fetchall()
        for f in fristen:
            ziel, beleg = self._dran_beleg(f["beleg"])
            if abgehakt(ziel):
                continue
            zeilen.append({"art": "frist", "text": f["text"], "stufe": stufe(f["frist"]), "datum": f["frist"],
                           "ziel": ziel or {"vorgang": f["vorgang_id"]}, "beleg": beleg})
        for z in sorted((z for z in self.zusagen() if z["bis"] and z["bis"] <= tag), key=lambda z: (z["bis"], z["id"])):
            ziel, beleg = self._dran_beleg(z["belege"][0] if z["belege"] else None)
            if ziel is None and z["unterhaltung"] is not None:
                ziel = {"unterhaltung": z["unterhaltung"]}
            if abgehakt(ziel):
                continue
            zeilen.append({"art": "zusage", "text": z["text"], "stufe": stufe(z["bis"]), "datum": z["bis"],
                           "ziel": ziel or ({"person": z["person"]} if z["person"] is not None else None), "beleg": beleg})
        von_utc, bis_utc = regeln.tag_grenzen(tag, self.zeitzone)
        for t in self.termine(beruehrt=(tag, tag, von_utc, bis_utc), extern=True):
            if t["ganztags"] or t["ende"] <= jetzt or not regeln.termin_beruehrt(t["beginn"], t["ende"], False, tag, self.zeitzone):
                continue
            zeilen.append({"art": "termin", "text": t["titel"], "stufe": "termin", "beginn": t["beginn"], "ziel": {"termin": t["id"]}, "beleg": None})
            break
        return {"tag": tag, "anzahl": len(zeilen), "zeilen": zeilen}

    def tag_heute(self, fuer_claude: bool = False) -> str:
        """Der heutige Tag (JJJJ-MM-TT) in der Zeitzone der Instanz."""
        return datetime.fromisoformat(_jetzt()[:-1] + "+00:00").astimezone(self.zeitzone).date().isoformat()

    def heute(self, tag: str | None = None, jetzt: str | None = None, fuer_claude: bool = False, alle: str | None = None) -> dict:
        """„Heute“ aus festen Regeln: was auf mich wartet, worauf ich warte, offene Zusagen, die Termine von heute und morgen,
        gestörte Quellen. Tag und Tagesgrenzen gelten in der Zeitzone der Instanz. `alle` (`ich_warte` oder `zusagen`) hebt die
        Grenze dieser Liste auf. `tag` (JJJJ-MM-TT) und `jetzt` nur für Proben.
        In einem Abruf wie die Bereiche (#447), die Zeilen vorgeladen: Verlauf und Zeile je Unterhaltung einmal (#460)."""
        with self._ein_abruf():
            for sicht in {fuer_claude, True}:
                self._zeilen_vorladen(sicht)
            return self._heute_rechnen(tag, jetzt, fuer_claude, alle)

    def _heute_rechnen(self, tag: str | None, jetzt: str | None, fuer_claude: bool, alle: str | None) -> dict:
        jetzt = _jetzt() if jetzt is None else regeln.zeitpunkt_lesen(jetzt)
        if tag is None:
            tag = datetime.fromisoformat(jetzt[:-1] + "+00:00").astimezone(self.zeitzone).date().isoformat()
        tag = regeln.tag_lesen(tag)
        morgen = (date.fromisoformat(tag) + timedelta(days=1)).isoformat()
        wartend = list(self._offen_zeilen("wartet_auf_mich", None, jetzt, None, fuer_claude))
        von_utc, bis_utc = regeln.tag_grenzen(tag, self.zeitzone)[0], regeln.tag_grenzen(morgen, self.zeitzone)[1]
        termine = self.termine(fuer_claude=fuer_claude, beruehrt=(tag, morgen, von_utc, bis_utc), extern=True)
        schlank = ("id", "titel", "beginn", "ende", "ganztags", "ort", "konto", "herkunft", "herkunft_stufe", "teilnehmer_unbekannt",
                   "teilnehmer_woher")
        je_tag = {t: [{k: x[k] for k in schlank} for x in termine
                      if regeln.termin_beruehrt(x["beginn"], x["ende"], x["ganztags"], t, self.zeitzone)] for t in (tag, morgen)}
        quellen = [{"id": k["id"], "kanal": k["kanal"], "bezeichnung": k["bezeichnung"], "zustand": k["zustand"], "seit": k["zustand_seit"],
                    "grund": k["zustand_grund"], "letzter_abruf": k["letzter_abruf"]}
                   for k in self.konten(fuer_claude=fuer_claude) if k["zustand"] in ("gestoert", "angehalten")]
        return {"tag": tag, "morgen": morgen, "zeitzone": self.zeitzone.key,
                "wartet_auf_mich": {"anzahl": len(wartend), "unterhaltungen": [self._unterhaltung_aus(z, True) if fuer_claude else
                                                                     {**self._unterhaltung_aus(z), "entwurf_bereit": self._entwurf_bereit(z["id"])}
                                                                     for z in wartend[:HEUTE_WARTET]],
                                    "mehr": len(wartend) > HEUTE_WARTET},
                **self._heute_listen(jetzt, alle, fuer_claude),
                "termine": {"heute": je_tag[tag], "morgen": je_tag[morgen]}, "quellen": quellen,
                **({} if fuer_claude else {"meldungen": self.meldungen_offen()})}

    # ---- Ausgang: Bezug einer Antwort und Protokoll jeder Sendung (#117) --------------------------------------------

    def antwort_bezug(self, nachricht_id: int, fuer_claude: bool = False) -> dict:
        """Worauf sich eine Antwort bezieht: Konto, Unterhaltung, Kennung, Betreff, Absender und die früheren Verweise
        des Fadens (die bekannten älter als die Nachricht, älteste zuerst). `Reply-To` kennt der Speicher nicht."""
        self._nicht_fuer_claude(fuer_claude)  # Senden ist allein Sache des Betreibers
        z = self._eins("SELECT n.id, n.konto_id, n.unterhaltung_id, n.quelle_kennung, n.zeit, n.betreff, k.kurzname, k.kanal,"
                       " kn.art AS von_art, kn.wert AS von_wert, kn.name AS von_name FROM nachrichten n"
                       " JOIN konten k ON k.id = n.konto_id LEFT JOIN kennungen kn ON kn.id = n.absender_id WHERE n.id = ?",
                       self._nummer(nachricht_id))
        verweise = [v[0] for v in self.db.execute(
            "SELECT v.kennung FROM verweise v LEFT JOIN nachrichten n ON n.konto_id = v.konto_id AND n.quelle_kennung = v.kennung"
            " WHERE v.konto_id = ? AND v.unterhaltung_id = ? AND v.kennung != ? AND (n.zeit IS NULL OR n.zeit <= ?)"
            " ORDER BY n.zeit IS NOT NULL, n.zeit, v.kennung", (z["konto_id"], z["unterhaltung_id"], z["quelle_kennung"], z["zeit"]))]
        return {"nachricht": z["id"], "konto_id": z["konto_id"], "konto": z["kurzname"], "kanal": z["kanal"],
                "unterhaltung": z["unterhaltung_id"], "kennung": z["quelle_kennung"], "betreff": z["betreff"],
                "von": {"art": z["von_art"], "wert": z["von_wert"], "name": z["von_name"] or ""} if z["von_art"] else None,
                "verweise": verweise}

    @staticmethod
    def _herkunft_lesen(herkunft) -> str:
        """Herkunft des Entwurfs: {art: betreiber} oder {art: claude, zeit, belege}; ein Entwurf von Claude braucht Belege."""
        _nur(herkunft, {"art", "zeit", "belege"})
        if herkunft.get("art") == "betreiber" and set(herkunft) == {"art"}:
            return json.dumps(herkunft)
        if herkunft.get("art") != "claude":
            raise Fehler("eingabe")
        belege = _liste(herkunft.get("belege"))
        if not belege or any(isinstance(b, bool) or not isinstance(b, int) or not 0 < b <= _GROESSTE_ZAHL for b in belege):
            raise Fehler("beleg_fehlt")
        return json.dumps({"art": "claude", "zeit": regeln.zeitpunkt_lesen(herkunft.get("zeit")), "belege": belege})

    def ausgang_anlegen(self, daten: dict) -> dict:
        """Legt den Protokoll-Eintrag einer Sendung mit Ergebnis „offen“ an, bevor sie losgeht. Ein schon vergebener
        Einmal-Schlüssel scheitert an der Datenbank (sqlite3.IntegrityError)."""
        d = _nur(daten, {"einmal_schluessel", "konto", "an_name", "an_adresse", "betreff", "herkunft", "geaendert",
                         "geraet", "pruefwert", "message_id", "unterhaltung", "nachricht"})
        werte = (regeln.text_lesen(d.get("einmal_schluessel"), 200, "eingabe", pflicht=True),
                 _jetzt(), regeln.kurzname_lesen(d.get("konto")), regeln.text_lesen(d.get("an_name") or "", 1000, "eingabe"),
                 regeln.mailadresse_lesen(d.get("an_adresse")), regeln.text_lesen(d.get("betreff") or "", 1000, "eingabe"),
                 self._herkunft_lesen(d.get("herkunft")), _wahr(d.get("geaendert")),
                 regeln.text_lesen(d.get("geraet"), 200, "eingabe", pflicht=True),
                 regeln.text_lesen(d.get("pruefwert"), 64, "eingabe", pflicht=True),
                 regeln.text_lesen(d.get("message_id") or "", 1000, "eingabe"),
                 *[None if d.get(n) is None else self._nummer(d.get(n)) for n in ("unterhaltung", "nachricht")])
        with self._schreiben() as db:
            nummer = db.execute("INSERT INTO ausgang (einmal_schluessel, zeit, konto, an_name, an_adresse, betreff, herkunft,"
                                " geaendert, geraet, pruefwert, message_id, unterhaltung, nachricht)"
                                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", werte).lastrowid
        return self.ausgang_holen(nummer)

    def ausgang_ergebnis(self, nummer: int, ergebnis: str, fehlertext: str = "") -> dict:
        """Setzt das Ergebnis eines offenen Eintrags; ein schon entschiedener lässt sich nicht mehr ändern. Was nicht
        gesendet ist, wird auch nicht abgelegt: Dann steht die Ablage zugleich auf „keine“."""
        if ergebnis not in AUSGANG_ERGEBNISSE:
            raise Fehler("eingabe")
        text = regeln.text_lesen(fehlertext or "", 1000, "eingabe", kuerzen=True)
        with self._schreiben() as db:
            if db.execute("UPDATE ausgang SET ergebnis = ?, fehlertext = ?, ablage = CASE WHEN ? = 'gesendet' THEN ablage ELSE 'keine' END"
                          " WHERE id = ?", (ergebnis, text, ergebnis, self._nummer(nummer))).rowcount != 1:
                raise Fehler("unbekannt")
        return self.ausgang_holen(nummer)

    def ausgang_ablage(self, nummer: int, ablage: str, text: str = "") -> dict:
        """Setzt, ob die Kopie einer Sendung in „Gesendet“ liegt; eine entschiedene Ablage lässt sich nicht mehr ändern."""
        if ablage not in AUSGANG_ABLAGEN:
            raise Fehler("eingabe")
        grund = regeln.text_lesen(text or "", 1000, "eingabe", kuerzen=True)
        with self._schreiben() as db:
            if db.execute("UPDATE ausgang SET ablage = ?, ablage_text = ? WHERE id = ?", (ablage, grund, self._nummer(nummer))).rowcount != 1:
                raise Fehler("unbekannt")
        return self.ausgang_holen(nummer)

    def ausgang_holen(self, nummer: int | None = None, einmal_schluessel: str | None = None,
                     fuer_claude: bool = False) -> dict | None:
        """Ein Protokoll-Eintrag nach Nummer (unbekannt: Fehler) oder nach Einmal-Schlüssel (unbekannt: nichts)."""
        self._nicht_fuer_claude(fuer_claude)  # das Protokoll sieht nur der Besitzer
        if nummer is not None:
            z = self._eins("SELECT * FROM ausgang WHERE id = ?", self._nummer(nummer))
        else:
            z = self.db.execute("SELECT * FROM ausgang WHERE einmal_schluessel = ?", (einmal_schluessel,)).fetchone()
            if z is None:
                return None
        e = dict(z)
        e["nummer"] = e.pop("id")
        e["herkunft"], e["geaendert"] = json.loads(e["herkunft"]), bool(e["geaendert"])
        return e

    # Was die Oberfläche vom Ausgang sieht (#181): Prüfwert, Einmal-Schlüssel und Message-ID bleiben im Speicher.
    _AUSGANG_ANSICHT = ("SELECT a.*, COALESCE(k.bezeichnung, a.konto) AS konto_bezeichnung,"
                        " u.id IS NOT NULL AS unterhaltung_da FROM ausgang a LEFT JOIN konten k ON k.kurzname = a.konto"
                        " LEFT JOIN unterhaltungen u ON u.id = a.unterhaltung")

    @staticmethod
    def _ausgang_ansicht(z: sqlite3.Row) -> dict:
        e = {s: z[s] for s in z.keys() if s not in ("pruefwert", "einmal_schluessel", "message_id")}
        e["nummer"] = e.pop("id")
        e["herkunft"], e["geaendert"] = json.loads(e["herkunft"]), bool(e["geaendert"])
        e["unterhaltung_da"] = bool(e["unterhaltung_da"])
        return e

    def ausgang_liste(self, anzahl: int = 50, fuer_claude: bool = False) -> dict:
        """Die jüngsten Einträge des Ausgangs (nach Zeit, dann Nummer), ohne Text; `weitere`: es gibt ältere."""
        self._nicht_fuer_claude(fuer_claude)
        zeilen = self.db.execute(self._AUSGANG_ANSICHT + " ORDER BY a.zeit DESC, a.id DESC LIMIT ?", (anzahl + 1,)).fetchall()
        return {"ausgang": [self._ausgang_ansicht(z) for z in zeilen[:anzahl]], "weitere": len(zeilen) > anzahl}

    def ausgang_eintrag(self, nummer: int, fuer_claude: bool = False) -> dict:
        """Ein Eintrag mit Text. Der Ausgang speichert nur den Prüfwert; der Text kommt aus dem Entwurf, der diesen
        Eintrag trägt, und nur, wenn er zum Prüfwert passt (SHA-256). Sonst ist der Text leer."""
        self._nicht_fuer_claude(fuer_claude)
        z = self._eins(self._AUSGANG_ANSICHT + " WHERE a.id = ?", self._nummer(nummer))
        e = self._ausgang_ansicht(z)
        e["text"] = ""
        for (text,) in self.db.execute("SELECT text FROM entwuerfe WHERE ausgang_id = ?", (e["nummer"],)):
            if hmac.compare_digest(hashlib.sha256(text.encode("utf-8")).hexdigest(), z["pruefwert"]):
                e["text"] = text
        return e

    # ---- Konnektor: Zugänge und Leseprotokoll ---------------------------------------------------------------------
    # Zugänge und Protokoll sieht und verwaltet nur der Besitzer; für Claude gibt es sie nicht.

    @staticmethod
    def _nicht_fuer_claude(fuer_claude: bool) -> None:
        if fuer_claude:
            raise Fehler("nur_ich")

    def zugang_anlegen(self, art: str, bezeichnung: str) -> tuple[int, str]:
        """Neuer Zugang für den Konnektor: (Nummer, Schlüssel). Der Schlüssel erscheint nur hier im Klartext."""
        if art not in ZUGANG_ARTEN:
            raise Fehler("eingabe")
        bezeichnung = regeln.text_lesen(bezeichnung, 80, "bezeichnung", pflicht=True)
        schluessel = secrets.token_urlsafe(32)
        with self._schreiben() as db:
            nummer = db.execute("INSERT INTO konnektor_zugaenge (art, bezeichnung, schluessel_hash, angelegt) VALUES (?, ?, ?, ?)",
                                (art, bezeichnung, _schluessel_hash(schluessel), _jetzt())).lastrowid
        return nummer, schluessel

    def zugang_pruefen(self, schluessel: str, jetzt: str | None = None) -> int | None:
        """Nummer des gültigen, nicht widerrufenen Zugangs zu diesem Schlüssel, sonst None. Verglichen wird der Hash, in
        konstanter Zeit und mit jedem Zugang. Ein Treffer setzt den letzten Zugriff (ohne den Stand weiterzuzählen).
        `jetzt` ist die Zeit, gegen die die Frist eines befristeten Zugangs läuft (ohne Angabe die Uhr des Rechners)."""
        if not isinstance(schluessel, str) or not 0 < len(schluessel) <= 200:
            return None
        gesucht, nummer = _schluessel_hash(schluessel).encode(), None
        # Ein befristeter Zugang (Claude-App) gilt nach `gilt_bis` nicht mehr; ohne Frist gilt er bis zum Widerruf.
        for z in self.db.execute("SELECT id, schluessel_hash FROM konnektor_zugaenge WHERE widerrufen IS NULL"
                                 " AND (gilt_bis IS NULL OR gilt_bis >= ?)", (jetzt or _jetzt(),)).fetchall():
            if hmac.compare_digest(z["schluessel_hash"].encode(), gesucht):
                nummer = z["id"]
        if nummer is not None:
            # Der neue Zugangsschlüssel ist benutzt: der alte Erneuerungsschlüssel darf nicht mehr wiederholt werden (#110).
            self.db.execute("UPDATE konnektor_zugaenge SET zuletzt = ?, erneuert = NULL WHERE id = ?", (_jetzt(), nummer))
        return nummer

    def zugaenge(self, fuer_claude: bool = False) -> list[dict]:
        """Alle Zugänge ohne Schlüssel und ohne Hash, älteste zuerst."""
        self._nicht_fuer_claude(fuer_claude)
        return [dict(z) for z in self.db.execute(
            "SELECT id, art, bezeichnung, angelegt, zuletzt, widerrufen FROM konnektor_zugaenge ORDER BY id")]

    def zugang_widerrufen(self, zugang_id: int) -> None:
        """Widerruft einen Zugang; er öffnet ab sofort nichts mehr. Ein zweiter Widerruf ändert nichts."""
        with self._schreiben() as db:
            nummer = self._eins("SELECT id FROM konnektor_zugaenge WHERE id = ?", self._nummer(zugang_id))["id"]
            db.execute("UPDATE konnektor_zugaenge SET widerrufen = ? WHERE id = ? AND widerrufen IS NULL", (_jetzt(), nummer))

    def lesen_protokollieren(self, zugang: int, werkzeug: str, geliefert: dict) -> None:
        """Ein Eintrag im Leseprotokoll: welcher Zugang wann mit welchem Werkzeug was bekam, nur als Nummern je Art.
        Dabei fallen Einträge älter als LESEPROTOKOLL_TAGE weg. Kein Teil einer Änderung am Eingang (Stand bleibt)."""
        if set(geliefert) - set(LESEPROTOKOLL_ARTEN):
            raise Fehler("eingabe")
        jetzt = datetime.now(timezone.utc)
        grenze = (jetzt - timedelta(days=LESEPROTOKOLL_TAGE)).strftime("%Y-%m-%dT%H:%M:%SZ")
        listen = [json.dumps([self._nummer(n) for n in geliefert.get(art, [])]) for art in LESEPROTOKOLL_ARTEN]
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.db.execute("DELETE FROM leseprotokoll WHERE zeit < ?", (grenze,))
            self.db.execute("INSERT INTO leseprotokoll (zugang, zeit, werkzeug, " + ", ".join(LESEPROTOKOLL_ARTEN)
                            + ") VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (self._nummer(zugang), jetzt.strftime("%Y-%m-%dT%H:%M:%SZ"), werkzeug, *listen))
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        self.db.execute("COMMIT")

    def leseprotokoll(self, zugang: int | None = None, fuer_claude: bool = False) -> list[dict]:
        """Einträge des Leseprotokolls, älteste zuerst; mit `zugang` nur die dieses Zugangs."""
        self._nicht_fuer_claude(fuer_claude)
        sql, werte = "SELECT * FROM leseprotokoll", []
        if zugang is not None:
            sql, werte = sql + " WHERE zugang = ?", [self._nummer(zugang)]
        return [{"id": z["id"], "zugang": z["zugang"], "zeit": z["zeit"], "werkzeug": z["werkzeug"],
                 "geliefert": {art: json.loads(z[art]) for art in LESEPROTOKOLL_ARTEN}}
                for z in self.db.execute(sql + " ORDER BY id", werte)]

    _PROTOKOLL_NAMEN = {"unterhaltungen": ("unterhaltungen", "titel"), "personen": ("personen", "name"),
                        "termine": ("termine", "titel"), "konten": ("konten", "bezeichnung")}
    PROTOKOLL_NAMEN_HOECHSTENS = 3  # so viele Namen je Art zeigt ein Eintrag; die Zahl nennt alle

    def leseprotokoll_zeigen(self, zugang: int, vor: int | None = None, anzahl: int = 20, fuer_claude: bool = False) -> dict:
        """Das Leseprotokoll eines Zugangs für die Web-App (#518): neueste zuerst, höchstens `anzahl` Einträge ab `vor`
        (Nummer des letzten schon gezeigten Eintrags), dazu `weiter` (Nummer für die nächste Seite oder None). Je Eintrag die
        Zahl je Art und bis zu drei Namen; Nachrichten nur als Zahl, nie als Text. Gelöschtes fehlt als Name, zählt aber mit."""
        self._nicht_fuer_claude(fuer_claude)
        nummer = self._eins("SELECT id FROM konnektor_zugaenge WHERE id = ?", self._nummer(zugang))["id"]
        sql, werte = "SELECT * FROM leseprotokoll WHERE zugang = ?", [nummer]
        if vor is not None:
            sql, werte = sql + " AND id < ?", werte + [self._nummer(vor)]
        zeilen = self.db.execute(sql + " ORDER BY id DESC LIMIT ?", werte + [anzahl + 1]).fetchall()
        eintraege = []
        for z in zeilen[:anzahl]:
            nummern = {art: json.loads(z[art]) for art in LESEPROTOKOLL_ARTEN}
            namen = {}
            for art, (tabelle, spalte) in self._PROTOKOLL_NAMEN.items():
                gezeigt = nummern[art][:self.PROTOKOLL_NAMEN_HOECHSTENS]
                namen[art] = [r[0] for n in gezeigt for r in self.db.execute(f"SELECT {spalte} FROM {tabelle} WHERE id = ?", (n,))]
            eintraege.append({"id": z["id"], "zeit": z["zeit"], "werkzeug": z["werkzeug"],
                              "anzahl": {art: len(liste) for art, liste in nummern.items()}, "namen": namen})
        return {"eintraege": eintraege, "weiter": eintraege[-1]["id"] if len(zeilen) > anzahl else None}

    # ---- Entwürfe unter der beantworteten Mail (#119) --------------------------------------------------------------
    # Der Empfänger ist nie Teil eines Entwurfs: Gesendet wird immer an den Absender der beantworteten Mail (antwort_bezug).
    # Erwartet die Namen u (unterhaltungen) und k (konten), damit _FUER_CLAUDE angehängt werden kann.

    _ENTWURF = ("SELECT e.*, EXISTS (SELECT 1 FROM nachrichten sp WHERE sp.unterhaltung_id = e.unterhaltung_id AND sp.id > e.bis_nachricht)"
                " AS spaeter FROM entwuerfe e JOIN unterhaltungen u ON u.id = e.unterhaltung_id JOIN konten k ON k.id = u.konto_id"
                " WHERE 1")

    @staticmethod
    def _entwurf_aus(z) -> dict:
        """Ein offener Entwurf ist `veraltet`, sobald die Unterhaltung eine spätere Nachricht hat (beim Lesen berechnet)."""
        return {"id": z["id"], "nachricht": z["nachricht_id"], "unterhaltung": z["unterhaltung_id"], "herkunft": z["herkunft"],
                "text": z["text"], **_pruefpunkte_aus(z["annahmen"]), "belege": json.loads(z["belege"]), "zeit": z["zeit"],
                "zustand": z["zustand"], "geaendert": bool(z["geaendert"]), "funde": json.loads(z["funde"]),
                "ausgang_id": z["ausgang_id"], "veraltet": z["zustand"] == "offen" and bool(z["spaeter"])}

    def entwurf(self, entwurf_id: int, fuer_claude: bool = False) -> dict:
        """Ein Entwurf; für Claude nur aus Unterhaltungen, die Claude sehen darf, sonst `unbekannt`."""
        return self._entwurf_aus(self._eins(self._ENTWURF + " AND e.id = ?" + (_FUER_CLAUDE if fuer_claude else ""),
                                            self._nummer(entwurf_id)))

    def entwuerfe(self, nachricht_id: int, fuer_claude: bool = False) -> list[dict]:
        """Alle Entwürfe unter einer Mail, älteste zuerst; für Claude nur, wenn Claude die Unterhaltung sehen darf."""
        claude = _FUER_CLAUDE if fuer_claude else ""
        nummer = self._eins("SELECT n.id FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
                            " JOIN konten k ON k.id = u.konto_id WHERE n.id = ?" + claude, self._nummer(nachricht_id))["id"]
        return [self._entwurf_aus(z) for z in self.db.execute(self._ENTWURF + " AND e.nachricht_id = ?" + claude + " ORDER BY e.id",
                                                              (nummer,))]

    def entwurf_anlegen(self, nachricht_id: int, text: str, wer: str, annahmen=None, belege=None, **unbekannt) -> dict:
        """Neuer Entwurf unter der beantworteten Mail; ersetzt den offenen derselben Mail und Herkunft (der wird verworfen).
        `wer=ich`: Herkunft betreiber, ohne Belege, ohne Prüfung. `wer=claude`: Belege Pflicht (Nachrichten, die Claude
        sehen darf), gesperrt bei Ausnahmen für Claude, Unterhaltungen außer `direkt` und automatischen Absendern,
        höchstens ENTWUERFE_JE_TAG je Tag; der Text wird geprüft (inbox/entwurf_pruefung.py). Weitere Felder (Empfänger,
        Kopie, Konto, Betreff, Anhang …) gibt es nicht: Sie werden abgelehnt."""
        if unbekannt or wer not in ("ich", "claude"):
            raise Fehler("eingabe")
        text = regeln.text_lesen(text, ENTWURF_TEXT, "eingabe", pflicht=True)
        punkte = [_pruefpunkt_lesen(a) for a in _liste(annahmen)]
        claude = wer == "claude"
        if len(punkte) > ENTWURF_ANNAHMEN or (not claude and _liste(belege)):
            raise Fehler("eingabe")
        punkte, weg = _pruefpunkte_waehlen(punkte, text)
        belege = self._belege_lesen(belege) if claude else []
        herkunft = "claude" if claude else "betreiber"
        with self._schreiben() as db:
            ziel = self._entwurf_ziel(db, nachricht_id, claude)
            if claude:
                self._belege_pruefen(db, belege)
                self._entwurf_hoechstzahl(db)
            funde = self._entwurf_funde(db, ziel["unterhaltung_id"], text) if claude else []
            db.execute("UPDATE entwuerfe SET zustand = 'verworfen' WHERE nachricht_id = ? AND herkunft = ? AND zustand = 'offen'",
                       (ziel["id"], herkunft))
            nummer = db.execute("INSERT INTO entwuerfe (unterhaltung_id, nachricht_id, herkunft, text, annahmen, belege, zeit, funde, bis_nachricht)"
                                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, (SELECT MAX(id) FROM nachrichten WHERE unterhaltung_id = ?))",
                                (ziel["unterhaltung_id"], ziel["id"], herkunft, text, json.dumps(punkte, ensure_ascii=False),
                                 json.dumps(belege), _jetzt(), json.dumps(funde, ensure_ascii=False), ziel["unterhaltung_id"])).lastrowid
        for grund, p in weg:  # nur im Protokoll, nie in der Karte
            _LOG.info("Entwurf %s: Prüfpunkt nicht übernommen (%s): %s", nummer, grund, p["text"])
        return self.entwurf(nummer)

    def _entwurf_ziel(self, db, nachricht_id, claude: bool):
        """Die beantwortete Mail; ohne Absender kein Entwurf. Für Claude gelten die Sperren (`gesperrt`)."""
        z = self._eins("SELECT n.id, n.unterhaltung_id, u.art, kn.art AS von_art, kn.wert AS von_wert FROM nachrichten n"
                       " JOIN unterhaltungen u ON u.id = n.unterhaltung_id LEFT JOIN kennungen kn ON kn.id = n.absender_id"
                       " WHERE n.id = ?", self._nummer(nachricht_id))
        if not z["von_wert"]:
            raise Fehler("eingabe")
        if claude:
            sichtbar = db.execute("SELECT 1 FROM unterhaltungen u JOIN konten k ON k.id = u.konto_id WHERE u.id = ?" + _FUER_CLAUDE,
                                  (z["unterhaltung_id"],)).fetchone()
            if not sichtbar or z["art"] != "direkt" or regeln.automatischer_absender(z["von_art"], z["von_wert"]):
                raise Fehler("gesperrt")
        return z

    def _entwurf_hoechstzahl(self, db) -> None:
        """Höchstens ENTWUERFE_JE_TAG Entwürfe von Claude je Kalendertag der Instanzzeit."""
        if self._entwuerfe_heute(db) >= ENTWUERFE_JE_TAG:
            raise Fehler("tageshoechstzahl", hoechstens=ENTWUERFE_JE_TAG)

    def _entwuerfe_heute(self, db) -> int:
        """Wie viele Entwürfe Claude am heutigen Kalendertag der Instanzzeit angelegt hat (auch verworfene und ersetzte)."""
        tag = datetime.fromisoformat(_jetzt()[:-1] + "+00:00").astimezone(self.zeitzone).date()
        grenzen = [datetime(t.year, t.month, t.day, tzinfo=self.zeitzone).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                   for t in (tag, tag + timedelta(days=1))]
        return db.execute("SELECT COUNT(*) FROM entwuerfe WHERE herkunft = 'claude' AND zeit >= ? AND zeit < ?", grenzen).fetchone()[0]

    # ---- Bestand „du bist am Zug“ nachholen (#342) ---------------------------------------------------------------------

    def entwurf_nachholen_offen(self, jetzt: str, anzahl: int) -> list[dict]:
        """Mails, für die der Eingangslauf nachträglich einen Entwurf anlegen soll, neueste zuerst: die geltende Bewertung sagt
        „du bist am Zug“ und deckt die Nachrichten der Unterhaltung ab, die jüngste eingehende (nach Zeitpunkt) ist eine Mail oder Chat-Nachricht ohne spätere eigene Antwort einer
        persönlichen Unterhaltung (keine Gruppe, kein automatischer Absender; #350) und Claude darf sie sehen; es gibt noch keinen Entwurf von
        Claude dazu (auch keinen verworfenen: was der Betreiber verwarf, legt Claude nicht neu an). Mails, die zuletzt versucht
        wurden (Abstand) oder die Höchstzahl der Versuche erreicht haben, fehlen. Höchstens `anzahl`, und nie mehr, als das
        Tageslimit über der Reserve für neue Post noch frei lässt. Je Eintrag {unterhaltung, nachricht}. Keine Neubewertung."""
        frei = ENTWUERFE_JE_TAG - NACHHOLEN_RESERVE - self._entwuerfe_heute(self.db)
        if min(anzahl, frei) <= 0:
            return []
        # Die Bewertung gilt für den ganzen Verlauf (#381): Maßgeblich ist die jüngste eingehende Nachricht (nach Zeitpunkt, nicht nach Nummer: Die
        # Nummern folgen der Aufnahme, dem Erstimport) in irgendeiner seiner Unterhaltungen, und eine spätere eigene Antwort in irgendeiner erledigt es.
        kandidaten = []
        for bw in self.db.execute("SELECT b.id, b.unterhaltung_id, b.bis_nachricht FROM bewertungen b WHERE b.stand = 'gilt'"
                                  " AND json_extract(b.antwort, '$.am_zug') = 'du'").fetchall():
            if not self.bewertung(bw["unterhaltung_id"], fuer_claude=True):
                continue  # für Claude nicht sichtbar
            ids = [r[0] for r in self.db.execute("SELECT unterhaltung_id FROM bewertung_unterhaltungen WHERE bewertung_id = ?", (bw["id"],))]
            wo = "IN (" + ",".join("?" * len(ids)) + ")"
            if bw["bis_nachricht"] < self.db.execute(f"SELECT MAX(id) FROM nachrichten WHERE unterhaltung_id {wo}", ids).fetchone()[0]:
                continue
            z = self.db.execute(
                "SELECT u.id AS unterhaltung, n.id AS nachricht, n.zeit AS zeit, kn.art AS von_art, kn.wert AS von_wert FROM nachrichten n"
                " JOIN unterhaltungen u ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id LEFT JOIN kennungen kn ON kn.id = n.absender_id"
                f" WHERE n.unterhaltung_id {wo} AND n.richtung = 'eingehend' AND u.art = 'direkt'" + _FUER_CLAUDE
                + " ORDER BY n.zeit DESC, n.id DESC LIMIT 1", ids).fetchone()
            if z and not self.db.execute(f"SELECT 1 FROM nachrichten a WHERE a.unterhaltung_id {wo} AND a.richtung = 'ausgehend' AND a.zeit > ?",
                                         (*ids, z["zeit"])).fetchone() and not self.db.execute(
                    "SELECT 1 FROM entwuerfe e WHERE e.nachricht_id = ? AND e.herkunft = 'claude'", (z["nachricht"],)).fetchone():
                kandidaten.append(z)
        ergebnis = []
        for z in sorted(kandidaten, key=lambda r: r["nachricht"], reverse=True):
            if not z["von_wert"] or regeln.automatischer_absender(z["von_art"], z["von_wert"]):
                continue
            versuch = self.db.execute("SELECT wert FROM app_einstellungen WHERE schluessel = ?", (f"nachholen:{z['nachricht']}",)).fetchone()
            if versuch:
                anzahl_versuche, _, zuletzt = versuch[0].partition(";")
                if int(anzahl_versuche) >= NACHHOLEN_VERSUCHE or (
                        self._zeit_lesen(jetzt) - self._zeit_lesen(zuletzt)).total_seconds() < NACHHOLEN_ABSTAND:
                    continue
            ergebnis.append({"unterhaltung": z["unterhaltung"], "nachricht": z["nachricht"]})
        return ergebnis[:min(anzahl, frei)]

    def entwurf_nachholen_versuch(self, nachricht: int, jetzt: str) -> None:
        """Der Eingangslauf vermerkt vor dem Lauf einen Versuch für diese Mail (nur Zahl und Zeitpunkt, kein Verlauf, kein Stand)."""
        schluessel = f"nachholen:{self._nummer(nachricht)}"
        alt = self.db.execute("SELECT wert FROM app_einstellungen WHERE schluessel = ?", (schluessel,)).fetchone()
        wert = f"{int(alt[0].partition(';')[0]) + 1 if alt else 1};{jetzt}"
        self.db.execute("INSERT INTO app_einstellungen (schluessel, wert, geaendert) VALUES (?, ?, ?)"
                        " ON CONFLICT (schluessel) DO UPDATE SET wert = excluded.wert, geaendert = excluded.geaendert", (schluessel, wert, jetzt))

    def entwurf_von_claude_da(self, nachricht: int, seit: str = "") -> bool:
        """Liegt zu dieser Mail ein Entwurf von Claude (gleich in welchem Zustand), angelegt ab `seit` (Zeitpunkt, leer = jeder)?"""
        return bool(self.db.execute("SELECT 1 FROM entwuerfe WHERE nachricht_id = ? AND herkunft = 'claude' AND zeit >= ?", (self._nummer(nachricht), seit)).fetchone())

    def _entwurf_funde(self, db, unterhaltung_id: int, text: str) -> list[dict]:
        """Prüfung nach Regeln; bekannt ist, was bei den Beteiligten, in der Unterhaltung oder in eigenen Mails steht."""
        bekannt = [w for z in db.execute("SELECT kn.wert, kn.name FROM beteiligte b JOIN kennungen kn ON kn.id = b.kennung_id"
                                         " WHERE b.unterhaltung_id = ?", (unterhaltung_id,)) for w in z]
        bekannt += [w for z in db.execute("SELECT betreff, text FROM nachrichten WHERE unterhaltung_id = ?", (unterhaltung_id,)) for w in z]
        bekannt += [z[0] for z in db.execute("SELECT wert FROM kennungen WHERE eigen = 1")]
        bekannt += [z[0] for z in db.execute("SELECT n.text FROM nachrichten n JOIN konten k ON k.id = n.konto_id"
                                             " WHERE n.richtung = 'ausgehend' AND k.kanal = 'mail' AND n.text != ''")]
        return entwurf_pruefung.funde(text, bekannt, self.landesvorwahl)

    def _offener_entwurf(self, entwurf_id):
        z = self._eins("SELECT * FROM entwuerfe WHERE id = ?", self._nummer(entwurf_id))
        if z["zustand"] != "offen":
            raise Fehler("nicht_offen")
        return z

    def entwurf_aendern(self, entwurf_id: int, text: str, wer: str) -> dict:
        """Der Betreiber ändert einen offenen Entwurf: `geaendert`, sobald der Text abweicht; die Prüfung läuft neu."""
        if wer != "ich":
            raise Fehler("eingabe")
        text = regeln.text_lesen(text, ENTWURF_TEXT, "eingabe", pflicht=True)
        with self._schreiben() as db:
            z = self._offener_entwurf(entwurf_id)
            funde = self._entwurf_funde(db, z["unterhaltung_id"], text) if z["herkunft"] == "claude" else []
            db.execute("UPDATE entwuerfe SET text = ?, funde = ?, geaendert = ? WHERE id = ?",
                       (text, json.dumps(funde, ensure_ascii=False), int(bool(z["geaendert"]) or text != z["text"]), z["id"]))
        return self.entwurf(z["id"])

    def entwurf_verwerfen(self, entwurf_id: int, wer: str) -> dict:
        """Der Betreiber verwirft einen offenen Entwurf."""
        if wer != "ich":
            raise Fehler("eingabe")
        with self._schreiben() as db:
            z = self._offener_entwurf(entwurf_id)
            db.execute("UPDATE entwuerfe SET zustand = 'verworfen' WHERE id = ?", (z["id"],))
        return self.entwurf(z["id"])

    def entwurf_wiederherstellen(self, entwurf_id: int, wer: str) -> dict:
        """„Rückgängig“ nach dem Verwerfen (#629): derselbe Entwurf ist wieder offen, unverändert. Geht nicht
        (`zustand_geaendert`), wenn er nicht verworfen ist oder zur selben Mail und Herkunft schon ein neuer offen ist."""
        if wer != "ich":
            raise Fehler("eingabe")
        with self._schreiben() as db:
            z = self._eins("SELECT * FROM entwuerfe WHERE id = ?", self._nummer(entwurf_id))
            if z["zustand"] != "verworfen" or db.execute(
                    "SELECT 1 FROM entwuerfe WHERE nachricht_id = ? AND herkunft = ? AND zustand = 'offen'",
                    (z["nachricht_id"], z["herkunft"])).fetchone():
                raise Fehler("zustand_geaendert")
            db.execute("UPDATE entwuerfe SET zustand = 'offen' WHERE id = ?", (z["id"],))
        _LOG.info("Entwurf %s: nach dem Verwerfen wiederhergestellt", z["id"])
        return self.entwurf(z["id"])

    def entwurf_senden_vorbereiten(self, entwurf_id: int, fuer_claude: bool = False) -> dict:
        """Was der Senden-Weg (#117) für genau einen offenen, nicht veralteten Entwurf braucht: Mail, Text, `geaendert`
        und Herkunft (betreiber, oder claude mit Zeit und Belegen). Den Empfänger bestimmt allein antwort_bezug."""
        self._nicht_fuer_claude(fuer_claude)  # Senden ist allein Sache des Betreibers
        e = self.entwurf(entwurf_id)
        if e["zustand"] != "offen":
            raise Fehler("nicht_offen")
        if e["veraltet"]:
            raise Fehler("veraltet")
        herkunft = {"art": "betreiber"} if e["herkunft"] == "betreiber" else {"art": "claude", "zeit": e["zeit"], "belege": e["belege"]}
        return {"entwurf": e["id"], "nachricht": e["nachricht"], "text": e["text"], "geaendert": e["geaendert"], "herkunft": herkunft}

    def entwurf_gesendet(self, entwurf_id: int, ausgang_id: int) -> dict:
        """Nach dem Senden: Zustand `gesendet` mit dem Protokoll-Eintrag; ein zweites Mal geht nicht (`nicht_offen`)."""
        with self._schreiben() as db:
            z = self._offener_entwurf(entwurf_id)
            if self._eins("SELECT nachricht FROM ausgang WHERE id = ?", self._nummer(ausgang_id))["nachricht"] != z["nachricht_id"]:
                raise Fehler("eingabe")
            db.execute("UPDATE entwuerfe SET zustand = 'gesendet', ausgang_id = ? WHERE id = ?", (ausgang_id, z["id"]))
        return self.entwurf(z["id"])

    # ---- Anmeldung (inbox/anmeldung.py prüft, hier steht nur, was gespeichert ist) -------------------------------
    # Diese Änderungen zählen den Stand der Daten nicht weiter: Sie betreffen den Zugang, nicht die Nachrichten.

    @contextmanager
    def _still(self):
        """Eine Änderung als Ganzes, ohne den Stand weiterzuzählen."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield self.db
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        self.db.execute("COMMIT")

    def code_anlegen(self, pruefwert: str, bis: str, jetzt: str) -> None:
        with self._still() as db:
            db.execute("DELETE FROM kopplungscodes WHERE bis < ?", (jetzt,))
            db.execute("INSERT INTO kopplungscodes (pruefwert, bis) VALUES (?, ?)", (pruefwert, bis))

    def code_einloesen(self, pruefwert: str, jetzt: str) -> int | None:
        """Nummer des gültigen Codes mit diesem Prüfwert, der damit verbraucht ist; sonst None. Vergleich zeitkonstant."""
        with self._still() as db:
            db.execute("DELETE FROM kopplungscodes WHERE bis < ?", (jetzt,))
            treffer = None
            for zeile in db.execute("SELECT id, pruefwert FROM kopplungscodes").fetchall():
                if hmac.compare_digest(zeile["pruefwert"], pruefwert):
                    treffer = zeile["id"]
            if treffer is not None:
                db.execute("DELETE FROM kopplungscodes WHERE id = ?", (treffer,))
            return treffer

    def codes_offen(self, jetzt: str) -> bool:
        """Ob gerade ein Kopplungs-Code gilt."""
        return self.db.execute("SELECT 1 FROM kopplungscodes WHERE bis >= ? LIMIT 1", (jetzt,)).fetchone() is not None

    def codes_verwerfen(self) -> None:
        with self._still() as db:
            db.execute("DELETE FROM kopplungscodes")

    def aufgabe_anlegen(self, wert: str, zweck: str, weg: str, code_id: int | None, name: str | None, bis: str, jetzt: str,
                        hoechstens: int) -> bool:
        """Neue Aufgabe; abgelaufene fallen vorher weg. Hat ihr Weg mit ihrem Zweck schon `hoechstens` offene, wird sie
        nicht angelegt (False): Ausgegebene Aufgaben werden nie verdrängt."""
        with self._still() as db:
            db.execute("DELETE FROM aufgaben WHERE bis < ?", (jetzt,))
            offen = db.execute("SELECT COUNT(*) FROM aufgaben WHERE weg = ? AND zweck = ?", (weg, zweck)).fetchone()[0]
            if offen >= hoechstens:
                return False
            db.execute("INSERT INTO aufgaben (wert, zweck, weg, code_id, name, bis) VALUES (?, ?, ?, ?, ?, ?)",
                       (wert, zweck, weg, code_id, name, bis))
            return True

    def aufgabe_verbrauchen(self, wert: str) -> sqlite3.Row | None:
        """Die Aufgabe mit diesem Prüfwert; sie ist danach gelöscht, gleich was die Prüfung ergibt."""
        with self._still() as db:
            zeile = db.execute("SELECT * FROM aufgaben WHERE wert = ?", (wert,)).fetchone()
            if zeile is not None:
                db.execute("DELETE FROM aufgaben WHERE id = ?", (zeile["id"],))
            return zeile

    def passkey_anlegen(self, kennung: str, x: str, y: str, zaehler: int, name: str, sitzung: str, jetzt: str) -> bool:
        """Legt den Passkey und seine erste Sitzung an; eine schon bekannte Kennung wird nicht noch einmal angelegt."""
        with self._still() as db:
            if db.execute("SELECT 1 FROM passkeys WHERE kennung = ?", (kennung,)).fetchone():
                return False
            nummer = db.execute("INSERT INTO passkeys (kennung, x, y, zaehler, name, angelegt, zuletzt) VALUES (?, ?, ?, ?, ?, ?, ?)",
                                (kennung, x, y, zaehler, name, jetzt, jetzt)).lastrowid
            db.execute("INSERT INTO sitzungen (pruefwert, passkey_id, angelegt, zuletzt) VALUES (?, ?, ?, ?)", (sitzung, nummer, jetzt, jetzt))
            return True

    def passkey(self, kennung: str) -> sqlite3.Row | None:
        """Ein Passkey, der nicht entzogen ist."""
        return self.db.execute("SELECT * FROM passkeys WHERE kennung = ? AND entzogen IS NULL", (kennung,)).fetchone()

    def passkey_benutzt(self, nummer: int, zaehler: int, jetzt: str) -> None:
        with self._still() as db:
            db.execute("UPDATE passkeys SET zaehler = ?, zuletzt = ? WHERE id = ?", (zaehler, jetzt, nummer))

    def passkeys(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT id, name, angelegt, zuletzt, entzogen FROM passkeys ORDER BY id").fetchall()

    def passkey_entziehen(self, nummer, jetzt: str) -> None:
        """Entzieht den Passkey und beendet alle seine Sitzungen."""
        nummer = self._nummer(nummer)
        with self._still() as db:
            self._eins("SELECT 1 FROM passkeys WHERE id = ?", nummer)
            db.execute("UPDATE passkeys SET entzogen = ? WHERE id = ? AND entzogen IS NULL", (jetzt, nummer))
            db.execute("UPDATE sitzungen SET beendet = ? WHERE passkey_id = ? AND beendet IS NULL", (jetzt, nummer))

    def sitzung_anlegen(self, pruefwert: str, passkey_id: int, jetzt: str) -> None:
        with self._still() as db:
            db.execute("INSERT INTO sitzungen (pruefwert, passkey_id, angelegt, zuletzt) VALUES (?, ?, ?, ?)", (pruefwert, passkey_id, jetzt, jetzt))

    def sitzung(self, pruefwert: str) -> sqlite3.Row | None:
        """Eine laufende Sitzung eines nicht entzogenen Passkeys."""
        return self.db.execute(
            "SELECT s.* FROM sitzungen s JOIN passkeys p ON p.id = s.passkey_id"
            " WHERE s.pruefwert = ? AND s.beendet IS NULL AND p.entzogen IS NULL", (pruefwert,)).fetchone()

    def sitzung_benutzt(self, pruefwert: str, jetzt: str) -> None:
        with self._still() as db:
            db.execute("UPDATE sitzungen SET zuletzt = ? WHERE pruefwert = ?", (jetzt, pruefwert))

    def sitzung_beenden(self, pruefwert: str, jetzt: str) -> None:
        with self._still() as db:
            db.execute("UPDATE sitzungen SET beendet = ? WHERE pruefwert = ? AND beendet IS NULL", (jetzt, pruefwert))

    # ---- Mitteilungen auf dem Gerät (inbox/mitteilungen.py prüft, hier steht nur, was gespeichert ist) -----------

    def push_schluessel(self, neu: str, jetzt: str) -> str:
        """Der private VAPID-Schlüssel; gibt es noch keinen, wird `neu` abgelegt."""
        with self._still() as db:
            db.execute("INSERT OR IGNORE INTO push_schluessel (id, privat, angelegt) VALUES (1, ?, ?)", (neu, jetzt))
            return db.execute("SELECT privat FROM push_schluessel WHERE id = 1").fetchone()[0]

    def push_abo_setzen(self, passkey_id: int, endpoint: str, p256dh: str, auth: str, jetzt: str) -> bool:
        """Das Abo eines nicht entzogenen Passkeys; es ersetzt sein früheres und jedes andere mit demselben Endpunkt."""
        with self._still() as db:
            if not db.execute("SELECT 1 FROM passkeys WHERE id = ? AND entzogen IS NULL", (passkey_id,)).fetchone():
                return False
            db.execute("DELETE FROM push_abos WHERE passkey_id = ? OR endpoint = ?", (passkey_id, endpoint))
            db.execute("INSERT INTO push_abos (passkey_id, endpoint, p256dh, auth, angelegt) VALUES (?, ?, ?, ?, ?)",
                       (passkey_id, endpoint, p256dh, auth, jetzt))
            return True

    def push_abo_entfernen(self, passkey_id: int) -> None:
        with self._still() as db:
            db.execute("DELETE FROM push_abos WHERE passkey_id = ?", (passkey_id,))

    def push_abo_verwerfen(self, nummer: int) -> None:
        """Ein abgelaufenes Abo (der Push-Dienst kennt es nicht mehr)."""
        with self._still() as db:
            db.execute("DELETE FROM push_abos WHERE id = ?", (nummer,))

    def push_abos(self, passkey_id: int | None = None) -> list[sqlite3.Row]:
        """Die Abos nicht entzogener Geräte, auf Wunsch nur das eines Geräts."""
        sql = "SELECT a.* FROM push_abos a JOIN passkeys p ON p.id = a.passkey_id WHERE p.entzogen IS NULL"
        if passkey_id is None:
            return self.db.execute(sql + " ORDER BY a.id").fetchall()
        return self.db.execute(sql + " AND a.passkey_id = ? ORDER BY a.id", (passkey_id,)).fetchall()

    # ---- Fahrtenschreiber der Web-App (inbox/geraeteprotokoll.py prüft, hier steht nur, was gespeichert ist, #444) ------

    def geraeteprotokoll_ablegen(self, geraet: str, zeilen: list[dict], jetzt: str, tage: int, hoechstens: int) -> int:
        """Legt die Zeilen eines Geräts ab (schon geprüft). Vorher fallen Zeilen weg, die vor `tage` Tagen ankamen; danach die
        ältesten über `hoechstens`. Gibt zurück, wie viele neu sind (eine schon bekannte Zeile zählt nicht)."""
        grenze = (datetime.fromisoformat(jetzt.replace("Z", "+00:00")) - timedelta(days=tage)).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self._still() as db:
            db.execute("DELETE FROM geraeteprotokoll WHERE empfangen < ?", (grenze,))
            neu = sum(db.execute("INSERT OR IGNORE INTO geraeteprotokoll (geraet, s, t, art, daten, empfangen) VALUES (?, ?, ?, ?, ?, ?)",
                                 (geraet, z["s"], z["t"], z["k"], json.dumps(z["d"], sort_keys=True, separators=(",", ":")), jetzt)).rowcount
                      for z in zeilen)
            db.execute("DELETE FROM geraeteprotokoll WHERE id <= (SELECT MAX(id) FROM geraeteprotokoll) - ?", (hoechstens,))
            return neu

    def geraeteprotokoll_aufraeumen(self, jetzt: str, tage: int) -> None:
        """Wirft Zeilen weg, die vor `tage` Tagen ankamen, auch wenn kein Gerät mehr sendet (beim Start des Dienstes)."""
        grenze = (datetime.fromisoformat(jetzt.replace("Z", "+00:00")) - timedelta(days=tage)).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self._still() as db:
            db.execute("DELETE FROM geraeteprotokoll WHERE empfangen < ?", (grenze,))

    def geraeteprotokoll(self, seit_tagen: int, jetzt: str) -> list[sqlite3.Row]:
        """Die Zeilen der letzten Tage, älteste zuerst (nach Zeit auf dem Gerät)."""
        grenze = (datetime.fromisoformat(jetzt.replace("Z", "+00:00")) - timedelta(days=seit_tagen)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return self.db.execute("SELECT geraet, s, t, art, daten FROM geraeteprotokoll WHERE empfangen >= ? ORDER BY t, geraet, s",
                               (grenze,)).fetchall()

    # ---- Anmeldung der Claude-App (inbox/oauth.py prüft, hier steht nur, was gespeichert ist) ---------------------

    def programm_anlegen(self, client_id: str, name: str, redirect_uri: str, jetzt: str, grenze: str, hoechstens: int) -> bool:
        """Legt ein Programm an. Vorher fallen Programme ohne Zugang weg, die vor `grenze` angelegt sind; sind es danach
        noch `hoechstens`, wird keines angelegt (False)."""
        with self._still() as db:
            db.execute("DELETE FROM oauth_programme WHERE angelegt < ? AND client_id NOT IN"
                       " (SELECT client_id FROM konnektor_zugaenge WHERE client_id IS NOT NULL)", (grenze,))
            if db.execute("SELECT COUNT(*) FROM oauth_programme").fetchone()[0] >= hoechstens:
                return False
            db.execute("INSERT INTO oauth_programme (client_id, name, redirect_uri, angelegt) VALUES (?, ?, ?, ?)",
                       (client_id, name, redirect_uri, jetzt))
            return True

    def programm(self, client_id: str) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM oauth_programme WHERE client_id = ?", (client_id,)).fetchone()

    def oauth_code_anlegen(self, pruefwert: str, client_id: str, redirect_uri: str, challenge: str, passkey_id: int,
                           bis: str, jetzt: str) -> None:
        """Neuer Code; abgelaufene fallen dabei weg."""
        with self._still() as db:
            db.execute("DELETE FROM oauth_codes WHERE bis < ?", (jetzt,))
            db.execute("INSERT INTO oauth_codes (pruefwert, client_id, redirect_uri, code_challenge, passkey_id, bis)"
                       " VALUES (?, ?, ?, ?, ?, ?)", (pruefwert, client_id, redirect_uri, challenge, passkey_id, bis))

    def oauth_code_verbrauchen(self, pruefwert: str) -> sqlite3.Row | None:
        """Der Code mit diesem Prüfwert; er ist danach gelöscht, gleich was die Prüfung ergibt."""
        with self._still() as db:
            zeile = db.execute("SELECT * FROM oauth_codes WHERE pruefwert = ?", (pruefwert,)).fetchone()
            if zeile is not None:
                db.execute("DELETE FROM oauth_codes WHERE pruefwert = ?", (pruefwert,))
            return zeile

    def oauth_codes_verwerfen(self, client_id: str) -> None:
        """Alle offenen Codes eines Programms gelten nicht mehr (nach einem misslungenen Tausch)."""
        with self._still() as db:
            db.execute("DELETE FROM oauth_codes WHERE client_id = ?", (client_id,))

    def oauth_zugang_anlegen(self, client_id: str, bezeichnung: str, schluessel_hash: str, gilt_bis: str,
                             erneuerung_hash: str, erneuerung_bis: str, jetzt: str) -> int:
        """Neuer Zugang der Art `claude_app` mit befristetem Zugangs- und Erneuerungsschlüssel (beide nur als Prüfwert)."""
        with self._still() as db:
            nummer = db.execute(
                "INSERT INTO konnektor_zugaenge (art, bezeichnung, schluessel_hash, angelegt, gilt_bis, erneuerung_hash,"
                " erneuerung_bis, client_id) VALUES ('claude_app', ?, ?, ?, ?, ?, ?, ?)",
                (bezeichnung, schluessel_hash, jetzt, gilt_bis, erneuerung_hash, erneuerung_bis, client_id)).lastrowid
        self.meldung_anlegen("neuer_zugang", str(nummer), jetzt=jetzt)  # der Betreiber erfährt von jedem neuen Zugang (#177)
        return nummer

    # ---- Sicherheitsmeldungen (#177): nur für den Betreiber, Claude sieht sie nie ------------------------------------

    def meldung_anlegen(self, anlass: str, schluessel: str, anzahl: int = 1, jetzt: str | None = None) -> int:
        """Legt eine offene Meldung an; ist zu Anlass und Schlüssel schon eine offen, zählt sie um eins hoch (`zuletzt`
        rückt nach). Hier hängt später auch Push (#26) an."""
        if anlass not in ("fehlanmeldungen", "neuer_zugang"):
            raise Fehler("eingabe")
        jetzt = jetzt or _jetzt()
        with self._schreiben() as db:
            offen = db.execute("SELECT id FROM sicherheitsmeldungen WHERE anlass = ? AND schluessel = ? AND quittiert IS NULL",
                               (anlass, schluessel)).fetchone()
            if offen is not None:
                db.execute("UPDATE sicherheitsmeldungen SET anzahl = anzahl + 1, zuletzt = ? WHERE id = ?", (jetzt, offen["id"]))
                return offen["id"]
            return db.execute("INSERT INTO sicherheitsmeldungen (anlass, schluessel, anzahl, angelegt, zuletzt) VALUES (?, ?, ?, ?, ?)",
                              (anlass, schluessel, anzahl, jetzt, jetzt)).lastrowid

    def meldungen_offen(self, fuer_claude: bool = False) -> list[dict]:
        """Offene Meldungen, neueste zuerst; bei einem neuen Zugang mit seiner Bezeichnung."""
        self._nicht_fuer_claude(fuer_claude)
        return [dict(z) for z in self.db.execute(
            "SELECT m.id, m.anlass, m.anzahl, z.bezeichnung, m.zuletzt FROM sicherheitsmeldungen m"
            " LEFT JOIN konnektor_zugaenge z ON m.anlass = 'neuer_zugang' AND z.id = CAST(m.schluessel AS INTEGER)"
            " WHERE m.quittiert IS NULL ORDER BY m.zuletzt DESC, m.id DESC")]

    def meldung_quittieren(self, meldung_id: int, jetzt: str | None = None) -> None:
        """„Gesehen“: die Meldung ist nicht mehr offen. Schon quittiert: ohne Wirkung."""
        with self._schreiben() as db:
            nummer = self._eins("SELECT id FROM sicherheitsmeldungen WHERE id = ?", self._nummer(meldung_id))["id"]
            db.execute("UPDATE sicherheitsmeldungen SET quittiert = ? WHERE id = ? AND quittiert IS NULL", (jetzt or _jetzt(), nummer))

    def oauth_erneuern(self, alter_hash: str, client_id: str, schluessel_hash: str, gilt_bis: str, erneuerung_hash: str,
                       erneuerung_bis: str, jetzt: str, wiedervorlage_ab: str) -> bool:
        """Ersetzt Zugangs- und Erneuerungsschlüssel des Zugangs mit diesem Erneuerungsschlüssel, wenn er gilt (nicht
        widerrufen, nicht abgelaufen, vom selben Programm). Verglichen wird in konstanter Zeit mit jedem Zugang.
        Der zuletzt ersetzte Schlüssel (#110): Seit der ersten Erneuerung nicht vor `wiedervorlage_ab` und der neue
        Zugangsschlüssel noch unbenutzt, gilt er als doppelte Vorlage und bekommt neue Schlüssel; sonst wird der Zugang
        widerrufen. Beides nur für dasselbe Programm."""
        with self._still() as db:
            treffer = alt = None
            for z in db.execute("SELECT id, erneuerung_hash, vorher_hash, erneuert, erneuerung_bis, client_id"
                                " FROM konnektor_zugaenge WHERE art = 'claude_app' AND widerrufen IS NULL"
                                " AND erneuerung_hash IS NOT NULL", ()).fetchall():
                if not hmac.compare_digest(z["client_id"] or "", client_id):
                    continue
                if z["erneuerung_bis"] >= jetzt and hmac.compare_digest(z["erneuerung_hash"], alter_hash):
                    treffer = z["id"]
                if z["vorher_hash"] is not None and hmac.compare_digest(z["vorher_hash"], alter_hash):
                    alt = z
            if treffer is not None:
                db.execute("UPDATE konnektor_zugaenge SET schluessel_hash = ?, gilt_bis = ?, erneuerung_hash = ?,"
                           " erneuerung_bis = ?, vorher_hash = ?, erneuert = ? WHERE id = ?",
                           (schluessel_hash, gilt_bis, erneuerung_hash, erneuerung_bis, alter_hash, jetzt, treffer))
                return True
            if alt is None:
                return False
            if alt["erneuert"] is not None and alt["erneuert"] >= wiedervorlage_ab:  # doppelte Vorlage, Frist unverändert
                db.execute("UPDATE konnektor_zugaenge SET schluessel_hash = ?, gilt_bis = ?, erneuerung_hash = ?,"
                           " erneuerung_bis = ? WHERE id = ?", (schluessel_hash, gilt_bis, erneuerung_hash, erneuerung_bis, alt["id"]))
                return True
            db.execute("UPDATE konnektor_zugaenge SET widerrufen = ? WHERE id = ?", (jetzt, alt["id"]))  # gestohlen
            return False
