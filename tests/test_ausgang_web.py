"""Ausgang in der Web-App: Schnittstellen, Speicher und Texte (Issue #181, Antworten 5b, Teil von #9).

Die Kennungen AC-… verweisen auf docs/specs/fast/ausgang-web.md. Einträge im Ausgang entstehen wie beim Senden über
`ausgang_anlegen`, `ausgang_ergebnis`, `ausgang_ablage` und `entwurf_gesendet`, nie per SQL; nur die Uhr des Speichers
wird beim Anlegen gestellt, damit Reihenfolge und Zeitangaben feststehen. Alle Namen und Adressen sind erfunden.
"""
import hashlib
import itertools
import re
import string
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import pytest

import beispiel
from inbox import abruf_mail, konnektor, texte
from inbox import speicher as speicher_modul
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen, Postfach, SmtpZugang
from inbox.regeln import Fehler
from passkey import ADRESSE, Passkey, Uhr
from postfach import BENUTZER, PASSWORT
from test_dienst import MIT, SCHLUESSEL
from test_dienst_anmeldung import geraet_anlegen, schicken
from test_senden import aufnehmen, rohmail

PAKET = Path(texte.__file__).parent

ERIKA = "erika@example.org"
ERIKA_NAME = "Erika Beispiel"
KONTO = "mail-privat"
BEZEICHNUNG = "Mail Privat"
BETREFF = "Re: Termin am Donnerstag"
TEXT = "Hallo Erika,\n\nDonnerstag um zehn passt mir gut.\n\nViele Grüße\nRobin"
VERBORGEN = ("pruefwert", "einmal_schluessel", "message_id")
FELDER = ("nummer", "zeit", "konto", "an_name", "an_adresse", "betreff", "herkunft", "geaendert", "geraet", "ergebnis",
          "fehlertext", "ablage", "ablage_text", "unterhaltung", "nachricht", "konto_bezeichnung", "unterhaltung_da")


# ---- Daten -------------------------------------------------------------------------------------------------------------

def postfach() -> Postfach:
    """Das Mail-Konto „Mail Privat“ mit Senden (Zugangsdaten erfunden)."""
    return Postfach(kurzname=KONTO, host="imap.example.org", benutzer=BENUTZER, passwort=PASSWORT,
                    adressen=(beispiel.ICH_PRIVAT,), bezeichnung=BEZEICHNUNG,
                    smtp=SmtpZugang(host="smtp.example.org", port=465, benutzer="robin", passwort="geheim-erfunden"))


def erika_mail(speicher, konto, kennung: str = "<e1@example.org>", betreff: str = "Termin am Donnerstag") -> int:
    """Eine eingehende Mail von Erika in einer eigenen Unterhaltung; liefert die Nummer der Nachricht."""
    return aufnehmen(speicher, konto, rohmail(betreff=betreff, kennung=kennung, von=f"{ERIKA_NAME} <{ERIKA}>", references=""))


@contextmanager
def uhr(zeit: str):
    """Stellt die Uhr des Speichers (UTC, JJJJ-MM-TTTHH:MM:SSZ), solange der Block läuft."""
    with patch.object(speicher_modul, "_jetzt", lambda: zeit):
        yield


def pruefwert(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


_SCHLUESSEL = itertools.count(1)


def eintrag(speicher, zeit: str, nachricht: int | None = None, *, text: str | None = None, von: str = "claude",
            herkunft: dict | None = None, geaendert: bool = False, passt: bool = True, betreff: str = BETREFF,
            an_name: str = ERIKA_NAME, an_adresse: str = ERIKA, geraet: str = "iPhone", ergebnis: str = "gesendet",
            fehlertext: str = "", ablage: str = "abgelegt", ablage_text: str = "", konto: str = KONTO) -> dict:
    """Ein Eintrag im Ausgang, wie ihn das Senden schreibt.

    Mit `text` (und `nachricht`) entsteht vorher ein Entwurf von `von` („claude“ oder „ich“), den `entwurf_gesendet`
    mit dem Eintrag verbindet; `passt=False` gibt dem Eintrag einen Prüfwert, der nicht zum Text des Entwurfs passt.
    `zeit` ist die Zeit des Eintrags; die Herkunft eines Entwurfs von Claude trägt ohne Angabe dieselbe Zeit."""
    entwurf = None
    if text is not None:
        entwurf = speicher.entwurf_anlegen(nachricht, text, von, [], [nachricht] if von == "claude" else [])
    if herkunft is None:
        herkunft = {"art": "claude", "zeit": zeit, "belege": [nachricht or 1]} if von == "claude" else {"art": "betreiber"}
    unterhaltung = speicher.nachricht(nachricht)["unterhaltung"] if nachricht else None
    daten = {"einmal_schluessel": f"k-{next(_SCHLUESSEL)}", "konto": konto, "an_name": an_name, "an_adresse": an_adresse,
             "betreff": betreff, "herkunft": herkunft, "geaendert": geaendert, "geraet": geraet,
             "pruefwert": pruefwert(text if text is not None and passt else "anderer Text"),
             "message_id": f"<m{next(_SCHLUESSEL)}@keller.example>", "unterhaltung": unterhaltung, "nachricht": nachricht}
    with uhr(zeit):
        nummer = speicher.ausgang_anlegen(daten)["nummer"]
    if ergebnis != "offen":
        speicher.ausgang_ergebnis(nummer, ergebnis, fehlertext)
    if ergebnis == "gesendet" and ablage != "offen":
        speicher.ausgang_ablage(nummer, ablage, ablage_text)
    if entwurf is not None:
        speicher.entwurf_gesendet(entwurf["id"], nummer)
    return speicher.ausgang_holen(nummer)


def keine_verbindung(zugang):
    """Statt IMAP: Der Abruf scheitert sofort und liest nichts ein."""
    raise OSError("im Test keine Verbindung")


def ausgang_roh(speicher) -> list:
    return [tuple(z) for z in speicher.db.execute("SELECT * FROM ausgang ORDER BY id")]


def code(aufruf, *args, **kw) -> str:
    with pytest.raises(Fehler) as f:
        aufruf(*args, **kw)
    return f.value.code


@pytest.fixture
def bauen(aiohttp_client, speicher):
    """Baut den Dienst mit „Mail Privat“; liefert (Client, Konto, Nummer einer Mail von Erika)."""
    async def dienst():
        client = await aiohttp_client(app_bauen(
            Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE, postfaecher=(postfach(),), mail_takt=3600),
            speicher, verbinden=keine_verbindung, uhr=Uhr()))
        konto = abruf_mail.konto_einrichten(speicher, postfach())
        return client, konto, erika_mail(speicher, konto)
    return dienst


async def sitzung(client) -> str:
    return await geraet_anlegen(client, Passkey(), name="iPhone")


async def holen(client, pfad: str, wert: str | None = None, **mehr):
    return await schicken(client, pfad, sitzung=wert, methode="get", **mehr)


async def vier(speicher, nachricht) -> list[dict]:
    """Vier Einträge; die letzten beiden zur selben Zeit (dann zählt die höhere Nummer als jünger)."""
    return [eintrag(speicher, "2026-12-20T08:00:00Z", von="ich", betreff="Re: Fahrrad"),
            eintrag(speicher, "2026-12-21T08:00:00Z", geaendert=True, betreff="Re: Kuchen"),
            eintrag(speicher, "2026-12-22T08:00:00Z", nachricht, text=TEXT),
            eintrag(speicher, "2026-12-22T08:00:00Z", betreff="Re: Gartenfest")]


# ---- AC-1: Liste --------------------------------------------------------------------------------------------------------

async def test_liste_juengste_zuerst_mit_feldern(bauen, speicher):  # AC-1
    client, _, nachricht = await bauen()
    a, b, c, d = await vier(speicher, nachricht)
    wert = await sitzung(client)
    antwort = await holen(client, "/api/ausgang?anzahl=3", wert)
    assert antwort.status == 200, await antwort.text()
    daten = await antwort.json()
    assert set(daten) == {"ausgang", "weitere"}
    assert daten["weitere"] is True
    liste = daten["ausgang"]
    assert [e["nummer"] for e in liste] == [d["nummer"], c["nummer"], b["nummer"]]
    for e in liste:
        for feld in FELDER:
            assert feld in e, feld
        for feld in (*VERBORGEN, "text"):  # Prüfwert, Einmal-Schlüssel, Message-ID nie; den Text nur am Einzeleintrag
            assert feld not in e, feld
        assert e["konto_bezeichnung"] == BEZEICHNUNG
    mit_unterhaltung = next(e for e in liste if e["nummer"] == c["nummer"])
    assert mit_unterhaltung["unterhaltung_da"] is True
    assert mit_unterhaltung["unterhaltung"] == speicher.nachricht(nachricht)["unterhaltung"]
    assert mit_unterhaltung["nachricht"] == nachricht
    assert next(e for e in liste if e["nummer"] == d["nummer"])["unterhaltung_da"] is False  # ohne Unterhaltung gesendet
    # Die übrigen Felder sind die des Speichers.
    for e in liste:
        gespeichert = speicher.ausgang_holen(e["nummer"])
        for feld in FELDER[:15]:
            assert e[feld] == gespeichert[feld], feld


async def test_liste_ohne_anzahl_und_ohne_weitere(bauen, speicher):  # AC-1
    client, _, nachricht = await bauen()
    a, b, c, d = await vier(speicher, nachricht)
    wert = await sitzung(client)
    for pfad in ("/api/ausgang", "/api/ausgang?anzahl=4", "/api/ausgang?anzahl=200"):
        antwort = await holen(client, pfad, wert)
        assert antwort.status == 200, (pfad, await antwort.text())
        daten = await antwort.json()
        assert [e["nummer"] for e in daten["ausgang"]] == [d["nummer"], c["nummer"], b["nummer"], a["nummer"]], pfad
        assert daten["weitere"] is False, pfad


async def test_liste_leer(bauen, speicher):  # AC-1
    client, _, _ = await bauen()
    antwort = await holen(client, "/api/ausgang", await sitzung(client))
    assert antwort.status == 200, await antwort.text()
    assert await antwort.json() == {"ausgang": [], "weitere": False}


@pytest.mark.parametrize("anzahl", ["0", "201", "x", "-1", "3.5", ""])
async def test_liste_falsche_anzahl(bauen, speicher, anzahl):  # AC-1
    client, _, nachricht = await bauen()
    await vier(speicher, nachricht)
    antwort = await holen(client, f"/api/ausgang?anzahl={anzahl}", await sitzung(client))
    assert antwort.status == 400, (anzahl, antwort.status)


# ---- AC-2: Einzeleintrag mit Text ---------------------------------------------------------------------------------------

async def test_eintrag_traegt_den_text_des_entwurfs(bauen, speicher):  # AC-2
    client, _, nachricht = await bauen()
    e = eintrag(speicher, "2026-12-22T08:00:00Z", nachricht, text=TEXT)
    wert = await sitzung(client)
    antwort = await holen(client, f"/api/ausgang/{e['nummer']}", wert)
    assert antwort.status == 200, await antwort.text()
    daten = await antwort.json()
    assert set(daten) == {"ausgang"}
    x = daten["ausgang"]
    assert x["text"] == TEXT
    assert x["konto_bezeichnung"] == BEZEICHNUNG and x["unterhaltung_da"] is True
    for feld in VERBORGEN:
        assert feld not in x, feld
    for feld in FELDER[:15]:
        assert x[feld] == e[feld], feld


async def test_text_auch_aus_einem_entwurf_des_betreibers(bauen, speicher):  # AC-2
    client, _, nachricht = await bauen()
    eigen = "Liebe Erika,\n\nich bringe den Kuchen mit.\n\nRobin"
    e = eintrag(speicher, "2026-12-22T08:00:00Z", nachricht, text=eigen, von="ich")
    antwort = await holen(client, f"/api/ausgang/{e['nummer']}", await sitzung(client))
    assert antwort.status == 200, await antwort.text()
    assert (await antwort.json())["ausgang"]["text"] == eigen


async def test_ohne_entwurf_oder_mit_fremdem_pruefwert_kein_text(bauen, speicher):  # AC-2
    client, _, nachricht = await bauen()
    ohne = eintrag(speicher, "2026-12-21T08:00:00Z", nachricht)  # Senden über die Schnittstelle ohne Entwurf
    fremd = eintrag(speicher, "2026-12-22T08:00:00Z", nachricht, text=TEXT, passt=False)
    assert speicher.db.execute("SELECT COUNT(*) FROM entwuerfe WHERE ausgang_id = ?", (fremd["nummer"],)).fetchone()[0] == 1
    wert = await sitzung(client)
    for e in (ohne, fremd):
        antwort = await holen(client, f"/api/ausgang/{e['nummer']}", wert)
        assert antwort.status == 200, await antwort.text()
        x = (await antwort.json())["ausgang"]
        assert x["text"] == "", e["nummer"]
        assert x["nummer"] == e["nummer"]


async def test_unbekannte_und_ungueltige_nummer(bauen, speicher):  # AC-2
    client, _, nachricht = await bauen()
    e = eintrag(speicher, "2026-12-22T08:00:00Z", nachricht)
    wert = await sitzung(client)
    unbekannt = await holen(client, f"/api/ausgang/{e['nummer'] + 100}", wert)
    assert unbekannt.status == 404
    assert (await unbekannt.json())["fehler"] == "unbekannt"
    for falsch in ("abc", "1x", "-1"):
        antwort = await holen(client, f"/api/ausgang/{falsch}", wert)
        assert antwort.status == 400, (falsch, antwort.status)


# ---- AC-3: Zugang, Methode, Claude --------------------------------------------------------------------------------------

async def test_nur_mit_sitzung_und_nur_lesen(bauen, speicher):  # AC-3
    client, _, nachricht = await bauen()
    e = eintrag(speicher, "2026-12-22T08:00:00Z", nachricht, text=TEXT)
    eintrag(speicher, "2026-12-23T08:00:00Z", ergebnis="fehler", fehlertext="Verbindung abgebrochen")
    vorher = ausgang_roh(speicher)
    _, konnektor_schluessel = speicher.zugang_anlegen("schluessel", "Claude Code am iMac")
    pfade = ("/api/ausgang", "/api/ausgang?anzahl=3", f"/api/ausgang/{e['nummer']}")
    for pfad in pfade:
        ohne = await holen(client, pfad)
        assert ohne.status == 401, (pfad, ohne.status)
        assert (await ohne.json())["fehler"] == "anmeldung"
        for koepfe in (MIT, {"Authorization": "Bearer " + konnektor_schluessel}):
            mit = await holen(client, pfad, koepfe=koepfe)
            assert mit.status in (401, 403), (pfad, mit.status)
            assert (await mit.json())["fehler"] in ("anmeldung", "nur_sitzung")
    wert = await sitzung(client)
    for pfad in pfade:  # Gegenprobe: abgelehnt wurde der Zugang, nicht die Route
        assert (await holen(client, pfad, wert)).status == 200, pfad
        for methode in ("post", "put", "delete", "patch"):
            antwort = await schicken(client, pfad, {}, sitzung=wert, methode=methode)
            assert antwort.status == 405, (pfad, methode, antwort.status)
    assert ausgang_roh(speicher) == vorher  # Zahl und Inhalt der Zeilen gleich


def test_fuer_claude_gibt_es_den_ausgang_nicht(speicher):  # AC-3
    e = eintrag(speicher, "2026-12-22T08:00:00Z")
    vorher = ausgang_roh(speicher)
    assert code(speicher.ausgang_liste, fuer_claude=True) == "nur_ich"
    assert code(speicher.ausgang_holen, e["nummer"], fuer_claude=True) == "nur_ich"
    liste = speicher.ausgang_liste()
    liste = liste["ausgang"] if isinstance(liste, dict) else liste
    assert [x["nummer"] for x in liste] == [e["nummer"]]  # der Betreiber sieht ihn
    assert ausgang_roh(speicher) == vorher


def test_konnektor_kennt_kein_werkzeug_fuer_den_ausgang():  # AC-3
    assert not [n for n in konnektor.WERKZEUGE if "ausgang" in n.lower() or "outbox" in n.lower()]
    quelltext = (PAKET / "konnektor.py").read_text(encoding="utf-8")
    assert "ausgang_liste" not in quelltext and "ausgang_holen" not in quelltext


# ---- AC-4: Konto oder Unterhaltung gelöscht -----------------------------------------------------------------------------

async def test_geloeschtes_konto_und_unterhaltung(bauen, speicher):  # AC-4
    client, konto, nachricht = await bauen()
    e = eintrag(speicher, "2026-12-22T08:00:00Z", nachricht)
    wert = await sitzung(client)
    antwort = await holen(client, f"/api/ausgang/{e['nummer']}", wert)
    assert antwort.status == 200, await antwort.text()
    vorher = (await antwort.json())["ausgang"]
    assert vorher["konto_bezeichnung"] == BEZEICHNUNG and vorher["unterhaltung_da"] is True
    db = speicher.db
    db.execute("DELETE FROM unterhaltungen WHERE id = ?", (e["unterhaltung"],))
    db.execute("DELETE FROM konten WHERE id = ?", (konto,))
    einzel = await holen(client, f"/api/ausgang/{e['nummer']}", wert)
    assert einzel.status == 200, await einzel.text()
    x = (await einzel.json())["ausgang"]
    assert x["konto_bezeichnung"] == KONTO  # der gespeicherte Kurzname
    assert x["unterhaltung_da"] is False
    assert x["betreff"] == BETREFF and x["an_adresse"] == ERIKA
    liste = (await (await holen(client, "/api/ausgang", wert)).json())["ausgang"]
    assert [(y["nummer"], y["konto_bezeichnung"], y["unterhaltung_da"]) for y in liste] == [(e["nummer"], KONTO, False)]


# ---- AC-5: Texte --------------------------------------------------------------------------------------------------------

def platzhalter(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def vorlage(text: str) -> re.Pattern:
    """Ein Katalogtext als Muster: jeder Platzhalter steht für beliebigen Text."""
    teile = re.split(r"\{[a-z_]+\}", text)
    return re.compile(".+".join(re.escape(t) for t in teile))


# Wörtlich freigegeben (PO, 24.12.2026); Texte mit Beispielwerten stehen als Vorlage im Katalog.
FREIGEGEBEN = ("Ausgang", "Entwurf von Claude, unverändert gesendet", "von dir geschrieben",
               "Entwurf von Claude, von dir geändert", "Ganzen Ausgang ansehen", "Gesendet heute 09:44", "Entwurf",
               "von Claude, heute 07:05, gestützt auf 1 Nachricht", "Vor dem Senden geändert", "Gesendet",
               "von dir, auf iPhone, heute 09:44", "Ergebnis", "vom Mail-Server angenommen · Kopie in „Gesendet“",
               "Zur Unterhaltung")
# Vom Tech Lead ergänzt (Spec, Abschnitt „Neue Texte“), mit Beispielwerten.
ERGAENZT = ("ja", "nein", "Begonnen heute 09:44", "von Claude, heute 07:05, gestützt auf 2 Nachrichten",
            "vom Mail-Server angenommen", "vom Mail-Server angenommen · Kopie in „Gesendet“ fehlt: Ordner voll",
            "vom Mail-Server angenommen · Kopie in „Gesendet“ nicht bestätigt",
            "vom Mail-Server abgelehnt: Postfach unbekannt", "nur an einen Teil der Empfänger: Postfach unbekannt",
            "nicht gesendet: Verbindung abgebrochen", "wird gesendet oder brach ab", "Noch nichts gesendet.",
            "Es werden die letzten 200 Sendungen gezeigt.")


def _ausgang_texte(katalog: dict) -> dict:
    return {s: w for s, w in katalog.items() if s.startswith("web.ausgang.") or s == "web.antwort.ausgang_ansehen"}


def test_kataloge_gleiche_schluessel_und_platzhalter():  # AC-5
    de, en = (_ausgang_texte(texte.KATALOGE[s]) for s in ("de", "en"))
    assert "web.antwort.ausgang_ansehen" in de
    assert [s for s in de if s.startswith("web.ausgang.")], "keine Texte web.ausgang.*"
    assert set(de) == set(en)
    for schluessel in de:
        assert de[schluessel].strip() and en[schluessel].strip(), schluessel
        assert platzhalter(de[schluessel]) == platzhalter(en[schluessel]), schluessel
    assert de["web.antwort.ausgang_ansehen"] == "Ausgang ansehen"


@pytest.mark.parametrize("beispieltext", FREIGEGEBEN + ERGAENZT)
def test_deutsche_texte_stehen_im_katalog(beispieltext):  # AC-5
    de = _ausgang_texte(texte.KATALOGE["de"])
    assert any(vorlage(w).fullmatch(beispieltext) and (w == beispieltext or "{" in w) for w in de.values()), beispieltext


def test_freigegebene_texte_woertlich():  # AC-5 (ohne Beispielwerte: genau so, nicht nur als Muster)
    werte = set(_ausgang_texte(texte.KATALOGE["de"]).values())
    for wortlaut in ("Ausgang", "Entwurf von Claude, unverändert gesendet", "von dir geschrieben",
                     "Entwurf von Claude, von dir geändert", "Ganzen Ausgang ansehen", "Entwurf", "Vor dem Senden geändert",
                     "Gesendet", "Ergebnis", "vom Mail-Server angenommen · Kopie in „Gesendet“", "Zur Unterhaltung",
                     "Ausgang ansehen", "Noch nichts gesendet.", "Es werden die letzten 200 Sendungen gezeigt."):
        assert wortlaut in werte, wortlaut


def test_app_js_ohne_sichtbaren_text():  # AC-5
    app = re.sub(r"^\s*//.*$", "", (PAKET / "oberflaeche" / "app.js").read_text(encoding="utf-8"), flags=re.M)  # ohne Kommentare
    assert "web.ausgang." in app  # die Seite benutzt die Texte
    for sprache in ("de", "en"):
        for schluessel, wert in _ausgang_texte(texte.KATALOGE[sprache]).items():
            if len(wert) > 8:  # kurze Wörter wie „Ausgang“ oder „ja“ prüft nur der Katalog
                for stueck in re.split(r"\{[a-z_]+\}", wert):
                    if len(stueck.strip()) > 8:
                        assert stueck.strip() not in app, (sprache, schluessel, stueck)
