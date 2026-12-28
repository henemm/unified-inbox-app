// Fahrtenschreiber (#444, Vorbild: Kotoba `trace.js`, kotoba_line#299): Was die Seite auf diesem Gerät tut, schreibt sie mit und schickt
// es beim nächsten Kontakt an den Dienst (`POST /api/geraeteprotokoll`, dort 7 Tage). Hängt die Web-App, bleibt so eine Spur (#435).
//
// NUR TECHNIK, nie Inhalte (docs/sicherheit.md): Pfad ohne Suchteil und ohne Kennungen, Status, Dauer, Zeitlimit oder Netzfehler,
// Wechsel „ohne Netz“/„wieder da“, Version. Keine Namen, Nachrichten, Suchwörter, keine Texte von Fehlern. Der Dienst prüft das
// beim Annehmen noch einmal und lässt nur Zugelassenes durch.
//
// localStorage statt IndexedDB, wie in Kotoba: Der Vorrat liegt in IndexedDB; hinge die, hinge ein Schreiber dort mit und
// zeichnete nichts auf. localStorage ist synchron und kann nicht hängen; es ist klein, darum die Grenzen unten.

const LOG = 'fahrt.log';
const GESENDET = 'fahrt.gesendet';
const GERAET = 'fahrt.geraet';
export const BEHALTEN = 7 * 24 * 60 * 60 * 1000; // eine Woche, wie auf dem Dienst
export const HOECHSTENS = 3000; // Zeilen, etwa 100 Byte je Zeile
export const JE_SENDUNG = 500; // wie die Annahme des Dienstes
export const HAENGT_NACH = 5000; // so lange darf eine Anfrage offen sein, bevor sie als hängend gilt
const MARKEN = [HAENGT_NACH, 30000]; // sie wird bei 5 s und, wenn sie noch offen ist, bei 30 s aufgeschrieben
const ABSTAND_SENDEN = 1500; // nach einer Antwort des Dienstes: so lange sammeln, dann hochladen

// ---- rein: Pfad und Liste ---------------------------------------------------------------------------------------

// `/api/unterhaltungen/42/verlauf?q=x` → `/api/unterhaltungen/:id/verlauf`. Ein Pfadteil bleibt nur ein reines Wort (kleine Buchstaben,
// `_`, `-`); alles mit Ziffern oder Großbuchstaben ist eine Kennung oder ein Name. Dieselbe Regel hat der Dienst.
export function pfadOhneInhalt(pfad) {
  let teile;
  try { teile = new URL(pfad, location.origin).pathname.split('/'); } catch { return '?'; }
  if (teile.length > 12) return '?';
  return teile.map((t, i) => (i === 0 || t === '' || /^[a-z][a-z_-]{0,40}$/.test(t) ? t : ':id')).join('/') || '/';
}

// Ohne Zeilen, die älter als eine Woche sind oder über der Grenze liegen (die neuesten bleiben).
export function gekuerzt(zeilen, jetzt, { behalten = BEHALTEN, hoechstens = HOECHSTENS } = {}) {
  const frisch = (zeilen || []).filter((z) => jetzt - z.t < behalten);
  return frisch.length > hoechstens ? frisch.slice(frisch.length - hoechstens) : frisch;
}

// Die noch nicht gesendeten Zeilen, älteste zuerst, höchstens `menge`.
export function ungesendet(zeilen, gesendetBis, menge = JE_SENDUNG) {
  return (zeilen || []).filter((z) => z.s > (gesendetBis || 0)).slice(0, menge);
}

// ---- die Kopie auf dem Gerät ------------------------------------------------------------------------------------

const speicher = () => { try { return typeof localStorage === 'undefined' ? undefined : localStorage; } catch { return undefined; } };

// Was localStorage nicht annimmt (voll, verweigert), bleibt für diesen Lauf hier: Sonst läse `ungesendet` die Marke immer als 0 und
// schickte dasselbe Paket wieder, und das Gerät bekäme bei jedem Aufruf eine neue Kennung.
const merker = new Map();

function lesen(schluessel, ersatz) {
  if (merker.has(schluessel)) return merker.get(schluessel);
  try {
    const roh = speicher()?.getItem(schluessel);
    return roh == null ? ersatz : JSON.parse(roh);
  } catch { return ersatz; }
}

function schreiben(schluessel, wert) {
  merker.set(schluessel, wert);
  try { speicher()?.setItem(schluessel, JSON.stringify(wert)); } catch { /* voll oder verweigert: bleibt im Merker */ }
}

let zeilen;
let nummer = 0;
let unrein;

function laden() {
  if (zeilen) return;
  zeilen = gekuerzt(lesen(LOG, []), Date.now());
  // Nie unter dem, was schon gesendet ist: sonst bekämen neue Zeilen Nummern, die der Dienst für bekannt hält.
  nummer = Math.max(zeilen.length ? zeilen[zeilen.length - 1].s : 0, lesen(GESENDET, 0));
}

function sichern() {
  unrein = undefined;
  if (zeilen) schreiben(LOG, zeilen);
}

function geraet() {
  let id = lesen(GERAET, undefined);
  if (!id) {
    id = crypto.randomUUID?.() || `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
    schreiben(GERAET, id);
  }
  return id;
}

// Eine Zeile schreiben. Wirft nie und wartet nie: Der Schreiber darf nichts bremsen oder kaputtmachen, was er aufzeichnet.
export function notiere(art, daten) {
  try {
    laden();
    // Zeitbasiert und steigend: Zwei Tabs desselben Browsers vergeben so (fast) nie dieselbe Nummer, die der Dienst für bekannt hielte.
    nummer = Math.max(nummer + 1, Date.now());
    const zeile = { s: nummer, t: Date.now(), k: art };
    if (daten && Object.keys(daten).length) zeile.d = daten;
    zeilen.push(zeile);
    if (zeilen.length > HOECHSTENS + 100) zeilen = gekuerzt(zeilen, Date.now());
    unrein ??= setTimeout(sichern, 1000);  // gesammelt statt bei jeder Zeile; beim Verbergen der Seite sofort
  } catch { /* nie */ }
}

export const zeilenJetzt = () => { laden(); return zeilen.slice(); };

// ---- Fehler ohne Text -------------------------------------------------------------------------------------------

const FEHLERARTEN = ['Error', 'TypeError', 'RangeError', 'ReferenceError', 'SyntaxError', 'EvalError', 'URIError', 'DOMException', 'AggregateError'];

// Die erste Stelle `datei:zeile` aus dem Aufrufverlauf eines Fehlers, ohne Pfad und ohne Text (nur sie, nie `message`).
export function stelleAus(fehler) {
  const treffer = typeof fehler?.stack === 'string' && /([A-Za-z0-9._-]{1,60}):(\d{1,6}):\d+\)?\s*$/m.exec(fehler.stack);
  return treffer ? `${treffer[1]}:${treffer[2]}` : undefined;
}

export function fehlerDaten(fehler, stelle) {
  const daten = {};
  if (stelle && /^[A-Za-z0-9._-]{1,60}:[0-9]{1,6}$/.test(stelle)) daten.at = stelle;
  if (FEHLERARTEN.includes(fehler?.name)) daten.n = fehler.name;
  return daten;
}

// ---- Anfragen ----------------------------------------------------------------------------------------------------

const offen = new Map();
let offenNr = 0;

// Wie `fetch`, schreibt aber Pfad, Dauer und Ausgang mit. Fehler und Antwort kommen unverändert zurück.
export async function messen(pfad, init) {
  const nr = ++offenNr;
  const p = pfadOhneInhalt(pfad);
  const m = init?.method === 'POST' ? 'POST' : 'GET';
  const begonnen = Date.now();
  offen.set(nr, { p, m, begonnen, marke: 0 });
  try {
    const antwort = await fetch(pfad, init);
    notiere('req', { p, m, ms: Date.now() - begonnen, r: antwort.status });
    // Der Dienst hat geantwortet (502 bis 504 kommen vom Webserver): jetzt kommt auch ein Hochladen durch.
    if ((antwort.status < 502 || antwort.status > 504) && antwort.status !== 401) senden();
    return antwort;
  } catch (f) {
    notiere('req', { p, m, ms: Date.now() - begonnen, r: f?.name === 'TimeoutError' ? 'zeit' : f?.name === 'AbortError' ? 'abbruch' : 'netz' });
    throw f;
  } finally {
    offen.delete(nr);
  }
}

// ---- Hochladen --------------------------------------------------------------------------------------------------

let sendeUhr;
let sendet = false;

// Nach dem nächsten Kontakt, gesammelt. Ohne Anmeldung (401) oder Netz bleibt alles liegen und geht beim nächsten Mal.
export function senden() {
  if (sendeUhr || sendet) return;
  sendeUhr = setTimeout(async () => {
    sendeUhr = undefined;
    sendet = true;
    try {
      laden();
      for (let runde = 0; runde < 10; runde++) {
        const paket = ungesendet(zeilen, lesen(GESENDET, 0));
        if (!paket.length) break;
        // Das Hochladen selbst läuft über `fetch` und taucht nicht im Protokoll auf (sonst schriebe jede Sendung die nächste).
        const antwort = await fetch('/api/geraeteprotokoll', {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: AbortSignal.timeout(10000),
          body: JSON.stringify({ geraet: geraet(), zeilen: paket }),
        });
        // Eine Sendung, die der Dienst ablehnt (400, 413), würde immer wieder abgelehnt und alles dahinter aufhalten: übergehen.
        if (!antwort.ok && antwort.status !== 400 && antwort.status !== 413) break;
        schreiben(GESENDET, paket[paket.length - 1].s);
      }
    } catch { /* kein Netz oder abgebrochen: beim nächsten Mal */ } finally { sendet = false; }
  }, ABSTAND_SENDEN);
}

// ---- Wächter und Ereignisse -------------------------------------------------------------------------------------

// Starten: der Start selbst, Rückkehr zur Seite, Netzereignisse, Fehler und der Wächter für hängende Anfragen.
export function starten({ version }) {
  if (typeof window === 'undefined') return;
  notiere('start', {
    v: version, online: navigator.onLine,
    standalone: Boolean(matchMedia?.('(display-mode: standalone)').matches || navigator.standalone === true),
    sw: Boolean(navigator.serviceWorker?.controller),
  });
  addEventListener('online', () => notiere('online'));
  addEventListener('offline', () => notiere('offline'));
  addEventListener('pageshow', (e) => { if (e.persisted) notiere('pageshow'); });
  document.addEventListener('visibilitychange', () => {
    const sichtbar = document.visibilityState === 'visible';
    notiere(sichtbar ? 'shown' : 'hidden', { online: navigator.onLine });
    if (sichtbar) senden(); else sichern();
  });
  addEventListener('pagehide', sichern);
  // JavaScript-Fehler (#482): nur die Stelle (Datei und Zeile) und die Art (eingebauter Name), nie der Text: Er könnte Inhalte enthalten.
  addEventListener('error', (e) => {
    if (!e.filename && !e.error) return; // ein Betriebsmittel, das nicht lud: dafür gibt es Anfragen und den Startfänger
    notiere('fehler', fehlerDaten(e.error, `${String(e.filename || '').split('/').pop().slice(0, 60)}:${e.lineno || 0}`));
  });
  addEventListener('unhandledrejection', (e) => notiere('zusage', fehlerDaten(e.reason, stelleAus(e.reason))));
  // Jede Sekunde: Welche Anfragen sind länger als 5 s offen? Einmal bei 5 s, noch einmal bei 30 s.
  setInterval(() => {
    const jetzt = Date.now();
    for (const a of offen.values()) {
      if (a.marke < MARKEN.length && jetzt - a.begonnen >= MARKEN[a.marke]) {
        notiere('haengt', { p: a.p, m: a.m, ms: jetzt - a.begonnen, online: navigator.onLine });
        a.marke += 1;
      }
    }
  }, 1000);
  senden();
}
