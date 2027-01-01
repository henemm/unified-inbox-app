"""Die Suche findet LinkedIn-Kontakte, mit denen es noch keine Nachricht gab (#770, Entwurf A aus #763). Alle Namen sind erfunden."""
import pytest

from inbox import regeln, texte
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler
from test_dienst import MIT, SCHLUESSEL
from test_linkedin_abgleich import kontakte, li_chat, mail, person_von, welt  # noqa: F401 – welt ist eine Fixture
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, seite, t  # noqa: F401 – axe_modul ist eine Fixture
from test_oberflaeche_wer_ist_das import dienst, suche  # noqa: F401 – Fixtures: Dienst auf leerem Speicher, Ersatz-Suche

HANNES = ("Hannes Seidel", "hannes-seidel-1", "2019-03-11")
PETRA = ("Petra Seidel", "petra-seidel-2", "2023-06-05")
ORTRUD = ("Ortrud Lang", "ortrud-lang-3", "")


@pytest.fixture
def netz(welt):  # noqa: F811
    """Drei Kontakte ohne Person; zu Petra ging die Anfrage vom Betreiber aus."""
    s, post, konto = welt
    kontakte(s, konto, HANNES, PETRA, ORTRUD)
    s.linkedin_einladungen_aufnehmen(konto, {PETRA[1]: ("ich", "2023-06-01", "")})
    return s, post, konto


def gefunden(s, wort, **kw) -> list[str]:
    return [x["profil"] for x in s.suche_alles(wort, **kw)["linkedin"]["treffer"]]


# ---- Dienst: wer gefunden wird -----------------------------------------------------------------------------------------

def test_kontakte_ohne_nachricht_werden_gefunden(netz):
    s, _, _ = netz
    vorher = list(s.db.iterdump())
    a = s.suche_alles("seidel")
    assert a["personen"]["treffer"] == [] and a["linkedin"]["mehr"] is False
    hannes, petra = a["linkedin"]["treffer"]
    assert hannes == {"profil": HANNES[1], "name": HANNES[0], "verbunden_am": HANNES[2], "nachricht": False}
    assert petra["anfrage"]["richtung"] == "ich"
    assert gefunden(s, "SEIDEL hannes") == [HANNES[1]] and gefunden(s, "Hannes Lang") == []
    assert list(s.db.iterdump()) == vorher


def test_mehr_und_folge(netz):
    s, _, _ = netz
    a = s.suche_alles("seidel", anzahl=1)["linkedin"]
    assert [x["profil"] for x in a["treffer"]] == [HANNES[1]] and a["mehr"] is True


def test_wer_schon_eine_person_ist_erscheint_nicht_doppelt(netz):
    s, _, konto = netz
    li_chat(s, konto, HANNES[1], HANNES[0])
    a = s.suche_alles("seidel")
    assert [p["name"] for p in a["personen"]["treffer"]] == [HANNES[0]]
    assert [x["profil"] for x in a["linkedin"]["treffer"]] == [PETRA[1]]


def test_vermuteter_treffer_steht_nur_an_der_person_bis_falsche_person(netz):
    s, post, _ = netz
    mail(s, post, "hannes@seidel.example", "Hannes Seidel")
    nr = person_von(s, "hannes@seidel.example")["id"]
    assert gefunden(s, "Hannes") == []
    s.linkedin_entscheiden(nr, HANNES[1], False)
    assert gefunden(s, "Hannes") == [HANNES[1]]  # „Falsche Person“: also jemand anderes, und der ist sonst nirgends
    s.linkedin_entscheiden(nr, HANNES[1], True)
    assert gefunden(s, "Hannes") == []


def test_person_mit_eigenem_kontakt_verdeckt_den_namensvetter_nicht(netz):
    s, _, konto = netz
    kontakte(s, konto, HANNES, ("Hannes Seidel", "hannes-seidel-99", "2020-01-01"))
    li_chat(s, konto, HANNES[1], HANNES[0])
    assert gefunden(s, "Hannes") == ["hannes-seidel-99"]


def test_eigenes_profil_und_vergessene_fehlen(netz):
    s, _, konto = netz
    s.eigene_kennung_anlegen({"art": "linkedin", "wert": ORTRUD[1]})
    li_chat(s, konto, HANNES[1], HANNES[0])
    s.person_vergessen(person_von(s, HANNES[1])["id"])
    assert gefunden(s, "Ortrud") == [] and gefunden(s, "Hannes") == []
    for profil in (ORTRUD[1], HANNES[1]):
        with pytest.raises(Fehler, match="^unbekannt$"):
            s.linkedin_kontakt(profil)


def test_nicht_fuer_claude(netz):
    s, _, konto = netz
    assert gefunden(s, "Seidel", fuer_claude=True) == [HANNES[1], PETRA[1]]
    li_chat(s, konto, HANNES[1], HANNES[0])
    s.person_aendern(person_von(s, HANNES[1])["id"], {"nicht_fuer_claude": True})
    assert gefunden(s, "Seidel", fuer_claude=True) == [PETRA[1]]  # auch nicht als bloßer Kontakt
    geheim = s.konto_anlegen({"kanal": "linkedin", "kurzname": "li2", "bezeichnung": "LinkedIn 2", "nicht_fuer_claude": True})["id"]
    kontakte(s, geheim, ("Rosa Winter", "rosa-winter-5", "2022-02-02"))
    assert gefunden(s, "Rosa", fuer_claude=True) == [] and gefunden(s, "Rosa") == ["rosa-winter-5"]
    assert s.linkedin_kontakt(PETRA[1], fuer_claude=True)["name"] == PETRA[0]
    for profil in (HANNES[1], "rosa-winter-5"):
        assert s.linkedin_kontakt(profil)["profil"] == profil
        with pytest.raises(Fehler, match="^unbekannt$"):
            s.linkedin_kontakt(profil, fuer_claude=True)


def test_vermuteter_kontakt_verraet_claude_keine_verborgene_person(netz):
    s, post, _ = netz
    mail(s, post, "hannes@seidel.example", "Hannes Seidel")
    s.person_aendern(person_von(s, "hannes@seidel.example")["id"], {"nicht_fuer_claude": True})
    assert gefunden(s, "Hannes", fuer_claude=True) == []
    with pytest.raises(Fehler, match="^unbekannt$"):
        s.linkedin_kontakt(HANNES[1], fuer_claude=True)


def test_zwei_konten_kennen_dieselbe_person_einmal(netz):
    s, _, _ = netz
    zweites = s.konto_anlegen({"kanal": "linkedin", "kurzname": "linkedin2", "bezeichnung": "LinkedIn 2"})["id"]
    kontakte(s, zweites, HANNES)
    assert gefunden(s, "Hannes") == [HANNES[1]]


def test_kontakt_lesen(netz):
    s, _, konto = netz
    k = s.linkedin_kontakt("https://www.linkedin.com/in/" + HANNES[1])
    assert k == {"profil": HANNES[1], "name": HANNES[0], "verbunden_am": HANNES[2], "nachricht": False, "person": None,
                 "adresse": "https://www.linkedin.com/in/" + HANNES[1]}
    li_chat(s, konto, HANNES[1], HANNES[0])
    assert s.linkedin_kontakt(HANNES[1])["person"] == person_von(s, HANNES[1])["id"]
    for falsch in ("niemand-hier", "", "a@b.example", None):
        with pytest.raises(Fehler):
            s.linkedin_kontakt(falsch)


@pytest.mark.parametrize("profil, ende", [("hannes-1", "hannes-1"), ("j%C3%BCrgen", "j%C3%BCrgen"), ("jürgen", "j%C3%BCrgen"),
                                          ("a%ZZ", "a%25ZZ"), ("a%FF", "a%25FF"), ("../x?y#z", "..%2Fx%3Fy%23z")])
def test_profilverweis_kodiert_genau_einmal(profil, ende):
    assert regeln.linkedin_profilverweis(profil) == "https://www.linkedin.com/in/" + ende


async def test_schnittstelle(netz, aiohttp_client):
    s, _, _ = netz
    client = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), s))
    a = await (await client.post("/api/suche/alles", json={"q": "Seidel"}, headers=MIT)).json()
    assert len(a["linkedin"]["treffer"]) == 2
    assert (await client.post("/api/linkedin/kontakt", json={"profil": HANNES[1]})).status == 401
    antwort = await client.post("/api/linkedin/kontakt", json={"profil": HANNES[1]}, headers=MIT)
    assert antwort.status == 200 and (await antwort.json())["kontakt"]["name"] == HANNES[0]
    assert (await client.post("/api/linkedin/kontakt", json={"profil": "niemand-hier"}, headers=MIT)).status == 404
    assert (await client.post("/api/linkedin/kontakt", json={"profil": 7}, headers=MIT)).status == 400


# ---- Seite: suchen, öffnen, zurück ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_suchen_oeffnen_und_zurueck(dienst, netz, browser):  # noqa: F811
    anfragen = []
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/suche") as s:
        s.on("request", lambda r: anfragen.append(r.url))
        await s.get_by_placeholder(t("web.suche.feld")).fill("Seidel")
        zeilen = s.locator('section[data-bereich="linkedin"] li')
        await zeilen.nth(1).wait_for()
        assert await s.locator(".summe").inner_text() == texte.text("de", "web.suche.zaehl.linkedin", n=2)
        assert (await zeilen.nth(0).inner_text()).split("\n") == ["Hannes Seidel", "Verbunden seit März 2019", "Noch keine Nachricht in deiner Inbox"]
        assert "Verbunden seit Juni 2023 · Anfrage kam von dir\n" in await zeilen.nth(1).inner_text()
        await zeilen.nth(0).locator("a").click()
        await s.get_by_role("heading", level=1, name="Hannes Seidel").wait_for()
        karte = s.locator(".karte.li-kontakt")
        assert "LinkedIn-Kontakt" in await karte.inner_text() and "Verbunden seit März 2019" in await karte.inner_text()
        link = karte.get_by_role("link")
        assert await link.get_attribute("href") == "https://www.linkedin.com/in/" + HANNES[1]
        assert await link.get_attribute("rel") == "noopener noreferrer" and await link.get_attribute("target") == "_blank"
        assert not [a for a in anfragen if "seidel" in a.lower()]  # kein Name in einer Adresse zum Dienst
        await s.locator("a.zurueck").click()
        await s.locator('section[data-bereich="linkedin"] li').first.wait_for()
        assert await s.get_by_placeholder(t("web.suche.feld")).input_value() == "Seidel"


@pytest.mark.parametrize("browser", BROWSER)
async def test_kontakt_mit_person_fuehrt_zur_person(dienst, netz, browser):  # noqa: F811
    s_, _, konto = netz
    li_chat(s_, konto, HANNES[1], HANNES[0])
    nr = person_von(s_, HANNES[1])["id"]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/suche/linkedin/" + HANNES[1]) as s:
        await s.wait_for_function("(n) => location.hash === '#/personen/' + n", arg=nr)
        link = s.locator('[data-abschnitt="wer"] .wer-treffer').get_by_role("link", name=t("web.linkedin.ansehen"))
        assert await link.get_attribute("href") == "https://www.linkedin.com/in/" + HANNES[1]


@pytest.mark.parametrize("browser", BROWSER)
async def test_masse_und_barrierefreiheit(dienst, netz, browser):  # noqa: F811
    for groesse, farben in ((HANDY, "light"), (RECHNER, "light"), (HANDY, "dark")):
        async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad="/#/suche") as s:
            await s.get_by_placeholder(t("web.suche.feld")).fill("Seidel")
            zeile = s.locator('section[data-bereich="linkedin"] li a').first
            await zeile.wait_for()
            for ansicht in ("suche", "kontakt"):
                if ansicht == "kontakt":
                    await zeile.click()
                    await s.locator(".karte.li-kontakt").wait_for()
                fehler = await s.evaluate("""() => {
                  const f = [], de = document.documentElement;
                  if (de.scrollWidth > de.clientWidth) f.push('seitwärts rollbar');
                  for (const e of document.querySelectorAll('main a, main button')) {
                    const r = e.getBoundingClientRect();
                    if (r.width && r.height < 44) f.push('zu niedrig: ' + e.textContent.trim() + ' ' + r.height);
                  }
                  return f;
                }""")
                assert not fehler, (ansicht, groesse, fehler)
                verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
                assert not verstoesse, (ansicht, farben, verstoesse)


@pytest.mark.parametrize("browser", BROWSER)
async def test_unbekannter_kontakt_zeigt_einen_fehler(dienst, netz, browser):  # noqa: F811
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/suche/linkedin/niemand-hier") as s:
        await s.get_by_role("alert").or_(s.locator(".fehler")).first.wait_for()
        assert await s.locator("a.zurueck").count() == 1


def test_grosse_kontaktliste_bleibt_schnell(netz):
    """3 000 Kontakte und Personen: Die Suche vergleicht nicht jeden mit jedem."""
    import time
    s, post, konto = netz
    kontakte(s, konto, *((f"Kai Nummer{i} Seidel", f"kai-{i}", "2020-01-01") for i in range(3000)))
    for i in range(300):
        mail(s, post, f"p{i}@seidel.example", f"Ute Zahl{i} Seidel")
    beginn = time.perf_counter()
    assert s.suche_alles("Seidel", anzahl=50)["linkedin"]["mehr"]
    assert time.perf_counter() - beginn < 2
