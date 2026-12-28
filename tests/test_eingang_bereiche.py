"""Der Eingang in Bereichen (docs/specs/fast/eingang-bereiche.md, #191, AC-1 bis AC-3). Alle Daten sind erfunden.

Antwortform von `Speicher.bereiche` und `GET /api/eingang/bereiche`:
{ordnung (#293, siehe test_eingang_ordnung.py), wartet: {zahl, unterhaltungen}, persoenlich_neu: {zahl, unterhaltungen},
 meldungen: {zahl, braucht_dich, nichts_zu_tun}, rundschreiben: {zahl, unterhaltungen}, fehler: [Unterhaltung],
 spaeter: {zahl, unterhaltungen}} (Zurückgestellte, #206).
"""
import re
from datetime import datetime, timedelta, timezone

import pytest

from inbox import texte, texte_de, texte_en
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler
from test_dienst import MIT, SCHLUESSEL

ICH = ("Robin Keller", "robin@keller.example")
IDA = ("Ida Sommer", "ida@sommer-familie.example")  # bekannter Kontakt (Person angelegt)
JONAS = ("Jonas Albrecht", "jonas@albrecht-holzbau.example")
MEHMET = ("Mehmet Yilmaz", "mehmet@yilmaz-elektro.example")
NINA = ("Nina Vogel", "nina@vogel-gartenbau.example")  # eigene Person je Faden: Fäden derselben Person bilden einen Verlauf (#382)
PAKET = ("Paketdienst", "noreply@paket-zustellung.example")
SERVER = ("Serverwache", "noreply@server-lindenau.example")
HOSTING = ("Hosting Status", "status@hosting-lindenau.example")
PRUEFUNG = ("Prüfdienst", "noreply@pruefdienst.example")
KOSTEN = ("Cloud Billing", "billing@wolke.example")
BUECHEREI = ("Stadtbücherei Lindenau", "rundbrief@stadtbuecherei-lindenau.example")


def _vor(**dauer) -> str:
    return (datetime.now(timezone.utc) - timedelta(**dauer)).isoformat(timespec="seconds")


def _mail(speicher, konto, faden, von, titel, art, zeit, an=(ICH,), nr=1):
    roh = {
        "kennung": f"<{faden}.{nr}@erfunden.example>",
        "unterhaltung": {"kennung": f"faden:{faden}", "titel": titel, "art": art},
        "zeit": zeit, "von": {"art": "mail", "wert": von[1], "name": von[0]},
        "an": [{"art": "mail", "wert": a[1], "name": a[0]} for a in an],
        "betreff": titel, "text": "Erfundener Text.", "original": f"INBOX/{faden}.{nr}",
    }
    return speicher.rohnachricht_aufnehmen(konto, roh)["unterhaltung"]


@pytest.fixture
def faelle(speicher):
    """Je Bereich mindestens eine Unterhaltung: Nummern der Unterhaltungen nach ihrem Namen."""
    mail = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-test", "bezeichnung": "Mail Test"})["id"]
    signal = speicher.konto_anlegen({"kanal": "signal", "kurzname": "signal-test", "bezeichnung": "Signal Test"})["id"]
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": ICH[1], "name": ICH[0]})
    speicher.person_anlegen({"name": IDA[0], "kennungen": [{"art": "mail", "wert": IDA[1]}]})
    f = {}
    # Persönlich: wartet (eingehend, älter als die Antwortfrist) und nicht wartend (beantwortet, ganz frisch).
    f["wartet"] = _mail(speicher, mail, "angebot", JONAS, "Angebot Dachstuhl", "direkt", _vor(days=3))
    f["alt_wartet"] = _mail(speicher, mail, "altbau", MEHMET, "Altbau Leitungen", "direkt", _vor(days=12))
    f["beantwortet"] = _mail(speicher, mail, "grill", NINA, "Grillabend", "direkt", _vor(days=4))
    _mail(speicher, mail, "grill", ICH, "Re: Grillabend", "direkt", _vor(days=3, hours=20), an=(NINA,), nr=2)
    # Gleichlautender Betreff bei einer Person: keine Fehlerzeile.
    f["person_fehler"] = _mail(speicher, mail, "plan", IDA, "Fehler im Plan", "direkt", _vor(hours=2))
    # Bekannter Kontakt, aber Art automatisch (und Fehlerwort): bleibt persönlich, keine Fehlerzeile.
    f["kontakt_auto"] = _mail(speicher, mail, "fotobuch", IDA, "Error im Fotobuch", "automatisch", _vor(days=1, hours=2))
    # Meldungen.
    f["paket"] = _mail(speicher, mail, "paket", PAKET, "Ihre Sendung ist unterwegs", "automatisch", _vor(days=2))
    f["sicherung"] = _mail(speicher, mail, "sicherung", SERVER, "Sicherung fehlgeschlagen", "automatisch", _vor(days=1))
    f["down"] = _mail(speicher, mail, "website", HOSTING, "Website down", "an_mich", _vor(hours=5))
    f["fehlerfrei"] = _mail(speicher, mail, "pruefung", PRUEFUNG, "Prüfung fehlerfrei abgeschlossen", "automatisch", _vor(days=2))
    f["breakdown"] = _mail(speicher, mail, "kosten", KOSTEN, "Monthly cost breakdown", "an_mich", _vor(days=3))
    # Rundschreiben.
    f["rundbrief"] = _mail(speicher, mail, "buecherei", BUECHEREI, "Neues im Dezember", "rundschreiben", _vor(days=2))
    # Ein anderer Kanal: wartende Direktunterhaltung bei Signal.
    f["signal_wartet"] = speicher.rohnachricht_aufnehmen(signal, {
        "kennung": "sig-1:1", "zeit": _vor(days=2), "richtung": "eingehend",
        "unterhaltung": {"kennung": "sig-1", "titel": "", "art": "direkt",
                         "beteiligte": [{"art": "telefon", "wert": "+491713920055", "name": "Lena Brandt"}]},
        "von": {"art": "telefon", "wert": "+491713920055", "name": "Lena Brandt"}, "an": [], "text": "Kommst du morgen?",
    })["unterhaltung"]
    return speicher, f


BEREICHE = ("wartet", "persoenlich_neu", "rundschreiben")


def _ids(liste) -> list[int]:
    return [u["id"] for u in liste]


def _einteilung(antwort) -> dict[str, set[int]]:
    """Unterhaltungen je Bereich; Meldungen getrennt nach „Braucht dich“ und „Nichts zu tun“."""
    teile = {name: _ids(antwort[name]["unterhaltungen"]) for name in BEREICHE}
    teile["braucht_dich"] = _ids(antwort["meldungen"]["braucht_dich"])
    teile["nichts_zu_tun"] = _ids(antwort["meldungen"]["nichts_zu_tun"])
    for name, ids in teile.items():
        assert len(set(ids)) == len(ids), name  # keine Unterhaltung zweimal im selben Bereich
    return {name: set(ids) for name, ids in teile.items()}


def _wo(teile, nummer) -> list[str]:
    return [name for name, ids in teile.items() if nummer in ids]


def test_einteilung_je_bereich_ohne_ueberschneidung(faelle):  # AC-1
    speicher, f = faelle
    antwort = speicher.bereiche(anzahl=50)
    teile = _einteilung(antwort)
    assert _wo(teile, f["wartet"]) == ["wartet"]
    assert _wo(teile, f["alt_wartet"]) == ["wartet"]
    assert _wo(teile, f["signal_wartet"]) == ["wartet"]
    assert _wo(teile, f["beantwortet"]) == ["persoenlich_neu"]
    assert _wo(teile, f["person_fehler"]) == ["persoenlich_neu"]
    for name in ("paket", "fehlerfrei", "breakdown"):
        assert _wo(teile, f[name]) == ["nichts_zu_tun"], name
    for name in ("sicherung", "down"):
        assert _wo(teile, f[name]) == ["braucht_dich"], name
    assert _wo(teile, f["rundbrief"]) == ["rundschreiben"]
    # Die Zahl je Bereich passt zu den gelieferten Unterhaltungen (alles passt in einen Abschnitt).
    for name in BEREICHE:
        assert antwort[name]["zahl"] == len(teile[name]), name
    assert antwort["meldungen"]["zahl"] == len(teile["braucht_dich"]) + len(teile["nichts_zu_tun"]) == 5
    # Innerhalb eines Bereichs neueste zuerst.
    for name in BEREICHE:
        zeiten = [u["letzte_zeit"] for u in antwort[name]["unterhaltungen"]]
        assert zeiten == sorted(zeiten, reverse=True), name


def test_wartende_haben_das_zeichen(faelle):  # AC-1
    speicher, f = faelle
    antwort = speicher.bereiche(anzahl=50)
    assert all(u["wartet_auf_dich"] for u in antwort["wartet"]["unterhaltungen"])
    assert not any(u["wartet_auf_dich"] for u in antwort["persoenlich_neu"]["unterhaltungen"])


def test_zahl_gilt_fuer_den_ganzen_bereich_auch_ueber_einen_abschnitt_hinaus(faelle):  # AC-1
    speicher, f = faelle
    antwort = speicher.bereiche(anzahl=1)
    assert antwort["wartet"]["zahl"] == 3 and len(antwort["wartet"]["unterhaltungen"]) == 1
    assert antwort["meldungen"]["zahl"] == 5
    assert len(antwort["meldungen"]["nichts_zu_tun"]) <= 1  # „Braucht dich“ bleibt vollständig (Fehler bleiben sichtbar)


def test_fehlerzeile_nur_bei_meldungen_mit_fehlerwort(faelle):  # AC-2
    speicher, f = faelle
    antwort = speicher.bereiche(anzahl=50)
    fehler = _ids(antwort["fehler"])
    assert set(fehler) == {f["sicherung"], f["down"]}
    assert len(fehler) == len(set(fehler))
    titel = {u["titel"] for u in antwort["fehler"]}
    assert titel == {"Sicherung fehlgeschlagen", "Website down"}
    # Ähnliche Wörter und gleichlautende Betreffs bei Personen nicht.
    for name in ("fehlerfrei", "breakdown", "paket", "person_fehler", "kontakt_auto"):
        assert f[name] not in fehler, name
    # Die Fehler stehen in „Braucht dich“, nicht in „Nichts zu tun“.
    teile = _einteilung(antwort)
    assert set(fehler) <= teile["braucht_dich"] and not set(fehler) & teile["nichts_zu_tun"]


def test_bekannter_kontakt_bleibt_persoenlich(faelle):  # AC-3
    speicher, f = faelle
    teile = _einteilung(speicher.bereiche(anzahl=50))
    wo = _wo(teile, f["kontakt_auto"])
    assert len(wo) == 1 and wo[0] in ("wartet", "persoenlich_neu")


def test_nichts_wird_ausgeblendet(faelle):  # AC-3
    speicher, f = faelle
    teile = _einteilung(speicher.bereiche(anzahl=50))
    alle = _ids(speicher.unterhaltungen(anzahl=50)["unterhaltungen"])
    gezeigt = [n for ids in teile.values() for n in ids]
    assert sorted(gezeigt) == sorted(alle) == sorted(f.values())


def test_filter_kanal_und_zeitraum(faelle):  # AC-1 (dieselben Filter wie der Eingang)
    speicher, f = faelle
    nur_mail = _einteilung(speicher.bereiche(anzahl=50, kanal="mail"))
    assert f["signal_wartet"] not in nur_mail["wartet"] and f["wartet"] in nur_mail["wartet"]
    nur_signal = _einteilung(speicher.bereiche(anzahl=50, kanal="signal"))
    assert nur_signal["wartet"] == {f["signal_wartet"]} and not nur_signal["braucht_dich"] | nur_signal["nichts_zu_tun"]
    woche = _einteilung(speicher.bereiche(anzahl=50, tage=7))
    assert f["alt_wartet"] not in woche["wartet"] and f["wartet"] in woche["wartet"]
    for schlecht in ({"kanal": "fax"}, {"tage": 0}, {"tage": "x"}, {"tage": 3651}):
        with pytest.raises(Fehler):
            speicher.bereiche(**schlecht)


# ---- Route ----------------------------------------------------------------------------------------------------------

@pytest.fixture
async def dienst(aiohttp_client, faelle):
    speicher, _ = faelle
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), speicher))


async def lesen(dienst, pfad, status=200):
    antwort = await dienst.get(pfad, headers=MIT)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


async def test_route_liefert_bereiche_und_fehler(dienst, faelle):  # AC-1, AC-2
    speicher, f = faelle
    antwort = await lesen(dienst, "/api/eingang/bereiche?anzahl=50")
    assert set(antwort) == {"ordnung", "wartet", "persoenlich_neu", "meldungen", "rundschreiben", "fehler", "spaeter", "erledigt"}
    assert antwort["spaeter"] == {"zahl": 0, "unterhaltungen": []}
    for name in BEREICHE:
        assert set(antwort[name]) == {"zahl", "unterhaltungen"}, name
    assert set(antwort["meldungen"]) == {"zahl", "braucht_dich", "nichts_zu_tun"}
    teile = _einteilung(antwort)
    assert _wo(teile, f["wartet"]) == ["wartet"] and _wo(teile, f["rundbrief"]) == ["rundschreiben"]
    assert set(_ids(antwort["fehler"])) == {f["sicherung"], f["down"]}
    assert teile == _einteilung(speicher.bereiche(anzahl=50))


async def test_route_filter_wie_beim_eingang(dienst, faelle):  # AC-1
    _, f = faelle
    nur_mail = _einteilung(await lesen(dienst, "/api/eingang/bereiche?anzahl=50&kanal=mail"))
    assert f["signal_wartet"] not in nur_mail["wartet"]
    woche = _einteilung(await lesen(dienst, "/api/eingang/bereiche?anzahl=50&tage=7"))
    assert f["alt_wartet"] not in woche["wartet"]
    for schlecht in ("tage=0", "tage=x", "tage=3651", "kanal=fax", "kanal=mail&kanal=signal", "unbekannt=1", "jetzt=2026-01-01"):
        antwort = await lesen(dienst, "/api/eingang/bereiche?" + schlecht, 400)
        assert antwort["fehler"]


async def test_route_nur_mit_schluessel(dienst):
    assert (await dienst.get("/api/eingang/bereiche")).status == 401
    assert (await dienst.get("/api/eingang/bereiche", headers=MIT)).status == 200


# ---- Textkatalog ----------------------------------------------------------------------------------------------------

NAMEN = ("bereich_wartet", "bereich_persoenlich_neu", "bereich_meldungen", "bereich_rundschreiben",
         "braucht_dich", "nichts_zu_tun", "fehler_meldung")


def test_texte_der_bereiche_in_beiden_sprachen():  # AC-1, AC-2 (sichtbare Texte im Katalog)
    for name in NAMEN:
        schluessel = "web.eingang." + name
        assert schluessel in texte_de.TEXTE and schluessel in texte_en.TEXTE, schluessel
        de, en = texte_de.TEXTE[schluessel], texte_en.TEXTE[schluessel]
        assert sorted(re.findall(r"\{(\w+)\}", de)) == sorted(re.findall(r"\{(\w+)\}", en)), schluessel
        assert texte.text("de", schluessel) and texte.text("en", schluessel)
    assert "{betreff}" in texte_de.TEXTE["web.eingang.fehler_meldung"]


def test_fehlerzeilen_bleiben_vollstaendig(faelle):  # AC-2 (Fehler bleiben sichtbar, auch über einen Abschnitt hinaus)
    speicher, f = faelle
    antwort = speicher.bereiche(anzahl=1)
    assert set(_ids(antwort["fehler"])) == {f["sicherung"], f["down"]}
    assert set(_ids(antwort["meldungen"]["braucht_dich"])) == {f["sicherung"], f["down"]}
    assert len(antwort["meldungen"]["nichts_zu_tun"]) == 1 and antwort["meldungen"]["zahl"] == 5


# ---- Später: Zurückgestellte und Rückkehr (#206) ------------------------------------------------------------------

def _bis(**dauer) -> str:
    return (datetime.now(timezone.utc) + timedelta(**dauer)).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def zurueckgestellt(faelle):
    """„Angebot Dachstuhl“ (wartet) in fünf Tagen, der Rundbrief in zwei Tagen wieder vorlegen."""
    speicher, f = faelle
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = '2026-12-01T00:00:00Z'")  # alles kam vor dem Handgriff an
    h = {"wartet": speicher.handgriff("spaeter", f["wartet"], bis=_bis(days=5)),
         "rundbrief": speicher.handgriff("spaeter", f["rundbrief"], bis=_bis(days=2))}
    return speicher, f, h


def test_zurueckgestellte_stehen_nur_unter_spaeter(zurueckgestellt):  # AC-4
    speicher, f, h = zurueckgestellt
    antwort = speicher.bereiche(anzahl=50)
    teile = _einteilung(antwort)
    for name in ("wartet", "rundbrief"):
        assert _wo(teile, f[name]) == [], name
    assert _ids(antwort["spaeter"]["unterhaltungen"]) == [f["rundbrief"], f["wartet"]]  # nach bis aufsteigend
    assert antwort["spaeter"]["zahl"] == 2 and antwort["wartet"]["zahl"] == 2 and antwort["rundschreiben"]["zahl"] == 0
    for u in antwort["spaeter"]["unterhaltungen"]:
        assert u["wartet_auf_dich"] is False and u["spaeter"]["wieder_da"] is False
    assert antwort["spaeter"]["unterhaltungen"][0]["spaeter"] == {"handgriff": h["rundbrief"]["id"], "bis": h["rundbrief"]["bis"],
                                                                  "ohne_antwort": False, "wieder_da": False}
    gezeigt = [n for ids in teile.values() for n in ids] + _ids(antwort["spaeter"]["unterhaltungen"])
    assert sorted(gezeigt) == sorted(f.values())  # nichts verschwindet
    kurz = speicher.bereiche(anzahl=1)
    assert kurz["spaeter"]["zahl"] == 2 and _ids(kurz["spaeter"]["unterhaltungen"]) == [f["rundbrief"]]


def test_zurueckgestellte_zaehlen_in_wartet_auf_dich_nicht_mit(zurueckgestellt):  # AC-4
    speicher, f, _ = zurueckgestellt
    wartend = _ids(speicher.eingang(anzahl=50, wartet=True)["unterhaltungen"])
    assert f["wartet"] not in wartend and f["alt_wartet"] in wartend
    assert not next(u for u in speicher.eingang(anzahl=50)["unterhaltungen"] if u["id"] == f["wartet"])["wartet_auf_dich"]
    heute = speicher.heute()["wartet_auf_mich"]
    assert f["wartet"] not in _ids(heute["unterhaltungen"]) and heute["anzahl"] == 2
    konnektor = _ids(speicher.wartet_auf_mich(anzahl=50, fuer_claude=True)["unterhaltungen"])  # dieselbe Methode wie der Konnektor
    assert f["wartet"] not in konnektor and f["alt_wartet"] in konnektor


def test_rueckkehr_wenn_bis_erreicht_ist(zurueckgestellt):  # AC-5
    speicher, f, h = zurueckgestellt
    speicher.db.execute("UPDATE handgriffe SET bis = ? WHERE id = ?", (_bis(seconds=-1), h["wartet"]["id"]))
    antwort = speicher.bereiche(anzahl=50)
    teile = _einteilung(antwort)
    assert _wo(teile, f["wartet"]) == ["wartet"] and _ids(antwort["spaeter"]["unterhaltungen"]) == [f["rundbrief"]]
    zeile = next(u for u in antwort["wartet"]["unterhaltungen"] if u["id"] == f["wartet"])
    assert zeile["wartet_auf_dich"] is True and zeile["spaeter"]["wieder_da"] is True
    assert f["wartet"] in _ids(speicher.wartet_auf_mich(anzahl=50)["unterhaltungen"])
    assert speicher.heute()["wartet_auf_mich"]["anzahl"] == 3
    # Mit einem späteren jetzt ist auch der Rundbrief wieder da.
    spaeter = speicher.bereiche(anzahl=50, jetzt=_bis(days=3))
    assert spaeter["spaeter"]["zahl"] == 0 and f["rundbrief"] in _einteilung(spaeter)["rundschreiben"]


def test_rueckkehr_bei_neuer_eingehender_nachricht(zurueckgestellt):  # AC-5
    speicher, f, _ = zurueckgestellt
    konto = speicher.unterhaltung(f["rundbrief"])["konto"]["id"]
    _mail(speicher, konto, "buecherei", BUECHEREI, "Neues im Januar", "rundschreiben", _vor(hours=1), nr=2)
    antwort = speicher.bereiche(anzahl=50)
    assert _wo(_einteilung(antwort), f["rundbrief"]) == ["rundschreiben"]
    zeile = next(u for u in antwort["rundschreiben"]["unterhaltungen"] if u["id"] == f["rundbrief"])
    assert zeile["spaeter"]["wieder_da"] is True and _ids(antwort["spaeter"]["unterhaltungen"]) == [f["wartet"]]


def test_ruecknahme_holt_ohne_marke_zurueck(zurueckgestellt):  # AC-7
    speicher, f, h = zurueckgestellt
    speicher.handgriff_zuruecknehmen(h["wartet"]["id"])
    antwort = speicher.bereiche(anzahl=50)
    zeile = next(u for u in antwort["wartet"]["unterhaltungen"] if u["id"] == f["wartet"])
    assert zeile["spaeter"] is None and _ids(antwort["spaeter"]["unterhaltungen"]) == [f["rundbrief"]]


async def test_route_zeigt_den_abschnitt_spaeter(dienst, zurueckgestellt):  # AC-4
    speicher, f, _ = zurueckgestellt
    antwort = await lesen(dienst, "/api/eingang/bereiche?anzahl=50")
    assert antwort["spaeter"]["zahl"] == 2 and _ids(antwort["spaeter"]["unterhaltungen"]) == [f["rundbrief"], f["wartet"]]
    assert antwort == speicher.bereiche(anzahl=50)


async def test_route_rechnet_im_nebenfaden_auf_der_lesekopie(aiohttp_client, tmp_path, monkeypatch):  # #490
    """#490: Die Bereiche brauchten an der Instanz 0,7–0,9 s am Stück; so lange antwortete der Dienst niemandem. Jetzt rechnet sie
    ein Nebenfaden auf einer eigenen Lesekopie (wie der Vorrat seit #414), die nichts schreiben kann. Was der Dienst gerade
    geschrieben hat, steht schon drin, und das Ergebnis ist dasselbe wie im Speicher selbst."""
    import threading

    from inbox.speicher import Speicher
    speicher = Speicher(str(tmp_path / "t.sqlite"))
    mail = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-test", "bezeichnung": "Mail Test"})["id"]
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": ICH[1], "name": ICH[0]})
    aufrufe, echt = [], Speicher.bereiche

    def bereiche(selbst, *a, **k):
        aufrufe.append((selbst is speicher, threading.current_thread() is threading.main_thread(),
                        selbst.db.execute("PRAGMA query_only").fetchone()[0]))
        return echt(selbst, *a, **k)
    monkeypatch.setattr(Speicher, "bereiche", bereiche)
    dienst = await aiohttp_client(app_bauen(Einstellungen(daten=str(tmp_path / "t.sqlite"), schluessel=SCHLUESSEL), speicher))
    try:
        assert _ids((await lesen(dienst, "/api/eingang/bereiche?anzahl=50"))["wartet"]["unterhaltungen"]) == []
        neu = _mail(speicher, mail, "angebot", JONAS, "Angebot Dachstuhl", "direkt", _vor(days=3))
        antwort = await lesen(dienst, "/api/eingang/bereiche?anzahl=50")
        assert _ids(antwort["wartet"]["unterhaltungen"]) == [neu]
        assert aufrufe == [(False, False, 1)] * 2
        assert _einteilung(antwort) == _einteilung(speicher.bereiche(anzahl=50))
    finally:
        await dienst.close()
