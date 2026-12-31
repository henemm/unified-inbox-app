"""Mitteilungen bei Überblick fertig, wichtiger Nachricht (früher „ausgewählte Person hat geschrieben“, #523) und Quelle fällt aus
(docs/specs/fast/mitteilungen-anlaesse.md, #27, AC-1 bis AC-10, AC-12).

Kein Netz: Sender und Uhr sind ausgetauscht, der Wächter wird von Hand aufgerufen. Alle Namen, Adressen und Texte sind
erfunden (tests/beispiel.py).
"""
import asyncio
import itertools
import json
import re
from datetime import timedelta
from pathlib import Path

import pytest

import beispiel
from inbox import mitteilungen as modul
from inbox import texte
from inbox.dienst import GESUNDHEIT, app_bauen
from inbox.einstellungen import Einstellungen
from inbox.mitteilungen import Mitteilungen
from inbox.regeln import Fehler
from passkey import ADRESSE, Passkey, Uhr
from test_dienst import SCHLUESSEL
from test_dienst_anmeldung import HERKUNFT, geraet_anlegen, schicken
from test_mitteilungen import Abo, Sender, geraet

PAKET = Path(__file__).resolve().parent.parent / "inbox"
BETREFF, TEXT = "Dachstuhl Lindenhof, Angebot erfunden", "Geheimer Nachrichtentext quark"
ANLAESSE = ("ueberblick", "wichtig", "quelle")  # „person“ ging in „wichtig“ auf (#523); die übrigen in test_mitteilungen_b.py
VORGABE = dict.fromkeys(("nachricht", "wichtig", "vorgang", "nachfassen", "termin", "ueberblick", "quelle"), True)
_NR = itertools.count(1)


@pytest.fixture
def uhr():
    return Uhr()


@pytest.fixture
def sender():
    return Sender()


@pytest.fixture
def welt(monat, sender, uhr):
    """(Speicher, Nummern, Mitteilungen, Abo): der Beispielmonat und ein angemeldetes Gerät."""
    speicher, nummern = monat
    abo = Abo()
    mt = Mitteilungen(speicher, ADRESSE, sender=sender, uhr=uhr)
    mt.anmelden(geraet(speicher, "Telefon Dachs"), abo.endpoint, abo.p256dh, abo.auth)
    for anlass in ("nachricht", "vorgang", "nachfassen", "termin"):  # die Anlässe aus #523 prüft test_mitteilungen_b.py
        speicher.mitteilung_anlass_setzen(anlass, False)
    return speicher, nummern, mt, abo


def gesendet(sender, abo) -> list[str]:
    """Die Anlässe der Mitteilungen, die hinausgingen, aus der entschlüsselten Nutzlast."""
    return [json.loads(abo.entschluesseln(koerper))["anlass"] for _, _, koerper in sender.anfragen]


def schreiben(speicher, nummern, von: str = beispiel.JONAS_MAIL, ausgehend: bool = False, faden: str = "") -> None:
    """Eine neue Mail zwischen Robin und der Adresse „von“; eingehend, sonst von Robin dorthin."""
    nr = next(_NR)
    ich, er = {"art": "mail", "wert": beispiel.ICH_PRIVAT}, {"art": "mail", "wert": von}
    antwort = speicher.rohnachricht_aufnehmen(nummern["konten"]["mail-privat"], {
        "kennung": f"<anlass-{nr}@test.example>", "unterhaltung": {"kennung": faden or f"anlass-faden-{nr}", "art": "direkt"},
        "zeit": "2026-12-23T08:30:00Z", "von": ich if ausgehend else er, "an": [er if ausgehend else ich],
        "betreff": BETREFF, "text": TEXT})
    assert antwort["aufgenommen"], antwort


def ueberblick(speicher, tag: str | None = None, text: str = "Zwei Dinge warten auf dich.") -> None:
    """Claude legt den Überblick eines Tags ab (Vorgabe: heute), gestützt auf eine Nachricht, die Claude sehen darf."""
    beleg = next(n["id"] for u in speicher.unterhaltungen(anzahl=50, fuer_claude=True)["unterhaltungen"]
                 for n in speicher.nachrichten(u["id"], anzahl=50, fuer_claude=True)["nachrichten"])
    speicher.ueberblick_setzen(tag or speicher.heute()["tag"], [{"text": text, "belege": [beleg]}])


def stoeren(speicher, konto: int, minuten: int, uhr, zustand: str = "gestoert") -> None:
    """Das Konto ist seit so vielen Minuten (nach der Uhr des Tests) gestört oder angehalten."""
    speicher.konto_zustand_setzen(konto, zustand, "verbindung" if zustand == "gestoert" else "")
    seit = (uhr() - timedelta(minutes=minuten)).strftime("%Y-%m-%dT%H:%M:%SZ")
    speicher.db.execute("UPDATE konten SET zustand_seit = ? WHERE id = ?", (seit, konto))


def sofort(speicher, nummern, name: str = "Jonas Albrecht", an: bool = True) -> int:
    nummer = nummern["personen"][name]
    speicher.person_aendern(nummer, {"sofort_melden": an})
    return nummer


def test_stufe_29_bestehende_datenbank_niemand_meldet_sofort(tmp_path, monkeypatch):  # Schema-Stufe 29, Vorgabe niemand
    from inbox import speicher as speicher_modul
    from inbox.speicher import Speicher
    stufe = next(i for i, sql in enumerate(speicher_modul.SCHEMA) if "sofort_melden" in sql)
    assert stufe == 28
    pfad = str(tmp_path / "inbox.sqlite")
    with monkeypatch.context() as m:
        m.setattr(speicher_modul, "SCHEMA", speicher_modul.SCHEMA[:stufe])
        alt = Speicher(pfad)
        nummer = alt.db.execute("INSERT INTO personen (name, erstellt, geaendert) VALUES ('Jonas Albrecht', ?, ?)",
                                ("2026-12-01T09:00:00Z", "2026-12-01T09:00:00Z")).lastrowid
        alt.schliessen()
    neu = Speicher(pfad)
    try:
        assert neu.db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA)
        assert neu.person(nummer)["sofort_melden"] is False
        assert neu.mitteilung_anlaesse() == VORGABE
    finally:
        neu.schliessen()


def test_takt_und_schwelle():  # technischer Zuschnitt: jede Minute, Ausfall ab 30 Minuten
    assert modul.WAECHTER_TAKT == 60
    assert modul.AUSFALL_NACH == timedelta(minutes=30)


# ---- AC-1: Überblick ------------------------------------------------------------------------------------------------

async def test_ueberblick_meldet_genau_einmal_auch_wenn_ersetzt(welt, sender):  # AC-1
    speicher, _, mt, abo = welt
    await mt.pruefen()  # erster Lauf: Grundstand
    ueberblick(speicher)
    await mt.pruefen()
    await mt.pruefen()
    assert gesendet(sender, abo) == ["ueberblick"]
    ueberblick(speicher, text="Drei Dinge warten auf dich.")  # ersetzt den Überblick desselben Tags
    await mt.pruefen()
    assert gesendet(sender, abo) == ["ueberblick"]


# ---- AC-2, AC-3: Person -----------------------------------------------------------------------------------------------

async def test_person_mit_sofort_melden_meldet_als_wichtig_je_unterhaltung(welt, sender):  # AC-2
    speicher, nummern, mt, abo = welt
    sofort(speicher, nummern)
    await mt.pruefen()
    schreiben(speicher, nummern, faden="anlass-dach")
    schreiben(speicher, nummern, faden="anlass-dach")  # zwei neue Nachrichten derselben Unterhaltung: eine Mitteilung
    await mt.pruefen()
    assert gesendet(sender, abo) == ["wichtig"]
    endpunkt, kopf, koerper = sender.anfragen[0]
    klar = abo.entschluesseln(koerper)
    nutzlast = json.loads(klar)
    assert (nutzlast["anlass"], nutzlast["titel"], nutzlast["zahl"]) == ("wichtig", "Jonas Albrecht", 2)
    assert nutzlast["text"] == f"{BETREFF} – {TEXT}"
    offen = koerper.decode("latin-1") + json.dumps(kopf, ensure_ascii=False) + endpunkt
    for stueck in ("Jonas", "Albrecht", BETREFF, TEXT, beispiel.JONAS_MAIL, "Dachstuhl", "quark"):
        assert stueck not in offen, stueck
    await mt.pruefen()
    assert gesendet(sender, abo) == ["wichtig"]  # nichts Neues, nichts mehr
    schreiben(speicher, nummern)
    await mt.pruefen()
    assert gesendet(sender, abo) == ["wichtig", "wichtig"]


async def test_ohne_sofort_melden_oder_ausgehend_keine_mitteilung(welt, sender):  # AC-3
    speicher, nummern, mt, abo = welt
    sofort(speicher, nummern)
    await mt.pruefen()
    schreiben(speicher, nummern, von=beispiel.IDA_MAIL)  # Ida hat kein „sofort melden“
    schreiben(speicher, nummern, von=beispiel.JONAS_MAIL, ausgehend=True)  # Robin schreibt Jonas
    await mt.pruefen()
    assert sender.anfragen == []


async def test_nachricht_von_vor_dem_setzen_meldet_nicht(welt, sender):  # AC-3
    speicher, nummern, mt, abo = welt
    await mt.pruefen()
    schreiben(speicher, nummern, von=beispiel.IDA_MAIL)  # kommt an, bevor Ida auf „sofort melden“ steht
    sofort(speicher, nummern, "Ida Sommer")
    await mt.pruefen()  # auch ohne Lauf dazwischen
    assert sender.anfragen == []
    schreiben(speicher, nummern, von=beispiel.IDA_MAIL)
    await mt.pruefen()
    assert gesendet(sender, abo) == ["wichtig"]


async def test_vorgabe_niemand_hat_sofort_melden(welt, sender):  # AC-3 (Vorgabe: niemand)
    speicher, nummern, mt, _ = welt
    assert all(speicher.person(n)["sofort_melden"] is False for n in nummern["personen"].values())
    await mt.pruefen()
    for adresse in (beispiel.JONAS_MAIL, beispiel.IDA_MAIL, beispiel.MEHMET_MAIL):
        schreiben(speicher, nummern, von=adresse)
    await mt.pruefen()
    assert sender.anfragen == []


# ---- AC-4, AC-5: Quelle -----------------------------------------------------------------------------------------------

async def test_quelle_ab_30_minuten_genau_einmal(welt, sender, uhr):  # AC-4
    speicher, nummern, mt, abo = welt
    wa = nummern["konten"]["whatsapp"]
    await mt.pruefen()
    stoeren(speicher, wa, 29, uhr)
    await mt.pruefen()
    assert sender.anfragen == []  # 29 Minuten: noch nicht
    uhr.vor(minutes=2)
    await mt.pruefen()
    await mt.pruefen()
    uhr.vor(minutes=10)
    await mt.pruefen()
    assert gesendet(sender, abo) == ["quelle"]


async def test_angehaltenes_konto_meldet_nie(welt, sender, uhr):  # AC-4
    speicher, nummern, mt, _ = welt
    stoeren(speicher, nummern["konten"]["signal"], 600, uhr, zustand="angehalten")
    await mt.pruefen()
    uhr.vor(hours=3)
    await mt.pruefen()
    assert sender.anfragen == []


async def test_neue_stoerung_meldet_wieder(welt, sender, uhr):  # AC-5
    speicher, nummern, mt, abo = welt
    wa = nummern["konten"]["whatsapp"]
    await mt.pruefen()
    stoeren(speicher, wa, 45, uhr)
    await mt.pruefen()
    assert gesendet(sender, abo) == ["quelle"]
    speicher.konto_zustand_setzen(wa, "laeuft")  # die Störung endet
    await mt.pruefen()
    uhr.vor(hours=1)
    stoeren(speicher, wa, 31, uhr)  # eine neue Störung, länger als 30 Minuten
    await mt.pruefen()
    await mt.pruefen()
    assert gesendet(sender, abo) == ["quelle", "quelle"]


# ---- AC-6: Schalter aus -------------------------------------------------------------------------------------------------

def eintreten(anlass, speicher, nummern, uhr, tag=None):
    if anlass == "ueberblick":
        ueberblick(speicher, tag)
    elif anlass == "wichtig":
        schreiben(speicher, nummern)
    else:
        wa = nummern["konten"]["whatsapp"]
        speicher.konto_zustand_setzen(wa, "laeuft")
        uhr.vor(hours=1)
        stoeren(speicher, wa, 40, uhr)


@pytest.mark.parametrize("anlass", ANLAESSE)
async def test_aus_meldet_nichts_auch_nicht_nachtraeglich(welt, sender, uhr, anlass):  # AC-6
    speicher, nummern, mt, abo = welt
    sofort(speicher, nummern)
    await mt.pruefen()
    speicher.mitteilung_anlass_setzen(anlass, False)
    eintreten(anlass, speicher, nummern, uhr)
    await mt.pruefen()
    assert sender.anfragen == []
    speicher.mitteilung_anlass_setzen(anlass, True)
    await mt.pruefen()
    uhr.vor(minutes=5)
    await mt.pruefen()
    assert sender.anfragen == []  # nichts nachträglich
    eintreten(anlass, speicher, nummern, uhr, tag=speicher.heute()["morgen"])
    await mt.pruefen()
    assert gesendet(sender, abo) == [anlass]  # erst der nächste neue Anlass


async def test_ein_schalter_aus_laesst_die_anderen_melden(welt, sender, uhr):  # AC-6
    speicher, nummern, mt, abo = welt
    sofort(speicher, nummern)
    await mt.pruefen()
    speicher.mitteilung_anlass_setzen("ueberblick", False)
    ueberblick(speicher)
    schreiben(speicher, nummern)
    await mt.pruefen()
    assert gesendet(sender, abo) == ["wichtig"]


# ---- AC-7: erster Lauf nach dem Update ----------------------------------------------------------------------------------

async def test_erster_lauf_meldet_nur_die_laengst_gestoerte_quelle(welt, sender, uhr):  # AC-7
    speicher, nummern, mt, abo = welt
    sofort(speicher, nummern)
    ueberblick(speicher)
    schreiben(speicher, nummern)
    stoeren(speicher, nummern["konten"]["whatsapp"], 120, uhr)
    await mt.pruefen()
    await mt.pruefen()
    assert gesendet(sender, abo) == ["quelle"]


async def test_grundstand_bleibt_ueber_einen_neustart(welt, sender, uhr):  # AC-7 (gemerkt wird in der Datenbank)
    speicher, nummern, mt, abo = welt
    sofort(speicher, nummern)
    await mt.pruefen()
    schreiben(speicher, nummern)
    neu = Mitteilungen(speicher, ADRESSE, sender=sender, uhr=uhr)  # neuer Dienst, dieselbe Datenbank
    await neu.pruefen()
    assert gesendet(sender, abo) == ["wichtig"]


# ---- AC-8: nicht verfügbar, kein Gerät ----------------------------------------------------------------------------------

async def test_ohne_inbox_adresse_geht_nichts_hinaus(monat, sender, uhr):  # AC-8
    speicher, nummern = monat
    abo = Abo()
    Mitteilungen(speicher, ADRESSE).anmelden(geraet(speicher, "Telefon Dachs"), abo.endpoint, abo.p256dh, abo.auth)
    ohne = Mitteilungen(speicher, "", sender=sender, uhr=uhr)
    sofort(speicher, nummern)
    await ohne.pruefen()
    ueberblick(speicher)
    schreiben(speicher, nummern)
    stoeren(speicher, nummern["konten"]["whatsapp"], 45, uhr)
    await ohne.pruefen()
    assert sender.anfragen == []


async def test_ohne_geraet_geht_nichts_hinaus_und_kein_fehler(monat, sender, uhr):  # AC-8
    speicher, nummern = monat
    mt = Mitteilungen(speicher, ADRESSE, sender=sender, uhr=uhr)
    sofort(speicher, nummern)
    await mt.pruefen()
    ueberblick(speicher)
    schreiben(speicher, nummern)
    stoeren(speicher, nummern["konten"]["whatsapp"], 45, uhr)
    await mt.pruefen()
    assert sender.anfragen == []


@pytest.mark.parametrize("adresse, laeuft", [(ADRESSE, True), ("", False)])
async def test_waechter_laeuft_nur_mit_adresse_und_uebersteht_fehler(aiohttp_client, monat, monkeypatch, adresse, laeuft):  # AC-8
    speicher, _ = monat
    laeufe = []

    async def pruefen(self):
        laeufe.append(1)
        if len(laeufe) == 1:
            raise RuntimeError("erfundener Fehler im Wächter")

    monkeypatch.setattr(modul, "WAECHTER_TAKT", 0.01)
    monkeypatch.setattr(Mitteilungen, "pruefen", pruefen)
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=adresse), speicher, uhr=Uhr(),
                    mitteilung_sender=Sender())
    client = await aiohttp_client(app)
    await asyncio.sleep(0.2)
    if laeuft:
        assert len(laeufe) >= 3  # nach dem Fehler läuft er weiter
    else:
        assert laeufe == []
    assert (await client.get(GESUNDHEIT)).status == 200


# ---- AC-9: Schnittstelle ----------------------------------------------------------------------------------------------

@pytest.fixture
async def dienst(aiohttp_client, monat, sender):
    speicher, _ = monat
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), speicher,
                    uhr=Uhr(), mitteilung_sender=sender)
    return await aiohttp_client(app)


async def aufrufen(client, methode: str, pfad: str, sitzung: str | None = None, inhalt=None):
    antwort = await schicken(client, pfad, inhalt, sitzung=sitzung, methode=methode.lower())
    return antwort.status, await antwort.json()


async def test_anlaesse_schalten_und_im_stand_sehen(dienst, monat):  # AC-9
    speicher, _ = monat
    sitzung = await geraet_anlegen(dienst, Passkey())
    status, stand = await aufrufen(dienst, "GET", "/api/mitteilungen", sitzung)
    assert status == 200 and stand["anlaesse"] == VORGABE  # Vorgabe an
    status, antwort = await aufrufen(dienst, "POST", "/api/mitteilungen/anlaesse", sitzung, {"anlass": "wichtig", "an": False})
    assert status == 200 and antwort["anlaesse"] == {**VORGABE, "wichtig": False}
    _, stand = await aufrufen(dienst, "GET", "/api/mitteilungen", sitzung)
    assert stand["anlaesse"] == {**VORGABE, "wichtig": False}
    assert speicher.mitteilung_anlaesse() == {**VORGABE, "wichtig": False}
    status, antwort = await aufrufen(dienst, "POST", "/api/mitteilungen/anlaesse", sitzung, {"anlass": "wichtig", "an": True})
    assert status == 200 and antwort["anlaesse"]["wichtig"] is True


@pytest.mark.parametrize("inhalt", [{"anlass": "probe", "an": False}, {"anlass": "gruppe", "an": True},
                                    {"anlass": "person", "an": True}, {"anlass": "ruhezeit", "an": True},
                                    {"anlass": "wichtig", "an": "aus"}, {"anlass": "wichtig", "an": 0}, {"anlass": "wichtig", "an": None},
                                    {"anlass": "wichtig"}, {"an": False}, {"anlass": ["wichtig"], "an": False},
                                    {"anlass": "wichtig", "an": False, "extra": 1}, []])
async def test_falsche_eingabe_wird_abgelehnt(dienst, monat, inhalt):  # AC-9
    speicher, _ = monat
    sitzung = await geraet_anlegen(dienst, Passkey())
    status, antwort = await aufrufen(dienst, "POST", "/api/mitteilungen/anlaesse", sitzung, inhalt)
    assert status == 400 and antwort["fehler"] == "eingabe"
    assert speicher.mitteilung_anlaesse() == VORGABE


async def test_ohne_sitzung_abgelehnt(dienst, monat):  # AC-9
    speicher, _ = monat
    status, antwort = await aufrufen(dienst, "POST", "/api/mitteilungen/anlaesse", None, {"anlass": "quelle", "an": False})
    assert status == 401 and antwort["fehler"] == "anmeldung"
    mit_schluessel = await dienst.post("/api/mitteilungen/anlaesse", json={"anlass": "quelle", "an": False},
                                       headers={"Authorization": f"Bearer {SCHLUESSEL}", **HERKUNFT})
    assert mit_schluessel.status == 403
    assert speicher.mitteilung_anlaesse()["quelle"] is True


def test_schalter_im_speicher_nur_fuer_den_betreiber(speicher):  # AC-9
    assert speicher.mitteilung_anlaesse() == VORGABE
    with pytest.raises(Fehler):
        speicher.mitteilung_anlass_setzen("wichtig", False, wer="claude")
    with pytest.raises(Fehler):
        speicher.mitteilung_anlass_setzen("probe", False)
    assert speicher.mitteilung_anlass_setzen("quelle", False) == {**VORGABE, "quelle": False}


# ---- AC-10: Person ----------------------------------------------------------------------------------------------------

async def test_sofort_melden_an_der_person_mit_verlauf(dienst, monat):  # AC-10
    speicher, nummern = monat
    jonas = nummern["personen"]["Jonas Albrecht"]
    sitzung = await geraet_anlegen(dienst, Passkey())
    assert speicher.person(jonas)["sofort_melden"] is False
    status, antwort = await aufrufen(dienst, "POST", f"/api/personen/{jonas}/aendern", sitzung, {"sofort_melden": True})
    assert status == 200 and antwort["person"]["sofort_melden"] is True
    assert speicher.person(jonas)["sofort_melden"] is True
    eintrag = speicher.verlauf(jonas)["eintraege"][0]
    assert (eintrag["art"], eintrag["wer"], eintrag["angaben"]) == ("sofort_melden", "ich", {"wert": True})
    status, _ = await aufrufen(dienst, "POST", f"/api/personen/{jonas}/aendern", sitzung, {"sofort_melden": "ja"})
    assert status == 400 and speicher.person(jonas)["sofort_melden"] is True
    status, antwort = await aufrufen(dienst, "POST", f"/api/personen/{jonas}/aendern", sitzung, {"sofort_melden": False})
    assert status == 200 and antwort["person"]["sofort_melden"] is False
    assert speicher.verlauf(jonas)["eintraege"][0]["angaben"] == {"wert": False}


def test_claude_kann_sofort_melden_nicht_setzen(monat):  # AC-10
    speicher, nummern = monat
    jonas = nummern["personen"]["Jonas Albrecht"]
    with pytest.raises(Fehler):
        speicher.person_aendern(jonas, {"sofort_melden": True}, wer="claude")
    assert speicher.person(jonas)["sofort_melden"] is False


@pytest.mark.parametrize("an, erwartet", [("ziel", True), ("quelle", True), (None, False)])
def test_zusammenfuehren_behaelt_sofort_melden(monat, an, erwartet):  # AC-10
    speicher, nummern = monat
    jonas, ida = nummern["personen"]["Jonas Albrecht"], nummern["personen"]["Ida Sommer"]
    if an:
        speicher.person_aendern(jonas if an == "ziel" else ida, {"sofort_melden": True})
    assert speicher.personen_zusammenfuehren(jonas, ida)["person"]["sofort_melden"] is erwartet
    assert speicher.person(jonas)["sofort_melden"] is erwartet


async def test_nach_zusammenfuehren_meldet_die_bleibende_person(welt, sender):  # AC-10 mit AC-2
    speicher, nummern, mt, abo = welt
    jonas, ida = nummern["personen"]["Jonas Albrecht"], nummern["personen"]["Ida Sommer"]
    speicher.person_aendern(ida, {"sofort_melden": True})
    speicher.personen_zusammenfuehren(jonas, ida)
    await mt.pruefen()
    schreiben(speicher, nummern, von=beispiel.JONAS_MAIL)
    await mt.pruefen()
    assert gesendet(sender, abo) == ["wichtig"]


# ---- AC-12: Texte -------------------------------------------------------------------------------------------------------

NEUE_TEXTE = {
    "web.person.sofort_melden": "Sofort melden",
    "web.person.sofort_melden_satz": "Mitteilung, wenn {name} schreibt",
    "web.mitteilungen.titel": "Mitteilungen",
    "web.mitteilungen.nachricht": "Neue Nachricht von einer Person",  # Wahl B, #523
    "web.mitteilungen.wichtig": "Wichtige Nachricht",
    "web.mitteilungen.vorgang": "Ein Vorgang wartet auf dich",
    "web.mitteilungen.nachfassen": "Nachfassen fällig",
    "web.mitteilungen.termin": "Jeder Termin, 30 Minuten vorher",
    "web.mitteilungen.ueberblick": "Überblick des Tages ist fertig",
    "web.mitteilungen.quelle": "Eine Quelle fällt aus",
    "web.mitteilungen.satz": "Wichtig ist, was Claude als wichtig einstuft, und jede Nachricht von Personen mit „Sofort melden“. "
                             "Ruhezeiten stellst du am Gerät ein, auf dem iPhone mit einem Fokus. Mitteilungen zeigen Name und "
                             "Inhalt, Langes zusammengefasst. Was auf dem Sperrbildschirm steht, stellst du am Gerät ein.",
    "verlauf.sofort_melden": "„Sofort melden“ geändert",
}


def platzhalter(text: str) -> set:
    return set(re.findall(r"\{([a-z_]+)\}", text))


def test_neue_texte_woertlich_und_englisch():  # AC-12
    de, en = texte.KATALOGE["de"], texte.KATALOGE["en"]
    for schluessel, wortlaut in NEUE_TEXTE.items():
        assert de.get(schluessel) == wortlaut, schluessel
        assert en.get(schluessel) and en[schluessel] != de[schluessel], schluessel
        assert platzhalter(en[schluessel]) == platzhalter(de[schluessel]), schluessel


def test_app_js_ohne_sichtbaren_text():  # AC-12
    app = re.sub(r"^\s*//.*$", "", (PAKET / "oberflaeche" / "app.js").read_text(encoding="utf-8"), flags=re.M)
    for schluessel in NEUE_TEXTE:
        if schluessel.startswith("web."):
            assert schluessel in app, schluessel  # die Oberfläche benutzt die Texte
    for sprache in ("de", "en"):
        for schluessel in NEUE_TEXTE:
            for stueck in re.split(r"\{[a-z_]+\}", texte.KATALOGE[sprache].get(schluessel, "")):
                if " " in stueck.strip() and len(stueck.strip()) > 8:  # einzelne Wörter wie „Mitteilungen“ prüft nur der Katalog
                    assert stueck.strip() not in app, (sprache, schluessel, stueck)


@pytest.mark.parametrize("einschaetzung,erwartet", [("zur_kenntnis", ["wichtig"]), ("meldung", []), ("rundschreiben", [])])
async def test_wichtig_meldet_nichts_was_nicht_in_der_inbox_steht(welt, sender, einschaetzung, erwartet):  # #716
    speicher, nummern, mt, abo = welt
    await mt.pruefen()
    schreiben(speicher, nummern, von="neuigkeiten@anbieter.example")
    unterhaltung, nachricht = speicher.db.execute("SELECT unterhaltung_id, id FROM nachrichten ORDER BY id DESC LIMIT 1").fetchone()
    speicher.bewertung_setzen(unterhaltung, {"kurzfassung": "Erfunden.", "einschaetzung": einschaetzung, "wichtig": True,
                                             "grund": "erfunden"}, [nachricht])
    await mt.pruefen()
    assert gesendet(sender, abo) == erwartet


@pytest.mark.parametrize("handgriff", ["wichtig", "doch_persoenlich"])
async def test_wichtig_meldet_was_die_eigene_wahl_in_der_inbox_haelt(welt, sender, handgriff):  # #716
    speicher, nummern, mt, abo = welt
    await mt.pruefen()
    schreiben(speicher, nummern, von="neuigkeiten@anbieter.example")
    unterhaltung, nachricht = speicher.db.execute("SELECT unterhaltung_id, id FROM nachrichten ORDER BY id DESC LIMIT 1").fetchone()
    speicher.handgriff(handgriff, unterhaltung)
    speicher.bewertung_setzen(unterhaltung, {"kurzfassung": "Erfunden.", "einschaetzung": "meldung", "wichtig": True,
                                             "grund": "erfunden"}, [nachricht])
    await mt.pruefen()
    assert gesendet(sender, abo) == ["wichtig"]


async def test_wichtige_linkedin_nachricht_meldet_aber_nicht_nachtraeglich(welt, sender):  # #749
    speicher, nummern, mt, abo = welt
    konto = speicher.db.execute("SELECT id FROM konten WHERE kanal = 'linkedin'").fetchone()[0]
    person = {"art": "linkedin", "wert": "mira-tannhof-erfunden", "name": "Mira Tannhof"}

    def linkedin(nr: int, zeit: str) -> None:
        n = speicher.rohnachricht_aufnehmen(konto, {
            "kennung": f"li-{nr}", "unterhaltung": {"kennung": f"li-faden-{nr}", "titel": "", "art": "direkt", "beteiligte": [person]},
            "zeit": zeit, "richtung": "eingehend", "von": person, "text": TEXT})
        beleg = speicher.db.execute("SELECT MAX(id) FROM nachrichten WHERE unterhaltung_id = ?", (n["unterhaltung"],)).fetchone()[0]
        speicher.bewertung_setzen(n["unterhaltung"], {"kurzfassung": "Erfunden.", "einschaetzung": "rundschreiben", "wichtig": True,
                                                      "grund": "erfunden"}, [beleg])

    await mt.pruefen()
    linkedin(1, "2026-12-20T08:30:00Z")  # alter Bestand
    await mt.pruefen()
    assert gesendet(sender, abo) == []
    linkedin(2, "2026-12-23T08:30:00Z")
    await mt.pruefen()
    assert gesendet(sender, abo) == ["wichtig"]
    await mt.pruefen()
    assert gesendet(sender, abo) == ["wichtig"]
