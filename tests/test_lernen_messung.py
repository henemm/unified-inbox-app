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
  Speicher.regel_vorschlaege(): Vorschläge von Claude erscheinen nur, solange die neueste Messung claude_besser meldet; übernehmen
      oder ablehnen geht dann ebenfalls nur für sichtbare.
  Speicher.claude_vorschlaege_aufraeumen(): löscht wartende Vorschläge von Claude, wenn sie nicht erscheinen dürfen.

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


def test_claude_erscheint_nur_wenn_er_die_nulllinie_schlaegt(welt):
    """GIVEN Korrekturen an drei „Ihr Gutschein …“-Mails, die der Vorschlaggeber der Regeln nicht erkennt, Claude aber schon
    WHEN gemessen wird
    THEN ist Claude besser (3 gegen 0 entfallen, nichts fälschlich), und sein Vorschlag erscheint in der Liste; vorher nicht."""
    s, k = welt
    g = gutscheine(s, k["mail"])
    korrigieren(s, *g)
    v = claude_vorschlag(s, g)
    assert v["herkunft"] == "claude" and s.regel_vorschlaege() == []  # ohne Messung erscheint nichts von Claude
    m = s.vorschlag_messung_ablegen([("betreff", GUTSCHEIN[1])])
    assert m["regeln"]["entfallen"] == 0 and m["claude"] == {"entfallen": 3, "falsch": 0} and m["claude_besser"] is True
    assert [x["id"] for x in s.regel_vorschlaege()] == [v["id"]]
    s.claude_vorschlaege_aufraeumen()
    assert [x["id"] for x in s.regel_vorschlaege()] == [v["id"]]  # besser: bleibt


def test_ein_falsch_weggeraeumtes_sperrt_claude_auch_bei_mehr_treffern(welt):
    """GIVEN drei korrigierte Gutscheine und eine vierte, die der Betreiber beantwortet hat
    WHEN gemessen wird
    THEN erscheint Claude nicht (falsch = 1), obwohl mehr Korrekturen entfielen als bei den Regeln."""
    s, k = welt
    g = gutscheine(s, k["mail"])
    korrigieren(s, *g)
    beantwortet(s, k["mail"], "Ihr Gutschein Nr. 9", ("Laden 9", "post@laden-9.example"))
    m = s.vorschlag_messung_ablegen([("betreff", GUTSCHEIN[1])])
    assert m["claude"]["entfallen"] == 3 and m["claude"]["falsch"] == 1 and m["claude_besser"] is False


def test_nicht_besser_heisst_vorschlaege_von_claude_verschwinden_unsichtbar(welt):
    """GIVEN ein wartender Vorschlag von Claude, der die Nulllinie nicht schlägt (und ein wartender der Regeln)
    WHEN aufgeräumt wird
    THEN ist der von Claude gelöscht, der der Regeln bleibt; übernehmen geht für einen nicht erscheinenden nicht."""
    s, k = welt
    a, g = ware(s, k["mail"]), gutscheine(s, k["mail"])
    v = claude_vorschlag(s, g)
    s.regel_vorschlaege_ermitteln()
    s.vorschlag_messung_ablegen([("betreff", GUTSCHEIN[1])])  # keine Korrekturen: 0 gegen 0, nicht besser
    with pytest.raises(Fehler):
        s.regel_vorschlag_uebernehmen(v["id"])
    s.claude_vorschlaege_aufraeumen()
    assert zahl(s, "regel_vorschlaege") >= 1
    assert s.db.execute("SELECT COUNT(*) FROM regel_vorschlaege WHERE herkunft = 'claude'").fetchone()[0] == 0
    assert {x["herkunft"] for x in s.regel_vorschlaege()} == {"regeln"} and a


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
    und nennt beide Spalten, und Claudes Vorschlag erscheint, weil er besser ist."""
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


def test_scheitert_claude_gibt_es_keine_neue_messung_und_der_schalter_bleibt(welt, einst):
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


def test_zwischen_zwei_messungen_vorgeschlagenes_erscheint_nicht(welt):
    """GIVEN die letzte Messung zeigt Claude besser, danach schlägt Claude ein weiteres Muster vor (der Lauf scheitert danach)
    THEN erscheint das ungemessene Muster nicht und ist nicht entscheidbar, bis eine Messung es erfasst; das Aufräumen löscht es."""
    s, k = welt
    g = gutscheine(s, k["mail"])
    korrigieren(s, *g)
    alt = claude_vorschlag(s, g)
    s.vorschlag_messung_ablegen([("betreff", "Ihr Gutschein")])
    w = ware(s, k["mail"])
    zusatz = s.regel_vorschlag_machen("domain", DOMAIN, nachrichten(s, *w))
    assert [x["id"] for x in s.regel_vorschlaege()] == [alt["id"]]
    with pytest.raises(Fehler):
        s.regel_vorschlag_uebernehmen(zusatz["id"])
    assert s.claude_vorschlaege_aufraeumen() == 1 and [x["id"] for x in s.regel_vorschlaege()] == [alt["id"]]
