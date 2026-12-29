"""„Eine Firma?“ und von Claude angelegte Firmen (#655, Teil 4 von #639). Die feste Regel findet Firmenadressen mit mindestens zwei
Personen und stellt nur die Frage; Claude legt klare Fälle mit Beleg selbst an, unklare bleiben Frage. Jemand Neues von der Adresse einer
bekannten Firma kommt gleich dazu. Alles lässt sich zurücknehmen. Alle Daten sind erfunden."""
import pytest

from inbox import regeln
from inbox.regeln import Fehler
from test_personen import mail, person_von, welt  # noqa: F401 – Fixture

ALBRECHT = ("jonas@albrecht-holzbau.example", "Jonas Albrecht"), ("maren@albrecht-holzbau.example", "Maren Albrecht")
SIGNATUR = "\n\nViele Grüße\n{name}\nAlbrecht Holzbau GmbH\nTel. 0711 555123"


def fehler(code):
    return pytest.raises(Fehler, match=f"^{code}$")


def albrecht(s, konto, signatur=True):
    """Zwei Personen von albrecht-holzbau.example, auf Wunsch mit gleicher Firma in der Signatur: [(Person, Nachricht)]."""
    erg = []
    for adresse, name in ALBRECHT:
        nr = mail(s, konto, adresse, "Anbei das Angebot für den Dachstuhl." + (SIGNATUR.format(name=name) if signatur else ""), name=name)
        erg.append((person_von(s, adresse)["id"], nr["nachricht"] if isinstance(nr, dict) and "nachricht" in nr else None))
    return erg


def nachrichten_von(s, adresse):
    return [z[0] for z in s.db.execute("SELECT n.id FROM nachrichten n JOIN kennungen k ON k.id = n.absender_id WHERE k.wert = ? ORDER BY n.id",
                                       (adresse,))]


def alt_machen(s):
    """Die Fragen sind älter als die Wartezeit: Claude hat sie nicht beantwortet (fällt aus)."""
    s.db.execute("UPDATE firma_fragen SET am = '2026-01-01T00:00:00Z'")


def frage(s, domain="albrecht-holzbau.example"):
    return s.db.execute("SELECT * FROM firma_fragen WHERE domain = ?", (domain,)).fetchone()


# ---- feste Regel -----------------------------------------------------------------------------------------------------

def test_signatur_firma_nach_festen_regeln():
    text = "Hallo,\nanbei.\n\nViele Grüße\nJonas Albrecht\nAlbrecht Holzbau GmbH\nTel. 0711 555123"
    assert regeln.signatur_firma(text, "albrecht-holzbau.example") == "Albrecht Holzbau GmbH"
    assert regeln.signatur_firma("Grüße\nUwe\nBeirat Lindenau", "lindenau-online.example") == "Beirat Lindenau"
    assert regeln.signatur_firma("Grüße\nUwe", "lindenau-online.example") == ""
    assert regeln.signatur_firma("> Albrecht Holzbau GmbH\nDanke", "albrecht-holzbau.example") == ""  # Zitat zählt nicht


def test_regel_stellt_frage_und_legt_nichts_an(welt):
    s, konten = welt
    albrecht(s, konten["mail"])
    assert s.firma_fragen_suchen() == {"fragen": 1, "zugeordnet": 0}
    assert s.firmen() == []  # ohne Claude legt die Regel nichts an
    assert s.firma_fragen() == []  # noch wartet die Frage auf Claude
    alt_machen(s)
    (f,) = s.firma_fragen()
    assert (f["domain"], f["name"], f["signatur"]) == ("albrecht-holzbau.example", "Albrecht Holzbau GmbH", "Albrecht Holzbau GmbH")
    assert {p["name"] for p in f["personen"]} == {"Jonas Albrecht", "Maren Albrecht"}
    assert sorted(f["belege"]) == sorted(nachrichten_von(s, ALBRECHT[0][0]) + nachrichten_von(s, ALBRECHT[1][0]))
    assert [b["kanal"] for b in f["belege_verweise"]] == ["mail", "mail"]
    assert s.firma_fragen_suchen() == {"fragen": 0, "zugeordnet": 0}  # je Adresse höchstens eine Frage


def test_keine_frage_bei_mailanbieter_einzelner_person_sammeladresse_oder_bekannter_firma(welt):
    s, konten = welt
    for adresse, name in (("karin.oswald@gmx.de", "Karin Oswald"), ("uwe.brandt@gmx.de", "Uwe Brandt"),
                          ("lena@kraft-design.example", "Lena Kraft"), ("info@kraft-design.example", "Kraft Design"),
                          ("a@sommer-bau.example", "Anna Sommer"), ("b@sommer-bau.example", "Ben Sommer")):
        mail(s, konten["mail"], adresse, "Hallo", name=name)
    s.firma_anlegen({"name": "Sommer Bau", "adressen": ["sommer-bau.example"]})
    assert s.firma_fragen_suchen()["fragen"] == 0
    assert s.db.execute("SELECT COUNT(*) FROM firma_fragen").fetchone()[0] == 0


def test_ohne_gleiche_signatur_nennt_die_frage_den_namen_aus_der_adresse(welt):
    s, konten = welt
    albrecht(s, konten["mail"], signatur=False)
    s.firma_fragen_suchen()
    alt_machen(s)
    (f,) = s.firma_fragen()
    assert (f["name"], f["signatur"]) == ("Albrecht-Holzbau", "")


# ---- Claude ----------------------------------------------------------------------------------------------------------

def test_claude_legt_klare_firma_an_und_ordnet_zu(welt):
    s, konten = welt
    (jonas, _), (maren, _) = albrecht(s, konten["mail"])
    s.firma_fragen_suchen()
    (offen,) = s.firma_beurteilung_offen(regeln_jetzt(), 5)
    belege = nachrichten_von(s, ALBRECHT[0][0]) + nachrichten_von(s, ALBRECHT[1][0])
    erg = s.firma_frage_beurteilen(offen["frage"], "firma", "Gleiche Adresse, beide Signaturen nennen „Albrecht Holzbau GmbH“.", belege,
                                   name="Albrecht Holzbau", bezug="dienstleister")
    f = erg["firma"]
    assert (f["name"], f["bezug"], f["adressen"]) == ("Albrecht Holzbau", "dienstleister", ["albrecht-holzbau.example"])
    assert {p["id"] for p in f["personen"]} == {jonas, maren}
    assert s.db.execute("SELECT wer FROM firmen WHERE id = ?", (f["id"],)).fetchone()[0] == "claude"
    assert s.firma_fragen() == []
    (a,) = s.firmen_angelegt()
    assert (a["firma"]["id"], a["text"], sorted(a["belege"])) == (f["id"], "Gleiche Adresse, beide Signaturen nennen „Albrecht Holzbau GmbH“.", sorted(belege))
    assert s.firma_beurteilung_offen(regeln_jetzt(), 5) == []


def test_claude_firma_nur_mit_belegen_zweier_personen_von_der_adresse(welt):
    s, konten = welt
    albrecht(s, konten["mail"])
    mail(s, konten["mail"], "ida@sommer.example", "Hallo", name="Ida Sommer")
    s.firma_fragen_suchen()
    nummer = frage(s)["id"]
    jonas = nachrichten_von(s, ALBRECHT[0][0])
    with fehler("beleg_fehlt"):
        s.firma_frage_beurteilen(nummer, "firma", "Klar.", [], name="Albrecht Holzbau")
    with fehler("firma_beleg"):  # nur eine Person
        s.firma_frage_beurteilen(nummer, "firma", "Klar.", jonas, name="Albrecht Holzbau")
    with fehler("firma_beleg"):  # eine Nachricht von außerhalb der Firmenadresse
        s.firma_frage_beurteilen(nummer, "firma", "Klar.", jonas + nachrichten_von(s, "ida@sommer.example"), name="Albrecht Holzbau")
    with fehler("beurteilung_nummer"):  # keine Nachrichtennummern im Text
        s.firma_frage_beurteilen(nummer, "firma", f"Siehe {jonas[0]}.", jonas + nachrichten_von(s, ALBRECHT[1][0]), name="Albrecht Holzbau")
    with fehler("nur_ich"):
        s.firma_frage_beurteilen(nummer, "firma", "Klar.", jonas, name="Albrecht Holzbau", wer="ich")
    assert s.firmen() == []


def test_claude_unklar_bleibt_frage_mit_grund(welt):
    s, konten = welt
    albrecht(s, konten["mail"])
    s.firma_fragen_suchen()
    nummer = frage(s)["id"]
    s.firma_frage_beurteilen(nummer, "zweifel", "Die Adresse kann auch ein Mailanbieter sein.", [])
    assert s.firmen() == []
    (f,) = s.firma_fragen()  # sofort beim Betreiber, nicht erst nach der Wartezeit
    assert (f["urteil"], f["text"]) == ("zweifel", "Die Adresse kann auch ein Mailanbieter sein.")
    assert s.firma_beurteilung_offen(regeln_jetzt(), 5) == []  # einmal genügt
    with fehler("firma_frage_entschieden"):
        s.firma_frage_beurteilen(nummer, "zweifel", "Noch einmal.", [])


# ---- Betreiber -------------------------------------------------------------------------------------------------------

def test_betreiber_nein_und_firma_anlegen(welt):
    s, konten = welt
    albrecht(s, konten["mail"])
    for adresse, name in (("karin@lindenau-online.example", "Karin Oswald"), ("uwe@lindenau-online.example", "Uwe Brandt")):
        mail(s, konten["mail"], adresse, "Hallo", name=name)
    s.firma_fragen_suchen()
    alt_machen(s)
    nein, ja = frage(s, "lindenau-online.example")["id"], frage(s)["id"]
    s.firma_frage_entscheiden(nein, False)
    erg = s.firma_frage_entscheiden(ja, True, bezug="beteiligt")
    assert (erg["firma"]["name"], erg["firma"]["bezug"], len(erg["firma"]["personen"])) == ("Albrecht Holzbau GmbH", "beteiligt", 2)
    assert s.db.execute("SELECT wer FROM firmen").fetchone()[0] == "ich"
    assert s.firma_fragen() == [] and s.firmen_angelegt() == []  # was der Betreiber selbst anlegt, steht nicht unter „von Claude“
    with fehler("firma_frage_entschieden"):
        s.firma_frage_entscheiden(nein, True)
    s.firma_fragen_suchen()
    assert s.db.execute("SELECT COUNT(*) FROM firma_fragen").fetchone()[0] == 2  # „Nein“ fragt nicht wieder


def test_rueckgaengig_nimmt_die_firma_von_claude_ganz_zurueck(welt):
    s, konten = welt
    albrecht(s, konten["mail"])
    s.firma_fragen_suchen()
    belege = nachrichten_von(s, ALBRECHT[0][0]) + nachrichten_von(s, ALBRECHT[1][0])
    fid = s.firma_frage_beurteilen(frage(s)["id"], "firma", "Klar.", belege, name="Albrecht Holzbau")["firma"]["id"]
    s.firma_bezug_aendern(fid, "kunde")  # der Betreiber hat danach noch etwas geändert
    mail(s, konten["mail"], "lea@albrecht-holzbau.example", "Hallo", name="Lea Albrecht")
    s.firma_fragen_suchen()  # Lea kommt dazu
    (a,) = s.firmen_angelegt()
    s.firma_frage_zuruecknehmen(a["id"])
    assert s.firmen() == [] and s.firmen_angelegt() == []
    assert s.db.execute("SELECT COUNT(*) FROM firma_aenderungen WHERE zurueck_am = ''").fetchone()[0] == 0
    assert frage(s)["stand"] == "nein"  # danach fragt niemand wieder
    with fehler("firma_frage_entschieden"):
        s.firma_frage_zuruecknehmen(a["id"])
    s.firma_fragen_suchen()
    assert s.firmen() == []


def test_angelegt_nur_14_tage(welt):
    s, konten = welt
    albrecht(s, konten["mail"])
    s.firma_fragen_suchen()
    belege = nachrichten_von(s, ALBRECHT[0][0]) + nachrichten_von(s, ALBRECHT[1][0])
    s.firma_frage_beurteilen(frage(s)["id"], "firma", "Klar.", belege, name="Albrecht Holzbau")
    s.db.execute("UPDATE firma_fragen SET entschieden_am = '2026-01-01T00:00:00Z'")
    assert s.firmen_angelegt() == []
    assert len(s.firmen()) == 1


# ---- Neue Personen ---------------------------------------------------------------------------------------------------

def test_neue_person_von_firmenadresse_kommt_dazu_und_laesst_sich_loesen(welt):
    s, konten = welt
    albrecht(s, konten["mail"])
    vorher = person_von(s, ALBRECHT[0][0])["id"]
    s.db.execute("UPDATE personen SET erstellt = '2026-01-01T00:00:00Z'")
    fid = s.firma_anlegen({"name": "Albrecht Holzbau", "adressen": ["albrecht-holzbau.example"], "personen": [{"person": vorher}]})["firma"]["id"]
    mail(s, konten["mail"], "lea@albrecht-holzbau.example", "Hallo", name="Lea Albrecht")
    mail(s, konten["mail"], "info@albrecht-holzbau.example", "Ihre Rechnung", name="Albrecht Holzbau")
    lea = person_von(s, "lea@albrecht-holzbau.example")["id"]
    assert s.firma_fragen_suchen()["zugeordnet"] == 1
    assert {p["id"] for p in s.firma(fid)["personen"]} == {vorher, lea}  # Maren war schon vorher da und bleibt, wie der Betreiber es wollte
    s.firma_person_loesen(fid, lea)
    assert s.firma_fragen_suchen()["zugeordnet"] == 0  # einmal gelöst, kommt Lea nicht wieder
    assert {p["id"] for p in s.firma(fid)["personen"]} == {vorher}


def regeln_jetzt():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
