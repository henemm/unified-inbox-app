// Die Web-App: ein Modul ohne Bauschritt. Sichtbare Texte kommen nur aus /api/texte (Katalog de/en), nie aus dem Code.
// Alles aus Antworten wird mit textContent gesetzt, nie als HTML.

const NAV = ['eingang', 'personen', 'suche', 'einstellungen'];
const OFFEN = ['anmelden', 'erstes-geraet'];
let T = {};
let angemeldet = false;

const t = (schluessel) => T[schluessel] ?? '';

function el(name, eigenschaften = {}, ...kinder) {
  const e = document.createElement(name);
  for (const [k, v] of Object.entries(eigenschaften)) {
    if (k === 'text') e.textContent = v;
    else e.setAttribute(k, v);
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

async function senden(pfad, daten) {
  const antwort = await fetch(pfad, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(daten),
  });
  if (!antwort.ok) throw new Error(String(antwort.status));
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

// ---- Seiten ---------------------------------------------------------------------------------------------------

function knopfMitFehler(text, ablauf) {
  const fehler = el('p', { class: 'fehler', role: 'alert' });
  const knopf = el('button', { type: 'button', text });
  knopf.addEventListener('click', async () => {
    knopf.disabled = true;
    fehler.textContent = '';
    try {
      await ablauf();
      location.reload();
    } catch {
      fehler.textContent = t('web.fehler');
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
    el('p', { class: 'hinweis', text: t('web.anmelden.neu') }));
}

function seiteErstesGeraet() {
  const code = el('input', { id: 'code', name: 'code', inputmode: 'numeric', autocomplete: 'one-time-code' });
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

function zeile(u) {
  const gegenueber = u.beteiligte.find((b) => !b.eigen);
  const anderer = gegenueber ? gegenueber.person?.name || gegenueber.name || gegenueber.wert : '';
  const gruppe = u.art === 'gruppe';
  const name = gruppe ? u.titel || anderer : anderer || u.titel;
  const betreff = gruppe ? '' : u.titel || (u.konto.kanal === 'mail' ? t('web.eingang.ohne_titel') : '');
  const kopf = el('p', { class: 'kopf' }, el('b', { text: name }));
  if (u.wartet_auf_dich) kopf.append(' ', el('span', { class: 'zeichen', text: t('web.eingang.zeichen') }));
  return el('li', {},
    el('span', { class: 'kanal', role: 'img', 'aria-label': t('web.kanal.' + u.konto.kanal), text: t('web.kanalzeichen.' + u.konto.kanal) }),
    el('div', { class: 'inhalt' }, kopf,
      ...(betreff ? [el('p', { class: 'betreff', text: betreff })] : []),
      el('p', { class: 'anriss', text: u.letzte?.auszug ?? '' })),
    el('time', { datetime: u.letzte_zeit, text: zeitText(u.letzte_zeit) }));
}

function seiteEingang() {
  const filter = { persoenlich: true, wartet: false, kanal: '', tage: '' };
  let nummer = 0;
  let weiter = null;
  const liste = el('ul', { class: 'eingang' });
  const leer = el('p', { class: 'leer', text: t('web.eingang.leer'), hidden: '' });
  const fehler = el('p', { class: 'fehler', role: 'alert' });
  const mehr = el('button', { type: 'button', class: 'mehr', text: t('web.eingang.mehr'), hidden: '' });

  async function laden(neu) {
    const mein = ++nummer;
    const q = new URLSearchParams({ anzahl: String(ABSCHNITT) });
    if (filter.persoenlich) q.set('art', 'direkt');
    if (filter.wartet) q.set('wartet', '1');
    if (filter.kanal) q.set('kanal', filter.kanal);
    if (filter.tage) q.set('tage', filter.tage);
    if (!neu && weiter) q.set('vor', weiter);
    try {
      const antwort = await fetch('/api/eingang?' + q);
      if (!antwort.ok) throw new Error(String(antwort.status));
      const daten = await antwort.json();
      if (mein !== nummer) return;
      fehler.textContent = '';
      if (neu) liste.replaceChildren();
      liste.append(...daten.unterhaltungen.map(zeile));
      weiter = daten.weiter;
      mehr.hidden = !weiter;
      leer.hidden = liste.children.length > 0;
    } catch {
      if (mein === nummer) fehler.textContent = t('web.fehler');
    }
  }

  const schalter = (name, text) => {
    const k = el('button', { type: 'button', class: 'chip', 'aria-pressed': String(filter[name]), text });
    k.addEventListener('click', () => {
      filter[name] = !filter[name];
      k.setAttribute('aria-pressed', String(filter[name]));
      laden(true);
    });
    return k;
  };
  const auswahl = (name, bezeichnung, optionen) => {
    const f = el('select', { class: 'chip', 'aria-label': bezeichnung },
      ...optionen.map(([wert, text]) => el('option', { value: wert, text })));
    f.addEventListener('change', () => {
      filter[name] = f.value;
      laden(true);
    });
    return f;
  };
  mehr.addEventListener('click', () => laden(false));
  laden(true);
  return el('main', { class: 'eingang-seite' },
    el('h1', { text: t('web.nav.eingang') }),
    el('div', { class: 'filter' },
      schalter('persoenlich', t('web.eingang.persoenlich')),
      schalter('wartet', t('web.eingang.wartet')),
      auswahl('kanal', t('web.eingang.alle_kanaele'),
        [['', t('web.eingang.alle_kanaele')], ...KANAELE.map((k) => [k, t('web.kanal.' + k)])]),
      auswahl('tage', t('web.eingang.zeitraum'),
        ZEITRAEUME.map(([wert, name]) => [wert, t('web.eingang.zeitraum' + name)]))),
    fehler, liste, leer, mehr);
}

function rahmen(aktiv) {
  const nav = el('nav');
  for (const ziel of NAV) {
    const a = el('a', { href: '#/' + ziel, text: t('web.nav.' + ziel) });
    if (ziel === aktiv) a.setAttribute('aria-current', 'page');
    // Sofort zeigen statt auf das spätere hashchange zu warten.
    a.addEventListener('click', (ereignis) => {
      ereignis.preventDefault();
      history.pushState(null, '', '#/' + ziel);
      zeigen();
    });
    nav.append(a);
  }
  const inhalt = aktiv === 'eingang' ? seiteEingang() : el('main', {}, el('h1', { text: t('web.nav.' + aktiv) }));
  return [inhalt, nav];
}

function zeigen() {
  let ziel = location.hash.replace(/^#\//, '');
  const erlaubt = angemeldet ? NAV : OFFEN;
  if (!erlaubt.includes(ziel)) {
    ziel = erlaubt[0];
    history.replaceState(null, '', '#/' + ziel);
  }
  const app = document.getElementById('app');
  document.body.classList.toggle('rahmen', angemeldet);
  if (angemeldet) app.replaceChildren(...rahmen(ziel));
  else app.replaceChildren(ziel === 'erstes-geraet' ? seiteErstesGeraet() : seiteAnmelden());
  document.title = app.querySelector('h1').textContent;
}

async function starten() {
  // Ohne Netz bleibt die Seite nicht leer: Sie zeigt „Anmelden“ und, wenn die Texte da sind, den kurzen Fehlertext.
  let gestoert = false;
  try {
    const antwort = await fetch('/api/texte');
    if (!antwort.ok) throw new Error(String(antwort.status));
    T = await antwort.json();
    document.documentElement.lang = antwort.headers.get('Content-Language') || document.documentElement.lang;
  } catch {
    gestoert = true;
  }
  try {
    angemeldet = (await fetch('/api/anmeldung/geraete')).ok;
  } catch {
    gestoert = true;
  }
  addEventListener('hashchange', zeigen);
  zeigen();
  const fehler = document.querySelector('.fehler');
  if (gestoert && fehler) fehler.textContent = t('web.fehler');
}

starten();
