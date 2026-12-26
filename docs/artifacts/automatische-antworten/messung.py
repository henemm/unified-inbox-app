"""Messung für das Konzept #282: Erkennen und Auswerten automatischer Antworten nur mit Regeln (Nulllinie).

Kein Teil des Dienstes. Ein Prototyp der Regeln aus docs/specs/feature/automatische-antworten.md, gemessen an erfundenen
Beispielen (Endung .example, erfundene Namen). Aufruf: `python3 docs/artifacts/automatische-antworten/messung.py`.
Schreibt eine Tabelle je Beispiel und die Summen; Ausgabe liegt daneben als messung.txt.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

# ---- Regeln (Prototyp) ------------------------------------------------------------------------------------------------

BETREFF_AUTO = re.compile(r"^\s*(automatische\s+antwort|automatic\s+reply|abwesend|abwesenheit(snotiz)?|out\s+of\s+(the\s+)?office|"
                          r"auto(matische)?[- ]?(reply|antwort|response)|urlaub|vacation|away|nicht\s+im\s+büro)\b", re.I)
BETREFF_FEHLER = re.compile(r"(undeliverable|unzustellbar|nicht\s+zustellbar|delivery\s+status\s+notification|"
                            r"mail\s+delivery\s+(failed|subsystem)|returned\s+mail|zustellung\s+fehlgeschlagen|"
                            r"delivery\s+(has\s+)?failed|failure\s+notice)", re.I)

MONATE = {"jan": 1, "januar": 1, "january": 1, "jänner": 1, "feb": 2, "februar": 2, "february": 2, "mär": 3, "märz": 3,
          "mar": 3, "march": 3, "apr": 4, "april": 4, "mai": 5, "may": 5, "jun": 6, "juni": 6, "june": 6, "jul": 7,
          "juli": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "okt": 10, "oktober": 10,
          "oct": 10, "october": 10, "nov": 11, "november": 11, "dez": 12, "dezember": 12, "dec": 12, "december": 12}
_M = "|".join(sorted(MONATE, key=len, reverse=True))
_WT = r"(?:(?:mo|di|mi|do|fr|sa|so|montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|mon|tue|wed|thu|fri|sat|sun|" \
      r"monday|tuesday|wednesday|thursday|friday|saturday|sunday)\.?,?\s+(?:(?:dem|den|the)\s+)?)?"
DATUM = re.compile(
    rf"{_WT}(?:(?P<t1>\d{{1,2}})\.\s?(?P<m1>\d{{1,2}})\.(?:\s?(?P<j1>\d{{2,4}}))?"            # 04.01.2027 / 4.1.
    rf"|(?P<t2>\d{{1,2}})\.?\s+(?P<m2>{_M})\.?(?:\s+(?P<j2>\d{{4}}))?"                      # 4. Januar 2027 / 4 Jan 2027
    rf"|(?P<m3>{_M})\.?\s+(?P<t3>\d{{1,2}})(?:st|nd|rd|th)?,?(?:\s+(?P<j3>\d{{4}}))?"         # January 4th, 2027
    rf"|(?P<j4>\d{{4}})-(?P<m4>\d{{2}})-(?P<t4>\d{{2}}))"                                     # 2027-01-04
    rf"(?![\d.]*\d)", re.I)
# Wörter vor einem Datum: „ab/wieder am/back on“ nennt den ersten Tag zurück, „bis/until“ den letzten Tag weg.
ZURUECK_AB = re.compile(r"(ab|ab\s+dem|wieder\s+(am|ab)|zurück\s+(am|ab)|wieder\s+erreichbar\s+(am|ab)|from|back\s+(on|in\s+the\s+office\s+on)|"
                        r"return(ing)?\s+(on)?|returning|available\s+(again\s+)?(on|from)|will\s+be\s+back\s+(on)?)\s*$", re.I)
WEG_BIS = re.compile(r"(bis|bis\s+(zum|einschließlich|inkl\.?)|until|till|through|thru|to|–|-)\s*$", re.I)
ABWESEND = re.compile(r"(urlaub|abwesend|nicht\s+im\s+büro|außer\s+haus|nicht\s+erreichbar|elternzeit|krank|dienstreise|"
                      r"out\s+of\s+(the\s+)?office|on\s+(annual\s+)?leave|on\s+vacation|away|parental\s+leave|limited\s+access|"
                      r"betriebsferien|geschlossen|wieder\s+(im\s+büro|im\s+haus|erreichbar|da|für\s+sie\s+da|zurück)|back\s+in\s+the\s+office|will\s+be\s+back)", re.I)
AUSGESCHIEDEN = re.compile(r"(nicht\s+mehr\s+(für|bei|im|in\s+der|in\s+unserem|tätig|beschäftigt)|hat\s+(das\s+unternehmen|uns|die\s+firma)\s+verlassen|"
                           r"ausgeschieden|no\s+longer\s+(with|works?|employed|at|part\s+of)|has\s+left\s+(the\s+company|us)|left\s+the\s+company|"
                           r"postfach\s+wird\s+nicht\s+mehr|mailbox\s+is\s+no\s+longer)", re.I)
UMZUG = re.compile(r"(neue[nr]?\s+(e-?mail-?)?adresse|adresse\s+(hat\s+sich\s+)?geändert|ab\s+sofort\s+unter|new\s+(e-?mail\s+)?address|"
                   r"has\s+changed\s+to|have\s+moved\s+to|please\s+update\s+your)", re.I)
BESTAETIGUNG = re.compile(r"(ticket|vorgangs?nummer|vorgang\s*(nr|#)|case\s*(number|id|#)|anfrage\s*(nr|nummer|#)|"
                          r"eingangsbestätigung|ihre\s+nachricht\s+(ist\s+)?(bei\s+uns\s+)?eingegangen|haben\s+ihre\s+(nachricht|anfrage|e-mail)\s+erhalten|"
                          r"we\s+(have\s+)?received\s+your|thank\s+you\s+for\s+contacting)", re.I)
TICKET = re.compile(r"(?:ticket|vorgang|case|anfrage|request)[\w\s-]{0,12}?(?:nr\.?|nummer|number|id|#)?\s*[:#]?\s*\[?#?(?P<n>[A-Z]{0,5}-?\d[\d-]{2,}\d)\]?"
                    r"|\[#(?P<n2>[A-Z]{0,5}-?\d[\d-]{2,}\d)\]", re.I)
ADRESSE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
STATUS = re.compile(r"^Status:\s*([245])\.(\d{1,3})\.(\d{1,3})", re.M | re.I)
EMPFAENGER = re.compile(r"^(?:Final|Original)-Recipient:\s*rfc822;\s*(\S+)", re.M | re.I)
SIGNATUR = re.compile(r"^(--\s*$|mit\s+freundlichen\s+grüßen|viele\s+grüße|beste\s+grüße|herzliche\s+grüße|freundliche\s+grüße|"
                      r"best\s+regards|kind\s+regards|regards|sincerely|cheers)", re.I | re.M)


def _jahr(t: int, m: int, j: str | None, bezug: date) -> date | None:
    try:
        if j:
            jj = int(j)
            return date(jj + 2000 if jj < 100 else jj, m, t)
        kandidat = date(bezug.year, m, t)
        return kandidat if kandidat >= bezug - timedelta(days=7) else date(bezug.year + 1, m, t)
    except ValueError:
        return None


def _naechster_werktag(tag: date) -> date:
    tag += timedelta(days=1)
    while tag.weekday() >= 5:
        tag += timedelta(days=1)
    return tag


def daten(text: str, bezug: date) -> list[tuple[date, str]]:
    """Alle Daten im Text mit ihrer Rolle: `ab` (erster Tag zurück), `bis` (letzter Tag weg) oder leer."""
    gefunden = []
    for m in DATUM.finditer(text):
        g = m.groupdict()
        if g["t1"]:
            tag = _jahr(int(g["t1"]), int(g["m1"]), g["j1"], bezug)
        elif g["t2"]:
            tag = _jahr(int(g["t2"]), MONATE[g["m2"].lower()], g["j2"], bezug)
        elif g["t3"]:
            tag = _jahr(int(g["t3"]), MONATE[g["m3"].lower()], g["j3"], bezug)
        else:
            tag = _jahr(int(g["t4"]), int(g["m4"]), g["j4"], bezug)
        if not tag or not bezug - timedelta(days=7) <= tag <= bezug + timedelta(days=366):
            continue
        davor = text[max(0, m.start() - 40):m.start()]
        rolle = "ab" if ZURUECK_AB.search(davor) else "bis" if WEG_BIS.search(davor) else ""
        gefunden.append((tag, rolle))
    return gefunden


def zurueck_am(text: str, bezug: date) -> date | None:
    """Erster Tag, an dem die Person wieder da ist: das späteste Datum mit Rolle; „bis X“ heißt nächster Werktag nach X.
    Ohne Datum mit Rolle, aber mit genau einem Datum nach dem Bezug: dieses als „bis“. Sonst unbekannt."""
    kandidaten = [(_naechster_werktag(t) if r == "bis" else t) for t, r in daten(text, bezug) if r]
    if kandidaten:
        return max(kandidaten)
    spaeter = [t for t, _ in daten(text, bezug) if t > bezug]
    return _naechster_werktag(spaeter[0]) if len(spaeter) == 1 else None


def ohne_signatur(text: str) -> str:
    treffer = SIGNATUR.search(text)
    return text[:treffer.start()] if treffer else text


def auswerten(kopf: dict, absender: str, betreff: str, text: str, bezug: date, eigene=()) -> dict:
    """{art, zurueck, vertretung, ticket, empfaenger, dauerhaft}. art: zustellfehler, ausgeschieden, adresse_neu,
    abwesend, bestaetigung, automatisch (sonstige) oder leer (keine automatische Antwort)."""
    k = {n.lower(): (v or "").strip().lower() for n, v in kopf.items()}
    lokal = absender.split("@")[0].lower()
    bericht = k.get("content-type", "").startswith("multipart/report")
    kopf_auto = (k.get("auto-submitted", "no") not in ("", "no") or k.get("precedence") == "auto_reply"
                 or k.get("x-autoreply") or k.get("x-autorespond") or k.get("return-path") == "<>")
    fehler = bericht or lokal in ("mailer-daemon", "postmaster") or (kopf_auto and BETREFF_FEHLER.search(betreff))
    ergebnis = {"art": "", "zurueck": None, "vertretung": "", "ticket": "", "empfaenger": "", "dauerhaft": None}
    if fehler:
        status = STATUS.search(text)
        ergebnis.update(art="zustellfehler", dauerhaft=(status.group(1) == "5") if status else True)
        if (e := EMPFAENGER.search(text)):
            ergebnis["empfaenger"] = e.group(1).strip("<>")
        return ergebnis
    if not (kopf_auto or BETREFF_AUTO.search(betreff)):
        return ergebnis  # ein Mensch hat geantwortet, auch wenn er von Urlaub schreibt
    rumpf = ohne_signatur(text)
    fremde = [a for a in dict.fromkeys(ADRESSE.findall(rumpf)) if a.lower() != absender.lower() and a.lower() not in eigene]
    if AUSGESCHIEDEN.search(rumpf):
        ergebnis.update(art="ausgeschieden", vertretung=fremde[0] if fremde else "")
    elif UMZUG.search(rumpf) and fremde:
        ergebnis.update(art="adresse_neu", vertretung=fremde[0])
    elif ABWESEND.search(rumpf) or ABWESEND.search(betreff):
        ergebnis.update(art="abwesend", zurueck=zurueck_am(rumpf, bezug), vertretung=fremde[0] if fremde else "")
    elif BESTAETIGUNG.search(rumpf) or TICKET.search(betreff):
        t = TICKET.search(betreff) or TICKET.search(rumpf)
        ergebnis.update(art="bestaetigung", ticket=(t.group("n") or t.group("n2")) if t else "")
    else:
        ergebnis["art"] = "automatisch"
    return ergebnis


# ---- Erfundene Beispiele ----------------------------------------------------------------------------------------------
# (Name, Kopf, Absender, Betreff, Text, Bezugstag, erwartet {art, zurueck, vertretung, ticket, dauerhaft})

B = date(2026, 12, 22)  # Dienstag; die Mails des Betreibers gingen an diesem Tag hinaus
AS = {"Auto-Submitted": "auto-replied"}
AG = {"Auto-Submitted": "auto-generated"}
EX = {"Auto-Submitted": "auto-generated", "X-Auto-Response-Suppress": "All"}  # wie Exchange/Microsoft 365 (zu prüfen an #107)
LEER = {}

BEISPIELE = [
    ("Anlass aus dem Issue", AS, "mira.lorenz@beispielverein.example", "Automatische Antwort: Sommerfest 2027",
     "Herzlichen Dank für Ihre Nachricht! Aktuell befinde ich mich im Urlaub. Ab dem 04.01.2027 werde ich wieder im Büro "
     "sein und mich schnellstmöglich um Ihr Anliegen kümmern. In dringenden Fällen bitte an kontakt@beispielverein.example "
     "wenden.\n\nMit freundlichen Grüßen\nMira Lorenz\nTel.: +49 40 000000-0\ninfo@beispielverein.example",
     B, {"art": "abwesend", "zurueck": date(2027, 1, 4), "vertretung": "kontakt@beispielverein.example"}),
    ("Exchange, bis einschließlich", EX, "t.berger@stadtwerke-nord.example", "Automatische Antwort: Zählerstand",
     "Ich bin bis einschließlich 03.01.2027 nicht im Büro. Ihre Nachricht wird nicht weitergeleitet. Bitte wenden Sie sich "
     "an meine Kollegin Erika Muster (erika.muster@stadtwerke-nord.example).",
     B, {"art": "abwesend", "zurueck": date(2027, 1, 4), "vertretung": "erika.muster@stadtwerke-nord.example"}),
    ("Zeitraum vom … bis …", AS, "j.hahn@kanzlei-hahn.example", "Abwesend: Vertragsentwurf",
     "Vielen Dank für Ihre E-Mail. Vom 21.12. bis 06.01. bin ich im Urlaub und habe keinen Zugriff auf meine E-Mails.",
     B, {"art": "abwesend", "zurueck": date(2027, 1, 7), "vertretung": ""}),
    ("Ausgeschriebener Monat, ohne Jahr", AS, "lea.frank@verlag-frank.example", "Abwesenheitsnotiz",
     "Guten Tag, ich bin ab dem 11. Januar wieder erreichbar. Ihre E-Mail wird nicht weitergeleitet.",
     B, {"art": "abwesend", "zurueck": date(2027, 1, 11), "vertretung": ""}),
    ("Wochentag und Datum", AS, "o.kraus@agentur-kraus.example", "Automatische Antwort: Angebot",
     "Ich bin im Urlaub und ab Montag, den 4. Januar 2027 wieder für Sie da. Dringendes bitte an "
     "team@agentur-kraus.example oder telefonisch unter 040 0000000.",
     B, {"art": "abwesend", "zurueck": date(2027, 1, 4), "vertretung": "team@agentur-kraus.example"}),
    ("Englisch, back on", AS, "sam.reed@northwind.example", "Automatic reply: Workshop dates",
     "Thank you for your email. I am out of the office and will be back on Monday, January 4th. For urgent matters "
     "please contact my colleague Alex at alex.moore@northwind.example.",
     B, {"art": "abwesend", "zurueck": date(2027, 1, 4), "vertretung": "alex.moore@northwind.example"}),
    ("Englisch, until", AS, "p.wong@harbour-lab.example", "Out of Office: Proposal",
     "I'm on annual leave until 8 January 2027 with limited access to email.",
     B, {"art": "abwesend", "zurueck": date(2027, 1, 11), "vertretung": ""}),
    ("Englisch, ISO-Datum", AS, "k.ivanova@tallbridge.example", "Out of office",
     "I am away until 2027-01-05 and will respond after my return.",
     B, {"art": "abwesend", "zurueck": date(2027, 1, 6), "vertretung": ""}),
    ("Betriebsferien einer Firma", AG, "info@tischlerei-wald.example", "Betriebsferien",
     "Liebe Kundinnen und Kunden, unsere Werkstatt ist vom 23.12.2026 bis zum 06.01.2027 geschlossen. Ab dem 07.01. sind "
     "wir wieder für Sie da.",
     B, {"art": "abwesend", "zurueck": date(2027, 1, 7), "vertretung": ""}),
    ("Ohne Datum, mit Vertretung", AS, "n.braun@schule-am-see.example", "Automatische Antwort: Elternabend",
     "Ich bin zurzeit nicht im Büro. In dringenden Fällen wenden Sie sich bitte an sekretariat@schule-am-see.example.",
     B, {"art": "abwesend", "zurueck": None, "vertretung": "sekretariat@schule-am-see.example"}),
    ("Relatives Datum („nach den Feiertagen“)", AS, "d.vogel@praxis-vogel.example", "Abwesend",
     "Ich bin über die Feiertage im Urlaub und nach Dreikönig wieder im Haus.",
     B, {"art": "abwesend", "zurueck": None, "vertretung": ""}),
    ("Elternzeit, langer Zeitraum", AS, "c.roth@ingenieure-roth.example", "Automatische Antwort: Statik",
     "Ich befinde mich bis 30.06.2027 in Elternzeit. Bitte wenden Sie sich an statik@ingenieure-roth.example.",
     B, {"art": "abwesend", "zurueck": date(2027, 7, 1), "vertretung": "statik@ingenieure-roth.example"}),
    ("Nur Subject, keine Kopfzeile (alter Server)", LEER, "h.engel@altbau-verwaltung.example", "Abwesenheitsnotiz: Ihre Anfrage",
     "Ich bin bis zum 8.1. nicht im Büro.",
     B, {"art": "abwesend", "zurueck": date(2027, 1, 11), "vertretung": ""}),
    ("Datum in der Signatur stört nicht", AS, "m.schulz@verband-sued.example", "Automatische Antwort: Tagung",
     "Ich bin ab 05.01.2027 wieder im Büro.\n\nMit freundlichen Grüßen\nM. Schulz\nAnmeldeschluss Jahrestagung: 15.02.2027\n"
     "presse@verband-sued.example",
     B, {"art": "abwesend", "zurueck": date(2027, 1, 5), "vertretung": ""}),
    ("Ausgeschieden mit Nachfolge", AS, "b.lang@moebelhaus-lang.example", "Automatische Antwort: Lieferung",
     "Frau Lang ist nicht mehr für die Möbelhaus Lang GmbH tätig. Ihre Nachricht wird nicht weitergeleitet. Bitte wenden "
     "Sie sich künftig an einkauf@moebelhaus-lang.example.",
     B, {"art": "ausgeschieden", "vertretung": "einkauf@moebelhaus-lang.example"}),
    ("Englisch, no longer with", AG, "r.diaz@solaris-energy.example", "Automatic reply: Contract",
     "Rosa Diaz is no longer with Solaris Energy. Please direct your inquiry to contracts@solaris-energy.example.",
     B, {"art": "ausgeschieden", "vertretung": "contracts@solaris-energy.example"}),
    ("Neue Adresse", AS, "eva.klein@alt-provider.example", "Automatische Antwort: Grillabend",
     "Meine E-Mail-Adresse hat sich geändert. Sie erreichen mich ab sofort unter eva.klein@neu-provider.example. Diese "
     "Adresse wird nur noch bis Ende Januar gelesen.",
     B, {"art": "adresse_neu", "vertretung": "eva.klein@neu-provider.example"}),
    ("Ticket im Betreff", AG, "support@softwarehaus-blau.example", "[#SB-48213] Ihre Anfrage ist eingegangen",
     "Vielen Dank, wir haben Ihre Anfrage erhalten und melden uns innerhalb von zwei Werktagen.",
     B, {"art": "bestaetigung", "ticket": "SB-48213"}),
    ("Vorgangsnummer im Text", AG, "kundenservice@versicherung-mitte.example", "Eingangsbestätigung",
     "Ihre Nachricht ist bei uns eingegangen. Ihre Vorgangsnummer: 2026-778812. Bitte geben Sie diese bei Rückfragen an.",
     B, {"art": "bestaetigung", "ticket": "2026-778812"}),
    ("Englisch, case number", AG, "help@cloudhost.example", "We received your request",
     "Thank you for contacting us. Your case number is 00981234. An agent will reply shortly.",
     B, {"art": "bestaetigung", "ticket": "00981234"}),
    ("Behörde ohne Nummer", AS, "poststelle@amt-musterstadt.example", "Automatische Antwort: Antrag",
     "Wir haben Ihre E-Mail erhalten. Bitte sehen Sie von Nachfragen zum Bearbeitungsstand ab.",
     B, {"art": "bestaetigung", "ticket": ""}),
    ("Zustellfehler, Adresse unbekannt", {"Content-Type": "multipart/report; report-type=delivery-status", "Return-Path": "<>"},
     "mailer-daemon@mx.buero-keller.example", "Undelivered Mail Returned to Sender",
     "This is the mail system at host mx.buero-keller.example.\n\nFinal-Recipient: rfc822; f.otto@alte-firma.example\n"
     "Action: failed\nStatus: 5.1.1\nDiagnostic-Code: smtp; 550 5.1.1 User unknown",
     B, {"art": "zustellfehler", "dauerhaft": True}),
    ("Zustellung verzögert", {"Content-Type": "multipart/report; report-type=delivery-status"},
     "postmaster@mx.buero-keller.example", "Delivery Status Notification (Delay)",
     "Final-Recipient: rfc822; g.peters@kleinbetrieb.example\nAction: delayed\nStatus: 4.4.1\nWill retry for 4 more days.",
     B, {"art": "zustellfehler", "dauerhaft": False}),
    ("Exchange-Unzustellbar ohne Bericht im Kopf", AG, "MicrosoftExchange329e71ec88ae@firma-ost.example",
     "Unzustellbar: Rechnung 12/2026", "Ihre Nachricht konnte nicht an folgende Empfänger übermittelt werden: "
     "rechnung@firma-ost.example. Das Postfach ist voll.",
     B, {"art": "zustellfehler", "dauerhaft": True}),
    ("Sonstige automatische Antwort", AS, "office@coworking-hafen.example", "Automatische Antwort: Raumbuchung",
     "Diese Adresse wird nur werktags von 9 bis 17 Uhr gelesen.",
     B, {"art": "automatisch"}),
    # Gegenproben: Menschen, die von Urlaub schreiben, sind keine automatische Antwort.
    ("Gegenprobe: Mensch nennt Urlaub", LEER, "jonas.albrecht@albrecht-holzbau.example", "Re: Dachstuhl",
     "Hallo Robin, ich bin bis 6.1. im Urlaub, schaue aber ab und zu rein. Das Angebot schicke ich dir morgen. Gruß Jonas",
     B, {"art": ""}),
    ("Gegenprobe: Mensch schreibt „Urlaub“ im Betreff ohne Kopfzeile", LEER, "ida.sommer@sommer-familie.example",
     "Re: Urlaub im Juli?", "Klingt gut, ab dem 12.7. hätten wir Zeit!",
     B, {"art": ""}),
    ("Gegenprobe: Rundschreiben „Out of office tips“", {"List-Id": "<news.example>"}, "news@produktiv-blog.example",
     "Newsletter: Out of office – 5 Tipps", "Fünf Tipps für die perfekte Abwesenheitsnotiz …",
     B, {"art": "__liste"}),  # wird vorher von der Einstufung als Rundschreiben genommen, hier nur Nachweis
]


# Nachprobe: nach dem ersten Lauf geschrieben und danach nicht mehr an die Regeln angepasst (prüft, ob die Regeln
# verallgemeinern statt nur auf die Proben oben zu passen).
NACHPROBE = [
    ("N: Rückkehr mit Doppelpunkt", AS, "s.meier@hausverwaltung-ost.example", "Automatische Antwort: Nebenkosten",
     "Ich bin derzeit nicht im Büro. Rückkehr: 07.01.2027. Ihre Nachricht wird nach meiner Rückkehr bearbeitet.",
     B, {"art": "abwesend", "zurueck": date(2027, 1, 7), "vertretung": ""}),
    ("N: zurück am, kurz", AS, "a.wolf@fotostudio-wolf.example", "Abwesend",
     "Bin zurück am 8.1. – bis dahin bitte an studio@fotostudio-wolf.example.",
     B, {"art": "abwesend", "zurueck": date(2027, 1, 8), "vertretung": "studio@fotostudio-wolf.example"}),
    ("N: Gedankenstrich-Zeitraum", AS, "l.koch@koch-architekten.example", "Automatische Antwort: Bauzeitenplan",
     "Unser Büro ist vom 24.12.–3.1. geschlossen.",
     B, {"art": "abwesend", "zurueck": date(2027, 1, 4), "vertretung": ""}),
    ("N: Kalenderwoche", AS, "t.schmitt@druckerei-schmitt.example", "Automatische Antwort: Druckdaten",
     "Ich bin im Urlaub und ab KW 2 wieder im Büro.",
     B, {"art": "abwesend", "zurueck": date(2027, 1, 11), "vertretung": ""}),
    ("N: US-Datum", AS, "j.carter@brightline.example", "Automatic reply: Invoice",
     "I am out of the office until 01/08/2027. For billing questions email billing@brightline.example.",
     B, {"art": "abwesend", "zurueck": date(2027, 1, 11), "vertretung": "billing@brightline.example"}),
    ("N: Englisch, back in the office on", AS, "m.lee@quarry-design.example", "Out of Office",
     "Happy holidays! I'll be back in the office on Jan 11 and will reply then.",
     B, {"art": "abwesend", "zurueck": date(2027, 1, 11), "vertretung": ""}),
    ("N: krank, nur Telefon als Vertretung", AS, "f.huber@steuer-huber.example", "Automatische Antwort: Belege",
     "Ich bin derzeit erkrankt. In dringenden Fällen erreichen Sie die Kanzlei unter 089 0000000.",
     B, {"art": "abwesend", "zurueck": None, "vertretung": ""}),
    ("N: Abwesenheit plus Ticketnummer", AG, "service@hausgeraete-nord.example", "Ihre Anfrage [#HN-20931]",
     "Vielen Dank, wir haben Ihre Anfrage erhalten. Zwischen den Jahren ist unser Service geschlossen; ab dem 04.01. "
     "melden wir uns.",
     B, {"art": "bestaetigung", "ticket": "HN-20931"}),
    ("N: Ausgeschieden, Englisch, ohne neue Adresse", AS, "k.novak@bluepeak.example", "Automatic reply: Follow-up",
     "Please note that Karl Novak has left the company. This mailbox is not monitored.",
     B, {"art": "ausgeschieden", "vertretung": ""}),
    ("N: Gegenprobe Mensch mit „Abwesend“ im Zitat", LEER, "jonas.albrecht@albrecht-holzbau.example", "Re: Abwesend: Termin",
     "Alles klar, dann am 12.1. um 10 Uhr bei dir.\n\n> Abwesend bis 11.1.",
     B, {"art": ""}),
]


def main() -> None:
    for titel, liste in (("Proben", BEISPIELE), ("Nachprobe", NACHPROBE)):
        print(f"== {titel} ==")
        messen(liste)
        print()


def messen(liste) -> None:
    felder = ("art", "zurueck", "vertretung", "ticket", "dauerhaft")
    zeilen, summe = [], {f: [0, 0] for f in felder}
    for name, kopf, absender, betreff, text, bezug, erwartet in liste:
        if erwartet.get("art") == "__liste":
            ist = {"art": "(Rundschreiben, nicht ausgewertet)" if "list-id" in {k.lower() for k in kopf} else "?"}
            zeilen.append((name, "ok", "Rundschreiben geht vor"))
            continue
        ist = auswerten(kopf, absender, betreff, text, bezug, eigene=("robin.keller@buero-keller.example",))
        abweichung = []
        for f in felder:
            if f in erwartet:
                summe[f][1] += 1
                if ist[f] == erwartet[f]:
                    summe[f][0] += 1
                else:
                    abweichung.append(f"{f}: erwartet {erwartet[f]!r}, Regel {ist[f]!r}")
        zeilen.append((name, "ok" if not abweichung else "ABWEICHUNG", "; ".join(abweichung) or _kurz(ist)))
    breite = max(len(z[0]) for z in zeilen)
    for name, stand, info in zeilen:
        print(f"{name:<{breite}}  {stand:<10}  {info}")
    print()
    print("Regel-Spalte (Nulllinie), Treffer je Merkmal:")
    for f, (gut, alle) in summe.items():
        print(f"  {f:<10} {gut}/{alle}")


def _kurz(ist: dict) -> str:
    teile = [ist["art"] or "keine automatische Antwort"]
    if ist["zurueck"]:
        teile.append(f"zurück ab {ist['zurueck']:%d.%m.%Y}")
    if ist["vertretung"]:
        teile.append(f"Kontakt {ist['vertretung']}")
    if ist["ticket"]:
        teile.append(f"Nummer {ist['ticket']}")
    if ist["dauerhaft"] is not None:
        teile.append("dauerhaft" if ist["dauerhaft"] else "vorübergehend")
    if ist["empfaenger"]:
        teile.append(f"an {ist['empfaenger']}")
    return " · ".join(teile)


if __name__ == "__main__":
    main()
