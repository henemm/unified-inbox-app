// Service Worker der Web-App (#55): hält die Hülle für den Start ohne Netz bereit und zeigt Mitteilungen (#26), sonst nichts.
// Der Dienst setzt beim Start die Version und die Liste der Hülle ein; gleiche Hülle heißt gleiche Bytes, also kein Update.
// Kein Sofort-Übernehmen: Ein neuer Worker wartet, bis die Seite ihn mit {art: 'uebernehmen'} ruft.
// Daten der Schnittstelle fasst er nie an: nur GET, nur die Hülle und /api/texte.

const VERSION = '__VERSION__';
const HUELLE = __HUELLE__;
const CACHE = 'huelle-' + VERSION;
const TEXTE = '/api/texte';

self.addEventListener('install', (ereignis) => {
  // Die Texte gehören zum Start ohne Netz; fehlen sie gerade, holt sie der nächste Abruf mit Netz nach.
  ereignis.waitUntil(caches.open(CACHE).then((cache) => Promise.all([
    cache.addAll(HUELLE.map((pfad) => new Request(pfad, { cache: 'reload' }))),
    fetch(TEXTE, { cache: 'reload' }).then((antwort) => antwort.ok && cache.put(texteSchluessel(), antwort)).catch(() => {}),
  ])));
});

self.addEventListener('activate', (ereignis) => {
  ereignis.waitUntil(caches.keys().then((namen) => Promise.all(
    namen.filter((name) => name.startsWith('huelle-') && name !== CACHE).map((name) => caches.delete(name)))));
});

self.addEventListener('message', (ereignis) => {
  const art = ereignis.data && ereignis.data.art;
  if (art === 'version' && ereignis.ports[0]) ereignis.ports[0].postMessage({ version: VERSION });
  if (art === 'uebernehmen') self.skipWaiting();
});

// Texte: mit Netz zuerst, bei Erfolg in den Cache der Hülle, sonst aus ihm. Der Schlüssel enthält die Sprache.
const texteSchluessel = () => TEXTE + '?sprache=' + encodeURIComponent(self.navigator.language || '');

// Netz zuerst, aber nur FRIST lang, wenn der Cache die Antwort hat (#391): Hängt das Netz (keine Antwort, kein
// Fehler), bliebe die Seite sonst weiß. Ohne Eintrag im Cache zählt allein das Netz, sein Fehler eingeschlossen.
const FRIST = 2000;

async function netzMitFrist(abruf, eintrag) {
  const alt = await eintrag;
  if (!alt) return abruf;
  return Promise.race([abruf.catch(() => alt), new Promise((fertig) => setTimeout(() => fertig(alt), FRIST))]);
}

async function texte(anfrage) {
  const schluessel = texteSchluessel();
  const cache = await caches.open(CACHE);
  const abruf = fetch(anfrage).then(async (antwort) => {
    if (antwort.ok) await cache.put(schluessel, antwort.clone());
    return antwort;
  });
  return netzMitFrist(abruf, cache.match(schluessel));
}

// Seite: mit Netz zuerst; ohne Netz oder bei hängendem Netz die Seite aus dem Cache der Hülle.
async function seite(anfrage) {
  return netzMitFrist(fetch(anfrage), caches.match('/', { cacheName: CACHE }));
}

// Übrige Dateien der Hülle: aus dem Cache dieser Version, sonst vom Netz.
async function datei(anfrage, pfad) {
  const alt = await caches.match(pfad, { cacheName: CACHE });
  return alt || fetch(anfrage);
}

self.addEventListener('fetch', (ereignis) => {
  const anfrage = ereignis.request;
  if (anfrage.method !== 'GET') return;
  const adresse = new URL(anfrage.url);
  if (adresse.origin !== self.location.origin) return;
  if (adresse.pathname === TEXTE) ereignis.respondWith(texte(anfrage));
  else if (anfrage.mode === 'navigate' || adresse.pathname === '/') {
    if (adresse.pathname === '/') ereignis.respondWith(seite(anfrage));
  } else if (HUELLE.includes(adresse.pathname)) ereignis.respondWith(datei(anfrage, adresse.pathname));
});

// Mitteilungen (#26, #523, #732): Die Nutzlast trägt Anlass, Name und Inhalt (verschlüsselt, als reiner Text). Feste Wörter
// kommen aus dem Katalog in der Sprache des Geräts; für einen unbekannten Anlass bleiben Titel und Text leer.
const ANLAESSE = ['probe', 'nachricht', 'wichtig', 'vorgang', 'nachfassen', 'termin', 'ueberblick', 'quelle'];
// Wohin der Tipp führt (#479): mit Nummer zur Unterhaltung, zum Vorgang oder Termin selbst, sonst zur Liste; der Überblick zum
// Überblick, die Probe zu Setup › Mitteilungen, eine Quelle zu Setup › Quellen (dort steht der Grund).
const ZIELE = { probe: '#/einstellungen/mitteilungen', nachricht: '#/eingang', wichtig: '#/eingang', vorgang: '#/vorgaenge',
  nachfassen: '#/vorgaenge', termin: '#/termine', ueberblick: '#/ueberblick', quelle: '#/einstellungen/quellen' };
const EINZELN = { nachricht: '#/unterhaltung', wichtig: '#/unterhaltung', vorgang: '#/vorgaenge', nachfassen: '#/vorgaenge', termin: '#/termine' };

function zielVon(n) {
  if (EINZELN[n.anlass] && Number.isInteger(n.nr) && n.nr > 0) return EINZELN[n.anlass] + '/' + n.nr;
  return ZIELE[n.anlass] || '#/eingang';
}

function nutzlastVon(daten) {
  try {
    const n = daten && daten.json();
    return n && typeof n === 'object' ? n : {};
  } catch {
    return {};
  }
}

const wort = (katalog, s) => katalog['web.hinweis.mitteilung.' + s] || '';
const zeile = (wert) => (typeof wert === 'string' ? wert : '');
const fuellen = (muster, werte) => muster.replace(/\{(\w+)\}/g, (ganz, name) => (name in werte ? werte[name] : ganz));

// Titel: der Name (bei Gruppen dazu die Gruppe, bei Wichtigem als solches erkennbar) oder der Titel der Sache; ohne ihn der Anlass.
function mitteilungTitel(katalog, n) {
  let name = zeile(n.titel);
  if (name && zeile(n.gruppe)) name = fuellen(wort(katalog, 'gruppe'), { name, gruppe: n.gruppe });
  if (name && n.anlass === 'wichtig') name = fuellen(wort(katalog, 'wichtig_von'), { name });
  return name || katalog['web.hinweis.mitteilung_titel.' + n.anlass] || '';
}

// Text: der Inhalt, davor der Kanal; ohne Inhalt der allgemeine Satz zum Anlass.
function mitteilungText(katalog, n) {
  let text = zeile(n.text);
  const zahl = Number.isInteger(n.zahl) ? n.zahl : 1;
  if (n.anlass === 'nachricht' || n.anlass === 'wichtig') {
    if (!text && n.anhang) text = wort(katalog, 'anhang_' + n.anhang);
    if (!text) return wort(katalog, n.anlass === 'wichtig' ? 'wichtig' : 'nachricht_ohne');
    if (zahl > 1) text = fuellen(wort(katalog, 'weitere'), { zahl: String(zahl), text });
    const kanal = katalog['web.kanal.' + n.kanal];
    return kanal ? kanal + ' · ' + text : text;
  }
  if (n.anlass === 'termin') {
    const beginn = new Date(zeile(n.beginn));
    const uhrzeit = Number.isNaN(beginn.getTime()) ? '' : beginn.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
    return [fuellen(wort(katalog, 'termin'), { uhrzeit }), zeile(n.ort)].filter(Boolean).join(' · ');
  }
  if (n.anlass === 'nachfassen' && text) return fuellen(wort(katalog, 'nachfassen_mit'), { text });
  if (n.anlass === 'quelle') {
    if (n.quelle === 'eingang') return wort(katalog, 'quelle_eingang');
    if (text) return fuellen(wort(katalog, 'quelle_name'), { name: text });
  }
  return text || wort(katalog, n.anlass);
}

async function mitteilen(n) {
  let katalog = {};
  try {
    katalog = await (await texte(new Request(TEXTE))).json();
  } catch {
    katalog = {};
  }
  const bekannt = ANLAESSE.includes(n.anlass);
  const titel = (bekannt && mitteilungTitel(katalog, n)) || katalog['web.mitteilung.app'] || '';
  return self.registration.showNotification(titel, { body: bekannt ? mitteilungText(katalog, n) : '', data: { ziel: zielVon(n) } });
}

self.addEventListener('push', (ereignis) => {
  ereignis.waitUntil(mitteilen(nutzlastVon(ereignis.data)));
});

const ZIEL_OK = /^#(\/[a-z]+){1,2}(\/\d+)?$/;  // eine Seite oder ihre Unterseite (#521), auch ein Eintrag darin (#732)

// Tipp auf die Mitteilung (#479): ein offenes Fenster der App geht zur Stelle und kommt nach vorn, sonst öffnet sich die App dort.
self.addEventListener('notificationclick', (ereignis) => {
  ereignis.notification.close();
  const hash0 = (ereignis.notification.data && ereignis.notification.data.ziel) || '';
  const hash = ZIEL_OK.test(hash0) ? hash0 : '';
  const ziel = new URL('/' + hash, self.location.origin).href;
  ereignis.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(async (fenster) => {
    const offen = fenster.find((f) => new URL(f.url).origin === self.location.origin);
    if (!offen) return self.clients.openWindow(ziel);
    try { await offen.navigate(ziel); } catch { offen.postMessage({ art: 'gehe', ziel: hash }); }  // nicht vom Worker gesteuert (navigate geht nur dort): die Seite wechselt selbst
    return offen.focus();
  }));
});
