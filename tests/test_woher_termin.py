"""Woher kenne ich die Teilnehmer? Erster Kontakt am Termin zeigen (Issue #235, Paket 1,
docs/specs/feature/intro-herkunft.md, Tests 1 bis 10). Baut auf „Woher du sie kennst“ (#69) auf. Alle Daten sind erfunden."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from inbox import morgen, texte
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler
from test_oberflaeche import BROWSER, HANDY, dienst, seite  # noqa: F401 – dienst ist eine Fixture

ICH = {"art": "mail", "wert": "robin@keller.example", "name": "Robin Keller"}
JONAS = {"art": "mail", "wert": "jonas.beispiel@beispiel.de", "name": "Jonas Beispiel"}
LENA = {"art": "mail", "wert": "lena.muster@beispiel.de", "name": "Lena Muster"}
TAG = "2027-01-07"
JETZT = "2027-01-07T07:00:00Z"


def _iso(zeit: datetime) -> str:
    return zeit.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _vor(tage: float) -> str:
    return _iso(datetime.now(timezone.utc) - timedelta(days=tage))


class Welt:
    """Ein Postfach und ein Kalender mit eigener Adresse; Nachrichten, Personen und Termine entstehen nach Bedarf."""

    def __init__(self, s):
        self.s, self.nr = s, 0
        self.post = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-a", "bezeichnung": "Mail A"})["id"]
        self.kalender = s.konto_anlegen({"kanal": "kalender", "kurzname": "kal-a", "bezeichnung": "Kalender A"})["id"]
        s.eigene_kennung_anlegen(ICH)

    def mail(self, unterhaltung, von, an, zeit, konto=None):
        self.nr += 1
        return self.s.rohnachricht_aufnehmen(konto or self.post, {
            "kennung": f"<m{self.nr}@beispiel.de>", "unterhaltung": {"kennung": unterhaltung, "titel": "Hoffest", "art": "direkt"},
            "zeit": zeit, "von": von, "an": an, "betreff": "Hoffest", "text": "Bis bald."})["nachricht"]

    def termin(self, kennung, beginn, teilnehmer, konto=None, **kw):
        ende = _iso(datetime.fromisoformat(beginn.replace("Z", "+00:00")) + timedelta(hours=1))
        ergebnis = self.s.termin_aufnehmen(konto or self.kalender, {
            "kennung": kennung + "@kalender.beispiel.de", "titel": "Termin " + kennung, "beginn": beginn, "ende": ende,
            "teilnehmer": teilnehmer, **kw})
        assert ergebnis["aufgenommen"]
        return ergebnis["termin"]

    def person(self, wert):
        return next(p["id"] for p in self.s.personen() if any(k["wert"] == wert for k in p["kennungen"]))


@pytest.fixture
def welt(speicher):
    return Welt(speicher)


@pytest.fixture
def jonas(welt):
    """Jonas Beispiel mit einer Mail an den Betreiber und einem Termin am TAG (Herkunft unbekannt): (Welt, Person, Mail, Termin)."""
    mail = welt.mail("d-jonas", JONAS, [ICH], "2026-11-03T09:00:00Z")
    termin = welt.termin("kennenlernen", TAG + "T09:00:00Z", [ICH, JONAS])
    return welt, welt.person(JONAS["wert"]), mail, termin


def _aus_heute(s, termin):
    return next(x for x in s.heute(tag=TAG, jetzt=JETZT)["termine"]["heute"] if x["id"] == termin)


def _aus_termine(s, termin):
    return next(x for x in s.termine(von=TAG, bis=TAG) if x["id"] == termin)


# ---- Woher der Teilnehmer am Termin (AC-1) ---------------------------------------------------------------------------

def test_1_termin_zeigt_woher_des_externen_teilnehmers(jonas):
    """Test 1 (AC-1): Termin mit Jonas (extern) und geltendem Woher-Text: heute und termine enthalten teilnehmer_woher
    mit Person, Name, Text und Herkunft."""
    welt, nr, mail, termin = jonas
    welt.s.woher_schreiben(nr, "Intro durch Lena Muster: Ihr kennt euch vom Hoffest.", [mail])
    erwartet = [{"person": nr, "name": "Jonas Beispiel", "text": "Intro durch Lena Muster: Ihr kennt euch vom Hoffest.",
                 "herkunft": "claude"}]
    assert _aus_heute(welt.s, termin)["herkunft_stufe"] == "unbekannt"
    assert _aus_heute(welt.s, termin)["teilnehmer_woher"] == erwartet
    assert _aus_termine(welt.s, termin)["teilnehmer_woher"] == erwartet


def test_2_ohne_woher_text_ist_die_liste_leer(jonas):
    """Test 2 (AC-1): Jonas ohne Woher-Text: teilnehmer_woher ist leer."""
    welt, _, _, termin = jonas
    assert _aus_heute(welt.s, termin)["teilnehmer_woher"] == []
    assert _aus_termine(welt.s, termin)["teilnehmer_woher"] == []


def test_3_eigene_teilnehmer_erscheinen_nie(jonas):
    """Test 3 (AC-1): der Betreiber selbst (eigene Kennung) steht nie in teilnehmer_woher, auch nicht ohne Text bei
    den anderen; nur Jonas mit seinem Text erscheint."""
    welt, nr, mail, termin = jonas
    nur_ich = welt.termin("nur-ich", TAG + "T11:00:00Z", [ICH, {"art": "mail", "wert": "lena.muster@beispiel.de"}])
    welt.s.woher_setzen(nr, "Nachbar vom Hof.")
    mit_jonas = _aus_termine(welt.s, termin)["teilnehmer_woher"]
    assert [w["person"] for w in mit_jonas] == [nr]
    assert all(w["name"] != ICH["name"] for w in mit_jonas)
    assert _aus_termine(welt.s, nur_ich)["teilnehmer_woher"] == []


# ---- Reihenfolge für Claude (AC-2, AC-3) -----------------------------------------------------------------------------

@pytest.fixture
def zwanzig(welt):
    """20 Personen ohne Woher-Text, erster Kontakt vor 100 + i Tagen, letzter vor 8 + i Tagen (bisherige Reihenfolge:
    Person 0 zuerst): (Welt, {i: Person}, {i: Kennung})."""
    nummern, kennungen = {}, {}
    for i in range(20):
        k = {"art": "mail", "wert": f"person{i}@beispiel.de", "name": f"Person {i:02d}"}
        welt.mail(f"p{i}", k, [ICH], _vor(100 + i))
        welt.mail(f"p{i}", k, [ICH], _vor(8 + i))
        nummern[i], kennungen[i] = welt.person(k["wert"]), {"art": "mail", "wert": k["wert"]}
    return welt, nummern, kennungen


def test_4_personen_mit_bevorstehendem_termin_zuerst(zwanzig):
    """Test 4 (AC-2): die Personen mit Termin morgen und in drei Wochen stehen vorn (früherer zuerst), abgesagte und
    vergangene Termine zählen nicht; danach die bisherige Reihenfolge; höchstens 15; je Person das Feld termin."""
    welt, p, k = zwanzig
    jetzt = datetime.now(timezone.utc).replace(microsecond=0)
    morgen_beginn, spaeter_beginn = _iso(jetzt + timedelta(days=1)), _iso(jetzt + timedelta(days=21))
    morgen_termin = welt.termin("morgen", morgen_beginn, [ICH, k[10]])
    spaeter_termin = welt.termin("spaeter", spaeter_beginn, [ICH, k[5]])
    welt.termin("abgesagt", _iso(jetzt + timedelta(days=2)), [ICH, k[0]], abgesagt=True)
    welt.termin("vergangen", _iso(jetzt - timedelta(days=2)), [ICH, k[1]])

    for fuer_claude in (True, False):
        liste = welt.s.ohne_woher(fuer_claude=fuer_claude)
        assert len(liste) == 15
        assert [x["id"] for x in liste[:2]] == [p[10], p[5]]
        assert [x["id"] for x in liste[2:]] == [p[i] for i in (0, 1, 2, 3, 4, 6, 7, 8, 9, 11, 12, 13, 14)]
        assert liste[0]["termin"] == {"id": morgen_termin, "beginn": morgen_beginn}
        assert liste[1]["termin"] == {"id": spaeter_termin, "beginn": spaeter_beginn}
        assert all(x["termin"] is None for x in liste[2:])


def test_5_nicht_fuer_claude_bleibt_draussen(zwanzig):
    """Test 5 (AC-3): eine Person mit Termin und „Nicht für Claude“ fehlt in ohne_woher(fuer_claude=True); ein Termin
    nur in einem Kalender „Nicht für Claude“ gibt für Claude keinen Vorrang und wird nicht genannt."""
    welt, p, k = zwanzig
    jetzt = datetime.now(timezone.utc).replace(microsecond=0)
    welt.termin("gesperrt", _iso(jetzt + timedelta(days=1)), [ICH, k[12]])
    welt.s.person_aendern(p[12], {"nicht_fuer_claude": True})
    heimlich = welt.s.konto_anlegen({"kanal": "kalender", "kurzname": "kal-b", "bezeichnung": "Kalender B",
                                     "nicht_fuer_claude": True})["id"]
    welt.termin("verborgen", _iso(jetzt + timedelta(days=3)), [ICH, k[13]], konto=heimlich)

    fuer_claude = welt.s.ohne_woher(fuer_claude=True)
    assert p[12] not in [x["id"] for x in fuer_claude]
    assert fuer_claude[0]["id"] != p[13] and all(x["termin"] is None for x in fuer_claude)
    fuer_mich = welt.s.ohne_woher()
    assert [x["id"] for x in fuer_mich[:2]] == [p[12], p[13]]  # für den Betreiber zählen beide Termine


# ---- Betreiber-Text bleibt (AC-4) ------------------------------------------------------------------------------------

def test_6_betreiber_text_bleibt_und_steht_am_termin(jonas):
    """Test 6 (AC-4, #69 unverändert): gegen einen geltenden Betreiber-Text lehnt woher_schreiben von Claude mit
    schon_da ab; der Termin zeigt den Betreiber-Text mit Herkunft ich."""
    welt, nr, mail, termin = jonas
    welt.s.woher_setzen(nr, "Nachbar vom Hof.")
    with pytest.raises(Fehler, match="^schon_da$"):
        welt.s.woher_schreiben(nr, "Intro durch Lena Muster.", [mail])
    assert _aus_termine(welt.s, termin)["teilnehmer_woher"] == [
        {"person": nr, "name": "Jonas Beispiel", "text": "Nachbar vom Hof.", "herkunft": "ich"}]


# ---- Konnektor nennt den Termin (AC-2) -------------------------------------------------------------------------------

async def test_7_konnektor_nennt_den_termin_der_person(aiohttp_client, welt):
    """Test 7 (AC-2): offenes_lesen (wer=ohne_woher) nennt bei einer Person mit Termin dessen Beginn in ihrer Zeile."""
    s = welt.s
    welt.mail("d-jonas", JONAS, [ICH], _vor(30))
    welt.mail("d-lena", LENA, [ICH], _vor(20))
    beginn = _iso(datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=2))
    welt.termin("kennenlernen", beginn, [ICH, {"art": "mail", "wert": JONAS["wert"]}])
    jonas, lena = welt.person(JONAS["wert"]), welt.person(LENA["wert"])
    _, schluessel = s.zugang_anlegen("schluessel", "Claude Code am iMac")
    client = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel="beispiel-schluessel-fuer-tests"), s))
    antwort = await client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                              "params": {"name": "offenes_lesen", "arguments": {"wer": "ohne_woher"}}},
                                headers={"Authorization": "Bearer " + schluessel})
    ergebnis = (await antwort.json())["result"]
    text = "\n".join(x["text"] for x in ergebnis["content"])
    assert not ergebnis.get("isError"), text
    zeilen = text.split("\n")
    zeile_jonas = next(z for z in zeilen if texte.text("de", "konnektor.person_kopf", nummer=jonas) in z)
    zeile_lena = next(z for z in zeilen if texte.text("de", "konnektor.person_kopf", nummer=lena) in z)
    assert zeilen.index(zeile_jonas) < zeilen.index(zeile_lena)  # Termin-Vorrang, obwohl Lena neuer ist
    assert beginn in zeile_jonas
    assert beginn not in zeile_lena


# ---- Auftrag der Morgen-Sitzung (AC-5) -------------------------------------------------------------------------------

def test_8_auftrag_termin_zuerst_und_intro_durch_mit_beleg():
    """Test 8 (AC-5): der Woher-Teil des Auftrags verlangt Personen mit Termin zuerst und eine Vorstellung als
    „Intro durch <Name>“ mit der Vorstellungs-Mail als Beleg."""
    auftrag = morgen._AUFTRAG
    woher_teil = auftrag[auftrag.index("ohne_woher"):]
    assert "Termin" in woher_teil and "zuerst" in woher_teil
    assert "Intro durch" in woher_teil
    assert "Vorstellung" in woher_teil and "Beleg" in woher_teil
    for anweisung in (morgen.ANWEISUNG, morgen.ANWEISUNG_ANTWORTEN):
        assert "Intro durch" in anweisung


# ---- Seite „Heute“ im Browser (AC-1, AC-6) ---------------------------------------------------------------------------

@pytest.fixture
def monat(speicher):
    """Für den Dienst des Browser-Tests: leerer Speicher, die Tests legen ihre Daten selbst an."""
    return speicher, {}


@pytest.mark.parametrize("browser", BROWSER)
async def test_9_heute_zeigt_woher_nur_bei_unbekannter_herkunft(dienst, monat, browser):
    """Test 9 (AC-1, AC-6): auf „Heute“ steht unter dem Termin ohne Herkunft die Zeile „Woher: …“ mit Name und Text
    (bei mehreren „+N“); beim Termin mit sicherer Herkunft steht sie nicht da."""
    speicher, _ = monat
    welt = Welt(speicher)
    mail = welt.mail("d-jonas", JONAS, [ICH], "2026-11-03T09:00:00Z")
    lena_mail = welt.mail("d-lena", LENA, [ICH], "2026-11-04T09:00:00Z")
    jonas, lena = welt.person(JONAS["wert"]), welt.person(LENA["wert"])
    speicher.woher_schreiben(jonas, "Intro durch Lena Muster.", [mail])
    speicher.woher_setzen(lena, "Vom Hoffest.")
    vierzehn = datetime.now(ZoneInfo("Europe/Berlin")).replace(hour=14, minute=0, second=0, microsecond=0)
    nur_jonas = {"art": "mail", "wert": JONAS["wert"]}
    welt.termin("a-unbekannt", _iso(vierzehn), [ICH, nur_jonas])
    sicher = welt.termin("b-sicher", _iso(vierzehn + timedelta(hours=1)), [ICH, nur_jonas])
    welt.termin("c-zwei", _iso(vierzehn + timedelta(hours=2)), [ICH, nur_jonas, {"art": "mail", "wert": LENA["wert"]}])
    speicher.db.execute("INSERT INTO herkunft (termin_id, nachricht_id, stufe, grundlage, wer, am)"
                        " VALUES (?, ?, 'sicher', 'einladung', 'dienst', '2026-12-24T07:00:00Z')", (sicher, lena_mail))
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.locator(".termine .termin").first.wait_for()
        zeilen = [" ".join(z.split()) for z in await s.locator(".termine .termin").all_inner_texts()]
        assert len(zeilen) == 3
        assert "Woher" in zeilen[0] and "Jonas Beispiel" in zeilen[0] and "Intro durch Lena Muster." in zeilen[0]
        assert "Woher" not in zeilen[1] and "Intro durch" not in zeilen[1]
        assert "Woher" in zeilen[2] and "Jonas Beispiel" in zeilen[2] and "+1" in zeilen[2]


# ---- Textkataloge (AC-6) ---------------------------------------------------------------------------------------------

def test_10_neuer_text_in_beiden_katalogen():
    """Test 10 (AC-6): die Zeile „Woher: <Name>: <Text>“ steht im deutschen und englischen Katalog
    (Schlüssel web.heute.woher, Platzhalter name und text)."""
    de, en = texte.KATALOGE["de"], texte.KATALOGE["en"]
    assert "web.heute.woher" in de and "web.heute.woher" in en
    for katalog in (de, en):
        assert "{name}" in katalog["web.heute.woher"] and "{text}" in katalog["web.heute.woher"]
    assert de["web.heute.woher"].startswith("Woher")
    assert set(de) == set(en)
