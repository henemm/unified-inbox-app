"""Der Verlauf einer Person darf nicht mit dem Quadrat ihrer Unterhaltungen wachsen (#414).

Hintergrund: Die Instanz antwortete auf `/api/vorrat` erst nach über einer Minute; der Dienst bearbeitet Anfragen nacheinander,
darum blieb auch die Seite „Termin“ hängen. Die Last kam daher, dass jede Unterhaltung den ganzen Verlauf ihrer Person neu
aufbaute (je Unterhaltung der Person eine Abfrage, bei jedem Aufruf).

Alle Daten sind erfunden.
"""
from inbox import vorrat

import beispiel

ANZAHL = 40


def _viel_schreiber(speicher) -> list[int]:
    """Eine erfundene Person mit ANZAHL getrennten Mail-Unterhaltungen; liefert deren Nummern."""
    konto = speicher.db.execute("SELECT id FROM konten WHERE kanal = 'mail' ORDER BY id LIMIT 1").fetchone()[0]
    nummern = []
    for i in range(ANZAHL):
        ergebnis = speicher.rohnachricht_aufnehmen(konto, {
            "kennung": f"<viel-{i}@test.example>", "unterhaltung": {"kennung": f"viel-{i}", "art": "direkt"},
            "zeit": f"2026-12-{1 + i % 20:02d}T08:{i:02d}:00Z", "von": {"art": "mail", "wert": "viel.schreiber@test.example", "name": "Vera Vielschreiber"},
            "an": [], "betreff": f"Frage {i}", "text": "Eine kurze Frage."})
        assert ergebnis["aufgenommen"], ergebnis
        nummern.append(ergebnis["unterhaltung"])
    return nummern


def _abfragen(speicher, tun) -> int:
    zaehler = []
    speicher.db.set_trace_callback(zaehler.append)
    try:
        tun()
    finally:
        speicher.db.set_trace_callback(None)
    return len(zaehler)


def test_verlauf_ids_je_unterhaltung_kostet_nicht_den_ganzen_verlauf_neu(monat):
    speicher, _ = monat
    nummern = _viel_schreiber(speicher)
    assert len(speicher.personenverlauf(nummern[0])["unterhaltungen"]) == ANZAHL  # sie gehören einem Verlauf
    abfragen = _abfragen(speicher, lambda: [speicher._verlauf_ids(n) for n in nummern])
    assert abfragen <= ANZAHL * 12, abfragen  # vorher: rund ANZAHL² Abfragen


def test_vorrat_mit_vielschreiber_bleibt_in_der_abfragezahl_linear(monat):
    speicher, _ = monat
    _viel_schreiber(speicher)
    abfragen = _abfragen(speicher, lambda: vorrat.schnappschuss(speicher, jetzt="2026-12-24T10:00:00Z"))
    assert abfragen < 6000, abfragen



def test_unterhaltungen_einer_person_werden_von_der_person_aus_gesucht(monat):
    """Die Unterhaltungen einer Person sucht der Speicher über ihre Kennungen (Index), nicht durch Prüfen jeder Unterhaltung
    der Instanz: Auf der Instanz kostete das je Person rund 5 ms, der Eingang fragt es für jede Person seiner Zeilen, und der
    Dienst stand über 20 Sekunden (#435). Belegt am Plan der Abfrage, weil die erfundenen Daten dafür zu klein sind."""
    from inbox import speicher as sp
    speicher, _ = monat
    nummern = _viel_schreiber(speicher)
    sql = speicher._UNTERHALTUNG + " AND u.art = 'direkt'" + sp._MIT_PERSON + sp._FUER_CLAUDE
    plan = [z[3] for z in speicher.db.execute("EXPLAIN QUERY PLAN " + sql, (1,))]
    assert "SCAN u" not in plan, plan
    assert any("kennungen_person" in schritt for schritt in plan), plan
    person = speicher.personenverlauf(nummern[0])["person"]["id"]
    assert sorted(z["id"] for z in speicher.db.execute(sql, (person,))) == sorted(nummern)

# ---- Der Vorrat hält den Dienst nicht an -----------------------------------------------------------------------------

async def test_vorrat_blockiert_keine_andere_anfrage(aiohttp_client, tmp_path, monkeypatch):
    """Ein Vorrat, der lange rechnet, darf die Seite „Termin“ und alles andere nicht warten lassen: Er rechnet auf einer
    eigenen Lesekopie der Datenbank außerhalb der Anfrage-Schleife (#414). Echte Datei, denn „:memory:“ gibt es nur einmal."""
    import asyncio
    import time
    from inbox.dienst import app_bauen
    from inbox.einstellungen import Einstellungen
    from inbox.speicher import Speicher

    speicher = Speicher(str(tmp_path / "inbox.sqlite"))
    beispiel.anlegen(speicher)
    schluessel = "geheimer-schluessel-nur-fuer-den-test-0123456789"

    def langsam(s, jetzt=None):
        time.sleep(1.0)  # wie die Instanz: rechnet lange, ohne zwischendurch abzugeben
        return {"stand": s.stand(), "format": 0}

    monkeypatch.setattr("inbox.vorrat.schnappschuss", langsam)
    dienst = await aiohttp_client(app_bauen(Einstellungen(daten=str(tmp_path / "inbox.sqlite"), schluessel=schluessel), speicher))
    kopf = {"Authorization": "Bearer " + schluessel}

    start = time.monotonic()  # gemessen ab hier: Eine blockierte Schleife verschiebt auch das Aufwachen der Wartezeit unten

    async def gesund() -> float:
        await asyncio.sleep(0.2)  # der Vorrat läuft schon
        antwort = await dienst.get("/api/gesundheit")
        assert antwort.status == 200
        return time.monotonic() - start

    vorrat_antwort, fertig = await asyncio.gather(dienst.get("/api/vorrat", headers=kopf), gesund())
    assert vorrat_antwort.status == 200
    assert fertig < 0.7, fertig  # ohne eigene Lesekopie: über eine Sekunde
