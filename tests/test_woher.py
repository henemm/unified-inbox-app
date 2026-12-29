"""„Woher du sie kennst“ (#69, docs/specs/fast/woher-du-sie-kennst.md): Nulllinie des ersten Kontakts, Woher-Text von
Claude (einmalig, mit Beleg) oder vom Betreiber, Auswahl für die Morgen-Sitzung. Alle Daten sind erfunden."""
from datetime import datetime, timedelta, timezone

import pytest

from inbox import konnektor, morgen, texte
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler

SCHLUESSEL = "beispiel-schluessel-fuer-tests"
MIT = {"Authorization": f"Bearer {SCHLUESSEL}"}
ICH = {"art": "mail", "wert": "robin@keller.example"}
IDA = {"art": "mail", "wert": "ida.sommer@lindenhof.example", "name": "Ida Sommer"}
BEN = {"art": "mail", "wert": "ben.wolf@lindenhof.example", "name": "Ben Wolf"}
OLE = {"art": "mail", "wert": "ole.berg@hafen.example", "name": "Ole Berg"}


def fehler(code):
    return pytest.raises(Fehler, match=f"^{code}$")


class Welt:
    """Ein Postfach mit eigener Adresse; Nachrichten und Personen entstehen nach Bedarf."""

    def __init__(self, s):
        self.s, self.nr = s, 0
        self.post = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-a", "bezeichnung": "Mail A"})["id"]
        s.eigene_kennung_anlegen(ICH)

    def mail(self, unterhaltung, von, an, zeit, art="direkt", konto=None):
        self.nr += 1
        return self.s.rohnachricht_aufnehmen(konto or self.post, {
            "kennung": f"<m{self.nr}@lindenhof.example>", "unterhaltung": {"kennung": unterhaltung, "titel": "Hoffest", "art": art},
            "zeit": zeit, "von": von, "an": an, "betreff": "Hoffest", "text": "Bis bald."})["nachricht"]

    def person(self, wert):
        return next(p["id"] for p in self.s.personen() if any(k["wert"] == wert for k in p["kennungen"]))


@pytest.fixture
def welt(speicher):
    return Welt(speicher)


# ---- Nulllinie (AC-1, AC-2) -------------------------------------------------------------------------------------------

def test_ac1_erster_kontakt_von_der_person_per_mail(welt):
    """AC-1: älteste Nachricht der direkten Unterhaltung, von ihr geschrieben: Zeit, Kanal mail, Nachricht, wer = person."""
    erste = welt.mail("d1", IDA, [ICH], "2026-03-01T09:00:00+01:00")
    welt.mail("d1", ICH, [IDA], "2026-03-02T09:00:00+01:00")
    erster = welt.s.person(welt.person(IDA["wert"]))["woher"]["erster"]
    assert erster == {"zeit": "2026-03-01T08:00:00Z", "kanal": "mail", "nachricht": erste, "wer": "person"}


def test_ac1_hat_der_betreiber_zuerst_geschrieben_steht_ich(welt):
    """AC-1: hat der Betreiber zuerst geschrieben, steht wer = ich; kontakt bleibt wie bisher."""
    erste = welt.mail("d1", ICH, [IDA], "2026-03-01T09:00:00+01:00")
    welt.mail("d1", IDA, [ICH], "2026-03-02T09:00:00+01:00")
    p = welt.s.person(welt.person(IDA["wert"]))
    assert p["woher"]["erster"] == {"zeit": "2026-03-01T08:00:00Z", "kanal": "mail", "nachricht": erste, "wer": "ich"}
    assert p["kontakt"]["erster"] == "2026-03-01T08:00:00Z" and p["kontakt"]["letzter"] == "2026-03-02T08:00:00Z"


def test_ac2_in_der_gruppe_zaehlt_nur_ihre_eigene_nachricht(welt):
    """AC-2: nur in einer Gruppe, in der andere vor ihr schrieben: erster ist ihre eigene älteste Nachricht dort."""
    s = welt.s
    gruppe = s.gruppe_melden(welt.post, {"kennung": "g1", "titel": "Hoffest"})["id"]
    s.gruppe_waehlen(gruppe, True)
    welt.mail("g1", BEN, [ICH, IDA], "2026-03-01T09:00:00+01:00", art="gruppe")
    eigene = welt.mail("g1", IDA, [ICH, BEN], "2026-03-03T09:00:00+01:00", art="gruppe")
    welt.mail("g1", IDA, [ICH, BEN], "2026-03-04T09:00:00+01:00", art="gruppe")
    erster = s.person(welt.person(IDA["wert"]))["woher"]["erster"]
    assert erster == {"zeit": "2026-03-03T08:00:00Z", "kanal": "mail", "nachricht": eigene, "wer": "person"}


def test_ac2_ohne_nachricht_bleibt_erster_leer_auch_mit_termin(welt):
    """AC-2: ohne jede Nachricht ist erster leer, auch wenn es gemeinsame Termine gibt (Termine zählen nicht)."""
    s = welt.s
    lea = s.person_anlegen({"name": "Lea Kern", "kennungen": [{"art": "mail", "wert": "lea.kern@hafen.example"}]})["id"]
    kalender = s.konto_anlegen({"kanal": "kalender", "kurzname": "kal-a", "bezeichnung": "Kalender A"})["id"]
    s.termin_aufnehmen(kalender, {"kennung": "hoffest-1", "titel": "Hoffest", "beginn": "2026-02-20T15:00:00+01:00",
                                  "teilnehmer": [ICH, {"art": "mail", "wert": "lea.kern@hafen.example"}]})
    woher = s.person(lea)["woher"]
    assert woher == {"erster": None, "text": None, "herkunft": None, "id": None, "belege": [], "beleg_verweise": []}  # #638: Verweise für das Blatt


# ---- Claude schreibt (AC-3 bis AC-5) ----------------------------------------------------------------------------------

@pytest.fixture
def ida(welt):
    """Ida Sommer mit drei Nachrichten in einer direkten Unterhaltung: (Welt, Person, [Nachrichten])."""
    nachrichten = [welt.mail("d1", IDA, [ICH], f"2026-03-0{i}T09:00:00+01:00") for i in (1, 2, 3)]
    return welt, welt.person(IDA["wert"]), nachrichten


def test_ac3_claude_schreibt_mit_sichtbarem_beleg_und_der_text_gilt_sofort(ida):
    """AC-3: woher_schreiben mit Text und sichtbarer Nachricht: gilt sofort mit Herkunft claude und Beleg."""
    welt, nr, n = ida
    welt.s.woher_schreiben(nr, "Ihr kennt euch vom Hoffest 2024.", [n[0]])
    woher = welt.s.person(nr)["woher"]
    assert (woher["text"], woher["herkunft"]) == ("Ihr kennt euch vom Hoffest 2024.", "claude")
    assert woher["belege"] == [{"id": n[0], "zeit": "2026-03-01T08:00:00Z", "unterhaltung": 1}]
    assert isinstance(woher["id"], int)
    assert welt.s.person(nr, fuer_claude=True)["woher"]["text"] == "Ihr kennt euch vom Hoffest 2024."


def test_ac3_ohne_beleg_oder_mit_unsichtbarer_nachricht_lehnt_der_dienst_ab(ida):
    """AC-3: ohne Beleg oder mit einer Nachricht, die Claude nicht sehen darf, nimmt der Dienst nichts an."""
    welt, nr, n = ida
    heimlich = welt.s.konto_anlegen({"kanal": "mail", "kurzname": "mail-b", "bezeichnung": "Mail B", "nicht_fuer_claude": True})["id"]
    verborgen = welt.mail("d9", IDA, [ICH], "2026-03-05T09:00:00+01:00", konto=heimlich)
    with fehler("beleg_fehlt"):
        welt.s.woher_schreiben(nr, "Vom Hoffest.", [])
    with fehler("beleg_unbekannt"):
        welt.s.woher_schreiben(nr, "Vom Hoffest.", [verborgen])
    with fehler("beleg_unbekannt"):
        welt.s.woher_schreiben(nr, "Vom Hoffest.", [999999])
    with fehler("eingabe"):
        welt.s.woher_schreiben(nr, "  ", [n[0]])
    assert welt.s.person(nr)["woher"]["text"] is None


def test_ac4_zweites_schreiben_von_claude_lehnt_mit_schon_da_ab(ida):
    """AC-4: besteht schon ein geltender Woher-Text von Claude, lehnt der Dienst mit schon_da ab; der Text bleibt."""
    welt, nr, n = ida
    welt.s.woher_schreiben(nr, "Vom Hoffest.", [n[0]])
    with fehler("schon_da"):
        welt.s.woher_schreiben(nr, "Doch vom Chor.", [n[1]])
    woher = welt.s.person(nr)["woher"]
    assert (woher["text"], woher["herkunft"]) == ("Vom Hoffest.", "claude")


def test_ac4_auch_ein_text_des_betreibers_sperrt_claude(ida):
    """AC-4: auch ein geltender Text des Betreibers führt zu schon_da und bleibt unverändert."""
    welt, nr, n = ida
    welt.s.woher_setzen(nr, "Nachbarin vom Hof.")
    with fehler("schon_da"):
        welt.s.woher_schreiben(nr, "Vom Hoffest.", [n[0]])
    woher = welt.s.person(nr)["woher"]
    assert (woher["text"], woher["herkunft"], woher["belege"]) == ("Nachbarin vom Hof.", "ich", [])


def test_ac5_nach_stimmt_nicht_sperrt_derselbe_beleg_ein_anderer_nicht(ida):
    """AC-5: nach „Stimmt nicht“ lehnt der Dienst denselben Beleg mit verworfen_bekannt ab, nimmt einen anderen an."""
    welt, nr, n = ida
    welt.s.woher_schreiben(nr, "Vom Hoffest.", [n[0]])
    welt.s.einordnung_verwerfen(welt.s.person(nr)["woher"]["id"])
    assert welt.s.person(nr)["woher"]["text"] is None
    with fehler("verworfen_bekannt"):
        welt.s.woher_schreiben(nr, "Doch vom Hoffest.", [n[0], n[1]])
    welt.s.woher_schreiben(nr, "Vom Chor.", [n[2]])
    assert welt.s.person(nr)["woher"]["text"] == "Vom Chor."


# ---- Der Betreiber schreibt (AC-6) ------------------------------------------------------------------------------------

def test_ac6_eigener_text_ersetzt_claude_und_leer_gibt_das_feld_frei(ida):
    """AC-6: eigener Text gilt mit Herkunft ich, Claudes Text steht als ersetzt im Verlauf; leer gibt das Feld frei."""
    welt, nr, n = ida
    s = welt.s
    s.woher_schreiben(nr, "Vom Hoffest.", [n[0]])
    claude = s.person(nr)["woher"]["id"]
    s.woher_setzen(nr, "Nachbarin vom Hof.")
    woher = s.person(nr)["woher"]
    assert (woher["text"], woher["herkunft"]) == ("Nachbarin vom Hof.", "ich")
    assert s.db.execute("SELECT stand FROM einordnungen WHERE id = ?", (claude,)).fetchone()[0] == "ersetzt"
    s.woher_setzen(nr, "")
    assert s.person(nr)["woher"]["text"] is None
    assert {z[0] for z in s.db.execute("SELECT stand FROM einordnungen WHERE art = 'woher'")} == {"ersetzt", "verworfen"}
    s.woher_schreiben(nr, "Vom Hoffest, mit Fotos.", [n[0]])  # keine Beleg-Sperre nach dem Leeren
    assert s.person(nr)["woher"]["herkunft"] == "claude"


def test_ac6_leeren_eines_claude_textes_sperrt_den_beleg_nicht(ida):
    """AC-6: leer speichern verwirft Claudes Text ohne Beleg-Sperre (anders als „Stimmt nicht“)."""
    welt, nr, n = ida
    welt.s.woher_schreiben(nr, "Vom Hoffest.", [n[0]])
    welt.s.woher_setzen(nr, "  ")
    welt.s.woher_schreiben(nr, "Vom Hoffest 2024.", [n[0]])
    assert welt.s.person(nr)["woher"]["text"] == "Vom Hoffest 2024."


def test_ac6_nur_der_betreiber_setzt_den_eigenen_text(ida):
    welt, nr, _ = ida
    with fehler("nur_ich"):
        welt.s.woher_setzen(nr, "Vom Hof.", wer="claude")


@pytest.fixture
async def web(aiohttp_client, ida):
    welt, nr, n = ida
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), welt.s)), welt, nr, n


async def test_ac6_web_speichert_eigenen_text_und_leer(web):
    """AC-6: POST /api/personen/{id}/woher speichert den eigenen Text über dieselbe Speicher-Methode."""
    client, welt, nr, n = web
    welt.s.woher_schreiben(nr, "Vom Hoffest.", [n[0]])
    antwort = await client.post(f"/api/personen/{nr}/woher", json={"text": "Nachbarin vom Hof."}, headers=MIT)
    assert antwort.status == 200
    assert (await antwort.json())["woher"]["herkunft"] == "ich"
    gezeigt = (await (await client.get(f"/api/personen/{nr}", headers=MIT)).json())["person"]["woher"]
    assert (gezeigt["text"], gezeigt["herkunft"]) == ("Nachbarin vom Hof.", "ich")
    assert (await client.post(f"/api/personen/{nr}/woher", json={"text": ""}, headers=MIT)).status == 200
    assert welt.s.person(nr)["woher"]["text"] is None
    welt.s.woher_schreiben(nr, "Vom Hoffest 2024.", [n[1]])  # Claude darf wieder schreiben
    assert (await client.post(f"/api/personen/{nr}/woher", json={}, headers=MIT)).status == 400
    # F001: text muss ein String sein; null oder eine Zahl lehnt der Dienst ab und ändert nichts.
    await client.post(f"/api/personen/{nr}/woher", json={"text": "Nachbarin vom Hof."}, headers=MIT)
    for falsch in (None, 5, ["x"]):
        antwort = await client.post(f"/api/personen/{nr}/woher", json={"text": falsch}, headers=MIT)
        assert antwort.status == 400 and (await antwort.json())["fehler"] == "eingabe"
    assert welt.s.person(nr)["woher"]["text"] == "Nachbarin vom Hof."
    assert (await client.post(f"/api/personen/{nr}/woher", json={"text": "x"})).status == 401
    assert (await client.post("/api/personen/999/woher", json={"text": "x"}, headers=MIT)).status == 404


# ---- Auswahl für die Morgen-Sitzung (AC-7) ---------------------------------------------------------------------------

def _zeit(tage: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=tage)).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_ac7_ohne_woher_hoechstens_15_die_neuen_zuerst(welt):
    """AC-7: höchstens 15 Personen, die zwei mit erstem Kontakt in den letzten 7 Tagen zuerst, danach nach letztem
    Kontakt; ausgenommene Personen, Personen mit Text und ohne Nachricht fehlen."""
    s = welt.s
    alt = {}
    for i in range(18):  # erster Kontakt vor 100 Tagen, letzter Kontakt unterschiedlich lang her (i + 8 Tage)
        k = {"art": "mail", "wert": f"person{i}@hafen.example", "name": f"Person {i:02d}"}
        welt.mail(f"a{i}", k, [ICH], _zeit(100 + i))
        welt.mail(f"a{i}", k, [ICH], _zeit(8 + i))
        alt[i] = welt.person(k["wert"])
    neu1 = {"art": "mail", "wert": "neu1@hafen.example", "name": "Neu Eins"}
    neu2 = {"art": "mail", "wert": "neu2@hafen.example", "name": "Neu Zwei"}
    welt.mail("n1", neu1, [ICH], _zeit(5))
    welt.mail("n2", neu2, [ICH], _zeit(2))
    # Dazu: eine Person mit Text, eine ausgenommene und eine ohne Nachricht; sie fehlen.
    mit_text = welt.mail("t1", OLE, [ICH], _zeit(1))
    s.woher_schreiben(welt.person(OLE["wert"]), "Vom Hafenfest.", [mit_text])
    welt.mail("v1", BEN, [ICH], _zeit(1))
    s.person_aendern(welt.person(BEN["wert"]), {"nicht_fuer_claude": True})
    s.person_anlegen({"name": "Lea Kern", "kennungen": [{"art": "mail", "wert": "lea.kern@hafen.example"}]})

    liste = s.ohne_woher(fuer_claude=True)
    assert len(liste) == 15
    assert [p["id"] for p in liste[:2]] == [welt.person(neu2["wert"]), welt.person(neu1["wert"])]
    assert [p["id"] for p in liste[2:]] == [alt[i] for i in range(13)]
    assert liste[0]["erster"]["wer"] == "person" and liste[0]["name"] == "Neu Zwei"


async def test_ac7_offenes_lesen_ohne_woher_im_konnektor(aiohttp_client, ida):
    """AC-7: offenes_lesen mit wer=ohne_woher liefert die Personen der Auswahl; mit Text fehlt eine Person."""
    welt, nr, n = ida
    s = welt.s
    welt.mail("d2", OLE, [ICH], "2026-03-04T09:00:00+01:00")
    _, schluessel = s.zugang_anlegen("schluessel", "Claude Code am iMac")
    client = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), s))

    async def aufruf(werkzeug, eingaben):
        antwort = await client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                                  "params": {"name": werkzeug, "arguments": eingaben}},
                                    headers={"Authorization": "Bearer " + schluessel})
        ergebnis = (await antwort.json())["result"]
        return "\n".join(x["text"] for x in ergebnis["content"]), bool(ergebnis.get("isError"))

    text, kaputt = await aufruf("offenes_lesen", {"wer": "ohne_woher"})
    assert not kaputt, text
    assert texte.text("de", "konnektor.person_kopf", nummer=nr) in text and "Ole Berg" in text
    text, kaputt = await aufruf("woher_schreiben", {"person": nr, "text": "Vom Hoffest.", "belege": [n[0]]})
    assert not kaputt, text
    assert s.person(nr)["woher"]["herkunft"] == "claude"
    text, kaputt = await aufruf("offenes_lesen", {"wer": "ohne_woher"})
    assert texte.text("de", "konnektor.person_kopf", nummer=nr) not in text and "Ole Berg" in text
    # AC-3/AC-4 über den Konnektor: zweiter Aufruf lehnt mit schon_da ab, ohne Beleg ebenso abgelehnt.
    text, kaputt = await aufruf("woher_schreiben", {"person": nr, "text": "Vom Chor.", "belege": [n[1]]})
    assert kaputt and text == texte.text("de", "fehler.schon_da")
    text, kaputt = await aufruf("woher_schreiben", {"person": nr, "text": "Vom Chor."})
    assert kaputt
    # person_lesen zeigt Nulllinie und Text.
    text, kaputt = await aufruf("person_lesen", {"person": nr})
    assert not kaputt and "Vom Hoffest." in text
    assert texte.text("de", "konnektor.woher_erster", zeit="2026-03-01T08:00:00Z", kanal=texte.text("de", "kanal.mail"),
                      wer=texte.text("de", "konnektor.woher_wer.person")) in text


# ---- Morgen-Sitzung (AC-8) --------------------------------------------------------------------------------------------

def test_ac8_morgen_sitzung_darf_woher_schreiben_und_hoechstens_15():
    """AC-8: Werkzeugliste mit woher_schreiben, Anweisung mit höchstens 15 Personen aus ohne_woher."""
    assert "woher_schreiben" in morgen.WERKZEUGE and "woher_schreiben" in konnektor.WERKZEUGE
    assert "ohne_woher" in morgen.ANWEISUNG and "woher_schreiben" in morgen.ANWEISUNG and "15" in morgen.ANWEISUNG
    argv = morgen._argumente("claude", "sonnet", "/x/konfig.json")
    assert "mcp__inbox__woher_schreiben" in argv[argv.index("--allowedTools") + 1].split(",")
