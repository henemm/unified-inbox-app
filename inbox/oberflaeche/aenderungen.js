// Änderungsnotizen (#441): lesen, auswählen und in der Sprache der Seite liefern. Die Liste liegt als /aenderungen.json im Vorrat
// jeder Version (inbox/aenderungen.py); die der wartenden Version steht im Vorrat des wartenden Workers, nicht im laufenden.
// Rein rechnende Teile (`seit`, `fuerAnzeige`, `fassung`) kennen weder Seite noch Netz.

const liste = async (antwort) => {
  try {
    const daten = await antwort.json();
    return Array.isArray(daten) ? daten.filter((e) => e && Number.isInteger(e.nr)) : [];
  } catch {
    return [];
  }
};

// Notizen der laufenden Version: einmal beim Start gelesen und gemerkt. Ohne steuernden Worker (erster Besuch) käme sonst
// ein späterer Abruf schon vom neuen Dienst und die „laufende“ Liste wäre die wartende. Ohne Antwort leer, dann erneut versuchen.
let gemerkt = null;
export const laufende = () => {
  if (!gemerkt) gemerkt = fetch('/aenderungen.json').then(liste, () => []).then((l) => { if (!l.length) gemerkt = null; return l; });
  return gemerkt;
};

// Notizen einer wartenden Version, gelesen aus deren eigenem Vorrat (`huelle-<Kennung>`).
export const wartende = (kennung) => caches.match('/aenderungen.json', { cacheName: 'huelle-' + kennung })
  .then((antwort) => (antwort ? liste(antwort) : []), () => []);

export const hoechste = (eintraege) => eintraege.reduce((m, e) => Math.max(m, e.nr), 0);

// Was zwischen laufender und wartender Version neu ist, neueste zuerst. Kennt die laufende Liste niemand (nicht lesbar),
// zählt nur der neueste Eintrag der wartenden: lieber zu wenig als eine Liste der ganzen Geschichte.
export function seit(laufend, wartend) {
  const von = hoechste(laufend);
  const neu = wartend.filter((e) => e.nr > von).sort((a, b) => b.nr - a.nr);
  return von ? neu : neu.slice(0, 1);
}

// Rein Technisches („intern“) steht nur allein, nie neben echten Neuerungen.
export function fuerAnzeige(eintraege) {
  const echte = eintraege.filter((e) => !e.intern);
  return echte.length ? echte : eintraege.slice(0, 1);
}

// Text und Punkte eines Eintrags in der Sprache der Seite (sonst Deutsch).
export function fassung(eintrag, sprache) {
  const f = (sprache || '').toLowerCase().startsWith('en') ? eintrag.en : eintrag.de;
  const g = f && f.satz ? f : eintrag.de || { satz: '', punkte: [] };
  return { satz: g.satz || '', punkte: Array.isArray(g.punkte) ? g.punkte : [] };
}
