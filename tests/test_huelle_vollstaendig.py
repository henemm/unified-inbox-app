"""Jede Datei der Oberfläche steht in der Hülle des Service Workers (#443, Abgleich #436).

Fehlt eine, startet die App ohne Netz mit einer weißen Seite, obwohl sie online funktioniert (Kotoba: 7 von 26 Dateien
fehlten, kotoba_line#53). Geprüft wird die Liste, die der Dienst wirklich im Worker ausliefert. Alle Daten sind erfunden."""
import json
import re
import shutil

import pytest

from inbox import seiten
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from passkey import ADRESSE
from test_dienst import SCHLUESSEL

WORKER_DATEI = "sw.js"  # der Worker steht nicht in seiner eigenen Hülle
# Absolute Pfade in Quelltexten: import … from '/x.js', src="/x", href="/x"
VERWEISE = re.compile(r"""(?:from\s+|import\s*\(\s*|src=|href=)["'](/[^"'#?]*)["']""")


def luecken(ordner, huelle: list[str]) -> list[str]:
    """Was in der Oberfläche steht oder von ihr geladen wird, aber nicht in der Hülle."""
    fehlt = []
    for datei in sorted(p for p in ordner.iterdir() if p.is_file() and p.name != WORKER_DATEI):
        if "/" + datei.name not in huelle and not (datei.name == "index.html" and "/" in huelle):
            fehlt.append(f"Datei {datei.name}")
    for datei in sorted(p for p in ordner.iterdir() if p.suffix in (".html", ".js", ".css") and p.name != WORKER_DATEI):
        for pfad in VERWEISE.findall(datei.read_text(encoding="utf-8")):
            if pfad not in huelle and pfad not in (seiten.MANIFEST,):
                fehlt.append(f"Verweis {pfad} in {datei.name}")
    return fehlt


@pytest.fixture
def kopie(tmp_path, monkeypatch):
    ziel = tmp_path / "oberflaeche"
    shutil.copytree(seiten.ORDNER, ziel)
    monkeypatch.setattr(seiten, "ORDNER", ziel)
    return ziel


@pytest.fixture
async def worker_huelle(aiohttp_client, monat, kopie):
    client = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), monat[0]))
    quelltext = await (await client.get("/sw.js")).text()
    treffer = re.search(r"const HUELLE = (\[.*?\]);", quelltext)
    assert treffer, "keine Hüllenliste im Worker"
    return client, json.loads(treffer.group(1))


async def test_jede_datei_der_oberflaeche_steht_in_der_huelle(worker_huelle, kopie):
    _, huelle = worker_huelle
    assert luecken(kopie, huelle) == []


async def test_jede_datei_der_huelle_wird_ausgeliefert(worker_huelle):
    client, huelle = worker_huelle
    for pfad in huelle:
        assert (await client.get(pfad)).status == 200, pfad


async def test_fehlende_datei_in_der_huelle_wird_gemeldet(worker_huelle, kopie):
    """Gegenprobe: eine neue Datei der Oberfläche, die in keiner Liste steht, macht die Prüfung rot; ebenso ein Verweis."""
    _, huelle = worker_huelle
    (kopie / "neu.js").write_text("export const a = 1;\n", encoding="utf-8")
    assert luecken(kopie, huelle) == ["Datei neu.js"]
    (kopie / "neu.js").unlink()
    app = kopie / "app.js"
    app.write_text(app.read_text(encoding="utf-8") + "\nimport('/nirgends.js');\n", encoding="utf-8")
    assert luecken(kopie, huelle) == ["Verweis /nirgends.js in app.js"]
