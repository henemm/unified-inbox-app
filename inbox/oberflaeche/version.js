// Version der Web-App (#55): registriert den Service Worker, prüft auf Neueres und zeigt den Abschnitt „Version“.
// Neues meldet die App nur, wenn es wirklich da ist (nie bei der Erstinstallation, nie bei gleicher Version) und
// übernimmt es nur nach einem Tipp; danach lädt die Seite genau einmal neu. Sichtbare Texte kommen aus dem Katalog.

import { leisteSetzen } from '/hinweise.js';

const ABSTAND = 6 * 60 * 60 * 1000; // höchstens alle 6 Stunden von selbst
const ANTWORTZEIT = 2000;
let t = () => '';
let registrierung = null;
let zuletzt = 0;
let neu = false;
let gewuenscht = false; // „Aktualisieren“ getippt
let neugeladen = false; // Merker: genau ein Neuladen
let anzeigen = null; // zeichnet den Abschnitt in den Einstellungen neu

const sw = () => navigator.serviceWorker || null;
// Trusted Types (#110): Die Richtlinie der Seite verlangt Skript-Adressen als TrustedScriptURL. Die einzige erlaubte
// ist die des Workers; ohne Trusted Types im Browser bleibt es die einfache Adresse.
const WORKER = '/sw.js';
const richtlinie = globalThis.trustedTypes?.createPolicy('worker', {
  createScriptURL: (u) => { if (u === WORKER) return u; throw new TypeError(u); },
}) || null;
const adresse = (u) => (richtlinie ? richtlinie.createScriptURL(u) : u);
const seitenVersion = () => document.querySelector('meta[name="huellenversion"]')?.getAttribute('content') || '';

function el(name, eigenschaften = {}, ...kinder) {
  const e = document.createElement(name);
  for (const [k, v] of Object.entries(eigenschaften)) {
    if (k === 'text') e.textContent = v;
    else e.setAttribute(k, v);
  }
  e.append(...kinder);
  return e;
}

// Version eines Workers, erfragt über einen eigenen Kanal; ohne Antwort leer.
function versionVon(worker) {
  return new Promise((fertig) => {
    const kanal = new MessageChannel();
    const uhr = setTimeout(() => fertig(''), ANTWORTZEIT);
    kanal.port1.onmessage = (e) => { clearTimeout(uhr); fertig((e.data && e.data.version) || ''); };
    worker.postMessage({ art: 'version' }, [kanal.port2]);
  });
}

// Wartet, bis ein Worker den Zustand `bis` (oder einen späteren) erreicht hat.
function zustand(worker, bis) {
  const folge = ['installing', 'installed', 'activating', 'activated', 'redundant'];
  if (!worker || folge.indexOf(worker.state) >= folge.indexOf(bis)) return Promise.resolve();
  return new Promise((fertig) => {
    const pruefen = () => {
      if (folge.indexOf(worker.state) < folge.indexOf(bis)) return;
      worker.removeEventListener('statechange', pruefen);
      fertig();
    };
    worker.addEventListener('statechange', pruefen);
  });
}

// Ist Neueres da? Mit steuerndem Worker: nur ein wartender Worker mit anderer Version. Ohne steuernden Worker
// (erster Besuch, die Seite kam vom Netz): Maßstab ist die Version, mit der die Seite geladen wurde.
async function ermitteln() {
  const reg = registrierung;
  if (!reg) return false;
  await zustand(reg.installing, 'installed');
  const steuernd = sw().controller;
  if (steuernd) {
    if (!reg.waiting) return false;
    const [alt, wartend] = await Promise.all([versionVon(steuernd), versionVon(reg.waiting)]);
    return Boolean(alt && wartend && alt !== wartend);
  }
  const neuester = reg.waiting || reg.active;
  if (!neuester) return false;
  const v = await versionVon(neuester);
  return Boolean(v && seitenVersion() && v !== seitenVersion());
}

function melden(ist) {
  neu = ist;
  if (neu) leisteSetzen('version', { text: t('web.hinweis.neue_version'), aktion: { text: t('web.hinweis.aktualisieren'), tun: aktualisieren } });
  if (anzeigen) anzeigen();
  return neu ? 'neu' : 'aktuell';
}

// „Auf Neueres prüfen“: sofort; liefert 'aktuell' oder 'neu'.
export async function pruefen() {
  if (!registrierung) return 'aktuell';
  zuletzt = Date.now();
  try {
    await registrierung.update();
  } catch { /* ohne Netz bleibt es beim bisherigen Stand */ }
  return melden(await ermitteln());
}

async function aktualisieren() {
  if (gewuenscht) return;
  gewuenscht = true;
  const wartend = registrierung && registrierung.waiting;
  if (wartend) wartend.postMessage({ art: 'uebernehmen' });
  if (wartend && sw().controller) return; // neu geladen wird beim Wechsel des steuernden Workers
  await zustand(wartend, 'activated');
  neuladen();
}

function neuladen() {
  if (neugeladen) return;
  neugeladen = true;
  location.reload();
}

export async function starten(texte) {
  t = texte;
  if (!sw()) return;
  const hatteSteuernden = Boolean(sw().controller);
  // Kein Neuladen bei der Erstinstallation: Ohne vorherigen steuernden Worker zählt nur ein getipptes „Aktualisieren“.
  sw().addEventListener('controllerchange', () => { if (hatteSteuernden || gewuenscht) neuladen(); });
  try {
    registrierung = await sw().register(adresse(WORKER), { scope: '/', updateViaCache: 'none' });
  } catch {
    return; // etwa im privaten Fenster: dann ohne Worker
  }
  if (anzeigen) anzeigen();
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible' && navigator.onLine && Date.now() - zuletzt >= ABSTAND) pruefen();
  });
  if (navigator.onLine && !registrierung.installing && !registrierung.waiting) pruefen();
  else melden(await ermitteln());
}

// Abschnitt „Version“ der Einstellungen: Überschrift und Karte. Ohne Worker nur die Version, ohne Prüfknopf.
export function abschnitt(karte, fmt, texte) {
  t = texte;
  const satz = el('p', { class: 'version-satz', 'aria-live': 'polite' });
  const knoepfe = el('div', { class: 'knoepfe' });
  const inhalt = karte(satz, knoepfe);
  const knopf = (text, klasse, tun) => {
    const b = el('button', { type: 'button', class: klasse, text });
    b.addEventListener('click', tun);
    return b;
  };

  async function zeichnen() {
    if (!sw() || !registrierung) {
      satz.textContent = fmt(t('web.version.nur'), { v: seitenVersion() });
      knoepfe.replaceChildren();
      return;
    }
    if (neu) {
      satz.textContent = t('web.hinweis.neue_version');
      knoepfe.replaceChildren(knopf(t('web.hinweis.aktualisieren'), 'knopf haupt', aktualisieren));
      return;
    }
    const steuernd = sw().controller;
    const v = (steuernd && await versionVon(steuernd)) || seitenVersion();
    if (neu) return; // während der Abfrage kam Neues
    satz.textContent = fmt(t('web.version.stand'), { v });
    const b = knopf(t('web.version.pruefen'), 'knopf', async () => {
      b.disabled = true;
      await pruefen();
      b.disabled = false;
    });
    knoepfe.replaceChildren(b);
  }

  anzeigen = zeichnen;
  zeichnen();
  return [el('h2', { text: t('web.version.titel') }), inhalt];
}
