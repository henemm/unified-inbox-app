"""Änderungsnotizen der Web-App (#441, PWA-27): Jede Version der Hülle hat einen Eintrag in einfacher Sprache, Deutsch und
Englisch; die Notizen liegen im Vorrat der Version (/aenderungen.json). Ohne Browser. Alle Daten sind erfunden."""
import json
import re
import subprocess
from datetime import date

import pytest

from inbox import aenderungen, seiten, texte
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from passkey import ADRESSE
from test_dienst import SCHLUESSEL

# Wörter, die der Betreiber nicht versteht oder die Mechanik statt Nutzen nennen (Klartext, CLAUDE.md).
TECHNIK = re.compile(r"\b(commit|pull request|merge|branch|hash|cache|service worker|deploy|api|json|ci|pr|pwa|test|tests|code)\b", re.I)
SATZ_MAX = 140


@pytest.fixture
async def dienst(aiohttp_client, monat):
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), monat[0]))


def test_zur_aktuellen_huelle_gibt_es_einen_eintrag():
    """Ändert dieser Zweig eine Datei der Hülle, muss oben ein neuer Eintrag stehen (Vergleich mit dem Hauptstand, #541)."""
    basis = aenderungen.basis_bestimmen()
    if basis is None:
        pytest.skip("kein Hauptstand zum Vergleichen (kein origin/main, kein Merge-Stand)")
    assert aenderungen.huelle_ohne_eintrag(basis) is None, aenderungen.huelle_ohne_eintrag(basis)


def _git(ordner, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args], cwd=ordner, check=True,
                   capture_output=True)


def _eintrag(nr):
    return f'EINTRAEGE = (\n    {{"nr": {nr}, "datum": "2026-12-28"}},\n)\n'


@pytest.fixture
def repo(tmp_path):
    """Wegwerf-Repo mit erfundenen Dateien: Stand 1 = „Hauptstand“ mit Eintrag 15."""
    for pfad, inhalt in (("inbox/oberflaeche/app.js", "a\n"), ("inbox/seiten.py", "s\n"), ("inbox/andere.py", "x\n"),
                         ("inbox/aenderungen.py", _eintrag(15))):
        (tmp_path / pfad).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / pfad).write_text(inhalt)
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "basis")
    return tmp_path


def _aendern(repo, datei, inhalt, nr=None):
    (repo / datei).write_text(inhalt)
    if nr:
        (repo / "inbox/aenderungen.py").write_text(_eintrag(nr))
    _git(repo, "commit", "-aq", "-m", "zweig")


def test_huelle_geaendert_ohne_eintrag_wird_gemeldet(repo):
    _git(repo, "checkout", "-q", "-b", "zweig")
    _aendern(repo, "inbox/oberflaeche/app.js", "neu\n")
    assert "nr 16" in aenderungen.huelle_ohne_eintrag("main", repo)


def test_huelle_geaendert_mit_neuem_eintrag_ist_gut(repo):
    _git(repo, "checkout", "-q", "-b", "zweig")
    _aendern(repo, "inbox/seiten.py", "neu\n", nr=16)
    assert aenderungen.huelle_ohne_eintrag("main", repo) is None


def test_ohne_huellenaenderung_braucht_es_keinen_eintrag(repo):
    _git(repo, "checkout", "-q", "-b", "zweig")
    _aendern(repo, "inbox/andere.py", "neu\n")
    assert aenderungen.huelle_ohne_eintrag("main", repo) is None


def test_zwei_parallele_zweige_nacheinander(repo):
    """Der Anlass (#541): Zweig B hat seinen Eintrag, bevor A gemergt wurde; nach A auf main fällt das auf, bevor main rot wird."""
    _git(repo, "checkout", "-q", "-b", "a")
    _aendern(repo, "inbox/oberflaeche/app.js", "von a\n", nr=16)
    _git(repo, "checkout", "-q", "main")
    _git(repo, "checkout", "-q", "-b", "b")
    (repo / "inbox/seiten.py").write_text("von b\n")
    _aendern(repo, "inbox/seiten.py", "von b\n", nr=16)
    assert aenderungen.huelle_ohne_eintrag("main", repo) is None  # B allein gegen den alten Hauptstand: gut
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--ff-only", "a")  # A ist gemergt
    _git(repo, "checkout", "-q", "b")
    _git(repo, "merge", "-q", "--no-edit", "-X", "theirs", "main")  # Merge-Stand wie in der CI (hier ohne Textkonflikt)
    assert "nr 17" in aenderungen.huelle_ohne_eintrag("main", repo)  # Nummer 16 gibt es schon: B muss neu nummerieren


def test_basis_ist_bei_merge_stand_der_hauptstand(repo):
    _git(repo, "checkout", "-q", "-b", "zweig")
    _aendern(repo, "inbox/andere.py", "z\n")
    _git(repo, "checkout", "-q", "main")
    _aendern(repo, "inbox/andere.py", "m\n")
    haupt = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
    _git(repo, "checkout", "-q", "--detach", "main")
    _git(repo, "merge", "-q", "--no-ff", "--no-edit", "-X", "theirs", "zweig")
    assert aenderungen.basis_bestimmen(repo) == haupt


def test_eintraege_sind_wohlgeformt():
    nummern = [e["nr"] for e in aenderungen.EINTRAEGE]
    assert nummern == sorted(set(nummern), reverse=True) and nummern[-1] >= 1, nummern  # neueste zuerst, lückenlos eindeutig
    for e in aenderungen.EINTRAEGE:
        date.fromisoformat(e["datum"])
        for sprache in ("de", "en"):
            f = e[sprache]
            assert f["satz"].strip() and len(f["satz"]) <= SATZ_MAX, (e["nr"], sprache, len(f["satz"]))
            assert len(f["punkte"]) <= 4 and all(p.strip() and len(p) <= 200 for p in f["punkte"]), (e["nr"], sprache)
            assert not TECHNIK.search(" ".join([f["satz"], *f["punkte"]])), (e["nr"], sprache, TECHNIK.search(f["satz"]))
        assert len(e["de"]["punkte"]) == len(e["en"]["punkte"]), e["nr"]
    assert not all(e.get("intern") for e in aenderungen.EINTRAEGE)


def test_neue_texte_in_beiden_sprachen():
    for k in ("titel", "mehr", "weniger", "mehrere", "weitere", "aelter", "laeuft"):
        for sprache in ("de", "en"):
            assert texte.KATALOGE[sprache]["web.neu." + k].strip(), (k, sprache)
    assert "{n}" in texte.KATALOGE["de"]["web.neu.mehrere"] and "{n}" in texte.KATALOGE["en"]["web.neu.weitere"]


async def test_notizen_im_vorrat_der_version(dienst):
    assert seiten.AENDERUNGEN in seiten.HUELLE
    antwort = await dienst.get("/aenderungen.json")
    assert antwort.status == 200 and antwort.headers["Content-Type"].startswith("application/json")
    assert await antwort.json() == json.loads(aenderungen.als_json())
    worker = await (await dienst.get("/sw.js")).text()
    assert '"/aenderungen.json"' in worker and '"/aenderungen.js"' in worker  # im Vorrat des Workers


async def test_neue_notiz_ergibt_neue_version(aiohttp_client, monat, monkeypatch):
    """Die Notizen gehören zur Hülle: Ändert sich nur ein Satz, ändert sich die Version (sonst käme kein Hinweis)."""
    async def version():
        d = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), monat[0]))
        return re.search(r"const VERSION = '(\w+)'", await (await d.get("/sw.js")).text()).group(1)
    vorher = await version()
    neu = ({**aenderungen.EINTRAEGE[0], "nr": 99},) + aenderungen.EINTRAEGE
    monkeypatch.setattr(aenderungen, "EINTRAEGE", neu)
    assert await version() != vorher
