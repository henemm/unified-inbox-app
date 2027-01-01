"""Bewertung über den ganzen Verlauf (#381, Teil 3 von #356): `bewertung_lesen` zeigt die Nachrichten aller Unterhaltungen
der Person mit Kanal, Belege dürfen aus dem ganzen Verlauf kommen, abgelegt wird an der Unterhaltung mit der neuesten
Nachricht, und eine neue Nachricht in irgendeiner Unterhaltung des Verlaufs macht die Bewertung neu fällig.

Alle Daten sind erfunden (Beispielmonat, tests/beispiel.py): Jonas Albrecht schreibt dort erst auf LinkedIn, dann per
E-Mail, dann per WhatsApp; das Protokoll geht danach per Mail an ihn.
"""
import re

import pytest

from inbox import eingang, konnektor, texte
from inbox.regeln import Fehler

from test_eingangslauf import JETZT_S, neue_nachricht, zeit
from test_personenverlauf import _faeden

GUT = {"kurzfassung": "Das Protokoll ging per Mail raus.", "einschaetzung": "zur_kenntnis", "wichtig": False,
       "grund": "Zusage per WhatsApp, per Mail erfüllt"}


@pytest.fixture
def jonas(monat):
    speicher, nummern = monat
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = ?", (zeit(10),))
    return speicher, nummern, _faeden(speicher)


def _nachrichten(speicher, unterhaltung):
    return [n["id"] for n in speicher.nachrichten(unterhaltung, anzahl=200, fuer_claude=True)["nachrichten"]]


def _verlauf(speicher, f):
    return [n["id"] for n in speicher.personenverlauf_nachrichten(f["whatsapp"], anzahl=200, fuer_claude=True)["nachrichten"]]


def _offen(speicher):
    return speicher.bewertung_offen(JETZT_S, anzahl=500)


# ---- Lesen ----------------------------------------------------------------------------------------------------------

def test_lesen_zeigt_alle_nachrichten_des_verlaufs_mit_kanal(jonas):
    speicher, _, f = jonas
    for sprache in ("de", "en"):
        text, geliefert = konnektor.bewertung_lesen(speicher, {"unterhaltung": f["whatsapp"]}, sprache)
        assert geliefert["nachrichten"] == _verlauf(speicher, f)
        assert set(geliefert["unterhaltungen"]) == set(f.values())
        for n in geliefert["nachrichten"]:
            assert texte.text(sprache, "konnektor.nachricht", nummer=n) in text
        for kanal in ("linkedin", "mail", "whatsapp"):
            assert texte.text(sprache, "kanal." + kanal) in text
        assert texte.text(sprache, "konnektor.bewertung.verlauf", anzahl=len(f), nummern=", ".join(str(u) for u in sorted(f.values()))) in text


def test_lesen_einer_unterhaltung_ohne_verlauf_bleibt_wie_bisher(monat):
    speicher, nummern = monat
    gruppe = next(iter(nummern["gruppen"].values()))
    text, geliefert = konnektor.bewertung_lesen(speicher, {"unterhaltung": gruppe}, "de")
    assert geliefert["unterhaltungen"] == [gruppe]
    assert texte.text("de", "konnektor.bewertung.verlauf", anzahl=0, nummern="0")[:12] not in text


def _viele_mails(speicher, f, anzahl, text="Anbei der Lieferschein.", an=()):
    """So viele Mails derselben Person, jede eine eigene Unterhaltung; gibt das Ergebnis der letzten zurück."""
    z = speicher.db.execute("SELECT u.konto_id AS konto, k.art AS art, k.wert AS wert FROM unterhaltungen u JOIN nachrichten n ON n.unterhaltung_id = u.id"
                            " JOIN kennungen k ON k.id = n.absender_id WHERE u.id = ? AND n.richtung = 'eingehend'", (f["angebot"],)).fetchone()
    for i in range(anzahl):
        neu = speicher.rohnachricht_aufnehmen(z["konto"], {
            "kennung": f"<viele-{i}@test.example>", "unterhaltung": {"kennung": f"viele-{i}", "art": "direkt"},
            "zeit": f"2026-12-{1 + i // 20:02d}T{i % 20:02d}:00:00Z", "von": {"art": z["art"], "wert": z["wert"]}, "an": list(an),
            "betreff": f"Lieferschein {i}", "text": text})
    return neu


def _seiten(speicher, u):
    """Alle Seiten von `bewertung_lesen`, wie Claude sie mit „weiter“ holt: (Text, geliefert)."""
    marke = None
    while True:
        text, geliefert = konnektor.bewertung_lesen(speicher, {"unterhaltung": u, **({"weiter": marke} if marke else {})}, "de")
        yield text, geliefert
        gefunden = re.findall(r"weiter: (\S+)", text)
        if not gefunden:
            return
        marke = gefunden[-1]


def test_antwort_bleibt_klein_bei_hunderten_unterhaltungen_einer_person(jonas):
    """Der Fall aus #316: Jede Mail ist eine eigene Unterhaltung. Nur die Unterhaltungen der Seite stehen darin, sonst legt Claude Code die
    Antwort in eine Datei, die der Lauf nicht lesen darf, und die Bewertung kommt nie zustande."""
    speicher, _, f = jonas
    neu = _viele_mails(speicher, f, 400)
    u = neu["unterhaltung"]
    assert len(speicher.personenverlauf(u, fuer_claude=True)["unterhaltungen"]) == 400 + len(f)
    gesehen = []
    for text, geliefert in _seiten(speicher, u):
        assert len(text) < 30_000
        orte = {speicher.nachricht(n)["unterhaltung"] for n in geliefert["nachrichten"]}
        assert u in geliefert["unterhaltungen"] and orte <= set(geliefert["unterhaltungen"])
        assert str(400 + len(f)) + " Unterhaltungen" in text
        gesehen += geliefert["nachrichten"]
    alle = {z[0] for w in speicher.personenverlauf(u, fuer_claude=True)["unterhaltungen"]
            for z in speicher.db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id = ?", (w["id"],))}
    assert alle <= set(gesehen)  # mit „weiter“ bleibt alles erreichbar
    speicher.bewertung_setzen(u, GUT, [min(alle)])  # Belege weiter aus dem ganzen Verlauf
    assert speicher.bewertung_aktuell(u)


@pytest.mark.parametrize("verlauf", [True, False])
def test_die_ganze_seite_bleibt_unter_der_grenze_auch_mit_vielen_empfaengern(jonas, verlauf):
    """#316: Begrenzt ist die ausgegebene Seite samt Köpfen, nicht nur der Text; „weiter“ lässt nichts aus und zeigt nichts doppelt."""
    speicher, _, f = jonas
    an = [{"art": "mail", "wert": f"kollegin-{i}@bauhof-beispiel.example", "name": f"Kollegin Nummer {i} vom Bauhof"} for i in range(15)]
    u = _viele_mails(speicher, f, 150, "Anbei der Lieferschein. " * 20, an)["unterhaltung"]
    if not verlauf:  # dieselben Mails als eine lange Unterhaltung
        speicher.db.execute("UPDATE nachrichten SET unterhaltung_id = ? WHERE betreff LIKE 'Lieferschein %'", (u,))
    lesen = konnektor.bewertung_lesen if verlauf else konnektor.unterhaltung_lesen
    gesehen, marke, seiten = [], {}, 0
    while True:
        text, geliefert = lesen(speicher, {"unterhaltung": u, **marke}, "de")
        assert len(text) <= konnektor.SEITE_GESAMT and geliefert["nachrichten"]
        gesehen, seiten = gesehen + geliefert["nachrichten"], seiten + 1
        if "weiter: " not in text:
            break
        marke = {"weiter": re.findall(r"weiter: (\S+)", text)[-1]}
    alle = [n["id"] for n in (speicher.personenverlauf_nachrichten if verlauf else speicher.nachrichten)(u, anzahl=200, fuer_claude=True)["nachrichten"]]
    assert len(alle) >= 150 and sorted(gesehen) == sorted(alle) and seiten > 2


def test_einordnungen_des_verlaufs_stehen_auf_der_ersten_seite_neueste_zuerst_und_gedeckelt(jonas, monkeypatch):
    """#316: auch die zu Unterhaltungen, die erst auf einer späteren Seite vorkommen; nur die neuesten."""
    speicher, _, f = jonas
    u = _viele_mails(speicher, f, 100)["unterhaltung"]
    monkeypatch.setattr(konnektor, "EINORDNUNGEN_JE_SEITE", 2)
    nummern = [speicher.einordnung_setzen("zusammenfassung", {"unterhaltung": f[k]}, None, f"Kurz zu {k}.", _nachrichten(speicher, f[k])[:1])["id"]
               for k in ("linkedin", "angebot", "whatsapp")]
    texte_ = [text for text, _ in _seiten(speicher, u)]
    assert len(texte_) > 1 and "Kurz zu whatsapp." in texte_[0] and "Kurz zu angebot." in texte_[0] and "Kurz zu linkedin." not in texte_[0]
    assert texte_[0].index("Kurz zu whatsapp.") < texte_[0].index("Kurz zu angebot.") and len(set(nummern)) == 3
    assert not any("Kurz zu" in t for t in texte_[1:])


# ---- Schreiben ------------------------------------------------------------------------------------------------------

def test_belege_aus_dem_ganzen_verlauf_und_ablage_an_der_neuesten_nachricht(jonas):
    speicher, _, f = jonas
    alle = speicher.personenverlauf_nachrichten(f["whatsapp"], anzahl=200, fuer_claude=True)["nachrichten"]
    neueste = max(alle, key=lambda n: (n["zeit"], n["id"]))["unterhaltung"]
    belege = [n["id"] for n in alle if n["unterhaltung"] != f["whatsapp"]][:2] + _nachrichten(speicher, f["whatsapp"])[:1]
    b = speicher.bewertung_setzen(f["whatsapp"], GUT, belege)  # Belege aus anderen Unterhaltungen des Verlaufs
    assert b["unterhaltung"] == neueste
    # Jede Unterhaltung des Verlaufs findet dieselbe Bewertung.
    assert {speicher.bewertung(u, fuer_claude=True)["id"] for u in f.values()} == {b["id"]}
    assert speicher.db.execute("SELECT COUNT(*) FROM bewertungen WHERE stand = 'gilt'").fetchone()[0] == 1


def test_neue_bewertung_ersetzt_die_des_ganzen_verlaufs(jonas):
    speicher, _, f = jonas
    alt = speicher.bewertung_setzen(f["linkedin"], GUT, _nachrichten(speicher, f["linkedin"])[:1])
    neu = speicher.bewertung_setzen(f["protokoll"], {**GUT, "kurzfassung": "Neu."}, _nachrichten(speicher, f["protokoll"])[:1])
    assert neu["id"] != alt["id"]
    assert speicher.db.execute("SELECT stand FROM bewertungen WHERE id = ?", (alt["id"],)).fetchone()[0] == "ersetzt"
    assert speicher.bewertung(f["linkedin"], fuer_claude=True)["kurzfassung"] == "Neu."


def test_beleg_aus_einem_fremden_verlauf_gilt_nicht(jonas):
    speicher, nummern, f = jonas
    eigene = set(_verlauf(speicher, f))
    fremd = next(m["id"] for v in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"] if v["id"] not in f.values()
                 for m in speicher.nachrichten(v["id"], anzahl=200, fuer_claude=True)["nachrichten"] if m["id"] not in eigene)
    with pytest.raises(Fehler) as fehler:
        speicher.bewertung_setzen(f["whatsapp"], GUT, [_nachrichten(speicher, f["whatsapp"])[0], fremd])
    assert fehler.value.code == "beleg_unbekannt"


def test_zusage_per_whatsapp_erfuellt_per_mail_die_karte_stimmt(jonas):
    """Der Fall des Betreibers: Die WhatsApp-Karte darf nicht „Am Zug: Du“ zeigen, wenn die Mail längst raus ist."""
    speicher, _, f = jonas
    antwort = {"beantwortet": "ja", "reaktion": "zusage", "am_zug": "niemand", "naechster_schritt": "Nichts mehr zu tun"}
    protokoll = _nachrichten(speicher, f["protokoll"])
    speicher.bewertung_setzen(f["whatsapp"], {**GUT, "antwort": antwort}, protokoll[:1])
    karte = speicher.unterhaltung(f["whatsapp"])["bewertung"]
    assert karte and karte["antwort"]["am_zug"] == "niemand"  # sie zeigt die Bewertung des Verlaufs, nicht nur der Unterhaltung


# ---- Neu fällig -----------------------------------------------------------------------------------------------------

def test_der_verlauf_steht_einmal_in_der_warteschlange(jonas):
    speicher, _, f = jonas
    offen = [o["unterhaltung"] for o in _offen(speicher)]
    assert sum(1 for u in offen if u in f.values()) == 1


def test_eine_nachricht_nach_der_bewertung_macht_sie_in_jeder_unterhaltung_veraltet(jonas):
    speicher, nummern, f = jonas
    speicher.bewertung_setzen(f["whatsapp"], GUT, _nachrichten(speicher, f["whatsapp"])[:1])
    neu = neue_nachricht(speicher, nummern, f["linkedin"], zeit(10))
    assert not any(speicher.bewertung_aktuell(u) for u in f.values())
    offen = [o for o in _offen(speicher) if o["unterhaltung"] in f.values()]
    assert [o["unterhaltung"] for o in offen] == [f["linkedin"]]  # genau eine Aufgabe, an der neuen Nachricht
    # die Seite zeigt die veraltete Bewertung nicht mehr, bis Claude neu bewertet hat
    assert speicher.unterhaltung(f["whatsapp"])["bewertung"] is None
    speicher.bewertung_setzen(f["linkedin"], GUT, [neu])
    assert all(speicher.bewertung_aktuell(u) for u in f.values())
    assert not [o for o in _offen(speicher) if o["unterhaltung"] in f.values()]


def test_versuche_zaehlen_je_verlauf(jonas):
    speicher, _, f = jonas
    (o,) = [o for o in _offen(speicher) if o["unterhaltung"] in f.values()]
    speicher.bewertung_versuch(o["unterhaltung"], False, JETZT_S)
    (o2,) = [x for x in speicher.bewertung_offen("2026-12-24T11:00:00Z", anzahl=500) if x["unterhaltung"] in f.values()]
    assert o2["versuche"] == 1


def test_einordnungen_der_gelesenen_unterhaltung_verdraengt_nichts_neueres(jonas):
    """#316: Der Deckel lässt zuerst die der angefragten Unterhaltung stehen, dann die neuesten übrigen."""
    speicher, _, f = jonas
    u = _viele_mails(speicher, f, 30)["unterhaltung"]
    speicher.einordnung_setzen("zusammenfassung", {"unterhaltung": u}, None, "Kurz zur eigenen.", _nachrichten(speicher, u)[:1])
    andere = [x["id"] for x in speicher.personenverlauf(u, fuer_claude=True)["unterhaltungen"] if x["id"] != u][:25]
    for w in andere:
        speicher.einordnung_setzen("zusammenfassung", {"unterhaltung": w}, None, f"Kurz zu Nummer {w}.", _nachrichten(speicher, w)[:1])
    text, _ = konnektor.bewertung_lesen(speicher, {"unterhaltung": u}, "de")
    assert "Kurz zur eigenen." in text and text.count("Kurz zu Nummer") == konnektor.EINORDNUNGEN_JE_SEITE - 1
    assert f"Kurz zu Nummer {andere[-1]}." in text and f"Kurz zu Nummer {andere[0]}." not in text


@pytest.mark.parametrize("laenge, empfaenger", [(50, 0), (20_000, 0), (150_000, 0), (50, 400)])
def test_auszuege_aus_vorgaengen_sprengen_die_seite_nicht(jonas, laenge, empfaenger):
    """#316: Auszüge aus den weiteren Unterhaltungen der Vorgänge sind je Nachricht und zusammen begrenzt; was fehlt oder gekürzt ist, steht da."""
    speicher, _, f = jonas
    u = _viele_mails(speicher, f, 100)["unterhaltung"]
    konto = speicher.db.execute("SELECT konto_id FROM unterhaltungen WHERE id = ?", (f["angebot"],)).fetchone()[0]
    lange = []
    for v in range(3):
        for i in range(6):
            neu = speicher.rohnachricht_aufnehmen(konto, {
                "kennung": f"<lang-{v}-{i}@test.example>", "unterhaltung": {"kennung": f"lang-{v}", "art": "direkt"}, "zeit": f"2026-12-2{v}T0{i}:00:00Z",
                "von": {"art": "mail", "wert": f"statik-{v}@fremd-beispiel.example"}, "betreff": "Statik", "text": "Wort " * (laenge // 5),
                "an": [{"art": "mail", "wert": f"kollege-{k}@bauhof-beispiel.example", "name": f"Kollege Nummer {k}"} for k in range(empfaenger)]})
        lange.append(_nachrichten(speicher, neu["unterhaltung"]))
        speicher.vorgang_anlegen(f"Erfundenes Thema {v}", [_nachrichten(speicher, u)[-1], *lange[v][:3]])
    text, geliefert = konnektor.bewertung_lesen(speicher, {"unterhaltung": u}, "de")
    assert len(text) <= konnektor.SEITE_GESAMT
    eigene = {n["id"] for n in speicher.personenverlauf_nachrichten(u, anzahl=200, fuer_claude=True)["nachrichten"]}
    assert len(eigene & set(geliefert["nachrichten"])) > 20  # für die eigenen Nachrichten bleibt Platz
    gezeigt = [n for reihe in lange for n in reihe if re.search(rf"^.*Nachricht {n}\b.*(?:eingehend|von)", text, re.M)]
    assert set(gezeigt) == set(geliefert["nachrichten"]) - eigene  # als geliefert gilt nur, was dasteht
    fehlt = [str(n) for reihe in lange for n in reihe if n not in gezeigt]
    assert all(re.search(rf"weggelassen: [\d, ]*\b{n}\b", text) for n in fehlt)
    if laenge == 50 and not empfaenger:
        assert len(gezeigt) == 18 and "weggelassen" not in text
    elif laenge > 50:
        assert gezeigt and lange[0][-1] in gezeigt and "gekürzt" in text  # die jüngste zuerst
        assert len(konnektor.nachricht_lesen(speicher, {"nachricht": gezeigt[0]}, "de")[0]) > laenge - 10


def test_obergrenze_gilt_je_verlauf_auch_wenn_der_vertreter_wechselt(jonas):
    """#316: Die Versuche zählen für den Verlauf, gleich an welcher Unterhaltung sie vermerkt sind; es bleibt ein Merker."""
    speicher, nummern, f = jonas
    reihe = list(f.values())
    for i in range(6):
        e = speicher.bewertung_versuch(reihe[i % len(reihe)], False, JETZT_S, "nichts_abgelegt", True)
        assert e["versuche"] == i + 1 and e["aufgegeben"] is (i == 5)
    assert speicher.db.execute("SELECT COUNT(*) FROM bewertung_versuche").fetchone()[0] == 1
    spaeter = "2026-12-24T20:00:00Z"
    assert not [o for o in speicher.bewertung_offen(spaeter, anzahl=500) if o["unterhaltung"] in reihe]
    assert speicher.bewertung_aufgegeben() == {"nichts_abgelegt": 1}
    neue_nachricht(speicher, nummern, f["linkedin"], zeit(10))  # neue Post: ein neuer Versuch, von vorn
    (o,) = [o for o in speicher.bewertung_offen(spaeter, anzahl=500) if o["unterhaltung"] in reihe]
    assert o["versuche"] == 0 and speicher.bewertung_aufgegeben() == {}


def test_nach_dem_zusammenfuehren_ist_ein_anderer_verlauf_nicht_schon_aufgegeben(jonas):
    """#316: Die Obergrenze gilt für den Verlauf, wie er versucht wurde. Kommt eine andere Person dazu, ist er neu, auch ohne neue Nachricht."""
    speicher, nummern, f = jonas
    neue_nachricht(speicher, nummern, f["linkedin"], zeit(10))  # die höchste Nummer liegt beim aufgegebenen Verlauf
    for _ in range(6):
        speicher.bewertung_versuch(f["linkedin"], False, JETZT_S, "nichts_abgelegt", True)
    assert speicher.bewertung_aufgegeben() == {"nichts_abgelegt": 1}
    person = speicher._begonnen_mit(f["linkedin"])
    andere = next(o["unterhaltung"] for o in _offen(speicher) if o["art"] == "direkt" and speicher._begonnen_mit(o["unterhaltung"]) not in (None, person))
    speicher.personen_zusammenfuehren(person, speicher._begonnen_mit(andere))
    ids = speicher._verlauf_ids(andere)
    assert set(f.values()) < set(ids)
    (o,) = [o for o in _offen(speicher) if o["unterhaltung"] in ids]
    assert o["versuche"] == 0 and speicher.bewertung_aufgegeben() == {}


# ---- Anweisung ------------------------------------------------------------------------------------------------------

def test_die_anweisung_nennt_den_verlauf():
    assert "Verlauf" in eingang._BEWERTEN and "Kanal" in eingang._BEWERTEN


# ---- Durchgespielt über den Konnektor und die Web-Schnittstelle ----------------------------------------------------

async def test_durchgespielt_zusage_per_whatsapp_erfuellt_per_mail(aiohttp_client, jonas):
    """Wie im Betrieb: Claude liest über den Konnektor, legt ab; die Seite fragt dieselbe Schnittstelle wie der Betreiber."""
    from inbox.dienst import app_bauen
    from inbox.einstellungen import Einstellungen
    from test_bewertung import SCHLUESSEL, aufruf
    speicher, _, f = jonas
    _, schluessel = speicher.zugang_anlegen("schluessel", "Claude Code am iMac")
    client = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), speicher))
    text, fehler = await aufruf(client, schluessel, "bewertung_lesen", {"unterhaltung": f["whatsapp"]})
    assert not fehler, text
    protokoll = _nachrichten(speicher, f["protokoll"])[0]
    assert texte.text("de", "konnektor.nachricht", nummer=protokoll) in text  # die Mail steht beim WhatsApp-Lesen dabei
    antwort = {"beantwortet": "ja", "reaktion": "zusage", "am_zug": "niemand", "naechster_schritt": "Nichts mehr zu tun"}
    text, fehler = await aufruf(client, schluessel, "bewertung_schreiben",
                                {"unterhaltung": f["whatsapp"], **GUT, "antwort": antwort, "belege": [protokoll]})
    assert not fehler, text
    for u in f.values():  # an jeder Unterhaltung des Verlaufs dieselbe, aktuelle Bewertung
        b = (await (await client.get(f"/api/unterhaltungen/{u}/bewertung", headers={"Authorization": "Bearer " + SCHLUESSEL})).json())["bewertung"]
        assert b["antwort"]["am_zug"] == "niemand" and b["belege"] == [protokoll]


# ---- Befunde der unabhängigen Prüfung ----------------------------------------------------------------------------------

def test_hohe_nummer_mit_alter_zeit_haelt_die_bewertung_nicht_dauernd_offen(jonas, monkeypatch):
    """Eine später aufgenommene, aber alte Nachricht steht nicht auf der ersten Seite; die Bewertung gilt trotzdem."""
    speicher, nummern, f = jonas
    neu = neue_nachricht(speicher, nummern, f["linkedin"], zeit(10))
    speicher.db.execute("UPDATE nachrichten SET zeit = '2026-10-01T08:00:00Z' WHERE id = ?", (neu,))
    monkeypatch.setattr(konnektor, "NACHRICHTEN_JE_SEITE", 2)
    _, geliefert = konnektor.bewertung_lesen(speicher, {"unterhaltung": f["whatsapp"]}, "de")
    assert neu not in geliefert["nachrichten"]
    speicher.bewertung_setzen(f["whatsapp"], GUT, geliefert["nachrichten"][-1:])
    assert all(speicher.bewertung_aktuell(u) for u in f.values())
    assert not [o for o in _offen(speicher) if o["unterhaltung"] in f.values()]


def test_alte_bewertung_je_unterhaltung_deckt_andere_unterhaltungen_nicht(jonas):
    speicher, _, f = jonas
    b = speicher.bewertung_setzen(f["whatsapp"], GUT, _nachrichten(speicher, f["whatsapp"])[:1])
    speicher.db.execute("DELETE FROM bewertung_unterhaltungen WHERE bewertung_id = ? AND unterhaltung_id != ?", (b["id"], b["unterhaltung"]))
    assert not speicher.bewertung_aktuell(f["linkedin"])
    assert [o for o in _offen(speicher) if o["unterhaltung"] in f.values()]
    assert speicher._bewertung_aktuell(f["linkedin"]) is None  # die Seite zeigt sie nicht, bis neu bewertet ist


def test_am_zug_zaehlt_die_bewertung_eines_verlaufs_einmal(jonas):
    speicher, _, f = jonas
    antwort = {"beantwortet": "nein", "reaktion": "rueckfrage", "am_zug": "du", "naechster_schritt": "Antworten"}
    speicher.bewertung_setzen(f["whatsapp"], {**GUT, "antwort": antwort}, _nachrichten(speicher, f["whatsapp"])[:1])
    zug, _ = speicher._am_zug_und_frist(set(f.values()), "2026-12-24T12:00:00Z")
    assert zug == {"du": 1, "andere": 0}


def test_ausgenommene_unterhaltung_des_verlaufs_verbirgt_die_bewertung_vor_claude(jonas):
    speicher, _, f = jonas
    speicher.bewertung_setzen(f["protokoll"], GUT, _nachrichten(speicher, f["protokoll"])[:1])
    assert speicher.bewertung(f["protokoll"], fuer_claude=True)
    konto = speicher.db.execute("SELECT konto_id FROM unterhaltungen WHERE id = ?", (f["whatsapp"],)).fetchone()[0]
    speicher.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id = ?", (konto,))
    assert speicher.bewertung(f["protokoll"], fuer_claude=True) is None
    assert speicher.bewertung(f["protokoll"])  # der Betreiber sieht sie weiter
