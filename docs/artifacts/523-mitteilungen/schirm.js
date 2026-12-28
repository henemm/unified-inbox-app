// Entwurf #523: feste Ansichten mit erfundenen Daten, Gestaltung aus der app.css der App und den Bausteinen des Entwurfs
// #521 (Setup als Übersicht mit Unterseiten). Aufruf: schirm.html?s=<name>
const svg = (p, g = 24) => `<svg viewBox="0 0 24 24" width="${g}" height="${g}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${p}</svg>`;
const B = {
  inbox: '<path d="M3.5 13.5 6 5h12l2.5 8.5V19H3.5z"/><path d="M3.5 13.5h5l1.2 2.3h4.6l1.2-2.3h5"/>',
  vorgaenge: '<path d="M12 3.5 20.5 12 12 20.5 3.5 12z"/><path d="M12 8.5 15.5 12 12 15.5 8.5 12z"/>',
  termine: '<rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
  personen: '<circle cx="12" cy="8.5" r="3.8"/><path d="M4.5 20c.8-4 3.8-6 7.5-6s6.7 2 7.5 6"/>',
  suche: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 5 5"/>',
  setup: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2.3"/><circle cx="9" cy="17" r="2.3"/>',
  glocke: '<path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 1.5h-15z"/><path d="M10 20.5h4"/>',
};
const schalter = (text, an, unter = '') => `<button type="button" class="schalter" role="switch" aria-checked="${an}"><span>${text}${unter ? `<small>${unter}</small>` : ''}</span><span class="regler"></span></button>`;
const karte = (...k) => `<div class="karte">${k.join('')}</div>`;
const h2 = (x) => `<h2>${x}</h2>`;
const klein = (x) => `<p class="hinweis-klein">${x}</p>`;
const seite = (titel, inhalt) => `<main class="personen-seite"><a class="zurueck" href="#">‹ Setup</a><h1>${titel}</h1><div class="einstellungen-inhalt">${inhalt}</div></main>`;
const geraet = (an) => karte(schalter('Mitteilungen auf diesem Gerät', an),
  klein(an ? 'Dieses Gerät bekommt Mitteilungen. Du kannst es jederzeit ausschalten.' : 'Aus. Beim Einschalten fragt das Gerät einmal, ob die Inbox Mitteilungen schicken darf.'),
  an ? '<button class="knopf">Probe senden</button>' : '');

// ---- Inbox im Hintergrund -------------------------------------------------------------------------------------------
const eintrag = (kanal, name, zeit, text, marke) => `<div class="eintrag"><span class="kanal">${kanal}</span><div class="t"><div class="kopf"><b>${name}</b><small>${zeit}</small></div><p>${text}</p>${marke ? `<span class="marke">${marke}</span>` : ''}</div></div>`;
const inbox = () => `<main><h1>Inbox</h1><div class="abschnitt"><span>Braucht dich</span><span>3</span></div><div class="liste">
  ${eintrag('Mail', 'Hotel Lindenhof', '09:12', '„Können Sie uns die Anreise bis Freitag bestätigen?“', 'wartet auf dich')}
  ${eintrag('WA', 'Frau Beispiel', '08:47', '„Passt dir Donnerstag für die Unterlagen?“', 'wartet auf dich')}
  ${eintrag('Mail', 'Team Probe', 'gestern', '„Die Zahlen für das Angebot hängen an.“', 'wartet auf dich')}</div>
  <div class="abschnitt"><span>Übrige</span><span>12</span></div><div class="liste">
  ${eintrag('Sig', 'Jonas Muster', 'gestern', '„Danke, ist angekommen.“', '')}</div></main>`;
const angebot = () => `<div id="angebot">${svg(B.glocke, 22)}<div><b>Bescheid geben, wenn etwas auf dich wartet?</b>
  <small>Eine Mitteilung bei wichtigen Nachrichten und morgens ein kurzer Blick auf den Tag. Nachts bleibt es still.</small>
  <div class="knoepfe"><button class="knopf">Später</button><button class="knopf haupt">Einschalten</button></div></div></div>`;
const systemfrage = () => `<div class="dunkel"></div><div class="systemfrage"><div class="f"><b>„Inbox“ möchte dir Mitteilungen senden</b>
  <small>Mitteilungen können Hinweise, Töne und Kennzeichen enthalten. Du kannst das in den Einstellungen ändern.</small></div>
  <div class="k"><span>Nicht erlauben</span><span>Erlauben</span></div></div>`;

// ---- Sperrbildschirm --------------------------------------------------------------------------------------------------
const mt = (zeit, titel, text) => `<div class="mt"><img src="../../../inbox/oberflaeche/symbol-192.png" alt=""><div class="t"><div class="kopf"><b>${titel}</b><small>${zeit}</small></div>${text}</div></div>`;
const sperr = (uhr, ...m) => `<div class="sperr"><div class="datum">Dienstag, 29. Dezember</div><div class="uhr">${uhr}</div>${m.join('')}</div>`;
const sperrA = () => sperr('9:31',
  mt('jetzt', 'Termin um 10:00', 'Mit 2 Personen von außen. Tippen: woher der Termin kommt und was ihr zuletzt hattet.'),
  mt('vor 40 Min.', 'Wichtige Nachricht', 'Eine Nachricht wartet auf deine Antwort.'),
  mt('7:30', 'Dein Tag', '3 Termine · 2 Vorgänge bei dir · 1-mal nachfassen. Dazu 2 wichtige Nachrichten aus der Nacht.'));
const sperrB = () => sperr('9:31',
  mt('jetzt', 'Termin in 30 Minuten', 'Ein Termin beginnt um 10:00.'),
  mt('vor 5 Min.', 'Neue Nachricht', 'Eine neue Nachricht auf WhatsApp.'),
  mt('vor 12 Min.', 'Neue Nachricht', 'Eine neue Nachricht per Mail.'),
  mt('vor 20 Min.', 'Vorgang bei dir', 'Ein Vorgang wartet jetzt auf dich.'),
  mt('vor 40 Min.', 'Wichtige Nachricht', 'Eine Nachricht wartet auf deine Antwort.'),
  mt('vor 44 Min.', 'Neue Nachricht', 'Eine neue Nachricht auf iMessage.'),
  mt('8:30', 'Termin in 30 Minuten', 'Ein Termin beginnt um 9:00.'),
  mt('7:40', 'Überblick ist fertig', 'Der Überblick des Tages ist fertig.'),
  mt('7:30', 'Nachfassen fällig', 'Bei einem Vorgang ist Nachfassen fällig.'));

// ---- Unterseite Mitteilungen (Ort aus #521: Setup › Zugang und Geräte › Mitteilungen) -------------------------------
const einstellungenA = () => seite('Mitteilungen', geraet(true) + h2('Wann') + karte(
  schalter('Wichtige Nachricht wartet auf dich', true, 'Was Claude als wichtig einstuft, und Personen mit „Sofort melden“'),
  schalter('Morgens: dein Tag', true, 'Um 7:30: Termine, Vorgänge bei dir, Nachfassen'),
  schalter('Termin mit Personen von außen', true, '30 Minuten vorher'),
  schalter('Eine Quelle fällt aus', true, 'Länger als 30 Minuten ohne Verbindung'),
  klein('Nachts zwischen 21:30 und 7:00 bleibt es still; was dann anfällt, kommt morgens gesammelt. Mitteilungen nennen keinen Namen und keinen Nachrichtentext.')));
const einstellungenB = () => seite('Mitteilungen', geraet(true) + h2('Wann') + karte(
  schalter('Neue Nachricht von einer Person', true), schalter('Wichtige Nachricht', true), schalter('Ein Vorgang wartet auf dich', true),
  schalter('Nachfassen fällig', true), schalter('Jeder Termin, 30 Minuten vorher', true), schalter('Überblick des Tages ist fertig', true),
  schalter('Eine Quelle fällt aus', true))
  + h2('Ruhezeit') + karte('<div class="ruhe">von <input value="21:30"> bis <input value="07:00"></div>',
  klein('Was in der Ruhezeit anfällt, kommt an ihrem Ende. Beide Felder leer: keine Ruhezeit. Mitteilungen nennen keinen Namen und keinen Nachrichtentext.')));

const nav = (aktiv = 0) => `<nav>${[['inbox', 'Inbox'], ['vorgaenge', 'Vorgänge'], ['termine', 'Meets'], ['personen', 'People'], ['suche', 'Suche']]
  .map(([b, x], i) => `<a href="#/"${i === aktiv ? ' aria-current="page"' : ''}>${svg(B[b])}<span>${x}</span></a>`).join('')}</nav>
  <header><a class="kopf-setup" href="#">${svg(B.setup)}</a></header>`;
const S = {
  angebot: () => inbox() + angebot() + nav(),
  frage: () => inbox() + nav() + systemfrage(),
  'sperr-a': () => sperrA(),
  'sperr-b': () => sperrB(),
  'einst-a': () => einstellungenA() + nav(-1),
  'einst-b': () => einstellungenB() + nav(-1),
};
const name = new URLSearchParams(location.search).get('s') || 'angebot';
if (name.startsWith('sperr')) document.body.classList.remove('rahmen');
document.getElementById('app').innerHTML = S[name]();
