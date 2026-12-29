"""Änderungsnotizen der Web-App (#441): was bei einer neuen Version für den Betreiber neu ist, in einfacher Sprache.

Jeder Eintrag hat eine laufende Nummer (`nr`, die neueste zuerst und größte), ein Datum, je einen Satz und bis zu vier
Punkte auf Deutsch und Englisch. Die Liste wird als `/aenderungen.json` Teil der Hülle und liegt damit im Vorrat jeder
Version: Die Seite liest die Notizen der **wartenden** Version aus deren Vorrat (der alte Worker kennt sie nicht) und
zeigt alles zwischen der laufenden und der wartenden Nummer.

Ändert ein Zweig eine Datei der Hülle, muss er oben einen neuen Eintrag mit größerer Nummer als auf dem Hauptstand
schreiben (`huelle_ohne_eintrag`, geprüft in `tests/test_aenderungen.py`); es gibt keinen festen Prüfwert, den parallele
Zweige gegenseitig ungültig machen (#541). Rein Technisches bekommt einen Eintrag mit
`"intern": True` („Kleine Verbesserungen im Hintergrund.“); er steht nur allein, nie neben echten Neuerungen."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
# Dateien, die die Hülle der Web-App ausmachen: der ganze Ordner `oberflaeche` und `seiten.py` (Manifest, Dateiliste).
HUELLE_PFADE = ("inbox/oberflaeche/", "inbox/seiten.py")
DATEI = "inbox/aenderungen.py"

EINTRAEGE = (
    {"nr": 40, "datum": "2026-12-29",
     "de": {"satz": "An „Inbox“ in der Leiste steht jetzt, in wie vielen Unterhaltungen etwas Neues auf dich wartet.",
            "punkte": ["Die Zahl sinkt, sobald du eine Unterhaltung geöffnet hast.",
                       "Sie zählt alle Unterhaltungen mit grünem Punkt, auch die, die in der Liste noch nicht zu sehen sind."]},
     "en": {"satz": "“Inbox” in the bar now shows in how many conversations something new is waiting for you.",
            "punkte": ["The number goes down as soon as you open a conversation.",
                       "It counts every conversation with a green dot, including those not yet visible in the list."]}},
    {"nr": 39, "datum": "2026-12-29",
     "de": {"satz": "„Ruhen lassen bis …“ verschiebt nichts mehr.",
            "punkte": ["Das Datumsfeld erscheint in normaler Größe unter den Knöpfen.",
                       "Gespeichert wird erst mit „Ruhen lassen“; „Abbrechen“ schließt die Wahl."]},
     "en": {"satz": "“Rest until …” no longer squashes anything.",
            "punkte": ["The date field appears at its normal size below the buttons.",
                       "Nothing is saved until you tap “Let it rest”; “Cancel” closes the choice."]}},
    {"nr": 38, "datum": "2026-12-29",
     "de": {"satz": "Was du Claude über jemanden sagst, steht einmal und als deine Aussage.",
            "punkte": ["Sagst du in einem Hinweis, woher du jemanden kennst, steht das nur noch unter „Woher du sie kennst“, nicht noch einmal in der Akte.",
                       "Darunter steht „von dir · Hinweis vom …“ statt „Claude“, auch bei schon eingearbeiteten Hinweisen."]},
     "en": {"satz": "What you tell Claude about someone appears once, as your statement.",
            "punkte": ["If a note says how you know someone, it now appears only under “How you know them”, not again in the file.",
                       "Below it you see “by you · note from …” instead of “Claude”, also for notes already worked in."]}},
    {"nr": 37, "datum": "2026-12-29",
     "de": {"satz": "Auf der Seite einer Person ist es aufgeräumt: „N Belege“ statt einer langen Link-Reihe.",
            "punkte": ["Unter jedem Eintrag von Claude steht nur noch „Claude · Zeit · N Belege ⋯“; „N Belege“ öffnet die Belege.",
                       "Ändern, „Stimmt nicht“ und frühere Fassungen liegen hinter ⋯; der Menüpunkt sagt, was danach passiert.",
                       "Nach „Stimmt nicht“ erscheint kurz „Rückgängig“, das alles wieder herstellt."]},
     "en": {"satz": "A person's page is tidier: “N sources” instead of a long row of links.",
            "punkte": ["Under every entry from Claude there is only “Claude · time · N sources ⋯”; “N sources” opens them.",
                       "Edit, “Not right” and earlier versions sit behind ⋯; the menu item says what happens next.",
                       "After “Not right” a short “Undo” brings everything back."]}},
    {"nr": 36, "datum": "2026-12-29",
     "de": {"satz": "Beim Zusammenführen sagt der Knopf, warum er gesperrt ist.",
            "punkte": ["Ist von einem der beiden Kontakte keine Adresse angehakt, steht am Knopf „Zusammenführen“ statt einer Zahl.",
                       "Darüber steht, von welcher Adresse nichts angehakt ist und was du tun kannst."]},
     "en": {"satz": "When you combine two contacts, the button says why it is locked.",
            "punkte": ["If no address of one of the two contacts is ticked, the button no longer shows a number.",
                       "Above it a note names the address with nothing ticked and what you can do."]}},
    {"nr": 35, "datum": "2026-12-29",
     "de": {"satz": "Vor dem Senden siehst du die ganze Mail.",
            "punkte": ["„Senden …“ öffnet ein Fenster mit Absender, Empfänger, Betreff und Text, genau so, wie die Mail hinausgeht.",
                       "„Abbrechen“ ist vorgewählt; gesendet wird erst mit „Jetzt senden“."]},
     "en": {"satz": "Before sending, you see the whole mail.",
            "punkte": ["“Send …” opens a window with sender, recipient, subject and text, exactly as the mail goes out.",
                       "“Cancel” is preselected; nothing is sent until you tap “Send now”."]}},
    {"nr": 34, "datum": "2026-12-29",
     "de": {"satz": "Kopf und Karten sitzen am Handy gerade.",
            "punkte": ["In jeder Karte stehen Dienst-Zeichen, Name und Datum auf einer Linie, auch wenn der Name antippbar ist.",
                       "Auf Unterseiten sitzt der Einstellungs-Knopf auf der Höhe von „‹ Inbox“."]},
     "en": {"satz": "Header and cards line up on the phone.",
            "punkte": ["In every card the service icon, name and date sit on one line, even when the name is tappable.",
                       "On sub-pages the settings button sits level with “‹ Inbox”."]}},
    {"nr": 33, "datum": "2026-12-29",
     "de": {"satz": "Du kannst einen Vorgang trennen: „Ab hier gehört nichts mehr dazu“.",
            "punkte": ["Tippe auf eine Nachricht, die zu einem Vorgang gehört, auch in der Unterhaltung: Neben „Gehört nicht dazu“ steht jetzt „Ab hier gehört nichts mehr dazu“.",
                       "Diese Nachricht und alles, was danach im selben Chat kommt, gehören dann nicht mehr zum Vorgang.",
                       "Danach steht kurz eine Linie mit „Rückgängig“ an der Stelle, die von selbst verschwindet."]},
     "en": {"satz": "You can split a case: “Nothing from here on belongs”.",
            "punkte": ["Tap a message that belongs to a case, in the conversation too: next to “Doesn't belong here” there is now “Nothing from here on belongs”.",
                       "That message and everything after it in the same chat then no longer belong to the case.",
                       "A line with “Undo” then shows briefly at that spot and disappears by itself."]}},
    {"nr": 32, "datum": "2026-12-29",
     "de": {"satz": "An der Person trennst du jede Adresse einzeln ab.",
            "punkte": ["„Abtrennen“ steht an jeder Adresse, auch an einer, die mit einer Zusammenführung kam; die Adresse wird wieder ein eigener Kontakt.",
                       "Unten erscheint kurz „… ist wieder ein eigener Kontakt“ mit „Rückgängig“."]},
     "en": {"satz": "On a person's page you detach each address on its own.",
            "punkte": ["“Detach” is shown at every address, including one that was combined from two contacts; the address becomes a separate contact again.",
                       "A short “… is a separate contact again” line with “Undo” appears at the bottom."]}},
    {"nr": 31, "datum": "2026-12-29",
     "de": {"satz": "Der Kopf der Inbox ist aufgeräumt.",
            "punkte": ["Titel, Filter-Knopf und Einstellungs-Knopf stehen am Handy auf einer Linie und sehen gleich aus.",
                       "Die Umschaltung „Neueste zuerst / Nach Dringlichkeit“ liegt hinter dem Filter-Knopf; die Liste beginnt weiter oben."]},
     "en": {"satz": "The inbox header is tidied up.",
            "punkte": ["On the phone, the title, the filter button and the settings button sit on one line and look alike.",
                       "The “Newest first / By urgency” switch now sits behind the filter button; the list starts higher up."]}},
    {"nr": 30, "datum": "2026-12-29",
     "de": {"satz": "Der Eintrag fragt, ob zwei Personen dieselbe sind.",
            "punkte": ["Steht jemand als zwei Personen da (etwa mit Mail-Adresse und WhatsApp-Nummer), fragt der geöffnete Eintrag „Dieselbe Person?“.",
                       "Mit „Ja“ steht die Person danach in einer Zeile."]},
     "en": {"satz": "An entry now asks whether two people are the same.",
            "punkte": ["If someone appears as two people (say, with an email address and a WhatsApp number), the open entry asks “Same person?”.",
                       "With “Yes” the person then appears in a single row."]}},
    {"nr": 29, "datum": "2026-12-29",
     "de": {"satz": "Der grüne Punkt in der Inbox verschwindet, sobald du die Unterhaltung geöffnet hast.",
            "punkte": ["Er zeigt, dass seit deinem letzten Blick etwas Neues eingegangen ist.",
                       "Das merkt sich nur die Inbox; an E-Mail, WhatsApp und den anderen Quellen wird nichts als gelesen markiert."]},
     "en": {"satz": "The green dot in the inbox disappears once you have opened the conversation.",
            "punkte": ["It shows that something new arrived since you last looked.",
                       "Only the inbox remembers this; nothing is marked as read in email, WhatsApp or the other sources."]}},
    {"nr": 28, "datum": "2026-12-29",
     "de": {"satz": "Beim Vorschlag „Dieselbe Person?“ wählst du die Adressen einzeln.",
            "punkte": ["Jede Adresse hat ein Häkchen; Sammeladressen einer Firma wie support@ sind nicht angehakt.",
                       "Nicht angehakte Adressen bleiben ein eigener Kontakt und werden mit der Person nicht wieder vorgeschlagen."]},
     "en": {"satz": "In the “Same person?” suggestion you choose the addresses one by one.",
            "punkte": ["Each address has a tick box; shared company addresses such as support@ are not ticked.",
                       "Unticked addresses stay a separate contact and won't be suggested with that person again."]}},
    {"nr": 27, "datum": "2026-12-29",
     "de": {"satz": "Der Vorschlag „Dieselbe Person?“ liest sich ruhiger.",
            "punkte": ["Heißen beide gleich, steht der Name nur einmal da.",
                       "Jede Unterhaltung steht bei den Belegen nur einmal je Tag, und Claudes Begründung nennt keine Nachrichtennummern mehr."]},
     "en": {"satz": "The “Same person?” suggestion reads more calmly.",
            "punkte": ["If both have the same name, it appears only once.",
                       "Each conversation appears only once per day in the evidence, and Claude's reasoning no longer quotes message numbers."]}},
    {"nr": 26, "datum": "2026-12-29",
     "de": {"satz": "Bei jedem Beleg steht, was Claude daraus gelesen hat.",
            "punkte": ["Unter Absender und Zeit steht ein kurzer Satz von Claude, zum Beispiel „Sie sagt den Termin zu.“.",
                       "Im Original steht derselbe Satz als „Claude fasst zusammen: …“. Wo Claude keinen geschrieben hat, bleibt die Stelle leer."]},
     "en": {"satz": "Each source shows what Claude read from it.",
            "punkte": ["Below sender and time there is a short sentence from Claude, for example “She confirms the appointment.”.",
                       "The original shows the same sentence as “Claude summarises: …”. Where Claude wrote none, the place stays empty."]}},
    {"nr": 25, "datum": "2026-12-29",
     "de": {"satz": "„Vereinbart“ und „Offen“ sind aufgeräumt.",
            "punkte": ["Unter jedem Eintrag steht nur noch „N Belege“ und ⋯; ein Tipp auf die Belege öffnet die Nachrichten dahinter.",
                       "Ändern, „Stimmt nicht“ und frühere Fassungen findest du hinter dem ⋯."]},
     "en": {"satz": "“Agreed” and “Open” are tidied up.",
            "punkte": ["Each entry now shows just “N sources” and ⋯; tap the sources to open the messages behind it.",
                       "Edit, “Not right” and earlier versions are behind the ⋯."]}},
    {"nr": 24, "datum": "2026-12-29",
     "de": {"satz": "Du kannst die Belege eines Stands ansehen.",
            "punkte": ["„N Belege“ öffnet die Nachrichten, auf die sich der Stand stützt; „Original“ zeigt den ganzen Text.",
                       "Wo Claude einen Grund für die Zuordnung zum Vorgang genannt hat, steht er beim Original."]},
     "en": {"satz": "You can look at the evidence behind a status.",
            "punkte": ["“N sources” opens the messages the status is based on; “Original” shows the full text.",
                       "Where Claude gave a reason for linking a message to the case, it appears with the original."]}},
    {"nr": 23, "datum": "2026-12-29",
     "de": {"satz": "Die Zeitleiste im Vorgang ist jetzt ein Chat.",
            "punkte": ["Du siehst die Originalnachrichten: die der anderen links, deine rechts, mit dem Zeichen des Dienstes.",
                       "Ein Tipp auf eine Nachricht zeigt das genaue Datum und „Gehört nicht dazu“."]},
     "en": {"satz": "The timeline in a case is a chat now.",
            "punkte": ["You see the original messages: theirs on the left, yours on the right, with the service icon.",
                       "Tap a message to see the exact date and “Doesn't belong here”."]}},
    {"nr": 22, "datum": "2026-12-29",
     "de": {"satz": "Die Frage an Claude im Vorgang braucht weniger Platz.",
            "punkte": ["Sie ist jetzt eine Zeile mit Pfeilknopf direkt unter dem Stand."]},
     "en": {"satz": "Asking Claude in a matter takes less space now.",
            "punkte": ["It is a single line with an arrow button right below the status."]}},
    {"nr": 21, "datum": "2026-12-29",
     "de": {"satz": "Der Stand im Vorgang ist ruhiger geworden.",
            "punkte": ["„Stand“, „Am Zug“ und „Nächster Schritt“ stehen als grüne Überschrift über dem Text.",
                       "„Ändern“, „Stimmt nicht“ und frühere Fassungen findest du hinter den drei Punkten."]},
     "en": {"satz": "The status in a case is calmer now.",
            "punkte": ["“Status”, “Your move” and “Next step” appear as green headings above the text.",
                       "“Edit”, “Not right” and earlier versions are behind the three dots."]}},
    {"nr": 20, "datum": "2026-12-29",
     "de": {"satz": "Wen du duzt, steht mit Vornamen da.",
            "punkte": ["Titel wie „Dr.“ fallen weg; wen du siezt oder noch nie angeschrieben hast, steht mit vollem Namen da.",
                       "Gleiche Vornamen in einer Ansicht tragen den Anfangsbuchstaben des Nachnamens: „Ida S.“ und „Ida B.“.",
                       "In People bleibt der volle Name; deine eigenen Karten heißen „Du“."]},
     "en": {"satz": "People you address informally now appear by first name.",
            "punkte": ["Titles such as “Dr.” are dropped; people you address formally or have never written to keep their full name.",
                       "Equal first names in one view get the initial of the last name: “Ida S.” and “Ida B.”.",
                       "People keeps the full name; your own cards are called “You”."]}},
    {"nr": 19, "datum": "2026-12-29",
     "de": {"satz": "Die Seite „People“ lässt sich am Handy nicht mehr zur Seite schieben.",
            "punkte": ["Lange E-Mail-Adressen brechen in den Karten um, statt die Seite breiter zu machen."]},
     "en": {"satz": "The “People” page can no longer be dragged sideways on your phone.",
            "punkte": ["Long email addresses now wrap inside the cards instead of making the page wider."]}},
    {"nr": 18, "datum": "2026-12-29",
     "de": {"satz": "Die Unterhaltung zeigt das Neueste oben und oben die Karte „Stand heute“.",
            "punkte": ["Unter dem Namen steht, ob es dich braucht und zu welchem Vorgang es gehört; Erledigt und Später sind gleich da, die selteneren Handgriffe hinter ⋯.",
                       "Die Nachrichten laufen von neu nach alt, ältere zeigst du unten mit „N ältere zeigen“.",
                       "Ein Tipp auf eine Nachricht zeigt das genaue Datum; bei E-Mails steht der Betreff fett in der ersten Zeile."]},
     "en": {"satz": "A conversation now shows the newest message on top, below the “Status today” card.",
            "punkte": ["Under the name you see whether it needs you and which case it belongs to; Done and Later are right there, the rarer actions behind ⋯.",
                       "Messages run from newest to oldest; show older ones at the bottom with “Show N older”.",
                       "Tapping a message shows its exact date; for emails the subject is bold on the first line."]}},
    {"nr": 17, "datum": "2026-12-29",
     "de": {"satz": "Die Zeilen der Inbox sind aufgeräumt.",
            "punkte": ["Jede Zeile hat höchstens einen Hinweis im Titel, etwa „Braucht dich“, eine Frist oder den Vorgang.",
                       "Neues trägt einen grünen Punkt am Datum; ✦ und ⚙ zeigen, woher der Text kommt.",
                       "Der Filter steht hinter einem Knopf oben rechts; Konto und „Stimmt nicht“ siehst du erst im geöffneten Eintrag."]},
     "en": {"satz": "The inbox rows are tidier.",
            "punkte": ["Each row has at most one hint in its title, such as “Needs you”, a deadline or the case.",
                       "New items carry a green dot next to the date; ✦ and ⚙ show where the text comes from.",
                       "The filter sits behind a button at the top right; account and “Not right” appear once you open an entry."]}},
    {"nr": 16, "datum": "2026-12-28",
     "de": {"satz": "Oben in der Inbox steht jetzt „Heute dran“.",
            "punkte": ["Die Karte zeigt, was heute fällig ist: überfällige Fristen, Zusagen mit Datum heute und den nächsten Termin.",
                       "Sie ist zu jeder Uhrzeit aktuell, nicht mehr nur vom Morgen. Ohne Anlass erscheint keine Karte."]},
     "en": {"satz": "The top of the inbox now shows “Due today”.",
            "punkte": ["The card lists what is due today: overdue deadlines, promises dated today and the next appointment.",
                       "It is up to date at any time of day, not just from the morning. With nothing due, there is no card."]}},
    {"nr": 15, "datum": "2026-12-28",
     "de": {"satz": "Liste, Unterhaltung und Vorgang zeigen jede Nachricht jetzt als gleiche Karte.",
            "punkte": ["Links steht das Zeichen des Dienstes, oben Name und Zeit, darunter der Text.",
                       "In der Unterhaltung stehen eigene Nachrichten rechts in Grün, die der anderen links in Weiß."]},
     "en": {"satz": "List, conversation and case now show every message as the same card.",
            "punkte": ["The service icon is on the left, name and time on top, the text below.",
                       "In a conversation your own messages sit on the right in green, the others on the left in white."]}},
    {"nr": 14, "datum": "2026-12-28",
     "de": {"satz": "Die App nennt den Namen einer Version jetzt immer als „die Version „…““.", "punkte": []},
     "en": {"satz": "The app now always names a version as “the version “…””.", "punkte": []}},
    {"nr": 13, "datum": "2026-12-28",
     "de": {"satz": "Jeder Dienst hat jetzt sein eigenes farbiges Zeichen.",
            "punkte": ["WhatsApp, Signal, iMessage, LinkedIn und E-Mail sind an der Farbe und am Zeichen zu erkennen, in der Liste und an jeder Nachricht."]},
     "en": {"satz": "Every service now has its own coloured icon.",
            "punkte": ["WhatsApp, Signal, iMessage, LinkedIn and email are recognisable by colour and icon, in the list and on every message."]}},
    {"nr": 12, "datum": "2026-12-28",
     "de": {"satz": "Die App zeigt dir, wie sie auf den Startbildschirm kommt.",
            "punkte": ["Auf dem Handy erscheint einmal ein kurzer Hinweis mit den Schritten für iPhone und Android.",
                       "Die Anleitung steht danach unter „Setup“, Zeile „Als App installieren“."]},
     "en": {"satz": "The app now shows you how to put it on your home screen.",
            "punkte": ["On your phone, a short hint with the steps for iPhone and Android appears once.",
                       "Afterwards the steps stay under “Setup”, row “Install as an app”."]}},
    {"nr": 11, "datum": "2026-12-28", "intern": True,
     "de": {"satz": "Kleine Verbesserungen im Hintergrund.", "punkte": []},
     "en": {"satz": "Small improvements behind the scenes.", "punkte": []}},
    {"nr": 10, "datum": "2026-12-28",
     "de": {"satz": "Mitteilungen kommen jetzt bei neuen und wichtigen Nachrichten, bei Vorgängen, beim Nachfassen und vor jedem Termin.",
            "punkte": ["Unter „Setup › Mitteilungen“ hat jeder Anlass einen eigenen Schalter.",
                       "Ruhezeiten stellst du am Gerät ein, auf dem iPhone mit einem Fokus.",
                       "Mitteilungen nennen weiter keinen Namen und keinen Nachrichtentext."]},
     "en": {"satz": "Notifications now come for new and important messages, cases, follow-ups and before every meet.",
            "punkte": ["Under “Setup › Notifications” every occasion has its own switch.",
                       "Set quiet times on the device, on the iPhone with a Focus.",
                       "Notifications still never name anyone and never show message text."]}},
    {"nr": 9, "datum": "2026-12-28",
     "de": {"satz": "In der Vorgangsliste brechen lange Titel und Kennzeichen jetzt um und bleiben lesbar.", "punkte": []},
     "en": {"satz": "In the case list, long titles and labels now wrap and stay readable.", "punkte": []}},
    {"nr": 8, "datum": "2026-12-28",
     "de": {"satz": "Beim Tippen auf dem iPhone bleiben Feld und „Speichern“ über der Tastatur sichtbar.", "punkte": []},
     "en": {"satz": "When typing on the iPhone, the field and “Save” stay visible above the keyboard.", "punkte": []}},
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


def _git(*args: str, wurzel: Path) -> str | None:
    lauf = subprocess.run(["git", *args], cwd=wurzel, capture_output=True, text=True)
    return lauf.stdout if lauf.returncode == 0 else None


def _hoechste_nr(quelltext: str) -> int:
    return max((int(n) for n in re.findall(r'\{"nr": (\d+),', quelltext)), default=0)


def basis_bestimmen(wurzel: Path = WURZEL) -> str | None:
    """Der Stand, gegen den verglichen wird: `HUELLE_BASIS` (Umgebung), bei einem Merge-Stand der Hauptstand darunter
    (CI am Pull Request), in der CI sonst der Vorgänger, lokal der gemeinsame Ursprung mit `origin/main`; sonst None."""
    if os.environ.get("HUELLE_BASIS"):
        return os.environ["HUELLE_BASIS"]
    eltern = (_git("rev-list", "--parents", "-n1", "HEAD", wurzel=wurzel) or "").split()[1:]
    if len(eltern) == 2 or (eltern and os.environ.get("GITHUB_ACTIONS")):
        return eltern[0]
    stand = _git("merge-base", "origin/main", "HEAD", wurzel=wurzel)
    return stand.strip() if stand else None


def huelle_ohne_eintrag(basis: str, wurzel: Path = WURZEL) -> str | None:
    """Fehlertext, wenn die Hülle gegenüber `basis` geändert ist, aber oben kein Eintrag mit größerer Nummer steht; sonst None."""
    geaendert = _git("diff", "--name-only", basis, "HEAD", "--", *HUELLE_PFADE, wurzel=wurzel)
    if not geaendert or not geaendert.strip():
        return None
    alt = _git("show", f"{basis}:{DATEI}", wurzel=wurzel)
    neu = (wurzel / DATEI).read_text(encoding="utf-8")
    if alt is None or _hoechste_nr(neu) > _hoechste_nr(alt):
        return None
    return (f"Die Hülle hat sich gegenüber dem Hauptstand geändert ({', '.join(geaendert.split())}): oben in {DATEI} "
            f"einen neuen Eintrag schreiben (nr {_hoechste_nr(alt) + 1} oder höher, Datum, Satz auf Deutsch und Englisch).")
