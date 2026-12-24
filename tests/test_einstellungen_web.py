"""Einstellungen für die Web-App, Teil 1 (Paket 4e, Issue #46): Gruppen wählen, „Nicht für Claude“ je Konto, Löschen nach
30 Tagen. Alle Daten erfunden."""
from datetime import datetime, timedelta, timezone

import pytest

import beispiel
from inbox.dienst import ANMELDUNG, app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler
from test_dienst import MIT, SCHLUESSEL
from passkey import Passkey

ADRESSE = "https://posteingang.example"


@pytest.fixture
async def dienst(aiohttp_client, monat):
    speicher, nummern = monat
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), speicher)
    return await aiohttp_client(app), speicher, nummern, app


async def schreiben(client, pfad, daten=None, status=200):
    antwort = await client.post(pfad, json=daten, headers=MIT)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


def _nachrichten(speicher, gruppe) -> int:
    return speicher.db.execute("SELECT COUNT(*) FROM nachrichten WHERE unterhaltung_id = ?", (gruppe,)).fetchone()[0]


def _in_tagen(tage: int) -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=tage)


async def test_gruppe_waehlen_und_zuruecknehmen_ueber_die_schnittstelle(dienst):
    client, speicher, nummern, _ = dienst
    offen = nummern["gruppen"]["Laufgruppe Dienstag"]
    assert next(g for g in speicher.gruppen() if g["id"] == offen)["ausgewaehlt"] is None
    antwort = await schreiben(client, f"/api/gruppen/{offen}/waehlen", {"ausgewaehlt": False})
    assert antwort["gruppe"]["ausgewaehlt"] is False and antwort["gruppe"]["abgewaehlt_am"]
    antwort = await schreiben(client, f"/api/gruppen/{offen}/waehlen", {"ausgewaehlt": True})
    assert antwort["gruppe"]["ausgewaehlt"] is True and antwort["gruppe"]["abgewaehlt_am"] is None
    for falsch in ({}, {"ausgewaehlt": "ja"}, {"ausgewaehlt": True, "x": 1}):
        await schreiben(client, f"/api/gruppen/{offen}/waehlen", falsch, status=400)
    direkt = speicher.db.execute("SELECT id FROM unterhaltungen WHERE art = 'direkt' LIMIT 1").fetchone()[0]
    await schreiben(client, f"/api/gruppen/{direkt}/waehlen", {"ausgewaehlt": True}, status=404)  # nur Gruppen lassen sich wählen


async def test_konto_nicht_fuer_claude_ueber_die_schnittstelle(dienst):
    client, speicher, nummern, _ = dienst
    konto = nummern["konten"]["mail_privat"] if "mail_privat" in nummern["konten"] else next(iter(nummern["konten"].values()))
    war = speicher.konto(konto)["nicht_fuer_claude"]
    antwort = await schreiben(client, f"/api/konten/{konto}/aendern", {"nicht_fuer_claude": not war})
    assert antwort["konto"]["nicht_fuer_claude"] is (not war) and speicher.konto(konto)["nicht_fuer_claude"] is (not war)
    await schreiben(client, f"/api/konten/{konto}/aendern", {}, status=400)
    await schreiben(client, f"/api/konten/{konto}/aendern", {"bezeichnung": "x"}, status=400)
    await schreiben(client, f"/api/konten/{konto}/aendern", {"nicht_fuer_claude": "vielleicht"}, status=400)
    await schreiben(client, "/api/konten/99999/aendern", {"nicht_fuer_claude": True}, status=404)


async def test_schreibend_nur_mit_passender_herkunft(dienst):
    client, speicher, nummern, app = dienst
    anmeldung = app[ANMELDUNG]
    aufgabe = anmeldung.aufgabe_anlegen(anmeldung.code_ausstellen()["code"], "Telefon Dachs")["aufgabe"]
    sitzung = anmeldung.anlegen(Passkey().anlegen(aufgabe, herkunft=ADRESSE, rp_id=anmeldung.rp_id))
    gruppe = nummern["gruppen"]["Laufgruppe Dienstag"]
    for pfad, daten in ((f"/api/gruppen/{gruppe}/waehlen", {"ausgewaehlt": False}),
                        (f"/api/konten/{next(iter(nummern['konten'].values()))}/aendern", {"nicht_fuer_claude": True})):
        for koepfe in ({}, {"Origin": "https://boese.example"}, {"Origin": "null"}):  # fremde Seiten ändern nichts
            antwort = await client.post(pfad, json=daten, headers=koepfe, cookies={"__Host-sitzung": sitzung})
            assert antwort.status == 401
        antwort = await client.post(pfad, json=daten, headers={"Origin": ADRESSE}, cookies={"__Host-sitzung": sitzung})
        assert antwort.status == 200
    assert next(g for g in speicher.gruppen() if g["id"] == gruppe)["ausgewaehlt"] is False


def test_abwahl_loescht_erst_nach_30_tagen_und_laesst_sich_bis_dahin_zuruecknehmen(monat):
    speicher, nummern = monat
    gruppe = nummern["gruppen"]["Familie Sommer"]
    vorher = _nachrichten(speicher, gruppe)
    assert vorher > 0
    speicher.gruppe_waehlen(gruppe, False)
    assert speicher.abgewaehlte_gruppen_loeschen(_in_tagen(29)) == 0 and _nachrichten(speicher, gruppe) == vorher
    speicher.gruppe_waehlen(gruppe, True)  # zurückgenommen: auch nach 31 Tagen bleibt alles
    assert speicher.abgewaehlte_gruppen_loeschen(_in_tagen(31)) == 0 and _nachrichten(speicher, gruppe) == vorher
    speicher.gruppe_waehlen(gruppe, False)
    assert speicher.abgewaehlte_gruppen_loeschen(_in_tagen(31)) == 1
    assert _nachrichten(speicher, gruppe) == 0
    assert speicher.abgewaehlte_gruppen_loeschen(_in_tagen(31)) == 0  # ein zweiter Lauf findet nichts


def test_loeschen_trifft_nur_abgewaehlte_gruppen_und_deren_einordnungen(monat):
    speicher, nummern = monat
    familie = nummern["gruppen"]["Familie Sommer"]
    direkt = speicher.db.execute("SELECT id FROM unterhaltungen WHERE art = 'direkt' AND anzahl > 0 LIMIT 1").fetchone()[0]
    eigene = [m[0] for m in speicher.db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id = ?", (familie,))]
    fremde = [m[0] for m in speicher.db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id = ? LIMIT 1", (direkt,))]
    speicher.einordnung_setzen("einschaetzung", {"unterhaltung": familie}, "wichtig", "Sonntag", eigene[:1])
    mit_beleg = speicher.einordnung_setzen("notiz", {"person": nummern["personen"]["Ida Sommer"]}, "", "Kocht gern", eigene[:1])
    bleibt = speicher.einordnung_setzen("notiz", {"person": nummern["personen"]["Ida Sommer"]}, "", "Mag Tee", eigene[:1] + fremde)
    direkt_anzahl = _nachrichten(speicher, direkt)
    speicher.gruppe_waehlen(familie, False)
    speicher.abgewaehlte_gruppen_loeschen(_in_tagen(31))
    assert speicher.db.execute("SELECT COUNT(*) FROM einordnungen WHERE unterhaltung_id = ?", (familie,)).fetchone()[0] == 0
    gibt = lambda e: speicher.db.execute("SELECT COUNT(*) FROM einordnungen WHERE id = ?", (e["id"],)).fetchone()[0]  # noqa: E731
    assert gibt(mit_beleg) == 0 and gibt(bleibt) == 1  # nur was sich allein auf die Gruppe stützte, geht mit
    assert _nachrichten(speicher, direkt) == direkt_anzahl  # alles andere bleibt
    assert speicher.db.execute("SELECT anzahl FROM unterhaltungen WHERE id = ?", (familie,)).fetchone()[0] == 0
    assert familie not in {u["id"] for u in speicher.unterhaltungen(anzahl=200)["unterhaltungen"]}  # leer, also nicht mehr im Eingang
    assert speicher.suche("Rouladen", fuer_claude=False)["treffer"] == []  # auch der Volltext ist leer


def test_konto_nicht_fuer_claude_setzen_pruefen_und_vermerken(monat):
    speicher, nummern = monat
    konto = next(iter(nummern["konten"].values()))
    war = speicher.konto(konto)["nicht_fuer_claude"]
    assert speicher.konto_nicht_fuer_claude(konto, not war)["nicht_fuer_claude"] is (not war)
    stand = speicher.stand()
    assert speicher.konto_nicht_fuer_claude(konto, not war)["nicht_fuer_claude"] is (not war) and speicher.stand() == stand
    for falsch in ("ja", 2, None):
        with pytest.raises(Fehler):
            speicher.konto_nicht_fuer_claude(konto, falsch)
    with pytest.raises(Fehler):
        speicher.konto_nicht_fuer_claude(konto, True, wer="claude")
    with pytest.raises(Fehler):
        speicher.konto_nicht_fuer_claude(999999, True)
