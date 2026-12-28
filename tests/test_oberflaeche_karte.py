"""Eine gemeinsame Karte für Liste, Unterhaltung und Vorgang (Issue #569, Umbau Design Schritt 2).

Maßgeblich ist die Seite „Inbox und Vorgänge: gültiges Design“ (Kommentar in #566, 28.12.2026): links das Dienst-Zeichen, darunter
das Zeichen des Bereichs, daneben Name und Datum mit Uhrzeit im Kopf, darunter der Text; im Chat andere links in Weiß, eigene
rechts in Grün. Alle Daten sind erfunden (Beispielmonat, tests/beispiel.py).
"""
import pytest

from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_vorgaenge import monat, umzug  # noqa: F401 – Fixtures (Beispielmonat, Vorgang mit zwei Auszügen)

# Gemeinsamer Aufbau: Zeichen-Spalte links (Dienst zuerst), im Kopf Name und Zeit, darunter der Inhalt.
AUFBAU = """(k) => { const z = k.querySelector(':scope > .karte-zeichen'), i = k.querySelector(':scope > .karte-inhalt');
  const kopf = i && i.querySelector(':scope > .karte-kopf');
  const r = (e) => e.getBoundingClientRect();
  return { klasse: k.className, dienst: z && z.firstElementChild.dataset.dienst,
           bereich: (z && z.querySelector('.bereich')?.dataset.bereich) || '',
           name: kopf && kopf.querySelector('.karte-name').innerText, zeit: kopf && kopf.querySelector('time').innerText,
           zeitDatum: kopf && kopf.querySelector('time').getAttribute('datetime'),
           zeichenLinks: !!(z && i && r(z).right <= r(i).left + 1),
           kopfUeberText: !!(kopf && i.children.length > 1 && r(kopf).bottom <= r(i.children[1]).top + 1),
           zeitRechts: !!(kopf && r(kopf.querySelector('time')).right > r(kopf).right - 4), links: r(k).left, rechts: r(k).right }; }"""


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_liste_ist_die_karte(dienst, monat, browser, groesse):
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        zeilen = s.locator(".bereiche ul.eingang > li > a.zeile")
        await zeilen.first.wait_for()
        alle = await zeilen.evaluate_all(f"(a) => a.map({AUFBAU})")
    assert alle
    for k in alle:
        assert "eine-karte" in k["klasse"], k
        assert k["dienst"] and k["name"] and k["zeit"] and k["zeitDatum"], k
        assert k["zeichenLinks"] and k["kopfUeberText"] and k["zeitRechts"], k  # Zeichen links, Kopf über dem Text, Zeit im Kopf rechts


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_unterhaltung_ist_chat_aus_karten(dienst, monat, browser, groesse):
    speicher, nummern = monat
    u = next(x for x in speicher.unterhaltungen(anzahl=200)["unterhaltungen"] if x["art"] == "direkt")
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/unterhaltung/{u['id']}") as s:
        karten = s.locator(".nachrichten > .nachricht")
        await karten.first.wait_for()
        alle = await karten.evaluate_all(
            f"(a) => a.map((k) => ({{ ...({AUFBAU})(k), eigen: k.classList.contains('eigen'), hg: getComputedStyle(k).backgroundColor }}))")
        feld = await s.evaluate("() => document.querySelector('.nachrichten').getBoundingClientRect().toJSON()")
    assert len(alle) == len(speicher.personenverlauf_nachrichten(u["id"])["nachrichten"])  # die Seite zeigt den Verlauf je Person
    mitte = (feld["left"] + feld["right"]) / 2
    for k in alle:
        assert "eine-karte" in k["klasse"] and k["dienst"], k  # das Dienst-Zeichen steht an jeder Nachricht
        assert k["zeichenLinks"] and k["kopfUeberText"] and k["zeitRechts"] and k["zeit"] and k["name"], k
        if k["eigen"]:
            assert k["name"] == t("web.karte.du") and (k["links"] + k["rechts"]) / 2 > mitte, k  # eigene rechts
        else:
            assert k["links"] < mitte, k  # andere links
    assert any(k["eigen"] for k in alle) and any(not k["eigen"] for k in alle)
    assert not ({k["hg"] for k in alle if k["eigen"]} & {k["hg"] for k in alle if not k["eigen"]})  # Grün gegen Weiß


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_vorgang_zeitleiste_ist_die_karte(dienst, umzug, browser, groesse):
    speicher, v, u, n = umzug
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        punkte = s.locator('[data-abschnitt="zeitleiste"] li > .eine-karte')
        await punkte.first.wait_for()
        alle = await punkte.evaluate_all(f"(a) => a.map({AUFBAU})")
        assert await s.locator('[data-abschnitt="zeitleiste"] li > .eine-karte a.beleg').count() == len(alle)
        assert await s.locator('[data-abschnitt="zeitleiste"] li > .eine-karte button.nicht-dazu').count() == len(alle)
    assert len(alle) == 2
    for k in alle:
        assert k["dienst"] and k["name"] and k["zeit"] and k["zeichenLinks"] and k["kopfUeberText"], k


@pytest.mark.parametrize("browser", BROWSER)
async def test_baustein_bereichszeichen_nur_wo_es_eines_gibt(dienst, monat, browser):
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await s.locator(".bereiche ul.eingang > li > a.zeile").first.wait_for()
        r = await s.evaluate("""async () => { const m = await import('/app.js'); const w = document.createElement('div'); document.body.append(w);
          const mit = m.karte({ kanal: 'signal', bereich: 'braucht_dich', name: 'Ida', zeit: '2026-12-28T10:00:00Z', zeitAnzeige: '10:00', inhalt: ['Hallo'] });
          const ohne = m.karte({ kanal: 'mail', name: 'Jonas', zeit: '2026-12-28T10:00:00Z', zeitAnzeige: '10:00', inhalt: ['Hi'] });
          w.append(mit, ohne);
          const namen = (k) => [...k.querySelectorAll('.karte-zeichen > *')].map((e) => e.className.split(' ')[0]);
          return [namen(mit), namen(ohne)]; }""")
    assert r == [["dienst", "bereich"], ["dienst"]]
