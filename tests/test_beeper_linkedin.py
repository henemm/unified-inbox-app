"""LinkedIn über Beeper als Beschleuniger des vorhandenen LinkedIn-Kontos (#8): inbox/beeper_linkedin.py.

Beide Wege laufen gegen ihre Ersatz-Server aus den Tests der Abrufe. Geprüft wird vor allem: Nachricht, Unterhaltung und
Person gibt es nie doppelt, gleich welcher Weg zuerst kommt. Alle Namen und Inhalte sind erfunden."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

import pytest

import test_abruf_beeper as tb
import test_abruf_linkedin as tl
from inbox import abruf_beeper, abruf_linkedin, beeper_linkedin, einstellungen as einstellungen_modul
from inbox.regeln import Fehler

JETZT = tl.JETZT
NEU = datetime(2026, 6, 10, 11, 30, 5, 678000, tzinfo=timezone.utc)
ICH, IDA, JONAS = (tb.person(f"@li_{n}:x", name, ich=n == "ich") for n, name in
                   (("ich", "Robin Beispiel"), ("ida", "Ida Sommer"), ("jonas", "Jonas Albrecht")))


def iso(zeit):
    return zeit.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def nachricht(kennung, von, zeit, text, **mehr):
    zeit = zeit if isinstance(zeit, str) else iso(zeit)
    return {**tb.nachricht(kennung, von, zeit, text, **mehr), "isSender": von is ICH}


def chat(kennung, andere, aktiv=NEU, art="single"):
    c = tb.chat(kennung, "Chat", art, andere, iso(aktiv), "local-linkedin_ba_x", "LinkedIn")
    c["participants"]["items"][0] = ICH
    return c


ALT = [nachricht("b1", IDA, "2026-06-09T10:00:00.412Z", "Passt dir der Dachstuhl am Freitag?"),
       nachricht("b2", ICH, "2026-06-10T10:00:00.900Z", "Freitag passt gut.")]


@pytest.fixture
def server(monkeypatch):
    e = tl.Ersatz()
    monkeypatch.setattr(abruf_linkedin, "ADRESSE", e.adresse)
    yield e
    e.stoppen()


@pytest.fixture
def beeper(monkeypatch):
    e = tb.Ersatz()
    e.chats = [chat("!b-ida:x", [IDA])]
    e.nachrichten = {"!b-ida:x": [*ALT, nachricht("b3", IDA, NEU, "Neu über Beeper")]}
    monkeypatch.setattr(abruf_beeper, "ADRESSE", e.adresse)
    yield e
    e.stoppen()


@pytest.fixture
async def konto(server, speicher):
    nummer = abruf_linkedin.konto_einrichten(speicher)
    assert await tl.lauf(abruf_linkedin, speicher, nummer) == ""
    return nummer


async def schnell(speicher, konto, **mehr):
    return await beeper_linkedin.abrufen(speicher, konto, tb.ZUGANG, **{"jetzt": JETZT, **mehr})


def bild(speicher):
    """Alles, was doppelt sein könnte."""
    return {t: speicher.db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("konten", "unterhaltungen", "nachrichten", "personen", "kennungen", "beteiligte")}


async def test_neue_nachricht_steht_in_der_vorhandenen_unterhaltung(beeper, speicher, konto):
    vorher = bild(speicher)
    assert await schnell(speicher, konto) == {"neu": 1, "zugeordnet": 1, "offen": 0}
    assert bild(speicher) == {**vorher, "nachrichten": vorher["nachrichten"] + 1}
    kopf, nachrichten = tl.faeden(speicher)[tl.IDA_1["CONTENT"]]
    assert nachrichten[-1]["text"] == "Neu über Beeper" and nachrichten[-1]["richtung"] == "eingehend"
    assert nachrichten[-1]["zeit"].startswith("2026-06-10T11:30:05")


async def test_der_amtliche_weg_erkennt_sie_wieder(server, beeper, speicher, konto):
    await schnell(speicher, konto)
    vorher = bild(speicher)
    server.ereignisse = [tl.ereignis("f-ida", tl.IDA_URN, NEU, "Neu über Beeper")]
    assert await tl.lauf(abruf_linkedin, speicher, konto) == "" and bild(speicher) == vorher
    server.bestand["INBOX"].append([tl.nachricht("f-ida", tl.IDA, [tl.ROBIN], NEU, "Neu über Beeper")])
    assert await tl.lauf(abruf_linkedin, speicher, konto) == "" and bild(speicher) == vorher


async def test_war_der_amtliche_weg_schneller_kommt_nichts_dazu(server, beeper, speicher, konto):
    server.bestand["INBOX"].append([tl.nachricht("f-ida", tl.IDA, [tl.ROBIN], NEU, "Neu über Beeper")])
    await tl.lauf(abruf_linkedin, speicher, konto)
    vorher = bild(speicher)
    assert (await schnell(speicher, konto))["neu"] == 0 and bild(speicher) == vorher


async def test_zweiter_durchgang_aendert_nichts_und_eigene_sind_ausgehend(beeper, speicher, konto):
    beeper.nachrichten["!b-ida:x"].append(nachricht("b4", ICH, NEU + timedelta(minutes=1), "Meine Antwort"))
    assert (await schnell(speicher, konto))["neu"] == 2
    vorher = bild(speicher)
    assert (await schnell(speicher, konto))["neu"] == 0 and bild(speicher) == vorher
    assert tl.faeden(speicher)[tl.IDA_1["CONTENT"]][1][-1]["richtung"] == "ausgehend"


async def test_ohne_gemeinsame_nachricht_wird_nichts_angelegt(beeper, speicher, konto):
    beeper.nachrichten["!b-ida:x"] = [nachricht("b3", IDA, NEU, "Neu über Beeper")]
    vorher = bild(speicher)
    assert await schnell(speicher, konto) == {"neu": 0, "zugeordnet": 0, "offen": 1} and bild(speicher) == vorher


async def test_zwei_moegliche_unterhaltungen_werden_nicht_geraten(server, beeper, speicher, konto):
    gruss = ("2026-06-10 10:30:00 UTC", "Frohes Schaffen!")
    server.bestand["INBOX"].append([tl.nachricht("f-ida", tl.ROBIN, [tl.IDA], *gruss), tl.nachricht("f-jonas", tl.ROBIN, [tl.JONAS], *gruss)])
    await tl.lauf(abruf_linkedin, speicher, konto)
    beeper.nachrichten["!b-ida:x"] = [nachricht("b2", ICH, "2026-06-10T10:30:00.1Z", gruss[1]), nachricht("b3", IDA, NEU, "Neu über Beeper")]
    vorher = bild(speicher)
    assert (await schnell(speicher, konto))["neu"] == 0 and bild(speicher) == vorher


@pytest.mark.parametrize("anders", [{"text": "Freitag passt gut!"}, {"timestamp": "2026-06-10T10:00:02.000Z"}])
async def test_weichen_beide_wege_voneinander_ab_wartet_die_unterhaltung(beeper, speicher, konto, anders):
    beeper.nachrichten["!b-ida:x"][1] = {**ALT[1], **anders}  # dieselbe eigene Nachricht, aber nicht gleich geliefert
    vorher = bild(speicher)
    assert (await schnell(speicher, konto))["neu"] == 0 and bild(speicher) == vorher


async def test_fehlt_mittendrin_eine_nachricht_im_bestand_wartet_die_unterhaltung(beeper, speicher, konto):
    beeper.nachrichten["!b-ida:x"].append(nachricht("b0", IDA, "2026-06-09T12:00:00Z", "Fehlt im Bestand"))
    assert (await schnell(speicher, konto))["neu"] == 0


@pytest.mark.parametrize("mehr", [{"attachments": [{"type": "img", "fileName": "a.jpg"}]}, {"text": "<strong>fett</strong>"}, {"type": "REACTION"},
                                  {"isDeleted": True}, {"editedTimestamp": "2026-06-10T11:31:00Z"}, {"type": "NOTICE"}])
async def test_was_nicht_sicher_gleich_ankommt_bleibt_dem_amtlichen_weg(beeper, speicher, konto, mehr):
    beeper.nachrichten["!b-ida:x"][2] |= mehr
    vorher = bild(speicher)
    assert (await schnell(speicher, konto))["neu"] == 0 and bild(speicher) == vorher


async def test_gruppen_und_andere_netze_bleiben_aussen_vor(beeper, speicher, konto):
    beeper.chats = [chat("!b-ida:x", [IDA, JONAS], art="group"), tb.chat("!wa:x", "Ida Sommer", "single", [tb.IDA], iso(NEU))]
    vorher = bild(speicher)
    assert await schnell(speicher, konto) == {"neu": 0, "zugeordnet": 0, "offen": 0} and bild(speicher) == vorher
    assert not beeper.gelesen("/messages")


async def test_person_vergessen_bleibt_vergessen(beeper, speicher, konto):
    person = speicher.db.execute("SELECT person_id FROM kennungen WHERE art = 'linkedin' AND wert = 'ida-sommer'").fetchone()[0]
    speicher.person_vergessen(person)
    vorher = bild(speicher)
    await schnell(speicher, konto)
    nachher = bild(speicher)
    assert (nachher["personen"], nachher["kennungen"], nachher["unterhaltungen"]) == (vorher["personen"], vorher["kennungen"], vorher["unterhaltungen"])


async def test_es_wird_nur_gelesen(beeper, speicher, konto):
    await schnell(speicher, konto)
    assert beeper.aufrufe and {a["methode"] for a in beeper.aufrufe} == {"GET"}


async def test_stoerung_laesst_das_linkedin_konto_in_ruhe_und_steht_einmal_im_protokoll(beeper, speicher, konto, caplog, monkeypatch):
    beeper.immer = (500, "{}")
    schritte = []

    async def schlafen(sekunden):
        schritte.append(sekunden)
        if len(schritte) == 3:
            beeper.immer = None
        if len(schritte) == 4:
            raise asyncio.CancelledError
    monkeypatch.setattr(beeper_linkedin.asyncio, "sleep", schlafen)
    zustand = speicher.konto(konto)
    with caplog.at_level(logging.WARNING), pytest.raises(asyncio.CancelledError):
        await beeper_linkedin.schleife(speicher, konto, tb.ZUGANG, takt=300)
    assert speicher.konto(konto) == zustand and schritte == [600, 900, 900, 300]
    text = tl.protokoll(caplog)
    assert text.count("gestört") == 1 and text.count("läuft wieder") == 1
    assert "Ida" not in text and "Neu über" not in text and tb.ZUGANG not in text


def test_einstellungen_linkedin_nur_ausdruecklich_und_nur_mit_dem_amtlichen_weg():
    assert "linkedin" not in einstellungen_modul.laden({}).beeper_netze
    e = einstellungen_modul.laden({"INBOX_BEEPER_NETZE": "signal,linkedin", "INBOX_LINKEDIN_TOKEN": "t"})
    assert e.beeper_netze == ("signal", "linkedin")
    with pytest.raises(Fehler, match="^beeper_einstellung$"):
        einstellungen_modul.laden({"INBOX_BEEPER_NETZE": "signal,linkedin"})


@pytest.mark.parametrize("netze, erwartet", [(("signal",), 0), (("signal", "linkedin"), 1)])
async def test_der_dienst_startet_ihn_nur_mit_einstellung_und_ohne_zweites_konto(server, beeper, aiohttp_client, tmp_path, monkeypatch, netze, erwartet):
    gestartet = []

    async def merken(speicher, konto_id, token, takt):
        gestartet.append((konto_id, token))
    monkeypatch.setattr(beeper_linkedin, "schleife", merken)
    app = tl.app_bauen(tl.Einstellungen(daten=str(tmp_path / "i.db"), schluessel=tl.SCHLUESSEL, linkedin_token=tl.TOKEN,
                                        beeper_token=tb.ZUGANG, beeper_netze=netze))
    await aiohttp_client(app)
    await tl.warten_bis(lambda: len(gestartet) == erwartet)
    assert [k["kanal"] for k in app[tl.SPEICHER].konten()].count("linkedin") == 1
