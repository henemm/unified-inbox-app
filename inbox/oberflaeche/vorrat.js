// Vorrat auf dem Gerät (#57): die letzten 30 Tage in IndexedDB, damit die App ohne Netz lesen kann.
// Ein Schnappschuss des Dienstes ersetzt den Vorrat in einer Transaktion, ganz oder gar nicht. Ohne Netz beantwortet
// `lesen` dieselben Anfragen wie der Dienst, nur für Heute, Überblick, Eingang und Unterhaltung. Keine sichtbaren Texte.

const NAME = 'vorrat';
const SPEICHER = ['unterhaltungen', 'nachrichten', 'einordnungen', 'personen', 'termine', 'heute', 'meta'];
const TAGE = 30;
const TAG = 86400000;
const ABSCHNITT = 50; // wie ABSCHNITT_VORGABE des Dienstes

const fertig = (r) => new Promise((ok, nein) => { r.onsuccess = () => ok(r.result); r.onerror = () => nein(r.error); });
const zeitVor = (tage) => new Date(Date.now() - tage * TAG).toISOString().replace(/\.\d+Z$/, 'Z');

let geloescht = false; // nach „löschen“ öffnet diese Seite den Vorrat erst mit dem nächsten Schnappschuss wieder
let epoche = 0; // zählt jedes Löschen; ein Abgleich, der davor begann, verwirft sein Ergebnis

// Öffnet den Vorrat und legt die Speicher beim ersten Mal an. Als Vorrat zählt erst ein Stand in `meta`.
function oeffnen() {
  const r = indexedDB.open(NAME, 1);
  r.onupgradeneeded = () => {
    for (const name of SPEICHER) {
      const st = r.result.createObjectStore(name, { keyPath: 'id' });
      if (name === 'nachrichten') st.createIndex('unterhaltung', 'unterhaltung');
    }
  };
  return fertig(r).then((db) => { db.onversionchange = () => db.close(); return db; });
}

async function mit(arbeit) {
  const db = geloescht ? null : await oeffnen().catch(() => null);
  if (!db) return null;
  try { return await arbeit(db); } finally { db.close(); }
}

const abgeschlossen = (tx) => new Promise((ok, nein) => { tx.oncomplete = ok; tx.onerror = tx.onabort = () => nein(tx.error); });
const eins = (db, name, id) => fertig(db.transaction(name).objectStore(name).get(id));

export const meta = () => mit((db) => eins(db, 'meta', 'stand')).then((m) => m ?? null);
export const zaehlen = () => mit((db) => fertig(db.transaction('nachrichten').objectStore('nachrichten').count())).then((n) => n ?? 0);
export const loeschen = () => { geloescht = true; epoche += 1; return fertig(indexedDB.deleteDatabase(NAME)); };
export const jetzigeEpoche = () => epoche;

// Ersetzt den ganzen Vorrat durch den Schnappschuss in einer Transaktion; bricht etwas ab, bleibt der alte unverändert.
// Wurde seit dem Abruf (`seit`, eine Epoche) gelöscht, legt es nichts an. Ein späteres Löschen wartet, bis die
// Verbindung zu ist, und löscht dann auch dies.
export async function ersetzen(s, zeit, seit) {
  if (seit !== epoche) return false;
  geloescht = false;
  const db = await oeffnen();
  try {
    const tx = db.transaction(SPEICHER, 'readwrite');
    const ende = abgeschlossen(tx);
    try {
      const st = (name) => tx.objectStore(name);
      for (const name of SPEICHER) st(name).clear();
      for (const { nachrichten, einordnungen, ...kopf } of s.unterhaltungen) {
        st('unterhaltungen').put(kopf);
        for (const n of nachrichten) st('nachrichten').put(n);
        st('einordnungen').put({ id: kopf.id, einordnungen });
      }
      for (const p of s.personen) st('personen').put({ id: p.person.id, ...p });
      for (const x of s.termine) st('termine').put(x);
      st('heute').put({ id: 'heute', daten: s.heute });
      st('heute').put({ id: 'ueberblick', daten: s.ueberblick });
      st('meta').put({ id: 'stand', stand: s.stand, zeit });
    } catch (f) {
      tx.abort();
      throw f;
    }
    await ende;
    return true;
  } finally { db.close(); }
}

// Unveränderter Stand: nur der Zeitpunkt des Abgleichs.
export const bestaetigen = (zeit) => mit(async (db) => {
  const tx = db.transaction('meta', 'readwrite');
  const st = tx.objectStore('meta');
  st.put({ ...(await fertig(st.get('stand'))), zeit });
  await abgeschlossen(tx);
});

// Entfernt Nachrichten und Unterhaltungen, die älter als 30 Tage sind (bei jedem Start).
export const zuschneiden = () => mit((db) => {
  const grenze = zeitVor(TAGE);
  const tx = db.transaction(['nachrichten', 'unterhaltungen'], 'readwrite');
  for (const [name, feld] of [['nachrichten', 'zeit'], ['unterhaltungen', 'letzte_zeit']]) {
    const r = tx.objectStore(name).openCursor();
    r.onsuccess = () => {
      const c = r.result;
      if (!c) return;
      if (c.value[feld] < grenze) c.delete();
      c.continue();
    };
  }
  return abgeschlossen(tx);
});

// Neueste zuerst, abschnittweise mit der Marke „zeit~id“ wie beim Dienst.
function abschnitt(liste, q, feld) {
  const marke = q.get('vor')?.split('~');
  const absteigend = liste.sort((a, b) => (a[feld] === b[feld] ? b.id - a.id : a[feld] < b[feld] ? 1 : -1))
    .filter((x) => !marke || x[feld] < marke[0] || (x[feld] === marke[0] && x.id < Number(marke[1])));
  const anzahl = Number(q.get('anzahl')) || ABSCHNITT;
  const teil = absteigend.slice(0, anzahl);
  const letzte = teil[teil.length - 1];
  return { teil, weiter: absteigend.length > anzahl ? letzte[feld] + '~' + letzte.id : null };
}

// Dieselben Filter wie der Eingang des Dienstes: Kanal, Art, „Wartet auf dich“, Zeitraum, Persönlich.
function eingangFiltern(liste, q) {
  const seit = q.has('tage') ? zeitVor(Number(q.get('tage'))) : '';
  const persoenlich = q.get('persoenlich');
  return liste.filter((u) => (!q.get('kanal') || u.konto.kanal === q.get('kanal')) && (!q.get('art') || u.art === q.get('art'))
    && (q.get('wartet') !== '1' || u.wartet_auf_dich) && u.letzte_zeit >= seit
    && (persoenlich === null || (persoenlich === '1') === (u.persoenlich !== null)));
}

// Dieselbe Regel wie `regeln.fehler_betreff` des Dienstes (#191): ein Fehlerwort als ganzes Wort im Betreff.
const FEHLERWORT = /(?<![\p{L}\p{N}_])(fehlgeschlagen|fehler|nicht\s+erreichbar|failed|failure|error|down)(?![\p{L}\p{N}_])/iu;

// Wie `Speicher.bereiche` des Dienstes: der Eingang in Bereichen aus dem Vorrat, mit denselben Regeln.
function bereicheBilden(liste, q) {
  const anzahl = Number(q.get('anzahl')) || ABSCHNITT;
  const teile = { wartet: [], persoenlich_neu: [], braucht_dich: [], nichts_zu_tun: [], rundschreiben: [] };
  for (const u of eingangFiltern(liste, q).sort((a, b) => (a.letzte_zeit === b.letzte_zeit ? b.id - a.id : a.letzte_zeit < b.letzte_zeit ? 1 : -1))) {
    const bekannt = (u.beteiligte ?? []).some((k) => !k.eigen && k.person);
    const persoenlich = !['automatisch', 'an_mich', 'rundschreiben'].includes(u.art) || u.persoenlich !== null || bekannt;
    const name = persoenlich ? (u.art === 'direkt' && u.wartet_auf_dich ? 'wartet' : 'persoenlich_neu')
      : u.art === 'rundschreiben' ? 'rundschreiben' : (typeof u.titel === 'string' && FEHLERWORT.test(u.titel) ? 'braucht_dich' : 'nichts_zu_tun');
    teile[name].push(u);
  }
  const abschnittVon = (name, bis = anzahl) => teile[name].slice(0, bis).map((u) => ({ ...u, wartet_auf_dich: name === 'wartet' }));
  const braucht = abschnittVon('braucht_dich', undefined);
  return {
    wartet: { zahl: teile.wartet.length, unterhaltungen: abschnittVon('wartet') },
    persoenlich_neu: { zahl: teile.persoenlich_neu.length, unterhaltungen: abschnittVon('persoenlich_neu') },
    meldungen: { zahl: teile.braucht_dich.length + teile.nichts_zu_tun.length, braucht_dich: braucht, nichts_zu_tun: abschnittVon('nichts_zu_tun') },
    rundschreiben: { zahl: teile.rundschreiben.length, unterhaltungen: abschnittVon('rundschreiben') },
    fehler: braucht,
  };
}

const alle = (db, name) => fertig(db.transaction(name).objectStore(name).getAll());

async function antwort(db, adresse) {
  const [p, q] = [adresse.pathname, adresse.searchParams];
  if (p === '/api/heute' && !q.has('alle')) return (await eins(db, 'heute', 'heute'))?.daten;
  if (p === '/api/ueberblick' && !q.has('tag')) return (await eins(db, 'heute', 'ueberblick'))?.daten;
  if (p === '/api/eingang') {
    const { teil, weiter } = abschnitt(eingangFiltern(await alle(db, 'unterhaltungen'), q), q, 'letzte_zeit');
    return { unterhaltungen: teil, weiter };
  }
  if (p === '/api/eingang/bereiche') return bereicheBilden(await alle(db, 'unterhaltungen'), q);
  if (p === '/api/eingang/ausgeblendet') {
    q.set('persoenlich', '0');
    return { ausgeblendet: eingangFiltern(await alle(db, 'unterhaltungen'), q).length };
  }
  const [, nummer, teil] = /^\/api\/unterhaltungen\/(\d+)(\/nachrichten|\/einordnungen)?$/.exec(p) ?? [];
  if (!nummer) return null;
  if (teil === '/einordnungen') return eins(db, 'einordnungen', Number(nummer)).then((e) => e && { einordnungen: e.einordnungen });
  const u = await eins(db, 'unterhaltungen', Number(nummer));
  if (!u) return null;
  if (!teil) return { unterhaltung: { ...u, eintraege: [] } };
  const liste = await fertig(db.transaction('nachrichten').objectStore('nachrichten').index('unterhaltung').getAll(u.id));
  const seite = abschnitt(liste, q, 'zeit');
  return { nachrichten: seite.teil.reverse(), weiter: seite.weiter };
}

// Antwort aus dem Vorrat auf eine Leseanfrage, oder null (Pfad nicht im Vorrat, kein Vorrat).
export const lesen = (pfad) => mit(async (db) => {
  if (!(await eins(db, 'meta', 'stand'))) return null;
  return (await antwort(db, new URL(pfad, location.origin))) ?? null;
});
