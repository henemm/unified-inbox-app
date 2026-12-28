// Version der Web-App (#55): registriert den Service Worker, prüft auf Neueres und zeigt den Abschnitt „Version“.
// Neues meldet die App nur, wenn es wirklich da ist (nie bei der Erstinstallation, nie bei gleicher Version) und
// übernimmt es nur nach einem Tipp; danach lädt die Seite genau einmal neu. Sichtbare Texte kommen aus dem Katalog.

import { versionskarteSetzen, versionskarteLeeren } from '/hinweise.js';
import { laufende, wartende, seit, hoechste, fuerAnzeige, fassung } from '/aenderungen.js';

// Wie Kotoba, Gregor und Paula (#438): iOS sucht in der installierten App kaum selbst nach einem neuen Worker.
const WAEHREND = 30 * 60 * 1000; // bei offener, sichtbarer Seite alle 30 Minuten
const ABSTAND = 60 * 1000; // von selbst höchstens einmal je Minute
const UEBERNAHME = 4000; // bleibt `controllerchange` nach dem Tipp aus, lädt die Seite trotzdem neu
const INSTALLATION = 90 * 1000; // „Auf Neueres prüfen“ wartet so lange auf die Installation
const ANTWORTZEIT = 2000;
let t = () => '';
let registrierung = null;
let zuletzt = 0;
let neu = false;
let wechsel = null; // { alt, neu }: Versionswörter der laufenden und der wartenden Version
let gewuenscht = false; // „Aktualisieren“ getippt
let neugeladen = false; // Merker: genau ein Neuladen
let anzeigen = null; // zeichnet den Abschnitt in den Einstellungen neu
let eingabeOffen = () => false; // von der App: steht ungespeicherter Text oder ein offenes Fenster im Weg? (#440, PWA-04, BED-02)
let spaeterFuer = ''; // „Später“ getippt: für diese wartende Version bis zum nächsten Neuladen still (Vorbild Paula `spaeter`)
let notizenNeu = []; // Notizen zwischen laufender und wartender Version (#441), neueste zuerst
let neuladenWartet = false; // ein Neuladen ohne Tipp (anderer Tab hat gewechselt) wartet, bis nichts Ungespeichertes mehr offen ist
const WARTETAKT = 1000;

// Versionswort (#439): aus der Kennung der Hülle immer dieselben zwei Wörter („Flieder-Teich“), gleich auf jedem Gerät, zum
// Vorlesen und Vergleichen. Ein Eigenname, nicht übersetzt. Die Listen nach der ersten Auslieferung nie ändern (jede Änderung
// ändert alle Namen); `tests/test_versionswort.py` hält Länge und einen Namen fest.
export const VORN = [
  'Adler', 'Aster', 'Bär', 'Biber', 'Biene', 'Birne', 'Buche', 'Dachs', 'Dahlie', 'Distel', 'Drossel', 'Eibe', 'Elch',
  'Erle', 'Falke', 'Farn', 'Fenchel', 'Fink', 'Flieder', 'Fuchs', 'Gans', 'Gazelle', 'Gerste', 'Hafer', 'Hamster',
  'Hirsch', 'Hopfen', 'Igel', 'Iris', 'Jasmin', 'Kamille', 'Kiwi', 'Koala', 'Krabbe', 'Kranich', 'Kresse', 'Lachs',
  'Lavendel', 'Libelle', 'Lilie', 'Linse', 'Lotos', 'Mandel', 'Maulwurf', 'Maus', 'Melone', 'Molch', 'Muskat',
  'Nessel', 'Olive', 'Orchidee', 'Panda', 'Papagei', 'Pelikan', 'Pfau', 'Pilz', 'Pinguin', 'Quitte', 'Rettich',
  'Robbe', 'Roggen', 'Rübe', 'Salbei', 'Sardine', 'Schaf', 'Seehund', 'Senf', 'Sperber', 'Tapir', 'Tomate', 'Wal',
  'Weizen', 'Zander', 'Zebra', 'Ziege', 'Zimt',
];
export const HINTEN = [
  'Anker', 'Ballon', 'Berg', 'Bogen', 'Boot', 'Brise', 'Brücke', 'Brunnen', 'Burg', 'Dach', 'Düne', 'Fackel', 'Fähre',
  'Fass', 'Feder', 'Fenster', 'Flöte', 'Floß', 'Garten', 'Geige', 'Gipfel', 'Glocke', 'Gondel', 'Hafen', 'Harfe',
  'Hügel', 'Hütte', 'Insel', 'Kahn', 'Kamin', 'Karte', 'Kerze', 'Kompass', 'Krone', 'Kugel', 'Kuppel', 'Lampe',
  'Laterne', 'Leiter', 'Leuchtturm', 'Lichtung', 'Lupe', 'Markt', 'Mühle', 'Muschel', 'Nebel', 'Ofen', 'Pfad',
  'Pforte', 'Pinsel', 'Quelle', 'Rakete', 'Regen', 'Ring', 'Sattel', 'Schiff', 'Schlitten', 'Schlüssel', 'Segel',
  'Sonne', 'Spiegel', 'Stern', 'Steg', 'Strand', 'Teich', 'Teppich', 'Tor', 'Trommel', 'Turm', 'Uhr', 'Ufer', 'Wagen',
  'Welle', 'Wind', 'Wolke', 'Zelt', 'Zug',
];
export function versionswort(kennung) {
  const zahl = parseInt(String(kennung || '').slice(0, 8), 16);
  if (!Number.isFinite(zahl)) return '';
  return VORN[zahl % VORN.length] + '-' + HINTEN[Math.floor(zahl / VORN.length) % HINTEN.length];
}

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
    wechsel = { alt: versionswort(alt), neu: versionswort(wartend), kennung: wartend };
    notizenNeu = seit(await laufende(), await wartende(wartend));
    return Boolean(alt && wartend && alt !== wartend);
  }
  const neuester = reg.waiting || reg.active;
  if (!neuester) return false;
  const v = await versionVon(neuester);
  wechsel = { alt: versionswort(seitenVersion()), neu: versionswort(v), kennung: v };
  notizenNeu = seit(await laufende(), await wartende(v));
  return Boolean(v && seitenVersion() && v !== seitenVersion());
}

const wechselText = () => (wechsel && wechsel.alt && wechsel.neu ? `${ersetzen(t('web.version.wort'), { v: wechsel.alt })} → ${ersetzen(t('web.version.wort'), { v: wechsel.neu })}` : '');

const ersetzen = (text, werte) => text.replace(/\{(\w+)\}/g, (_, k) => werte[k]);
const AUFGEZAEHLT = 4; // so viele Neuerungen listet die Karte, der Rest wird gezählt

// Die Notizen für die Karte (#441): ein Satz; mit Einzelheiten, wenn es Punkte oder mehrere Neuerungen gibt.
function notizenFuerKarte() {
  const liste = fuerAnzeige(notizenNeu).map((e) => fassung(e, document.documentElement.lang));
  if (!liste.length) return null;
  const mehrere = liste.length > 1;
  const einzeln = liste.slice(0, AUFGEZAEHLT).map((f) => ({ satz: mehrere ? f.satz : '', punkte: f.punkte }));
  const hatMehr = mehrere || liste[0].punkte.length > 0;
  return {
    kopf: mehrere ? ersetzen(t('web.neu.mehrere'), { n: liste.length }) : liste[0].satz,
    mehr: t('web.neu.mehr'), weniger: t('web.neu.weniger'),
    eintraege: hatMehr ? einzeln : null,
    weitere: liste.length > AUFGEZAEHLT ? ersetzen(t('web.neu.weitere'), { n: liste.length - AUFGEZAEHLT }) : '',
  };
}

// Die Karte unten steht nur, wenn eine neue Version wartet, „Später“ nicht getippt ist und nichts Ungespeichertes offen ist.
// Wer tippt, wird nie gestört; endet die Eingabe (gesendet, geleert, Fenster zu), kommt die Karte von selbst.
function karteAbgleichen() {
  const sichtbar = neu && spaeterFuer !== ((wechsel && wechsel.kennung) || '-') && !eingabeOffen();
  if (!sichtbar) return versionskarteLeeren();
  versionskarteSetzen({
    text: t('web.hinweis.neue_version'), zeile: wechselText(),
    aktion: { text: t('web.hinweis.aktualisieren'), tun: aktualisieren },
    spaeter: { text: t('web.hinweis.spaeter'), tun: spaeter },
    notizen: notizenFuerKarte(),
  });
}

function spaeter() {
  spaeterFuer = (wechsel && wechsel.kennung) || '-';
  karteAbgleichen();
}

function wartetakt() {
  karteAbgleichen();
  if (neuladenWartet && !eingabeOffen()) { neuladenWartet = false; neuladen(); }
}

function melden(ist) {
  neu = ist;
  karteAbgleichen();
  if (anzeigen) anzeigen();
  return neu ? 'neu' : 'aktuell';
}

// Gleich nach einem Neustart des Dienstes scheitert ein Abruf über eine alte, schon getrennte Verbindung (#521): nach kurzer Pause
// genau ein zweiter Versuch, sonst hieße es „aktuell“, obwohl gerade eine neue Version kam. Ohne Netz bleibt es beim bisherigen Stand.
async function aktualisiert() {
  try { await registrierung.update(); return; } catch { if (!navigator.onLine) return; }
  await new Promise((weiter) => setTimeout(weiter, 500));
  try { await registrierung.update(); } catch { /* bleibt beim bisherigen Stand */ }
}

// „Auf Neueres prüfen“: sofort; liefert 'aktuell' oder 'neu'.
export async function pruefen() {
  if (!registrierung) return 'aktuell';
  zuletzt = Date.now();
  await aktualisiert();
  // Läuft schon eine Prüfung des Browsers, legt er den Klick mit ihr zusammen (WebKit); sie kann den Worker vor dem
  // neuen Stand gelesen haben. Darum genau eine zweite Prüfung, die nach dem Klick liest (frieda-reist#705).
  if (navigator.onLine && !registrierung.installing && !registrierung.waiting) await aktualisiert();
  const w = registrierung.installing;
  if (w) {
    let uhr;
    await Promise.race([zustand(w, 'installed'), new Promise((fertig) => { uhr = setTimeout(fertig, INSTALLATION); })]);
    clearTimeout(uhr);
  }
  return melden(await ermitteln());
}

// Von selbst suchen (Rückkehr, `pageshow`, alle 30 Minuten): nur bei sichtbarer Seite mit Netz, höchstens einmal je
// Minute, nie solange schon eine Version wartet oder gemeldet ist.
function suchen() {
  if (!registrierung || document.visibilityState !== 'visible' || !navigator.onLine) return;
  if (neu || registrierung.waiting || Date.now() - zuletzt < ABSTAND) return;
  pruefen();
}

async function aktualisieren() {
  if (gewuenscht) return;
  gewuenscht = true;
  const wartend = registrierung && registrierung.waiting;
  if (wartend) wartend.postMessage({ art: 'uebernehmen' });
  setTimeout(neuladen, UEBERNAHME); // Rückfall: bleibt der Wechsel aus, tut der Tipp sonst nichts
  if (wartend && sw().controller) return; // neu geladen wird beim Wechsel des steuernden Workers
  await zustand(wartend, 'activated');
  neuladen();
}

function neuladen() {
  if (neugeladen) return;
  if (!gewuenscht && eingabeOffen()) { neuladenWartet = true; return; } // PWA-04: kein Neuladen über ungespeichertem Text
  neugeladen = true;
  location.reload();
}

export async function starten(texte, { eingabe } = {}) {
  t = texte;
  if (eingabe) eingabeOffen = eingabe;
  laufende(); // die Notizen der Version, mit der die Seite lädt, sofort merken (#441)
  if (!sw()) return;
  const hatteSteuernden = Boolean(sw().controller);
  // Kein Neuladen bei der Erstinstallation: Ohne vorherigen steuernden Worker zählt nur ein getipptes „Aktualisieren“.
  sw().addEventListener('controllerchange', () => { if (hatteSteuernden || gewuenscht) neuladen(); });
  try {
    registrierung = await sw().register(adresse(WORKER), { scope: '/', updateViaCache: 'none' });
  } catch {
    return; // etwa im privaten Fenster: dann ohne Worker
  }
  zuletzt = Date.now(); // der Start zählt als Prüfung (wie Kotoba `lastCheck`)
  if (anzeigen) anzeigen();
  document.addEventListener('visibilitychange', suchen);
  window.addEventListener('pageshow', suchen); // aus dem Seiten-Cache zurück feuert nicht immer `visibilitychange`
  setInterval(suchen, WAEHREND);
  setInterval(wartetakt, WARTETAKT);
  document.addEventListener('input', karteAbgleichen, true); // wer zu tippen beginnt, dem verschwindet die Karte sofort
  if (navigator.onLine && !registrierung.installing && !registrierung.waiting) pruefen();
  else melden(await ermitteln());
}

// Abschnitt „Version“ der Einstellungen: Überschrift und Karte. Ohne Worker nur die Version, ohne Prüfknopf.
export function abschnitt(karte, fmt, texte) {
  t = texte;
  const satz = el('p', { class: 'version-satz', 'aria-live': 'polite' });
  const kennung = el('p', { class: 'leise version-kennung' });
  const knoepfe = el('div', { class: 'knoepfe' });
  const inhalt = karte(satz, kennung, knoepfe);
  const knopf = (text, klasse, tun) => {
    const b = el('button', { type: 'button', class: klasse, text });
    b.addEventListener('click', tun);
    return b;
  };

  async function zeichnen() {
    if (!sw() || !registrierung) {
      satz.textContent = fmt(t('web.version.nur'), { v: versionswort(seitenVersion()) || seitenVersion() });
      kennung.textContent = seitenVersion() ? fmt(t('web.version.kennung'), { k: seitenVersion() }) : '';
      knoepfe.replaceChildren();
      return;
    }
    if (neu) {
      satz.textContent = [t('web.hinweis.neue_version'), wechselText()].filter(Boolean).join(' · ');
      kennung.textContent = '';
      knoepfe.replaceChildren(knopf(t('web.hinweis.aktualisieren'), 'knopf haupt', aktualisieren));
      return;
    }
    const steuernd = sw().controller;
    const v = (steuernd && await versionVon(steuernd)) || seitenVersion();
    if (neu) return; // während der Abfrage kam Neues
    satz.textContent = fmt(t('web.version.stand'), { v: versionswort(v) || v });
    kennung.textContent = v ? fmt(t('web.version.kennung'), { k: v }) : '';
    // Derselbe Knopf über jedes Neuzeichnen (#563): Fokus und Verweise auf ihn bleiben gültig.
    if (!knoepfe.contains(pruefKnopf)) knoepfe.replaceChildren(pruefKnopf);
  }
  const pruefKnopf = knopf(t('web.version.pruefen'), 'knopf', async () => {
    pruefKnopf.disabled = true;
    await pruefen();
    pruefKnopf.disabled = false;
  });

  anzeigen = zeichnen;
  zeichnen();
  return [el('h2', { text: t('web.version.titel') }), inhalt];
}

// „Was ist neu“ (#441): die letzten Versionen zum Nachlesen, die laufende markiert (Vorbild Paula `wasNeu`), in Setup auf eigener
// Seite (#521). Die Liste ist die der laufenden Version; ohne Eintrag (nicht lesbar) entfällt die Zeile in Setup. Das Versionswort
// kennt nur die laufende Version.
const LETZTE = 5;
const ERSTE = 3;
function datumText(tag) {
  const sprache = document.documentElement.lang || undefined;
  const d = new Date(tag + 'T12:00:00');
  const jahr = d.getFullYear() === new Date().getFullYear() ? {} : { year: 'numeric' };
  return d.toLocaleDateString(sprache, { day: 'numeric', month: 'long', ...jahr });
}

// Datum des neuesten Eintrags für die Zeile in Setup, leer ohne Liste.
export const zuletztNeu = async () => {
  const eintraege = await laufende();
  return eintraege.length ? datumText(eintraege.reduce((a, b) => (b.nr > a.nr ? b : a)).datum) : '';
};

export async function verlauf(karte, texte) {
  t = texte;
  const wurzel = el('div', { class: 'verlauf' });
  let alle = false;
  const eintraege = [...await laufende()].sort((a, b) => b.nr - a.nr).slice(0, LETZTE);
  if (!eintraege.length) throw new Error('keine Notizen');
  function zeichnen() {
    const jetzt = hoechste(eintraege);
    const sichtbar = eintraege.slice(0, alle ? LETZTE : ERSTE);
    const zeilen = sichtbar.map((e) => {
      const f = fassung(e, document.documentElement.lang);
      return el('li', {}, el('div', { class: 'verlauf-kopf' }, el('b', { text: datumText(e.datum) }),
        ...(e.nr === jetzt ? [el('span', { class: 'laeuft', text: [t('web.neu.laeuft'), versionswort(seitenVersion()) && ersetzen(t('web.version.wort'), { v: versionswort(seitenVersion()) })].filter(Boolean).join(' · ') })] : [])),
      el('p', { text: f.satz }), ...(f.punkte.length ? [el('ul', {}, ...f.punkte.map((p) => el('li', { text: p })))] : []));
    });
    const kinder = [el('ul', { class: 'verlauf-liste' }, ...zeilen)];
    if (eintraege.length > ERSTE) {
      const b = el('button', { type: 'button', class: 'link', text: alle ? t('web.neu.weniger') : t('web.neu.aelter') });
      b.setAttribute('aria-expanded', String(alle));
      b.addEventListener('click', () => { alle = !alle; zeichnen(); wurzel.querySelector('button')?.focus(); });
      kinder.push(b);
    }
    wurzel.replaceChildren(karte(...kinder));
  }
  zeichnen();
  return wurzel;
}
