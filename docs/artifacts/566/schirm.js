// Entwurf #566 (mit #565): Vorgangsseite in zwei Varianten, alle Daten erfunden.
// Aufruf: schirm.html?v=a|b&z=seite|belege|original|mehr|fussnote|punkt
const q = new URLSearchParams(location.search);
const V = q.get('v') || 'a';
const Z = q.get('z') || 'seite';

// Belege: wer, Kanal (Zeichen, Wort), Zeit, Claudes Auszug, Original (gekürzt)
const B = [
  ['Jonas Albrecht', 'i', 'iMessage', 'gestern 08:05', 'Jonas bestätigt den Auftrag für den Dachstuhl.',
    'Moin! Hab mit dem Chef gesprochen, der Dachstuhl ist fest eingeplant. Auftrag ist bestätigt, die Bestätigung kommt noch per Mail.'],
  ['Jonas Albrecht', 'i', 'iMessage', '20. Dez. 16:15', 'Jonas fragt nach der Farbe der Dachfenster.',
    'Eine Sache noch: Welche Farbe sollen die Dachfenster außen haben? Anthrazit oder Weiß? Ich müsste das bis Mittwoch bestellen, sonst wird es knapp mit Januar.'],
  ['Mira Kessler', '@', 'E-Mail', '19. Dez. 09:41', 'Die Statik ist freigegeben.',
    'Guten Tag, anbei die geprüfte Statik für den Dachausbau. Aus meiner Sicht ist alles freigegeben, Sie können beauftragen.'],
  ['Albrecht Holzbau', '@', 'E-Mail', '17. Dez. 06:00', 'Das Holz für den Dachstuhl kommt am Do. 7.1.',
    'Sehr geehrte Damen und Herren, die Lieferung des Konstruktionsholzes ist für Donnerstag, 7. Januar, ab 7 Uhr eingeplant.'],
  ['dir', 'i', 'iMessage', '16. Dez. 18:24', 'Du sagst die Farbe der Dachfenster bis Mittwoch zu.',
    'Mach ich, ich schick dir die Farbe bis Mittwoch per Mail.'],
  ['Jonas Albrecht', 'S', 'Signal', '15. Dez. 18:26', 'Offen, wer das Gerüst nach dem Dach abbaut.',
    'Wer baut eigentlich das Gerüst ab, wenn wir fertig sind? Wir nicht, oder?'],
  ['Albrecht Holzbau', '@', 'E-Mail', '15. Dez. 18:20', 'Angebot über den Dachausbau angenommen.', 'Vielen Dank für Ihre Zusage zu unserem Angebot.'],
  ['Jonas Albrecht', 'S', 'Signal', '12. Dez. 10:02', 'Termin für die Besichtigung steht.', 'Passt Samstag 10 Uhr für die Besichtigung?'],
  ['Albrecht Holzbau', '@', 'E-Mail', '9. Dez. 14:30', 'Muster der Dachfenster liegen in der Werkstatt.', 'Die Muster können Sie jederzeit bei uns ansehen.'],
  ['Albrecht Holzbau', '@', 'E-Mail', '3. Dez. 11:12', 'Rechnung für die Anzahlung ist da.', 'Anbei die Rechnung über die Anzahlung.'],
];

const hoch = (n) => `<a class="beleg fn" href="#"><span>${n}</span></a>`;  // Muster aus der Einordnung (a.beleg span)
const kanal = (b) => `<span class="kanal"><b class="kanalzeichen" aria-hidden="true">${b[1]}</b><span class="kanalwort">${b[2]}</span></span>`;
const mehr = (eintraege, offen = false, cls = 'klein') =>
  `<details class="mehr ${cls}"${offen ? ' open' : ''}><summary aria-label="Mehr">⋯</summary><div>${eintraege.map((e) => `<button type="button">${e}</button>`).join('')}</div></details>`;

function kopf() {
  return `<a class="zurueck" href="#">‹ Vorgänge</a>
  <div class="vorgang-kopf"><h1 tabindex="-1">Dachausbau Lindenhof</h1>${mehr(['Umbenennen'], false, '')}</div>
  <div class="zustand-kopf"><p class="klein"><span class="marke zustand-du">Du bist dran · seit 1 Tag</span></p><details class="zustand-menue"><summary>Zustand ändern</summary></details></div>
  <section class="karte naechster"><h2>✦ Nächster Schritt</h2><p>Jonas wartet auf die Farbe der Dachfenster.</p>
  <div class="knoepfe"><button type="button" class="knopf">Ruhen lassen bis …</button></div></section>`;
}

function zeilen(fn) {
  const f = (n) => (fn ? hoch(n) : '');
  return `<div class="akte-inhalt">
  <div class="akte-zeile"><span class="akte-name">Stand</span><div class="akte-wert"><p>Der Dachausbau im Lindenhof ist beauftragt${f(1)}. Jonas Albrecht liefert das Holz am <b>Do. 7.1.</b>${f(4)}, die Statik ist freigegeben${f(3)}. Offen ist nur noch die Farbe der Dachfenster${f(2)}.</p></div></div>
  <div class="akte-zeile"><span class="akte-name">Am Zug</span><div class="akte-wert"><p><b>Du:</b> Farbe der Dachfenster bis Mittwoch nennen${f(5)}.</p></div></div>
  <div class="akte-zeile"><span class="akte-name">Nächster Schritt</span><div class="akte-wert"><p>Muster bei Albrecht Holzbau ansehen${f(9)}.</p></div></div></div>`;
}

const PUNKTE = [
  ['vereinbart', 'Albrecht Holzbau liefert das Holz für den Dachstuhl.', 'zugesagt bis Do., 31.12.', [4]],
  ['vereinbart', 'Du schickst die Farbe der Dachfenster per Mail.', 'zugesagt bis Mi., 30.12.', [2, 5]],
  ['offen', 'Wer das Gerüst nach dem Dach abbaut.', '', [6]],
];

// Variante A: leise Fußzeile unter dem Stand, seltene Handlungen hinter ⋯
function punkteA(art) {
  return PUNKTE.filter((p) => p[0] === art).map((p) => `<li class="punkt-neu"><div><p>${p[1]}</p>
    ${p[2] ? `<p class="punkt-unter"><span class="marke punkt-frist">${p[2]}</span></p>` : ''}</div>
    <button type="button" class="beleg-zahl" aria-label="${p[3].length} Belege">✦ ${p[3].length}</button>${mehr(['Ändern', 'Stimmt nicht'])}</li>`).join('');
}

function zeitleiste(art) {
  const rechts = art === 'a' ? mehr(['Gehört nicht dazu']) : '<span class="pfeil" aria-hidden="true">›</span>';
  return `<section class="zeitleiste-neu"><h2>Zeitleiste · 10 Nachrichten</h2><ul class="vorgang-zeitleiste">${B.slice(0, 5).map((b) =>
    `<li>${kanal(b)}<div><p class="nebenzeile">${b[0]} · ${b[3]}</p><p>${b[4]}</p></div>${rechts}</li>`).join('')}</ul>
    <button type="button" class="knapp weitere">5 ältere zeigen</button></section>`;
}

function frageZeile() {
  return `<form class="frage-kurz"><input type="text" placeholder="✦ Frag Claude zu diesem Vorgang …" aria-label="Frag Claude zu diesem Vorgang"><button type="submit" aria-label="Fragen">↑</button></form>`;
}

function seiteA() {
  const menueOffen = Z === 'mehr';
  return `${kopf()}
  <section class="karte stand"><h2>✦ Stand heute</h2>${zeilen(false)}
    <div class="claude-fuss"><span>✦ Claude · heute 11:43</span><button type="button" class="beleg-zahl">10 Belege</button>
    ${mehr(['Ändern', 'Stimmt nicht · zurück zu Fassung 6', 'Frühere Fassungen (6)'], menueOffen)}</div>
  </section>
  ${frageZeile()}
  <section><h2>✦ Vereinbart</h2><ul class="vorgang-punkte">${punkteA('vereinbart')}</ul></section>
  <section><h2>✦ Offen</h2><ul class="vorgang-punkte">${punkteA('offen')}</ul></section>
  ${zeitleiste('a')}`;
}

// Variante B: Fußnoten im Text; Tipp auf eine Zeile öffnet ihr Blatt mit Belegen und Handlungen; Frage unten wie im Messenger
function punkteB(art) {
  return PUNKTE.filter((p) => p[0] === art).map((p) => `<li class="punkt-neu tippbar"><div><p>${p[1].slice(0, -1)}${p[3].map(hoch).join('')}.</p>
    ${p[2] ? `<p class="punkt-unter"><span class="marke punkt-frist">${p[2]}</span></p>` : ''}</div><span class="pfeil" aria-hidden="true">›</span></li>`).join('');
}

function seiteB() {
  return `${kopf()}
  <section class="karte stand"><div class="stand-kopf"><h2>✦ Stand heute</h2><a href="#" class="fassung-link">Fassung 7 · heute 11:43 ›</a></div>${zeilen(true)}</section>
  <section><h2>✦ Vereinbart</h2><ul class="vorgang-punkte">${punkteB('vereinbart')}</ul></section>
  <section><h2>✦ Offen</h2><ul class="vorgang-punkte">${punkteB('offen')}</ul></section>
  ${zeitleiste('b')}
  <div class="frage-unten">${frageZeile()}</div>`;
}

// Blätter (BED-07): am Handy von unten, am Rechner in der Mitte; Titel links, Schließen rechts
function blatt(titel, inhalt, zurueck = '') {
  return `<div class="dunkel"></div><div class="blatt" role="dialog" aria-label="${titel}">
    ${zurueck ? `<a class="zurueck blatt-zurueck" href="#">‹ ${zurueck}</a>` : ''}
    <div class="blatt-kopf"><h2>${titel}</h2><button type="button" class="zu" aria-label="Schließen">✕</button></div>${inhalt}</div>`;
}

const belegZeile = (b, n) => `<li>${kanal(b)}<div><p class="nebenzeile">${n ? `<b class="nr">${n}</b> ` : ''}${b[0]} · ${b[3]}</p><p>✦ ${b[4]}</p>
  <a class="original-link" href="#">Original zeigen</a></div></li>`;

function blattBelege() {
  return blatt('Worauf sich der Stand stützt', `<p class="klein">10 Nachrichten · Claude hat den Stand heute um 11:43 daraus geschrieben.</p>
    <ul class="vorgang-zeitleiste blatt-liste">${B.slice(0, 6).map((b) => belegZeile(b)).join('')}</ul>`);
}

function blattOriginal(zurueck) {
  const b = B[1];
  return blatt('Original', `<p class="nebenzeile">${kanal(b)} ${b[0]} · ${b[2]} · ${b[3]}</p>
    <div class="original-text"><p>${b[5]}</p></div>
    <p class="klein">✦ Claude fasst zusammen: ${b[4]}</p>
    <div class="knoepfe rechts"><a class="knopf haupt" href="#">In der Unterhaltung öffnen</a></div>`, zurueck);
}

function blattFussnote() {
  const b = B[1];
  return blatt('Beleg 2', `<p class="nebenzeile">${kanal(b)} ${b[0]} · ${b[2]} · ${b[3]}</p>
    <p class="claude-satz">✦ ${b[4]}</p>
    <details class="original-auf"><summary>Original zeigen</summary><div class="original-text"><p>${b[5]}</p></div></details>`);
}

function blattPunkt() {
  return blatt('Zusage', `<p class="claude-satz">Du schickst die Farbe der Dachfenster per Mail.</p>
    <p><span class="marke punkt-frist">zugesagt bis Mi., 30.12.</span></p>
    <h3>Belege</h3><ul class="vorgang-zeitleiste blatt-liste">${belegZeile(B[1], 2)}${belegZeile(B[4], 5)}</ul>
    <p class="klein">Fassung 2 · vorher: „Du schickst die Farbe der Dachfenster.“</p>
    <div class="knoepfe rechts"><button type="button" class="knopf leise">Stimmt nicht</button><button type="button" class="knopf haupt">Ändern</button></div>`);
}

const BLAETTER = { belege: blattBelege, original: () => blattOriginal('Belege'), fussnote: blattFussnote, punkt: blattPunkt };

document.body.dataset.variante = V;
document.getElementById('app').innerHTML = `<main class="geteilt vorgaenge-seite" data-detail="1">${LISTE}<section class="detail">${V === 'a' ? seiteA() : seiteB()}</section></main>${NAV}`
  + (BLAETTER[Z] ? BLAETTER[Z]() : '');
