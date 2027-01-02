"""Lernen 3c (#271, Teil von #247): Rückblick-Messung der Vorschläge, Claude gegen den regelbasierten Vorschlaggeber (Nulllinie),
Schalter und täglicher Lauf. Noch ohne Oberfläche (#272). Alle Daten sind erfunden; `claude` wird nie gestartet.

Festgelegte Schnittstelle (die Umsetzung trifft sie genau):

inbox.speicher
  Neue Schema-Stufe 33: Tabelle vorschlag_messungen (je Messung eine Zeile, die neueste gilt).
  Speicher.vorschlag_messung_ablegen(claude: list[(art, muster)], tage=30, wer="ich") -> Messung   # nur_ich; ändert keine Vorschläge
      Rückblick auf die Korrekturen der letzten `tage` Tage, ohne sie zu verändern, für zwei Mustermengen: die der Regeln (Nulllinie,
      ohne Modell, frisch gerechnet wie der Vorschlaggeber) und die von Claude.
      korrekturen = Unterhaltungen mit geltendem „Nicht persönlich“ im Zeitraum;
      entfallen   = davon die, in denen eine eingehende Nachricht zu einem Muster passt (Gruppen, Meldungen, bekannte Kontakte
                    und festgelegte Absender zählen nie) und die nicht beantwortet sind;
      falsch      = Unterhaltungen mit Treffer, die der Betreiber beantwortet oder mit „Doch persönlich“ bzw. „Stimmt nicht“ zurückgeholt hat.
      Messung = {zeit, tage, korrekturen, regeln: {entfallen, falsch}, claude: {entfallen, falsch}, claude_besser}
      claude_besser = Claude lässt mehr Korrekturen entfallen als die Regeln und weggeräumt wird nichts fälschlich (falsch == 0).
  Speicher.vorschlag_messung() -> Messung | None   # die neueste
  Speicher.regel_vorschlaege(): Vorschläge von Claude erscheinen neben denen der Regeln (#297, ADR 0004), ob besser oder nicht und
      auch vor der nächsten Messung. Zurückgehalten wird nur ein wartendes Muster, das im Rückblick der letzten 30 Tage etwas
      fälschlich weggeräumt hätte; übernehmen oder ablehnen geht nur für sichtbare. Entschiedene bleiben in der Liste.
  Speicher.claude_vorschlaege_aufraeumen(): löscht die zurückgehaltenen Vorschläge von Claude.

inbox.lernen: laufen(einst, schluessel, speicher, ausfuehren=None, tage=30) -> dict {ok, grund, messung}
      Vorschlaggeber der Regeln, dann Claude über `claude -p` (nur korrekturen_lesen und regel_vorschlagen), dann Messung (die Muster
      sind die, die Claude ohne Fehler vorgeschlagen hat), dann Aufräumen. Scheitert Claude, gibt es keine neue Messung.
inbox.morgen.kommando: nach der Morgen-Sitzung läuft inbox.lernen.laufen; sein Scheitern ändert den Ausgang der Morgen-Sitzung nicht.
inbox.dienst: GET /api/lernen/messung trägt zusätzlich "vorschlaege": Messung | None.
"""
import json

import pytest

from inbox import konnektor, lernen, morgen
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler
from test_dienst import MIT, SCHLUESSEL
from test_lernen_regeln import ICH, welt  # noqa: F401
from test_lernen_regeln import mail as eine_mail
from test_morgen import Ersatz, JETZT
from test_vorschlaege import DOMAIN, WARE, ware

GUTSCHEIN = ("Ihr Gutschein", "Ihr Gutschein")  # „Ihr“ hat nur drei Zeichen: der Vorschlaggeber der Regeln übersieht dieses Muster


def gutscheine(s, konto, anzahl=3):
    return [eine_mail(s, konto, (f"Laden {i}", f"post@laden-{i}.example"), betreff=f"Ihr Gutschein Nr. {i}") for i in range(anzahl)]


def korrigieren(s, *unterhaltungen, art="nicht_persoenlich"):
    for u in unterhaltungen:
        s.handgriff(art, u)


def beantwortet(s, konto, u_betreff, von):
    """Eine Unterhaltung von `von`, auf die der Betreiber geantwortet hat."""
    u = eine_mail(s, konto, von, faden=f"antwort-{von[1]}", betreff=u_betreff)
    eine_mail(s, konto, von, faden=f"antwort-{von[1]}", betreff=u_betreff, ausgehend=True)
    return u


def nachrichten(s, *unterhaltungen):
    return [z[0] for u in unterhaltungen for z in s.db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id = ? ORDER BY id", (u,))]


def zahl(s, tabelle):
    return s.db.execute(f"SELECT COUNT(*) FROM {tabelle}").fetchone()[0]


# ---- Rückblick-Messung ----------------------------------------------------------------------------------------------

def test_regel_spalte_ist_die_nulllinie_und_aendert_nichts(welt):
    """GIVEN drei Unterhaltungen von einer Domain, zwei davon als „Nicht persönlich“ korrigiert, und Claude schlägt nichts vor
    WHEN gemessen wird
    THEN lassen die Regeln diese zwei Korrekturen entfallen, Claude keine, nichts wäre fälschlich weggeräumt; die Messung hat nichts
    angelegt (keine Vorschläge, keine Regeln über die aus den Tipps hinaus)."""
    s, k = welt
    a = ware(s, k["mail"])
    korrigieren(s, a[0], a[1])
    regeln_vorher = zahl(s, "absender_regeln")
    m = s.vorschlag_messung_ablegen([])
    assert m["korrekturen"] == 2 and m["tage"] == 30
    assert m["regeln"] == {"entfallen": 2, "falsch": 0} and m["claude"] == {"entfallen": 0, "falsch": 0}
    assert m["claude_besser"] is False
    assert zahl(s, "regel_vorschlaege") == 0 and zahl(s, "absender_regeln") == regeln_vorher
    assert s.vorschlag_messung()["regeln"] == m["regeln"]


def test_beantwortete_und_zurueckgeholte_gelten_als_faelschlich_weggeraeumt(welt):
    """GIVEN die Domain-Mails, eine davon später vom Betreiber beantwortet, eine mit „Doch persönlich“ zurückgeholt
    WHEN gemessen wird
    THEN zählen beide als fälschlich weggeräumt, die korrigierte nicht als entfallen."""
    s, k = welt
    a = ware(s, k["mail"], anzahl=4)  # a[0] und a[3] sind ein Verlauf: der Handgriff gilt für beide (#382)
    korrigieren(s, a[0])
    korrigieren(s, a[1], art="doch_persoenlich")
    beantwortet(s, k["mail"], "Rückfrage zur Bestellung", WARE[2])
    m = s.vorschlag_messung_ablegen([("domain", DOMAIN)])
    assert m["regeln"] == {"entfallen": 2, "falsch": 2}
    assert m["claude"] == {"entfallen": 2, "falsch": 2} and m["claude_besser"] is False  # nicht mehr als die Regeln


def test_bekannte_kontakte_und_gruppen_zaehlen_nie(welt):
    """GIVEN eine Korrektur in einer Unterhaltung, an der ein bestätigter Kontakt beteiligt ist
    WHEN Claude die Domain des Kontakts vorschlüge
    THEN entfällt nichts und nichts ist fälschlich weggeräumt: Solche Unterhaltungen räumt keine Regel weg."""
    s, k = welt
    s.person_anlegen({"name": "Wanda Lind", "kennungen": [{"art": "mail", "wert": WARE[0][1]}]})
    u = eine_mail(s, k["mail"], WARE[0], betreff="Hallo Robin")
    korrigieren(s, u)
    m = s.vorschlag_messung_ablegen([("domain", DOMAIN)])
    assert m["korrekturen"] == 1 and m["claude"] == {"entfallen": 0, "falsch": 0}


# ---- Schalter ---------------------------------------------------------------------------------------------------------

def claude_vorschlag(s, unterhaltungen, art="betreff", muster="Ihr Gutschein"):
    return s.regel_vorschlag_machen(art, muster, nachrichten(s, *unterhaltungen)[:3])


def test_claude_erscheint_neben_den_regeln_auch_ohne_messung_und_ohne_besser_zu_sein(welt):
    """GIVEN Vorschläge der Regeln und einer von Claude, keine Korrekturen (also 0 gegen 0, nicht besser) (#297)
    WHEN noch nie gemessen wurde bzw. die Messung Claude nicht besser zeigt
    THEN stehen beide in der Liste, das Aufräumen lässt beide stehen, und der von Claude lässt sich übernehmen."""
    s, k = welt
    ware(s, k["mail"])
    v = claude_vorschlag(s, gutscheine(s, k["mail"]))
    s.regel_vorschlaege_ermitteln()
    assert {x["herkunft"] for x in s.regel_vorschlaege()} == {"regeln", "claude"}  # ohne Messung
    assert s.vorschlag_messung_ablegen([("betreff", GUTSCHEIN[1])])["claude_besser"] is False
    assert s.claude_vorschlaege_aufraeumen() == 0
    assert {x["herkunft"] for x in s.regel_vorschlaege()} == {"regeln", "claude"}
    assert s.regel_vorschlag_uebernehmen(v["id"])["zustand"] == "uebernommen"


def test_faelschlich_weggeraeumtes_haelt_nur_dieses_muster_zurueck(welt):
    """GIVEN zwei Muster von Claude; auf eine Mail zum einen antwortet der Betreiber nach dem Vorschlag
    WHEN die Liste gelesen wird
    THEN fehlt genau dieses Muster (nicht entscheidbar, das Aufräumen löscht es), das andere bleibt; die Messung zählt beides."""
    s, k = welt
    g = gutscheine(s, k["mail"])
    korrigieren(s, *g)
    falsch = claude_vorschlag(s, g)
    gut = claude_vorschlag(s, ware(s, k["mail"]), "domain", DOMAIN)
    assert {x["id"] for x in s.regel_vorschlaege()} == {falsch["id"], gut["id"]}
    beantwortet(s, k["mail"], "Ihr Gutschein Nr. 9", ("Laden 9", "post@laden-9.example"))
    m = s.vorschlag_messung_ablegen([("betreff", GUTSCHEIN[1]), ("domain", DOMAIN)])
    assert m["claude"] == {"entfallen": 3, "falsch": 1} and m["claude_besser"] is False
    assert [x["id"] for x in s.regel_vorschlaege()] == [gut["id"]]
    for entscheiden in (s.regel_vorschlag_uebernehmen, s.regel_vorschlag_ablehnen):
        with pytest.raises(Fehler) as f:
            entscheiden(falsch["id"])
        assert f.value.code == "unbekannt"
    assert s.claude_vorschlaege_aufraeumen() == 1 and [x["id"] for x in s.regel_vorschlaege()] == [gut["id"]]


def test_mit_doch_persoenlich_zurueckgeholtes_haelt_claude_zurueck(welt):
    s, k = welt
    g = gutscheine(s, k["mail"])
    claude_vorschlag(s, g)
    korrigieren(s, g[0], art="doch_persoenlich")
    assert s.regel_vorschlaege() == []


def test_entschiedener_vorschlag_von_claude_bleibt_in_der_liste(welt):
    """GIVEN ein übernommener Vorschlag von Claude
    WHEN der Betreiber später auf eine passende Mail antwortet
    THEN bleibt der übernommene Vorschlag lesbar und überlebt das Aufräumen: Zurückgehalten wird nur, was noch wartet."""
    s, k = welt
    v = claude_vorschlag(s, gutscheine(s, k["mail"]))
    s.regel_vorschlag_uebernehmen(v["id"])
    beantwortet(s, k["mail"], "Ihr Gutschein Nr. 9", ("Laden 9", "post@laden-9.example"))
    assert s.claude_vorschlaege_aufraeumen() == 0
    assert [x["id"] for x in s.regel_vorschlaege("uebernommen")] == [v["id"]]


def test_nur_der_betreiber_misst(welt):
    s, _ = welt
    with pytest.raises(Fehler):
        s.vorschlag_messung_ablegen([], wer="claude")


# ---- Täglicher Lauf ----------------------------------------------------------------------------------------------------

def lern_strom(aufrufe) -> str:
    """Ein Strom wie von `claude -p`: je Aufruf von regel_vorschlagen ein tool_use mit dem Ergebnis."""
    zeilen = []
    for i, (eingabe, fehler) in enumerate(aufrufe):
        zeilen += [{"type": "assistant", "message": {"content": [
                       {"type": "tool_use", "id": f"t{i}", "name": "mcp__inbox__regel_vorschlagen", "input": eingabe}]}},
                   {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{i}", "is_error": fehler, "content": "…"}]}}]
    zeilen.append({"type": "result", "subtype": "success", "is_error": False, "num_turns": 3, "duration_ms": 9000,
                   "usage": {"input_tokens": 100, "output_tokens": 50}})
    return "\n".join(json.dumps(z) for z in zeilen) + "\n"


def konnektor_aufruf(s, nummer, werkzeug, eingaben):
    anfrage = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": werkzeug, "arguments": eingaben}}
    return konnektor.bearbeiten(s, nummer, anfrage, "de")["result"]


@pytest.fixture
def einst(tmp_path):
    return Einstellungen(daten=str(tmp_path / "inbox.sqlite"), port=8747)


def test_lauf_ermittelt_laesst_claude_vorschlagen_misst_und_raeumt_auf(welt, einst):
    """GIVEN Korrekturen an Domain-Mails (Regeln finden sie) und an Gutschein-Mails (nur Claude)
    WHEN der tägliche Lauf mit einem Claude läuft, der den Gutschein-Vorschlag macht und einen unzulässigen versucht
    THEN legen die Regeln ihre Vorschläge an, Claude bekommt nur die zwei Werkzeuge, die Messung zählt nur den gelungenen Aufruf
    und nennt beide Spalten, und Claudes Vorschlag erscheint."""
    s, k = welt
    a, g = ware(s, k["mail"]), gutscheine(s, k["mail"])
    korrigieren(s, a[0], *g)
    nummer, _ = s.zugang_anlegen("schluessel", "Lernen")
    belege = nachrichten(s, *g)

    def vorschlagen():
        assert konnektor_aufruf(s, nummer, "regel_vorschlagen", {"art": "betreff", "wert": "Ihr Gutschein", "belege": belege})["isError"] is False

    ausgabe = lern_strom([({"art": "betreff", "wert": "Ihr Gutschein", "belege": belege}, False),
                          ({"art": "domain", "wert": "gmail.com", "belege": belege}, True)])
    ersatz = Ersatz(ausgabe=ausgabe, bei_aufruf=vorschlagen)
    e = lernen.laufen(einst, SCHLUESSEL, s, ausfuehren=ersatz)
    assert e["ok"] is True and e["grund"] == ""
    erlaubt = ersatz.aufrufe[0]["argv"][ersatz.aufrufe[0]["argv"].index("--allowedTools") + 1].split(",")
    assert sorted(erlaubt) == ["mcp__inbox__korrekturen_lesen", "mcp__inbox__regel_vorschlagen"]
    assert ersatz.aufrufe[0]["argv"][ersatz.aufrufe[0]["argv"].index("--tools") + 1] == ""
    assert s.db.execute("SELECT COUNT(*) FROM regel_vorschlaege WHERE herkunft = 'regeln'").fetchone()[0] >= 1
    m = e["messung"]
    assert m["regeln"]["entfallen"] == 1 and m["claude"] == {"entfallen": 3, "falsch": 0} and m["claude_besser"] is True
    assert "claude" in {x["herkunft"] for x in s.regel_vorschlaege()}


def test_scheitert_claude_gibt_es_keine_neue_messung(welt, einst):
    s, k = welt
    g = gutscheine(s, k["mail"])
    korrigieren(s, *g)
    s.regel_vorschlag_machen("betreff", "Ihr Gutschein", nachrichten(s, *g))
    s.vorschlag_messung_ablegen([("betreff", "Ihr Gutschein")])
    vorher = zahl(s, "vorschlag_messungen")
    e = lernen.laufen(einst, SCHLUESSEL, s, ausfuehren=Ersatz(ausgabe="", code=1))
    assert e["ok"] is False and e["grund"] == "gestoert" and e["messung"] is None
    assert zahl(s, "vorschlag_messungen") == vorher and s.vorschlag_messung()["claude_besser"] is True
    assert Ersatz(ausnahme=FileNotFoundError()) and lernen.laufen(einst, SCHLUESSEL, s, ausfuehren=Ersatz(ausnahme=FileNotFoundError()))["grund"] == "nicht_verfuegbar"


def test_ohne_schluessel_kein_lauf(welt, einst):
    s, _ = welt
    with pytest.raises(Fehler):
        lernen.laufen(einst, "", s, ausfuehren=Ersatz())


# ---- Ablauf der Instanz und Schnittstelle -----------------------------------------------------------------------------

def test_morgen_sitzung_haengt_den_lernlauf_an_und_bleibt_von_ihm_unberuehrt(einst, monkeypatch):
    aufrufe = []
    monkeypatch.setenv("INBOX_MORGEN_SCHLUESSEL", SCHLUESSEL)
    monkeypatch.setattr(morgen, "laufen", lambda *a, **kw: {"ok": True, "tag": "2026-12-24", "zuege": 1})

    def lernlauf(einst_, schluessel, speicher, **kw):
        aufrufe.append(schluessel)
        raise Fehler("morgen_schluessel")

    monkeypatch.setattr(lernen, "laufen", lernlauf)
    assert morgen.kommando([], einst) == 0 and aufrufe == [SCHLUESSEL]
    monkeypatch.setattr(morgen, "laufen", lambda *a, **kw: {"ok": False, "tag": "2026-12-24", "grund": "gestoert", "zuege": 0})
    assert morgen.kommando([], einst) == 1 and len(aufrufe) == 2  # auch nach einem gescheiterten Überblick läuft das Lernen


@pytest.fixture
async def dienst(aiohttp_client, welt):
    s, k = welt
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), s)), s, k


async def test_schnittstelle_liefert_beide_zahlen(dienst):
    """GIVEN Korrekturen und eine Messung
    WHEN der Betreiber GET /api/lernen/messung liest
    THEN steht unter „vorschlaege“ je eine Spalte für die Regeln und für Claude; vor der ersten Messung ist es None; mit dem
    Schlüssel des Konnektors gibt es keinen Zugang."""
    client, s, k = dienst
    vor = await (await client.get("/api/lernen/messung", headers=MIT)).json()
    assert vor["vorschlaege"] is None
    a = ware(s, k["mail"])
    korrigieren(s, a[0], a[1])
    m = s.vorschlag_messung_ablegen([])
    antwort = await (await client.get("/api/lernen/messung", headers=MIT)).json()
    assert antwort["vorschlaege"] == m and antwort["vorschlaege"]["regeln"] == {"entfallen": 2, "falsch": 0}
    assert antwort["vorschlaege"]["claude"] == {"entfallen": 0, "falsch": 0} and antwort["korrigiert"] == 2
    _, claude = s.zugang_anlegen("schluessel", "Claude")
    assert (await client.get("/api/lernen/messung", headers={"Authorization": "Bearer " + claude})).status == 401


def test_zurueckgehaltener_vorschlag_von_claude_sperrt_das_muster_nicht_fuer_die_regeln(welt, einst):
    """GIVEN ein wartender Vorschlag von Claude zur Domain, der nach einer Antwort des Betreibers zurückgehalten ist
    WHEN der tägliche Lauf läuft und Claude dabei scheitert
    THEN ist er weg, und die Regeln schlagen dasselbe Muster selbst vor (sie erscheinen immer)."""
    s, k = welt
    claude_vorschlag(s, ware(s, k["mail"]), "domain", DOMAIN)
    beantwortet(s, k["mail"], "Rückfrage zur Bestellung", WARE[2])
    assert s.regel_vorschlaege() == []
    assert lernen.laufen(einst, SCHLUESSEL, s, ausfuehren=Ersatz(ausgabe="", code=1))["ok"] is False
    assert [(x["muster"], x["herkunft"]) for x in s.regel_vorschlaege()] == [(DOMAIN, "regeln")]
