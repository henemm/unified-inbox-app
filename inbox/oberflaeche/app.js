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
  return [el('main', {}, el('h1', { text: t('web.nav.' + aktiv) })), nav];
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
