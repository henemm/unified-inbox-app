"""„Eine Firma?“ über die Web-Schnittstelle (#655): Liste, „Nein“, „Firma anlegen“ und „Rückgängig“ rufen dieselben Methoden wie der
Konnektor. Alle Daten erfunden."""
import pytest

from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from test_dienst import MIT, SCHLUESSEL
from test_firma_fragen import albrecht, alt_machen, frage, nachrichten_von, ALBRECHT
from test_personen import mail, welt  # noqa: F401 – Fixture
from test_personen_web import ADRESSE


@pytest.fixture
async def client(aiohttp_client, welt):
    s, _ = welt
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), s))


async def senden(client, pfad, koerper=None, status=200):
    antwort = await client.post(pfad, json=koerper or {}, headers=MIT)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


async def test_fragen_lesen_nein_und_anlegen(client, welt):
    s, konten = welt
    albrecht(s, konten["mail"])
    for adresse, name in (("karin@lindenau-online.example", "Karin Oswald"), ("uwe@lindenau-online.example", "Uwe Brandt")):
        mail(s, konten["mail"], adresse, "Hallo", name=name)
    s.firma_fragen_suchen()
    alt_machen(s)
    antwort = await client.get("/api/firmen/fragen", headers=MIT)
    daten = await antwort.json()
    assert antwort.status == 200 and [f["domain"] for f in daten["fragen"]] == ["albrecht-holzbau.example", "lindenau-online.example"]
    assert daten["angelegt"] == []
    await senden(client, f"/api/firmen/fragen/{frage(s, 'lindenau-online.example')['id']}/nein")
    erg = await senden(client, f"/api/firmen/fragen/{frage(s)['id']}/ja", {"name": "Albrecht Holzbau", "bezug": "dienstleister"})
    assert (erg["firma"]["name"], erg["firma"]["bezug"]) == ("Albrecht Holzbau", "dienstleister")
    await senden(client, f"/api/firmen/fragen/{frage(s)['id']}/nein", status=400)
    await senden(client, f"/api/firmen/fragen/{frage(s)['id']}/ja", {"x": 1}, status=400)
    assert (await (await client.get("/api/firmen/fragen", headers=MIT)).json())["fragen"] == []


async def test_von_claude_angelegt_und_rueckgaengig(client, welt):
    s, konten = welt
    albrecht(s, konten["mail"])
    s.firma_fragen_suchen()
    belege = nachrichten_von(s, ALBRECHT[0][0]) + nachrichten_von(s, ALBRECHT[1][0])
    s.firma_frage_beurteilen(frage(s)["id"], "firma", "Beide Signaturen nennen dieselbe Firma.", belege, name="Albrecht Holzbau")
    (a,) = (await (await client.get("/api/firmen/fragen", headers=MIT)).json())["angelegt"]
    assert (a["firma"]["name"], a["text"]) == ("Albrecht Holzbau", "Beide Signaturen nennen dieselbe Firma.")
    await senden(client, f"/api/firmen/fragen/{a['id']}/zuruecknehmen")
    assert s.firmen() == []
    await senden(client, f"/api/firmen/fragen/{a['id']}/zuruecknehmen", status=400)
