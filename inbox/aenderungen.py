"""Änderungsnotizen der Web-App (#441): was bei einer neuen Version für den Betreiber neu ist, in einfacher Sprache.

Jeder Eintrag hat eine laufende Nummer (`nr`, die neueste zuerst und größte), ein Datum, je einen Satz und bis zu vier
Punkte auf Deutsch und Englisch. Die Liste wird als `/aenderungen.json` Teil der Hülle und liegt damit im Vorrat jeder
Version: Die Seite liest die Notizen der **wartenden** Version aus deren Vorrat (der alte Worker kennt sie nicht) und
zeigt alles zwischen der laufenden und der wartenden Nummer.

Ändert sich eine Datei der Hülle, muss oben ein neuer Eintrag stehen und `HUELLENSTAND` neu gesetzt sein; sonst ist
`tests/test_aenderungen.py` rot. Den Wert nennt `python -m inbox.aenderungen`. Rein Technisches bekommt einen Eintrag mit
`"intern": True` („Kleine Verbesserungen im Hintergrund.“); er steht nur allein, nie neben echten Neuerungen."""
from __future__ import annotations

import json

# Prüfwert der Hülle ohne diese Liste, beim letzten Eintrag gesetzt (`python -m inbox.aenderungen`).
HUELLENSTAND = "b5cf8cbb028a"

EINTRAEGE = (
    {"nr": 8, "datum": "2026-12-28",
     "de": {"satz": "Unterhaltungen sehen jetzt aus wie im Messenger: deine Nachrichten rechts, die der anderen links.",
            "punkte": ["In Gruppen steht der Vorname mit einem Kreis mit Anfangsbuchstaben; bei zwei gleichen Vornamen kommt der erste Buchstabe des Nachnamens dazu.",
                       "An jeder Nachricht steht nur die Uhrzeit, der Tag einmal darüber: Heute, Gestern, Wochentag oder Datum.",
                       "Ein Tipp auf eine Nachricht zeigt Absender, Dienst, das volle Datum und „Original zeigen“."]},
     "en": {"satz": "Conversations now look like a messenger: your messages on the right, the others on the left.",
            "punkte": ["In groups you see the first name with a circle of initials; if two share a first name, the first letter of the last name is added.",
                       "Each message shows only the time, the day once above: Today, Yesterday, weekday or date.",
                       "Tapping a message shows sender, service, the full date and “Show original”."]}},
    {"nr": 7, "datum": "2026-12-28",
     "de": {"satz": "Setup ist jetzt eine kurze Übersicht: Jede Zeile zeigt den Stand, ein Tipp öffnet die Einzelheiten.",
            "punkte": ["Eine gestörte Quelle steht oben, in Rot und mit dem Grund.",
                       "Entschiedene Gruppen sind schmale Zeilen mit Schalter.",
                       "„Was ist neu“ hat eine eigene Seite."]},
     "en": {"satz": "Setup is now a short overview: each row shows the status, a tap opens the details.",
            "punkte": ["A disrupted source is at the top, in red and with the reason.",
                       "Groups you have decided on are slim rows with a switch.",
                       "“What's new” has its own page."]}},
    {"nr": 6, "datum": "2026-12-28",
     "de": {"satz": "Bei den Gruppen unter „Setup“ siehst du jetzt, worüber du entscheidest.",
            "punkte": ["Jede Gruppe nennt Kanal, Zahl der Personen und wann zuletzt etwas geschrieben wurde.",
                       "Gruppen ohne Namen heißen nach ihren Mitgliedern; die zuletzt aktiven stehen oben.",
                       "Ein Chat mit derselben Person unter zwei Nummern wird wie ein privater Chat eingelesen."]},
     "en": {"satz": "Under “Setup”, groups now show what you are deciding about.",
            "punkte": ["Each group names its channel, the number of people and when someone last wrote.",
                       "Groups without a name are named after their members; the most recently active come first.",
                       "A chat with the same person under two numbers is imported like a private chat."]}},
    {"nr": 5, "datum": "2026-12-28",
     "de": {"satz": "Die Karte „Neue Version“ sagt jetzt, was neu ist, und unter „Setup“ kannst du die letzten Neuerungen nachlesen.",
            "punkte": ["Unter „Setup“, Abschnitt „Was ist neu“, stehen die letzten Versionen mit Datum und Neuerungen."]},
     "en": {"satz": "The “New version” card now says what is new, and under “Setup” you can read the latest changes.",
            "punkte": ["Under “Setup”, section “What's new”, you find the latest versions with date and changes."]}},
    {"nr": 4, "datum": "2026-12-28",
     "de": {"satz": "Die Karte „Neue Version“ hat jetzt „Später“ und stört nicht, solange du etwas tippst.", "punkte": []},
     "en": {"satz": "The “New version” card now has “Later” and stays out of the way while you type.", "punkte": []}},
    {"nr": 3, "datum": "2026-12-28",
     "de": {"satz": "Die Web-App holt beim Zurückkehren von selbst frische Daten.", "punkte": []},
     "en": {"satz": "The web app fetches fresh data by itself when you come back to it.", "punkte": []}},
    {"nr": 2, "datum": "2026-12-27",
     "de": {"satz": "Am Vorgang siehst du jetzt, was vereinbart und was noch offen ist.",
            "punkte": ["Unter „Vereinbart“ stehen Beträge, Termine und Zusagen.",
                       "Unter „Offen“ steht, worauf noch jemand antworten muss."]},
     "en": {"satz": "On a case you now see what has been agreed and what is still open.",
            "punkte": ["Under “Agreed” you find amounts, dates and commitments.",
                       "Under “Open” you see what someone still has to answer."]}},
    {"nr": 1, "datum": "2026-12-27",
     "de": {"satz": "Die Inbox ist jetzt die Startseite; die Seite „Heute“ gibt es nicht mehr.", "punkte": []},
     "en": {"satz": "The Inbox is now the start page; the “Today” page is gone.", "punkte": []}},
)


def als_json() -> str:
    """Die Liste, wie die Seite sie aus dem Vorrat liest."""
    return json.dumps(list(EINTRAEGE), ensure_ascii=False)


if __name__ == "__main__":
    from . import seiten
    print(seiten.huellenstand())
