// Höhe und Tastatur (#442, PWA-08; Vorbilder: Paula paula/web/app.js, Frieda engine/vorlage.html, Kotoba client/src/viewport.js).
// Auf dem iPhone bleibt die Fensterhöhe der installierten App nach dem Schließen der Tastatur manchmal zu klein stehen:
// Alles fest Untere schwebt dann mitten im Bild. Gemessen wird die Unterkante eines unsichtbaren festen Ankers statt
// innerHeight; gemerkt wird die größte je Breite (die Breite trennt Hoch- und Querformat). Ergebnis als CSS-Variablen
// auf <html>:
//   --hoehe-fehlt  Fehlbetrag der Fensterhöhe in px (0 mit offener Tastatur und überall außer in der iPhone-App);
//                  feste Teile unten rücken um ihn nach unten: bottom: calc(… - var(--hoehe-fehlt, 0px)).
//   --tastatur     Höhe der offenen Bildschirmtastatur in px, sonst 0 (für #477: Speichern bleibt sichtbar).
// Für Code: tastatur() liefert { offen, hoehe }; bei jeder Änderung geht das Ereignis „tastatur“ an window (detail wie tastatur()).
// Ein zu kleiner Messwert schadet nicht (das Maximum übergeht ihn), 0 ist keine Messung.
// Der Fehlbetrag wird nur auf dem iPhone in der installierten App ausgeglichen: Wo ein Fenster bei gleicher Breite
// niedriger werden darf (Computer, iPad mit Fenstern, Android im geteilten Bild), hielte die Abhilfe das für den Fehler.

const FELD = 'textarea, select, input:not([type=checkbox],[type=radio],[type=button],[type=submit],[type=reset],[type=range],[type=color],[type=file])';
let stand = { offen: false, hoehe: 0 };

export const tastatur = () => ({ ...stand });

export function iphoneApp() {
  return navigator.standalone === true && /iPhone|iPod/.test(navigator.userAgent);
}

function tippt() {
  const e = document.activeElement;
  return !!e && (e.isContentEditable || e.matches(FELD));
}

export function starten() {
  const nurApp = iphoneApp();
  const anker = document.createElement('div');
  const hoechste = new Map();   // Breite in px -> größte gesehene Unterkante
  anker.setAttribute('aria-hidden', 'true');
  anker.setAttribute('data-hoehe-anker', '');
  anker.style.cssText = 'position:fixed;left:0;bottom:0;width:1px;height:0;visibility:hidden;pointer-events:none';
  document.body.append(anker);
  const wurzel = document.documentElement.style;
  const setzen = (name, px) => { px = px > 1 ? Math.round(px) : 0; wurzel.setProperty(name, px + 'px'); return px; };

  const messen = () => {
    const breite = innerWidth, unten = anker.getBoundingClientRect().bottom;
    if (!breite || !unten) return;   // im Hintergrund kann 0 kommen, das ist keine Messung
    const max = Math.max(hoechste.get(breite) || 0, unten);
    hoechste.set(breite, max);
    const schreibt = tippt();
    setzen('--hoehe-fehlt', nurApp && !schreibt ? max - unten : 0);
    // Tastatur: Verlust gegenüber der größten Höhe; wo das Fenster nicht schrumpft (iOS im Browser), zeigt der sichtbare Bereich sie.
    const vv = window.visualViewport;
    const sichtbar = vv ? innerHeight - vv.height - vv.offsetTop : 0;
    const hoehe = schreibt ? setzen('--tastatur', Math.max(max - unten, sichtbar)) : setzen('--tastatur', 0);
    if (hoehe !== stand.hoehe || (hoehe > 0) !== stand.offen) {
      stand = { offen: hoehe > 0, hoehe };
      dispatchEvent(new CustomEvent('tastatur', { detail: tastatur() }));
    }
  };
  messen();
  for (const ev of ['resize', 'orientationchange', 'pageshow', 'focusin']) addEventListener(ev, messen);
  // Beim Verlassen eines Felds erst messen, wenn der Fokus angekommen ist und die Tastatur zu
  addEventListener('focusout', () => { setTimeout(messen, 50); setTimeout(messen, 400); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) messen(); });
  window.visualViewport?.addEventListener('resize', messen);
  window.visualViewport?.addEventListener('scroll', messen);
}
