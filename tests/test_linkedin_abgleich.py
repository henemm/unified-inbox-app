"""Abgleich von Personen mit LinkedIn-Kontakten (Issue #36, docs/specs/fast/linkedin-abgleich.md).

Die Kennungen AC-… verweisen auf diese Spec. Alle Namen, Profile, Adressen und Inhalte sind erfunden.
Die Regel selbst (genau, ähnlich) prüft tests/test_regeln.py; hier geht es um Speicher, Anzeige und Entscheiden.
"""
import pytest

from inbox import regeln, speicher as speicher_modul, texte
from inbox.regeln import Fehler
from inbox.speicher import Speicher
from test_abruf_linkedin import lauf, li, server  # noqa: F401  (Ersatz-Abruf und seine Fixtures)

ERIKA, ERIKA_PROFIL = "Erika Musterfrau", "erika-musterfrau-123"
ERIKA_MAIL = "erika@musterfrau-holzbau.example"
MAX, MAX_PROFIL = "Max Mustermann", "max-mustermann-456"
HANDELNDE = ("claude", "dienst", "", None)
ZEILEN = ("personen", "kennungen", "vorschlaege", "linkedin_kontakte", "linkedin_abgelehnt", "nachrichten", "beteiligte", "unterhaltungen")


def fehler(code):
    return pytest.raises(Fehler, match=f"^{code}$")


def inhalt(s: Speicher, tabellen=None, ohne=()) -> dict:
    """Zeilen der genannten (oder aller) Tabellen, zum Vergleich „hat sich etwas geändert?“."""
    alle = [z[0] for z in s.db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'volltext_%'")]
    return {t: sorted((tuple(z) for z in s.db.execute(f"SELECT * FROM {t}")), key=repr)
            for t in (tabellen or alle) if t not in ohne}


_nr = iter(range(1, 100_000))


def mail(s, konto, von, name="", text="Hallo", kennung=None, zeit="2026-06-01T10:00:00Z"):
    nr = next(_nr)
    return s.rohnachricht_aufnehmen(konto, {
        "kennung": kennung or f"<abgleich-{nr}@test.example>", "unterhaltung": {"kennung": f"faden-{kennung or nr}", "art": "direkt"},
        "zeit": zeit, "von": {"art": "mail", "wert": von, "name": name}, "an": [{"art": "mail", "wert": "robin@keller.example"}],
        "betreff": "Betreff", "text": text})


def li_chat(s, konto, profil, name, text="Hallo über LinkedIn", zeit="2026-06-02T10:00:00Z"):
    nr = next(_nr)
    gegenueber = {"art": "linkedin", "wert": profil, "name": name}
    return s.rohnachricht_aufnehmen(konto, {
        "kennung": f"li-{nr}", "unterhaltung": {"kennung": f"li-faden-{profil}", "art": "direkt", "beteiligte": [gegenueber]},
        "zeit": zeit, "richtung": "eingehend", "von": gegenueber, "text": text})


def kontakte(s, konto, *eintraege):
    """Kontakte wie aus dem Abruf: (Name, Profil, Tag der Verbindung)."""
    s.linkedin_kontakte_aufnehmen(konto, {profil: (name, tag) for name, profil, tag in eintraege})


def person_von(s, wert) -> dict | None:
    z = s.db.execute("SELECT person_id FROM kennungen WHERE wert = ? AND stand IN ('sicher', 'bestaetigt')", (wert,)).fetchone()
    return s.person(z[0]) if z and z[0] else None


def konto_von(s, kanal) -> int:
    return next(k["id"] for k in s.konten() if k["kanal"] == kanal)


def treffer(s, person_id, fuer_claude=False) -> list[dict]:
    return s.person(person_id, fuer_claude=fuer_claude)["linkedin"]


def eintrag(profil, name, tag, stand, grund, mehrdeutig=False) -> dict:
    return {"profil": profil, "name": name, "verbunden_am": tag, "stand": stand, "grund": grund, "mehrdeutig": mehrdeutig,
            **({"adresse": "https://www.linkedin.com/in/" + profil} if stand == "bestaetigt" else {})}


def offene_paare(s, grund=None) -> set:
    return {(v["grund"], frozenset(p["id"] for p in v["personen"])) for v in s.vorschlaege() if grund in (None, v["grund"])}


def ohne(person: dict, *felder) -> dict:
    return {k: v for k, v in person.items() if k not in felder}


@pytest.fixture
def welt(speicher):
    """Ein Postfach und ein LinkedIn-Konto: (Speicher, Nummer des Postfachs, Nummer des LinkedIn-Kontos)."""
    post = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "Mail"})["id"]
    konto = speicher.konto_anlegen({"kanal": "linkedin", "kurzname": "linkedin", "bezeichnung": "LinkedIn"})["id"]
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    return speicher, post, konto


@pytest.fixture
def erika(welt):
    """Erika per Mail, als Kontakt ohne eigene Person: (Speicher, Nummer der Person, Nummer des LinkedIn-Kontos)."""
    s, post, konto = welt
    mail(s, post, ERIKA_MAIL, ERIKA)
    kontakte(s, konto, (ERIKA, ERIKA_PROFIL, "2024-05-03"), (MAX, MAX_PROFIL, "2023-01-15"))
    return s, person_von(s, ERIKA_MAIL)["id"], konto


@pytest.fixture
def erika_doppelt(welt):
    """Erika per Mail und per LinkedIn-Nachricht (eigene Person zum Profil): (Speicher, Person per Mail, Person per LinkedIn)."""
    s, post, konto = welt
    mail(s, post, ERIKA_MAIL, ERIKA)
    li_chat(s, konto, ERIKA_PROFIL, ERIKA)
    kontakte(s, konto, (ERIKA, ERIKA_PROFIL, "2024-05-03"))
    return s, person_von(s, ERIKA_MAIL)["id"], person_von(s, ERIKA_PROFIL)["id"]


# ---- AC-1: genau oder ähnlich zu genau einem Kontakt -------------------------------------------------------------------

def test_ac1_genauer_treffer_steht_als_vermutet_da(erika):
    s, person, _ = erika
    assert treffer(s, person) == [eintrag(ERIKA_PROFIL, ERIKA, "2024-05-03", "vermutet", "genau")]


@pytest.mark.parametrize("name_person, name_kontakt", [
    ("Erika Musterfrau (Holzbau)", ERIKA),  # Zusatz
    ("Erika Anna Musterfrau", ERIKA),  # zweiter Vorname
    (ERIKA, "Erika Anna Musterfrau"),
    ("Erika Müsterfrau", "Erika Muesterfrau"),  # ue statt ü
    ("Erika Muesterfrau", "Erika Müsterfrau"),
])
def test_ac1_aehnlicher_treffer(welt, name_person, name_kontakt):
    s, post, konto = welt
    mail(s, post, ERIKA_MAIL, name_person)
    kontakte(s, konto, (name_kontakt, ERIKA_PROFIL, "2024-05-03"), (MAX, MAX_PROFIL, "2023-01-15"))
    assert treffer(s, person_von(s, ERIKA_MAIL)["id"]) == [eintrag(ERIKA_PROFIL, name_kontakt, "2024-05-03", "vermutet", "aehnlich")]


def test_ac1_ohne_passenden_kontakt_bleibt_die_liste_leer(welt):
    s, post, konto = welt
    mail(s, post, "lea@beispiel-werkstatt.example", "Lea Beispiel")
    mail(s, post, "erika.musterfrau@holzbau.example")  # ohne Anzeigenamen: der Name aus der Adresse zählt (noch) nicht
    mail(s, post, "papa@familie.example", "Erika")  # ein einzelnes Wort ist kein Name zum Vergleichen
    kontakte(s, konto, (ERIKA, ERIKA_PROFIL, "2024-05-03"), ("Erika Berta Musterfrau", "erika-berta-musterfrau", ""))
    for wert in ("lea@beispiel-werkstatt.example", "erika.musterfrau@holzbau.example", "papa@familie.example"):
        assert treffer(s, person_von(s, wert)["id"]) == [], wert


# ---- AC-2: eine Vermutung ändert nichts ----------------------------------------------------------------------------------

def test_ac2_vermutung_aendert_die_person_nicht_und_legt_keine_an(welt):
    s, post, konto = welt
    mail(s, post, ERIKA_MAIL, ERIKA)
    person = person_von(s, ERIKA_MAIL)["id"]
    vorher, zeilen = ohne(s.person(person), "linkedin"), inhalt(s, ohne=("linkedin_kontakte", "stand"))
    kontakte(s, konto, (ERIKA, ERIKA_PROFIL, "2024-05-03"), ("Helga Beispiel", "helga-beispiel-777", "2022-02-02"))
    assert treffer(s, person)[0]["stand"] == "vermutet"
    assert ohne(s.person(person), "linkedin") == vorher
    assert inhalt(s, ohne=("linkedin_kontakte", "stand")) == zeilen  # keine Person, Kennung, Nachricht, Unterhaltung, kein Vorschlag
    assert [p["name"] for p in s.personen()] == [ERIKA] and s.vorschlaege() == []


# ---- AC-3: mehrere Treffer -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("namen, grund", [
    ((ERIKA, ERIKA), "genau"),  # zwei Kontakte mit demselben Namen
    (("Erika Anna Musterfrau", "Erika Musterfrau (Holzbau)"), "aehnlich"),
])
def test_ac3_mehrere_treffer_sind_alle_vermutet_und_mehrdeutig(welt, namen, grund):
    s, post, konto = welt
    mail(s, post, ERIKA_MAIL, ERIKA)
    person = person_von(s, ERIKA_MAIL)["id"]
    kontakte(s, konto, (namen[0], ERIKA_PROFIL, "2024-05-03"), (namen[1], "erika-musterfrau-789", "2021-07-01"))
    gefunden = sorted(treffer(s, person), key=lambda e: e["profil"])
    assert gefunden == [eintrag(ERIKA_PROFIL, namen[0], "2024-05-03", "vermutet", grund, mehrdeutig=True),
                        eintrag("erika-musterfrau-789", namen[1], "2021-07-01", "vermutet", grund, mehrdeutig=True)]
    assert [k["art"] for k in s.person(person)["kennungen"]] == ["mail"]  # keiner ist bevorzugt oder zugeordnet


def test_ac3_genau_und_aehnlich_gelten_beide(welt):
    # Anders als die Probe: ein genauer Treffer verdrängt einen ähnlichen nicht (Festlegung des Tech Leads).
    s, post, konto = welt
    mail(s, post, ERIKA_MAIL, ERIKA)
    kontakte(s, konto, (ERIKA, ERIKA_PROFIL, "2024-05-03"), ("Erika Anna Musterfrau", "erika-anna-musterfrau", "2021-07-01"))
    assert sorted(treffer(s, person_von(s, ERIKA_MAIL)["id"]), key=lambda e: e["profil"]) == [
        eintrag("erika-anna-musterfrau", "Erika Anna Musterfrau", "2021-07-01", "vermutet", "aehnlich", mehrdeutig=True),
        eintrag(ERIKA_PROFIL, ERIKA, "2024-05-03", "vermutet", "genau", mehrdeutig=True)]


# ---- AC-4:wiederholbar, Reihenfolge gleichgültig (mit dem Ersatz-Abruf) -------------------------------------------------

MAILS = (("<ida-1@test.example>", "ida.sommer@sommer-familie.example", "Ida Sommer"),
         ("<helene-1@test.example>", "helene@voss-planung.example", "Helene Voss"))


def mails(s, post):
    for kennung, von, name in MAILS:
        mail(s, post, von, name, kennung=kennung)


def zustand(s) -> tuple:
    """Personen (nach ihren Kennungen) mit ihren Treffern, dazu die offenen Vorschläge; unabhängig von Nummern."""
    def schluessel(nummer):
        return tuple(sorted((k["art"], k["wert"]) for k in s.person(nummer)["kennungen"]))
    personen = {schluessel(p["id"]): sorted(map(repr, treffer(s, p["id"]))) for p in s.personen()}
    vorschlaege = {(v["grund"], frozenset(schluessel(p["id"]) for p in v["personen"])) for v in s.vorschlaege()}
    return personen, vorschlaege


async def test_ac4_zweimal_abrufen_aendert_nichts_und_die_reihenfolge_ist_gleich(li, server, speicher):  # noqa: F811
    # Zuerst Mail, dann LinkedIn.
    erst_mail = speicher
    post = erst_mail.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "Mail"})["id"]
    mails(erst_mail, post)
    assert await lauf(li, erst_mail, li.konto_einrichten(erst_mail)) == ""
    # Zuerst LinkedIn, dann Mail.
    erst_li = Speicher(":memory:")
    try:
        assert await lauf(li, erst_li, li.konto_einrichten(erst_li)) == ""
        mails(erst_li, erst_li.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "Mail"})["id"])
        assert zustand(erst_mail) == zustand(erst_li)
    finally:
        erst_li.schliessen()
    # Was dabei herauskommt: Helene (Kontakt ohne Nachricht) vermutet; Ida hat ein Profil mit eigener Person, also auch ein Vorschlag.
    helene, ida_mail, ida_li = (person_von(erst_mail, w)["id"] for w in ("helene@voss-planung.example", "ida.sommer@sommer-familie.example", "ida-sommer"))
    assert treffer(erst_mail, helene) == [eintrag("helene-voss", "Helene Voss", "2020-02-29", "vermutet", "genau")]
    assert treffer(erst_mail, ida_mail) == [eintrag("ida-sommer", "Ida Sommer", "2024-05-03", "vermutet", "genau")]
    assert ("linkedin", frozenset({ida_mail, ida_li})) in offene_paare(erst_mail)
    # Noch einmal alles: dieselben Treffer, keine doppelten Vorschläge, keine neuen Zeilen.
    vorher, zeilen = zustand(erst_mail), inhalt(erst_mail, ZEILEN)
    assert await lauf(li, erst_mail, li.konto_einrichten(erst_mail)) == ""
    mails(erst_mail, post)
    erst_mail.personen_abgleichen()
    assert zustand(erst_mail) == vorher and inhalt(erst_mail, ZEILEN) == zeilen
    gruende = [(v["grund"], v["person_a"], v["person_b"]) for v in erst_mail.db.execute("SELECT * FROM vorschlaege")]
    assert len(gruende) == len(set(gruende))


def test_gleicher_bestand_sucht_keine_vorschlaege_neu(erika_doppelt, monkeypatch):
    """#490: Der stündliche Abruf bringt meist denselben Bestand. Dann sucht der Speicher keine Vorschläge neu; an der Instanz waren
    es sonst bei jedem Abruf und beim Start 379 Personen in rund 20 s, in denen der Dienst niemandem antwortete."""
    s, _, per_li = erika_doppelt
    konto = konto_von(s, "linkedin")
    gesucht = []
    echt = s._vorschlaege_suchen
    monkeypatch.setattr(s, "_vorschlaege_suchen", lambda person: gesucht.append(person) or echt(person))
    vorher = inhalt(s, ZEILEN)
    kontakte(s, konto, (ERIKA, ERIKA_PROFIL, "2024-05-03"))
    assert gesucht == [] and inhalt(s, ZEILEN) == vorher
    # Ändert sich ein Kontakt, wird nur für die Person seines Profils gesucht.
    kontakte(s, konto, ("Erika Musterfrau-Holz", ERIKA_PROFIL, "2024-05-03"), (MAX, MAX_PROFIL, "2023-01-15"))
    assert gesucht == [per_li]


def test_geaenderter_kontakt_bringt_den_vorschlag(welt):
    """#490: Bekommt ein Kontakt, dessen Profil schon eine Person hat, einen passenden Namen, kommt der Vorschlag mit dem Abruf."""
    s, post, konto = welt
    mail(s, post, ERIKA_MAIL, ERIKA)
    li_chat(s, konto, ERIKA_PROFIL, "E. M.")
    kontakte(s, konto, ("Jemand Anderes", ERIKA_PROFIL, "2024-05-03"))
    paar = frozenset({person_von(s, ERIKA_MAIL)["id"], person_von(s, ERIKA_PROFIL)["id"]})
    assert ("linkedin", paar) not in offene_paare(s)
    kontakte(s, konto, (ERIKA, ERIKA_PROFIL, "2024-05-03"))
    assert ("linkedin", paar) in offene_paare(s)


# ---- AC-5: „Ja“ ------------------------------------------------------------------------------------------------------------

def test_ac5_ja_ohne_eigene_person_ordnet_das_profil_zu(erika):
    s, person, _ = erika
    s.linkedin_entscheiden(person, ERIKA_PROFIL, True, wer="ich")
    nachher = s.person(person)
    assert nachher["linkedin"] == [eintrag(ERIKA_PROFIL, ERIKA, "2024-05-03", "bestaetigt", "eigen")]
    assert {(k["art"], k["wert"], k["stand"]) for k in nachher["kennungen"]} == {("mail", ERIKA_MAIL, "sicher"),
                                                                                ("linkedin", ERIKA_PROFIL, "bestaetigt")}
    assert len(s.personen()) == 1


def test_ac5_ja_mit_eigener_person_fuehrt_beide_zusammen(erika_doppelt):
    s, per_mail, per_li = erika_doppelt
    assert treffer(s, per_mail) == [eintrag(ERIKA_PROFIL, ERIKA, "2024-05-03", "vermutet", "genau")]
    assert treffer(s, per_li) == [eintrag(ERIKA_PROFIL, ERIKA, "2024-05-03", "bestaetigt", "eigen")]  # das eigene Profil, keine Vermutung
    assert ("linkedin", frozenset({per_mail, per_li})) in offene_paare(s)
    s.linkedin_entscheiden(per_mail, ERIKA_PROFIL, True, wer="ich")
    assert [p["id"] for p in s.personen()] == [per_mail]
    nachher = s.person(per_mail)
    assert nachher["kontakt"]["kanaele"] == ["linkedin", "mail"] and nachher["kontakt"]["unterhaltungen"] == 2
    assert ("linkedin", ERIKA_PROFIL) in {(k["art"], k["wert"]) for k in nachher["kennungen"]}
    assert nachher["linkedin"] == [eintrag(ERIKA_PROFIL, ERIKA, "2024-05-03", "bestaetigt", "eigen")]
    assert s.vorschlaege() == []


# ---- AC-6: „Nein“ gilt dauerhaft ---------------------------------------------------------------------------------------------

def test_ac6_nein_ohne_eigene_person_bleibt_auch_nach_neuem_abruf(erika):
    s, person, konto = erika
    s.linkedin_entscheiden(person, ERIKA_PROFIL, False, wer="ich")
    assert [(e["profil"], e["stand"]) for e in treffer(s, person)] == [(ERIKA_PROFIL, "abgelehnt")]
    assert [tuple(z) for z in s.db.execute("SELECT person_id, profil FROM linkedin_abgelehnt")] == [(person, ERIKA_PROFIL)]
    assert [k["art"] for k in s.person(person)["kennungen"]] == ["mail"]
    # Neuer Abruf, neue Mail, Nachholen: nichts wird wieder vermutet.
    kontakte(s, konto, (ERIKA, ERIKA_PROFIL, "2024-05-03"), (MAX, MAX_PROFIL, "2023-01-15"))
    mail(s, konto_von(s, "mail"), ERIKA_MAIL, ERIKA, "Noch eine Mail")
    s.personen_abgleichen()
    assert [(e["profil"], e["stand"]) for e in treffer(s, person)] == [(ERIKA_PROFIL, "abgelehnt")]


def test_ac6_nein_mit_eigener_person_verwirft_das_paar(erika_doppelt):
    s, per_mail, per_li = erika_doppelt
    s.linkedin_entscheiden(per_mail, ERIKA_PROFIL, False, wer="ich")
    paar = frozenset({per_mail, per_li})
    assert [(e["profil"], e["stand"]) for e in treffer(s, per_mail)] == [(ERIKA_PROFIL, "abgelehnt")]
    assert paar not in {p for _, p in offene_paare(s)}
    assert paar in {frozenset(p["id"] for p in v["personen"]) for v in s.vorschlaege(stand="verworfen")}
    assert len(s.personen()) == 2
    li_chat(s, konto_von(s, "linkedin"), ERIKA_PROFIL, ERIKA, "Noch eine Nachricht")
    s.personen_abgleichen()
    assert [(e["profil"], e["stand"]) for e in treffer(s, per_mail)] == [(ERIKA_PROFIL, "abgelehnt")]
    assert paar not in {p for _, p in offene_paare(s)} and len(s.personen()) == 2


def test_ac6_nein_bleibt_wenn_das_profil_spaeter_eine_eigene_person_bekommt(erika):
    s, person, konto = erika
    s.linkedin_entscheiden(person, ERIKA_PROFIL, False, wer="ich")
    li_chat(s, konto, ERIKA_PROFIL, ERIKA, "Erste Nachricht über LinkedIn")  # jetzt hat das Profil eine eigene Person
    s.personen_abgleichen()
    per_li = person_von(s, ERIKA_PROFIL)["id"]
    assert per_li != person
    assert [(e["profil"], e["stand"]) for e in treffer(s, person)] == [(ERIKA_PROFIL, "abgelehnt")]
    assert offene_paare(s, "linkedin") == set()
    # Ein späteres „Ja“ bleibt möglich: Es führt zusammen und hebt das „Nein“ auf.
    s.linkedin_entscheiden(person, ERIKA_PROFIL, True, wer="ich")
    assert [p["id"] for p in s.personen()] == [person]
    assert treffer(s, person) == [eintrag(ERIKA_PROFIL, ERIKA, "2024-05-03", "bestaetigt", "eigen")]
    assert s.db.execute("SELECT COUNT(*) FROM linkedin_abgelehnt").fetchone()[0] == 0


# ---- AC-7:jedes „Ja“ und „Nein“ ist umkehrbar -------------------------------------------------------------------------------

def test_ac7_ja_ohne_eigene_person_zuruecknehmen_macht_wieder_vermutet(erika):
    s, person, _ = erika
    s.linkedin_entscheiden(person, ERIKA_PROFIL, True, wer="ich")
    s.kennung_loesen(person, {"art": "linkedin", "wert": ERIKA_PROFIL})
    assert treffer(s, person) == [eintrag(ERIKA_PROFIL, ERIKA, "2024-05-03", "vermutet", "genau")]
    assert [k["art"] for k in s.person(person)["kennungen"]] == ["mail"] and len(s.personen()) == 1


def test_ac7_ja_mit_eigener_person_zuruecknehmen_trennt_und_lehnt_ab(erika_doppelt):
    s, per_mail, per_li = erika_doppelt
    vorher = {n: ohne(s.person(n), "linkedin", "vorschlaege") for n in (per_mail, per_li)}
    s.linkedin_entscheiden(per_mail, ERIKA_PROFIL, True, wer="ich")
    s.zusammenfuehrung_zuruecknehmen(s.person(per_mail)["zusammengefuehrt"][0]["id"])
    assert {n: ohne(s.person(n), "linkedin", "vorschlaege") for n in (per_mail, per_li)} == vorher
    # Wie jede zurückgenommene Zusammenführung: danach abgelehnt, auch nach dem Nachholen.
    s.personen_abgleichen()
    assert [(e["profil"], e["stand"]) for e in treffer(s, per_mail)] == [(ERIKA_PROFIL, "abgelehnt")]
    assert frozenset({per_mail, per_li}) not in {p for _, p in offene_paare(s)}
    # Ein späteres „Ja“ bleibt möglich.
    s.linkedin_entscheiden(per_mail, ERIKA_PROFIL, True, wer="ich")
    assert [p["id"] for p in s.personen()] == [per_mail]
    assert treffer(s, per_mail) == [eintrag(ERIKA_PROFIL, ERIKA, "2024-05-03", "bestaetigt", "eigen")]


def test_ac7_nein_ohne_eigene_person_wird_durch_ja_ersetzt(erika):
    s, person, _ = erika
    s.linkedin_entscheiden(person, ERIKA_PROFIL, False, wer="ich")
    s.linkedin_entscheiden(person, ERIKA_PROFIL, True, wer="ich")
    assert treffer(s, person) == [eintrag(ERIKA_PROFIL, ERIKA, "2024-05-03", "bestaetigt", "eigen")]
    assert s.db.execute("SELECT COUNT(*) FROM linkedin_abgelehnt").fetchone()[0] == 0
    # Und von dort zurück auf „vermutet“, nicht auf „abgelehnt“.
    s.kennung_loesen(person, {"art": "linkedin", "wert": ERIKA_PROFIL})
    assert treffer(s, person) == [eintrag(ERIKA_PROFIL, ERIKA, "2024-05-03", "vermutet", "genau")]


def test_ac7_nein_mit_eigener_person_wird_durch_ja_ersetzt(erika_doppelt):
    s, per_mail, per_li = erika_doppelt
    s.linkedin_entscheiden(per_mail, ERIKA_PROFIL, False, wer="ich")
    s.linkedin_entscheiden(per_mail, ERIKA_PROFIL, True, wer="ich")
    assert [p["id"] for p in s.personen()] == [per_mail]
    assert treffer(s, per_mail) == [eintrag(ERIKA_PROFIL, ERIKA, "2024-05-03", "bestaetigt", "eigen")]


# ---- AC-8: entscheiden darf nur der Betreiber ----------------------------------------------------------------------------

@pytest.mark.parametrize("fall", ["erika", "erika_doppelt"])
@pytest.mark.parametrize("ja", [True, False])
def test_ac8_nur_der_product_owner_entscheidet(request, fall, ja):
    s, person, _ = request.getfixturevalue(fall)
    stand, zeilen = s.stand(), inhalt(s)
    for wer in HANDELNDE:
        with fehler("nur_ich"):
            s.linkedin_entscheiden(person, ERIKA_PROFIL, ja, wer=wer)
    assert s.stand() == stand and inhalt(s) == zeilen
    assert treffer(s, person)[0]["stand"] == "vermutet"


# ---- AC-9: „Nicht für Claude“ gilt auch über einen Treffer hinweg ------------------------------------------------------------

@pytest.mark.parametrize("verborgen", [False, True])
def test_ac9_linkedin_angaben_eines_ausgenommenen_kontos_sieht_claude_nicht(speicher, verborgen):
    s = speicher
    post = s.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "Mail"})["id"]
    konto = s.konto_anlegen({"kanal": "linkedin", "kurzname": "linkedin", "bezeichnung": "LinkedIn", "nicht_fuer_claude": verborgen})["id"]
    mail(s, post, ERIKA_MAIL, ERIKA)
    kontakte(s, konto, (ERIKA, ERIKA_PROFIL, "2024-05-03"))
    person = person_von(s, ERIKA_MAIL)["id"]
    erwartet = [eintrag(ERIKA_PROFIL, ERIKA, "2024-05-03", "vermutet", "genau")]
    assert treffer(s, person) == erwartet  # mir zeigt er es immer
    assert treffer(s, person, fuer_claude=True) == ([] if verborgen else erwartet)
    s.linkedin_entscheiden(person, ERIKA_PROFIL, True, wer="ich")
    if verborgen:
        assert treffer(s, person, fuer_claude=True) == []
        assert ERIKA_PROFIL not in repr(s.person(person, fuer_claude=True))


def test_ac9_offener_linkedin_vorschlag_verbirgt_auch_die_andere_person(welt):
    s, post, konto = welt
    mail(s, post, ERIKA_MAIL, ERIKA)
    li_chat(s, konto, "erika-anna-musterfrau", "Erika Anna Musterfrau")  # ähnlich, nicht gleich: nur der Grund `linkedin`
    kontakte(s, konto, ("Erika Anna Musterfrau", "erika-anna-musterfrau", "2024-05-03"))
    per_mail, per_li = person_von(s, ERIKA_MAIL)["id"], person_von(s, "erika-anna-musterfrau")["id"]
    assert offene_paare(s) == {("linkedin", frozenset({per_mail, per_li}))}
    assert s.person(per_mail, fuer_claude=True)["id"] == per_mail
    s.person_aendern(per_li, {"nicht_fuer_claude": True})
    with fehler("unbekannt"):
        s.person(per_mail, fuer_claude=True)
    assert s.personen(fuer_claude=True) == [] and s.vorschlaege(fuer_claude=True) == []


# ---- AC-10: Text zum Grund, an der Quelle nur lesen --------------------------------------------------------------------------

def test_ac10_grund_linkedin_hat_einen_text_in_beiden_sprachen():
    assert "linkedin" in regeln.VORSCHLAG_GRUENDE
    for sprache in regeln.SPRACHEN:
        text = texte.KATALOGE[sprache].get("grund.linkedin", "")
        assert text.strip() and text != texte.KATALOGE[sprache]["grund.gleicher_name"], sprache
    assert texte.KATALOGE["de"]["grund.linkedin"] != texte.KATALOGE["en"]["grund.linkedin"]


async def test_ac10_abgleichen_und_entscheiden_ruft_an_der_quelle_nur_lesend_auf(li, server, speicher):  # noqa: F811
    post = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "Mail"})["id"]
    mails(speicher, post)
    assert await lauf(li, speicher, li.konto_einrichten(speicher)) == ""
    aufrufe = len(server.aufrufe)
    helene, ida = (person_von(speicher, w)["id"] for w in ("helene@voss-planung.example", "ida.sommer@sommer-familie.example"))
    speicher.linkedin_entscheiden(helene, "helene-voss", True, wer="ich")
    speicher.linkedin_entscheiden(ida, "ida-sommer", False, wer="ich")
    speicher.personen_abgleichen()
    assert len(server.aufrufe) == aufrufe  # Entscheiden und Abgleichen fragen LinkedIn nicht
    assert await lauf(li, speicher, li.konto_einrichten(speicher)) == ""
    assert {a["methode"] for a in server.aufrufe} == {"GET"} and {a["pfad"] for a in server.aufrufe} == {"/rest/memberSnapshotData", "/rest/memberChangeLogs"}


# ---- Stufe 5 an einer vorhandenen Datei der Stufe 4 ----------------------------------------------------------------------------

def test_stufe_5_kommt_zu_einer_vorhandenen_datei_der_stufe_4(tmp_path, monkeypatch):
    assert len(speicher_modul.SCHEMA) >= 5, "Stufe 5 (Abgleich mit LinkedIn) fehlt"
    pfad = str(tmp_path / "inbox.sqlite")
    with monkeypatch.context() as m:
        m.setattr(speicher_modul, "SCHEMA", speicher_modul.SCHEMA[:4])
        alt = Speicher(pfad)
        post = alt.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "Mail"})["id"]
        konto = alt.konto_anlegen({"kanal": "linkedin", "kurzname": "linkedin", "bezeichnung": "LinkedIn"})["id"]
        # Kontakte, wie sie der Abruf in Stufe 4 abgelegt hat (ohne Namensschlüssel).
        alt.db.executemany("INSERT INTO linkedin_kontakte (konto_id, profil, name, verbunden_am) VALUES (?, ?, ?, ?)",
                           [(konto, ERIKA_PROFIL, "Dr. Erika Musterfrau", "2024-05-03"), (konto, MAX_PROFIL, MAX, "")])
        assert alt.db.execute("PRAGMA user_version").fetchone()[0] == 4
        assert not alt.db.execute("SELECT 1 FROM sqlite_master WHERE name = 'linkedin_abgelehnt'").fetchone()
        alt.schliessen()
    neu = Speicher(pfad)
    try:
        assert neu.db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA)
        # Vorhandene Zeilen sind nachgefüllt, neue bekommen den Schlüssel beim Aufnehmen.
        kontakte(neu, konto, ("Lea Beispiel", "lea-beispiel-42", "2025-03-01"))
        assert {tuple(z) for z in neu.db.execute("SELECT profil, namensschluessel FROM linkedin_kontakte")} == {
            (ERIKA_PROFIL, "erika musterfrau"), (MAX_PROFIL, "max mustermann"), ("lea-beispiel-42", "beispiel lea")}
        spalten = {z[1] for z in neu.db.execute("PRAGMA table_info(linkedin_abgelehnt)")}
        assert {"person_id", "profil"} <= spalten
        mail(neu, post, ERIKA_MAIL, ERIKA)
        assert treffer(neu, person_von(neu, ERIKA_MAIL)["id"]) == [
            eintrag(ERIKA_PROFIL, "Dr. Erika Musterfrau", "2024-05-03", "vermutet", "genau")]
    finally:
        neu.schliessen()
    wieder = Speicher(pfad)  # ein zweites Öffnen ändert nichts mehr
    assert wieder.db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA)
    wieder.schliessen()

