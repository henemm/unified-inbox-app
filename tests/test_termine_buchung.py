"""Termine aus Buchungslinks gelten immer als extern (Issue #166). Alle Daten sind erfunden."""
import pytest

from inbox import einstellungen as einstellungen_modul
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler
from inbox.speicher import Speicher
from test_dienst import SCHLUESSEL

ICH = {"art": "mail", "wert": "robin@keller.example"}
KUNDE = {"art": "mail", "wert": "kunde@kunde.example", "name": "Kim Kunde"}


def speicher_mit(*anfaenge: str) -> tuple[Speicher, int]:
    s = Speicher(":memory:", buchungstitel=anfaenge)
    s.eigene_kennung_anlegen(ICH)
    return s, s.konto_anlegen({"kanal": "kalender", "kurzname": "kal", "bezeichnung": "Kalender"})["id"]


def termin(s: Speicher, konto: int, kennung: str, titel: str, **kw) -> int:
    roh = {"kennung": kennung + "@kalender.example", "titel": titel, "beginn": "2026-12-24T10:00:00Z",
           "ende": "2026-12-24T10:25:00Z", **kw}
    ergebnis = s.termin_aufnehmen(konto, roh)
    assert ergebnis["aufgenommen"]
    return ergebnis["termin"]


def test_buchungstermin_ohne_teilnehmer_ist_extern_und_bekannt():
    s, konto = speicher_mit("Erstgespräch:")
    termin(s, konto, "b", "Erstgespräch:… (Kim Muster)", teilnehmer=[ICH], veranstalter=ICH)
    termin(s, konto, "c", "Erstgespräch:… (Kai Muster)")
    liste = s.termine(extern=True)
    assert [t["titel"] for t in liste] == ["Erstgespräch:… (Kim Muster)", "Erstgespräch:… (Kai Muster)"]
    assert all(t["extern"] and not t["teilnehmer_unbekannt"] for t in liste)


def test_vergleich_ohne_gross_und_kleinschreibung_nur_am_anfang():
    s, konto = speicher_mit("Erstgespräch:")
    termin(s, konto, "a", "ERSTGESPRÄCH:… (Kim)")
    termin(s, konto, "b", "Gespräch, Erstgespräch: Kim", teilnehmer=[ICH], veranstalter=ICH)
    assert [t["titel"] for t in s.termine(extern=True)] == ["ERSTGESPRÄCH:… (Kim)"]


def test_mehrere_buchungslinks_und_ohne_einstellung_keine_wirkung():
    s, konto = speicher_mit("Erstgespräch:", "Kennenlernen:")
    termin(s, konto, "a", "Kennenlernen:… (Kim)", teilnehmer=[ICH], veranstalter=ICH)
    assert len(s.termine(extern=True)) == 1
    s2, konto2 = speicher_mit()
    termin(s2, konto2, "a", "Kennenlernen:… (Kim)", teilnehmer=[ICH], veranstalter=ICH)
    assert s2.termine(extern=True) == []
    assert s2.termine()[0]["extern"] is False


def test_serie_bleibt_ausgeschlossen():
    s, konto = speicher_mit("Erstgespräch:")
    termin(s, konto, "s", "Erstgespräch:… (Kim)", folge="2026-12-24T10:00:00Z")
    assert s.termine(extern=True) == []


def test_einstellung_aus_der_umgebung():
    assert einstellungen_modul.laden({}).buchungstitel == ()
    e = einstellungen_modul.laden({"INBOX_BUCHUNGSTITEL": " Erstgespräch: , Kennenlernen: ,, "})
    assert e.buchungstitel == ("erstgespräch:", "kennenlernen:")
    with pytest.raises(Fehler, match="^buchungstitel$"):
        einstellungen_modul.laden({"INBOX_BUCHUNGSTITEL": "x" * 201})


async def test_dienst_gibt_die_titelanfaenge_an_den_speicher(aiohttp_client, monkeypatch):
    gesehen = {}
    echt = Speicher.__init__

    def merken(self, *a, **k):
        gesehen.update(k)
        echt(self, *a, **k)
    monkeypatch.setattr(Speicher, "__init__", merken)
    await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, buchungstitel=("Erstgespräch:",))))
    assert gesehen.get("buchungstitel") == ("Erstgespräch:",)


def test_heute_zeigt_den_buchungstermin_ohne_marke():
    s, konto = speicher_mit("Erstgespräch:")
    termin(s, konto, "b", "Erstgespräch:… (Kim Muster)", teilnehmer=[ICH], veranstalter=ICH)
    termin(s, konto, "i", "Abstimmung intern", teilnehmer=[ICH], veranstalter=ICH)
    h = s.heute(tag="2026-12-24", jetzt="2026-12-24T08:00:00Z")
    assert [t["titel"] for t in h["termine"]["heute"]] == ["Erstgespräch:… (Kim Muster)"]
    assert h["termine"]["heute"][0]["teilnehmer_unbekannt"] is False


def test_ausnahme_fuer_claude_gilt_auch_fuer_buchungstermine():
    s, konto = speicher_mit("Erstgespräch:")
    sichtbar = termin(s, konto, "b", "Erstgespräch:… (Kim Muster)", teilnehmer=[ICH], veranstalter=ICH)
    geheim = s.konto_anlegen({"kanal": "kalender", "kurzname": "geheim", "bezeichnung": "Geheim"})["id"]
    termin(s, geheim, "g", "Erstgespräch:… (Kai Muster)", teilnehmer=[ICH], veranstalter=ICH)
    s.konto_nicht_fuer_claude(geheim, True)
    assert [t["id"] for t in s.termine(extern=True, fuer_claude=True)] == [sichtbar]
    assert len(s.termine(extern=True)) == 2
