import http.server, threading, os, time, statistics, copy
from playwright.sync_api import sync_playwright
import passkey_pruefung as P
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s): s.send_response(200); s.send_header("content-type","text/html"); s.end_headers(); s.wfile.write(b"<p>probe")
    def log_message(s,*a): pass
srv=http.server.ThreadingHTTPServer(("127.0.0.1",0),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
O=f"http://localhost:{srv.server_port}"; RP="localhost"
JS="""const u=s=>Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0));const e=b=>btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\\+/g,'-').replace(/\\//g,'_').replace(/=/g,'');"""
NEU="async ch=>{"+JS+"""const c=await navigator.credentials.create({publicKey:{challenge:u(ch),rp:{id:'localhost',name:'Probe'},user:{id:u('AQID'),name:'probe',displayName:'Probe'},pubKeyCredParams:[{type:'public-key',alg:-7}],authenticatorSelection:{residentKey:'required',userVerification:'required'},attestation:'none'}});return {clientDataJSON:e(c.response.clientDataJSON),attestationObject:e(c.response.attestationObject)}}"""
AN="async ch=>{"+JS+"""const c=await navigator.credentials.get({publicKey:{challenge:u(ch),rpId:'localhost',userVerification:'required'}});return {clientDataJSON:e(c.response.clientDataJSON),authenticatorData:e(c.response.authenticatorData),signature:e(c.response.signature)}}"""
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(); pg.goto(O)
    c=pg.context.new_cdp_session(pg); c.send("WebAuthn.enable")
    c.send("WebAuthn.addVirtualAuthenticator",{"options":{"protocol":"ctap2","transport":"internal","hasResidentKey":True,"hasUserVerification":True,"isUserVerified":True,"automaticPresenceSimulation":True}})
    ch=os.urandom(32); a=pg.evaluate(NEU,P.b64e(ch)); k=P.anlegen(a,ch,O,RP); print("angelegt: ja")
    ch2=os.urandom(32); s=pg.evaluate(AN,P.b64e(ch2)); print("angemeldet: ja, Zähler",k["zaehler"],"->",P.anmelden(s,ch2,O,RP,k))
    b.close()
t=[]
for _ in range(500):
    x=time.perf_counter(); P.anmelden(s,ch2,O,RP,k); t.append((time.perf_counter()-x)*1000)
print("Prüfung ms: Median %.3f, Maximum %.3f"%(statistics.median(t),max(t)))
def soll_scheitern(name,f):
    try: f(); print("FEHLER angenommen:",name)
    except P.Abgelehnt as e: print("abgelehnt:",name,"->",e)
sig=bytearray(P.b64(s["signature"])); sig[-1]^=1
ad=bytearray(P.b64(s["authenticatorData"])); ad[32]&=~4
soll_scheitern("fremde Aufgabe",lambda:P.anmelden(s,os.urandom(32),O,RP,k))
soll_scheitern("fremde Herkunft",lambda:P.anmelden(s,ch2,"https://falsch.example",RP,k))
soll_scheitern("fremde Adresse (rp)",lambda:P.anmelden(s,ch2,O,"falsch.example",k))
soll_scheitern("veränderte Unterschrift",lambda:P.anmelden({**s,"signature":P.b64e(bytes(sig))},ch2,O,RP,k))
soll_scheitern("ohne Face ID/Code",lambda:P.anmelden({**s,"authenticatorData":P.b64e(bytes(ad))},ch2,O,RP,k))
soll_scheitern("Wiederholung",lambda:P.anmelden(s,ch2,O,RP,{**k,"zaehler":99}))
soll_scheitern("Anlegen als Anmelden",lambda:P.anmelden({**s,"clientDataJSON":a["clientDataJSON"]},ch,O,RP,k))
