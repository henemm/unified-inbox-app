"""Probe #12: Anmeldung wie Claude Code an einer Wegwerf-Instanz mit erfundenen Daten (über Tunnel auf localhost:18747).

Schritte wie im MCP-Verfahren: 401 mit Verweis, Beschreibungen, Programm-Anmeldung mit Rückweg über localhost,
Bestätigung im Browser mit (virtuellem) Passkey, Rückweg fängt der eigene Empfänger, Tausch mit PKCE und resource,
einmal erneuern. Schlüssel nur in Dateien mit Rechten 600, nie in der Ausgabe.
"""
import asyncio, base64, hashlib, http.server, json, os, secrets, sys, threading, urllib.parse, urllib.request
from playwright.async_api import async_playwright

A = "http://localhost:18747"
HIER = os.path.dirname(os.path.abspath(__file__))
fang = {}


class Rueckweg(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        teile = urllib.parse.urlsplit(self.path)
        fang.update(pfad=teile.path, **{k: v[0] for k, v in urllib.parse.parse_qs(teile.query).items()})
        self.send_response(200); self.send_header("Content-Type", "text/plain; charset=utf-8"); self.end_headers()
        self.wfile.write("Anmeldung abgeschlossen. Du kannst dieses Fenster schließen.".encode())

    def log_message(self, *a):
        pass


def anfrage(methode, pfad, daten=None, form=False, kopf=None):
    koerper = None
    k = dict(kopf or {})
    if daten is not None:
        koerper = urllib.parse.urlencode(daten).encode() if form else json.dumps(daten).encode()
        k["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
    r = urllib.request.Request(A + pfad, data=koerper, method=methode, headers=k)
    try:
        with urllib.request.urlopen(r) as a:
            return a.status, dict(a.headers), a.read().decode()
    except urllib.error.HTTPError as f:
        return f.code, dict(f.headers), f.read().decode()


def schritt(nr, text, ok):
    print(f"{nr:>2}. {'OK ' if ok else 'FEHLER'} {text}")
    if not ok:
        sys.exit(1)


def geheim(name, wert):
    pfad = os.path.join(HIER, name)
    fd = os.open(pfad, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(wert)


async def main():
    srv = http.server.HTTPServer(("127.0.0.1", 0), Rueckweg)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    rueck = f"http://localhost:{srv.server_port}/callback"

    s, k, _ = anfrage("POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    verweis = k.get("WWW-Authenticate", "")
    schritt(1, f"/mcp ohne Zugang: {s}, Verweis auf Beschreibung: {'resource_metadata' in verweis}", s == 401 and "resource_metadata" in verweis)
    s, _, t = anfrage("GET", "/.well-known/oauth-protected-resource"); res = json.loads(t)
    s2, _, t2 = anfrage("GET", "/.well-known/oauth-authorization-server"); srvb = json.loads(t2)
    schritt(2, f"Beschreibungen: resource {res['resource']}, PKCE {srvb['code_challenge_methods_supported']}, Anmeldung {'registration_endpoint' in srvb}",
            s == s2 == 200 and srvb["code_challenge_methods_supported"] == ["S256"])
    s, _, t = anfrage("POST", "/oauth/register", {"client_name": "Claude Code (inbox-probe)", "redirect_uris": [rueck],
                                                  "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
                                                  "token_endpoint_auth_method": "none"})
    schritt(3, f"Programm-Anmeldung mit Rückweg über localhost (Anschluss {srv.server_port}): {s}", s == 201)
    client_id = json.loads(t)["client_id"]
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    ziel = A + "/oauth/authorize?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": client_id, "redirect_uri": rueck, "code_challenge": challenge,
        "code_challenge_method": "S256", "resource": res["resource"], "state": state})

    async with async_playwright() as p:
        b = await p.chromium.launch()
        kontext = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, color_scheme="light", locale="de-DE")
        seite = await kontext.new_page()
        cdp = await kontext.new_cdp_session(seite)
        await cdp.send("WebAuthn.enable")
        await cdp.send("WebAuthn.addVirtualAuthenticator", {"options": {"protocol": "ctap2", "transport": "internal", "hasResidentKey": True,
                       "hasUserVerification": True, "isUserVerified": True, "automaticPresenceSimulation": True}})
        await seite.goto(A + "/#/erstes-geraet")
        await seite.get_by_label("Code", exact=True).fill(open(os.path.join(HIER, "code")).read().strip())
        await seite.get_by_label("Name dieses Geräts", exact=False).fill("Probe-Rechner")
        await seite.get_by_role("button", name="Passkey anlegen").click()
        await seite.wait_for_url("**/#/eingang", timeout=15000)
        schritt(4, "Erstes Gerät der Wegwerf-Instanz mit Passkey angelegt", True)
        await seite.goto(ziel)
        await seite.get_by_role("button", name="Mit Passkey bestätigen").wait_for()
        text = await seite.locator("main").inner_text()
        lokal = "Programm auf diesem Rechner" in text and "Claude Code verbindest" in text
        await seite.screenshot(path=os.path.join(HIER, "bestaetigung-claude-code.png"), full_page=True)
        schritt(5, "Bestätigungsseite nennt das Programm auf diesem Rechner und warnt", lokal)
        await seite.get_by_role("button", name="Mit Passkey bestätigen").click()
        await seite.wait_for_url(rueck + "*", timeout=15000)
        await b.close()
    schritt(6, f"Rückweg erreicht, state unverändert: {fang.get('state') == state}", fang.get("pfad") == "/callback" and fang.get("state") == state and "code" in fang)

    s, _, t = anfrage("POST", "/oauth/token", {"grant_type": "authorization_code", "code": fang["code"], "client_id": client_id,
                                               "redirect_uri": rueck, "code_verifier": verifier, "resource": res["resource"]}, form=True)
    tausch = json.loads(t)
    schritt(7, f"Code gegen Zugang: {s}, gilt {tausch.get('expires_in')} s, mit Erneuerung: {'refresh_token' in tausch}", s == 200)
    s, _, _ = anfrage("POST", "/oauth/token", {"grant_type": "authorization_code", "code": fang["code"], "client_id": client_id,
                                               "redirect_uri": rueck, "code_verifier": verifier, "resource": res["resource"]}, form=True)
    schritt(8, f"Derselbe Code ein zweites Mal: {s} (abgelehnt)", s == 400)
    s, _, t = anfrage("POST", "/oauth/token", {"grant_type": "refresh_token", "refresh_token": tausch["refresh_token"],
                                               "client_id": client_id, "resource": res["resource"]}, form=True)
    neu = json.loads(t)
    schritt(9, f"Erneuern: {s}, neuer Zugangsschlüssel: {neu.get('access_token') != tausch['access_token']}", s == 200)
    kopf = {"Authorization": "Bearer " + neu["access_token"]}
    s, _, t = anfrage("POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}, kopf=kopf)
    init = json.loads(t)["result"]
    s2, _, t2 = anfrage("POST", "/mcp", {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, kopf=kopf)
    werkzeuge = json.loads(t2)["result"]["tools"]
    lesend = sum(w["annotations"]["readOnlyHint"] for w in werkzeuge)
    schritt(10, f"Konnektor offen: Fassung {init['protocolVersion']}, {len(werkzeuge)} Werkzeuge, davon {lesend} nur lesend, Anweisung {len(init['instructions'].encode())} Byte",
            s == s2 == 200)
    geheim("mcp.json", json.dumps({"mcpServers": {"inbox": {"type": "http", "url": A + "/mcp", "headers": kopf}}}))
    print("    Zugang für Claude Code liegt in mcp.json (Rechte 600).")


asyncio.run(main())
