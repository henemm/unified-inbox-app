// Hilfe zum Installieren (#481, PWA-24): ein einmaliger Hinweis für iPhone und Android, danach die Anleitung unter Einstellungen.
// Vorbild Paula `tippFaellig` (Reihenfolge, nie zugleich mit dem Versionshinweis, nie über Eingaben) und Kotoba `install.js`
// (Schritte als reine Funktion, `beforeinstallprompt` früh gefangen). Der Hinweis ist eine Karte unten (BED-01); die Anleitung
// ist ein Abschnitt der Einstellungen (BED-09). Sichtbare Texte kommen aus dem Katalog, gesetzt wird nur mit textContent.

import { zeichen } from '/hinweise.js';

const MERKER = 'inbox.installhinweis'; // gilt fürs Gerät: der Hinweis kommt von selbst nur ein einziges Mal
const ANLAUF = 5000; // erst nach dem Start: Der Versionshinweis soll zuerst feststehen, damit nichts aufblitzt
const TAKT = 1000;

let t = () => '';
let eingabeOffen = () => false;
let bereit = () => true; // angemeldet und in der App (nicht auf der Anmeldung)
let angebot = null; // das gefangene `beforeinstallprompt` (nur Chromium); der Browser feuert es einmal
let gezeigt = false;
let versteckt = false; // „Später“, „Verstanden“ oder Installieren getippt: für diese Sitzung vorbei
let gestartet = 0;
let stand = '';

// Früh fangen: Wer den Event nicht behält, kann den Browser-Dialog später nicht mehr öffnen.
if (typeof addEventListener === 'function') {
  addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); angebot = e; abgleichen(); });
  addEventListener('appinstalled', () => { angebot = null; abgleichen(); });
}

const kennung = () => navigator.userAgent || '';
export const istApple = () => /iPhone|iPad|iPod/.test(kennung()) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
const istSafari = () => /Safari/.test(kennung()) && !/CriOS|FxiOS|EdgiOS|OPiOS|DuckDuckGo/.test(kennung());
export const istAndroid = () => /Android/.test(kennung());
export const alsApp = () => navigator.standalone === true || matchMedia('(display-mode: standalone)').matches;

// Welche Anleitung gilt auf diesem Gerät: 'iphone', 'android' oder 'sonst'. Rein, damit Tests sie ohne Gerät prüfen.
export const geraet = () => (istApple() ? 'iphone' : istAndroid() ? 'android' : 'sonst');

// Von selbst nur auf dem Handy: iPhone im Safari (andere Browser auf dem iPhone haben einen anderen Weg), Android im Browser.
const handy = () => (istApple() ? istSafari() : istAndroid());

const gemerkt = () => { try { return localStorage.getItem(MERKER) === '1'; } catch { return false; } };
const merken = () => { try { localStorage.setItem(MERKER, '1'); } catch { /* privater Modus: der Hinweis kommt einmal mehr */ } };

function el(name, eigenschaften = {}, ...kinder) {
  const e = document.createElement(name);
  for (const [k, v] of Object.entries(eigenschaften)) {
    if (k === 'text') e.textContent = v;
    else e.setAttribute(k, Array.isArray(v) ? v.join(' ') : v);
  }
  e.append(...kinder);
  return e;
}

const knopf = (text, tun, klasse = 'knopf') => {
  const b = el('button', { type: 'button', class: klasse, text });
  b.addEventListener('click', tun);
  return b;
};

// Der Browser-Dialog (nur Chromium): ein Tipp installiert, sonst bleibt nur die Anleitung.
async function installieren() {
  const a = angebot;
  if (!a) return;
  angebot = null;
  a.prompt();
  await a.userChoice.catch(() => null);
  versteckt = true;
  abgleichen();
}

// Fällig, wenn nichts im Weg steht: kein Versionshinweis, kein Fenster, keine ungespeicherte Eingabe (BED-02, PWA-04).
function faellig() {
  if (versteckt || alsApp() || !bereit()) return false;
  if (!gezeigt && (gemerkt() || !handy() || Date.now() - gestartet < ANLAUF)) return false;
  if (document.visibilityState !== 'visible') return false;
  const version = document.getElementById('versionskarte');
  if (version && !version.hidden) return false;
  return !eingabeOffen();
}

function schliessen() { versteckt = true; abgleichen(); }

function abgleichen() {
  const wurzel = document.getElementById('installkarte');
  if (!wurzel) return;
  if (!faellig()) {
    if (!wurzel.hidden) { wurzel.replaceChildren(); wurzel.hidden = true; }
    stand = '';
    return;
  }
  const art = geraet();
  const mitKnopf = Boolean(angebot);
  const satz = t(art === 'iphone' ? 'web.installieren.karte.iphone' : mitKnopf ? 'web.installieren.karte.android_knopf' : 'web.installieren.karte.android');
  const neu = [art, mitKnopf, satz].join('|');
  if (neu === stand && !wurzel.hidden) return; // nur bei geänderten Angaben zeichnen (die Ansage mit role="status" kommt nur einmal)
  stand = neu;
  const knoepfe = mitKnopf
    ? [knopf(t('web.installieren.spaeter'), schliessen), knopf(t('web.installieren.knopf'), installieren, 'knopf haupt')]
    : [knopf(t('web.installieren.verstanden'), schliessen, 'knopf haupt')];
  wurzel.replaceChildren(zeichen('hinweis'), el('div', { class: 'versionskarte-inhalt' }, el('b', { text: t('web.installieren.titel') }),
    el('p', { class: 'installkarte-satz', text: satz }), el('small', { text: t('web.installieren.karte.zeile') }),
    el('div', { class: 'knoepfe' }, ...knoepfe)));
  wurzel.hidden = false;
  if (!gezeigt) { gezeigt = true; merken(); } // von selbst nur dieses eine Mal; die Anleitung bleibt in den Einstellungen
}

export function starten(texte, { eingabe, angemeldet } = {}) {
  t = texte;
  if (eingabe) eingabeOffen = eingabe;
  if (angemeldet) bereit = angemeldet;
  gestartet = Date.now();
  const version = document.getElementById('versionskarte');
  if (version) new MutationObserver(abgleichen).observe(version, { attributes: true, attributeFilter: ['hidden'] });
  document.addEventListener('input', abgleichen, true); // wer zu tippen beginnt, dem verschwindet die Karte sofort
  document.addEventListener('visibilitychange', abgleichen);
  addEventListener('hashchange', abgleichen);
  setInterval(abgleichen, TAKT);
}

// Abschnitt der Einstellungen: die Schritte für dieses Gerät; mit Browser-Dialog zusätzlich ein Knopf. In der installierten App entfällt er.
export function abschnitt(texte) {
  if (alsApp()) return [];
  const art = geraet();
  const schritte = { iphone: 4, android: 3, sonst: 0 }[art];
  const inhalt = el('div', { class: ['karte', 'install-karte'] }, el('p', { text: texte('web.installieren.warum') }));
  if (schritte) {
    inhalt.append(el('ol', { class: 'install-schritte' }, ...Array.from({ length: schritte }, (_, i) => el('li', { text: texte(`web.installieren.${art}.${i + 1}`) }))));
    if (art === 'iphone') inhalt.append(el('p', { class: 'leise', text: texte('web.installieren.iphone.tipp') }));
  } else {
    inhalt.append(el('p', { class: 'leise', text: texte('web.installieren.sonst') }));
  }
  const dialog = el('div', { class: 'knoepfe' });
  const zeichnen = () => {
    dialog.replaceChildren(...(angebot ? [knopf(texte('web.installieren.knopf'), async () => { await installieren(); zeichnen(); }, 'knopf haupt')] : []));
  };
  zeichnen();
  inhalt.append(dialog);
  return [el('h2', { text: texte('web.installieren.titel') }), inhalt];
}
