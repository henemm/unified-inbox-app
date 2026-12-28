// Fänger für Startfehler (#445). Klassisches Skript (defer, läuft vor dem Modul, hält den Seitenaufbau nicht auf): Bricht der Start ab (Syntaxfehler, nicht ladbares
// Modul, Wurf, abgelehntes Versprechen), zeigt die Seite Text und „Neu laden“ statt einer leeren Seite. app.js setzt
// window.__startFertig = true als letzte Anweisung des Starts; Fehler danach bleiben still. Browser-Tests und die Überwachung
// prüfen denselben Merker. Vorbild: frieda-reist engine/vorlage.html (#387, #499), hier ohne Inline-Skript wegen der CSP.
// Texte: aus dem Katalog (/api/texte), solange er erreichbar ist; sonst der feste Rückfall unten (beide Sprachen).
(() => {
  const RUECKFALL = {
    de: { titel: 'Die App konnte nicht starten.', satz: 'Beim Start ist ein Fehler aufgetreten. Lade die Seite neu; hilft das nicht, versuche es später noch einmal.', neu_laden: 'Neu laden' },
    en: { titel: 'The app couldn’t start.', satz: 'Something went wrong while starting. Reload the page; if that doesn’t help, try again later.', neu_laden: 'Reload' },
  };
  const KATALOG_FRIST = 3000;
  window.__startFertig = false;

  function eigener(ereignis) {
    // Fehler fremden Ursprungs (Erweiterungen des Browsers) sind nicht der Start dieser Seite.
    const quelle = ereignis.target && ereignis.target.src ? ereignis.target.src : ereignis.filename;
    return !quelle || quelle.startsWith(location.origin);
  }

  function texteSetzen(box, t) {
    box.querySelector('b').textContent = t.titel;
    box.querySelector('p').textContent = t.satz;
    box.querySelector('button').textContent = t.neu_laden;
  }

  function katalogNachladen(box) {
    const abbruch = new AbortController();
    const uhr = setTimeout(() => abbruch.abort(), KATALOG_FRIST);
    fetch('/api/texte', { signal: abbruch.signal, credentials: 'same-origin' })
      .then((a) => (a.ok ? a.json() : Promise.reject(new Error(String(a.status)))))
      .then((k) => {
        if (k['web.startfehler.titel'] && k['web.startfehler.satz'] && k['web.startfehler.neu_laden']) {
          texteSetzen(box, { titel: k['web.startfehler.titel'], satz: k['web.startfehler.satz'], neu_laden: k['web.startfehler.neu_laden'] });
        }
      })
      .catch(() => {})
      .finally(() => clearTimeout(uhr));
  }

  function melden() {
    try {
      if (window.__startFertig === true || document.getElementById('startfehler')) return;
      const box = document.createElement('div');
      box.id = 'startfehler';
      box.className = 'startfehler';
      box.setAttribute('role', 'alert');
      const titel = document.createElement('b');
      const satz = document.createElement('p');
      const knopf = document.createElement('button');
      knopf.type = 'button';
      knopf.addEventListener('click', () => location.reload());
      box.append(titel, satz, knopf);
      texteSetzen(box, RUECKFALL[(navigator.language || '').toLowerCase().startsWith('de') ? 'de' : 'en']);
      (document.body || document.documentElement).append(box);
      katalogNachladen(box);
    } catch (e) { /* die Meldung selbst darf nie noch einen Fehler auslösen */ }
  }

  // Aufnahmephase: Der Fehler beim Laden eines Moduls trifft das Skript-Element und steigt nicht auf.
  addEventListener('error', (e) => { if (eigener(e)) melden(); }, true);
  addEventListener('unhandledrejection', () => melden());
})();
