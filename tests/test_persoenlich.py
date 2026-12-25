"""„Persönlich“ (Issue #83, Teil von #80): direkt + ausgewählte Gruppen + vom Betreiber festgelegte Absender; die Zahl der
ausgeblendeten Unterhaltungen; Einstufung je Absender. Alle Daten erfunden."""
import pytest

from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from test_dienst import MIT, SCHLUESSEL
from test_personen import HANDELNDE, chat, fehler, mail

ZEIT = "2026-12-20T10:00:00Z"
NEWSLETTER = "neuigkeiten@laden.example"


@pytest.fixture
def welt():
    from inbox.speicher import Speicher
    s = Speicher(":memory:")
    konten = {"mail": s.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "mail"})["id"],
              "wa": s.konto_anlegen({"kanal": "whatsapp", "kurzname": "wa", "bezeichnung": "wa"})["id"]}
    s.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    s.eigene_kennung_anlegen({"art": "telefon", "wert": "+491713920001"})
    yield s, konten
    s.schliessen()


def gruppe(s, konto, name, waehlen=None):
    nummer = s.gruppe_melden(konto, {"kennung": name, "titel": name})["id"]
    if waehlen is not None:
        s.gruppe_waehlen(nummer, waehlen)
    return nummer


def inhalt(ergebnis) -> set[int]:
    return {u["id"] for u in ergebnis["unterhaltungen"]}


def bestand(s, k):
    """Direkt, Rundschreiben, gewählte und abgewählte Gruppe, ein Absender, den der Betreiber festlegen wird."""
    direkt = mail(s, k["mail"], "anna@beirat.example", "Hallo", zeit=ZEIT)["unterhaltung"]
    rund = mail(s, k["mail"], NEWSLETTER, "Angebote", art="rundschreiben", zeit=ZEIT)["unterhaltung"]
    auto = mail(s, k["mail"], "kasse@bank.example", "Buchung", art="automatisch", zeit=ZEIT)["unterhaltung"]
    ja = gruppe(s, k["wa"], "Verein", True)
    chat(s, k["wa"], "+491713920042", "Wer kommt?", gruppe="Verein", zeit=ZEIT)
    nein = gruppe(s, k["wa"], "Nachbarn", True)
    chat(s, k["wa"], "+491713920043", "Fest am Freitag", gruppe="Nachbarn", zeit=ZEIT)
    s.gruppe_waehlen(nein, False)  # abgewählt: die Nachrichten bleiben noch 30 Tage, gehören aber nicht zu „Persönlich“
    offen = gruppe(s, k["wa"], "Neu", None)  # noch nicht entschieden, ohne Nachrichten
    return {"direkt": direkt, "rund": rund, "auto": auto, "ja": ja, "nein": nein, "offen": offen}


def test_persoenlich_ist_direkt_plus_gewaehlte_gruppen(welt):
    s, k = welt
    b = bestand(s, k)
    assert inhalt(s.unterhaltungen(persoenlich=True)) == {b["direkt"], b["ja"]}
    assert inhalt(s.unterhaltungen(persoenlich=False)) == {b["rund"], b["auto"], b["nein"]}
    assert inhalt(s.unterhaltungen()) == {b["direkt"], b["rund"], b["auto"], b["ja"], b["nein"]}  # ohne Filter alles
    assert inhalt(s.eingang(persoenlich=True)) == {b["direkt"], b["ja"]}
    assert inhalt(s.eingang(persoenlich=False)) == {b["rund"], b["auto"], b["nein"]}


def test_gruppe_waehlen_und_abwaehlen_wirkt_sofort(welt):
    s, k = welt
    b = bestand(s, k)
    s.gruppe_waehlen(b["nein"], True)
    assert b["nein"] in inhalt(s.unterhaltungen(persoenlich=True))
    s.gruppe_waehlen(b["ja"], False)
    assert b["ja"] not in inhalt(s.unterhaltungen(persoenlich=True)) and b["ja"] in inhalt(s.unterhaltungen(persoenlich=False))


def test_zahl_der_ausgeblendeten_stimmt_mit_der_liste_ueberein(welt):
    s, k = welt
    b = bestand(s, k)
    assert s.ausgeblendet()["ausgeblendet"] == 3 == len(s.unterhaltungen(persoenlich=False)["unterhaltungen"])
    s.gruppe_waehlen(b["nein"], True)
    assert s.ausgeblendet()["ausgeblendet"] == 2 == len(s.eingang(persoenlich=False)["unterhaltungen"])
    # dieselben Filter wie der Eingang: Kanal, Art, Zeitraum, „wartet auf dich“
    assert s.ausgeblendet(kanal="mail")["ausgeblendet"] == len(s.eingang(persoenlich=False, kanal="mail")["unterhaltungen"]) == 2
    assert s.ausgeblendet(kanal="whatsapp")["ausgeblendet"] == 0
    assert s.ausgeblendet(art="rundschreiben")["ausgeblendet"] == 1
    assert s.ausgeblendet(tage=1, jetzt="2026-12-24T12:00:00Z")["ausgeblendet"] == 0
    assert s.ausgeblendet(tage=10, jetzt="2026-12-24T12:00:00Z")["ausgeblendet"] == 2
    assert s.ausgeblendet(wartet=True, jetzt="2026-12-24T12:00:00Z")["ausgeblendet"] == len(
        s.eingang(persoenlich=False, wartet=True, jetzt="2026-12-24T12:00:00Z")["unterhaltungen"]) == 0  # „wartet auf dich“ gibt es nur bei direkten, und die sind nie ausgeblendet


def test_zahl_ohne_nachrichten_und_leer(welt):
    s, _ = welt
    assert s.ausgeblendet() == {"ausgeblendet": 0}


def test_absender_festlegen_holt_rundschreiben_nach_persoenlich_auch_rueckwirkend(welt):
    s, k = welt
    b = bestand(s, k)
    assert b["rund"] in inhalt(s.unterhaltungen(persoenlich=False))
    stand = s.stand()
    antwort = s.absender_persoenlich({"art": "mail", "wert": NEWSLETTER.upper()}, True)
    assert antwort == {"art": "mail", "wert": NEWSLETTER, "persoenlich": True} and s.stand() == stand + 1
    assert inhalt(s.unterhaltungen(persoenlich=True)) == {b["direkt"], b["ja"], b["rund"]}  # rückwirkend: alte Nachricht zählt
    assert s.ausgeblendet()["ausgeblendet"] == 2
    assert s.absender_persoenlich({"art": "mail", "wert": NEWSLETTER}, True)["persoenlich"] is True and s.stand() == stand + 1  # zweimal ändert nichts
    # geht jeder Regel vor: auch eine automatische Mail desselben Absenders (andere Unterhaltung)
    neu = mail(s, k["mail"], NEWSLETTER, "Rechnung", art="automatisch", zeit=ZEIT)["unterhaltung"]
    assert neu in inhalt(s.unterhaltungen(persoenlich=True))


def test_festlegung_ueberlebt_neue_nachrichten_und_erneutes_einlesen(welt):
    s, k = welt
    s.absender_persoenlich({"art": "mail", "wert": NEWSLETTER}, True)
    erste = mail(s, k["mail"], NEWSLETTER, "Eins", faden="faden-n", art="rundschreiben", zeit=ZEIT)
    mail(s, k["mail"], NEWSLETTER, "Zwei", faden="faden-n", art="rundschreiben", zeit="2026-12-21T10:00:00Z")
    assert erste["unterhaltung"] in inhalt(s.unterhaltungen(persoenlich=True))
    # dieselbe Nachricht noch einmal einlesen (gleiche Kennung): nichts doppelt, Festlegung unverändert
    roh = {"kennung": "<m-doppelt@test.example>", "unterhaltung": {"kennung": "faden-n", "art": "rundschreiben"}, "zeit": ZEIT,
           "von": {"art": "mail", "wert": NEWSLETTER}, "an": [{"art": "mail", "wert": "robin@keller.example"}], "betreff": "B", "text": "T"}
    s.rohnachricht_aufnehmen(k["mail"], roh)
    s.rohnachricht_aufnehmen(k["mail"], roh)
    assert inhalt(s.unterhaltungen(persoenlich=True)) == {erste["unterhaltung"]}
    assert s.unterhaltungen(persoenlich=True)["unterhaltungen"][0]["anzahl"] == 3
    assert s.absender_persoenlich_liste() == [{"art": "mail", "wert": NEWSLETTER}]


def test_festlegung_gilt_auch_fuer_einen_absender_ohne_bisherige_nachricht(welt):
    s, k = welt
    s.absender_persoenlich({"art": "mail", "wert": "spaeter@laden.example"}, True)
    spaeter = mail(s, k["mail"], "spaeter@laden.example", "Hallo", art="rundschreiben", zeit=ZEIT)["unterhaltung"]
    assert inhalt(s.unterhaltungen(persoenlich=True)) == {spaeter}


def test_aufheben_stellt_den_alten_zustand_wieder_her(welt):
    s, k = welt
    b = bestand(s, k)
    vorher = (inhalt(s.unterhaltungen(persoenlich=True)), s.ausgeblendet())
    s.absender_persoenlich({"art": "mail", "wert": NEWSLETTER}, True)
    stand = s.stand()
    assert s.absender_persoenlich({"art": "mail", "wert": NEWSLETTER}, False)["persoenlich"] is False
    assert (inhalt(s.unterhaltungen(persoenlich=True)), s.ausgeblendet()) == vorher and s.stand() == stand + 1
    assert s.absender_persoenlich({"art": "mail", "wert": NEWSLETTER}, False)["persoenlich"] is False and s.stand() == stand + 1
    assert s.absender_persoenlich_liste() == [] and b["rund"] in inhalt(s.unterhaltungen(persoenlich=False))


def test_absender_in_einer_nicht_gewaehlten_gruppe_holt_sie_nicht_zurueck(welt):
    s, k = welt
    b = bestand(s, k)
    s.absender_persoenlich({"art": "telefon", "wert": "+491713920043"}, True)
    assert b["nein"] not in inhalt(s.unterhaltungen(persoenlich=True))


def test_mail_an_mich_selbst_ist_nicht_persoenlich_und_bleibt_auffindbar(welt):
    """Notizen an mich selbst (#174): nie Persönlich, nie „Wartet auf dich“, keine Person; über die Art und unter „Übrige“."""
    s, k = welt
    b = bestand(s, k)
    personen = len(s.personen())
    notiz = mail(s, k["mail"], "robin@keller.example", "Einkaufsliste", art="an_mich", zeit=ZEIT)["unterhaltung"]
    gesendet = mail(s, k["mail"], "robin@keller.example", "Bericht", art="an_mich", zeit=ZEIT, ausgehend=True)["unterhaltung"]
    assert {notiz, gesendet}.isdisjoint(inhalt(s.unterhaltungen(persoenlich=True)))
    assert {notiz, gesendet} <= inhalt(s.unterhaltungen(persoenlich=False))
    assert inhalt(s.unterhaltungen(art="an_mich")) == {notiz, gesendet}
    assert {notiz, gesendet}.isdisjoint(inhalt(s.eingang(wartet=True)))
    assert not any(u["wartet_auf_dich"] for u in s.eingang()["unterhaltungen"] if u["id"] in (notiz, gesendet))
    grund = {u["id"]: u["persoenlich"] for u in s.unterhaltungen()["unterhaltungen"]}
    assert grund[notiz] is None and grund[gesendet] is None and b["direkt"] in grund
    assert len(s.personen()) == personen


def test_unterhaltung_nennt_ob_und_warum_sie_persoenlich_ist(welt):
    s, k = welt
    b = bestand(s, k)
    s.absender_persoenlich({"art": "mail", "wert": NEWSLETTER}, True)
    grund = {u["id"]: u["persoenlich"] for u in s.unterhaltungen()["unterhaltungen"]}
    assert grund == {b["direkt"]: "direkt", b["ja"]: "gruppe", b["rund"]: "absender", b["auto"]: None, b["nein"]: None}


def test_nur_der_betreiber_und_nur_gueltige_eingaben(welt):
    s, _ = welt
    for wer in HANDELNDE:
        with fehler("nur_ich"):
            s.absender_persoenlich({"art": "mail", "wert": NEWSLETTER}, True, wer=wer)
    with fehler("eingabe"):
        s.absender_persoenlich({"art": "mail", "wert": NEWSLETTER}, "ja")
    with fehler("eingabe"):
        s.absender_persoenlich({"art": "mail", "wert": NEWSLETTER, "x": 1}, True)
    with fehler("mailadresse"):
        s.absender_persoenlich({"art": "mail", "wert": "kein-absender"}, True)
    with fehler("eigene_kennung"):
        s.absender_persoenlich({"art": "mail", "wert": "robin@keller.example"}, True)
    with fehler("eingabe"):
        s.unterhaltungen(persoenlich="ja")
    assert s.absender_persoenlich_liste() == []


def test_filter_fuer_claude_bleibt_streng(welt):
    s, k = welt
    b = bestand(s, k)
    s.konto_nicht_fuer_claude(k["mail"], True)
    assert inhalt(s.unterhaltungen(persoenlich=True, fuer_claude=True)) == {b["ja"]}
    assert s.ausgeblendet(fuer_claude=True) == {"ausgeblendet": 0}  # die abgewählte Gruppe sieht Claude ohnehin nicht


# ---- Web-Schnittstelle -----------------------------------------------------------------------------------------------

@pytest.fixture
async def dienst(aiohttp_client, welt):
    s, k = welt
    client = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), s))
    return client, s, k


async def test_adressen_persoenlich(dienst):
    client, s, k = dienst
    b = bestand(s, k)
    antwort = await client.get("/api/eingang?persoenlich=1", headers=MIT)
    assert antwort.status == 200 and {u["id"] for u in (await antwort.json())["unterhaltungen"]} == {b["direkt"], b["ja"]}
    antwort = await client.get("/api/eingang?persoenlich=0", headers=MIT)
    assert {u["id"] for u in (await antwort.json())["unterhaltungen"]} == {b["rund"], b["auto"], b["nein"]}
    assert (await (await client.get("/api/eingang/ausgeblendet", headers=MIT)).json()) == {"ausgeblendet": 3}
    assert (await (await client.get("/api/eingang/ausgeblendet?kanal=whatsapp", headers=MIT)).json()) == {"ausgeblendet": 1}
    assert (await client.get("/api/eingang?persoenlich=2", headers=MIT)).status == 400
    assert (await client.get("/api/eingang/ausgeblendet?x=1", headers=MIT)).status == 400
    antwort = await client.post("/api/absender/persoenlich", json={"art": "mail", "wert": NEWSLETTER, "persoenlich": True}, headers=MIT)
    assert antwort.status == 200 and (await antwort.json()) == {"absender": {"art": "mail", "wert": NEWSLETTER, "persoenlich": True}}
    assert (await (await client.get("/api/absender/persoenlich", headers=MIT)).json()) == {"absender": [{"art": "mail", "wert": NEWSLETTER}]}
    assert (await (await client.get("/api/eingang/ausgeblendet", headers=MIT)).json()) == {"ausgeblendet": 2}
    antwort = await client.post("/api/absender/persoenlich", json={"art": "mail", "wert": NEWSLETTER, "persoenlich": False}, headers=MIT)
    assert (await antwort.json())["absender"]["persoenlich"] is False
    assert (await (await client.get("/api/absender/persoenlich", headers=MIT)).json()) == {"absender": []}
    for falsch in ({}, {"art": "mail", "wert": NEWSLETTER}, {"art": "mail", "wert": NEWSLETTER, "persoenlich": "ja"},
                   {"art": "mail", "wert": NEWSLETTER, "persoenlich": True, "x": 1}):
        assert (await client.post("/api/absender/persoenlich", json=falsch, headers=MIT)).status == 400


async def test_ohne_sitzung_sind_die_adressen_gesperrt(dienst):
    client, s, k = dienst
    unbekannt = await client.get("/api/gibt-es-nicht")
    for methode, pfad in (("get", "/api/eingang/ausgeblendet"), ("get", "/api/absender/persoenlich"), ("post", "/api/absender/persoenlich")):
        for koepfe in ({}, {"Authorization": "Bearer falsch"}, {"Authorization": SCHLUESSEL}):
            antwort = await getattr(client, methode)(pfad, headers=koepfe)
            assert antwort.status == 401 and await antwort.read() == await unbekannt.read()
    assert s.absender_persoenlich_liste() == []


def test_unentschiedene_gruppe_mit_nachrichten_faellt_in_keine_luecke(welt):
    """Altbestand: eine Gruppe ohne Entscheidung (NULL) zählt zum Rest, nie zu keinem von beiden."""
    s, k = welt
    b = bestand(s, k)
    s.db.execute("UPDATE unterhaltungen SET gruppe_ausgewaehlt = NULL WHERE id = ?", (b["ja"],))
    assert b["ja"] in inhalt(s.unterhaltungen(persoenlich=False)) and b["ja"] not in inhalt(s.unterhaltungen(persoenlich=True))
    assert s.ausgeblendet()["ausgeblendet"] == len(s.eingang(persoenlich=False)["unterhaltungen"])
