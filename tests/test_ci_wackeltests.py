"""Ausfälle bekannter Wackeltests landen am Ticket (.github/skripte/wackeltests.py, #347). GitHub ist hier eine Attrappe."""
import importlib.util
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("wackeltests", WURZEL / ".github/skripte/wackeltests.py")
wackeltests = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wackeltests)

PROTOKOLL = "\n".join("2026-12-27T00:58:06.7610937Z " + z for z in """\
.....F...F
=================================== FAILURES ===================================
__________________ test_abmelden_beispiel[webkit] __________________
    async def test_abmelden_beispiel(browser):
_ _ _ _ _ _ _ _ _ _ _ _
\x1b[31mE   TimeoutError: Locator.click: Timeout 4000ms exceeded.\x1b[0m
E   ``` @jemand
tests/test_beispiel.py:58: TimeoutError
_______________________________ test_anderer ________________________________
E   assert 1 == 2
2 failed, 605 passed, 3504 deselected in 572.45s (0:09:32)
##[error]Process completed with exit code 1.
Post job cleanup.""".split("\n"))


def ticket(nummer, titel, state="open", **mehr):
    return {"number": nummer, "title": titel, "body": None, "state": state} | mehr


@pytest.fixture
def github():
    def rufen(methode, pfad, daten=None):
        rufen.aufrufe.append((methode, pfad, daten))
        if methode != "GET":
            return {}
        if pfad.startswith("/issues"):
            assert "labels=wackeltest" in pfad and "state=all" in pfad
            return rufen.tickets
        if pfad.endswith("/logs"):
            assert pfad == "/actions/jobs/7/logs"  # nur der rote Job wird gelesen
            return PROTOKOLL
        if "/jobs" in pfad:
            return {"jobs": [{"id": 7, "name": "tests (Teil 2/6)", "conclusion": "failure", "started_at": rufen.beginn}, {"id": 8, "name": "tests (Teil 1/6)", "conclusion": "success", "started_at": rufen.beginn}]}
        return {"id": 99, "run_attempt": 1, "html_url": "https://github.com/x/y/actions/runs/99", "head_sha": "abcdef0123456789",
                "run_started_at": "2026-12-27T00:47:49Z"}
    rufen.aufrufe, rufen.tickets, rufen.beginn = [], [], "2026-12-27T00:47:55Z"
    rufen.geschrieben = lambda: [a for a in rufen.aufrufe if a[0] != "GET"]
    return rufen


def test_ausfaelle_trennt_tests_browser_und_spur():
    erster, zweiter = wackeltests.ausfaelle(PROTOKOLL)
    assert erster[:2] == ("test_abmelden_beispiel", "webkit")
    assert "E   TimeoutError: Locator.click: Timeout 4000ms exceeded.\n" in erster[2]
    assert "assert 1 == 2" not in erster[2]
    assert zweiter == ("test_anderer", "", "E   assert 1 == 2")


def test_offenes_ticket_bekommt_lauf_browser_und_spur(github):
    github.tickets = [ticket(5, "Wackeltest: test_abmelden_beispiel in WebKit")]
    assert wackeltests.melden(github, "99", "1") == [5]
    [(methode, pfad, daten)] = github.geschrieben()
    assert (methode, pfad) == ("POST", "/issues/5/comments")
    assert "https://github.com/x/y/actions/runs/99/attempts/1" in daten["body"]
    assert "`webkit`" in daten["body"] and "Timeout 4000ms" in daten["body"]
    assert daten["body"].count("```") == 2  # die Spur kann den Zitatblock nicht verlassen, @Namen darin rufen niemanden


def test_geschlossenes_ticket_wird_wieder_geoeffnet(github):
    github.tickets = [ticket(5, "Wackeltest", "closed", body="Betrifft `test_abmelden_beispiel`.")]
    wackeltests.melden(github, "99", "1")
    assert [a[:2] for a in github.geschrieben()] == [("POST", "/issues/5/comments"), ("PATCH", "/issues/5")]
    assert github.geschrieben()[1][2] == {"state": "open"}


def test_ohne_passendes_ticket_wird_nichts_geschrieben(github):
    github.tickets = [ticket(5, "Wackeltest: test_abmelden_beispiel_laenger"), ticket(6, "test_anderer", pull_request={})]
    assert wackeltests.melden(github, "99", "1") == []
    assert github.geschrieben() == []


def test_offenes_ticket_geht_vor_neuerem_geschlossenem():
    tickets = [ticket(5, "test_a"), ticket(9, "test_a", "closed")]
    assert wackeltests.ticket_zu("test_a", tickets)["number"] == 5


def test_lange_spur_behaelt_das_ende():
    text = wackeltests.kommentar(LAUF, [("Teil 1", "test_a", "", "x" * 50000 + "ENDE")])
    assert len(text) < 13000 and "ENDE\n```" in text and "gekürzt" in text


LAUF = {"id": 1, "run_attempt": 1, "html_url": "u", "head_sha": "a" * 40, "run_started_at": "t"}


def test_lange_mitschnitte_verdraengen_die_ursache_nicht():
    # pytest hängt die Mitschnitte hinter den Fehler; gekürzt werden sie, nicht der Fehler.
    spur = "E   TimeoutError: URSACHE\n------ Captured stdout call ------\n" + "x" * 50000 + "ENDE"
    text = wackeltests.kommentar(LAUF, [("Teil 1", "test_a", "", spur)])
    assert len(text) < 13000 and "URSACHE" in text and "ENDE\n```" in text and "gekürzt" in text


@pytest.mark.parametrize("zeile", ["=== Anmeldung ===", "3 passed Pakete in Ablage"])
def test_ausgaben_eines_tests_beenden_die_spur_nicht(zeile):
    [(_, _, spur)] = wackeltests.ausfaelle(f"____ test_a ____\n{zeile}\nE   URSACHE\n=== short test summary info ===\nFAILED test_a")
    assert spur == f"{zeile}\nE   URSACHE"


@pytest.mark.parametrize("anzahl", [6, 40, 300])
def test_viele_ausfaelle_passen_in_einen_kommentar_mit_geschlossenen_bloecken(anzahl):
    text = wackeltests.kommentar(LAUF, [("tests (Teil 1/6)", f"test_a{n}", "webkit", "x" * 20000 + "ENDE") for n in range(anzahl)])
    assert len(text) <= 65000 and text.count("```") % 2 == 0
    assert text.count("ENDE\n```") == min(anzahl, wackeltests.HOECHSTENS)
    assert ("weitere Ausfälle" in text) == (anzahl > wackeltests.HOECHSTENS)


def test_neustart_meldet_uebernommene_alte_jobs_nicht_noch_einmal(github):
    github.tickets = [ticket(5, "test_abmelden_beispiel")]
    github.beginn = "2026-12-27T00:30:00Z"  # GitHub führt beim Neustart einzelner Jobs die übrigen mit alter Startzeit mit
    assert wackeltests.melden(github, "99", "2") == []


def test_ablauf_fuehrt_keinen_fremden_code_mit_schreibrechten_aus():
    text = (WURZEL / ".github/workflows/wackeltests.yml").read_text(encoding="utf-8")
    assert "head_repository.full_name == github.repository" in text
    assert "ref: ${{ github.event.repository.default_branch }}" in text
    assert "head_sha" not in text and "head_branch" not in text
    assert "contents: write" not in text and "pull_request_target" not in text
