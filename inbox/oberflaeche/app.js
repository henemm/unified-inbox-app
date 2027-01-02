// Die Web-App: ein Modul ohne Bauschritt. Sichtbare Texte kommen nur aus /api/texte (Katalog de/en), nie aus dem Code.
// Alles aus Antworten wird mit textContent gesetzt, nie als HTML.

import { setzeTexte, karten as hinweisKarten, ort, rueckfrage, leerstelle, leisteSetzen, leisteLeeren, sperren, entsperren } from '/hinweise.js';
import { starten as versionStarten, abschnitt as versionAbschnitt, verlauf, zuletztNeu } from '/version.js';
import { starten as installStarten, anleitung as installAnleitung, alsApp } from '/installieren.js';
import * as vorrat from '/vorrat.js';
import { messen, notiere, starten as fahrtStarten } from '/fahrtenschreiber.js';
import { starten as hoeheStarten } from '/hoehe.js';

const NAV = ['eingang', 'vorgaenge', 'termine', 'personen', 'suche', 'einstellungen'];
const OFFEN = ['anmelden', 'erstes-geraet'];
let T = {};
let angemeldet = false;

const t = (schluessel) => T[schluessel] ?? '';

function el(name, eigenschaften = {}, ...kinder) {
  const e = document.createElement(name);
  for (const [k, v] of Object.entries(eigenschaften)) {
    if (k === 'text') e.textContent = v;
    else e.setAttribute(k, Array.isArray(v) ? v.join(' ') : v);
  }
  e.append(...kinder);
  return e;
}

// ---- base64url ------------------------------------------------------------------------------------------------

function aus64(text) {
  const b = atob(text.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (text.length % 4)) % 4));
  return Uint8Array.from(b, (z) => z.charCodeAt(0));
}

function nach64(puffer) {
  let s = '';
  for (const z of new Uint8Array(puffer)) s += String.fromCharCode(z);
  return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

// ---- Schnittstelle --------------------------------------------------------------------------------------------

const SUCHPFADE = ['/api/suche', '/api/suche/alles'];

async function senden(pfad, daten) {
  // Ohne Netz sucht die Seite gleich im Vorrat, ohne vergebliche Anfrage (#58).
  const ohne = ohneNetz && SUCHPFADE.includes(pfad) ? await vorrat.suchen(pfad, daten) : null;
  if (ohne) return ohne;
  let antwort;
  try {
    antwort = await messen(pfad, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(daten),
    });
  } catch (f) {
    // Nur die Suche, nur bei einem Netzfehler: dieselbe Antwort aus dem Vorrat (#58). Alles andere ändert und braucht Netz.
    const ergebnis = SUCHPFADE.includes(pfad) ? await vorrat.suchen(pfad, daten) : null;
    if (!ergebnis) throw f;
    netzWeg();
    return ergebnis;
  }
  if (!antwort.ok) {
    // Der Dienst nennt den Fehler mit seinem Text aus dem Katalog (`meldung`); nie der Rohtext der Antwort.
    const f = new Error(String(antwort.status));
    f.meldung = (await antwort.json().catch(() => ({}))).meldung;
    throw f;
  }
  return antwort.json();
}

async function anmelden() {
  const aufgabe = await senden('/api/anmeldung/aufgabe', { zweck: 'anmelden' });
  const passkey = await navigator.credentials.get({
    publicKey: { challenge: aus64(aufgabe.aufgabe), rpId: aufgabe.rp_id, userVerification: 'required' },
  });
  const r = passkey.response;
  await senden('/api/anmeldung/anmelden', {
    id: passkey.id,
    response: {
      clientDataJSON: nach64(r.clientDataJSON),
      authenticatorData: nach64(r.authenticatorData),
      signature: nach64(r.signature),
    },
  });
}

async function anlegen(code, name) {
  const aufgabe = await senden('/api/anmeldung/aufgabe', { zweck: 'anlegen', code, name });
  const passkey = await navigator.credentials.create({
    publicKey: {
      challenge: aus64(aufgabe.aufgabe),
      rp: { id: aufgabe.rp_id, name: aufgabe.rp_id },
      user: { id: crypto.getRandomValues(new Uint8Array(16)), name, displayName: name },
      pubKeyCredParams: [{ type: 'public-key', alg: -7 }],
      authenticatorSelection: { residentKey: 'required', requireResidentKey: true, userVerification: 'required' },
      attestation: 'none',
    },
  });
  const r = passkey.response;
  await senden('/api/anmeldung/anlegen', {
    id: passkey.id,
    response: { clientDataJSON: nach64(r.clientDataJSON), attestationObject: nach64(r.attestationObject) },
  });
}

const versteckt = (e) => { e.hidden = true; return e; };

// ---- Seiten ---------------------------------------------------------------------------------------------------

function knopfMitFehler(text, ablauf) {
  const fehler = ort();
  const knopf = el('button', { type: 'button', text });
  knopf.addEventListener('click', async () => {
    knopf.disabled = true;
    fehler.leeren();
    try {
      await ablauf();
      location.reload();
    } catch {
      fehler.fehler(t('web.fehler'));
      knopf.disabled = false;
    }
  });
  return [knopf, fehler];
}

function seiteAnmelden() {
  return el('main', { class: 'zugang' },
    el('h1', { text: t('web.anmelden.titel') }),
    el('p', { class: 'leise', text: t('web.anmelden.satz') }),
    ...knopfMitFehler(t('web.anmelden.knopf'), anmelden),
    el('p', { class: 'hinweis', text: t('web.anmelden.neu') }),
    el('a', { class: 'weg', href: '#/erstes-geraet', text: t('web.anmelden.code') }));
}

function seiteErstesGeraet() {
  const code = el('input', { id: 'code', name: 'code', inputmode: 'numeric', autocomplete: 'one-time-code', maxlength: '8' });
  const name = el('input', { id: 'name', name: 'name', autocomplete: 'off' });
  return el('main', { class: 'zugang' },
    el('h1', { text: t('web.erstes.titel') }),
    el('p', { class: 'leise', text: t('web.erstes.satz') }),
    el('label', { for: 'code', text: t('web.erstes.code') }), code,
    el('label', { for: 'name', text: t('web.erstes.name') }), name,
    ...knopfMitFehler(t('web.erstes.knopf'), () => anlegen(code.value.trim(), name.value)));
}

// ---- Eingang --------------------------------------------------------------------------------------------------

const ABSCHNITT = 20;
const KANAELE = ['mail', 'whatsapp', 'signal', 'imessage', 'linkedin'];
const ZEITRAEUME = [['', ''], ['7', '_woche'], ['30', '_monat']];

function zeitText(iso) {
  const sprache = document.documentElement.lang || undefined;
  const d = new Date(iso);
  const tage = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 86400000);
  if (tage <= 0) return d.toLocaleTimeString(sprache, { hour: '2-digit', minute: '2-digit' });
  if (tage === 1) return new Intl.RelativeTimeFormat(sprache, { numeric: 'auto' }).format(-1, 'day');
  if (tage < 7) return d.toLocaleDateString(sprache, { weekday: 'short' });
  return d.toLocaleDateString(sprache, { day: 'numeric', month: 'short' });
}

const unterhaltungNummer = () => /^#\/unterhaltung\/(\d+)$/.exec(location.hash)?.[1] ?? '';

// ---- Namen (#534, Design „Namen“): wen du duzt, mit Vornamen; sonst voller Name; gleicher Vorname in einer Ansicht mit Anfangsbuchstabe ----
const vollerName = (b) => b.person?.name || b.name || b.wert;
let ansichtNamen = new Map();  // Person → „Ida S.“, gilt bis zum nächsten Seitenwechsel
const nachnameAnfang = (name) => {
  const wort = name.trim().split(/\s+/).filter((w) => !w.endsWith('.'));
  return wort.length > 1 ? wort[wort.length - 1][0].toLocaleUpperCase() + '.' : '';
};
// Jede Antwort des Dienstes: Personen mit gleichem Rufnamen merken sich den Anfangsbuchstaben des Nachnamens.
function namenMerken(daten) {
  const nach = new Map();
  const gehen = (x) => {
    if (Array.isArray(x)) return x.forEach(gehen);
    if (!x || typeof x !== 'object') return;
    const p = x.person && typeof x.person === 'object' ? x.person : x;
    if (p.rufname && p.id != null && p.name) {
      const gruppe = nach.get(p.rufname.toLocaleLowerCase()) ?? new Map();
      gruppe.set(p.id, p);
      nach.set(p.rufname.toLocaleLowerCase(), gruppe);
    }
    Object.values(x).forEach(gehen);
  };
  gehen(daten);
  for (const gruppe of nach.values()) if (gruppe.size > 1) for (const p of gruppe.values()) ansichtNamen.set(p.id, p.rufname + ' ' + nachnameAnfang(p.name));
}
const personName = (p) => (p ? ansichtNamen.get(p.id) ?? p.rufname ?? p.name : '');
const nameVon = (b) => (b.person ? personName(b.person) : vollerName(b));

// ---- Kurzfassung in der Zeile (#175, Entwurf Variante A) -------------------------------------------------------
// Absender oben, darunter die Kurzfassung in einem Satz: mit ✦ die von Claude (mit „Stimmt nicht“), sonst die aus
// festen Regeln. Höchstens eine Marke: Fehler vor „wartet auf dich“ vor „Frage an dich“. Betreff und Rohauszug entfallen.

function kurzText(u, name) {
  if (u.bewertung) return u.bewertung.kurzfassung;  // geltende Bewertung der Unterhaltung (#293)
  const k = u.kurzfassung;
  if (!k) return u.letzte?.auszug ?? '';
  if (k.claude) return k.claude.text;
  const r = k.regel;
  if (r.art === 'protokoll') return fmt(t(!r.fehler ? 'web.kurz.protokoll_ok' : r.text ? 'web.kurz.protokoll_fehler' : 'web.kurz.protokoll_fehler_ohne_text'), r);
  if (r.art === 'chat') return r.text ? fmt(t('web.kurz.zitat'), { text: r.text }) : '';
  // Steht der Betreff schon oben als Name, entfällt er in der Kurzfassung (kein doppelter Betreff).
  if (!name || u.titel !== name) return r.text;
  return r.text === name ? '' : r.text.startsWith(name + ' · ') ? r.text.slice(name.length + 3) : r.text;
}

// Marken der Bewertung (#293, Entwurf A): höchstens drei, in der Reihenfolge Antwort, Frist, Termin, Vorgang, Anhang. Jede
// Marke ist [Klasse, Text, Ziel]; mit Ziel ist sie ein Link (#535: die Vorgangs-Marke ist umrandet wie ein Knopf und öffnet den Vorgang). Der Vorgang erscheint, sobald der Dienst `u.vorgang.name` liefert (#295/#296); ohne ihn fehlt die Marke.
function tagText(datum) {
  return new Date(datum + 'T12:00:00').toLocaleDateString(document.documentElement.lang || undefined, { weekday: 'short', day: '2-digit', month: '2-digit' });
}

// Der eine Hinweis im Titel (#550, Design „Inbox-Liste“): höchstens einer, in der Reihenfolge Fehler, Braucht dich, Frist, Termin,
// Vorgang, Entwurf liegt bereit. Ausnahme: gehört die Zeile zu einem Vorgang und braucht dich, steht der Vorgang im Titel und
// `braucht` bleibt gesetzt (das Zeichen des Bereichs zeigt dann das Ausrufezeichen unter dem Dienst-Zeichen).
function hinweisVon(u) {
  const b = u.bewertung;
  if (!b && u.kurzfassung?.regel.marke === 'fehler') return { art: 'fehler', text: t('web.kurz.marke_fehler') };
  const vorgang = u.vorgang?.name ? { art: 'vorgang', text: fmt(t('web.marke.vorgang'), { name: u.vorgang.name }), ziel: u.vorgang.id == null ? null : '#/vorgaenge/' + u.vorgang.id } : null;
  if (vorrat.brauchtDich(u)) return vorgang ? { ...vorgang, braucht: true } : { art: 'braucht_dich', text: t('web.eingang.marke_braucht_dich') };
  const punkte = b?.kernpunkte ?? [];
  const frist = punkte.filter((k) => k.art === 'frist').sort((x, y) => (x.datum < y.datum ? -1 : 1))[0];
  if (frist) return { art: 'frist', text: fmt(t('web.marke.frist'), { tag: tagText(frist.datum) }) };
  const termin = punkte.find((k) => k.art === 'termin');
  if (termin) return { art: 'termin', text: fmt(t('web.marke.termin_' + (termin.stand ?? 'vorgeschlagen')), { text: termin.text }) };
  if (vorgang) return vorgang;
  if (u.entwurf_bereit) return { art: 'entwurf', text: t('web.marke.entwurf_bereit') };  // Entwurf vorab (#294)
  return null;
}

// Ein Hinweis; mit Ziel ein eigener Link neben dem Zeilenlink (nie darin), dessen Tipp nicht an die Zeile weitergeht.
function hinweisZeichnen({ art, text, ziel }) {
  const h = ziel ? el('a', { class: 'hinweis', href: ziel, text }) : el('span', { class: 'hinweis', text });
  h.dataset.hinweis = art;
  if (ziel) {
    h.addEventListener('click', (e) => e.stopPropagation());
    h.addEventListener('pointerdown', (e) => e.stopPropagation());
  }
  return h;
}

// Eine Marke; mit Ziel ein eigener Link neben dem Zeilenlink (nie darin), dessen Tipp nicht an die Zeile weitergeht.
function markeZeichnen(klasse, text, ziel) {
  if (!ziel) return el('span', { class: ['marke', klasse], text });
  const a = el('a', { class: ['marke', klasse], href: ziel, text });
  a.addEventListener('click', (e) => e.stopPropagation());
  a.addEventListener('pointerdown', (e) => e.stopPropagation());
  return a;
}

// Der Text in zwei Zeilen; davor die Herkunft als Zeichen statt Worten: ✦ grün von Claude, ✦ grau (Claude hat noch nicht gelesen),
// ⚙ feste Regel, Claude schaut nicht hin. „Stimmt nicht“ und das Konto stehen erst im geöffneten Eintrag.
function kurzZeigen(li, u, name) {
  const kurz = li.querySelector('.kurz');
  const claude = u.bewertung ?? u.kurzfassung?.claude;
  const text = kurzText(u, name);
  const art = claude ? 'claude' : !u.kurzfassung ? '' : u.claude_sieht === false ? 'regel' : 'ungelesen';
  const wort = { claude: 'web.kurz.von_claude', ungelesen: 'web.kurz.aus_regeln', regel: 'web.kurz.aus_regeln_allein' }[art];
  const zeichen = art ? [el('span', { class: 'herkunft-zeichen', 'data-herkunft': art, role: 'img', 'aria-label': t(wort), text: art === 'regel' ? '⚙' : '✦' }), ' '] : [];
  kurz.replaceChildren(...zeichen, text);
  kurz.hidden = !text;
}

// ---- Zeichen: Dienst und Bereich, ein gemeinsamer Baustein (#548, Umbau Design Schritt 1) -----------------------------
// Dienst-Zeichen: abgerundetes Quadrat in der Farbe des Dienstes mit weißem Symbol (eigene Zeichen, keine Original-Logos).
// Bereichs-Zeichen: einfaches Symbol in Farbe des Bereichs. Beide tragen den Namen als zugänglichen Namen, nie nur Farbe.
// Farben und Größen stehen in app.css (.dienst, .bereich); Namen im Textkatalog (web.kanal.*, web.zeichen.*).
const SVG_NS = 'http://www.w3.org/2000/svg';
function svgZeichnen(teile, eigenschaften) {
  const svg = document.createElementNS(SVG_NS, 'svg');
  for (const [k, v] of Object.entries({ viewBox: '0 0 24 24', 'aria-hidden': 'true', focusable: 'false', ...eigenschaften })) svg.setAttribute(k, v);
  for (const [name, werte, text] of teile) {
    const teil = document.createElementNS(SVG_NS, name);
    for (const [k, v] of Object.entries(werte)) teil.setAttribute(k, v);
    if (text) teil.textContent = text;
    svg.append(teil);
  }
  return svg;
}
const BUCHSTABE = { x: 12, y: 16.6, 'text-anchor': 'middle', 'font-weight': 800, 'font-family': 'system-ui, sans-serif', fill: '#fff' };
const DIENST_SYMBOLE = {
  imessage: [['path', { fill: '#fff', d: 'M12 4.5c-4.7 0-8.5 3-8.5 6.8 0 2.1 1.1 3.9 2.9 5.2-.2 1.1-.8 2.1-1.7 2.9 1.6-.1 3-.7 4.1-1.5.9.3 2 .4 3.2.4 4.7 0 8.5-3 8.5-6.8S16.7 4.5 12 4.5z' }]],
  whatsapp: [['text', { ...BUCHSTABE, 'font-size': 16 }, 'W']],
  signal: [['text', { ...BUCHSTABE, 'font-size': 16 }, 'S']],
  linkedin: [['text', { ...BUCHSTABE, 'font-size': 14, y: 16.2 }, 'in']],
  mail: [['rect', { x: 3.8, y: 6.2, width: 16.4, height: 11.6, rx: 2, fill: 'none', stroke: '#fff', 'stroke-width': 1.8 }],
    ['path', { d: 'm4.5 8 7.5 5.5L19.5 8', fill: 'none', stroke: '#fff', 'stroke-width': 1.8, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }]],
};
// Kein Dienst-Zeichen im Design (Kalender): neutrale Kachel mit Buchstaben aus dem Textkatalog.
function dienstZeichen(kanal, klein = false, name = t('web.kanal.' + kanal)) {
  const symbol = DIENST_SYMBOLE[kanal];
  const kachel = el('span', { class: klein ? ['dienst', 'klein'] : 'dienst', 'data-dienst': kanal, role: 'img', 'aria-label': name });
  kachel.append(symbol ? svgZeichnen(symbol, {}) : svgZeichnen([['text', { ...BUCHSTABE, 'font-size': 14 }, t('web.kanalzeichen.' + kanal)]], {}));
  return kachel;
}
const kanalKachel = (kanal) => dienstZeichen(kanal);

const LINIE = { fill: 'none', stroke: 'currentColor', 'stroke-width': 1.9, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' };
const BEREICH_SYMBOLE = {
  braucht_dich: [['circle', { cx: 12, cy: 12, r: 9 }], ['path', { d: 'M12 7.5v5.5M12 16.3v.1' }]],
  antwort: [['path', { d: 'M10 7 5 12l5 5M5 12h9a5 5 0 0 1 5 5v1' }]],
  zur_kenntnis: [['circle', { cx: 12, cy: 12, r: 9 }], ['path', { d: 'M12 11v5.5M12 7.8v.1' }]],
  neu: [['circle', { cx: 12, cy: 12, r: 5.5, fill: 'currentColor', stroke: 'none' }]],
  spaeter: [['path', { d: 'M5 6h6l-6 7h6M13 11h6l-6 7h6' }]],
  wieder_da: [['circle', { cx: 12, cy: 13, r: 7 }], ['path', { d: 'M12 9.5V13l2.5 1.5M4 6l3-2.5M20 6l-3-2.5' }]],
  meldung: [['path', { d: 'M6 3.5h12V21l-2-1.5-2 1.5-2-1.5L10 21l-2-1.5L6 21zM9 8h6M9 12h6' }]],
  rundschreiben: [['rect', { x: 3.5, y: 5, width: 17, height: 14, rx: 2 }], ['path', { d: 'M7 9h5M7 12.5h10M7 16h10' }]],
  werbung: [['path', { d: 'M18 6 6 18' }], ['circle', { cx: 7.5, cy: 7.5, r: 2 }], ['circle', { cx: 16.5, cy: 16.5, r: 2 }]],
};
const BEREICHE = Object.keys(BEREICH_SYMBOLE);
function bereichZeichen(bereich) {
  const kachel = el('span', { class: 'bereich', 'data-bereich': bereich, role: 'img', 'aria-label': t('web.zeichen.' + bereich) });
  kachel.append(svgZeichnen(BEREICH_SYMBOLE[bereich], LINIE));
  return kachel;
}
export { dienstZeichen, bereichZeichen, BEREICHE };

// ---- Die eine Karte für Liste, Unterhaltung und Vorgang (#569, Umbau Design Schritt 2) ---------------------------------
// Links das Dienst-Zeichen, darunter (nur wo es eines gibt) das Zeichen des Bereichs; daneben im Kopf Name und Datum mit Uhrzeit,
// darunter der Inhalt. `wurzel` ist das Element (a, article, li …) mit seinen Eigenschaften; `eigen` ist die eigene Nachricht
// (im Chat rechts in Grün). Name und Inhalt sind Knoten oder Text, nie HTML.
function karte({ wurzel = 'div', eigenschaften = {}, kanal, bereich = '', name = '', zeit = '', zeitAnzeige = '', eigen = false,
  kopfZusatz = [], inhalt = [], klasse = [] }) {
  const zeichen = el('span', { class: 'karte-zeichen' }, dienstZeichen(kanal), ...(bereich ? [bereichZeichen(bereich)] : []));
  const kopf = el('p', { class: ['kopf', 'karte-kopf'] }, el('b', { class: 'karte-name' }, ...[].concat(name)), ...kopfZusatz,
    el('time', { datetime: zeit, text: zeitAnzeige }));
  return el(wurzel, { ...eigenschaften, class: ['eine-karte', ...(eigen ? ['eigen'] : []), ...[].concat(klasse)] }, zeichen,
    el('div', { class: ['inhalt', 'karte-inhalt'] }, kopf, ...inhalt));
}
export { karte };

// Das Zeichen des Bereichs (#550): Später und Wieder da, Werbung, dann die Einschätzung von Claude (braucht dich nur in der Ausnahme
// mit Vorgang, sonst steht es als Hinweis im Titel), sonst die Einordnung aus festen Regeln.
const EINSCHAETZUNG_BEREICH = { zur_kenntnis: 'zur_kenntnis', antwort_auf_dich: 'antwort', rundschreiben: 'rundschreiben', meldung: 'meldung' };
function bereichVon(u, braucht = false) {
  if (u.spaeter?.wieder_da) return 'wieder_da';
  if (u.spaeter) return 'spaeter';
  if (braucht) return 'braucht_dich';
  return EINSCHAETZUNG_BEREICH[u.bewertung?.einschaetzung] ?? '';
}

// Eigener Link neben dem Zeilenlink (nie darin); der Tipp geht nicht an die Zeile weiter.
function originalPfeil(adresse) {
  const ziel = originalAdresse(adresse);
  if (!ziel) return null;
  const name = t('web.eingang.original');
  const a = el('a', { class: 'original', href: ziel, rel: ['noopener', 'noreferrer'], 'aria-label': name, title: name, text: '↗' });
  a.addEventListener('click', (e) => e.stopPropagation());
  a.addEventListener('pointerdown', (e) => e.stopPropagation());
  return a;
}

function zeile(u) {
  const gegenueber = u.gegenueber || u.beteiligte.find((b) => !b.eigen);
  const anderer = gegenueber ? nameVon(gegenueber) : '';
  const gruppe = u.art === 'gruppe';
  const name = gruppe ? u.titel || anderer : anderer || u.titel;
  // Eine wichtige Person (#207) oder laut Claude wichtig: grüne Kante (ohne Wort), bei Claude dazu ✦ vor dem Namen.
  const vonClaude = !u.wichtig && !!(u.wichtig_claude || u.bewertung?.wichtig);
  const hinweis = hinweisVon(u);
  const marken = [...(hinweis ? [hinweisZeichnen(hinweis)] : []),
    ...(u.neu ? [el('span', { class: 'neu-punkt', role: 'img', 'aria-label': t('web.zeichen.neu') })] : [])];
  const a = karte({ wurzel: 'a', eigenschaften: { href: '#/unterhaltung/' + u.id }, klasse: 'zeile', kanal: u.konto.kanal,
    bereich: bereichVon(u, !!hinweis?.braucht), name: vonClaude ? [el('span', { class: 'claude', 'aria-hidden': 'true', text: '✦ ' }), name] : name,
    zeit: u.letzte_zeit, zeitAnzeige: zeitText(u.letzte_zeit), kopfZusatz: marken, inhalt: [el('p', { class: 'kurz' })] });
  if ((unterhaltungNummer() || document.querySelector('.geteilt')?.dataset.vorschau) === String(u.id)) a.setAttribute('aria-current', 'true');
  const pfeil = originalPfeil(u.letzte?.adresse);
  const li = el('li', { 'data-unterhaltung': String(u.id), class: pfeil ? 'mit-original' : '' }, a, ...(pfeil ? [pfeil] : []));
  if (u.wichtig || vonClaude) li.classList.add('wichtig');
  kurzZeigen(li, u, name);
  zeileHandgriffe(li, u);
  return li;
}

// Dieselben Filter für Bereiche und Listen: Kanal und Zeitraum.
function eingangFilter(filter) {
  const q = new URLSearchParams();
  if (filter.kanal) q.set('kanal', filter.kanal);
  if (filter.tage) q.set('tage', filter.tage);
  return q;
}

// Lädt /api/eingang abschnittweise in eine Liste; eine spätere Anfrage gewinnt immer gegen eine frühere.
function blaettern(liste, mehr, fehler, abfrage, zeileBauen, danach = () => {}) {
  let nummer = 0;
  let weiter = null;
  async function laden(neu) {
    const mein = ++nummer;
    const q = abfrage();
    q.set('anzahl', String(ABSCHNITT));
    if (!neu && weiter) q.set('vor', weiter);
    try {
      const daten = await holen('/api/eingang?' + q);
      if (mein !== nummer) return;
      fehler.leeren();
      if (neu) liste.replaceChildren();
      liste.append(...daten.unterhaltungen.map(zeileBauen));
      weiter = daten.weiter;
      mehr.hidden = !weiter;
      danach();
    } catch {
      if (mein === nummer) fehler.fehler(t('web.fehler'));
    }
  }
  laden.abbrechen = () => { nummer += 1; liste.replaceChildren(); mehr.hidden = true; };
  mehr.addEventListener('click', () => laden(false));
  return laden;
}

// Das eine Gegenüber einer Unterhaltung ohne Gruppe; nur dafür gibt es „Doch persönlich“ (Gruppen: Einstellungen).
function einGegenueber(u) {
  const andere = u.beteiligte.filter((b) => !b.eigen);
  return u.art !== 'gruppe' && andere.length === 1 ? andere[0] : null;
}

// ---- Handgriffe im Eingang (#193) ------------------------------------------------------------------------------
// Erledigt, Nicht persönlich und Doch persönlich über das Protokoll (#192): Wischen nach rechts, Leiste der Unterhaltung
// und Tasten. Jeder Handgriff zeigt unten einen Hinweis mit „Rückgängig“ für 8 Sekunden; die Taste Z wirkt ebenso.

const HANDGRIFF_MS = 8000;
const AUSBLENDEN_MS = 300;  // so lange blendet die Linie an der Trennstelle aus (#616)
// Legt der Tipp einen Filter an (#717), bleibt der Hinweis länger stehen.
const FILTER_MS = 12000;
const WISCH_PX = 80;
const handgriffStand = { letzter: null, uhr: 0 };
let eingangAuffrischen = () => {};

// Schickt einen Handgriff; ein Fehler steht an `stelle` (der Text des Dienstes aus dem Katalog), dann gibt es keinen Hinweis.
async function handgriffSenden(art, u, stelle, angaben = {}) {
  stelle.leeren();
  if (art === 'erledigt' && ohneNetz) return handgriffVormerken(u, stelle);
  try {
    return (await senden(`/api/unterhaltungen/${u.id}/handgriff`, { art, ...angaben })).handgriff;
  } catch (f) {
    // Ein Netzfehler (keine Antwort des Dienstes): Erledigt wird vorgemerkt, alles andere braucht das Netz (#503).
    if (art === 'erledigt' && netzfehler(f)) {
      netzWeg();
      return handgriffVormerken(u, stelle);
    }
    stelle.fehler(f.meldung || t('web.fehler'));
    return null;
  }
}

// Keine Antwort des Dienstes: `senden` wirft dann den Fehler des Browsers, nie einen mit Statuszahl oder Dienst-Text.
const netzfehler = (f) => !f.meldung && !/^\d+$/.test(f.message);

// Ohne Netz geht nur Erledigt (#503, PO 28.12.2026): Der Handgriff liegt auf dem Gerät und wird nachgereicht (`nachreichen`); bis
// dahin gilt die Unterhaltung im Vorrat als erledigt, damit der Eingang auch nach dem Neuladen stimmt. Gibt wie der Dienst einen
// Handgriff zurück, mit `vorgemerkt` (der Nummer in der Warteschlange) statt `id`.
async function handgriffVormerken(u, stelle) {
  try {
    const nr = await vorrat.vormerken({ art: 'erledigt', unterhaltung: u.id, name: absender(u) });
    await vorrat.erledigtMarkieren(u.id, true);
    netzLeisteSetzen();
    return { id: null, art: 'erledigt', vorgemerkt: nr };
  } catch {
    stelle.fehler(t('web.fehler'));
    return null;
  }
}

// Kommt das Netz zurück, gehen die vorgemerkten Handgriffe in Reihenfolge an dieselbe Schnittstelle wie mit Netz; erst danach
// gleicht die App ab (Vorbild Paula `vorgemerktesSenden`). Ein Netzfehler oder 5xx hält an: Der Rest bleibt für den nächsten Anlass.
// Der Dienst lehnt ab (z. B. Nachricht weg)? Dann entfällt der Eintrag, die Zeile steht wieder richtig da, und eine kurze Meldung sagt es.
let nachreicht = null;
function nachreichen() {
  return nachreicht ??= nachreichenLauf().finally(() => { nachreicht = null; });
}

const nachgereicht = new Map(); // Nummer in der Warteschlange -> Nummer des echten Handgriffs, damit die Rücknahme ihn danach erreicht
let unterwegs = 0; // der Eintrag, der gerade gesendet wird

// Wahr, wenn alles nachgereicht oder abgelehnt ist; bei Netzfehler, 5xx oder 429 bleibt der Rest liegen (dann kein Abgleich).
async function nachreichenLauf() {
  let geaendert = false;
  let alles = true;
  for (const v of await vorrat.vorgemerkte()) {
    if (ohneNetz || abmeldend || !angemeldet) { alles = false; break; }
    if (!(await vorrat.vormerkDa(v.nr))) continue;  // inzwischen von der Rücknahme herausgenommen
    unterwegs = v.nr;
    try {
      nachgereicht.set(v.nr, (await senden(`/api/unterhaltungen/${v.unterhaltung}/handgriff`, { art: v.art })).handgriff.id);
    } catch (f) {
      const status = Number(f.message);
      if (!(status >= 400 && status < 500) || status === 401 || status === 429) { alles = false; break; }
      await vorrat.erledigtMarkieren(v.unterhaltung, false);
      meldungNachreichen(fmt(t('web.handgriff.nachreichen_abgelehnt'), { name: v.name, grund: f.meldung || t('web.fehler') }));
    }
    await vorrat.vormerkEntfernen(v.nr);
    geaendert = true;
  }
  unterwegs = 0;
  netzLeisteSetzen();
  if (geaendert) eingangAuffrischen();
  return alles;
}

// Die kurze Zeile am unteren Rand (BED-04), wie nach einem Handgriff, nur ohne „Rückgängig“.
function meldungNachreichen(text) {
  const stelle = document.querySelector('.handgriff-hinweis');
  if (!stelle) return;
  clearTimeout(handgriffStand.uhr);
  handgriffStand.letzter = null;
  stelle.replaceChildren(el('span', { class: 'text', text }));
  handgriffStand.uhr = setTimeout(hinweisLeeren, HANDGRIFF_MS);
}

function hinweisLeeren() {
  clearTimeout(handgriffStand.uhr);
  handgriffStand.letzter = null;
  document.querySelector('.handgriff-hinweis')?.replaceChildren();
}

// Der Hinweis „Erledigt · Name“ mit „Rückgängig“; `nachher` stellt nach dem Zurücknehmen die Ansicht wieder her.
function hinweisZeigen(h, u, nachher, zurueck = null, satz = null) {
  const stelle = document.querySelector('.handgriff-hinweis');
  if (!stelle) return;
  clearTimeout(handgriffStand.uhr);
  handgriffStand.letzter = { h, nachher, zurueck, u: u.id };
  const knopf = el('button', { type: 'button', class: 'link', text: t('web.handgriff.rueckgaengig') });
  knopf.addEventListener('click', rueckgaengig);
  const wann = h.bis ? wannText(h.bis) : '';
  const teile = [el('span', { class: 'text', text: satz ?? fmt(t(h.vorgemerkt ? 'web.handgriff.hinweis_vorgemerkt' : h.regel ? 'web.handgriff.hinweis_filter' : 'web.handgriff.hinweis_' + h.art), { name: absender(u), wann }) }), knopf];
  stelle.replaceChildren(...teile);
  handgriffStand.uhr = setTimeout(hinweisLeeren, h.regel ? FILTER_MS : HANDGRIFF_MS);
}

async function rueckgaengig() {
  const letzter = handgriffStand.letzter;
  if (!letzter) return;
  // Solange das Zurücknehmen läuft, gibt es kein zweites.
  handgriffStand.letzter = null;
  try {
    if (letzter.h.vorgemerkt) {
      // Noch nicht nachgereicht: Der Handgriff verlässt die Warteschlange. War er schon weg, gilt der echte (siehe `nachreichen`).
      const nr = letzter.h.vorgemerkt;
      if (unterwegs === nr && nachreicht) await nachreicht.catch(() => {});  // gerade gesendet: erst abwarten, dann zurücknehmen
      if (!nachgereicht.has(nr) && await vorrat.vormerkEntfernen(nr)) {
        await vorrat.erledigtMarkieren(letzter.u, false);
        netzLeisteSetzen();
      } else if (nachgereicht.has(nr)) await senden(`/api/handgriffe/${nachgereicht.get(nr)}/zurueck`, {});
      else throw new Error('weg');
    } else await (letzter.zurueck ? letzter.zurueck() : senden(`/api/handgriffe/${letzter.h.id}/zurueck`, {}));
    hinweisLeeren();
    letzter.nachher();
  } catch (f) {
    clearTimeout(handgriffStand.uhr);
    document.querySelector('.handgriff-hinweis')?.replaceChildren(el('span', { text: f.meldung || t('web.fehler') }));
    handgriffStand.uhr = setTimeout(hinweisLeeren, HANDGRIFF_MS);
  }
}

// Dieselbe Zeile mit „Rückgängig“ außerhalb des Eingangs (#415, an der Person): `zurueck` nimmt die Handlung zurück, `nachher` lädt neu.
function rueckgaengigZeigen(satz, zurueck, nachher) {
  const stelle = document.querySelector('.handgriff-hinweis');
  if (!stelle) return;
  clearTimeout(handgriffStand.uhr);
  handgriffStand.letzter = { h: {}, nachher, zurueck };
  const knopf = el('button', { type: 'button', class: 'link', text: t('web.handgriff.rueckgaengig') });
  knopf.addEventListener('click', rueckgaengig);
  stelle.replaceChildren(el('span', { class: 'text', text: satz }), knopf);
  handgriffStand.uhr = setTimeout(hinweisLeeren, HANDGRIFF_MS);
}

// Was hinter der Karte steht, während sie gezogen wird (#783): Zeichen und Wort der Handlung, ab WISCH_PX kräftig. Die Fläche
// gibt es nur während des Ziehens; sie ist reine Anzeige, die Handlung selbst melden Hinweis und Blatt.
const WISCH_ZEICHEN = {
  erledigt: [['path', { d: 'M5 12.8 9.8 17.5 19.5 7' }]],
  spaeter: [['circle', { cx: 12, cy: 12, r: 8.5 }], ['path', { d: 'M12 7.5V12l3 2' }]],
};
function wischGrund(a, weit) {
  let grund = a.parentElement.querySelector('.wisch-grund');
  if (!weit) return grund?.remove();
  const art = weit > 0 ? 'erledigt' : 'spaeter';
  if (grund?.dataset.art !== art) {
    grund?.remove();
    grund = el('div', { class: 'wisch-grund', 'data-art': art, 'aria-hidden': 'true' },
      svgZeichnen(WISCH_ZEICHEN[art], LINIE), el('span', { text: t('web.handgriff.' + art) }));
    Object.assign(grund.style, { top: a.offsetTop + 'px', height: a.offsetHeight + 'px' });
    a.before(grund);
  }
  grund.classList.toggle('kraeftig', Math.abs(weit) >= WISCH_PX);
}

// Wischen mit Finger oder Stift: nach rechts `rechts`, nach links `links` (#213); die Zeile folgt, ein kurzer Weg bleibt
// ohne Wirkung.
function wischen(a, rechts, links) {
  // Der Pfeil zum Original liegt auf der Karte und geht mit ihr.
  const ziehen = (px) => {
    for (const teil of [a, a.parentElement.querySelector('a.original')]) if (teil) teil.style.transform = px ? `translateX(${px}px)` : '';
    wischGrund(a, px);
  };
  let start = null;
  let weit = 0;
  let gewischt = false;
  const ende = (gilt) => {
    if (start === null) return;
    start = null;
    ziehen(0);
    if (!gilt || Math.abs(weit) < WISCH_PX) return;
    gewischt = true;
    setTimeout(() => { gewischt = false; }, 400);
    (weit > 0 ? rechts : links)();
  };
  a.addEventListener('pointerdown', (e) => { if (e.pointerType !== 'mouse') { start = e.clientX; weit = 0; } });
  a.addEventListener('pointermove', (e) => {
    if (start === null) return;
    weit = e.clientX - start;
    ziehen(weit);
  });
  a.addEventListener('pointerup', () => ende(true));
  a.addEventListener('pointercancel', () => ende(false));
  a.addEventListener('click', (e) => { if (gewischt) e.preventDefault(); });
}

const sichtbareZeilen = () => [...document.querySelectorAll('.bereiche li[data-unterhaltung]')].filter((li) => li.querySelector('a.zeile')?.offsetParent);

function zeilenSprung(richtung) {
  const zeilen = sichtbareZeilen();
  const jetzt = zeilen.indexOf(document.activeElement?.closest('li[data-unterhaltung]'));
  zeilen[jetzt < 0 ? 0 : Math.min(Math.max(jetzt + richtung, 0), zeilen.length - 1)]?.querySelector('a.zeile').focus();
}

// Eine Zeile des Eingangs nimmt Handgriffe an (li.handgriff, Wischen); Erledigt blendet sie aus, die übrigen laden neu.
function zeileHandgriffe(li, u) {
  const stelle = ort();
  li.append(stelle);
  li.handgriff = async (art) => {
    if (art === 'spaeter') return spaeterBlatt(u, (angaben, ort) => zeileSpaeter(li, u, angaben, ort));
    const h = await handgriffSenden(art, u, stelle);
    if (!h) return;
    if (art === 'erledigt') {
      const zeilen = sichtbareZeilen();
      const i = zeilen.indexOf(li);
      if (li.contains(document.activeElement)) (zeilen[i + 1] ?? zeilen[i - 1])?.querySelector('a.zeile').focus();
      li.hidden = true;
    } else eingangAuffrischen();
    hinweisZeigen(h, u, () => { if (art === 'erledigt' && li.isConnected) li.hidden = false; else eingangAuffrischen(); });
  };
  wischen(li.querySelector('a.zeile'), () => li.handgriff('erledigt'), () => li.handgriff('spaeter'));
}

// Später an einer Zeile: Sie verschwindet aus ihrem Bereich; ein Fehler steht im Blatt, das dann offen bleibt.
async function zeileSpaeter(li, u, angaben, ort) {
  const h = await handgriffSenden('spaeter', u, ort, angaben);
  if (!h) return null;
  li.hidden = true;
  eingangAuffrischen();
  hinweisZeigen(h, u, () => eingangAuffrischen());
  return h;
}

// Die Leiste einer Unterhaltung: Erledigt und Später für jede (auch Gruppen, #715); mit einem Gegenüber dazu Wichtig bzw. Nicht
// mehr wichtig (#207) und, je nach Einstufung, Nicht oder Doch persönlich. `auffrischen` lädt danach den Stand vom Dienst; die Tasten rufen stelle.handgriff.
// „Nicht mehr wichtig“ nimmt den geltenden Eintrag zurück: Der Handgriff wichtig liefert ihn, ohne einen neuen anzulegen.
// `weitere`: Knöpfe, die mit „Wichtig“ und „Persönlich“ hinter dem ⋯ stehen (die Unterhaltung legt „Ich warte auf Antwort“ dazu).
function handgriffLeiste(stelle, unt, auffrischen, weitere = []) {
  stelle.handgriff = null;
  const fehler = ort();
  const vorschlag = unt.bewertung?.spaeter_bis && new Date(unt.bewertung.spaeter_bis + 'T08:00:00') > new Date() ? unt.bewertung.spaeter_bis : null;
  const bis = vorschlag;  // nur solange der Vorschlag in der Zukunft liegt, sonst das gewohnte Blatt  // Vorschlag aus der Bewertung (#294): ein Tipp legt auf diesen Tag, 8 Uhr
  const absender = einGegenueber(unt) ? [unt.wichtig ? 'nicht_mehr_wichtig' : 'wichtig', unt.persoenlich ? 'nicht_persoenlich' : 'doch_persoenlich'] : [];
  // „Aus Inbox entfernen“ steht offen, wo nichts schützt, und ist auch ohne fremdes Gegenüber da (#736).
  const entfernen = unt.art !== 'gruppe' && unt.persoenlich;
  const offen = entfernen && unt.entfernbar === 'offen' ? ['nicht_persoenlich'] : [];
  const arten = ['erledigt', 'spaeter', ...offen, ...absender.filter((a) => !offen.includes(a)),
    ...(entfernen && !offen.length && !absender.length ? ['nicht_persoenlich'] : [])];
  const knoepfe = arten.map((art) => {
    const k = el('button', { type: 'button', class: 'knapp', 'data-art': art, ...(art === 'erledigt' ? { 'data-ohne-netz': '' } : {}),
      text: art === 'spaeter' && bis ? fmt(t('web.handgriff.spaeter_bis'), { tag: tagText(bis) }) : t('web.handgriff.' + art) });
    k.addEventListener('click', () => stelle.handgriff(art));
    return k;
  });
  stelle.handgriff = async (art) => {
    if (art === 'spaeter' && bis) return leisteSpaeter(unt, { bis: ortszeit(new Date(bis + 'T08:00:00')) }, fehler, auffrischen);
    if (art === 'spaeter') return spaeterBlatt(unt, (angaben, ort) => leisteSpaeter(unt, angaben, ort, auffrischen));
    const fokus = stelle.contains(document.activeElement);
    const platz = knoepfe.indexOf(document.activeElement);
    const aufMehr = document.activeElement?.matches?.('details.mehr > summary') && stelle.contains(document.activeElement);  // das ⋯-Menü schließt beim Tipp und nimmt den Fokus
    const aufheben = art === 'nicht_mehr_wichtig';
    for (const k of knoepfe) k.disabled = true;
    let h = await handgriffSenden(aufheben ? 'wichtig' : art, unt, fehler);
    if (h && aufheben) {
      try {
        await senden(`/api/handgriffe/${h.id}/zurueck`, {});
        if (handgriffStand.letzter?.h.id === h.id) hinweisLeeren();
      } catch (f) {
        fehler.fehler(f.meldung || t('web.fehler'));
        h = null;
      }
    }
    for (const k of knoepfe) k.disabled = false;
    if (!h) return;
    if (!aufheben) hinweisZeigen(h, unt, auffrischen);
    await auffrischen();
    // Der Fokus bleibt auf demselben Knopf oder an derselben Stelle der Leiste (Wichtig wird zu Nicht mehr wichtig).
    if (aufMehr) stelle.querySelector('details.mehr > summary')?.focus();
    else if (fokus) {
      const ziel = stelle.querySelector(`[data-art="${art}"]`) ?? stelle.querySelectorAll('button')[platz] ?? stelle.querySelector('button');
      // Liegt der Knopf hinter ⋯ (zu), geht der Fokus auf ⋯.
      (ziel?.closest('details.mehr:not([open])')?.querySelector('summary') ?? ziel)?.focus();
    }
  };
  // Erledigt und Später liegen offen, die seltenen Handgriffe (Wichtig, Persönlich, Ich warte auf Antwort, Stimmt nicht) hinter ⋯
  // (#527, #715); ohne einen davon entfällt ⋯. `weitere` darf leere Stellen enthalten (Ich warte auf Antwort gibt es nicht immer).
  const vorn = 2 + offen.length;
  const selten = [...knoepfe.slice(vorn), ...weitere.filter((x) => x.matches('button') || x.querySelector('button'))];
  return stelle.replaceChildren(...(unt.spaeter?.wieder_da ? [markeWiederDa()] : []), ...knoepfe.slice(0, vorn),
    ...(selten.length ? [mehrMenue(t('web.unterhaltung.mehr'), selten)] : []), fehler);
}

async function leisteSpaeter(unt, angaben, ort, auffrischen) {
  const h = await handgriffSenden('spaeter', unt, ort, angaben);
  if (!h) return null;
  hinweisZeigen(h, unt, auffrischen);
  // Nicht abwarten (wie `zeileSpaeter`): Das Blatt schließt, sobald „Später“ gilt; sonst nähme die Taste Z bei langsamem Dienst
  // nichts an, solange es noch offen ist (#563). `auffrischen` fängt seine Fehler selbst.
  auffrischen();
  return h;
}

// ---- Später (#213) --------------------------------------------------------------------------------------------
// Das Blatt „Später · Name“: feste Zeiten in der Ortszeit des Geräts (mit Zeitzone gesendet), „Wenn bis Freitag keine
// Antwort kommt“ und eine eigene Zeit. Die Wahl führt sofort aus; Esc schließt ohne Aufruf, der Fokus kehrt zurück.

const WOCHENTAGE = ['so', 'mo', 'di', 'mi', 'do', 'fr', 'sa'];
const zwei = (n) => String(n).padStart(2, '0');
const tagBeginn = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
const tagUm = (heute, tage, stunde = 8) => new Date(heute.getFullYear(), heute.getMonth(), heute.getDate() + tage, stunde);
const markeWiederDa = () => el('span', { class: 'marke-wieder-da', text: t('web.eingang.marke_wieder_da') });

// Ortszeit mit Zeitzonenangabe, etwa 2027-01-04T08:00:00+01:00; der Dienst prüft sie (#206).
function ortszeit(d) {
  const v = -d.getTimezoneOffset();
  const zone = (v < 0 ? '-' : '+') + zwei(Math.floor(Math.abs(v) / 60)) + ':' + zwei(Math.abs(v) % 60);
  return d.getFullYear() + '-' + zwei(d.getMonth() + 1) + '-' + zwei(d.getDate()) + 'T' + zwei(d.getHours()) + ':'
    + zwei(d.getMinutes()) + ':00' + zone;
}

// „heute 18:00“, „morgen 8:00“, „Mo 8:00“ in der Sprache der Seite; weiter voraus mit dem Datum.
function wannText(iso) {
  const d = new Date(iso);
  const zeit = d.getHours() + ':' + zwei(d.getMinutes());
  const tage = Math.round((tagBeginn(d) - tagBeginn(new Date())) / 86400000);
  if (tage === 0) return fmt(t('web.spaeter.heute'), { zeit });
  if (tage === 1) return fmt(t('web.spaeter.morgen'), { zeit });
  const tag = tage > 1 && tage < 7 ? t('web.wochentag.' + WOCHENTAGE[d.getDay()])
    : d.toLocaleDateString(document.documentElement.lang || undefined, { day: 'numeric', month: 'numeric' });
  return fmt(t('web.spaeter.am'), { tag, zeit });
}

// Die festen Wahlen beim Öffnen: [Schlüssel, Zeitpunkt, nur ohne Antwort]. „Heute Abend“ entfällt ab 18:00, „Nächste
// Woche“ ist nie heute, Freitag 8:00 ist heute nur vor 8:00.
function spaeterWahlen(jetzt) {
  const heute = tagBeginn(jetzt);
  const wochentag = jetzt.getDay();
  const montag = (8 - wochentag) % 7 || 7;
  let freitag = (12 - wochentag) % 7;
  if (!freitag && jetzt >= tagUm(heute, 0)) freitag = 7;
  return [...(jetzt < tagUm(heute, 0, 18) ? [['heute_abend', tagUm(heute, 0, 18), false]] : []),
    ['morgen_frueh', tagUm(heute, 1), false], ['naechste_woche', tagUm(heute, montag), false],
    ['ohne_antwort', tagUm(heute, freitag), true]];
}

// „Wenn bis Freitag keine Antwort kommt“ nur, wenn die letzte Nachricht von mir ist; sonst gesperrt mit dem Grund.
function spaeterKnoepfe(u, waehlen) {
  const ichWarte = u.letzte?.richtung === 'ausgehend';
  return spaeterWahlen(new Date()).map(([schluessel, zeit, ohneAntwort]) => {
    const k = el('button', { type: 'button', class: 'wahl' }, el('span', { text: t('web.spaeter.' + schluessel) }));
    if (ohneAntwort && !ichWarte) {
      k.disabled = true;
      k.append(' ', el('small', { text: t('web.spaeter.ohne_antwort_grund') }));
    }
    k.addEventListener('click', () => waehlen({ bis: ortszeit(zeit), ...(ohneAntwort ? { ohne_antwort: true } : {}) }));
    return k;
  });
}

// Tag und Uhrzeit selbst: leer, vergangen oder über ein Jahr voraus erzeugt keinen Aufruf, nur den Fehler im Blatt.
function eigeneZeit(waehlen, fehler) {
  const feld = el('input', { type: 'datetime-local', name: 'zeit' });
  const form = el('form', { class: 'eigene-zeit', hidden: '' }, el('label', {}, t('web.spaeter.feld'), feld),
    el('button', { type: 'submit', class: ['knapp', 'voll'], text: t('web.spaeter.legen') }));
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const zeit = feld.value ? new Date(feld.value) : null;
    const grenze = new Date();
    grenze.setFullYear(grenze.getFullYear() + 1);
    if (!zeit || Number.isNaN(zeit.getTime()) || zeit <= new Date() || zeit > grenze) fehler.fehler(t('web.spaeter.fehler_zeit'));
    else waehlen({ bis: ortszeit(zeit) });
  });
  return form;
}

// Pfeiltasten wandern im Kreis durch die wählbaren Zeiten; Tab und Umschalt+Tab ebenso bis zur letzten bzw. ersten
// (auch wo der Browser Knöpfe sonst beim Tabben überspringt, etwa Safari).
function pfeilWahl(e, wahlen) {
  const tab = e.key === 'Tab' && !e.ctrlKey && !e.altKey && !e.metaKey;
  if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp' && !tab) return;
  const knoepfe = [...wahlen.querySelectorAll('button:not([disabled])')];
  const i = knoepfe.indexOf(document.activeElement);
  if (i < 0) return;
  const weiter = tab ? (e.shiftKey ? -1 : 1) : (e.key === 'ArrowDown' ? 1 : -1);
  if (tab && !knoepfe[i + weiter]) return;
  e.preventDefault();
  knoepfe[(i + weiter + knoepfe.length) % knoepfe.length].focus();
}

// Öffnet das Blatt; ausfuehren(angaben, fehlerOrt) sendet und liefert den Handgriff oder nichts (dann bleibt es offen).
function spaeterBlatt(u, ausfuehren) {
  if (document.querySelector('dialog[open]')) return null;
  const zurueck = document.activeElement;
  const fehler = ort();
  const d = el('dialog', { class: 'spaeter-blatt', 'aria-labelledby': 'spaeter-titel' },
    el('h2', { id: 'spaeter-titel', text: fmt(t('web.spaeter.titel'), { name: absender(u) }) }));
  let laeuft = false;
  const waehlen = async (angaben) => {
    if (laeuft) return;
    laeuft = true;
    const h = await ausfuehren(angaben, fehler);
    laeuft = false;
    if (h) d.close();
  };
  const eigen = eigeneZeit(waehlen, fehler);
  const zuEigen = el('button', { type: 'button', class: 'wahl', text: t('web.spaeter.eigene_zeit') });
  zuEigen.addEventListener('click', () => { eigen.hidden = false; eigen.querySelector('input').focus(); });
  const wahlen = el('div', { class: 'wahlen' }, ...spaeterKnoepfe(u, waehlen), zuEigen);
  d.append(wahlen, eigen, fehler,
    el('form', { method: 'dialog' }, el('button', { type: 'submit', class: 'knapp', text: t('web.handgriff.schliessen') })));
  d.addEventListener('keydown', (e) => pfeilWahl(e, wahlen));
  d.addEventListener('close', () => { d.remove(); fokusZurueck(zurueck); });
  document.body.append(d);
  d.showModal();
  wahlen.querySelector('button:not([disabled])')?.focus();
  return d;
}

// Tasten im Eingang, nicht in Eingabefeldern: E, S (#213), W (#207), N und P auf die markierte Zeile oder die offene Unterhaltung,
// Z nimmt den letzten Handgriff zurück, J und K springen zwischen den Zeilen, ? zeigt die Hilfe. S öffnet das Blatt „Später“.
const TASTEN_ARTEN = { e: 'erledigt', s: 'spaeter', w: 'wichtig', n: 'nicht_persoenlich', p: 'doch_persoenlich' };
const TASTEN_HILFE = ['e', 's', 'w', 'n', 'p', 'z', 'jk', 'hilfe'];

// Nach dem Schließen eines Blatts geht der Fokus an die Stelle davor zurück, aber nur, wenn er nicht schon woanders liegt:
// „close“ kommt erst nach dem Schließen, wer dazwischen ein Feld fokussiert hat, wird nicht zurückgeholt (#276).
function fokusZurueck(zurueck) {
  const jetzt = document.activeElement;
  if (zurueck?.isConnected && (!jetzt || jetzt === document.body || jetzt === zurueck)) zurueck.focus?.();
}

function tastenHilfe() {
  const zurueck = document.activeElement;
  const d = el('dialog', { class: 'tasten-hilfe', 'aria-labelledby': 'tasten-titel' },
    el('h2', { id: 'tasten-titel', text: t('web.handgriff.tasten') }),
    el('ul', {}, ...TASTEN_HILFE.map((x) => el('li', { text: t('web.handgriff.taste_' + x) }))),
    el('form', { method: 'dialog' }, el('button', { type: 'submit', class: 'knapp', text: t('web.handgriff.schliessen') })));
  d.addEventListener('close', () => { d.remove(); fokusZurueck(zurueck); });
  document.body.append(d);
  d.showModal();
}

function eingangTaste(e) {
  if (!document.querySelector('main.geteilt:not(.setup)') || e.ctrlKey || e.metaKey || e.altKey || document.querySelector('dialog[open]')
    || e.target.closest?.('input, textarea, select, [contenteditable]')) return;
  const taste = e.key.toLowerCase();
  if (TASTEN_ARTEN[taste]) {
    const zeile = document.activeElement?.closest('.bereiche li[data-unterhaltung]');
    (zeile?.handgriff ?? document.querySelector('.detail .handgriffe')?.handgriff)?.(TASTEN_ARTEN[taste]);
  } else if (taste === 'z') rueckgaengig();
  else if (taste === 'j' || taste === 'k') zeilenSprung(taste === 'j' ? 1 : -1);
  else if (taste === '?') tastenHilfe();
  else return;
  e.preventDefault();
}
document.addEventListener('keydown', eingangTaste);

// ---- Eingang in Bereichen (#191) -------------------------------------------------------------------------------
// Die Inbox zeigt nur Persönliches (#716): kein Band, keine Sammelzeile für Meldungen und Rundschreiben.

const NAMEN_HOECHSTENS = 3;
const BEREICH_HOECHSTENS = 200;

const absender = (u) => { const b = u.gegenueber || u.beteiligte.find((x) => !x.eigen); return b ? nameVon(b) : u.titel; };

// „A, B, C und 4 weitere“: die ersten Absender einer gesammelten Zeile, jeder einmal.
function absenderNamen(liste) {
  const namen = [...new Set(liste.map(absender).filter(Boolean))];
  const erste = namen.slice(0, NAMEN_HOECHSTENS).join(', ');
  const rest = namen.length - NAMEN_HOECHSTENS;
  return rest > 0 ? fmt(t('web.eingang.weitere'), { namen: erste, n: rest }) : erste;
}

function ueberschrift(text, zahl) {
  return el('h2', { class: 'abschnitt' }, el('span', { text }), ...(zahl === undefined ? [] : [el('span', { class: 'anzahl', text: String(zahl) })]));
}

// Die Zeile „Später“ (#213): bei genau einer „Name · wann“, sonst die Namen; ein Tipp öffnet den Bereich.
function spaeterSammelZeile(b, oeffnen) {
  const liste = b.spaeter.unterhaltungen;
  const namen = b.spaeter.zahl === 1 && liste.length
    ? fmt(t('web.eingang.spaeter_eine'), { name: absender(liste[0]), wann: wannText(liste[0].spaeter.bis) }) : absenderNamen(liste);
  const knopf = el('button', { type: 'button', class: 'sammel', 'data-bereich': 'spaeter' },
    el('span', { class: 'inhalt' }, el('b', { text: t('web.eingang.bereich_spaeter') }), el('span', { class: 'namen', text: namen })),
    el('span', { class: 'anzahl', text: String(b.spaeter.zahl) }));
  knopf.addEventListener('click', () => oeffnen('spaeter'));
  return knopf;
}

// Zeile unten in „Gesammelt“ (#448): Titel, Namen und Zahl; ein Tipp öffnet den Bereich.
function gesammeltZeile(name, titel, g, oeffnen) {
  const knopf = el('button', { type: 'button', class: 'sammel', 'data-bereich': name },
    el('span', { class: 'inhalt' }, el('b', { text: titel }), el('span', { class: 'namen', text: absenderNamen(g.unterhaltungen) })),
    el('span', { class: 'anzahl', text: String(g.zahl) }));
  knopf.addEventListener('click', () => oeffnen(name));
  return knopf;
}

// Ganz am Ende beider Ansichten (#448): Erledigt und Später.
function gesammeltBlock(b, oeffnen) {
  const zeilen = [];
  if (b.erledigt?.zahl) zeilen.push(gesammeltZeile('erledigt', t('web.eingang.gruppe_erledigt'), b.erledigt, oeffnen));
  if (b.spaeter?.zahl) zeilen.push(spaeterSammelZeile(b, oeffnen));
  return zeilen.length ? [ueberschrift(t('web.eingang.gesammelt')), ...zeilen] : [];
}

// Eingang nach Dringlichkeit (#293, Entwurf A): Braucht dich, Antworten auf deine Nachrichten, Zur Kenntnis als
// Sammelzeile; was Claude noch nicht gelesen hat, darunter.
const ORDNUNG = ['neueste', 'braucht_dich', 'antworten', 'zur_kenntnis', 'uebrige'];

function zurKenntnisZeile(b, oeffnen) {
  const g = b.ordnung.zur_kenntnis;
  const satz = g.beispiele.length ? fmt(t('web.eingang.zur_kenntnis_satz'), { texte: g.beispiele.join('; ') }) : absenderNamen(g.unterhaltungen);
  const knopf = el('button', { type: 'button', class: ['sammel', 'satz'], 'data-bereich': 'zur_kenntnis' },
    el('span', { class: 'inhalt' }, el('b', { text: `${t('web.eingang.gruppe_zur_kenntnis')} · ${g.zahl}` }), el('span', { class: 'namen', text: satz })));
  knopf.addEventListener('click', () => oeffnen('zur_kenntnis'));
  return knopf;
}

function uebersichtNachDringlichkeit(b, oeffnen) {
  const teile = [];
  const gruppe = (name) => {
    const g = b.ordnung[name];
    if (!g.zahl) return;
    teile.push(ueberschrift(t('web.eingang.gruppe_' + name), g.zahl), el('ul', { class: 'eingang' }, ...g.unterhaltungen.map(zeile)));
    if (g.zahl > g.unterhaltungen.length) {
      const mehr = el('button', { type: 'button', class: 'mehr', 'data-bereich': name, text: t('web.eingang.mehr') });
      mehr.addEventListener('click', () => oeffnen(name));
      teile.push(mehr);
    }
  };
  gruppe('braucht_dich');
  gruppe('antworten');
  if (b.ordnung.zur_kenntnis.zahl) teile.push(zurKenntnisZeile(b, oeffnen));
  gruppe('uebrige');
  teile.push(...gesammeltBlock(b, oeffnen));
  return teile.length ? teile : [leerstelle(t('web.eingang.leer'))];
}

// „Neueste zuerst“ (#357): eine Liste nach Zeit, die Einordnung steht als Marke an der Zeile.
function uebersichtNeueste(b, oeffnen) {
  const g = b.ordnung.neueste;
  const teile = g.unterhaltungen.length ? [el('ul', { class: 'eingang' }, ...g.unterhaltungen.map(zeile))] : [];
  if (g.zahl > g.unterhaltungen.length) {
    const mehr = el('button', { type: 'button', class: 'mehr', 'data-bereich': 'neueste', text: t('web.eingang.mehr') });
    mehr.addEventListener('click', () => oeffnen('neueste'));
    teile.push(mehr);
  }
  teile.push(...gesammeltBlock(b, oeffnen));
  return teile.length ? teile : [leerstelle(t('web.eingang.leer'))];
}

// Die gewählte Ansicht des Eingangs bleibt gemerkt; Vorgabe „Neueste zuerst“.
const ANSICHTEN = ['neueste', 'dringlichkeit'];
const ansichtLesen = () => { try { const a = localStorage.getItem('eingang_ansicht'); return ANSICHTEN.includes(a) ? a : 'neueste'; } catch { return 'neueste'; } };
const ansichtMerken = (a) => { try { localStorage.setItem('eingang_ansicht', a); } catch { /* ohne Speicher gilt sie nur für diese Sitzung */ } };

function uebersicht(b, oeffnen, ansicht = 'neueste') {
  return ansicht === 'neueste' ? uebersichtNeueste(b, oeffnen) : uebersichtNachDringlichkeit(b, oeffnen);
}

// Der Bereich „Erledigt“ (#448): abgehakte Unterhaltungen mit „Zurückholen“.
function erledigtOffen(b, zurueckKnopf, neu) {
  const g = b.erledigt ?? { zahl: 0, unterhaltungen: [] };
  const teile = [zurueckKnopf, el('h2', { class: 'bereich-titel', tabindex: '-1', text: t('web.eingang.gruppe_erledigt') }),
    el('p', { class: 'klein', text: t('web.eingang.erledigt_erklaerung') })];
  const ul = el('ul', { class: 'eingang' });
  for (const u of g.unterhaltungen) {
    const li = zeile(u);
    const fehler = ort();
    const holen = el('button', { type: 'button', class: 'knapp', 'data-art': 'zurueckholen', text: t('web.eingang.zurueckholen') });
    holen.addEventListener('click', async () => {
      holen.disabled = true;
      try {
        await senden(`/api/unterhaltungen/${u.id}/erledigt`, { erledigt: false });
        neu();
      } catch (f) {
        holen.disabled = false;
        fehler.fehler(f.meldung || t('web.fehler'));
      }
    });
    li.append(holen, fehler);
    ul.append(li);
  }
  teile.push(ul);
  if (!g.zahl) teile.push(leerstelle(t('web.eingang.erledigt_leer')));
  return teile;
}

function bereichOffen(b, name, zurueck, neu) {
  const knopf = el('button', { type: 'button', class: 'bereich-zurueck', text: '‹ ' + t('web.eingang.zurueck') });
  knopf.addEventListener('click', zurueck);
  if (name === 'erledigt') return erledigtOffen(b, knopf, neu);
  const nachDringlichkeit = ORDNUNG.includes(name);
  const titel = nachDringlichkeit ? t(name === 'neueste' ? 'web.eingang.ansicht_neueste' : 'web.eingang.gruppe_' + name) : t('web.eingang.bereich_' + name);
  const g = (nachDringlichkeit ? b.ordnung[name] : b[name]) ?? { zahl: 0, unterhaltungen: [] };
  const teile = [knopf, el('h2', { class: 'bereich-titel', tabindex: '-1', text: titel }),
    el('ul', { class: 'eingang' }, ...g.unterhaltungen.map(name === 'spaeter' ? spaeterZeile : zeile))];
  if (!g.zahl) teile.push(leerstelle(t('web.eingang.leer')));
  return teile;
}

// Eine zurückgestellte Unterhaltung im Bereich „Später“ (#213): dazu „Später · Name · wann“ und der Knopf „Zurückholen“
// (#222): Er nimmt das Später sofort zurück; „Rückgängig“ im Hinweis stellt dieselbe Zeit wieder her.
function spaeterZeile(u) {
  const li = zeile(u);
  li.querySelector('.inhalt').append(el('p', { class: 'spaeter-zeit',
    text: fmt(t('web.eingang.spaeter_zeile'), { name: absender(u), wann: wannText(u.spaeter.bis) }) }));
  const stelle = ort();
  const knopf = el('button', { type: 'button', class: ['knapp', 'zurueckholen'], text: t('web.handgriff.zurueckholen') });
  knopf.addEventListener('click', async () => {
    knopf.disabled = true;
    stelle.leeren();
    try {
      await senden(`/api/handgriffe/${u.spaeter.handgriff}/zurueck`, {});
    } catch (f) {
      stelle.fehler(f.meldung || t('web.fehler'));
      knopf.disabled = false;
      return;
    }
    li.hidden = true;
    eingangAuffrischen();
    const erneut = { art: 'spaeter', bis: u.spaeter.bis, ...(u.spaeter.ohne_antwort ? { ohne_antwort: true } : {}) };
    hinweisZeigen({ art: 'zurueckgeholt' }, u, () => eingangAuffrischen(), () => senden(`/api/unterhaltungen/${u.id}/handgriff`, erneut));
  });
  li.classList.add('mit-zurueck');
  li.append(el('div', { class: 'spaeter-fuss' }, knopf, stelle));
  return li;
}

// Alle, die auf dich warten (#/eingang/wartet, etwa von „Heute“), abschnittweise.
function wartendeListe(filter, fehler) {
  const liste = el('ul', { class: 'eingang' });
  const leer = versteckt(leerstelle(t('web.eingang.leer')));
  const mehr = el('button', { type: 'button', class: 'mehr', text: t('web.eingang.mehr'), hidden: '' });
  const laden = blaettern(liste, mehr, fehler, () => { const q = eingangFilter(filter); q.set('wartet', '1'); return q; }, zeile,
    () => { leer.hidden = liste.children.length > 0; });
  return { teile: [ueberschrift(t('web.eingang.bereich_wartet')), liste, leer, mehr], laden: () => laden(true) };
}

// Filter und geöffneter Bereich liegen außerhalb der Seite und gelten beim Rückweg weiter (#99).
let eingangStand = null;

// Oben in der Inbox (#421): Sicherheitsmeldungen (früher auf Heute) und die Karte „Heute dran“ (#576), bei jedem Laden neu berechnet.
// `dranNeu` holt nur die Karte neu, etwa nach Erledigt (#714); scheitert das, bleibt die bisherige stehen.
function eingangOben() {
  const hinweise = hinweisKarten();
  const karte = el('div', {});
  const gezeigt = new Set();
  const dranZeigen = (dran) => {
    if (dran.status === 'fulfilled') karte.replaceChildren(...(dran.value.heute_dran.zeilen.length ? [heuteDranKarte(dran.value.heute_dran)] : []));
  };
  Promise.allSettled([holen('/api/meldungen'), holen('/api/heute-dran')]).then(([meldungen, dran]) => {
    if (!karte.isConnected && !hinweise.wurzel.isConnected) return;
    if (meldungen.status === 'fulfilled') meldungenZeigen(meldungen.value, hinweise, gezeigt);
    dranZeigen(dran);
  });
  const wurzel = el('div', { class: 'eingang-oben' }, hinweise.wurzel, karte);
  wurzel.dranNeu = () => Promise.allSettled([holen('/api/heute-dran')]).then(([dran]) => { if (karte.isConnected) dranZeigen(dran); });
  return wurzel;
}

function seiteEingang(vorfilter = '') {
  const stand = rueckkehr && eingangStand?.vorfilter === vorfilter ? eingangStand : { vorfilter, filter: { kanal: '', tage: '' }, offen: '', ansicht: ansichtLesen() };
  eingangStand = stand;
  const { filter } = stand;
  const fehler = ort();
  const inhalt = el('div', { class: 'bereiche' });
  const wartende = vorfilter === 'wartet' ? wartendeListe(filter, fehler) : null;
  if (wartende) inhalt.append(...wartende.teile);
  let nummer = 0;

  async function neu() {
    if (wartende) return wartende.laden();
    const mein = ++nummer;
    const q = eingangFilter(filter);
    q.set('anzahl', String(stand.offen ? BEREICH_HOECHSTENS : ABSCHNITT));
    try {
      const b = await holen('/api/eingang/bereiche?' + q);
      if (mein !== nummer) return;
      fehler.leeren();
      inhalt.replaceChildren(...(stand.offen ? bereichOffen(b, stand.offen, zurueck, neu) : uebersicht(b, oeffnen, stand.ansicht)));
      const geteilt = inhalt.closest('.geteilt');
      if (geteilt) vorschauZeigen(geteilt);
    } catch {
      if (mein === nummer) fehler.fehler(t('web.fehler'));
    }
  }
  async function oeffnen(name) {
    stand.offen = name;
    await neu();
    inhalt.querySelector('.bereich-titel')?.focus();
  }
  async function zurueck() {
    const war = stand.offen;
    stand.offen = '';
    await neu();
    inhalt.querySelector(`[data-bereich="${war}"]`)?.focus();
  }
  eingangAuffrischen = () => { oben?.dranNeu(); return neu(); };  // nach einem Handgriff auch „Heute dran“ (#714)
  frischAn(inhalt, neu);

  const auswahl = (name, bezeichnung, optionen) => {
    const f = el('select', { class: 'chip', 'aria-label': bezeichnung },
      ...optionen.map(([wert, text]) => el('option', { value: wert, text })));
    f.value = filter[name];
    f.addEventListener('change', () => {
      filter[name] = f.value;
      neu();
    });
    return f;
  };
  const umschalter = el('div', { class: 'ansicht', role: 'group', 'aria-label': t('web.eingang.ansicht') },
    ...ANSICHTEN.map((a) => {
      const knopf = el('button', { type: 'button', 'data-ansicht': a, 'aria-pressed': String(stand.ansicht === a), text: t('web.eingang.ansicht_' + a) });
      knopf.addEventListener('click', () => {
        stand.ansicht = a;
        stand.offen = '';
        ansichtMerken(a);
        for (const k of umschalter.children) k.setAttribute('aria-pressed', String(k.dataset.ansicht === a));
        neu();
      });
      return knopf;
    }));
  neu();
  const oben = vorfilter ? null : eingangOben();
  // Die Reihenfolge liegt hinter dem Filter-Knopf (#584, #622), nicht als Umschaltung über der Liste.
  const panel = el('div', { class: 'filter', id: 'eingang-filter', hidden: !(filter.kanal || filter.tage) },
    ...(wartende ? [] : [umschalter]),
    auswahl('kanal', t('web.eingang.alle_kanaele'),
      [['', t('web.eingang.alle_kanaele')], ...KANAELE.map((k) => [k, t('web.kanal.' + k)])]),
    auswahl('tage', t('web.eingang.zeitraum'),
      ZEITRAEUME.map(([wert, name]) => [wert, t('web.eingang.zeitraum' + name)])));
  // Der Filter steht hinter einem Knopf oben rechts (#550); ein gesetzter Filter bleibt am Knopf sichtbar (data-aktiv).
  const filterKnopf = el('button', { type: 'button', class: 'filter-knopf', 'aria-label': t('web.eingang.filter'), title: t('web.eingang.filter'),
    'aria-expanded': String(!!(filter.kanal || filter.tage)), 'aria-controls': 'eingang-filter' }, svgZeichnen([['path', { d: 'M4 6h16M7 12h10M10 18h4' }]], LINIE));
  const aktivMerken = () => { if (filter.kanal || filter.tage) filterKnopf.dataset.aktiv = '1'; else delete filterKnopf.dataset.aktiv; };
  aktivMerken();
  filterKnopf.addEventListener('click', () => {
    panel.hidden = !panel.hidden;
    filterKnopf.setAttribute('aria-expanded', String(!panel.hidden));
  });
  panel.addEventListener('change', aktivMerken);
  return el('div', { class: 'eingang-seite' },
    el('div', { class: 'eingang-kopf' }, el('h1', { text: t('web.nav.eingang') }), filterKnopf),
    ...(oben ? [oben] : []), panel,
    fehler, inhalt);
}

// ---- Unterhaltung ---------------------------------------------------------------------------------------------

const NACHRICHTEN_ABSCHNITT = 30;
const ORIGINAL_SCHEMATA = ['https:', 'message:', 'whatsapp:', 'sgnl:', 'imessage:', 'linkedin:'];

function nachrichtZeit(iso) {
  const sprache = document.documentElement.lang || undefined;
  const d = new Date(iso);
  const heute = new Date().toDateString() === d.toDateString();
  const tag = heute ? new Intl.RelativeTimeFormat(sprache, { numeric: 'auto' }).format(0, 'day')
    : d.toLocaleDateString(sprache, { day: 'numeric', month: 'short' });
  return tag + ', ' + d.toLocaleTimeString(sprache, { hour: '2-digit', minute: '2-digit' });
}

// Verweise in die Original-App nur mit bekanntem Schema; alles andere (etwa javascript:) wird nie zum Link.
function originalAdresse(adresse) {
  try {
    return ORIGINAL_SCHEMATA.includes(new URL(adresse).protocol) ? adresse : '';
  } catch {
    return '';
  }
}
// ---- Personen und Person (Paket 4d) ---------------------------------------------------------------------------

const fmt = (text, werte) => text.replace(/\{(\w+)\}/g, (_, k) => werte[k]);

function wann(iso) {
  const sprache = document.documentElement.lang || undefined;
  const d = new Date(iso);
  const tage = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 86400000);
  if (tage <= 1) return new Intl.RelativeTimeFormat(sprache, { numeric: 'auto' }).format(-Math.max(tage, 0), 'day');
  if (tage < 7) return d.toLocaleDateString(sprache, { weekday: 'long' });
  return d.toLocaleDateString(sprache, { day: 'numeric', month: 'short' });
}

const kennungName = (art) => (art === 'telefon' ? t('web.kennung.telefon') : t('web.kanal.' + art));
const kanalNamen = (liste) => liste.map((k) => t('web.kanal.' + k)).join(', ');

// Ein Leseabruf bis zur Antwort samt Inhalt, höchstens FRIST_ANFRAGE (#435). Eine Antwort des Dienstes heißt: das Netz ist da.
// Seine Fehler tragen `dienst`; alles andere (kein Netz, Frist um, Webserver ohne Dienst) ist ein Netzfehler.
async function lesen(pfad) {
  const antwort = await messen(pfad, { signal: AbortSignal.timeout(FRIST_ANFRAGE) });
  // 502 bis 504 kommen vom Webserver, nicht vom Dienst: wie ein Netzfehler, kein Beleg, dass er wieder antwortet.
  const dienst = antwort.status < 502 || antwort.status > 504;
  if (ohneNetz && dienst) netzDa();
  if (!antwort.ok) {
    if (await abgemeldet(antwort)) abmeldenAufDiesemGeraet();
    throw Object.assign(new Error(String(antwort.status)), { dienst });
  }
  return antwort.json();
}

// Ob ein Abruf binnen `ms` fertig ist, gelungen oder nicht; er läuft so oder so weiter (#435, wie `answerSoon` in Kotoba).
function rechtzeitig(abruf, ms) {
  let uhr;
  const frist = new Promise((fertig) => { uhr = setTimeout(() => fertig(false), ms); });
  return Promise.race([abruf.then(() => true, () => true), frist]).finally(() => clearTimeout(uhr));
}

async function holen(pfad) {
  const daten = await holenRoh(pfad);
  namenMerken(daten);
  return daten;
}
async function holenRoh(pfad) {
  const abruf = lesen(pfad);
  abruf.catch(() => {});  // scheitert er erst, nachdem der Vorrat zählte, wartet niemand mehr auf ihn
  // Ohne Netz nur GEDULD lang, dann der Vorrat (#391). Der Abruf läuft weiter: Antwortet der Dienst später, ist die App
  // wieder am Netz (#435); vorher brach die Frist ihn ab, und ein langsamer Dienst holte die App nie zurück.
  if (ohneNetz && !(await rechtzeitig(abruf, GEDULD))) {
    const daten = await vorrat.lesen(pfad);
    if (daten) return daten;
  }
  try {
    return await abruf;
  } catch (f) {
    // Nur bei einem Netzfehler, nie bei einer Antwort des Dienstes: dieselbe Antwort aus dem Vorrat, wo es sie gibt (#57).
    // Ohne Vorrat (kein Stand) bleibt es beim Fehler. Gibt es einen, nur nicht für diese Anfrage (etwa in Setup), bleibt der
    // Fehler stehen, und die App klärt, ob das Netz weg ist: Sonst fragte niemand nach, und die Seite holte nie etwas nach (#521).
    if (f.dienst) throw f;
    const daten = await vorrat.lesen(pfad);
    if (!daten) {
      if (await vorrat.meta()) netzVerdacht();
      throw f;
    }
    netzWeg();
    return daten;
  }
}

// ---- Vorrat auf dem Gerät (#57): Abgleich, Löschregeln, ohne Netz ----------------------------------------------

let ohneNetz = false;
// Verbindung wie in Hennings erprobten Web-Apps (#391, #435): Ein Leseabruf gilt nach FRIST_ANFRAGE samt Inhalt als gescheitert
// (Kotoba). Beim Start (FRIST_START) und ohne Netz (GEDULD) wartet die Seite nur kurz und nimmt dann den Vorrat; der Abruf läuft
// weiter, und eine späte Antwort holt die App wieder ans Netz (Kotoba). Ohne Netz fragt sie alle PRUEF_TAKT nach, solange die
// Seite sichtbar ist (Gregor), und sofort, wenn die Person zu ihr zurückkehrt. Zurück ans Netz nur mit einer Antwort des Dienstes,
// nie auf das Ereignis `online` allein: Das meldet nur eine Netzschnittstelle, keinen erreichbaren Dienst (Gregor).
const FRIST_START = 4000;
const GEDULD = 2000;
const FRIST_ANFRAGE = 10000;
const PRUEF_TAKT = 15000;
let pruefUhr;
let pruefLaeuft = false;
let abmeldend = false; // vom Löschen vor dem Abmelden bis zur Antwort: kein Abgleich legt den Vorrat neu an
const SPERRBAR = '#app button.knapp:not(.zahl), #app button.knopf, #app button.schalter';

// Die eine Prüfstelle für Abgleich und Lesen: Nur 401 mit JSON `fehler: anmeldung` heißt abgemeldet. Netzfehler, 5xx,
// Umleitung, eine fremde Seite oder 401 in anderer Form löschen nie.
async function abgemeldet(antwort) {
  if (antwort.status !== 401 || antwort.redirected || !(antwort.headers.get('Content-Type') || '').startsWith('application/json')) return false;
  return (await antwort.clone().json().catch(() => ({}))).fehler === 'anmeldung';
}

async function abmeldenAufDiesemGeraet() {
  // Mehrere Abrufe können gleichzeitig mit 401 antworten (Firefox liefert sie nacheinander): nur der erste meldet ab und setzt
  // die Adresse; ein späterer würde sonst einen Wechsel der Person (etwa zu „erstes Gerät“) auf die Anmeldung zurückstellen.
  const war = angemeldet;
  angemeldet = false;
  // Die Antwort des Dienstes belegt das Netz: kein „Ohne Netz“ und keine Nachfrage mehr über der Anmeldung (#435).
  ohneNetz = false;
  clearTimeout(pruefUhr);
  pruefUhr = undefined;
  leisteLeeren('netz');
  await Promise.all([vorrat.loeschen(), vorrat.vormerkLeeren()]).catch(() => {});
  if (!war) return;
  history.replaceState(null, '', '#/anmelden');
  zeigen();
}

function sperrenAlle() {
  for (const b of document.querySelectorAll(SPERRBAR)) if (!b.closest('[data-ohne-netz]')) sperren(b);
}

async function netzWeg() {
  if (ohneNetz) return;
  ohneNetz = true;
  notiere('netz', { z: 'weg' });
  pruefenPlanen();
  sperrenAlle();
  netzLeisteSetzen();
}

// Ein einzelner gescheiterter Abruf (etwa beim Neustart des Dienstes) sperrt noch nichts: erst wenn kurz danach auch der
// Stand-Zähler nicht antwortet, gilt die App als ohne Netz (#521).
let verdacht = false;
async function netzVerdacht() {
  if (ohneNetz || verdacht) return;
  verdacht = true;
  try {
    await new Promise((weiter) => setTimeout(weiter, 1000));
    const { status } = await messen('/api/stand', { signal: AbortSignal.timeout(FRIST_ANFRAGE) });
    if (status >= 502 && status <= 504) netzWeg();  // vom Webserver, nicht vom Dienst (wie in `lesen`)
  } catch {
    if (angemeldet) netzWeg();
  } finally {
    verdacht = false;
  }
}

// Die Zeile „Ohne Netz · Stand von …“, dazu die Zahl der vorgemerkten Handgriffe (#503).
async function netzLeisteSetzen() {
  if (!ohneNetz) return;
  const [m, n] = await Promise.all([vorrat.meta(), vorrat.vormerkZahl()]);
  if (ohneNetz) leisteSetzen('netz', { text: fmt(t('web.hinweis.ohne_netz'), { zeit: m ? nachrichtZeit(m.zeit) : '' }) + (n ? ' · ' + fmt(t('web.hinweis.vorgemerkt_zahl'), { n }) : '') });
}

function netzDa() {
  // Meldet das Gerät selbst kein Netz, stammt die Antwort von einer Anfrage davor: weiter ohne Netz (Gregor #3788).
  if (navigator.onLine === false) return;
  ohneNetz = false;
  notiere('netz', { z: 'da' });
  clearTimeout(pruefUhr);
  pruefUhr = undefined;
  leisteLeeren('netz');
  for (const b of document.querySelectorAll('#app [data-gesperrt]')) entsperren(b);
  nachreichen().then((alles) => alles && abgleichen());
  document.querySelector('main.setup')?.wiederDa();
}

// Ohne Netz im Takt nachfragen, ob der Dienst wieder antwortet (#435): Bei schwachem oder gefiltertem Netz kommt das Ereignis
// `online` oft nie, und die Person soll nicht neu laden müssen. Eine verborgene Seite fragt nicht; sie prüft beim Zurückkehren.
function pruefenPlanen() {
  if (pruefUhr || !ohneNetz) return;
  pruefUhr = setTimeout(() => {
    pruefUhr = undefined;
    if (document.visibilityState === 'visible') pruefen();
  }, PRUEF_TAKT);
}

async function pruefen() {
  if (!ohneNetz || pruefLaeuft) return;
  pruefLaeuft = true;
  try {
    // Klein und nur lesend: der Stand-Zähler. Nur eine gelungene Antwort holt die App ans Netz.
    const antwort = await messen('/api/stand', { signal: AbortSignal.timeout(FRIST_ANFRAGE) });
    if (await abgemeldet(antwort)) return abmeldenAufDiesemGeraet();
    if (antwort.ok && ohneNetz) netzDa();
  } catch {
    // weiter ohne Netz
  } finally {
    pruefLaeuft = false;
  }
  pruefenPlanen();
}

// Im Hintergrund: gleicher Stand ändert nur den Zeitpunkt, ein Schnappschuss ersetzt den Vorrat ganz oder gar nicht.
async function abgleichen() {
  if (abmeldend) return;
  const seit = vorrat.jetzigeEpoche();
  const m = await vorrat.meta();
  let antwort;
  try {
    // Ein Vorrat in anderer Form (#58) wird ganz neu geladen: ohne `stand` kommt immer der Schnappschuss.
    antwort = await messen('/api/vorrat' + (m?.format === vorrat.FORMAT ? '?stand=' + encodeURIComponent(m.stand) : ''));
  } catch {
    // Wie bei jedem einzelnen Fehlschlag (#521): erst der Stand-Zähler entscheidet. Fiel der Abgleich in den Neustart des Dienstes,
    // sperrte die App sonst alle Knöpfe bis zur nächsten Nachfrage 15 s später (#494).
    return netzVerdacht();
  }
  if (ohneNetz) netzDa();
  if (await abgemeldet(antwort)) return abmeldenAufDiesemGeraet();
  if (!antwort.ok || antwort.redirected) return;
  try {
    const s = await antwort.json();
    const jetzt = new Date().toISOString();
    // Abgemeldet oder gelöscht, während die Antwort unterwegs war: verwerfen (Löschregeln).
    if (!angemeldet || abmeldend || seit !== vorrat.jetzigeEpoche()) return;
    if (s.unveraendert && m && s.stand === m.stand) await vorrat.bestaetigen(jetzt);
    else if (!(await vorrat.ersetzen(s, jetzt, seit))) return;
  } catch {
    return;  // zerschnitten, fremder Inhalt oder abgebrochene Transaktion: der alte Vorrat bleibt
  }
  if (!m) navigator.storage?.persist?.().catch(() => {});  // nur ein Zusatz; die Einstellungen zeigen das Ergebnis
  document.querySelector('.vorrat-karte')?.zeigen?.();
}

// ---- Ungespeicherte Eingabe (#440, PWA-04, Vorbild Paula `eingabeOffen`): Der Hinweis „Neue Version“ und ein Neuladen ohne Tipp warten,
// solange in einem Feld Text steht, den die Person selbst eingetippt hat (Vorbelegtes zählt nicht; Suchfelder auch nicht: dort geht
// nichts verloren), oder ein Fenster offen ist (BED-02). Dieser Hörer steht vor dem Start der Version, damit er zuerst läuft.
const getippteFelder = new Set();
document.addEventListener('input', (e) => { if (e.target instanceof HTMLElement && e.target.matches(FELD_ART)) getippteFelder.add(e.target); }, true);
function eingabeOffen() {
  if (document.querySelector('dialog[open]')) return true;
  for (const f of getippteFelder) {
    if (!f.isConnected) getippteFelder.delete(f);
    else if (String(f.value ?? f.textContent).trim()) return true;
  }
  return false;
}

// ---- Daten auffrischen bei Rückkehr und im Takt (#437, Vorbild Frieda `reiseStandFragen`, Paula `frisch`/`mindestStand`) ----------
// Die Seite fragt nur den Stand-Zähler des Dienstes (klein, `no-store`); hat er sich geändert, laden die offenen Ansichten und der
// Vorrat neu, ohne Neuladen. Anlass: Rückkehr (`visibilitychange`, `pageshow`) und alle FRISCH_TAKT, nur bei sichtbarer Seite mit
// Netz, höchstens einmal je FRISCH_ABSTAND. Eine ältere Antwort (kleinerer Stand) zählt nie, eine zweite Frage läuft nie neben der ersten.
// Wer gerade tippt (Feld mit Inhalt oder im Fokus), wird nicht gestört: Die Auffrischung wartet und kommt beim nächsten Anlass.
const FRISCH_TAKT = 5 * 60 * 1000;
const FRISCH_ABSTAND = 60 * 1000;
const FRISCH_FELDER = ['textarea', 'input:not([type=checkbox]):not([type=radio]):not([type=button]):not([type=submit]):not([type=hidden])', '[contenteditable=true]'];
const FELD_ART = 'textarea, input:not([type=checkbox]):not([type=radio]):not([type=button]):not([type=submit]):not([type=hidden]):not([type=search]), [contenteditable=true]';
let frischHaken = [];      // [{ wurzel, lade }]: offene Ansichten, die sich neu laden lassen (`frischAn`)
let frischStand = null;    // zuletzt gesehener Stand; null, bis die erste Antwort da ist
let frischZuletzt = 0;
let frischLaeuft = false;

// Eine Ansicht meldet sich an: `lade` holt ihre Daten neu und lässt Eingaben und Auswahl stehen. Verschwindet `wurzel`, entfällt sie.
function frischAn(wurzel, lade) {
  // Eine Seite meldet ihre Teile an, bevor sie im Dokument stehen: gelöscht wird erst beim Auffrischen, hier nur bei Überfüllung.
  frischHaken = frischHaken.filter((h) => h.wurzel !== wurzel && (frischHaken.length < 50 || h.wurzel.isConnected));
  frischHaken.push({ wurzel, lade });
}

function frischGetippt() {
  return [...document.querySelectorAll(FRISCH_FELDER.join(','))].some((f) => f.closest('#app') && (f === document.activeElement || (f.value ?? f.textContent)));
}

async function frischStandHolen() {
  const antwort = await messen('/api/stand', { cache: 'no-store', signal: AbortSignal.timeout(FRIST_ANFRAGE) });
  if (await abgemeldet(antwort)) { abmeldenAufDiesemGeraet(); return null; }
  if (!antwort.ok || antwort.redirected) return null;
  const stand = (await antwort.json()).stand;
  return Number.isInteger(stand) ? stand : null;
}

async function frischFragen(sofort = false) {
  if (frischLaeuft || (nachreicht && !sofort) || !angemeldet || abmeldend || ohneNetz || document.visibilityState !== 'visible' || navigator.onLine === false) return;
  if (!sofort && Date.now() - frischZuletzt < FRISCH_ABSTAND) return;
  frischLaeuft = true;
  frischZuletzt = Date.now();
  try {
    if (await vorrat.vormerkZahl()) await nachreichen();  // Reste nach 5xx oder Netzfehler: beim nächsten Anlass noch einmal (#503)
    const stand = await frischStandHolen();
    if (stand === null || (frischStand !== null && stand < frischStand)) return;  // keine Antwort oder eine ältere
    if (frischStand === null) { frischStand = stand; return; }
    if (stand === frischStand || frischGetippt()) return;  // gleicher Stand; oder Eingabe läuft: beim nächsten Anlass noch einmal
    const hoehe = [window.scrollY, ...[...document.querySelectorAll('.detail, .eingang-seite')].map((e) => e.scrollTop)];
    frischHaken = frischHaken.filter((h) => h.wurzel.isConnected);
    await Promise.allSettled([abgleichen(), ...frischHaken.map((h) => h.lade())]);
    window.scrollTo(0, hoehe[0]);
    document.querySelectorAll('.detail, .eingang-seite').forEach((e, i) => { e.scrollTop = hoehe[i + 1] ?? e.scrollTop; });
    // Das Auffrischen selbst kann den Stand ändern (ein geöffneter Vorgang setzt seine Lesemarke): was danach gilt, ist die Grundlage,
    // sonst frischte jede Rückkehr dieselbe Ansicht noch einmal auf.
    const danach = await frischStandHolen().catch(() => null);
    frischStand = danach !== null && danach > stand ? danach : stand;
  } catch {
    // still: der nächste Anlass fragt wieder (Paula `still`)
  } finally {
    frischLaeuft = false;
  }
}

function frischStarten() {
  document.addEventListener('visibilitychange', () => frischFragen());
  addEventListener('pageshow', () => frischFragen());
  setInterval(() => frischFragen(), FRISCH_TAKT);
  frischFragen(true);  // die Grundlage: der Stand zum Zeitpunkt des Starts
}

// Der Text der Nachricht; in einer von Claude bewerteten Unterhaltung (#293) als Auszug, das Original auf Tipp. Der Auszug ist
// der Extrakt von Claude (`n.extrakt.text`, mit ✦, sobald #295 ihn liefert), sonst der Regel-Auszug (`n.auszug`, ohne ✦).
function nachrichtText(n, auszug) {
  const voll = n.text || n.betreff || '';
  const kurz = n.extrakt?.text || n.auszug || '';
  if (!auszug || !kurz || kurz.trim() === voll.trim()) return [el('p', { class: 'text', text: voll })];
  const original = el('p', { class: ['text', 'original-text'], text: voll, hidden: '' });
  const knopf = el('button', { type: 'button', class: ['link', 'original-knopf'], 'aria-expanded': 'false', text: t('web.unterhaltung.original_zeigen') });
  knopf.addEventListener('click', () => {
    original.hidden = !original.hidden;
    knopf.setAttribute('aria-expanded', String(!original.hidden));
    knopf.textContent = t(original.hidden ? 'web.unterhaltung.original_zeigen' : 'web.unterhaltung.original_verbergen');
  });
  return [el('p', { class: ['text', 'auszug'] }, ...(n.extrakt?.text ? [el('span', { class: 'claude', 'aria-hidden': 'true', text: '✦ ' })] : []), kurz), knopf, original];
}

// Kleines Kanal-Zeichen (wie die Kachel im Eingang) an Nachrichten und Belegen eines Verlaufs (#380).
const kanalZeichenKlein = (kanal) => dienstZeichen(kanal, true, fmt(t('web.verlauf.per'), { kanal: t('web.kanal.' + kanal) }));

// Ein Tipp auf die Karte zeigt das genaue Datum (Design „Chat“); ein zweiter Tipp blendet es wieder aus. Links und Knöpfe in der
// Karte behalten ihren eigenen Tipp. Am Rechner wird daraus mit Schritt 8 (#566) ein Fenster; bis dahin steht es in der Karte.
function genauesDatum(n, kanal) {
  const sprache = document.documentElement.lang || undefined;
  const d = new Date(n.zeit);
  return `${d.toLocaleDateString(sprache, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}, ${d.toLocaleTimeString(sprache, { hour: '2-digit', minute: '2-digit' })}`
    + (kanal ? ' · ' + t('web.kanal.' + kanal) : '');
}

// „Gehört nicht dazu“ und „Ab hier gehört nichts mehr dazu“ (#418, #616) an einer Nachricht im Vorgang `vorgang` {id, name}; „Ab hier“
// nur mit `ab` (sonst bliebe nichts im Vorgang). `getan(art, herausnahme)` bekommt die Herausnahme ({id}) für „Rückgängig“.
function trennKnoepfe(n, vorgang, ab, getan, fehler) {
  const knopf = (text, pfad, art) => {
    const b = el('button', { type: 'button', class: ['knopf', 'nicht-dazu'], text: t(text) });
    b.addEventListener('click', async () => {
      const alle = [...b.parentElement.querySelectorAll('button')];
      for (const x of alle) x.disabled = true;
      try {
        getan(art, (await senden(`/api/vorgaenge/${vorgang.id}/nachrichten/${n.id}/${pfad}`, {})).vorgang.herausnahme);
      } catch (e) {
        fehler(e.meldung || t('web.fehler'));
        for (const x of alle) x.disabled = false;
      }
    });
    return b;
  };
  return [knopf('web.vorgaenge.gehoert_nicht_dazu', 'zurueck', 'eine'), ...(ab ? [knopf('web.vorgaenge.ab_hier', 'ab-hier', 'ab_hier')] : [])];
}

// Die Linie an der Trennstelle (#616, PO-Ergänzung): „Ab hier nicht mehr in „…““ bzw. „Nicht mehr in „…““ mit „Rückgängig“. Nach
// HANDGRIFF_MS blendet sie aus und ruft `weg`; „Rückgängig“ nimmt die Herausnahme zurück und ruft `zurueck`.
function trennLinie(tag, art, vorgang, herausnahme, { weg, zurueck, fehler }) {
  const text = fmt(t(art === 'eine' ? 'web.vorgaenge.nicht_mehr_linie' : 'web.vorgaenge.ab_hier_linie'), { vorgang: vorgang.name });
  const knopf = el('button', { type: 'button', class: 'link', text: t('web.handgriff.rueckgaengig') });
  const linie = el(tag, { class: 'trennstelle', role: 'status' }, el('span', { class: 'text', text }), ' · ', knopf);
  const ausblenden = () => {
    if (!linie.isConnected) return;
    linie.classList.add('geht');
    weg();
    setTimeout(() => linie.remove(), AUSBLENDEN_MS);
  };
  let uhr = setTimeout(ausblenden, HANDGRIFF_MS);
  knopf.addEventListener('click', async () => {
    clearTimeout(uhr);
    knopf.disabled = true;
    try {
      await senden(`/api/vorgaenge/herausnahmen/${herausnahme.id}/zurueck`, {});
      linie.remove();
      zurueck();
    } catch (e) {
      fehler(e.meldung || t('web.fehler'));
      knopf.disabled = false;
      uhr = setTimeout(ausblenden, HANDGRIFF_MS);
    }
  });
  return linie;
}

// Folgt die Nachricht `m` in ihrer Unterhaltung auf `n` (oder ist sie es)? Für „Ab hier“ (#616), wie im Dienst nach Zeit und Nummer.
const abHier = (m, n) => m.unterhaltung === n.unterhaltung && (m.zeit > n.zeit || (m.zeit === n.zeit && m.id >= n.id));

function nachricht(n, auszug = false, kanal = '', zusatz = null) {
  const eigen = n.richtung === 'ausgehend';
  const absender = n.von && nameVon(n.von);
  const name = eigen ? t('web.karte.du') : absender ? personLink(n.von.person, el('b', { class: 'absender', text: absender })) : '';
  const k = karte({ wurzel: 'article', eigenschaften: { 'data-id': String(n.id), tabindex: '-1' }, klasse: ['nachricht', 'chat'], eigen, kanal,
    name, zeit: n.zeit, zeitAnzeige: nachrichtZeit(n.zeit),
    // Bei E-Mails steht der Betreff fett als erste Zeile des Textes.
    inhalt: [...(kanal === 'mail' && n.betreff ? [el('p', { class: 'betreff' }, el('b', { text: n.betreff }))] : []), ...nachrichtText(n, auszug),
      ...n.anhaenge.map((a) => el('p', { class: 'anhang', text: t('web.unterhaltung.anhang').replace('{name}', a.name) }))] });
  // `zusatz`: Knoten, die mit dem Datum erscheinen (an Nachrichten im Vorgang „Gehört nicht dazu“ und „Ab hier …“, #574, #616).
  const umschalten = () => {
    const da = k.querySelectorAll('.genau, .genau-zusatz');
    if (da.length) return da.forEach((x) => x.remove());
    k.querySelector('.karte-kopf').after(el('p', { class: 'genau', text: genauesDatum(n, kanal) }));
    const dazu = zusatz?.() ?? [];
    if (dazu.length) k.querySelector('.karte-inhalt').append(el('div', { class: 'genau-zusatz' }, ...dazu));
  };
  k.addEventListener('click', (e) => { if (!(e.target instanceof Element) || !e.target.closest('a, button, input, textarea')) umschalten(); });
  k.addEventListener('keydown', (e) => { if (e.target === k && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); umschalten(); } });
  return k;
}

// Karte mit der Bewertung von Claude am Anfang der Unterhaltung (#293, Entwurf A): bei einer Antwort auf den Betreiber
// Beantwortet, Offen, Am Zug und Nächster Schritt, sonst die Kernpunkte; darunter Warum, die Handgriffe der Unterhaltung
// (`leiste`, mit „Später“; dort hinter ⋯ auch „Stimmt nicht“, #715) und die Belege. `fuellen` setzt Datum im Kopf und Belege ein, sobald die Nachrichten geladen sind.
function vertretungBlock(v) {
  const meldung = el('span', { class: 'klein', role: 'status' });
  const kopieren = el('button', { type: 'button', class: 'knapp', text: t('web.vertretung.kopieren') });
  kopieren.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(v.text);
      meldung.textContent = t('web.vertretung.kopiert');
    } catch {
      meldung.textContent = t('web.fehler');
    }
  });
  return el('section', { class: ['entwurf', 'vertretung'], hidden: '', 'aria-label': fmt(t('web.vertretung.titel'), { name: v.name }) },
    el('p', { class: 'klein' }, el('strong', { text: fmt(t('web.vertretung.titel'), { name: v.name }) })),
    el('p', { class: 'entwurf-text', text: v.text }), el('p', { class: 'klein', text: fmt(t('web.vertretung.hinweis'), { name: v.name }) }),
    el('div', { class: 'knoepfe' }, kopieren, meldung));
}

function bewertungKarte(unt, { springen, leiste, geladen, kanalVon, verworfen, fehler }) {
  const b = unt.bewertung;
  const platz = el('div', { class: 'entwurf-platz' });  // der Entwurf, der vorab bereitliegt (#294), von antwortenZeigen gefüllt
  const vertretung = b.vertretung ? vertretungBlock(b.vertretung) : null;
  const vertretungKnopf = vertretung && el('button', { type: 'button', class: 'knapp', 'aria-expanded': 'false', text: t('web.vertretung.schreiben') });
  vertretungKnopf?.addEventListener('click', () => {
    vertretung.hidden = !vertretung.hidden;
    vertretungKnopf.setAttribute('aria-expanded', String(!vertretung.hidden));
  });
  const kopf = el('p', { class: 'kopf' }, el('span', { class: 'claude', 'aria-hidden': 'true', text: '✦ ' }), el('b', { text: t('web.bewertung.titel') }));
  // Liegt ein Entwurf bereit, kommt er erst nach dem ersten Zeichnen über die Knöpfe: Bis dahin sind sie nicht zu sehen und nicht zu treffen,
  // sonst springen sie unter dem Finger weg (#726).
  const knopfReihe = el('div', { class: ['knoepfe', ...(unt.entwuerfe?.length ? ['wartet'] : [])] }, leiste, ...(vertretungKnopf ? [vertretungKnopf] : []));
  const reihen = el('dl');
  const reihe = (name, inhalt) => reihen.append(el('dt', { text: name }), el('dd', {}, ...[].concat(inhalt)));
  const a = b.antwort;
  reihe(t('web.bewertung.stand'), b.kurzfassung);  // „Stand“ und „Am Zug“ als grüne Überschriften über dem Text
  if (a) {
    reihe(t('web.bewertung.beantwortet'), t('web.bewertung.beantwortet_' + a.beantwortet));
    if (a.offen) reihe(t('web.bewertung.offen'), a.offen);
    reihe(t('web.bewertung.am_zug'), a.am_zug === 'du' ? [el('b', { text: t('web.bewertung.am_zug_du') })] : t('web.bewertung.am_zug_' + a.am_zug));
    reihe(t('web.bewertung.naechster'), a.naechster_schritt);
  } else {
    for (const k of b.kernpunkte) reihe(t('web.bewertung.kern.' + k.art), k.art === 'frist' ? fmt(t('web.bewertung.frist_wert'), { tag: tagText(k.datum), text: k.text }) : k.text);
  }
  const belege = el('div', { class: 'belege' });
  const stimmtNicht = el('button', { type: 'button', class: 'knapp', text: t('web.bewertung.stimmt_nicht') });
  const k = el('section', { class: ['einordnung', 'bewertung'], 'data-art': b.einschaetzung },
    kopf, reihen,
    el('p', { class: 'warum' }, el('b', { text: t('web.bewertung.warum') + ': ' }), b.grund),
    // „Gut zu wissen“ (Entwurf A): erscheint, sobald die Bewertung einen Hinweis liefert (#294/#295), sonst ausgeblendet.
    ...(b.hinweis ? [el('p', { class: ['warum', 'hinweis'] }, el('b', { text: t('web.bewertung.hinweis') + ': ' }), b.hinweis)] : []),
    platz, ...(vertretung ? [vertretung] : []),
    knopfReihe, belege);
  stimmtNicht.addEventListener('click', async () => {
    stimmtNicht.disabled = true;
    try {
      await senden(`/api/bewertungen/${b.id}/verwerfen`, {});
    } catch {
      fehler.fehler(t('web.fehler'));
      stimmtNicht.disabled = false;
      return;
    }
    unt.bewertung = null;
    stimmtNicht.remove();
    k.remove();
    verworfen();
  });
  function fuellen() {
    const bekannt = new Map(geladen().map((n) => [n.id, n]));
    k.setAttribute('aria-label', kopf.textContent.trim());
    belege.replaceChildren(el('span', { class: 'klein', text: t('web.bewertung.stuetzt') }), ...b.belege.map((id) => {
      const n = bekannt.get(id);
      const wer = n?.von && nameVon(n.von);
      const kanal = n ? kanalVon(n) : '';
      const text = !n ? t('web.bewertung.beleg_aelter')
        : n.richtung === 'ausgehend' ? fmt(t(kanal === 'mail' ? 'web.bewertung.beleg_eigen_mail' : 'web.bewertung.beleg_eigen'), { zeit: nachrichtZeit(n.zeit) })
          : fmt(t('web.bewertung.beleg_fremd'), { name: wer ?? '', zeit: nachrichtZeit(n.zeit) });
      const knopf = el('button', { type: 'button', class: 'beleg' }, ...(kanal ? [kanalZeichenKlein(kanal)] : []), text);
      knopf.addEventListener('click', () => springen(id));
      return knopf;
    }));
  }
  fuellen();
  return { karte: k, fuellen, platz, stimmtNicht, bereit: () => knopfReihe.classList.remove('wartet') };
}

// „Ich warte auf Antwort“ (letzte Nachricht von mir) und „Erledigt, keine Antwort nötig“ (letzte an mich), nur bei
// direkten Unterhaltungen; der Gegenknopf nimmt es zurück (#87). Die Seite zeigt den Stand aus der Antwort.
const OFFEN_KNOEPFE = {
  ausgehend: ['wartend', 'web.unterhaltung.warten', 'web.unterhaltung.nicht_mehr_warten'],
  eingehend: ['erledigt', 'web.unterhaltung.abhaken', 'web.unterhaltung.wieder_offen'],
};

function offenKnopf(stelle, unt) {
  const art = unt.art === 'direkt' && OFFEN_KNOEPFE[unt.letzte?.richtung];
  if (!art) return stelle.replaceChildren();
  const [feld, an, aus] = art;
  const fehler = ort();
  const knopf = el('button', { type: 'button', class: 'knapp', text: t(unt[feld] ? aus : an) });
  knopf.addEventListener('click', async () => {
    knopf.disabled = true;
    try {
      // Abhaken läuft über den Handgriff-Weg (#193), das Aufheben wie bisher.
      const daten = feld === 'erledigt' && !unt.erledigt
        ? await senden(`/api/unterhaltungen/${unt.id}/handgriff`, { art: 'erledigt' }).then(() => ({ unterhaltung: { ...unt, erledigt: true } }))
        : await senden(`/api/unterhaltungen/${unt.id}/${feld}`, { [feld]: !unt[feld] });
      offenKnopf(stelle, daten.unterhaltung);
      stelle.querySelector('button').focus();
    } catch {
      fehler.fehler(t('web.fehler'));
      knopf.disabled = false;
    }
  });
  return stelle.replaceChildren(knopf, fehler);
}

// Adresse einer Unterhaltung an einer bestimmten Nachricht (#99): öffnet sie dort, mit Fokus und kurzer Hervorhebung.
const nachrichtAdresse = (unterhaltung, nachricht) => `#/unterhaltung/${unterhaltung}/nachricht/${nachricht}`;
const MARKIERT_MS = 3000;

// `anNachricht`: Nummer der Nachricht, an die die Unterhaltung springt (leer: wie sonst).
function seiteUnterhaltung(nummer, anNachricht = '') {
  const wurzel = el('div', { class: 'unterhaltung' });
  const kopf = el('div', { class: 'kopf-unterhaltung' });
  const karten = el('div', { class: 'einordnungen' });
  const fehler = ort();
  const frueher = el('button', { type: 'button', class: 'mehr', hidden: '' });
  const verlauf = el('div', { class: 'nachrichten' });
  const zahl = el('h2', { class: 'verlauf-titel', hidden: '' });  // „Unterhaltung · N Nachrichten“
  const original = el('div', { class: 'original-weg' });
  const kopfMenue = mehrMenue(t('web.unterhaltung.mehr'), [original]);  // ⋯ im Kopf: Weg in die Original-App, sobald es einen gibt
  kopfMenue.hidden = true;
  const offen = el('div', { class: 'offen-knopf' });
  const leiste = el('div', { class: 'handgriffe' });
  const selten = () => [offen, ...(bewertung ? [bewertung.stimmtNicht] : [])];  // hinter ⋯ der Leiste (#715)
  let weiter = null;
  let geladen = [];
  let daten = null;  // Kopf der Unterhaltung, für die Antworten (#120)
  let mitAuszug = false;  // bewertete Unterhaltung: Verlauf als Auszüge (#293)
  let bewertung = null;  // Karte mit der Bewertung (#293)
  let teile = null;  // Unterhaltungen des Verlaufs der Person (#380), sonst nichts: Gruppen und Rundschreiben stehen für sich
  const marken = el('p', { class: ['meta', 'marken'] });  // im Kopf: „Braucht dich“ und der Vorgang
  let marke = null;  // die Marke „Vorgang“ darin
  const vorgangMarke = (u) => (u.vorgang?.name ? markeZeichnen('vorgang', fmt(t('web.marke.vorgang'), { name: u.vorgang.name }),
    u.vorgang.id == null ? null : '#/vorgaenge/' + u.vorgang.id) : null);
  const koepfe = new Map();  // Köpfe der anderen Unterhaltungen des Verlaufs, für Antworten auf ihrem Kanal
  const kanalVon = (n) => teile?.get(n.unterhaltung)?.konto.kanal ?? '';
  const gesendet = new Map();  // Nachricht → Eintrag im Ausgang der eben gesendeten Antwort
  async function koepfeLaden() {
    const fehlen = [...new Set(geladen.map((n) => n.unterhaltung))].filter((id) => id !== daten.id && !koepfe.has(id));
    const neue = await Promise.all(fehlen.map((id) => holen(`/api/unterhaltungen/${id}`)));
    for (const { unterhaltung: u } of neue) koepfe.set(u.id, u);
  }
  const antworten = () => koepfeLaden()
    .then(() => antwortenZeigen({ unt: daten, koepfe, verlauf, geladen: () => geladen, gesendet, springen, neu: neuZeichnen, platz: () => bewertung?.platz }))
    .catch(() => { fehler.fehler(t('web.fehler')); });

  // „Dieselbe Person?“ im geöffneten Eintrag (#547): gibt es einen offenen Vorschlag, die Person mit einer anderen zusammenzuführen,
  // fragt der Eintrag danach. Ja und Nein gehen denselben Weg wie auf der Seite Personen (/api/vorschlaege/{id}/annehmen|verwerfen).
  async function dieselbePersonFrage(unt) {
    const personen = [...new Set(unt.beteiligte.filter((b) => !b.eigen && b.person?.id).map((b) => b.person.id))];
    if (unt.art !== 'direkt' || !personen.length) return null;
    let liste;
    try {
      liste = (await Promise.all(personen.map((id) => holen('/api/vorschlaege?person=' + id)))).flatMap((r) => r.vorschlaege);
    } catch {
      return null;  // die Frage ist ein Zusatz: ohne sie bleibt der Eintrag, wie er ist
    }
    const v = liste[0];
    if (!v) return null;
    const hier = v.personen.find((p) => personen.includes(p.id)) ?? v.personen[0];
    const dort = v.personen.find((p) => p.id !== hier.id) ?? v.personen[0];
    const k = dort.kennungen[0];
    // Wie die Karte unter People (#415): Sammeladressen einer Firma sind nicht angehakt und bleiben ein eigener Kontakt. Hat eine der
    // beiden Personen nur solche, lässt sich hier nicht entscheiden; die Seite Personen zeigt die Auswahl.
    if (!v.personen.every((p) => p.kennungen.some((x) => !x.sammel))) return null;
    const ohne = v.personen.flatMap((p) => p.kennungen).filter((x) => x.sammel).map((x) => ({ art: x.art, wert: x.wert }));
    // Je Paar entscheidet eine Antwort für alle Gründe; die Gründe aller Vorschläge des Paars stehen in einer Zeile.
    const paar = liste.filter((x) => x.personen.every((p) => v.personen.some((q) => q.id === p.id)));
    const gruende = [...new Set(paar.map((g) => (g.grund === 'claude' && g.text ? g.text : t('web.personen.grund.' + g.grund))))];
    const warum = gruende.map((g) => '✦ ' + g).join(' ');
    const stelle = el('section', { class: ['karte', 'dieselbe-person'], 'aria-label': t('web.dieselbe.frage_ende') });
    const antwort = (aktion, text, haupt) => {
      const knopf = el('button', { type: 'button', class: haupt ? ['knopf', 'haupt'] : 'knopf', text });
      knopf.addEventListener('click', async () => {
        knopf.disabled = true;
        try {
          await senden('/api/vorschlaege/' + v.id + '/' + aktion, aktion === 'annehmen' ? { ohne } : {});
          stelle.remove();
          eingangAuffrischen();  // die Liste zeigt die Person nun in einer Zeile
          if (aktion === 'annehmen') await neuZeichnen();  // die Unterhaltungen beider stehen nun in einem Verlauf
        } catch {
          fehler.fehler(t('web.fehler'));
          knopf.disabled = false;
        }
      });
      return knopf;
    };
    stelle.append(
      el('p', {}, el('b', { text: fmt(t('web.dieselbe.frage'), { name: dort.name, dienst: k ? kennungName(k.art) : '', wert: k?.wert ?? '' }) })),
      ...(warum ? [el('p', { class: ['klein', 'leise'], text: warum })] : []),
      el('div', { class: 'knoepfe' }, antwort('annehmen', t('web.dieselbe.ja'), true), antwort('verwerfen', t('web.dieselbe.nein'), false)));
    return stelle;
  }

  // Geöffnet (#591): der grüne Punkt in der Liste verschwindet; die Lesemarke liegt nur im Dienst, an der Quelle wird nichts als gelesen markiert.
  function gelesenMerken() {
    if (ohneNetz) return;
    senden(`/api/unterhaltungen/${nummer}/geoeffnet`, {}).then(() => {
      for (const id of new Set([String(nummer), ...(teile ? [...teile.keys()].map(String) : [])])) {
        document.querySelector(`li[data-unterhaltung="${id}"] .neu-punkt`)?.remove();
      }
      inboxNeuZeigen();
    }, () => {});
  }

  async function verlaufLaden() {
    const { verlauf: v } = await holen(`/api/unterhaltungen/${nummer}/verlauf`);
    teile = v.person ? new Map(v.unterhaltungen.map((u) => [u.id, u])) : null;
    return v;
  }

  async function neuZeichnen() {
    daten = (await holen(`/api/unterhaltungen/${nummer}`)).unterhaltung;
    mitAuszug = !!daten.bewertung;
    await verlaufLaden();
    const bisher = geladen[0]?.id;  // so weit zurück wie vorher, damit die beantwortete Stelle bleibt (#380)
    koepfe.clear();
    geladen = [];
    weiter = null;
    verlauf.replaceChildren();
    await ersteNachrichten();
    while (teile && weiter && bisher && !geladen.some((n) => n.id === bisher)) await nachladen(false);
    await antworten();
  }

  function ersetzen() {
    original.replaceChildren();
    const mit = geladen.findLast((n) => originalAdresse(n.adresse));
    if (mit) {
      const mail = (kanalVon(mit) || wurzel.dataset.kanal) === 'mail';
      original.append(el('a', { class: 'original', href: mit.adresse, rel: ['noopener', 'noreferrer'].join(' '),
        text: t(mail ? 'web.unterhaltung.original_mail' : 'web.unterhaltung.original') }));
    }
    kopfMenue.hidden = !mit;
  }

  // Alle Nachrichten der Ansicht (im Verlauf einer Person die aller ihrer Unterhaltungen), und wie viele davon noch fehlen.
  const gesamt = () => (teile ? [...teile.values()].reduce((summe, x) => summe + (x.anzahl ?? 0), 0) : daten.anzahl);
  function zaehlenZeigen() {
    const n = weiter ? Math.max(gesamt(), geladen.length + 1) : geladen.length;  // alles geladen: die Zahl stimmt sicher
    zahl.hidden = false;
    zahl.textContent = fmt(t(n === 1 ? 'web.unterhaltung.titel_eine' : 'web.unterhaltung.titel_viele'), { n });
    frueher.textContent = fmt(t('web.unterhaltung.aeltere'), { n: Math.max(n - geladen.length, 1) });
  }

  async function nachladen(neu) {
    const q = new URLSearchParams({ anzahl: String(NACHRICHTEN_ABSCHNITT) });
    if (!neu && weiter) q.set('vor', weiter);
    const daten = await holen(`/api/unterhaltungen/${nummer}/${teile ? 'verlauf/' : ''}nachrichten?` + q);
    geladen = [...daten.nachrichten, ...geladen];
    // Das Neueste steht oben: die geladenen Nachrichten laufen von neu nach alt, ältere kommen unten dazu.
    verlauf.append(...[...daten.nachrichten].reverse().map((n) => nachricht(n, mitAuszug, kanalVon(n) || wurzel.dataset.kanal,
      () => (n.vorgang ? trennKnoepfe(n, n.vorgang, n.vorgang.ab_hier, (art, h) => getrennt(n, n.vorgang, art, h), fehler.fehler) : []))));
    weiter = daten.weiter;
    zaehlenZeigen();
    frueher.hidden = !weiter;
    ersetzen();
    bewertung?.fuellen();
  }

  // Die jüngsten Nachrichten; im Verlauf so weit zurück, dass von der aufgerufenen Unterhaltung die letzte eingehende
  // Nachricht (dort wird geantwortet) dabei ist, sonst alle.
  async function ersteNachrichten() {
    await nachladen(true);
    const fehlt = () => {
      const eigene = geladen.filter((n) => n.unterhaltung === daten.id);
      return eigene.length < daten.anzahl && !eigene.some((n) => n.richtung === 'eingehend');
    };
    while (teile && weiter && fehlt()) await nachladen(false);
  }

  // Getrennt (#616): Die Nachrichten bleiben im Chat; an der Trennstelle steht kurz die Linie mit „Rückgängig“, die Marke oben folgt dem Dienst.
  function getrennt(n, vorgang, art, herausnahme) {
    const vorher = geladen.filter((m) => m.vorgang?.id === vorgang.id && (art === 'eine' ? m.id === n.id : abHier(m, n))).map((m) => [m, m.vorgang]);
    for (const [m] of vorher) {
      m.vorgang = null;
      verlauf.querySelectorAll(`[data-id="${m.id}"] :is(.genau, .genau-zusatz)`).forEach((x) => x.remove());  // der Tipp ist erledigt
    }
    verlauf.querySelector(`[data-id="${n.id}"]`)?.after(trennLinie('p', art, vorgang, herausnahme, { weg: () => {}, fehler: fehler.fehler,
      zurueck: () => {
        for (const [m, g] of vorher) m.vorgang = g;
        markeAuffrischen();
      } }));
    markeAuffrischen();
  }
  async function markeAuffrischen() {
    try {
      const { unterhaltung: neu } = await holen(`/api/unterhaltungen/${nummer}`);
      const da = vorgangMarke(neu);
      if (marke) marke.replaceWith(...(da ? [da] : []));
      else if (da) marken.append(da);
      marke = da;
    } catch {
      fehler.fehler(t('web.fehler'));
    }
    eingangAuffrischen();
  }

  // Nach einem Handgriff oder Rückgängig: der Stand vom Dienst, dazu die Liste.
  async function auffrischen() {
    try {
      const { unterhaltung: neu } = await holen(`/api/unterhaltungen/${nummer}`);
      offenKnopf(offen, neu);
      handgriffLeiste(leiste, neu, auffrischen, selten());
    } catch {
      fehler.fehler(t('web.fehler'));
    }
    eingangAuffrischen();
  }

  async function springen(id) {
    let ziel = verlauf.querySelector(`[data-id="${id}"]`);
    const nachgeladen = !ziel && weiter;
    while (!ziel && weiter) {
      await nachladen(false);
      ziel = verlauf.querySelector(`[data-id="${id}"]`);
    }
    if (nachgeladen) await antworten();  // Entwürfe unter den nachgeladenen Mails (#120)
    if (!ziel) return;
    ziel.focus();
    ziel.scrollIntoView({ block: 'center' });
    ziel.classList.add('markiert');
    setTimeout(() => ziel.classList.remove('markiert'), MARKIERT_MS);
  }

  function karte(e) {
    const stimmtNicht = el('button', { type: 'button', class: 'knapp', text: t('web.unterhaltung.stimmt_nicht') });
    const k = el('section', { class: 'einordnung', 'aria-label': t('web.unterhaltung.' + e.art) },
      el('p', { class: 'klein' }, el('b', { text: t('web.unterhaltung.' + e.art) }),
        ...(e.wert ? [' ', el('span', { class: 'zeichen', text: t('web.einschaetzung.' + e.wert) })] : [])),
      ...(e.text ? [el('p', { text: e.text })] : []),
      el('div', { class: 'belege' }, el('span', { class: 'klein', text: t('web.unterhaltung.beleg') }),
        ...e.belege.map((b) => {
          const k2 = el('button', { type: 'button', class: 'beleg' }, ...(teile ? [kanalZeichenKlein(wurzel.dataset.kanal)] : []), nachrichtZeit(b.zeit));
          k2.addEventListener('click', () => springen(b.id));
          return k2;
        })),
      stimmtNicht);
    stimmtNicht.addEventListener('click', async () => {
      stimmtNicht.disabled = true;
      try {
        await senden(`/api/einordnungen/${e.id}/verwerfen`, {});
        k.remove();
      } catch {
        fehler.fehler(t('web.fehler'));
        stimmtNicht.disabled = false;
      }
    });
    return k;
  }

  (async () => {
    try {
      const [u, e, v] = await Promise.all([holen(`/api/unterhaltungen/${nummer}`), holen(`/api/unterhaltungen/${nummer}/einordnungen`), verlaufLaden()]);
      const unt = u.unterhaltung;
      const beteiligte = unt.beteiligte.filter((b) => !b.eigen);
      const andere = beteiligte.map(nameVon);
      const titel = unt.titel || andere.join(', ') || t('web.eingang.ohne_titel');
      // Namen bekannter Personen führen zu ihrer Seite (Kopf der Unterhaltung).
      const namenListe = () => beteiligte.flatMap((b, i) => [...(i ? [', '] : []), personLink(b.person, el('span', { text: andere[i] }))]);
      wurzel.dataset.kanal = unt.konto.kanal;
      // Im Verlauf steht die Person als Überschrift; Betreff und weitere Beteiligte stehen an den Mail-Fäden.
      const ohneTitel = v.person || (andere.length && titel === andere.join(', '));
      const namen = v.person ? [personLink(v.person, el('span', { text: personName(v.person) }))] : namenListe();
      // Kopf (Design): ‹ Inbox, Name, ⋯; darunter „Braucht dich“ und der Vorgang als Link.
      const braucht = vorrat.brauchtDich(unt);
      kopf.append(el('div', { class: 'kopf-zeile' }, el('h1', {}, ...(ohneTitel ? namen : [titel])), kopfMenue),
        ...(andere.length && !ohneTitel ? [el('p', { class: 'personen' }, ...namenListe())] : []),
        marken,
        ...(unt.konto.kanal === 'mail' ? [el('p', { class: ['meta', 'eintrag-konto'], text: fmt(t('web.eingang.konto'), { name: unt.konto.bezeichnung }) })] : []));
      marke = vorgangMarke(unt);
      marken.append(...(braucht ? [el('span', { class: 'marke-braucht' }, bereichZeichen('braucht_dich'), ' ' + t('web.eingang.braucht_dich'))] : []),
        ...(marke ? [marke] : []));
      document.title = v.person ? personName(v.person) : titel;
      mitAuszug = !!unt.bewertung;
      // Mit Bewertung von Claude ersetzt deren Karte die älteren Einschätzungen und Zusammenfassungen (#293).
      karten.append(...e.einordnungen.filter((x) => !(unt.bewertung && ['einschaetzung', 'zusammenfassung'].includes(x.art))).map(karte));
      offenKnopf(offen, unt);
      if (unt.bewertung) {
        bewertung = bewertungKarte(unt, { springen, geladen: () => geladen, kanalVon, fehler,
          leiste,  // die Handgriffe der Unterhaltung stehen in der Karte, nicht doppelt darüber
          verworfen: () => {
            bewertung = null;
            kopf.after(leiste);  // ohne Bewertung steht die Leiste wieder über dem Verlauf
            eingangAuffrischen();  // die Zeile in der Liste zeigt wieder die Fassung aus festen Regeln
            handgriffSenden('stimmt_nicht', unt, fehler);
            neuZeichnen().catch(() => { fehler.fehler(t('web.fehler')); });
          } });
        karten.prepend(bewertung.karte);
      }
      handgriffLeiste(leiste, unt, auffrischen, selten());
      // Claude-Verlauf (#682): unter „Stand heute“, ohne Bewertung ganz oben; nach Übernehmen oder Rückgängig zeigt die Leiste den neuen Stand.
      const hinweisBasis = `/api/unterhaltungen/${nummer}`;
      const hinweisVerlauf = () => holen(hinweisBasis).then((a) => a.unterhaltung.claude_verlauf);
      let hinweis = null;
      const hinweisLaden = () => hinweisVerlauf().then((v) => {
        const frisch = claudeHinweis(hinweisBasis, v || [], hinweisVerlauf, hinweisLaden);
        hinweis.replaceWith(frisch);
        hinweis = frisch;
        return auffrischen();
      }).catch(() => { fehler.fehler(t('web.fehler')); });
      hinweis = claudeHinweis(hinweisBasis, unt.claude_verlauf || [], hinweisVerlauf, hinweisLaden);
      if (bewertung) bewertung.karte.after(hinweis);
      else karten.prepend(hinweis);
      karten.append(...zusagenAbschnitt((unt.eintraege ?? []).filter((x) => x.art === 'zusage'), fehler,
        (b) => (b.unterhaltung === unt.id || teile?.has(b.unterhaltung) ? (springen(b.id), true) : false)));
      const frage = await dieselbePersonFrage(unt);
      if (frage) karten.prepend(frage);
      daten = unt;
      await ersteNachrichten();
      gelesenMerken();
      await antworten();
      if (anNachricht) await springen(anNachricht);
    } catch {
      fehler.fehler(t('web.fehler'));
    } finally {
      bewertung?.bereit();
    }
  })();
  frueher.addEventListener('click', () => nachladen(false).then(antworten).catch(() => { fehler.fehler(t('web.fehler')); }));
  wurzel.append(zurueckLink('#/eingang'), kopf, leiste, karten, fehler, zahl, verlauf, frueher);
  frischAn(wurzel, neuZeichnen);
  return wurzel;
}

// ---- Antworten in der Unterhaltung (#120): Entwurf unter der Mail, eigene Antwort, Senden nur nach der Rückfrage ------
// Der Empfänger ist immer der Absender der beantworteten Mail; die Seite zeigt ihn nur an. Alles bleibt reiner Text.

const reBetreff = (b) => (/^(re|aw):/i.test(b) ? b : ('Re: ' + b).trim());  // wie der Dienst (#626)

function knopfAntwort(text, haupt, tun) {
  const k = el('button', { type: 'button', class: 'knopf' + (haupt ? ' haupt' : ''), text });
  k.addEventListener('click', tun);
  return k;
}

function antwortKopf(c, n) {
  const zeile = (k, ...inhalt) => el('p', { class: 'kopfzeile' }, el('strong', { text: t(k) }), ' ', ...inhalt);
  const name = n.von.person?.name || n.von.name;
  // Keine Von-Zeile: die Bezeichnung des Postfachs ist kein Absender; die echte Adresse nennt das Sendefenster (#626).
  return [zeile('web.antwort.an', el('span', { class: 'schloss', 'aria-hidden': 'true' }), name ? name + ' · ' + n.von.wert : n.von.wert),
    zeile('web.antwort.betreff', reBetreff(n.betreff || c.unt.titel || ''))];
}

// „Senden …“ öffnet das Sendefenster mit der ganzen Mail, wie sie hinausgeht (#626): Von (die echte Absenderadresse vom
// Dienst), An, Betreff, Text. Ein neuer Einmal-Schlüssel je Öffnen; ein zweiter Tipp sendet nicht erneut. Scheitert das
// Senden, schließt das Fenster und die Karte nennt den Grund.
function sendenMitRueckfrage(c, n, meldung, entwurfHolen, textHolen) {
  let oeffnet = false;
  const knopf = knopfAntwort(t('web.antwort.senden'), false, async () => {
    if (oeffnet || document.querySelector('dialog[open]')) return;
    oeffnet = true;
    let kopf;
    try {
      kopf = (await holen(`/api/nachrichten/${n.id}/entwuerfe`)).kopf;
    } catch (f) {
      meldung.fehler(f.meldung || t('web.fehler'));
      return;
    } finally {
      oeffnet = false;
    }
    sendeFenster(c, n, meldung, entwurfHolen, kopf, textHolen());
  });
  return el('span', { class: 'senden-weg' }, knopf);
}

function sendeFenster(c, n, meldung, entwurfHolen, kopf, text) {
  const schluessel = crypto.randomUUID();
  const zeile = (k, wert) => el('p', { class: 'kopfzeile' }, el('strong', { text: t(k) }), ' ', wert);
  const name = n.von.person?.name || n.von.name;
  const inhalt = [...(kopf.von ? [zeile('web.antwort.von', kopf.von)] : []),
    zeile('web.antwort.an', name ? name + ' · ' + n.von.wert : n.von.wert), zeile('web.antwort.betreff', kopf.betreff),
    el('p', { class: 'senden-text', text }), el('p', { class: 'klein', text: t('web.antwort.rueckfrage_text') })];
  pflegeBlatt(t('web.antwort.rueckfrage'), inhalt, t('web.antwort.senden_jetzt'), async () => {
    try {
      const e = await entwurfHolen();
      const antwort = await senden(`/api/entwuerfe/${e.id}/senden`, { einmal_schluessel: schluessel });
      if (antwort.ausgang.ergebnis !== 'gesendet') {
        // Nicht gesendet (abgelehnt, teilweise, Fehler): der Fehlertext des Dienstes aus dem Ausgang, sonst der allgemeine.
        meldung.fehler(antwort.ausgang.fehlertext || t('web.fehler'));
        return;
      }
      c.gesendet.set(n.id, antwort.ausgang);
      await c.neu();
    } catch (f) {
      meldung.fehler(f.meldung || t('web.fehler'));
    }
  }, true, 'senden-fenster');
}

function schutzkarte(n, e) {
  return el('div', { class: 'schutzkarte', role: 'note' }, el('p', {}, el('strong', { text: t('web.antwort.pruefen') })),
    ...e.funde.map((f) => el('p', { text: fmt(t('web.antwort.fund.' + f.art), { wert: f.wert }) })),
    el('p', { text: fmt(t('web.antwort.empfaenger_bleibt'), { name: nameVon(n.von) }) }));
}

// Entwurf für einen Chat (LinkedIn, WhatsApp, Signal, iMessage, #350): nur ein Text zum Kopieren, Senden gibt es hier nicht.
// Wo der Chat verlinkbar ist (LinkedIn, WhatsApp, mit bekannter Adresse), öffnet der Hauptknopf nach dem Kopieren den Chat;
// der Knopf öffnet nur den Link und sendet nichts.
const CHAT_LINK_KANAELE = ['linkedin', 'whatsapp'];
// Ohne gespeicherte Chat-Adresse (LinkedIn liefert keine, #212) öffnet der Knopf die Nachrichten-Übersicht, die jüngste Unterhaltung steht oben (#366).
const CHAT_RUECKFALL = { linkedin: 'https://www.linkedin.com/messaging/' };
const istChat = (c) => c.unt.konto.kanal !== 'mail';

function chatKopierKnopf(c, n, e, meldung) {
  const kanal = c.unt.konto.kanal;
  const ziel = CHAT_LINK_KANAELE.includes(kanal) ? originalAdresse(n.adresse || '') || CHAT_RUECKFALL[kanal] || '' : '';
  const name = t('web.kanal.' + kanal);
  const knopf = el('button', { type: 'button', class: ['knopf', 'haupt'],
    text: ziel ? fmt(t('web.entwurf.kopieren_oeffnen'), { kanal: name }) : t('web.entwurf.kopieren') });
  knopf.addEventListener('click', async () => {
    // Zuerst das Kopieren anstoßen und den Chat im selben Tipp öffnen (sonst sperrt der Browser das neue Fenster).
    const kopiert = navigator.clipboard.writeText(e.text);
    if (ziel) {
      const fenster = window.open(ziel, '_blank');
      if (fenster) fenster.opener = null;  // wie noopener, aber WebKit meldet ein noopener-Fenster nicht als Seite
    }
    try {
      await kopiert;
      meldung.erledigt(t('web.entwurf.kopiert'));
    } catch {
      meldung.fehler(t('web.fehler'));
    }
  });
  return knopf;
}

function entwurfKnoepfe(c, n, e, k, meldung, bearbeiten) {
  const verwerfen = knopfAntwort(t('web.antwort.verwerfen'), false, async () => {
    verwerfen.disabled = true;
    try {
      await senden(`/api/entwuerfe/${e.id}/verwerfen`, {});
      // Wirkt sofort; die Zeile unten nimmt es zurück (#629), danach ist der Entwurf vollständig wieder da.
      rueckgaengigZeigen(t('web.antwort.verworfen'), () => senden(`/api/entwuerfe/${e.id}/wiederherstellen`, {}),
        () => { if (c.verlauf.isConnected) c.neu(); });
      await c.neu();
    } catch (f) {
      meldung.fehler(f.meldung || t('web.fehler'));
      verwerfen.disabled = false;
    }
  });
  if (e.veraltet) return el('div', { class: 'knoepfe' }, verwerfen);
  if (istChat(c)) return el('div', { class: 'knoepfe' }, chatKopierKnopf(c, n, e, meldung), knopfAntwort(t('web.antwort.bearbeiten'), false, () => bearbeiten()), verwerfen);
  const pruefen = e.funde.length > 0;
  const sendenWeg = sendenMitRueckfrage(c, n, meldung, async () => e, () => e.text);
  if (!pruefen) sendenWeg.querySelector('button').classList.add('haupt');
  const b = knopfAntwort(t('web.antwort.bearbeiten'), pruefen, () => bearbeiten());
  return el('div', { class: 'knoepfe' }, ...(pruefen ? [b, verwerfen, sendenWeg] : [sendenWeg, b, verwerfen]));
}

// Kasten „Stimmt das?“ über dem Entwurfstext (#628): höchstens drei Punkte zum Inhalt, jeder Punkt selbst der Knopf, der
// Bearbeiten an seiner Stelle öffnet. Ohne `tippen` (im Bearbeiten) steht der Punkt nur da.
function pruefKasten(punkte, tippen) {
  const zeile = (p) => {
    if (!tippen) return el('li', { text: p.text });
    const knopf = el('button', { type: 'button', class: 'pruefpunkt' }, el('span', { text: p.text }),
      el('span', { class: 'pfeil', 'aria-hidden': 'true', text: '›' }));
    knopf.addEventListener('click', () => tippen(p));
    return el('li', {}, knopf);
  };
  return el('div', { class: 'pruefen', role: 'group', 'aria-label': t('web.antwort.stimmt_das') },
    el('strong', { text: t('web.antwort.stimmt_das') }), el('ul', {}, ...punkte.slice(0, 3).map(zeile)));
}

function entwurfKarte(c, n, e, stil) {
  const k = el('section', { class: 'entwurf', 'aria-label': t('web.antwort.titel') });
  const text = el('p', { class: 'entwurf-text', text: e.text });
  const meldung = ort();
  const belege = e.belege.length ? [el('div', { class: 'belege' }, knopfAntwort(fmt(t(e.belege.length === 1 ? 'web.antwort.beleg_eins'
    : 'web.antwort.beleg_mehr'), { n: e.belege.length }), false, () => c.springen(e.belege[0])))] : [];
  belege[0]?.firstChild.classList.replace('knopf', 'beleg');
  // Ein Tipp auf einen Prüfpunkt öffnet Bearbeiten mit dem Punkt über dem Feld und markierter Stelle (#628).
  const bearbeiten = (punkt) => {
    const feld = el('textarea', { 'aria-label': t('web.antwort.titel'), rows: '8' });
    feld.value = e.text;
    const kasten = k.querySelector('.pruefen');
    if (punkt?.text) kasten.replaceWith(pruefKasten([punkt]));
    else kasten?.remove();
    const sichern = knopfAntwort(t('web.antwort.sichern'), false, async () => {
      sichern.disabled = true;
      try {
        k.replaceWith(entwurfKarte(c, n, (await senden(`/api/entwuerfe/${e.id}/aendern`, { text: feld.value })).entwurf, stil));
      } catch (f) {
        meldung.fehler(f.meldung || t('web.fehler'));
        sichern.disabled = false;
      }
    });
    const zurueck = knopfAntwort(t('web.antwort.abbrechen'), false, () => k.replaceWith(entwurfKarte(c, n, e, stil)));
    // Senden aus dem Bearbeiten (#629): das Sendefenster zeigt den Text im Feld; erst beim Senden wird er gesichert.
    const aktuell = async () => (feld.value === e.text ? e : (await senden(`/api/entwuerfe/${e.id}/aendern`, { text: feld.value })).entwurf);
    const sendenWeg = istChat(c) || e.veraltet ? [] : [sendenMitRueckfrage(c, n, meldung, aktuell, () => feld.value)];
    sendenWeg[0]?.querySelector('button').classList.toggle('haupt', !e.funde.length);
    if (!sendenWeg.length) sichern.classList.add('haupt');
    k.querySelector('.knoepfe').replaceWith(el('div', { class: 'knoepfe' }, zurueck, sichern, ...sendenWeg));
    text.replaceWith(feld);
    feld.focus();
    const ab = punkt?.stelle ? e.text.indexOf(punkt.stelle) : -1;
    if (ab >= 0) feld.setSelectionRange(ab, ab + punkt.stelle.length, 'forward');
    else feld.setSelectionRange(0, 0);
  };
  k.append(el('p', { class: 'klein' }, el('strong', { text: t('web.antwort.titel') })),
    ...(istChat(c) ? [] : antwortKopf(c, n)),
    ...(e.pruefpunkte.length && !e.veraltet ? [pruefKasten(e.pruefpunkte, bearbeiten)] : []), text,
    ...(istChat(c) ? [el('p', { class: 'klein', text: fmt(t('web.entwurf.chat_hinweis'), { kanal: t('web.kanal.' + c.unt.konto.kanal) }) })]
      : []), ...belege,
    ...(e.veraltet ? [el('p', { class: 'veraltet', text: t('web.fehler.veraltet') })] : e.funde.length ? [schutzkarte(n, e)] : []),
    entwurfKnoepfe(c, n, e, k, meldung, bearbeiten), meldung);
  return k;
}

// Ohne Entwurf nur „Noch keine Antwort. Antworten“ (#629); der Tipp öffnet das Feld, „Abbrechen“ schließt es ohne Spur.
function keineAntwort(c, n, stil) {
  const knopf = el('button', { type: 'button', class: 'link', text: t('web.antwort.antworten') });
  const zeile = el('section', { class: ['eigene-antwort', 'zu'], 'aria-label': t('web.antwort.eigene') },
    el('p', {}, el('span', { text: t('web.antwort.noch_keine') }), ' ', knopf));
  knopf.addEventListener('click', () => {
    const offen = eigeneAntwort(c, n, stil, null, () => offen.replaceWith(keineAntwort(c, n, stil)));
    zeile.replaceWith(offen);
    offen.querySelector('textarea').focus();
  });
  return zeile;
}

// „Deine Antwort“: ein Textfeld, vorbelegt aus dem Stil (oder der gespeicherte Entwurf des Betreibers). Kein Claude.
// `schliessen` (nur ohne gesicherten Entwurf): „Abbrechen“ klappt das Feld wieder zu; ist inzwischen gesichert, bleibt der Entwurf.
function eigeneAntwort(c, n, stil, e, schliessen = null) {
  const w = (m) => stil?.merkmale[m]?.wert;
  const feld = el('textarea', { 'aria-label': t('web.antwort.eigene'), rows: '8' });
  feld.value = e ? e.text : [w('anrede') ?? '', '', '', w('gruss'), w('unterschrift')].filter((x) => x != null).join('\n');
  const meldung = ort();
  let entwurf = e;
  const sichern = async () => {
    if (!entwurf) entwurf = (await senden(`/api/nachrichten/${n.id}/entwuerfe`, { text: feld.value })).entwurf;
    else if (feld.value !== entwurf.text) entwurf = (await senden(`/api/entwuerfe/${entwurf.id}/aendern`, { text: feld.value })).entwurf;
    return entwurf;
  };
  const behalten = knopfAntwort(t('web.antwort.behalten'), false, () => sichern().then(() => meldung.leeren(),
    (f) => meldung.fehler(f.meldung || t('web.fehler'))));
  const sendenWeg = sendenMitRueckfrage(c, n, meldung, sichern, () => feld.value);
  sendenWeg.querySelector('button').classList.add('haupt');
  const abbrechen = schliessen ? [knopfAntwort(t('web.antwort.abbrechen'), false, () => (entwurf ? c.neu() : schliessen()))] : [];
  const hinweis = n.von.person && w('du_sie') ? [el('p', { class: 'stil-hinweis', text: fmt(t('web.antwort.eigene_stil'),
    { name: nameVon(n.von), du_sie: t('web.stil.wert.' + w('du_sie')) }) })] : [];
  return el('section', { class: 'eigene-antwort', 'aria-label': t('web.antwort.eigene') },
    el('p', { class: 'klein' }, el('strong', { text: t('web.antwort.eigene') })), ...antwortKopf(c, n), feld, ...hinweis,
    el('div', { class: 'knoepfe' }, sendenWeg, behalten, ...abbrechen), meldung);
}

// „Gesendet an …“ und daneben der Weg zum Eintrag dieser Sendung im Ausgang (#181).
function gesendetZeile(eintrag) {
  return el('div', { class: 'gesendet-zeile' }, el('p', { class: 'gesendet', role: 'status', text: fmt(t('web.antwort.gesendet'), { adresse: eintrag.an_adresse }) }),
    appLink({ class: 'weg', href: '#/einstellungen/ausgang/' + eintrag.nummer, text: t('web.antwort.ausgang_ansehen') }));
}

// Setzt Karten, „Deine Antwort“ und „Gesendet an …“ unter die geladenen Mails; ein Entwurf unter einer nicht geladenen Mail
// erscheint erst mit „Frühere Nachrichten anzeigen“.
async function antwortenZeigen(c) {
  const platz = c.platz?.();  // Karte mit Bewertung: der Entwurf zur neuesten eingehenden Mail steht dort (#294)
  const mails = c.geladen();
  const neueste = mails.findLast((n) => n.unterhaltung === c.unt.id && n.richtung === 'eingehend');
  // Im Verlauf (#380) gehört jede Nachricht zu ihrer Unterhaltung: Kanal, Konto und Betreff der Antwort kommen von dort.
  const kopfVon = (n) => c.koepfe?.get(n.unterhaltung) ?? c.unt;
  const ids = [c.unt, ...(c.koepfe?.values() ?? [])].flatMap((u) => u.entwuerfe ?? []).filter((id) => mails.some((n) => n.id === id));
  const offen = (await Promise.all(ids.map((id) => holen(`/api/nachrichten/${id}/entwuerfe`))))
    .flatMap((l) => l.entwuerfe.filter((e) => e.zustand === 'offen'));
  // „Deine Antwort“ steht unter der neuesten eingehenden Mail der aufgerufenen Unterhaltung und des ganzen Verlaufs.
  const direkteMail = (n) => n && kopfVon(n).art === 'direkt' && kopfVon(n).konto.kanal === 'mail';
  const eingehende = mails.filter((n) => n.richtung === 'eingehend' && n.von);
  const juengste = new Set([eingehende.findLast((n) => n.unterhaltung === c.unt.id), eingehende.at(-1)].filter(direkteMail));
  const stile = new Map();
  const stilVon = async (n) => {
    const pfad = n.von.person ? `/api/personen/${n.von.person.id}/stil` : '/api/stil';
    if (!stile.has(pfad)) stile.set(pfad, holen(pfad).then((d) => d.stil, () => null));
    return stile.get(pfad);
  };
  const ziele = mails.filter((m) => m.von && (juengste.has(m) || c.gesendet.has(m.id) || offen.some((e) => e.nachricht === m.id)));
  const geholt = await Promise.all(ziele.map(stilVon));
  // Erst jetzt, ohne Pause dazwischen, das Alte durch das Neue ersetzen: sonst rutscht alles darunter hoch und wieder herunter (#726).
  for (const x of c.verlauf.querySelectorAll('.entwurf, .eigene-antwort, .gesendet-zeile')) x.remove();
  platz?.replaceChildren();
  for (const [i, n] of ziele.entries()) {
    const cn = { ...c, unt: kopfVon(n) };
    const stil = geholt[i];
    const unter = offen.filter((e) => e.nachricht === n.id);
    const inKarte = platz && n === neueste;
    const teile = unter.filter((e) => !(inKarte && e.herkunft === 'claude'))
      .map((e) => (e.herkunft === 'claude' ? entwurfKarte(cn, n, e, stil) : eigeneAntwort(cn, n, stil, e)));
    if (inKarte) platz.append(...unter.filter((e) => e.herkunft === 'claude').map((e) => entwurfKarte(cn, n, e, stil)));
    if (c.gesendet.has(n.id)) teile.unshift(gesendetZeile(c.gesendet.get(n.id)));
    else if (juengste.has(n) && !unter.length) teile.push(keineAntwort(cn, n, stil));
    c.verlauf.querySelector(`.nachricht[data-id="${n.id}"]`)?.after(...teile);
  }
}

// Liste links und Unterhaltung rechts (Entwurf „Am Rechner und Tablet“); am Handy zeigt die Seite nur eines von beiden.
// Die Liste bleibt beim Wechsel der Unterhaltung stehen, damit Filter und Stelle erhalten bleiben.
function seiteGeteilt(vorfilter = '') {
  return el('main', { class: 'geteilt', 'data-vorfilter': vorfilter }, seiteEingang(vorfilter), el('div', { class: 'detail' }),
    el('div', { class: 'handgriff-hinweis', role: 'status' }));
}

function detailZeigen(wurzel, nummer, anNachricht = '') {
  wurzel.dataset.detail = nummer ? '1' : '';
  delete wurzel.dataset.vorschau;
  const detail = wurzel.querySelector('.detail');
  detail.replaceChildren(...(nummer ? [seiteUnterhaltung(nummer, anNachricht)] : []));
  detail.scrollTop = 0;  // am Rechner scrollt der Lesebereich für sich: eine neue Wahl beginnt oben (#457)
  for (const a of wurzel.querySelectorAll('a.zeile')) {
    if (a.getAttribute('href') === '#/unterhaltung/' + nummer) a.setAttribute('aria-current', 'true');
    else a.removeAttribute('aria-current');
  }
  if (!nummer) {
    document.title = wurzel.querySelector('h1').textContent;
    vorschauZeigen(wurzel);
  }
}

// Am Rechner steht rechts nie eine leere Fläche (Entwurf A): ohne Wahl zeigt die Seite die erste Unterhaltung der Liste.
// Die Adresse bleibt `#/eingang`; am Handy und Tablet (unter 1100 px) gibt es keine rechte Spalte.
function vorschauZeigen(wurzel) {
  const detail = wurzel.querySelector('.detail');
  const erste = wurzel.querySelector('.bereiche li[data-unterhaltung]');
  if (!erste || detail.firstElementChild || unterhaltungNummer() || !matchMedia('(min-width: 1100px)').matches) return;
  const nummer = erste.dataset.unterhaltung;
  wurzel.dataset.vorschau = nummer;
  detail.replaceChildren(seiteUnterhaltung(nummer));
  erste.querySelector('a.zeile')?.setAttribute('aria-current', 'true');
}

// People (#636, Entwurf A): Suche, eine Zeile „Zuordnungen prüfen“, dann die Personen. Fragen, Zusammengeführtes und „verschieden“
// stehen in der eigenen Ansicht „Zuordnungen“ (`teil === 'zuordnungen'`, #/personen/zuordnungen) mit ‹ People zurück.
function seitePersonen(teil) {
  const zuordnungen = teil === 'zuordnungen';
  const feld = el('input', { type: 'search', id: 'personen-suche', 'aria-label': t('web.personen.suchen'), placeholder: t('web.personen.suchen'), autocomplete: 'off' });
  const zuordnungenZeile = el('a', { class: 'zuordnungen-zeile', href: '#/personen/zuordnungen', hidden: '' });
  const vorschlaege = el('section', { class: 'vorschlaege', hidden: '' });
  const zusammen = el('section', { class: 'zusammengefuehrt', hidden: '' });
  const firmenFragen = el('section', { class: 'firma-fragen', hidden: '' });
  const firmenAngelegt = el('section', { class: 'firma-angelegt', hidden: '' });
  const verschieden = el('section', { class: 'verschieden', hidden: '' });
  let verschiedenOffen = false;  // die Liste „verschieden“ ist nur ein Rückweg und bleibt zugeklappt, bis der Betreiber sie öffnet (#389)
  const liste = el('ul', { class: 'personenliste' });
  const leer = versteckt(leerstelle(t(zuordnungen ? 'web.personen.zuordnungen_leer' : 'web.eingang.leer')));
  const fehler = ort();
  let nummer = 0;

  // Ein Verweis je Unterhaltung und Tag (#588): zwei Mails derselben Unterhaltung am selben Tag ergäben zwei gleich lautende Verweise.
  const dedupe = (belege) => [...new Map(belege.map((b) => [b.unterhaltung + '|' + gelerntTag(b.zeit), b])).values()];
  // Tragen beide Personen denselben Namen, steht er nur einmal im Titel (#588); die Adressen darunter unterscheiden sie.
  const paarTitel = (a, b) => el('b', {}, personLink(a, a.name), ...(a.name === b.name ? [] : [' · ', personLink(b, b.name)]));

  function belegVerweise(alle) {
    const belege = dedupe(alle);
    return belege.length ? el('p', { class: 'belege' }, ...belege.map((b) => el('a', { class: 'verweis', href: '#/unterhaltung/' + b.unterhaltung,
      text: fmt(t('web.beleg.vom'), { art: t(b.kanal === 'mail' ? 'web.beleg.mail' : 'web.beleg.nachricht'), wann: gelerntTag(b.zeit) }) }))) : null;
  }

  function entscheidenKnopf(v, aktion, text, haupt, daten = () => ({})) {
    const k = el('button', { type: 'button', class: 'knopf', text });
    if (haupt) k.classList.add('haupt');
    k.addEventListener('click', async () => {
      k.disabled = true;
      try {
        await senden('/api/vorschlaege/' + v.id + '/' + aktion, daten());
        laden();
      } catch {
        fehler.fehler(t('web.fehler'));
        k.disabled = false;
      }
    });
    return k;
  }

  // Zugeklappt: nur eine Zeile. Aufgeklappt je Paar Claudes Begründung und „Doch dieselbe Person“; ein „Nein“ gibt es hier nicht.
  function verschiedenKarte(v) {
    const [a, b] = v.personen;
    return el('div', { class: 'karte' }, paarTitel(a, b),
      ...[...a.kennungen, ...b.kennungen].map((k) => el('small', { class: 'nebenzeile', text: kennungName(k.art) + ' ' + k.wert })),
      ...(v.urteil_text ? [el('p', { class: 'grund', text: v.urteil_text })] : []), ...[belegVerweise(v.belege_verweise ?? [])].filter(Boolean),
      el('div', { class: 'knoepfe' }, entscheidenKnopf(v, 'annehmen', t('web.personen.doch'), false)));
  }

  function verschiedenZeigen(liste) {
    verschieden.hidden = liste.length === 0;
    const zu = el('button', { type: 'button', class: 'zu', 'aria-expanded': String(verschiedenOffen),
      text: fmt(t('web.personen.verschieden'), { n: liste.length }) + ' ' + t('web.personen.anzeigen') });
    zu.addEventListener('click', () => { verschiedenOffen = !verschiedenOffen; verschiedenZeigen(liste); });
    verschieden.replaceChildren(...(liste.length ? [zu, ...(verschiedenOffen ? liste.map(verschiedenKarte) : [])] : []));
  }

  function vorschlag(v) {
    const [a, b] = v.personen;
    // Je Grund ein Satz „Warum: …“; bei Claude dessen eigener Text (bleibt Text).
    const warum = v.gruende.map((g) => el('p', { class: 'grund', text: t('web.personen.warum') + ' '
      + (g.grund === 'claude' && g.text ? g.text : t('web.personen.grund.' + g.grund)) }));
    // Zweifel: Claudes Begründung und die Belege, auf die sie sich stützt (#389); entschieden wird weiter vom Betreiber.
    const zweifel = v.gruende.find((g) => g.urteil === 'zweifel' && g.urteil_text);
    const wahl = adressenWahl(v, a, b);
    const karte = el('div', { class: 'karte' }, paarTitel(a, b), el('p', { class: 'leise-satz', text: fmt(t('web.personen.adressen_von'), { name: a.name }) }),
      wahl.liste, ...warum,
      ...(zweifel ? [el('p', { class: ['grund', 'unsicher'], text: fmt(t('web.personen.unsicher'), { grund: zweifel.urteil_text }) })] : []));
    const belege = belegVerweise(v.gruende.flatMap((g) => g.belege_verweise ?? []));
    if (belege) karte.append(belege);
    karte.append(wahl.hinweis, el('div', { class: 'knoepfe' }, entscheidenKnopf(v, 'verwerfen', t('web.personen.nein'), false), wahl.knopf),
      el('p', { class: 'leise-satz', text: fmt(t('web.personen.adressen_satz'), { name: a.name }) }));
    return karte;
  }

  // #415 (Entwurf A): je Adresse ein Häkchen, Sammeladressen einer Firma nicht angehakt. Was nicht angehakt ist, bleibt ein eigener
  // Kontakt; zusammenführen lässt sich nur, wenn von beiden Personen mindestens eine Adresse angehakt ist. Ist der Knopf deshalb
  // gesperrt, sagt er es (#635): kein Zählwort, das nicht stimmt, und ein Hinweis mit der Adresse (beide Personen tragen oft denselben Namen).
  function adressenWahl(v, a, b) {
    const zeilen = [a, b].flatMap((p) => p.kennungen.map((k) => ({ p, k, kasten: el('input', { type: 'checkbox' }), unter: el('small') })));
    const knopf = entscheidenKnopf(v, 'annehmen', '', true,
      () => ({ ohne: zeilen.filter((z) => !z.kasten.checked).map(({ k }) => ({ art: k.art, wert: k.wert })) }));
    const hinweis = el('p', { class: ['leise-satz', 'zusammen-hinweis'], id: 'zusammen-hinweis-' + v.id, hidden: true });
    const auffrischen = () => {
      for (const { k, kasten, unter } of zeilen) {
        const art = k.sammel ? t('web.personen.sammeladresse') : kennungName(k.art) + ' · '
          + (k.unterhaltungen === 1 ? t('web.personen.unterhaltungen_eins') : fmt(t('web.personen.unterhaltungen_mehr'), { n: k.unterhaltungen ?? 0 }));
        unter.textContent = kasten.checked ? art : art + ' · ' + t('web.personen.bleibt_eigen');
      }
      const an = zeilen.filter((z) => z.kasten.checked);
      const leer = [a, b].find((p) => !an.some((z) => z.p === p));
      knopf.textContent = leer ? t('web.personen.zusammen_gesperrt') : fmt(t('web.personen.adressen_zusammen'), { n: an.length });
      knopf.disabled = !!leer;
      hinweis.hidden = !leer;
      hinweis.textContent = leer ? fmt(t('web.personen.zusammen_nichts'), { wert: leer.kennungen[0].wert }) : '';
      if (leer) knopf.setAttribute('aria-describedby', hinweis.id); else knopf.removeAttribute('aria-describedby');
    };
    const liste = el('ul', { class: 'wahl' }, ...zeilen.map((z) => {
      z.kasten.checked = !z.k.sammel;
      z.kasten.addEventListener('change', auffrischen);
      return el('li', {}, el('label', {}, z.kasten, el('span', { class: 'text' }, el('b', { text: z.k.wert }), z.unter)));
    }));
    auffrischen();
    return { liste, knopf, hinweis };
  }

  // Was Dienst oder Claude selbst zusammengeführt hat, 14 Tage lang (#361, Entwurf A); „Trennen“ steht an der Person.
  function zusammenZeile(z) {
    const marke = z.wer === 'claude' ? t('web.personen.von_claude') : t('web.personen.feste_regel');
    const klein = fmt(t('web.personen.zusammen_zeile'), { arten: z.person.arten.map(kennungName).join(', '), tag: gelerntTag(z.am) });
    return el('li', {}, el('a', { href: '#/personen/' + z.person.id }, el('b', { text: z.person.name }), ' ', el('span', { class: 'marke', text: marke }),
      el('small', { class: 'nebenzeile', text: klein })));
  }

  function zeile(p) {
    const klein = p.letzter ? fmt(t('web.personen.zuletzt'), { wann: wann(p.letzter), kanaele: kanalNamen(p.kanaele) }) : t('web.personen.kein_kontakt');
    return el('li', {}, el('a', { href: '#/personen/' + p.id }, el('b', { text: p.name }), el('small', { class: 'nebenzeile', text: klein })));
  }

  // Die Zeile auf People: grüne Zahl nur für offene Fragen; ohne jeden Inhalt der Ansicht entfällt sie.
  function zeileZeigen(fragen, z, verschiedenZahl, firmen = 0) {
    const claude = z.filter((x) => x.wer === 'claude').length;
    const teile = [...(fragen ? [fragen === 1 ? t('web.personen.offene_fragen_eins') : fmt(t('web.personen.offene_fragen_mehr'), { n: fragen })] : []),
      ...(claude ? [fmt(t('web.personen.von_claude_zusammen'), { n: claude })] : []),
      ...(firmen ? [firmen === 1 ? t('web.personen.firma_angelegt_eins') : fmt(t('web.personen.firma_angelegt_mehr'), { n: firmen })] : [])];
    zuordnungenZeile.hidden = !fragen && !z.length && !verschiedenZahl && !firmen;
    zuordnungenZeile.replaceChildren(el('span', { class: 'text' }, el('b', { text: t('web.personen.zuordnungen') }),
      ...(teile.length ? [el('small', { text: teile.join(' · ') })] : [])),
    ...(fragen ? [el('b', { class: 'zahl', text: String(fragen) })] : []), el('span', { class: 'pfeil', 'aria-hidden': 'true', text: '›' }));
  }

  async function laden() {
    const mein = ++nummer;
    const q = zuordnungen ? '' : feld.value.trim();
    try {
      const [l, roh, zg, vs, ff] = await Promise.all([zuordnungen ? { personen: [] } : holen('/api/personenliste' + (q ? '?q=' + encodeURIComponent(q) : '')),
        q ? { vorschlaege: [] } : holen('/api/vorschlaege'), q ? { zusammenfuehrungen: [] } : holen('/api/zusammenfuehrungen'),
        q ? { vorschlaege: [] } : holen('/api/vorschlaege?stand=verschieden'), q ? { fragen: [], angelegt: [] } : holen('/api/firmen/fragen').catch(() => ({ fragen: [], angelegt: [] }))]);  // ohne Netz nicht im Vorrat
      if (mein !== nummer) return;
      // Entschieden wird je Paar: Mehrere Gründe für dasselbe Paar ergeben nur eine Karte.
      const paare = new Map();
      const v = { vorschlaege: roh.vorschlaege.filter((x) => {
        const paar = x.personen.map((p) => p.id).sort().join('-');
        if (paare.has(paar)) { paare.get(paar).gruende.push(x); return false; }
        paare.set(paar, x);
        x.gruende = [x];
        return true;
      }) };
      fehler.leeren();
      liste.replaceChildren(...l.personen.map(zeile));
      const gesehen = new Set();  // je Paar eine Zeile, auch wenn mehrere Gründe dazu führten
      const verschiedenListe = vs.vorschlaege.filter((x) => { const k = x.personen.map((p) => p.id).sort().join('-'); return !gesehen.has(k) && gesehen.add(k); });
      const z = zg.zusammenfuehrungen;
      if (!zuordnungen) {
        zeileZeigen(v.vorschlaege.length + ff.fragen.length, z, verschiedenListe.length, ff.angelegt.length);
        leer.hidden = l.personen.length > 0;
        return;
      }
      leer.hidden = v.vorschlaege.length + z.length + verschiedenListe.length + ff.fragen.length + ff.angelegt.length > 0;
      firmenZuordnungen(firmenFragen, firmenAngelegt, ff, { belegVerweise, laden, fehler });
      vorschlaege.hidden = v.vorschlaege.length === 0;
      vorschlaege.replaceChildren(...(v.vorschlaege.length
        ? [el('h2', { text: fmt(t('web.personen.vorschlaege'), { n: v.vorschlaege.length }) }), ...v.vorschlaege.map(vorschlag)] : []));
      zusammen.hidden = z.length === 0;
      zusammen.replaceChildren(...(z.length
        ? [el('h2', { text: fmt(t('web.personen.zusammengefuehrt'), { n: z.length }) }), el('ul', { class: 'personenliste' }, ...z.map(zusammenZeile))] : []));
      verschiedenZeigen(verschiedenListe);
    } catch {
      if (mein === nummer) fehler.fehler(t('web.fehler'));
    }
  }
  let warten;
  feld.addEventListener('input', () => { clearTimeout(warten); warten = setTimeout(laden, 200); });
  laden();
  if (zuordnungen) {
    frischAn(vorschlaege, laden);
    return el('main', { class: 'personen-seite' }, el('a', { class: 'zurueck', href: '#/personen', text: '‹ ' + t('web.nav.personen') }),
      el('h1', { text: t('web.personen.zuordnungen_titel') }), el('p', { class: 'leise-satz', text: t('web.personen.zuordnungen_satz') }),
      fehler, firmenFragen, firmenAngelegt, vorschlaege, zusammen, verschieden, leer);
  }
  frischAn(liste, laden);
  return el('main', { class: 'personen-seite' }, el('h1', { text: t('web.nav.personen') }), personenSchalter('personen'), feld, zuordnungenZeile, fehler, liste, leer);
}

// „Eine Firma?“ und „Firma angelegt“ in Zuordnungen (#655, Konzept #639): je Frage die Personen der Firmenadresse, Claudes Zweifel oder
// der Name aus den Signaturen, die Belege, der Bezug zur Wahl und „Nein“ / „Firma anlegen“; je von Claude angelegter Firma Grund,
// Belege und „Rückgängig“ (die Firma ist dann ganz weg).
function firmenZuordnungen(fragenTeil, angelegtTeil, daten, { belegVerweise, laden, fehler }) {
  const namen = (personen) => new Intl.ListFormat(document.documentElement.lang || undefined, { type: 'conjunction' }).format(personen);
  const knopf = (pfad, text, haupt, koerper = () => ({})) => {
    const k = el('button', { type: 'button', class: haupt ? ['knopf', 'haupt'] : 'knopf', text });
    k.addEventListener('click', async () => {
      k.disabled = true;
      try { await senden(pfad, koerper()); laden(); } catch { fehler.fehler(t('web.fehler')); k.disabled = false; }
    });
    return k;
  };
  const frage = (f) => {
    const wahl = el('select', { 'aria-label': t('web.firma.dein_bezug') },
      ...FIRMA_BEZUEGE.map((b) => el('option', { value: b, text: t('web.firmen.bezug.' + b) })));
    wahl.value = 'sonstiges';
    const grund = f.urteil === 'zweifel' ? fmt(t('web.firmen.frage_unklar'), { grund: f.text })
      : (f.signatur ? fmt(t('web.firmen.frage_signatur'), { name: f.signatur }) : '');
    return el('div', { class: 'karte' }, el('b', { text: f.name }),
      el('p', { text: fmt(t('web.firmen.frage_satz'), { namen: namen(f.personen.map((p) => p.name)), adresse: f.domain }) }),
      ...(grund ? [el('p', { class: ['grund', 'unsicher'], text: grund })] : []), ...[belegVerweise(f.belege_verweise ?? [])].filter(Boolean),
      el('label', { class: ['leise-satz', 'bezug-wahl'] }, t('web.firma.dein_bezug') + ' ', wahl),
      el('div', { class: 'knoepfe' }, knopf('/api/firmen/fragen/' + f.id + '/nein', t('web.personen.nein'), false),
        knopf('/api/firmen/fragen/' + f.id + '/ja', t('web.firmen.frage_anlegen'), true, () => ({ bezug: wahl.value }))));
  };
  const angelegt = (a) => el('div', { class: 'karte' },
    el('p', { class: 'kopf' }, el('a', { href: '#/personen/firmen/' + a.firma.id }, el('b', { text: a.firma.name })), ' ', el('span', { class: 'marke', text: t('web.personen.von_claude') })),
    el('p', { text: fmt(t('web.firmen.angelegt_satz'), { namen: namen(a.firma.personen.map((p) => (p.rolle ? p.name + ' (' + p.rolle + ')' : p.name))),
      tag: gelerntTag(a.am), bezug: t('web.firmen.bezug.' + a.firma.bezug) }) }),
    el('p', { class: 'grund', text: t('web.personen.warum') + ' ' + a.text }), ...[belegVerweise(a.belege_verweise ?? [])].filter(Boolean),
    el('div', { class: 'knoepfe' }, knopf('/api/firmen/fragen/' + a.id + '/zuruecknehmen', t('web.firmen.rueckgaengig'), false)));
  fragenTeil.hidden = daten.fragen.length === 0;
  fragenTeil.replaceChildren(...(daten.fragen.length ? [el('h2', { text: fmt(t('web.firmen.fragen'), { n: daten.fragen.length }) }), ...daten.fragen.map(frage)] : []));
  angelegtTeil.hidden = daten.angelegt.length === 0;
  angelegtTeil.replaceChildren(...(daten.angelegt.length ? [el('h2', { text: fmt(t('web.firmen.angelegt'), { n: daten.angelegt.length }) }), ...daten.angelegt.map(angelegt)] : []));
}

// ---- Firmen unter People (#654, Konzept #639) ------------------------------------------------------------------

const FIRMA_BEZUEGE = ['beteiligt', 'dienstleister', 'kunde', 'sonstiges'];

// „Personen | Firmen“ über der Suche, im Stil der Ansichtswahl der Inbox; die Ansicht steht in der Adresse.
function personenSchalter(aktuell) {
  return el('div', { class: 'personen-schalter', role: 'group', 'aria-label': t('web.personen.ansicht') },
    ...['personen', 'firmen'].map((a) => {
      const knopf = el('button', { type: 'button', 'aria-pressed': String(a === aktuell), text: t('web.personen.ansicht_' + a) });
      knopf.addEventListener('click', () => { if (a !== aktuell) location.hash = a === 'firmen' ? '#/personen/firmen' : '#/personen'; });
      return knopf;
    }));
}

// Eine Handlung an einer Firma meldet sich mit „Rückgängig“; der Dienst nimmt genau diese eine Handlung zurück.
function firmaHinweis(stelle, satz, aenderung, danach) {
  const knopf = el('button', { type: 'button', class: 'link', text: t('web.firma.rueckgaengig') });
  knopf.addEventListener('click', async () => {
    knopf.disabled = true;
    try {
      await senden(`/api/firmen/aenderungen/${aenderung}/zuruecknehmen`, {});
      stelle.replaceChildren(el('span', { class: 'text', text: t('web.firma.zurueckgenommen') }));
      danach();
    } catch (f) {
      stelle.replaceChildren(el('span', { class: 'text', text: f.meldung ?? t('web.fehler') }));
    }
  });
  stelle.replaceChildren(el('span', { class: 'text', text: satz }), knopf);
}

function seiteFirmen() {
  const feld = el('input', { type: 'search', id: 'firmen-suche', 'aria-label': t('web.firmen.suchen'), placeholder: t('web.firmen.suchen'), autocomplete: 'off' });
  const liste = el('ul', { class: 'personenliste' });
  const leer = versteckt(leerstelle(t('web.firmen.leer')));
  const fehler = ort();
  const hinweis = el('div', { class: 'firma-hinweis', role: 'status' });
  let nummer = 0;

  const zeile = (f) => {
    const klein = [t('web.firmen.bezug.' + f.bezug), ...(f.ansprechpartner.length ? [f.ansprechpartner.join(', ')] : []),
      ...(f.letzter ? [fmt(t('web.firmen.zuletzt'), { wann: wann(f.letzter) })] : [])].join(' · ');
    return el('li', {}, el('a', { href: '#/personen/firmen/' + f.id }, el('b', { text: f.name }),
      ...(f.wartet ? [' ', el('span', { class: 'marke', text: t('web.eingang.wartet') })] : []), el('small', { class: 'nebenzeile', text: klein })));
  };
  async function laden() {
    const mein = ++nummer;
    const q = feld.value.trim();
    try {
      const { firmen } = await holen('/api/firmenliste' + (q ? '?q=' + encodeURIComponent(q) : ''));
      if (mein !== nummer) return;
      fehler.leeren();
      liste.replaceChildren(...firmen.map(zeile));
      leer.hidden = firmen.length > 0 || q !== '';
    } catch {
      if (mein === nummer) fehler.fehler(t('web.fehler'));
    }
  }
  // Der Plus-Knopf klappt ein kleines Formular auf: Name und Bezug, die Adressen kommen auf der Seite der Firma dazu.
  const name = el('input', { type: 'text', id: 'firma-name', 'aria-label': t('web.firmen.name'), placeholder: t('web.firmen.name'), maxlength: '120', autocomplete: 'off' });
  const bezug = el('select', { 'aria-label': t('web.firma.dein_bezug') }, ...FIRMA_BEZUEGE.map((b) => el('option', { value: b, text: t('web.firmen.bezug.' + b) })));
  const anlegen = el('button', { type: 'submit', class: 'knapp', text: t('web.firmen.anlegen') });
  const formular = el('form', { class: 'firma-neu', hidden: '' }, name, bezug, anlegen);
  const plus = el('button', { type: 'button', class: 'plus-knopf', 'aria-label': t('web.firmen.neu'), 'aria-expanded': 'false', text: '+' });
  plus.addEventListener('click', () => {
    formular.hidden = !formular.hidden;
    plus.setAttribute('aria-expanded', String(!formular.hidden));
    if (!formular.hidden) name.focus();
  });
  formular.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!name.value.trim()) return;
    anlegen.disabled = true;
    try {
      const r = await senden('/api/firmen', { name: name.value, bezug: bezug.value, adressen: [] });
      name.value = '';
      formular.hidden = true;
      plus.setAttribute('aria-expanded', 'false');
      firmaHinweis(hinweis, t('web.firma.hinweis_angelegt'), r.aenderung, laden);
      await laden();
    } catch (f) {
      fehler.fehler(f.meldung ?? t('web.fehler'));
    } finally {
      anlegen.disabled = false;
    }
  });
  let warten;
  feld.addEventListener('input', () => { clearTimeout(warten); warten = setTimeout(laden, 200); });
  laden();
  frischAn(liste, laden);
  return el('main', { class: 'personen-seite' }, el('h1', { text: t('web.nav.personen') }), personenSchalter('firmen'),
    el('div', { class: 'suchzeile' }, feld, plus), formular, fehler, hinweis, liste, leer);
}

// Titel einer Unterhaltung auf der Firmenseite (#671): wie in der Inbox-Zeile das Gegenüber, bei einem Chat ohne Betreff dazu der Kanal
// und der Anfang der letzten Nachricht („Ida Sommer · WhatsApp – Wir fahren gleich los …“); Mails behalten ihren Betreff.
function firmaUnterhaltungTitel(u) {
  if (u.titel && u.konto.kanal === 'mail') return u.titel;
  const gegenueber = u.gegenueber || u.beteiligte?.find((b) => !b.eigen);
  const anderer = gegenueber ? nameVon(gegenueber) : '';
  const name = u.art === 'gruppe' ? u.titel || anderer : anderer || u.titel;
  if (!name) return u.titel || t('web.eingang.ohne_titel');
  const anfang = (u.letzte?.auszug ?? '').replace(/\s+/g, ' ').trim();
  const kurz = anfang.length > 40 ? anfang.slice(0, 40).trimEnd() + ' …' : anfang;
  return `${name} · ${t('web.kanal.' + u.konto.kanal)}${kurz ? ' – ' + kurz : ''}`;
}

// Die Seite einer Firma: Bezug und Adressen, Ansprechpartner mit Rolle, Vorgänge, letzte Unterhaltungen, „Dein Bezug“, Adressen.
function seiteFirma(id) {
  const kopf = el('h1');
  const unter = el('p', { class: 'leise-satz' });
  const rest = el('div', { class: 'person-inhalt' });
  const fehler = ort();
  const hinweis = el('div', { class: 'firma-hinweis', role: 'status' });
  const karte = (...kinder) => el('div', { class: 'karte' }, ...kinder);
  const tun = async (pfad, daten, satz, meldung = fehler) => {
    try {
      const r = await senden(`/api/firmen/${id}/${pfad}`, daten);
      fehler.leeren();
      firmaHinweis(hinweis, satz, r.aenderung, laden);
      await laden();
      return true;
    } catch (f) {
      meldung.fehler(f.meldung ?? t('web.fehler'));
      return false;
    }
  };

  const punkt = (text, ablauf) => {
    const knopf = el('button', { type: 'button', text });
    knopf.addEventListener('click', ablauf);
    return knopf;
  };

  // Eine Angabe zum Lesen mit „⋯“ (#746, BED-13): Das Feld erscheint nur an dieser Zeile und nur zum Ändern. `speichern` liefert zum
  // eingegebenen Wert den Auftrag für `tun` oder nichts, wenn sich nichts ändert.
  function angabe(schluessel, inhalt, { menue, aendern, feldNeu, speichern, weitere = [], klasse = [] }) {
    const karte = el('div', { class: ['karte', 'angabe', ...klasse], 'data-zeile': schluessel });
    const lesen = () => karte.replaceChildren(el('div', { class: 'angabe-inhalt' }, ...inhalt), mehrMenue(menue, [punkt(aendern, bearbeiten), ...weitere]));
    const zurueck = () => { lesen(); karte.querySelector('summary').focus(); };
    function bearbeiten() {
      const feld = feldNeu();
      const meldung = ort();
      const ja = el('button', { type: 'submit', class: ['knapp', 'voll'], text: t('web.firma.speichern') });
      const nein = el('button', { type: 'button', class: 'knapp', text: t('web.firmen.abbrechen') });
      nein.addEventListener('click', zurueck);
      const formular = el('form', { class: 'firma-angabe' }, feld, el('div', { class: 'knoepfe' }, nein, ja), meldung);
      formular.addEventListener('keydown', (e) => { if (e.key === 'Escape') { e.preventDefault(); zurueck(); } });
      formular.addEventListener('submit', async (e) => {
        e.preventDefault();
        const auftrag = speichern(feld.value);
        if (!auftrag) return zurueck();
        ja.disabled = true;
        if (await tun(...auftrag, meldung)) rest.querySelector(`[data-zeile="${schluessel}"] summary`)?.focus();
        else { ja.disabled = false; feld.focus(); }
      });
      karte.replaceChildren(formular);
      feld.focus();
    }
    lesen();
    return karte;
  }

  const textFeld = (wert, name, mehr = {}) => () => el('input', { type: 'text', value: wert, 'aria-label': name, autocomplete: 'off', ...mehr });

  function personZeile(p) {
    const weg = punkt(t('web.firma.entfernen'), () => tun('personen/loesen', { person: p.id }, fmt(t('web.firma.hinweis_entfernt'), { name: p.name })));
    const link = el('a', { class: 'angabe-link', href: '#/personen/' + p.id }, el('b', { text: p.name }), ...(p.rolle ? [el('small', { text: p.rolle })] : []));
    return angabe(`person-${p.id}`, [link], {
      klasse: ['firma-person'], weitere: [weg],
      menue: fmt(t('web.firma.mehr_zu'), { name: p.name }),
      aendern: t(p.rolle ? 'web.firma.rolle_aendern' : 'web.firma.rolle_ergaenzen'),
      feldNeu: textFeld(p.rolle, fmt(t('web.firma.rolle_von'), { name: p.name }), { maxlength: '120', placeholder: t('web.firma.rolle') }),
      speichern: (wert) => wert.trim() !== p.rolle && ['personen/rolle', { person: p.id, rolle: wert }, t('web.firma.hinweis_geaendert')],
    });
  }

  function ansprechpartner(f, personen) {
    const zeilen = f.personen.map(personZeile);
    const dabei = new Set(f.personen.map((p) => p.id));
    const wahl = el('select', { 'aria-label': t('web.firma.person_waehlen') }, el('option', { value: '', text: t('web.firma.person_waehlen') }),
      ...personen.filter((p) => !dabei.has(p.id)).map((p) => el('option', { value: String(p.id), text: p.name })));
    const neueRolle = el('input', { type: 'text', maxlength: '120', placeholder: t('web.firma.rolle'), 'aria-label': t('web.firma.rolle'), autocomplete: 'off' });
    const dazu = el('button', { type: 'submit', class: 'knapp', text: t('web.firma.hinzufuegen') });
    const formular = el('form', { class: 'firma-neu', hidden: '' }, wahl, neueRolle, dazu);
    formular.addEventListener('submit', (e) => {
      e.preventDefault();
      if (wahl.value) tun('personen', { person: Number(wahl.value), rolle: neueRolle.value }, t('web.firma.hinweis_geaendert'));
    });
    const auf = el('button', { type: 'button', class: 'knapp', 'aria-expanded': 'false', text: t('web.firma.person_hinzufuegen') });
    auf.addEventListener('click', () => { formular.hidden = !formular.hidden; auf.setAttribute('aria-expanded', String(!formular.hidden)); });
    return [el('h2', { text: t('web.firma.ansprechpartner') }), ...(zeilen.length ? zeilen : [el('p', { class: 'leise', text: t('web.firma.keine_personen') })]), auf, formular];
  }

  function bezugWahl(f) {
    return [el('h2', { text: t('web.firma.dein_bezug') }), el('div', { class: ['personen-schalter', 'bezug'], role: 'group', 'aria-label': t('web.firma.dein_bezug') },
      ...FIRMA_BEZUEGE.map((b) => {
        const knopf = el('button', { type: 'button', 'aria-pressed': String(b === f.bezug), text: t('web.firmen.bezug.' + b) });
        knopf.addEventListener('click', () => { if (b !== f.bezug) tun('bezug', { bezug: b }, t('web.firma.hinweis_geaendert')); });
        return knopf;
      }))];
  }

  function adressenFeld(f) {
    const inhalt = f.adressen.length ? f.adressen.map((a) => el('p', { text: a })) : [el('p', { class: 'leise', text: t('web.firma.keine_adressen') })];
    return [el('h2', { text: t('web.firma.adressen') }), angabe('adressen', inhalt, {
      menue: t('web.firma.mehr_adressen'),
      aendern: t(f.adressen.length ? 'web.firma.adressen_aendern' : 'web.firma.adressen_ergaenzen'),
      feldNeu: textFeld(f.adressen.join(', '), t('web.firma.adressen'), { id: 'firma-adressen', autocapitalize: 'none', spellcheck: 'false' }),
      speichern: (wert) => {
        const adressen = wert.split(/[,\s]+/).filter(Boolean);
        return adressen.join() !== f.adressen.join() && ['adressen', { adressen }, t('web.firma.hinweis_geaendert')];
      },
    }), el('p', { class: ['klein', 'leise'], text: t('web.firma.adressen_satz') })];
  }

  // Der Name der Firma (#671): wie die Adressen als Text mit „⋯“; „Rückgängig“ kommt wie bei den übrigen Angaben der Seite.
  function namenFeld(f) {
    return [el('h2', { text: t('web.firma.name') }), angabe('name', [el('p', { text: f.name })], {
      menue: t('web.firma.mehr_name'),
      aendern: t('web.firma.name_speichern'),
      feldNeu: textFeld(f.name, t('web.firma.name'), { id: 'firma-name', maxlength: '120' }),
      speichern: (wert) => wert.trim() !== f.name && ['umbenennen', { name: wert }, t('web.firma.hinweis_umbenannt')],
    })];
  }

  // „✦ Was gerade läuft“ (#656): nur, wenn Claude etwas geschrieben hat; je Punkt der Verweis auf die Nachricht, darunter leise, wer fehlt.
  function lauf(stand, ohne) {
    if (!stand?.punkte.length) return [];
    const namen = new Intl.ListFormat(document.documentElement.lang || undefined, { type: 'conjunction' }).format(ohne);
    return [el('div', { class: ['karte', 'firma-lauf'] }, el('h2', { text: t('web.firma.lauf.titel') }),
      ...stand.punkte.map((punkt) => el('p', {}, punkt.text, ...punkt.belege.flatMap((b) => [' ', el('a', { class: 'verweis', href: '#/unterhaltung/' + b.unterhaltung,
        text: fmt(t('web.beleg.vom'), { art: t(b.kanal === 'mail' ? 'web.beleg.mail' : 'web.beleg.nachricht'), wann: gelerntTag(b.zeit) }) })]))),
      el('p', { class: ['klein', 'leise'], text: [t('web.firma.lauf.von_claude'),
        ...(ohne.length ? [fmt(t(ohne.length === 1 ? 'web.firma.lauf.ohne_eine' : 'web.firma.lauf.ohne_mehrere'), { namen })] : [])].join(' ') }))];
  }

  async function laden() {
    try {
      const [{ firma: f, unterhaltungen, vorgaenge, lauf: stand, nicht_fuer_claude: ohne, claude_verlauf: verlauf }, { personen }] = await Promise.all([holen(`/api/firmen/${id}/ansicht`), holen('/api/personenliste')]);
      if (f.id !== Number(id)) {  // alter Link einer Firma, die in dieser aufgegangen ist (#741): weiter zur bleibenden
        if (!kopf.isConnected) return;
        weg.pop();
        location.replace('#/personen/firmen/' + f.id);
        return;
      }
      fehler.leeren();
      kopf.textContent = f.name;
      document.title = f.name;
      unter.textContent = [t('web.firmen.bezug.' + f.bezug), ...f.adressen].join(' · ');
      const basis = `/api/firmen/${id}`;  // ✦ wie an der Person (#680), gleich unter „Was gerade läuft“ (#656): erst „Übernehmen“ ändert die Firma
      rest.replaceChildren(...lauf(stand, ohne), claudeHinweis(basis, verlauf || [], () => holen(`${basis}/ansicht`).then((a) => a.claude_verlauf), laden),
        ...ansprechpartner(f, personen),
        ...(vorgaenge.length ? [el('h2', { text: t('web.firma.vorgaenge') }),
          ...vorgaenge.map((v) => karte(el('p', {}, el('a', { class: 'person-link', href: '#/vorgaenge/' + v.id }, el('b', { text: v.name })))))] : []),
        ...(unterhaltungen.length ? [el('h2', { text: t('web.firma.unterhaltungen') }),
          ...unterhaltungen.map((u) => karte(el('p', {}, el('a', { class: 'person-link', href: '#/unterhaltung/' + u.id, text: firmaUnterhaltungTitel(u) }),
            el('small', { class: 'nebenzeile', text: wann(u.letzte_zeit) }))))] : []),
        ...bezugWahl(f), ...namenFeld(f), ...adressenFeld(f));
    } catch {
      fehler.fehler(t('web.fehler'));
    }
  }
  laden();
  return el('main', { class: 'personen-seite' }, zurueckLink('#/personen/firmen'), kopf, unter, fehler, hinweis, rest);
}

// „‹ Zurück“ von Unterhaltung, Termin und Person (#99): dorthin, woher man kam (die Seite davor im Weg-Stapel), sonst
// `standard`. Liefert Ziel und Beschriftung.
const RUECKWEGE = [[/^#\/ueberblick$/, 'web.ueberblick.titel'], [/^#\/eingang(\/wartet)?$/, 'web.nav.eingang'],
  [/^#\/unterhaltung\/\d+(\/nachricht\/\d+)?$/, 'web.person.zurueck_unterhaltung'], [/^#\/termine$/, 'web.nav.termine'],
  [/^#\/termine\/\d+$/, 'web.person.zurueck_termin'], [/^#\/suche$/, 'web.nav.suche'], [/^#\/personen\/\d+$/, 'web.rueckweg.person'],
  [/^#\/personen\/zuordnungen$/, 'web.personen.zuordnungen_titel'],
  [/^#\/personen\/firmen\/\d+$/, 'web.rueckweg.firma'], [/^#\/personen\/firmen$/, 'web.firmen.zurueck'],
  [/^#\/personen$/, 'web.person.zurueck'], [/^#\/vorgaenge$/, 'web.nav.vorgaenge']];

function rueckweg(standard) {
  const davor = weg.length > 1 ? weg[weg.length - 2] : '';
  const ziel = RUECKWEGE.some(([muster]) => muster.test(davor)) ? davor : standard;
  return [ziel, t(RUECKWEGE.find(([muster]) => muster.test(ziel))[1])];
}

function zurueckLink(standard) {
  const [ziel, text] = rueckweg(standard);
  return el('a', { class: 'zurueck', href: ziel, text: '‹ ' + text });
}

// Name einer bekannten Person als Link zu ihrer Seite; ohne Person bleibt es Text.
const personLink = (person, inhalt) => (person ? el('a', { class: 'person-link', href: '#/personen/' + person.id }, inhalt) : inhalt);

function personTerminZeile(x) {
  const zeit = x.ganztags ? t('web.termine.ganztags') : uhr(terminBeginn(x));
  return el('li', {}, el('a', { class: 'termin', href: '#/termine/' + x.id },
    el('span', { class: 'zeit', text: kurzTag(terminBeginn(x)) }),
    el('div', {}, el('p', { class: 'titel', text: x.titel }), el('p', { class: 'herkunft', text: [zeit, x.konto.bezeichnung].join(' · ') }))));
}

function personUnterhaltungen(id, p, erste) {
  const liste = el('ul', { class: 'eingang' }, ...erste.unterhaltungen.map(zeile));
  const alle = el('button', { type: 'button', class: 'mehr', text: t('web.person.alle_anzeigen') });
  alle.hidden = !erste.weiter;
  let weiter = erste.weiter;
  alle.addEventListener('click', async () => {
    alle.disabled = true;
    try {
      while (weiter) {
        const daten = await holen('/api/unterhaltungen?' + new URLSearchParams({ person: id, anzahl: '50', vor: weiter }));
        liste.append(...daten.unterhaltungen.map(zeile));
        weiter = daten.weiter;
      }
      alle.hidden = true;
    } catch {
      alle.disabled = false;
    }
  });
  return el('section', { 'data-abschnitt': 'unterhaltungen' },
    el('h2', { text: fmt(t('web.person.unterhaltungen'), { n: p.kontakt.unterhaltungen }) }), liste, alle);
}

function personTermine(kommende, vergangene) {
  if (!kommende.termine.length && !vergangene.termine.length) return [];
  const gruppe = (schluessel, liste) => (liste.length ? [el('h3', { text: t(schluessel) }), el('ul', { class: 'termine' }, ...liste.map(personTerminZeile))] : []);
  return [el('section', { 'data-abschnitt': 'termine' }, el('h2', { text: t('web.person.termine') }),
    ...gruppe('web.person.kommende', kommende.termine), ...gruppe('web.person.vergangene', vergangene.termine))];
}

// ---- „Wer ist das?“ (#89): LinkedIn-Treffer bestätigen, auf Tipp nachschlagen, Nachgeschlagenes prüfen ------------------

const monatJahr = (tag) => new Date(tag).toLocaleDateString(document.documentElement.lang || undefined, { month: 'long', year: 'numeric' });

// Ein Knopf, der etwas an den Dienst schickt und danach die Seite neu lädt; ein Fehler erscheint am Ort, nichts ändert sich.
function werKnopf(text, ablauf, fehler, laden) {
  const b = el('button', { type: 'button', class: 'knopf', text });
  b.addEventListener('click', async () => {
    b.disabled = true;
    fehler.leeren();
    try {
      await ablauf();
      laden();
    } catch (e) {
      fehler.fehler(e.meldung || t('web.fehler'));
      b.disabled = false;
    }
  });
  return b;
}

// „Anfrage kam von dir“ / „Anfrage kam von {name}“, mit dem Tag, wenn LinkedIn ihn nannte (#687).
function anfrageText(x) {
  const mit = x.anfrage.am ? '_am' : '';
  return fmt(t('web.person.wer.anfrage_' + x.anfrage.richtung + mit), { name: x.name, datum: x.anfrage.am ? tagKurz(x.anfrage.am) : '' });
}

// „Verbunden seit März 2019 · Anfrage kam von dir“, soweit bekannt; der Tag der Anfrage nur mit `tag`.
function verbundenText(x, tag = false) {
  return [...(x.verbunden_am ? [fmt(t('web.person.wer.verbunden'), { monat: monatJahr(x.verbunden_am) })] : []), ...(x.anfrage ? [anfrageText(tag ? x : { ...x, anfrage: { ...x.anfrage, am: '' } })] : [])];
}

// Ein kodierter Teil einer Adresse als Text; ein einzelnes „%“ bleibt, wie es ist.
function adressteil(teil) {
  try { return decodeURIComponent(teil); } catch { return teil; }
}

// Der Weg zum Profil (#770); die Adresse nennt der Dienst.
function linkedinLink(adresse, klasse) {
  return el('a', { class: klasse, href: adresse, target: '_blank', rel: ['noopener', 'noreferrer'],
    text: t('web.linkedin.ansehen') });
}

function werTreffer(id, liste, fehler, laden) {
  const sichtbar = liste.filter((x) => x.stand !== 'abgelehnt');
  const teile = sichtbar.length > 1 && sichtbar.some((x) => x.mehrdeutig) ? [el('p', { class: 'leise', text: t('web.person.wer.mehrdeutig') })] : [];
  for (const x of sichtbar) {
    const ok = x.stand === 'bestaetigt';
    const seit = verbundenText(x, true);
    const karte = el('div', { class: ['karte', 'wer-treffer'] },
      el('p', { class: 'klein' }, el('span', { class: 'marke', text: t(ok ? 'web.person.wer.verknuepft' : 'web.person.wer.marke') })),
      el('p', {}, el('b', { text: x.name }), ...(ok ? [] : [' ', el('span', { class: 'leise', text: '· ' + t('web.person.wer.vermutet') })])),
      el('p', { class: 'klein', text: (ok ? [...seit, t('web.person.wer.bestaetigt')] : seit).join(' · ') }));
    if (ok) karte.append(el('p', { class: 'klein' }, linkedinLink(x.adresse, 'li-link')));
    else {
      const weg = (art) => () => senden('/api/personen/' + id + '/linkedin/' + art, { profil: x.profil });
      karte.append(el('p', { class: 'klein', text: t(x.grund === 'aehnlich' ? 'web.person.wer.warum_aehnlich' : 'web.person.wer.warum_genau') }),
        el('div', { class: 'knoepfe' }, werKnopf(t('web.person.wer.passt'), weg('passt'), fehler, laden),
          werKnopf(t('web.person.wer.falsch'), weg('falsch'), fehler, laden)));
    }
    teile.push(karte);
  }
  return teile;
}

// Eine Quelle als Text; als Link nur, wenn sie mit http:// oder https:// beginnt.
const werQuelle = (q) => (/^https?:\/\//i.test(q) ? el('a', { href: q, target: '_blank', rel: ['noopener', 'noreferrer'], text: q }) : el('span', { text: q }));

function werAngabe(text, quelle) {
  const [vorne, hinten = ''] = t('web.person.wer.quelle').split('{quelle}');
  return el('div', { class: 'wer-angabe' }, el('p', { text }), el('p', { class: 'klein' }, vorne, werQuelle(quelle ?? ''), hinten));
}

// `tun(teil, daten)` schickt an die Adresse des Nachschlagens: zur Person oder zum LinkedIn-Kontakt (#770).
function werErgebnis(tun, n, fehler, laden) {
  const ok = n.stand === 'bestaetigt';
  const weg = (art) => () => tun('/' + art, {});
  const am = new Date(n.am).toLocaleDateString(document.documentElement.lang || undefined, { day: 'numeric', month: 'long', year: 'numeric' });
  const angaben = ['rolle', 'firma', 'hintergrund'].map((k) => n[k]).filter((a) => a && a.text);
  return el('section', { class: ['einordnung', 'wer-ergebnis'], 'aria-label': t('web.person.wer.nachgeschlagen') },
    el('p', { class: 'klein' }, el('b', { text: t('web.person.wer.nachgeschlagen') }), ' ', el('span', { class: 'zeichen', text: t('web.person.von_claude') }),
      ' ', el('span', { class: 'zeichen', text: t(ok ? 'web.person.wer.bestaetigt' : 'web.person.wer.ungeprueft') })),
    ...angaben.map((a) => werAngabe(a.text, a.quelle)),
    ...(n.unklar ?? []).map((u) => werAngabe(fmt(t('web.person.wer.unklar'), { unklar: u.text }), u.quelle)),
    el('p', { class: 'klein', text: fmt(t('web.person.wer.am'), { datum: am }) }),
    el('div', { class: 'knoepfe' }, ...(ok ? [werKnopf(t('web.person.wer.stimmt_nicht'), weg('falsch'), fehler, laden)]
      : [werKnopf(t('web.person.wer.passt'), weg('passt'), fehler, laden), werKnopf(t('web.person.wer.falsch'), weg('falsch'), fehler, laden)])));
}

function werFeld(schluessel, wert, geaendert) {
  const nr = 'wer-' + schluessel.split('.').pop();
  const feld = el('input', { id: nr, type: 'text', autocomplete: 'off' });
  feld.value = wert;
  feld.addEventListener('input', geaendert);
  return [el('label', { for: nr, text: t(schluessel) }), feld];
}

// Ohne Ergebnis: was hinausginge, änderbar; gesucht wird erst auf Tipp und nur mit den angezeigten Wörtern.
function werSuche(tun, suchverweis, vorschlag, fehler, laden) {
  if (vorschlag.gesperrt) return [el('p', { class: 'leise', text: t('web.person.wer.gesperrt') })];
  const woerter = { name: vorschlag.name, firma: vorschlag.firma };
  const gesucht = el('p');
  const hinweis = el('p', { class: 'klein' });
  const zeigen = () => {
    gesucht.replaceChildren(t('web.person.wer.gesucht') + ' ', el('b', { text: [woerter.name, woerter.firma].filter(Boolean).join(', ') }));
    hinweis.textContent = t(woerter.firma ? 'web.person.wer.hinweis' : 'web.person.wer.nur_name');
  };
  const [nameLabel, name] = werFeld('web.person.wer.name', woerter.name, () => { woerter.name = name.value; zeigen(); });
  const [firmaLabel, firma] = werFeld('web.person.wer.firma', woerter.firma, () => { woerter.firma = firma.value; zeigen(); });
  const abbrechen = el('button', { type: 'button', class: 'knopf', text: t('web.person.wer.abbrechen') });
  const felder = versteckt(el('div', { class: 'wer-felder' }, nameLabel, name, firmaLabel, firma, el('div', { class: 'knoepfe' }, abbrechen)));
  const aendern = el('button', { type: 'button', class: 'knopf', text: t('web.person.wer.aendern') });
  const los = el('button', { type: 'button', class: ['knopf', 'haupt'], text: t('web.person.wer.los') });
  aendern.addEventListener('click', () => { felder.hidden = false; aendern.hidden = true; name.focus(); });
  abbrechen.addEventListener('click', () => {
    Object.assign(woerter, { name: vorschlag.name, firma: vorschlag.firma });
    name.value = woerter.name;
    firma.value = woerter.firma;
    felder.hidden = true;
    aendern.hidden = false;
    zeigen();
  });
  los.addEventListener('click', async () => {
    los.disabled = true;
    los.textContent = t('web.person.wer.laeuft');
    fehler.leeren();
    try {
      await tun('', { name: woerter.name, firma: woerter.firma });
      laden();
    } catch (e) {
      fehler.fehler(e.meldung || t('web.fehler'));
      los.disabled = false;
      los.textContent = t('web.person.wer.los');
    }
  });
  zeigen();
  return [el('p', { class: 'leise', text: t('web.person.wer.leer') }), gesucht, hinweis, felder, el('div', { class: 'knoepfe' }, los, aendern),
    ...(suchverweis ? [el('p', { class: 'klein' }, el('a', { href: suchverweis, target: '_blank', rel: ['noopener', 'noreferrer'], text: t('web.person.wer.linkedin') }))] : [])];
}

function werAbschnitt(tun, x, vorschlag, fehler, laden, ...davor) {
  const teil = el('div', { class: 'wer-nachschlagen' },
    ...(x.nachgeschlagen ? [werErgebnis(tun, x.nachgeschlagen, fehler, laden)] : werSuche(tun, x.linkedin_suche, vorschlag, fehler, laden)), fehler);
  return el('section', { 'data-abschnitt': 'wer' }, el('h2', { text: t('web.person.wer.titel') }), ...davor, teil);
}

function personWer(id, p, vorschlag, laden) {
  const fehler = ort();
  const tun = (teil, daten) => senden('/api/personen/' + id + '/nachschlagen' + teil, daten);
  return werAbschnitt(tun, p, vorschlag, fehler, laden, ...werTreffer(id, p.linkedin ?? [], fehler, laden));
}

// ---- Seite eines LinkedIn-Kontakts ohne Person (#770): aus der Suche, `#/suche/linkedin/<Profil>` ---------------------

function seiteLinkedinKontakt(profil) {
  const [kopf, rest, fehler] = [el('h1'), el('div', { class: 'person-inhalt' }), ort()];
  const ersetzen = (adresse) => {  // an die Stelle dieser Seite; „‹ Suche“ bleibt der Weg zurück
    weg.pop();
    history.replaceState(null, '', adresse);
    zeigen();
  };
  function aufnehmen(k) {  // das Zurücknehmen unten an der neuen Person führt hierher zurück (BED-04)
    const b = el('button', { type: 'button', class: ['knopf', 'haupt'], text: t('web.linkedin.aufnehmen') });
    b.addEventListener('click', async () => {
      b.disabled = true;
      try {
        const { person, neu } = await senden('/api/linkedin/aufnehmen', { profil });
        if (!kopf.isConnected) return;
        ersetzen('#/personen/' + person);
        if (neu) rueckgaengigZeigen(fmt(t('web.linkedin.aufgenommen'), { name: k.name }),
          () => senden(`/api/personen/${person}/aufnehmen/zurueck`, {}), () => ersetzen('#/suche/linkedin/' + encodeURIComponent(k.profil)));
      } catch (e) {
        fehler.fehler(e.meldung || t('web.fehler'));
        b.disabled = false;
      }
    });
    return b;
  }
  async function laden() {
    try {
      const { kontakt: k } = await senden('/api/linkedin/kontakt', { profil });
      if (!kopf.isConnected) return;
      if (k.person) return ersetzen('#/personen/' + k.person);  // gehört inzwischen einer Person: gleich zu ihr
      fehler.leeren();
      kopf.textContent = k.name;
      document.title = k.name;
      rest.replaceChildren(el('div', { class: ['karte', 'li-kontakt'] },
        el('p', { class: 'klein' }, el('span', { class: 'marke', text: t('web.person.wer.marke') })),
        el('p', { text: verbundenText(k).join(' · ') }),
        ...(k.nachricht ? [] : [el('p', { class: ['klein', 'leise'], text: t('web.linkedin.keine_nachricht') })]),
        el('div', { class: 'knoepfe' }, linkedinLink(k.adresse, 'knopf'), aufnehmen(k))),
      werAbschnitt((teil, daten) => senden('/api/linkedin/nachschlagen' + teil, { profil, ...daten }), k, k.nachschlagen, ort(), laden));
    } catch (e) {
      fehler.fehler(e.meldung || t('web.fehler'));
    }
  }
  laden();
  return el('main', { class: 'personen-seite' }, zurueckLink('#/suche'), kopf, fehler, rest);
}

// ---- Einträge von Claude (#90): Zusagen, Notizen, Merkmale mit ihren Nachrichten; eigene Notiz ------------------------
// Die Seite schreibt nur Abhaken, Verwerfen und die eigene Notiz; Texte aus Einträgen bleiben Text.

const vonClaude = () => el('span', { class: 'zeichen', text: t('web.eintrag.von_claude') });
const mitClaude = (name) => name + ', ' + t('web.eintrag.von_claude');

// Jede stützende Nachricht als Verweis zu ihrer Unterhaltung; `springen` (Seite „Unterhaltung“) übernimmt Nachrichten,
// die dort stehen, und gibt dann true zurück.
function belegVerweise(e, springen) {
  return el('span', { class: 'belege' }, vonClaude(), ...e.belege.map((b) => {
    const a = el('a', { class: 'verweis', href: '#/unterhaltung/' + b.unterhaltung, text: fmt(t('web.eintrag.nachricht'), { zeit: nachrichtZeit(b.zeit) }) });
    if (springen) a.addEventListener('click', (ev) => { if (springen(b)) ev.preventDefault(); });
    return a;
  }));
}

// „Stimmt nicht“: der Eintrag verschwindet sofort; bei Fehler bleibt er, die Meldung erscheint am Ort. Danach räumt
// `nachher` leere Teile weg und nennt, wohin der Fokus gehen soll; sonst geht er zum nächsten Eintrag oder zur Überschrift.
function nachbarEintrag(zeile, richtung) {
  let x = zeile[richtung];
  while (x && !x.matches('[data-eintrag]')) x = x[richtung];
  return x;
}

function fokusSetzen(ziel) {
  if (!ziel) return;
  if (!ziel.matches('button, a, textarea')) ziel.setAttribute('tabindex', '-1');
  ziel.focus();
}

// `rueck` ({ laden, text }, Seite der Person, #638): der Knopf liegt als Menüpunkt hinter ⋯, nennt die Folge im Text und danach
// kommt ein Hinweis mit „Rückgängig“, der den Eintrag unverändert wieder gelten lässt.
function stimmtNicht(e, zeile, fehler, nachher, rueck) {
  const b = el('button', { type: 'button', ...(rueck ? {} : { class: 'knapp' }), text: rueck ? rueck.text : t('web.eintrag.stimmt_nicht') });
  b.addEventListener('click', async () => {
    b.disabled = true;
    try {
      await senden(`/api/einordnungen/${e.id}/verwerfen`, {});
      fehler.leeren();
      const naechster = nachbarEintrag(zeile, 'nextElementSibling') ?? nachbarEintrag(zeile, 'previousElementSibling');
      const kopf = zeile.closest('.unterhaltung, main')?.querySelector('h1');
      zeile.remove();
      const rueckfall = nachher?.();
      fokusSetzen(naechster?.querySelector('button') ?? rueckfall ?? kopf);
      if (rueck) rueckgaengigZeigen(t('web.eintrag.entfernt'), () => senden(`/api/einordnungen/${e.id}/wiederherstellen`, {}), rueck.laden);
    } catch (f) {
      fehler.fehler(f.meldung || t('web.fehler'));
      b.disabled = false;
    }
  });
  return b;
}

// Die leise Fußzeile eines Eintrags von Claude auf der Seite der Person (#638, wie im Vorgang): „✦ Claude · Zeit“, „N Belege“ (öffnet das
// Blatt „Worauf sich … stützt“) und ⋯ mit dem, was `extra` mitbringt, und „Stimmt nicht · <Folge>“.
function claudeFuss(e, art, zeile, fehler, nachher, laden, extra = []) {
  const n = e.beleg_verweise?.length ?? 0;
  const beleg = n ? el('button', { type: 'button', class: 'stand-belege', text: n === 1 ? t('web.vorgaenge.belege_eins') : fmt(t('web.vorgaenge.belege_viele'), { n }) }) : null;
  beleg?.addEventListener('click', () => belegeBlatt({ wer: 'claude', am: e.am, beleg_verweise: e.beleg_verweise }, beleg));
  return el('p', { class: ['stand-fuss', 'punkt-fuss'] }, el('span', { class: 'leise', text: `✦ Claude · ${nachrichtZeit(e.am)}` }), ...(beleg ? [beleg] : []),
    mehrMenue(t('web.person.eintrag_mehr'), [...extra, stimmtNicht(e, zeile, fehler, nachher, { laden, text: t('web.eintrag.stimmt_nicht_folge.' + art) })]));
}

// Abschnitt „Zusagen“ (Person und Unterhaltung): offene zuerst, abgehakte durchgestrichen darunter.
function zusagenAbschnitt(zusagen, fehler, springen, laden) {
  if (!zusagen.length) return [];
  const liste = el('ul', { class: 'zusagen' });
  const abschnitt = el('section', { 'data-abschnitt': 'zusagen' }, el('h2', { text: t('web.eintrag.zusagen') }), liste);
  const tag = (bis) => new Date(bis + 'T00:00').toLocaleDateString(document.documentElement.lang || undefined, { day: 'numeric', month: 'short' });

  function zeile(z) {
    const meldung = ort();
    const umschalten = el('button', { type: 'button', class: 'knapp', text: t(z.erledigt ? 'web.eintrag.wieder_oeffnen' : 'web.eintrag.erledigt') });
    const li = el('li', { class: ['einordnung', 'zusage', ...(z.erledigt ? ['erledigt'] : [])], 'data-eintrag': String(z.id), 'aria-label': mitClaude(z.text) },
      el('p', {}, el('b', { text: t('web.eintrag.' + z.wert) }), ' ', el('span', { class: 'text', text: z.text }),
        ...(z.bis ? [' ', el('span', { class: 'leise', text: fmt(t('web.eintrag.bis'), { tag: tag(z.bis) }) })] : [])),
      ...(laden ? [] : [belegVerweise(z, springen)]));
    const entfernt = () => {
      zusagen.splice(zusagen.indexOf(z), 1);
      if (!zusagen.length) abschnitt.remove();  // nur wenn es welche gibt
    };
    li.append(...(laden ? [el('div', {}, umschalten), claudeFuss(z, 'zusage', li, fehler, entfernt, laden)] : [el('div', {}, umschalten, stimmtNicht(z, li, fehler, entfernt))]), meldung);
    umschalten.addEventListener('click', async () => {
      umschalten.disabled = true;
      try {
        await senden(`/api/zusagen/${z.id}/erledigt`, { erledigt: !z.erledigt });
        z.erledigt = !z.erledigt;
        zeichnen();
        liste.querySelector(`[data-eintrag="${z.id}"] button`)?.focus();
      } catch (f) {
        meldung.fehler(f.meldung || t('web.fehler'));
        umschalten.disabled = false;
      }
    });
    return li;
  }

  function zeichnen() {
    liste.replaceChildren(...[...zusagen.filter((z) => !z.erledigt), ...zusagen.filter((z) => z.erledigt)].map(zeile));
  }
  zeichnen();
  return [abschnitt];
}

// ---- „Woher du sie kennst“ (#69, Entwurf A): feste Zeile des Dienstes, darunter der Text von Claude oder der eigene --

const tagKurz = (iso) => new Date(iso).toLocaleDateString(document.documentElement.lang || undefined, { day: 'numeric', month: 'short', year: 'numeric' });

// „Erster Kontakt: <b>{datum} per {kanal}</b>, …“: fett ist der Teil von {datum} bis {kanal}, wie im Entwurf.
function woherErster(p) {
  const e = p.woher.erster;
  const vorlage = t(e.wer === 'ich' ? 'web.person.woher_erster_ich' : 'web.person.woher_erster_person');
  const von = vorlage.indexOf('{datum}');
  const bis = vorlage.indexOf('{kanal}') + '{kanal}'.length;
  const werte = { datum: tagKurz(e.zeit), kanal: t('web.kanal.' + e.kanal), name: p.name };
  return el('p', { class: 'fakt' }, fmt(vorlage.slice(0, von), werte), el('b', { text: fmt(vorlage.slice(von, bis), werte) }),
    fmt(vorlage.slice(bis), werte));
}

// Die Notiz der LinkedIn-Anfrage (#687): nur bei einem bestätigten Kontakt, als feste Zeile; der Text steht als Text da.
function woherNotizen(p) {
  return (p.linkedin ?? []).filter((x) => x.stand === 'bestaetigt' && x.anfrage?.notiz).map((x) =>
    el('p', { class: 'fakt', 'data-linkedin-notiz': '' }, fmt(t('web.person.woher_linkedin_notiz_' + x.anfrage.richtung), { name: x.name }), ' ',
      el('i', { text: '„' + x.anfrage.notiz + '“' })));
}

function woherKnopf(text, ablauf, voll = false) {
  const b = el('button', { type: 'button', class: voll ? ['knapp', 'voll'] : 'knapp', text });
  b.addEventListener('click', ablauf);
  return b;
}

// „Vom Gründerabend am 17. Nov.?“ (#700): statt „Claude ergänzt …“ eine Frage, wenn die LinkedIn-Anfrage nach einer Veranstaltung kam.
function woherVeranstaltung(v, ja, nein) {
  const datum = new Date(v.tag + 'T12:00:00').toLocaleDateString(document.documentElement.lang || undefined, { day: 'numeric', month: 'short' });
  const grund = v.abstand === 0 ? t('web.person.veranstaltung_grund_0') : v.abstand === 1 ? t('web.person.veranstaltung_grund_1')
    : fmt(t('web.person.veranstaltung_grund_n'), { n: v.abstand });
  return [el('p', { 'data-veranstaltung': '', text: fmt(t('web.person.veranstaltung_frage'), { titel: v.titel, datum }) }),
    el('p', { class: ['klein', 'leise'], text: grund }), woherKnopf(t('web.person.veranstaltung_nein'), nein), woherKnopf(t('web.person.veranstaltung_ja'), ja)];
}

function woherAnzeige(p, bearbeiten, verwerfen, frage) {
  const w = p.woher;
  if (!w.text && p.veranstaltung) return frage;
  if (!w.text) return [el('p', { class: 'leise', text: t('web.person.woher_leer') }), woherKnopf(t('web.person.woher_selbst'), bearbeiten)];
  if (w.herkunft === 'ich') {
    return [el('div', { class: 'eigen' }, el('p', { text: w.text }), el('p', { class: ['klein', 'leise'], text: t('web.person.woher_von_dir') })),
      woherKnopf(t('web.person.woher_aendern'), bearbeiten)];
  }
  // #638: wie im Vorgang eine leise Fußzeile; „Ändern“ und „Stimmt nicht · …“ liegen hinter ⋯.
  const punkt = (text, tun) => {
    const k = el('button', { type: 'button', text });
    k.addEventListener('click', tun);
    return k;
  };
  const n = w.beleg_verweise?.length ?? 0;
  const beleg = n ? el('button', { type: 'button', class: 'stand-belege', text: n === 1 ? t('web.vorgaenge.belege_eins') : fmt(t('web.vorgaenge.belege_viele'), { n }) }) : null;
  beleg?.addEventListener('click', () => belegeBlatt({ wer: 'claude', am: w.am, beleg_verweise: w.beleg_verweise }, beleg));
  // #640: Was Claude aus einem Hinweis des Betreibers schrieb, ist dessen Aussage: „von dir“ mit dem Tag des Hinweises.
  const quelle = w.hinweis_am ? fmt(t('web.person.woher_aus_hinweis'), { datum: tagKurz(w.hinweis_am) }) : `✦ Claude · ${nachrichtZeit(w.am)}`;
  return [el('div', { class: 'einordnung' }, el('p', { text: w.text }),
    el('p', { class: ['stand-fuss', 'punkt-fuss'] }, el('span', { class: 'leise', text: quelle }), ...(beleg ? [beleg] : []),
      mehrMenue(t(w.hinweis_am ? 'web.vorgaenge.punkt_mehr' : 'web.person.eintrag_mehr'), [punkt(t('web.person.woher_aendern'), bearbeiten),
        punkt(t(w.hinweis_am ? 'web.person.woher_hinweis_stimmt_nicht' : 'web.eintrag.stimmt_nicht_folge.woher'), verwerfen)])))];
}

function personWoher(p, laden) {
  const fehler = ort();
  const inhalt = el('div');
  const tun = async (b, ablauf) => {
    b.disabled = true;
    fehler.leeren();
    try {
      await ablauf();
      laden();
    } catch (e) {
      fehler.fehler(e.meldung || t('web.fehler'));
      b.disabled = false;
    }
  };
  const verwerfen = (ev) => tun(ev.currentTarget, async () => {
    await senden(`/api/einordnungen/${p.woher.id}/verwerfen`, {});
    rueckgaengigZeigen(t(p.woher.hinweis_am ? 'web.person.woher_entfernt' : 'web.eintrag.entfernt'), () => senden(`/api/einordnungen/${p.woher.id}/wiederherstellen`, {}), laden);
  });
  const v = p.veranstaltung;
  const ja = (ev) => tun(ev.currentTarget, async () => {
    const [jahr, monat, tag] = v.tag.split('-');
    await senden(`/api/personen/${p.id}/woher`, { text: fmt(t('web.person.veranstaltung_woher'), { titel: v.titel, datum: `${tag}.${monat}.${jahr}` }) });
    rueckgaengigZeigen(t('web.person.veranstaltung_eingetragen'), () => senden(`/api/personen/${p.id}/woher`, { text: '' }), laden);
  });
  const nein = (ev) => tun(ev.currentTarget, async () => {
    await senden(`/api/personen/${p.id}/veranstaltung/nein`, { termin: v.termin });
    rueckgaengigZeigen(t('web.person.veranstaltung_ausgeblendet'), () => senden(`/api/personen/${p.id}/veranstaltung/nein/zurueck`, { termin: v.termin }), laden);
  });
  const anzeigen = () => inhalt.replaceChildren(...woherAnzeige(p, bearbeiten, verwerfen, v ? woherVeranstaltung(v, ja, nein) : []));
  function bearbeiten() {
    const feld = el('textarea', { id: 'woher-text', rows: '3', 'aria-label': t('web.person.woher') });
    feld.value = p.woher.text ?? '';
    const speichern = woherKnopf(t('web.person.woher_speichern'), () => tun(speichern, () => senden(`/api/personen/${p.id}/woher`, { text: feld.value })), true);
    inhalt.replaceChildren(feld, el('p', { class: ['klein', 'leise'], text: t('web.person.woher_hinweis') }), speichern,
      woherKnopf(t('web.person.woher_abbrechen'), () => { fehler.leeren(); anzeigen(); }));
    feld.focus();
  }
  anzeigen();
  return el('section', { class: 'woher', 'data-abschnitt': 'woher' }, el('h2', { text: t('web.person.woher') }),
    ...(p.woher.erster ? [woherErster(p)] : []), ...woherNotizen(p), inhalt, fehler);
}

// `oben` steht direkt unter dem Namen, vor allem anderen (#352); `unten` nach „Wer ist das?“.
function personEinordnungen(p, fehler, laden) {
  const oben = [personWoher(p, laden)];
  const unten = [];
  const merkmale = (p.eintraege ?? []).filter((e) => e.art === 'merkmal');
  if (p.merkmale.length || merkmale.length) {
    const ul = el('ul', { class: 'merkmale-claude' });
    const kopf = el('h2', { text: t('web.person.merkmale') });
    const abschnitt = el('section', { 'data-abschnitt': 'merkmale' }, kopf,
      ...(p.merkmale.length ? [el('p', { class: 'merkmale' }, ...p.merkmale.map((m) => el('span', { class: 'marke', text: m })))] : []),
      ...(merkmale.length ? [ul] : []));
    ul.append(...merkmale.map((m) => {
      const li = el('li', { 'data-eintrag': String(m.id), 'aria-label': mitClaude(m.wert) }, el('span', { class: 'marke', text: m.wert }));
      li.append(claudeFuss(m, 'merkmal', li, fehler, () => {
        if (ul.children.length) return undefined;
        ul.remove();
        if (p.merkmale.length) return kopf;
        abschnitt.remove();
        return undefined;
      }, laden));
      return li;
    }));
    unten.push(abschnitt);
  }
  for (const z of p.zusammenfassungen ?? []) {
    const k = el('article', { class: 'einordnung', 'data-eintrag': String(z.id), 'aria-label': mitClaude(t('web.person.zusammenfassung')) },
      el('p', { class: 'klein' }, el('b', { text: t('web.person.zusammenfassung') })), el('p', { text: z.text }));
    const abschnitt = el('section', { 'data-abschnitt': 'zusammenfassung', 'aria-label': t('web.person.zusammenfassung') }, k);
    k.append(claudeFuss(z, 'zusammenfassung', k, fehler, () => { abschnitt.remove(); }, laden));
    oben.push(abschnitt);
  }
  return { oben, unten };
}

// Abschnitt „Notiz“: die eigene Notiz (bearbeitbar, leer löscht sie), darunter die Notizen von Claude.
function personNotiz(id, p, fehler, laden) {
  const claude = (p.eintraege ?? []).filter((e) => e.art === 'notiz');
  const bearbeiten = el('button', { type: 'button', class: 'knapp', text: t('web.eintrag.notiz_bearbeiten') });
  const editor = el('div', { class: 'notiz-editor' });
  const kopf = el('h2', { text: t('web.eintrag.notiz') });
  const abschnitt = el('section', { 'data-abschnitt': 'notiz' }, kopf);
  const hinweis = el('p', { class: ['klein', 'leise'], text: t('web.eintrag.hinweis') });
  if (p.notiz) {
    abschnitt.append(el('article', { class: ['karte', 'eigene-notiz'], 'aria-label': t('web.eintrag.notiz') + ', ' + t('web.eintrag.von_dir') },
      el('p', { text: p.notiz }), el('p', { class: ['klein', 'leise'], text: t('web.eintrag.von_dir') })));
  }
  abschnitt.append(bearbeiten, editor);
  for (const n of claude) {
    const k = el('article', { class: 'einordnung', 'data-eintrag': String(n.id), 'aria-label': mitClaude(t('web.eintrag.notiz')) },
      el('p', { text: n.text }));
    k.append(claudeFuss(n, 'notiz', k, fehler, () => {
      // Ohne eigene und ohne Notiz von Claude zeigt der Abschnitt nur „Notiz bearbeiten“.
      if (!p.notiz && !abschnitt.querySelector('[data-eintrag]')) hinweis.remove();
      return kopf;
    }, laden));
    abschnitt.append(k);
  }
  if (p.notiz || claude.length) abschnitt.append(hinweis);

  bearbeiten.addEventListener('click', () => {
    const feld = el('textarea', { rows: '4', 'aria-label': t('web.eintrag.notiz') });
    feld.value = p.notiz;
    const speichern = el('button', { type: 'button', class: ['knopf', 'haupt'], text: t('web.eintrag.speichern') });
    const abbrechen = el('button', { type: 'button', class: 'knopf', text: t('web.eintrag.abbrechen') });
    speichern.addEventListener('click', async () => {
      speichern.disabled = true;
      try {
        await senden('/api/personen/' + id + '/notiz', { notiz: feld.value });
        fehler.leeren();
        await laden();
      } catch (f) {
        fehler.fehler(f.meldung || t('web.fehler'));
        speichern.disabled = false;
      }
    });
    abbrechen.addEventListener('click', () => {
      editor.replaceChildren();
      bearbeiten.hidden = false;
      bearbeiten.focus();
    });
    editor.replaceChildren(feld, el('div', { class: 'knoepfe' }, speichern, abbrechen));
    bearbeiten.hidden = true;
    feld.focus();
  });
  return abschnitt;
}

// ---- Stil an der Person (#121): Werte aus dem Stilprofil (#118), ändern und zurücksetzen ---------------------------
// Eine Zeile je Merkmal; „Gruß“ zeigt und ändert Gruß und Unterschrift zusammen. Feste Werte wie in inbox/stil.py.

const STIL_ZEILEN = [['du_sie'], ['anrede'], ['gruss', 'unterschrift'], ['laenge'], ['sprache']];
const STIL_WERTE = { du_sie: ['du', 'sie'], laenge: ['kurz', 'mittel', 'lang'], sprache: ['de', 'en'] };
const STIL_HOECHSTENS = 80;

function stilAnzeige(merkmal, wert) {
  if (STIL_WERTE[merkmal]) return t('web.stil.wert.' + wert);
  return merkmal === 'unterschrift' ? wert : fmt(t('web.stil.zitat'), { wert });
}

function stilGueltig(merkmal, wert) {
  if (STIL_WERTE[merkmal]) return STIL_WERTE[merkmal].includes(wert);
  return wert !== '' && [...wert].length <= STIL_HOECHSTENS && !wert.includes('\n');
}

function stilFeld(merkmal, wert) {
  const id = 'stil-feld-' + merkmal;
  const feld = STIL_WERTE[merkmal]
    ? el('select', { id }, ...(wert == null ? [el('option', { value: '', text: '–' })] : []),
      ...STIL_WERTE[merkmal].map((w) => el('option', { value: w, text: t('web.stil.wert.' + w) })))
    : el('input', { id, type: 'text', maxlength: String(STIL_HOECHSTENS), autocomplete: 'off' });
  feld.value = wert ?? '';
  return [el('label', { for: id, text: t('web.stil.' + merkmal) }), feld];
}

// Block zum Ändern (web.stil.aendern_titel) an der Zeile. Gesendet werden nur geänderte Felder, und erst wenn alle
// gültig sind; ein Feld ohne Wert, das leer bleibt, zählt als unverändert. Scheitert ein Aufruf nach einem gelungenen
// (Gruß und Unterschrift), zeigt `teilweise` den gespeicherten Stand; der Block bleibt offen mit der Meldung.
// `titel` (Setup, #182) ersetzt den Namen des ersten Merkmals.
function stilBlock(pfad, merkmale, stil, laden, teilweise, titel) {
  const felder = merkmale.map((m) => stilFeld(m, stil.merkmale[m].wert));
  const fehler = ort();
  const sichern = el('button', { type: 'button', class: ['knopf', 'haupt'], text: t('web.stil.sichern') });
  const zuruecksetzen = el('button', { type: 'button', class: 'knopf', text: t('web.stil.wie_ermittelt') });
  async function tun(knopf, auftraege) {
    if (!auftraege.length) return;
    knopf.disabled = true;
    let gelungen = 0;
    try {
      for (const [weg, daten] of auftraege) {
        await senden(pfad + weg, daten);
        gelungen += 1;
      }
      fehler.leeren();
      await laden();
    } catch {
      if (gelungen && (await teilweise(merkmale[0]))) return;
      fehler.fehler(t('web.fehler'));
      knopf.disabled = false;
    }
  }
  sichern.addEventListener('click', () => {
    const werte = merkmale.map((m, i) => [m, felder[i][1].value.trim()]).filter(([m, w]) => w !== (stil.merkmale[m].wert ?? ''));
    if (!werte.every(([m, w]) => stilGueltig(m, w))) return fehler.fehler(t('web.fehler'));
    tun(sichern, werte.map(([merkmal, wert]) => ['/aendern', { merkmal, wert }]));
  });
  zuruecksetzen.addEventListener('click', () => tun(zuruecksetzen, merkmale.map((merkmal) => ['/zuruecksetzen', { merkmal }])));
  const block = el('fieldset', { class: 'stil-block' }, el('legend', { text: fmt(t('web.stil.aendern_titel'), { merkmal: titel ?? t('web.stil.' + merkmale[0]) }) }),
    ...felder.flat(), fehler, el('div', { class: 'knoepfe' }, sichern, zuruecksetzen));
  block.melden = () => fehler.fehler(t('web.fehler'));
  return block;
}

// Mit `titel` (Setup, #182) steht die Zeile unter diesem Titel und auch ohne Wert da („–“); an der Person ohne Titel
// entfällt eine Zeile ohne Wert.
function stilZeile(pfad, merkmale, stil, laden, teilweise, titel) {
  const eintraege = merkmale.map((m) => stil.merkmale[m]);
  const werte = merkmale.filter((m) => stil.merkmale[m].wert != null).map((m) => stilAnzeige(m, stil.merkmale[m].wert));
  if (!werte.length && !titel) return null;
  const name = titel ?? t('web.stil.' + merkmale[0]);
  const knopf = el('button', { type: 'button', class: 'knapp', text: t('web.stil.aendern'), 'aria-label': fmt(t('web.stil.aendern_titel'), { merkmal: name }), 'aria-expanded': 'false' });
  const platz = el('div');
  const zeile = el('div', { class: 'stil-zeile', 'data-merkmal': merkmale[0] },
    el('div', { class: 'stil-kopf' }, el('span', { class: 'leise', text: name }), el('b', { text: werte.length ? werte.join(' · ') : '–' }), knopf));
  const geaendert = eintraege.filter((e) => e.herkunft === 'geaendert').map((e) => e.geaendert).sort().pop();
  if (geaendert) zeile.append(el('p', { class: ['klein', 'leise'], text: fmt(t('web.stil.geaendert'), { tag: kurzTagZahl(geaendert) }) }));
  zeile.append(platz);
  zeile.oeffnen = () => {
    knopf.setAttribute('aria-expanded', 'true');
    platz.replaceChildren(stilBlock(pfad, merkmale, stil, laden, teilweise, titel));
    platz.querySelector('input, select').focus();
    return platz.firstChild;
  };
  knopf.addEventListener('click', () => {
    if (knopf.getAttribute('aria-expanded') !== 'true') return zeile.oeffnen();
    knopf.setAttribute('aria-expanded', 'false');
    platz.replaceChildren();
  });
  return zeile;
}

// Die eine Zeile im Ruhezustand (#359, web.stil.kurz); die Unterschrift steht nur aufgeklappt.
function stilKurz(stand) {
  const werte = STIL_ZEILEN.map(([m]) => [m, stand.merkmale[m].wert]).filter(([, w]) => w != null)
    .map(([m, w]) => (m === 'laenge' ? t('web.stil.kurzwert.' + w) : stilAnzeige(m, w)));
  const [vorne, hinten = ''] = t('web.stil.kurz').split('{werte}');
  return el('summary', {}, el('span', {}, el('b', { text: vorne.trim() }), ' ' + (werte.join(' · ') || '–') + hinten));
}

// Abschnitt Stil, zugeklappt; ohne jeden Wert entfällt er. `zustand.offen` überlebt das Neuladen nach dem Sichern. Nach einem Teilerfolg baut er sich aus dem neu
// gelesenen Stil auf und öffnet den Block des Merkmals wieder, mit der Meldung.
function personStil(id, p, stil, laden, zustand) {
  if (!stil) return [];
  const pfad = '/api/personen/' + id + '/stil';
  const abschnitt = el('section', { 'data-abschnitt': 'stil' });
  function aufbauen(stand) {
    const zeilen = STIL_ZEILEN.map((merkmale) => stilZeile(pfad, merkmale, stand, laden, teilweise)).filter(Boolean);
    const zuletzt = Object.values(stand.merkmale).map((e) => e.zuletzt).filter(Boolean).sort().pop();
    const satz = stand.gilt === 'allgemein' ? t('web.stil.allgemein')
      : fmt(t(zuletzt ? 'web.stil.ermittelt' : 'web.stil.ermittelt_ohne_zuletzt'), { n: stand.mails, name: p.name, wann: zuletzt ? wann(zuletzt) : '' });
    const karte = el('details', { class: ['karte', 'stil-karte'] }, stilKurz(stand), ...zeilen, el('p', { class: ['klein', 'leise'], text: satz }));
    karte.open = zustand.offen;
    karte.addEventListener('toggle', () => { if (karte.isConnected) zustand.offen = karte.open; });
    abschnitt.replaceChildren(karte);
    return zeilen;
  }
  async function teilweise(merkmal) {
    try {
      const zeile = aufbauen((await holen(pfad)).stil).find((z) => z.dataset.merkmal === merkmal);
      if (!zeile) return false;
      zeile.oeffnen().melden();
      return true;
    } catch {
      return false;
    }
  }
  return aufbauen(stil).length ? [abschnitt] : [];
}

// ---- Akte an der Person (#334): Claudes Akte als Karten, Vorgänge als Marken, letzte Kontakte als Auszüge -----------------------
// Der Text der Akte ist Markdown von Claude; er wird nur als Text eingefügt (nie als HTML). Nummern wie [123] sind Verweise auf
// die Nachricht, soweit sie zu den Belegen der Akte gehören; alle Belege stehen zusätzlich im Fuß.

function akteVerweis(v) {
  return el('a', { class: 'verweis', href: '#/unterhaltung/' + v.unterhaltung, text: t('web.akte.beleg'),
    title: fmt(t('web.eintrag.nachricht'), { zeit: nachrichtZeit(v.zeit) }) });
}

// **fett** und [Nummer] in einer Zeile.
function akteZeile(text, verweise) {
  const knoten = [];
  for (const teil of text.split(/(\*\*[^*]+\*\*|\[#?\d+\])/)) {
    const nummer = /^\[#?(\d+)\]$/.exec(teil);
    const v = nummer && verweise.get(Number(nummer[1]));
    if (v) knoten.push(akteVerweis(v));
    else if (/^\*\*[^*]+\*\*$/.test(teil)) knoten.push(el('b', { text: teil.slice(2, -2) }));
    else if (teil) knoten.push(teil);
  }
  return knoten;
}

function akteText(markdown, verweise) {
  const ergebnis = [];
  let liste = null;
  for (const zeile of markdown.split('\n')) {
    const kopf = /^#{1,4}\s+(.*)$/.exec(zeile);
    const punkt = /^\s*[-*]\s+(.*)$/.exec(zeile);
    if (punkt) {
      if (!liste) ergebnis.push(liste = el('ul'));
      liste.append(el('li', {}, ...akteZeile(punkt[1], verweise)));
      continue;
    }
    liste = null;
    if (kopf) ergebnis.push(el('h3', { class: 'akte-kopf' }, el('span', { 'aria-hidden': 'true', text: '✦ ' }), kopf[1]));
    else if (zeile.trim()) ergebnis.push(el('p', {}, ...akteZeile(zeile.trim(), verweise)));
  }
  return ergebnis;
}

function akteKontakt(z) {
  const kachel = dienstZeichen(z.kanal);
  const von = z.von && nameVon(z.von);
  const kopf = [z.richtung === 'ausgehend' ? t('web.akte.du') : von, nachrichtZeit(z.zeit), z.automatisch ? t('web.akte.automatisch') : ''].filter(Boolean).join(' · ');
  return el('li', {}, kachel, el('div', {}, el('p', { class: ['klein', 'leise'], text: kopf }),
    el('p', {}, z.text, ' ', akteVerweis({ unterhaltung: z.unterhaltung, zeit: z.zeit }))));
}

// „Stimmt nicht“, „Ändern“, Vorschlag von Claude und frühere Fassungen (#336): Claude überschreibt die Fassung des Betreibers nie.
// `imMenue` (Vorgang, #571): „Ändern“ und „Stimmt nicht“ stehen nicht als Knöpfe im Text, sondern kommen als Handgriffe zurück (`aendern`, `zuruecknehmen`).
function akteEingriffe(basis, a, links, verweise, laden, darstellen = (x) => akteText(x.text, verweise), imMenue = false, rueckgaengig = false) {
  const fehler = ort();
  const tun = async (b, ablauf) => {
    b.disabled = true;
    fehler.leeren();
    try {
      await ablauf();
      laden();
    } catch (e) {
      fehler.fehler(e.meldung || t('web.fehler'));
      b.disabled = false;
    }
  };
  const knopf = (name, klasse, ablauf) => {
    const b = el('button', { type: 'button', class: ['knapp', ...klasse], text: t(name) });
    b.addEventListener('click', () => ablauf(b));
    return b;
  };
  const text = [...(a.wer === 'ich' ? [el('span', { class: 'marke', text: t('web.akte.deine_fassung') })] : []), ...darstellen(a)];
  const zuruecknehmen = (b) => tun(b, async () => {
    await senden(`${basis}/akte/zurueck`, { fassung: a.fassung });
    // #638: der Hinweis nennt die Fassung, auf die es zurückging; „Rückgängig“ lässt den abgelehnten Text wieder gelten.
    if (rueckgaengig) rueckgaengigZeigen(fmt(t('web.akte.zurueckgenommen'), { n: Math.max(...a.fassungen.map((f) => f.fassung)) }),
      () => senden(`${basis}/akte/zurueck/aufheben`, { fassung: a.fassung + 1 }), laden);
  });
  const normal = () => imMenue ? [...text, fehler] : [...text, el('p', { class: 'akte-knoepfe' },
    ...(a.zurueck_moeglich ? [knopf('web.akte.stimmt_nicht', [], zuruecknehmen)] : []),
    knopf('web.akte.aendern', ['voll'], () => bearbeiten())), fehler];
  function bearbeiten() {
    const feld = el('textarea', { rows: '8', maxlength: '6000', 'aria-label': t('web.akte.aendern_titel') });
    feld.value = a.text;
    links.replaceChildren(el('h3', { class: 'akte-kopf', text: t('web.akte.aendern_titel') }), feld, el('p', { class: 'akte-knoepfe' },
      knopf('web.akte.speichern', ['voll'], (b) => tun(b, () => senden(`${basis}/akte/aendern`, { text: feld.value, fassung: a.fassung }))),
      knopf('web.akte.abbrechen', [], () => links.replaceChildren(...normal()))), fehler);
    feld.focus();
  }
  links.replaceChildren(...normal());
  const v = a.vorschlag;
  const vorschlag = v && el('div', { class: ['karte', 'akte-karte', 'akte-vorschlag'], 'data-abschnitt': 'vorschlag' },
    el('h3', { class: 'akte-kopf' }, '✦ ' + fmt(t('web.akte.vorschlag'), { n: a.fassung })), ...akteText(v.zusatz, verweise),
    el('p', { class: ['klein', 'leise'], text: fmt(t('web.akte.vorschlag_hinweis'), { n: a.fassung + 1 }) }),
    el('p', { class: 'akte-knoepfe' }, knopf('web.akte.uebernehmen', ['voll'], (b) => tun(b, () => senden(`${basis}/akte/vorschlaege/${v.id}/uebernehmen`, {}))),
      knopf('web.akte.verwerfen', [], (b) => tun(b, () => senden(`${basis}/akte/vorschlaege/${v.id}/verwerfen`, {})))));
  const reihe = (f, gilt) => {
    const kopf = `${fmt(t('web.akte.fassung'), { n: f.fassung })} · ${nachrichtZeit(f.am)} · ${f.wer === 'ich' ? t('web.akte.du') : 'Claude'}`;
    return gilt ? el('p', { class: ['akte-fassung', 'gilt'] }, el('b', { text: kopf }), ' · ', t('web.akte.gilt'))
      : el('details', { class: 'akte-fassung' }, el('summary', { text: kopf }), ...akteText(f.text, verweise));
  };
  const fassungen = el('div', { class: ['karte', 'akte-karte'], 'data-abschnitt': 'fassungen' }, el('h3', { class: 'akte-kopf', text: t('web.akte.fassungen') }),
    reihe(a, true), ...a.fassungen.map((f) => reihe(f, false)));
  return { vorschlag, fassungen, aendern: () => bearbeiten(), zuruecknehmen: a.zurueck_moeglich ? zuruecknehmen : null };
}

function personAkte(d, id, laden) {
  const a = d.akte;
  if (!a && !d.auszuege.length && !d.vorgaenge.length) return [];
  const verweise = new Map((a?.beleg_verweise ?? []).map((v) => [v.nachricht, v]));
  const inhalt = el('div', { class: 'akte-inhalt' });
  const links = el('div', { class: ['karte', 'akte-karte', 'akte-text'] }, inhalt);
  // #638: keine einzelnen Beleg-Links im Text und im Fuß, sondern „N Belege“ und ⋯ (wie im Vorgang).
  const eingriffe = a ? akteEingriffe('/api/personen/' + id, a, inhalt, verweise, laden, (x) => akteText(x.text.replace(/\s*\[#?\d+\]/g, ''), new Map()), true, true) : {};
  if (a) links.append(standFuss(a, eingriffe));
  if (d.vorgaenge.length) {
    links.append(el('h3', { class: 'akte-kopf', text: t('web.akte.vorgaenge') }),
      el('p', { class: 'merkmale' }, ...d.vorgaenge.map((v) => el('span', { class: ['marke', 'vorgang'], text: v.name }))));
  }
  const rechts = el('div', { class: ['karte', 'akte-karte'] }, el('h3', { class: 'akte-kopf' }, el('span', { 'aria-hidden': 'true', text: '✦ ' }), t('web.akte.letzte')),
    el('ul', { class: 'akte-kontakte' }, ...d.auszuege.slice(0, 5).map(akteKontakt)));
  const fuss = el('p', { class: ['klein', 'leise', 'akte-fuss'] }, '✦ ' + t('web.akte.pflege'));
  return [el('section', { class: 'akte', 'data-abschnitt': 'akte' }, el('div', { class: 'akte-raster' },
    el('div', { class: 'akte-spalte' }, links, ...(eingriffe.vorschlag ? [eingriffe.vorschlag] : [])),
    el('div', { class: 'akte-spalte' }, rechts, ...(eingriffe.fassungen ? [eingriffe.fassungen] : []))), fuss)];
}

// ---- Hinweis an Claude (#353), als kleiner Chat (#678, Entwurf A) -----------------------------------------------------
// Oben die Eingabe wie „Frage an Claude“ im Vorgang, darunter die Blasen, Neuestes oben: du rechts, Claude links. Hat Claude
// keine Rückfrage mehr, bleibt nur seine Karte mit dem Vorschlag; erst „Übernehmen“ ändert etwas. Der Chat steht unter „Verlauf“.

const HINWEIS_NACHSEHEN_MS = 10000;

// An der Person und, gleich gebaut, an der Firma (#680) und am Vorgang (#681): `basis` ist die Adresse der Seite, `nachladen` liefert den Verlauf
// neu. `wie.frage`: der Dienst beantwortet Fragesätze sofort ({frage}); die Antwort mit Belegen steht über dem Verlauf und wird nicht gespeichert.
function claudeHinweis(basis, verlauf, nachladen, laden, wie = {}) {
  const fehler = ort();
  const platz = wie.platzhalter || 'web.claude_hinweis.platzhalter';
  const feld = el('input', { type: 'text', class: 'frage-feld', maxlength: '500', 'aria-label': t(platz) });
  const pfeil = el('button', { type: 'submit', class: 'frage-pfeil', 'aria-label': t('web.claude_hinweis.senden') }, el('span', { 'aria-hidden': 'true', text: '↑' }));
  const formular = el('form', { class: 'frage-zeile' }, el('span', { class: 'frage-stern', 'aria-hidden': 'true', text: '✦' }), feld, pfeil);
  const inhalt = el('div', { class: 'cv', 'aria-live': 'polite' });
  const antwort = el('div', { class: 'frage-antwort', 'aria-live': 'polite' });
  const abschnitt = el('section', { class: 'claude-hinweis', 'data-abschnitt': 'hinweis' }, formular, fehler, antwort, inhalt);
  let verlaufOffen = false;
  const tun = async (b, ablauf) => {
    b.disabled = true;
    fehler.leeren();
    try {
      if (await ablauf() !== false) laden();
      else b.disabled = false;
    } catch (e) {
      fehler.fehler(e.meldung || t('web.fehler'));
      b.disabled = false;
    }
  };
  const knopf = (name, klasse, ablauf) => {
    const b = el('button', { type: 'button', class: klasse, text: t(name) });
    b.addEventListener('click', () => ablauf(b));
    return b;
  };
  formular.addEventListener('submit', (e) => {
    e.preventDefault();
    if (!feld.value.trim()) return feld.focus();
    if (wie.frage) antwort.replaceChildren(el('p', { class: 'leise', text: t('web.vorgaenge.frage_laeuft') }));
    tun(pfeil, async () => {
      const r = await senden(`${basis}/hinweis`, { text: feld.value }).catch((x) => { antwort.replaceChildren(); throw x; });
      if (!r.frage) return true;
      antwort.replaceChildren(el('p', { class: 'frage-text', 'data-antwort': '' }, el('span', { 'aria-hidden': 'true', text: '✦ ' }),
        r.frage.antwort, ' ', ...punktBelege({ verweise: r.frage.verweise }).flatMap((a) => [a, ' '])));
      return false;
    });
  });

  const claudeKopf = (am) => el('div', { class: 'kopf' }, el('b', { text: '✦ Claude' }), ...(am ? [' · ' + nachrichtZeit(am)] : []));
  const blase = (wer, kopf, ...rest) => el('div', { class: ['cv-blase', 'cv-' + wer] }, kopf, ...rest);
  function blasen(v) {
    const claude = v.stand === 'offen'
      ? blase('claude', claudeKopf(), el('p', { class: 'cv-arbeitet', text: t(v.versuche ? 'web.claude_hinweis.wiederholt' : 'web.claude_hinweis.arbeitet') }),
        knopf('web.claude_hinweis.zuruecknehmen', 'textknopf', (b) => tun(b, () => senden(`/api/hinweise/${v.id}/zurueck`, {}))))
      : blase('claude', claudeKopf(v.antwort_am), el('p', { text: v.antwort || t('web.claude_hinweis.nicht') }));
    return [claude, blase('du', el('div', { class: 'kopf', text: t('web.claude_hinweis.du') + ' · ' + nachrichtZeit(v.am) }), el('p', { text: v.text }))];
  }

  function karte(v) {
    const entschieden = v.entscheidung ? [el('span', { class: 'cv-entschieden', text: t('web.claude_hinweis.' + v.entscheidung) }),
      ...(v.entscheidung === 'nicht_umgesetzt' ? [] : [
        knopf('web.claude_hinweis.rueckgaengig', 'textknopf', (b) => tun(b, () => senden(`/api/hinweise/${v.id}/rueckgaengig`, {})))])] : [
      knopf('web.claude_hinweis.uebernehmen', ['knopf', 'haupt'], (b) => tun(b, () => senden(`/api/hinweise/${v.id}/uebernehmen`, {}))),
      knopf('web.claude_hinweis.verwerfen', 'knopf', (b) => tun(b, () => senden(`/api/hinweise/${v.id}/verwerfen`, {})))];
    return el('div', { class: 'cv-karte', 'data-entscheidung': v.entscheidung || 'offen' }, claudeKopf(v.antwort_am),
      el('p', { text: v.antwort || t('web.claude_hinweis.nicht') }),
      ...v.vorschlag.map((x) => el('div', { class: 'cv-vorschlag', 'data-art': x.art }, el('small', { text: t('web.claude_hinweis.stelle.' + x.art) }),
        ...(x.text ? [el('p', { text: vorschlagText(x) })] : []))),
      ...(v.vorschlag.length ? [el('div', { class: 'cv-knoepfe' }, ...entschieden)] : []));
  }

  function zeichnen(verlauf) {
    const [neu] = verlauf;
    let chat = neu ? 1 : 0;  // die laufende Unterhaltung: Hinweise, solange der davor mit einer Rückfrage endete
    while (chat < verlauf.length && verlauf[chat].rueckfrage) chat += 1;
    const alsChat = neu && (neu.stand === 'offen' || neu.rueckfrage);
    feld.placeholder = alsChat && neu.stand !== 'offen' ? t('web.claude_hinweis.antworten') : t(platz);
    const zeigen = verlaufOffen ? verlauf : alsChat ? verlauf.slice(0, chat) : [];
    const mehr = verlauf.length > (alsChat ? chat : 0)
      ? [knopf(verlaufOffen ? 'web.claude_hinweis.verlauf_zu' : 'web.claude_hinweis.verlauf', ['textknopf', 'cv-mehr'], () => { verlaufOffen = !verlaufOffen; zeichnen(verlauf); })] : [];
    const blasenZeigen = zeigen.flatMap((v) => (v === neu && !alsChat ? blasen(v).slice(1) : blasen(v)));  // Claudes Antwort steht schon in der Karte
    inhalt.replaceChildren(...(neu && !alsChat ? [karte(neu)] : []), ...blasenZeigen, ...mehr);
  }

  // Solange Claude arbeitet, sieht die Seite selbst nach; neu gezeichnet wird nur dieser Abschnitt, nie über Getipptes hinweg.
  function nachsehen(verlauf) {
    setTimeout(async () => {
      if (!abschnitt.isConnected) return;
      const neu = await nachladen().then((v) => v || [], () => verlauf);
      if (!abschnitt.isConnected) return;
      const vorher = verlauf[0];
      if (neu[0]?.id === vorher?.id && neu[0]?.stand === vorher?.stand && neu[0]?.versuche === vorher?.versuche) return nachsehen(verlauf);
      zeichnen(neu);
      if (neu[0]?.stand === 'offen') nachsehen(neu);
    }, HINWEIS_NACHSEHEN_MS);
  }

  zeichnen(verlauf);
  if (verlauf[0]?.stand === 'offen') nachsehen(verlauf);
  return abschnitt;
}

// Was eine Stelle des Vorschlags zeigt: Bezug und Zustand als Wort aus dem Textkatalog, ruht mit dem Tag (#681), Später als Zeit (#682), sonst der Text.
function vorschlagText(x) {
  if (x.art === 'bezug') return t('web.firmen.bezug.' + x.text);
  if (x.art === 'spaeter') return wannText(x.text);
  if (x.art !== 'zustand') return x.text;
  return x.bis ? fmt(t('web.vorgaenge.hinweis_ruht'), { datum: kurzTag(tagVon(x.bis)) }) : t(ZUSTAND_NAME[x.text]);
}

function personHinweis(id, p, laden) {
  const basis = '/api/personen/' + id;
  return claudeHinweis(basis, p.claude_verlauf || [], () => holen(basis).then((a) => a.person.claude_verlauf), laden);
}

// Ganz oben auf der Seite einer Person: ihre Firmen mit Rolle (#654); ein Tipp öffnet die Firma.
function personFirmen(firmen) {
  if (!firmen.length) return [];
  return [el('section', { 'data-abschnitt': 'firmen', 'aria-label': t('web.person.firmen') }, el('h2', { text: t('web.person.firmen') }),
    el('ul', { class: 'personenliste' }, ...firmen.map((f) => el('li', {}, el('a', { href: '#/personen/firmen/' + f.id }, el('b', { text: f.name }),
      el('small', { class: 'nebenzeile', text: [t('web.firmen.bezug.' + f.bezug), ...(f.rolle ? [f.rolle] : [])].join(' · ') }))))))];
}

function seitePerson(id) {
  const stilZustand = { offen: false };  // beim Öffnen der Seite immer zu (#359)
  const kopf = el('h1');
  const rest = el('div', { class: 'person-inhalt' });
  rest.addEventListener('input', () => { rest.dataset.getippt = '1'; });
  const fehler = ort();
  const karte = (...kinder) => el('div', { class: 'karte' }, ...kinder);
  const heute = new Date();
  const gestern = new Date(heute.getFullYear(), heute.getMonth(), heute.getDate() - 1);

  async function laden() {
    try {
      const [{ person: p }, wartet, ich, zuletzt, kommende, vergangene, vorschlag, stil, akte, firmen] = await Promise.all([
        holen('/api/personen/' + id), holen('/api/offen/wartet-auf-mich?person=' + id),
        holen('/api/offen/ich-warte?person=' + id), holen('/api/unterhaltungen?anzahl=3&person=' + id),
        holen('/api/termine?' + new URLSearchParams({ person: id, von: tagSchluessel(heute), anzahl: '5' })),
        holen('/api/termine?' + new URLSearchParams({ person: id, bis: tagSchluessel(gestern), anzahl: '5', absteigend: '1' })),
        holen('/api/personen/' + id + '/nachschlagen'), holen('/api/personen/' + id + '/stil').then((a) => a.stil, () => null),
        holen('/api/personen/' + id + '/akte').catch(() => null), holen('/api/personen/' + id + '/firmen').then((a) => a.firmen, () => [])]);
      fehler.leeren();
      kopf.textContent = p.name;
      document.title = p.name;
      const einordnungen = personEinordnungen(p, fehler, laden);
      const teile = [...personFirmen(firmen), ...(p.nicht_fuer_claude ? [] : [personHinweis(id, p, laden)]), ...einordnungen.oben, ...(akte ? personAkte(akte, id, laden) : []),
        personUnterhaltungen(id, p, zuletzt), ...personTermine(kommende, vergangene), personWer(id, p, vorschlag, laden), ...einordnungen.unten,
        ...personStil(id, p, stil, laden, stilZustand), personNotiz(id, p, fehler, laden), ...zusagenAbschnitt((p.eintraege ?? []).filter((e) => e.art === 'zusage'), fehler, undefined, laden)];
      const offen = [...wartet.unterhaltungen.map((u) => [u, t('web.eingang.zeichen')]), ...ich.unterhaltungen.map((u) => [u, t('web.person.ich_warte')])];
      if (offen.length) {
        teile.push(el('h2', { text: t('web.person.offen') }),
          ...offen.map(([u, zeichen]) => karte(el('p', {}, el('span', { class: 'marke', text: zeichen }), ' ',
            (u.titel || t('web.eingang.ohne_titel')) + ', ' + fmt(t('web.person.seit'), { wann: wann(u.letzte_zeit) })))));
      }
      // Je Zusammenführung ein Kasten mit Wer, Warum, Belegen und „Trennen“ (#361, Entwurf A). Jede Adresse, auch eine, die mit einer
      // Zusammenführung kam, löst „Abtrennen“ einzeln, solange die Person danach noch eine behält (#415, Entwurf B).
      const zusammen = p.zusammengefuehrt ?? [];
      const loesbar = p.kennungen.length > 1;
      const kennungen = p.kennungen.map((k) => el('p', { class: 'kennung' }, el('span', { text: kennungName(k.art) + ': ' + k.wert }),
        ...(loesbar ? [el('span', {}, abtrennen(k))] : [])));  // in einer Hülle: gesperrt bleibt der Zeilenabstand gleich (WebKit)
      if (loesbar) kennungen.push(el('p', { class: ['klein', 'leise'], text: t('web.person.abtrennen_satz') }));
      teile.push(...zusammen.map((m, i) => zusammenKasten(m, p.name, i > 0)), el('h2', { text: t('web.person.kennungen') }), karte(...kennungen));
      const k = p.kontakt;
      const art = zuletzt.unterhaltungen[0]?.konto.kanal;
      teile.push(el('h2', { text: t('web.person.kontakt') }), karte(
        ...(k.letzter ? [el('p', {}, el('b', { text: fmt(t('web.person.zuletzt'), { wann: wann(k.letzter), kanal: art ? t('web.kanal.' + art) : kanalNamen(k.kanaele) }) }))] : []),
        ...(k.erster ? [el('small', { text: fmt(t('web.person.erster'), { monat: new Date(k.erster).toLocaleDateString(document.documentElement.lang || undefined, { month: 'long', year: 'numeric' }), n: k.unterhaltungen }) })] : [])));
      teile.push(schalter('nicht_fuer_claude', p.nicht_fuer_claude, t('web.person.nicht_fuer_claude'), 'nicht-fuer-claude-satz'),
        el('p', { id: 'nicht-fuer-claude-satz', class: ['klein', 'leise'], text: t('web.stil.nicht_fuer_claude') }),
        schalter('sofort_melden', p.sofort_melden, t('web.person.sofort_melden'), 'sofort-melden-satz'),
        el('p', { id: 'sofort-melden-satz', class: ['klein', 'leise'], text: fmt(t('web.person.sofort_melden_satz'), { name: p.name }) }), vergessen(p));
      delete rest.dataset.getippt;
      rest.replaceChildren(...teile);
    } catch {
      fehler.fehler(t('web.fehler'));
    }
  }

  // Neueste zuerst; ältere lassen sich erst trennen, wenn die neueren getrennt sind (Abbild „vorher“ stimmt sonst nicht).
  function zusammenKasten(m, name, aelter) {
    const wer = m.wer in { ich: 1, dienst: 1, claude: 1 } ? m.wer : 'dienst';
    const warum = ['nennt', 'firma', 'zusatzadresse'].includes(m.grund) ? t('web.person.zusammen.grund.' + m.grund) : (wer === 'claude' ? m.text : '');  // bei Claude sein eigener Text (bleibt Text, #389)
    const knopf = trennen(m, name);
    if (aelter) knopf.disabled = true;
    return el('div', { class: ['karte', 'zusammen', ...(wer === 'claude' ? ['claude'] : [])] },
      el('p', { class: 'kopf' }, el('b', { text: fmt(t('web.person.zusammen.' + wer), { tag: gelerntTag(m.am) }) })),
      ...(warum ? [el('p', { class: 'grund', text: t('web.personen.warum') + ' ' + warum })] : []),
      ...(m.belege.length ? [el('p', { class: 'belege' }, ...m.belege.map((b) => el('a', { class: 'verweis', href: '#/unterhaltung/' + b.unterhaltung,
        text: fmt(t('web.beleg.vom'), { art: t(b.kanal === 'mail' ? 'web.beleg.mail' : 'web.beleg.nachricht'), wann: gelerntTag(b.zeit) }) })))] : []),
      el('div', { class: 'knoepfe' }, knopf),
      el('p', { class: ['klein', 'leise'], text: t(aelter ? 'web.person.zusammen.erst_neuere' : 'web.person.zusammen.satz') }));
  }

  // „Abtrennen“ (#415): Die Adresse wird wieder ein eigener Kontakt; unten die Bestätigung mit „Rückgängig“ (BED-04).
  function abtrennen(k) {
    const b = el('button', { type: 'button', class: 'knopf', text: t('web.person.abtrennen'),
      'aria-label': t('web.person.abtrennen') + ': ' + kennungName(k.art) + ' ' + k.wert });
    b.addEventListener('click', async () => {
      b.disabled = true;
      try {
        await senden('/api/personen/' + id + '/trennen', { art: k.art, wert: k.wert });
        await laden();
        rueckgaengigZeigen(fmt(t('web.person.abgetrennt'), { adresse: k.wert }),
          () => senden('/api/personen/' + id + '/trennen/zurueck', { art: k.art, wert: k.wert }), laden);
      } catch (e) {
        fehler.fehler(e.meldung || t('web.fehler'));
        fehler.scrollIntoView({ block: 'nearest' });
        b.disabled = false;
      }
    });
    return b;
  }

  function trennen(zusammenfuehrung, name) {
    const welche = zusammenfuehrung.kennungen;  // die Kennungen, die mit der Zusammenführung kamen
    const b = el('button', { type: 'button', class: 'knopf', text: t('web.person.trennen'),
      ...(welche.length ? { 'aria-label': t('web.person.trennen') + ': ' + welche.map((x) => kennungName(x.art) + ' ' + x.wert).join(', ') } : {}) });
    b.addEventListener('click', async () => {
      b.disabled = true;
      try {
        await senden('/api/zusammenfuehrungen/' + zusammenfuehrung.id + '/zuruecknehmen', {});
        await laden();
        fehler.erledigt(fmt(t('web.person.getrennt'), { a: name, b: zusammenfuehrung.person.name }));
        fehler.scrollIntoView({ block: 'nearest' });  // der Kasten ist weg: die Bestätigung steht oben
      } catch (e) {
        fehler.fehler(e.meldung || t('web.fehler'));
        fehler.scrollIntoView({ block: 'nearest' });
        b.disabled = false;
      }
    });
    return b;
  }

  function vergessen(p) {
    return el('div', { class: 'vergessen' }, rueckfrage({
      id: 'vergessen-frage', knopf: t('web.person.vergessen'), frage: fmt(t('web.person.vergessen_frage'), { name: p.name }),
      ja: t('web.person.vergessen_ja'), nein: t('web.person.vergessen_nein'), endgueltig: true,
      tun: async (ja) => {
        ja.disabled = true;
        try {
          await senden('/api/personen/' + id + '/vergessen', {});
          abgleichen();  // sofort, damit die Person auch aus dem Vorrat verschwindet (#57)
          history.pushState(null, '', '#/personen');
          zeigen();
        } catch (e) {
          fehler.fehler(t('web.fehler'));
          ja.disabled = false;
          throw e;
        }
      },
    }));
  }

  // Schalter der Person: „Nicht für Claude“ und „Sofort melden“ (#27); `feld` ist das Feld von /aendern.
  function schalter(feld, an, name, satz) {
    const b = el('button', { type: 'button', class: 'schalter', role: 'switch', 'aria-checked': String(an),
      'aria-describedby': satz }, el('span', { text: name }), el('span', { class: 'regler' }));
    b.addEventListener('click', async () => {
      b.disabled = true;
      try {
        await senden('/api/personen/' + id + '/aendern', { [feld]: b.getAttribute('aria-checked') !== 'true' });
        laden();
      } catch {
        fehler.fehler(t('web.fehler'));
        b.disabled = false;
      }
    });
    return b;
  }

  laden();
  frischAn(rest, laden);
  return el('main', { class: 'personen-seite' }, zurueckLink('#/personen'), kopf, fehler, rest, el('div', { class: 'handgriff-hinweis', role: 'status' }));
}

// ---- Suche (Paket 4d-2) -----------------------------------------------------------------------------------------
// Das Suchwort geht nur im Inhalt der Anfrage zum Dienst, nie in einer Adresse; es bleibt im Feld und im Arbeitsspeicher der Seite.

let letzteSuche = '';

function auszugMarkiert(text) {
  // Der Dienst setzt jede Fundstelle zwischen U+0002 und U+0003; alles wird als Text eingefügt.
  const knoten = [];
  text.split('\u0002').forEach((teil, i) => {
    const [fund, rest] = i === 0 ? [null, teil] : teil.split('\u0003');
    if (fund !== null) knoten.push(el('mark', { text: fund }));
    knoten.push(rest ?? '');
  });
  return knoten;
}

const SUCHE_ABSCHNITT = 50;
const SUCHE_HOECHSTENS = 200;  // so viele Personen oder Termine liefert der Dienst höchstens auf einmal
const SUCHE_EINZAHL = { unterhaltungen: 'unterhaltung', personen: 'person', termine: 'termin', linkedin: 'linkedin_eins' };

// „3 Unterhaltungen · 2 Personen · 1 Termin“; Bereiche ohne Treffer fehlen.
function sucheZaehlung(zahlen) {
  return Object.entries(zahlen).filter(([, n]) => n)
    .map(([art, n]) => fmt(t('web.suche.zaehl.' + (n === 1 ? SUCHE_EINZAHL[art] : art)), { n })).join(' · ');
}

function sucheUnterhaltung(u) {
  const gegenueber = u.treffer.map((x) => x.von).find((v) => v && !v.eigen);
  const wer = gegenueber ? nameVon(gegenueber) : '';
  const titel = u.titel || (u.konto.kanal === 'mail' ? t('web.eingang.ohne_titel') : wer);
  const kopf = el('p', { class: 'kopf' },
    dienstZeichen(u.konto.kanal),
    ' ', el('b', { text: titel }));
  if (wer && wer !== titel) kopf.append(' ', el('small', { text: '· ' + wer }));
  return el('li', {}, el('a', { class: 'treffer', href: '#/unterhaltung/' + u.id }, kopf,
    ...u.treffer.map((x) => el('p', { class: 'auszug' }, ...auszugMarkiert(x.auszug)))));
}

function suchePerson(p) {
  const wo = p.gefunden_in.map((x) => t('web.suche.gefunden.' + x)).join(' · ');
  const klein = p.letzter ? fmt(t('web.personen.zuletzt'), { wann: wann(p.letzter), kanaele: kanalNamen(p.kanaele) }) : t('web.personen.kein_kontakt');
  return el('li', {}, el('a', { href: '#/personen/' + p.id }, el('b', { text: p.name }),
    el('small', { class: 'nebenzeile', text: wo }), el('small', { class: 'nebenzeile', text: klein })));
}

function sucheLinkedin(k) {
  const zeilen = [verbundenText(k).join(' · '), k.nachricht ? '' : t('web.linkedin.keine_nachricht')].filter(Boolean);
  return el('li', {}, el('a', { href: '#/suche/linkedin/' + encodeURIComponent(k.profil) }, el('b', { text: k.name }),
    ...zeilen.map((text) => el('small', { class: 'nebenzeile', text }))));
}

// Ein Bereich mit Überschrift samt Zahl; ohne Treffer fehlt er ganz.
function sucheBereich(art, zeilen, liste, mehr) {
  if (!zeilen.length) return [];
  const knopf = el('button', { type: 'button', class: 'knopf', text: t('web.suche.mehr'), 'data-ohne-netz': '' });
  knopf.addEventListener('click', () => { knopf.disabled = true; mehr(); });
  return [el('section', { 'data-bereich': art },
    el('h2', { class: 'abschnitt' }, t('web.suche.bereich.' + art), ' ', el('small', {}, '· ', el('span', { class: 'zahl', text: String(zeilen.length) }))),
    el('ul', { class: liste }, ...zeilen), ...(mehr ? [knopf] : []))];
}

function sucheBuendeln(stand, treffer) {
  for (const x of treffer) {
    const u = x.unterhaltung;
    if (!stand.gebuendelt.has(u.id)) stand.gebuendelt.set(u.id, { ...u, treffer: [] });
    stand.gebuendelt.get(u.id).treffer.push(x);
  }
}

function sucheStandAus(a) {
  const stand = { gebuendelt: new Map(), weiter: a.nachrichten.weiter, personen: a.personen.treffer, personenMehr: a.personen.mehr,
    termine: a.termine.treffer, termineMehr: a.termine.mehr, linkedin: a.linkedin?.treffer ?? [], linkedinMehr: a.linkedin?.mehr ?? false, imVorrat: a.im_vorrat === true };
  sucheBuendeln(stand, a.nachrichten.treffer);
  return stand;
}

// Holt den nächsten Abschnitt eines Bereichs; die zurückgegebene Funktion hängt ihn an, die bisherigen Treffer bleiben stehen.
async function sucheNachladen(stand, art, q) {
  if (art === 'unterhaltungen') {
    const a = await senden('/api/suche', { q, anzahl: SUCHE_ABSCHNITT, vor: stand.weiter });
    return () => { sucheBuendeln(stand, a.treffer); stand.weiter = a.weiter; };
  }
  const a = await senden('/api/suche/alles', { q, anzahl: Math.min(SUCHE_HOECHSTENS, stand[art].length + SUCHE_ABSCHNITT) });
  return () => {
    stand[art].push(...a[art].treffer.slice(stand[art].length));
    stand[art + 'Mehr'] = a[art].mehr && stand[art].length < SUCHE_HOECHSTENS;
  };
}

function sucheBereiche(s, weitere) {
  return [
    ...sucheBereich('unterhaltungen', [...s.gebuendelt.values()].map(sucheUnterhaltung), 'trefferliste', s.weiter && (() => weitere('unterhaltungen'))),
    ...sucheBereich('personen', s.personen.map(suchePerson), 'personenliste', s.personenMehr && (() => weitere('personen'))),
    ...sucheBereich('termine', s.termine.map(personTerminZeile), 'termine', s.termineMehr && (() => weitere('termine'))),
    ...sucheBereich('linkedin', s.linkedin.map(sucheLinkedin), 'personenliste', s.linkedinMehr && (() => weitere('linkedin')))];
}

function seiteSuche() {
  const feld = el('input', { type: 'search', id: 'suchwort', 'aria-label': t('web.suche.feld'), placeholder: t('web.suche.feld'), autocomplete: 'off', value: letzteSuche });
  const summe = el('p', { class: 'summe', role: 'status' });
  const [platz, leerPlatz, fehler] = [el('div'), el('div'), ort()];
  let nummer = 0;
  let stand = null;  // {gebuendelt, weiter, personen, personenMehr, termine, termineMehr, linkedin, linkedinMehr}
  function zeigen_() {
    const s = stand || { gebuendelt: new Map(), personen: [], termine: [], linkedin: [] };
    const zahlen = { unterhaltungen: s.gebuendelt.size, personen: s.personen.length, termine: s.termine.length, linkedin: s.linkedin.length };
    summe.textContent = sucheZaehlung(zahlen);
    platz.replaceChildren(...(s.imVorrat ? [el('p', { class: 'leise', text: t('web.suche.im_vorrat') })] : []), ...sucheBereiche(s, weitere));
    leerPlatz.replaceChildren(...(!stand || summe.textContent ? []
      : [leerstelle(fmt(t('web.hinweis.suche.keine'), { wort: letzteSuche }), { tipp: t('web.hinweis.suche.keine_tipp') })]));
  }
  async function weitere(art) {
    const mein = nummer;
    try {
      const anhaengen = await sucheNachladen(stand, art, letzteSuche);
      if (mein !== nummer) return;
      anhaengen();
      fehler.leeren();
    } catch {
      if (mein !== nummer) return;
      fehler.fehler(t('web.fehler'));
    }
    zeigen_();
  }
  async function suchen() {
    const mein = ++nummer;
    const q = feld.value.trim();
    letzteSuche = q;
    stand = null;
    if (!q) { fehler.leeren(); zeigen_(); return; }
    try {
      const a = await senden('/api/suche/alles', { q, anzahl: SUCHE_ABSCHNITT });
      if (mein !== nummer) return;
      stand = sucheStandAus(a);
      fehler.leeren();
    } catch {
      if (mein !== nummer) return;
      fehler.fehler(t('web.fehler'));
    }
    zeigen_();
  }
  let warten;
  feld.addEventListener('input', () => { clearTimeout(warten); warten = setTimeout(suchen, 250); });
  if (letzteSuche) suchen();
  return el('main', { class: 'suche-seite' }, el('h1', { text: t('web.nav.suche') }), feld, summe, fehler, platz, leerPlatz);
}

// ---- Heute und Überblick (Paket 8d) ---------------------------------------------------------------------------

const DRAN_ZEILEN = 3;

function datumLang(iso) {
  return new Date(iso).toLocaleDateString(document.documentElement.lang || undefined, { weekday: 'long', day: 'numeric', month: 'long' });
}

function uhrzeit(iso) {
  return new Date(iso).toLocaleTimeString(document.documentElement.lang || undefined, { hour: '2-digit', minute: '2-digit' });
}

const zahlText = (n, eins, viele) => (n === 1 ? t(eins) : fmt(t(viele), { n }));

// Belegnummern: dieselbe Nachricht trägt im ganzen Überblick dieselbe Nummer, in der Reihenfolge des ersten Auftretens.
function belegNummern(x) {
  const nummern = new Map();
  for (const a of x.abschnitte) {
    for (const aussage of a.aussagen) for (const b of aussage.belege) if (!nummern.has(b.id)) nummern.set(b.id, nummern.size + 1);
  }
  return nummern;
}

function aussageZeile(aussage, nummern) {
  const belege = aussage.belege.map((b) => {
    const nr = nummern.get(b.id);
    return el('a', { class: 'beleg', href: nachrichtAdresse(b.unterhaltung, b.id),
      'aria-label': t('web.unterhaltung.beleg') + ' ' + nr + ' (' + nachrichtZeit(b.zeit) + ')' }, el('span', { text: String(nr) }));
  });
  return el('li', {}, el('span', { text: aussage.text }), ' ', ...belege);
}

// Wohin eine Zeile von „Heute dran“ führt: zur Nachricht des Belegs, sonst zur Unterhaltung, zum Vorgang, zum Termin oder zur Person.
function dranAdresse(ziel) {
  if (ziel?.nachricht) return nachrichtAdresse(ziel.unterhaltung, ziel.nachricht);
  if (ziel?.unterhaltung) return '#/unterhaltung/' + ziel.unterhaltung;
  if (ziel?.vorgang) return '#/vorgaenge/' + ziel.vorgang;
  if (ziel?.termin) return '#/termine/' + ziel.termin;
  return ziel?.person ? '#/personen/' + ziel.person : '#/eingang';
}

function dranZeile(z) {
  const marke = z.art === 'termin' ? el('span', { class: 'marke-gruen', text: uhr(new Date(z.beginn)) })
    : z.stufe === 'ueberfaellig' ? el('span', { class: 'marke-frist', text: t('web.dran.ueberfaellig') })
      : z.art === 'frist' ? el('span', { class: 'marke-frist', text: t('web.dran.bis_heute') }) : el('span', { class: 'marke', text: t('web.dran.zugesagt') });
  const herkunft = z.beleg ? belegText({ kanal: z.beleg.kanal, zeit: z.beleg.zeit, richtung: z.beleg.eigene ? 'ausgehend' : 'eingehend',
    von: z.beleg.von ? { name: z.beleg.von } : null }, { kurz: true }) : '';
  return el('li', {}, el('a', { class: 'dran-zeile', href: dranAdresse(z.ziel) },
    el('span', { class: 'dran-text' }, el('b', { text: z.text }), herkunft ? el('small', { text: herkunft }) : ''), marke, el('span', { class: 'dran-pfeil', 'aria-hidden': 'true', text: '›' })));
}

// Die Karte „Heute dran · n“ oben in der Inbox (#576): höchstens drei Zeilen, der Rest klappt mit „n weitere zeigen“ auf.
function heuteDranKarte(x) {
  const liste = el('ul', { class: 'dran-liste' });
  const mehr = el('button', { type: 'button', class: 'dran-mehr' });
  let offen = false;
  const zeichnen = () => {
    liste.replaceChildren(...(offen ? x.zeilen : x.zeilen.slice(0, DRAN_ZEILEN)).map(dranZeile));
    mehr.hidden = x.zeilen.length <= DRAN_ZEILEN;
    mehr.textContent = offen ? t('web.dran.weniger') : fmt(t('web.dran.weitere'), { n: x.zeilen.length - DRAN_ZEILEN });
    mehr.setAttribute('aria-expanded', String(offen));
  };
  mehr.addEventListener('click', () => { offen = !offen; zeichnen(); });
  zeichnen();
  return el('section', { class: ['karte', 'ueberblick', 'heute-dran'] },
    el('div', { class: 'kartenkopf' }, el('h2', { text: fmt(t('web.dran.titel'), { n: x.anzahl }) })), liste, mehr);
}

// ---- Beleg einer Herkunft: Kanal und Absender (#50) ---------------------------------------------------------

const kurzTagZahl = (iso) => new Date(iso).toLocaleDateString(document.documentElement.lang || undefined, { day: 'numeric', month: 'numeric' });
// Wer schrieb: „dir“ bei eigenen Nachrichten, der Name der Person, sonst Name oder Kennung; leer, wenn die Quelle keinen Absender nennt.
function belegWer(n) {
  if (n.richtung === 'ausgehend' || n.von?.eigen) return t('web.beleg.dir');
  return n.von ? nameVon(n.von) : '';
}
// „Mail von Jonas A.“, „Einladung von Jonas Albrecht“, ohne Absender „Mail vom 14.12.“
function belegText(n, { einladung = false } = {}) {
  const art = t(einladung ? 'web.beleg.einladung' : n.kanal === 'mail' ? 'web.beleg.mail' : 'web.beleg.nachricht');
  const wer = belegWer(n);
  return wer ? fmt(t('web.beleg.von'), { art, wer }) : fmt(t('web.beleg.vom'), { art, wann: kurzTagZahl(n.zeit) });
}

// Eine Seite lädt nicht: eine Karte mit „Noch einmal“ statt einer Fehlerzeile (#130).
function ladefehler(hinweise, seite, laden, text) {
  hinweise.setzen('laden', { art: 'achtung', titel: fmt(t('web.hinweis.seite_laedt_nicht'), { seite: t(seite.includes('.') ? seite : 'web.nav.' + seite) }), text,
    aktion: { text: t('web.hinweis.noch_einmal'), tun: laden } });
}

// Sicherheitsmeldungen (#177): je offene Meldung eine Achtungskarte; Zeiten in der Zeitzone der Instanz.
function meldungZeit(iso, zeitzone) {
  const sprache = document.documentElement.lang || undefined;
  const teile = new Intl.DateTimeFormat(sprache, { timeZone: zeitzone, day: '2-digit', month: '2-digit', hour: '2-digit',
    minute: '2-digit', hour12: false, timeZoneName: 'short' }).formatToParts(new Date(iso));
  const w = Object.fromEntries(teile.map((x) => [x.type, x.value]));
  const tag = new Intl.DateTimeFormat(sprache, { timeZone: zeitzone, day: '2-digit', month: '2-digit' }).format(new Date(iso));
  return { tag, zeit: w.hour + ':' + w.minute, zone: w.timeZoneName };
}

function meldungenZeigen(h, hinweise, gezeigt) {
  for (const k of gezeigt) hinweise.entfernen(k);
  gezeigt.clear();
  for (const m of h.meldungen ?? []) {
    const z = meldungZeit(m.zuletzt, h.zeitzone);
    const art = m.anlass === 'neuer_zugang' ? 'zugang' : 'haeufung';
    const schluessel = 'meldung' + m.id;
    gezeigt.add(schluessel);
    hinweise.setzen(schluessel, { art: 'achtung', titel: t('web.meldung.' + art + '.titel'),
      text: fmt(t('web.meldung.' + art + '.text'), { n: m.anzahl, name: m.bezeichnung, ...z }),
      aktion: { text: t('web.meldung.gesehen'), tun: async () => {
        try {
          await senden('/api/meldungen/' + m.id + '/quittieren', {});
        } catch {
          hinweise.setzen('aktion', { art: 'achtung', titel: t('web.fehler') });
          return;
        }
        hinweise.entfernen(schluessel);
        gezeigt.delete(schluessel);
      } } });
  }
}

function seiteUeberblick() {
  const hinweise = hinweisKarten();
  const inhalt = el('div', {});
  async function laden() {
    try {
      const antwort = await holen('/api/ueberblick');
      hinweise.entfernen('laden');
      const x = antwort.ueberblick;
      if (!x) return;
      const nummern = belegNummern(x);
      const zeilen = [el('p', { class: ['datum', 'leise'], text: fmt(t('web.ueberblick.zeile'), { datum: datumLang(x.tag + 'T12:00:00'), zeit: uhrzeit(x.am) }) })];
      for (const a of x.abschnitte) {
        if (a.name) zeilen.push(el('h2', { class: 'abschnitt', text: a.name }));
        zeilen.push(el('ul', { class: 'aussagen' }, ...a.aussagen.map((aussage) => aussageZeile(aussage, nummern))));
      }
      const quellen = await gestoerteQuellen().catch(() => []);
      quellen.forEach((q, i) => hinweise.setzen('quelle' + i, { art: 'achtung', titel: fmt(t('web.ueberblick.quelle_gestoert'), { name: q.bezeichnung }),
        text: fmt(t('web.ueberblick.quelle_seit'), { seit: nachrichtZeit(q.zustand_seit) }) }));
      zeilen.push(el('p', { class: ['leise', 'ausnahmen'], text: zahlText(antwort.ausnahmen.unterhaltungen, 'web.ueberblick.ausnahmen_eine', 'web.ueberblick.ausnahmen') }));
      inhalt.replaceChildren(...zeilen);
    } catch {
      ladefehler(hinweise, 'web.ueberblick.titel', laden);
    }
  }
  laden();
  frischAn(inhalt, laden);
  return el('main', { class: 'heute-seite' }, el('a', { class: 'zurueck', href: '#/eingang', text: '‹ ' + t('web.ueberblick.zurueck') }),
    el('h1', { text: t('web.ueberblick.titel') }), hinweise.wurzel, inhalt);
}

// ---- Termine und Termin (Paket 6g) ----------------------------------------------------------------------------

const TERMIN_TAGE = 14;
const TEILNEHMER_ZUERST = 3;
const tagSchluessel = (d) => [d.getFullYear(), d.getMonth() + 1, d.getDate()].map((n, i) => String(n).padStart(i ? 2 : 4, '0')).join('-');
const tagVon = (iso) => new Date(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10));
const terminBeginn = (x) => (x.ganztags ? tagVon(x.beginn) : new Date(x.beginn));
const kurzTag = (d) => d.toLocaleDateString(document.documentElement.lang || undefined, { weekday: 'short', day: 'numeric', month: 'numeric' });
const uhr = (d) => d.toLocaleTimeString(document.documentElement.lang || undefined, { hour: '2-digit', minute: '2-digit' });
const tagKopf = (d) => {
  const tage = Math.round((d.setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 86400000);
  return (tage === 0 ? t('web.termine.heute') + ' · ' : tage === 1 ? t('web.termine.morgen') + ' · ' : '') + kurzTag(d);
};
const stufeVon = (x) => x.herkunft_stufe;
const namen = (x) => x.teilnehmer.filter((k) => !k.eigen).map((k) => nameVon(k));

function herkunftZeile(x) {
  const h = x.herkunft.find((e) => e.stufe === x.herkunft_stufe);
  const sicher = x.herkunft_stufe === 'sicher';
  const text = x.herkunft_stufe === 'vermutet' ? fmt(t('web.herkunft.zeile_vermutet'), { beleg: belegText(h.nachricht) })
    : sicher && belegWer(h.nachricht) ? fmt(t('web.herkunft.zeile_sicher_von'), { beleg: belegText(h.nachricht, { einladung: true }) })
    : t('web.herkunft.' + (sicher ? 'zeile_sicher' : x.herkunft_stufe));
  return el('span', { class: ['stufe', 'stufe-' + x.herkunft_stufe].join(' '), text });
}

// Hinweis an Terminen mit Abwesenden (#330): je Person ein Satz mit Beleg; er steht neben der Karte, nie in ihrem Link.
const abwesendFelder = (x) => (x.abwesend ?? []).map((h) => el('p', { class: 'abwesend-hinweis' },
  fmt(t('web.termin.abwesend'), { name: nameVon(h.wer), bis: kurzTag(tagVon(h.bis)), vom: kurzTagZahl(tagVon(h.vom)) }) + ' ',
  el('a', { href: nachrichtAdresse(h.unterhaltung, h.nachricht), text: t('web.termin.abwesend_beleg') })));

function terminKarte(x) {
  const von = terminBeginn(x);
  const andere = namen(x);
  const mit = andere.length > 2 ? fmt(t('web.termine.teilnehmer'), { n: andere.length }) : andere.join(', ');
  const felder = abwesendFelder(x);
  return el('li', { class: felder.length ? 'mit-abwesend' : '' }, el('a', { class: 'terminkarte', href: '#/termine/' + x.id },
    el('p', { class: 'kopf' }, el('b', { text: x.titel }), el('time', { datetime: x.beginn, text: x.ganztags ? t('web.termine.ganztags') : uhr(von) })),
    el('p', { class: 'nebenzeile', text: [mit, x.konto.bezeichnung].filter(Boolean).join(' · ') }),
    ...(x.teilnehmer_unbekannt ? [el('p', { class: 'nebenzeile' }, el('span', { class: 'marke', text: t('web.termine.teilnehmer_unbekannt') }))] : []),
    herkunftZeile(x)), ...(felder.length ? [el('div', { class: 'abwesend-fuss' }, ...felder)] : []));
}

function seiteTermine() {
  const liste = el('div', { class: 'termine-liste' });
  const hinweise = hinweisKarten();
  const leer = versteckt(leerstelle(t('web.termine.leer')));
  const laden = async () => {
    try {
      hinweise.entfernen('laden');
      const heute = new Date();
      const bis = new Date(heute.getFullYear(), heute.getMonth(), heute.getDate() + TERMIN_TAGE);
      const daten = await holen('/api/termine?' + new URLSearchParams({ von: tagSchluessel(heute), bis: tagSchluessel(bis), extern: '1' }));
      const tage = new Map();
      for (const x of daten.termine) {
        const schluessel = tagSchluessel(terminBeginn(x));
        tage.set(schluessel, [...(tage.get(schluessel) ?? []), x]);
      }
      const vermutet = daten.termine.filter((x) => stufeVon(x) === 'vermutet').length;
      if (vermutet === 0) hinweise.entfernen('vermutung');
      else hinweise.setzen('vermutung', { art: 'hinweis', text: vermutet === 1 ? t('web.termine.vermutung_eine') : fmt(t('web.termine.vermutung_mehrere'), { n: vermutet }) });
      leer.hidden = daten.termine.length > 0;
      liste.replaceChildren(...[...tage.values()].flatMap((gruppe) => [
        el('h2', { text: tagKopf(terminBeginn(gruppe[0])) }), el('ul', { class: 'terminliste' }, ...gruppe.map(terminKarte))]));
    } catch {
      ladefehler(hinweise, 'termine', laden, t('web.fehler'));  // auch ohne Netz, wenn der Vorrat nichts dazu hat (#58)
    }
  };
  laden();
  frischAn(liste, laden);
  return el('main', { class: 'termine-seite' }, el('h1', { text: t('web.nav.termine') }),
    el('p', { class: 'leise', text: t('web.termine.untertitel') }), hinweise.wurzel, liste, leer);
}

function belegBlock(h, entscheiden) {
  const zeit = kurzTagZahl(h.nachricht.zeit);
  const knopf = (text, aktion, haupt) => {
    const k = el('button', { type: 'button', class: 'knopf' + (haupt ? ' haupt' : ''), text });
    k.addEventListener('click', () => entscheiden(k, h.id, aktion));
    return k;
  };
  const knoepfe = h.stufe === 'vermutet' ? [knopf(t('web.termin.ja'), 'bestaetigen', true), knopf(t('web.termin.nein'), 'verwerfen', false)]
    : [knopf(t(h.stufe === 'sicher' ? 'web.termin.nicht_sicher' : 'web.termin.doch_nicht'), 'verwerfen', false)];
  return el('div', { class: 'beleg-block' },
    el('p', { class: 'klein', text: fmt(t('web.termin.beleg'), { art: t('web.beleg.' + (h.nachricht.kanal === 'mail' ? 'mail' : 'nachricht')), wann: zeit }) }),
    ...(h.nachricht.betreff ? [el('p', { class: 'zitat', text: '„' + h.nachricht.betreff + '“' })] : []),
    el('a', { class: 'unterhaltung-link', href: nachrichtAdresse(h.nachricht.unterhaltung, h.nachricht.id), text: t('web.termin.unterhaltung') }),
    el('div', { class: 'knoepfe' }, ...knoepfe));
}

function teilnehmerKarte(k, offen) {
  const meine = (u) => u.beteiligte.some((b) => !b.eigen && ((b.person && k.person && b.person.id === k.person.id) || (b.art === k.art && b.wert === k.wert)));
  const kontakt = k.kontakt;
  const zeilen = !kontakt?.letzter ? [el('p', { class: 'nebenzeile', text: t('web.termin.kein_kontakt') })] : [
    el('p', { class: 'nebenzeile', text: fmt(t('web.termin.kontakt'), {
      erster: new Date(kontakt.erster).toLocaleDateString(document.documentElement.lang || undefined, { month: 'numeric', year: 'numeric' }), wann: wann(kontakt.letzter) }) }),
    el('p', { class: 'nebenzeile', text: fmt(t('web.termin.kanaele'), { kanaele: kanalNamen(kontakt.kanaele), n: kontakt.unterhaltungen }) })];
  const marken = [[offen.wartet_auf_mich, 'web.termin.wartet'], [offen.ich_warte, 'web.termin.ich_warte']]
    .filter(([liste]) => liste.some(meine)).map(([, text]) => el('span', { class: 'marke', text: t(text) }));
  return el('div', { class: 'karte' }, personLink(k.person, el('b', { text: nameVon(k) })), ...zeilen, ...marken);
}

function satzHerkunft(stufe, h) {
  // Die feste Regel (#451) vermutet einen Buchungslink, nicht Claude: eigener Satz mit dem Tag der Mail.
  if (stufe === 'vermutet' && h?.grundlage === 'buchungslink') return fmt(t('web.termin.satz_vermutet_buchungslink'), { wann: kurzTagZahl(h.nachricht.zeit) });
  const wer = h && stufe === 'sicher' ? belegWer(h.nachricht) : '';
  return fmt(t('web.termin.satz_' + stufe + (wer ? '_von' : '')), { wann: h ? wann(h.am) : '', wer, beleg: h ? belegText(h.nachricht) : '' });
}

function seiteTermin(id) {
  const kopf = el('h1');
  const meta = el('p', { class: 'meta' });
  const woher = el('section', { class: 'woher' });
  const abwesend = el('div');
  const bisher = el('div', { class: 'bisher' });
  const fehler = ort();

  async function entscheiden(knopf, herkunft, aktion) {
    knopf.disabled = true;
    try {
      await senden(`/api/herkunft/${herkunft}/${aktion}`, {});
      await laden();
    } catch {
      fehler.fehler(t('web.fehler'));
      knopf.disabled = false;
    }
  }

  async function laden() {
    try {
      const { termin: x } = await holen('/api/termine/' + id);
      fehler.leeren();
      document.title = x.titel;
      kopf.textContent = x.titel;
      const von = terminBeginn(x);
      const bisEnde = x.ende && !x.ganztags ? ' – ' + uhr(new Date(x.ende)) : '';
      meta.textContent = [kurzTag(von), x.ganztags ? t('web.termine.ganztags') : uhr(von) + bisEnde, x.konto.bezeichnung, x.ort].filter(Boolean).join(' · ');
      abwesend.replaceChildren(...abwesendFelder(x));
      const stufe = x.herkunft_stufe;
      const beleg = x.herkunft.find((e) => e.stufe === stufe);
      woher.className = ['woher', 'woher-' + stufe].join(' ');
      woher.replaceChildren(el('h2', { text: t('web.termin.woher') }), el('p', { class: 'woher-stufe', text: t('web.herkunft.' + stufe) }),
        el('p', { text: satzHerkunft(stufe, beleg) }),
        ...x.herkunft.map((h) => belegBlock(h, entscheiden)));
      const andere = x.teilnehmer.filter((k) => !k.eigen);
      const karten = andere.map((k) => teilnehmerKarte(k, x.offen));
      const rest = karten.slice(TEILNEHMER_ZUERST);
      rest.forEach((k) => k.setAttribute('hidden', ''));
      const mehr = el('button', { type: 'button', class: 'knopf', text: fmt(t('web.termin.mehr'), { n: rest.length }), 'data-ohne-netz': '' });
      mehr.addEventListener('click', () => { rest.forEach((k) => k.removeAttribute('hidden')); mehr.remove(); });
      bisher.replaceChildren(el('h2', { text: t('web.termin.bisher') }),
        ...(andere.length ? karten : [el('div', { class: 'karte' }, el('b', { text: t('web.termin.nur_du') }), el('p', { class: 'nebenzeile', text: t('web.termin.keine_weiteren') }))]),
        ...(rest.length ? [mehr] : []));
    } catch {
      fehler.fehler(t('web.fehler'));
    }
  }

  laden();
  return el('main', { class: 'termine-seite' }, zurueckLink('#/termine'), kopf, meta, fehler, abwesend, woher, bisher);
}

// Zeit seit einem Zeitpunkt als Zahl mit Einheit („4 Minuten“), für „vor {dauer}“ und „seit {dauer}“.
function dauer(iso) {
  const minuten = Math.max(0, Math.round((Date.now() - new Date(iso)) / 60000));
  const [wert, einheit] = minuten < 60 ? [minuten, 'minute'] : minuten < 1440 ? [Math.round(minuten / 60), 'hour'] : [Math.round(minuten / 1440), 'day'];
  return new Intl.NumberFormat(document.documentElement.lang || undefined, { style: 'unit', unit: einheit, unitDisplay: 'long' }).format(wert);
}

// ---- Setup „Antworten“ (#182): Schalter fürs Vorbereiten, Senden je Mail-Konto, Stil allgemein und Unterschrift -------

// Der Schalter steht sofort um; scheitert das Sichern, springt er zurück, und die Meldung erscheint.
function antwortenSchalter(vorbereiten, fehler, geaendert) {
  const b = el('button', { type: 'button', class: 'schalter', role: 'switch', 'aria-checked': String(vorbereiten) },
    el('span', { text: t('web.antworten.vorbereiten') }), el('span', { class: 'regler' }));
  let laeuft = false;
  b.addEventListener('click', async () => {
    if (laeuft) return;
    laeuft = true;
    const an = b.getAttribute('aria-checked') !== 'true';
    b.setAttribute('aria-checked', String(an));
    try {
      await senden('/api/antworten/aendern', { vorbereiten: an });
      fehler.leeren();
      geaendert();
    } catch {
      b.setAttribute('aria-checked', String(!an));
      fehler.fehler(t('web.fehler'));
    }
    laeuft = false;
  });
  return b;
}

function antwortenKonto(k) {
  return el('p', { 'data-konto': k.kurzname }, el('b', { text: k.name }), ' · ',
    k.senden ? t('web.antworten.senden_eingerichtet') : t('web.antworten.nur_lesen'));
}

// Die Zeilen des allgemeinen Stils: Merkmale und Titel. Daten fehlen sie (null), wenn der Abschnitt nicht laden konnte (#219).
const ANTWORTEN_STIL = [[['du_sie', 'anrede', 'gruss', 'laenge', 'sprache'], 'web.antworten.neue_kontakte'], [['unterschrift'], 'web.stil.unterschrift']];

// ---- Setup „Mitteilungen“ (#27, Wahl B in #523): je Anlass ein Schalter, nur wenn Mitteilungen verfügbar sind -------

const MITTEILUNG_ANLAESSE = {
  nachricht: 'web.mitteilungen.nachricht', wichtig: 'web.mitteilungen.wichtig', vorgang: 'web.mitteilungen.vorgang',
  nachfassen: 'web.mitteilungen.nachfassen', termin: 'web.mitteilungen.termin', ueberblick: 'web.mitteilungen.ueberblick',
  quelle: 'web.mitteilungen.quelle',
};

// Wie der Schalter „Antworten“: steht sofort um und springt zurück, wenn das Sichern scheitert.
function mitteilungAnlass(anlass, an, fehler) {
  const b = el('button', { type: 'button', class: 'schalter', role: 'switch', 'aria-checked': String(an), 'data-anlass': anlass },
    el('span', { text: t(MITTEILUNG_ANLAESSE[anlass]) }), el('span', { class: 'regler' }));
  let laeuft = false;
  b.addEventListener('click', async () => {
    if (laeuft) return;
    laeuft = true;
    const neu = b.getAttribute('aria-checked') !== 'true';
    b.setAttribute('aria-checked', String(neu));
    try {
      await senden('/api/mitteilungen/anlaesse', { anlass, an: neu });
      fehler.leeren();
    } catch {
      b.setAttribute('aria-checked', String(!neu));
      fehler.fehler(t('web.fehler'));
    }
    laeuft = false;
  });
  return b;
}

function einstellungenMitteilungen(stand, fehler) {
  if (!stand || !stand.verfuegbar || !stand.anlaesse) return [];
  return [el('section', { 'data-abschnitt': 'mitteilungen' }, el('h2', { text: t('web.setup.wann') }),
    el('div', { class: 'karte' }, ...Object.keys(MITTEILUNG_ANLAESSE).map((a) => mitteilungAnlass(a, stand.anlaesse[a], fehler)),
      el('p', { class: ['klein', 'leise'], text: t('web.mitteilungen.satz') })))];
}

function einstellungenAntworten(daten, stil, laden, fehler, ausgang, geaendert) {
  if (!daten || !stil || !ausgang) {
    return el('section', { 'data-abschnitt': 'antworten' }, el('div', { class: 'karte' }, el('p', { role: 'alert', text: t('web.fehler') })));
  }
  const pfad = '/api/stil';
  const zeilen = new Map();
  const bauen = (stand, [merkmale, titel]) => stilZeile(pfad, merkmale, stand, laden, teilweise, t(titel));
  // Nach Teilerfolg: die Zeile mit dem gespeicherten Stand neu aufbauen, der Block bleibt offen mit der Meldung.
  async function teilweise(merkmal) {
    try {
      const { stil: neu } = await holen(pfad);
      const zeile = bauen(neu, ANTWORTEN_STIL.find(([merkmale]) => merkmale[0] === merkmal));
      zeilen.get(merkmal).replaceWith(zeile);
      zeilen.set(merkmal, zeile);
      zeile.oeffnen().melden();
      return true;
    } catch {
      return false;
    }
  }
  const stilZeilen = ANTWORTEN_STIL.map((art) => { const z = bauen(stil, art); zeilen.set(art[0][0], z); return z; });
  return el('section', { 'data-abschnitt': 'antworten' },
    el('div', { class: 'karte' }, antwortenSchalter(daten.vorbereiten, fehler, geaendert),
      el('p', { class: ['klein', 'leise'], text: t('web.antworten.vorbereiten_satz') })),
    ...(daten.konten.length ? [el('h2', { text: t('web.setup.senden') }), el('div', { class: 'karte' }, ...daten.konten.map(antwortenKonto),
      daten.konten.every((k) => k.senden) ? '' : el('small', { text: t('web.antworten.senden_einrichten') }))] : []),
    el('h2', { text: t('web.antworten.stil_allgemein') }),
    el('div', { class: 'karte' }, ...stilZeilen, el('p', { class: ['klein', 'leise'], text: t('web.stil.allgemein') })),
    el('h2', { text: t('web.ausgang.titel') }),
    el('div', { class: 'karte' }, ...(ausgang.length ? [...ausgang.map(ausgangZeile),
      appLink({ class: 'weg', href: '#/einstellungen/ausgang', text: t('web.ausgang.ganz') })] : [el('p', { text: t('web.ausgang.leer') })])));
}

// ---- Ausgang (#181): was in deinem Namen gesendet wurde; nur lesen, alles aus Antworten als reiner Text -------------

// „heute 09:44“, „gestern 18:05“, in den letzten 7 Tagen „Mo 16:20“, sonst „12. Dez. 16:20“.
function ausgangZeit(iso) {
  const sprache = document.documentElement.lang || undefined;
  const d = new Date(iso);
  const tage = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 86400000);
  const tag = tage <= 1 ? new Intl.RelativeTimeFormat(sprache, { numeric: 'auto' }).format(-Math.max(tage, 0), 'day')
    : tage < 7 ? d.toLocaleDateString(sprache, { weekday: 'short' }).replace(/\.$/, '') : d.toLocaleDateString(sprache, { day: 'numeric', month: 'short' });
  return tag + ' ' + uhrzeit(iso);
}

const ausgangHerkunft = (e) => t(e.herkunft.art !== 'claude' ? 'web.ausgang.herkunft_ich'
  : e.geaendert ? 'web.ausgang.herkunft_geaendert' : 'web.ausgang.herkunft_unveraendert');

// Ein Link in der App, der die Seite sofort wechselt (wie die Navigation), statt auf das spätere hashchange zu warten.
function appLink(eigenschaften, ...kinder) {
  const a = el('a', eigenschaften, ...kinder);
  a.addEventListener('click', (ereignis) => {
    ereignis.preventDefault();
    history.pushState(null, '', a.getAttribute('href'));
    zeigen();
  });
  return a;
}

function ausgangZeile(e) {
  return appLink({ class: 'ausgang-zeile', href: '#/einstellungen/ausgang/' + e.nummer, 'data-ausgang': String(e.nummer) },
    el('span', {}, el('b', { text: e.an_name || e.an_adresse }), ...(e.betreff ? [' · ', e.betreff] : [])),
    el('span', { class: 'leise', text: ausgangZeit(e.zeit) + ' · ' + e.konto_bezeichnung }),
    el('span', { class: 'leise', text: ausgangHerkunft(e) }));
}

function seiteAusgang() {
  const liste = el('div', { class: 'karte' });
  const fehler = ort();
  holen('/api/ausgang?anzahl=200').then((d) => {
    liste.replaceChildren(...(d.ausgang.length ? d.ausgang.map(ausgangZeile) : [el('p', { text: t('web.ausgang.leer') })]),
      ...(d.weitere ? [el('p', { class: ['klein', 'leise'], text: t('web.ausgang.letzte') })] : []));
  }, () => fehler.fehler(t('web.fehler')));
  return el('div', { class: 'ausgang-seite' }, appLink({ class: 'zurueck', href: '#/einstellungen/antworten', text: '‹ ' + t('web.antworten.titel') }),
    el('h1', { text: t('web.ausgang.titel') }), fehler, liste);
}

// ---- Gelernt (#246): Regeln aus „Immer für diesen Absender“ mit Beleg, Zurücknehmen mit Rückfrage, Messung --------------

const gelerntTag = (iso) => new Date(iso).toLocaleDateString(document.documentElement.lang || undefined, { day: 'numeric', month: 'short' });

// Beispiele eines Vorschlags oder einer Regel mit dem Knopf, der sie zeigt oder verbirgt (`texte`: Beschriftung an/aus).
function gelerntBeispiele({ beispiele, betrifft }, texte, offen) {
  const liste = el('ul', { class: ['klein', 'leise', 'beispiele'] },
    ...beispiele.map((b) => el('li', { text: b.titel + ' · ' + gelerntTag(b.zeit) })),
    ...(betrifft > beispiele.length ? [el('li', { text: fmt(t('web.gelernt.weitere'), { n: betrifft - beispiele.length }) })] : []));
  liste.hidden = !offen;
  const knopf = el('button', { type: 'button', class: 'knopf', 'aria-expanded': String(offen), text: t(texte[offen ? 1 : 0]) });
  knopf.addEventListener('click', () => {
    liste.hidden = !liste.hidden;
    knopf.setAttribute('aria-expanded', String(!liste.hidden));
    knopf.textContent = t(texte[liste.hidden ? 0 : 1]);
  });
  return [liste, knopf];
}

const gelerntBetrifft = (n) => fmt(t(n === 1 ? 'web.gelernt.betrifft_eine' : 'web.gelernt.betrifft_viele'), { n });

// Ab so vielen Unterhaltungen warnt die Karte vor dem Übernehmen (#272).
const GELERNT_VIELE = 50;
// Erst die drei mit den meisten betroffenen Unterhaltungen, je Tipp zehn weitere.
const GELERNT_ERSTE = 3;
const GELERNT_SCHRITT = 10;

// Ein wartender Vorschlag (#272): Herkunft, Muster, Beleg mit der Wirkung, dann „Übernehmen“ oder „Nein“.
function gelerntVorschlag(v, entscheiden) {
  const [liste, knopfBelege] = gelerntBeispiele(v, ['web.gelernt.belege_an', 'web.gelernt.belege_aus'], true);
  const beleg = fmt(t('web.gelernt.nachrichten_' + v.art), { n: v.nachrichten, m: v.absender })
    + (v.beantwortet ? '' : t('web.gelernt.ohne_antwort'));
  const knopf = (aktion, text, klasse) => {
    const k = el('button', { type: 'button', class: klasse, text: t(text) });
    k.addEventListener('click', () => { k.disabled = true; entscheiden(v.id, aktion); });
    return k;
  };
  return el('div', { class: 'karte', 'data-vorschlag': String(v.id) },
    el('p', {}, el('span', { class: ['marke', 'herkunft-' + v.herkunft], text: t('web.gelernt.marke_' + v.herkunft) })),
    el('p', {}, el('b', { text: fmt(t('web.gelernt.titel_' + v.art), { muster: v.muster }) })),
    el('p', { class: ['klein', 'leise'], text: t('web.gelernt.ziel_' + v.art) }),
    el('p', { class: 'klein' }, beleg + ' · ', el('b', { text: gelerntBetrifft(v.betrifft) })),
    ...(v.beantwortet ? [el('p', { class: ['klein', 'vorschlag-warnung'], text: fmt(t(v.beantwortet === 1
      ? 'web.gelernt.beantwortet_eine' : 'web.gelernt.beantwortet_viele'), { n: v.beantwortet }) })] : []),
    ...(v.betrifft >= GELERNT_VIELE ? [el('p', { class: ['klein', 'vorschlag-warnung'], text: fmt(t('web.gelernt.viele'), { n: v.betrifft }) })] : []),
    liste, el('div', { class: ['knoepfe', 'entscheidung'] }, knopf('uebernehmen', 'web.gelernt.uebernehmen', ['knopf', 'haupt']),
      knopf('nein', 'web.gelernt.nein', 'knopf'), knopfBelege));
}

// Eine Muster-Regel (Domain, Betreff) hat keinen Absender; ihr Name ist das Muster.
function gelerntKopf(r) {
  if (r.absender) {
    return { name: r.absender.name || r.absender.wert, titel: r.absender.name || r.absender.wert,
      ziel: fmt(t('web.gelernt.ziel'), { adresse: r.absender.wert }) };
  }
  return { name: r.art === 'betreff' ? '„' + r.muster + '“' : r.muster,
    titel: fmt(t('web.gelernt.titel_' + r.art), { muster: r.muster }), ziel: t('web.gelernt.ziel_' + r.art) };
}

function gelerntBeleg(r) {
  if (r.absender) {
    return fmt(t(r.betrifft === 1 ? 'web.gelernt.beleg_eine' : 'web.gelernt.beleg_viele'),
      { seit: gelerntTag(r.zeit), beleg: gelerntTag(r.belege[0]?.zeit ?? r.zeit), n: r.betrifft });
  }
  return [fmt(t('web.gelernt.seit'), { seit: gelerntTag(r.zeit) }),
    ...(r.vorschlag ? [t('web.gelernt.uebernommen_' + r.vorschlag.herkunft)] : []), gelerntBetrifft(r.betrifft)].join(' · ');
}

function gelerntRegel(r, neuLaden) {
  const [beispiele, knopfBeispiele] = gelerntBeispiele(r, ['web.gelernt.beispiele_an', 'web.gelernt.beispiele_aus'], false);
  const { name, titel, ziel } = gelerntKopf(r);
  const zurueck = rueckfrage({
    id: 'regel-zurueck-' + r.id, knopf: t('web.gelernt.zuruecknehmen'), frage: fmt(t('web.gelernt.frage'), { name, n: r.betrifft }),
    ja: t('web.gelernt.zuruecknehmen'), nein: t('web.gelernt.abbrechen'),
    tun: async () => { await senden('/api/regeln/' + r.id + '/zurueck', {}); neuLaden(); },
  });
  zurueck.classList.add('regel-zurueck');
  return el('div', { class: 'karte', 'data-regel': String(r.id) }, el('p', {}, el('b', { text: titel })),
    el('p', { class: ['klein', 'leise'], text: ziel }), el('p', { class: 'klein', text: gelerntBeleg(r) }),
    beispiele, el('div', { class: 'knoepfe' }, knopfBeispiele, zurueck));
}

// Anteil richtig, wenn die Vorschläge einer Spalte schon gegolten hätten (rückblickend gerechnet).
function gelerntProzent(m, { entfallen, falsch }) {
  const wert = 1 - (m.korrigiert - entfallen + falsch) / m.unterhaltungen;
  return Math.round(Math.max(0, Math.min(1, wert)) * 100) + ' %';
}

const gelerntZahl = (schluessel, n) => fmt(t('web.gelernt.' + schluessel + (n === 1 ? '_eine' : '_viele')), { n });

// Beide Spalten der letzten Messung: Vorschläge der festen Regeln und die von Claude.
function gelerntSpalten(m) {
  const { regeln, claude } = m.vorschlaege;
  const spalte = (werte, text) => el('div', {}, el('p', { class: 'gross', text: gelerntProzent(m, werte) }), el('p', { text: t(text) }));
  return [el('div', { class: 'messung-spalten' }, spalte(regeln, 'web.gelernt.mit_regeln'), spalte(claude, 'web.gelernt.mit_claude')),
    el('p', { class: ['klein', 'leise'], text: fmt(t('web.gelernt.messung_rueckblick'), { k: m.korrigiert, n: m.unterhaltungen,
      a: gelerntZahl('entfallen', regeln.entfallen), b: gelerntZahl('unterhaltungen', regeln.falsch), c: claude.entfallen, d: claude.falsch }) }),
    ...(claude.falsch ? [el('p', { class: 'klein', text: gelerntZahl('zurueckgehalten', claude.falsch) })] : [])];
}

function gelerntMessung(m) {
  if (m.anteil_richtig === null) return el('div', { class: 'karte' }, el('p', { class: 'leise', text: t('web.gelernt.messung_leer') }));
  return el('div', { class: 'karte', 'data-messung': '' }, ...(m.vorschlaege ? gelerntSpalten(m) : [
    el('p', { class: 'gross', text: Math.round(m.anteil_richtig * 100) + ' %' }), el('p', { text: t('web.gelernt.richtig') }),
    el('p', { class: ['klein', 'leise'], text: fmt(t('web.gelernt.messung_satz'), { k: m.korrigiert, n: m.unterhaltungen }) })]));
}

// Die wartenden Vorschläge, die größten zuerst; `stand.gezeigt` bleibt über das Neuladen erhalten, so rückt der nächste nach.
function gelerntWartende(vorschlaege, stand, entscheiden) {
  if (!vorschlaege.length) return [];
  const sortiert = [...vorschlaege].sort((a, b) => b.betrifft - a.betrifft);
  const karten = el('div', {});
  const mehr = el('button', { type: 'button', class: ['knopf', 'vorschlaege-mehr'] });
  const zeigen = () => {
    for (const v of sortiert.slice(karten.childElementCount, stand.gezeigt)) karten.append(gelerntVorschlag(v, entscheiden));
    const rest = sortiert.length - karten.childElementCount;
    mehr.textContent = fmt(t('web.gelernt.vorschlaege_mehr'), { n: rest });
    if (!rest) mehr.remove();
  };
  mehr.addEventListener('click', () => { stand.gezeigt += GELERNT_SCHRITT; zeigen(); });
  const teile = [el('h2', { text: fmt(t('web.gelernt.vorschlaege'), { n: vorschlaege.length }) }), karten, mehr];
  zeigen();
  return vorschlaege.length > karten.childElementCount ? teile : teile.slice(0, 2);
}

function seiteGelernt(geaendert = () => {}) {
  const inhalt = el('div', { class: 'gelernt-inhalt' });
  const fehler = ort();
  const stand = { gezeigt: GELERNT_ERSTE };
  // Auch nach einem Fehler neu laden: der Vorschlag kann inzwischen entschieden sein.
  async function entscheiden(nummer, aktion) {
    let gelungen = true;
    try {
      await senden('/api/regel-vorschlaege/' + nummer + '/' + aktion, {});
    } catch {
      gelungen = false;
    }
    geaendert();
    await laden();
    if (!gelungen) fehler.fehler(t('web.fehler'));
  }
  async function laden() {
    try {
      const [{ regeln }, messung, { vorschlaege }] = await Promise.all([holen('/api/regeln'), holen('/api/lernen/messung'),
        holen('/api/regel-vorschlaege?zustand=wartend')]);
      fehler.leeren();
      inhalt.replaceChildren(
        ...gelerntWartende(vorschlaege, stand, entscheiden),
        el('h2', { text: fmt(t('web.gelernt.regeln'), { n: regeln.length }) }),
        ...(regeln.length ? regeln.map((r) => gelerntRegel(r, () => { geaendert(); return laden(); }))
          : [el('div', { class: 'karte' }, el('p', { text: t('web.gelernt.leer') }), el('p', { class: ['klein', 'leise'], text: t('web.gelernt.leer_tipp') }))]),
        el('h2', { text: t('web.gelernt.messung') }), gelerntMessung(messung));
    } catch {
      fehler.fehler(t('web.fehler'));
    }
  }
  laden();
  return el('div', { class: 'personen-seite' }, appLink({ class: 'zurueck', href: '#/einstellungen', text: '‹ ' + t('web.nav.einstellungen') }),
    el('h1', { text: t('web.gelernt.titel') }), el('p', { class: 'leise', text: t('web.gelernt.satz') }), fehler, inhalt);
}

// Der Stand für die Zeile „Gelernt“ in Setup.
function gelerntStand(regeln, messung) {
  const x = messung.anteil_richtig === null ? '–' : String(Math.round(messung.anteil_richtig * 100));
  return !regeln.length ? t('web.gelernt.einstieg_leer')
    : fmt(t(regeln.length === 1 ? 'web.gelernt.einstieg_zeile_eine' : 'web.gelernt.einstieg_zeile'), { n: regeln.length, x });
}

// Was der Mail-Server geantwortet hat und ob die Kopie in „Gesendet“ liegt; ohne Grund entfällt „: {grund}“.
function ausgangErgebnis(e) {
  const mitGrund = (schluessel, grund) => (grund ? fmt(t(schluessel + '_grund'), { grund }) : t(schluessel));
  if (e.ergebnis === 'gesendet') {
    return e.ablage === 'abgelegt' ? t('web.ausgang.ergebnis.abgelegt') : e.ablage === 'keine' ? t('web.ausgang.ergebnis.gesendet')
      : e.ablage === 'fehler' ? mitGrund('web.ausgang.ergebnis.ablage_fehler', e.ablage_text) : t('web.ausgang.ergebnis.ablage_offen');
  }
  return e.ergebnis === 'offen' ? t('web.ausgang.ergebnis.offen') : mitGrund('web.ausgang.ergebnis.' + e.ergebnis, e.fehlertext);
}

function ausgangFeld(name, bezeichnung, wert) {
  return el('p', { class: 'ausgang-feld', 'data-feld': name }, el('span', { class: 'leise', text: bezeichnung }), ' ', el('span', { text: wert }));
}

function ausgangKarte(e) {
  const claude = e.herkunft.art === 'claude';
  const anzahl = claude ? e.herkunft.belege.length : 0;
  const entwurf = claude ? fmt(t('web.ausgang.entwurf_claude'),
    { zeit: ausgangZeit(e.herkunft.zeit), belege: fmt(t(anzahl === 1 ? 'web.antwort.beleg_eins' : 'web.antwort.beleg_mehr'), { n: anzahl }) }) : t('web.ausgang.herkunft_ich');
  return el('div', { class: 'karte' },
    ausgangFeld('an', t('web.antwort.an'), e.an_name ? e.an_name + ' · ' + e.an_adresse : e.an_adresse),
    ausgangFeld('von', t('web.antwort.von'), e.konto_bezeichnung), ausgangFeld('entwurf', t('web.ausgang.entwurf'), entwurf),
    ...(claude ? [ausgangFeld('geaendert', t('web.ausgang.geaendert'), t(e.geaendert ? 'web.ausgang.ja' : 'web.ausgang.nein'))] : []),
    ausgangFeld('gesendet', t('web.ausgang.gesendet'), fmt(t('web.ausgang.gesendet_von'), { geraet: e.geraet, zeit: ausgangZeit(e.zeit) })),
    ausgangFeld('ergebnis', t('web.ausgang.ergebnis'), ausgangErgebnis(e)));
}

function seiteAusgangEintrag(nummer) {
  const kopf = versteckt(el('h1'));  // erst mit dem Betreff sichtbar
  const inhalt = el('div');
  const fehler = ort();
  holen('/api/ausgang/' + nummer).then(({ ausgang: e }) => {
    kopf.textContent = e.betreff || e.an_name || e.an_adresse;
    kopf.hidden = false;
    document.title = kopf.textContent;
    const ziel = e.nachricht ? nachrichtAdresse(e.unterhaltung, e.nachricht) : '#/unterhaltung/' + e.unterhaltung;
    inhalt.replaceChildren(el('p', { class: 'leise', text: fmt(t(e.ergebnis === 'offen' ? 'web.ausgang.begonnen_um' : 'web.ausgang.gesendet_um'),
      { zeit: ausgangZeit(e.zeit) }) }), ausgangKarte(e),
    ...(e.text ? [el('div', { class: ['karte', 'ausgang-text'], text: e.text })] : []),
    ...(e.unterhaltung_da ? [appLink({ class: 'weg', href: ziel, text: t('web.ausgang.zur_unterhaltung') })] : []));
  }, () => fehler.fehler(t('web.fehler')));
  return el('div', { class: 'ausgang-seite' }, appLink({ class: 'zurueck', href: '#/einstellungen/ausgang', text: '‹ ' + t('web.ausgang.titel') }),
    kopf, fehler, inhalt);
}

// ---- Mitteilungen auf diesem Gerät (#26): Schalter unter Einstellungen › Dieses Gerät -------------------------------
// Die Erlaubnis des Browsers wird erst beim Tipp erfragt. Ob dieses Gerät angemeldet ist, sagt der Dienst; das Abo selbst
// hält der Push-Dienst des Browsers. Die Mitteilung zeigt der Worker (sw.js), nie mit Nachrichtentext.

const iphoneOhneHome = () => /iPhone|iPad|iPod/.test(navigator.userAgent)
  && !(navigator.standalone || matchMedia('(display-mode: standalone)').matches);

async function mitteilungenEin(schluessel) {
  if (await Notification.requestPermission() !== 'granted') return false;
  const registrierung = await navigator.serviceWorker.ready;
  const abo = await registrierung.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: aus64(schluessel) });
  const { endpoint, keys } = abo.toJSON();
  await senden('/api/mitteilungen/anmelden', { endpoint, p256dh: keys.p256dh, auth: keys.auth });
  return true;
}

async function mitteilungenAus() {
  const registrierung = await navigator.serviceWorker.ready;
  const abo = await registrierung.pushManager.getSubscription();
  if (abo) await abo.unsubscribe();
  await senden('/api/mitteilungen/abmelden', {});
}

function mitteilungSchalter(stand, blockiert, karte, meldung, geaendert) {
  const b = el('button', { type: 'button', class: 'schalter', role: 'switch', 'aria-checked': String(stand.angemeldet && !blockiert),
    'aria-describedby': 'mitteilung-satz' }, el('span', { text: t('web.mitteilung.titel') }), el('span', { class: 'regler' }));
  b.disabled = blockiert;
  b.addEventListener('click', async () => {
    b.disabled = true;
    meldung.leeren();
    try {
      if (stand.angemeldet) await mitteilungenAus();
      else await mitteilungenEin(stand.schluessel);
    } catch {
      meldung.fehler(t('web.fehler'));
    }
    karte.zeigen();
    geaendert();
  });
  return b;
}

function mitteilungProbe(meldung) {
  const b = el('button', { type: 'button', class: 'knopf', text: t('web.mitteilung.probe') });
  b.addEventListener('click', async () => {
    b.disabled = true;
    try {
      const { gesendet } = await senden('/api/mitteilungen/probe', {});
      if (gesendet >= 1) meldung.erledigt(t('web.mitteilung.probe_gesendet'));
      else meldung.fehler(t('web.fehler'));
    } catch {
      meldung.fehler(t('web.fehler'));
    }
    b.disabled = false;
  });
  return b;
}

function mitteilungenKarte(geaendert) {
  const karte = el('div', { class: ['karte', 'mitteilung-karte'], hidden: '' });
  const meldung = ort();
  const satz = (text) => el('p', { id: 'mitteilung-satz', class: ['klein', 'leise'], text });
  karte.zeigen = async () => {
    let stand;
    try {
      stand = await holen('/api/mitteilungen');
    } catch {
      return;  // ohne Netz oder ohne Antwort bleibt die Karte, wie sie ist
    }
    const geht = 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
    karte.hidden = !stand.verfuegbar || (!geht && !iphoneOhneHome());
    if (karte.hidden) return;
    if (iphoneOhneHome()) return karte.replaceChildren(satz(t('web.mitteilung.iphone')));
    const blockiert = Notification.permission === 'denied';
    const text = blockiert ? 'web.mitteilung.blockiert' : stand.angemeldet ? 'web.mitteilung.an' : 'web.mitteilung.aus';
    karte.replaceChildren(mitteilungSchalter(stand, blockiert, karte, meldung, geaendert), satz(t(text)),
      ...(stand.angemeldet && !blockiert ? [mitteilungProbe(meldung)] : []), meldung);
  };
  return karte;
}

// ---- Setup (#521, Entwurf A): Übersicht mit einer Zeile je Bereich, jeder Bereich auf seiner Unterseite ----------------
// Vorbild Paula (`event-planer:paula/web/app.js#einstellungen`); Reihenfolge nach BED-09, davor, was es nur hier gibt.
// Am Rechner steht die Übersicht links und die Unterseite rechts (BED-14), am Handy eines von beiden.

const setupKarte = (...kinder) => el('div', { class: 'karte' }, ...kinder);

// Rahmen einer Unterseite: „‹ Setup“, Titel, Fehlerzeile und Inhalt. `bauen` lädt die Daten und liefert den Inhalt; `aendern`
// schickt eine Änderung und lädt danach neu. `sofort` steht auch da, wenn die Daten gerade nicht laden (ohne Netz). Mit `frisch`
// lädt die Seite beim Auffrischen der App mit, außer eine Rückfrage ist offen.
function setupUnterseite(titel, bauen, { sofort = [], geaendert = () => {}, frisch = false } = {}) {
  const inhalt = el('div', { class: 'einstellungen-inhalt' }, ...sofort);
  const fehler = ort();
  async function laden() {
    try {
      const kinder = await bauen(hilfen);
      const fokus = inhalt.contains(document.activeElement) ? document.activeElement.id : '';
      fehler.leeren();
      inhalt.replaceChildren(...kinder);
      if (fokus) document.getElementById(fokus)?.focus({ preventScroll: true });
    } catch {
      fehler.fehler(t('web.fehler'));
    }
  }
  async function aendern(knopf, pfad, daten, meldung = () => 'web.fehler') {
    knopf.disabled = true;
    try {
      await senden(pfad, daten);
    } catch (e) {
      fehler.fehler(t(meldung(e)));
      knopf.disabled = false;
      return false;
    }
    // Die Karten sind danach neu gezeichnet: Der Fokus kehrt zum selben Schalter zurück.
    laden().then(() => {
      const ziel = knopf.dataset.fokus || knopf.id;
      if (ziel && document.activeElement === document.body) document.getElementById(ziel)?.focus({ preventScroll: true });
    });
    geaendert();
    return true;
  }
  const hilfen = { fehler, laden, aendern };
  laden();
  const wurzel = el('div', { class: 'personen-seite' }, appLink({ class: 'zurueck', href: '#/einstellungen', text: '‹ ' + t('web.nav.einstellungen') }),
    el('h1', { text: titel }), fehler, inhalt);
  if (frisch) frischAn(wurzel, async () => { if (!inhalt.querySelector('[role="alertdialog"]:not([hidden])')) await laden(); });
  return wurzel;
}

// Rückfrage (Baustein): schließt nach gelungener Aktion, bei einem Fehler bleibt sie offen.
const setupFrage = (id, knopf, text, ja, nein, tun, endgueltig = false) => rueckfrage({
  id, knopf, frage: text, ja, nein, endgueltig, tun: async (b) => { if (!(await tun(b))) throw new Error('fehlgeschlagen'); },
});

function quellenZustand(k) {
  if (k.zustand === 'laeuft') return k.letzter_abruf ? fmt(t('web.einstellungen.abruf'), { dauer: dauer(k.letzter_abruf) }) : '';
  const ohneVerbindung = !k.zustand_grund || k.zustand_grund === 'verbindung' || k.zustand_grund === 'still';
  if (k.zustand === 'gestoert') return fmt(t(ohneVerbindung ? 'web.einstellungen.seit_stoerung' : 'web.setup.gestoert_seit'), { dauer: dauer(k.zustand_seit) });
  return t('web.einstellungen.zustand_' + k.zustand);
}

function quelleKarte(k, { aendern }) {
  const [marke, farbe] = { laeuft: ['web.einstellungen.laeuft', 'gruen'], gestoert: ['web.einstellungen.gestoert', 'rot'] }[k.zustand] ?? [];
  const b = el('button', { type: 'button', id: 'claude-' + k.id, class: 'schalter', role: 'switch', 'aria-checked': String(k.nicht_fuer_claude) },
    el('span', { text: t('web.person.nicht_fuer_claude') }), el('span', { class: 'regler' }));
  b.addEventListener('click', () => aendern(b, '/api/konten/' + k.id + '/aendern', { nicht_fuer_claude: b.getAttribute('aria-checked') !== 'true' }));
  return setupKarte(el('p', {}, el('b', { text: k.bezeichnung || t('web.kanal.' + k.kanal) }), ' ', marke ? el('span', { class: 'marke ' + farbe, text: t(marke) }) : ''),
    el('small', { text: quellenZustand(k) }), k.zustand === 'gestoert' && k.zustand_grund ? el('p', { class: 'grundzeile', text: t('stoerung.' + k.zustand_grund) }) : '',
    k.notiz_fehler ? el('small', { text: fmt(t('web.einstellungen.notiz_fehler'), { n: k.notiz_fehler }) }) : '', b);
}

function setupQuellen(geaendert) {
  return setupUnterseite(t('web.einstellungen.quellen'), async (hilfen) => {
    const { konten } = await holen('/api/konten');  // gestörte zuerst, sonst die Reihenfolge des Dienstes
    return [...konten.filter(istGestoert), ...konten.filter((k) => !istGestoert(k))].map((k) => quelleKarte(k, hilfen));
  }, { geaendert, frisch: true });
}

const gruppeWaehlen = (g, ausgewaehlt, { aendern }) => (knopf) => {
  knopf.dataset.fokus = 'gruppe-' + g.id;  // danach steht der Fokus auf dem Schalter der Gruppe
  return aendern(knopf, '/api/gruppen/' + g.id + '/waehlen', { ausgewaehlt });
};

const abwahlFrage = (g, hilfen, ausloeser) => rueckfrage({
  id: 'abwahl-' + g.id, knopf: t('web.einstellungen.nicht_einlesen'), ausloeser, frage: fmt(t('web.einstellungen.abwahl_frage'), { gruppe: gruppeAngaben(g).name }),
  ja: t('web.einstellungen.abwahl_ja'), nein: t('web.einstellungen.abwahl_nein'),
  tun: async (b) => { if (!(await gruppeWaehlen(g, false, hilfen)(b))) throw new Error('fehlgeschlagen'); },
});

// Karte einer Gruppe (#404): Name, sonst die Mitglieder; Kanal, Personen und letzte Aktivität; bei Namen „mit …“.
function gruppeAngaben(g) {
  const mitglieder = g.mitglieder ?? [];
  const gezeigt = mitglieder.slice(0, 3);
  const weitere = Math.max(mitglieder.length, (g.personen ?? 0) - 1) - gezeigt.length;
  const namen = !gezeigt.length ? '' : weitere > 0 ? fmt(t('web.einstellungen.gruppe_namen_weitere'), { namen: gezeigt.join(', '), n: weitere })
    : gezeigt.length > 1 ? fmt(t('web.einstellungen.gruppe_namen_und'), { namen: gezeigt.slice(0, -1).join(', '), letzter: gezeigt.at(-1) })
      : gezeigt.join('');
  const mit = !g.titel || !gezeigt.length ? ''
    : weitere > 0 ? fmt(t('web.einstellungen.gruppe_mit_weiteren'), { namen: gezeigt.join(', '), n: weitere }) : fmt(t('web.einstellungen.gruppe_mit'), { namen });
  const zeile = [g.kanal ? t('web.kanal.' + g.kanal) : '', g.personen ? fmt(t('web.einstellungen.gruppe_personen'), { n: g.personen }) : '',
    g.zuletzt ? fmt(t('web.einstellungen.gruppe_zuletzt'), { wann: wann(g.zuletzt) }) : ''].filter(Boolean).join(' · ');
  return { name: g.titel || namen || t('web.einstellungen.gruppe_ohne_namen'), zeilen: [zeile, mit].filter(Boolean).map((text) => el('small', { text })) };
}

// Noch nicht entschieden: Karte mit beiden Knöpfen.
function gruppeKarte(g, hilfen) {
  const { name, zeilen } = gruppeAngaben(g);
  const ein = el('button', { type: 'button', class: 'knopf', text: t('web.einstellungen.einlesen') });
  ein.classList.add('haupt');
  ein.addEventListener('click', () => gruppeWaehlen(g, true, hilfen)(ein));
  return setupKarte(el('p', {}, el('b', { text: name }), ' ', el('span', { class: 'marke', text: t('web.einstellungen.offen') })), ...zeilen,
    el('div', { class: 'knoepfe' }, ein, abwahlFrage(g, hilfen)));
}

// Entschieden: schmale Zeile mit Schalter; Ausschalten fragt vorher nach.
function gruppeZeile(g, hilfen) {
  const { name } = gruppeAngaben(g);
  const schalter = el('button', { type: 'button', id: 'gruppe-' + g.id, class: 'schalter', role: 'switch', 'aria-checked': String(g.ausgewaehlt),
    'aria-label': fmt(t('web.setup.gruppe_einlesen'), { gruppe: name }) }, el('span', { class: 'regler' }));
  const kopf = el('div', { class: 'setup-text' }, el('b', { text: name }), el('small', { text: t(g.ausgewaehlt ? 'web.einstellungen.wird_gelesen' : 'web.einstellungen.wird_nicht_gelesen') }));
  if (!g.ausgewaehlt) schalter.addEventListener('click', () => gruppeWaehlen(g, true, hilfen)(schalter));
  return el('div', { class: ['setup-zeile', 'gruppen-zeile'].join(' ') }, kopf, g.ausgewaehlt ? abwahlFrage(g, hilfen, schalter) : schalter);
}

function setupGruppen(geaendert) {
  return setupUnterseite(t('web.einstellungen.gruppen'), async (hilfen) => {
    const { gruppen } = await holen('/api/gruppen');
    if (!gruppen.length) return [leerstelle(t('web.setup.gruppen_leer'))];
    const offen = gruppen.filter((g) => g.ausgewaehlt === null);
    const fest = gruppen.filter((g) => g.ausgewaehlt !== null);
    const kopf = (schluessel, liste) => el('h2', { text: fmt(t(schluessel), { n: liste.length }) });
    return [...(offen.length ? [kopf('web.setup.gruppen_offen', offen), ...offen.map((g) => gruppeKarte(g, hilfen))] : []),
      ...(fest.length ? [kopf('web.setup.gruppen_entschieden', fest), el('div', { class: 'setup-zeilen' }, ...fest.map((g) => gruppeZeile(g, hilfen)))] : [])];
  }, { geaendert, frisch: true });
}

function setupAntworten(geaendert) {
  // Fehlt eine der drei Antworten, zeigt der Abschnitt seine eigene Meldung (#219).
  const optional = (pfad) => holen(pfad).catch(() => null);
  return setupUnterseite(t('web.antworten.titel'), async ({ laden, fehler }) => {
    const [daten, stil, ausgang] = await Promise.all([optional('/api/antworten'), optional('/api/stil'), optional('/api/ausgang?anzahl=3')]);
    return [einstellungenAntworten(daten, stil?.stil, laden, fehler, ausgang?.ausgang, geaendert)];
  });
}

function setupMitteilungen(geaendert) {
  const karte = mitteilungenKarte(geaendert);
  karte.zeigen();
  return setupUnterseite(t('web.mitteilungen.titel'), async ({ fehler }) => [karte, ...einstellungenMitteilungen(await holen('/api/mitteilungen'), fehler)], { sofort: [karte] });
}

function zugangKarte(z, { aendern }) {
  const protokoll = el('button', { type: 'button', class: 'knopf', text: t('web.protokoll.knopf') });
  protokoll.addEventListener('click', () => protokollBlatt(z, protokoll));
  return setupKarte(el('p', {}, el('b', { text: z.bezeichnung })),
    el('small', { text: z.zuletzt ? fmt(t('web.einstellungen.zugriff'), { wann: wann(z.zuletzt) }) : t('web.einstellungen.kein_zugriff') }),
    el('div', { class: 'knoepfe' }, protokoll, setupFrage('widerruf-' + z.id, t('web.einstellungen.widerrufen'),
      fmt(t('web.einstellungen.widerrufen_frage'), { name: z.bezeichnung }), t('web.einstellungen.widerrufen'), t('web.einstellungen.abbrechen'),
      (ja) => aendern(ja, '/api/zugaenge/' + z.id + '/widerrufen', {}))));
}

// Schritt 2 der Anleitung: die Adresse der Instanz mit /mcp und „Kopieren“; ohne eingestellte Adresse nur ein Satz.
function adresseSchritt(adresse) {
  if (!adresse) return [el('p', { text: t('web.einstellungen.ohne_adresse') })];
  const ziel = adresse + '/mcp';
  const zeile = ort();
  const b = el('button', { type: 'button', class: 'knopf', text: t('web.einstellungen.kopieren') });
  b.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(ziel);
      zeile.erledigt(t('web.einstellungen.kopiert'));
    } catch { zeile.fehler(t('web.fehler')); }
  });
  return [el('div', { class: 'adresse' }, el('code', { text: ziel }), b), zeile];
}

// „Claude verbinden“: der Weg unter den Zugängen klappt die fünf Schritte darunter auf und zu.
function verbinden(adresse) {
  const b = el('button', { type: 'button', class: 'link', 'aria-expanded': 'false', 'aria-controls': 'anleitung',
    text: t('web.einstellungen.verbinden') });
  const schritte = el('ol', { class: 'anleitung' }, ...[1, 2, 3, 4, 5].map((n) =>
    el('li', {}, el('p', { text: t('web.einstellungen.schritt_' + n) }), ...(n === 2 ? adresseSchritt(adresse) : []))));
  const kasten = versteckt(el('div', { id: 'anleitung', class: 'karte' },
    el('p', { class: 'anleitung-titel', text: t('web.einstellungen.anleitung') }), schritte));
  b.addEventListener('click', () => {
    const auf = b.getAttribute('aria-expanded') !== 'true';
    b.setAttribute('aria-expanded', String(auf));
    kasten.hidden = !auf;
  });
  return [setupKarte(b), kasten];
}

function setupZugaenge(geaendert) {
  return setupUnterseite(t('web.einstellungen.zugaenge'), async (hilfen) => {
    const { zugaenge, adresse } = await holen('/api/zugaenge');
    return [...zugaenge.map((z) => zugangKarte(z, hilfen)), ...verbinden(adresse)];
  }, { geaendert });
}

// Vorrat mit Zahl und „Vorrat löschen“ (geht auch ohne Netz), dazu der Zustand des Speichers und der Startbildschirm.
function vorratTeil() {
  const teil = el('div', { class: 'vorrat-karte', 'data-ohne-netz': '' });
  teil.zeigen = async () => {
    const [n, m, dauerhaft] = await Promise.all([vorrat.zaehlen(), vorrat.meta(), navigator.storage?.persisted?.().catch(() => null)]);
    if (!m) return teil.replaceChildren(el('p', { text: t('web.vorrat.leer') }));
    const abgelegt = matchMedia('(display-mode: standalone)').matches || navigator.standalone;
    teil.replaceChildren(el('p', { text: fmt(t('web.vorrat.zeile'), { n }) }),
      ...(typeof dauerhaft === 'boolean' ? [el('p', { class: 'leise', text: t(dauerhaft ? 'web.vorrat.dauerhaft_ja' : 'web.vorrat.dauerhaft_nein') })] : []),
      ...(abgelegt ? [] : [el('p', { class: 'leise', text: t('web.vorrat.startbildschirm') })]),
      setupFrage('vorrat-frage', t('web.vorrat.loeschen'), fmt(t('web.vorrat.loeschen_frage'), { n }), t('web.vorrat.loeschen_ja'),
        t('web.vorrat.loeschen_nein'), async () => { await vorrat.loeschen(); teil.zeigen(); return true; }, true));
  };
  return teil;
}

function geraetKarte(g, { aendern }) {
  const letztes = (e) => (e.message === '409' ? 'web.einstellungen.letztes_geraet' : 'web.fehler');
  return setupKarte(el('p', {}, el('b', { text: g.name })), el('small', { text: fmt(t('web.einstellungen.geraet_zuletzt'), { wann: wann(g.zuletzt) }) }),
    setupFrage('entziehen-' + g.nummer, t('web.einstellungen.entziehen'), fmt(t('web.einstellungen.entziehen_frage'), { name: g.name }),
      t('web.einstellungen.entziehen'), t('web.einstellungen.abbrechen'), (ja) => aendern(ja, '/api/anmeldung/geraete/' + g.nummer + '/entziehen', {}, letztes)));
}

function geraetHinzufuegen(fehler) {
  const satz = ort();
  const b = el('button', { type: 'button', class: 'knopf', text: t('web.einstellungen.geraet_hinzufuegen') });
  b.addEventListener('click', async () => {
    try {
      const { code } = await senden('/api/anmeldung/code', {});
      satz.erledigt(fmt(t('web.einstellungen.code_satz'), { code }));
      fehler.leeren();
    } catch { fehler.fehler(t('web.fehler')); }
  });
  return setupKarte(b, satz);
}

// Dieses Gerät mit seinem Vorrat, darunter die anderen. Das eigene meldet sich über „Abmelden“ ab; entziehen kann es nur ein anderes.
function setupGeraete(geaendert) {
  const vorratHier = vorratTeil();
  vorratHier.zeigen();
  const name = el('p', { hidden: '' });
  const hier = [el('h2', { text: t('web.einstellungen.dieses') }), setupKarte(name, vorratHier)];
  return setupUnterseite(t('web.einstellungen.geraete'), async (hilfen) => {
    const geraete = (await holen('/api/anmeldung/geraete')).geraete.filter((g) => !g.entzogen);
    const eigenes = geraete.find((g) => g.aktuell);
    name.replaceChildren(el('b', { text: eigenes?.name ?? '' }));
    name.hidden = !eigenes;
    const andere = geraete.filter((g) => !g.aktuell);
    return [...hier, ...(andere.length ? [el('h2', { text: t('web.setup.andere_geraete') }), ...andere.map((g) => geraetKarte(g, hilfen))] : []),
      geraetHinzufuegen(hilfen.fehler)];
  }, { sofort: hier, geaendert });
}

// Erst der Vorrat, dann die Sitzung (mit Ansage): Schlägt das Abmelden fehl, ist der Vorrat trotzdem weg.
function abmeldenZeile() {
  const fehler = ort();
  const frage = setupFrage('abmelden-frage', t('web.einstellungen.abmelden'), t('web.vorrat.abmelden_frage'), t('web.vorrat.abmelden_ja'),
    t('web.vorrat.abmelden_nein'), async (ja) => {
      ja.disabled = true;
      abmeldend = true;
      await Promise.all([vorrat.loeschen(), vorrat.vormerkLeeren()]).catch(() => {});
      try {
        await senden('/api/anmeldung/abmelden', {});
      } catch {
        abmeldend = false;  // weiter angemeldet: der nächste Abgleich darf den Vorrat wieder anlegen
        fehler.fehler(t('web.fehler'));
        ja.disabled = false;
        return false;
      }
      abmeldend = false;
      angemeldet = false;
      history.replaceState(null, '', '#/anmelden');
      zeigen();
      return true;
    }, true);
  return el('div', { class: ['setup-zeile', 'abmelden-zeile'].join(' ') }, symbol('abmelden'), el('div', { class: 'setup-text' }, frage, el('small', { text: t('web.setup.nur_dieses') }), fehler));
}

const istGestoert = (k) => k.zustand === 'gestoert' || k.zustand === 'angehalten';

// Der Stand je Zeile: `[Text, Marke, Art der Marke]`; `null` blendet die Zeile aus. Fehlt eine Antwort, bleibt die Zeile ohne Stand.
const SETUP_STAND = {
  quellen: async () => {
    const { konten } = await holen('/api/konten');
    const weg = konten.filter(istGestoert);
    const name = (k) => k.bezeichnung || t('web.kanal.' + k.kanal);
    if (!weg.length) return [fmt(t(konten.length === 1 ? 'web.setup.quelle_eine' : 'web.setup.quellen'), { n: konten.length })];
    return [weg.length === 1 && weg[0].zustand === 'gestoert' ? fmt(t('web.setup.ohne_verbindung'), { name: name(weg[0]) }) : weg.map(name).join(', '),
      fmt(t('web.setup.gestoert'), { n: weg.length }), 'rot'];
  },
  gruppen: async () => {
    const { gruppen } = await holen('/api/gruppen');
    const neu = gruppen.filter((g) => g.ausgewaehlt === null).length;
    if (!gruppen.length) return [t('web.setup.gruppen_leer')];
    return [fmt(t('web.setup.eingelesen'), { n: gruppen.filter((g) => g.ausgewaehlt).length, m: gruppen.length }), neu ? fmt(t('web.setup.neu'), { n: neu }) : ''];
  },
  antworten: async () => [t((await holen('/api/antworten')).vorbereiten ? 'web.antworten.vorbereiten' : 'web.setup.antworten_aus')],
  gelernt: async () => {
    const [{ regeln }, messung] = await Promise.all([holen('/api/regeln'), holen('/api/lernen/messung')]);
    return [gelerntStand(regeln, messung)];
  },
  mitteilungen: async () => {
    const stand = await holen('/api/mitteilungen');
    return stand.verfuegbar ? [t(stand.angemeldet && window.Notification?.permission !== 'denied' ? 'web.setup.mitteilungen_an' : 'web.setup.mitteilungen_aus')] : null;
  },
  zugaenge: async () => {
    const { zugaenge } = await holen('/api/zugaenge');
    const zuletzt = zugaenge.map((z) => z.zuletzt).filter(Boolean).sort().at(-1);
    if (!zugaenge.length) return [t('web.setup.zugaenge_leer')];
    return [fmt(t(zuletzt ? 'web.setup.zugaenge' : 'web.setup.zugaenge_ohne'), { n: zugaenge.length, wann: zuletzt ? wann(zuletzt) : '' })];
  },
  geraete: async () => [fmt(t('web.setup.geraete'), { n: (await holen('/api/anmeldung/geraete')).geraete.filter((g) => !g.entzogen).length })],
  installieren: async () => (alsApp() ? null : [t('web.setup.installieren')]),
  neu: async () => {
    const datum = await zuletztNeu();
    return datum ? [fmt(t('web.setup.neu_zuletzt'), { datum })] : null;
  },
};

// Unterseiten der Übersicht; `ausgang` gehört zu „Antworten“ und hat keine eigene Zeile.
const SETUP_SEITEN = {
  quellen: ['web.einstellungen.quellen', setupQuellen], gruppen: ['web.einstellungen.gruppen', setupGruppen], antworten: ['web.antworten.titel', setupAntworten],
  gelernt: ['web.gelernt.titel', seiteGelernt], mitteilungen: ['web.mitteilungen.titel', setupMitteilungen],
  zugaenge: ['web.einstellungen.zugaenge', setupZugaenge], geraete: ['web.einstellungen.geraete', setupGeraete],
  installieren: ['web.installieren.titel', () => setupUnterseite(t('web.installieren.titel'), async () => [installAnleitung(t)])],
  neu: ['web.neu.titel', () => setupUnterseite(t('web.neu.titel'), async () => [await verlauf(setupKarte, t)])],
};
const SETUP_GRUPPEN = [['web.setup.nachrichten', ['quellen', 'gruppen', 'antworten', 'gelernt']], ['web.setup.zugang', ['mitteilungen', 'zugaenge', 'geraete']]];

function setupZeile(name) {
  const text = el('small');
  const marke = el('span', { class: 'marke', hidden: '' });
  const zeile = appLink({ class: 'setup-zeile', href: '#/einstellungen/' + name, 'data-setup': name }, symbol(name),
    el('span', { class: 'setup-text' }, el('b', { text: t(SETUP_SEITEN[name][0]) }), text), marke, el('span', { class: 'pfeil', 'aria-hidden': 'true', text: '›' }));
  zeile.stand = async () => {
    const stand = await SETUP_STAND[name]().catch(() => undefined);
    if (stand === undefined) return;  // ohne Antwort bleibt die Zeile, wie sie ist
    zeile.hidden = stand === null;
    const [satz = '', zusatz = '', art = ''] = stand ?? [];
    text.textContent = satz;
    marke.textContent = zusatz;
    marke.hidden = !zusatz;
    marke.classList.toggle('rot', art === 'rot');
  };
  return zeile;
}

function setupUebersicht() {
  const zeilen = [];
  const gruppe = ([titel, namen]) => {
    const neue = namen.map(setupZeile);
    zeilen.push(...neue);
    return [el('h2', { text: t(titel) }), el('div', { class: 'setup-zeilen' }, ...neue)];
  };
  const installieren = setupZeile('installieren');
  const neu = setupZeile('neu');
  zeilen.push(installieren, neu);
  let abmelden = abmeldenZeile();
  const [, version] = versionAbschnitt((...kinder) => el('div', { class: 'version-fuss' }, ...kinder), fmt, t);
  const wurzel = el('div', { class: ['eingang-seite', 'personen-seite', 'setup-uebersicht'] }, el('h1', { text: t('web.nav.einstellungen') }),
    ...SETUP_GRUPPEN.flatMap(gruppe), el('h2', { text: t('web.setup.app') }), el('div', { class: 'setup-zeilen' }, installieren, neu, abmelden), version);
  // Beim Wechsel auf eine Unterseite schließt eine offene Rückfrage zum Abmelden, und ihre Meldung verschwindet.
  wurzel.schliessen = () => { const neu = abmeldenZeile(); abmelden.replaceWith(neu); abmelden = neu; };
  wurzel.stand = () => Promise.all(zeilen.map((z) => z.stand()));
  wurzel.markieren = (name) => {
    for (const z of zeilen) if (z.dataset.setup === name) z.setAttribute('aria-current', 'true'); else z.removeAttribute('aria-current');
  };
  frischAn(wurzel, wurzel.stand);
  return wurzel;
}

const SETUP_BREIT = matchMedia('(min-width: 1100px)');
SETUP_BREIT.addEventListener('change', (e) => { if (e.matches) document.querySelector('main.setup')?.breiter(); });

// Die Übersicht bleibt beim Wechsel der Unterseite stehen; `oeffnen` tauscht nur die rechte Seite. Am Rechner steht dort nie eine
// leere Fläche: ohne Wahl zeigt sie die Quellen (wie der Eingang die erste Unterhaltung).
function seiteEinstellungen(teil, unterpunkt) {
  const uebersicht = setupUebersicht();
  const detail = el('div', { class: 'detail' });
  const wurzel = el('main', { class: ['geteilt', 'setup'] }, uebersicht, detail);
  let stelle = 0;  // wo die Übersicht am Handy stand
  let offen = [];
  wurzel.oeffnen = (name, nummer) => {
    offen = [name, nummer];
    const ausgang = name === 'ausgang';
    const gewaehlt = ausgang || Object.hasOwn(SETUP_SEITEN, name ?? '') ? name : '';
    if (wurzel.isConnected && wurzel.dataset.detail !== '1') stelle = window.scrollY;
    wurzel.dataset.detail = gewaehlt ? '1' : '';
    const zeigt = gewaehlt || (SETUP_BREIT.matches ? 'quellen' : '');
    detail.replaceChildren(...(!zeigt ? [] : [ausgang ? (/^\d+$/.test(nummer ?? '') ? seiteAusgangEintrag(nummer) : seiteAusgang()) : SETUP_SEITEN[zeigt][1](uebersicht.stand)]));
    detail.scrollTop = 0;
    uebersicht.markieren(ausgang ? 'antworten' : zeigt);
    if (gewaehlt) uebersicht.schliessen(); else uebersicht.stand();
    document.title = (gewaehlt ? detail : uebersicht).querySelector('h1').textContent;
    if (wurzel.isConnected) window.scrollTo(0, gewaehlt ? 0 : stelle);
  };
  // Wird das Fenster breit (iPad gedreht), bekommt die rechte Seite ihren Inhalt.
  wurzel.breiter = () => { if (!detail.hasChildNodes()) wurzel.oeffnen(...offen); };
  // Wieder Netz: den Stand nachholen und eine Unterseite, die nicht laden konnte.
  wurzel.wiederDa = () => { uebersicht.stand(); if (detail.querySelector('.ortzeile.fehler')) wurzel.oeffnen(...offen); };
  wurzel.oeffnen(teil, unterpunkt);
  if (wurzel.dataset.detail) uebersicht.stand();
  return wurzel;
}

// ---- Vorgänge (#333, Teil von #296; Entwurf aus #287): Liste mit „Am Zug“ und nächster Frist, daneben der Vorgang ------------

// Zustand eines Vorgangs (#420): du, andere, ruht, erledigt; ohne Zustand (alter Stand) zählt er wie „du“.
const zustandVon = (v) => v.zustand?.zustand ?? (v.stand === 'erledigt' ? 'erledigt' : 'du');
// „Heute dran“: du bist dran und keine offene Frage „Erledigt?“ (die steht unter „Stimmt das noch?“).
const nachfassenFaellig = (v) => zustandVon(v) === 'andere' && !v.erledigt_frage && !!v.nachfassen?.faellig;  // #422: Nachfassen ist fällig (Regel im Dienst)
const heuteDran = (v) => (zustandVon(v) === 'du' && !v.erledigt_frage) || nachfassenFaellig(v);

// Die Zahl an der Navigation: wie viele Vorgänge heute dran sind. Sie kommt nach dem Zeichnen.
async function vorgaengeNeuZeigen(nav = document.querySelector('nav')) {
  try {
    const link = nav?.querySelector('a[href="#/vorgaenge"]');
    if (!link) return;
    const n = (await holen('/api/vorgaenge')).vorgaenge.filter(heuteDran).length;
    link.querySelector('b.neu')?.remove();
    link.querySelector('span.nur-sr[data-zahl]')?.remove();
    if (!n || !link.isConnected) return;
    link.append(el('b', { class: 'neu', 'aria-hidden': 'true', text: String(n) }),
      el('span', { class: 'nur-sr', 'data-zahl': '1', text: ', ' + fmt(t('web.vorgaenge.gruppe'), { name: t('web.vorgaenge.heute_dran'), n }) }));
  } catch {
    // Ohne Zahl bleibt die Navigation, wie sie ist.
  }
}

// Die Zahl an „Inbox“ (#591): Unterhaltungen mit einer Nachricht, die du noch nicht gesehen hast; der Dienst zählt alle, nicht nur die gezeigten.
async function inboxNeuZeigen(nav = document.querySelector('nav')) {
  try {
    const link = nav?.querySelector('a[href="#/eingang"]');
    if (!link) return;
    if (ohneNetz) return;  // ohne Netz keine Zahl statt einer veralteten
    // Ohne `holen`: scheitert der Abruf, soll das nicht die Prüfung „Netz weg?“ der App auslösen; die Zahl fehlt dann nur.
    const n = (await lesen('/api/eingang/bereiche?anzahl=' + ABSCHNITT)).ordnung.neueste.neu_zahl || 0;
    link.querySelector('b.neu')?.remove();
    link.querySelector('span.nur-sr[data-zahl]')?.remove();
    if (!n || !link.isConnected) return;
    link.append(el('b', { class: 'neu', 'aria-hidden': 'true', text: String(n) }),
      el('span', { class: 'nur-sr', 'data-zahl': '1', text: fmt(t(n === 1 ? 'web.nav.inbox_neu_eine' : 'web.nav.inbox_neu_mehr'), { n }) }));
  } catch {
    // Ohne Zahl bleibt die Navigation, wie sie ist.
  }
}

// „seit heute“ / „seit n Tagen“: die Tage zählt der Dienst in der Zeitzone der Instanz (#497), nicht das Gerät.
function seitText(tage) {
  return tage === 0 ? t('web.vorgaenge.seit_heute') : tage === 1 ? t('web.vorgaenge.seit_tag') : fmt(t('web.vorgaenge.seit_tagen'), { n: tage });
}

// Die Zustandszeile unter dem Namen: wer dran ist, seit wann, zugesagt oder ruhend bis.
function zustandText(v) {
  const z = v.zustand;
  if (!z) return '';
  if (z.zustand === 'ruht') return fmt(t('web.vorgaenge.ruht_bis'), { datum: kurzTag(tagVon(z.bis)) });
  if (z.zustand === 'andere' && z.bis) return fmt(t('web.vorgaenge.zugesagt_bis'), { tag: kurzTag(tagVon(z.bis)) });
  if (z.zustand === 'erledigt') return t('web.vorgaenge.erledigt');
  return seitText(z.seit_tage);
}

// „Nachfassen ab {Tag}“ unter „Andere sind dran“ (#422); ist es fällig, steht stattdessen die Marke „Nachfassen fällig“.
const nachfassenAb = (v) => (zustandVon(v) === 'andere' && v.nachfassen && !v.nachfassen.faellig
  ? fmt(t('web.vorgaenge.nachfassen_ab'), { tag: kurzTag(tagVon(v.nachfassen.ab)) }) : '');

// „Entwurf ansehen“ und „Noch warten“ (#422), in der Zeile und in der Karte „Nächster Schritt“.
function nachfassenKnoepfe(v, tun, klasse = 'knopf') {
  const ansehen = v.entwurf && el('a', { class: [klasse, 'haupt'], href: belegAdresse(v.entwurf.nachricht, v.entwurf.unterhaltung), text: t('web.vorgaenge.entwurf_ansehen') });
  const warten = el('button', { type: 'button', class: klasse, 'data-warten': '1', text: t('web.vorgaenge.noch_warten') });
  warten.addEventListener('click', () => tun(warten, () => senden(`/api/vorgaenge/${v.id}/warten`, {})));
  return [...(ansehen ? [ansehen] : []), warten];
}

function vorgangZeile(v, wahl, tun) {
  const frist = v.naechste_frist && fmt(t('web.vorgaenge.frist'), { text: v.naechste_frist.text, datum: kurzTag(tagVon(v.naechste_frist.datum)) });
  const zustand = zustandVon(v);
  const frage = v.erledigt_frage;
  const faellig = nachfassenFaellig(v);
  const kopf = el('p', { class: 'kopf' }, el('b', { text: v.name }),
    ...(frage ? [el('span', { class: 'marke-gruen', text: t('web.vorgaenge.erledigt_frage') })]
      : [...(faellig ? [el('span', { class: 'marke-nachfassen', text: t('web.vorgaenge.nachfassen_faellig') })] : []),
        ...(v.neu > 0 ? [el('span', { class: 'marke-neu', text: fmt(t('web.vorgaenge.neu'), { n: v.neu }) })] : []),
        ...(frist ? [el('span', { class: 'marke-frist', text: frist })] : [])]));
  const unten = frage ? el('p', { class: 'nebenzeile' }, el('span', { 'aria-hidden': 'true', text: '✦ ' }), frage.grund)
    : el('p', { class: 'nebenzeile' }, ...(zustand === 'du' ? [el('span', { class: 'marke', text: t('web.vorgaenge.zustand.du') }), ' '] : []), zustandText(v),
      ...(nachfassenAb(v) ? [' · ', nachfassenAb(v)] : []),
      ...(v.entwurf && !faellig ? [' · ', el('span', { class: 'marke-entwurf', text: t('web.vorgaenge.entwurf_bereit') })] : []));
  const a = el('a', { class: 'vorgang-zeile', href: '#/vorgaenge/' + v.id }, kopf, unten);
  a.addEventListener('click', (ereignis) => {
    ereignis.preventDefault();
    history.pushState(null, '', '#/vorgaenge/' + v.id);
    wahl(v.id);
  });
  const li = el('li', { 'data-vorgang': v.id }, a);
  if (frage) {
    li.classList.add('mit-knoepfen');
    const knopf = (name, klasse, antwort) => {
      const b = el('button', { type: 'button', class: ['knopf', ...klasse], text: t(name) });
      b.addEventListener('click', () => tun(b, () => senden(`/api/vorgaenge/${v.id}/erledigt`, { antwort })));
      return b;
    };
    li.append(el('div', { class: 'knoepfe' }, knopf('web.vorgaenge.ja_erledigt', ['haupt'], 'ja'), knopf('web.vorgaenge.noch_offen', [], 'offen')));
  } else if (faellig) {
    li.classList.add('mit-knoepfen');
    li.append(el('div', { class: 'knoepfe' }, ...nachfassenKnoepfe(v, tun)));
  }
  return li;
}

// Die Gruppen der Liste in der Reihenfolge des Entwurfs; Ruht und Erledigt sind zugeklappt.
function vorgangGruppen(vorgaenge) {
  const ohneFrage = vorgaenge.filter((v) => !v.erledigt_frage || zustandVon(v) === 'erledigt');
  const von = (z) => ohneFrage.filter((v) => zustandVon(v) === z);
  return [
    { art: 'heute', name: t('web.vorgaenge.heute_dran'), zeilen: vorgaenge.filter(heuteDran) },
    { art: 'frage', name: t('web.vorgaenge.stimmt_noch'), zeilen: vorgaenge.filter((v) => v.erledigt_frage && zustandVon(v) !== 'erledigt') },
    { art: 'andere', name: t('web.vorgaenge.zustand.andere'), zeilen: von('andere').filter((v) => !nachfassenFaellig(v)) },
    { art: 'ruht', name: t('web.vorgaenge.zustand.ruht'), zeilen: von('ruht'), zu: true },
    { art: 'erledigt', name: t('web.vorgaenge.erledigt'), zeilen: von('erledigt'), zu: true },
  ].filter((g) => g.zeilen.length);
}

// Die Akte ist Markdown von Claude: Überschriften und „Offen: …“ werden zu Zeilen mit Namen links, fett bleibt fett.
// Alles wird mit textContent gesetzt, nie als HTML.
const AKTE_KOPF = /^(?:#{1,6}\s+|[-*]\s+)?(?:\*\*)?([^:*#\d][^:*#]{0,27}?)(?::\*\*|\*\*:|:)(?:\s+(.*)|$)/;
function inlineText(text) {
  const teile = [];
  text.split(/(\*\*[^*]+\*\*)/).forEach((x) => { if (x) teile.push(/^\*\*[^*]+\*\*$/.test(x) ? el('b', { text: x.slice(2, -2) }) : x); });
  return teile;
}
function akteZeilen(text, belegLinks) {
  const zeilen = [];
  let letzte = null;
  for (const roh of text.split('\n').map((z) => z.trim()).filter(Boolean)) {
    const ueberschrift = /^#{1,6}\s+(.+)$/.exec(roh);
    const kopf = ueberschrift ? [null, ueberschrift[1].replace(/\*\*/g, '').replace(/:$/, ''), ''] : AKTE_KOPF.exec(roh);
    if (kopf) {
      letzte = { name: kopf[1].trim(), teile: kopf[2] ? [kopf[2]] : [] };
      zeilen.push(letzte);
    } else if (letzte) letzte.teile.push(roh.replace(/^[-*]\s+/, ''));
    else zeilen.push({ name: '', teile: [roh.replace(/^[-*]\s+/, '')] });
  }
  return zeilen.map((z, i) => el('div', { class: 'akte-zeile' }, el('span', { class: 'akte-name', text: z.name }),
    el('div', { class: 'akte-wert' }, ...z.teile.map((x) => el('p', {}, ...inlineText(x))), ...(i === zeilen.length - 1 ? belegLinks : []))));
}

const belegAdresse = (nachricht, unterhaltung) => `#/unterhaltung/${unterhaltung}/nachricht/${nachricht}`;

// Die Zeitleiste als Chat aus den zugeordneten Originalnachrichten (#574): Kopf „Zeitleiste · N Nachrichten“, das Neueste oben, unten
// „N ältere zeigen“. Ein Tipp auf eine Nachricht zeigt das genaue Datum, „Gehört nicht dazu“ und „Ab hier gehört nichts mehr dazu“. Die
// ersten kommen mit dem Vorgang. Getrennte Nachrichten werden sofort blass und blenden mit der Linie aus; danach lädt `trennen.neu` neu.
function vorgangZeitleiste(v, trennen) {
  const { nachrichten, gesamt } = v.chat;
  let weiter = v.chat.weiter;
  let gezeigt = 0;
  const liste = el('ul', { class: 'vorgang-zeitleiste' });
  const frueher = el('button', { type: 'button', class: 'mehr', hidden: '' });
  const eintraege = new Map();  // Nachricht → [Nachricht, Zeile]
  const getrennt = (n, art, herausnahme) => {
    const weg = [...eintraege.values()].filter(([m]) => (art === 'eine' ? m.id === n.id : abHier(m, n))).map(([, li]) => li);
    for (const li of weg) {
      li.classList.add('abgetrennt');
      li.querySelectorAll('.genau, .genau-zusatz').forEach((x) => x.remove());
    }
    eintraege.get(n.id)[1].after(trennLinie('li', art, v, herausnahme, { fehler: trennen.fehler, zurueck: trennen.neu,
      weg: () => {
        for (const li of weg) li.classList.add('geht');
        setTimeout(trennen.neu, AUSBLENDEN_MS);
      } }));
  };
  const knoepfe = (n, li) => (li.classList.contains('abgetrennt') ? []
    : trennKnoepfe(n, v, n.vorgang?.id === v.id && n.vorgang.ab_hier, (art, h) => getrennt(n, art, h), trennen.fehler));
  function zeigen(neue) {
    // die Nachrichten einer Seite laufen von alt nach neu, das Neueste steht oben
    liste.append(...[...neue].reverse().map((n) => {
      const li = el('li', {});
      li.append(nachricht(n, false, n.kanal, () => knoepfe(n, li)));
      eintraege.set(n.id, [n, li]);
      return li;
    }));
    gezeigt += neue.length;
    frueher.hidden = !weiter;
    frueher.textContent = fmt(t('web.unterhaltung.aeltere'), { n: Math.max(gesamt - gezeigt, 1) });
  }
  zeigen(nachrichten);
  frueher.addEventListener('click', async () => {
    frueher.disabled = true;
    try {
      const mehr = await holen(`/api/vorgaenge/${v.id}/nachrichten?vor=${weiter}`);
      weiter = mehr.weiter;
      zeigen(mehr.nachrichten);
    } catch {
      // die Schaltfläche bleibt, ein neuer Tipp versucht es noch einmal
    } finally {
      frueher.disabled = false;
    }
  });
  return el('section', { 'data-abschnitt': 'zeitleiste' },
    el('h2', { class: 'verlauf-titel', text: fmt(t(gesamt === 1 ? 'web.vorgaenge.zeitleiste_eine' : 'web.vorgaenge.zeitleiste_viele'), { n: gesamt }) }),
    ...(gesamt ? [liste, frueher] : [el('p', { class: 'leise', text: t('web.vorgaenge.zeitleiste_leer') })]));
}

// Unterlagen und Termine am Vorgang (#424): nur lesend, jede Zeile mit Beleg; ohne Eintrag fehlt der Abschnitt.
function vorgangUnterlage(x) {
  const wer = x.richtung === 'ausgehend' || x.von?.eigen ? t('web.beleg.dir') : (x.von ? nameVon(x.von) : '');
  return el('li', {}, kanalKachel(x.kanal), el('div', {}, el('p', { class: 'titel', text: x.name }),
    el('p', { class: 'nebenzeile' }, [wer, wann(x.zeit)].filter(Boolean).join(' · ') + ' ',
      el('a', { class: 'beleg', href: belegAdresse(x.nachricht, x.unterhaltung), text: t('web.vorgaenge.beleg') }))));
}

function vorgangTermin(x) {
  const zeit = x.ganztags ? t('web.termine.ganztags') : uhr(terminBeginn(x));
  return el('li', {}, el('a', { class: 'termin', href: '#/termine/' + x.id },
    el('span', { class: 'zeit', text: kurzTag(terminBeginn(x)) }),
    el('div', {}, el('p', { class: 'titel', text: x.titel }), el('p', { class: 'herkunft', text: [zeit, x.ort].filter(Boolean).join(' · ') }))),
  el('a', { class: 'beleg', href: belegAdresse(x.nachricht, x.unterhaltung), text: t('web.vorgaenge.beleg') }));
}

function vorgangAbschnitte(v) {
  const abschnitt = (name, titel, liste, zeile, klasse) => (liste?.length
    ? [el('section', { 'data-abschnitt': name }, el('h2', { text: t(titel) }), el('ul', { class: klasse }, ...liste.map(zeile)))] : []);
  return [...abschnitt('unterlagen', 'web.vorgaenge.unterlagen', v.unterlagen, vorgangUnterlage, 'vorgang-unterlagen'),
    ...abschnitt('termine', 'web.vorgaenge.termine', v.termine, vorgangTermin, ['termine', 'vorgang-termine'])];
}

// ---- Vorgänge pflegen (#335, Entwurf A aus #296): Vorschlagskarte, Menü „⋯“, Umbenennen und Zusammenlegen -------------------
// Zusammengelegt wird nur nach einem Tipp und der Rückfrage mit den Folgen; Namen und Texte kommen nur über textContent.

// `vorsicht`: für Zusammenlegen; der Fokus liegt auf „Abbrechen“, und Enter in einem Feld bestätigt nicht.
// Leseprotokoll eines Zugangs (#518, BED-07): Blatt nur auf Tipp, Titel links, Schließen rechts, Esc schließt; je Aufruf ein Satz
// mit Namen statt Nummern, nach Tagen, 20 je Seite mit „Ältere zeigen“. Nachrichten stehen nur als Zahl da.
const PROTOKOLL_ARTEN = ['unterhaltungen', 'nachrichten', 'personen', 'termine', 'konten'];

function protokollEintrag(e) {
  const teile = PROTOKOLL_ARTEN.filter((a) => e.anzahl[a] > 0).map((a) =>
    fmt(t('web.protokoll.' + a + (e.anzahl[a] === 1 ? '_eins' : '_mehr')), { n: e.anzahl[a] }));
  const titel = teile.length ? fmt(t(e.schrieb ? 'web.protokoll.bearbeitet' : 'web.protokoll.gelesen'), { was: teile.join(', ') }) : t('web.protokoll.nichts');
  const namen = PROTOKOLL_ARTEN.flatMap((a) => {
    const liste = e.namen[a] ?? [];
    const mehr = e.anzahl[a] - liste.length;
    return [...liste, ...(liste.length && mehr > 0 ? [fmt(t('web.protokoll.weitere'), { n: mehr })] : [])];
  });
  const zeit = new Date(e.zeit);
  return el('li', { class: 'eintrag' },
    el('div', { class: 'eintrag-kopf' },
      el('b', { text: titel }), ...(e.schrieb ? [el('span', { class: 'marke', text: t('web.protokoll.schrieb') })] : []),
      el('time', { datetime: e.zeit, text: zwei(zeit.getHours()) + ':' + zwei(zeit.getMinutes()) })),
    ...(namen.length ? [el('p', { class: 'leise', text: namen.join(' · ') })] : []));
}

function protokollBlatt(z, ausloeser) {
  if (document.querySelector('dialog[open]')) return;
  const schliessen = el('button', { type: 'button', class: 'protokoll-zu', 'aria-label': t('web.protokoll.schliessen'), text: '×' });
  const liste = el('div', { class: 'protokoll-liste' });
  const fehler = ort();
  const mehr = el('button', { type: 'button', class: 'knopf', text: t('web.protokoll.aelter') });
  mehr.hidden = true;
  const d = el('dialog', { class: 'protokoll-blatt', 'aria-labelledby': 'protokoll-titel' },
    el('div', { class: 'protokoll-kopf' },
      el('div', {}, el('h2', { id: 'protokoll-titel', text: t('web.protokoll.titel') }),
        el('p', { class: 'leise', text: fmt(t('web.protokoll.untertitel'), { name: z.bezeichnung }) })), schliessen),
    liste, fehler, mehr);
  let letzterTag = null, nummer = null, ladend = false, leer = true;
  const laden = async () => {
    if (ladend) return;
    ladend = true;
    mehr.disabled = true;
    try {
      const { eintraege, weiter } = await holen('/api/zugaenge/' + z.id + '/protokoll' + (nummer ? '?vor=' + nummer : ''));
      fehler.leeren();
      for (const e of eintraege) {
        const tag = wann(e.zeit);
        if (tag !== letzterTag) {
          liste.append(el('h3', { class: 'protokoll-tag', text: tag.charAt(0).toUpperCase() + tag.slice(1) }));
          liste.append(el('ul', { class: 'protokoll-eintraege' }));
          letzterTag = tag;
        }
        liste.lastElementChild.append(protokollEintrag(e));
      }
      if (eintraege.length) leer = false;
      if (leer) liste.replaceChildren(el('p', { class: 'leise', text: t('web.protokoll.leer') }));
      nummer = weiter;
      mehr.hidden = weiter === null;
    } catch {
      fehler.fehler(t('web.fehler'), laden);
    } finally {
      ladend = false;
      mehr.disabled = false;
    }
  };
  mehr.addEventListener('click', laden);
  schliessen.addEventListener('click', () => d.close());
  d.addEventListener('close', () => { d.remove(); fokusZurueck(ausloeser); });
  document.body.append(d);
  d.showModal();
  schliessen.focus();
  laden();
}

function pflegeBlatt(titel, inhalt, knopf, tun, vorsicht = false, klasse = '') {
  if (document.querySelector('dialog[open]')) return;
  const zurueck = document.activeElement;
  const fehler = ort();
  const ja = el('button', { type: 'submit', class: ['knopf', 'haupt'], text: knopf });
  const nein = el('button', { type: 'button', class: 'knopf', text: t('web.antwort.abbrechen') });
  const form = el('form', {}, ...inhalt, fehler, el('div', { class: 'knoepfe' }, ...(vorsicht ? [nein, ja] : [ja, nein])));
  const d = el('dialog', { class: ['pflege-blatt', klasse].filter(Boolean), 'aria-labelledby': 'pflege-titel' }, el('h2', { id: 'pflege-titel', text: titel }), form);
  nein.addEventListener('click', () => d.close());
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (ja.disabled) return;
    ja.disabled = nein.disabled = true;
    try {
      await tun();
      d.close();
    } catch (f) {
      fehler.fehler(f.meldung || t('web.fehler'));
      ja.disabled = nein.disabled = false;
    }
  });
  if (vorsicht) form.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.matches('input, select')) e.preventDefault(); });
  d.addEventListener('cancel', (e) => { if (ja.disabled) e.preventDefault(); });
  const weg = () => d.close();  // „Zurück“ im Browser: die Rückfrage gehört nicht über eine andere Seite
  addEventListener('hashchange', weg);
  d.addEventListener('close', () => {
    removeEventListener('hashchange', weg);
    d.remove();
    if (zurueck?.isConnected && zurueck !== document.body) fokusZurueck(zurueck);
    // erst im nächsten Bild: WebKit nimmt den Fokus unmittelbar nach dem Entfernen des Blatts nicht an
    else requestAnimationFrame(() => requestAnimationFrame(() =>
      (document.querySelector('.vorgaenge-seite .detail h1') ?? document.querySelector('.vorgaenge-seite h1'))?.focus()));
  });
  document.body.append(d);
  d.showModal();
  if (vorsicht) nein.focus();
}

function nameFeld(text, wert) {
  const feld = el('input', { type: 'text', maxlength: '80', required: '', autocomplete: 'off' });
  feld.value = wert;
  return [el('label', { class: 'pflege-feld' }, el('span', { text }), feld), feld];
}

function umbenennenBlatt(v, fertig) {
  const [zeile, feld] = nameFeld(t('web.vorgaenge.name'), v.name);
  pflegeBlatt(t('web.vorgaenge.umbenennen'), [zeile], t('web.vorgaenge.speichern'), async () => {
    await senden(`/api/vorgaenge/${v.id}/umbenennen`, { name: feld.value });
    await fertig(v.id);
  });
}

// `ziel` bleibt, eine der `quellen` geht darin auf; bei mehreren wählt der Betreiber zuerst.
function zusammenlegenBlatt(ziel, quellen, fertig) {
  const wahl = el('select', {}, ...quellen.map((q) => el('option', { value: q.id, text: q.name })));
  const [zeile, feld] = nameFeld(t('web.vorgaenge.zielname'), ziel.name);
  const folgen = el('div', {});
  const quelle = () => quellen.find((q) => String(q.id) === wahl.value);
  const zeigen = () => {
    const n = (ziel.nachrichten ?? 0) + (quelle().nachrichten ?? 0);
    folgen.replaceChildren(el('p', { text: fmt(t('web.vorgaenge.geht_auf'), { quelle: quelle().name, ziel: ziel.name }) }),
      el('ul', {}, ...[n > 1 ? fmt(t('web.vorgaenge.folge_nachrichten'), { n }) : '', t('web.vorgaenge.folge_akte'),
        t('web.vorgaenge.folge_name')].filter(Boolean).map((text) => el('li', { text }))));
  };
  wahl.addEventListener('change', zeigen);
  zeigen();
  const auswahl = quellen.length > 1 ? [el('label', { class: 'pflege-feld' }, el('span', { text: t('web.vorgaenge.welcher') }), wahl)] : [];
  pflegeBlatt(t('web.vorgaenge.zusammen_titel'), [...auswahl, folgen, zeile], t('web.vorgaenge.zusammenlegen'), async () => {
    await senden(`/api/vorgaenge/${ziel.id}/zusammenlegen`, { quelle: quelle().id, name: feld.value });
    await fertig(ziel.id);
  }, true);
}

// Das ⋯-Menü (#527, gemeinsamer Baustein für Unterhaltung und Vorgang): `knoepfe` sind Knöpfe oder Behälter mit Knöpfen; ein Tipp auf
// einen Knopf schließt das Menü und setzt den Fokus zurück, dann läuft dessen eigener Handgriff.
function mehrMenue(name, knoepfe) {
  const menue = el('details', { class: 'mehr' }, el('summary', { 'aria-label': name, text: '⋯' }), el('div', {}, ...knoepfe));
  menue.addEventListener('click', (e) => {
    if (!(e.target instanceof Element) || !e.target.closest('button, a')) return;
    menue.open = false;
    menue.querySelector('summary').focus();
  }, true);
  // Offen schließt es auch bei einem Tipp daneben und bei Esc, egal wo der Fokus steht.
  const schliessen = (e) => {
    if (menue.isConnected && (e.type === 'keydown' ? e.key !== 'Escape' : menue.contains(e.target))) return;
    if (e.type === 'keydown' && menue.isConnected) menue.querySelector('summary').focus();
    menue.open = false;
    for (const art of ['pointerdown', 'keydown']) document.removeEventListener(art, schliessen, true);
  };
  menue.addEventListener('toggle', () => {
    for (const art of ['pointerdown', 'keydown']) {
      if (menue.open) document.addEventListener(art, schliessen, true);
      else document.removeEventListener(art, schliessen, true);
    }
  });
  menue.addEventListener('focusout', (e) => { if (e.relatedTarget && !menue.contains(e.relatedTarget)) menue.open = false; });
  return menue;
}

function vorgangMenue(v, andere, fertig) {
  const punkt = (text, tun) => {
    const knopf = el('button', { type: 'button', text });
    knopf.addEventListener('click', tun);
    return knopf;
  };
  return mehrMenue(t('web.vorgaenge.mehr'), [el('p', { class: ['klein', 'leise', 'menue-info'], text: fmt(t('web.vorgaenge.angelegt'), { datum: tagKurz(v.angelegt) }) }),
    punkt(t('web.vorgaenge.umbenennen'), () => umbenennenBlatt(v, fertig)),
    ...(andere.length ? [punkt(t('web.vorgaenge.mit_anderem'), () => zusammenlegenBlatt(v, andere, fertig))] : [])]);
}

function vorschlagKarte(p, vorgaenge, fertig, fehler) {
  const [ziel, quelle] = p.vorgaenge.map((x) => vorgaenge.find((v) => v.id === x.id) ?? x);
  const zusammen = el('button', { type: 'button', class: ['knopf', 'haupt'], text: t('web.vorgaenge.zusammenlegen') });
  zusammen.addEventListener('click', () => zusammenlegenBlatt(ziel, [quelle], fertig));
  const getrennt = el('button', { type: 'button', class: 'knopf', text: t('web.vorgaenge.getrennt') });
  getrennt.addEventListener('click', async () => {
    getrennt.disabled = true;
    try {
      await senden(`/api/vorgaenge/vorschlaege/${p.id}/getrennt`, {});
      await fertig();
    } catch (f) {
      fehler.fehler(f.meldung || t('web.fehler'));
      getrennt.disabled = false;
    }
  });
  return el('section', { class: ['karte', 'vorschlag'], 'data-vorschlag': p.id },
    el('h2', { text: t('web.vorgaenge.vorschlag_titel') }),
    el('p', {}, el('b', { text: ziel.name }), ' ' + t('web.vorgaenge.und') + ' ', el('b', { text: quelle.name })),
    el('p', { text: p.text }),
    el('p', { class: 'belege' }, ...p.belege.map((b) => el('a', { class: 'beleg', href: belegAdresse(b.nachricht, b.unterhaltung), text: t('web.vorgaenge.beleg') }))),
    el('div', { class: 'knoepfe' }, zusammen, getrennt));
}

const PUNKT_ARTEN = ['vereinbart', 'offen'];
// „Vereinbart“ und „Offen“ (#423): Zeilen von Claude mit Beleg, „Stimmt nicht“, „Ändern“ und früheren Fassungen; Texte nur über textContent.
function punktBelege(p) {
  return p.verweise.map((x) => el('a', { class: 'beleg', href: belegAdresse(x.nachricht, x.unterhaltung), text: t('web.vorgaenge.beleg') }));
}

function punktFassung(f) {
  const kopf = `${fmt(t('web.akte.fassung'), { n: f.fassung })} · ${nachrichtZeit(f.am)} · ${f.wer === 'ich' ? t('web.akte.du') : 'Claude'}`;
  return el('p', { class: 'punkt-fassung' }, el('b', { text: kopf }), ' · ', f.text);
}

function punktZeile(p, neuLaden) {
  const fehler = ort();
  const tun = async (b, ablauf) => {
    b.disabled = true;
    fehler.leeren();
    try {
      await ablauf();
      neuLaden();
    } catch (e) {
      fehler.fehler(e.meldung || t('web.fehler'));
      b.disabled = false;
    }
  };
  const knopf = (name, klasse, ablauf) => {
    const b = el('button', { type: 'button', class: ['knapp', ...klasse], text: t(name) });
    b.addEventListener('click', () => ablauf(b));
    return b;
  };
  const basis = `/api/vorgaenge/${p.vorgang}/punkte/${p.punkt}`;
  const frist = p.frist && el('span', { class: ['marke', 'punkt-frist'], text: p.art === 'vereinbart'
    ? fmt(t('web.vorgaenge.zugesagt_bis'), { tag: kurzTag(tagVon(p.frist)) }) : kurzTag(tagVon(p.frist)) });
  const li = el('li', { 'data-punkt': p.punkt });
  // Umbau Schritt 9 (#573): unter dem Text nur eine leise Zeile „N Belege · ⋯“; Ändern, „Stimmt nicht“ und frühere Fassungen liegen im ⋯.
  const fuss = () => {
    const eintrag = (text, tun) => {
      const k = el('button', { type: 'button', text });
      k.addEventListener('click', () => tun(k));
      return k;
    };
    const fruehere = el('div', { class: 'punkt-fassungen', hidden: '' }, ...p.fassungen.map(punktFassung));
    const eintraege = [eintrag(t('web.akte.aendern'), () => bearbeiten())];
    if (p.zurueck_moeglich) {
      const nr = p.fassungen.length ? fmt(t('web.akte.stimmt_nicht_zurueck'), { n: Math.max(...p.fassungen.map((f) => f.fassung)) }) : t('web.akte.stimmt_nicht');
      eintraege.push(eintrag(nr, (k) => tun(k, () => senden(basis + '/zurueck', { fassung: p.fassung }))));
    }
    if (p.fassungen.length) eintraege.push(eintrag(fmt(t('web.akte.fruehere'), { n: p.fassungen.length }), () => { fruehere.hidden = !fruehere.hidden; }));
    const belege = p.verweise.length;
    const beleg = belege && el('button', { type: 'button', class: 'stand-belege', text: belege === 1 ? t('web.vorgaenge.belege_eins') : fmt(t('web.vorgaenge.belege_viele'), { n: belege }) });
    beleg?.addEventListener('click', () => belegeBlatt({ wer: p.wer, am: p.am, beleg_verweise: p.verweise }, beleg));
    return [el('p', { class: ['stand-fuss', 'punkt-fuss'] }, ...(beleg ? [beleg] : []), mehrMenue(t('web.vorgaenge.punkt_mehr'), eintraege)), fehler, fruehere];
  };
  const normal = () => li.replaceChildren(
    el('p', { class: 'punkt-text' }, ...(p.wer === 'ich' ? [el('span', { class: 'marke', text: t('web.akte.deine_fassung') }), ' '] : []), p.text,
      ...(frist ? [' ', frist] : [])), ...fuss());
  function bearbeiten() {
    const feld = el('textarea', { rows: '3', maxlength: '500', 'aria-label': t('web.akte.aendern_titel') });
    feld.value = p.text;
    li.replaceChildren(feld, el('p', { class: 'akte-knoepfe' },
      knopf('web.akte.speichern', ['voll'], (b) => tun(b, () => senden(basis + '/aendern', { text: feld.value, fassung: p.fassung }))),
      knopf('web.akte.abbrechen', [], () => normal())), fehler);
    feld.focus();
  }
  normal();
  return li;
}

// Von Claude beendete Punkte (#462): unter der Liste nur „N erledigt“; ein Tipp zeigt je Punkt die neueste Nachricht, mit der Claude ihn
// beendet hat, „N Belege“ und „Wieder öffnen“. Danach steht unten die Zeile mit „Rückgängig“.
const HAKEN = [['path', { d: 'M5 12.8 9.8 17.5 19.5 7' }]];
function punktBeendet(p, neuLaden) {
  const fehler = ort();
  const b = p.verweise.reduce((x, y) => (y.zeit > x.zeit ? y : x));
  const wer = b.richtung === 'ausgehend' || b.von?.eigen ? t('web.karte.du') : (b.von ? nameVon(b.von) : '');
  const ganz = (b.text || b.betreff || '').replace(/\s+/g, ' ').trim();
  const anfang = ganz.length > 90 ? ganz.slice(0, 90).replace(/\s+\S*$/, '') + ' …' : ganz;
  const n = p.verweise.length;
  const beleg = el('button', { type: 'button', class: 'stand-belege', text: n === 1 ? t('web.vorgaenge.belege_eins') : fmt(t('web.vorgaenge.belege_viele'), { n }) });
  beleg.addEventListener('click', () => belegeBlatt({ wer: p.wer, am: p.am, beleg_verweise: p.verweise }, beleg));
  const auf = el('button', { type: 'button', class: 'stand-belege', text: t('web.vorgaenge.wieder_oeffnen') });
  auf.addEventListener('click', async () => {
    const weg = `/api/vorgaenge/${p.vorgang}/punkte/${p.punkt}/oeffnen`;
    auf.disabled = true;
    fehler.leeren();
    try {
      await senden(weg, { fassung: p.fassung });
      rueckgaengigZeigen(t('web.vorgaenge.wieder_offen'), () => senden(weg + '/aufheben', { fassung: p.fassung }), neuLaden);
      neuLaden();
    } catch (e) {
      fehler.fehler(e.meldung || t('web.fehler'));
      auf.disabled = false;
    }
  });
  return el('li', { 'data-punkt': p.punkt }, el('p', { class: 'punkt-text', text: p.text }),
    el('p', { class: 'punkt-warum' }, fmt(t('web.vorgaenge.erledigt_am'), { zeit: nachrichtZeit(b.zeit) }), el('b', { text: wer }), ...(anfang ? [': ', el('q', { text: anfang })] : [])),
    el('p', { class: ['stand-fuss', 'punkt-fuss'] }, beleg, auf), fehler);
}

function vorgangPunkte(v, neuLaden) {
  return PUNKT_ARTEN.flatMap((art) => {
    const zeilen = (v.punkte ?? []).filter((p) => p.art === art);
    const erledigt = (v.punkte_erledigt ?? []).filter((p) => p.art === art);
    return zeilen.length || erledigt.length ? [el('section', { 'data-abschnitt': art }, el('h2', {}, el('span', { 'aria-hidden': 'true', text: '✦ ' }), t('web.vorgaenge.' + art)),
      el('ul', { class: 'vorgang-punkte' }, ...zeilen.map((p) => punktZeile({ ...p, vorgang: v.id }, neuLaden))),
      ...(erledigt.length ? [el('details', { class: 'punkte-erledigt' },
        el('summary', {}, svgZeichnen(HAKEN, LINIE), fmt(t('web.vorgaenge.erledigt_zahl'), { n: erledigt.length })),
        el('ul', { class: 'vorgang-punkte' }, ...erledigt.map((p) => punktBeendet({ ...p, vorgang: v.id }, neuLaden))))] : []))] : [];
  });
}
// Zustand im Kopf des Vorgangs (#649): eine Leiste aus vier Zeichen mit Wort, darunter der Satz. Ein Tipp auf Du, Andere, Erledigt gilt
// sofort; „Ruht“ öffnet immer erst das Blatt „Ruhen lassen bis …“. Danach steht unten die Zeile mit „Rückgängig“ (#648).
const ZUSTAND_ZEICHEN = {
  du: BEREICH_SYMBOLE.braucht_dich,
  andere: [['path', { d: 'M7 3.5h10M7 20.5h10M8.2 3.5V7l3.8 5-3.8 5v3.5M15.8 3.5V7L12 12l3.8 5v3.5' }]],
  ruht: BEREICH_SYMBOLE.spaeter,
  erledigt: [['path', { d: 'M5 12.8 9.8 17.5 19.5 7' }]],
};
const ZUSTAENDE = Object.keys(ZUSTAND_ZEICHEN);
const ZUSTAND_NAME = { du: 'web.vorgaenge.zustand.du', andere: 'web.vorgaenge.zustand.andere', ruht: 'web.vorgaenge.zustand.ruht', erledigt: 'web.vorgaenge.erledigt' };
const isoTag = (d) => d.getFullYear() + '-' + zwei(d.getMonth() + 1) + '-' + zwei(d.getDate());

function vorgangZustandKopf(v, neuLaden) {
  const fehler = ort();
  const zustand = zustandVon(v);
  const text = zustand === 'erledigt' ? [t('web.vorgaenge.erledigt')]
    : zustand === 'ruht' ? [fmt(t('web.vorgaenge.hinweis_ruht'), { datum: kurzTag(tagVon(v.zustand.bis)) })] : [t('web.vorgaenge.zustand.' + zustand), zustandText(v)];
  if (nachfassenFaellig(v)) text.push(t('web.vorgaenge.nachfassen_faellig'));
  const frist = v.naechste_frist && zustand !== 'erledigt' ? fmt(t('web.vorgaenge.frist'), { text: v.naechste_frist.text, datum: kurzTag(tagVon(v.naechste_frist.datum)) }) : '';
  const waehlen = async (neu, bis) => {
    fehler.leeren();
    try {
      const { vorgang } = await senden(`/api/vorgaenge/${v.id}/zustand`, bis ? { zustand: neu, bis } : { zustand: neu });
      const satz = neu === 'ruht' ? fmt(t('web.vorgaenge.hinweis_ruht'), { datum: kurzTag(tagVon(vorgang.zustand?.bis ?? bis)) }) : t(ZUSTAND_NAME[neu]);
      const wahl = vorgang.wahl;
      if (wahl?.id) rueckgaengigZeigen(satz, () => senden(`/api/vorgaenge/wahlen/${wahl.id}/zurueck`, {}), neuLaden);
      neuLaden();
      return true;
    } catch (e) {
      fehler.fehler(e.meldung || t('web.fehler'));
      return false;
    }
  };
  const knoepfe = ZUSTAENDE.map((z) => {
    const b = el('button', { type: 'button', role: 'radio', class: ['zustand-' + z], 'data-zustand': z, 'aria-label': t(ZUSTAND_NAME[z]),
      'aria-checked': String(z === zustand), tabindex: z === zustand ? '0' : '-1' }, svgZeichnen(ZUSTAND_ZEICHEN[z], LINIE), el('span', { text: t('web.vorgaenge.leiste_' + z) }));
    b.addEventListener('click', async () => {
      if (z === 'ruht') return ruhenBlatt(waehlen);
      if (z === zustand) return;
      for (const k of knoepfe) k.disabled = true;
      if (!await waehlen(z)) for (const k of knoepfe) k.disabled = false;
    });
    return b;
  });
  const leiste = el('div', { class: 'zustand-leiste', role: 'radiogroup', 'aria-label': t('web.vorgaenge.leiste') }, ...knoepfe);
  leiste.addEventListener('keydown', (e) => {
    const schritt = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    const i = knoepfe.indexOf(document.activeElement);
    if (!schritt || i < 0) return;
    e.preventDefault();
    const ziel = knoepfe[(i + schritt + knoepfe.length) % knoepfe.length];
    for (const k of knoepfe) k.tabIndex = k === ziel ? 0 : -1;
    ziel.focus();
  });
  return el('div', { class: 'zustand-kopf' }, leiste,
    el('p', { class: 'klein' }, el('span', { class: ['marke', 'zustand-' + zustand], text: text.join(' · ') }),
      ...(frist ? [' ', el('span', { class: 'marke-frist', text: frist })] : [])), fehler);
}

// „Ruhen lassen bis …“ (#649): Blatt wie „Später“ in der Inbox. `ausfuehren(zustand, bis)` meldet, ob es geklappt hat; bis dahin bleibt der alte Zustand.
function ruhenBlatt(ausfuehren) {
  if (document.querySelector('dialog[open]')) return null;
  const zurueck = document.activeElement;
  const heute = tagBeginn(new Date());
  const monat = new Date(heute.getFullYear(), heute.getMonth() + 1, 1);
  monat.setDate(Math.min(heute.getDate(), new Date(monat.getFullYear(), monat.getMonth() + 1, 0).getDate()));
  const wahlen = [['morgen', tagUm(heute, 1, 0)], ['woche', tagUm(heute, (8 - heute.getDay()) % 7 || 7, 0)], ['monat', monat]];
  const d = el('dialog', { class: 'spaeter-blatt', 'aria-labelledby': 'ruhen-titel' }, el('h2', { id: 'ruhen-titel', text: t('web.vorgaenge.ruhen_bis') }));
  let laeuft = false;
  const los = async (bis) => {
    if (laeuft) return;
    laeuft = true;
    if (await ausfuehren('ruht', bis)) d.close();
    laeuft = false;
  };
  const knoepfe = wahlen.map(([schluessel, tag]) => {
    const k = el('button', { type: 'button', class: 'wahl' }, el('span', { text: t('web.vorgaenge.ruhen_' + schluessel) }), el('small', { text: kurzTag(tag) }));
    k.addEventListener('click', () => los(isoTag(tag)));
    return k;
  });
  const feld = el('input', { type: 'date', required: '', 'aria-label': t('web.vorgaenge.ruhen_tag'), min: isoTag(tagUm(heute, 1, 0)) });
  const eigen = el('form', { class: 'eigene-zeit', hidden: '' }, feld, el('button', { type: 'submit', class: ['knapp', 'voll'], text: t('web.vorgaenge.ruhen_ja') }));
  eigen.addEventListener('submit', (e) => { e.preventDefault(); if (feld.value) los(feld.value); });
  const zuEigen = el('button', { type: 'button', class: 'wahl', text: t('web.vorgaenge.ruhen_tag') });
  zuEigen.addEventListener('click', () => { eigen.hidden = false; feld.focus(); });
  const liste = el('div', { class: 'wahlen' }, ...knoepfe, zuEigen);
  d.append(liste, eigen, el('form', { method: 'dialog' }, el('button', { type: 'submit', class: 'knapp', text: t('web.handgriff.schliessen') })));
  d.addEventListener('keydown', (e) => pfeilWahl(e, liste));
  d.addEventListener('close', () => { d.remove(); fokusZurueck(zurueck); });
  document.body.append(d);
  d.showModal();
  knoepfe[0].focus();
  return d;
}

// „✦ Nächster Schritt“ (#420): Claudes Satz zum Zustand, dazu der Entwurf, wenn einer bereitliegt.
function vorgangNaechsterSchritt(v, neuLaden) {
  const nachfassen = nachfassenFaellig(v);
  if (!nachfassen && (zustandVon(v) !== 'du' || !(v.zustand?.grund || v.entwurf))) return [];
  const fehler = ort();
  const entwurf = v.entwurf && el('a', { class: ['knopf', 'haupt'], href: belegAdresse(v.entwurf.nachricht, v.entwurf.unterhaltung), text: t('web.vorgaenge.entwurf_ansehen') });
  const warten = nachfassen && nachfassenKnoepfe({ ...v, entwurf: null }, async (b, ablauf) => {
    b.disabled = true;
    try {
      await ablauf();
      neuLaden();
    } catch (e) {
      fehler.fehler(e.meldung || t('web.fehler'));
      b.disabled = false;
    }
  });
  return [el('section', { class: ['karte', 'naechster'], 'data-abschnitt': 'naechster' }, el('h2', { text: t('web.vorgaenge.naechster_schritt') }),
    ...(v.zustand.grund ? [el('p', { text: v.zustand.grund })] : []),
    el('div', { class: 'knoepfe' }, ...(entwurf ? [entwurf] : []), ...(warten || [])), fehler)];
}

// „Frag Claude zu diesem Vorgang“ (#425): ein Tipp startet einen kurzen Lauf nur über diesen Vorgang; die Antwort nennt ihre Belege, sonst
// lehnt der Dienst ab und die Seite zeigt seinen Satz. Was „Nicht für Claude“ ist, wird gar nicht erst gefragt.
// Das eine Feld an Claude im Vorgang (#425, seit #681 wie an Person und Firma): Fragen beantwortet Claude mit Belegen, alles andere ist ein Hinweis.
function vorgangClaude(v, laden) {
  if (!v.fuer_claude) return [el('section', { class: 'claude-hinweis', 'data-abschnitt': 'hinweis' }, el('p', { class: 'leise', text: t('web.vorgaenge.frage_gesperrt') }))];
  const basis = '/api/vorgaenge/' + v.id;
  return [claudeHinweis(basis, v.claude_verlauf || [], () => holen(basis).then((a) => a.vorgang.claude_verlauf), laden,
    { platzhalter: 'web.claude_hinweis.platzhalter_vorgang', frage: true })];
}

// Blatt „Worauf sich der Stand stützt“ (#572, Umbau Schritt 8): je Beleg Dienst-Zeichen, Absender, Zeit und „Original“, die ersten fünf, den Rest auf
// „N ältere zeigen“. „Original“ ersetzt den Inhalt im selben Blatt (nie ein zweites), mit Rückweg „‹ Belege“ und „In der Unterhaltung öffnen“.
// Der Satz von Claude je Beleg (#597): Zeile „✦ Satz“ unter Absender und Zeit, im Original „Claude fasst zusammen: Satz“; ohne Satz bleibt die Stelle leer. Texte nur über textContent.
const BELEGE_ZUERST = 5;

function belegeBlatt(a, ausloeser) {
  if (document.querySelector('dialog[open]')) return;
  const verweise = [...a.beleg_verweise].sort((x, y) => (y.zeit < x.zeit ? -1 : y.zeit > x.zeit ? 1 : y.nachricht - x.nachricht));
  const wer = (b) => (b.richtung === 'ausgehend' || b.von?.eigen ? t('web.karte.du') : (b.von ? nameVon(b.von) : ''));
  const schliessen = el('button', { type: 'button', class: 'protokoll-zu', 'aria-label': t('web.protokoll.schliessen'), text: '×' });
  const inhalt = el('div', { class: 'belege-inhalt' });
  const d = el('dialog', { class: ['protokoll-blatt', 'belege-blatt'], 'aria-labelledby': 'belege-titel' }, inhalt);
  const kopf = (titel, unter, links) => el('div', { class: 'protokoll-kopf' },
    el('div', {}, ...(links ? [links] : []), el('h2', { id: 'belege-titel', text: titel }), ...(unter ? [unter] : [])), schliessen);
  let alle = false;
  function liste() {
    const von = a.wer === 'ich' ? 'web.stuetzt.untertitel_du' : 'web.stuetzt.untertitel';
    const eins = verweise.length === 1;
    const zeilen = (alle ? verweise : verweise.slice(0, BELEGE_ZUERST)).map((b) => {
      const original = el('button', { type: 'button', class: 'beleg', text: t('web.stuetzt.original') });
      original.addEventListener('click', () => zeigeOriginal(b));
      return el('li', { class: 'beleg-zeile', 'data-nachricht': b.nachricht }, kanalZeichenKlein(b.kanal),
        el('div', { class: 'beleg-text' }, el('b', { text: wer(b) }), ' ', el('time', { datetime: b.zeit, text: nachrichtZeit(b.zeit) }),
          ...(b.satz ? [el('span', { class: 'beleg-satz', text: '✦ ' + b.satz })] : [])), original);
    });
    const mehr = !alle && verweise.length > BELEGE_ZUERST
      ? [el('button', { type: 'button', class: 'knopf', text: fmt(t('web.stuetzt.aelter'), { n: verweise.length - BELEGE_ZUERST }) })] : [];
    mehr[0]?.addEventListener('click', () => { alle = true; liste(); });
    inhalt.replaceChildren(
      kopf(t('web.stuetzt.titel'), el('p', { class: ['leise', 'belege-unter'], text: fmt(t(eins ? von + '_eins' : von), { n: verweise.length, wann: nachrichtZeit(a.am) }) })),
      el('ul', { class: 'beleg-liste' }, ...zeilen), ...mehr);
  }
  function zeigeOriginal(b) {
    const zurueck = el('button', { type: 'button', class: 'beleg-zurueck', text: t('web.stuetzt.zurueck') });
    zurueck.addEventListener('click', liste);
    const oeffnen = el('a', { class: ['knopf', 'haupt'], href: belegAdresse(b.nachricht, b.unterhaltung), text: t('web.stuetzt.oeffnen') });
    oeffnen.addEventListener('click', () => d.close());
    inhalt.replaceChildren(
      kopf(t('web.stuetzt.original'), null, zurueck),
      el('p', { class: 'beleg-quelle' }, kanalZeichenKlein(b.kanal), ' ', el('b', { text: wer(b) }), ' · ', t('web.kanal.' + b.kanal), ' · ', nachrichtZeit(b.zeit)),
      ...(b.betreff ? [el('p', { class: 'beleg-betreff', text: b.betreff })] : []),
      ...(b.satz ? [el('p', { class: 'beleg-fasst', text: t('web.stuetzt.fasst') + ' ' + b.satz })] : []),
      el('p', { class: 'original-text', text: b.text }),
      ...(b.zuordnung_grund ? [el('p', { class: 'beleg-warum' }, el('span', { 'aria-hidden': 'true', text: '✦ ' }), fmt(t('web.stuetzt.zuordnung'), { grund: b.zuordnung_grund }))] : []),
      oeffnen);
    zurueck.focus();
  }
  d.addEventListener('close', () => { d.remove(); fokusZurueck(ausloeser); });
  d.addEventListener('click', (e) => { if (e.target === schliessen || schliessen.contains(e.target)) d.close(); });
  document.body.append(d);
  liste();
  d.showModal();
  schliessen.focus();
}

// Die leise Zeile unter dem Stand (#571): „✦ Claude · Zeit“, „N Belege“ und ⋯ mit Ändern, „Stimmt nicht · zurück zu Fassung N“ und
// „Frühere Fassungen (N)“. Die Fassungen erscheinen erst auf Wunsch unter der Karte.
function standFuss(a, eingriffe) {
  const punkt = (text, tun) => {
    const knopf = el('button', { type: 'button', text });
    knopf.addEventListener('click', () => tun(knopf));
    return knopf;
  };
  const eintraege = [punkt(t('web.akte.aendern'), () => eingriffe.aendern())];
  if (eingriffe.zuruecknehmen) {
    eintraege.push(punkt(fmt(t('web.akte.stimmt_nicht_zurueck'), { n: Math.max(...a.fassungen.map((f) => f.fassung)) }), eingriffe.zuruecknehmen));
  }
  if (a.fassungen.length) {
    eintraege.push(punkt(fmt(t('web.akte.fruehere'), { n: a.fassungen.length }), () => { eingriffe.fassungen.hidden = !eingriffe.fassungen.hidden; }));
    eingriffe.fassungen.hidden = true;
  }
  const belege = a.belege.length;
  const belegKnopf = el('button', { type: 'button', class: 'stand-belege', text: belege === 1 ? t('web.vorgaenge.belege_eins') : fmt(t('web.vorgaenge.belege_viele'), { n: belege }) });
  belegKnopf.addEventListener('click', () => belegeBlatt(a, belegKnopf));
  return el('p', { class: 'stand-fuss' },
    el('span', { class: 'leise', text: `✦ ${a.wer === 'ich' ? t('web.akte.du') : 'Claude'} · ${nachrichtZeit(a.am)}` }),
    belegKnopf,
    mehrMenue(t('web.vorgaenge.stand_mehr'), eintraege));
}

function vorgangDetail(v, menue, trennen, neuLaden = () => {}) {
  const beteiligte = v.beteiligte.map(personName);
  const stand = el('section', { class: ['karte', 'stand'], 'data-abschnitt': 'stand' });
  let eingriffe = {};
  if (v.akte) {
    const inhalt = el('div', { class: 'akte-inhalt' });
    eingriffe = akteEingriffe('/api/vorgaenge/' + v.id, v.akte, inhalt, new Map(v.akte.beleg_verweise.map((x) => [x.nachricht, x])), neuLaden,
      (x) => akteZeilen(x.text, []), true, true);
    stand.append(el('h2', { text: t('web.vorgaenge.stand_heute') }), inhalt, standFuss(v.akte, eingriffe));
  } else stand.append(el('p', { class: 'leise', text: t('web.vorgaenge.keine_akte') }));
  return [el('div', { class: 'vorgang-kopf' }, el('h1', { tabindex: '-1', text: v.name }), menue),
    vorgangZustandKopf(v, neuLaden), ...vorgangNaechsterSchritt(v, neuLaden),
    ...(beteiligte.length ? [el('p', { class: 'klein', text: fmt(t('web.vorgaenge.beteiligte'), { namen: beteiligte.join(', ') }) })] : []),
    ...(v.fuer_claude ? [] : [el('p', { class: 'klein', text: t('web.vorgaenge.nicht_fuer_claude') })]),
    stand, ...(eingriffe.vorschlag ? [eingriffe.vorschlag] : []), ...(eingriffe.fassungen ? [eingriffe.fassungen] : []),
    ...vorgangClaude(v, neuLaden), ...vorgangPunkte(v, neuLaden), ...vorgangAbschnitte(v),
    vorgangZeitleiste(v, trennen)];
}

function vorgangGruppe(g, wahl, tun, offen) {
  const kopf = fmt(t('web.vorgaenge.gruppe'), { name: g.name, n: g.zeilen.length });
  const zeilen = el('ul', { class: 'vorgang-liste' }, ...g.zeilen.map((v) => vorgangZeile(v, wahl, tun)));
  if (!g.zu) return el('section', { class: 'vorgang-gruppe', 'data-gruppe': g.art }, el('h2', { text: kopf }), zeilen);
  const d = el('details', { class: 'vorgang-gruppe', 'data-gruppe': g.art }, el('summary', { text: kopf }), zeilen);
  d.open = offen.has(g.art);
  return d;
}

function seiteVorgaenge(nummer) {
  const fehler = ort();
  const liste = el('div', { class: 'vorgang-gruppen' });
  const leer = leerstelle(t('web.vorgaenge.leer'));
  leer.hidden = true;
  const detail = el('section', { class: 'detail', 'aria-live': 'polite' });
  const vorschlaege = el('div', { class: 'vorschlaege' });
  let alle = [];
  const zurueck = el('a', { class: 'zurueck', href: '#/vorgaenge', text: '‹ ' + t('web.nav.vorgaenge') });
  // Direkt geöffnet (z. B. aus der Marke in der Inbox, #535): „Zurück“ führt dorthin, woher man kam; aus der Liste heraus zur Liste.
  const [herkunftZiel, herkunftText] = nummer ? rueckweg('#/vorgaenge') : ['#/vorgaenge', t('web.nav.vorgaenge')];
  const wurzel = el('main', { class: ['geteilt', 'vorgaenge-seite'] },
    el('div', { class: 'eingang-seite' }, el('h1', { tabindex: '-1', text: t('web.nav.vorgaenge') }), el('p', { class: 'leise', text: t('web.vorgaenge.untertitel') }), fehler, vorschlaege, liste, leer),
    detail, el('div', { class: 'handgriff-hinweis', role: 'status' }));
  let gewaehlt = '';
  let angezeigt = '';
  const breit = () => matchMedia('(min-width: 1100px)').matches;
  async function wahl(id) {
    gewaehlt = String(id);
    for (const li of liste.querySelectorAll('li[data-vorgang]')) {
      if (li.dataset.vorgang === gewaehlt) li.firstChild.setAttribute('aria-current', 'true');
      else li.firstChild.removeAttribute('aria-current');
    }
    wurzel.dataset.detail = '1';
    const direkt = String(id) === String(nummer);
    zurueck.href = direkt ? herkunftZiel : '#/vorgaenge';
    zurueck.textContent = '‹ ' + (direkt ? herkunftText : t('web.nav.vorgaenge'));
    try {
      const { vorgang } = await holen('/api/vorgaenge/' + id);
      if (gewaehlt !== String(id)) return;  // inzwischen ein anderer gewählt
      detail.replaceChildren(zurueck, ...vorgangDetail(vorgang, vorgangMenue(vorgang, alle.filter((v) => v.id !== vorgang.id), geaendert),
        { fehler: fehler.fehler, neu: () => geaendert(vorgang.id) }, () => geaendert(vorgang.id)));
      if (angezeigt !== String(id)) detail.scrollTop = 0;  // eine neue Wahl beginnt oben, ein Neuladen desselben Vorgangs behält die Stelle (#457)
      angezeigt = String(id);
      document.title = vorgang.name;
      fehler.leeren();
      // Geöffnet: ab jetzt zählt „neu“ von hier an; nur in der Inbox gemerkt, an den Quellen wird nichts markiert.
      if (!ohneNetz) senden(`/api/vorgaenge/${id}/geoeffnet`, {}).then(() => {
        liste.querySelector(`li[data-vorgang="${id}"] .marke-neu`)?.remove();
        vorgaengeNeuZeigen();
      }, () => {});
    } catch {
      delete wurzel.dataset.detail;
      fehler.fehler(t('web.vorgaenge.fehler'));
    }
  }
  // „Ja, erledigt“ / „Noch offen“ in der Liste (#420): senden, dann neu laden.
  async function tun(knopf, ablauf) {
    const geschwister = [...knopf.parentElement.querySelectorAll('button')];
    for (const b of geschwister) b.disabled = true;
    try {
      await ablauf();
      await geaendert();
      vorgaengeNeuZeigen();
    } catch (e) {
      fehler.fehler(e.meldung || t('web.fehler'));
      for (const b of geschwister) b.disabled = false;
    }
  }
  // Nach dem Pflegen: neu laden; war ein Vorgang offen, steht dort der, in den gelegt oder der umbenannt wurde.
  function geaendert(id) {
    if (!wurzel.isConnected) return;  // inzwischen auf einer anderen Seite
    // erst nach der Antwort gefragt: wer dazwischen einen anderen Vorgang öffnet, bleibt dort
    return laden(() => {
      if (wurzel.dataset.detail !== '1') return '';
      if (id) history.replaceState(null, '', '#/vorgaenge/' + id);
      return String(id ?? gewaehlt);
    });
  }
  async function laden(ziel) {
    try {
      const { vorgaenge, vorschlaege: offene = [] } = await holen('/api/vorgaenge');
      fehler.leeren();
      alle = vorgaenge;
      vorschlaege.replaceChildren(...offene.map((p) => vorschlagKarte(p, vorgaenge, geaendert, fehler)));
      const gruppen = vorgangGruppen(vorgaenge);
      // zugeklappte Gruppen bleiben, wie der Betreiber sie gelassen hat; die mit dem gewählten Vorgang klappt auf
      const offen = new Set([...liste.querySelectorAll('details[open]')].map((d) => d.dataset.gruppe));
      const zielId = ziel ? ziel() : null;
      const bleibt = String((zielId ?? (nummer || gewaehlt)) || gewaehlt);
      for (const g of gruppen) if (g.zeilen.some((v) => String(v.id) === bleibt)) offen.add(g.art);
      liste.replaceChildren(...gruppen.map((g) => vorgangGruppe(g, wahl, tun, offen)));
      leer.hidden = vorgaenge.length > 0;
      const erster = ziel ? zielId : (nummer || (breit() && gruppen.length ? String(gruppen[0].zeilen[0].id) : ''));
      if (erster) await wahl(erster);
    } catch {
      delete wurzel.dataset.detail;  // am Handy steht die Meldung bei der Liste
      fehler.fehler(t('web.fehler'));
    }
  }
  laden();
  frischAn(wurzel, () => geaendert());
  return wurzel;
}

// Symbole der Leiste (Gestaltung A): Strichzeichnungen im Raster 24, in der Schriftfarbe, ohne eigene Farbe.
const SYMBOLE = {
  eingang: [['path', { d: 'M3.5 13.5 6 5h12l2.5 8.5V19H3.5z' }], ['path', { d: 'M3.5 13.5h5l1.2 2.3h4.6l1.2-2.3h5' }]],
  vorgaenge: [['path', { d: 'M12 3.5 20.5 12 12 20.5 3.5 12z' }], ['path', { d: 'M12 8.5 15.5 12 12 15.5 8.5 12z' }]],
  termine: [['rect', { x: 3.5, y: 5, width: 17, height: 15, rx: 3 }], ['path', { d: 'M3.5 10h17M8 3v4M16 3v4' }]],
  personen: [['circle', { cx: 12, cy: 8.5, r: 3.8 }], ['path', { d: 'M4.5 20c.8-4 3.8-6 7.5-6s6.7 2 7.5 6' }]],
  suche: [['circle', { cx: 10.5, cy: 10.5, r: 6.5 }], ['path', { d: 'm15.5 15.5 5 5' }]],
  einstellungen: [['path', { d: 'M4 7h9M17 7h3M4 17h3M11 17h9' }], ['circle', { cx: 15, cy: 7, r: 2.3 }], ['circle', { cx: 9, cy: 17, r: 2.3 }]],
  // Zeilen in Setup (#521)
  quellen: [['path', { d: 'M12 4v10M8 10.5l4 4 4-4' }], ['path', { d: 'M4 15v4.5h16V15' }]],
  gruppen: [['circle', { cx: 9, cy: 9, r: 3.2 }], ['path', { d: 'M3 19c.6-3.3 3-5 6-5s5.4 1.7 6 5M15.5 6.2a3 3 0 0 1 0 5.8M17.5 14.4c2 .6 3.2 2.2 3.6 4.6' }]],
  antworten: [['path', { d: 'M10 6 4 11.5l6 5.5M4.5 11.5H14c4 0 6 2.5 6 6.5' }]],
  gelernt: [['path', { d: 'M4 6.5 12 3l8 3.5L12 10z' }], ['path', { d: 'M7 8.5V14c0 1.5 2.2 3 5 3s5-1.5 5-3V8.5M20 6.5V13' }]],
  mitteilungen: [['path', { d: 'M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 1.5h-15zM10 20.5h4' }]],
  zugaenge: [['path', { d: 'M12 3.5v17M3.5 12h17M6 6l12 12M18 6 6 18' }]],
  geraete: [['rect', { x: 7, y: 3, width: 10, height: 18, rx: 2.5 }], ['path', { d: 'M11 18h2' }]],
  installieren: [['rect', { x: 7, y: 3, width: 10, height: 18, rx: 2.5 }], ['path', { d: 'M12 8v6M9.5 11.5 12 14l2.5-2.5' }]],
  neu: [['path', { d: 'M12 3.5 14 9.5l6 .2-4.8 3.7 1.7 6L12 16l-4.9 3.4 1.7-6L4 9.7l6-.2z' }]],
  abmelden: [['path', { d: 'M14 4H5v16h9M10 12h10M16.5 8.5 20 12l-3.5 3.5' }]],
};

function symbol(ziel) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  for (const [k, v] of Object.entries({ viewBox: '0 0 24 24', width: 24, height: 24, fill: 'none', stroke: 'currentColor', 'stroke-width': 1.8, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true', focusable: 'false' })) svg.setAttribute(k, v);
  for (const [name, eigenschaften] of SYMBOLE[ziel]) {
    const teil = document.createElementNS(ns, name);
    for (const [k, v] of Object.entries(eigenschaften)) teil.setAttribute(k, v);
    svg.append(teil);
  }
  return svg;
}

// Selbstprüfung am Handy: Passt jeder Name in seinen Eintrag? Sonst zeigt die Leiste nur Symbole; die Namen bleiben als Beschriftung.
function leistePruefen() {
  const nav = document.querySelector('nav');
  if (!nav) return;
  nav.classList.remove('nur');
  if (!matchMedia('(max-width: 767.98px)').matches) return;
  const zuEng = [...nav.querySelectorAll('a:not([href="#/einstellungen"])')].some((a) => {
    const name = a.querySelector('span');
    return a.clientWidth < 44 || name.scrollWidth > name.clientWidth;
  });
  if (zuEng) nav.classList.add('nur');
}

// Gestörte Quellen: die Konten im Zustand „gestört“ oder „angehalten“ (ohne die Seite Heute, #421).
async function gestoerteQuellen() {
  return (await holen('/api/konten')).konten.filter(istGestoert);
}

// Die Zahl gestörter Quellen sitzt an Setup; sie kommt erst nach dem Zeichnen der Seite dazu.
async function stoerungZeigen(nav) {
  try {
    const n = (await gestoerteQuellen()).length;
    const links = [nav.querySelector('a[href="#/einstellungen"]'), document.querySelector('a.kopf-setup')].filter(Boolean);
    if (!n || !links.length || !links[0].isConnected) return;
    // Der gesprochene Name nennt die Störung; die Zahl selbst ist nur zum Sehen. Am Handy zeigt sie das Symbol oben rechts, am Rechner die Seitenleiste.
    for (const link of links) {
      link.append(el('b', { class: 'zahl', 'aria-hidden': 'true', text: String(n) }),
        el('span', { class: 'nur-sr', text: fmt(t(n === 1 ? 'web.nav.stoerung_eine' : 'web.nav.stoerung_mehr'), { n }) }));
    }
  } catch {
    // Ohne Zahl bleibt Setup, wie es ist.
  }
}

function rahmen(aktiv, rest, unterpunkt) {
  const nav = el('nav');
  // Sofort zeigen statt auf das spätere hashchange zu warten.
  const leistenLink = (ziel, klasse) => {
    const a = el('a', { href: '#/' + ziel, ...(klasse ? { class: klasse } : {}) }, symbol(ziel),
      el('span', { text: t('web.nav.' + ziel), ...(klasse ? { class: 'nur-sr' } : {}) }));
    if (ziel === aktiv || (aktiv === 'ueberblick' && ziel === 'eingang')) a.setAttribute('aria-current', 'page');
    a.addEventListener('click', (ereignis) => {
      ereignis.preventDefault();
      history.pushState(null, '', '#/' + ziel);
      zeigen();
    });
    return a;
  };
  for (const ziel of NAV) nav.append(leistenLink(ziel));
  // Am Handy sitzt Setup als Symbol oben rechts (#351); die Leiste unten hat Platz für sechs Namen. Am Rechner bleibt Setup in der Seitenleiste.
  const kopfSetup = el('header', {}, leistenLink('einstellungen', 'kopf-setup'));  // eigene Kopfzone, damit der Knopf in einer Landmarke liegt
  requestAnimationFrame(() => {
    leistePruefen();
    stoerungZeigen(nav);
    vorgaengeNeuZeigen(nav);
    inboxNeuZeigen(nav);
  });
  const inhalt = aktiv === 'ueberblick' ? seiteUeberblick() : aktiv === 'eingang' ? seiteGeteilt(rest === 'wartet' ? rest : '')
    : aktiv === 'termine' ? (/^\d+$/.test(rest ?? '') ? seiteTermin(rest) : seiteTermine())
      : aktiv === 'vorgaenge' ? seiteVorgaenge(/^\d+$/.test(rest ?? '') ? rest : '')
      : aktiv === 'personen' ? (rest === 'firmen' ? (/^\d+$/.test(unterpunkt ?? '') ? seiteFirma(unterpunkt) : seiteFirmen())
        : /^\d+$/.test(rest ?? '') ? seitePerson(rest) : seitePersonen(rest))
        : aktiv === 'suche' ? (rest === 'linkedin' && unterpunkt ? seiteLinkedinKontakt(adressteil(unterpunkt)) : seiteSuche())
          : aktiv === 'einstellungen' ? seiteEinstellungen(rest, unterpunkt)
          : el('main', {}, el('h1', { text: t('web.nav.' + aktiv) }));
  return [inhalt, nav, kopfSetup];
}

// Weg-Stapel für „‹ Zurück“ (#99); nach dem Neuladen ist er leer. Eine Adresse, die schon im Stapel steht, schneidet
// bis dorthin zurück (`rueckkehr`); ein Reiter (Adresse ohne Unterpunkt) beginnt einen neuen Stapel.
let weg = [];
let rueckkehr = false;

function wegMerken(adresse) {
  const stelle = weg.indexOf(adresse);
  rueckkehr = stelle >= 0;
  if (rueckkehr) weg = weg.slice(0, stelle + 1);
  else if (/^#\/[^/]*$/.test(adresse)) weg = [adresse];
  else weg.push(adresse);
}

function zeigen() {
  ansichtNamen = new Map();
  const [erstes, rest, unterpunkt, nr] = location.hash.replace(/^#\//, '').split('/');
  let ziel = erstes;
  if (erstes === 'heute') {  // die alte Adresse #/heute führt in die Inbox (#421)
    ziel = 'eingang';
    history.replaceState(null, '', '#/eingang');
  }
  const nummer = erstes === 'unterhaltung' && /^\d+$/.test(rest ?? '') ? rest : '';
  const anNachricht = nummer && unterpunkt === 'nachricht' && /^\d+$/.test(nr ?? '') ? nr : '';
  if (nummer) ziel = 'eingang';
  const erlaubt = angemeldet ? [...NAV, 'ueberblick'] : OFFEN;
  if (!erlaubt.includes(ziel)) {
    ziel = erlaubt[0];
    // Ohne Adresse bleibt sie leer: Ein Umschreiben überschriebe einen gerade laufenden Wechsel der Adresse.
    if (location.hash) history.replaceState(null, '', '#/' + ziel);
  }
  wegMerken(location.hash);
  const app = document.getElementById('app');
  document.body.classList.toggle('rahmen', angemeldet);
  const setup = app.querySelector('main.setup');
  if (angemeldet && ziel === 'einstellungen' && setup) return setup.oeffnen(rest, unterpunkt);
  const vorhanden = app.querySelector('.geteilt:not(.setup)');
  if (angemeldet && ziel === 'eingang' && vorhanden && (nummer || vorhanden.dataset.vorfilter === (rest === 'wartet' ? rest : ''))) {
    detailZeigen(vorhanden, nummer, anNachricht);
    return;
  }
  if (angemeldet) app.replaceChildren(...rahmen(ziel, rest, unterpunkt));
  else app.replaceChildren(ziel === 'erstes-geraet' ? seiteErstesGeraet() : seiteAnmelden());
  if (nummer) detailZeigen(app.querySelector('.geteilt'), nummer, anNachricht);
  else if (ziel !== 'einstellungen') document.title = app.querySelector('h1').textContent;  // Setup setzt ihn selbst
}

async function starten() {
  // Ohne Netz bleibt die Seite nicht leer: Sie zeigt „Anmelden“ und, wenn die Texte da sind, den kurzen Fehlertext.
  let gestoert = false;
  // Beide Abrufe zugleich, je mit Frist: Hängt das Netz, wartet der Start höchstens FRIST_START.
  // Die Anmeldung wartet nur FRIST_START, läuft aber bis FRIST_ANFRAGE weiter: Antwortet sie später, zählt sie doch (#435).
  const texteAbruf = messen('/api/texte', { signal: AbortSignal.timeout(FRIST_START) });
  const geraeteAbruf = messen('/api/anmeldung/geraete', { signal: AbortSignal.timeout(FRIST_ANFRAGE) });
  geraeteAbruf.catch(() => {});  // ausgewertet wird er unten
  const geraeteRechtzeitig = rechtzeitig(geraeteAbruf, FRIST_START);  // die Frist zählt ab der Anfrage
  try {
    const antwort = await texteAbruf;
    if (!antwort.ok) throw new Error(String(antwort.status));
    T = await antwort.json();
    setzeTexte(t);
    document.documentElement.lang = antwort.headers.get('Content-Language') || document.documentElement.lang;
  } catch {
    gestoert = true;
  }
  await vorrat.zuschneiden().catch(() => {});
  let spaet = false;
  try {
    spaet = !(await geraeteRechtzeitig);
    if (spaet) throw new Error('frist');
    const antwort = await geraeteAbruf;
    if (antwort.status >= 500) throw new Error(String(antwort.status));  // wie ein Netzfehler: der Vorrat zählt
    angemeldet = antwort.ok;
    if (await abgemeldet(antwort)) await Promise.all([vorrat.loeschen(), vorrat.vormerkLeeren()]).catch(() => {});
  } catch {
    gestoert = true;
    // Ohne Netz gilt die App als angemeldet, wenn ein Vorrat da ist; sonst zeigt sie die Anmeldung mit dem Fehlertext.
    angemeldet = Boolean(await vorrat.meta());
    if (angemeldet) netzWeg();
  }
  // Die späte Antwort der Anmeldung (#435): angemeldet holt sie die App wieder ans Netz, abgemeldet meldet sie hier ab.
  if (spaet && angemeldet) {
    geraeteAbruf.then(async (antwort) => {
      if (await abgemeldet(antwort)) abmeldenAufDiesemGeraet();
      else if (antwort.ok && ohneNetz) netzDa();
    }, () => {});
  }
  addEventListener('hashchange', zeigen);
  // Tipp auf eine Mitteilung (#479): der Worker nennt die Stelle, wenn er das Fenster nicht selbst dorthin führen kann.
  navigator.serviceWorker?.addEventListener('message', (e) => {
    if (e.data?.art === 'gehe' && /^#(\/[a-z]+){1,2}(\/\d+)?$/.test(e.data.ziel ?? '')) location.hash = e.data.ziel;
  });
  addEventListener('resize', leistePruefen);
  addEventListener('online', pruefen);  // nur ein Anlass zu fragen, kein Beleg für den Dienst (#435)
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') pruefen(); });
  new MutationObserver(() => { if (ohneNetz) sperrenAlle(); }).observe(document.getElementById('app'), { childList: true, subtree: true });
  zeigen();
  const fehler = document.querySelector('.ortzeile');
  if (gestoert && !ohneNetz && fehler) fehler.fehler(t('web.fehler'));
  versionStarten(t, { eingabe: eingabeOffen });
  installStarten(t, { eingabe: eingabeOffen, angemeldet: () => angemeldet && !ohneNetz });
  if (angemeldet && !ohneNetz) nachreichen().then((alles) => alles && abgleichen());  // Reste einer früheren Sitzung zuerst, dann der Abgleich (#503)
  frischStarten();
  window.__startFertig = true;  // Ende des Starts: Der Fänger (startfehler.js, #445) meldet danach nichts mehr
}

fahrtStarten({ version: document.querySelector('meta[name="huellenversion"]')?.getAttribute('content') || '' });  // Fahrtenschreiber (#444)
hoeheStarten();  // Fensterhöhe und Tastatur (#442)
starten();
