"""Überblick für die Web-App (docs/specs/fast/web-app-heute.md, AC-1, AC-2). Alle Daten sind erfunden."""
import pytest

from inbox.dienst import Einstellungen, app_bauen
from test_dienst import MIT, SCHLUESSEL, lesen  # noqa: F401


@pytest.fixture
async def dienst(aiohttp_client, monat):
    speicher, _ = monat
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), speicher))


def _sichtbare(speicher, anzahl=3):
    """Nachrichten aus Unterhaltungen, die Claude sehen darf: [(Nachricht, Unterhaltung)]."""
    gefunden = []
    for u in speicher.unterhaltungen(anzahl=200)["unterhaltungen"]:
        try:
            speicher.unterhaltung(u["id"], fuer_claude=True)
        except Exception:
            continue
        gefunden += [(n, u["id"]) for n in speicher.nachrichten(u["id"])["nachrichten"][:1]]
        if len(gefunden) >= anzahl:
            return gefunden[:anzahl]
    raise AssertionError("zu wenig Nachrichten")


def _ablegen(speicher, tag="2026-12-24"):
    (a, ua), (b, ub), (c, _) = _sichtbare(speicher)
    speicher.ueberblick_setzen(tag, [
        {"text": "Lose Aussage", "belege": [a["id"]]},
        {"abschnitt": "Wesentliches seit gestern", "text": "Zwei Belege", "belege": [a["id"], b["id"]]}])
    return a, ua, b, ub


async def test_ac1_ueberblick_mit_belegen_und_unterhaltung(dienst, monat):
    speicher, _ = monat
    a, ua, b, ub = _ablegen(speicher)
    antwort = await lesen(dienst, "/api/ueberblick")
    x = antwort["ueberblick"]
    assert x["tag"] == "2026-12-24" and [ab["name"] for ab in x["abschnitte"]] == ["", "Wesentliches seit gestern"]
    assert x["abschnitte"][0]["aussagen"][0]["belege"] == [{"id": a["id"], "unterhaltung": ua, "zeit": a["zeit"]}]
    beide = [{"id": n["id"], "unterhaltung": u, "zeit": n["zeit"]} for n, u in sorted([(a, ua), (b, ub)], key=lambda p: p[0]["id"])]
    assert x["abschnitte"][1]["aussagen"][0]["belege"] == beide
    assert await lesen(dienst, "/api/ueberblick?tag=2026-12-24") == antwort
    # Konnektor unverändert: nur Nummern
    assert speicher.ueberblick("2026-12-24", fuer_claude=True)["abschnitte"][0]["aussagen"][0]["belege"] == [a["id"]]


async def test_ac1_ohne_ueberblick_und_fehler(dienst, monat):
    assert (await lesen(dienst, "/api/ueberblick"))["ueberblick"] is None
    assert (await lesen(dienst, "/api/ueberblick?tag=2020-01-01"))["ueberblick"] is None
    for pfad in ("/api/ueberblick?tag=morgen", "/api/ueberblick?x=1", "/api/ueberblick?tag=2026-12-24&tag=2026-12-25"):
        assert (await lesen(dienst, pfad, 400))["fehler"] == "eingabe"
    antwort = await dienst.get("/api/ueberblick")  # ohne Zugang
    assert antwort.status == 401
    assert (await dienst.post("/api/ueberblick", headers=MIT)).status == 404


async def test_ac1_beleg_aus_ausgenommenem_konto_steht_fuer_den_betreiber_drin(dienst, monat):
    speicher, _ = monat
    (a, ua), *_ = _sichtbare(speicher)
    speicher.ueberblick_setzen("2026-12-24", [{"text": "Nur ein Beleg", "belege": [a["id"]]}])
    konto = speicher.unterhaltung(ua)["konto"]["id"]
    speicher.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id = ?", (konto,))
    belege = (await lesen(dienst, "/api/ueberblick"))["ueberblick"]["abschnitte"][0]["aussagen"][0]["belege"]
    assert belege and belege[0]["id"] == a["id"]
    assert speicher.ueberblick("2026-12-24", fuer_claude=True)["fehlen"] == 1


async def test_ac2_ausnahmen_werden_gezaehlt(dienst, monat):
    speicher, _ = monat
    vorher = (await lesen(dienst, "/api/ueberblick"))["ausnahmen"]
    konto = next(k["id"] for k in speicher.konten() if not k["nicht_fuer_claude"])
    assert vorher["konten"] == sum(k["nicht_fuer_claude"] for k in speicher.konten())
    in_konto = speicher.db.execute("SELECT COUNT(*) FROM unterhaltungen WHERE konto_id = ?", (konto,)).fetchone()[0]
    speicher.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id = ?", (konto,))
    nachher = (await lesen(dienst, "/api/ueberblick"))["ausnahmen"]
    assert nachher["konten"] == vorher["konten"] + 1 and in_konto > 0
    unsichtbar = 0
    for (nummer,) in speicher.db.execute("SELECT id FROM unterhaltungen").fetchall():
        try:
            speicher.unterhaltung(nummer, fuer_claude=True)
        except Exception:
            unsichtbar += 1
    assert nachher["unterhaltungen"] == unsichtbar
