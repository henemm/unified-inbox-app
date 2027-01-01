"""Sichere Fälle führt der Dienst selbst zusammen (#361, Teil 2, ADR 0004 Grundsatz 9 in der Fassung vom 27.12.2026).

Regel: gleicher Name und ein harter Beleg. Hart ist: Eine Person nennt in einer eigenen Nachricht die Mailadresse, das
LinkedIn-Profil (`linkedin.com/in/…`) oder in der Signatur die Nummer der anderen; oder beide schreiben von derselben
Firmen-Domain (keine Freemail) mit einem Wort des Namens in beiden Adressen; oder beide Adressen sind dasselbe Postfach
(Zusatz hinter „+“). Alles andere bleibt ein Vorschlag. Alle Daten sind erfunden.
"""
from test_linkedin_abgleich import li_chat
from test_personen import fehler, mail, mehmet, person_von, welt  # noqa: F401 – welt und mehmet sind Fixtures

SVENJA_BUERO, SVENJA_PRIVAT, SVENJA_PROFIL = "svenja@thal-statik.example", "svenja.thal@mailpost.example", "svenja-thal-erfunden"


def offene_paare(s) -> set[frozenset]:
    return {frozenset(p["id"] for p in v["personen"]) for v in s.vorschlaege()}


def eine_person(s, *werte) -> bool:
    return len({person_von(s, w)["id"] for w in werte}) == 1


def test_nennt_die_adresse_der_anderen_in_einer_eigenen_nachricht(welt):
    s, konten = welt
    mail(s, konten["mail"], SVENJA_BUERO, "Anbei die Statik.", name="Svenja Thal")
    beleg = mail(s, konten["mail"], SVENJA_PRIVAT, "Bitte ab jetzt an meine Büroadresse: <" + SVENJA_BUERO.upper() + ">.", name="Svenja Thal")
    assert offene_paare(s)
    ergebnis = s.sichere_zusammenfuehren()
    assert ergebnis == {"zusammengefuehrt": 1}
    assert eine_person(s, SVENJA_BUERO, SVENJA_PRIVAT) and not offene_paare(s)
    (m,) = person_von(s, SVENJA_BUERO)["zusammengefuehrt"]
    assert (m["wer"], m["grund"], [b["id"] for b in m["belege"]]) == ("dienst", "nennt", [beleg["nachricht"]])
    assert set(m["belege"][0]) == {"id", "zeit", "unterhaltung", "kanal"}  # die Seite verweist auf die Unterhaltung
    assert s.sichere_zusammenfuehren() == {"zusammengefuehrt": 0}  # ein zweiter Lauf ändert nichts


def test_nennt_das_linkedin_profil_in_der_signatur(welt):
    s, konten = welt
    konto = s.konto_anlegen({"kanal": "linkedin", "kurzname": "linkedin", "bezeichnung": "LinkedIn"})["id"]
    li_chat(s, konto, SVENJA_PROFIL, "Svenja Thal")
    beleg = mail(s, konten["mail"], SVENJA_BUERO, "Gruß\nSvenja Thal\nhttps://www.linkedin.com/in/" + SVENJA_PROFIL + "/", name="Svenja Thal")
    assert s.sichere_zusammenfuehren() == {"zusammengefuehrt": 1}
    assert eine_person(s, SVENJA_BUERO, SVENJA_PROFIL)
    assert [b["id"] for b in person_von(s, SVENJA_PROFIL)["zusammengefuehrt"][0]["belege"]] == [beleg["nachricht"]]


def test_signatur_nennt_die_nummer_und_der_name_ist_gleich(mehmet):
    s, _ = mehmet
    assert s.sichere_zusammenfuehren() == {"zusammengefuehrt": 1}
    assert eine_person(s, "mehmet@yilmaz-elektro.example", "+4917604069035")
    assert person_von(s, "+4917604069035")["zusammengefuehrt"][0]["grund"] == "nennt"


def test_firmenadresse_mit_dem_namen_ist_nur_ein_vorschlag(welt):
    """#467: Vater und Sohn gleichen Namens im selben Betrieb haben Firmenadressen mit dem Namen darin; die Regel „firma“
    führt sie nicht mehr selbst zusammen, das Paar bleibt ein Vorschlag, den Claude beurteilt."""
    s, konten = welt
    mail(s, konten["mail"], "karin.oswald@oswald-bau.example", name="Karin Oswald")
    mail(s, konten["mail"], "k.oswald@oswald-bau.example", name="Karin Oswald")
    vorher = offene_paare(s)
    assert len(vorher) == 1
    assert s.sichere_zusammenfuehren() == {"zusammengefuehrt": 0}
    assert not eine_person(s, "karin.oswald@oswald-bau.example", "k.oswald@oswald-bau.example") and offene_paare(s) == vorher


def test_zweifel_bleiben_vorschlaege(welt):
    s, konten = welt
    mail(s, konten["mail"], "max@lindenhof-bau.example", name="Lindenhof Bau")  # Firmenname als Anzeigename: zwei Mitarbeiter
    mail(s, konten["mail"], "niklas@lindenhof-bau.example", name="Lindenhof Bau")
    mail(s, konten["mail"], "t.becker@stadtwerke-lindenau.example", name="Thomas Becker")  # nur der Name
    mail(s, konten["mail"], "thomas.becker@gmx.de", name="Thomas Becker", text="Gruß, thomas.becker@gmx.de")  # nennt nur sich selbst
    mail(s, konten["mail"], "laden+eins@shopdienst.example", name="Laden Eins")  # gleiches Postfach, anderer Name
    mail(s, konten["mail"], "laden+zwei@shopdienst.example", name="Laden Zwei", text="Kopie an laden+eins@shopdienst.example")
    vorher = offene_paare(s)
    assert len(vorher) == 3
    assert s.sichere_zusammenfuehren() == {"zusammengefuehrt": 0}
    assert offene_paare(s) == vorher


def test_adresse_nur_als_teil_einer_anderen_zaehlt_nicht(welt):
    s, konten = welt
    mail(s, konten["mail"], SVENJA_BUERO, name="Svenja Thal")
    mail(s, konten["mail"], SVENJA_PRIVAT, "Schreib an assistenz-" + SVENJA_BUERO + " oder " + SVENJA_BUERO + "x.example", name="Svenja Thal")
    assert s.sichere_zusammenfuehren() == {"zusammengefuehrt": 0} and offene_paare(s)


def test_zusatzadressen_der_eigenen_adresse_werden_nie_zusammengefuehrt(welt):  # die sind der Betreiber selbst (#368)
    s, konten = welt
    s.db.execute("UPDATE kennungen SET eigen = 0 WHERE wert = 'robin@keller.example'")  # wie vor #368: sie wurden Personen
    mail(s, konten["mail"], "robin+shop@keller.example", name="Robin Keller")
    mail(s, konten["mail"], "robin+bahn@keller.example", name="Robin Keller", text="Weiter an robin+shop@keller.example")
    s.db.execute("UPDATE kennungen SET eigen = 1 WHERE wert = 'robin@keller.example'")
    assert offene_paare(s)
    assert s.sichere_zusammenfuehren() == {"zusammengefuehrt": 0}


def test_getrennt_kommt_nie_wieder(welt):
    s, konten = welt
    mail(s, konten["mail"], SVENJA_BUERO, name="Svenja Thal")
    mail(s, konten["mail"], SVENJA_PRIVAT, "Büro: " + SVENJA_BUERO, name="Svenja Thal")
    s.sichere_zusammenfuehren()
    m = person_von(s, SVENJA_BUERO)["zusammengefuehrt"][0]
    s.zusammenfuehrung_zuruecknehmen(m["id"])
    mail(s, konten["mail"], SVENJA_PRIVAT, "Noch einmal: " + SVENJA_BUERO, name="Svenja Thal")
    s.personen_abgleichen()
    assert s.sichere_zusammenfuehren() == {"zusammengefuehrt": 0}
    assert not eine_person(s, SVENJA_BUERO, SVENJA_PRIVAT) and not offene_paare(s)


def test_der_betreiber_fuehrt_weiter_ohne_grund_zusammen(mehmet):
    s, _ = mehmet
    (v,) = {frozenset(p["id"] for p in x["personen"]): x for x in s.vorschlaege()}.values()
    s.vorschlag_entscheiden(v["id"], True)
    (m,) = person_von(s, "+4917604069035")["zusammengefuehrt"]
    assert (m["wer"], m["grund"], m["belege"]) == ("ich", "", [])


def test_zitat_und_weitergeleiteter_kopf_zaehlen_nicht(welt):  # Prüfung durch Teilagenten: nur eigener Text ist ein Beleg
    s, konten = welt
    mail(s, konten["mail"], SVENJA_BUERO, name="Svenja Thal")
    mail(s, konten["mail"], SVENJA_PRIVAT, "Danke!\n\n> Von: Svenja Thal <" + SVENJA_BUERO + ">\n> Hallo", name="Svenja Thal")
    mail(s, konten["mail"], SVENJA_PRIVAT, "Siehe unten.\n\nAm 3. Nov. schrieb Svenja Thal <" + SVENJA_BUERO + ">:\nHallo", name="Svenja Thal")
    mail(s, konten["mail"], SVENJA_PRIVAT, "Zur Info\n\n-----Ursprüngliche Nachricht-----\nVon: " + SVENJA_BUERO + "\nText", name="Svenja Thal")
    mail(s, konten["mail"], SVENJA_PRIVAT, "Zur Info\nFrom: Svenja Thal <" + SVENJA_BUERO + ">\nSent: Monday", name="Svenja Thal")
    assert s.sichere_zusammenfuehren() == {"zusammengefuehrt": 0} and offene_paare(s)


def test_verworfen_gilt_auch_nach_einer_zusammenfuehrung(welt):  # Prüfung durch Teilagenten
    s, konten = welt
    mail(s, konten["mail"], "anna@weiss-statik.example", name="Anna Weiss")
    mail(s, konten["mail"], "anna.weiss@mailpost.example", name="Anna Weiss")
    mail(s, konten["mail"], "anna.weiss@post-dienst.example", name="Anna Weiss")
    eins, zwei, drei = (person_von(s, w)["id"] for w in ("anna@weiss-statik.example", "anna.weiss@mailpost.example",
                                                         "anna.weiss@post-dienst.example"))
    v = next(v for v in s.vorschlaege() if {p["id"] for p in v["personen"]} == {zwei, drei})
    s.vorschlag_entscheiden(v["id"], False)  # der Betreiber: zwei und drei sind verschieden
    mail(s, konten["mail"], "anna.weiss@mailpost.example", "Büro: anna@weiss-statik.example", name="Anna Weiss")
    mail(s, konten["mail"], "anna.weiss@post-dienst.example", "Büro: anna@weiss-statik.example", name="Anna Weiss")
    assert s.sichere_zusammenfuehren() == {"zusammengefuehrt": 1}  # eins mit zwei; drei nicht, weil zwei und drei verworfen sind
    assert person_von(s, "anna.weiss@mailpost.example")["id"] == eins
    assert person_von(s, "anna.weiss@post-dienst.example")["id"] == drei


def test_liste_der_letzten_14_tage_nennt_nur_was_der_dienst_tat(welt):  # Seite Personen, Entwurf A
    s, konten = welt
    mail(s, konten["mail"], SVENJA_BUERO, name="Svenja Thal")
    mail(s, konten["mail"], SVENJA_PRIVAT, "Büro: " + SVENJA_BUERO, name="Svenja Thal")
    mail(s, konten["mail"], "k.oswald@oswald-bau.example", name="Karin Oswald")
    mail(s, konten["mail"], "karin.oswald@mailpost.example", name="Karin Oswald")
    assert s.sichere_zusammenfuehren() == {"zusammengefuehrt": 1}
    v = next(iter(s.vorschlaege()))
    s.vorschlag_entscheiden(v["id"], True)  # Karin Oswald führt der Betreiber selbst zusammen: nicht in der Liste
    svenja = person_von(s, SVENJA_BUERO)
    (z,) = s.zusammenfuehrungen()
    assert z == {"id": svenja["zusammengefuehrt"][0]["id"], "am": svenja["zusammengefuehrt"][0]["am"], "wer": "dienst", "grund": "nennt", "text": "",
                 "person": {"id": svenja["id"], "name": "Svenja Thal", "arten": ["mail"]}}
    assert s.zusammenfuehrungen(fuer_claude=True) == []
    s.db.execute("UPDATE zusammenfuehrungen SET am = '2026-01-01T08:00:00Z'")  # älter als 14 Tage
    assert s.zusammenfuehrungen() == []
    s.db.execute("UPDATE zusammenfuehrungen SET am = ?", (svenja["zusammengefuehrt"][0]["am"],))
    s.zusammenfuehrung_zuruecknehmen(z["id"])
    assert s.zusammenfuehrungen() == []  # zurückgenommen
