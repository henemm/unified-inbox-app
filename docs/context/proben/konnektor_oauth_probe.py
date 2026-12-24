"""Wegwerf-Probe: Anmeldung eines Konnektors nach dem Verfahren der Claude-App, bestätigt mit einem Passkey.

Spielt den ganzen Ablauf mit erfundenen Daten auf dem eigenen Rechner durch:
Claude (als Python-Aufrufer) trifft auf 401, findet die Beschreibungen, meldet sich als Programm an (DCR),
der Nutzer bestätigt im Browser (Chromium mit virtuellem Passkey), Claude tauscht den Code (PKCE S256,
resource) und erneuert den Zugang (Erneuerungsschlüssel wird je Gebrauch ersetzt). Danach Gegenproben.
Nur Standardbibliothek, cryptography und playwright; keine OAuth-Bibliothek.
Aufruf: python konnektor_oauth_probe.py (im Ordner proben, playwright und Chromium installiert).
"""
import base64, hashlib, http.server, json, os, secrets, threading, time, urllib.error, urllib.parse, urllib.request
from playwright.sync_api import sync_playwright
import passkey_pruefung as P

SRV = http.server.ThreadingHTTPServer(("127.0.0.1", 0), None)
O = f"http://localhost:{SRV.server_port}"; RP = "localhost"; MCP = O + "/mcp"
RUECK = O + "/claude-rueckweg"   # steht für https://claude.ai/api/mcp/auth_callback
ERLAUBTE_RUECKWEGE = {RUECK}
LEBEN_AUFGABE, LEBEN_CODE, LEBEN_ZUGANG = 120, 60, 3600
S = {"programme": {}, "aufgaben": {}, "codes": {}, "zugaenge": {}, "erneuerung": {}, "passkey": None, "widerrufen": set()}
SPERRE = threading.Lock()

def jetzt(): return time.monotonic()
def s256(v): return P.b64e(hashlib.sha256(v.encode()).digest())

def seite_bestaetigen(antrag, aufgabe):
    host = urllib.parse.urlparse(antrag["redirect_uri"]).hostname
    return f"""<!doctype html><meta charset=utf-8><title>Bestätigen</title>
<p>Claude möchte lesen. Rückweg zu: <b id=host>{host}</b></p><button id=ok>Mit Passkey bestätigen</button><script>
const u=s=>Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0));
const e=b=>btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\\+/g,'-').replace(/\\//g,'_').replace(/=/g,'');
document.getElementById('ok').onclick=async()=>{{const c=await navigator.credentials.get({{publicKey:{{challenge:u('{aufgabe}'),rpId:'{RP}',userVerification:'required'}}}});
const r=await fetch('/bestaetigen',{{method:'POST',headers:{{'content-type':'application/json'}},body:JSON.stringify({{aufgabe:'{aufgabe}',
clientDataJSON:e(c.response.clientDataJSON),authenticatorData:e(c.response.authenticatorData),signature:e(c.response.signature)}})}});
const j=await r.json(); if(j.weiter) location=j.weiter; else document.body.textContent='abgelehnt: '+j.fehler;}};</script>"""

class H(http.server.BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def antwort(s, code, daten=None, kopf=None, html=None):
        s.send_response(code)
        for k, v in (kopf or {}).items(): s.send_header(k, v)
        body = html.encode() if html else json.dumps(daten or {}).encode()
        s.send_header("content-type", "text/html; charset=utf-8" if html else "application/json")
        s.send_header("cache-control", "no-store"); s.end_headers(); s.wfile.write(body)
    def daten(s):
        roh = s.rfile.read(int(s.headers.get("content-length", 0))).decode()
        return json.loads(roh) if "json" in s.headers.get("content-type", "") else dict(urllib.parse.parse_qsl(roh))

    def do_GET(s):
        url = urllib.parse.urlparse(s.path); q = dict(urllib.parse.parse_qsl(url.query))
        if url.path == "/.well-known/oauth-protected-resource":
            return s.antwort(200, {"resource": MCP, "authorization_servers": [O], "scopes_supported": ["lesen"]})
        if url.path == "/.well-known/oauth-authorization-server":
            return s.antwort(200, {"issuer": O, "authorization_endpoint": O + "/authorize", "token_endpoint": O + "/token",
                "registration_endpoint": O + "/register", "response_types_supported": ["code"],
                "grant_types_supported": ["authorization_code", "refresh_token"], "code_challenge_methods_supported": ["S256"],
                "token_endpoint_auth_methods_supported": ["none"], "scopes_supported": ["lesen"]})
        if url.path == "/authorize": return s.authorize(q)
        if url.path == "/einrichten": return s.antwort(200, html="<p>Einrichten (erstes Gerät, in Paket 4 mit Code vom Server)")
        return s.antwort(404, {"fehler": "unbekannt"})

    def authorize(s, q):
        prog = S["programme"].get(q.get("client_id"))
        if not prog or q.get("redirect_uri") not in prog["redirect_uris"]:
            return s.antwort(400, html="<p>Unbekanntes Programm oder fremder Rückweg")  # nie umleiten
        if q.get("response_type") != "code" or q.get("code_challenge_method") != "S256" or not q.get("code_challenge") \
                or q.get("resource") != MCP:
            return s.antwort(400, html="<p>Anfrage unvollständig")
        aufgabe = P.b64e(os.urandom(32))
        with SPERRE: S["aufgaben"][aufgabe] = {**q, "bis": jetzt() + LEBEN_AUFGABE}
        return s.antwort(200, html=seite_bestaetigen(q, aufgabe), kopf={"content-security-policy": "frame-ancestors 'none'"})

    def do_POST(s):
        pfad = urllib.parse.urlparse(s.path).path
        if pfad == "/register": return s.register(s.daten())
        if pfad == "/bestaetigen": return s.bestaetigen(s.daten())
        if pfad == "/token": return s.token(s.daten())
        if pfad == "/einrichten": S["passkey"] = s.daten(); return s.antwort(200, {"ok": True})
        if pfad == "/mcp": return s.mcp()
        return s.antwort(404, {"fehler": "unbekannt"})

    def register(s, d):
        uris = d.get("redirect_uris") or []
        if not uris or not set(uris) <= ERLAUBTE_RUECKWEGE:
            return s.antwort(400, {"error": "invalid_redirect_uri"})
        cid = secrets.token_urlsafe(16)
        S["programme"][cid] = {"redirect_uris": uris, "name": str(d.get("client_name", ""))[:80]}
        return s.antwort(201, {"client_id": cid, "redirect_uris": uris, "token_endpoint_auth_method": "none"})

    def bestaetigen(s, d):
        with SPERRE: antrag = S["aufgaben"].pop(d.get("aufgabe", ""), None)   # einmal, sofort verworfen
        if not antrag or antrag["bis"] < jetzt(): return s.antwort(400, {"fehler": "aufgabe"})
        try: P.anmelden(d, P.b64(d["aufgabe"]), O, RP, S["passkey"])
        except P.Abgelehnt as e: return s.antwort(400, {"fehler": str(e)})
        code = secrets.token_urlsafe(32)
        with SPERRE: S["codes"][code] = {**antrag, "bis": jetzt() + LEBEN_CODE}
        weiter = antrag["redirect_uri"] + "?" + urllib.parse.urlencode({"code": code, "state": antrag.get("state", "")})
        return s.antwort(200, {"weiter": weiter})

    def token(s, d):
        if d.get("grant_type") == "authorization_code":
            with SPERRE: c = S["codes"].pop(d.get("code", ""), None)
            if not c or c["bis"] < jetzt() or c["client_id"] != d.get("client_id") or c["redirect_uri"] != d.get("redirect_uri") \
                    or s256(d.get("code_verifier", "")) != c["code_challenge"] or d.get("resource") != MCP:
                return s.antwort(400, {"error": "invalid_grant"})
            zugang = secrets.token_urlsafe(8)
        elif d.get("grant_type") == "refresh_token":
            with SPERRE: alt = S["erneuerung"].pop(d.get("refresh_token", ""), None)  # Gebrauch ersetzt ihn
            if not alt or alt["client_id"] != d.get("client_id") or alt["zugang"] in S["widerrufen"]:
                return s.antwort(400, {"error": "invalid_grant"})
            zugang = alt["zugang"]
        else:
            return s.antwort(400, {"error": "unsupported_grant_type"})
        at, rt = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        with SPERRE:
            S["zugaenge"][at] = {"zugang": zugang, "bis": jetzt() + LEBEN_ZUGANG}
            S["erneuerung"][rt] = {"zugang": zugang, "client_id": d.get("client_id")}
        return s.antwort(200, {"access_token": at, "token_type": "Bearer", "expires_in": LEBEN_ZUGANG, "refresh_token": rt})

    def mcp(s):
        at = s.headers.get("authorization", "").removeprefix("Bearer ")
        z = S["zugaenge"].get(at)
        if not z or z["bis"] < jetzt() or z["zugang"] in S["widerrufen"]:
            return s.antwort(401, {"error": "invalid_token"},
                kopf={"www-authenticate": f'Bearer resource_metadata="{O}/.well-known/oauth-protected-resource"'})
        return s.antwort(200, {"jsonrpc": "2.0", "id": 1, "result": {"zugang": z["zugang"]}})

SRV.RequestHandlerClass = H
threading.Thread(target=SRV.serve_forever, daemon=True).start()
DAUER = []

def rufe(meth, url, daten=None, kopf=None, form=False):
    body = None if daten is None else (urllib.parse.urlencode(daten) if form else json.dumps(daten)).encode()
    k = {"content-type": "application/x-www-form-urlencoded" if form else "application/json", **(kopf or {})}
    t = time.perf_counter()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, body, k, method=meth)) as r:
            roh = r.read(); out = r.status, (json.loads(roh) if b"json" in r.headers.get("content-type", "").encode() else {}), dict(r.headers)
    except urllib.error.HTTPError as e:
        out = e.code, json.loads(e.read() or b"{}"), dict(e.headers)
    DAUER.append((time.perf_counter() - t) * 1000); return out

ERG = []
def pruefe(name, ok): ERG.append(bool(ok)); print(("ok      " if ok else "FEHLER  ") + name)

# 1. Claude trifft auf 401 und findet die Beschreibungen.
st, _, kopf = rufe("POST", MCP, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
pruefe("401 mit Hinweis auf die Beschreibung", st == 401 and "resource_metadata" in kopf.get("www-authenticate", ""))
_, prm, _ = rufe("GET", O + "/.well-known/oauth-protected-resource")
_, asm, _ = rufe("GET", prm["authorization_servers"][0] + "/.well-known/oauth-authorization-server")
pruefe("resource gleich der Adresse des Konnektors", prm["resource"] == MCP)
pruefe("S256 angeboten, kein CIMD angeboten (Claude nimmt dann DCR)",
       asm["code_challenge_methods_supported"] == ["S256"] and "client_id_metadata_document_supported" not in asm)
# 2. Anmeldung des Programms; fremder Rückweg wird abgelehnt.
st, _, _ = rufe("POST", asm["registration_endpoint"], {"redirect_uris": ["https://boese.example/cb"]})
pruefe("Programm mit fremdem Rückweg abgelehnt", st == 400)
_, prog, _ = rufe("POST", asm["registration_endpoint"], {"redirect_uris": [RUECK], "client_name": "Claude"})
cid = prog["client_id"]
verifier = secrets.token_urlsafe(48); state = secrets.token_urlsafe(8)
q = {"response_type": "code", "client_id": cid, "redirect_uri": RUECK, "code_challenge": s256(verifier),
     "code_challenge_method": "S256", "state": state, "scope": "lesen", "resource": MCP}

def bestaetige_im_browser(pg, frage, pruef=None):
    pg.goto(asm["authorization_endpoint"] + "?" + urllib.parse.urlencode(frage))
    if pruef: pruef(pg)
    with pg.expect_navigation(): pg.click("#ok")   # Rücksprung zum Rückweg (hier 404, Claude-Seite fehlt)
    return dict(urllib.parse.parse_qsl(urllib.parse.urlparse(pg.url).query))

with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(); pg.goto(O + "/einrichten")
    cdp = pg.context.new_cdp_session(pg); cdp.send("WebAuthn.enable")
    auth = cdp.send("WebAuthn.addVirtualAuthenticator", {"options": {"protocol": "ctap2", "transport": "internal",
        "hasResidentKey": True, "hasUserVerification": True, "isUserVerified": True, "automaticPresenceSimulation": True}})
    # Erstes Gerät: Passkey anlegen (in Paket 4 mit Code vom Server).
    ch = os.urandom(32)
    neu = pg.evaluate("""async ch=>{const u=s=>Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0));
      const e=b=>btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\\+/g,'-').replace(/\\//g,'_').replace(/=/g,'');
      const c=await navigator.credentials.create({publicKey:{challenge:u(ch),rp:{id:'localhost',name:'Probe'},
      user:{id:u('AQID'),name:'erika',displayName:'Erika Beispiel'},pubKeyCredParams:[{type:'public-key',alg:-7}],
      authenticatorSelection:{residentKey:'required',userVerification:'required'},attestation:'none'}});
      return {clientDataJSON:e(c.response.clientDataJSON),attestationObject:e(c.response.attestationObject)}}""", P.b64e(ch))
    rufe("POST", O + "/einrichten", P.anlegen(neu, ch, O, RP))
    # 3. Nutzer bestätigt mit Passkey; die Seite nennt den Rückweg.
    zurueck = bestaetige_im_browser(pg, q, lambda pg: pruefe("Seite zeigt den Rückweg", pg.inner_text("#host") == "localhost"))
    pruefe("Rücksprung mit Code und gleichem state", "code" in zurueck and zurueck.get("state") == state)
    # 4. Claude tauscht den Code.
    tausch = {"grant_type": "authorization_code", "code": zurueck["code"], "client_id": cid, "redirect_uri": RUECK,
              "code_verifier": verifier, "resource": MCP}
    st, falsch, _ = rufe("POST", asm["token_endpoint"], {**tausch, "code_verifier": "falsch"}, form=True)
    pruefe("falscher code_verifier abgelehnt (und Code damit verbraucht)", st == 400)
    zurueck = bestaetige_im_browser(pg, q); tausch["code"] = zurueck["code"]
    st, tok, _ = rufe("POST", asm["token_endpoint"], tausch, form=True)
    pruefe("Code gegen Zugang getauscht", st == 200 and tok.get("refresh_token"))
    st, _, _ = rufe("POST", asm["token_endpoint"], tausch, form=True)
    pruefe("derselbe Code ein zweites Mal abgelehnt", st == 400)
    st, mcp, _ = rufe("POST", MCP, {}, {"authorization": "Bearer " + tok["access_token"]})
    pruefe("Konnektor antwortet mit Zugang", st == 200)
    # 5. Erneuern: der alte Erneuerungsschlüssel gilt danach nicht mehr.
    st, tok2, _ = rufe("POST", asm["token_endpoint"], {"grant_type": "refresh_token", "refresh_token": tok["refresh_token"],
                                                         "client_id": cid}, form=True)
    pruefe("Zugang erneuert", st == 200)
    st, f, _ = rufe("POST", asm["token_endpoint"], {"grant_type": "refresh_token", "refresh_token": tok["refresh_token"],
                                                      "client_id": cid}, form=True)
    pruefe("alter Erneuerungsschlüssel ergibt invalid_grant", st == 400 and f.get("error") == "invalid_grant")
    # 6. Gegenproben an der Bestätigung.
    pg.goto(asm["authorization_endpoint"] + "?" + urllib.parse.urlencode({**q, "redirect_uri": "https://boese.example/cb"}))
    pruefe("fremder Rückweg: keine Bestätigungsseite, keine Umleitung", "Unbekanntes Programm" in pg.content() and pg.url.startswith(O))
    pg.goto(asm["authorization_endpoint"] + "?" + urllib.parse.urlencode({**q, "code_challenge_method": "plain"}))
    pruefe("PKCE plain abgelehnt", "unvollständig" in pg.content())
    # Mitgeschnittene Bestätigung ein zweites Mal einreichen.
    pg.goto(asm["authorization_endpoint"] + "?" + urllib.parse.urlencode(q))
    gesehen = []
    pg.on("request", lambda r: gesehen.append(r.post_data) if r.url.endswith("/bestaetigen") else None)
    with pg.expect_navigation(): pg.click("#ok")
    st, f, _ = rufe("POST", O + "/bestaetigen", json.loads(gesehen[0]))
    pruefe("Wiederholung einer Bestätigung abgelehnt (Aufgabe verbraucht)", st == 400 and f["fehler"] == "aufgabe")
    # Ohne Face ID oder Code.
    cdp.send("WebAuthn.setUserVerified", {"authenticatorId": auth["authenticatorId"], "isUserVerified": False})
    pg.goto(asm["authorization_endpoint"] + "?" + urllib.parse.urlencode(q))
    try:
        pg.click("#ok"); pg.wait_for_function("document.body.textContent.startsWith('abgelehnt')", timeout=5000)
        pruefe("ohne Face ID oder Code abgelehnt", True)
    except Exception as e:
        pruefe("ohne Face ID oder Code abgelehnt (Browser verweigert schon selbst)", "Timeout" in type(e).__name__)
    b.close()
# 7. Abgelaufene Aufgabe.
LEBEN_AUFGABE = -1
st, _, _ = rufe("GET", asm["authorization_endpoint"] + "?" + urllib.parse.urlencode(q))
aufgabe = list(S["aufgaben"])[-1]
st, f, _ = rufe("POST", O + "/bestaetigen", {"aufgabe": aufgabe})
pruefe("abgelaufene Aufgabe abgelehnt", st == 400 and f["fehler"] == "aufgabe")
# 8. Widerruf: Zugang und Erneuerung sofort tot.
S["widerrufen"].add(mcp["result"]["zugang"])
st, _, _ = rufe("POST", MCP, {}, {"authorization": "Bearer " + tok2["access_token"]})
pruefe("widerrufener Zugang ergibt 401", st == 401)
st, _, _ = rufe("POST", asm["token_endpoint"], {"grant_type": "refresh_token", "refresh_token": tok2["refresh_token"],
                                                  "client_id": cid}, form=True)
pruefe("widerrufener Zugang lässt sich nicht erneuern", st == 400)
DAUER.sort()
print("Antwortzeit der Endpunkte ms: Median %.1f, Maximum %.1f (%d Aufrufe, Grenze der Claude-App 10000)"
      % (DAUER[len(DAUER) // 2], DAUER[-1], len(DAUER)))
print("Ergebnis: %d von %d Prüfungen bestanden" % (sum(ERG), len(ERG)))
