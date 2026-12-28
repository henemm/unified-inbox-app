// Gemeinsame Bausteine für alle Hinweise der Web-App (#86), nach Reichweite:
// Leiste oben (ganze App, nur „Ohne Netz“), Karte „Neue Version“ unten (#440, BED-01), Karte auf der Seite, Zeile am Ort, Rückfrage, Leerstelle, gesperrter Knopf, Mitteilungstexte.
// Sichtbare Texte kommen aus dem Katalog (setzeTexte), nie aus dem Code. Alles wird mit textContent gesetzt.

let t = () => '';
export function setzeTexte(funktion) { t = funktion; }

function el(name, eigenschaften = {}, ...kinder) {
  const e = document.createElement(name);
  for (const [k, v] of Object.entries(eigenschaften)) {
    if (k === 'text') e.textContent = v;
    else e.setAttribute(k, Array.isArray(v) ? v.join(' ') : v);
  }
  e.append(...kinder);
  return e;
}

const ZEICHEN = {
  achtung: [['path', { d: 'M12 3 2.5 20h19z' }], ['path', { d: 'M12 10v4.5M12 17.4v.2' }]],
  hinweis: [['circle', { cx: 12, cy: 12, r: 9 }], ['path', { d: 'M12 11v5M12 7.9v.2' }]],
  erledigt: [['circle', { cx: 12, cy: 12, r: 9 }], ['path', { d: 'm8 12.5 2.8 2.8L16 9.5' }]],
  schloss: [['rect', { x: 5, y: 11, width: 14, height: 9, rx: 2 }], ['path', { d: 'M8 11V8a4 4 0 0 1 8 0v3' }]],
  ohne_netz: [['path', { d: 'M3 3l18 18' }], ['path', { d: 'M5 12.5a10 10 0 0 1 4-2.4M15 10.1a10 10 0 0 1 4 2.4M8.5 16a5 5 0 0 1 7 0M12 19.5v.1' }]],
  neu: [['path', { d: 'M20 12a8 8 0 1 1-2.5-5.8' }], ['path', { d: 'M20 4v5h-5' }]],
};

export function zeichen(art) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  for (const [k, v] of Object.entries({ viewBox: '0 0 24 24', width: 20, height: 20, fill: 'none', stroke: 'currentColor', 'stroke-width': 1.8, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true', focusable: 'false', class: 'zeichen' })) svg.setAttribute(k, v);
  for (const [name, eigenschaften] of ZEICHEN[art]) {
    const teil = document.createElementNS(ns, name);
    for (const [k, v] of Object.entries(eigenschaften)) teil.setAttribute(k, v);
    svg.append(teil);
  }
  return svg;
}

const knopf = (text, aktion, klasse = 'knopf') => {
  const b = el('button', { type: 'button', class: klasse, text });
  b.addEventListener('click', aktion);
  return b;
};

const vorsatz = (schluessel) => el('span', { class: 'nur-sr', text: t(schluessel) ? t(schluessel) + ': ' : '' });

// ---- 1 Leiste oben: deckend, nicht schließbar, ohne Knopf; hält an, solange der Zustand gilt (BED-03) ------------------

const LEISTEN = ['netz'];
const leisten = {};

function leisteZeigen() {
  const wurzel = document.getElementById('leiste');
  if (!wurzel) return;
  const art = LEISTEN.find((a) => leisten[a]);
  wurzel.replaceChildren();
  wurzel.removeAttribute('role');
  wurzel.className = '';
  wurzel.hidden = !art;
  if (!art) return;
  const { text, zeile, aktion } = leisten[art];
  wurzel.className = 'leiste-' + art;
  wurzel.setAttribute('role', 'status');
  wurzel.append(zeichen('ohne_netz'), el('span', { class: 'leiste-text', text }, ...(zeile ? [el('small', { class: 'leiste-zeile', text: zeile })] : [])));
  if (aktion) wurzel.append(knopf(aktion.text, aktion.tun, 'knopf haupt'));
}

export function leisteSetzen(art, daten) { leisten[art] = daten; leisteZeigen(); }
export function leisteLeeren(art) { delete leisten[art]; leisteZeigen(); }

// ---- 1b Karte „Neue Version“ unten über der Navigation (#440, BED-01): Titel, ein Satz, „Später“ links, „Aktualisieren“ rechts --
// Vorbild Paula `hinweisZeichnen`. Gezeichnet wird nur bei geänderten Angaben, damit eine laufende Bedienung nie neu aufgebaut wird.

let versionskarteStand = '';
let karteAufgeklappt = false; // „Was ist neu“ in der Karte aufgeklappt (#441)
let karteLetzte = null;

// Notizen in der Karte (#441): ein Satz, „Was ist neu“ klappt die Einzelheiten auf. `n`: { kopf, mehr, weniger, eintraege, weitere }.
function notizenTeil(n) {
  if (!n) return [];
  const satz = el('p', { class: 'versionskarte-satz' }, n.kopf);
  if (n.eintraege) {
    const knopfMehr = knopf(karteAufgeklappt ? n.weniger : n.mehr, () => { karteAufgeklappt = !karteAufgeklappt; versionskarteSetzen(karteLetzte); document.querySelector('.versionskarte-satz button')?.focus(); }, 'link');
    knopfMehr.setAttribute('aria-expanded', String(karteAufgeklappt));
    satz.append(' ', knopfMehr);
  }
  if (!karteAufgeklappt || !n.eintraege) return [satz];
  const zeilen = n.eintraege.map((e) => el('li', {}, ...(e.satz ? [el('span', { text: e.satz })] : []),
    ...(e.punkte.length ? [el('ul', {}, ...e.punkte.map((p) => el('li', { text: p })))] : [])));
  if (n.weitere) zeilen.push(el('li', { class: 'leise', text: n.weitere }));
  return [satz, el('ul', { class: 'versionskarte-liste' }, ...zeilen)];
}

export function versionskarteSetzen(angaben) {
  const { text, zeile, aktion, spaeter, notizen } = angaben;
  const wurzel = document.getElementById('versionskarte');
  if (!wurzel) return;
  const stand = [text, zeile, aktion.text, spaeter.text, notizen ? JSON.stringify(notizen) : '', karteAufgeklappt].join('|');
  if (stand === versionskarteStand && !wurzel.hidden) return;
  versionskarteStand = stand;
  karteLetzte = angaben;
  wurzel.replaceChildren(zeichen('neu'), el('div', { class: 'versionskarte-inhalt' },
    el('b', { text }), ...(zeile ? [el('small', { text: zeile })] : []), ...notizenTeil(notizen),
    el('div', { class: 'knoepfe' }, knopf(spaeter.text, spaeter.tun, 'knopf'), knopf(aktion.text, aktion.tun, 'knopf haupt'))));
  wurzel.hidden = false;
}

export function versionskarteLeeren() {
  const wurzel = document.getElementById('versionskarte');
  versionskarteStand = '';
  karteAufgeklappt = false;
  if (!wurzel) return;
  wurzel.replaceChildren();
  wurzel.hidden = true;
}

// ---- 2 Karte auf der Seite: höchstens zwei, Achtung vor Hinweis, Gleiches gebündelt --------------------------------

export function karten() {
  const wurzel = el('div', { class: 'hinweiskarten' });
  const alle = new Map();
  const zeichnen = () => {
    wurzel.replaceChildren();
    const sortiert = [...alle.values()].sort((a, b) => (a.art === b.art ? 0 : a.art === 'achtung' ? -1 : 1)).slice(0, 2);
    for (const k of sortiert) {
      const karte = el('div', { class: 'hinweiskarte ' + k.art, role: k.art === 'achtung' ? 'alert' : 'status' });
      const inhalt = el('div', { class: 'hinweiskarte-inhalt' });
      if (k.titel) inhalt.append(el('b', { class: 'hinweiskarte-titel' }, vorsatz('web.hinweis.' + k.art), k.titel));
      else inhalt.append(vorsatz('web.hinweis.' + k.art));
      if (k.text) inhalt.append(el('p', { text: k.text }));
      for (const z of k.zeilen ?? []) inhalt.append(el('p', { class: 'hinweiskarte-zeile', text: z }));
      if (k.aktion) inhalt.append(knopf(k.aktion.text, k.aktion.tun, 'knopf'));
      karte.append(zeichen(k.art), inhalt);
      wurzel.append(karte);
    }
  };
  return {
    wurzel,
    setzen(schluessel, daten) { alle.set(schluessel, daten); zeichnen(); },
    entfernen(schluessel) { alle.delete(schluessel); zeichnen(); },
  };
}

// ---- 3 Zeile am Ort: eine je Stelle, eine neue ersetzt die alte ---------------------------------------------------

export function ort() {
  const zeile = el('p', { class: 'ortzeile', role: 'status' });
  const setzen = (art, text, rolle, klasse, aktion) => {
    zeile.replaceChildren(zeichen(art), el('span', {}, vorsatz('web.hinweis.' + art), text));
    if (aktion) zeile.append(' ', knopf(aktion.text, aktion.tun, 'link'));
    zeile.className = 'ortzeile ' + klasse;
    zeile.setAttribute('role', rolle);
  };
  zeile.fehler = (text) => setzen('achtung', text, 'alert', 'fehler');
  zeile.erledigt = (text, aktion) => setzen('erledigt', text, 'status', 'erledigt', aktion);
  zeile.hinweis = (text) => setzen('hinweis', text, 'status', 'hinweis');
  zeile.leeren = () => { zeile.replaceChildren(); zeile.className = 'ortzeile'; zeile.setAttribute('role', 'status'); };
  return zeile;
}

// ---- 4 Rückfrage: erst der Text, dann „ja“ oder „Abbrechen“; Rot nur, wenn es endgültig ist ------------------------

export function rueckfrage({ id, knopf: knopfText, frage, ja: jaText, nein: neinText, endgueltig = false, tun, ausloeser: eigener }) {
  const ausloeser = eigener ?? el('button', { type: 'button', class: 'knopf', text: knopfText });
  const dialog = el('div', { class: 'karte rueckfrage', role: 'alertdialog', 'aria-labelledby': id, hidden: true });
  const ja = el('button', { type: 'button', class: 'knopf haupt' + (endgueltig ? ' rot' : ''), text: jaText });
  const nein = el('button', { type: 'button', class: 'knopf', text: neinText });
  const zu = () => { dialog.hidden = true; ausloeser.hidden = false; ausloeser.focus(); };
  dialog.append(el('p', { id, text: frage }), el('div', { class: 'knoepfe' }, ja, nein));
  ausloeser.addEventListener('click', () => { dialog.hidden = false; ausloeser.hidden = true; nein.focus(); });
  nein.addEventListener('click', zu);
  dialog.addEventListener('keydown', (e) => { if (e.key === 'Escape') { e.preventDefault(); zu(); } });
  ja.addEventListener('click', async () => {
    try { await tun(ja); } catch { return; }  // bei Fehler bleibt die Rückfrage offen, der Aufrufer meldet ihn
    if (dialog.isConnected && !dialog.hidden) zu();
  });
  return el('div', {}, ausloeser, dialog);
}

// ---- 5 Leerstelle ------------------------------------------------------------------------------------------------

export function leerstelle(text, { tipp, weg } = {}) {
  const wurzel = el('div', { class: 'leer' }, el('p', { text }));
  if (tipp) wurzel.append(el('p', { class: 'leise', text: tipp }));
  if (weg) wurzel.append(knopf(weg.text, weg.tun, 'link'));
  return wurzel;
}

// ---- Gesperrter Knopf („Nur mit Netz“): bleibt fokussierbar, Klick wirkt nicht --------------------------------------

let sperrZaehler = 0;

const sperre = (e) => {
  if (e.currentTarget.getAttribute('aria-disabled') === 'true') { e.preventDefault(); e.stopImmediatePropagation(); }
};

export function sperren(schaltflaeche) {
  if (schaltflaeche.dataset.gesperrt) return;
  const id = 'gesperrt-' + (++sperrZaehler);
  schaltflaeche.dataset.gesperrt = id;
  schaltflaeche.setAttribute('aria-disabled', 'true');
  schaltflaeche.setAttribute('aria-describedby', id);
  schaltflaeche.classList.add('gesperrt');
  schaltflaeche.prepend(zeichen('schloss'));
  schaltflaeche.after(el('small', { id, class: 'gesperrt-text', text: t('web.hinweis.nur_mit_netz') }));
  // Als erster Hörer in der Aufnahmephase: Er hält später angehängte Klick-Hörer des Knopfs zurück.
  schaltflaeche.addEventListener('click', sperre, true);
}

export function entsperren(schaltflaeche) {
  const id = schaltflaeche.dataset.gesperrt;
  if (!id) return;
  delete schaltflaeche.dataset.gesperrt;
  schaltflaeche.removeAttribute('aria-disabled');
  schaltflaeche.removeAttribute('aria-describedby');
  schaltflaeche.classList.remove('gesperrt');
  schaltflaeche.querySelector('.zeichen')?.remove();
  document.getElementById(id)?.remove();
  schaltflaeche.removeEventListener('click', sperre, true);
}

// ---- 6 Mitteilung: nur die Texte (Anlass, sonst nichts); gesendet wird noch nichts (#26) -----------------------------

export const MITTEILUNGEN = ['ueberblick', 'person', 'quelle'];
export const mitteilungText = (anlass) => (MITTEILUNGEN.includes(anlass) ? t('web.hinweis.mitteilung.' + anlass) : '');
