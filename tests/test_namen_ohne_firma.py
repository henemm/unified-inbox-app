"""Personennamen ohne angehängten Firmennamen (#747): die Regel, neue Personen, der Bestand und die Grenzen. Alle Daten sind erfunden."""
import time

import pytest

from inbox import regeln
from test_personen import mail, person_von, welt  # noqa: F401 – Fixture

HOF = ["Lindenhof Bildungswerk e.V."]


@pytest.mark.parametrize("name, firmen, adressen, erwartet", [
    ("Mira Beispiel | Lindenhof e.V.", [], ["m.beispiel@anders.example"], "Mira Beispiel"),  # Rechtsform genügt
    ("Mira Beispiel | Lindenhof", [], ["m.beispiel@lindenhof.example"], "Mira Beispiel"),
    ("Mira Beispiel – Lindenhof Nord", [], ["m.beispiel@lindenhof.example"], "Mira Beispiel"),
    ("Mira Beispiel- Lindenhof Bildungswerk Nord", HOF, [], "Mira Beispiel"),
    ("Mira Beispiel @ Lindenhof", HOF, [], "Mira Beispiel"),
    ("Mira Beispiel bei Lindenhof", HOF, [], "Mira Beispiel"),
    ("'Mira Beispiel' via Lindenhof", HOF, [], "Mira Beispiel"),
    ("Beispiel, Mira (Grün Blau)", [], ["mira.beispiel@gruenblau.example"], "Beispiel, Mira"),
    ("Prof. Dr. Mira Beispiel (notar)", ["Notar Kern und Partner"], ["beispiel@notar.example"], "Prof. Dr. Mira Beispiel"),
    ("Tom Muster, Muster Dachbau GmbH", [], ["tom.muster@dach.example"], "Tom Muster"),
    ("Tom Muster Lindenhof e.V.", HOF, ["t.muster@lindenhof.example"], "Tom Muster"),
    ("Tom Muster Luma Leben", ["Luma Leben"], ["muster@post.example"], "Tom Muster"),
    ("Anna Müller-Lüdenscheidt | Lindenhof e.V.", [], [], "Anna Müller-Lüdenscheidt"),
])
def test_der_firmenzusatz_faellt_weg(name, firmen, adressen, erwartet):
    assert regeln.ohne_firmenzusatz(name, firmen, adressen) == erwartet
    assert regeln.ohne_firmenzusatz(erwartet, firmen, adressen) == erwartet  # ein zweiter Lauf ändert nichts


@pytest.mark.parametrize("name, firmen, adressen", [
    ("Anna Müller-Lüdenscheidt", ["Lüdenscheidt GmbH"], ["a@luedenscheidt.example"]),
    ("Lina Kern - Kirkman", [], ["lina@kirkman.example"]),  # Doppelname mit Leerzeichen
    ("Steffi Muster (Albrecht)", ["Albrecht Bau"], ["s.muster@albrecht-bau.example"]),  # Geburtsname
    ("Steffi Muster (Albrecht)", ["Albrecht"], ["s.albrecht@albrecht.example"]),
    ("Beispiel, Mira", ["Mira"], ["mira@mira.example"]),
    ("Meier Schulz, Anna Lindenhof", HOF, ["anna@lindenhof.example"]),
    ("Lina Kern - Kirkman | Lindenhof", HOF, []),
    ("Dr. Beispiel | Lindenhof e.V.", HOF, []),  # kein voller Name übrig
    ("Lindenhof e.V.", HOF, []),
    ("Lindenhof Bildungswerk | Lindenhof e.V.", HOF, []),
    ("Service-Team | Lindenhof e.V.", HOF, []),
    ("Kundenservice Nord | Lindenhof e.V.", HOF, []),
    ("Mira | Lindenhof e.V.", HOF, []),
    ("| Lindenhof e.V.", HOF, []),
    ("Mira Beispiel | Töpferkurse", HOF, ["mira@anders.example"]),  # nicht erkennbar eine Firma
    ("Mira Beispiel (Nachbarin)", HOF, []),
    ("Mira Beispiel (Münster)", ["Kern Münster e.V."], []),
    ("Mira Beispiel | Lindenhof e.V.", HOF, ["info@lindenhof.example"]),  # Sammeladresse
    ("Karl Heinz Peter Muster", ["Peter Muster"], ["k.muster@petermuster.example"]),  # die Firma heißt wie er
    ("mira@lindenhof.example", HOF, ["mira@lindenhof.example"]),
    ("Steffi Muster (geb. Albrecht)", ["Albrecht"], ["s.muster@albrecht.example"]),
    ("Steffi Muster (née Albrecht)", ["Albrecht Bau"], ["s.muster@albrecht.example"]),
    ("Lina Kern - van Kirk", [], ["lina@kirk.example"]),
    ("Lina Kern (Mutter von Tom Weber)", [], ["lina@weber.example"]),
    ("Anna Maria Muster GmbH", ["Muster GmbH"], ["am@muster.example"]),
    ("Karl Peter Schmidt Meyer", ["Schmidt & Meyer"], ["kp@firma.example"]),
    ("Lina Kern | Hans", [], ["lina@hansemann.example"]),
    ("Meier Schulz, Se Young", [], []),
    ("Kim Min (Se Ri)", [], []),
    ("Anna Schmidt - AG Jugend", [], []),
    ("Li Na Bei Wang", [], ["lina@wang.example"]),
    ("Autohaus Beispiel - Beispiel GmbH", [], []),
    ("Stadtwerke Musterstadt | Kundencenter GmbH", [], []),
    ("Oliver von Lindenhof", HOF, ["oliver@lindenhof.example"]),
    ("", HOF, []),
])
def test_im_zweifel_bleibt_der_name(name, firmen, adressen):
    assert regeln.ohne_firmenzusatz(name, firmen, adressen) == name


@pytest.mark.parametrize("zeichen", [".", "-", "'", " ", "|", "(", "a", "a.", ", "])
def test_ein_boeswilliger_name_haelt_nichts_auf(zeichen):
    beginn = time.perf_counter()
    for ende in ("1 | Lindenhof e.V.", "1 Lindenhof", ""):
        regeln.ohne_firmenzusatz("Tom M" + zeichen * 180 + ende, HOF, ["t@lindenhof.example"])
    assert time.perf_counter() - beginn < 0.5


def alt_anlegen(s, konto, wert, name):
    """Eine Person aus der Zeit vor der Regel."""
    mail(s, konto, wert, name=name)
    p = person_von(s, wert)["id"]
    s.db.execute("UPDATE personen SET name = ?, namensschluessel = namensschluessel(?) WHERE id = ?", (name, name, p))
    return p


def test_neue_person_ohne_zusatz_und_der_quellname_bleibt(welt):
    s, konten = welt
    mail(s, konten["mail"], "m.beispiel@lindenhof.example", name="Mira Beispiel | Lindenhof e.V.")
    p = person_von(s, "m.beispiel@lindenhof.example")
    assert p["name"] == "Mira Beispiel" and p["kennungen"][0]["name"] == "Mira Beispiel | Lindenhof e.V."


def test_spaeter_genannter_name_ohne_zusatz(welt):
    s, konten = welt
    mail(s, konten["mail"], "m.beispiel@lindenhof.example")
    mail(s, konten["mail"], "m.beispiel@lindenhof.example", name="Mira Beispiel | Lindenhof e.V.")
    assert person_von(s, "m.beispiel@lindenhof.example")["name"] == "Mira Beispiel"


def test_bestand_wird_einmal_bereinigt(welt):
    s, konten = welt
    p = alt_anlegen(s, konten["mail"], "m.beispiel@lindenhof.example", "Mira Beispiel | Lindenhof e.V.")
    assert s.namen_bereinigen() == {"bereinigt": 1} and s.person(p)["name"] == "Mira Beispiel"
    v = s.db.execute("SELECT wer, angaben FROM verlauf WHERE gegenstand_id = ? AND art = 'umbenannt'", (p,)).fetchone()
    assert v["wer"] == "dienst" and "Lindenhof e.V." in v["angaben"]
    stand = s.stand()
    assert s.namen_bereinigen() == {"bereinigt": 0} and s.stand() == stand


def test_erst_die_spaeter_angelegte_firma_macht_den_zusatz_erkennbar(welt):
    s, konten = welt
    mail(s, konten["mail"], "tom.muster@post.example", name="Tom Muster Luma Leben")
    p = person_von(s, "tom.muster@post.example")["id"]
    assert s.namen_bereinigen() == {"bereinigt": 0}
    f = s.firma_anlegen({"name": "Luma", "personen": [{"person": p}]})["firma"]["id"]
    assert s.namen_bereinigen() == {"bereinigt": 0}
    s.firma_umbenennen(f, "Luma Leben")
    assert s.namen_bereinigen() == {"bereinigt": 1} and s.firma(f)["personen"][0]["name"] == "Tom Muster"


def test_namen_des_betreibers_bleiben(welt):
    s, konten = welt
    a = alt_anlegen(s, konten["mail"], "m.beispiel@lindenhof.example", "Mira Beispiel")
    s.person_aendern(a, {"name": "Mira Beispiel | Lindenhof e.V."})
    b = s.person_anlegen({"name": "Tom Muster | Lindenhof e.V."})["id"]
    assert s.namen_bereinigen() == {"bereinigt": 0}
    assert s.person(a)["name"].endswith("e.V.") and s.person(b)["name"].endswith("e.V.")


def test_nicht_fuer_claude_wird_bereinigt_und_bleibt_verborgen(welt):
    s, konten = welt
    p = alt_anlegen(s, konten["mail"], "m.beispiel@lindenhof.example", "Mira Beispiel | Lindenhof e.V.")
    s.person_aendern(p, {"nicht_fuer_claude": True})
    assert s.namen_bereinigen() == {"bereinigt": 1}
    assert s.person(p)["nicht_fuer_claude"] and p not in {x["id"] for x in s.personen(fuer_claude=True)}


def test_gleiche_namen_fuehren_nichts_zusammen(welt):
    s, konten = welt
    a = alt_anlegen(s, konten["mail"], "m.beispiel@lindenhof.example", "Mira Beispiel | Lindenhof e.V.")
    b = alt_anlegen(s, konten["mail"], "mira@privat.example", "Mira Beispiel")
    assert s.namen_bereinigen() == {"bereinigt": 1}
    assert s.sichere_zusammenfuehren() == {"zusammengefuehrt": 0}
    assert s.person(a)["name"] == s.person(b)["name"]
    assert [v["grund"] for v in s.vorschlaege()] == ["gleicher_name"]  # wie sonst: nur ein Vorschlag


def test_auch_wer_in_einer_anderen_person_aufging(welt):
    s, konten = welt
    a = alt_anlegen(s, konten["mail"], "m.beispiel@lindenhof.example", "Mira Beispiel")
    b = alt_anlegen(s, konten["mail"], "mira.beispiel@lindenhof.example", "Mira Beispiel | Lindenhof")
    s.personen_zusammenfuehren(a, b)
    s.namen_bereinigen()
    assert s.db.execute("SELECT name FROM personen WHERE id = ?", (b,)).fetchone()[0] == "Mira Beispiel"


def test_titel_eines_direkten_chats_ohne_zusatz(welt):
    s, konten = welt
    s.rohnachricht_aufnehmen(konten["whatsapp"], {
        "kennung": "x1", "unterhaltung": {"kennung": "c1", "titel": "Mira Beispiel | Lindenhof e.V.", "art": "direkt"}, "zeit": "2026-11-04T10:00:00+01:00",
        "richtung": "eingehend", "von": {"art": "telefon", "wert": "+4917604069035", "name": "Mira Beispiel | Lindenhof e.V."}, "text": "Hallo Garten"})
    u = s.unterhaltungen()["unterhaltungen"][0]
    assert u["titel"] == "Mira Beispiel"
    assert s.personenverlauf(u["id"])["unterhaltungen"][0]["titel"] == "Mira Beispiel"
    assert s.suche("Garten")["treffer"][0]["unterhaltung"]["titel"] == "Mira Beispiel"
    assert s._dran_beleg(1)[1]["von"] == "Mira Beispiel"
    assert s.db.execute("SELECT titel FROM unterhaltungen").fetchone()[0].endswith("e.V.")


def test_titel_mit_einem_laengeren_namen_bleibt(welt):
    s, konten = welt
    mail(s, konten["mail"], "a.mueller@post.example", name="Anna Müller")
    s.rohnachricht_aufnehmen(konten["whatsapp"], {
        "kennung": "x1", "unterhaltung": {"kennung": "c1", "titel": "Anna Müller-Lüdenscheidt", "art": "direkt"}, "zeit": "2026-11-04T10:00:00+01:00",
        "richtung": "eingehend", "von": {"art": "telefon", "wert": "+4917604069035", "name": "Anna Müller-Lüdenscheidt"}, "text": "Hallo"})
    s.personen_zusammenfuehren(person_von(s, "a.mueller@post.example")["id"], person_von(s, "+4917604069035")["id"])
    assert "Anna Müller-Lüdenscheidt" in {u["titel"] for u in s.unterhaltungen()["unterhaltungen"]}
