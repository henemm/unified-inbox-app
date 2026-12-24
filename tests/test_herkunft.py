"""Paket 6d: Herkunft von Terminen (sicher über die Einladung), Teilnehmer aus Einladungen, Bestätigen und Verwerfen.
Alle Daten sind erfunden."""
import pytest

from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler

SCHLUESSEL = "beispiel-schluessel-fuer-tests"
MIT = {"Authorization": f"Bearer {SCHLUESSEL}"}


def fehler(code):
    return pytest.raises(Fehler, match=f"^{code}$")


@pytest.fixture
def welt(speicher):
    """Ein Postfach, ein Kalender und ein Termin „Hoffest“ mit der Kennung hoffest-1."""
    s = speicher
    post = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-a", "bezeichnung": "Mail A"})["id"]
    kalender = s.konto_anlegen({"kanal": "kalender", "kurzname": "kal-a", "bezeichnung": "Kalender A"})["id"]
    s.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    termin = s.termin_aufnehmen(kalender, {
        "kennung": "hoffest-1", "titel": "Hoffest", "beginn": "2026-11-20T15:00:00+01:00", "ende": "2026-11-20T18:00:00+01:00",
        "teilnehmer": [{"art": "mail", "wert": "robin@keller.example"}]})["termin"]
    return s, post, kalender, termin


def einladung(nr=1, kennung="hoffest-1", **mehr):
    return {"kennung": f"<e{nr}@lindenhof.example>", "unterhaltung": {"kennung": f"f{nr}", "titel": "Hoffest", "art": "direkt"},
            "zeit": "2026-11-05T09:00:00+01:00", "von": {"art": "mail", "wert": "ida.sommer@lindenhof.example", "name": "Ida Sommer"},
            "an": [{"art": "mail", "wert": "robin@keller.example"}, {"art": "mail", "wert": "ben.wolf@lindenhof.example", "name": "Ben Wolf"}],
            "betreff": "Einladung: Hoffest", "text": "Bitte kommt.", "termin_kennung": kennung, **mehr}


def termin_von(s, nummer):
    return next(t for t in s.termine() if t["id"] == nummer)


def test_ohne_einladung_ist_die_herkunft_unbekannt(welt):
    s, post, _, termin = welt
    s.rohnachricht_aufnehmen(post, einladung(1, kennung="anderer-termin"))
    t = termin_von(s, termin)
    assert t["herkunft"] == [] and t["herkunft_stufe"] == "unbekannt"


def test_einladung_nach_dem_termin_ergibt_sichere_herkunft_mit_beleg(welt):
    s, post, _, termin = welt
    nachricht = s.rohnachricht_aufnehmen(post, einladung())["nachricht"]
    t = termin_von(s, termin)
    assert t["herkunft_stufe"] == "sicher"
    [h] = t["herkunft"]
    assert (h["stufe"], h["wer"], h["grundlage"]) == ("sicher", "dienst", "einladung")
    assert h["nachricht"]["id"] == nachricht and h["nachricht"]["betreff"] == "Einladung: Hoffest"


def test_einladung_vor_dem_termin_ergibt_ebenfalls_sichere_herkunft(speicher):
    s = speicher
    post = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-a", "bezeichnung": "Mail A"})["id"]
    kalender = s.konto_anlegen({"kanal": "kalender", "kurzname": "kal-a", "bezeichnung": "Kalender A"})["id"]
    s.rohnachricht_aufnehmen(post, einladung())
    termin = s.termin_aufnehmen(kalender, {"kennung": "hoffest-1", "titel": "Hoffest", "beginn": "2026-11-20T15:00:00+01:00"})["termin"]
    assert termin_von(s, termin)["herkunft_stufe"] == "sicher"


def test_teilnehmer_kommen_aus_der_einladung_und_bleiben_beim_erneuten_abruf(welt):
    s, post, kalender, termin = welt
    s.rohnachricht_aufnehmen(post, einladung())
    werte = {k["wert"] for k in termin_von(s, termin)["teilnehmer"]}
    assert werte == {"robin@keller.example", "ida.sommer@lindenhof.example", "ben.wolf@lindenhof.example"}
    # Derselbe Kalenderstand noch einmal: nichts geht verloren, nichts ändert sich.
    stand = s.stand()
    assert s.termin_aufnehmen(kalender, {"kennung": "hoffest-1", "titel": "Hoffest", "beginn": "2026-11-20T15:00:00+01:00",
                                         "ende": "2026-11-20T18:00:00+01:00", "teilnehmer": [{"art": "mail", "wert": "robin@keller.example"}]})["grund"] == "unveraendert"
    assert s.stand() == stand
    assert {k["wert"] for k in termin_von(s, termin)["teilnehmer"]} == werte


def test_neuer_kalenderstand_ersetzt_nur_die_kalender_teilnehmer(welt):
    s, post, kalender, termin = welt
    s.rohnachricht_aufnehmen(post, einladung())
    s.termin_aufnehmen(kalender, {"kennung": "hoffest-1", "titel": "Hoffest neu", "beginn": "2026-11-20T15:00:00+01:00",
                                  "ende": "2026-11-20T18:00:00+01:00", "teilnehmer": [{"art": "mail", "wert": "ida.sommer@lindenhof.example"}]})
    werte = {k["wert"] for k in termin_von(s, termin)["teilnehmer"]}
    # Die Teilnehmer der Einladung bleiben; wer im Kalender fehlt, aber in der Einladung steht, bleibt auch.
    assert werte == {"robin@keller.example", "ida.sommer@lindenhof.example", "ben.wolf@lindenhof.example"}
    assert {r[0] for r in s.db.execute("SELECT quelle FROM teilnehmer WHERE termin_id = ?", (termin,))} == {"kalender", "einladung"}


def test_wiederholtes_aufnehmen_der_einladung_aendert_nichts(welt):
    s, post, _, _ = welt
    s.rohnachricht_aufnehmen(post, einladung())
    stand = s.stand()
    assert s.rohnachricht_aufnehmen(post, einladung())["grund"] == "doppelt"
    assert s.stand() == stand


def test_eine_serie_bekommt_die_herkunft_an_jedem_einzeltermin(speicher):
    s = speicher
    post = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-a", "bezeichnung": "Mail A"})["id"]
    kalender = s.konto_anlegen({"kanal": "kalender", "kurzname": "kal-a", "bezeichnung": "Kalender A"})["id"]
    for folge, tag in (("2026-11-09", "09"), ("2026-11-16", "16")):
        s.termin_aufnehmen(kalender, {"kennung": "chor", "folge": folge, "titel": "Chor", "beginn": f"2026-11-{tag}T19:00:00+01:00"})
    s.rohnachricht_aufnehmen(post, einladung(kennung="chor"))
    assert [t["herkunft_stufe"] for t in s.termine()] == ["sicher", "sicher"]


def vermutet(s, termin, nachricht):
    """Eine vermutete Herkunft, wie sie mit #21 entsteht (hier direkt eingetragen)."""
    s.db.execute("INSERT INTO herkunft (termin_id, nachricht_id, stufe, grundlage, wer, am) VALUES (?, ?, 'vermutet', 'nennt den Anlass', 'claude', '2026-11-06T08:00:00Z')",
                 (termin, nachricht))
    return s.db.execute("SELECT id FROM herkunft WHERE termin_id = ? AND nachricht_id = ?", (termin, nachricht)).fetchone()[0]


def test_bestaetigen_hebt_vermutet_auf_bestaetigt(welt):
    s, post, _, termin = welt
    n = s.rohnachricht_aufnehmen(post, einladung(2, kennung="nichts"))["nachricht"]
    h = vermutet(s, termin, n)
    assert termin_von(s, termin)["herkunft_stufe"] == "vermutet"
    stand = s.stand()
    assert s.herkunft_entscheiden(h, True)["stufe"] == "bestaetigt"
    assert s.stand() == stand + 1
    t = termin_von(s, termin)
    assert t["herkunft_stufe"] == "bestaetigt" and t["herkunft"][0]["wer"] == "ich"
    with fehler("herkunft_entschieden"):
        s.herkunft_entscheiden(h, True)
    assert s.herkunft_entscheiden(h, False)["stufe"] == "verworfen"  # auch eine bestätigte lässt sich noch verwerfen
    with fehler("herkunft_entschieden"):
        s.herkunft_entscheiden(h, False)


def test_im_beispielmonat_hat_der_termin_mit_einladung_eine_sichere_herkunft_ein_anderer_ist_unbekannt(monat):
    s, _ = monat
    stufen = {t["kennung"]: t["herkunft_stufe"] for t in s.termine()}
    assert stufen["baubesprechung-lindenhof@albrecht-holzbau.example"] == "sicher" and "unbekannt" in stufen.values()


def test_verwerfen_blendet_aus_und_eine_neue_einladung_bringt_sie_nicht_zurueck(welt):
    s, post, _, termin = welt
    s.rohnachricht_aufnehmen(post, einladung())
    h = termin_von(s, termin)["herkunft"][0]["id"]
    assert s.herkunft_entscheiden(h, False)["stufe"] == "verworfen"
    t = termin_von(s, termin)
    assert t["herkunft"] == [] and t["herkunft_stufe"] == "unbekannt"
    s.rohnachricht_aufnehmen(post, einladung(3))  # eine zweite Mail mit derselben Kennung: eine neue Nachricht, neue Herkunft
    assert [x["nachricht"]["betreff"] for x in termin_von(s, termin)["herkunft"]] == ["Einladung: Hoffest"]
    assert s.db.execute("SELECT COUNT(*) FROM herkunft WHERE stufe = 'verworfen'").fetchone()[0] == 1


def test_vermutete_herkunft_wird_durch_die_einladung_sicher(welt):
    s, post, _, termin = welt
    n = s.rohnachricht_aufnehmen(post, einladung(2, kennung="nichts"))["nachricht"]
    vermutet(s, termin, n)
    s.db.execute("UPDATE nachrichten SET termin_kennung = 'hoffest-1' WHERE id = ?", (n,))
    s.rohnachricht_aufnehmen(post, einladung(4, kennung="hoffest-1"))
    assert termin_von(s, termin)["herkunft_stufe"] == "sicher"


def test_entscheiden_prueft_eingabe_wer_und_bekanntes(welt):
    s, post, _, termin = welt
    with fehler("unbekannt"):
        s.herkunft_entscheiden(999, True)
    with fehler("nur_ich"):
        s.herkunft_entscheiden(1, True, wer="claude")
    s.rohnachricht_aufnehmen(post, einladung())
    h = termin_von(s, termin)["herkunft"][0]["id"]
    with fehler("herkunft_stufe"):
        s.herkunft_entscheiden(h, True)  # eine sichere Herkunft braucht keine Bestätigung


def test_claude_sieht_die_herkunft_nur_aus_erlaubten_unterhaltungen(welt):
    s, post, _, termin = welt
    heimlich = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-b", "bezeichnung": "Mail B", "nicht_fuer_claude": True})["id"]
    s.rohnachricht_aufnehmen(heimlich, einladung(5))
    assert termin_von(s, termin)["herkunft_stufe"] == "sicher"
    t = next(t for t in s.termine(fuer_claude=True) if t["id"] == termin)
    assert t["herkunft"] == [] and t["herkunft_stufe"] == "unbekannt"


@pytest.fixture
async def dienst(aiohttp_client, welt):
    s, post, _, termin = welt
    s.rohnachricht_aufnehmen(post, einladung(2, kennung="nichts"))
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), s))


async def test_web_bestaetigen_und_verwerfen(dienst, welt):
    s, _, _, termin = welt
    h1 = vermutet(s, termin, 1)
    antwort = await dienst.post(f"/api/herkunft/{h1}/bestaetigen", headers=MIT)
    assert antwort.status == 200 and (await antwort.json())["stufe"] == "bestaetigt"
    gezeigt = (await (await dienst.get("/api/termine", headers=MIT)).json())["termine"][0]
    assert gezeigt["herkunft_stufe"] == "bestaetigt"
    antwort = await dienst.post(f"/api/herkunft/{h1}/verwerfen", headers=MIT)
    assert antwort.status == 200 and (await antwort.json())["stufe"] == "verworfen"
    assert (await dienst.post(f"/api/herkunft/{h1}/verwerfen", headers=MIT)).status == 400


async def test_web_ohne_schluessel_und_mit_unbekannter_nummer(dienst):
    assert (await dienst.post("/api/herkunft/1/bestaetigen")).status == 401
    antwort = await dienst.post("/api/herkunft/999/bestaetigen", headers=MIT)
    assert antwort.status == 404 and (await antwort.json())["fehler"] == "unbekannt"


# ---- #111: Zusage der Teilnehmer (docs/specs/fast/teilnehmer-zusage.md) ---------------------------------------------

def test_ac5_einladungs_teilnehmer_hat_keine_zusage_bis_der_kalender_ihn_liefert(welt):
    # AC-5 (#111): Teilnehmer aus der Einladungs-Mail tragen None; fehlt einer im Kalender, bleibt er mit None,
    # liefert ihn der Kalender mit Zusage, trägt er diese (und seine Zeile gilt als „kalender“).
    s, post, kalender, termin = welt
    s.rohnachricht_aufnehmen(post, einladung())
    zusagen = {k["wert"]: k["zusage"] for k in termin_von(s, termin)["teilnehmer"]}
    assert zusagen == {"robin@keller.example": None, "ida.sommer@lindenhof.example": None, "ben.wolf@lindenhof.example": None}

    assert s.termin_aufnehmen(kalender, {
        "kennung": "hoffest-1", "titel": "Hoffest", "beginn": "2026-11-20T15:00:00+01:00", "ende": "2026-11-20T18:00:00+01:00",
        "teilnehmer": [{"art": "mail", "wert": "robin@keller.example", "zusage": "zugesagt"},
                       {"art": "mail", "wert": "ida.sommer@lindenhof.example", "name": "Ida Sommer", "zusage": "vielleicht"}]})["grund"] == "geaendert"
    t = termin_von(s, termin)
    assert {k["wert"]: k["zusage"] for k in t["teilnehmer"]} == {
        "robin@keller.example": "zugesagt", "ida.sommer@lindenhof.example": "vielleicht", "ben.wolf@lindenhof.example": None}
    assert {k["wert"]: k["zusage"] for k in s.termin(termin)["teilnehmer"]} == {
        "robin@keller.example": "zugesagt", "ida.sommer@lindenhof.example": "vielleicht", "ben.wolf@lindenhof.example": None}
    quellen = {r[0]: r[1] for r in s.db.execute(
        "SELECT kn.wert, t.quelle FROM teilnehmer t JOIN kennungen kn ON kn.id = t.kennung_id WHERE t.termin_id = ?", (termin,))}
    assert quellen == {"robin@keller.example": "kalender", "ida.sommer@lindenhof.example": "kalender", "ben.wolf@lindenhof.example": "einladung"}

    # Eine weitere Einladungs-Mail ändert die Zusagen aus dem Kalender nicht.
    s.rohnachricht_aufnehmen(post, einladung(2))
    assert {k["wert"]: k["zusage"] for k in termin_von(s, termin)["teilnehmer"]} == {
        "robin@keller.example": "zugesagt", "ida.sommer@lindenhof.example": "vielleicht", "ben.wolf@lindenhof.example": None}
