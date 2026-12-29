"""Die Seite zeigt den Verlauf je Person (#380, Teil 2 von #356): alle direkten Unterhaltungen mit einer Person in einer
Zeitfolge, Kanal-Zeichen an jeder Nachricht, Betreffzeile je Mail-Faden, Antworten auf dem Kanal der Nachricht.
Alle Daten sind erfunden."""
import pytest

import beispiel
from inbox import texte_de
from test_oberflaeche import BROWSER, HANDY, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_unterhaltung import monat, oeffnen  # noqa: F401 – monat ist eine Fixture


@pytest.fixture
def jonas(monat):
    """(Speicher, {Kurzwort: Unterhaltung}) aller direkten Unterhaltungen mit Jonas Albrecht."""
    speicher, angaben = monat
    liste = speicher.unterhaltungen(person=angaben["personen"]["Jonas Albrecht"], art="direkt", anzahl=50)["unterhaltungen"]
    kurz = {}
    for u in liste:
        kanal = u["konto"]["kanal"]
        kurz[kanal if kanal != "mail" else u["titel"].split()[0].lower().strip(":")] = u
    assert set(kurz) == {"linkedin", "whatsapp", "angebot", "einladung", "protokoll"}
    return speicher, kurz


def alle(speicher, kurz):
    n = [x for u in kurz.values() for x in speicher.nachrichten(u["id"])["nachrichten"]]
    return sorted(n, key=lambda x: (x["zeit"], x["id"]))


def spaeter(i):
    """Eine weitere, spätere Nachricht im WhatsApp-Chat mit Jonas."""
    jonas = {"art": "telefon", "wert": "0176 04069012", "name": "Jonas Albrecht"}
    ich = {"art": "telefon", "wert": beispiel.ICH_TELEFON, "name": beispiel.ICH}
    return {"kennung": f"wa-spaeter:{i}", "unterhaltung": {"kennung": "wa-chat-jonas", "titel": "", "art": "direkt", "beteiligte": [jonas]},
            "zeit": f"2030-01-01T10:{i:02d}:00+01:00", "richtung": "eingehend", "von": jonas, "an": [ich], "text": f"Nachtrag {i}"}


def per(kanal):
    return t("web.verlauf.per").replace("{kanal}", t("web.kanal." + kanal))


@pytest.mark.parametrize("browser", BROWSER)
async def test_ein_verlauf_mit_kanalzeichen_und_betreffzeilen(dienst, jonas, browser):
    speicher, kurz = jonas
    erwartet = alle(speicher, kurz)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await oeffnen(s, kurz["whatsapp"]["id"])
        await s.locator(".detail .nachricht").nth(len(erwartet) - 1).wait_for()
        ids = await s.locator(".detail .nachricht").evaluate_all("(a) => a.map((e) => Number(e.dataset.id))")
        assert ids == [x["id"] for x in erwartet][::-1]  # das Neueste steht oben (#527)
        kanal_von = {u["id"]: k if k in ("linkedin", "whatsapp") else "mail" for k, u in kurz.items()}
        zeichen = await s.locator(".detail .nachricht > .karte-zeichen > .dienst").evaluate_all("(a) => a.map((e) => [e.dataset.dienst, e.getAttribute('aria-label')])")
        assert zeichen == [[kanal_von[x["unterhaltung"]], t("web.kanal." + kanal_von[x["unterhaltung"]])] for x in erwartet[::-1]]  # #569: das Zeichen steht links an der Karte
        assert await s.locator(".detail h1").inner_text() == "Jonas Albrecht"
        # Bei E-Mails steht der Betreff fett als erste Zeile der Karte, nur dort (#527).
        betreffe = await s.locator(".detail .nachricht .betreff b").all_inner_texts()
        assert any("Angebot Dachstuhl Lindenhof" in b for b in betreffe) and any("Protokoll Baubesprechung Lindenhof" in b for b in betreffe), betreffe
        erste = speicher.nachrichten(kurz["protokoll"]["id"])["nachrichten"][0]["id"]
        assert await s.locator(f'.detail .nachricht[data-id="{erste}"] > .karte-inhalt > .betreff').count() == 1
        assert await s.locator(".detail .nachricht[data-id] .betreff").count() == len(
            [x for x in erwartet if kanal_von[x["unterhaltung"]] == "mail"])


@pytest.mark.parametrize("browser", BROWSER)
async def test_gruppe_bleibt_fuer_sich(dienst, monat, browser):
    speicher, angaben = monat
    gruppe = angaben["gruppen"]["Familie Sommer"]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await oeffnen(s, gruppe)
        assert await s.locator(".detail .nachricht").count() == len(speicher.nachrichten(gruppe)["nachrichten"])
        assert await s.locator(".detail .faden").count() == 0
        assert await s.locator(".detail h1").inner_text() == "Familie Sommer"


@pytest.mark.parametrize("browser", BROWSER)
async def test_antworten_auf_dem_kanal_der_nachricht(dienst, jonas, browser):
    speicher, kurz = jonas
    mail = speicher.nachrichten(kurz["angebot"]["id"])["nachrichten"]
    letzte = [x for x in mail if x["richtung"] == "eingehend"][-1]
    wa = [x for x in speicher.nachrichten(kurz["whatsapp"]["id"])["nachrichten"] if x["richtung"] == "eingehend"][-1]
    speicher.entwurf_anlegen(wa["id"], "Morgen früh, versprochen.", "claude", belege=[wa["id"]])
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await oeffnen(s, kurz["angebot"]["id"])
        antwort = s.locator(f'.detail .nachricht[data-id="{letzte["id"]}"] + .eigene-antwort')
        await antwort.get_by_role("button", name=t("web.antwort.antworten")).click()  # das Feld öffnet erst auf Tipp (#629)
        await antwort.locator("textarea").wait_for()
        text = await antwort.inner_text()
        # Mail-Antwort mit dem Betreff der Mail; den Absender nennt erst das Sendefenster, nicht der Name des Postfachs (#626).
        assert "Re: Angebot Dachstuhl Lindenhof" in text and kurz["angebot"]["konto"]["bezeichnung"] not in text
        # Der Entwurf aus dem WhatsApp-Chat steht unter seiner Nachricht, als Chat (ohne Senden, mit Kopieren).
        entwurf = s.locator(f'.detail .nachricht[data-id="{wa["id"]}"] + .entwurf')
        await entwurf.wait_for()
        assert "WhatsApp" in await entwurf.inner_text()
        assert await entwurf.get_by_role("button", name=t("web.antwort.senden")).count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_belege_mit_zeichen_und_deine_mail(dienst, jonas, browser):
    speicher, kurz = jonas
    u = kurz["protokoll"]["id"]
    eigene = speicher.nachrichten(u)["nachrichten"][-1]
    speicher.bewertung_setzen(u, {"kurzfassung": "Du hast das Protokoll geschickt.", "einschaetzung": "zur_kenntnis",
                                  "wichtig": False, "grund": "Ging per Mail raus.", "kernpunkte": []}, [eigene["id"]])
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await oeffnen(s, u)
        beleg = s.locator(".detail .bewertung button.beleg").first
        await beleg.wait_for()
        assert (await beleg.locator(".dienst").get_attribute("aria-label")) == per("mail")
        assert texte_de.TEXTE["web.bewertung.beleg_eigen_mail"].split("{")[0] in await beleg.inner_text()


async def test_alte_unterhaltung_wird_bis_zu_ihren_nachrichten_geladen(dienst, jonas):
    speicher, kurz = jonas
    konto = speicher.unterhaltung(kurz["whatsapp"]["id"])["konto"]["id"]
    for i in range(40):
        speicher.rohnachricht_aufnehmen(konto, spaeter(i))
    erste = speicher.nachrichten(kurz["linkedin"]["id"])["nachrichten"]
    async with seite(dienst, "chromium", HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await oeffnen(s, kurz["linkedin"]["id"])
        await s.locator(f'.detail .nachricht[data-id="{erste[0]["id"]}"]').wait_for()


async def test_ohne_netz_derselbe_verlauf(dienst, jonas):
    speicher, kurz = jonas
    erwartet = [x["id"] for x in alle(speicher, kurz)]
    async with seite(dienst, "chromium", HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await s.wait_for_function("""async () => (await indexedDB.databases()).some((d) => d.name === 'vorrat')""")
        await s.wait_for_timeout(1000)
        await s.context.set_offline(True)
        await oeffnen(s, kurz["whatsapp"]["id"])
        await s.locator(".detail .nachricht").nth(len(erwartet) - 1).wait_for()
        assert await s.locator(".detail .nachricht").evaluate_all("(a) => a.map((e) => Number(e.dataset.id))") == erwartet[::-1]
        assert await s.locator(".detail .dienst").count() == len(erwartet)


async def test_antwortfeld_bei_alter_unterhaltung_mit_eigener_letzter_nachricht(dienst, jonas):
    speicher, kurz = jonas
    konto = speicher.unterhaltung(kurz["whatsapp"]["id"])["konto"]["id"]
    for i in range(40):
        speicher.rohnachricht_aufnehmen(konto, spaeter(i))
    mail = speicher.nachrichten(kurz["angebot"]["id"])["nachrichten"]
    speicher.db.execute("UPDATE nachrichten SET richtung = 'ausgehend' WHERE id = ?", (mail[-1]["id"],))
    letzte = [x for x in mail[:-1] if x["richtung"] == "eingehend"][-1]
    async with seite(dienst, "chromium", HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await oeffnen(s, kurz["angebot"]["id"])
        await s.locator(f'.detail .nachricht[data-id="{letzte["id"]}"] + .eigene-antwort').wait_for()
