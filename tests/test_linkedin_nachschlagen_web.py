"""Web-Schnittstelle für LinkedIn-Abgleich und „Wer ist das?“ (Issue #84, Teil von #80).

Regeln 6, 6a, 6b (docs/offene-entscheidungen.md): Treffer sind „vermutet“, ein Tipp bestätigt; nachgeschlagen wird nur auf
Tipp des Betreibers, mit sichtbaren und änderbaren Suchwörtern. Alle Namen, Profile und Adressen sind erfunden; die
Suche ist ein Ersatz, nichts geht nach außen.
"""
import asyncio

import pytest

from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from test_dienst import MIT, SCHLUESSEL
from test_linkedin_abgleich import ERIKA, ERIKA_MAIL, ERIKA_PROFIL, MAX, MAX_PROFIL, konto_von, kontakte, li_chat, mail, person_von
from test_nachschlagen import ErsatzSuche, QUELLE_1

ADRESSE = "https://posteingang.example"


@pytest.fixture
async def dienst(aiohttp_client, speicher):
    post = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "Mail"})["id"]
    konto = speicher.konto_anlegen({"kanal": "linkedin", "kurzname": "linkedin", "bezeichnung": "LinkedIn"})["id"]
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    mail(speicher, post, ERIKA_MAIL, ERIKA, "Vertraulich: Angebot, Telefon 0171 3920055.")
    kontakte(speicher, konto, (ERIKA, ERIKA_PROFIL, "2024-05-03"), (MAX, MAX_PROFIL, "2023-01-15"))
    suche = ErsatzSuche()
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), speicher, internetsuche=suche)
    return await aiohttp_client(app), speicher, person_von(speicher, ERIKA_MAIL)["id"], suche


async def lesen(client, pfad, status=200):
    antwort = await client.get(pfad, headers=MIT)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


async def schreiben(client, pfad, daten=None, status=200):
    antwort = await client.post(pfad, json={} if daten is None else daten, headers=MIT)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


# ---- Lesen: Treffer und Nachgeschlagenes an der Person ------------------------------------------------------------------

async def test_person_zeigt_treffer_als_vermutet_und_ohne_nachgeschlagenes(dienst):
    client, _, pid, _ = dienst
    person = (await lesen(client, f"/api/personen/{pid}"))["person"]
    assert [(t["profil"], t["stand"]) for t in person["linkedin"]] == [(ERIKA_PROFIL, "vermutet")]
    assert person["nachgeschlagen"] is None and person["linkedin_suche"].startswith("https://www.linkedin.com/search/")


async def test_vorschlag_zeigt_die_suchwoerter_und_sucht_nichts(dienst):
    client, speicher, pid, suche = dienst
    vorher = speicher.db.execute("SELECT COUNT(*) FROM nachschlagen").fetchone()[0]
    antwort = await lesen(client, f"/api/personen/{pid}/nachschlagen")
    assert antwort["name"] == ERIKA and antwort["firma"] == "musterfrau-holzbau" and antwort["gesperrt"] is False
    assert suche.aufrufe == [] and speicher.db.execute("SELECT COUNT(*) FROM nachschlagen").fetchone()[0] == vorher


# ---- 6a: „Passt“ und „Falsche Person“ bei LinkedIn --------------------------------------------------------------------------

async def test_passt_ordnet_das_profil_zu(dienst):
    client, _, pid, _ = dienst
    person = (await schreiben(client, f"/api/personen/{pid}/linkedin/passt", {"profil": ERIKA_PROFIL}))["person"]
    assert [(t["profil"], t["stand"]) for t in person["linkedin"]] == [(ERIKA_PROFIL, "bestaetigt")]
    assert ("linkedin", ERIKA_PROFIL) in {(k["art"], k["wert"]) for k in person["kennungen"]}


async def test_falsche_person_gilt_dauerhaft_auch_nach_neuem_abruf(dienst):
    client, speicher, pid, _ = dienst
    person = (await schreiben(client, f"/api/personen/{pid}/linkedin/falsch", {"profil": ERIKA_PROFIL}))["person"]
    assert [(t["profil"], t["stand"]) for t in person["linkedin"]] == [(ERIKA_PROFIL, "abgelehnt")]
    kontakte(speicher, konto_von(speicher, "linkedin"), (ERIKA, ERIKA_PROFIL, "2024-05-03"))
    li_chat(speicher, konto_von(speicher, "linkedin"), ERIKA_PROFIL, ERIKA, "Neue Nachricht")
    speicher.personen_abgleichen()
    person = (await lesen(client, f"/api/personen/{pid}"))["person"]
    assert [(t["profil"], t["stand"]) for t in person["linkedin"]] == [(ERIKA_PROFIL, "abgelehnt")]
    assert [v for v in speicher.vorschlaege(person=pid) if v["grund"] == "linkedin"] == []  # kein LinkedIn-Vorschlag kommt zurück


@pytest.mark.parametrize("daten", [{}, {"profil": 5}, {"profil": ERIKA_PROFIL, "x": 1}])
async def test_linkedin_prueft_die_eingabe(dienst, daten):
    client, _, pid, _ = dienst
    for weg in ("passt", "falsch"):
        await schreiben(client, f"/api/personen/{pid}/linkedin/{weg}", daten, 400)


async def test_linkedin_unbekannte_person_und_unbekanntes_profil(dienst):
    client, _, pid, _ = dienst
    await schreiben(client, "/api/personen/99999/linkedin/passt", {"profil": ERIKA_PROFIL}, 404)
    await schreiben(client, f"/api/personen/{pid}/linkedin/passt", {"profil": "gibt-es-nicht-1"}, 404)


# ---- 6b: Nachschlagen nur auf Tipp, Suchwörter änderbar ---------------------------------------------------------------------

async def test_nachschlagen_sendet_nur_die_vom_betreiber_gegebenen_suchwoerter(dienst):
    client, speicher, pid, suche = dienst
    person = (await schreiben(client, f"/api/personen/{pid}/nachschlagen", {"name": ERIKA, "firma": "Holzbau Nord"}))["person"]
    assert suche.aufrufe and all(a == ((ERIKA, "Holzbau Nord"), {}) for a in suche.aufrufe) and len(suche.aufrufe) == 1
    gesendet = repr(suche.aufrufe)
    for geheim in ("Vertraulich", "0171", ERIKA_MAIL, str(pid) + ")"):
        assert geheim not in gesendet
    n = person["nachgeschlagen"]
    assert n["stand"] == "ungeprueft" and n["suchwoerter"] == {"name": ERIKA, "firma": "Holzbau Nord"}
    assert n["rolle"]["quelle"] == QUELLE_1 and n["am"]


async def test_nichts_wird_von_selbst_nachgeschlagen(dienst):
    client, speicher, pid, suche = dienst
    await lesen(client, f"/api/personen/{pid}")
    await lesen(client, f"/api/personen/{pid}/nachschlagen")
    await schreiben(client, f"/api/personen/{pid}/linkedin/passt", {"profil": ERIKA_PROFIL})
    speicher.personen_abgleichen()
    assert suche.aufrufe == []


@pytest.mark.parametrize("daten", [{}, {"name": ERIKA}, {"name": 5, "firma": ""}, {"name": ERIKA, "firma": "x", "q": 1}])
async def test_nachschlagen_verlangt_suchwoerter_vom_betreiber(dienst, daten):
    client, _, pid, suche = dienst
    await schreiben(client, f"/api/personen/{pid}/nachschlagen", daten, 400)
    assert suche.aufrufe == []


async def test_passt_und_falsche_person_zum_nachgeschlagenen(dienst):
    client, _, pid, suche = dienst
    await schreiben(client, f"/api/personen/{pid}/nachschlagen/passt", None, 404)  # nichts da, nichts zu bestätigen
    await schreiben(client, f"/api/personen/{pid}/nachschlagen", {"name": ERIKA, "firma": "x"})
    person = (await schreiben(client, f"/api/personen/{pid}/nachschlagen/passt"))["person"]
    assert person["nachgeschlagen"]["stand"] == "bestaetigt"
    await schreiben(client, f"/api/personen/{pid}/nachschlagen", {"name": ERIKA, "firma": "y"})
    person = (await schreiben(client, f"/api/personen/{pid}/nachschlagen/falsch"))["person"]
    assert person["nachgeschlagen"]["stand"] == "bestaetigt"  # das verworfene verschwindet, das frühere bleibt
    assert len(suche.aufrufe) == 2


async def test_fehlgeschlagene_suche_wird_gemeldet_und_verworfen(dienst):
    client, speicher, pid, suche = dienst
    from inbox.regeln import Fehler
    suche.fehler = Fehler("suche_zeit")
    antwort = await schreiben(client, f"/api/personen/{pid}/nachschlagen", {"name": ERIKA, "firma": "x"}, 400)
    assert antwort["fehler"] == "suche_zeit"
    assert [z[0] for z in speicher.db.execute("SELECT stand FROM nachschlagen")] == ["verworfen"]
    assert (await lesen(client, f"/api/personen/{pid}"))["person"]["nachgeschlagen"] is None


async def test_ergebnis_ohne_quelle_wird_abgelehnt(dienst):
    client, _, pid, suche = dienst
    suche.urls = []
    antwort = await schreiben(client, f"/api/personen/{pid}/nachschlagen", {"name": ERIKA, "firma": "x"}, 400)
    assert antwort["fehler"] == "ohne_quelle"


async def test_zweites_nachschlagen_zur_selben_person_waehrend_die_erste_laeuft(dienst):
    client, _, pid, suche = dienst
    frei = asyncio.Event()
    lauf = asyncio.get_running_loop()

    def langsam():
        asyncio.run_coroutine_threadsafe(frei.wait(), lauf).result(5)
    suche.waehrenddessen = langsam
    erste = asyncio.create_task(client.post(f"/api/personen/{pid}/nachschlagen", json={"name": ERIKA, "firma": "x"}, headers=MIT))
    for _ in range(100):
        if suche.aufrufe:
            break
        await asyncio.sleep(0.01)
    zweite = await client.post(f"/api/personen/{pid}/nachschlagen", json={"name": ERIKA, "firma": "x"}, headers=MIT)
    assert zweite.status == 400 and (await zweite.json())["fehler"] == "laeuft"
    assert (await lesen(client, "/api/gesundheit"))["ok"]  # der Dienst antwortet währenddessen
    frei.set()
    assert (await erste).status == 200 and len(suche.aufrufe) == 1


# ---- „Nicht für Claude“ und „Person vergessen“ gelten auch hier -------------------------------------------------------------

async def test_nicht_fuer_claude_sperrt_das_nachschlagen(dienst):
    client, speicher, pid, suche = dienst
    speicher.person_aendern(pid, {"nicht_fuer_claude": True})
    assert (await lesen(client, f"/api/personen/{pid}/nachschlagen"))["gesperrt"] is True
    antwort = await schreiben(client, f"/api/personen/{pid}/nachschlagen", {"name": ERIKA, "firma": "x"}, 400)
    assert antwort["fehler"] == "gesperrt" and suche.aufrufe == []
    assert speicher.db.execute("SELECT COUNT(*) FROM nachschlagen").fetchone()[0] == 0


async def test_person_vergessen_nimmt_treffer_und_nachgeschlagenes_mit(dienst):
    client, speicher, pid, _ = dienst
    await schreiben(client, f"/api/personen/{pid}/nachschlagen", {"name": ERIKA, "firma": "x"})
    await schreiben(client, f"/api/personen/{pid}/linkedin/falsch", {"profil": ERIKA_PROFIL})
    await schreiben(client, f"/api/personen/{pid}/vergessen")
    for weg in ("nachschlagen", "nachschlagen/passt", "linkedin/passt"):
        await schreiben(client, f"/api/personen/{pid}/{weg}", {"profil": ERIKA_PROFIL} if weg.startswith("linkedin") else {"name": ERIKA, "firma": "x"} if weg == "nachschlagen" else None, 404)
    assert speicher.db.execute("SELECT COUNT(*) FROM nachschlagen WHERE person_id = ?", (pid,)).fetchone()[0] == 0
    assert speicher.db.execute("SELECT COUNT(*) FROM linkedin_abgelehnt WHERE person_id = ?", (pid,)).fetchone()[0] == 0


async def test_fuer_claude_nur_lesen_nie_entscheiden_oder_anstossen(dienst):
    client, speicher, pid, suche = dienst
    from inbox import konnektor
    namen = set(konnektor.WERKZEUGE)
    assert not [n for n in namen if "nachschlag" in n or "linkedin_entsch" in n]
    with pytest.raises(Exception):
        speicher.linkedin_entscheiden(pid, ERIKA_PROFIL, True, wer="claude")
    with pytest.raises(Exception):
        speicher.nachschlagen(pid, ERIKA, "x", suche, wer="claude")
    assert suche.aufrufe == []


async def test_schreibende_adressen_brauchen_zugang(dienst):
    client, _, pid, _ = dienst
    for weg, daten in (("nachschlagen", {"name": ERIKA, "firma": "x"}), ("nachschlagen/passt", {}), ("linkedin/passt", {"profil": ERIKA_PROFIL})):
        assert (await client.post(f"/api/personen/{pid}/{weg}", json=daten)).status == 401
