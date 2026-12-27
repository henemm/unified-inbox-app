"""Meets zeigt nur einmalige Termine mit externen Personen (Dienst-Teil, Issue #93, AC-1 bis AC-10). Alle Daten sind erfunden."""
import pytest

from inbox import einstellungen as einstellungen_modul
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler
from inbox.speicher import Speicher
from test_dienst import MIT, SCHLUESSEL

ICH = {"art": "mail", "wert": "robin@keller.example"}
KUNDE = {"art": "mail", "wert": "kunde@kunde.example", "name": "Kim Kunde"}
KOLLEGE = {"art": "mail", "wert": "kollege@FIRMA.example", "name": "Kai Kollege"}


@pytest.fixture
def kalender(speicher) -> int:
    speicher.eigene_kennung_anlegen(ICH)
    return speicher.konto_anlegen({"kanal": "kalender", "kurzname": "kal", "bezeichnung": "Kalender"})["id"]


def termin(speicher, konto: int, kennung: str, tag: str = "2026-12-24", **kw) -> int:
    roh = {"kennung": kennung + "@kalender.example", "titel": "Termin " + kennung, "beginn": f"{tag}T10:00:00Z",
           "ende": f"{tag}T11:00:00Z", **kw}
    ergebnis = speicher.termin_aufnehmen(konto, roh)
    assert ergebnis["aufgenommen"]
    return ergebnis["termin"]


def titel(liste: list[dict]) -> list[str]:
    return [t["titel"] for t in liste]


def mit_domaene(*domaenen: str) -> Speicher:
    s = Speicher(":memory:", eigene_domaenen=domaenen)
    s.eigene_kennung_anlegen(ICH)
    return s


# ---- AC-1 ------------------------------------------------------------------------------------------------------------

def test_ac1_serie_und_ausnahme_fallen_heraus_einmaliger_termin_bleibt(speicher, kalender):
    einmal = termin(speicher, kalender, "einmal", teilnehmer=[ICH, KUNDE])
    termin(speicher, kalender, "serie", folge="2026-12-24T10:00:00Z", teilnehmer=[ICH, KUNDE])
    termin(speicher, kalender, "serie", folge="2026-12-31T10:00:00Z", tag="2026-12-31", teilnehmer=[ICH, KUNDE])
    assert [t["id"] for t in speicher.termine(extern=True)] == [einmal]
    assert len(speicher.termine()) == 3


# ---- AC-2 ------------------------------------------------------------------------------------------------------------

def test_ac2_nur_eigene_beteiligte_fehlen_mit_filter_nicht_ohne(speicher, kalender):
    termin(speicher, kalender, "intern", teilnehmer=[ICH], veranstalter=ICH)
    assert "Termin intern" not in titel(speicher.termine(extern=True))
    assert "Termin intern" in titel(speicher.termine())


# ---- AC-3 ------------------------------------------------------------------------------------------------------------

def test_ac3_eigene_domaene_gilt_ohne_gross_und_kleinschreibung_als_eigen():
    s = mit_domaene("firma.example")
    try:
        konto = s.konto_anlegen({"kanal": "kalender", "kurzname": "kal", "bezeichnung": "Kalender"})["id"]
        termin(s, konto, "kollegen", teilnehmer=[ICH, KOLLEGE])
        extern = termin(s, konto, "kunde", teilnehmer=[ICH, KOLLEGE, KUNDE])
        assert [t["id"] for t in s.termine(extern=True)] == [extern]
    finally:
        s.schliessen()


def test_ac3_ohne_eigene_domaene_ist_der_kollege_extern(speicher, kalender):
    nummer = termin(speicher, kalender, "kollegen", teilnehmer=[ICH, KOLLEGE])
    assert [t["id"] for t in speicher.termine(extern=True)] == [nummer]


# ---- AC-4 ------------------------------------------------------------------------------------------------------------

def test_ac4_ohne_beteiligte_unbekannt_mit_externem_veranstalter_extern(speicher, kalender):
    leer = termin(speicher, kalender, "leer")
    veranst = termin(speicher, kalender, "veranst", veranstalter=KUNDE)
    t = {x["id"]: x for x in speicher.termine(extern=True)}
    assert set(t) == {veranst}  # ganz ohne Beteiligte zählt nicht mehr (#412)
    assert speicher.termine()[0]["id"] == leer and speicher.termine()[0]["teilnehmer_unbekannt"] is True
    assert (t[veranst]["teilnehmer_unbekannt"], t[veranst]["extern"]) == (False, True)


# ---- AC-5 ------------------------------------------------------------------------------------------------------------

def test_ac5_einladungsmail_macht_den_termin_bekannt_und_extern(speicher, kalender):
    post = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-a", "bezeichnung": "Mail A"})["id"]
    nummer = termin(speicher, kalender, "bau")
    assert speicher.termine(extern=True) == []  # ohne Beteiligte und ohne genannte Person kein Meets-Eintrag (#412)
    assert speicher.termine()[0]["teilnehmer_unbekannt"] is True
    speicher.rohnachricht_aufnehmen(post, {
        "kennung": "<e1@kunde.example>", "unterhaltung": {"kennung": "f1", "titel": "Bau", "art": "direkt"},
        "zeit": "2026-12-01T09:00:00+01:00", "von": KUNDE, "an": [ICH], "betreff": "Einladung: Bau", "text": "Bitte kommt.",
        "termin_kennung": "bau@kalender.example"})
    (danach,) = speicher.termine(extern=True)
    assert danach["id"] == nummer and danach["teilnehmer_unbekannt"] is False and danach["extern"] is True


# ---- AC-6 ------------------------------------------------------------------------------------------------------------

def test_ac6_anzahl_zaehlt_nach_dem_filter(speicher, kalender):
    termin(speicher, kalender, "a-intern", tag="2026-12-20", teilnehmer=[ICH])
    termin(speicher, kalender, "b-serie", tag="2026-12-21", folge="x", teilnehmer=[KUNDE])
    erster = termin(speicher, kalender, "c-extern", tag="2026-12-22", teilnehmer=[KUNDE])
    letzter = termin(speicher, kalender, "d-extern", tag="2026-12-23", teilnehmer=[KUNDE])
    assert [t["id"] for t in speicher.termine(extern=True, anzahl=1)] == [erster]
    assert [t["id"] for t in speicher.termine(extern=True, anzahl=1, absteigend=True)] == [letzter]
    assert [t["id"] for t in speicher.termine(extern=True, von="2026-12-23", bis="2026-12-23")] == [letzter]


def test_ac6_extern_muss_ein_wahrheitswert_sein(speicher):
    with pytest.raises(Fehler, match="^eingabe$"):
        speicher.termine(extern="ja")


# ---- AC-7 ------------------------------------------------------------------------------------------------------------

@pytest.fixture
async def dienst(aiohttp_client, speicher, kalender):
    termin(speicher, kalender, "intern", teilnehmer=[ICH])
    termin(speicher, kalender, "extern", teilnehmer=[KUNDE])
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), speicher))


async def lesen(dienst, pfad, status=200):
    antwort = await dienst.get(pfad, headers=MIT)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


async def test_ac7_schnittstelle_filtert_nur_mit_extern(dienst):
    assert titel((await lesen(dienst, "/api/termine?extern=1"))["termine"]) == ["Termin extern"]
    assert len((await lesen(dienst, "/api/termine"))["termine"]) == 2
    assert titel((await lesen(dienst, "/api/termine?extern=0"))["termine"]) == ["Termin intern", "Termin extern"]
    assert (await lesen(dienst, "/api/termine?extern=2", status=400))["fehler"] == "eingabe"


# ---- AC-8 ------------------------------------------------------------------------------------------------------------

def test_ac8_heute_zeigt_nur_externe_und_unbekannte(speicher, kalender):
    termin(speicher, kalender, "intern", teilnehmer=[ICH])
    termin(speicher, kalender, "serie", folge="s", teilnehmer=[KUNDE])
    termin(speicher, kalender, "extern", teilnehmer=[KUNDE])
    termin(speicher, kalender, "unbekannt", tag="2026-12-25")
    h = speicher.heute(tag="2026-12-24", jetzt="2026-12-24T08:00:00Z")
    assert titel(h["termine"]["heute"]) == ["Termin extern"]
    assert h["termine"]["morgen"] == []
    assert h["termine"]["heute"][0]["teilnehmer_unbekannt"] is False


# ---- AC-9 ------------------------------------------------------------------------------------------------------------

def test_ac9_eigene_domaenen_aus_der_umgebung():
    assert einstellungen_modul.laden({}).eigene_domaenen == ()
    e = einstellungen_modul.laden({"INBOX_EIGENE_DOMAENEN": "firma.example, Team.Beispiel"})
    assert e.eigene_domaenen == ("firma.example", "team.beispiel")
    for falsch in ("a@b", "ohnepunkt", "a b.example", "x." + "a" * 260):
        with pytest.raises(Fehler, match="^eigene_domaenen$"):
            einstellungen_modul.laden({"INBOX_EIGENE_DOMAENEN": falsch})


async def test_ac9_dienst_gibt_die_domaenen_an_den_speicher(aiohttp_client, monkeypatch):
    gesehen = {}
    echt = Speicher.__init__

    def merken(self, *a, **k):
        gesehen.update(k)
        echt(self, *a, **k)
    monkeypatch.setattr(Speicher, "__init__", merken)
    await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, eigene_domaenen=("firma.example",))))
    assert gesehen.get("eigene_domaenen") == ("firma.example",)


# ---- AC-10 -----------------------------------------------------------------------------------------------------------

def test_ac10_ausnahme_fuer_claude_bleibt_wirksam(speicher, kalender):
    sichtbar = termin(speicher, kalender, "sichtbar", teilnehmer=[KUNDE])
    versteckt_konto = speicher.konto_anlegen({"kanal": "kalender", "kurzname": "geheim", "bezeichnung": "Geheim"})["id"]
    termin(speicher, versteckt_konto, "versteckt", teilnehmer=[KUNDE])
    speicher.konto_nicht_fuer_claude(versteckt_konto, True)
    assert [t["id"] for t in speicher.termine(extern=True, fuer_claude=True)] == [sichtbar]
    assert len(speicher.termine(extern=True)) == 2


# ---- #412 ------------------------------------------------------------------------------------------------------------

def test_412_erinnerung_ohne_beteiligte_fehlt_termin_mit_externem_bleibt(speicher, kalender):
    termin(speicher, kalender, "erinnerung", titel="Sondertilgung ankündigen")
    mit_kunde = termin(speicher, kalender, "kunde", titel="Besprechung", teilnehmer=[ICH, KUNDE])
    assert [x["id"] for x in speicher.termine(extern=True)] == [mit_kunde]
    assert len(speicher.termine()) == 2


def test_412_konto_fuer_meets_waehlt_die_kalender_und_steht_im_verlauf(speicher):
    speicher.eigene_kennung_anlegen(ICH)
    team = speicher.konto_anlegen({"kanal": "kalender", "kurzname": "teamkal", "bezeichnung": "Team"})
    privat = speicher.konto_anlegen({"kanal": "kalender", "kurzname": "privat", "bezeichnung": "Privat"})
    assert team["fuer_meets"] is True  # Vorgabe: alle zählen
    im_team = termin(speicher, team["id"], "a", teilnehmer=[ICH, KUNDE])
    termin(speicher, privat["id"], "b", teilnehmer=[ICH, KUNDE])
    assert len(speicher.termine(extern=True)) == 2
    assert speicher.konto_fuer_meets(privat["id"], False)["fuer_meets"] is False
    assert [t["id"] for t in speicher.termine(extern=True)] == [im_team]
    assert len(speicher.termine()) == 2
    assert speicher.db.execute("SELECT count(*) FROM verlauf WHERE gegenstand = 'konto' AND art = 'fuer_meets'").fetchone()[0] == 1


def test_412_betriebsbefehl_setzt_die_auswahl(tmp_path, capsys):
    from betrieb import meets_kalender_setzen as befehl
    pfad = str(tmp_path / "inbox.sqlite")
    s = Speicher(pfad)
    for k in ("eins", "zwei"):
        s.konto_anlegen({"kanal": "kalender", "kurzname": k, "bezeichnung": k})
    s.schliessen()
    assert befehl.main([pfad, "eins"]) == 0
    assert capsys.readouterr().out.splitlines() == ["eins: zählt", "zwei: zählt nicht"]
    with pytest.raises(SystemExit):
        befehl.main([pfad, "gibtesnicht"])
