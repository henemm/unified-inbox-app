"""Ein Feld für Frage und Hinweis auf der Vorgangsseite (#681): eine Frage beantwortet der bisherige Frage-Lauf mit anklickbaren Belegen
(#425), alles andere wird ein Hinweis an Claude. Alle Daten sind erfunden."""
from test_dienst import MIT
from test_eingangslauf import zeit
from test_frage import FRAGE as BAU_FRAGE, dienst as dienst_frage, fall  # noqa: F401 – Fixtures
from test_vorgang_zuordnung import welt  # noqa: F401 – Fixture
from test_vorgang_zustand import uhr  # noqa: F401 – Fixture
from test_vorgang_hinweis import HINWEIS

# ---- Dienst: ein Feld für Frage und Hinweis ----------------------------------------------------------------------------------

async def test_eine_frage_im_feld_bekommt_die_antwort_mit_anklickbarem_beleg(dienst_frage):
    client, s, v, n, _ = dienst_frage
    antwort = await client.post(f"/api/vorgaenge/{v}/hinweis", json={"text": BAU_FRAGE}, headers=MIT)
    assert antwort.status == 200, await antwort.text()
    daten = (await antwort.json())["frage"]
    assert daten["belege"] == [n["bauleitung"]] and "Bauleitung" in daten["antwort"]
    assert [x["nachricht"] for x in daten["verweise"]] == [n["bauleitung"]]  # je Beleg die Unterhaltung, damit die Seite ihn verlinkt
    assert s.vorgang_seite(v)["claude_verlauf"] == []  # eine Frage wird kein Hinweis


async def test_ein_hinweis_im_feld_wird_ein_hinweis_und_die_knoepfe_wirken(dienst_frage):
    client, s, v, n, _ = dienst_frage
    antwort = await client.post(f"/api/vorgaenge/{v}/hinweis", json={"text": HINWEIS}, headers=MIT)
    assert antwort.status == 200, await antwort.text()
    h = (await antwort.json())["hinweis"]
    assert h["stand"] == "offen" and s.vorgang_seite(v)["claude_verlauf"][0]["id"] == h["id"]
    assert (await client.post(f"/api/vorgaenge/{v}/hinweis", json={"text": HINWEIS, "mehr": 1}, headers=MIT)).status == 400
    assert (await client.post("/api/vorgaenge/99999/hinweis", json={"text": HINWEIS}, headers=MIT)).status == 404
    name = s.vorgang(v)["name"]
    s.vorgang_hinweis_vorschlagen(h["id"], "name", name="Büroumbau Tischler")
    s.hinweis_lauf(h["id"], True, zeit(0))
    x = await (await client.post(f"/api/hinweise/{h['id']}/uebernehmen", json={}, headers=MIT)).json()
    assert x["hinweis"]["entscheidung"] == "uebernommen" and s.vorgang(v)["name"] == "Büroumbau Tischler"
    await client.post(f"/api/hinweise/{h['id']}/rueckgaengig", json={}, headers=MIT)
    assert s.vorgang(v)["name"] == name
