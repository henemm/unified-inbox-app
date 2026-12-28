// Entwurf #521: feste Ansichten mit erfundenen Daten, Gestaltung aus der app.css der App. Aufruf: schirm.html?s=<name>
const svg = (p) => `<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${p}</svg>`;
const B = {
  inbox: '<path d="M3.5 13.5 6 5h12l2.5 8.5V19H3.5z"/><path d="M3.5 13.5h5l1.2 2.3h4.6l1.2-2.3h5"/>',
  vorgaenge: '<path d="M12 3.5 20.5 12 12 20.5 3.5 12z"/><path d="M12 8.5 15.5 12 12 15.5 8.5 12z"/>',
  termine: '<rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
  personen: '<circle cx="12" cy="8.5" r="3.8"/><path d="M4.5 20c.8-4 3.8-6 7.5-6s6.7 2 7.5 6"/>',
  suche: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 5 5"/>',
  setup: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2.3"/><circle cx="9" cy="17" r="2.3"/>',
  quellen: '<path d="M12 4v10M8 10.5l4 4 4-4"/><path d="M4 15v4.5h16V15"/>',
  gruppen: '<circle cx="9" cy="9" r="3.2"/><path d="M3 19c.6-3.3 3-5 6-5s5.4 1.7 6 5"/><path d="M15.5 6.2a3 3 0 0 1 0 5.8M17.5 14.4c2 .6 3.200 2.200 3.600 4.600"/>',
  antworten: '<path d="M10 6 4 11.500l6 5.500"/><path d="M4.500 11.500H14c4 0 6 2.500 6 6.500"/>',
  gelernt: '<path d="M4 6.500 12 3l8 3.500L12 10z"/><path d="M7 8.500V14c0 1.500 2.200 3 5 3s5-1.500 5-3V8.500M20 6.500V13"/>',
  glocke: '<path d="M6 16.500V11a6 6 0 0 1 12 0v5.500l1.500 1.500h-15z"/><path d="M10 20.500h4"/>',
  claude: '<path d="M12 3.500v17M3.500 12h17M6 6l12 12M18 6 6 18"/>',
  geraet: '<rect x="7" y="3" width="10" height="18" rx="2.500"/><path d="M11 18h2"/>',
  installieren: '<rect x="4" y="4" width="16" height="16" rx="4"/><path d="M12 8v8M8 12h8"/>',
  neu: '<path d="M12 3.500 14 9.500l6 .200-4.800 3.700 1.700 6L12 16l-4.900 3.400 1.700-6L4 9.700l6-.200z"/>',
  raus: '<path d="M14 4H5v16h9M10 12h10M16.500 8.500 20 12l-3.500 3.500"/>',
};
const zeile = (bild, titel, text, marke = '', jetzt = '') => `<a href="#"${jetzt === bild ? ' aria-current="page"' : ''}>${svg(B[bild])}<span class="t"><b>${titel}</b><small>${text}</small></span>${marke}<span class="pfeil">›</span></a>`;
const schalter = (text, an) => `<button type="button" class="schalter" role="switch" aria-checked="${an}"><span>${text}</span><span class="regler"></span></button>`;
const karte = (...k) => `<div class="karte">${k.join('')}</div>`;
const h2 = (x) => `<h2>${x}</h2>`;
const rot = (x) => `<span class="marke rot">${x}</span>`;
const gelb = (x) => `<span class="marke">${x}</span>`;
const gruen = (x) => `<span class="marke gruen">${x}</span>`;
const q = zeile.bind(null, 'quellen', 'Quellen', 'iMessage ohne Verbindung', rot('1 gestört'));
const g = zeile.bind(null, 'gruppen', 'Gruppen', '8 von 16 eingelesen', gelb('3 neu'));

const uebersicht = (jetzt) => h2('Nachrichten') + `<div class="zeilen">${q(jetzt)}${g(jetzt)}
  ${zeile('antworten', 'Antworten', 'Claude bereitet Antworten vor')}${zeile('gelernt', 'Gelernt', '4 Regeln wirken · 93 % richtig sortiert')}</div>`
  + h2('Zugang und Geräte') + `<div class="zeilen">${zeile('glocke', 'Mitteilungen', 'Auf diesem Gerät an')}
  ${zeile('claude', 'Zugänge von Claude', '2 verbunden · zuletzt heute, 07:41')}${zeile('geraet', 'Geräte', '3 angemeldet')}</div>`
  + h2('Diese App') + `<div class="zeilen">${zeile('installieren', 'Als App installieren', 'Mit Symbol auf dem Startbildschirm')}
  ${zeile('neu', 'Was ist neu', 'Zuletzt am 28. Dezember')}${zeile('raus', 'Abmelden', 'Nur dieses Gerät').replace('<span class="pfeil">›</span>', '')}</div>
  <div class="unten">Version Kerzen-Hütte · aktuell<button type="button" class="knopf">Auf Neueres prüfen</button></div>`;

const quelle = (n, txt, claude, marke = '', grund = '') => karte(`<p class="titelzeile"><b>${n}</b>${marke}</p><small>${txt}</small>${grund ? `<p class="grundzeile">${grund}</p>` : ''}`, schalter('Nicht für Claude', claude));
const quellen = () => quelle('iMessage', 'Seit 3 Stunden keine Verbindung', false, rot('gestört'), 'Der iMac meldet sich nicht mehr. Bitte prüfen, ob er eingeschaltet und im privaten Netz erreichbar ist und das Programm läuft.')
  + quelle('Mail privat', 'Zuletzt abgerufen vor 4 Minuten', false, gruen('läuft')) + quelle('Mail Büro', 'Zuletzt abgerufen vor 4 Minuten', false, gruen('läuft'))
  + quelle('Mail Beirat', 'Zuletzt abgerufen vor 4 Minuten', true, gruen('läuft')) + quelle('WhatsApp', 'Zuletzt abgerufen vor 1 Minute', false, gruen('läuft'));

const offen = (n, kopf, mit) => karte(`<p><b>${n}</b> ${gelb('noch nicht entschieden')}</p><small>${kopf}</small><small>${mit}</small>`, '<div class="knoepfe"><button class="knopf haupt">Einlesen</button><button class="knopf">Nicht einlesen</button></div>');
const fest = (n, txt, an) => `<div class="z"><span class="t"><b>${n}</b><small>${txt}</small></span>${schalter('', an)}</div>`;
const gruppen = () => h2('Noch nicht entschieden · 3') + offen('Laufgruppe Dienstag', 'WhatsApp · 12 Personen · zuletzt heute', 'mit Ida Sommer, Jonas Albrecht, Lena Brandt und 8 weiteren')
  + offen('Elternabend 3b', 'Signal · 24 Personen · zuletzt gestern', 'mit Mehmet Yilmaz, Ruth Hansen, Tom Berger und 20 weiteren')
  + h2('Entschieden · 13') + `<div class="zeilen">${fest('Baustelle Lindenhof', 'WhatsApp · 6 Personen · zuletzt heute', true)}${fest('Chor Lindenau', 'Signal · 31 Personen · zuletzt Freitag', true)}
  ${fest('Familie Sommer', 'WhatsApp · 5 Personen · zuletzt heute', true)}${fest('Flohmarkt Lindenau', 'WhatsApp · 140 Personen · zuletzt heute', false)}${fest('Fußball Tippspiel', 'WhatsApp · 18 Personen · zuletzt 12. Dez.', false)}</div>`;

const antworten = () => karte(schalter('Claude bereitet Antworten vor', true), '<p class="klein leise" style="margin-top:8px">Jeden Morgen für Mails, die auf dich warten. Gesendet wird nur durch deinen Tipp.</p>')
  + h2('Senden') + karte('<p><b>Mail privat</b> · Senden eingerichtet</p><p><b>Mail Büro</b> · Senden eingerichtet</p><p><b>Mail Beirat</b> · nur lesen</p><a class="weg" href="#">Senden einrichten</a>')
  + h2('Dein Stil allgemein') + karte('<small>Für neue Kontakte</small><p><b>Sie · „Hallo“ · „Viele Grüße“ · mittel · Deutsch</b></p><button class="knopf" style="color:var(--ac)">Ändern</button><p style="margin-top:12px"><small>Unterschrift</small><b>Robin Keller</b></p><button class="knopf" style="color:var(--ac)">Ändern</button>')
  + h2('Ausgang') + karte('<p><b>Jonas Albrecht</b> · Baubesprechung am Montag</p><small>gestern 17:36 · Mail Büro</small><small>Entwurf von Claude, unverändert gesendet</small><a class="weg" href="#">Ganzen Ausgang ansehen</a>');

const mitteilungen = () => karte(schalter('Mitteilungen auf diesem Gerät', true), '<p class="klein leise" style="margin-top:8px">Dieses Gerät bekommt Signale. Du kannst es jederzeit ausschalten.</p><button class="knopf">Probe senden</button>')
  + h2('Wann') + karte(schalter('Überblick des Tages ist fertig', true), schalter('Eine ausgewählte Person hat geschrieben', true), schalter('Eine Quelle fällt länger aus', true),
    '<p class="klein leise" style="margin-top:8px">Wen, wählst du an der Person („sofort melden“); Vorgabe: niemand. Mitteilungen nennen keinen Namen und keinen Nachrichtentext. Neue Gruppen und Termine melden sich nicht; neue Gruppen siehst du unter „Gruppen“.</p>');

const zugaenge = () => karte('<p><b>Claude App (Handy)</b></p><small>Letzter Zugriff heute, 07:41</small><div class="knoepfe"><button class="knopf">Leseprotokoll</button><button class="knopf">Widerrufen</button></div>')
  + karte('<p><b>Claude Code (Rechner)</b></p><small>Letzter Zugriff gestern, 18:12</small><div class="knoepfe"><button class="knopf">Leseprotokoll</button><button class="knopf">Widerrufen</button></div>')
  + karte('<a class="weg" href="#">Claude verbinden</a>');
const p = (t, z, u) => `<div class="p"><div class="titelzeile"><b>${t}</b><small>${z}</small></div><small>${u}</small></div>`;
const blatt = () => `<div class="dunkel"></div><div class="blatt"><h2>Leseprotokoll</h2><small class="leise">Claude App (Handy) · letzte 90 Tage</small><button class="zu">×</button>
  <h3>Heute</h3>${p('Hat 3 Unterhaltungen gelesen', '07:41', 'Hotel Lindenhof – Buchung · Frau Beispiel · Team Probe')}${p('Hat gesucht und 12 Nachrichten gelesen', '07:40', 'Suche „Rechnung Dezember“')}
  <h3>Gestern</h3>${p('Hat eine Einschätzung gesetzt ' + gelb('schrieb'), '18:12', 'Rechnung Dezember (Frau Beispiel) → wichtig')}${p('Hat 2 Unterhaltungen gelesen', '18:09', 'Termin am Montag · Neue Unterlagen')}</div>`;

const geraete = () => h2('Dieses Gerät') + karte('<p><b>iPhone</b></p><small>Vorrat: letzte 30 Tage, 1204 Nachrichten</small><small>Speicher: dauerhaft</small><button class="knopf" style="margin-top:10px">Vorrat löschen</button>')
  + h2('Andere Geräte') + karte('<p><b>MacBook</b></p><small>Zuletzt gestern</small><button class="knopf">Entziehen</button>') + karte('<p><b>iPad</b></p><small>Zuletzt Mittwoch</small><button class="knopf">Entziehen</button>')
  + karte('<button class="knopf">Gerät hinzufügen</button>');

const n = (w, d, s, pkt = [], l = '') => `<li><div class="titelzeile"><b>${w}</b><small>${d} ${l}</small></div><p>${s}</p>${pkt.length ? `<ul>${pkt.map((x) => `<li style="border:0;margin:0;padding:0">${x}</li>`).join('')}</ul>` : ''}</li>`;
const neu = () => karte(`<ul class="neu-liste">${n('28. Dezember', '', 'Am Vorgang siehst du jetzt, was vereinbart und was noch offen ist.', ['Unter „Vereinbart“ stehen Beträge, Termine und Zusagen.', 'Unter „Offen“ steht, worauf noch jemand antworten muss.'], gruen('läuft · Kerzen-Hütte'))}
  ${n('27. Dezember', '', 'Die Suche findet jetzt auch Anhänge nach ihrem Namen.')}${n('27. Dezember', '', 'Die Web-App verlässt „Ohne Netz“ von selbst, sobald die Verbindung wieder da ist.')}</ul><a class="weg" href="#">Ältere anzeigen</a>`);

const seite = (titel, inhalt) => `<main class="personen-seite"><a class="zurueck" href="#">‹ Setup</a><h1>${titel}</h1><div class="einstellungen-inhalt">${inhalt}</div></main>`;
const haupt = (inhalt) => `<main class="personen-seite"><h1>Setup</h1><div class="einstellungen-inhalt">${inhalt}</div></main>`;
const S = {
  a: () => haupt(uebersicht()),
  b: () => haupt(h2('Nachrichten') + `<div class="zeilen">${q()}${g()}</div><div class="rest"></div>`),
  quellen: () => seite('Quellen', quellen()), gruppen: () => seite('Gruppen', gruppen()), antworten: () => seite('Antworten', antworten()),
  mitteilungen: () => seite('Mitteilungen', mitteilungen()), zugaenge: () => seite('Zugänge von Claude', zugaenge()), protokoll: () => seite('Zugänge von Claude', zugaenge()) + blatt(),
  geraete: () => seite('Geräte', geraete()), neu: () => seite('Was ist neu', neu()),
  rechner: () => `<main class="personen-seite zwei"><div><h1>Setup</h1><div class="einstellungen-inhalt">${uebersicht('quellen')}</div></div><div class="rechts"><h1>Quellen</h1><div class="einstellungen-inhalt">${quellen()}</div></div></main>`,
};
const nav = [['inbox', 'Inbox'], ['vorgaenge', 'Vorgänge'], ['termine', 'Meets'], ['personen', 'People'], ['suche', 'Suche']].map(([b, x]) => `<a href="#/">${svg(B[b])}<span>${x}</span></a>`).join('')
  + `<a href="#/einstellungen" aria-current="page">${svg(B.setup)}<span>Setup</span><b class="zahl">1</b></a>`;
document.getElementById('app').innerHTML = S[new URLSearchParams(location.search).get('s') || 'a']() + `<nav>${nav}</nav><header><a class="kopf-setup" href="#" aria-current="page">${svg(B.setup)}<b class="zahl">1</b></a></header>`;
