"""Entwurfsbilder zu „Reihenfolge im Eingang“: Heute und zwei Varianten, hell, nur erfundene Daten.

Aufruf im Stammordner: `.venv/bin/python docs/artifacts/eingang-reihenfolge/bilder.py`. Die Varianten bauen die Seite im
Browser mit den Bausteinen der echten Web-App um; der Dienst bleibt unverändert."""
import asyncio
import socket
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ORDNER = Path(__file__).resolve().parent
sys.path[:0] = [str(ORDNER.parents[2]), str(ORDNER.parents[2] / "tests")]

from aiohttp import web  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402

from inbox.dienst import ANMELDUNG, app_bauen  # noqa: E402
from inbox.einstellungen import Einstellungen  # noqa: E402
from inbox.speicher import Speicher  # noqa: E402
from test_dienst import SCHLUESSEL  # noqa: E402
from test_oberflaeche import HANDY, SITZUNG, sitzung_direkt  # noqa: E402

ICH = ("robin-keller-erfunden", "Robin Keller")
# (Name, Tage zurück, Einschätzung, wichtig, Kurzfassung)
FAELLE = (
    ("Mara Lindqvist", 33, "wartet_auf_dich", True, "Fragt, ob du im Februar den Vortrag übernehmen kannst."),
    ("Theo Brandner", 64, "wartet_auf_dich", True, "Bittet um eine Einschätzung zu ihrem Förderantrag."),
    ("Nils Oberreit", 19, "wartet_auf_dich", False, "Schlägt ein Mittagessen vor und fragt nach zwei Terminen."),
    ("Carla Ehrenfeld", 45, "wartet_auf_dich", False, "Fragt nach dem Ansprechpartner für die Messe."),
    ("Jana Vossberg", 72, "antwort_auf_dich", True, "Sagt zu und schickt die Unterlagen bis Monatsende."),
    ("Piet Sandhagen", 8, "antwort_auf_dich", False, "Dankt und fragt, ob Donnerstag passt."),
    ("Lotte Mehring", 14, "zur_kenntnis", False, "Wechselt zum Jahreswechsel die Stelle."),
    ("Emil Tannwald", 3, "rundschreiben", False, "Bietet eine Schulung an und hakt nach."),
    ("Frieda Holm", 23, "rundschreiben", False, "Lädt zu einem Netzwerkabend ein."),
)


def anlegen(speicher):
    konto = speicher.konto_anlegen({"kanal": "linkedin", "kurzname": "linkedin", "bezeichnung": "LinkedIn"})["id"]
    speicher.eigene_kennung_anlegen({"art": "linkedin", "wert": ICH[0]}) if hasattr(speicher, "eigene_kennung_anlegen") else None
    jetzt = datetime.now(timezone.utc).replace(microsecond=0)
    for nr, (name, tage, einschaetzung, wichtig, kurz) in enumerate(FAELLE):
        profil = name.lower().replace(" ", "-") + "-erfunden"
        fremd, ich = {"art": "linkedin", "wert": profil, "name": name}, {"art": "linkedin", "wert": ICH[0], "name": ICH[1]}

        def roh(n, wann, ausgehend=False):
            return {"kennung": f"{nr}-{n}", "original": f"{nr}-{n}", "unterhaltung": {"kennung": f"faden-{nr}", "titel": "", "art": "direkt",
                    "beteiligte": [fremd]}, "zeit": wann.strftime("%Y-%m-%dT%H:%M:%SZ"), "text": kurz,
                    "richtung": "ausgehend" if ausgehend else "eingehend", "von": ich if ausgehend else fremd}

        wann = jetzt - timedelta(days=tage)
        if einschaetzung == "antwort_auf_dich":
            speicher.rohnachricht_aufnehmen(konto, roh(0, wann - timedelta(days=2), True))
        u = speicher.rohnachricht_aufnehmen(konto, roh(1, wann))["unterhaltung"]
        belege = [n["id"] for n in speicher.nachrichten(u)["nachrichten"]]
        angaben = {"kurzfassung": kurz, "einschaetzung": einschaetzung, "wichtig": wichtig, "grund": "Beispiel"}
        if einschaetzung == "antwort_auf_dich":
            angaben["antwort"] = {"beantwortet": "ja", "reaktion": "zusage", "am_zug": "du", "offen": "", "naechster_schritt": "Antworten"}
        speicher.bewertung_setzen(u, angaben, belege)


# Gemeinsam für beide Entwürfe: je Gruppe neueste zuerst, „wichtig“ als sichtbare Marke, Nachrichten von Menschen nie gebündelt.
UMBAU = """async (variante) => {
  const b = await holen('/api/eingang/bereiche?anzahl=200&kanal=linkedin');
  const inhalt = document.querySelector('.bereiche');
  const o = b.ordnung;
  const nachZeit = (l) => [...l].sort((x, y) => (x.letzte_zeit < y.letzte_zeit ? 1 : -1));
  const gruppe = {}; for (const [n, g] of Object.entries(o)) for (const u of g.unterhaltungen) gruppe[u.id] = n;
  const bauen = (u, mitGruppe) => {
    const li = zeile(u);
    const kopf = li.querySelector('.kopf');
    if (u.bewertung?.wichtig) kopf.append(' ', el('span', { class: 'marke-wichtig', text: 'Wichtig laut Claude' }));
    if (mitGruppe) {
      const name = { braucht_dich: 'Braucht dich', antworten: 'Antwort', zur_kenntnis: 'Zur Kenntnis', sammel: 'Werbung laut Claude',
        uebrige: 'Neu', meldung: 'Meldung' }[gruppe[u.id]];
      li.querySelector('.kurz-fuss').prepend(el('span', { class: 'marke', text: name }));
      li.querySelector('.kurz-fuss').hidden = false;
    }
    return li;
  };
  const liste = (l, mitGruppe) => el('ul', { class: 'eingang' }, ...nachZeit(l).map((u) => bauen(u, mitGruppe)));
  const teile = [];
  if (variante === 'a') {
    for (const [n, titel] of [['braucht_dich', 'Braucht dich'], ['antworten', 'Antworten auf deine Nachrichten'],
      ['zur_kenntnis', 'Zur Kenntnis'], ['sammel', 'Werbung und Einladungen']]) {
      if (o[n].zahl) teile.push(ueberschrift(titel + ' · neueste zuerst', o[n].zahl), liste(o[n].unterhaltungen, false));
    }
  } else {
    const schalter = el('div', { class: 'filter' },
      el('button', { type: 'button', class: ['knapp'], text: '● Neueste zuerst' }),
      el('button', { type: 'button', class: ['knapp'], text: '○ Nach Dringlichkeit' }));
    schalter.style.display = 'flex'; schalter.style.flexWrap = 'nowrap';
    teile.push(schalter, liste(Object.values(o).flatMap((g) => g.unterhaltungen), true));
  }
  inhalt.replaceChildren(...teile);
}"""


async def main():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    adresse = f"http://localhost:{port}"
    speicher = Speicher(str(Path(tempfile.mkdtemp()) / "beispiel.sqlite"))
    anlegen(speicher)
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=adresse), speicher)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    zeichen = sitzung_direkt(adresse, app[ANMELDUNG])
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        kontext = await browser.new_context(viewport={**HANDY, "height": 1100}, locale="de-DE", color_scheme="light",
                                            service_workers="block", device_scale_factor=2)
        await kontext.add_cookies([{"name": SITZUNG, "value": zeichen, "url": adresse.replace("http:", "https:"), "secure": True}])
        seite = await kontext.new_page()
        async def erweitern(route):  # app.js ist ein Modul: die Umbau-Funktion kommt ans Ende, damit sie seine Bausteine sieht
            antwort = await route.fetch()
            await route.fulfill(response=antwort, body=await antwort.text() + "\nwindow.umbau = " + UMBAU + ";\n")

        await seite.route("**/app.js*", erweitern)
        for name in ("heute", "a", "b"):
            await seite.goto(adresse + "/#/eingang")
            await seite.reload()
            await seite.wait_for_selector(".bereiche button.sammel")
            await seite.select_option("select.chip >> nth=0", "linkedin")
            await seite.wait_for_timeout(800)
            if name != "heute":
                await seite.evaluate("(v) => window.umbau(v)", name)
            await seite.evaluate("document.querySelectorAll('nav').forEach((n) => { n.style.display = 'none'; })")
            await seite.screenshot(path=str(ORDNER / f"{'heute' if name == 'heute' else 'entwurf-' + name}.png"), full_page=True)
        await browser.close()
    await runner.cleanup()


asyncio.run(main())
