"""Wahl des Zustands vollständig zurücknehmen (#648, Teil 1 von #644): Nach „Rückgängig“ ist alles wie vor dem Tipp – Zustand, seit, bis,
Grund, wer ihn gesetzt hat und wann, samt Belegen (oder wieder die feste Regel), der Stand des Vorgangs und eine durch „erledigt“
beantwortete Frage „Erledigt?“. Hat sich der Zustand inzwischen geändert, lehnt der Dienst ab. Alle Daten sind erfunden."""
import json

import pytest

from inbox.regeln import Fehler
from test_dienst import MIT
from test_vorgang_zuordnung import welt  # noqa: F401 – welt ist eine Fixture
from test_vorgang_zustand import uhr  # noqa: F401 – uhr ist eine Fixture
from test_vorgaenge_web import dienst  # noqa: F401 – dienst ist eine Fixture


def _stand(s, v):
    """Alles, was eine Wahl ändern kann: Zeile des Zustands, Belege, Stand des Vorgangs, Fragen „Erledigt?“, Zustand wie die Seite ihn zeigt."""
    zeile = s.db.execute("SELECT * FROM vorgang_zustaende WHERE vorgang_id = ?", (v,)).fetchone()
    return {"zeile": dict(zeile) if zeile else None,
            "belege": [r[0] for r in s.db.execute("SELECT nachricht_id FROM vorgang_zustand_belege WHERE vorgang_id = ? ORDER BY 1", (v,))],
            "stand": s.vorgang(v)["stand"],
            "fragen": [dict(r) for r in s.db.execute("SELECT * FROM vorgang_erledigt_fragen WHERE vorgang_id = ? ORDER BY id", (v,))],
            "zustand": s.vorgang_zustand(v)}


def _fehler(code, aufruf, *args):
    with pytest.raises(Fehler) as f:
        aufruf(*args)
    assert f.value.code == code


def _ausgangslage(s, v, n, art, uhr):
    if art == "claude":
        s.vorgang_zustand_setzen(v, "andere", [n["angebot"]], "Svenja prüft das Angebot.", bis="2027-01-20")
    elif art == "ich":
        s.vorgang_zustand_waehlen(v, "andere", "2027-01-19")
    elif art == "erledigt":
        s.vorgang_zustand_waehlen(v, "erledigt")
    elif art == "ruht":
        s.vorgang_zustand_waehlen(v, "ruht", "2027-02-01")
    uhr["jetzt"] = "2027-01-12T13:00:00Z"                                    # die Wahl kommt später als die Ausgangslage


WAHLEN = [("du", None), ("andere", None), ("andere", "2027-01-25"), ("ruht", "2027-01-18"), ("erledigt", None), ("regel", None)]


@pytest.mark.parametrize("ausgang", ["regel", "claude", "ich", "ruht", "erledigt"])
@pytest.mark.parametrize("zustand,bis", WAHLEN)
def test_jede_wahl_laesst_sich_vollstaendig_zuruecknehmen(welt, uhr, ausgang, zustand, bis):
    s, v, n = welt
    _ausgangslage(s, v, n, ausgang, uhr)
    vorher = _stand(s, v)
    seite = s.vorgang_zustand_waehlen(v, zustand, bis)
    assert isinstance(seite["wahl"]["id"], int)                              # was die Oberfläche zum Zurücknehmen braucht
    uhr["jetzt"] = "2027-01-12T13:00:05Z"
    zurueck = s.vorgang_wahl_zurueck(seite["wahl"]["id"])
    assert _stand(s, v) == vorher
    assert zurueck["zustand"] == vorher["zustand"] and zurueck["stand"] == vorher["stand"]


def test_claudes_grund_und_belege_kommen_zurueck(welt, uhr):
    s, v, n = welt
    s.vorgang_zustand_setzen(v, "andere", [n["angebot"]], "Svenja prüft das Angebot.", bis="2027-01-20")
    w = s.vorgang_zustand_waehlen(v, "du")["wahl"]["id"]
    assert s.vorgang_zustand(v)["grund"] == ""
    z = s.vorgang_wahl_zurueck(w)["zustand"]
    assert (z["zustand"], z["wer"], z["grund"], z["belege"], z["bis"]) == ("andere", "claude", "Svenja prüft das Angebot.", [n["angebot"]], "2027-01-20")


def test_erledigt_mit_offener_frage_zuruecknehmen_oeffnet_die_frage_wieder(welt, uhr):
    s, v, n = welt
    s.vorgang_erledigt_fragen(v, [n["angebot"]], "Das Angebot ist angenommen.")
    frage = s.vorgang_erledigt_frage(v)
    seite = s.vorgang_erledigt_antwort(v, "ja")                               # „Ja“ auf die Frage ist dieselbe Wahl
    assert (seite["stand"], seite["erledigt_frage"]) == ("erledigt", None)
    seite = s.vorgang_wahl_zurueck(seite["wahl"]["id"])
    assert seite["stand"] == "offen" and seite["erledigt_frage"] == frage
    assert s.db.execute("SELECT stand, entschieden FROM vorgang_erledigt_fragen WHERE id = ?", (frage["id"],)).fetchone()[:] == ("offen", None)


def test_eine_neue_wahl_danach_sperrt_das_zuruecknehmen_der_frueheren(welt, uhr):
    s, v, n = welt
    erste = s.vorgang_zustand_waehlen(v, "andere")["wahl"]["id"]
    zweite = s.vorgang_zustand_waehlen(v, "ruht", "2027-02-01")["wahl"]["id"]
    vorher = _stand(s, v)
    _fehler("zustand_geaendert", s.vorgang_wahl_zurueck, erste)
    assert _stand(s, v) == vorher                                            # nichts überschrieben
    s.vorgang_wahl_zurueck(zweite)                                           # die neueste geht
    assert s.vorgang_zustand(v)["zustand"] == "andere"
    _fehler("zustand_geaendert", s.vorgang_wahl_zurueck, erste)              # die frühere bleibt gesperrt


def test_claude_hat_inzwischen_gesetzt_dann_wird_abgelehnt(welt, uhr):
    s, v, n = welt
    w = s.vorgang_zustand_waehlen(v, "regel")["wahl"]["id"]
    s.vorgang_zustand_setzen(v, "andere", [n["angebot"]], "Svenja prüft das Angebot.")
    vorher = _stand(s, v)
    _fehler("zustand_geaendert", s.vorgang_wahl_zurueck, w)
    assert _stand(s, v) == vorher


def test_stand_inzwischen_geaendert_dann_wird_abgelehnt(welt, uhr):
    s, v, n = welt
    w = s.vorgang_zustand_waehlen(v, "erledigt")["wahl"]["id"]
    s.db.execute("UPDATE vorgaenge SET stand = 'offen' WHERE id = ?", (v,))   # z. B. eine neue Nachricht holt den Vorgang zurück
    _fehler("zustand_geaendert", s.vorgang_wahl_zurueck, w)


def test_nach_dem_zusammenlegen_wird_abgelehnt_und_nichts_geschrieben(welt, uhr):
    s, v, n = welt
    ziel = s.vorgang_anlegen("Nordlicht Zeitplan", [n["zweite"]], anlass="Zeitplan")["id"]
    s.vorgang_zustand_waehlen(ziel, "du")
    w = s.vorgang_zustand_waehlen(v, "andere")["wahl"]["id"]
    s.vorgaenge_zusammenlegen(ziel, v)
    zeilen = [dict(r) for r in s.db.execute("SELECT * FROM vorgang_zustaende ORDER BY vorgang_id")]
    _fehler("zustand_geaendert", s.vorgang_wahl_zurueck, w)
    assert [dict(r) for r in s.db.execute("SELECT * FROM vorgang_zustaende ORDER BY vorgang_id")] == zeilen
    assert s.db.execute("SELECT zurueck_am FROM vorgang_zustand_wahlen WHERE id = ?", (w,)).fetchone()[0] == ""


def test_zweites_zuruecknehmen_und_unbekannte_wahl(welt, uhr):
    s, v, n = welt
    w = s.vorgang_zustand_waehlen(v, "du")["wahl"]["id"]
    s.vorgang_wahl_zurueck(w)
    _fehler("unbekannt", s.vorgang_wahl_zurueck, w)
    _fehler("unbekannt", s.vorgang_wahl_zurueck, 999)
    _fehler("unbekannt", s.vorgang_wahl_zurueck, "x")


def test_zuruecknehmen_steht_im_verlauf(welt, uhr):
    s, v, n = welt
    w = s.vorgang_zustand_waehlen(v, "ruht", "2027-02-01")["wahl"]["id"]
    s.vorgang_wahl_zurueck(w)
    z = s.db.execute("SELECT wer, gegenstand, gegenstand_id, art, angaben FROM verlauf ORDER BY id DESC LIMIT 1").fetchone()
    assert (z["wer"], z["gegenstand"], z["gegenstand_id"], z["art"]) == ("ich", "vorgang", v, "zustand_zurueck")
    assert json.loads(z["angaben"]) == {"wahl": w, "zustand": "ruht"}


async def test_web_wahl_zuruecknehmen(dienst):
    client, s = dienst
    from test_wissen_extrakte import _sichtbar
    n = _sichtbar(s, 4)
    v = s.vorgang_anlegen("Omas 70.", n[:2])["id"]

    async def senden(pfad, daten, status=200):
        antwort = await client.post(pfad, json=daten, headers=MIT)
        assert antwort.status == status, await antwort.text()
        return await antwort.json()

    erste = (await senden(f"/api/vorgaenge/{v}/zustand", {"zustand": "andere"}))["vorgang"]["wahl"]["id"]
    zweite = (await senden(f"/api/vorgaenge/{v}/zustand", {"zustand": "ruht", "bis": "2999-01-01"}))["vorgang"]["wahl"]["id"]
    antwort = await senden(f"/api/vorgaenge/wahlen/{erste}/zurueck", {}, 409)
    assert antwort["fehler"] == "zustand_geaendert" and antwort["meldung"]
    seite = (await senden(f"/api/vorgaenge/wahlen/{zweite}/zurueck", {}))["vorgang"]
    assert (seite["id"], seite["zustand"]["zustand"], seite["zustand"]["wer"]) == (v, "andere", "ich")
    await senden(f"/api/vorgaenge/wahlen/{zweite}/zurueck", {}, 404)
    await senden(f"/api/vorgaenge/wahlen/{zweite}/zurueck", {"extra": 1}, 400)
