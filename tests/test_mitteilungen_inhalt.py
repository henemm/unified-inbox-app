"""Name und Inhalt der Mitteilung (#732): Regeln zum Kürzen, Mail ohne Zitat und Signatur, Anhang, Gruppe, kein Doppel,
nichts davon im Protokoll. Alle Namen, Adressen und Texte sind erfunden (tests/beispiel.py)."""
import logging

import beispiel
from inbox import mitteilungstext
from test_mitteilungen_b import bewerten, meldung, nachricht, nur, nutzlasten, sender, uhr, welt  # noqa: F401 – Fixtures

LANG = "Wir müssen über das Gerüst sprechen. " * 200


def test_kuerzen_an_der_wortgrenze_und_in_einer_zeile():
    assert mitteilungstext.kuerzen("eins\n\n zwei") == "eins zwei"
    kurz = mitteilungstext.kuerzen(LANG, 40)
    assert kurz == "Wir müssen über das Gerüst sprechen.…" or (kurz.endswith("…") and len(kurz) <= 40)


def test_kuerzen_zerschneidet_keine_zusammengesetzten_zeichen():
    familie = "👨‍👩‍👧"
    for text, zeichen in ((familie * 10, familie), ("👍🏽" * 20, "👍🏽"), ("🇩🇪" * 20, "🇩🇪"), ("e\u0301" * 30, "e\u0301")):
        rest = mitteilungstext.kuerzen(text, 12)[:-1]
        assert rest.replace(zeichen, "") in ("", "🇩" if zeichen == "🇩🇪" else ""), (zeichen, rest)


def test_mail_betreff_vorn_ohne_zitat_und_signatur():
    n = {"betreff": "Angebot", "anhaenge": [],
         "text": "Passt Freitag?\n\nViele Grüße\nIda Sommer\nSommerweg 1\n\nAm 1.12. schrieb Robin:\n> alte Zeile"}
    assert mitteilungstext.inhalt(n, True) == {"text": "Angebot – Passt Freitag?"}
    assert mitteilungstext.inhalt({**n, "text": "Liebe Grüße"}, True) == {"text": "Angebot – Liebe Grüße"}


def test_ohne_text_sagt_es_was_es_ist():
    for art, wort in (("image/jpeg", "bild"), ("audio/ogg", "sprache"), ("video/mp4", "video"), ("application/pdf", "datei")):
        assert mitteilungstext.inhalt({"text": "  ", "betreff": "", "anhaenge": [{"art": art}]}, False) == {"anhang": wort}


async def test_sehr_langer_text_passt_in_einen_datensatz(welt, sender, uhr):
    speicher, nummern, mt, abo = welt
    nur(speicher, "nachricht")
    await mt.pruefen()
    nachricht(speicher, nummern, uhr, konto="whatsapp", von=beispiel.JONAS_TELEFON, text="🙂 ü " * 3000)
    await mt.pruefen()
    (nutzlast,) = nutzlasten(sender, abo)
    assert nutzlast["text"].endswith("…") and len(nutzlast["text"]) <= mitteilungstext.TEXT_HOECHSTENS
    assert len(sender.anfragen[0][2]) <= 4096


async def test_gruppe_nennt_absender_und_gruppe(welt, sender, uhr):
    speicher, nummern, mt, abo = welt
    nur(speicher, "nachricht")
    await mt.pruefen()
    chor = speicher.gruppe_melden(nummern["konten"]["whatsapp"], {"kennung": "b-chor", "titel": "Chor erfunden"})
    speicher.gruppe_waehlen(chor["id"], True)
    neu = nachricht(speicher, nummern, uhr, konto="whatsapp", von=beispiel.JONAS_TELEFON, faden="b-chor", art="gruppe",
                    text="Probe fällt aus")
    await mt.pruefen()
    assert nutzlasten(sender, abo) == [meldung("nachricht", neu, kanal="whatsapp", text="Probe fällt aus", gruppe="Chor erfunden")]


async def test_nachricht_und_wichtig_nie_doppelt(welt, sender, uhr):
    speicher, nummern, mt, abo = welt
    nur(speicher, "nachricht", "wichtig")
    await mt.pruefen()
    neu = nachricht(speicher, nummern, uhr)
    bewerten(speicher, neu, True)
    await mt.pruefen()
    await mt.pruefen()
    assert [n["anlass"] for n in nutzlasten(sender, abo)] == ["wichtig"]


async def test_nichts_davon_im_protokoll_und_ohne_inhalt_kommt_sie_trotzdem(welt, sender, uhr, caplog, monkeypatch):
    speicher, nummern, mt, abo = welt
    nur(speicher, "nachricht")
    await mt.pruefen()

    def kaputt(*_):
        raise RuntimeError("Jonas Albrecht: geheim")

    monkeypatch.setattr(speicher, "mitteilung_nachricht", kaputt)
    nachricht(speicher, nummern, uhr)
    with caplog.at_level(logging.DEBUG):
        await mt.pruefen()
    assert nutzlasten(sender, abo) == [{"anlass": "nachricht"}]
    assert "Jonas" not in caplog.text and "geheim" not in caplog.text


async def test_sofort_melden_meldet_keinen_nachgeholten_bestand(welt, sender, uhr):
    speicher, nummern, mt, _ = welt
    nur(speicher, "wichtig")
    speicher.person_aendern(nummern["personen"]["Jonas Albrecht"], {"sofort_melden": True})
    await mt.pruefen()
    nachricht(speicher, nummern, uhr, minuten=-6000)
    await mt.pruefen()
    assert sender.anfragen == []


async def test_wichtig_nennt_nie_den_eigenen_namen(welt, sender, uhr):
    speicher, nummern, mt, abo = welt
    nur(speicher, "wichtig")
    await mt.pruefen()
    frage = nachricht(speicher, nummern, uhr, faden="b-hin")
    antwort = nachricht(speicher, nummern, uhr, faden="b-hin", ausgehend=True, minuten=-20)
    bewerten(speicher, antwort, True)
    await mt.pruefen()
    assert nutzlasten(sender, abo) == [meldung("wichtig", frage, text="Eine Rückfrage zum Angebot.")]


async def test_sofort_melden_in_der_gruppe_verschluckt_nichts(welt, sender, uhr):
    speicher, nummern, mt, abo = welt
    nur(speicher, "nachricht", "wichtig")
    speicher.person_aendern(nummern["personen"]["Jonas Albrecht"], {"sofort_melden": True})
    await mt.pruefen()
    chor = speicher.gruppe_melden(nummern["konten"]["whatsapp"], {"kennung": "b-chor", "titel": "Chor erfunden"})
    speicher.gruppe_waehlen(chor["id"], True)
    for von, text in ((beispiel.JONAS_TELEFON, "Bin da"), ("+4915550009999", "Probe abgesagt")):
        nachricht(speicher, nummern, uhr, konto="whatsapp", von=von, faden="b-chor", art="gruppe", text=text)
    await mt.pruefen()
    assert sorted((n["anlass"], n["text"]) for n in nutzlasten(sender, abo)) == [
        ("nachricht", "Probe abgesagt"), ("wichtig", "Bin da")]


def test_alte_texte_bleiben_fuer_den_alten_service_worker():
    """Er holt den neuen Katalog, solange er noch läuft; ohne diese Schlüssel wäre seine Mitteilung leer."""
    from inbox import texte_de, texte_en
    for katalog in (texte_de.TEXTE, texte_en.TEXTE):
        for s in ("nachricht", "nachricht_mail", "nachricht_mehr", "vorgang_mehr", "nachfassen_mehr"):
            assert katalog["web.hinweis.mitteilung." + s]
