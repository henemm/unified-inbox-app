"""Rückgängig an der Akte hält auch nach Umwegen (Issue #766): „Stimmt nicht“ an einer mitgewanderten Akte geht beim „Trennen“ zu ihrer
Person zurück, und „Rückgängig“ am Hinweis geht auch, nachdem eine Ablehnung zurückgenommen wurde. Alle Daten sind erfunden."""
import pytest

from inbox.speicher import Fehler
from test_akte_reste import JETZT, _stand, _uebernommen
from test_wissen_akten import _person, _vorgang, _zwei
from test_wissen_extrakte import _sichtbar

ALT, NEU = "Vorher.", "Vorher.\nKennt uns vom Fest."


def _hat_akte(speicher, p):
    return bool(speicher.db.execute("SELECT 1 FROM akten WHERE person_id = ? AND stand = 'gilt'", (p,)).fetchone())


def _zusammen(speicher):
    """Hinweis an A ergänzt die Akte und ist übernommen, danach geht A in B (ohne Akte) auf."""
    n = _sichtbar(speicher)
    a, b = _zwei(speicher)
    speicher.akte_schreiben("person", a, ALT, n[:1])
    h = _uebernommen(speicher, a, "akte", NEU, n[:2])
    return n, a, b, h, speicher.personen_zusammenfuehren(b, a)["zusammenfuehrung"]


def test_ablehnung_geht_beim_trennen_zu_ihrer_person_zurueck(monat):
    speicher, _ = monat
    n, a, b, _, nummer = _zusammen(speicher)
    speicher.akte_zurueck("person", b)
    speicher.zusammenfuehrung_zuruecknehmen(nummer)
    akte = speicher.akte("person", a)
    assert (akte["text"], akte["belege"]) == (ALT, n[:1])
    assert [f["fassung"] for f in akte["fassungen"]] == [2, 1]
    assert _stand(speicher, a) == ("nicht_umgesetzt", "nicht_umgesetzt")
    assert not _hat_akte(speicher, b)  # B hatte nie eine
    speicher.akte_schreiben("person", a, NEU, n[:1])
    assert speicher.akte("person", a)["text"] == ALT  # der abgelehnte Text kommt nicht wieder


def test_nach_dem_trennen_geht_jedes_rueckgaengig_noch(monat):
    speicher, _ = monat
    n, a, b, h, nummer = _zusammen(speicher)
    speicher.akte_zurueck("person", b)
    speicher.zusammenfuehrung_zuruecknehmen(nummer)
    speicher.akte_zurueck_aufheben("person", a)
    akte = speicher.akte("person", a)
    assert (akte["text"], akte["belege"]) == (NEU, sorted(n[:2])) and _stand(speicher, a)[0] == "uebernommen"
    speicher.hinweis_rueckgaengig(h)
    akte = speicher.akte("person", a)
    assert (akte["text"], akte["belege"]) == (ALT, n[:1]) and _stand(speicher, a)[0] == ""


def test_zurueckgenommene_ablehnung_laesst_beim_trennen_nichts_bei_der_bleibenden(monat):
    speicher, _ = monat
    _, a, b, h, nummer = _zusammen(speicher)
    speicher.akte_zurueck("person", b)
    speicher.akte_zurueck_aufheben("person", b)
    speicher.zusammenfuehrung_zuruecknehmen(nummer)
    assert speicher.akte("person", a)["text"] == NEU and _stand(speicher, a)[0] == "uebernommen"
    assert not _hat_akte(speicher, b)
    speicher.hinweis_rueckgaengig(h)
    assert speicher.akte("person", a)["text"] == ALT


def test_eigene_fassung_nach_der_ablehnung_bleibt_bei_der_bleibenden(monat):
    speicher, _ = monat
    _, a, b, _, nummer = _zusammen(speicher)
    speicher.akte_zurueck("person", b)
    speicher.akte_aendern("person", b, "Danach von mir.")
    speicher.zusammenfuehrung_zuruecknehmen(nummer)
    assert speicher.akte("person", b)["text"] == "Danach von mir."
    assert speicher.akte("person", a)["text"] == ALT and _stand(speicher, a)[0] == "nicht_umgesetzt"


def test_ablehnung_geht_ueber_zwei_zusammenfuehrungen_zurueck(monat):
    speicher, _ = monat
    _, a, b, _, erste = _zusammen(speicher)
    c = next(p["id"] for p in speicher.personen(fuer_claude=True) if p["id"] not in (a, b))
    zweite = speicher.personen_zusammenfuehren(c, b)["zusammenfuehrung"]
    speicher.akte_zurueck("person", c)
    speicher.zusammenfuehrung_zuruecknehmen(zweite)
    assert speicher.akte("person", b)["text"] == ALT and not _hat_akte(speicher, c)
    speicher.zusammenfuehrung_zuruecknehmen(erste)
    assert speicher.akte("person", a)["text"] == ALT and _stand(speicher, a)[0] == "nicht_umgesetzt"
    assert not _hat_akte(speicher, b)


def test_text_der_bleibenden_wandert_mit_der_ablehnung_nicht_mit(monat):
    """B hatte früher eine Akte, die nicht mehr gilt; „Stimmt nicht“ an As einziger Fassung geht darauf zurück. Beim Trennen bekommt A
    diesen Text nicht, und der abgelehnte gilt bei A auch nicht wieder."""
    speicher, _ = monat
    n = _sichtbar(speicher)
    a, b = _zwei(speicher)
    speicher.akte_schreiben("person", b, "Früher über B.", n[2:3])
    speicher.db.execute("UPDATE akten SET stand = 'ersetzt' WHERE person_id = ?", (b,))
    _uebernommen(speicher, a, "akte", NEU, n[:1])
    nummer = speicher.personen_zusammenfuehren(b, a)["zusammenfuehrung"]
    speicher.akte_zurueck("person", b)
    speicher.zusammenfuehrung_zuruecknehmen(nummer)
    assert speicher.akte("person", b)["text"] == "Früher über B."
    assert not speicher.db.execute("SELECT 1 FROM akten WHERE person_id = ? AND text LIKE 'Früher%'", (a,)).fetchone()
    assert not _hat_akte(speicher, a) and _stand(speicher, a)[0] == "nicht_umgesetzt"
    with pytest.raises(Fehler):  # bei B gibt es nichts zurückzunehmen: As Text käme sonst zu B
        speicher.akte_zurueck_aufheben("person", b)


def test_bleibende_behaelt_nach_abgelehnter_eigener_akte_keinen_fremden_text(monat):
    """Beide haben eine Akte; „Stimmt nicht“ an der der Bleibenden fällt auf den Text der Aufgegangenen zurück. Beim Trennen geht der."""
    speicher, _ = monat
    n = _sichtbar(speicher)
    a, b = _zwei(speicher)
    speicher.akte_schreiben("person", a, "Über A.", n[:1])
    _uebernommen(speicher, b, "akte", "Über B.", n[:1])
    nummer = speicher.personen_zusammenfuehren(b, a)["zusammenfuehrung"]
    speicher.akte_zurueck("person", b)
    assert speicher.akte("person", b)["text"] == "Über A."  # solange beide eine Person sind
    speicher.zusammenfuehrung_zuruecknehmen(nummer)
    assert speicher.akte("person", a)["text"] == "Über A."
    assert not _hat_akte(speicher, b) and _stand(speicher, b)[0] == "nicht_umgesetzt"
    assert speicher.akte_schreiben("person", b, "Über B.", n[:1])["vorschlag"] == "abgelehnt"
    assert not _hat_akte(speicher, b)  # auch ohne geltende Akte kommt der abgelehnte Text nicht wieder
    speicher.akte_schreiben("person", b, "Neu über B.", n[:1])
    assert speicher.akte("person", b)["text"] == "Neu über B."


@pytest.mark.parametrize("zurueckgenommen", [False, True])
def test_kette_laesst_niemandem_fremden_text(monat, zurueckgenommen):
    """C geht in A auf, A in B (ohne Akte); „Stimmt nicht“ an B, dann beides getrennt: Cs Text gilt nur bei C."""
    speicher, _ = monat
    n = _sichtbar(speicher)
    a, b = _zwei(speicher)
    c = next(p["id"] for p in speicher.personen(fuer_claude=True) if p["id"] not in (a, b))
    speicher.akte_schreiben("person", c, "Über C.", n[:1])
    speicher.akte_schreiben("person", a, "Über A.", n[:1])
    erste = speicher.personen_zusammenfuehren(a, c)["zusammenfuehrung"]
    zweite = speicher.personen_zusammenfuehren(b, a)["zusammenfuehrung"]
    speicher.akte_zurueck("person", b)
    if zurueckgenommen:
        speicher.akte_zurueck_aufheben("person", b)
    speicher.zusammenfuehrung_zuruecknehmen(zweite)
    speicher.zusammenfuehrung_zuruecknehmen(erste)
    assert speicher.akte("person", c)["text"] == "Über C." and not _hat_akte(speicher, b)
    if zurueckgenommen:
        assert speicher.akte("person", a)["text"] == "Über A."
    else:
        assert not _hat_akte(speicher, a)


def test_hinweis_rueckgaengig_nach_zurueckgenommener_ablehnung(monat):
    speicher, _ = monat
    n, p = _sichtbar(speicher), _person(speicher)
    speicher.akte_schreiben("person", p, ALT, n[:1])
    h = _uebernommen(speicher, p, "akte", NEU, n[:2])
    for _ in range(2):  # auch mehrmals hin und her
        speicher.akte_zurueck("person", p)
        speicher.akte_zurueck_aufheben("person", p)
    speicher.hinweis_rueckgaengig(h)
    akte = speicher.akte("person", p)
    assert (akte["text"], akte["belege"]) == (ALT, n[:1])
    assert speicher.person(p)["hinweis"]["entscheidung"] == ""  # der Vorschlag wartet wieder
    speicher.hinweis_uebernehmen(h)
    assert speicher.akte("person", p)["text"] == NEU


def test_hinweis_rueckgaengig_nicht_bei_abgelehntem_oder_geaendertem_text(monat):
    speicher, _ = monat
    n, p = _sichtbar(speicher), _person(speicher)
    speicher.akte_schreiben("person", p, ALT, n[:1])
    h = _uebernommen(speicher, p, "akte", NEU, n[:1])
    speicher.akte_zurueck("person", p)
    with pytest.raises(Fehler, match="hinweis_geaendert"):
        speicher.hinweis_rueckgaengig(h)
    speicher.akte_zurueck_aufheben("person", p)
    speicher.akte_aendern("person", p, "Von mir.")
    with pytest.raises(Fehler, match="hinweis_geaendert"):
        speicher.hinweis_rueckgaengig(h)
    assert speicher.akte("person", p)["text"] == "Von mir."


def test_hinweis_am_vorgang_rueckgaengig_nach_zurueckgenommener_ablehnung(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    v = _vorgang(speicher, n)
    speicher.akte_schreiben("vorgang", v, ALT, n[:1])
    speicher.db.execute("UPDATE akten SET stand = 'ersetzt' WHERE vorgang_id = ?", (v,))  # früher eine Akte, jetzt keine geltende
    h = speicher.vorgang_hinweis_geben(v, "Bitte ergänzen.")["id"]
    speicher.vorgang_hinweis_vorschlagen(h, "stand", text=NEU, belege=n[:1])
    speicher.hinweis_antworten(h, "Vorschlag liegt da.")
    speicher.hinweis_lauf(h, True, JETZT)
    speicher.hinweis_uebernehmen(h)
    speicher.akte_zurueck("vorgang", v)
    speicher.akte_zurueck_aufheben("vorgang", v)
    speicher.hinweis_rueckgaengig(h)
    assert not speicher.db.execute("SELECT 1 FROM akten WHERE vorgang_id = ? AND stand = 'gilt'", (v,)).fetchone()
