// Eingriffe für die Entwurfsbilder #547: setzen, was es noch nicht gibt, mit den Klassen und Farben der App. Erfundene Daten.
const m = (tag, k, ...t) => { const x = document.createElement(tag); if (k) x.className = k; x.append(...t); return x; };
const warte = (ms) => new Promise((r) => setTimeout(r, ms));
const zeilen = (name) => [...document.querySelectorAll('li[data-unterhaltung]')].filter((li) => li.querySelector('.karte-name')?.textContent === name);
const dienstVon = (li) => li.querySelector('.dienst').dataset.dienst;
const stil = document.createElement('style');
stil.textContent = `
.e547-frage { margin: 12px 0; padding: 14px 16px; }
.e547-frage p { margin: 0 0 4px; line-height: 1.4; }
.e547-frage small { display: block; color: var(--mu); font-size: 14px; margin-bottom: 10px; }
.e547-frage .e547-knoepfe { display: flex; gap: 8px; } .e547-frage .e547-knoepfe button { margin: 0; }
.e547-zeile { margin: 4px 0 0; font-size: 14px; color: var(--mu); }
.e547-zeile a { color: var(--gr, #1f6b57); font-weight: 600; text-decoration: none; }
.e547-stapel { display: flex; flex-direction: column; gap: 4px; }
.e547-wer { margin: 2px 0 0; font-size: 14px; color: var(--mu); }
.e547-titel { text-decoration: underline; text-underline-offset: 3px; }
`;
document.head.append(stil);

// A: Frage im geöffneten Eintrag, Liste bleibt bis zur Antwort, wie sie ist.
async function personA() {
  const [wa] = zeilen('Mehmet Yilmaz').filter((li) => dienstVon(li) === 'whatsapp');
  wa.querySelector('a.eine-karte').click();
  await warte(900);
  const kopf = document.querySelector('.unterhaltung .kopf-unterhaltung');
  const ja = m('button', 'knapp voll', 'Ja'); ja.type = 'button';
  const nein = m('button', 'knapp', 'Nein'); nein.type = 'button';
  kopf.after(m('section', 'karte e547-frage',
    m('p', '', m('b', '', 'Mehmet Yilmaz schreibt dir auch per E-Mail. Dieselbe Person?')),
    m('small', '', '✦ Gleicher Name, und seine Mail-Signatur nennt diese Nummer.'),
    m('div', 'e547-knoepfe', ja, nein)));
}

// B: Hinweis in beiden Zeilen der Liste, Zusammenführen mit einem Tipp dort.
function hinweisB() {
  for (const li of zeilen('Mehmet Yilmaz')) {
    const anders = dienstVon(li) === 'mail' ? 'WhatsApp' : 'E-Mail';
    const a = m('a', '', 'Zusammenführen'); a.href = '#';
    li.querySelector('.karte-inhalt').append(m('p', 'e547-zeile', `Auch per ${anders}, dieselbe Person? · `, a));
  }
}

// C: eine Zeile je Vorgang mit allen Dienst-Zeichen; die übrigen Zeilen des Vorgangs gehen darin auf.
function vorgangC() {
  const mehmet = zeilen('Mehmet Yilmaz');
  const [wa] = mehmet.filter((li) => dienstVon(li) === 'whatsapp');
  const [mail] = mehmet.filter((li) => dienstVon(li) === 'mail');
  const [jonas] = zeilen('Jonas Albrecht');
  const zeichen = wa.querySelector('.karte-zeichen');
  zeichen.classList.add('e547-stapel');
  zeichen.append(mail.querySelector('.dienst').cloneNode(true));
  const braucht = mail.querySelector('.hinweis');
  const name = wa.querySelector('.karte-name');
  name.replaceChildren(m('span', 'e547-titel', 'Umbau Lindenhof'));
  if (braucht) name.after(braucht.cloneNode(true));
  wa.querySelector('.kurz').before(m('p', 'e547-wer', 'Mehmet Y., Jonas A. · 3 Unterhaltungen'));
  wa.querySelector('.kurz').prepend('Mehmet Y.: ');
  mail.remove();
  jonas.remove();
}
