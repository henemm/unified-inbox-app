"""Web-Push, Routen und Probe-Befehl (docs/specs/fast/web-push.md, #26, AC-1 bis AC-3, AC-7, AC-8, AC-11, AC-12).

Kein Netz: der Sender ist ausgetauscht. Alle Adressen, Schlüssel und Namen sind erfunden.
"""
import pytest

from inbox import __main__ as start
from inbox import texte
from inbox.dienst import ANMELDUNG, MITTEILUNGEN, app_bauen
from inbox.einstellungen import Einstellungen
from inbox.mitteilungen import Mitteilungen
from inbox.speicher import Speicher
from passkey import ADRESSE, Passkey, Uhr
from test_dienst import SCHLUESSEL
from test_dienst_anmeldung import HERKUNFT, geraet_anlegen, schicken
from test_mitteilungen import ENDPUNKT, Abo, Sender, geraet

PFADE = (("GET", "/api/mitteilungen"), ("POST", "/api/mitteilungen/anmelden"),
         ("POST", "/api/mitteilungen/abmelden"), ("POST", "/api/mitteilungen/probe"))


def daten(abo: Abo, endpoint: str | None = None) -> dict:
    return {"endpoint": endpoint or abo.endpoint, "p256dh": abo.p256dh, "auth": abo.auth}


def abos(speicher) -> int:
    return speicher.db.execute("SELECT COUNT(*) FROM push_abos").fetchone()[0]


@pytest.fixture
def sender():
    return Sender()


@pytest.fixture
async def dienst(aiohttp_client, monat, sender):
    speicher, _ = monat
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), speicher,
                    uhr=Uhr(), mitteilung_sender=sender)
    return await aiohttp_client(app)


@pytest.fixture
async def ohne_adresse(aiohttp_client, monat, sender):
    speicher, _ = monat
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), speicher, mitteilung_sender=sender)
    return await aiohttp_client(app)


async def aufrufen(client, methode: str, pfad: str, sitzung: str | None = None, inhalt=None):
    antwort = await schicken(client, pfad, inhalt, sitzung=sitzung, methode=methode.lower())
    return antwort.status, await antwort.json()


async def test_ohne_sitzung_lehnen_alle_vier_ab_und_es_entsteht_kein_abo(dienst, monat, sender):  # AC-2
    speicher, _ = monat
    abo = Abo()
    for methode, pfad in PFADE:
        status, antwort = await aufrufen(dienst, methode, pfad, inhalt=daten(abo) if methode == "POST" else None)
        assert status == 401 and antwort["fehler"] == "anmeldung", pfad
    assert abos(speicher) == 0 and sender.ziele == []


async def test_schluessel_der_instanz_ohne_sitzung_reicht_nicht(dienst, monat):  # AC-2 (Abo gehört einem Gerät)
    speicher, _ = monat
    for methode, pfad in PFADE:
        antwort = await getattr(dienst, methode.lower())(pfad, json=daten(Abo()) if methode == "POST" else None,
                                                         headers={"Authorization": f"Bearer {SCHLUESSEL}", **HERKUNFT})
        assert antwort.status == 403, pfad
    assert abos(speicher) == 0


async def test_anmelden_zeigt_sich_im_stand(dienst, monat):  # AC-1
    speicher, _ = monat
    sitzung = await geraet_anlegen(dienst, Passkey())
    status, vorher = await aufrufen(dienst, "GET", "/api/mitteilungen", sitzung)
    assert status == 200 and vorher["verfuegbar"] is True and vorher["angemeldet"] is False
    assert len(vorher["schluessel"]) == 87  # 65 Byte, base64url
    assert (await aufrufen(dienst, "POST", "/api/mitteilungen/anmelden", sitzung, daten(Abo())))[0] == 200
    assert abos(speicher) == 1
    _, nachher = await aufrufen(dienst, "GET", "/api/mitteilungen", sitzung)
    assert nachher["angemeldet"] is True and nachher["schluessel"] == vorher["schluessel"]
    # zweimal anmelden bleibt ein Abo
    await aufrufen(dienst, "POST", "/api/mitteilungen/anmelden", sitzung, daten(Abo("https://push.example.net/wpush/zwei")))
    assert abos(speicher) == 1


async def test_abmelden_entfernt_das_abo(dienst, monat):  # AC-1
    speicher, _ = monat
    sitzung = await geraet_anlegen(dienst, Passkey())
    await aufrufen(dienst, "POST", "/api/mitteilungen/anmelden", sitzung, daten(Abo()))
    assert (await aufrufen(dienst, "POST", "/api/mitteilungen/abmelden", sitzung, {}))[0] == 200
    assert abos(speicher) == 0
    assert (await aufrufen(dienst, "GET", "/api/mitteilungen", sitzung))[1]["angemeldet"] is False


@pytest.mark.parametrize("endpoint", ["http://push.example.net/x", "https://localhost/x", "https://127.0.0.1/x",
                                      "https://192.168.1.5/x", "https://[::1]/x", "https://push.example.net/" + "a" * 520])
async def test_ungueltiger_endpunkt_wird_abgelehnt_und_nie_angefragt(dienst, monat, sender, endpoint):  # AC-3
    speicher, _ = monat
    sitzung = await geraet_anlegen(dienst, Passkey())
    status, antwort = await aufrufen(dienst, "POST", "/api/mitteilungen/anmelden", sitzung, daten(Abo(), endpoint))
    assert status == 400 and antwort["fehler"] == "eingabe"
    assert abos(speicher) == 0 and sender.ziele == []


@pytest.mark.parametrize("inhalt", [{}, {"endpoint": ENDPUNKT}, {"endpoint": ENDPUNKT, "p256dh": "AAAA", "auth": "AAAA"}])
async def test_fehlende_oder_falsche_angaben_sind_eine_abweisung(dienst, monat, inhalt):  # AC-3
    speicher, _ = monat
    sitzung = await geraet_anlegen(dienst, Passkey())
    status, antwort = await aufrufen(dienst, "POST", "/api/mitteilungen/anmelden", sitzung, inhalt)
    assert status == 400 and antwort["fehler"] == "eingabe" and abos(speicher) == 0


async def test_fremde_felder_werden_abgelehnt(dienst):  # AC-3
    sitzung = await geraet_anlegen(dienst, Passkey())
    status, _ = await aufrufen(dienst, "POST", "/api/mitteilungen/anmelden", sitzung, {**daten(Abo()), "extra": 1})
    assert status == 400


async def test_probe_geht_nur_an_dieses_geraet(dienst, monat, sender):  # AC-8
    sitzung_a = await geraet_anlegen(dienst, Passkey(), "Telefon Dachs")
    sitzung_b = await geraet_anlegen(dienst, Passkey(), "Tablet Igel")
    abo_a, abo_b = Abo("https://push.example.net/wpush/a"), Abo("https://push.example.net/wpush/b")
    await aufrufen(dienst, "POST", "/api/mitteilungen/anmelden", sitzung_a, daten(abo_a))
    await aufrufen(dienst, "POST", "/api/mitteilungen/anmelden", sitzung_b, daten(abo_b))
    status, antwort = await aufrufen(dienst, "POST", "/api/mitteilungen/probe", sitzung_a, {})
    assert status == 200 and antwort["gesendet"] == 1 and antwort["grund"] is None
    assert sender.ziele == [abo_a.endpoint]


async def test_probe_ohne_abo_sagt_den_grund(dienst, sender):  # AC-11
    sitzung = await geraet_anlegen(dienst, Passkey())
    status, antwort = await aufrufen(dienst, "POST", "/api/mitteilungen/probe", sitzung, {})
    assert status == 200 and antwort["gesendet"] == 0 and antwort["grund"] == "keine_geraete" and sender.ziele == []


async def test_entzogenes_geraet_bekommt_nichts_mehr(dienst, monat, sender):  # AC-7
    speicher, _ = monat
    erstes = await geraet_anlegen(dienst, Passkey(), "Telefon Dachs")
    zweites = await geraet_anlegen(dienst, Passkey(), "Tablet Igel")
    await aufrufen(dienst, "POST", "/api/mitteilungen/anmelden", zweites, daten(Abo()))
    nummer = speicher.db.execute("SELECT id FROM passkeys WHERE name = 'Tablet Igel'").fetchone()[0]
    assert (await aufrufen(dienst, "POST", f"/api/anmeldung/geraete/{nummer}/entziehen", erstes, {}))[0] == 200
    assert abos(speicher) == 0
    assert (await dienst.app[MITTEILUNGEN].senden("probe"))["grund"] == "keine_geraete" and sender.ziele == []


async def test_ohne_inbox_adresse_nicht_verfuegbar(ohne_adresse, monat, sender):  # AC-11
    # Ohne Adresse gibt es keine Anmeldung per Passkey; der Dienst meldet es auch über seine Hülle.
    speicher, _ = monat
    mt = ohne_adresse.app[MITTEILUNGEN]
    assert mt.verfuegbar() is False
    assert (await mt.senden("probe"))["grund"] == "nicht_verfuegbar" and sender.ziele == [] and abos(speicher) == 0


# ---- Probe-Befehl ----------------------------------------------------------------------------------------------

def _befehl(monkeypatch, tmp_path, adresse: str | None, abo: bool, sender: Sender, status: int = 201):
    daten_pfad = tmp_path / "inbox.db"
    monkeypatch.setenv("INBOX_DATEN", str(daten_pfad))
    monkeypatch.setenv("INBOX_SCHLUESSEL", SCHLUESSEL)
    if adresse:
        monkeypatch.setenv("INBOX_ADRESSE", adresse)
    else:
        monkeypatch.delenv("INBOX_ADRESSE", raising=False)
    sender.status = status
    monkeypatch.setattr(start, "MITTEILUNG_SENDER", sender)
    if abo:
        speicher = Speicher(str(daten_pfad))
        a = Abo()
        Mitteilungen(speicher, ADRESSE).anmelden(geraet(speicher, "Telefon Dachs"), a.endpoint, a.p256dh, a.auth)
        speicher.schliessen()


def test_probe_befehl_sendet_und_meldet(monkeypatch, tmp_path, capsys, sender):  # AC-8 (Befehl), AC-11
    _befehl(monkeypatch, tmp_path, ADRESSE, True, sender)
    assert start.mitteilung(["probe"]) == 0
    assert len(sender.ziele) == 1
    assert texte.text(texte.VORGABE, "betrieb.mitteilung_probe_gesendet", gesendet=1, entfernt=0, fehler=0) in capsys.readouterr().out


def test_probe_befehl_ohne_geraet_nennt_den_grund(monkeypatch, tmp_path, capsys, sender):  # AC-11
    _befehl(monkeypatch, tmp_path, ADRESSE, False, sender)
    assert start.mitteilung(["probe"]) == 1 and sender.ziele == []
    assert texte.text(texte.VORGABE, "betrieb.mitteilung_probe_keine_geraete") in capsys.readouterr().out


def test_probe_befehl_ohne_adresse_nennt_den_grund(monkeypatch, tmp_path, capsys, sender):  # AC-11
    _befehl(monkeypatch, tmp_path, None, False, sender)
    assert start.mitteilung(["probe"]) == 1 and sender.ziele == []
    assert texte.text(texte.VORGABE, "betrieb.mitteilung_probe_nicht_verfuegbar") in capsys.readouterr().out


def test_probe_befehl_zaehlt_fehler(monkeypatch, tmp_path, capsys, sender):  # AC-6
    _befehl(monkeypatch, tmp_path, ADRESSE, True, sender, status=500)
    assert start.mitteilung(["probe"]) == 1
    assert texte.text(texte.VORGABE, "betrieb.mitteilung_probe_gesendet", gesendet=0, entfernt=0, fehler=1) in capsys.readouterr().out


def test_unbekannter_mitteilungsbefehl_zeigt_den_aufruf(monkeypatch):
    with pytest.raises(SystemExit) as e:
        start.mitteilung(["anders"])
    assert str(e.value) == texte.text(texte.VORGABE, "betrieb.mitteilung_aufruf")


def test_neue_texte_in_beiden_sprachen():  # AC-12
    for schluessel in ("betrieb.mitteilung_probe_gesendet", "betrieb.mitteilung_probe_keine_geraete",
                       "betrieb.mitteilung_probe_nicht_verfuegbar", "betrieb.mitteilung_aufruf"):
        assert texte.KATALOGE["de"].get(schluessel) and texte.KATALOGE["en"].get(schluessel), schluessel
