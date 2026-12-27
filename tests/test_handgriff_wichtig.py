"""Handgriff „Wichtig“ im Eingang (docs/specs/fast/handgriff-wichtig-eingang.md, #207, AC-1 bis AC-4 und AC-10):
Speicher, Dienst und Konnektor. Eine als wichtig markierte Person steht oben in ihrem Bereich, auch bei künftigen
Nachrichten; das Feld wichtig sieht Claude nie. Alle Daten sind erfunden."""
import pytest

from inbox import konnektor, texte
from test_eingang_bereiche import _ids, faelle  # noqa: F401 – faelle ist eine Fixture
from test_handgriffe import dienst, eingehend, liste, welt  # noqa: F401 – dienst und welt sind Fixtures
from test_dienst import MIT
from test_personen import fehler

ANNA = "anna@beirat.example"
BERND = "bernd@werkstatt.example"
BEREICHE = ("wartet", "persoenlich_neu", "rundschreiben")


def wirkung(s, nummer: int) -> int:
    return s.db.execute("SELECT wirkung FROM handgriffe WHERE id = ?", (nummer,)).fetchone()[0]


def alle_listen(s, **filter_) -> list[dict]:
    """Jede Unterhaltung, wie Eingang und Bereiche sie liefern."""
    b = s.bereiche(anzahl=200, **filter_)
    return (s.eingang(anzahl=200, **filter_)["unterhaltungen"] + [u for n in BEREICHE for u in b[n]["unterhaltungen"]]
            + b["meldungen"]["braucht_dich"] + b["meldungen"]["nichts_zu_tun"])


def reihenfolge(s, **filter_) -> dict[str, list[int]]:
    b = s.bereiche(anzahl=50, **filter_)
    teile = {n: _ids(b[n]["unterhaltungen"]) for n in BEREICHE}
    teile["braucht_dich"], teile["nichts_zu_tun"] = _ids(b["meldungen"]["braucht_dich"]), _ids(b["meldungen"]["nichts_zu_tun"])
    return teile


# ---- AC-1: genau ein geltender Eintrag je Absender, mit Wirkung ----------------------------------------------------

def test_wichtig_hat_wirkung_und_gilt_je_absender(welt):  # AC-1
    s, konto = welt
    u1 = eingehend(s, konto, ANNA)["unterhaltung"]
    u2 = eingehend(s, konto, ANNA)["unterhaltung"]  # dieselbe Person in einer zweiten Unterhaltung
    eintrag = s.handgriff("wichtig", u1)
    assert eintrag["art"] == "wichtig" and eintrag["absender"] == {"art": "mail", "wert": ANNA}
    assert wirkung(s, eintrag["id"]) == 1
    assert s.handgriff("wichtig", u1)["id"] == eintrag["id"]  # schon wichtig: kein neuer Eintrag, der geltende kommt zurück
    assert s.handgriff("wichtig", u2)["id"] == eintrag["id"]  # gilt für den Absender, nicht nur für die Unterhaltung
    assert [e["id"] for e in liste(s, art="wichtig")] == [eintrag["id"]]
    assert s.db.execute("SELECT COUNT(*) FROM handgriffe").fetchone()[0] == 1


def test_wichtig_fuer_einen_anderen_absender_ist_ein_eigener_eintrag(welt):  # AC-1
    s, konto = welt
    a = s.handgriff("wichtig", eingehend(s, konto, ANNA)["unterhaltung"])
    b = s.handgriff("wichtig", eingehend(s, konto, BERND)["unterhaltung"])
    assert a["id"] != b["id"] and wirkung(s, a["id"]) == wirkung(s, b["id"]) == 1
    assert len(liste(s, art="wichtig")) == 2


def test_wichtig_ohne_gegenueber_geht_nicht(welt):  # AC-1
    s, konto = welt
    u = eingehend(s, konto, "robin@keller.example", ausgehend=True)["unterhaltung"]
    with fehler("handgriff_ohne_absender"):
        s.handgriff("wichtig", u)
    assert liste(s) == [] and s.db.execute("SELECT COUNT(*) FROM handgriffe").fetchone()[0] == 0


# ---- AC-2: Rücknahme ------------------------------------------------------------------------------------------------

def test_ruecknahme_hebt_wichtig_auf_und_bleibt_stehen(welt):  # AC-2
    s, konto = welt
    u = eingehend(s, konto, ANNA)["unterhaltung"]
    eintrag = s.handgriff("wichtig", u)
    assert s.unterhaltung(u)["wichtig"] is True
    zurueck = s.handgriff_zuruecknehmen(eintrag["id"])
    assert zurueck["zurueckgenommen"] and s.unterhaltung(u)["wichtig"] is False
    assert liste(s, art="wichtig") == [] and [e["id"] for e in liste(s, zurueckgenommene=True)] == [eintrag["id"]]
    with fehler("handgriff_zurueck"):
        s.handgriff_zuruecknehmen(eintrag["id"])
    neu = s.handgriff("wichtig", u)  # danach entsteht wieder ein neuer, geltender Eintrag
    assert neu["id"] != eintrag["id"] and wirkung(s, neu["id"]) == 1 and s.unterhaltung(u)["wichtig"] is True


# ---- AC-3: Feld wichtig, auch für künftige Nachrichten; nie für Claude ----------------------------------------------

def test_feld_wichtig_in_eingang_und_bereichen_auch_kuenftig(welt):  # AC-3
    s, konto = welt
    anna, bernd = eingehend(s, konto, ANNA)["unterhaltung"], eingehend(s, konto, BERND)["unterhaltung"]
    assert all(u["wichtig"] is False for u in alle_listen(s))
    s.handgriff("wichtig", anna)
    kuenftig = eingehend(s, konto, ANNA, betreff="Neue Frage zum Beirat")["unterhaltung"]  # erst nach dem Handgriff
    zeile = s.verlauf_vertreter(anna)  # Annas Unterhaltungen bilden einen Verlauf (#382): eine Zeile, die neueste vertritt ihn
    assert s.verlauf_vertreter(kuenftig) == zeile and zeile in (anna, kuenftig)
    gefunden = {(u["id"], u["wichtig"]) for u in alle_listen(s)}
    assert {(zeile, True), (bernd, False)} <= gefunden
    assert not {(zeile, False), (bernd, True)} & gefunden
    assert s.unterhaltung(anna)["wichtig"] is True and s.unterhaltung(kuenftig)["wichtig"] is True
    assert s.unterhaltung(bernd)["wichtig"] is False


def test_claude_sieht_das_feld_nie(welt):  # AC-3
    s, konto = welt
    u = eingehend(s, konto, ANNA)["unterhaltung"]
    eingehend(s, konto, BERND)
    text_vorher = konnektor.unterhaltung_lesen(s, {"unterhaltung": u}, "de")[0], konnektor.eingang_lesen(s, {}, "de")[0]
    s.handgriff("wichtig", u)
    assert s.unterhaltung(u)["wichtig"] is True  # für den Betreiber da …
    fuer_claude = [s.unterhaltung(u, fuer_claude=True), *s.unterhaltungen(fuer_claude=True)["unterhaltungen"],
                   *alle_listen(s, fuer_claude=True), *s.wartet_auf_mich(fuer_claude=True)["unterhaltungen"]]
    assert fuer_claude and not any("wichtig" in x for x in fuer_claude)  # … für Claude nicht
    text_nachher = konnektor.unterhaltung_lesen(s, {"unterhaltung": u}, "de")[0], konnektor.eingang_lesen(s, {}, "de")[0]
    assert text_nachher == text_vorher


# ---- AC-4: wichtige zuerst in jedem Bereich ---------------------------------------------------------------------------

def test_wichtige_stehen_in_jedem_bereich_zuerst(faelle):  # AC-4
    speicher, f = faelle
    vorher = reihenfolge(speicher)
    assert vorher["wartet"] == [f["signal_wartet"], f["wartet"], f["alt_wartet"]]
    assert vorher["persoenlich_neu"][-1] == f["beantwortet"]
    mehmet = speicher.handgriff("wichtig", f["alt_wartet"])  # Mehmet: älteste Wartende
    nachher = reihenfolge(speicher)
    assert nachher["wartet"] == [f["alt_wartet"], f["signal_wartet"], f["wartet"]]  # die ältere wichtige vor neueren
    assert nachher["persoenlich_neu"] == vorher["persoenlich_neu"]  # Nina (beantwortet) ist eine andere Person
    speicher.handgriff("wichtig", f["beantwortet"])  # Nina: ihre Zeile rückt in „Persönlich“ an die Spitze
    assert reihenfolge(speicher)["persoenlich_neu"] == [f["beantwortet"]] + [n for n in vorher["persoenlich_neu"] if n != f["beantwortet"]]
    speicher.handgriff("wichtig", f["wartet"])  # Jonas dazu: untereinander nach Zeit, neueste zuerst
    assert reihenfolge(speicher)["wartet"] == [f["wartet"], f["alt_wartet"], f["signal_wartet"]]
    speicher.handgriff("wichtig", f["breakdown"])  # auch bei Meldungen: die älteste „Nichts zu tun“ steht zuerst
    zuletzt = reihenfolge(speicher)
    assert zuletzt["nichts_zu_tun"] == [f["breakdown"]] + [n for n in vorher["nichts_zu_tun"] if n != f["breakdown"]]
    for name in ("braucht_dich", "rundschreiben"):
        assert zuletzt[name] == vorher[name], name  # ohne wichtige bleibt alles wie bisher
    b = speicher.bereiche(anzahl=50)
    for name in BEREICHE:
        assert [u["wichtig"] for u in b[name]["unterhaltungen"]] == sorted((u["wichtig"] for u in b[name]["unterhaltungen"]), reverse=True)
    speicher.handgriff_zuruecknehmen(mehmet["id"])
    assert reihenfolge(speicher)["wartet"] == [f["wartet"], f["signal_wartet"], f["alt_wartet"]]


def test_wichtige_stehen_auch_im_ersten_abschnitt_zuerst(faelle):  # AC-4
    speicher, f = faelle
    speicher.handgriff("wichtig", f["alt_wartet"])
    antwort = speicher.bereiche(anzahl=1)
    assert _ids(antwort["wartet"]["unterhaltungen"]) == [f["alt_wartet"]] and antwort["wartet"]["zahl"] == 3
    assert antwort["wartet"]["unterhaltungen"][0]["wichtig"] is True


def test_ruecknahme_stellt_die_reihenfolge_wieder_her(faelle):  # AC-2, AC-4, Was sich nicht ändern darf
    speicher, f = faelle
    vorher = reihenfolge(speicher)
    eintraege = [speicher.handgriff("wichtig", f[n]) for n in ("alt_wartet", "breakdown", "rundbrief")]
    assert reihenfolge(speicher) != vorher
    for e in eintraege:
        speicher.handgriff_zuruecknehmen(e["id"])
    assert reihenfolge(speicher) == vorher


# ---- Dienst: dieselben Methoden über die Web-Schnittstelle ---------------------------------------------------------

async def test_dienst_wichtig_und_zurueck(dienst):  # AC-1 bis AC-4
    client, s, konto = dienst
    alt = eingehend(s, konto, ANNA, faden="anna-alt")["unterhaltung"]
    s.db.execute("UPDATE unterhaltungen SET letzte_zeit = '2026-11-01T10:00:00Z' WHERE id = ?", (alt,))
    neu = eingehend(s, konto, BERND)["unterhaltung"]
    antwort = await client.post(f"/api/unterhaltungen/{alt}/handgriff", json={"art": "wichtig"}, headers=MIT)
    assert antwort.status == 200
    eintrag = (await antwort.json())["handgriff"]
    assert eintrag["art"] == "wichtig" and wirkung(s, eintrag["id"]) == 1
    wieder = await client.post(f"/api/unterhaltungen/{alt}/handgriff", json={"art": "wichtig"}, headers=MIT)
    assert wieder.status == 200 and (await wieder.json())["handgriff"]["id"] == eintrag["id"]
    assert len(liste(s, art="wichtig")) == 1
    kopf = (await (await client.get(f"/api/unterhaltungen/{alt}", headers=MIT)).json())["unterhaltung"]
    assert kopf["wichtig"] is True
    eingang = (await (await client.get("/api/eingang?anzahl=50", headers=MIT)).json())["unterhaltungen"]
    assert {u["id"]: u["wichtig"] for u in eingang} == {alt: True, neu: False}
    bereiche = await (await client.get("/api/eingang/bereiche?anzahl=50", headers=MIT)).json()
    persoenlich = [u for n in ("wartet", "persoenlich_neu") for u in bereiche[n]["unterhaltungen"]]
    assert {u["id"]: u["wichtig"] for u in persoenlich} == {alt: True, neu: False}
    for n in ("wartet", "persoenlich_neu"):
        ids = _ids(bereiche[n]["unterhaltungen"])
        if alt in ids and neu in ids:
            assert ids.index(alt) < ids.index(neu), n
    zurueck = await client.post(f"/api/handgriffe/{eintrag['id']}/zurueck", json={}, headers=MIT)
    assert zurueck.status == 200 and (await zurueck.json())["handgriff"]["zurueckgenommen"]
    kopf = (await (await client.get(f"/api/unterhaltungen/{alt}", headers=MIT)).json())["unterhaltung"]
    assert kopf["wichtig"] is False
    zweimal = await client.post(f"/api/handgriffe/{eintrag['id']}/zurueck", json={}, headers=MIT)
    assert zweimal.status == 400 and (await zweimal.json())["fehler"] == "handgriff_zurueck"


async def test_dienst_wichtig_ohne_gegenueber(dienst):  # AC-1
    client, s, konto = dienst
    u = eingehend(s, konto, "robin@keller.example", ausgehend=True)["unterhaltung"]
    antwort = await client.post(f"/api/unterhaltungen/{u}/handgriff", json={"art": "wichtig"}, headers=MIT)
    assert antwort.status == 400
    daten = await antwort.json()
    assert daten["fehler"] == "handgriff_ohne_absender" and daten["meldung"] == texte.text("de", "fehler.handgriff_ohne_absender")
    assert liste(s) == []
