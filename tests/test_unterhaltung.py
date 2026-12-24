"""Die Seite „Unterhaltung“, Dienst und Speicher (docs/specs/fast/web-app-unterhaltung.md, AC-1 bis AC-5). Alle Daten sind erfunden."""
import re
from datetime import date, timedelta

import pytest

import beispiel
from inbox import texte, texte_de, texte_en
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler
from test_dienst import MIT, SCHLUESSEL


def _montag_vor(tage: int) -> str:
    tag = date.today() - timedelta(days=tage)
    return (tag - timedelta(days=tag.weekday())).isoformat()


@pytest.fixture
def heute(speicher):
    return speicher, beispiel.anlegen(speicher, _montag_vor(27))


@pytest.fixture
async def dienst(aiohttp_client, heute):
    speicher, _ = heute
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), speicher))


@pytest.fixture
def faden(heute):
    """Eine direkte Mail-Unterhaltung mit mindestens zwei Nachrichten: (Speicher, Unterhaltung, Nachrichten)."""
    speicher, _ = heute
    for u in speicher.unterhaltungen(art="direkt", kanal="mail", anzahl=100)["unterhaltungen"]:
        try:
            speicher.unterhaltung(u["id"], fuer_claude=True)
        except Fehler:
            continue  # für Claude ausgenommen: dort gäbe es keine Einschätzung
        nachrichten = speicher.nachrichten(u["id"])["nachrichten"]
        if len(nachrichten) >= 2:
            return speicher, u["id"], nachrichten
    raise AssertionError("keine passende Unterhaltung im Beispiel")


async def lesen(dienst, pfad, status=200):
    antwort = await dienst.get(pfad, headers=MIT)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


async def verwerfen(dienst, nummer, status=200):
    antwort = await dienst.post(f"/api/einordnungen/{nummer}/verwerfen", headers=MIT)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


async def test_einordnungen_der_unterhaltung_mit_beleg(dienst, faden):  # AC-1
    speicher, u, n = faden
    speicher.einordnung_setzen("einschaetzung", {"unterhaltung": u}, "wichtig", "Wartet auf eine Zusage.", [n[0]["id"]])
    speicher.einordnung_setzen("zusammenfassung", {"unterhaltung": u}, "", "Es geht um einen Termin.", [n[0]["id"], n[1]["id"]])
    speicher.einordnung_setzen("zusage", {"unterhaltung": u}, "von_mir", "Zeiten schicken", [n[0]["id"]])
    antwort = await lesen(dienst, f"/api/unterhaltungen/{u}/einordnungen")
    arten = [e["art"] for e in antwort["einordnungen"]]
    assert arten == ["einschaetzung", "zusammenfassung"]  # Zusagen gehören nicht auf diese Seite
    e = antwort["einordnungen"][0]
    assert (e["wert"], e["text"]) == ("wichtig", "Wartet auf eine Zusage.")
    assert e["belege"] == [{"id": n[0]["id"], "zeit": n[0]["zeit"]}]
    assert [b["id"] for b in antwort["einordnungen"][1]["belege"]] == [n[0]["id"], n[1]["id"]]
    await lesen(dienst, "/api/unterhaltungen/999999/einordnungen", 404)
    await lesen(dienst, f"/api/unterhaltungen/{u}/einordnungen?x=1", 400)


async def test_stimmt_nicht_nimmt_zurueck(dienst, faden):  # AC-2
    speicher, u, n = faden
    e = speicher.einordnung_setzen("einschaetzung", {"unterhaltung": u}, "wichtig", "Dringend.", [n[0]["id"]])
    stand = speicher.stand()
    assert (await verwerfen(dienst, e["id"]))["ok"] is True
    assert (await lesen(dienst, f"/api/unterhaltungen/{u}/einordnungen"))["einordnungen"] == []
    assert speicher.einordnungen(unterhaltung=u, fuer_claude=True) == []  # auch Claude liest sie nicht mehr
    assert speicher.db.execute("SELECT stand, wer FROM einordnungen WHERE id = ?", (e["id"],)).fetchone()[:] == ("verworfen", "claude")
    verlauf = speicher.db.execute("SELECT wer, art FROM verlauf WHERE gegenstand = 'einordnung' AND gegenstand_id = ? ORDER BY id DESC",
                                  (e["id"],)).fetchone()
    assert tuple(verlauf) == ("ich", "verworfen")
    assert speicher.stand() > stand
    await verwerfen(dienst, e["id"], 404)  # nur eine geltende lässt sich zurücknehmen
    # Eine neue Einschätzung von Claude gilt wieder.
    speicher.einordnung_setzen("einschaetzung", {"unterhaltung": u}, "kann_warten", "", [n[0]["id"]])
    assert len((await lesen(dienst, f"/api/unterhaltungen/{u}/einordnungen"))["einordnungen"]) == 1


def test_nur_einordnungen_von_claude_zur_unterhaltung_lassen_sich_verwerfen(faden):  # AC-3
    speicher, u, n = faden
    zusage = speicher.einordnung_setzen("zusage", {"unterhaltung": u}, "von_mir", "Zeiten schicken", [n[0]["id"]])
    with pytest.raises(Fehler) as f:
        speicher.einordnung_verwerfen(zusage["id"])
    assert f.value.code == "unbekannt"
    person = speicher.nachricht(n[0]["id"])["von"]["person"]
    if person:
        notiz = speicher.einordnung_setzen("zusammenfassung", {"person": person["id"]}, "", "Kennt sich aus.", [n[0]["id"]])
        with pytest.raises(Fehler) as f:
            speicher.einordnung_verwerfen(notiz["id"])
        assert f.value.code == "unbekannt"
    for ungueltig in (0, -1, 10 ** 12, "1", None, True):
        with pytest.raises(Fehler) as f:
            speicher.einordnung_verwerfen(ungueltig)
        assert f.value.code == "unbekannt"
    e = speicher.einordnung_setzen("einschaetzung", {"unterhaltung": u}, "wichtig", "", [n[0]["id"]])
    with pytest.raises(Fehler) as f:
        speicher.einordnung_verwerfen(e["id"], wer="claude")  # Claude nimmt nichts zurück, nur der Betreiber
    assert f.value.code == "nur_ich"
    assert speicher.einordnungen(unterhaltung=u)  # blieb unverändert


async def test_verwerfen_nur_mit_zugang_und_nur_schreibend(dienst, faden):  # AC-3
    speicher, u, n = faden
    e = speicher.einordnung_setzen("einschaetzung", {"unterhaltung": u}, "wichtig", "", [n[0]["id"]])
    assert (await dienst.post(f"/api/einordnungen/{e['id']}/verwerfen")).status == 401
    assert (await dienst.get(f"/api/einordnungen/{e['id']}/verwerfen", headers=MIT)).status >= 400
    assert (await dienst.get(f"/api/unterhaltungen/{u}/einordnungen")).status == 401
    assert speicher.einordnungen(unterhaltung=u)


async def test_ausgenommene_unterhaltung_bleibt_fuer_den_betreiber_sichtbar(dienst, faden):  # AC-1
    speicher, u, n = faden
    speicher.einordnung_setzen("einschaetzung", {"unterhaltung": u}, "wichtig", "Hallo.", [n[0]["id"]])
    speicher.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id = (SELECT konto_id FROM unterhaltungen WHERE id = ?)", (u,))
    assert len((await lesen(dienst, f"/api/unterhaltungen/{u}/einordnungen"))["einordnungen"]) == 1  # „Nicht für Claude“ gilt nur für Claude


def test_texte_der_unterhaltung_in_beiden_katalogen():  # AC-4
    def schluessel(katalog):
        return {k for k in katalog.TEXTE if k.startswith("web.unterhaltung.") or k.startswith("web.einschaetzung.")}
    de, en = schluessel(texte_de), schluessel(texte_en)
    assert de == en and "web.unterhaltung.stimmt_nicht" in de
    assert texte.text("de", "web.unterhaltung.stimmt_nicht") == "Stimmt nicht"
    assert texte.text("de", "web.unterhaltung.einschaetzung") == "Einschätzung von Claude"
    assert texte.text("de", "web.unterhaltung.original_mail") == "In der Mail-App öffnen"
    for k in de:
        assert sorted(re.findall(r"\{(\w+)\}", texte_de.TEXTE[k])) == sorted(re.findall(r"\{(\w+)\}", texte_en.TEXTE[k])), k


def test_einordnungen_zur_seite_fuer_claude_ohne_ausgenommenes(faden):  # AC-1
    speicher, u, n = faden
    speicher.einordnung_setzen("einschaetzung", {"unterhaltung": u}, "wichtig", "", [n[0]["id"]])
    assert len(speicher.einordnungen_zur_seite(u, fuer_claude=True)) == 1
    speicher.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id = (SELECT konto_id FROM unterhaltungen WHERE id = ?)", (u,))
    assert len(speicher.einordnungen_zur_seite(u)) == 1
    with pytest.raises(Fehler):
        speicher.einordnungen_zur_seite(u, fuer_claude=True)
