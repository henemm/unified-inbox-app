"""Absender-Regel „Immer für diesen Absender“: Speicher, Dienst und Messung (docs/specs/fast/lernen-regeln.md in der
Fassung „Änderung 26.12.2026“, #245, AC-1 bis AC-9). Eine Regel entsteht nur durch ausdrückliche Wahl. Alle Daten
sind erfunden.

Festgelegte Schnittstelle (die Umsetzung trifft sie genau):

inbox.speicher
  Neue Schema-Stufe (die nächste freie: 30, weil #243 Stufe 28 und #27 Stufe 29 schon belegen): Tabelle absender_regeln
      (id, kennung_id, ziel 'rundschreiben', zeit, handgriff_id, aufgehoben, aufgehoben_durch = Handgriff-ID)

  Speicher.handgriff("nicht_persoenlich", ...) -> wie bisher, dazu bei regelfähigem Absender der Schlüssel
      "regel_angebot": {"absender": {"art", "wert", "name"}, "ziel": "rundschreiben", "handgriff": ID dieses Handgriffs};
      sonst fehlt der Schlüssel oder ist None. Absender = Kennung der neuesten eingehenden Nachricht der Unterhaltung.
      Regelfähig = keine eigene Kennung, kein bekannter Kontakt, nicht festgelegt (Stand nach dem Handgriff), noch keine
      geltende Regel. Ein früheres geltendes Doch persönlich verhindert das Angebot nicht.
  Speicher.regel_anlegen(handgriff_id: int, absender: dict {art, wert}, wer: str = "ich") -> Regel
      unbekannt: Handgriff gibt es nicht; regel_ohne_handgriff: Handgriff zurückgenommen, nicht nicht_persoenlich oder der
      Absender hat in dessen Unterhaltung nicht geschrieben; regel_absender: Absender nicht regelfähig (ohne die
      Bedingung „noch keine Regel“). Gilt schon eine Regel für den Absender, kommt dieselbe zurück (keine zweite).
  Speicher.regel_zuruecknehmen(regel_id: int, wer: str = "ich") -> Regel (aufgehoben gesetzt); regel_zurueck, unbekannt
  Speicher.regeln(fuer_claude: bool = False) -> list[Regel]   # nur geltende, neueste zuerst
  Speicher.lernen_messung(tage: int = 30, fuer_claude: bool = False) -> Messung
  Rücknahme des begründenden Handgriffs hebt die Regel auf; „Doch persönlich“ beim Absender hebt sie auf
  (aufgehoben_durch = dieser Handgriff), dessen Rücknahme stellt sie wieder her.

  Regel   = {"id", "absender": {"art", "wert", "name"}, "ziel": "rundschreiben", "zeit",
             "belege": [{"zeit", "unterhaltung"}] (der eine begründende Handgriff), "aufgehoben": None | Zeitpunkt}
  Messung = {"tage", "unterhaltungen", "korrigiert", "anteil_richtig": float | None, "regeln"}
  nur_ich: wer != "ich" oder fuer_claude=True

inbox.dienst (nur mit Sitzung; Claude und der Konnektor kommen an keinen dieser Wege)
  POST /api/regeln               -> Körper {"handgriff": ID, "absender": {art, wert}}; Antwort {"regel": Regel}
  POST /api/regeln/{id}/zurueck  -> {"regel": Regel}
  GET  /api/regeln               -> {"regeln": [Regel]}
  GET  /api/lernen/messung       -> Messung
  POST /api/unterhaltungen/{id}/handgriff -> {"handgriff": {..., "regel_angebot": {...}}}
"""
import itertools
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from inbox import konnektor, speicher as speicher_modul, texte, texte_de, texte_en
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.speicher import Speicher
from test_dienst import MIT, SCHLUESSEL
from test_personen import HANDELNDE, fehler

_NR = itertools.count(1)

ICH = ("Robin Keller", "robin@keller.example")
ICH_TELEFON = "+491713920001"
BRANDT = ("Möbelhaus Brandt", "angebote@moebelhaus-brandt.example")
KRUMM = ("Gartencenter Krumm", "neuigkeiten@gartencenter-krumm.example")
ANNA = ("Anna Beirat", "anna@beirat.example")
IDA = ("Ida Sommer", "ida@sommer-familie.example")  # bekannter Kontakt (Person angelegt)
LENA = ("Lena Hofmann", "lena@hofmann-praxis.example")  # als persönlich festgelegter Absender
JONAS = ("Jonas Albrecht", "jonas@albrecht-holzbau.example")
MEHMET = ("Mehmet Yilmaz", "mehmet@yilmaz-elektro.example")
BRANDT_TELEFON = ("Möbelhaus Brandt Kundendienst", "+4915112340001")
ALLE_BEREICHE = ("wartet", "persoenlich_neu", "rundschreiben", "spaeter")
PERSOENLICH = ("wartet", "persoenlich_neu")


def _vor(**dauer) -> str:
    return (datetime.now(timezone.utc) - timedelta(**dauer)).isoformat(timespec="seconds")


def kennung(wer) -> dict:
    return {"art": "telefon" if wer[1].startswith("+") else "mail", "wert": wer[1]}


def mail(s, konto, von, faden=None, zeit=None, ausgehend=False, betreff="Wohnzimmer-Angebote im Dezember"):
    """Nimmt eine erfundene Mail auf; ohne Faden je Aufruf eine eigene Unterhaltung. Liefert die Unterhaltung."""
    nr = next(_NR)
    ich = {"art": "mail", "wert": ICH[1], "name": ICH[0]}
    er = {"art": "mail", "wert": von[1], "name": von[0]}
    return s.rohnachricht_aufnehmen(konto, {
        "kennung": f"<r{nr}@lernen.example>", "unterhaltung": {"kennung": faden or f"faden-{nr}", "titel": betreff, "art": "direkt"},
        "zeit": zeit or _vor(days=3), "von": ich if ausgehend else er, "an": [er if ausgehend else ich],
        "betreff": betreff, "text": "Geheimer Nachrichtentext quark"})["unterhaltung"]


def chat(s, konto, von, unterhaltung, zeit=None):
    """Eine erfundene Chat-Nachricht; „unterhaltung“ ist {kennung, art} (direkt oder gruppe)."""
    nr = next(_NR)
    gegenueber = {"art": "telefon", "wert": von[1], "name": von[0]}
    if unterhaltung["art"] == "direkt":
        unterhaltung = {**unterhaltung, "beteiligte": [gegenueber]}
    return s.rohnachricht_aufnehmen(konto, {
        "kennung": f"c{nr}", "unterhaltung": unterhaltung, "zeit": zeit or _vor(days=3), "richtung": "eingehend",
        "von": gegenueber, "text": "Geheimer Nachrichtentext quark"})["unterhaltung"]


@pytest.fixture
def welt():
    s = Speicher(":memory:")
    konten = {"mail": s.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "mail"})["id"],
              "wa": s.konto_anlegen({"kanal": "whatsapp", "kurzname": "wa", "bezeichnung": "wa"})["id"]}
    s.eigene_kennung_anlegen({"art": "mail", "wert": ICH[1], "name": ICH[0]})
    s.eigene_kennung_anlegen({"art": "telefon", "wert": ICH_TELEFON})
    yield s, konten
    s.schliessen()


def ohne_angebot(antwort: dict) -> bool:
    return antwort.get("regel_angebot") is None


def einteilung(s, **filter_) -> dict[str, list[int]]:
    b = s.bereiche(anzahl=200, **filter_)
    teile = {name: [u["id"] for u in b[name]["unterhaltungen"]] for name in ALLE_BEREICHE}
    teile["braucht_dich"] = [u["id"] for u in b["meldungen"]["braucht_dich"]]
    teile["nichts_zu_tun"] = [u["id"] for u in b["meldungen"]["nichts_zu_tun"]]
    return teile


def bereich(s, unterhaltung: int, **filter_) -> str:
    """Der Bereich der Zeile, die die Unterhaltung im Eingang vertritt (eine Zeile je Verlauf, #382)."""
    zeile = s.verlauf_vertreter(unterhaltung, fuer_claude=filter_.get("fuer_claude", False))
    (name,) = [n for n, ids in einteilung(s, **filter_).items() if zeile in ids]
    return name


def regel_zeile(s, regel_id: int):
    return s.db.execute("SELECT * FROM absender_regeln WHERE id = ?", (regel_id,)).fetchone()


def zahl_der_regeln(s) -> int:
    return s.db.execute("SELECT COUNT(*) FROM absender_regeln").fetchone()[0]


def mit_regel(s, konto, wer=BRANDT, anzahl=2) -> tuple[list[int], dict, dict]:
    """Unterhaltungen von „wer“, „Nicht persönlich“ in der ersten und die Regel dazu: (Unterhaltungen, Handgriff, Regel)."""
    unterhaltungen = [mail(s, konto, wer) for _ in range(anzahl)]
    eintrag = s.handgriff("nicht_persoenlich", unterhaltungen[0])
    return unterhaltungen, eintrag, s.regel_anlegen(eintrag["id"], kennung(wer))


# ---- AC-1: Angebot schon beim ersten „Nicht persönlich“ ------------------------------------------------------------

def test_ac1_angebot_schon_beim_ersten_mal_ohne_regel_und_ohne_wechsel(welt):
    """GIVEN Möbelhaus Brandt, regelfähig, mit zwei Unterhaltungen und noch keinem Handgriff
    WHEN der Betreiber in einer davon zum ersten Mal „Nicht persönlich“ macht
    THEN enthält die Antwort das Angebot mit Absender, Ziel und der ID dieses Handgriffs; es entsteht keine Regel und
    keine weitere Unterhaltung wechselt den Bereich (nur diese eine steht nach #251 unter „Rundschreiben“)."""
    s, k = welt
    erste, zweite = mail(s, k["mail"], BRANDT), mail(s, k["mail"], KRUMM)  # eigene Verläufe: ein Handgriff gilt je Verlauf (#382)
    mail(s, k["mail"], ANNA)
    vorher = einteilung(s)
    eintrag = s.handgriff("nicht_persoenlich", erste)
    assert eintrag["art"] == "nicht_persoenlich" and eintrag["unterhaltung"] == erste  # der Handgriff wirkt wie bisher
    assert eintrag["regel_angebot"] == {"absender": {"art": "mail", "wert": BRANDT[1], "name": BRANDT[0]},
                                        "ziel": "rundschreiben", "handgriff": eintrag["id"]}
    assert "quark" not in str(eintrag["regel_angebot"]) and "Geheimer" not in str(eintrag["regel_angebot"])
    assert s.regeln() == [] and zahl_der_regeln(s) == 0
    ohne_erste = {name: [u for u in ids if u != erste] for name, ids in vorher.items()}
    nachher = einteilung(s)
    assert {name: [u for u in ids if u != erste] for name, ids in nachher.items()} == ohne_erste
    assert bereich(s, erste) == "rundschreiben" and bereich(s, zweite) in PERSOENLICH


def test_ac1_angebot_auch_nach_frueherem_doch_persoenlich(welt):
    """GIVEN ein früheres, geltendes „Doch persönlich“ bei Möbelhaus Brandt
    WHEN der Betreiber danach in einer anderen Unterhaltung „Nicht persönlich“ macht
    THEN gibt es das Angebot trotzdem (die neue Wahl gilt)."""
    s, k = welt
    s.handgriff("doch_persoenlich", mail(s, k["mail"], BRANDT))
    eintrag = s.handgriff("nicht_persoenlich", mail(s, k["mail"], BRANDT))
    assert eintrag["regel_angebot"]["handgriff"] == eintrag["id"]


def test_ac1_kein_angebot_bei_kontakt_eigener_kennung_oder_geltender_regel(welt):
    """GIVEN Ida als bekannter Kontakt, eine Unterhaltung nur mit eigenen Nachrichten und eine geltende Regel für Brandt
    WHEN der Betreiber dort jeweils „Nicht persönlich“ macht
    THEN fehlt das Angebot; andere Handgriffe als „Nicht persönlich“ bringen nie eines."""
    s, k = welt
    s.person_anlegen({"name": IDA[0], "kennungen": [kennung(IDA)]})
    assert ohne_angebot(s.handgriff("nicht_persoenlich", mail(s, k["mail"], IDA)))
    nur_eigene = mail(s, k["mail"], ANNA, ausgehend=True)  # kein fremder Absender, nur die eigene Kennung
    assert ohne_angebot(s.handgriff("nicht_persoenlich", nur_eigene))
    mit_regel(s, k["mail"])
    assert ohne_angebot(s.handgriff("nicht_persoenlich", mail(s, k["mail"], BRANDT)))
    krumm = mail(s, k["mail"], KRUMM)
    for art in ("wichtig", "stimmt_nicht", "erledigt"):
        assert ohne_angebot(s.handgriff(art, krumm)), art
    assert len(s.regeln()) == 1


# ---- AC-2: Anlegen, Bereiche, idempotent ---------------------------------------------------------------------------

def test_ac2_regel_sortiert_fruehere_und_kuenftige_unterhaltungen_nach_rundschreiben(welt):
    """GIVEN „Nicht persönlich“ mit Angebot bei Möbelhaus Brandt, dessen Unterhaltungen unter „Wartet auf dich“ und
    „Persönlich“ stehen
    WHEN der Betreiber die Regel anlegt
    THEN gibt es eine Regel mit Ziel, Zeitpunkt und dem Handgriff als Beleg, und alle seine Unterhaltungen (auch künftige)
    stehen unter „Rundschreiben“, für den Betreiber und für Claude; andere bleiben, wo sie waren."""
    s, k = welt
    wartend = mail(s, k["mail"], BRANDT, zeit=_vor(days=3))
    frisch = mail(s, k["mail"], BRANDT, zeit=_vor(hours=1))
    anna = mail(s, k["mail"], ANNA)
    assert bereich(s, wartend) == bereich(s, frisch) == "persoenlich_neu"  # ein Verlauf; seine neueste Nachricht ist frisch (#382)
    vorher_anna = bereich(s, anna)
    eintrag = s.handgriff("nicht_persoenlich", wartend)
    regel = s.regel_anlegen(eintrag["id"], kennung(BRANDT))
    assert regel["absender"] == {"art": "mail", "wert": BRANDT[1], "name": BRANDT[0]}
    assert regel["ziel"] == "rundschreiben" and regel["zeit"] and regel["aufgehoben"] is None
    assert regel["belege"] == [{"zeit": eintrag["zeit"], "unterhaltung": wartend}]
    assert "entscheidung" not in regel
    assert s.regeln() == [regel]
    kuenftig = mail(s, k["mail"], BRANDT, zeit=_vor(minutes=5))
    for u in (wartend, frisch, kuenftig):
        assert bereich(s, u) == "rundschreiben", u
        assert bereich(s, u, fuer_claude=True) == "rundschreiben", u  # für Claude dieselbe Einordnung
    assert bereich(s, anna) == vorher_anna
    zeile = regel_zeile(s, regel["id"])
    assert zeile["ziel"] == "rundschreiben" and zeile["handgriff_id"] == eintrag["id"] and zeile["aufgehoben"] is None
    assert "quark" not in str(tuple(zeile))


def test_ac2_zweites_anlegen_liefert_dieselbe_regel(welt):
    """GIVEN eine geltende Regel für Möbelhaus Brandt
    WHEN der Betreiber sie mit demselben oder einem neuen „Nicht persönlich“ noch einmal anlegt
    THEN kommt die schon geltende Regel zurück, eine zweite entsteht nicht."""
    s, k = welt
    _, eintrag, regel = mit_regel(s, k["mail"])
    assert s.regel_anlegen(eintrag["id"], kennung(BRANDT)) == regel
    neu = s.handgriff("nicht_persoenlich", mail(s, k["mail"], BRANDT))
    assert s.regel_anlegen(neu["id"], kennung(BRANDT))["id"] == regel["id"]
    assert zahl_der_regeln(s) == 1 and [r["id"] for r in s.regeln()] == [regel["id"]]


def test_ac2_gruppen_bleiben_wo_sie_sind(welt):
    """GIVEN eine Regel für die WhatsApp-Nummer von Möbelhaus Brandt
    WHEN er auch in einer ausgewählten Gruppe schreibt
    THEN bleibt die Gruppe persönlich, seine Direktchats stehen unter „Rundschreiben“."""
    s, k = welt
    direkt = [chat(s, k["wa"], BRANDT_TELEFON, {"kennung": f"brandt-chat-{n}", "art": "direkt"}) for n in range(2)]
    eintrag = s.handgriff("nicht_persoenlich", direkt[0])
    absender = eintrag["regel_angebot"]["absender"]
    assert absender["art"] == "telefon"
    gruppe = s.gruppe_melden(k["wa"], {"kennung": "tauschboerse", "titel": "Möbel-Tauschbörse"})["id"]
    s.gruppe_waehlen(gruppe, True)
    chat(s, k["wa"], BRANDT_TELEFON, {"kennung": "tauschboerse", "titel": "Möbel-Tauschbörse", "art": "gruppe"})
    vorher = bereich(s, gruppe)
    assert vorher in PERSOENLICH
    s.regel_anlegen(eintrag["id"], {"art": absender["art"], "wert": absender["wert"]})
    assert bereich(s, gruppe) == vorher
    assert all(bereich(s, u) == "rundschreiben" for u in direkt)


def test_ac2_regel_wirkt_auch_in_wartet_auf_dich_heute_und_fuer_claude(welt):
    """GIVEN Unterhaltungen von Möbelhaus Brandt, Anna und Lena (festgelegt) sowie Ida (Kontakt), alle warten auf Antwort;
    Brandt hat auch in den Unterhaltungen mit Lena und Ida zuletzt geschrieben
    WHEN der Betreiber die Regel für Brandt anlegt
    THEN fehlen Brandts eigene Unterhaltungen in „Wartet auf dich“ (Offen-Liste, Heute, für Claude und über den Dienst-Weg
    derselben Methode); Anna, Lena und Ida bleiben (Festlegung und Kontakt gehen vor)."""
    s, k = welt
    s.person_anlegen({"name": IDA[0], "kennungen": [kennung(IDA)]})
    s.absender_persoenlich(kennung(LENA), True)
    brandt = [mail(s, k["mail"], BRANDT, zeit=_vor(days=3)) for _ in range(2)]
    anna = mail(s, k["mail"], ANNA, zeit=_vor(days=3))
    mit_ida = mail(s, k["mail"], IDA, faden="tisch-ida", zeit=_vor(days=4))
    mail(s, k["mail"], BRANDT, faden="tisch-ida", zeit=_vor(days=3))
    mit_lena = mail(s, k["mail"], LENA, faden="tisch-lena", zeit=_vor(days=4))
    mail(s, k["mail"], BRANDT, faden="tisch-lena", zeit=_vor(days=3))

    def wartend(**f) -> set[int]:
        return {u["id"] for u in s.wartet_auf_mich(anzahl=200, **f)["unterhaltungen"]}

    def heute(**f) -> set[int]:
        return {u["id"] for u in s.heute(**f)["wartet_auf_mich"]["unterhaltungen"]}

    bleiben = {anna, mit_ida, mit_lena}
    zeile = {s.verlauf_vertreter(brandt[0])}  # Brandts Unterhaltungen sind ein Verlauf, eine Zeile (#382)
    for liste in (wartend(), wartend(fuer_claude=True), heute(), heute(fuer_claude=True)):
        assert zeile | bleiben <= liste
    eintrag = s.handgriff("nicht_persoenlich", brandt[0])
    s.regel_anlegen(eintrag["id"], kennung(BRANDT))
    for liste in (wartend(), wartend(fuer_claude=True), heute(), heute(fuer_claude=True)):
        assert not zeile & liste and bleiben <= liste
    assert s.heute()["wartet_auf_mich"]["anzahl"] == len(heute())


# ---- AC-3: Ablehnungen ---------------------------------------------------------------------------------------------

def test_ac3_handgriff_muss_ein_geltendes_nicht_persoenlich_des_absenders_sein(welt):
    """GIVEN ein zurückgenommenes „Nicht persönlich“, ein Wichtig, ein Doch persönlich, ein unbekannter Handgriff und ein
    Absender, der in der Unterhaltung des Handgriffs nicht geschrieben hat
    WHEN der Betreiber damit eine Regel anlegen will
    THEN lehnt der Speicher mit regel_ohne_handgriff bzw. unbekannt ab, und es entsteht keine Regel."""
    s, k = welt
    zurueck = s.handgriff("nicht_persoenlich", mail(s, k["mail"], BRANDT))
    s.handgriff_zuruecknehmen(zurueck["id"])
    wichtig = s.handgriff("wichtig", mail(s, k["mail"], BRANDT))
    doch = s.handgriff("doch_persoenlich", mail(s, k["mail"], KRUMM))
    mail(s, k["mail"], KRUMM)
    fremd = s.handgriff("nicht_persoenlich", mail(s, k["mail"], BRANDT))
    for nummer, wer in ((zurueck["id"], BRANDT), (wichtig["id"], BRANDT), (doch["id"], KRUMM), (fremd["id"], KRUMM),
                        (fremd["id"], ("Niemand", "niemand@unbekannt.example"))):
        with fehler("regel_ohne_handgriff"):
            s.regel_anlegen(nummer, kennung(wer))
    for unbekannt in (9999, 0, -1, "eins", None, True, 1.5):  # unbekannter oder ungültiger Handgriff: kein Beleg
        with fehler("regel_ohne_handgriff"):
            s.regel_anlegen(unbekannt, kennung(BRANDT))
    with fehler("unbekannt"):
        s.regel_zuruecknehmen(9999)
    assert s.regeln() == [] and zahl_der_regeln(s) == 0


def _kontakt(s, k):
    s.person_anlegen({"name": BRANDT[0], "kennungen": [kennung(BRANDT)]})


def _festlegung(s, k):
    s.absender_persoenlich(kennung(BRANDT), True)


def _eigene_kennung(s, k):
    s.eigene_kennung_anlegen(kennung(BRANDT))


@pytest.mark.parametrize("nicht_regelfaehig", [_kontakt, _festlegung, _eigene_kennung],
                         ids=["bekannter_kontakt", "festlegung", "eigene_kennung"])
def test_ac3_nicht_regelfaehiger_absender_wird_abgelehnt(welt, nicht_regelfaehig):
    """GIVEN „Nicht persönlich“ mit Angebot bei Möbelhaus Brandt
    WHEN er vor dem Anlegen ein bekannter Kontakt, als persönlich festgelegt oder eine eigene Kennung wird
    THEN lehnt der Speicher mit regel_absender ab."""
    s, k = welt
    eintrag = s.handgriff("nicht_persoenlich", mail(s, k["mail"], BRANDT))
    assert eintrag["regel_angebot"]
    nicht_regelfaehig(s, k)
    with fehler("regel_absender"):
        s.regel_anlegen(eintrag["id"], kennung(BRANDT))
    assert zahl_der_regeln(s) == 0


def test_ac3_nur_der_betreiber_und_nur_gueltige_eingaben(welt):
    """GIVEN „Nicht persönlich“ mit Angebot und eine geltende Regel
    WHEN Claude, der Dienst oder ein Unbekannter anlegen, zurücknehmen oder lesen will, oder die Angabe falsch ist
    THEN lehnt der Speicher mit nur_ich bzw. eingabe ab."""
    s, k = welt
    eintrag = s.handgriff("nicht_persoenlich", mail(s, k["mail"], BRANDT))
    for wer in HANDELNDE:
        with fehler("nur_ich"):
            s.regel_anlegen(eintrag["id"], kennung(BRANDT), wer=wer)
    with fehler("eingabe"):
        s.regel_anlegen(eintrag["id"], {**kennung(BRANDT), "x": 1})
    for methode in (s.regeln, s.lernen_messung):
        with fehler("nur_ich"):
            methode(fuer_claude=True)
    assert zahl_der_regeln(s) == 0
    regel = s.regel_anlegen(eintrag["id"], kennung(BRANDT))
    for wer in HANDELNDE:
        with fehler("nur_ich"):
            s.regel_zuruecknehmen(regel["id"], wer=wer)
    assert s.regeln() == [regel]


# ---- AC-4: Rücknahme der Regel oder ihres Handgriffs ----------------------------------------------------------------

def test_ac4_ruecknahme_hebt_die_regel_auf_ohne_zu_loeschen(welt):
    """GIVEN eine geltende Regel für Möbelhaus Brandt
    WHEN der Betreiber sie zurücknimmt (Rückgängig)
    THEN ist sie aufgehoben, aber nicht gelöscht, alle Unterhaltungen stehen wie vorher, eine zweite Rücknahme scheitert
    mit regel_zurueck, und eine neue Regel entsteht erst durch eine neue Wahl."""
    s, k = welt
    unterhaltungen = [mail(s, k["mail"], BRANDT) for _ in range(2)]
    mail(s, k["mail"], ANNA)
    eintrag = s.handgriff("nicht_persoenlich", unterhaltungen[0])  # gilt für den ganzen Verlauf (#382) …
    unterhaltungen.append(mail(s, k["mail"], BRANDT))  # … eine spätere Unterhaltung ist wieder persönlich, bis die Regel gilt
    vorher = einteilung(s)
    regel = s.regel_anlegen(eintrag["id"], kennung(BRANDT))
    assert einteilung(s) != vorher
    zurueck = s.regel_zuruecknehmen(regel["id"])
    assert zurueck["id"] == regel["id"] and zurueck["aufgehoben"]
    assert regel_zeile(s, regel["id"])["aufgehoben"] == zurueck["aufgehoben"]  # bleibt stehen
    assert s.regeln() == [] and einteilung(s) == vorher
    with fehler("regel_zurueck"):
        s.regel_zuruecknehmen(regel["id"])
    neu = s.handgriff("nicht_persoenlich", unterhaltungen[1])  # ohne neue Wahl keine Regel …
    assert neu["regel_angebot"]["handgriff"] == neu["id"] and s.regeln() == []
    zweite = s.regel_anlegen(neu["id"], kennung(BRANDT))  # … mit ihr eine neue
    assert zweite["id"] != regel["id"] and s.regeln() == [zweite]
    assert all(bereich(s, u) == "rundschreiben" for u in unterhaltungen)


def test_ac4_ruecknahme_des_begruendenden_handgriffs_hebt_die_regel_auf(welt):
    """GIVEN eine geltende Regel für Möbelhaus Brandt
    WHEN der Betreiber das „Nicht persönlich“ zurücknimmt, auf das sie sich stützt
    THEN ist die Regel aufgehoben (nicht gelöscht), die Unterhaltungen stehen wie vorher, und mit diesem Handgriff lässt
    sich keine Regel mehr anlegen."""
    s, k = welt
    unterhaltungen = [mail(s, k["mail"], BRANDT) for _ in range(2)]
    vorher = einteilung(s)  # vor dem Handgriff: seine Rücknahme hebt auch das Wegsortieren der einen Mail auf (#251)
    eintrag = s.handgriff("nicht_persoenlich", unterhaltungen[0])
    regel = s.regel_anlegen(eintrag["id"], kennung(BRANDT))
    s.handgriff_zuruecknehmen(eintrag["id"])
    assert s.regeln() == [] and regel_zeile(s, regel["id"])["aufgehoben"]
    assert einteilung(s) == vorher
    with fehler("regel_zurueck"):
        s.regel_zuruecknehmen(regel["id"])
    with fehler("regel_ohne_handgriff"):
        s.regel_anlegen(eintrag["id"], kennung(BRANDT))


# ---- AC-5: Doch persönlich hebt die Regel auf ------------------------------------------------------------------------

def test_ac5_doch_persoenlich_hebt_die_regel_auf_und_sie_lebt_ohne_neue_wahl_nicht_wieder_auf(welt):
    """GIVEN eine geltende Regel für Möbelhaus Brandt
    WHEN der Betreiber bei ihm „Doch persönlich“ macht und später in einer anderen Unterhaltung wieder „Nicht persönlich“
    THEN ist die Regel aufgehoben (durch das Doch persönlich), die Unterhaltungen sind persönlich, und das weitere Nicht
    persönlich bringt die Regel nicht zurück, nur ein neues Angebot."""
    s, k = welt
    unterhaltungen, _, regel = mit_regel(s, k["mail"], anzahl=3)
    assert all(bereich(s, u) == "rundschreiben" for u in unterhaltungen)
    doch = s.handgriff("doch_persoenlich", unterhaltungen[1])
    assert s.regeln() == []
    zeile = regel_zeile(s, regel["id"])
    assert zeile["aufgehoben"] and zeile["aufgehoben_durch"] == doch["id"]
    assert all(bereich(s, u) in PERSOENLICH for u in unterhaltungen)
    assert s.absender_persoenlich_liste() == [kennung(BRANDT)]  # Doch persönlich wirkt wie bisher
    wieder = s.handgriff("nicht_persoenlich", unterhaltungen[2])
    assert s.regeln() == [] and regel_zeile(s, regel["id"])["aufgehoben"]
    assert wieder["regel_angebot"]["handgriff"] == wieder["id"]
    # Ohne Regel gilt „Nicht persönlich“ nur für den Verlauf (#251, #382): eine spätere Unterhaltung ist wieder persönlich.
    assert [bereich(s, u) for u in unterhaltungen] == ["rundschreiben"] * 3
    assert bereich(s, mail(s, k["mail"], BRANDT)) in PERSOENLICH


def test_ac5_rueckgaengig_genau_dieses_doch_persoenlich_stellt_die_regel_wieder_her(welt):
    """GIVEN eine Regel für Möbelhaus Brandt, aufgehoben durch „Doch persönlich“
    WHEN der Betreiber genau dieses Doch persönlich zurücknimmt
    THEN gilt dieselbe Regel wieder und die Unterhaltungen stehen wieder unter „Rundschreiben“."""
    s, k = welt
    unterhaltungen, _, regel = mit_regel(s, k["mail"])
    doch = s.handgriff("doch_persoenlich", unterhaltungen[1])
    assert s.regeln() == []
    s.handgriff_zuruecknehmen(doch["id"])
    assert [r["id"] for r in s.regeln()] == [regel["id"]] and s.regeln()[0]["aufgehoben"] is None
    assert all(bereich(s, u) == "rundschreiben" for u in unterhaltungen)
    assert s.absender_persoenlich_liste() == []


def test_ac5_festlegung_als_persoenlich_hebt_die_regel_auf_und_ihr_aufheben_belebt_sie_nicht(welt):
    """GIVEN eine geltende Regel für Möbelhaus Brandt
    WHEN der Betreiber ihn auf der Personen-Seite als persönlich festlegt und die Festlegung später wieder aufhebt
    THEN ist die Regel durch den Protokolleintrag der Festlegung aufgehoben, und nach dem Aufheben der Festlegung bleibt
    sie aufgehoben: die Unterhaltungen stehen ohne neue Wahl nicht wieder unter „Rundschreiben“."""
    s, k = welt
    unterhaltungen, _, regel = mit_regel(s, k["mail"])
    s.absender_persoenlich(kennung(BRANDT), True)
    (doch,) = s.handgriffe(art="doch_persoenlich")["handgriffe"]
    zeile = regel_zeile(s, regel["id"])
    assert s.regeln() == [] and zeile["aufgehoben"] and zeile["aufgehoben_durch"] == doch["id"]
    assert all(bereich(s, u) in PERSOENLICH for u in unterhaltungen)
    s.absender_persoenlich(kennung(BRANDT), False)
    assert s.regeln() == [] and regel_zeile(s, regel["id"])["aufgehoben"]
    # Ohne Regel gilt „Nicht persönlich“ nur für den Verlauf (#251, #382): eine spätere Unterhaltung ist wieder persönlich.
    assert bereich(s, unterhaltungen[0]) == "rundschreiben" and bereich(s, mail(s, k["mail"], BRANDT)) in PERSOENLICH


def test_ac5_rueckgaengig_genau_der_festlegung_stellt_die_regel_wieder_her(welt):
    """GIVEN eine Regel für Möbelhaus Brandt, aufgehoben durch seine Festlegung als persönlich
    WHEN der Betreiber genau diesen Protokolleintrag zurücknimmt
    THEN gilt dieselbe Regel wieder und die Unterhaltungen stehen wieder unter „Rundschreiben“."""
    s, k = welt
    unterhaltungen, _, regel = mit_regel(s, k["mail"])
    s.absender_persoenlich(kennung(BRANDT), True)
    (doch,) = s.handgriffe(art="doch_persoenlich")["handgriffe"]
    s.handgriff_zuruecknehmen(doch["id"])
    assert [r["id"] for r in s.regeln()] == [regel["id"]] and s.absender_persoenlich_liste() == []
    assert all(bereich(s, u) == "rundschreiben" for u in unterhaltungen)


# ---- AC-6: Kontakt und Festlegung gehen der Regel vor ---------------------------------------------------------------

def test_ac6_kontakt_und_festlegung_gehen_der_regel_vor(welt):
    """GIVEN eine Regel für Möbelhaus Brandt, Ida als bekannter Kontakt und Lena als persönlich festgelegter Absender
    WHEN Brandt auch in einer Unterhaltung mit Ida und in einer mit Lena geschrieben hat
    THEN bleiben diese beiden persönlich, auch für Claude; nur seine eigenen Unterhaltungen stehen unter „Rundschreiben“."""
    s, k = welt
    s.person_anlegen({"name": IDA[0], "kennungen": [kennung(IDA)]})
    s.absender_persoenlich(kennung(LENA), True)
    unterhaltungen, _, _ = mit_regel(s, k["mail"])
    mit_ida = mail(s, k["mail"], IDA, faden="sofa-ida", zeit=_vor(days=2))
    mail(s, k["mail"], BRANDT, faden="sofa-ida", zeit=_vor(days=1))
    mit_lena = mail(s, k["mail"], LENA, faden="sofa-lena", zeit=_vor(days=2))
    mail(s, k["mail"], BRANDT, faden="sofa-lena", zeit=_vor(days=1))
    assert bereich(s, mit_ida) in PERSOENLICH and bereich(s, mit_lena) in PERSOENLICH
    assert bereich(s, mit_ida, fuer_claude=True) in PERSOENLICH and bereich(s, mit_lena, fuer_claude=True) in PERSOENLICH
    assert all(bereich(s, u) == "rundschreiben" for u in unterhaltungen)


# ---- AC-7: Messung -------------------------------------------------------------------------------------------------

def test_ac7_messung_an_erfundenen_daten_nachgerechnet(welt):
    """GIVEN Unterhaltungen und Handgriffe der letzten 30 Tage, dazu ältere und zurückgenommene
    WHEN die Messung gelesen wird
    THEN zählt sie die Unterhaltungen mit Nachricht im Zeitraum, davon die mit einem geltenden nicht_persoenlich,
    doch_persoenlich oder stimmt_nicht im Zeitraum, und den Anteil richtig = 1 − korrigiert/unterhaltungen."""
    s, k = welt
    assert s.lernen_messung() == {"tage": 30, "unterhaltungen": 0, "korrigiert": 0, "anteil_richtig": None, "regeln": 0, "vorschlaege": None}
    brandt = mail(s, k["mail"], BRANDT, zeit=_vor(days=2))
    anna = mail(s, k["mail"], ANNA, zeit=_vor(days=5))
    krumm = mail(s, k["mail"], KRUMM, zeit=_vor(days=10))
    jonas = mail(s, k["mail"], JONAS, zeit=_vor(days=20))
    mail(s, k["mail"], MEHMET, zeit=_vor(days=1))  # ohne Handgriff
    alt = mail(s, k["mail"], ("Altkunde", "info@altkunde.example"), zeit=_vor(days=45))  # Nachricht vor dem Zeitraum
    frueh = mail(s, k["mail"], ("Frühbucher", "info@fruehbucher.example"), zeit=_vor(days=3))
    s.handgriff("nicht_persoenlich", brandt)  # korrigiert
    s.handgriff("doch_persoenlich", anna)  # korrigiert
    s.handgriff_zuruecknehmen(s.handgriff("stimmt_nicht", krumm)["id"])  # zurückgenommen: zählt nicht
    s.handgriff("wichtig", jonas)  # keine Korrektur der Einordnung
    s.handgriff("nicht_persoenlich", alt)  # Unterhaltung außerhalb des Zeitraums
    alter_handgriff = s.handgriff("nicht_persoenlich", frueh)
    s.db.execute("UPDATE handgriffe SET zeit = ? WHERE id = ?",
                 ((datetime.now(timezone.utc) - timedelta(days=40)).strftime("%Y-%m-%dT%H:%M:%SZ"), alter_handgriff["id"]))
    messung = s.lernen_messung()
    assert {n: messung[n] for n in ("tage", "unterhaltungen", "korrigiert", "regeln")} == {
        "tage": 30, "unterhaltungen": 6, "korrigiert": 2, "regeln": 0}
    assert messung["anteil_richtig"] == pytest.approx(1 - 2 / 6)
    woche = s.lernen_messung(tage=7)  # brandt, anna, Mehmet, frueh
    assert (woche["tage"], woche["unterhaltungen"], woche["korrigiert"]) == (7, 4, 2)
    assert woche["anteil_richtig"] == pytest.approx(0.5)


def test_ac7_messung_zaehlt_die_geltenden_regeln(welt):
    """GIVEN eine geltende Regel für Möbelhaus Brandt
    WHEN die Messung gelesen und die Regel danach zurückgenommen wird
    THEN steht regeln erst auf 1, dann auf 0."""
    s, k = welt
    _, _, regel = mit_regel(s, k["mail"])
    assert s.lernen_messung()["regeln"] == 1
    s.regel_zuruecknehmen(regel["id"])
    assert s.lernen_messung()["regeln"] == 0


# ---- AC-8: Liste der Regeln -----------------------------------------------------------------------------------------

def test_ac8_regeln_neueste_zuerst_mit_absender_ziel_zeit_und_beleg(welt):
    """GIVEN Regeln für Möbelhaus Brandt und danach für das Gartencenter Krumm, dazu eine zurückgenommene für Anna
    WHEN der Betreiber die Regeln liest
    THEN stehen nur die geltenden darin, neueste zuerst, je mit Absender, Ziel, Zeitpunkt und Beleg."""
    s, k = welt
    brandt_u, brandt_h, brandt = mit_regel(s, k["mail"], BRANDT)
    krumm_u, krumm_h, krumm = mit_regel(s, k["mail"], KRUMM)
    s.regel_zuruecknehmen(mit_regel(s, k["mail"], ANNA)[2]["id"])
    liste = s.regeln()
    assert [r["id"] for r in liste] == [krumm["id"], brandt["id"]]
    assert liste == [krumm, brandt]
    for regel, wer, u, h in ((krumm, KRUMM, krumm_u, krumm_h), (brandt, BRANDT, brandt_u, brandt_h)):
        assert set(regel) == {"id", "art", "muster", "absender", "ziel", "zeit", "belege", "aufgehoben", "betrifft", "beispiele", "vorschlag"}
        assert regel["betrifft"] == 2 and [b["titel"] for b in regel["beispiele"]] == ["Wohnzimmer-Angebote im Dezember"] * 2  # #246
        assert regel["absender"] == {"art": "mail", "wert": wer[1], "name": wer[0]} and regel["ziel"] == "rundschreiben"
        assert regel["belege"] == [{"zeit": h["zeit"], "unterhaltung": u[0]}]


# ---- AC-9: Migration, Doku und Textkatalog --------------------------------------------------------------------------

def test_ac9_datenbank_der_vorstufe_wird_ohne_verlust_migriert(tmp_path, monkeypatch):
    """GIVEN eine Datenbank der Stufe vor absender_regeln (die Spec nennt 27, nach #243 und #27 ist es 29) mit Unterhaltungen
    und Handgriffen
    WHEN sie mit dem neuen Programm geöffnet wird
    THEN steht sie auf der neuesten Stufe, die Tabelle absender_regeln ist leer, nichts ist verloren und alle Bereiche
    sind gleich."""
    stufe = next((i for i, sql in enumerate(speicher_modul.SCHEMA) if "CREATE TABLE absender_regeln" in sql), None)
    assert stufe is not None and stufe >= 29, "keine neue Schemastufe mit der Tabelle absender_regeln"
    pfad = str(tmp_path / "alt.db")
    with monkeypatch.context() as m:
        m.setattr(speicher_modul, "SCHEMA", speicher_modul.SCHEMA[:stufe])
        alt = Speicher(pfad)
        konto = alt.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "mail"})["id"]
        alt.eigene_kennung_anlegen({"art": "mail", "wert": ICH[1]})
        u = mail(alt, konto, BRANDT)
        mail(alt, konto, ANNA, zeit=_vor(hours=1))
        alt.handgriff("nicht_persoenlich", u)
        assert alt.db.execute("PRAGMA user_version").fetchone()[0] == stufe
        vorher = {t: [tuple(z) for z in alt.db.execute(f"SELECT * FROM {t}")]
                  for t in ("kennungen", "unterhaltungen", "nachrichten", "handgriffe", "persoenliche_absender")}
        bereiche_vorher = einteilung(alt)
        alt.schliessen()
    neu = Speicher(pfad)
    assert neu.db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA) > stufe
    # Spätere Stufen hängen Spalten hinten an (nachrichten.automatisch, #286): verglichen wird, was vorher da war.
    assert {t: [tuple(z)[:len(v[0])] for z in neu.db.execute(f"SELECT * FROM {t}")] if v else [] for t, v in vorher.items()} == vorher
    assert zahl_der_regeln(neu) == 0 and neu.regeln() == []
    assert einteilung(neu) == bereiche_vorher
    neu.schliessen()


def test_ac9_datenmodell_beschreibt_die_tabelle():
    """GIVEN die Doku des Datenmodells / WHEN man sie liest / THEN beschreibt sie absender_regeln."""
    doku = (Path(__file__).resolve().parent.parent / "docs" / "datenmodell.md").read_text(encoding="utf-8")
    assert "absender_regeln" in doku


def test_ac9_fehlertexte_in_beiden_sprachen():
    """GIVEN die neuen Fehlercodes / WHEN man die Textkataloge liest / THEN stehen sie Deutsch und Englisch darin."""
    for code in ("regel_ohne_handgriff", "regel_absender", "regel_zurueck"):
        schluessel = "fehler." + code
        assert texte_de.TEXTE.get(schluessel) and texte_en.TEXTE.get(schluessel), schluessel
        assert texte.text("de", schluessel) != texte.text("en", schluessel)


# ---- Dienst: dieselben Methoden über die Web-Schnittstelle ---------------------------------------------------------

@pytest.fixture
async def dienst(aiohttp_client, welt):
    s, k = welt
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), s)), s, k


async def test_dienst_angebot_anlegen_liste_messung_und_zurueck(dienst):  # AC-1, AC-2, AC-4, AC-7, AC-8
    """GIVEN Unterhaltungen von Möbelhaus Brandt
    WHEN der Betreiber über die Web-Schnittstelle „Nicht persönlich“ macht, die Regel anlegt, liest und zurücknimmt
    THEN liefert der Dienst dieselben Antworten wie der Speicher."""
    client, s, k = dienst
    unterhaltungen = [mail(s, k["mail"], BRANDT) for _ in range(2)]
    antwort = await client.post(f"/api/unterhaltungen/{unterhaltungen[0]}/handgriff", json={"art": "nicht_persoenlich"}, headers=MIT)
    assert antwort.status == 200
    eintrag = (await antwort.json())["handgriff"]
    angebot = eintrag["regel_angebot"]
    assert angebot == {"absender": {"art": "mail", "wert": BRANDT[1], "name": BRANDT[0]}, "ziel": "rundschreiben",
                       "handgriff": eintrag["id"]}
    koerper = {"handgriff": angebot["handgriff"], "absender": kennung(BRANDT)}
    antwort = await client.post("/api/regeln", json=koerper, headers=MIT)
    assert antwort.status == 200
    regel = (await antwort.json())["regel"]
    assert regel["ziel"] == "rundschreiben" and regel["belege"] == [{"zeit": eintrag["zeit"], "unterhaltung": unterhaltungen[0]}]
    assert s.regeln() == [regel]
    wieder = await client.post("/api/regeln", json=koerper, headers=MIT)  # zweimal: dieselbe Regel
    assert wieder.status == 200 and (await wieder.json())["regel"] == regel and zahl_der_regeln(s) == 1
    assert await (await client.get("/api/regeln", headers=MIT)).json() == {"regeln": [regel]}
    bereiche = await (await client.get("/api/eingang/bereiche?anzahl=50", headers=MIT)).json()
    assert s.verlauf_vertreter(unterhaltungen[0]) in {u["id"] for u in bereiche["rundschreiben"]["unterhaltungen"]}  # eine Zeile (#382)
    messung = await client.get("/api/lernen/messung", headers=MIT)
    assert messung.status == 200 and await messung.json() == s.lernen_messung() and (await messung.json())["regeln"] == 1
    zurueck = await client.post(f"/api/regeln/{regel['id']}/zurueck", json={}, headers=MIT)
    assert zurueck.status == 200 and (await zurueck.json())["regel"]["aufgehoben"]
    assert await (await client.get("/api/regeln", headers=MIT)).json() == {"regeln": []}
    for sprache in ("de", "en"):
        zweimal = await client.post(f"/api/regeln/{regel['id']}/zurueck", json={}, headers=MIT | {"Accept-Language": sprache})
        assert zweimal.status == 400
        assert await zweimal.json() == {"fehler": "regel_zurueck", "meldung": texte.text(sprache, "fehler.regel_zurueck")}


async def test_dienst_ablehnungen(dienst):  # AC-3
    """GIVEN ein „Nicht persönlich“ bei Möbelhaus Brandt, ein Wichtig und Ida als bekannter Kontakt
    WHEN falsche Handgriffe, fremde oder nicht regelfähige Absender, falsche Körper oder Unbekanntes kommen
    THEN antwortet der Dienst mit 400 und dem Code samt Text bzw. mit 404, und es entsteht keine Regel."""
    client, s, k = dienst
    eintrag = s.handgriff("nicht_persoenlich", mail(s, k["mail"], BRANDT))
    wichtig = s.handgriff("wichtig", mail(s, k["mail"], BRANDT))
    s.person_anlegen({"name": IDA[0], "kennungen": [kennung(IDA)]})
    ida = s.handgriff("nicht_persoenlich", mail(s, k["mail"], IDA))
    for koerper, code in (({"handgriff": wichtig["id"], "absender": kennung(BRANDT)}, "regel_ohne_handgriff"),
                          ({"handgriff": eintrag["id"], "absender": kennung(KRUMM)}, "regel_ohne_handgriff"),
                          ({"handgriff": ida["id"], "absender": kennung(IDA)}, "regel_absender")):
        for sprache in ("de", "en"):
            antwort = await client.post("/api/regeln", json=koerper, headers=MIT | {"Accept-Language": sprache})
            assert antwort.status == 400
            assert await antwort.json() == {"fehler": code, "meldung": texte.text(sprache, "fehler." + code)}
    for falsch in ({}, {"handgriff": eintrag["id"]}, {"absender": kennung(BRANDT)}, {"handgriff": "eins", "absender": kennung(BRANDT)},
                   {"handgriff": eintrag["id"], "absender": kennung(BRANDT), "x": 1}):
        assert (await client.post("/api/regeln", json=falsch, headers=MIT)).status == 400, falsch
    for unbekannt in (9999, 0, -1, "eins", None):  # unbekannter Handgriff: 400 regel_ohne_handgriff, nicht 404 (AC-3)
        antwort = await client.post("/api/regeln", json={"handgriff": unbekannt, "absender": kennung(BRANDT)}, headers=MIT)
        assert antwort.status == 400 and (await antwort.json())["fehler"] == "regel_ohne_handgriff", unbekannt
    assert (await client.post("/api/regeln/9999/zurueck", json={}, headers=MIT)).status == 404
    assert (await client.get("/api/regeln?x=1", headers=MIT)).status == 400
    assert (await client.get("/api/regeln/vorschlaege", headers=MIT)).status == 404  # entfallen (Änderung 26.12.2026)
    assert s.regeln() == [] and zahl_der_regeln(s) == 0


async def test_dienst_ohne_sitzung_und_fuer_claude_gesperrt(dienst):  # AC-3
    """GIVEN ein „Nicht persönlich“ mit Angebot und eine geltende Regel
    WHEN ohne Sitzung oder mit dem Schlüssel des Konnektors (Claude) zugegriffen wird
    THEN antwortet der Dienst auf jedem der neuen Wege mit 401, und der Konnektor hat kein Werkzeug dafür."""
    client, s, k = dienst
    _, _, regel = mit_regel(s, k["mail"])
    krumm = s.handgriff("nicht_persoenlich", mail(s, k["mail"], KRUMM))
    _, claude = s.zugang_anlegen("schluessel", "Claude Code am iMac")
    wege = (("post", "/api/regeln", {"handgriff": krumm["id"], "absender": kennung(KRUMM)}),
            ("post", f"/api/regeln/{regel['id']}/zurueck", {}), ("get", "/api/regeln", None), ("get", "/api/lernen/messung", None))
    for methode, pfad, koerper in wege:
        for koepfe in ({}, {"Authorization": "Bearer falsch"}, {"Authorization": "Bearer " + claude}):
            antwort = await getattr(client, methode)(pfad, headers=koepfe, **({"json": koerper} if koerper is not None else {}))
            assert antwort.status == 401, (pfad, koepfe)
    assert s.regeln() == [regel] and zahl_der_regeln(s) == 1  # nichts angelegt, nichts aufgehoben
    for methode, pfad, koerper in wege:  # mit Sitzung sind die Wege da
        antwort = await getattr(client, methode)(pfad, headers=MIT, **({"json": koerper} if koerper is not None else {}))
        assert antwort.status == 200, pfad
    assert not [name for name in konnektor.WERKZEUGE if ("regel" in name or "lernen" in name) and name != "regel_vorschlagen"]  # #270: Claude schlägt nur vor
