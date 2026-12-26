"""Ziel einer gelernten Absender-Regel (#252, Teil von #168): Meldungen oder Rundschreiben? Messung einer festen Regel ohne
Modell an erfundenen Absendern. Nulllinie: jede Regel führt zu „Rundschreiben“ (so arbeitet #245). Ein Kandidat gilt nur als
verlässlich, wenn er bei mindestens der halben Trefferquote höchstens jeden zwanzigsten Rundschreiben-Absender fälschlich
zu Meldungen macht (Genauigkeit ab 0,95). Alle Daten erfunden; die Messung an echten Daten holt #107 nach."""
from inbox.regeln import betreff_muster

# Absender, die Meldungen schicken (Dienste, Geräte, Vorgänge), ohne Kennzeichen im Kopf, sonst würde die Einstufung sie fangen.
MELDUNGEN = {
    "heizung": ["Störung Heizkreis 2", "Störung Heizkreis 1", "Störung behoben: Heizkreis 2", "Störung Heizkreis 2"],
    "paket": ["Ihr Paket 4711 ist unterwegs", "Ihr Paket 4712 wurde zugestellt", "Ihr Paket 5120 ist unterwegs", "Ihr Paket 5120 wurde zugestellt"],
    "ticket": ["Ticket 1042 wurde aktualisiert", "Ticket 1043 wurde aktualisiert", "Ticket 1050 wurde aktualisiert"],
    "sicherung": ["Sicherung erfolgreich", "Sicherung erfolgreich", "Sicherung erfolgreich", "Sicherung unvollständig"],
    "postfach": ["Neue Nachricht in Ihrem Postfach"] * 3,
    "kamera": ["Bewegung erkannt: Eingang", "Bewegung erkannt: Garten", "Bewegung erkannt: Eingang"],
    "stunden": ["Bitte Stunden bestätigen – KW 50", "Bitte Stunden bestätigen – KW 51", "Bitte Stunden bestätigen – KW 52"],
    "wartung": ["Wartungsfenster am Samstag", "Zertifikat läuft ab", "Speicherplatz knapp", "Update verfügbar"],
    "rechnung": ["Ihre Rechnung 2026-1187", "Ihre Rechnung 2026-1204"],
}
# Absender von Rundschreiben; „wochenbrief“ und „reisen“ sind absichtlich schwer (festes Betreff-Gerüst wie bei Meldungen).
RUNDSCHREIBEN = {
    "laden": ["Wohnzimmer-Angebote im Dezember", "Winterschlussverkauf startet", "Neu: Sofas in Samt", "Gutschein zum Jahresende"],
    "verein": ["Einladung zur Jahresversammlung", "Neues aus dem Verein", "Sommerfest: Rückblick"],
    "wochenbrief": ["Der Wochenbrief Nr. 49", "Der Wochenbrief Nr. 50", "Der Wochenbrief Nr. 51"],
    "kochblog": ["10 Rezepte für Weihnachten", "5 Ideen für Reste", "Plätzchen: die besten Rezepte"],
    "reisen": ["Last Minute: Madeira ab 399 €", "Last Minute: Teneriffa ab 429 €", "Last Minute: Kreta ab 349 €"],
    "foto": ["Fotowettbewerb: Thema Winter", "Die Gewinner stehen fest", "Neue Kurse im Januar"],
    "buchhandlung": ["Neuheiten im Dezember", "Lesetipps für die Feiertage", "Lesung am 14.1.: Anmeldung offen", "Neuheiten im Januar"],
    "bank": ["Ihr Kontoauszug Dezember", "Ihr Kontoauszug November", "Ihr Kontoauszug Oktober"],
}


def nulllinie(betreffe: list[str]) -> bool:
    """Immer „Rundschreiben“: nie eine Meldung."""
    return False


def betreff_vorlage(betreffe: list[str]) -> bool:
    """Kandidat: mindestens drei Mails, und mindestens 60 % tragen ein Betreff-Muster (Ziffern als #), das beim Absender
    mehrfach vorkommt. Meldungen wiederholen ihr Gerüst, Rundschreiben wechseln ihre Themen."""
    muster = [betreff_muster(b) for b in betreffe]
    return len(muster) >= 3 and sum(muster.count(m) > 1 for m in muster) / len(muster) >= 0.6


def messen(regel) -> tuple[float, float]:
    """(Trefferquote bei Meldungen, Genauigkeit der Meldungs-Entscheidung); ohne Entscheidung für Meldungen ist die Genauigkeit 1."""
    richtig = sum(regel(b) for b in MELDUNGEN.values())
    falsch = sum(regel(b) for b in RUNDSCHREIBEN.values())
    return richtig / len(MELDUNGEN), (richtig / (richtig + falsch) if richtig + falsch else 1.0)


def test_nulllinie_trifft_nie_eine_meldung():
    assert messen(nulllinie) == (0.0, 1.0)


def test_betreff_vorlage_ist_nicht_verlaesslich_genug():
    """Der beste feste Kandidat findet 7 von 9 Meldungen, macht aber den Wochenbrief mit festem Gerüst zur Meldung
    (Genauigkeit 7 von 8 = 0,875 < 0,95). Weitere Kopf- oder Absender-Merkmale hat eine Mail ohne Kennzeichen nicht
    (die Einstufung hat sie schon geprüft), Wortlisten für Meldungsthemen würden nur an diesen Beispielen passen.
    Ergebnis: Das Ziel einer Regel bleibt „Rundschreiben“."""
    trefferquote, genauigkeit = messen(betreff_vorlage)
    assert round(trefferquote, 2) == 0.78
    assert round(genauigkeit, 3) == 0.875
    assert not (trefferquote >= 0.5 and genauigkeit >= 0.95)
    assert betreff_vorlage(RUNDSCHREIBEN["wochenbrief"]) and not betreff_vorlage(RUNDSCHREIBEN["reisen"])


def test_ziel_einer_regel_bleibt_rundschreiben(tmp_path):
    from inbox.speicher import SCHEMA
    assert "CHECK (ziel IN ('rundschreiben'))" in "\n".join(SCHEMA)
