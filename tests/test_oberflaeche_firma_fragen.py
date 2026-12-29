"""„Eine Firma?“ und „Firma angelegt“ in Zuordnungen im echten Browser (#655, Teil 4 von #639). Alle Daten sind erfunden."""
import pytest
from playwright.async_api import expect

from test_oberflaeche import BROWSER, HANDY, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_personen import mail

SIGNATUR = "\n\nViele Grüße\n{name}\n{firma}"


@pytest.fixture
def lage(speicher):
    """Zwei Fragen (Gartenverein mit Zweifel von Claude, Kraft Design nach der Wartezeit) und eine von Claude angelegte Firma."""
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "mail"})["id"]
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    for adresse, name, firma in (("petra@gartenverein-ost.example", "Petra Lindner", "Gartenverein Ost"),
                                 ("ole@gartenverein-ost.example", "Ole Brandt", "Gartenverein Ost"),
                                 ("lena@kraft-design.example", "Lena Kraft", "Kraft Design GmbH"),
                                 ("tom@kraft-design.example", "Tom Becker", "Kraft Design GmbH"),
                                 ("nils@dachdecker-berg.example", "Nils Berg", "Dachdeckerei Berg GmbH"),
                                 ("maren@dachdecker-berg.example", "Maren Schulz", "Dachdeckerei Berg GmbH")):
        mail(speicher, konto, adresse, "Anbei das Angebot." + SIGNATUR.format(name=name, firma=firma), name=name)
    speicher.firma_fragen_suchen()
    fragen = {z["domain"]: z["id"] for z in speicher.db.execute("SELECT id, domain FROM firma_fragen")}
    speicher.db.execute("UPDATE firma_fragen SET am = '2026-01-01T00:00:00Z' WHERE domain = 'kraft-design.example'")
    speicher.firma_frage_beurteilen(fragen["gartenverein-ost.example"], "zweifel", "Die Adresse kann auch ein Mailanbieter sein.", [])
    belege = [z[0] for z in speicher.db.execute("SELECT n.id FROM nachrichten n JOIN kennungen k ON k.id = n.absender_id"
                                               " WHERE k.wert LIKE '%@dachdecker-berg.example'")]
    speicher.firma_frage_beurteilen(fragen["dachdecker-berg.example"], "firma", "Gleiche Adresse, beide Signaturen nennen „Dachdeckerei Berg GmbH“.",
                                    belege, name="Dachdeckerei Berg", bezug="dienstleister")
    return speicher, fragen


@pytest.mark.parametrize("browser", BROWSER)
async def test_eine_firma_und_firma_angelegt(dienst, lage, browser):
    speicher, fragen = lage
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/personen") as s:
        zeile = s.locator("a.zuordnungen-zeile")
        await expect(zeile).to_contain_text(t("web.personen.firma_angelegt_eins"))
        await expect(zeile.locator("b.zahl")).to_have_text("2")
        await zeile.click()
        await s.get_by_text(t("web.personen.zuordnungen_satz")).wait_for()
        teil = s.locator("section.firma-fragen")
        await expect(teil.locator("h2")).to_have_text(t("web.firmen.fragen").format(n=2))
        garten, kraft = teil.locator(".karte").nth(0), teil.locator(".karte").nth(1)
        await expect(garten).to_contain_text("Ole Brandt und Petra Lindner schreiben von gartenverein-ost.example.")
        await expect(garten).to_contain_text(t("web.firmen.frage_unklar").format(grund="Die Adresse kann auch ein Mailanbieter sein."))
        await expect(kraft).to_contain_text(t("web.firmen.frage_signatur").format(name="Kraft Design GmbH"))
        await expect(kraft.locator("a.verweis")).to_have_count(2)  # je Mail ein Verweis als Beleg
        angelegt = s.locator("section.firma-angelegt")
        await expect(angelegt.locator("h2")).to_have_text(t("web.firmen.angelegt").format(n=1))
        await expect(angelegt).to_contain_text(t("web.personen.von_claude"))
        await expect(angelegt).to_contain_text(t("web.personen.warum") + " Gleiche Adresse, beide Signaturen nennen „Dachdeckerei Berg GmbH“.")
        assert await s.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth")
        # „Nein“ an den Gartenverein, „Firma anlegen“ als Kunde an Kraft Design
        await garten.get_by_role("button", name=t("web.personen.nein")).click()
        await expect(teil.locator(".karte")).to_have_count(1)
        await teil.locator(".karte").get_by_label(t("web.firma.dein_bezug")).select_option("kunde")
        await teil.locator(".karte").get_by_role("button", name=t("web.firmen.frage_anlegen")).click()
        await expect(teil).to_be_hidden()
        firmen = {f["name"]: f for f in speicher.firmen()}
        assert firmen["Kraft Design GmbH"]["bezug"] == "kunde" and len(firmen["Kraft Design GmbH"]["personen"]) == 2
        # „Rückgängig“ nimmt die von Claude angelegte Firma ganz zurück
        await angelegt.get_by_role("button", name=t("web.firmen.rueckgaengig")).click()
        await expect(angelegt).to_be_hidden()
        assert [f["name"] for f in speicher.firmen()] == ["Kraft Design GmbH"]
