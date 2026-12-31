// Vorrat auf dem Gerät (#57): die letzten 30 Tage in IndexedDB, damit die App ohne Netz lesen kann.
// Ein Schnappschuss des Dienstes ersetzt den Vorrat in einer Transaktion, ganz oder gar nicht. Ohne Netz beantwortet
// `lesen` dieselben Anfragen wie der Dienst für Überblick, Eingang und Unterhaltung, ab `FORMAT` 2 (#58) auch für
// Personen, Person, Termine und Termin; `suchen` sucht ohne Netz in den Nachrichten, Personen und Terminen. Keine sichtbaren Texte.

const NAME = 'vorrat';
const SPEICHER = ['unterhaltungen', 'nachrichten', 'einordnungen', 'personen', 'termine', 'heute', 'meta'];
const TAGE = 30;
const TAG = 86400000;
const ABSCHNITT = 50; // wie ABSCHNITT_VORGABE des Dienstes
export const FORMAT = 7; // wie `vorrat.FORMAT` des Dienstes: erst ab dieser Form liegen Personen und Termine vollständig vor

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
      st('heute').put({ id: 'ueberblick', daten: s.ueberblick });
      st('meta').put({ id: 'stand', stand: s.stand, zeit, format: s.format });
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
    && (q.get('wartet') !== '1' || wartetJetzt(u)) && u.letzte_zeit >= seit
    && (persoenlich === null || (persoenlich === '1') === (u.persoenlich !== null)));
}

// Dieselbe Regel wie `regeln.fehler_betreff` des Dienstes (#191): ein Fehlerwort als ganzes Wort im Betreff.
const FEHLERWORT = /(?<![\p{L}\p{N}_])(fehlgeschlagen|fehler|nicht\s+erreichbar|failed|failure|error|down)(?![\p{L}\p{N}_])/iu;

// Wie `Speicher._ordnung` des Dienstes (#293): der Eingang nach Dringlichkeit; maßgeblich ist die Bewertung der Unterhaltung,
// für Rundschreiben nach Listen-Kennzeichen und ohne Bewertung der Bereich nach festen Regeln. null: automatisch, steht nicht
// in der Inbox (#716).
const ORDNUNG_BEWERTUNG = { wartet_auf_dich: 'braucht_dich', antwort_auf_dich: 'antworten', zur_kenntnis: 'zur_kenntnis', rundschreiben: null,
  meldung: null, meldung_braucht_dich: null };
const ORDNUNG_REGELN = { wartet: 'braucht_dich', persoenlich_neu: 'uebrige', braucht_dich: null, nichts_zu_tun: null };

// Wie `Speicher._direktnachricht` (#749): Auf LinkedIn schreibt eine einzelne Person. Hält Claude sie für Werbung oder eine Meldung,
// bleibt sie ruhig unter „Zur Kenntnis“, ohne „Braucht dich“.
const ruhigeDirektnachricht = (u) => u.konto?.kanal === 'linkedin' && u.art === 'direkt' && ORDNUNG_BEWERTUNG[u.bewertung?.einschaetzung] === null;

// Braucht dich (#750), eine Regel für Marke, Listen und Gruppen (#754), dieselbe wie `Speicher._braucht_dich`: Eine geltende
// Bewertung (sie kannte die neueste Nachricht) entscheidet, mit `antwort` nur „du bist am Zug“, sonst die Einschätzung. Ohne sie
// gelten die festen Regeln (wartet auf dich, Frage an dich). Eine aussortierte Direktnachricht auf LinkedIn bleibt ruhig (#749).
export function brauchtDich(u) {
  if (ruhigeDirektnachricht(u)) return false;
  const b = u.bewertung;
  if (!b) return !!(u.wartet_auf_dich || u.kurzfassung?.regel.marke === 'frage');
  return b.antwort ? b.antwort.am_zug === 'du' : ['wartet_auf_dich', 'meldung_braucht_dich'].includes(b.einschaetzung);
}

// Der Bereich nach festen Regeln, wie `Speicher._bereich`.
function bereichVon(u) {
  const bekannt = (u.beteiligte ?? []).some((k) => !k.eigen && k.person);
  if (!['automatisch', 'an_mich', 'rundschreiben'].includes(u.art) || u.persoenlich !== null || bekannt) {
    return u.art === 'direkt' && u.wartet_auf_dich ? 'wartet' : 'persoenlich_neu';
  }
  if (u.art === 'rundschreiben') return 'rundschreiben';
  return typeof u.titel === 'string' && FEHLERWORT.test(u.titel) ? 'braucht_dich' : 'nichts_zu_tun';
}

const inboxZiel = (bereich, u) => (bereich === 'rundschreiben' ? null
  : u.bewertung ? ORDNUNG_BEWERTUNG[u.bewertung.einschaetzung] : ORDNUNG_REGELN[bereich]);

// „Wartet auf dich“ ohne Netz, wie `Speicher._wartet_auf_dich_jetzt`: in der Inbox sichtbar und braucht dich.
const wartetJetzt = (u) => !u.erledigt && !(u.spaeter && !u.spaeter.wieder_da) && brauchtDich(u)
  && (inboxZiel(bereichVon(u), u) !== null || !!u.inbox_bleibt);

function ordnungBilden(teile, anzahl) {
  const gruppen = { braucht_dich: [], antworten: [], zur_kenntnis: [], uebrige: [] };
  for (const bereich of ['wartet', 'persoenlich_neu', 'braucht_dich', 'nichts_zu_tun', 'rundschreiben']) {
    for (const u of teile[bereich]) {
      let name = bereich;
      let ziel = inboxZiel(name, u);
      if (ziel === null) {
        if (!u.inbox_bleibt) continue;  // wie `Speicher._inbox_bleibt`, vom Dienst je Zeile gerechnet
        if (name !== 'rundschreiben' && ruhigeDirektnachricht(u)) [name, ziel] = ['persoenlich_neu', 'zur_kenntnis'];
        else ziel = ORDNUNG_REGELN[name] || 'uebrige';
      }
      if (brauchtDich(u)) ziel = 'braucht_dich';
      else if (ziel === 'braucht_dich') ziel = 'zur_kenntnis';
      gruppen[ziel].push([u, name]);
    }
  }
  const ergebnis = {};
  const nachZeit = ([a], [b]) => (a.letzte_zeit === b.letzte_zeit ? b.id - a.id : a.letzte_zeit < b.letzte_zeit ? 1 : -1);
  const alle = Object.entries(gruppen).flatMap(([ziel, es]) => es.map(([u, name]) => [u, name, ziel])).sort(nachZeit);
  ergebnis.neueste = { zahl: alle.length, unterhaltungen: alle.slice(0, anzahl).map(([u, name, ziel]) => ({ ...u, wartet_auf_dich: name === 'wartet',
    einordnung: ziel, wichtig_claude: !!u.bewertung?.wichtig })) };
  for (const [ziel, eintraege] of Object.entries(gruppen)) {
    eintraege.sort(([a], [b]) => (a.letzte_zeit === b.letzte_zeit ? b.id - a.id : a.letzte_zeit < b.letzte_zeit ? 1 : -1));
    eintraege.sort(([a], [b]) => !(a.wichtig || a.bewertung?.wichtig) - !(b.wichtig || b.bewertung?.wichtig));
    ergebnis[ziel] = { zahl: eintraege.length, unterhaltungen: eintraege.slice(0, anzahl).map(([u, name]) => ({ ...u, wartet_auf_dich: name === 'wartet' })) };
  }
  const zurKenntnis = gruppen.zur_kenntnis;
  ergebnis.zur_kenntnis.beispiele = zurKenntnis.filter(([u]) => u.bewertung).map(([u]) => u.bewertung.kurzfassung).slice(0, 2);
  ergebnis.zur_kenntnis.unbewertet = zurKenntnis.filter(([u]) => !u.bewertung).length;
  return ergebnis;
}

// Wie `Speicher.bereiche` des Dienstes: der Eingang in Bereichen aus dem Vorrat, mit denselben Regeln.
function bereicheBilden(liste, q) {
  const anzahl = Number(q.get('anzahl')) || ABSCHNITT;
  const teile = { wartet: [], persoenlich_neu: [], braucht_dich: [], nichts_zu_tun: [], rundschreiben: [], erledigt: [] };
  for (const u of eingangFiltern(liste, q).sort((a, b) => (a.letzte_zeit === b.letzte_zeit ? b.id - a.id : a.letzte_zeit < b.letzte_zeit ? 1 : -1))) {
    if (u.erledigt) { teile.erledigt.push(u); continue; }  // abgehakt (#448): nicht mehr oben
    teile[bereichVon(u)].push(u);
  }
  const abschnittVon = (name, bis = anzahl) => teile[name].slice(0, bis).map((u) => ({ ...u, wartet_auf_dich: name === 'wartet' }));
  const braucht = abschnittVon('braucht_dich', undefined);
  return {
    ordnung: ordnungBilden(teile, anzahl),
    wartet: { zahl: teile.wartet.length, unterhaltungen: abschnittVon('wartet') },
    persoenlich_neu: { zahl: teile.persoenlich_neu.length, unterhaltungen: abschnittVon('persoenlich_neu') },
    meldungen: { zahl: teile.braucht_dich.length + teile.nichts_zu_tun.length, braucht_dich: braucht, nichts_zu_tun: abschnittVon('nichts_zu_tun') },
    rundschreiben: { zahl: teile.rundschreiben.length, unterhaltungen: abschnittVon('rundschreiben') },
    fehler: braucht,
    erledigt: { zahl: teile.erledigt.length, unterhaltungen: abschnittVon('erledigt') },
  };
}

const alle = (db, name) => fertig(db.transaction(name).objectStore(name).getAll());
// Die Zeilen des Eingangs: ein Verlauf steht als eine (#382); die übrigen Unterhaltungen des Verlaufs liegen nur zum Öffnen im Vorrat.
const zeilenDes = async (db) => (await alle(db, 'unterhaltungen')).filter((u) => !u.im_verlauf);

async function antwort(db, adresse) {
  const [p, q] = [adresse.pathname, adresse.searchParams];
  if (p === '/api/ueberblick' && !q.has('tag')) return (await eins(db, 'heute', 'ueberblick'))?.daten;
  if (p === '/api/eingang') {
    const { teil, weiter } = abschnitt(eingangFiltern(await zeilenDes(db), q), q, 'letzte_zeit');
    return { unterhaltungen: teil, weiter };
  }
  if (p === '/api/eingang/bereiche') return bereicheBilden(await zeilenDes(db), q);
  if (p === '/api/eingang/ausgeblendet') {
    q.set('persoenlich', '0');
    return { ausgeblendet: eingangFiltern(await zeilenDes(db), q).length };
  }
  const [, nummer, teil] = /^\/api\/unterhaltungen\/(\d+)(\/nachrichten|\/verlauf\/nachrichten|\/einordnungen|\/verlauf)?$/.exec(p) ?? [];
  if (!nummer) return null;
  if (teil === '/einordnungen') return eins(db, 'einordnungen', Number(nummer)).then((e) => e && { einordnungen: e.einordnungen });
  const u = await eins(db, 'unterhaltungen', Number(nummer));
  if (!u) return null;
  if (!teil) return { unterhaltung: { ...u, eintraege: [] } };
  const verlauf = u.verlauf ?? { person: null, unterhaltungen: [] };  // Vorrat in alter Form: die Unterhaltung für sich
  if (teil === '/verlauf') return { verlauf };
  // Der Verlauf je Person (#380): die Nachrichten aller seiner Unterhaltungen, soweit sie im Vorrat liegen.
  const ids = teil === '/verlauf/nachrichten' && verlauf.person ? verlauf.unterhaltungen.map((x) => x.id) : [u.id];
  const index = db.transaction('nachrichten').objectStore('nachrichten').index('unterhaltung');
  const liste = (await Promise.all(ids.map((i) => fertig(index.getAll(i))))).flat();
  const seite = abschnitt(liste, q, 'zeit');
  return { nachrichten: seite.teil.reverse(), weiter: seite.weiter };
}

// ---- Personen, Person, Termine, Termin (#58) ----------------------------------------------------------------------

const nachBeginn = (a, b) => (a.beginn === b.beginn ? a.id - b.id : a.beginn < b.beginn ? -1 : 1);
const ohneWartet = ({ wartet_auf_dich: _, ...u }) => u; // die Listen des Dienstes führen `wartet_auf_dich` hier nicht

// Die Unterhaltungen zu den Nummern des Dienstes; was nicht im Vorrat liegt (älter als 30 Tage), fehlt.
async function auswahl(db, ids) {
  const st = db.transaction('unterhaltungen').objectStore('unterhaltungen');
  return (await Promise.all(ids.map((i) => fertig(st.get(i))))).filter(Boolean).map(ohneWartet);
}

const unterhaltungsSeite = (liste, q) => { const { teil, weiter } = abschnitt(liste, q, 'letzte_zeit'); return { unterhaltungen: teil, weiter }; };

// Wie `Speicher.termine`: Beginn im Zeitraum, Teilnehmer `person`, `extern` (einmalig, extern, Konto zählt für Meets, #412), Folge, Anzahl.
function termineFiltern(liste, q) {
  const [person, von, bis] = [q.get('person'), q.get('von'), q.get('bis')];
  const l = liste.filter((x) => (!person || x.teilnehmer.some((k) => k.person?.id === Number(person))) && (!von || x.beginn >= von)
    && (!bis || x.beginn < bis + 'U') && (q.get('extern') !== '1' || (!x.folge && x.konto.fuer_meets !== false && x.extern))).sort(nachBeginn);
  if (q.get('absteigend') === '1') l.reverse();
  return q.has('anzahl') ? l.slice(0, Number(q.get('anzahl'))) : l;
}

// Wie `Speicher.personen_liste`: `q` trifft Namen und Kennungen ohne Groß/Klein; die Reihenfolge ist die Stelle beim Dienst (`rang`, von A bis Z; die Suche ordnet nach `kontakt_rang`).
function personenliste(liste, q) {
  const text = (q.get('q') ?? '').trim().toLowerCase();
  const passt = (x) => !text || x.person.name.toLowerCase().includes(text) || x.person.kennungen.some((k) => k.wert.toLowerCase().includes(text));
  return { personen: liste.filter(passt).sort((a, b) => a.liste.rang - b.liste.rang).map((x) => x.liste) };
}

async function antwortNeu(db, p, q) {
  if (p === '/api/personenliste') return personenliste(await alle(db, 'personen'), q);
  if (p === '/api/vorschlaege') return { vorschlaege: [] }; // Zusammenführen ändert und braucht Netz
  if (p === '/api/zusammenfuehrungen') return { zusammenfuehrungen: [] }; // die Liste „Zusammengeführt“ (#361) nur mit Netz
  if (p === '/api/termine') return { termine: termineFiltern(await alle(db, 'termine'), q) };
  const person = q.has('person') ? await eins(db, 'personen', Number(q.get('person'))) : null;
  if (p === '/api/unterhaltungen') return person && unterhaltungsSeite(await auswahl(db, person.unterhaltungen), q);
  const offen = { '/api/offen/wartet-auf-mich': 'wartet_auf_mich', '/api/offen/ich-warte': 'ich_warte' }[p];
  if (offen) return person && unterhaltungsSeite(await auswahl(db, person.offen[offen]), q);
  const [, art, nummer, teil] = /^\/api\/(personen|termine)\/(\d+)(\/nachschlagen)?$/.exec(p) ?? [];
  const x = art && (await eins(db, art, Number(nummer)));
  if (!x) return null;
  if (art === 'personen') return teil ? x.nachschlagen : { person: x.person };
  if (teil) return null;
  const [wartet, ich] = await Promise.all([auswahl(db, x.offen.wartet_auf_mich), auswahl(db, x.offen.ich_warte)]);
  return { termin: { ...x, offen: { wartet_auf_mich: wartet, ich_warte: ich } } };
}

// Antwort aus dem Vorrat auf eine Leseanfrage, oder null (Pfad nicht im Vorrat, kein Vorrat, Vorrat in alter Form).
export const lesen = (pfad) => mit(async (db) => {
  const m = await eins(db, 'meta', 'stand');
  if (!m) return null;
  const adresse = new URL(pfad, location.origin);
  return (await antwort(db, adresse)) ?? (m.format === FORMAT ? await antwortNeu(db, adresse.pathname, adresse.searchParams) : null) ?? null;
});

// ---- Suche ohne Netz (#58): dieselbe Form wie `/api/suche` und `/api/suche/alles` mit Markierung ------------------------

// Wie `regeln.vergleichstext` und `regeln.vergleichswoerter`: ohne Groß/Klein und ohne Akzente, an Nicht-Wortzeichen getrennt.
const vergleich = (s) => (s ?? '').normalize('NFKD').toLowerCase().replace(/\p{M}/gu, '');
const suchwoerter = (q) => vergleich(String(q ?? '').replace(/[^\p{L}\p{N}_]+/gu, ' ')).split(/\s+/).filter(Boolean);
const WORT = /[\p{L}\p{N}\p{M}]+/gu;
const woerterIn = (s) => vergleich(s).match(/[\p{L}\p{N}]+/gu) ?? [];
const begrenzt = (liste, n) => ({ treffer: liste.slice(0, n), mehr: liste.length > n });

// Auszug um die erste Fundstelle (24 Wörter wie `snippet` des Dienstes); jedes Fundwort zwischen U+0002 und U+0003.
function auszug(roh, ws) {
  const text = (roh ?? '').replace(/[\x02\x03]/g, '');
  const worte = [...text.matchAll(WORT)];
  const trifft = (m) => ws.some((w) => vergleich(m[0]).startsWith(w));
  const von = Math.max(0, Math.min(worte.findIndex(trifft) - 4, worte.length - 24));
  const bis = Math.min(worte.length, von + 24);
  let [s, pos] = von > 0 ? ['…', worte[von].index] : ['', 0];
  for (const m of worte.slice(von, bis)) {
    s += text.slice(pos, m.index) + (trifft(m) ? '\x02' + m[0] + '\x03' : m[0]);
    pos = m.index + m[0].length;
  }
  return (s + (bis < worte.length ? '…' : text.slice(pos))).replace(/\s+/g, ' ').trim();
}

// Nachrichten: jedes Wort ist der Anfang eines Wortes in Betreff oder Text; neueste zuerst, Blättern mit `vor` wie der Dienst.
async function nachrichtenSuchen(db, ws, q) {
  const [nachrichten, koepfe] = await Promise.all([alle(db, 'nachrichten'), alle(db, 'unterhaltungen')]);
  const kopf = new Map(koepfe.map((u) => [u.id, u]));
  const passt = (n) => { const w = [...woerterIn(n.betreff), ...woerterIn(n.text)]; return ws.every((x) => w.some((y) => y.startsWith(x))); };
  const { teil, weiter } = abschnitt(nachrichten.filter((n) => kopf.has(n.unterhaltung) && passt(n)), q, 'zeit');
  const zahl = (f) => woerterIn(f).filter((y) => ws.some((x) => y.startsWith(x))).length;
  return { treffer: teil.map((n) => {
    const { id, titel, art, konto } = kopf.get(n.unterhaltung);
    return { nachricht: n.id, zeit: n.zeit, richtung: n.richtung, betreff: n.betreff, von: n.von, unterhaltung: { id, titel, art, konto },
      auszug: auszug(zahl(n.text) > zahl(n.betreff) ? n.text : n.betreff, ws) };
  }), weiter };
}

// Wie `_fundstellen` des Dienstes: Stehen alle Wörter in einem der Felder, die Namen der Felder mit Treffern, sonst null.
function fundstellen(ws, felder) {
  const texte = Object.entries(felder).map(([name, werte]) => [name, werte.filter(Boolean).map(vergleich)]);
  if (!ws.every((w) => texte.some(([, l]) => l.some((x) => x.includes(w))))) return null;
  return texte.filter(([, l]) => ws.some((w) => l.some((x) => x.includes(w)))).map(([name]) => name);
}

// Wie `_personen_treffer` und `_termin_treffer` des Dienstes: Personen nach Kontakt mit Namenstreffern zuerst; Termine
// erst die kommenden nach Beginn, dann die vergangenen, neueste zuerst.
async function personenTermineSuchen(db, ws) {
  const personen = (await alle(db, 'personen')).sort((a, b) => a.liste.kontakt_rang - b.liste.kontakt_rang).map(({ person: p, liste }) => ({ ...liste,
    gefunden_in: fundstellen(ws, { name: [p.name], kennung: p.kennungen.flatMap((k) => [k.wert, k.name]), merkmal: p.merkmale }) }))
    .filter((x) => x.gefunden_in).sort((a, b) => !a.gefunden_in.includes('name') - !b.gefunden_in.includes('name'));
  const jetzt = zeitVor(0);
  const [kommend, vergangen] = [[], []];
  for (const x of (await alle(db, 'termine')).sort(nachBeginn)) {
    const leute = [x.veranstalter, ...x.teilnehmer].filter(Boolean).flatMap((k) => [k.wert, k.name]);
    if (!fundstellen(ws, { titel: [x.titel], ort: [x.ort], leute })) continue;
    ((x.ganztags ? x.beginn.slice(0, 10) >= jetzt.slice(0, 10) : x.beginn >= jetzt) ? kommend : vergangen).push(x);
  }
  return { personen, termine: [...kommend, ...vergangen.reverse()] };
}

// Antwort wie der Dienst (`im_vorrat` dazu), oder null (kein Vorrat, alte Form, kein Wort). Das Suchwort bleibt im Speicher.
export const suchen = (pfad, daten) => mit(async (db) => {
  const ws = suchwoerter(daten?.q);
  if ((await eins(db, 'meta', 'stand'))?.format !== FORMAT || !ws.length) return null;
  const anzahl = Number(daten.anzahl) || 20;
  const q = new URLSearchParams({ anzahl: String(anzahl), ...(pfad === '/api/suche' && daten.vor ? { vor: daten.vor } : {}) });
  const nachrichten = await nachrichtenSuchen(db, ws, q);
  if (pfad === '/api/suche') return { ...nachrichten, im_vorrat: true };
  const { personen, termine } = await personenTermineSuchen(db, ws);
  return { nachrichten, personen: begrenzt(personen, anzahl), termine: begrenzt(termine, anzahl), im_vorrat: true };
});

// ---- Vorgemerkte Handgriffe (#503, Vorbild Paula `vormerken`/`vorgemerktesSenden`, Kotoba `outbox`) -------------------------------
// Ohne Netz geht nur Erledigt: Der Handgriff liegt in einer eigenen Datenbank (der Vorrat darf gelöscht werden, die Vormerkung
// nicht mit), überlebt das Neuladen und wird nachgereicht, sobald der Dienst wieder antwortet. Jeder Eintrag hat eine Kennung `nr`
// (aufsteigend = Reihenfolge); der Dienst nimmt einen zweiten Erledigt-Handgriff derselben Unterhaltung ohne Änderung an.
const VORMERK = 'vorgemerkt';

function vormerkOeffnen() {
  const r = indexedDB.open(VORMERK, 1);
  r.onupgradeneeded = () => { r.result.createObjectStore('handgriffe', { keyPath: 'nr', autoIncrement: true }); };
  return fertig(r).then((db) => { db.onversionchange = () => db.close(); return db; });
}

async function vormerkMit(arbeit) {
  const db = await vormerkOeffnen();
  try { return await arbeit(db); } finally { db.close(); }
}

export const vormerken = (eintrag) => vormerkMit((db) => fertig(db.transaction('handgriffe', 'readwrite').objectStore('handgriffe').add(eintrag)));
export const vorgemerkte = () => vormerkMit((db) => fertig(db.transaction('handgriffe').objectStore('handgriffe').getAll()))
  .catch(() => []);
export const vormerkZahl = () => vormerkMit((db) => fertig(db.transaction('handgriffe').objectStore('handgriffe').count())).catch(() => 0);

// Nimmt einen Eintrag heraus; wahr, wenn er noch da war (sonst ist er schon nachgereicht).
export const vormerkEntfernen = (nr) => vormerkMit(async (db) => {
  const tx = db.transaction('handgriffe', 'readwrite');
  const st = tx.objectStore('handgriffe');
  const da = Boolean(await fertig(st.get(nr)));
  st.delete(nr);
  await abgeschlossen(tx);
  return da;
});

export const vormerkDa = (nr) => vormerkMit(async (db) => Boolean(await fertig(db.transaction('handgriffe').objectStore('handgriffe').get(nr)))).catch(() => false);
export const vormerkLeeren = () => fertig(indexedDB.deleteDatabase(VORMERK));

// Der Vorrat zeigt die Unterhaltung als erledigt (oder wieder offen), damit der Eingang ohne Netz auch nach dem Neuladen stimmt;
// der nächste Schnappschuss des Dienstes ersetzt das.
export const erledigtMarkieren = (id, erledigt) => mit(async (db) => {
  const tx = db.transaction('unterhaltungen', 'readwrite');
  const st = tx.objectStore('unterhaltungen');
  const u = await fertig(st.get(id));
  if (u) st.put({ ...u, erledigt });
  await abgeschlossen(tx);
}).catch(() => {});
