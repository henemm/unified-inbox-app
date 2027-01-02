"""Personen (Paket 3, docs/specs/feature/personen.md): Entstehen, Vorschläge, Zusammenführen und Trennen, Pflege,
Offenes, Geschichte, Verlauf, Vergessen. Alle Daten sind erfunden."""
import testuhr
import json

import pytest

from inbox.regeln import Fehler
from inbox.speicher import Speicher

JETZT = "2026-11-30T12:00:00+01:00"
IDA_MAIL, IDA_TELEFON = "ida.sommer@sommer-familie.example", "+491713920017"
MEHMET_MAIL, MEHMET_TELEFON = "mehmet@yilmaz-elektro.example", "+4917604069035"
HANDELNDE = ("claude", "dienst", "", None)


def fehler(code):
    return pytest.raises(Fehler, match=f"^{code}$")


def inhalt(s: Speicher, ohne=()) -> dict:
    """Alle Zeilen aller Tabellen, zum Vergleich „steht wirklich alles wieder da wie vorher?“."""
    tabellen = [z[0] for z in s.db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'volltext_%'")]
    return {t: sorted((tuple(z) for z in s.db.execute(f"SELECT * FROM {t}")), key=repr) for t in tabellen if t not in ohne}


@pytest.fixture
def welt(speicher):
    """Ein Postfach und ein WhatsApp-Konto mit eigenen Kennungen: (Speicher, {Kurzname: Nummer des Kontos})."""
    konten = {k: speicher.konto_anlegen({"kanal": kanal, "kurzname": k, "bezeichnung": k})["id"]
              for k, kanal in (("mail", "mail"), ("whatsapp", "whatsapp"), ("signal", "signal"))}
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    speicher.eigene_kennung_anlegen({"art": "telefon", "wert": "+491713920001"})
    return speicher, konten


_nr = iter(range(1, 10_000))


def mail(s, konto, von, text="Hallo", faden=None, name="", art="direkt", zeit="2026-11-03T10:00:00+01:00", an=(), ausgehend=False):
    """Nimmt eine erfundene Mail auf; `ausgehend` dreht Absender und Empfänger um."""
    nr = next(_nr)
    ich = {"art": "mail", "wert": "robin@keller.example"}
    andere = {"art": "mail", "wert": von, "name": name}
    return s.rohnachricht_aufnehmen(konto, {
        "kennung": f"<m{nr}@test.example>", "unterhaltung": {"kennung": faden or f"faden-{nr}", "art": art}, "zeit": zeit,
        "von": ich if ausgehend else andere,
        "an": [andere if ausgehend else ich] + [{"art": "mail", "wert": a} for a in an], "betreff": "Betreff", "text": text})


def chat(s, konto, wert, text="Hallo", name="", art="telefon", zeit="2026-11-04T10:00:00+01:00", ausgehend=False, gruppe=None):
    nr = next(_nr)
    gegenueber = {"art": art, "wert": wert, "name": name}
    unterhaltung = ({"kennung": gruppe, "titel": gruppe, "art": "gruppe"} if gruppe
                    else {"kennung": f"chat-{wert}", "art": "direkt", "beteiligte": [gegenueber]})
    return s.rohnachricht_aufnehmen(konto, {
        "kennung": f"c{nr}", "unterhaltung": unterhaltung, "zeit": zeit, "richtung": "ausgehend" if ausgehend else "eingehend",
        "von": {"art": "telefon", "wert": "+491713920001"} if ausgehend else gegenueber, "text": text})


def person_von(s, wert) -> dict | None:
    z = s.db.execute("SELECT person_id FROM kennungen WHERE wert = ? AND stand IN ('sicher', 'bestaetigt')", (wert,)).fetchone()
    return s.person(z[0]) if z and z[0] else None


def paar(s) -> tuple[dict, dict]:
    """Mehmet per Mail (mit Signatur) und per WhatsApp: zwei Personen und ein Vorschlag."""
    return person_von(s, MEHMET_MAIL), person_von(s, MEHMET_TELEFON)


@pytest.fixture
def mehmet(welt):
    s, konten = welt
    mail(s, konten["mail"], MEHMET_MAIL, "Hallo Herr Keller,\n\nhaben Sie den Grundriss?\n\nMehmet Yilmaz\nMobil 0176 04069035", name="Mehmet Yilmaz")
    chat(s, konten["whatsapp"], "+49 176 040690-35", "Guten Morgen", name="Mehmet Yilmaz")
    return s, konten


# ---- Personen entstehen von selbst (AC-03 bis AC-06) ---------------------------------------------------------------

def test_aus_absendern_und_empfaengern_werden_personen(welt):
    s, konten = welt
    mail(s, konten["mail"], "Ida.Sommer@Sommer-Familie.example", name="Ida Sommer", an=["k.oswald@beirat-lindenau.example"])
    ida, karin = person_von(s, IDA_MAIL), person_von(s, "k.oswald@beirat-lindenau.example")
    assert ida["name"] == "Ida Sommer" and ida["kennungen"] == [{"art": "mail", "wert": IDA_MAIL, "name": "Ida Sommer", "stand": "sicher"}]
    assert karin["name"] == "k.oswald@beirat-lindenau.example"  # die Quelle nannte keinen Namen
    assert len(s.personen()) == 2 and (ida["notiz"], ida["merkmale"], ida["nicht_fuer_claude"]) == ("", [], False)
    assert s.verlauf(ida["id"])["eintraege"][0]["art"] == "entstanden" and s.verlauf(ida["id"])["eintraege"][0]["wer"] == "dienst"
    # Nennt die Quelle später einen Namen, heißt die Person danach so.
    mail(s, konten["mail"], "K.Oswald@beirat-lindenau.example", name="Karin Oswald")
    assert s.person(karin["id"])["name"] == "Karin Oswald" and len(s.personen()) == 2
    # Einen Namen, den der Betreiber vergeben hat, überschreibt das nicht.
    s.person_aendern(ida["id"], {"name": "Ida (Schwester)"})
    mail(s, konten["mail"], IDA_MAIL, name="Ida S.")
    assert s.person(ida["id"])["name"] == "Ida (Schwester)"


def test_dieselbe_adresse_oder_nummer_ist_dieselbe_person(welt):
    s, konten = welt
    for schreibweise in ("ida.sommer@sommer-familie.example", " <IDA.Sommer@Sommer-Familie.Example> "):
        mail(s, konten["mail"], schreibweise, name="Ida Sommer")
    # Dieselbe Nummer bei WhatsApp (als Nummer und als WhatsApp-Kennung) und als Signal-Profil.
    chat(s, konten["whatsapp"], "0171 3920017", name="Ida")
    chat(s, konten["whatsapp"], "491713920017@s.whatsapp.net", art="whatsapp")
    chat(s, konten["signal"], "+49 171 3920017", art="signal")
    assert [(p["name"], [k["wert"] for k in p["kennungen"]]) for p in s.personen()] == [("Ida", [IDA_TELEFON]), ("Ida Sommer", [IDA_MAIL])]
    assert person_von(s, IDA_TELEFON)["kontakt"]["kanaele"] == ["signal", "whatsapp"]
    assert s.vorschlaege() == []  # „Ida“ allein ist kein Grund, die beiden für dieselbe zu halten


def test_keine_person_fuer_rundschreiben_automatische_und_eigene(welt):
    s, konten = welt
    mail(s, konten["mail"], "rundbrief@stadtbuecherei-lindenau.example", art="rundschreiben", name="Stadtbücherei", an=["leser@lindenau.example"])
    mail(s, konten["mail"], "versand@buchhandlung-seitenweise.example", art="automatisch", name="Buchhandlung")
    mail(s, konten["mail"], "noreply@stadtwerke-lindenau.example", name="Stadtwerke")  # als persönlich eingestuft, aber ohne Antwortmöglichkeit
    mail(s, konten["mail"], "MAILER-DAEMON@post.example")
    mail(s, konten["mail"], "robin@keller.example", name="Robin Keller")  # eine Mail an mich selbst
    assert s.personen() == [] and s.vorschlaege() == []
    # Aus einer Gruppe, die nicht ausgewählt ist, wird nichts gespeichert, also auch keine Person.
    gruppe = s.gruppe_melden(konten["whatsapp"], {"kennung": "nachbarn", "titel": "nachbarn"})["id"]
    assert chat(s, konten["whatsapp"], "+491713920063", name="Frau Petersen", gruppe="nachbarn")["aufgenommen"] is False
    assert s.personen() == []
    s.gruppe_waehlen(gruppe, True)
    chat(s, konten["whatsapp"], "+491713920063", name="Frau Petersen", gruppe="nachbarn")
    assert [p["name"] for p in s.personen()] == ["Frau Petersen"]
    # Wer im Rundschreiben nur vorkam, wird zur Person, sobald er persönlich schreibt.
    mail(s, konten["mail"], "leser@lindenau.example", name="Lea Leser")
    assert [p["name"] for p in s.personen()] == ["Frau Petersen", "Lea Leser"]


def test_abgleichen_holt_nach_und_aendert_beim_zweiten_mal_nichts(mehmet):
    s, konten = mehmet
    # Wie Daten aus der Zeit vor diesem Paket: Nachrichten sind da, aber keine Personen, Signaturen und Vorschläge.
    with s._schreiben() as db:
        db.execute("UPDATE kennungen SET person_id = NULL, stand = ''")
        db.execute("DELETE FROM personen")
        db.execute("DELETE FROM signaturen")
        db.execute("DELETE FROM verlauf")
    assert s.personen() == [] and s.vorschlaege() == []
    assert s.personen_abgleichen() == {"personen": 2, "vorschlaege": 2}
    assert [p["name"] for p in s.personen()] == ["Mehmet Yilmaz", "Mehmet Yilmaz"]
    assert {v["grund"] for v in s.vorschlaege()} == {"gleicher_name", "signatur"}
    stand, vorher = s.stand(), inhalt(s)
    assert s.personen_abgleichen() == {"personen": 0, "vorschlaege": 0}
    assert s.stand() == stand and inhalt(s) == vorher


def test_stufe_2_rechnet_die_namen_vorhandener_personen_nach(tmp_path, monkeypatch):
    from inbox import speicher as speicher_modul
    pfad = str(tmp_path / "alt.sqlite")
    with monkeypatch.context() as m:  # eine Datei auf Stufe 1, wie das Grundgerüst sie anlegte
        m.setattr(speicher_modul, "SCHEMA", speicher_modul.SCHEMA[:1])
        alt = Speicher.__new__(Speicher)
        import sqlite3
        alt.db = sqlite3.connect(pfad, isolation_level=None)
        alt.db.executescript("BEGIN;" + speicher_modul.SCHEMA[0] + "PRAGMA user_version = 1; COMMIT;")
        alt.db.execute("INSERT INTO personen (name, erstellt, geaendert) VALUES ('Dr. Helene Voss', 'x', 'x'), ('Papa', 'x', 'x')")
        alt.db.close()
    s = Speicher(pfad)
    assert [tuple(z) for z in s.db.execute("SELECT name, namensschluessel, aufgegangen_in FROM personen ORDER BY id")] == [
        ("Dr. Helene Voss", "helene voss", None), ("Papa", "", None)]
    assert [p["name"] for p in s.personen()] == ["Dr. Helene Voss", "Papa"]
    s.schliessen()


def test_eigene_adresse_nachtraeglich_festlegen(welt):
    # Eine eigene Adresse, die schon in Nachrichten vorkam, ist bis dahin von selbst eine Person geworden.
    s, konten = welt
    mail(s, konten["mail"], IDA_MAIL, name="Ida Sommer", an=["robin.keller@buero-keller.example"])
    ich, ida = person_von(s, "robin.keller@buero-keller.example"), person_von(s, IDA_MAIL)
    assert ich is not None and len(s.personen()) == 2
    assert s.eigene_kennung_anlegen({"art": "mail", "wert": "Robin.Keller@buero-keller.example"})["eigen"] is True
    assert [p["id"] for p in s.personen()] == [ida["id"]] and not s.db.execute("SELECT 1 FROM verlauf WHERE gegenstand = 'person' AND gegenstand_id = ?", (ich["id"],)).fetchone()
    mail(s, konten["mail"], "robin.keller@buero-keller.example", ausgehend=False)  # entsteht nicht wieder
    assert [p["id"] for p in s.personen()] == [ida["id"]]
    # An einer Person, an der schon etwas festgelegt ist, ändert das nichts.
    s.person_aendern(ida["id"], {"notiz": "Schwester"})
    with fehler("kennung_vergeben"):
        s.eigene_kennung_anlegen({"art": "mail", "wert": IDA_MAIL})
    assert s.person(ida["id"])["notiz"] == "Schwester"


# ---- Vorschläge (AC-07 bis AC-11) ----------------------------------------------------------------------------------

def test_dienst_schlaegt_vor_bei_gleichem_namen_und_signatur_in_jeder_reihenfolge(welt):
    s, konten = welt
    # Erst der Chat, dann die Mail mit der Signatur: Der Vorschlag entsteht trotzdem.
    chat(s, konten["whatsapp"], MEHMET_TELEFON, name="Yilmaz, Mehmet")
    assert s.vorschlaege() == []
    beleg = mail(s, konten["mail"], MEHMET_MAIL, "Guten Tag,\n\nanbei der Plan.\n\nMehmet Yılmaz\nMobil 0176 04069035", name="Mehmet YILMAZ")["nachricht"]
    per_mail, per_chat = paar(s)
    vorschlaege = {v["grund"]: v for v in s.vorschlaege()}
    assert set(vorschlaege) == {"gleicher_name", "signatur"}
    for v in vorschlaege.values():
        assert {p["id"] for p in v["personen"]} == {per_mail["id"], per_chat["id"]} and (v["wer"], v["stand"]) == ("dienst", "offen")
    assert vorschlaege["signatur"]["belege"] == [beleg] and vorschlaege["gleicher_name"]["belege"] == []
    # AC-08: Nichts ist wirksam. Es sind zwei Personen mit je einer Kennung, jede mit ihrer eigenen Geschichte.
    assert per_mail["id"] != per_chat["id"] and len(per_mail["kennungen"]) == len(per_chat["kennungen"]) == 1
    assert per_mail["kontakt"]["kanaele"] == ["mail"] and per_chat["kontakt"]["kanaele"] == ["whatsapp"]
    assert per_mail["vorschlaege"] == per_chat["vorschlaege"] == 0  # #388: der Betreiber sieht einen Vorschlag erst, wenn Claude im Zweifel ist
    # Eine zweite Mail mit derselben Signatur ist ein weiterer Beleg, kein weiterer Vorschlag.
    zweite = mail(s, konten["mail"], MEHMET_MAIL, "Noch etwas.\nMobil +49 176 04069035")["nachricht"]
    assert [v["belege"] for v in s.vorschlaege() if v["grund"] == "signatur"] == [[beleg, zweite]] and len(s.vorschlaege()) == 2
    assert s.vorschlaege(person=per_chat["id"]) == s.vorschlaege()


def test_signatur_zaehlt_nur_am_ende_und_nicht_in_zitaten_oder_eigenen_nachrichten(welt):
    s, konten = welt
    chat(s, konten["whatsapp"], MEHMET_TELEFON, name="Mehmet")
    viele_zeilen = "\n".join(f"Zeile {n}" for n in range(20))
    mail(s, konten["mail"], "jonas@albrecht-holzbau.example", "Rufen Sie Herrn Yilmaz an: 0176 04069035\n" + viele_zeilen, name="Jonas Albrecht")
    mail(s, konten["mail"], "ida@sommer-familie.example", "Ja.\n> Mobil 0176 04069035", name="Ida Sommer")
    mail(s, konten["mail"], "jonas@albrecht-holzbau.example", "Mobil 0176 04069035", ausgehend=True)  # was ich schreibe, sagt nichts über ihn
    mail(s, konten["mail"], "karin@beirat-lindenau.example", "Meine eigene Nummer ist 0171 3920001", name="Karin Oswald")  # das ist meine
    assert s.vorschlaege() == []


def test_adressen_die_sich_nur_im_zusatz_unterscheiden(welt):
    s, konten = welt
    mail(s, konten["mail"], "ida@sommer-familie.example")
    mail(s, konten["mail"], "ida+rechnung@sommer-familie.example")
    mail(s, konten["mail"], "ida+verein@sommer-familie.example")
    mail(s, konten["mail"], "ida@andere-familie.example")
    mail(s, konten["mail"], "ida-marie@sommer-familie.example")
    paare = {tuple(sorted(k["wert"] for p in v["personen"] for k in p["kennungen"])) for v in s.vorschlaege()}
    assert {v["grund"] for v in s.vorschlaege()} == {"adresse_aehnlich"} and paare == {
        ("ida+rechnung@sommer-familie.example", "ida@sommer-familie.example"),
        ("ida+verein@sommer-familie.example", "ida@sommer-familie.example"),
        ("ida+rechnung@sommer-familie.example", "ida+verein@sommer-familie.example")}


def test_verwerfen_gilt_fuer_das_paar_und_bleibt(mehmet):
    s, konten = mehmet
    per_mail, per_chat = paar(s)
    erster = s.vorschlaege()[0]["id"]
    for wer in HANDELNDE:
        with fehler("nur_ich"):
            s.vorschlag_entscheiden(erster, False, wer=wer)
    with fehler("eingabe"):
        s.vorschlag_entscheiden(erster, "nein")
    assert s.vorschlag_entscheiden(erster, False) == {"stand": "verworfen", "person": None, "zusammenfuehrung": None}
    assert s.vorschlaege() == [] and len(s.vorschlaege(stand="verworfen")) == 2  # beide Gründe für das Paar
    with fehler("vorschlag_entschieden"):
        s.vorschlag_entscheiden(erster, True)
    # Neue Nachrichten, ein Abgleich, eine neue Signatur: Der Dienst schlägt das Paar nicht wieder vor.
    mail(s, konten["mail"], MEHMET_MAIL, "Mobil 0176 04069035", name="Mehmet Yilmaz")
    chat(s, konten["whatsapp"], MEHMET_TELEFON, name="Mehmet Yilmaz")
    s.personen_abgleichen()
    assert s.vorschlaege() == [] and len(paar(s)) == 2 and paar(s)[0]["id"] != paar(s)[1]["id"]
    with fehler("vorschlag_entschieden"):  # auch Claude nicht
        s.zusammenfuehren_vorschlagen(per_mail["id"], per_chat["id"], {"belege": [1]})
    assert [e["art"] for e in s.verlauf(per_mail["id"])["eintraege"]][0] == "vorschlag_verworfen"
    assert s.verlauf(per_mail["id"])["eintraege"][0]["angaben"] == {"mit": per_chat["id"], "mit_name": "Mehmet Yilmaz"}
    with fehler("eingabe"):
        s.vorschlaege(stand="vielleicht")


def test_claude_schlaegt_nur_mit_beleg_vor(welt):
    s, konten = welt
    a = mail(s, konten["mail"], "svenja@thal-beratung.example", "Hier ist Svenja, meine neue Nummer steht unten.", name="Svenja Thal")
    b = chat(s, konten["whatsapp"], "+491713920055", "Hier ist Svenja, neue Nummer!", name="S.")
    eine, andere = person_von(s, "svenja@thal-beratung.example"), person_von(s, "+491713920055")
    assert s.vorschlaege() == []
    with fehler("beleg_fehlt"):
        s.zusammenfuehren_vorschlagen(eine["id"], andere["id"], {"text": "klingt gleich"})
    with fehler("beleg_fehlt"):
        s.zusammenfuehren_vorschlagen(eine["id"], andere["id"], {"text": "klingt gleich", "belege": []})
    for belege, code in (([99999], "beleg_unbekannt"), (["eins"], "beleg_unbekannt"), ("1", "eingabe"), (list(range(1, 30)), "eingabe")):
        with fehler(code):
            s.zusammenfuehren_vorschlagen(eine["id"], andere["id"], {"belege": belege})
    with fehler("person_dieselbe"):
        s.zusammenfuehren_vorschlagen(eine["id"], eine["id"], {"belege": [a["nachricht"]]})
    with fehler("eingabe"):  # diese Tür ist nur für Claude; der Dienst und der Betreiber haben eigene Wege
        s.zusammenfuehren_vorschlagen(eine["id"], andere["id"], {"belege": [a["nachricht"]]}, wer="ich")
    stand = s.stand()
    vorschlag = s.zusammenfuehren_vorschlagen(andere["id"], eine["id"], {
        "text": "Beide stellen sich als Svenja vor; die Chat-Nachricht nennt eine neue Nummer.", "belege": [a["nachricht"], b["nachricht"]]})
    assert (vorschlag["grund"], vorschlag["wer"], vorschlag["stand"]) == ("claude", "claude", "offen")
    assert vorschlag["belege"] == [a["nachricht"], b["nachricht"]] and vorschlag["text"].startswith("Beide stellen")
    assert s.vorschlaege(fuer_claude=True) == [vorschlag] and s.stand() == stand + 1  # Claudes Sicht: ohne Zählung je Adresse (#415)
    # Wirksam ist nichts: weiterhin zwei Personen.
    assert person_von(s, "svenja@thal-beratung.example")["id"] != person_von(s, "+491713920055")["id"]
    # Der Betreiber stimmt zu und wählt, wer bleibt.
    with fehler("eingabe"):
        s.vorschlag_entscheiden(vorschlag["id"], True, ziel=99)
    ergebnis = s.vorschlag_entscheiden(vorschlag["id"], True, ziel=eine["id"])
    assert ergebnis["stand"] == "angenommen" and ergebnis["person"]["id"] == eine["id"]
    assert [k["wert"] for k in ergebnis["person"]["kennungen"]] == ["svenja@thal-beratung.example", "+491713920055"]
    assert s.vorschlaege() == [] and [v["id"] for v in s.vorschlaege(stand="angenommen", person=eine["id"])] == [vorschlag["id"]]


def test_claude_kann_nichts_vorschlagen_was_es_nicht_sehen_darf(welt):
    s, konten = welt
    geheim = s.konto_anlegen({"kanal": "mail", "kurzname": "beirat", "bezeichnung": "Beirat", "nicht_fuer_claude": True})["id"]
    offen = mail(s, konten["mail"], "jonas@albrecht-holzbau.example", name="Jonas Albrecht")
    mail(s, konten["mail"], "kanzlei@steuerberatung-voss.example", name="Helene Voss")
    verborgen = mail(s, geheim, "k.oswald@beirat-lindenau.example", name="Karin Oswald")
    jonas, helene, karin = (person_von(s, w) for w in ("jonas@albrecht-holzbau.example", "kanzlei@steuerberatung-voss.example",
                                                         "k.oswald@beirat-lindenau.example"))
    s.person_aendern(helene["id"], {"nicht_fuer_claude": True})
    for andere in (helene, karin):  # eine ausgenommene Person; eine, die nur in einem ausgenommenen Konto vorkommt
        with fehler("unbekannt"):
            s.zusammenfuehren_vorschlagen(jonas["id"], andere["id"], {"belege": [offen["nachricht"]]})
    mail(s, konten["mail"], "k.oswald@beirat-lindenau.example")  # jetzt kennt Claude Karin aus dem offenen Postfach
    with fehler("beleg_unbekannt"):  # aber nicht die Nachricht aus dem ausgenommenen Konto
        s.zusammenfuehren_vorschlagen(jonas["id"], karin["id"], {"belege": [verborgen["nachricht"]]})
    assert s.vorschlaege() == []


def test_offener_vorschlag_mit_ausgenommener_person_verbirgt_auch_die_andere(welt):
    # AC-11: im Zweifel wird nicht ausgeliefert.
    s, konten = welt
    mail(s, konten["mail"], "kanzlei@steuerberatung-voss.example", "Entwurf folgt.", name="Dr. Helene Voss")
    helene = person_von(s, "kanzlei@steuerberatung-voss.example")
    s.person_aendern(helene["id"], {"nicht_fuer_claude": True})
    u = chat(s, konten["signal"], "+4917604069077", "Alles angekommen, danke.", name="Helene Voss")["unterhaltung"]
    zweite = person_von(s, "+4917604069077")
    (vorschlag,) = s.vorschlaege()
    assert vorschlag["grund"] == "gleicher_name" and zweite["nicht_fuer_claude"] is False
    # Für Claude gibt es weder die zweite Person noch ihre Unterhaltung, noch den Vorschlag, noch einen Treffer in der Suche.
    assert s.personen(fuer_claude=True) == [] and s.vorschlaege(fuer_claude=True) == []
    assert s.unterhaltungen(fuer_claude=True)["unterhaltungen"] == [] and s.suche("angekommen", fuer_claude=True)["treffer"] == []
    for lesen in (lambda: s.person(zweite["id"], fuer_claude=True), lambda: s.unterhaltung(u, fuer_claude=True),
                  lambda: s.verlauf(zweite["id"], fuer_claude=True), lambda: s.unterhaltungen(person=zweite["id"], fuer_claude=True)):
        with fehler("unbekannt"):
            lesen()
    # Sagt der Betreiber „nicht dieselbe“, ist die zweite wieder sichtbar; sagt er „dieselbe“, bleibt alles verborgen.
    s.vorschlag_entscheiden(vorschlag["id"], False)
    assert [p["id"] for p in s.personen(fuer_claude=True)] == [zweite["id"]] and s.unterhaltung(u, fuer_claude=True)["id"] == u


# ---- Zusammenführen und Trennen (AC-12 bis AC-15) ------------------------------------------------------------------

def test_zusammenfuehren_buendelt_kennungen_merkmale_notizen_und_ausnahme(mehmet):
    s, konten = mehmet
    per_mail, per_chat = paar(s)
    s.person_aendern(per_mail["id"], {"notiz": "Elektriker am Lindenhof", "merkmale": ["Handwerk", "Lindenhof"]})
    s.person_aendern(per_chat["id"], {"notiz": "Duzt mich bei WhatsApp", "merkmale": ["handwerk", "Wichtig"], "nicht_fuer_claude": True})
    for wer in HANDELNDE:
        with fehler("nur_ich"):
            s.personen_zusammenfuehren(per_mail["id"], per_chat["id"], wer=wer)
    with fehler("person_dieselbe"):
        s.personen_zusammenfuehren(per_mail["id"], per_mail["id"])
    with fehler("unbekannt"):
        s.personen_zusammenfuehren(per_mail["id"], 99)
    ergebnis = s.personen_zusammenfuehren(per_mail["id"], per_chat["id"])
    person = ergebnis["person"]
    assert person["id"] == per_mail["id"] and person["name"] == "Mehmet Yilmaz"
    assert person["kennungen"] == [{"art": "mail", "wert": MEHMET_MAIL, "name": "Mehmet Yilmaz", "stand": "sicher"},
                                   {"art": "telefon", "wert": MEHMET_TELEFON, "name": "Mehmet Yilmaz", "stand": "bestaetigt"}]
    assert person["notiz"] == "Elektriker am Lindenhof\n\nDuzt mich bei WhatsApp" and person["merkmale"] == ["Handwerk", "Lindenhof", "Wichtig"]
    assert person["nicht_fuer_claude"] is True  # die vorsichtigere Seite gewinnt
    assert person["kontakt"]["kanaele"] == ["mail", "whatsapp"] and person["kontakt"]["unterhaltungen"] == 2
    assert person["zusammengefuehrt"] == [{"id": ergebnis["zusammenfuehrung"], "am": person["zusammengefuehrt"][0]["am"],
                                           "person": {"id": per_chat["id"], "name": "Mehmet Yilmaz"},
                                           "kennungen": [{"art": "telefon", "wert": MEHMET_TELEFON}],  # #361: was mitkam,
                                           "wer": "ich", "grund": "", "text": "", "belege": []}]  # und wer warum
    # Die andere Person gibt es nach außen nicht mehr; die Vorschläge für das Paar gelten als angenommen.
    assert [p["id"] for p in s.personen()] == [per_mail["id"]] and s.vorschlaege() == []
    assert {v["stand"] for v in s.vorschlaege(stand="angenommen")} == {"angenommen"}
    for handlung in (lambda: s.person(per_chat["id"]), lambda: s.person_aendern(per_chat["id"], {"notiz": "x"}),
                     lambda: s.personen_zusammenfuehren(per_chat["id"], per_mail["id"]), lambda: s.person_vergessen(per_chat["id"])):
        with fehler("unbekannt"):
            handlung()
    # Jede Nachricht beider Kanäle zeigt jetzt dieselbe Person.
    for u in s.unterhaltungen()["unterhaltungen"]:
        assert u["beteiligte"][0]["person"] == {"id": per_mail["id"], "name": "Mehmet Yilmaz", "rufname": None}
    assert [e["art"] for e in s.verlauf(per_mail["id"])["eintraege"]][0] == "zusammengefuehrt"


def _woher_zeilen(s, person):
    return [(z["wer"], z["text"], z["stand"]) for z in s.db.execute(
        "SELECT wer, text, stand FROM einordnungen WHERE art = 'woher' AND person_id = ? ORDER BY id", (person,))]


def test_zusammenfuehren_nimmt_den_woher_text_mit_und_laesst_sich_zuruecknehmen(mehmet):
    s, konten = mehmet
    # Ziel leer: Der Text der Quelle wandert mit und gilt dort.
    a, b = paar(s)
    s.woher_setzen(b["id"], "Vom Lindenhof-Fest")
    nummer = s.personen_zusammenfuehren(a["id"], b["id"])["zusammenfuehrung"]
    assert s.person(a["id"])["woher"]["text"] == "Vom Lindenhof-Fest" and _woher_zeilen(s, a["id"]) == [("ich", "Vom Lindenhof-Fest", "gilt")]
    s.zusammenfuehrung_zuruecknehmen(nummer)
    assert _woher_zeilen(s, a["id"]) == [] and _woher_zeilen(s, b["id"]) == [("ich", "Vom Lindenhof-Fest", "gilt")]
    # Beide haben einen Text vom Betreiber: Der des Ziels gilt, der andere bleibt als ersetzt im Verlauf.
    s.woher_setzen(a["id"], "Elektriker")
    nummer = s.personen_zusammenfuehren(a["id"], b["id"])["zusammenfuehrung"]
    assert _woher_zeilen(s, a["id"]) == [("ich", "Vom Lindenhof-Fest", "ersetzt"), ("ich", "Elektriker", "gilt")]
    s.zusammenfuehrung_zuruecknehmen(nummer)
    assert _woher_zeilen(s, a["id"]) == [("ich", "Elektriker", "gilt")] and _woher_zeilen(s, b["id"]) == [("ich", "Vom Lindenhof-Fest", "gilt")]


def test_zusammenfuehren_laesst_einen_betreibertext_nie_hinter_einem_claude_text_verschwinden(mehmet):
    s, konten = mehmet
    a, b = paar(s)
    with s._schreiben() as db:
        db.execute("INSERT INTO einordnungen (art, person_id, text, wer, am) VALUES ('woher', ?, 'Vermutlich Handwerker', 'claude', 'x')", (a["id"],))
    s.woher_setzen(b["id"], "Mein Elektriker")
    nummer = s.personen_zusammenfuehren(a["id"], b["id"])["zusammenfuehrung"]
    assert s.person(a["id"])["woher"]["text"] == "Mein Elektriker"
    assert _woher_zeilen(s, a["id"]) == [("claude", "Vermutlich Handwerker", "ersetzt"), ("ich", "Mein Elektriker", "gilt")]
    s.zusammenfuehrung_zuruecknehmen(nummer)
    assert _woher_zeilen(s, a["id"]) == [("claude", "Vermutlich Handwerker", "gilt")] and _woher_zeilen(s, b["id"]) == [("ich", "Mein Elektriker", "gilt")]


def test_eine_falsche_zusammenfuehrung_laesst_sich_vollstaendig_zuruecknehmen(monat):
    # Fertig-Kriterium des Pakets. Im Beispielmonat: Jonas Albrecht (drei bestätigte Kennungen, Notiz, Merkmale) und
    # Svenja Thal (von selbst entstanden) werden fälschlich zusammengeführt.
    s, nummern = monat
    jonas = nummern["personen"]["Jonas Albrecht"]
    svenja = person_von(s, "svenja-thal-erfunden")["id"]
    s.person_aendern(jonas, {"notiz": "Zimmerer, Lindenhof", "merkmale": ["Handwerk"]})
    s.person_aendern(svenja, {"notiz": "Personalberaterin", "merkmale": ["Hamburg", "Handwerk"], "name": "Svenja Thal (Beratung)"})
    # Dazu Dinge, die an Svenja hängen: eine Einordnung von Claude und ein offener Vorschlag mit einer dritten Person.
    with s._schreiben() as db:
        db.execute("INSERT INTO einordnungen (art, person_id, text, wer, am) VALUES ('zusammenfassung', ?, 'Sucht eine Projektleitung.', 'claude', 'x')", (svenja,))
        db.execute("INSERT INTO vorschlaege (person_a, person_b, grund, wer, am) VALUES (?, ?, 'gleicher_name', 'dienst', 'x')",
                   tuple(sorted((svenja, nummern["personen"]["Ida Sommer"]))))
    ohne = ("verlauf", "stand", "zusammenfuehrungen", "nummern")
    vorher, vorher_jonas, vorher_svenja = inhalt(s, ohne), s.person(jonas), s.person(svenja)
    lesen = lambda: (s.unterhaltungen(anzahl=200), s.suche("Projektleitung"), s.termine(), s.wartet_auf_mich(jetzt=JETZT),  # noqa: E731
                     s.ich_warte(jetzt=JETZT), s.unterhaltungen(fuer_claude=True, anzahl=200), s.personen(fuer_claude=True), s.vorschlaege())
    vorher_gelesen = lesen()

    nummer = s.personen_zusammenfuehren(jonas, svenja)["zusammenfuehrung"]
    zusammen = s.person(jonas)
    assert len(zusammen["kennungen"]) == 4 and zusammen["merkmale"] == ["Hamburg", "Handwerk"] and "Personalberaterin" in zusammen["notiz"]
    assert zusammen["kontakt"]["unterhaltungen"] == vorher_jonas["kontakt"]["unterhaltungen"] + vorher_svenja["kontakt"]["unterhaltungen"]
    assert inhalt(s, ohne) != vorher and lesen() != vorher_gelesen
    # Der offene Vorschlag „Svenja und Ida“ gilt, solange Svenja in Jonas ruht, für Jonas und Ida.
    ida = nummern["personen"]["Ida Sommer"]
    assert [{p["id"] for p in v["personen"]} for v in s.vorschlaege() if ida in {p["id"] for p in v["personen"]}] == [{jonas, ida}]

    for wer in HANDELNDE:
        with fehler("nur_ich"):
            s.zusammenfuehrung_zuruecknehmen(nummer, wer=wer)
    getrennt = s.zusammenfuehrung_zuruecknehmen(nummer)
    # Beide Personen stehen wieder da wie vorher, mit denselben Nummern, Namen, Notizen, Merkmalen und Kennungen …
    assert getrennt == {"ziel": s.person(jonas), "quelle": s.person(svenja)}
    assert s.person(jonas) == vorher_jonas and s.person(svenja) == vorher_svenja
    assert s.person(svenja)["kennungen"] == [{"art": "linkedin", "wert": "svenja-thal-erfunden", "name": "Svenja Thal", "stand": "sicher"}]
    # … und in der Datenbank ist jede Zeile jeder Tabelle wie vorher, bis auf zweierlei: den Zeitpunkt „geändert“ an Jonas,
    # und dass das Paar jetzt als „nicht dieselbe Person“ vermerkt ist.
    nachher = inhalt(s, ohne)
    a, b = sorted((jonas, svenja))
    vermerk = [z for z in nachher["vorschlaege"] if z[1:5] == (a, b, "getrennt", "verworfen")]
    assert len(vermerk) == 1
    nachher["vorschlaege"].remove(vermerk[0])
    geaendert = [n for n, z in enumerate(s.db.execute("SELECT name FROM pragma_table_info('personen')")) if z[0] == "geaendert"][0]
    ohne_zeit = lambda zeilen: [z[:geaendert] + z[geaendert + 1:] for z in zeilen]  # noqa: E731
    nachher["personen"], vorher["personen"] = ohne_zeit(nachher["personen"]), ohne_zeit(vorher["personen"])
    assert nachher == vorher
    assert lesen() == vorher_gelesen
    # Im Verlauf steht beides; zweimal zurücknehmen geht nicht; der Dienst schlägt das Paar nicht wieder vor.
    assert [e["art"] for e in s.verlauf(svenja)["eintraege"]][:2] == ["getrennt", "zusammengefuehrt"]
    with fehler("zusammenfuehrung_zurueck"):
        s.zusammenfuehrung_zuruecknehmen(nummer)
    with fehler("unbekannt"):
        s.zusammenfuehrung_zuruecknehmen(999)
    s.person_aendern(svenja, {"name": "Jonas Albrecht"})
    s.personen_abgleichen()
    assert [v for v in s.vorschlaege() if {p["id"] for p in v["personen"]} == {jonas, svenja}] == []


def test_was_seit_der_zusammenfuehrung_geaendert_wurde_bleibt_beim_trennen(mehmet):
    # AC-14
    s, konten = mehmet
    per_mail, per_chat = paar(s)
    s.person_aendern(per_chat["id"], {"notiz": "Chat-Notiz", "merkmale": ["Wichtig"], "nicht_fuer_claude": True})
    nummer = s.personen_zusammenfuehren(per_mail["id"], per_chat["id"])["zusammenfuehrung"]
    s.person_aendern(per_mail["id"], {"notiz": "Chat-Notiz\nund neu: ruft lieber an", "merkmale": ["Wichtig", "Lindenhof"],
                                     "nicht_fuer_claude": True})  # ausdrücklich bestätigt, obwohl es schon galt
    neu = chat(s, konten["whatsapp"], MEHMET_TELEFON, "Bis morgen!", name="Mehmet Yilmaz")
    getrennt = s.zusammenfuehrung_zuruecknehmen(nummer)
    assert getrennt["ziel"]["notiz"] == "Chat-Notiz\nund neu: ruft lieber an" and getrennt["ziel"]["merkmale"] == ["Lindenhof"]
    assert getrennt["ziel"]["nicht_fuer_claude"] is True
    assert (getrennt["quelle"]["notiz"], getrennt["quelle"]["merkmale"], getrennt["quelle"]["nicht_fuer_claude"]) == ("Chat-Notiz", ["Wichtig"], True)
    # Die Nachricht, die inzwischen kam, gehört zur wieder getrennten Person: Sie hängt an der Nummer.
    assert s.nachrichten(neu["unterhaltung"])["nachrichten"][-1]["von"]["person"]["id"] == per_chat["id"]


def test_ausnahme_fuer_claude_geht_beim_trennen_nur_zurueck_wenn_sie_von_der_anderen_kam(mehmet):
    s, _ = mehmet
    per_mail, per_chat = paar(s)
    s.person_aendern(per_chat["id"], {"nicht_fuer_claude": True})
    nummer = s.personen_zusammenfuehren(per_mail["id"], per_chat["id"])["zusammenfuehrung"]
    assert s.person(per_mail["id"])["nicht_fuer_claude"] is True and s.personen(fuer_claude=True) == []
    getrennt = s.zusammenfuehrung_zuruecknehmen(nummer)
    assert (getrennt["ziel"]["nicht_fuer_claude"], getrennt["quelle"]["nicht_fuer_claude"]) == (False, True)
    assert [p["id"] for p in s.personen(fuer_claude=True)] == [per_mail["id"]]


def test_mehrere_zusammenfuehrungen_in_umgekehrter_reihenfolge(welt):
    s, konten = welt
    for wert in ("a@eins.example", "b@zwei.example", "c@drei.example"):
        mail(s, konten["mail"], wert)
    a, b, c = (person_von(s, w)["id"] for w in ("a@eins.example", "b@zwei.example", "c@drei.example"))
    vorher = [s.person(n) for n in (a, b, c)]
    erste = s.personen_zusammenfuehren(b, c)["zusammenfuehrung"]
    zweite = s.personen_zusammenfuehren(a, b)["zusammenfuehrung"]
    assert [k["wert"] for k in s.person(a)["kennungen"]] == ["a@eins.example", "b@zwei.example", "c@drei.example"]
    assert [p["id"] for p in s.personen()] == [a]
    with fehler("zusammenfuehrung_reihenfolge"):
        s.zusammenfuehrung_zuruecknehmen(erste)
    s.zusammenfuehrung_zuruecknehmen(zweite)
    assert [k["wert"] for k in s.person(b)["kennungen"]] == ["b@zwei.example", "c@drei.example"] and [p["id"] for p in s.personen()] == [a, b]
    s.zusammenfuehrung_zuruecknehmen(erste)
    assert [s.person(n) for n in (a, b, c)] == vorher


def test_kennung_zuordnen_und_loesen(mehmet):
    s, konten = mehmet
    per_mail, per_chat = paar(s)
    s.vorschlag_entscheiden(s.vorschlaege()[0]["id"], False)
    for wer in HANDELNDE:
        with fehler("nur_ich"):
            s.kennung_zuordnen(per_mail["id"], {"art": "telefon", "wert": "030 23125118"}, wer=wer)
        with fehler("nur_ich"):
            s.kennung_loesen(per_mail["id"], {"art": "mail", "wert": MEHMET_MAIL}, wer=wer)
    # Eine neue Nummer, die niemandem gehört.
    person = s.kennung_zuordnen(per_mail["id"], {"art": "telefon", "wert": "030 23125118", "name": "Büro Yilmaz"})
    assert {"art": "telefon", "wert": "+493023125118", "name": "Büro Yilmaz", "stand": "bestaetigt"} in person["kennungen"]
    stand = s.stand()
    assert s.kennung_zuordnen(per_mail["id"], {"art": "telefon", "wert": "+49 30 23125118"}) == person and s.stand() == stand
    # Eine von selbst erkannte Zuordnung bestätigen.
    assert s.kennung_zuordnen(per_mail["id"], {"art": "mail", "wert": MEHMET_MAIL})["kennungen"][0]["stand"] == "bestaetigt"
    with fehler("kennung_eigen"):
        s.kennung_zuordnen(per_mail["id"], {"art": "mail", "wert": "robin@keller.example"})
    # Die Nummer einer Person, die nur von selbst entstanden ist: Sie geht in dieser auf, und das lässt sich zurücknehmen.
    person = s.kennung_zuordnen(per_mail["id"], {"art": "telefon", "wert": MEHMET_TELEFON})
    assert [k["wert"] for k in person["kennungen"]] == [MEHMET_MAIL, MEHMET_TELEFON, "+493023125118"]
    assert [p["id"] for p in s.personen()] == [per_mail["id"]] and person["zusammengefuehrt"][0]["person"]["id"] == per_chat["id"]
    s.zusammenfuehrung_zuruecknehmen(person["zusammengefuehrt"][0]["id"])
    assert s.person(per_chat["id"])["kennungen"] == per_chat["kennungen"]
    # Die Kennung einer Person, an der schon etwas festgelegt ist, nimmt man ihr nicht nebenbei weg.
    s.person_aendern(per_chat["id"], {"notiz": "gepflegt"})
    with fehler("kennung_vergeben"):
        s.kennung_zuordnen(per_mail["id"], {"art": "telefon", "wert": MEHMET_TELEFON})
    with fehler("kennung_vergeben"):
        s.person_anlegen({"name": "Noch ein Mehmet", "kennungen": [{"art": "telefon", "wert": MEHMET_TELEFON}]})
    # Lösen: Eine Kennung, die in Unterhaltungen vorkommt, wird wieder ein eigener Kontakt; eine andere steht danach frei.
    geloest = s.kennung_loesen(per_mail["id"], {"art": "telefon", "wert": "030 23125118"})
    assert geloest["neu"] is None and [k["wert"] for k in geloest["person"]["kennungen"]] == [MEHMET_MAIL]
    s.kennung_zuordnen(per_mail["id"], {"art": "telefon", "wert": "0171 3920088"})
    geloest = s.kennung_loesen(per_mail["id"], {"art": "mail", "wert": " " + MEHMET_MAIL.upper()})
    assert geloest["neu"]["name"] == "Mehmet Yilmaz" and geloest["neu"]["id"] not in (per_mail["id"], per_chat["id"])
    assert geloest["neu"]["kennungen"] == [{"art": "mail", "wert": MEHMET_MAIL, "name": "Mehmet Yilmaz", "stand": "sicher"}]
    assert [k["wert"] for k in geloest["person"]["kennungen"]] == ["+491713920088"]
    # Gelöst heißt „nicht dieselbe“: Zwischen den beiden schlägt der Dienst nichts mehr vor, trotz gleichem Namen.
    s.personen_abgleichen()
    assert [v for v in s.vorschlaege() if {p["id"] for p in v["personen"]} == {per_mail["id"], geloest["neu"]["id"]}] == []
    with fehler("unbekannt"):
        s.kennung_loesen(per_mail["id"], {"art": "mail", "wert": MEHMET_MAIL})
    assert [e["art"] for e in s.verlauf(per_mail["id"])["eintraege"]][:2] == ["kennung_geloest", "kennung_zugeordnet"]


# ---- Pflege (AC-16, AC-17) -----------------------------------------------------------------------------------------

def test_person_aendern_notiz_merkmale_kennzeichen(welt):
    s, konten = welt
    mail(s, konten["mail"], IDA_MAIL, name="Ida Sommer")
    mail(s, konten["mail"], "jonas@albrecht-holzbau.example", name="Jonas Albrecht")
    ida, jonas = person_von(s, IDA_MAIL)["id"], person_von(s, "jonas@albrecht-holzbau.example")["id"]
    for wer in HANDELNDE:
        with fehler("nur_ich"):
            s.person_aendern(ida, {"notiz": "von Claude"}, wer=wer)
        with fehler("nur_ich"):
            s.person_aendern(ida, {"nicht_fuer_claude": False}, wer=wer)
        with fehler("nur_ich"):
            s.person_anlegen({"name": "Von Claude"}, wer=wer)
    person = s.person_aendern(ida, {"name": " Ida S. ", "notiz": " Schwester.\nPlant Papas 70. ", "merkmale": ["Familie", " wichtig ", "FAMILIE"],
                                    "nicht_fuer_claude": True})
    assert (person["name"], person["notiz"], person["merkmale"], person["nicht_fuer_claude"]) == (
        "Ida S.", "Schwester.\nPlant Papas 70.", ["Familie", "wichtig"], True)
    # Ein schon benutztes Merkmal behält seine Schreibweise; die Liste aller Merkmale zählt Personen.
    assert s.person_aendern(jonas, {"merkmale": ["familie", "Handwerk"]})["merkmale"] == ["Familie", "Handwerk"]
    assert s.merkmale() == [{"merkmal": "Familie", "anzahl": 2}, {"merkmal": "Handwerk", "anzahl": 1}, {"merkmal": "wichtig", "anzahl": 1}]
    assert s.merkmale(fuer_claude=True) == [{"merkmal": "Familie", "anzahl": 1}, {"merkmal": "Handwerk", "anzahl": 1}]
    assert [p["id"] for p in s.personen(merkmal="Familie")] == [ida, jonas] and [p["id"] for p in s.personen(merkmal="Familie", fuer_claude=True)] == [jonas]
    assert s.person_aendern(jonas, {"merkmale": []})["merkmale"] == [] and s.personen(merkmal="Handwerk") == []
    # Ohne Änderung geschieht nichts: kein Stand, kein Eintrag im Verlauf.
    stand, verlauf = s.stand(), s.verlauf(ida)
    assert s.person_aendern(ida, {"name": "Ida S.", "notiz": "Schwester.\nPlant Papas 70.", "merkmale": ["wichtig", "Familie"]}) == person
    assert s.person_aendern(ida, {}) == person and s.stand() == stand and s.verlauf(ida) == verlauf
    # Der Verlauf nennt wer, wann, was; den Text der Notiz nennt er nicht.
    eintraege = {e["art"]: e for e in verlauf["eintraege"]}
    assert set(eintraege) == {"entstanden", "umbenannt", "notiz", "merkmale", "nicht_fuer_claude"}
    assert eintraege["umbenannt"]["angaben"] == {"alt": "Ida Sommer", "neu": "Ida S."} and eintraege["notiz"]["angaben"] == {}
    assert eintraege["merkmale"]["angaben"] == {"dazu": ["Familie", "wichtig"], "weg": []} and eintraege["nicht_fuer_claude"]["angaben"] == {"wert": True}
    assert all(e["wer"] == ("dienst" if e["art"] == "entstanden" else "ich") and e["am"].endswith("Z") for e in verlauf["eintraege"])
    assert "Schwester" not in json.dumps([tuple(z) for z in s.db.execute("SELECT * FROM verlauf")], ensure_ascii=False)
    # Prüfungen; nichts Halbes bleibt zurück.
    for daten, code in (({"name": ""}, "name"), ({"name": "x" * 121}, "name"), ({"notiz": "x" * 10_001}, "notiz"), ({"notiz": 5}, "notiz"),
                        ({"merkmale": "Familie"}, "merkmal"), ({"merkmale": ["x" * 41]}, "merkmal"), ({"merkmale": [""]}, "merkmal"),
                        ({"merkmale": [7]}, "merkmal"), ({"merkmale": [f"m{n}" for n in range(31)]}, "merkmale_viele"),
                        ({"nicht_fuer_claude": "ja"}, "eingabe"), ({"alter": 40}, "eingabe"), ({"name": "Neu", "merkmale": ["x" * 41]}, "merkmal")):
        with fehler(code):
            s.person_aendern(ida, daten)
    assert s.person(ida) == person and s.stand() == stand
    with fehler("unbekannt"):
        s.person_aendern(999, {"notiz": "x"})
    assert s.person_aendern(ida, {"notiz": "x" * 10_000, "merkmale": [f"m{n}" for n in range(30)]})["notiz"] == "x" * 10_000


def test_verlauf_in_abschnitten(welt):
    s, konten = welt
    mail(s, konten["mail"], IDA_MAIL)
    ida = person_von(s, IDA_MAIL)["id"]
    for n in range(7):
        s.person_aendern(ida, {"name": f"Ida {n}"})
    alle = s.verlauf(ida, anzahl=200)["eintraege"]
    assert len(alle) == 8 and [e["id"] for e in alle] == sorted((e["id"] for e in alle), reverse=True)
    gesammelt, marke = [], None
    while True:
        abschnitt = s.verlauf(ida, vor=marke, anzahl=3)
        gesammelt += abschnitt["eintraege"]
        marke = abschnitt["weiter"]
        if marke is None:
            break
    assert gesammelt == alle
    with fehler("marke"):
        s.verlauf(ida, vor="gestern")
    with fehler("unbekannt"):
        s.verlauf(999)


# ---- Offenes und Geschichte (AC-18 bis AC-20) ----------------------------------------------------------------------

def test_wartet_auf_mich_und_ich_warte(welt):
    s, konten = welt
    s = Speicher(":memory:", antwortfrist_stunden=24, offen_tage=30)
    konten = {k: s.konto_anlegen({"kanal": k, "kurzname": k, "bezeichnung": k})["id"] for k in ("mail", "whatsapp")}
    s.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    alt = mail(s, konten["mail"], "ida@sommer-familie.example", "Kommst du am Sonntag?", zeit="2026-11-20T09:00:00+01:00", name="Ida Sommer")
    frisch = mail(s, konten["mail"], "jonas@albrecht-holzbau.example", "Angebot anbei.", zeit="2026-11-30T08:00:00+01:00", name="Jonas Albrecht")
    uralt = mail(s, konten["mail"], "svenja@thal-beratung.example", "Hast du Zeit?", zeit="2026-09-01T09:00:00+01:00")
    beantwortet = mail(s, konten["mail"], "karin@beirat-lindenau.example", "Passt Dienstag?", faden="karin", zeit="2026-11-21T09:00:00+01:00")
    mail(s, konten["mail"], "karin@beirat-lindenau.example", "Ja, passt.", faden="karin", zeit="2026-11-21T10:00:00+01:00", ausgehend=True)
    frage = mail(s, konten["mail"], "mehmet@yilmaz-elektro.example", "Können Sie mir den Plan bis Freitag schicken?", zeit="2026-11-22T09:00:00+01:00",
                 ausgehend=True)
    zitat = mail(s, konten["mail"], "wolfgang@sommer-familie.example", "Mache ich.\n> Hilfst du mir am Samstag?\nSiehe https://router.example/hilfe?seite=2",
                 zeit="2026-11-23T09:00:00+01:00", ausgehend=True)
    mail(s, konten["mail"], "rundbrief@stadtbuecherei-lindenau.example", "Kommen Sie zur Lesenacht?", art="rundschreiben", zeit="2026-11-24T09:00:00+01:00")
    gruppe = s.gruppe_melden(konten["whatsapp"], {"kennung": "familie", "titel": "familie"})["id"]
    s.gruppe_waehlen(gruppe, True)
    chat(s, konten["whatsapp"], "+491713920042", "Wer kommt?", gruppe="familie", zeit="2026-11-25T09:00:00+01:00")

    def titel(ergebnis):
        return [u["id"] for u in ergebnis["unterhaltungen"]]

    # Wartet auf mich (#754, wie die Marke „Braucht dich“): Fragen an mich, auch in Gruppen, dazu jede direkte Unterhaltung, deren
    # letzte Nachricht eingehend und älter als die Frist ist. Nach `offen_tage` verfällt beides, auch eine Frage (`uralt`).
    fragen = [gruppe, alt["unterhaltung"]]
    assert titel(s.wartet_auf_mich(jetzt=JETZT)) == fragen
    assert titel(s.wartet_auf_mich(jetzt="2026-12-01T08:00:00+01:00")) == [frisch["unterhaltung"], *fragen]  # genau 24 Stunden
    assert titel(s.wartet_auf_mich(jetzt="2026-12-01T07:59:59+01:00")) == fragen
    # Ich warte: letzte Nachricht von mir mit einer Frage; ein Zitat oder eine Adresse mit „?“ ist keine.
    assert titel(s.ich_warte(jetzt=JETZT)) == [frage["unterhaltung"]]
    # Von Hand markieren: nur wenn die letzte Nachricht von mir ist; die nächste Nachricht hebt es auf.
    for wer in HANDELNDE:
        with fehler("nur_ich"):
            s.unterhaltung_wartend(zitat["unterhaltung"], True, wer=wer)
    for nummer in (alt["unterhaltung"], gruppe):
        with fehler("wartend_nicht_moeglich"):
            s.unterhaltung_wartend(nummer, True)
    with fehler("unbekannt"):
        s.unterhaltung_wartend(999, True)
    stand = s.stand()
    assert s.unterhaltung_wartend(zitat["unterhaltung"], True)["wartend"] is True and s.stand() == stand + 1
    assert s.unterhaltung_wartend(zitat["unterhaltung"], True)["wartend"] is True and s.stand() == stand + 1
    assert titel(s.ich_warte(jetzt=JETZT)) == [zitat["unterhaltung"], frage["unterhaltung"]]
    assert s.unterhaltung_wartend(zitat["unterhaltung"], False)["wartend"] is False and titel(s.ich_warte(jetzt=JETZT)) == [frage["unterhaltung"]]
    assert s.unterhaltung_wartend(alt["unterhaltung"], False)["wartend"] is False  # nichts zurückzunehmen ist kein Fehler
    s.unterhaltung_wartend(zitat["unterhaltung"], True)
    mail(s, konten["mail"], "wolfgang@sommer-familie.example", "Danke!", faden=f"faden-{0}", zeit="2026-11-26T09:00:00+01:00")
    antwort = s.rohnachricht_aufnehmen(konten["mail"], {
        "kennung": "<antwort@test.example>", "unterhaltung": {"kennung": s.db.execute(
            "SELECT quelle_kennung FROM unterhaltungen WHERE id = ?", (zitat["unterhaltung"],)).fetchone()[0], "art": "direkt"},
        "zeit": "2026-11-27T09:00:00+01:00", "von": {"art": "mail", "wert": "wolfgang@sommer-familie.example"},
        "an": [{"art": "mail", "wert": "robin@keller.example"}], "text": "Danke dir."})
    assert antwort["unterhaltung"] == zitat["unterhaltung"] and s.unterhaltung(zitat["unterhaltung"])["wartend"] is False
    assert zitat["unterhaltung"] not in titel(s.ich_warte(jetzt=JETZT)) and zitat["unterhaltung"] in titel(s.wartet_auf_mich(jetzt=JETZT))
    # Je Person: Zählung an der Person und Liste nur mit ihr.
    ida = person_von(s, "ida@sommer-familie.example")
    assert titel(s.wartet_auf_mich(person=ida["id"], jetzt=JETZT)) == [alt["unterhaltung"]] and titel(s.ich_warte(person=ida["id"], jetzt=JETZT)) == []
    with fehler("unbekannt"):
        s.wartet_auf_mich(person=999)
    with fehler("zeitpunkt"):
        s.ich_warte(jetzt="gestern")
    assert beantwortet["unterhaltung"] not in titel(s.wartet_auf_mich(jetzt=JETZT)) + titel(s.ich_warte(jetzt=JETZT))
    s.schliessen()


def test_offenes_in_abschnitten_und_die_zaehlung_an_der_person(welt):
    s, konten = welt
    for n in range(7):  # je Person ein Verlauf (#382): sieben warten auf mich, auf sieben warte ich, bei sieben ist alles klar
        mail(s, konten["mail"], f"ida{n}@sommer-familie.example", f"Frage {n}", zeit=f"2026-11-{10 + n:02d}T09:00:00+01:00")
        mail(s, konten["mail"], f"mehmet{n}@yilmaz-elektro.example", f"Geht das am {n}.?", zeit=f"2026-11-{10 + n:02d}T10:00:00+01:00", ausgehend=True)
        mail(s, konten["mail"], f"nina{n}@vogel-gartenbau.example", "Alles klar, bis dann.", zeit=f"2026-11-{10 + n:02d}T11:00:00+01:00", ausgehend=True)
    for liste in (s.wartet_auf_mich, s.ich_warte):
        alle = liste(jetzt=JETZT, anzahl=200)["unterhaltungen"]
        assert len(alle) == 7
        gesammelt, marke = [], None
        while True:
            abschnitt = liste(vor=marke, anzahl=3, jetzt=JETZT)
            gesammelt += abschnitt["unterhaltungen"]
            marke = abschnitt["weiter"]
            if marke is None:
                break
        assert gesammelt == alle
    with s._schreiben() as db:  # die Zählung an der Person rechnet mit der Uhr von jetzt
        db.execute("UPDATE nachrichten SET zeit = ?", (testuhr.vor(3),))
        db.execute("UPDATE unterhaltungen SET letzte_zeit = ?", (testuhr.vor(3),))
    assert person_von(s, "ida0@sommer-familie.example")["offen"] == {"wartet_auf_mich": 1, "ich_warte": 0}
    assert person_von(s, "mehmet0@yilmaz-elektro.example")["offen"] == {"wartet_auf_mich": 0, "ich_warte": 1}


def test_kontakt_geschichte_ueber_alle_kanaele(monat):
    s, nummern = monat
    jonas = nummern["personen"]["Jonas Albrecht"]
    person = s.person(jonas)
    assert person["kontakt"] == {"erster": "2026-11-02T09:15:00Z", "letzter": "2026-11-13T07:40:00Z",
                                 "kanaele": ["linkedin", "mail", "whatsapp"], "unterhaltungen": 5}
    geschichte = s.unterhaltungen(person=jonas)["unterhaltungen"]
    assert [(u["konto"]["kanal"], u["titel"]) for u in geschichte] == [
        ("mail", "Protokoll Baubesprechung Lindenhof"), ("whatsapp", ""), ("mail", "Einladung: Baubesprechung Lindenhof"),
        ("mail", "Angebot Dachstuhl Lindenhof"), ("linkedin", "")]
    erste = s.unterhaltungen(person=jonas, anzahl=2)
    assert erste["unterhaltungen"] == geschichte[:2] and s.unterhaltungen(person=jonas, anzahl=200, vor=erste["weiter"])["unterhaltungen"] == geschichte[2:]
    assert [u["titel"] for u in s.unterhaltungen(person=jonas, kanal="mail", anzahl=1)["unterhaltungen"]] == ["Protokoll Baubesprechung Lindenhof"]
    # Aus einer Gruppe zählt als Kontakt nur, was die Person selbst geschrieben hat: Renate schreibt nur dort, einmal.
    renate = person_von(s, "+491713920043")
    assert renate["kontakt"]["erster"] == renate["kontakt"]["letzter"] == "2026-11-16T18:21:00Z" and renate["kontakt"]["kanaele"] == ["whatsapp"]
    # Eine Person ohne jede Nachricht.
    leer = s.person_anlegen({"name": "Onkel Bernd"})
    assert leer["kontakt"] == {"erster": None, "letzter": None, "kanaele": [], "unterhaltungen": 0} and leer["offen"] == {"wartet_auf_mich": 0, "ich_warte": 0}
    with fehler("unbekannt"):
        s.unterhaltungen(person=999)


def test_fuer_claude_fehlt_bei_personen_alles_verborgene(monat):
    # AC-20
    s, nummern = monat
    helene, ida = nummern["personen"]["Dr. Helene Voss"], nummern["personen"]["Ida Sommer"]
    karin = person_von(s, "k.oswald@beirat-lindenau.example")
    namen = [p["name"] for p in s.personen(fuer_claude=True)]
    assert "Dr. Helene Voss" not in namen and "Karin Oswald" not in namen and "Onkel Bernd" not in namen and len(namen) == len(s.personen()) - 2
    for nummer in (helene, karin["id"]):  # ausgenommen; nur im ausgenommenen Konto bekannt
        for lesen in (s.person, s.verlauf, lambda n, **k: s.unterhaltungen(person=n, **k), lambda n, **k: s.wartet_auf_mich(person=n, **k),
                      lambda n, **k: s.ich_warte(person=n, **k), lambda n, **k: s.vorschlaege(person=n, **k)):
            with fehler("unbekannt"):
                lesen(nummer, fuer_claude=True)
            lesen(nummer)  # der Betreiber sieht alles
    # Karin schreibt Ida auch privat in Kopie: Jetzt kennt Claude sie, aber nur mit dem, was im offenen Postfach vorkommt.
    konto = nummern["konten"]["mail-privat"]
    s.rohnachricht_aufnehmen(konto, {"kennung": "<gruss@test.example>", "zeit": "2026-11-20T10:00:00+01:00",
                                     "von": {"art": "mail", "wert": "karin.oswald@oswald-privat.example", "name": "Karin Oswald"},
                                     "an": [{"art": "mail", "wert": "robin@keller.example"}], "text": "Schönen Gruß!"})
    privat = person_von(s, "karin.oswald@oswald-privat.example")
    s.vorschlag_entscheiden(s.vorschlaege(person=privat["id"])[0]["id"], True, ziel=karin["id"])
    assert len(s.person(karin["id"])["kennungen"]) == 2 and s.person(karin["id"])["kontakt"]["unterhaltungen"] == 2
    fuer_claude = s.person(karin["id"], fuer_claude=True)
    assert [k["wert"] for k in fuer_claude["kennungen"]] == ["karin.oswald@oswald-privat.example"]
    assert fuer_claude["kontakt"] == {"erster": "2026-11-20T09:00:00Z", "letzter": "2026-11-20T09:00:00Z", "kanaele": ["mail"], "unterhaltungen": 1}
    assert fuer_claude["zusammengefuehrt"] == []
    assert [u["konto"]["bezeichnung"] for u in s.unterhaltungen(person=karin["id"], fuer_claude=True)["unterhaltungen"]] == ["Mail privat"]
    # Der Verlauf nennt Claude nichts über die Person, die in ihr aufgegangen ist (die kennt Claude nicht mehr einzeln).
    assert "zusammengefuehrt" in [e["art"] for e in s.verlauf(karin["id"])["eintraege"]]
    assert "zusammengefuehrt" not in [e["art"] for e in s.verlauf(karin["id"], fuer_claude=True)["eintraege"]]
    # Einzelheiten bekommt Claude aus dem Verlauf nicht: Die Adresse aus dem ausgenommenen Konto stünde sonst dort.
    assert "beirat-lindenau" in json.dumps(s.verlauf(karin["id"]), ensure_ascii=False)
    fuer_claude_verlauf = s.verlauf(karin["id"], fuer_claude=True)["eintraege"]
    assert fuer_claude_verlauf and all(e["angaben"] == {} for e in fuer_claude_verlauf)
    assert "beirat-lindenau" not in json.dumps([s.person(karin["id"], fuer_claude=True), s.personen(fuer_claude=True), fuer_claude_verlauf,
                                                s.vorschlaege(fuer_claude=True), s.vorschlaege(stand="angenommen", fuer_claude=True)])
    # Offenes: Helenes Unterhaltung wartet auf mich; in Claudes Liste und in jeder Zählung fehlt sie.
    # Das Feld wichtig (#207) gibt es nur für den Betreiber; verglichen wird ohne es.
    alle = [{k: v for k, v in u.items() if k not in ("wichtig", "bewertung", "claude_sieht", "vorgang", "entwurf_bereit")} for u in s.wartet_auf_mich(jetzt=JETZT, anzahl=200)["unterhaltungen"]]
    claude = s.wartet_auf_mich(jetzt=JETZT, anzahl=200, fuer_claude=True)["unterhaltungen"]
    fehlt = [u for u in alle if u not in claude]
    assert fehlt and all(any(b["person"] and b["person"]["id"] in (helene, karin["id"]) for b in u["beteiligte"]) for u in fehlt)
    assert s.person(ida, fuer_claude=True)["offen"] == s.person(ida)["offen"]


# ---- Vergessen (AC-22) ---------------------------------------------------------------------------------------------

def test_person_vergessen_loescht_die_person_und_laesst_die_nachrichten(mehmet):
    s, konten = mehmet
    per_mail, per_chat = paar(s)
    mail(s, konten["mail"], "jonas@albrecht-holzbau.example", name="Jonas Albrecht")
    jonas = person_von(s, "jonas@albrecht-holzbau.example")["id"]
    s.person_aendern(per_chat["id"], {"notiz": "Geheime Notiz", "merkmale": ["Wichtig"], "name": "Mehmet Y."})
    s.person_aendern(per_mail["id"], {"notiz": "Elektriker", "merkmale": ["Handwerk"]})
    s.personen_zusammenfuehren(per_mail["id"], per_chat["id"])
    s.kennung_zuordnen(per_mail["id"], {"art": "telefon", "wert": "030 23125118"})
    with s._schreiben() as db:
        db.execute("INSERT INTO einordnungen (art, person_id, text, wer, am) VALUES ('zusammenfassung', ?, 'Zuverlässig.', 'claude', 'x')", (per_mail["id"],))
        db.execute("INSERT INTO einordnungen (art, person_id, text, wer, am) VALUES ('zusammenfassung', ?, 'Alt.', 'claude', 'x')", (per_chat["id"],))
        db.execute("INSERT INTO vorschlaege (person_a, person_b, grund, wer, am) VALUES (?, ?, 'claude', 'claude', 'x')", tuple(sorted((per_mail["id"], jonas))))
    nachrichten = [tuple(z) for z in s.db.execute("SELECT * FROM nachrichten ORDER BY id")]
    for wer in HANDELNDE:
        with fehler("nur_ich"):
            s.person_vergessen(per_mail["id"], wer=wer)
    assert s.person_vergessen(per_mail["id"]) == {"vergessen": True, "kennungen": 3}
    # Weg sind: die Person, die in ihr aufgegangene, Notizen, Merkmale, Einordnungen, Vorschläge, Zusammenführungen, Verlauf.
    assert [p["id"] for p in s.personen()] == [jonas]
    for tabelle in ("merkmale", "einordnungen", "vorschlaege", "vorschlag_belege", "zusammenfuehrungen"):
        assert s.db.execute(f"SELECT COUNT(*) FROM {tabelle}").fetchone()[0] == 0, tabelle
    alles = json.dumps(inhalt(s, ohne=("nachrichten", "volltext", "kennungen", "unterhaltungen", "signaturen")), ensure_ascii=False)
    for spur in ("Geheime Notiz", "Elektriker", "Mehmet Y.", "Wichtig", "Zuverlässig", "yilmaz", "04069035", "23125118"):
        assert spur not in alles, spur
    assert not s.db.execute("SELECT 1 FROM verlauf WHERE gegenstand = 'person' AND gegenstand_id IN (?, ?)", (per_mail["id"], per_chat["id"])).fetchone()
    assert [tuple(z) for z in s.db.execute("SELECT wer, gegenstand_id, art, angaben FROM verlauf WHERE gegenstand = 'vergessen'")] == [
        ("ich", per_mail["id"], "vergessen", "{}")]
    for handlung in (lambda: s.person(per_mail["id"]), lambda: s.person(per_chat["id"]), lambda: s.person_vergessen(per_mail["id"])):
        with fehler("unbekannt"):
            handlung()
    # Die Nachrichten bleiben, als Nachrichten ohne Kontakt, und sind weiter zu finden.
    assert [tuple(z) for z in s.db.execute("SELECT * FROM nachrichten ORDER BY id")] == nachrichten
    assert len(s.suche("Grundriss")["treffer"]) == 1 and s.suche("Grundriss")["treffer"][0]["von"]["person"] is None
    beteiligte = [b for u in s.unterhaltungen()["unterhaltungen"] for b in u["beteiligte"] if b["wert"] in (MEHMET_MAIL, MEHMET_TELEFON)]
    assert len(beteiligte) == 2 and all(b["person"] is None and b["name"] == "Mehmet Yilmaz" for b in beteiligte)
    # Und es entsteht von selbst keine neue Person: nicht durch neue Nachrichten, nicht durch den Abgleich.
    mail(s, konten["mail"], MEHMET_MAIL, "Noch eine Frage?\nMobil 0176 04069035", name="Mehmet Yilmaz")
    chat(s, konten["whatsapp"], MEHMET_TELEFON, "Hallo?", name="Mehmet Yilmaz")
    assert s.personen_abgleichen() == {"personen": 0, "vorschlaege": 0}
    assert [p["id"] for p in s.personen()] == [jonas] and s.vorschlaege() == []
    # Der Betreiber kann die Adresse später ausdrücklich wieder einer Person geben.
    neu = s.person_anlegen({"name": "Mehmet Yilmaz", "kennungen": [{"art": "mail", "wert": MEHMET_MAIL}]})
    assert neu["kontakt"]["unterhaltungen"] == 2 and neu["id"] not in (per_mail["id"], per_chat["id"])


# ---- Befunde der unabhängigen Prüfung ------------------------------------------------------------------------------

def drei(s, konten):
    for wert in ("a@eins.example", "b@zwei.example", "c@drei.example"):
        mail(s, konten["mail"], wert, f"Gruß von {wert[0]}")
    return [person_von(s, w)["id"] for w in ("a@eins.example", "b@zwei.example", "c@drei.example")]


def test_vergessen_einer_ausgenommenen_person_legt_nichts_offen(welt):
    s, konten = welt
    u = mail(s, konten["mail"], "kanzlei@steuerberatung-voss.example", "Entwurf der Erklärung anbei.", name="Dr. Helene Voss")["unterhaltung"]
    helene = person_von(s, "kanzlei@steuerberatung-voss.example")["id"]
    s.person_aendern(helene, {"nicht_fuer_claude": True})
    s.person_vergessen(helene)
    assert s.unterhaltungen(fuer_claude=True)["unterhaltungen"] == [] and s.suche("Erklärung", fuer_claude=True)["treffer"] == []
    with fehler("unbekannt"):
        s.unterhaltung(u, fuer_claude=True)
    assert s.unterhaltung(u)["id"] == u and len(s.suche("Erklärung")["treffer"]) == 1
    # Auch ein Termin mit dieser Adresse bleibt verborgen.
    kalender = s.konto_anlegen({"kanal": "kalender", "kurzname": "kalender", "bezeichnung": "Kalender"})["id"]
    s.termin_aufnehmen(kalender, {"kennung": "t1", "titel": "Besprechung", "beginn": "2026-11-24T17:00:00+01:00",
                                  "teilnehmer": [{"art": "mail", "wert": "kanzlei@steuerberatung-voss.example"}]})
    assert s.termine(fuer_claude=True) == [] and len(s.termine()) == 1
    # Gibt der Betreiber die Adresse später wieder einer Person, trägt diese das Kennzeichen sichtbar und kann es aufheben.
    neu = s.person_anlegen({"name": "Helene Voss", "kennungen": [{"art": "mail", "wert": "kanzlei@steuerberatung-voss.example"}]})
    assert neu["nicht_fuer_claude"] is True and s.unterhaltungen(fuer_claude=True)["unterhaltungen"] == []
    s.person_aendern(neu["id"], {"nicht_fuer_claude": False})
    assert [x["id"] for x in s.unterhaltungen(fuer_claude=True)["unterhaltungen"]] == [u]


def test_termin_mit_person_die_ein_offener_vorschlag_verbirgt(welt):
    s, konten = welt
    mail(s, konten["mail"], "kanzlei@steuerberatung-voss.example", name="Dr. Helene Voss")
    s.person_aendern(person_von(s, "kanzlei@steuerberatung-voss.example")["id"], {"nicht_fuer_claude": True})
    chat(s, konten["signal"], "+4917604069077", name="Helene Voss")
    kalender = s.konto_anlegen({"kanal": "kalender", "kurzname": "kalender", "bezeichnung": "Kalender"})["id"]
    s.termin_aufnehmen(kalender, {"kennung": "t1", "titel": "Besprechung", "beginn": "2026-11-24T17:00:00+01:00",
                                  "teilnehmer": [{"art": "telefon", "wert": "+4917604069077"}]})
    assert s.termine(fuer_claude=True) == [] and len(s.termine()) == 1
    s.vorschlag_entscheiden(s.vorschlaege()[0]["id"], False)
    assert len(s.termine(fuer_claude=True)) == 1


def test_zuruecknehmen_nur_die_juengste_zuerst_auch_bei_demselben_ziel(welt):
    s, konten = welt
    a, b, c = drei(s, konten)
    for nummer, notiz in ((a, "na"), (b, "nb"), (c, "nc")):
        s.person_aendern(nummer, {"notiz": notiz})
    s.person_aendern(b, {"nicht_fuer_claude": True})
    s.person_aendern(c, {"nicht_fuer_claude": True})
    vorher = [s.person(n) for n in (a, b, c)]
    erste = s.personen_zusammenfuehren(a, b)["zusammenfuehrung"]
    zweite = s.personen_zusammenfuehren(a, c)["zusammenfuehrung"]
    with fehler("zusammenfuehrung_reihenfolge"):
        s.zusammenfuehrung_zuruecknehmen(erste)
    assert s.person(a)["nicht_fuer_claude"] is True and s.unterhaltungen(fuer_claude=True)["unterhaltungen"] == []
    s.zusammenfuehrung_zuruecknehmen(zweite)
    assert s.person(a)["nicht_fuer_claude"] is True  # B ruht noch in A
    s.zusammenfuehrung_zuruecknehmen(erste)
    assert [s.person(n) for n in (a, b, c)] == vorher
    assert [x["beteiligte"][0]["wert"] for x in s.unterhaltungen(fuer_claude=True)["unterhaltungen"]] == ["a@eins.example"]
    # Nach dem Zurücknehmen hält das Abbild nichts mehr fest (keine Notizen, keine Merkmale).
    assert {z[0] for z in s.db.execute("SELECT abbild FROM zusammenfuehrungen")} == {"{}"}


def test_kennzeichen_geht_beim_loesen_und_trennen_mit(welt):
    s, konten = welt
    a, b, c = drei(s, konten)
    # Lösen aus einer verborgenen Person: Der neue Kontakt ist ebenfalls verborgen.
    s.kennung_zuordnen(a, {"art": "mail", "wert": "a@eins.example"})  # bestätigt; a ist damit gepflegt
    s.person_aendern(a, {"nicht_fuer_claude": True})
    chat(s, konten["whatsapp"], "+491713920070", "Hallo von a")
    n = person_von(s, "+491713920070")["id"]
    s.person_aendern(n, {"notiz": "gepflegt"})
    with fehler("kennung_vergeben"):
        s.kennung_zuordnen(a, {"art": "telefon", "wert": "+491713920070"})
    s.person_aendern(n, {"notiz": ""})
    geloest = s.kennung_loesen(a, {"art": "mail", "wert": "a@eins.example"})
    assert geloest["neu"]["nicht_fuer_claude"] is True
    # Kennzeichen gesetzt, während B in C ruht; nach dem Trennen gilt es für beide.
    nummer = s.personen_zusammenfuehren(c, b)["zusammenfuehrung"]
    s.person_aendern(c, {"nicht_fuer_claude": True})
    assert s.unterhaltungen(fuer_claude=True)["unterhaltungen"] == [x for x in s.unterhaltungen(fuer_claude=True)["unterhaltungen"]
                                                                   if x["beteiligte"][0]["wert"] == "+491713920070"]
    getrennt = s.zusammenfuehrung_zuruecknehmen(nummer)
    assert getrennt["ziel"]["nicht_fuer_claude"] is True and getrennt["quelle"]["nicht_fuer_claude"] is True
    assert all(x["beteiligte"][0]["wert"] == "+491713920070" for x in s.unterhaltungen(fuer_claude=True)["unterhaltungen"])


def test_vorschlaege_einer_ruhenden_person_gelten_fuer_die_bleibende(welt):
    s, konten = welt
    a, b, x = drei(s, konten)
    s.person_aendern(a, {"nicht_fuer_claude": True})
    with s._schreiben() as db:
        db.execute("INSERT INTO vorschlaege (person_a, person_b, grund, wer, am) VALUES (?, ?, 'gleicher_name', 'dienst', 'x')", (b, x))
    assert [p["id"] for p in s.personen(fuer_claude=True)] == [b, x]
    nummer = s.personen_zusammenfuehren(a, b)["zusammenfuehrung"]
    # Der offene Vorschlag mit X hängt jetzt (auch) an A, und A ist ausgenommen: X bleibt für Claude verborgen, bis entschieden ist.
    (offen,) = s.vorschlaege()
    assert {p["id"] for p in offen["personen"]} == {a, x} and s.personen(fuer_claude=True) == []
    assert s.unterhaltungen(fuer_claude=True)["unterhaltungen"] == []
    s.zusammenfuehrung_zuruecknehmen(nummer)
    (offen,) = s.vorschlaege()
    assert {p["id"] for p in offen["personen"]} == {b, x} and [p["id"] for p in s.personen(fuer_claude=True)] == [b, x]
    s.vorschlag_entscheiden(offen["id"], False)
    assert s.vorschlaege() == [] and {v["grund"] for v in s.vorschlaege(stand="verworfen")} == {"gleicher_name", "getrennt"}


def test_verworfenes_paar_bleibt_verworfen_wenn_eine_seite_aufgeht(welt):
    s, konten = welt
    mail(s, konten["mail"], "mehmet@yilmaz-elektro.example", name="Mehmet Yilmaz")
    mail(s, konten["mail"], "m.yilmaz@yilmaz-privat.example", name="Mehmet Yilmaz")
    mail(s, konten["mail"], "c@drei.example")
    eins, zwei, c = (person_von(s, w)["id"] for w in ("mehmet@yilmaz-elektro.example", "m.yilmaz@yilmaz-privat.example", "c@drei.example"))
    s.vorschlag_entscheiden(s.vorschlaege()[0]["id"], False)
    s.personen_zusammenfuehren(c, zwei)
    s.person_aendern(c, {"name": "Mehmet Yilmaz"})
    s.personen_abgleichen()
    assert s.vorschlaege() == []


def test_nur_der_product_owner_legt_konten_eigene_kennungen_und_gruppen_fest(welt):
    s, konten = welt
    mail(s, konten["mail"], IDA_MAIL, name="Ida Sommer")
    gruppe = s.gruppe_melden(konten["whatsapp"], {"kennung": "g", "titel": "Familie"})["id"]
    stand = s.stand()
    for wer in HANDELNDE:
        for handlung in (lambda: s.eigene_kennung_anlegen({"art": "mail", "wert": IDA_MAIL}, wer=wer), lambda: s.gruppe_waehlen(gruppe, True, wer=wer),
                         lambda: s.konto_anlegen({"kanal": "mail", "kurzname": "neu", "bezeichnung": "Neu"}, wer=wer)):
            with fehler("nur_ich"):
                handlung()
    assert s.stand() == stand and person_von(s, IDA_MAIL)["name"] == "Ida Sommer"


def test_vergessen_laesst_nichts_im_verlauf_anderer_und_eine_neue_person_erbt_nichts(welt):
    s, konten = welt
    a, b, c = drei(s, konten)
    s.person_aendern(b, {"notiz": "Geheimnis von B", "merkmale": ["Patient"]})
    erste = s.personen_zusammenfuehren(a, b)["zusammenfuehrung"]
    zweite = s.personen_zusammenfuehren(a, c)["zusammenfuehrung"]
    s.zusammenfuehrung_zuruecknehmen(zweite)
    s.zusammenfuehrung_zuruecknehmen(erste)
    s.person_vergessen(c)  # die Person mit der höchsten Nummer: Die Datenbank vergibt diese Nummer wieder
    s.person_vergessen(b)
    alles = json.dumps(inhalt(s, ohne=("nachrichten", "volltext", "kennungen", "unterhaltungen")), ensure_ascii=False)
    assert "Geheimnis" not in alles and "Patient" not in alles
    assert all("mit" not in e["angaben"] for e in s.verlauf(a)["eintraege"])
    mail(s, konten["mail"], "clara@neu.example", name="Clara Neu")
    clara = person_von(s, "clara@neu.example")
    assert [e["art"] for e in s.verlauf(clara["id"])["eintraege"]] == ["entstanden"]
    assert "Clara" not in json.dumps(s.verlauf(a), ensure_ascii=False)


def _ohne_geaendert(s, stand: dict) -> dict:
    """`inhalt` ohne den Zeitpunkt „geändert“ der Personen (er zählt beim Rückgängig weiter, wie beim Zurücknehmen)."""
    spalte = [n for n, z in enumerate(s.db.execute("SELECT name FROM pragma_table_info('personen')")) if z[0] == "geaendert"][0]
    return {**stand, "personen": [z[:spalte] + z[spalte + 1:] for z in stand["personen"]]}


def test_eine_adresse_aus_einer_zusammenfuehrung_laesst_sich_abtrennen(mehmet):
    # #415 Teil 2: „Abtrennen“ gilt für jede Adresse, auch für eine, die mit einer Zusammenführung kam.
    s, _ = mehmet
    per_mail, per_chat = paar(s)
    s.person_aendern(per_chat["id"], {"notiz": "Chat"})
    nummer = s.personen_zusammenfuehren(per_mail["id"], per_chat["id"])["zusammenfuehrung"]
    geloest = s.kennung_loesen(per_mail["id"], {"art": "telefon", "wert": MEHMET_TELEFON})
    assert [k["wert"] for k in geloest["person"]["kennungen"]] == [MEHMET_MAIL]
    assert geloest["neu"]["id"] not in (per_mail["id"], per_chat["id"]) and [k["wert"] for k in geloest["neu"]["kennungen"]] == [MEHMET_TELEFON]
    # Die Zusammenführung lässt sich danach weiter zurücknehmen; die abgetrennte Nummer bleibt beim neuen Kontakt.
    s.zusammenfuehrung_zuruecknehmen(nummer)
    assert s.person(per_chat["id"])["notiz"] == "Chat" and s.person(per_chat["id"])["kennungen"] == []
    assert [k["wert"] for k in s.person(geloest["neu"]["id"])["kennungen"]] == [MEHMET_TELEFON]


def test_abtrennen_laesst_sich_vollstaendig_rueckgaengig_machen(mehmet):
    s, konten = mehmet
    per_mail, per_chat = paar(s)
    s.person_aendern(per_chat["id"], {"notiz": "Chat", "nicht_fuer_claude": True})
    nummer = s.personen_zusammenfuehren(per_mail["id"], per_chat["id"])["zusammenfuehrung"]
    s.kennung_zuordnen(per_mail["id"], {"art": "telefon", "wert": "030 23125118"})  # kommt in keiner Unterhaltung vor
    for wert in (MEHMET_TELEFON, "+493023125118"):  # mit neuem Kontakt und ohne
        vorher, person = inhalt(s, ohne=("stand", "nummern")), s.person(per_mail["id"])
        geloest = s.kennung_loesen(per_mail["id"], {"art": "telefon", "wert": wert})
        assert (geloest["neu"] is None) == (wert == "+493023125118")
        for wer in HANDELNDE:
            with fehler("nur_ich"):
                s.kennung_loesen_zuruecknehmen(per_mail["id"], {"art": "telefon", "wert": wert}, wer=wer)
        zurueck = s.kennung_loesen_zuruecknehmen(per_mail["id"], {"art": "telefon", "wert": wert})
        # Die Person steht da wie vorher, der neue Kontakt ist weg, und jede Zeile jeder Tabelle (auch der Verlauf) ist wie vorher.
        assert zurueck == s.person(per_mail["id"]) and {**zurueck, "geaendert": ""} == {**person, "geaendert": ""}
        assert _ohne_geaendert(s, inhalt(s, ohne=("stand", "nummern"))) == _ohne_geaendert(s, vorher)
        with fehler("abtrennung_zurueck"):  # zweimal geht nicht
            s.kennung_loesen_zuruecknehmen(per_mail["id"], {"art": "telefon", "wert": wert})
    # Die Zusammenführung lässt sich danach wie gewohnt zurücknehmen.
    s.zusammenfuehrung_zuruecknehmen(nummer)
    assert [k["wert"] for k in s.person(per_chat["id"])["kennungen"]] == [MEHMET_TELEFON]


_TELEFON, _BUERO = {"art": "telefon", "wert": MEHMET_TELEFON}, {"art": "telefon", "wert": "+493023125118"}  # das Büro: ohne Unterhaltung
_NACH_DEM_ABTRENNEN = {  # was seither am neuen Kontakt oder an der Adresse geschah
    "notiz": (_TELEFON, lambda s, person, neu: s.person_aendern(neu, {"notiz": "gepflegt"})),
    "weitere_adresse": (_TELEFON, lambda s, person, neu: s.kennung_zuordnen(neu, {"art": "mail", "wert": "mehmet@privat.example"})),
    "aufgegangen": (_TELEFON, lambda s, person, neu: s.kennung_zuordnen(person, _TELEFON)),
    "claude_ordnet_ein": (_TELEFON, lambda s, person, neu: s.db.execute(
        "INSERT INTO einordnungen (art, person_id, text, wer, am) VALUES ('zusammenfassung', ?, 'Elektriker.', 'claude', 'x')", (neu,))),
    "anderswo_zugeordnet": (_BUERO, lambda s, person, neu: s.person_anlegen({"name": "Büro Yilmaz", "kennungen": [_BUERO]})),
    "anderswo_wieder_geloest": (_BUERO, lambda s, person, neu: s.kennung_loesen(
        s.person_anlegen({"name": "Büro Yilmaz", "kennungen": [_BUERO]})["id"], _BUERO)),
    "stil_festgelegt": (_TELEFON, lambda s, person, neu: s.stil_aendern(neu, "du_sie", "du")),
    "claude_fasst_zusammen": (_TELEFON, lambda s, person, neu: s.extrakt_setzen(
        s.db.execute("SELECT id FROM nachrichten ORDER BY id DESC LIMIT 1").fetchone()[0], "Kurz.", person=neu)),
}


@pytest.mark.parametrize("was", list(_NACH_DEM_ABTRENNEN))
def test_rueckgaengig_nach_abtrennen_nur_solange_der_neue_kontakt_unberuehrt_ist(mehmet, was):
    s, _ = mehmet
    per_mail, per_chat = paar(s)
    s.personen_zusammenfuehren(per_mail["id"], per_chat["id"])
    s.kennung_zuordnen(per_mail["id"], _BUERO)
    angabe, aendern = _NACH_DEM_ABTRENNEN[was]
    with fehler("abtrennung_zurueck"):  # noch nichts abgetrennt
        s.kennung_loesen_zuruecknehmen(per_mail["id"], angabe)
    neu = s.kennung_loesen(per_mail["id"], angabe)["neu"]
    aendern(s, per_mail["id"], neu and neu["id"])
    vorher = inhalt(s)
    with fehler("abtrennung_zurueck"):
        s.kennung_loesen_zuruecknehmen(per_mail["id"], angabe)
    assert inhalt(s) == vorher


def test_grenzen_nach_einer_zusammenfuehrung_sperren_die_pflege_nicht(welt):
    s, konten = welt
    a, b, _ = drei(s, konten)
    s.person_aendern(a, {"notiz": "a" * 10_000, "merkmale": [f"a{n}" for n in range(30)]})
    s.person_aendern(b, {"notiz": "b" * 10_000, "merkmale": [f"b{n}" for n in range(30)]})
    person = s.personen_zusammenfuehren(a, b)["person"]
    assert len(person["notiz"]) == 20_002 and len(person["merkmale"]) == 60
    kuerzer = s.person_aendern(a, {"merkmale": person["merkmale"][:-1], "notiz": person["notiz"][:-1]})  # weniger geht
    assert len(kuerzer["merkmale"]) == 59 and len(kuerzer["notiz"]) == 20_001
    with fehler("merkmale_viele"):
        s.person_aendern(a, {"merkmale": kuerzer["merkmale"] + ["neu"]})
    with fehler("notiz"):
        s.person_aendern(a, {"notiz": kuerzer["notiz"] + "x"})


def test_lange_zeilen_und_viele_signaturen_bremsen_nicht(welt):
    import time
    from inbox import regeln
    s, konten = welt
    beginn = time.monotonic()
    assert regeln.enthaelt_frage("a" * 300_000) is False and regeln.enthaelt_frage("a" * 300_000 + " b?") is True
    assert regeln.signatur_nummern("0171 3920042 " + "1" * 300_000) == []
    chat(s, konten["whatsapp"], MEHMET_TELEFON, name="Mehmet")
    for n in range(300):
        mail(s, konten["mail"], "jonas@albrecht-holzbau.example", f"Mail {n}\nRückruf bitte an 0176 04069035", name="Jonas Albrecht")
    assert time.monotonic() - beginn < 5
    (vorschlag,) = s.vorschlaege()
    assert vorschlag["grund"] == "signatur" and len(vorschlag["belege"]) == 20  # wenige Belege genügen


def test_vorschlag_dessen_belege_claude_nicht_sehen_darf(welt):
    s, konten = welt
    geheim = s.konto_anlegen({"kanal": "mail", "kurzname": "beirat", "bezeichnung": "Beirat", "nicht_fuer_claude": True})["id"]
    chat(s, konten["whatsapp"], MEHMET_TELEFON, name="Mehmet")
    mail(s, konten["mail"], MEHMET_MAIL, "Ohne Signatur", name="M. Yilmaz")
    verborgen = mail(s, geheim, MEHMET_MAIL, "Vertraulich.\nMobil 0176 04069035")["nachricht"]
    assert [v["belege"] for v in s.vorschlaege()] == [[verborgen]] and s.vorschlaege(fuer_claude=True) == []
    assert person_von(s, MEHMET_MAIL)["vorschlaege"] == 1 and s.person(person_von(s, MEHMET_MAIL)["id"], fuer_claude=True)["vorschlaege"] == 0
    offen = mail(s, konten["mail"], MEHMET_MAIL, "Jetzt offen.\nMobil 0176 04069035")["nachricht"]
    assert [v["belege"] for v in s.vorschlaege(fuer_claude=True)] == [[offen]] and [v["belege"] for v in s.vorschlaege()] == [[verborgen, offen]]
    # Kanäle einer Person: für Claude nur die, in denen es sie sehen darf.
    chat(s, s.konto_anlegen({"kanal": "signal", "kurzname": "signal-geheim", "bezeichnung": "S", "nicht_fuer_claude": True})["id"], MEHMET_TELEFON)
    mehmet = person_von(s, MEHMET_TELEFON)["id"]
    assert s.person(mehmet)["kontakt"]["kanaele"] == ["signal", "whatsapp"] and s.person(mehmet, fuer_claude=True)["kontakt"]["kanaele"] == ["whatsapp"]


def test_markierung_ich_warte_gilt_nur_fuer_die_markierte_nachricht(welt):
    s, konten = welt
    u = mail(s, konten["mail"], IDA_MAIL, "Bis Freitag.", faden="f", zeit="2026-11-20T09:00:00+01:00", ausgehend=True)["unterhaltung"]
    s.unterhaltung_wartend(u, True)
    assert [x["id"] for x in s.ich_warte(jetzt=JETZT)["unterhaltungen"]] == [u]
    mail(s, konten["mail"], IDA_MAIL, "Nachtrag ohne Frage.", faden="f", zeit="2026-11-21T09:00:00+01:00", ausgehend=True)
    assert s.ich_warte(jetzt=JETZT)["unterhaltungen"] == [] and s.unterhaltung(u)["wartend"] is False


def test_ausgenommene_person_wird_nicht_nebenbei_uebernommen(welt):
    s, konten = welt
    mail(s, konten["mail"], IDA_MAIL, name="Ida Sommer")
    ida = person_von(s, IDA_MAIL)["id"]
    s.person_aendern(ida, {"nicht_fuer_claude": True})
    with fehler("kennung_vergeben"):
        s.person_anlegen({"name": "Ida", "kennungen": [{"art": "mail", "wert": IDA_MAIL}]})
    s.person_aendern(ida, {"nicht_fuer_claude": False, "name": "Ida S."})  # auch ein eigener Name heißt: gepflegt
    with fehler("kennung_vergeben"):
        s.person_anlegen({"name": "Ida", "kennungen": [{"art": "mail", "wert": IDA_MAIL}]})
