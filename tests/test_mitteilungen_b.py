"""Mitteilungen nach Wahl B (#523): sieben Schalter, jedes Ereignis sofort, keine eigene Ruhezeit.

Neu gegenüber #27: neue Nachricht einer Person (Kanal und Zahl), wichtige Nachricht (Claude stuft ein, dazu „Sofort melden“),
ein Vorgang wechselt zu dir, Nachfassen fällig (frühestens 7:30 Ortszeit), jeder Termin 30 Minuten vorher. Kein Netz: Sender
und Uhr sind ausgetauscht, der Wächter wird von Hand aufgerufen. Alle Namen, Adressen und Texte sind erfunden (tests/beispiel.py).
"""
import itertools
import json
from datetime import datetime, timedelta, timezone

import pytest

import beispiel
from inbox.mitteilungen import Mitteilungen
from inbox.regeln import Fehler
from passkey import ADRESSE, Uhr
from test_mitteilungen import Abo, Sender, geraet

BETREFF, TEXT = "Dachstuhl Lindenhof, Angebot erfunden", "Geheimer Nachrichtentext quark"
SIEBEN = ("nachricht", "wichtig", "vorgang", "nachfassen", "termin", "ueberblick", "quelle")
_NR = itertools.count(1)


def _z(zeit: datetime) -> str:
    return zeit.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def uhr():
    return Uhr()


@pytest.fixture
def sender():
    return Sender()


@pytest.fixture
def welt(monat, sender, uhr):
    speicher, nummern = monat
    abo = Abo()
    mt = Mitteilungen(speicher, ADRESSE, sender=sender, uhr=uhr)
    mt.anmelden(geraet(speicher, "Telefon Dachs"), abo.endpoint, abo.p256dh, abo.auth)
    return speicher, nummern, mt, abo


def nutzlasten(sender, abo) -> list[dict]:
    return [json.loads(abo.entschluesseln(koerper)) for _, _, koerper in sender.anfragen]


def nur(speicher, *anlaesse) -> None:
    """Schaltet alle anderen Anlässe aus, damit ein Test nur seinen sieht."""
    for a in SIEBEN:
        speicher.mitteilung_anlass_setzen(a, a in anlaesse)


def nachricht(speicher, nummern, uhr, *, konto="mail-privat", von=beispiel.JONAS_MAIL, ausgehend=False, minuten=-30,
              faden=None, art="direkt", **roh) -> dict:
    """Eine neue Nachricht, `minuten` relativ zur Uhr des Tests; zurück: die Antwort von rohnachricht_aufnehmen."""
    nr = next(_NR)
    mail = konto.startswith("mail")
    ich = {"art": "mail", "wert": beispiel.ICH_PRIVAT} if mail else {"art": "telefon", "wert": beispiel.ICH_TELEFON}
    er = {"art": "mail" if mail else "telefon", "wert": von}
    antwort = speicher.rohnachricht_aufnehmen(nummern["konten"][konto], {
        "kennung": f"<b-{nr}@test.example>", "unterhaltung": {"kennung": faden or f"b-faden-{nr}", "art": art},
        "zeit": _z(uhr() + timedelta(minutes=minuten)), "von": ich if ausgehend else er, "an": [er if ausgehend else ich],
        "betreff": BETREFF, "text": TEXT, **roh})
    assert antwort["aufgenommen"], antwort
    return antwort


MAIL_TEXT = f"{BETREFF} – {TEXT}"


def meldung(anlass: str, antwort: dict, name: str = "Jonas Albrecht", kanal: str = "mail", text: str = MAIL_TEXT, **mehr) -> dict:
    return {"anlass": anlass, "nr": antwort["unterhaltung"], "kanal": kanal, "titel": name, "text": text, **mehr}


def ohne_inhalt(sender) -> None:
    """Name und Inhalt stehen nur verschlüsselt in der Nutzlast, nie im Kopf, im Endpunkt oder im Klartext des Körpers."""
    for endpunkt, kopf, koerper in sender.anfragen:
        offen = json.dumps(kopf, ensure_ascii=False) + endpunkt
        offen += koerper.decode("latin-1")
        for stueck in ("Jonas", "Albrecht", BETREFF, TEXT, beispiel.JONAS_MAIL, beispiel.JONAS_TELEFON, "Lindenhof"):
            assert stueck not in offen, stueck


# ---- Schalter ------------------------------------------------------------------------------------------------------------

def test_sieben_schalter_vorgabe_an(speicher):
    assert speicher.mitteilung_anlaesse() == {a: True for a in SIEBEN}
    with pytest.raises(Fehler):
        speicher.mitteilung_anlass_setzen("person", False)  # ging in „wichtig“ auf
    with pytest.raises(Fehler):
        speicher.mitteilung_anlass_setzen("ruhezeit", False)  # Ruhe regelt das Gerät (PO 28.12.2026)


# ---- Neue Nachricht von einer Person ----------------------------------------------------------------------------------

async def test_neue_nachricht_nennt_name_kanal_und_text(welt, sender, uhr):
    speicher, nummern, mt, abo = welt
    nur(speicher, "nachricht")
    await mt.pruefen()
    neu = nachricht(speicher, nummern, uhr, konto="whatsapp", von=beispiel.JONAS_TELEFON)
    assert await mt.pruefen() == ["nachricht"]
    assert nutzlasten(sender, abo) == [meldung("nachricht", neu, kanal="whatsapp", text=TEXT)]
    ohne_inhalt(sender)
    await mt.pruefen()
    assert len(sender.anfragen) == 1  # nichts Neues, nichts mehr


async def test_mehrere_nachrichten_je_unterhaltung_eine_mitteilung(welt, sender, uhr):
    speicher, nummern, mt, abo = welt
    nur(speicher, "nachricht")
    await mt.pruefen()
    nachricht(speicher, nummern, uhr, faden="b-dach", text="erste erfunden")
    jonas = nachricht(speicher, nummern, uhr, faden="b-dach")
    ida = nachricht(speicher, nummern, uhr, konto="signal", von=beispiel.IDA_TELEFON)
    await mt.pruefen()
    assert nutzlasten(sender, abo) == [meldung("nachricht", jonas, zahl=2),
                                       meldung("nachricht", ida, name="Ida Sommer", kanal="signal", text=TEXT)]


async def test_nicht_von_einer_person_oder_alt_keine_neue_nachricht(welt, sender, uhr):
    speicher, nummern, mt, _ = welt
    nur(speicher, "nachricht")
    await mt.pruefen()
    nachricht(speicher, nummern, uhr, ausgehend=True)
    nachricht(speicher, nummern, uhr, automatisch=True)
    nachricht(speicher, nummern, uhr, art="rundschreiben")
    nachricht(speicher, nummern, uhr, minuten=-180)  # nachgeholt, längst vorbei
    await mt.pruefen()
    assert sender.anfragen == []


# ---- Wichtige Nachricht ---------------------------------------------------------------------------------------------------

def bewerten(speicher, antwort, wichtig: bool) -> None:
    speicher.bewertung_setzen(antwort["unterhaltung"], {"kurzfassung": "Eine Rückfrage zum Angebot.", "einschaetzung": "zur_kenntnis",
                                                         "wichtig": wichtig, "grund": "erfundener Grund"}, [antwort["nachricht"]])


async def test_claude_stuft_wichtig_ein_meldet_einmal(welt, sender, uhr):
    speicher, nummern, mt, abo = welt
    nur(speicher, "wichtig")
    await mt.pruefen()
    bewerten(speicher, nachricht(speicher, nummern, uhr, von=beispiel.IDA_MAIL), False)
    await mt.pruefen()
    assert sender.anfragen == []
    wichtig = nachricht(speicher, nummern, uhr)
    bewerten(speicher, wichtig, True)
    await mt.pruefen()
    await mt.pruefen()
    assert nutzlasten(sender, abo) == [meldung("wichtig", wichtig, text="Eine Rückfrage zum Angebot.")]
    ohne_inhalt(sender)


async def test_wichtig_fuer_alten_bestand_meldet_nicht(welt, sender, uhr):
    speicher, nummern, mt, _ = welt
    nur(speicher, "wichtig")
    await mt.pruefen()
    bewerten(speicher, nachricht(speicher, nummern, uhr, minuten=-600), True)  # der Eingangslauf holt Bestand nach
    await mt.pruefen()
    assert sender.anfragen == []


async def test_sofort_melden_kommt_als_wichtig(welt, sender, uhr):
    speicher, nummern, mt, abo = welt
    nur(speicher, "wichtig")
    speicher.person_aendern(nummern["personen"]["Jonas Albrecht"], {"sofort_melden": True})
    await mt.pruefen()
    neu = nachricht(speicher, nummern, uhr)
    await mt.pruefen()
    assert nutzlasten(sender, abo) == [meldung("wichtig", neu)]


# ---- Vorgang wechselt zu dir, Nachfassen ----------------------------------------------------------------------------------

def vorgang_mit(speicher, antwort, name: str) -> int:
    return speicher.vorgang_anlegen(name, [antwort["nachricht"]], anlass="erfundener Anlass")["id"]


async def test_vorgang_wechselt_zu_dir_meldet_einmal(welt, sender, uhr):
    speicher, nummern, mt, abo = welt
    nur(speicher, "vorgang")
    raus = nachricht(speicher, nummern, uhr, ausgehend=True, faden="b-dach", minuten=-60)
    dach = vorgang_mit(speicher, raus, "Dachstuhl erfunden")  # Robin hat zuletzt geschrieben: andere sind dran
    await mt.pruefen()
    await mt.pruefen()
    assert sender.anfragen == []
    nachricht(speicher, nummern, uhr, faden="b-dach", minuten=-1)  # Antwort im selben Faden: jetzt bei dir
    await mt.pruefen()
    await mt.pruefen()
    assert nutzlasten(sender, abo) == [{"anlass": "vorgang", "nr": dach, "titel": "Dachstuhl erfunden"}]


async def test_neue_vorgaenge_bei_dir_je_eine_mitteilung(welt, sender, uhr):
    speicher, nummern, mt, abo = welt
    nur(speicher, "vorgang")
    await mt.pruefen()
    geruest = vorgang_mit(speicher, nachricht(speicher, nummern, uhr), "Gerüst erfunden")
    fenster = vorgang_mit(speicher, nachricht(speicher, nummern, uhr, von=beispiel.IDA_MAIL), "Fenster erfunden")
    await mt.pruefen()
    assert nutzlasten(sender, abo) == [{"anlass": "vorgang", "nr": geruest, "titel": "Gerüst erfunden"},
                                       {"anlass": "vorgang", "nr": fenster, "titel": "Fenster erfunden"}]


async def test_nachfassen_frueestens_halb_acht_ortszeit(monat, sender):
    speicher, nummern = monat
    uhr = Uhr(datetime(2026, 12, 23, 5, 0, tzinfo=timezone.utc))  # 6:00 in Berlin
    abo = Abo()
    mt = Mitteilungen(speicher, ADRESSE, sender=sender, uhr=uhr)
    mt.anmelden(geraet(speicher, "Telefon Dachs"), abo.endpoint, abo.p256dh, abo.auth)
    nur(speicher, "nachfassen")
    await mt.pruefen()
    raus = nachricht(speicher, nummern, uhr, ausgehend=True, minuten=-8 * 24 * 60)  # vor acht Tagen, keine Antwort
    angebot = vorgang_mit(speicher, raus, "Angebot erfunden")
    await mt.pruefen()
    uhr.vor(minutes=89)  # 7:29
    await mt.pruefen()
    assert sender.anfragen == []
    uhr.vor(minutes=2)  # 7:31
    await mt.pruefen()
    await mt.pruefen()
    assert nutzlasten(sender, abo) == [{"anlass": "nachfassen", "nr": angebot, "titel": "Angebot erfunden"}]


# ---- Termin, 30 Minuten vorher -------------------------------------------------------------------------------------------

def termin(speicher, nummern, beginn: datetime, kennung: str, konto: str = "kalender-privat") -> int:
    ergebnis = speicher.termin_aufnehmen(nummern["konten"][konto], {
        "kennung": kennung + "@kalender.example", "titel": "Baubesprechung erfunden", "beginn": _z(beginn),
        "ende": _z(beginn + timedelta(hours=1))})
    assert ergebnis["aufgenommen"], ergebnis
    return ergebnis["termin"]


async def test_termin_30_minuten_vorher_genau_einmal(welt, sender, uhr):
    speicher, nummern, mt, abo = welt
    nur(speicher, "termin")
    beginn = uhr() + timedelta(minutes=45)
    erster = termin(speicher, nummern, beginn, "b-termin-1")
    termin(speicher, nummern, beginn, "b-termin-2", konto="kalender-arbeit")  # zugleich: eine Mitteilung
    await mt.pruefen()
    uhr.vor(minutes=14)  # noch 31 Minuten
    await mt.pruefen()
    assert sender.anfragen == []
    uhr.vor(minutes=2)
    await mt.pruefen()
    uhr.vor(minutes=1)
    await mt.pruefen()
    assert nutzlasten(sender, abo) == [{"anlass": "termin", "nr": erster, "beginn": _z(beginn), "titel": "Baubesprechung erfunden"}]
    ohne_inhalt(sender)


async def test_zwei_termine_mit_verschiedenem_beginn_im_selben_lauf_beide_gemeldet(welt, sender, uhr):
    speicher, nummern, mt, abo = welt
    nur(speicher, "termin")
    await mt.pruefen()
    frueh, spaet = uhr() + timedelta(minutes=10), uhr() + timedelta(minutes=25)  # kamen beide erst jetzt dazu
    zweiter = termin(speicher, nummern, spaet, "b-spaet")
    erster = termin(speicher, nummern, frueh, "b-frueh")
    for _ in range(3):
        await mt.pruefen()
    assert nutzlasten(sender, abo) == [{"anlass": "termin", "nr": nr, "beginn": _z(b), "titel": "Baubesprechung erfunden"}
                                       for nr, b in ((erster, frueh), (zweiter, spaet))]


def test_ausgeschaltete_person_bleibt_als_wichtig_aus(speicher):  # Übergang: früher „person“
    speicher.db.execute("INSERT INTO app_einstellungen (schluessel, wert, geaendert) VALUES ('mitteilung_person', 'aus', '2026-12-20T09:00:00Z')")
    assert speicher.mitteilung_anlaesse()["wichtig"] is False
    assert speicher.mitteilung_anlass_setzen("wichtig", True)["wichtig"] is True


async def test_abgesagt_ganztags_oder_nicht_fuer_meets_meldet_nicht(welt, sender, uhr):
    speicher, nummern, mt, _ = welt
    nur(speicher, "termin")
    await mt.pruefen()
    beginn = uhr() + timedelta(minutes=20)
    abgesagt = termin(speicher, nummern, beginn, "b-abgesagt")
    ganztags = termin(speicher, nummern, beginn + timedelta(minutes=1), "b-ganztags")
    speicher.db.execute("UPDATE termine SET abgesagt = 1 WHERE id = ?", (abgesagt,))
    speicher.db.execute("UPDATE termine SET ganztags = 1 WHERE id = ?", (ganztags,))
    speicher.db.execute("UPDATE konten SET fuer_meets = 0 WHERE id = ?", (nummern["konten"]["kalender-arbeit"],))
    termin(speicher, nummern, beginn + timedelta(minutes=2), "b-buero", konto="kalender-arbeit")
    await mt.pruefen()
    assert sender.anfragen == []


# ---- Übergang vom bisherigen Merker -------------------------------------------------------------------------------------

async def test_alter_merker_meldet_bestand_nicht(welt, sender, uhr):
    """Auf der laufenden Instanz hat der Merker nur ueberblick, nachricht und quellen: Was schon da ist, gilt als gemeldet."""
    speicher, nummern, mt, _ = welt
    vorgang_mit(speicher, nachricht(speicher, nummern, uhr, minuten=-50), "Bestand erfunden")
    raus = nachricht(speicher, nummern, uhr, ausgehend=True, minuten=-8 * 24 * 60)
    vorgang_mit(speicher, raus, "Altbestand erfunden")
    bewerten(speicher, nachricht(speicher, nummern, uhr, minuten=-40, von=beispiel.IDA_MAIL), True)
    termin(speicher, nummern, uhr() + timedelta(minutes=10), "b-gleich")
    hoechste = speicher.db.execute("SELECT MAX(id) FROM nachrichten").fetchone()[0]
    speicher.mitteilung_merker_setzen({"ueberblick": "", "nachricht": hoechste, "quellen": {}})
    await mt.pruefen()
    await mt.pruefen()
    assert sender.anfragen == []


async def test_keine_ruhezeit_auch_nachts(monat, sender):
    speicher, nummern = monat
    uhr = Uhr(datetime(2026, 12, 23, 2, 0, tzinfo=timezone.utc))  # 3:00 in Berlin
    abo = Abo()
    mt = Mitteilungen(speicher, ADRESSE, sender=sender, uhr=uhr)
    mt.anmelden(geraet(speicher, "Telefon Dachs"), abo.endpoint, abo.p256dh, abo.auth)
    nur(speicher, "nachricht")
    await mt.pruefen()
    nachricht(speicher, nummern, uhr, minuten=-1)
    await mt.pruefen()
    assert [n["anlass"] for n in nutzlasten(sender, abo)] == ["nachricht"]
