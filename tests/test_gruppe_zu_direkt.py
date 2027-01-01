"""Private Chats, die als Gruppe gespeichert sind, werden direkte Chats (#774): Ein Chat aus mir und einer Person mit zwei Kennungen
(„Mia & Mia“) wurde vor #404 als Gruppe angelegt, ausgewählt und gefüllt. Alle Daten sind erfunden."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from inbox import abruf_beeper
from test_abruf_beeper import (ICH, IDA, JETZT, JONAS, KONTO_SIG, chat, konten, lauf, nachricht, person, server,  # noqa: F401
                               texte_im_speicher)

MIA1, MIA2 = person("@mia1:beeper.local", "Mia Sommer", "+4915100000011"), person("@mia2:beeper.local", "Mia Sommer", "+4915100000012")
MIA = "!mia:beeper.local"
JETZT_S = "2026-06-10T12:00:00Z"


def _gruppe(speicher, konto, mitschreibende=(MIA1,), kennung=MIA, titel="Mia & Mia", wahl=True, mitglieder=None):
    """Legt den Bestand an, wie er vor #404 entstand: gemeldet, ausgewählt, gefüllt (die Nachrichten der Quelle, abwechselnd mit mir)."""
    daten = {"kennung": kennung, "titel": titel}
    if mitglieder is not None:
        daten["mitglieder"] = abruf_beeper._gegenueber({"participants": {"items": mitglieder}}, "signal")
    u = speicher.gruppe_melden(konto, daten)["id"]
    speicher.gruppe_waehlen(u, True)
    for i, p in enumerate(mitschreibende):
        for j, von in enumerate((p, ICH)):
            speicher.rohnachricht_aufnehmen(konto, {
                "kennung": f"{kennung}-{i}{j}", "unterhaltung": {"kennung": kennung, "titel": titel, "art": "gruppe"},
                "zeit": f"2026-06-0{i + 1}T0{8 + j}:00:00Z", "text": f"Nachricht {i}{j}?", "richtung": "ausgehend" if von is ICH else "eingehend",
                "von": None if von is ICH else abruf_beeper._kennung(p, "signal")})
    if not wahl:
        speicher.gruppe_waehlen(u, False)
    return u


def _quelle(server, andere=(MIA1, MIA2), kennung=MIA, titel="Mia & Mia", nachrichten=()):
    server.chats.append(chat(kennung, titel, "group", list(andere), "2026-06-02T09:00:00Z", KONTO_SIG, "Signal"))
    server.nachrichten[kennung] = list(nachrichten)


def _art(speicher, u):
    return speicher.db.execute("SELECT art FROM unterhaltungen WHERE id = ?", (u,)).fetchone()[0]


def _anzahl(speicher, u):
    return (speicher.unterhaltung(u)["anzahl"], speicher.db.execute("SELECT COUNT(*) FROM nachrichten WHERE unterhaltung_id = ?", (u,)).fetchone()[0])


async def test_gefuellte_gruppe_wird_ohne_neue_nachricht_zum_direkten_chat_der_person(server, speicher, konten):  # noqa: F811
    u = _gruppe(speicher, konten["signal"])
    mail = speicher.konto_anlegen({"kanal": "mail", "kurzname": "post", "bezeichnung": "Post"})["id"]
    m = speicher.rohnachricht_aufnehmen(mail, {"kennung": "<m1@example.org>", "unterhaltung": {"kennung": "faden", "titel": "Gruß"}, "text": "Hallo",
                                               "zeit": "2026-05-01T08:00:00Z", "richtung": "eingehend",
                                               "von": {"art": "mail", "wert": "mia@example.org", "name": "Mia Sommer"}})["unterhaltung"]
    mia = speicher.unterhaltung(u)["gegenueber"]["person"]["id"]
    speicher.kennung_zuordnen(mia, {"art": "mail", "wert": "mia@example.org"})
    assert len(speicher.personenverlauf(m)["unterhaltungen"]) == 1
    _quelle(server)
    assert await lauf(speicher, konten, "signal") == ""
    kopf = speicher.unterhaltung(u)
    assert (kopf["art"], kopf["titel"], kopf["persoenlich"], kopf["gegenueber"]["person"]["id"]) == ("direkt", "Mia Sommer", "direkt", mia)
    assert _anzahl(speicher, u) == (2, 2) and speicher.gruppen() == []
    verlauf = speicher.personenverlauf(u)
    assert verlauf["person"]["id"] == mia and {v["id"] for v in verlauf["unterhaltungen"]} == {u, m}
    stand = speicher.stand()
    assert not speicher.chat_direkt_melden(konten["signal"], {"kennung": MIA, "titel": "x", "beteiligte": []}) and speicher.stand() == stand
    assert await lauf(speicher, konten, "signal", jetzt=JETZT.replace(hour=13)) == ""
    assert speicher.db.execute("SELECT COUNT(*) FROM verlauf WHERE art = 'direkt_geworden'").fetchone()[0] == 1


async def test_neue_nachricht_kommt_dazu_und_nichts_doppelt(server, speicher, konten):  # noqa: F811
    u = _gruppe(speicher, konten["signal"])
    _quelle(server, nachrichten=[nachricht(MIA + "-00", MIA1, "2026-06-01T08:00:00Z", "Nachricht 00?"),
                                 nachricht("neu", MIA2, "2026-06-02T09:00:00Z", "Von der zweiten Nummer")])
    assert await lauf(speicher, konten, "signal") == ""
    assert _art(speicher, u) == "direkt" and _anzahl(speicher, u) == (3, 3)
    assert "Von der zweiten Nummer" in texte_im_speicher(speicher, "signal")


def test_auch_eine_einzelne_rohnachricht_stellt_um(speicher, konten):  # noqa: F811
    u = _gruppe(speicher, konten["signal"])
    antwort = speicher.rohnachricht_aufnehmen(konten["signal"], {
        "kennung": "neu", "zeit": "2026-06-03T08:00:00Z", "text": "Hallo", "richtung": "eingehend", "von": abruf_beeper._kennung(MIA1, "signal"),
        "unterhaltung": {"kennung": MIA, "titel": "Mia Sommer", "art": "direkt", "beteiligte": [abruf_beeper._kennung(MIA1, "signal")]}})
    assert antwort["unterhaltung"] == u and _art(speicher, u) == "direkt" and _anzahl(speicher, u) == (3, 3)


@pytest.mark.parametrize("fall", ["jonas_schrieb_mit", "jonas_war_mitglied", "zwei_bestaetigte_mias", "abgewaehlt", "weiter_gruppe"])
async def test_echte_und_abgewaehlte_gruppen_bleiben(server, speicher, konten, fall):  # noqa: F811
    andere = (MIA1,)
    if fall == "jonas_schrieb_mit":
        u = _gruppe(speicher, konten["signal"], (MIA1, JONAS))
    elif fall == "jonas_war_mitglied":
        u = _gruppe(speicher, konten["signal"], mitglieder=[MIA1, JONAS])
    elif fall == "zwei_bestaetigte_mias":
        u, andere = _gruppe(speicher, konten["signal"], (MIA1, MIA2)), (MIA1, MIA2)
        speicher.db.execute("UPDATE kennungen SET stand = 'bestaetigt' WHERE person_id IS NOT NULL")
    elif fall == "abgewaehlt":
        u, andere = _gruppe(speicher, konten["signal"], wahl=False), (MIA1, MIA2)
    else:
        u, andere = _gruppe(speicher, konten["signal"], (MIA1, IDA)), (MIA1, IDA)
    vorher = json.dumps(speicher.gruppen()[0]["ausgewaehlt"])
    _quelle(server, andere)
    assert await lauf(speicher, konten, "signal") == ""
    assert _art(speicher, u) == "gruppe" and json.dumps(speicher.gruppen()[0]["ausgewaehlt"]) == vorher


@pytest.mark.parametrize("fall", ["wanderplan_zu_zweit", "kochclub_nach_austritt", "zwei_gleichen_namens",
                                  "zwei_gleichen_namens_einer_schrieb"])
async def test_gruppe_mit_eigenem_namen_bleibt(server, speicher, konten, fall):  # noqa: F811
    """Nur eine Person ist noch da oder zwei heißen gleich: Das allein macht aus einer Gruppe keinen privaten Chat."""
    if fall == "zwei_gleichen_namens_einer_schrieb":  # die zweite Nummer hat noch keine Person
        andere, titel = (MIA1, MIA2), "Doppelkopf"
        u = _gruppe(speicher, konten["signal"], titel=titel, mitglieder=andere)
    elif fall == "zwei_gleichen_namens":
        andere, titel = (MIA1, MIA2), "Doppelkopf"
        u = _gruppe(speicher, konten["signal"], andere, titel=titel, mitglieder=andere)
        assert len({z[0] for z in speicher.db.execute("SELECT person_id FROM kennungen WHERE person_id IS NOT NULL")}) == 2
    else:
        andere, titel = (MIA1,), "Wanderplan" if fall == "wanderplan_zu_zweit" else "Kochclub"
        u = _gruppe(speicher, konten["signal"], titel=titel, mitglieder=andere if fall == "wanderplan_zu_zweit" else None)
    _quelle(server, andere, titel=titel)
    assert await lauf(speicher, konten, "signal") == ""
    assert _art(speicher, u) == "gruppe" and speicher.unterhaltung(u)["titel"] == titel


async def test_tritt_jemand_bei_wird_er_wieder_gruppe_und_nichts_fehlt(server, speicher, konten):  # noqa: F811
    u = _gruppe(speicher, konten["signal"])
    _quelle(server)
    assert await lauf(speicher, konten, "signal") == "" and _art(speicher, u) == "direkt"
    server.chats.clear()
    _quelle(server, (MIA1, MIA2, JONAS), nachrichten=[nachricht("neu", JONAS, "2026-06-10T11:00:00Z", "Bin jetzt auch dabei")])
    server.chats[-1]["lastActivity"] = "2026-06-10T11:00:00Z"
    assert await lauf(speicher, konten, "signal") == ""
    assert _art(speicher, u) == "gruppe" and speicher.gruppen()[0]["ausgewaehlt"] is True and _anzahl(speicher, u) == (3, 3)
    assert "Bin jetzt auch dabei" in texte_im_speicher(speicher, "signal")
    assert speicher.db.execute("SELECT COUNT(*) FROM verlauf WHERE art = 'wieder_gruppe'").fetchone()[0] == 1


async def test_nach_einer_lueckenhaften_antwort_wird_er_wieder_direkt(server, speicher, konten):  # noqa: F811
    """Die Quelle nennt den Chat einmal Gruppe (Liste unvollständig): Er behält den alten Titel und wird danach wieder umgestellt."""
    u = _gruppe(speicher, konten["signal"])
    _quelle(server, (MIA1,))
    arten = []
    for unvollstaendig in (False, True, False):
        server.chats[-1]["participants"]["hasMore"] = unvollstaendig
        assert await lauf(speicher, konten, "signal") == ""
        arten.append((_art(speicher, u), speicher.unterhaltung(u)["titel"]))
    assert arten == [("direkt", "Mia Sommer"), ("gruppe", "Mia & Mia"), ("direkt", "Mia Sommer")]


async def test_zwei_eintraege_mit_derselben_nummer_gelten_als_eine_person(server, speicher, konten):  # noqa: F811
    u = _gruppe(speicher, konten["signal"], titel="Mia")
    _quelle(server, (MIA1, person("@mia3:beeper.local", "Mia Sommer", "+4915100000011")), titel="Mia")
    assert await lauf(speicher, konten, "signal") == "" and _art(speicher, u) == "direkt"


async def test_unentschiedene_gruppe_steht_danach_wieder_zur_auswahl(server, speicher, konten):  # noqa: F811
    """Ein Beitritt ist kein Ja: Wer über die Gruppe nie entschieden hat, wird gefragt, bevor Fremdes eingelesen wird."""
    u = speicher.gruppe_melden(konten["signal"], {"kennung": MIA, "titel": "Mia & Mia"})["id"]
    _quelle(server, nachrichten=[nachricht("a", MIA1, "2026-06-02T09:00:00Z", "Hallo")])
    assert await lauf(speicher, konten, "signal") == "" and _art(speicher, u) == "direkt"
    speicher.gruppe_melden(konten["signal"], {"kennung": MIA, "titel": "Mia & Mia"})
    assert _art(speicher, u) == "gruppe" and speicher.gruppen()[0]["ausgewaehlt"] is None and _anzahl(speicher, u) == (1, 1)


async def test_kaputter_alter_einzelchat_stoppt_den_abruf_nicht(server, speicher, konten):  # noqa: F811
    speicher.abschnitt_aufnehmen(konten["signal"], [], {"bis": "2026-06-10T11:00:00Z"})
    kaputt = chat("!alt:beeper.local", "Ida", "single", [IDA], "2026-06-01T08:00:00Z", KONTO_SIG, "Signal")
    kaputt["participants"] = [ICH]
    server.chats.append(kaputt)
    assert await lauf(speicher, konten, "signal") == ""


async def test_entscheidungen_am_chat_bleiben(server, speicher, konten):  # noqa: F811
    zweite = "!mia-zwei:beeper.local"
    u, spaeter = _gruppe(speicher, konten["signal"], (MIA1, MIA1)), _gruppe(speicher, konten["signal"], kennung=zweite)
    speicher.handgriff("erledigt", u)
    bis = (datetime.now(timezone.utc) + timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    speicher.handgriff("spaeter", spaeter, bis=bis)
    belege = [n["id"] for n in speicher.nachrichten(u)["nachrichten"]]
    v = speicher.vorgang_anlegen("Gartenfest", belege)
    davor = speicher.vorgang_zustaende_der_unterhaltung(u)
    _quelle(server)
    _quelle(server, kennung=zweite)
    assert await lauf(speicher, konten, "signal") == ""
    assert _art(speicher, u) == _art(speicher, spaeter) == "direkt"
    assert speicher.unterhaltung(u)["erledigt"] and not speicher.unterhaltung(spaeter)["erledigt"]
    assert speicher.unterhaltung(spaeter)["spaeter"]["bis"] == bis
    assert v and davor and speicher.vorgang_zustaende_der_unterhaltung(u) == davor


async def test_der_verlauf_wird_einmal_neu_eingeschaetzt(server, speicher, konten):  # noqa: F811
    """Auch, wenn die Person nur diesen einen Chat hat: Die alte Bewertung kannte ihn nur als Gruppe."""
    def bewerten():
        belege = [n["id"] for n in speicher.nachrichten(u, fuer_claude=True)["nachrichten"]]
        speicher.bewertung_setzen(u, {"kurzfassung": "Mia fragt etwas.", "einschaetzung": "zur_kenntnis", "wichtig": False, "grund": "Test",
                                      "antwort": {"beantwortet": "ja", "reaktion": "zusage", "am_zug": "niemand", "naechster_schritt": "Nichts"}}, belege)
    u = _gruppe(speicher, konten["signal"])
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = '2026-06-02T09:00:00Z'")
    bewerten()
    assert speicher.bewertung_aktuell(u) and speicher.bewertung_offen(JETZT_S) == []
    _quelle(server)
    assert await lauf(speicher, konten, "signal") == ""
    assert not speicher.bewertung_aktuell(u)
    (o,) = speicher.bewertung_offen(JETZT_S)
    assert o["unterhaltung"] == u and o["verlauf"]  # wie nach dem Zusammenführen (#356): nachrangig, ohne Entwurf
    bewerten()
    assert speicher.bewertung_aktuell(u) and speicher.bewertung_offen(JETZT_S) == []


async def test_wiederverwendete_nummern_von_bewertungen_zaehlen_nicht_als_alt(server, speicher, konten):  # noqa: F811
    """Fallen die jüngsten Bewertungen weg, vergibt SQLite ihre Nummern neu: Eine spätere Bewertung bleibt trotzdem aktuell."""
    def bewerten():
        belege = [n["id"] for n in speicher.nachrichten(u, fuer_claude=True)["nachrichten"]]
        speicher.bewertung_setzen(u, {"kurzfassung": "Mia fragt etwas.", "einschaetzung": "zur_kenntnis", "wichtig": False, "grund": "Test",
                                      "antwort": {"beantwortet": "ja", "reaktion": "zusage", "am_zug": "niemand", "naechster_schritt": "Nichts"}}, belege)
    u = _gruppe(speicher, konten["signal"])
    for _ in range(3):
        bewerten()
    _quelle(server)
    assert await lauf(speicher, konten, "signal") == ""
    speicher.db.execute("DELETE FROM bewertungen")
    speicher.db.execute("UPDATE verlauf SET am = '2026-06-10T12:00:00Z' WHERE art = 'direkt_geworden'")
    bewerten()
    assert speicher.bewertung_aktuell(u)
