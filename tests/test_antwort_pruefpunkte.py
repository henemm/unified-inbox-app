"""Antwort-Entwurf (#627, Schritt 2 von #617): Claude bekommt die Mail ohne Zitatverlauf, und ein Entwurf trägt höchstens
drei inhaltliche Prüfpunkte, keine Pannen-Meldungen. Alle Namen, Adressen und Texte sind erfunden."""
import json

import pytest

import beispiel
from inbox import abruf_mail, regeln, texte
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler
from test_konnektor import SCHLUESSEL, aufruf
from test_senden import ANNA, TEXT, aufnehmen, rohmail, zugang as postfach

PANNEN = [
    "Ob du nach Annas Mail vom 21.12. schon geschrieben hast, konnte ich nicht prüfen: Die Ausgabe war gekürzt.",
    "Anrede und Gruß: Du-Form nach Annas Mail. Das Stilprofil konnte ich nicht abrufen.",
    "Das Werkzeug lieferte keine früheren Mails.",
    "The output was truncated, so I could not check the earlier mails.",
]
INHALT = [
    "Die Frage zum Thermostat ist noch offen.",
    "Annas Frage, welcher Raum betroffen ist, ist im Entwurf nicht beantwortet.",
    "Laut Signatur ist die Firma bis 03.01.2027 in Betriebsferien; es bietet sich an, erst dann zu senden.",
    "Ob Donnerstag um zehn wirklich passt, steht in keiner Nachricht.",
]


def verlauf(tiefe: int = 12) -> str:
    """Eine lange erfundene Mail: oben die eigenen Zeilen, darunter verschachtelte Zitate wie aus Mailprogrammen."""
    teile = ["Hallo Robin,\n\ndas Thermostat im Bad spinnt wieder. Kannst du Donnerstag vorbeikommen?\n\nViele Grüße\nAnna"]
    for i in range(tiefe):
        alt = ("Lorem ipsum Thermostat Heizung Bad Termin " * 60).strip()
        if i % 3 == 0:
            teile.append(f"Am 1{i % 10}.12.2026 um 09:{i:02d} schrieb Robin Keller <{beispiel.ICH_PRIVAT}>:\n> {alt}")
        elif i % 3 == 1:
            teile.append(f"On Mon, 1{i % 10} Dec 2026 at 10:00, Anna Beispiel <{ANNA}> wrote:\n> {alt}")
        else:
            teile.append(f"-----Ursprüngliche Nachricht-----\nVon: Anna Beispiel <{ANNA}>\nGesendet: 1{i % 10}.12.2026\n\n{alt}")
    return "\n\n".join(teile)


def roh(text: str, kennung: str = "<lang@beispiel.example>", von: str = f"Anna Beispiel <{ANNA}>",
        an: str = f"Robin Keller <{beispiel.ICH_PRIVAT}>", zeit: str = "Tue, 22 Dec 2026 10:00:00 +0100") -> bytes:
    return (f"From: {von}\r\nTo: {an}\r\nSubject: AW: Thermostat\r\nDate: {zeit}\r\nMessage-ID: {kennung}\r\n"
            f"MIME-Version: 1.0\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n{text}\r\n").encode("utf-8")


# ---- Regeln: Zitatverlauf abschneiden, Pannen erkennen --------------------------------------------------------------

def test_ohne_verlauf_behaelt_die_eigenen_zeilen_und_schneidet_jede_art_zitat_ab():
    for kopf in ("Am 21.12.2026 um 09:00 schrieb Robin Keller <robin@keller.example>:", "On Mon, 21 Dec 2026, Anna wrote:",
                 "-----Original Message-----", "-----Ursprüngliche Nachricht-----"):
        text = f"Hallo,\n\nneu hier.\n\nGruß\nAnna\n\n{kopf}\nalter Text\n> noch älter"
        assert regeln.ohne_verlauf(text) == "Hallo,\n\nneu hier.\n\nGruß\nAnna", kopf
    # Outlook ohne Trennlinie: ein Kopfblock „Von: … / Gesendet: …“ beginnt den Verlauf
    outlook = "Danke dir!\n\nVon: Robin Keller\nGesendet: Montag, 21. Dezember 2026 09:00\nAn: Anna\nBetreff: Termin\n\nalter Text"
    assert regeln.ohne_verlauf(outlook) == "Danke dir!"
    # Zeilen mit „>“ mitten im Text fallen weg, der Rest bleibt
    assert regeln.ohne_verlauf("Zu deiner Frage:\n> Passt Donnerstag?\nJa, passt.") == "Zu deiner Frage:\nJa, passt."
    # „Von: …“ im eigenen Text ohne Kopfblock bleibt
    assert regeln.ohne_verlauf("Von: Montag an bin ich da.\nBis dann") == "Von: Montag an bin ich da.\nBis dann"


@pytest.mark.parametrize("satz", PANNEN)
def test_pannen_saetze_werden_erkannt(satz):
    assert regeln.ist_panne(satz)


@pytest.mark.parametrize("satz", INHALT)
def test_inhaltliche_saetze_sind_keine_panne(satz):
    assert not regeln.ist_panne(satz)


# ---- Dienst: höchstens drei Punkte, keine Pannen, Textstelle nur bei wörtlichem Treffer -----------------------------

@pytest.fixture
def nachricht(speicher):
    konto = abruf_mail.konto_einrichten(speicher, postfach())
    return aufnehmen(speicher, konto, rohmail())


def test_pannen_fallen_raus_und_hoechstens_drei_punkte_bleiben(speicher, nachricht, caplog):
    caplog.set_level("INFO", logger="inbox.entwurf")
    e = speicher.entwurf_anlegen(nachricht, TEXT, "claude", PANNEN[:2] + INHALT, [nachricht])
    assert e["annahmen"] == INHALT[:3]
    assert e["pruefpunkte"] == [{"text": p, "stelle": None} for p in INHALT[:3]]
    assert speicher.entwurf(e["id"]) == e
    protokoll = caplog.text
    assert "panne" in protokoll and "zuviel" in protokoll  # nur im Protokoll: zwei Pannen und der vierte Punkt


def test_textstelle_bleibt_nur_wenn_sie_woertlich_im_entwurf_steht(speicher, nachricht):
    stelle = TEXT.split("\n")[-1].strip() or TEXT.strip().split()[0]
    assert stelle in TEXT
    e = speicher.entwurf_anlegen(nachricht, TEXT, "claude", [
        {"text": INHALT[0], "stelle": stelle},
        {"text": INHALT[1], "stelle": "Diese Stelle gibt es im Entwurf nicht."},
        {"text": INHALT[3]},
    ], [nachricht])
    assert e["pruefpunkte"] == [{"text": INHALT[0], "stelle": stelle}, {"text": INHALT[1], "stelle": None},
                                {"text": INHALT[3], "stelle": None}]


@pytest.mark.parametrize("falsch", [{"stelle": "x"}, {"text": "a", "farbe": "rot"}, 3, {"text": ""}])
def test_falsche_punkte_werden_abgelehnt(speicher, nachricht, falsch):
    with pytest.raises(Fehler) as f:
        speicher.entwurf_anlegen(nachricht, TEXT, "claude", [falsch], [nachricht])
    assert f.value.code == "eingabe"


def test_alte_entwuerfe_mit_reinen_texten_zeigen_weiter(speicher, nachricht):
    e = speicher.entwurf_anlegen(nachricht, TEXT, "claude", [], [nachricht])
    speicher.db.execute("UPDATE entwuerfe SET annahmen = ? WHERE id = ?", (json.dumps(["Alter Punkt."]), e["id"]))
    speicher.db.commit()
    alt = speicher.entwurf(e["id"])
    assert alt["annahmen"] == ["Alter Punkt."] and alt["pruefpunkte"] == [{"text": "Alter Punkt.", "stelle": None}]


# ---- Konnektor: die Mail ohne Verlauf, Stil vorn, deutlich unter der Grenze ------------------------------------------

@pytest.fixture
def lage(aiohttp_client, speicher):
    async def bauen():
        client = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), speicher))
        _, schluessel = speicher.zugang_anlegen("schluessel", "Claude Code am iMac")
        konto = abruf_mail.konto_einrichten(speicher, postfach())
        return client, schluessel, speicher, konto
    return bauen


async def test_vorbereiten_ohne_zitatverlauf_mit_stil_vorn_und_unter_der_grenze(lage):
    client, schluessel, speicher, konto = await lage()
    for i in range(3):  # frühere Mails des Betreibers, jede mit langem Verlauf
        aufnehmen(speicher, konto, roh(f"Hallo Anna,\n\nFrüher Nummer {i}.\n\nViele Grüße\nRobin\n\n" + verlauf(),
                                       kennung=f"<g{i}@beispiel.example>", von=f"Robin Keller <{beispiel.ICH_PRIVAT}>",
                                       an=f"Anna Beispiel <{ANNA}>", zeit=f"Mon, 1{i} Dec 2026 10:00:00 +0100"), gesendet=True)
    lang = verlauf(30)
    assert len(lang) > 30000
    nachricht = aufnehmen(speicher, konto, roh(lang))
    text, fehler = await aufruf(client, schluessel, "antwort_vorbereiten", {"nachricht": nachricht})
    assert not fehler, text
    assert "Kannst du Donnerstag vorbeikommen?" in text and all(f"Früher Nummer {i}" in text for i in range(3))
    assert "Lorem ipsum" not in text and "schrieb Robin Keller" not in text
    assert len(text) < 12000  # deutlich unter der Grenze, ab der Claude Code eine Werkzeugausgabe kürzt
    assert text.index(texte.text("de", "konnektor.stil.anrede")) < text.index("Kannst du Donnerstag vorbeikommen?")  # Stil vorn


async def test_eine_sehr_lange_eigene_mail_wird_gekuerzt_und_so_benannt(lage):
    client, schluessel, speicher, konto = await lage()
    nachricht = aufnehmen(speicher, konto, roh("Hallo Robin,\n\n" + ("Ein langer eigener Absatz ohne Zitat. " * 1500)))
    text, fehler = await aufruf(client, schluessel, "antwort_vorbereiten", {"nachricht": nachricht})
    assert not fehler and len(text) < 20000
    assert texte.text("de", "konnektor.antwort.gekuerzt") in text


def test_anweisung_nennt_hoechstens_drei_punkte_nur_zum_inhalt():
    from inbox import eingang, morgen
    for anweisung in (eingang._BEWERTEN, eingang._NACHHOLEN, eingang._NACHFASSEN, morgen._ANTWORTEN):
        assert morgen.PRUEFPUNKTE_ANWEISUNG in anweisung
    assert "höchstens drei" in morgen.PRUEFPUNKTE_ANWEISUNG and "stelle" in morgen.PRUEFPUNKTE_ANWEISUNG
