"""LinkedIn über Beeper als Beschleuniger des vorhandenen LinkedIn-Kontos (#8): inbox/beeper_linkedin.py.

Beide Wege laufen gegen ihre Ersatz-Server aus den Tests der Abrufe. Geprüft wird vor allem: Nachricht, Unterhaltung und
Person gibt es nie doppelt, gleich welcher Weg zuerst kommt. Alle Namen und Inhalte sind erfunden."""
import asyncio
import logging
import random
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote

import pytest

import test_abruf_beeper as tb
import test_abruf_linkedin as tl
from inbox import abruf_beeper, abruf_linkedin, abruf_mail, beeper_linkedin, einstellungen as einstellungen_modul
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


# ---- Befunde der Gegenprüfung: gleicher Gruß, leicht andere Lieferung, Filter ------------------------------------------

async def amtlich(server, speicher, konto, *zeilen):
    server.bestand["INBOX"].append([tl.nachricht("f-ida", *z) for z in zeilen])
    assert await tl.lauf(abruf_linkedin, speicher, konto) == ""


def texte_ida(speicher):
    return [n["text"] for n in tl.faeden(speicher)[tl.IDA_1["CONTENT"]][1]]


async def test_gleicher_gruss_an_jemand_noch_unbekannten_landet_nicht_bei_ida(beeper, speicher, konto):
    """Derselbe Text in derselben Sekunde an zwei Leute; nur Idas Unterhaltung ist schon gespeichert."""
    beeper.chats = [chat("!b-jonas:x", [JONAS])]
    beeper.nachrichten = {"!b-jonas:x": [ALT[1], nachricht("j1", JONAS, NEU, "Nur für dich")]}
    vorher = bild(speicher)
    assert await schnell(speicher, konto) == {"neu": 0, "zugeordnet": 0, "offen": 1} and bild(speicher) == vorher


async def test_ohne_vergleichbaren_namen_wird_nichts_zugeordnet(beeper, speicher, konto):
    beeper.chats = [chat("!b-ida:x", [tb.person("@li_ida:x", "")])]
    assert (await schnell(speicher, konto))["neu"] == 0


@pytest.mark.parametrize("sekunden, text", [(1, "Neu über Beeper"), (-4, "Neu über Beeper"), (0, "Neu über Beeper \n"), (0, "Neu, inzwischen bearbeitet")])
async def test_liefert_der_amtliche_weg_sie_leicht_anders_bleibt_es_eine(server, beeper, speicher, konto, sekunden, text):
    await schnell(speicher, konto)
    vorher = bild(speicher)
    for _ in range(2):  # auch ein weiterer Durchgang beider Wege legt nichts an
        await amtlich(server, speicher, konto, (tl.IDA, [tl.ROBIN], NEU + timedelta(seconds=sekunden), text))
        assert (await schnell(speicher, konto))["neu"] == 0
        assert bild(speicher) == vorher and texte_ida(speicher)[-1] == text


async def test_uebernommene_eigene_nachricht_traegt_danach_mein_profil(server, beeper, speicher, konto):
    beeper.nachrichten["!b-ida:x"][2] = nachricht("b3", ICH, NEU, "Meine Antwort")
    await schnell(speicher, konto)
    vorher = bild(speicher)
    await amtlich(server, speicher, konto, (tl.ROBIN, [tl.IDA], NEU + timedelta(seconds=1), "Meine Antwort"))
    assert bild(speicher) == vorher
    z = speicher.db.execute("SELECT n.original, n.quelle_kennung, k.wert FROM nachrichten n LEFT JOIN kennungen k ON k.id = n.absender_id WHERE n.text = 'Meine Antwort'").fetchall()
    assert [(r["wert"], r["original"] == r["quelle_kennung"]) for r in z] == [("robin-beispiel", True)]


async def test_zwei_kurz_hintereinander_bleiben_zwei(server, beeper, speicher, konto):
    beeper.nachrichten["!b-ida:x"].append(nachricht("b4", IDA, NEU + timedelta(seconds=2), "Und noch etwas"))
    assert (await schnell(speicher, konto))["neu"] == 2
    vorher = bild(speicher)
    await amtlich(server, speicher, konto, (tl.IDA, [tl.ROBIN], NEU + timedelta(seconds=2), "Und noch etwas"))
    assert bild(speicher) == vorher and texte_ida(speicher)[-2:] == ["Neu über Beeper", "Und noch etwas"]
    await amtlich(server, speicher, konto, (tl.IDA, [tl.ROBIN], NEU + timedelta(seconds=1), "Neu über Beeper"))
    assert bild(speicher) == vorher and texte_ida(speicher)[-2:] == ["Neu über Beeper", "Und noch etwas"]


@pytest.mark.parametrize("wer, sekunden", [((tl.ROBIN, [tl.IDA]), 1), ((tl.IDA, [tl.ROBIN]), 6)])
async def test_andere_richtung_oder_spaeter_ist_eine_eigene_nachricht(server, beeper, speicher, konto, wer, sekunden):
    await schnell(speicher, konto)
    vorher = bild(speicher)["nachrichten"]
    await amtlich(server, speicher, konto, (*wer, NEU + timedelta(seconds=sekunden), "Etwas anderes"))
    assert bild(speicher)["nachrichten"] == vorher + 1 and "Neu über Beeper" in texte_ida(speicher)


async def test_nur_amtlich_bestaetigte_nachrichten_belegen_die_zuordnung(server, beeper, speicher, konto):
    await schnell(speicher, konto)
    beeper.nachrichten["!b-ida:x"] = [nachricht("b3", IDA, NEU, "Neu über Beeper"), nachricht("b4", IDA, NEU + timedelta(minutes=1), "Folgt")]
    assert (await schnell(speicher, konto))["neu"] == 0
    await amtlich(server, speicher, konto, (tl.IDA, [tl.ROBIN], NEU, "Neu über Beeper"))
    assert (await schnell(speicher, konto))["neu"] == 1


async def test_abweichung_in_der_sekunde_des_letzten_treffers_wartet(server, beeper, speicher, konto):
    """Amtlich liegt neben dem letzten Treffer schon eine zweite aus derselben Sekunde, mit anderem Leerraum."""
    zeit = datetime(2026, 6, 10, 10, tzinfo=timezone.utc)
    await amtlich(server, speicher, konto, (tl.ROBIN, [tl.IDA], zeit, "Bis dann! "))
    beeper.nachrichten["!b-ida:x"] = [*ALT, nachricht("b3", ICH, zeit + timedelta(seconds=1), "Bis dann!")]
    vorher = bild(speicher)
    assert (await schnell(speicher, konto))["neu"] == 0 and bild(speicher) == vorher


async def test_aelteres_vor_dem_ersten_treffer_bleibt_dem_amtlichen_weg(beeper, speicher, konto):
    beeper.nachrichten["!b-ida:x"] = [nachricht("b0", IDA, "2026-06-09T08:00:00Z", "Früher"), *ALT]
    assert await schnell(speicher, konto) == {"neu": 0, "zugeordnet": 1, "offen": 0}


async def test_mehrere_gegenueber_gruppe_und_eigene_kennung(beeper, speicher, konto):
    """Nur eine direkte Unterhaltung mit genau einem fremden Gegenüber zählt; die eigene Kennung ist keines."""
    db = speicher.db
    faden = db.execute("SELECT id FROM unterhaltungen WHERE quelle_kennung = 'f-ida'").fetchone()[0]
    speicher.eigene_kennung_anlegen({"art": "linkedin", "wert": "robin-beispiel"})
    eigen = db.execute("SELECT id FROM kennungen WHERE wert = 'robin-beispiel'").fetchone()[0]
    jonas = db.execute("SELECT id FROM kennungen WHERE wert = 'jonas-albrecht'").fetchone()[0]
    zeiten = [datetime(2026, 6, 10, 10, tzinfo=timezone.utc)]
    db.execute("INSERT OR IGNORE INTO beteiligte (unterhaltung_id, kennung_id) VALUES (?, ?)", (faden, eigen))
    assert [g["wert"] for g in speicher.direkte_nachrichten_um(konto, zeiten)[0]["gegenueber"]] == ["ida-sommer"]
    db.execute("INSERT INTO beteiligte (unterhaltung_id, kennung_id) VALUES (?, ?)", (faden, jonas))
    assert await schnell(speicher, konto) == {"neu": 0, "zugeordnet": 0, "offen": 1}
    db.execute("DELETE FROM beteiligte WHERE unterhaltung_id = ? AND kennung_id = ?", (faden, jonas))
    db.execute("UPDATE unterhaltungen SET art = 'gruppe' WHERE id = ?", (faden,))
    assert speicher.direkte_nachrichten_um(konto, zeiten) == []


async def test_lehnt_der_speicher_ab_laufen_die_anderen_chats_weiter(beeper, speicher, konto, monkeypatch):
    def nein(*a):
        raise Fehler("eingabe")
    monkeypatch.setattr(speicher, "abschnitt_aufnehmen", nein)
    assert await schnell(speicher, konto) == {"neu": 0, "zugeordnet": 1, "offen": 1}


def gestoert_bei(beeper, chat_kennung, code):
    """Der Ersatz-Server antwortet beim Lesen dieses einen Chats mit `code`."""
    normal = beeper.antwort
    beeper.antwort = lambda methode, pfad, *rest: (code, "{}") if unquote(pfad).startswith(f"/v1/chats/{chat_kennung}/") else normal(methode, pfad, *rest)


async def test_ein_unlesbarer_chat_haelt_die_anderen_nicht_auf(beeper, speicher, konto):
    beeper.chats.insert(0, chat("!b-kaputt:x", [JONAS], NEU + timedelta(minutes=5)))
    gestoert_bei(beeper, "!b-kaputt:x", 500)
    assert await schnell(speicher, konto) == {"neu": 1, "zugeordnet": 1, "offen": 1}


@pytest.mark.parametrize("code, grund", [(401, "schluessel"), (429, "pause")])
async def test_zugang_oder_bremse_beendet_den_durchgang(beeper, speicher, konto, code, grund):
    beeper.chats.insert(0, chat("!b-kaputt:x", [JONAS], NEU + timedelta(minutes=5)))
    gestoert_bei(beeper, "!b-kaputt:x", code)
    with pytest.raises(abruf_mail.Gestoert) as f:
        await schnell(speicher, konto)
    assert f.value.grund == grund and not beeper.gelesen("!b-ida:x")


async def test_ist_kein_chat_lesbar_gilt_der_weg_als_gestoert(beeper, speicher, konto):
    gestoert_bei(beeper, "!b-ida:x", 500)
    with pytest.raises(abruf_mail.Gestoert):
        await schnell(speicher, konto)


async def test_ein_angehaltenes_konto_wird_nicht_gelesen(beeper, speicher, konto, monkeypatch):
    async def ende(sekunden):
        raise asyncio.CancelledError
    monkeypatch.setattr(beeper_linkedin.asyncio, "sleep", ende)
    speicher.konto_zustand_setzen(konto, "angehalten")
    with pytest.raises(asyncio.CancelledError):
        await beeper_linkedin.schleife(speicher, konto, tb.ZUGANG, takt=300)
    assert beeper.aufrufe == []


async def test_der_allgemeine_beeper_abruf_laeuft_nie_auf_dem_linkedin_konto(server, beeper, aiohttp_client, tmp_path, monkeypatch):
    gestartet = []

    async def merken(speicher, konto_id, zugang, **mehr):
        gestartet.append((speicher.konto(konto_id)["kanal"], type(zugang)))
    monkeypatch.setattr(abruf_mail, "schleife", merken)
    app = tl.app_bauen(tl.Einstellungen(daten=str(tmp_path / "i.db"), schluessel=tl.SCHLUESSEL, linkedin_token=tl.TOKEN,
                                        beeper_token=tb.ZUGANG, beeper_netze=("signal", "linkedin")))
    await aiohttp_client(app)
    await tl.warten_bis(lambda: len(gestartet) >= 2)
    await asyncio.sleep(0.1)
    assert sorted((k, z.__module__) for k, z in gestartet) == [("linkedin", "inbox.abruf_linkedin"), ("signal", "inbox.abruf_beeper")]


@pytest.mark.parametrize("chat_namen, gespeichert, gleich", [
    (["Ida Sommer"], ["Sommer, Ida"], True), (["Ida Sommer"], ["Jonas Albrecht"], False), (["Ida"], ["Ida"], False), ([""], [""], False),
    ([], [], False), (["Ida Sommer", "Jonas Albrecht"], ["Ida Sommer", "Jonas Albrecht"], False)])
def test_gleiche_person_heisst_ein_gegenueber_mit_vollem_gleichem_namen(chat_namen, gespeichert, gleich):
    teilnehmer = [tb.person(f"@li_{i}:x", name) for i, name in enumerate(chat_namen)]
    assert beeper_linkedin._selbe_person(chat("!b:x", teilnehmer), [{"art": "linkedin", "wert": "x", "name": n} for n in gespeichert]) is gleich


async def test_kurz_nach_einer_schon_bekannten_kommt_die_naechste_sofort(beeper, speicher, konto):
    beeper.nachrichten["!b-ida:x"] = [*ALT, nachricht("b3", ICH, "2026-06-10T10:00:02Z", "Ich bringe Kaffee mit.")]
    assert (await schnell(speicher, konto))["neu"] == 1


# ---- Zweite Gegenprüfung: mehrere kurz hintereinander, leicht versetzt geliefert ------------------------------------------

def um(sekunden):
    return NEU + timedelta(seconds=sekunden)


async def ueber_beeper(beeper, speicher, konto, *folge):
    beeper.nachrichten["!b-ida:x"] = [*ALT, *(nachricht(f"n{i}", IDA, um(s), text) for i, (s, text) in enumerate(folge))]
    assert (await schnell(speicher, konto))["neu"] == len(folge)


def neueste(speicher):
    return [z["text"] for z in speicher.db.execute("SELECT text FROM nachrichten WHERE zeit > '2026-06-10T11' ORDER BY zeit, id")]


@pytest.mark.parametrize("folge, durchgaenge", [
    ([(5, "A"), (8, "B")], [[(2, "A"), (5, "B")]]),
    ([(0, "A"), (4, "B")], [[(5, "B")], [(-2, "A")]]),
    ([(5, "A"), (6, "B")], [[(4, "A"), (5, "B")]]),
    ([(0, "A"), (3, "B")], [[(3, "B ")]]),
    ([(0, "A"), (3, "B")], [[(4, "B")], [(1, "A")]]),
    ([(0, "Ja"), (3, "Ja")], [[(3, "Ja"), (6, "Ja")]]),
    ([(0, "Ja"), (3, "Ja")], [[(3, "Ja")], [(0, "Ja")]]),
    ([(i, f"T{i}") for i in range(7)], [[(i - 1, f"T{i}") for i in range(7)]])])
@pytest.mark.parametrize("weg", ["bestand", "ereignisse"])
async def test_kurz_hintereinander_und_versetzt_bleibt_jede_einmal_und_in_folge(server, beeper, speicher, konto, folge, durchgaenge, weg):
    await ueber_beeper(beeper, speicher, konto, *folge)
    for nr, zeilen in enumerate([*durchgaenge, []]):
        if weg == "ereignisse":
            server.ereignisse += [tl.ereignis("f-ida", tl.IDA_URN, um(s), text, nr=100 + 10 * nr + i) for i, (s, text) in enumerate(zeilen)]
        await amtlich(server, speicher, konto, *([(tl.IDA, [tl.ROBIN], um(s), text) for s, text in zeilen] if weg == "bestand" else []))
        assert [t.strip() for t in neueste(speicher)] == [text for _, text in folge]


async def test_die_grenze_eines_abschnitts_aendert_nichts(server, beeper, speicher, konto):
    await ueber_beeper(beeper, speicher, konto, (0, "A"), (3, "B"))
    alte = [(tl.IDA, [tl.ROBIN], NEU - timedelta(days=9, minutes=i), f"alt{i}") for i in range(abruf_mail.ABSCHNITT)]
    for stelle in range(abruf_mail.ABSCHNITT):  # irgendwo liegt die Grenze zwischen den beiden
        server.bestand["INBOX"] = server.bestand["INBOX"][:1]
        await amtlich(server, speicher, konto, *alte[:stelle], (tl.IDA, [tl.ROBIN], um(4), "B"), (tl.IDA, [tl.ROBIN], um(1), "A"))
        assert neueste(speicher) == ["A", "B"]


def _roh(faden, zeit, text, vor=""):
    ida = {"art": "linkedin", "wert": "ida-sommer", "name": "Ida Sommer"}
    kennung = abruf_linkedin._kennung(faden, "gegenueber", zeit, text)
    return {"kennung": kennung, "original": vor + kennung, "zeit": zeit, "text": text, "richtung": "eingehend", "von": ida,
            "unterhaltung": {"kennung": faden, "titel": "", "art": "direkt", "beteiligte": [ida]}}


@pytest.mark.parametrize("gleiche_texte", [False, True])
@pytest.mark.parametrize("versatz", range(-3, 4))
def test_zufaellige_folgen_bleiben_vollstaendig_einmal_und_in_folge(speicher, versatz, gleiche_texte):
    zufall, konto = random.Random(versatz), speicher.konto_anlegen({"kanal": "linkedin", "kurzname": "li", "bezeichnung": "LinkedIn"})["id"]
    for lauf in range(40):
        faden, beginn, zeiten = f"f{lauf}", NEU.replace(microsecond=0) + timedelta(hours=lauf), [0]
        for _ in range(zufall.randint(1, 5)):
            zeiten.append(zeiten[-1] + zufall.randint(1, 6))
        texte = ["Ja" if gleiche_texte and zufall.random() < 0.6 else f"T{i}" for i in range(len(zeiten))]
        speicher.abschnitt_aufnehmen(konto, [_roh(faden, beginn + timedelta(seconds=s), t, "beeper:") for s, t in zip(zeiten, texte)])
        amtliche = [_roh(faden, beginn + timedelta(seconds=s + versatz), t) for s, t in zip(zeiten, texte)]
        # Gleiche Texte, versetzt und auf zwei Durchgänge verteilt, sind nicht zu unterscheiden (Restrisiko in docs/kanaele.md).
        teil = amtliche if gleiche_texte else zufall.sample(amtliche, zufall.randint(1, len(amtliche)))
        zufall.shuffle(amtliche)
        for durchgang in (teil, amtliche, amtliche):  # erst kommt nur ein Teil an, in beliebiger Reihenfolge
            speicher.vorlaeufige_uebernehmen(konto, durchgang, abruf_linkedin.NAEHE)
            speicher.abschnitt_aufnehmen(konto, durchgang)
            da = speicher.db.execute("SELECT n.text, n.original FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id"
                                     " WHERE u.quelle_kennung = ? ORDER BY n.zeit, n.id", (faden,)).fetchall()
            assert [z["text"] for z in da] == texte
        assert not [z for z in da if z["original"].startswith("beeper:")]


async def test_beeper_speichert_nicht_waehrend_der_amtliche_weg_speichert(beeper, speicher, konto):
    vorher = bild(speicher)
    async with speicher.linkedin_sperre:
        lauf = asyncio.create_task(schnell(speicher, konto))
        await tl.warten_bis(lambda: beeper.gelesen("/messages"))
        await asyncio.sleep(0.1)
        assert bild(speicher) == vorher and not lauf.done()
    assert (await lauf)["neu"] == 1


async def test_der_amtliche_weg_haelt_die_sperre_beim_speichern(server, speicher, konto, monkeypatch):
    gesperrt, echt = [], abruf_mail._speichern
    monkeypatch.setattr(abruf_mail, "_speichern", lambda *a: (gesperrt.append(speicher.linkedin_sperre.locked()), echt(*a))[1])
    await amtlich(server, speicher, konto, (tl.IDA, [tl.ROBIN], NEU, "Neu"))
    assert gesperrt and all(gesperrt) and not speicher.linkedin_sperre.locked()
