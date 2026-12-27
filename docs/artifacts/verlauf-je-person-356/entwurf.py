"""Bilder für den Entwurf #356 „Ein Verlauf je Person“: Heute und zwei Varianten, in der echten Web-App mit dem erfundenen
Beispielmonat (tests/beispiel.py). Die Varianten entstehen, indem dieses Skript die Seite nach dem Laden umbaut (nur für
das Bild, die App bleibt unverändert). Handy und breit, hell, danach entwurf.html als Gesamtbild.

Aufruf: .venv/bin/python docs/artifacts/verlauf-je-person-356/entwurf.py (braucht Playwright mit Chromium).
"""
import asyncio
import socket
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parents[2]))
sys.path.insert(0, str(HIER.parents[2] / "tests"))

from datetime import datetime  # noqa: E402

from aiohttp import web  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402

import beispiel  # noqa: E402
from inbox.dienst import ANMELDUNG, app_bauen  # noqa: E402
from inbox.einstellungen import Einstellungen  # noqa: E402
from inbox.speicher import Speicher  # noqa: E402
from passkey import Passkey  # noqa: E402

GROESSEN = {"handy": {"width": 390, "height": 844}, "breit": {"width": 1280, "height": 860}}
ZONE = ZoneInfo("Europe/Berlin")
MONATE = ["Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sept.", "Okt.", "Nov.", "Dez."]
KANAL = {"mail": ("@", "E-Mail"), "whatsapp": ("W", "WhatsApp"), "linkedin": ("in", "LinkedIn")}

# Zusatz-Gestaltung für die Varianten: das kleine Kanal-Symbol (wie die Kachel im Eingang, nur kleiner) und die Fadenzeile.
STIL = """
.kz{display:inline-flex;align-items:center;justify-content:center;min-width:20px;height:18px;padding:0 4px;margin-right:6px;
 font-size:11px;font-weight:700;color:var(--ac);background:var(--tint);border-radius:6px;vertical-align:1px}
.nachricht.eigen .kz{background:var(--sf)}
.faden{align-self:stretch;margin:10px 0 0;font-size:13px;color:var(--mu)}
.faden b{color:var(--ink);font-weight:600}
.wechsel{align-self:stretch;display:flex;align-items:center;gap:8px;margin:12px 0 2px;font-size:13px;color:var(--mu)}
.wechsel::before,.wechsel::after{content:"";flex:1;border-top:1px solid var(--li)}
.wechsel .kz{margin-right:0}
"""


OHNE_LEISTE = "nav, header { display: none !important; }"  # die schwebende Leiste stünde im Ganzseitenbild mittendrin


def zeit(iso: str) -> str:
    d = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(ZONE)
    return f"{d.day}. {MONATE[d.month - 1]}, {d:%H:%M}"


def verlauf(speicher: Speicher, jonas: int) -> list[dict]:
    """Alle Nachrichten der direkten Unterhaltungen mit Jonas, über alle Kanäle, zeitlich geordnet."""
    nachrichten = []
    for u in speicher.unterhaltungen(person=jonas, anzahl=50)["unterhaltungen"]:
        voll = speicher.unterhaltung(u["id"])
        andere = [b["person"]["name"] for b in voll["beteiligte"] if not b["eigen"] and b.get("person") and b["person"]["id"] != jonas]
        for n in speicher.nachrichten(u["id"])["nachrichten"]:
            text = " ".join(n["text"].split())  # fürs Bild in einer Zeile, gekürzt
            text = text if len(text) <= 150 else text[:145].rsplit(" ", 1)[0] + " …"
            nachrichten.append({"id": n["id"], "iso": n["zeit"], "zeit": zeit(n["zeit"]), "eigen": n["richtung"] == "ausgehend",
                                "text": text, "unterhaltung": u["id"], "kanal": u["konto"]["kanal"],
                                "betreff": voll["titel"] if u["konto"]["kanal"] == "mail" else "", "mit": andere})
    return sorted(nachrichten, key=lambda n: n["iso"])


def heute_bewertung(speicher: Speicher, wa: int) -> None:
    """Erfundene Bewertung, so wie Claude sie heute schreibt: Sie kennt nur den WhatsApp-Chat."""
    belege = [n["id"] for n in speicher.nachrichten(wa)["nachrichten"]][-2:]
    speicher.bewertung_setzen(wa, {
        "kurzfassung": "Jonas fragt nach dem Protokoll; du hast es für morgen früh per Mail zugesagt.",
        "einschaetzung": "wartet_auf_dich", "wichtig": False,
        "grund": "Deine letzte Nachricht sagt das Protokoll zu. Ob es schon per Mail kam, zeigt dieser Chat nicht.",
        "kernpunkte": [{"art": "zusage", "text": "Protokoll morgen früh per Mail"}],
        "antwort": {"beantwortet": "ja", "reaktion": "zusage", "am_zug": "du", "naechster_schritt": "Protokoll per Mail schicken."},
    }, belege)


# Baut die Seite zum Entwurf um: eine Zeile je Person im Eingang, ein Verlauf über alle Kanäle in der Unterhaltung.
UMBAU = """([variante, nachrichten, stil]) => {
  const s = document.createElement('style'); s.textContent = stil; document.head.append(s);
  const kz = (k) => { const x = document.createElement('span'); x.className = 'kz'; x.setAttribute('aria-hidden', 'true');
    x.textContent = ({mail: '@', whatsapp: 'W', linkedin: 'in'})[k]; return x; };
  const wort = (k) => ({mail: 'E-Mail', whatsapp: 'WhatsApp', linkedin: 'LinkedIn'})[k];
  // Eingang: die Zeile des WhatsApp-Chats geht in der Zeile „Jonas Albrecht“ auf.
  document.querySelector('li[data-unterhaltung="20"]')?.remove();
  const li = document.querySelector('li[data-unterhaltung="22"]');
  if (li) {
    li.classList.add('mit-kurz');
    li.querySelector('a.zeile').setAttribute('aria-current', 'true');
    li.querySelector('.kurz').innerHTML = '<span class="claude" aria-hidden="true">✦ </span>Protokoll wie per WhatsApp zugesagt per Mail geschickt; Jonas meldet sich bis Freitag.';
    li.querySelector('.kurz-fuss').innerHTML = '<span class="marke ok">Zusage · erledigt</span><span class="marke frist">bis Fr., 20.11.</span>'
      + '<span class="herkunft">Einschätzung von Claude</span><button type="button" class="link stimmt-nicht">Stimmt nicht</button>';
  }
  const u = document.querySelector('.unterhaltung');
  if (!u) return;
  u.querySelector('.kopf-unterhaltung .meta').textContent = 'LinkedIn, E-Mail, WhatsApp · persönlich';
  const b = u.querySelector('.bewertung');
  b.dataset.art = 'zur_kenntnis';
  b.querySelector('.kopf b').textContent = 'Claude: Antwort auf deine Nachricht vom 13.11.';
  b.querySelector('dl').innerHTML = '<dt>Beantwortet?</dt><dd>Ja.</dd><dt>Am Zug</dt><dd>Die andere Seite.</dd>'
    + '<dt>Nächster Schritt</dt><dd>Abwarten: Jonas gibt bis Freitag zu Punkt 4 Bescheid.</dd>';
  b.querySelector('.warum').innerHTML = '<b>Warum: </b>Per WhatsApp hast du das Protokoll zugesagt; am 13. Nov. ging es per Mail an Jonas. Jetzt ist er dran.';
  const belege = b.querySelector('.belege');
  belege.querySelectorAll('.beleg').forEach((x) => x.remove());
  for (const [k, t] of [['whatsapp', 'deine Nachricht, 12. Nov., 17:20'], ['mail', 'deine Mail, 13. Nov., 08:40']]) {
    const knopf = document.createElement('button'); knopf.type = 'button'; knopf.className = 'beleg';
    if (variante === 'a') knopf.append(kz(k));
    knopf.append(t); belege.append(knopf);
  }
  u.querySelector('.offen-knopf').remove();
  const liste = u.querySelector('.nachrichten');
  liste.replaceChildren();
  let vorher = null;
  for (const n of nachrichten) {
    if (n.unterhaltung !== vorher) {
      if (variante === 'b') {
        const w = document.createElement('p'); w.className = 'wechsel';
        const t = document.createElement('span'); t.append(kz(n.kanal), ' ', n.betreff ? wort(n.kanal) + ' · ' + n.betreff : wort(n.kanal));
        if (n.mit.length) t.append(' · mit ' + n.mit.join(', '));
        w.append(t); liste.append(w);
      } else if (n.betreff) {
        const f = document.createElement('p'); f.className = 'faden';
        f.innerHTML = 'Betreff: <b></b>'; f.querySelector('b').textContent = n.betreff;
        if (n.mit.length) f.append(' · mit ' + n.mit.join(', '));
        liste.append(f);
      }
      vorher = n.unterhaltung;
    }
    const a = document.createElement('article'); a.className = 'nachricht' + (n.eigen ? ' eigen' : '');
    if (!n.eigen) a.innerHTML = '<p class="absender"><a class="person-link" href="#"><b>Jonas Albrecht</b></a></p>';
    const p = document.createElement('p'); p.className = 'text'; p.textContent = n.text; a.append(p);
    const z = document.createElement('time'); if (variante === 'a') z.append(kz(n.kanal)); z.append(n.zeit); a.append(z);
    liste.append(a);
  }
}"""


async def bild(seite, auswahl: str, pfad: Path, rand: int = 12) -> None:
    """Ausschnitt um die gewählten Elemente (erstes bis letztes) als Bild."""
    kaesten = [k for k in [await e.bounding_box() for e in await seite.query_selector_all(auswahl)] if k]
    oben, unten = min(k["y"] for k in kaesten) - rand, max(k["y"] + k["height"] for k in kaesten) + rand
    links, rechts = min(k["x"] for k in kaesten) - rand, max(k["x"] + k["width"] for k in kaesten) + rand
    await seite.screenshot(path=str(pfad), full_page=True, clip={"x": max(0, links), "y": max(0, oben),
                                                                   "width": rechts - max(0, links), "height": unten - max(0, oben)})


async def main():
    speicher = Speicher(":memory:")
    beispiel.anlegen(speicher)
    jonas = next(p for p in speicher.personen_liste() if p["name"] == "Jonas Albrecht")["id"]
    nachrichten = verlauf(speicher, jonas)
    wa = next(n["unterhaltung"] for n in nachrichten if n["kanal"] == "whatsapp")
    heute_bewertung(speicher, wa)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    adresse = f"http://localhost:{port}"
    app = app_bauen(Einstellungen(daten=":memory:", schluessel="x" * 40, adresse=adresse), speicher)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    anmeldung = app[ANMELDUNG]
    # Zeilen im Eingang rund um Jonas: von der Mail „Protokoll“ bis zur Zeile nach dem WhatsApp-Chat.
    zeilen = "li[data-unterhaltung='22'], li[data-unterhaltung='20'], li[data-unterhaltung='22'] + li, li[data-unterhaltung='20'] + li"
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        aufgabe = anmeldung.aufgabe_anlegen(anmeldung.code_ausstellen()["code"], "Entwurf")["aufgabe"]
        sitzung = anmeldung.anlegen(Passkey().anlegen(aufgabe, herkunft=adresse, rp_id=anmeldung.rp_id))
        for groesse, viewport in GROESSEN.items():
            k = await b.new_context(viewport=viewport, color_scheme="light", locale="de-DE", service_workers="block", device_scale_factor=2,
                                    bypass_csp=True)  # nur fürs Umbauen im Bild
            await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True,
                                  "httpOnly": True, "sameSite": "Strict"}])
            s = await k.new_page()
            for variante in ("heute", "a", "b"):
                if groesse == "breit":
                    await s.goto(adresse + f"/#/unterhaltung/{wa}")
                else:
                    await s.goto(adresse + "/#/eingang")
                await s.reload()
                await s.wait_for_timeout(1200)
                await s.add_style_tag(content=OHNE_LEISTE)
                if variante != "heute":
                    await s.evaluate(UMBAU, [variante, nachrichten, STIL])
                if variante in ("heute", "a"):  # die Zeile im Eingang ist in A und B gleich
                    await bild(s, zeilen if variante == "heute" else "li[data-unterhaltung='22'], li[data-unterhaltung='22'] + li",
                               HIER / f"{variante}-eingang-{groesse}.png")
                if groesse == "handy":
                    await s.goto(adresse + f"/#/unterhaltung/{wa}")
                    await s.wait_for_timeout(1200)
                    await s.add_style_tag(content=OHNE_LEISTE)
                    if variante != "heute":
                        await s.evaluate(UMBAU, [variante, nachrichten, STIL])
                await bild(s, ".unterhaltung > .kopf-unterhaltung, .unterhaltung .nachrichten, .unterhaltung .einordnungen",
                           HIER / f"{variante}-verlauf-{groesse}.png")
            await k.close()
        await b.close()
    await runner.cleanup()


asyncio.run(main())
