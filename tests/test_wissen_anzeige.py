"""Wissensschicht 5/6 (Issue #310, Teil von #295, Epic #287): Die Web-Daten liefern Vorgang und Auszug an die in #293 vorbereiteten
Stellen. `unterhaltung.vorgang` ({id, name}), `nachricht.extrakt` ({text}) und `bewertung.hinweis`; für Claude steht davon nichts im
Kopf. Gilt nur, was Claude sehen darf und was gilt (nicht ersetzt). Alle Daten sind erfunden (tests/beispiel.py)."""
from test_wissen_extrakte import _sichtbar


def _faden(speicher):
    """Eine für Claude sichtbare Unterhaltung mit mindestens zwei Nachrichten: (Unterhaltung, Nachrichten)."""
    for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]:
        n = [m["id"] for m in speicher.nachrichten(u["id"], anzahl=200, fuer_claude=True)["nachrichten"]]
        if len(n) >= 2:
            return u["id"], n
    raise AssertionError("keine passende Unterhaltung")


def test_ohne_daten_ist_alles_leer(monat):
    speicher, _ = monat
    u, n = _faden(speicher)
    assert speicher.unterhaltung(u)["vorgang"] is None
    assert all(m["extrakt"] is None for m in speicher.nachrichten(u, anzahl=200)["nachrichten"])


def test_vorgang_und_auszug_kommen_aus_dem_geltenden_extrakt(monat):
    speicher, _ = monat
    u, n = _faden(speicher)
    v = speicher.vorgang_anlegen("Büroumzug", n[:2])
    speicher.extrakt_setzen(n[0], "Alt.", vorgang=v["id"])
    speicher.extrakt_setzen(n[0], "Der Umzug ist für März geplant.", vorgang=v["id"])
    assert speicher.unterhaltung(u)["vorgang"] == {"id": v["id"], "name": "Büroumzug"}
    nachrichten = {m["id"]: m for m in speicher.nachrichten(u, anzahl=200)["nachrichten"]}
    assert nachrichten[n[0]]["extrakt"] == {"text": "Der Umzug ist für März geplant."}  # die ersetzte Fassung zählt nicht
    assert nachrichten[n[1]]["extrakt"] is None
    assert any(x["vorgang"] == {"id": v["id"], "name": "Büroumzug"} for x in speicher.unterhaltungen(anzahl=200)["unterhaltungen"] if x["id"] == u)


def test_der_neueste_extrakt_mit_vorgang_bestimmt_die_marke(monat):
    speicher, _ = monat
    u, n = _faden(speicher)
    a, b = speicher.vorgang_anlegen("Alt", n[:2]), speicher.vorgang_anlegen("Neu", n[:2])
    speicher.extrakt_setzen(n[0], "Eins.", vorgang=a["id"])
    speicher.extrakt_setzen(n[-1], "Zwei.", vorgang=b["id"])
    assert speicher.unterhaltung(u)["vorgang"]["name"] == "Neu"


def test_fuer_claude_steht_nichts_im_kopf(monat):
    speicher, _ = monat
    u, n = _faden(speicher)
    v = speicher.vorgang_anlegen("Büroumzug", n[:2])
    speicher.extrakt_setzen(n[0], "Text.", vorgang=v["id"])
    assert "vorgang" not in speicher.unterhaltung(u, fuer_claude=True)
    assert all("extrakt" not in m for m in speicher.nachrichten(u, anzahl=200, fuer_claude=True)["nachrichten"])


def test_nachtraeglich_ausgenommen_zeigt_nichts(monat):
    speicher, _ = monat
    u, n = _faden(speicher)
    v = speicher.vorgang_anlegen("Büroumzug", n[:2])
    speicher.extrakt_setzen(n[0], "Text.", vorgang=v["id"])
    konto = speicher.unterhaltung(u)["konto"]["id"]
    speicher.konto_nicht_fuer_claude(konto, True)
    assert speicher.unterhaltung(u)["vorgang"] is None
    assert all(m["extrakt"] is None for m in speicher.nachrichten(u, anzahl=200)["nachrichten"])
    speicher.konto_nicht_fuer_claude(konto, False)
    assert speicher.unterhaltung(u)["vorgang"] is not None


def test_ausgenommener_vorgang_zeigt_keine_marke(monat):
    """Ein Vorgang, der sich auch auf Ausgenommenes stützt, ist für Claude unsichtbar und damit auch ohne Marke."""
    speicher, _ = monat
    u, n = _faden(speicher)
    v = speicher.vorgang_anlegen("Büroumzug", n[:2])
    speicher.extrakt_setzen(n[0], "Text.", vorgang=v["id"])
    fremd = next(m for m in speicher.db.execute("SELECT n.id, u.konto_id FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id")
                 if m[0] not in n and m[1] != speicher.unterhaltung(u)["konto"]["id"])
    speicher.db.execute("INSERT INTO vorgang_belege (vorgang_id, nachricht_id) VALUES (?, ?)", (v["id"], fremd[0]))
    speicher.konto_nicht_fuer_claude(fremd[1], True)
    assert speicher.unterhaltung(u)["vorgang"] is None


def test_zusammengefuehrte_person_bleibt_im_extrakt(monat):
    """Hinweis aus #306: Geht eine Person in einer anderen auf, zeigt der Extrakt die bleibende Person; beim Zurücknehmen wieder die erste."""
    speicher, _ = monat
    n = _sichtbar(speicher)
    sichtbar = speicher.personen(fuer_claude=True)
    a, b = sichtbar[0]["id"], sichtbar[1]["id"]
    speicher.extrakt_setzen(n[0], "Text.", person=a)
    assert speicher.extrakt(n[0])["person"]["id"] == a
    nummer = speicher.personen_zusammenfuehren(b, a)["zusammenfuehrung"]
    assert speicher.extrakt(n[0])["person"] == {"id": b, "name": speicher.person(b)["name"]}
    assert speicher.extrakt(n[0], fuer_claude=True)["person"]["id"] == b
    speicher.zusammenfuehrung_zuruecknehmen(nummer)
    assert speicher.extrakt(n[0])["person"]["id"] == a
