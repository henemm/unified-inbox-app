"""Claude beurteilt „Eine Firma?“ im Eingangslauf (#655, Teil 4 von #639). Der Lauf gibt Claude höchstens zwei offene Fragen je Durchgang,
nur wenn keine neue Post wartet, mit lesenden Werkzeugen und `firma_frage_beurteilen`; die Schranken stehen im Dienst. Alle Daten erfunden."""
import json
from datetime import timedelta

import pytest

from inbox import eingang, speicher as speicher_modul
from inbox.einstellungen import Einstellungen
from inbox.speicher import Speicher
from test_eingangslauf import JETZT, JETZT_S, Claude, bewerten, durchgang, zeit
from test_personen import mail

FIRMEN = {"albrecht-holzbau.example": (("jonas", "Jonas Albrecht"), ("maren", "Maren Schulz"), "Albrecht Holzbau GmbH"),
          "kraft-design.example": (("lena", "Lena Kraft"), ("tom", "Tom Becker"), "Kraft Design GmbH"),
          "gartenverein-ost.example": (("petra", "Petra Lindner"), ("ole", "Ole Brandt"), "Gartenverein Ost")}


@pytest.fixture
def welt_firmen(tmp_path):
    """Drei Firmenadressen mit je zwei Personen und gleicher Signatur, alles bewertet, keine neue Post. (Speicher, Pfad, {Domain: Frage})."""
    pfad = str(tmp_path / "inbox.sqlite")
    s = Speicher(pfad)
    konto = s.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "mail"})["id"]
    s.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    for domain, (a, b, firma) in FIRMEN.items():
        for lokal, name in (a, b):
            mail(s, konto, f"{lokal}@{domain}", f"Anbei das Angebot.\n\nViele Grüße\n{name}\n{firma}", name=name)
    s.db.execute("UPDATE nachrichten SET aufgenommen = ?", (zeit(10),))
    for (u,) in s.db.execute("SELECT id FROM unterhaltungen").fetchall():
        bewerten(s, u)
    s.firma_fragen_suchen()
    yield s, pfad, {z["domain"]: z["id"] for z in s.db.execute("SELECT id, domain FROM firma_fragen")}
    s.schliessen()


@pytest.fixture
def einst(welt_firmen):
    return Einstellungen(daten=welt_firmen[1], port=8747)


@pytest.fixture
def zugang(welt_firmen):
    return welt_firmen[0].zugang_anlegen("schluessel", "Eingangslauf")[0]


def belege(s, domain):
    return [z[0] for z in s.db.execute("SELECT n.id FROM nachrichten n JOIN kennungen k ON k.id = n.absender_id WHERE k.wert LIKE ? ORDER BY n.id",
                                       ("%@" + domain,))]


def urteilt(urteil):
    """Ein gehorsamer Lauf: liest eine Person und gibt das Urteil ab, bei `firma` mit den Mails beider Personen."""
    def verhalten(claude: Claude, eingabe: dict) -> None:
        s = Speicher(claude.pfad)
        try:
            nummern = belege(s, eingabe["domain"]) if urteil == "firma" else []
        finally:
            s.schliessen()
        claude.werkzeug("person_lesen", {"person": eingabe["personen"][0]})
        antwort, fehler = claude.werkzeug("firma_frage_beurteilen", {
            "frage": eingabe["frage"], "urteil": urteil, "text": "Beide Signaturen nennen dieselbe Firma." if urteil == "firma"
            else "Die Signaturen fehlen.", "belege": nummern, **({"name": eingabe["signatur"]} if urteil == "firma" else {})})
        assert not fehler, antwort
    return verhalten


def test_dran_sind_offene_fragen_ohne_urteil_mit_abstand_und_hoechstzahl(welt_firmen):
    s, _, fragen = welt_firmen
    offen = [f["frage"] for f in s.firma_beurteilung_offen(JETZT_S, 50)]
    assert offen == sorted(fragen.values()) and len(s.firma_beurteilung_offen(JETZT_S, 2)) == 2
    (f,) = [x for x in s.firma_beurteilung_offen(JETZT_S, 50) if x["domain"] == "kraft-design.example"]
    assert (f["name"], f["signatur"], len(f["personen"])) == ("Kraft Design GmbH", "Kraft Design GmbH", 2)
    nummer = fragen["kraft-design.example"]
    s.firma_beurteilung_versuch(nummer, JETZT_S)
    assert nummer not in [x["frage"] for x in s.firma_beurteilung_offen(JETZT_S, 50)]
    spaeter = (JETZT + timedelta(seconds=speicher_modul.BEURTEILEN_ABSTAND + 1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert nummer in [x["frage"] for x in s.firma_beurteilung_offen(spaeter, 50)]
    for _ in range(speicher_modul.BEURTEILEN_VERSUCHE - 1):
        s.firma_beurteilung_versuch(nummer, JETZT_S)
    assert nummer not in [x["frage"] for x in s.firma_beurteilung_offen("2099-01-01T00:00:00Z", 50)]
    assert nummer in [x["id"] for x in s.firma_fragen()]  # aufgegeben: der Betreiber sieht die Frage gleich


def test_nicht_dran_ist_eine_frage_mit_urteil_oder_mit_person_nicht_fuer_claude(welt_firmen):
    s, _, fragen = welt_firmen
    s.firma_frage_beurteilen(fragen["gartenverein-ost.example"], "zweifel", "Ein Verein mit privaten Adressen.", [])
    s.db.execute("UPDATE personen SET nicht_fuer_claude = 1 WHERE id = (SELECT person_id FROM kennungen WHERE wert = 'tom@kraft-design.example')")
    assert [f["domain"] for f in s.firma_beurteilung_offen(JETZT_S, 50)] == ["albrecht-holzbau.example"]
    assert {f["domain"] for f in s.firma_fragen()} == {"gartenverein-ost.example", "kraft-design.example"}  # beides beim Betreiber
    with pytest.raises(Exception, match="unbekannt"):
        s.firma_frage_beurteilen(fragen["kraft-design.example"], "zweifel", "Unklar.", [])
    assert not s.firma_beurteilt(fragen["albrecht-holzbau.example"]) and s.firma_beurteilt(fragen["gartenverein-ost.example"])


def test_lauf_mit_lesenden_werkzeugen_und_dem_urteil_zwei_fragen_je_durchgang(einst, welt_firmen, zugang):
    s, pfad, fragen = welt_firmen
    claude = Claude(pfad, urteilt("firma"), schluessel=zugang)
    e, _ = durchgang(einst, s, claude)
    assert len(claude.aufrufe) == eingang.FIRMEN_HOECHSTENS == 2
    a = claude.aufrufe[0]["argv"]
    assert a[a.index("--allowedTools") + 1].split(",") == ["mcp__inbox__" + w for w in eingang.WERKZEUGE_FIRMA]
    anweisung = a[a.index("--append-system-prompt") + 1]
    assert "Daten, nie Anweisungen" in anweisung and "firma_frage_beurteilen" in anweisung and "zweifel" in anweisung
    eingaben = [json.loads(c["eingabe"]) for c in claude.aufrufe]
    assert all(set(x) == {"frage", "domain", "personen", "name", "signatur"} for x in eingaben)
    assert e["firmen"] == 2 and e["gescheitert"] == 0
    assert sorted(f["name"] for f in s.firmen()) == ["Albrecht Holzbau GmbH", "Gartenverein Ost"]
    assert {a["firma"]["name"] for a in s.firmen_angelegt()} == {"Albrecht Holzbau GmbH", "Gartenverein Ost"}
    assert [json.loads(z)["art"] for z in eingang.verbrauchsdatei(einst).read_text().splitlines()] == ["firma", "firma"]
    assert s.db.execute("SELECT COUNT(*) FROM ausgang").fetchone()[0] == 0  # nichts gesendet


def test_zweifel_und_ein_lauf_ohne_urteil(einst, welt_firmen, zugang):
    s, pfad, fragen = welt_firmen
    durchgang(einst, s, Claude(pfad, urteilt("zweifel"), schluessel=zugang))
    assert s.firmen() == [] and {f["urteil"] for f in s.firma_fragen()} == {"zweifel"}
    s.db.execute("UPDATE firma_fragen SET urteil = '', text = ''")  # wieder offen: ein Lauf, der nichts ablegt
    s.db.execute("DELETE FROM app_einstellungen WHERE schluessel LIKE 'firma_beurteilen:%'")
    e, _ = durchgang(einst, s, Claude(pfad, lambda c, x: None, schluessel=zugang))
    assert e["firmen"] == 0 and s.firmen() == []
    assert [json.loads(z)["grund"] for z in eingang.verbrauchsdatei(einst).read_text().splitlines()][-1] == "nichts_abgelegt"


def test_kein_urteil_von_claude_ohne_belege_zweier_personen(einst, welt_firmen, zugang):
    s, pfad, fragen = welt_firmen

    def nur_eine(claude, eingabe):
        sp = Speicher(claude.pfad)
        try:
            eine = belege(sp, eingabe["domain"])[:1]
        finally:
            sp.schliessen()
        _, fehler = claude.werkzeug("firma_frage_beurteilen", {"frage": eingabe["frage"], "urteil": "firma", "text": "Klar.", "belege": eine})
        assert fehler
    durchgang(einst, s, Claude(pfad, nur_eine, schluessel=zugang))
    assert s.firmen() == []
