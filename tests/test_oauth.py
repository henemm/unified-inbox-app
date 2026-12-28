"""Anmeldung der Claude-App mit Passkey (docs/specs/fast/konnektor-oauth.md, AC-1 bis AC-14). Alle Daten sind erfunden."""
import base64
import hashlib
import html
import json
import re
import secrets
from urllib.parse import parse_qs, urlsplit

import pytest

from inbox import texte
from inbox.dienst import SPEICHER, app_bauen
from inbox.einstellungen import Einstellungen
from passkey import ADRESSE, Passkey, Uhr, b64e
from test_dienst import SCHLUESSEL
from test_dienst_anmeldung import geraet_anlegen

RUECKWEG = "https://claude.ai/api/mcp/auth_callback"
RESSOURCE = ADRESSE + "/mcp"
HERKUNFT = {"Origin": ADRESSE}
ERLAUBT = ("invalid_request", "invalid_grant", "invalid_client_metadata", "invalid_redirect_uri", "unsupported_grant_type")


@pytest.fixture
def uhr():
    return Uhr()


@pytest.fixture
async def dienst(aiohttp_client, monat, uhr):
    speicher, _ = monat
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), speicher, uhr=uhr))


@pytest.fixture
async def ohne_adresse(aiohttp_client, monat):
    speicher, _ = monat
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), speicher))


def paar() -> tuple[str, str]:
    """(code_verifier, code_challenge) nach PKCE S256."""
    verifier = secrets.token_urlsafe(48)
    return verifier, b64e(hashlib.sha256(verifier.encode()).digest())


async def programm(dienst, rueckweg=RUECKWEG, name="Claude") -> str:
    antwort = await dienst.post("/oauth/register", json={
        "client_name": name, "redirect_uris": [rueckweg], "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"]})
    assert antwort.status == 201, await antwort.text()
    return (await antwort.json())["client_id"]


def anfrage_von(client_id, challenge, /, **anders) -> dict:
    angaben = {"response_type": "code", "client_id": client_id, "redirect_uri": RUECKWEG, "code_challenge": challenge,
               "code_challenge_method": "S256", "resource": RESSOURCE, "state": "zustand-123", "scope": "lesen"}
    angaben.update(anders)
    return {k: v for k, v in angaben.items() if v is not None}


async def bestaetigen(dienst, pk, anfrage, koepfe=HERKUNFT, verfaelschen=False):
    aufgabe = await dienst.post("/oauth/aufgabe", headers=HERKUNFT)
    assert aufgabe.status == 200, await aufgabe.text()
    antwort = pk.anmelden((await aufgabe.json())["aufgabe"])
    if verfaelschen:
        antwort["response"]["signature"] = b64e(b"falsch" * 12)
    return await dienst.post("/oauth/bestaetigen", json={"anfrage": anfrage, "antwort": antwort}, headers=koepfe)


async def code_holen(dienst, pk, client_id, challenge, **anders) -> str:
    antwort = await bestaetigen(dienst, pk, anfrage_von(client_id, challenge, **anders))
    assert antwort.status == 200, await antwort.text()
    ziel = urlsplit((await antwort.json())["weiter"])
    angaben = parse_qs(ziel.query)
    assert f"{ziel.scheme}://{ziel.netloc}{ziel.path}" == RUECKWEG
    assert angaben["state"] == [anfrage_von(client_id, challenge, **anders)["state"]]
    return angaben["code"][0]


async def tauschen(dienst, client_id, code, verifier, /, **anders):
    daten = {"grant_type": "authorization_code", "code": code, "client_id": client_id, "redirect_uri": RUECKWEG,
             "code_verifier": verifier, "resource": RESSOURCE}
    daten.update(anders)
    return await dienst.post("/oauth/token", data={k: v for k, v in daten.items() if v is not None})


async def erneuern(dienst, client_id, schluessel, **anders):
    daten = {"grant_type": "refresh_token", "refresh_token": schluessel, "client_id": client_id, "resource": RESSOURCE}
    daten.update(anders)
    return await dienst.post("/oauth/token", data=daten)


async def verbinden(dienst, pk=None) -> tuple[str, dict, Passkey]:
    """Der ganze Weg bis zum Zugang: (client_id, Antwort des Tauschs, Passkey)."""
    pk = pk or Passkey()
    await geraet_anlegen(dienst, pk)
    client_id = await programm(dienst)
    verifier, challenge = paar()
    code = await code_holen(dienst, pk, client_id, challenge)
    antwort = await tauschen(dienst, client_id, code, verifier)
    assert antwort.status == 200, await antwort.text()
    return client_id, await antwort.json(), pk


async def mcp(dienst, schluessel, methode="tools/list", status=200):
    antwort = await dienst.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": methode}, headers={"Authorization": "Bearer " + schluessel})
    assert antwort.status == status, await antwort.text()
    return antwort


async def fehler_ist(antwort, code, status=400):
    assert antwort.status == status
    assert await antwort.json() == {"error": code}


async def test_mcp_ohne_zugang_verweist_auf_die_beschreibung(dienst, ohne_adresse):
    # AC-1
    for koepfe in ({}, {"Authorization": "Bearer falsch"}):
        antwort = await dienst.post("/mcp", json={}, headers=koepfe)
        assert antwort.status == 401
        assert antwort.headers["WWW-Authenticate"] == f'Bearer resource_metadata="{ADRESSE}/.well-known/oauth-protected-resource"'
        ohne = await ohne_adresse.post("/mcp", json={}, headers=koepfe)
        assert ohne.status == 401 and "WWW-Authenticate" not in ohne.headers


async def test_beschreibungen_stimmen(dienst, ohne_adresse):
    # AC-2
    geschuetzt = await (await dienst.get("/.well-known/oauth-protected-resource")).json()
    assert geschuetzt["resource"] == RESSOURCE and geschuetzt["authorization_servers"] == [ADRESSE]
    server = await (await dienst.get("/.well-known/oauth-authorization-server")).json()
    assert server["issuer"] == ADRESSE
    assert server["authorization_endpoint"] == ADRESSE + "/oauth/authorize"
    assert server["token_endpoint"] == ADRESSE + "/oauth/token"
    assert server["registration_endpoint"] == ADRESSE + "/oauth/register"
    assert server["code_challenge_methods_supported"] == ["S256"]
    assert server["token_endpoint_auth_methods_supported"] == ["none"]
    assert not server.get("client_id_metadata_document_supported")
    for pfad in ("/.well-known/oauth-protected-resource", "/.well-known/oauth-authorization-server"):
        assert (await ohne_adresse.get(pfad)).status == 401


async def test_programm_anmelden_nur_mit_dem_rueckweg_von_claude(dienst, monat):
    # AC-3
    speicher, _ = monat
    assert await programm(dienst)
    for rueckwege in ("https://boese.example/cb", "http://claude.ai/api/mcp/auth_callback", "", None,
                      [RUECKWEG, "https://boese.example/cb"], [], [RUECKWEG + "/"]):
        daten = {"client_name": "X", "redirect_uris": rueckwege if isinstance(rueckwege, list) else [rueckwege],
                 "token_endpoint_auth_method": "none"}
        if rueckwege is None:
            del daten["redirect_uris"]
        await fehler_ist(await dienst.post("/oauth/register", json=daten), "invalid_redirect_uri")
    await fehler_ist(await dienst.post("/oauth/register", json={"client_name": "x" * 81, "redirect_uris": [RUECKWEG]}), "invalid_client_metadata")
    # Grenze: 100 Programme, ältere ohne Zugang fallen vorher weg
    for _ in range(99):
        await programm(dienst)
    assert speicher.db.execute("SELECT COUNT(*) FROM oauth_programme").fetchone()[0] == 100
    await fehler_ist(await dienst.post("/oauth/register", json={"client_name": "x", "redirect_uris": [RUECKWEG]}), "invalid_client_metadata")
    speicher.db.execute("UPDATE oauth_programme SET angelegt = '2000-01-01T00:00:00Z'")
    assert await programm(dienst)
    assert speicher.db.execute("SELECT COUNT(*) FROM oauth_programme").fetchone()[0] == 1


async def test_bestaetigungsseite_prueft_die_anfrage_vollstaendig(dienst):
    # AC-4
    client_id = await programm(dienst)
    _, challenge = paar()
    seite = await dienst.get("/oauth/authorize", params=anfrage_von(client_id, challenge))
    text = await seite.text()
    assert seite.status == 200
    assert "frame-ancestors 'none'" in seite.headers["Content-Security-Policy"]
    assert "claude.ai" in text and texte.text("de", "oauth.knopf") in text
    englisch = await dienst.get("/oauth/authorize", params=anfrage_von(client_id, challenge), headers={"Accept-Language": "en"})
    assert texte.text("en", "oauth.knopf") in await englisch.text()
    falsch = (dict(client_id="unbekannt"), dict(redirect_uri="https://boese.example/cb"), dict(code_challenge=None),
              dict(code_challenge_method="plain"), dict(code_challenge="kurz"), dict(resource="https://boese.example/mcp"),
              dict(resource=None), dict(response_type="token"), dict(state="s" * 513))
    for anders in falsch:
        antwort = await dienst.get("/oauth/authorize", params=anfrage_von(client_id, challenge, **anders), allow_redirects=False)
        assert antwort.status == 400 and "Location" not in antwort.headers, anders
        assert texte.text("de", "oauth.knopf") not in await antwort.text()


async def test_fehlerseite_hat_viewport_wie_die_bestaetigungsseite(dienst):
    # #31: ohne viewport-Angabe ist die Schrift am Handy winzig.
    client_id = await programm(dienst)
    _, challenge = paar()
    fehler = await dienst.get("/oauth/authorize", params=anfrage_von(client_id, challenge, client_id="unbekannt"))
    ok = await dienst.get("/oauth/authorize", params=anfrage_von(client_id, challenge))
    assert fehler.status == 400
    for antwort in (fehler, ok):
        assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in await antwort.text()


async def test_seiten_tragen_die_gestaltung_der_web_app_mit_engster_richtlinie(dienst):
    # #31 (Variante A): ein eingebetteter Stil-Block, in der Richtlinie nur per Hash erlaubt, nie unsafe-inline.
    client_id = await programm(dienst)
    _, challenge = paar()
    fehler = await dienst.get("/oauth/authorize", params=anfrage_von(client_id, challenge, client_id="unbekannt"))
    ok = await dienst.get("/oauth/authorize", params=anfrage_von(client_id, challenge))
    for antwort in (fehler, ok):
        text, richtlinie = await antwort.text(), antwort.headers["Content-Security-Policy"]
        bloecke = re.findall(r"<style>(.*?)</style>", text, re.S)
        assert len(bloecke) == 1 and "<link" not in text and 'style="' not in text
        hash_ = base64.b64encode(hashlib.sha256(bloecke[0].encode()).digest()).decode()
        assert f"style-src 'sha256-{hash_}'" in richtlinie
        assert "unsafe-inline" not in richtlinie and "default-src 'none'" in richtlinie
        assert "<main>" in text
    text = await ok.text()
    assert 'class="karte"' in text and 'id="abbrechen"' in text and 'id="knopf"' in text
    assert "require-trusted-types-for 'script'" in ok.headers["Content-Security-Policy"]  # #110 AC-9
    assert 'class="karte fehler"' in await fehler.text()


async def test_bestaetigen_liefert_code_und_state(dienst):
    # AC-5
    pk = Passkey()
    await geraet_anlegen(dienst, pk)
    client_id = await programm(dienst)
    _, challenge = paar()
    code = await code_holen(dienst, pk, client_id, challenge)
    assert len(code) >= 32


async def test_bestaetigen_lehnt_alles_unechte_ab(dienst, monat):
    # AC-6
    speicher, _ = monat
    pk = Passkey()
    await geraet_anlegen(dienst, pk)
    client_id = await programm(dienst)
    _, challenge = paar()
    gut = anfrage_von(client_id, challenge)
    antworten = [await bestaetigen(dienst, pk, gut, verfaelschen=True),
                 await bestaetigen(dienst, pk, gut, koepfe={"Origin": "https://boese.example"}),
                 await bestaetigen(dienst, pk, gut, koepfe={}),
                 await bestaetigen(dienst, pk, anfrage_von(client_id, challenge, redirect_uri="https://boese.example/cb")),
                 await bestaetigen(dienst, pk, anfrage_von(client_id, challenge, code_challenge_method="plain")),
                 await bestaetigen(dienst, Passkey(), gut)]  # unbekannter Passkey
    for antwort in antworten:
        assert antwort.status == 400 and "weiter" not in await antwort.text()
    assert speicher.db.execute("SELECT COUNT(*) FROM oauth_codes").fetchone()[0] == 0
    # Wiederholung einer mitgeschnittenen Bestätigung
    aufgabe = await (await dienst.post("/oauth/aufgabe", headers=HERKUNFT)).json()
    antwort = pk.anmelden(aufgabe["aufgabe"])
    erste = await dienst.post("/oauth/bestaetigen", json={"anfrage": gut, "antwort": antwort}, headers=HERKUNFT)
    zweite = await dienst.post("/oauth/bestaetigen", json={"anfrage": gut, "antwort": antwort}, headers=HERKUNFT)
    assert erste.status == 200 and zweite.status == 400


async def test_abgelaufene_aufgabe_wird_abgelehnt(dienst, uhr):
    # AC-6
    pk = Passkey()
    await geraet_anlegen(dienst, pk)
    client_id = await programm(dienst)
    _, challenge = paar()
    aufgabe = await (await dienst.post("/oauth/aufgabe", headers=HERKUNFT)).json()
    uhr.vor(hours=1)
    antwort = await dienst.post("/oauth/bestaetigen", json={"anfrage": anfrage_von(client_id, challenge), "antwort": pk.anmelden(aufgabe["aufgabe"])},
                                headers=HERKUNFT)
    assert antwort.status == 400


async def test_code_gegen_zugang_und_mcp_oeffnet(dienst, monat):
    # AC-7
    speicher, _ = monat
    _, tausch, _ = await verbinden(dienst)
    assert tausch["token_type"].lower() == "bearer" and tausch["expires_in"] == 3600 and tausch["scope"] == "lesen"
    assert tausch["access_token"] and tausch["refresh_token"] and tausch["access_token"] != tausch["refresh_token"]
    antwort = await mcp(dienst, tausch["access_token"], "tools/call")
    assert antwort.status == 200
    zeile = speicher.db.execute("SELECT id, art, bezeichnung FROM konnektor_zugaenge").fetchone()
    assert zeile["art"] == "claude_app" and "Claude" in zeile["bezeichnung"]
    dump = "\n".join(speicher.db.iterdump())
    assert tausch["access_token"] not in dump and tausch["refresh_token"] not in dump


async def test_leseprotokoll_nennt_den_zugang(dienst, monat):
    # AC-7
    speicher, _ = monat
    _, tausch, _ = await verbinden(dienst)
    antwort = await dienst.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                              "params": {"name": "quellen_zustand", "arguments": {}}},
                                headers={"Authorization": "Bearer " + tausch["access_token"]})
    assert antwort.status == 200
    nummer = speicher.db.execute("SELECT id FROM konnektor_zugaenge WHERE art = 'claude_app'").fetchone()[0]
    assert [e["werkzeug"] for e in speicher.leseprotokoll(zugang=nummer)] == ["quellen_zustand"]


async def test_tausch_lehnt_falsches_ab(dienst):
    # AC-8
    pk = Passkey()
    await geraet_anlegen(dienst, pk)
    client_id = await programm(dienst)
    anderes = await programm(dienst)
    verifier, challenge = paar()
    for anders in (dict(code_verifier=secrets.token_urlsafe(48)), dict(client_id=anderes), dict(redirect_uri="https://boese.example/cb"),
                   dict(resource="https://boese.example/mcp"), dict(code="unbekannt"), dict(code_verifier=None)):
        code = await code_holen(dienst, pk, client_id, challenge)
        await fehler_ist(await tauschen(dienst, client_id, code, verifier, **anders), "invalid_grant")
        await fehler_ist(await tauschen(dienst, client_id, code, verifier), "invalid_grant")  # jeder Versuch verbraucht den Code
    code = await code_holen(dienst, pk, client_id, challenge)
    assert (await tauschen(dienst, client_id, code, verifier)).status == 200
    await fehler_ist(await tauschen(dienst, client_id, code, verifier), "invalid_grant")  # nur einmal


async def test_abgelaufener_code_gilt_nicht(dienst, monat):
    # AC-8
    speicher, _ = monat
    pk = Passkey()
    await geraet_anlegen(dienst, pk)
    client_id = await programm(dienst)
    verifier, challenge = paar()
    code = await code_holen(dienst, pk, client_id, challenge)
    speicher.db.execute("UPDATE oauth_codes SET bis = '2000-01-01T00:00:00Z'")
    await fehler_ist(await tauschen(dienst, client_id, code, verifier), "invalid_grant")


async def test_erneuern_ersetzt_die_schluessel_desselben_zugangs(dienst, monat):
    # AC-9
    speicher, _ = monat
    client_id, tausch, _ = await verbinden(dienst)
    antwort = await erneuern(dienst, client_id, tausch["refresh_token"])
    assert antwort.status == 200
    neu = await antwort.json()
    assert neu["access_token"] != tausch["access_token"] and neu["refresh_token"] != tausch["refresh_token"] and neu["expires_in"] == 3600
    await mcp(dienst, neu["access_token"])
    await mcp(dienst, tausch["access_token"], status=401)
    assert speicher.db.execute("SELECT COUNT(*) FROM konnektor_zugaenge").fetchone()[0] == 1
    assert (await erneuern(dienst, client_id, neu["refresh_token"])).status == 200


async def test_erneuern_lehnt_falsches_ab(dienst, monat):
    # AC-10
    speicher, _ = monat
    client_id, tausch, _ = await verbinden(dienst)
    fremd = await programm(dienst)
    await fehler_ist(await erneuern(dienst, fremd, tausch["refresh_token"]), "invalid_grant")
    await fehler_ist(await erneuern(dienst, client_id, "falsch"), "invalid_grant")
    await fehler_ist(await erneuern(dienst, client_id, tausch["access_token"]), "invalid_grant")
    speicher.db.execute("UPDATE konnektor_zugaenge SET erneuerung_bis = '2000-01-01T00:00:00Z'")
    await fehler_ist(await erneuern(dienst, client_id, tausch["refresh_token"]), "invalid_grant")


async def test_zugang_gilt_eine_stunde_schluessel_bleiben(dienst, monat):
    # AC-11
    speicher, _ = monat
    _, tausch, _ = await verbinden(dienst)
    _, claude_code = speicher.zugang_anlegen("schluessel", "Claude Code am iMac")
    speicher.db.execute("UPDATE konnektor_zugaenge SET gilt_bis = '2000-01-01T00:00:00Z' WHERE art = 'claude_app'")
    await mcp(dienst, tausch["access_token"], status=401)
    await mcp(dienst, claude_code)
    for kopf in (SCHLUESSEL,):
        await mcp(dienst, kopf, status=401)  # der Schlüssel der Instanz öffnet /mcp weiterhin nicht


async def test_widerruf_trifft_beide_schluessel(dienst, monat):
    # AC-12
    speicher, _ = monat
    client_id, tausch, _ = await verbinden(dienst)
    nummer = speicher.db.execute("SELECT id FROM konnektor_zugaenge WHERE art = 'claude_app'").fetchone()[0]
    speicher.zugang_widerrufen(nummer)
    await mcp(dienst, tausch["access_token"], status=401)
    await fehler_ist(await erneuern(dienst, client_id, tausch["refresh_token"]), "invalid_grant")


async def test_kaputte_eingaben_geben_nur_abweisungen_nach_dem_verfahren(dienst, caplog):
    # AC-13
    client_id = await programm(dienst)
    tief = "[" * 5000 + "]" * 5000
    posts = (("/oauth/register", dict(data=b"kein json")), ("/oauth/register", dict(data=tief)), ("/oauth/register", dict(json=[1, 2])),
             ("/oauth/register", dict(json={"client_name": 5, "redirect_uris": RUECKWEG})),
             ("/oauth/register", dict(json={"client_name": "x", "redirect_uris": [{"a": 1}]})),
             ("/oauth/bestaetigen", dict(data=b"\xff\xfe")), ("/oauth/bestaetigen", dict(json={"anfrage": 5, "antwort": []}), HERKUNFT),
             ("/oauth/bestaetigen", dict(data=tief), HERKUNFT),
             ("/oauth/token", dict(data=b"\xff\xfe=\x00")), ("/oauth/token", dict(data={"grant_type": "password"})),
             ("/oauth/token", dict(data="grant_type=authorization_code&grant_type=refresh_token&code=x")),
             ("/oauth/token", dict(data={"grant_type": "authorization_code", "code": "x" * 100000, "client_id": client_id})),
             ("/oauth/token", dict(json={"grant_type": "refresh_token"})))
    for eintrag in posts:
        pfad, daten = eintrag[0], eintrag[1]
        antwort = await dienst.post(pfad, headers=eintrag[2] if len(eintrag) > 2 else None, **daten)
        assert antwort.status in (400, 401), (pfad, antwort.status)
        text = await antwort.text()
        if antwort.status == 400:
            assert json.loads(text)["error"] in ERLAUBT, text
    await fehler_ist(await dienst.post("/oauth/token", data={"grant_type": "password"}), "unsupported_grant_type")
    assert "Traceback" not in caplog.text and "x" * 1000 not in caplog.text


async def test_kein_geheimnis_in_protokoll_und_antworten(dienst, caplog):
    # AC-13
    caplog.set_level("DEBUG")
    client_id, tausch, _ = await verbinden(dienst)
    await mcp(dienst, tausch["access_token"])
    await erneuern(dienst, client_id, tausch["refresh_token"])
    for geheim in (tausch["access_token"], tausch["refresh_token"]):
        assert geheim not in caplog.text


async def test_ohne_adresse_lehnt_jede_oauth_adresse_ab(ohne_adresse):
    # AC-2
    for methode, pfad in (("post", "/oauth/register"), ("get", "/oauth/authorize"), ("post", "/oauth/aufgabe"),
                          ("post", "/oauth/bestaetigen"), ("post", "/oauth/token")):
        antwort = await getattr(ohne_adresse, methode)(pfad)
        assert antwort.status == 401, pfad


def test_textkataloge_haben_die_neuen_schluessel():
    # AC-14
    for schluessel in ("titel", "frage", "darf", "rueckweg", "knopf", "abbrechen", "misslungen", "ungueltig", "warnung"):
        for sprache in ("de", "en"):
            assert texte.KATALOGE[sprache]["oauth." + schluessel].strip()
    assert "{host}" in texte.KATALOGE["de"]["oauth.rueckweg"] and "{host}" in texte.KATALOGE["en"]["oauth.rueckweg"]


async def test_bestaetigen_nimmt_nur_aufgaben_der_claude_app(dienst, monat):
    """AC-2 (#109): GIVEN eine Aufgabe der Web-App (`/api/anmeldung/aufgabe`)
    WHEN sie auf der Bestätigungsseite der Claude-App eingelöst wird
    THEN lehnt der Dienst ab, kein Code entsteht, und die Aufgabe ist verbraucht; eine Aufgabe von `/oauth/aufgabe` gelingt."""
    speicher, _ = monat
    pk = Passkey()
    await geraet_anlegen(dienst, pk)
    client_id = await programm(dienst)
    _, challenge = paar()
    gut = anfrage_von(client_id, challenge)
    von_web = await (await dienst.post("/api/anmeldung/aufgabe", json={"zweck": "anmelden"}, headers=HERKUNFT)).json()
    antwort = pk.anmelden(von_web["aufgabe"])
    abgelehnt = await dienst.post("/oauth/bestaetigen", json={"anfrage": gut, "antwort": antwort}, headers=HERKUNFT)
    assert abgelehnt.status == 400 and "weiter" not in await abgelehnt.text()
    assert speicher.db.execute("SELECT COUNT(*) FROM oauth_codes").fetchone()[0] == 0
    assert speicher.db.execute("SELECT COUNT(*) FROM aufgaben").fetchone()[0] == 0
    assert (await bestaetigen(dienst, pk, gut)).status == 200


# ---- Geringe Punkte aus der Prüfung (#110, docs/specs/fast/verbinden-claude-geringe-punkte.md) ---------------------------

async def test_bestaetigungsseite_warnt_vor_untergeschobenem_link(dienst):
    # AC-1
    client_id = await programm(dienst)
    _, challenge = paar()
    for sprache, kopf in (("de", {}), ("en", {"Accept-Language": "en"})):
        text = await (await dienst.get("/oauth/authorize", params=anfrage_von(client_id, challenge), headers=kopf)).text()
        warnung = html.escape(texte.text(sprache, "oauth.warnung"))
        assert warnung in text, sprache
        assert text.index(warnung) < text.index('id="knopf"'), sprache  # vor dem Knopf
    assert texte.text("de", "oauth.warnung") == "Nur bestätigen, wenn du gerade selbst in der Claude-App verbindest."
    assert texte.text("en", "oauth.warnung") == "Only confirm if you are connecting in the Claude app yourself right now."


def _zugang_zeile(speicher):
    return speicher.db.execute("SELECT id, widerrufen FROM konnektor_zugaenge WHERE art = 'claude_app'").fetchone()


async def test_doppelte_vorlage_nach_netzfehler_stellt_neue_schluessel_aus(dienst, monat, uhr):
    # AC-2
    speicher, _ = monat
    client_id, erst, _ = await verbinden(dienst)
    verloren = await (await erneuern(dienst, client_id, erst["refresh_token"])).json()  # Antwort kam nie an
    uhr.vor(seconds=20)
    antwort = await erneuern(dienst, client_id, erst["refresh_token"])
    assert antwort.status == 200
    neu = await antwort.json()
    await mcp(dienst, neu["access_token"])
    await mcp(dienst, verloren["access_token"], status=401)  # nur die zuletzt ausgestellten gelten
    await mcp(dienst, erst["access_token"], status=401)
    await fehler_ist(await erneuern(dienst, client_id, verloren["refresh_token"]), "invalid_grant")  # ältere Generation: nur abgewiesen
    assert _zugang_zeile(speicher)["widerrufen"] is None
    assert (await erneuern(dienst, client_id, neu["refresh_token"])).status == 200


async def test_alter_schluessel_nach_der_frist_oder_nach_gebrauch_widerruft_den_zugang(dienst, monat, uhr):
    # AC-3
    speicher, _ = monat
    client_id, erst, _ = await verbinden(dienst)
    neu = await (await erneuern(dienst, client_id, erst["refresh_token"])).json()
    uhr.vor(seconds=31)
    await fehler_ist(await erneuern(dienst, client_id, erst["refresh_token"]), "invalid_grant")
    assert _zugang_zeile(speicher)["widerrufen"] is not None
    await mcp(dienst, neu["access_token"], status=401)
    await fehler_ist(await erneuern(dienst, client_id, neu["refresh_token"]), "invalid_grant")


async def test_alter_schluessel_nach_gebrauch_des_neuen_zugangs_widerruft_auch_in_der_frist(dienst, monat):
    # AC-3
    speicher, _ = monat
    client_id, erst, _ = await verbinden(dienst)
    neu = await (await erneuern(dienst, client_id, erst["refresh_token"])).json()
    await mcp(dienst, neu["access_token"])  # der neue Zugangsschlüssel wird benutzt
    await fehler_ist(await erneuern(dienst, client_id, erst["refresh_token"]), "invalid_grant")
    assert _zugang_zeile(speicher)["widerrufen"] is not None
    await mcp(dienst, neu["access_token"], status=401)
    await fehler_ist(await erneuern(dienst, client_id, neu["refresh_token"]), "invalid_grant")


async def test_alter_schluessel_eines_fremden_programms_widerruft_nichts(dienst, monat):
    # AC-4
    speicher, _ = monat
    client_id, erst, _ = await verbinden(dienst)
    neu = await (await erneuern(dienst, client_id, erst["refresh_token"])).json()
    fremd = await programm(dienst)
    await fehler_ist(await erneuern(dienst, fremd, erst["refresh_token"]), "invalid_grant")
    await fehler_ist(await erneuern(dienst, client_id, "unbekannt"), "invalid_grant")
    assert _zugang_zeile(speicher)["widerrufen"] is None
    await mcp(dienst, neu["access_token"])


async def test_wiederholung_im_fenster_verlaengert_die_frist_nicht(dienst, monat, uhr):
    # AC-5
    speicher, _ = monat
    client_id, erst, _ = await verbinden(dienst)
    await erneuern(dienst, client_id, erst["refresh_token"])
    uhr.vor(seconds=20)
    assert (await erneuern(dienst, client_id, erst["refresh_token"])).status == 200  # Wiederholung im Fenster
    uhr.vor(seconds=20)  # 40 s nach der ersten Erneuerung, aber nur 20 s nach der Wiederholung
    await fehler_ist(await erneuern(dienst, client_id, erst["refresh_token"]), "invalid_grant")
    assert _zugang_zeile(speicher)["widerrufen"] is not None


def test_richtlinie_der_bestaetigungsseite_verlangt_trusted_types():
    # AC-9
    from inbox import oauth
    assert "require-trusted-types-for 'script'" in oauth.seiten_koepfe("x")["Content-Security-Policy"]


def test_skript_der_bestaetigungsseite_schreibt_kein_html_und_fuehrt_nichts_aus():
    # AC-9
    from inbox import oauth
    assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\s*\(|new\s+Function|srcdoc", oauth._SCHRIFT)


# ---- Claude Code: Rückweg über den eigenen Rechner (#513, RFC 8252) ------------------------------------------------

LOKAL = "http://localhost:53682/callback"


async def test_programm_anmelden_nimmt_den_rueckweg_ueber_den_eigenen_rechner(dienst):
    for rueckweg in (LOKAL, "http://127.0.0.1:41234/callback", "http://[::1]:8080/cb", "http://localhost/callback"):
        antwort = await dienst.post("/oauth/register", json={"client_name": "Claude Code", "redirect_uris": [rueckweg],
                                                              "token_endpoint_auth_method": "none"})
        assert antwort.status == 201, rueckweg
        assert (await antwort.json())["redirect_uris"] == [rueckweg]
    for falsch in ("https://localhost:53682/callback", "http://localhost.boese.example/cb", "http://127.0.0.2/cb",
                   "http://nutzer@localhost:1/cb", "http://localhost:1/cb?x=1", "http://localhost:1/cb#x", "http://localhost:0x50/cb",
                   "http://10.0.0.1:53682/callback", "http://localhost:99999/cb", "ftp://localhost/cb", "http:/localhost/cb"):
        antwort = await dienst.post("/oauth/register", json={"client_name": "X", "redirect_uris": [falsch], "token_endpoint_auth_method": "none"})
        await fehler_ist(antwort, "invalid_redirect_uri")
    await fehler_ist(await dienst.post("/oauth/register", json={"client_name": "X", "redirect_uris": [LOKAL, RUECKWEG]}),
                     "invalid_redirect_uri")


async def test_lokaler_rueckweg_darf_den_anschluss_wechseln_sonst_nichts(dienst):
    client_id = await programm(dienst, rueckweg=LOKAL, name="Claude Code")
    _, challenge = paar()
    for gut in (LOKAL, "http://localhost:60001/callback", "http://localhost/callback"):
        seite = await dienst.get("/oauth/authorize", params=anfrage_von(client_id, challenge, redirect_uri=gut))
        assert seite.status == 200, gut
    for falsch in ("http://127.0.0.1:53682/callback", "http://localhost:53682/anders", "https://localhost:53682/callback", RUECKWEG):
        seite = await dienst.get("/oauth/authorize", params=anfrage_von(client_id, challenge, redirect_uri=falsch), allow_redirects=False)
        assert seite.status == 400, falsch
    # Der Weg der Claude-App bleibt genau: ein anderer Anschluss gilt dort nicht
    app = await programm(dienst)
    seite = await dienst.get("/oauth/authorize", params=anfrage_von(app, challenge, redirect_uri="https://claude.ai:444/api/mcp/auth_callback"))
    assert seite.status == 400


async def test_bestaetigungsseite_nennt_bei_lokalem_rueckweg_den_rechner_und_warnt(dienst):
    client_id = await programm(dienst, rueckweg=LOKAL, name="Claude Code")
    _, challenge = paar()
    for sprache, kopf in (("de", {}), ("en", {"Accept-Language": "en"})):
        text = await (await dienst.get("/oauth/authorize", params=anfrage_von(client_id, challenge, redirect_uri=LOKAL), headers=kopf)).text()
        assert html.escape(texte.text(sprache, "oauth.rueckweg_lokal")) in text, sprache
        warnung = html.escape(texte.text(sprache, "oauth.warnung_lokal"))
        assert warnung in text and text.index(warnung) < text.index('id="knopf"'), sprache
        assert html.escape(texte.text(sprache, "oauth.warnung")) not in text, sprache


async def test_claude_code_kommt_ueber_den_lokalen_rueckweg_bis_zum_konnektor(dienst):
    pk = Passkey()
    await geraet_anlegen(dienst, pk)
    client_id = await programm(dienst, rueckweg=LOKAL, name="Claude Code")
    verifier, challenge = paar()
    weg = "http://localhost:61000/callback"  # neuer Anschluss beim nächsten Start
    antwort = await bestaetigen(dienst, pk, anfrage_von(client_id, challenge, redirect_uri=weg))
    assert antwort.status == 200, await antwort.text()
    ziel = urlsplit((await antwort.json())["weiter"])
    assert f"{ziel.scheme}://{ziel.netloc}{ziel.path}" == weg
    code = parse_qs(ziel.query)["code"][0]
    await fehler_ist(await tauschen(dienst, client_id, code, verifier, redirect_uri=LOKAL), "invalid_grant")  # nur der benutzte Weg
    code = parse_qs(urlsplit((await (await bestaetigen(dienst, pk, anfrage_von(client_id, challenge, redirect_uri=weg))).json())["weiter"]).query)["code"][0]
    getauscht = await tauschen(dienst, client_id, code, verifier, redirect_uri=weg)
    assert getauscht.status == 200, await getauscht.text()
    await mcp(dienst, (await getauscht.json())["access_token"])
    speicher = dienst.app[SPEICHER]
    assert [z["bezeichnung"] for z in speicher.zugaenge()] == ["Claude Code"]  # nicht „Claude-App Claude Code“
