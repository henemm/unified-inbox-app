"""Beim Vorschlag „Dieselbe Person?“ einzelne Adressen herausnehmen (#415, Teil 1, Entwurf A). Alle Daten sind erfunden."""
import pytest

from test_personen import fehler, inhalt, mail, person_von, welt  # noqa: F401 – welt ist eine Fixture

PERSOENLICH, SUPPORT, PORTAL = "niko@berger-design.example", "support@berger-design.example", "berger-design@hilfe-portal.example"


@pytest.fixture
def niko(welt):
    """Niko Berger mit drei Adressen: Sammel- und Helpdesk-Adresse sind schon eine Person, mit der persönlichen Adresse
    bilden sie einen offenen Vorschlag (gleicher Name). Antwort: (Speicher, Konten, Vorschlag, persönlich, Firma)."""
    s, konten = welt
    for adresse, text in ((PERSOENLICH, "Anbei die Entwürfe."), (SUPPORT, "Ihr Ticket ist eingegangen."), (PORTAL, "Neue Antwort im Portal.")):
        mail(s, konten["mail"], adresse, text, name="Niko Berger")
    persoenlich, firma, portal = (person_von(s, a)["id"] for a in (PERSOENLICH, SUPPORT, PORTAL))
    s.personen_zusammenfuehren(firma, portal)
    (v,) = [v for v in s.vorschlaege() if {p["id"] for p in v["personen"]} == {persoenlich, firma}]
    return s, konten, v, persoenlich, firma


def _offen_zwischen(s, x: int, y: int) -> list:
    return [v for v in s.vorschlaege() if {p["id"] for p in v["personen"]} == {x, y}]


def test_herausgenommene_adresse_bleibt_eigener_kontakt_und_kommt_nicht_wieder(niko):
    s, konten, v, persoenlich, firma = niko
    antwort = s.vorschlag_entscheiden(v["id"], True, ohne=[{"art": "mail", "wert": SUPPORT}])
    assert antwort["stand"] == "angenommen"
    assert sorted(k["wert"] for k in antwort["person"]["kennungen"]) == sorted([PERSOENLICH, PORTAL])
    eigen = person_von(s, SUPPORT)
    assert eigen and eigen["id"] not in (persoenlich, firma) and eigen["name"] == "Niko Berger"
    assert not _offen_zwischen(s, antwort["person"]["id"], eigen["id"])
    mail(s, konten["mail"], SUPPORT, "Noch eine Antwort.", name="Niko Berger")  # auch eine neue Mail bringt das Paar nicht zurück
    assert not _offen_zwischen(s, antwort["person"]["id"], eigen["id"])
    assert person_von(s, SUPPORT)["id"] == eigen["id"]


def test_herausnehmen_geht_auch_auf_der_bleibenden_seite(niko):
    s, _, v, persoenlich, firma = niko
    mail(s, s.konten()[0]["id"], "niko.berger@mailpost.example", "Privat.", name="Niko Berger")
    privat = person_von(s, "niko.berger@mailpost.example")["id"]
    s.personen_zusammenfuehren(persoenlich, privat)
    antwort = s.vorschlag_entscheiden(v["id"], True, ohne=[{"art": "mail", "wert": "niko.berger@mailpost.example"}])
    assert sorted(k["wert"] for k in antwort["person"]["kennungen"]) == sorted([PERSOENLICH, SUPPORT, PORTAL])
    assert person_von(s, "niko.berger@mailpost.example")["id"] != antwort["person"]["id"]


def test_falsche_auswahl_aendert_nichts(niko):
    s, _, v, persoenlich, firma = niko
    vorher = inhalt(s)
    for ohne in ([{"art": "mail", "wert": PERSOENLICH}],  # von der einen Person bliebe nichts
                 [{"art": "mail", "wert": SUPPORT}, {"art": "mail", "wert": PORTAL}],  # von der anderen ebenso
                 [{"art": "mail", "wert": "fremd@anderswo.example"}],  # gehört zu keiner der beiden
                 [{"art": "mail"}], ["support"], {"art": "mail", "wert": SUPPORT}):
        with fehler("eingabe"):
            s.vorschlag_entscheiden(v["id"], True, ohne=ohne)
    with fehler("eingabe"):  # beim Nein gibt es nichts herauszunehmen
        s.vorschlag_entscheiden(v["id"], False, ohne=[{"art": "mail", "wert": SUPPORT}])
    assert inhalt(s) == vorher


def test_ohne_auswahl_wie_bisher(niko):
    s, _, v, persoenlich, firma = niko
    antwort = s.vorschlag_entscheiden(v["id"], True, ohne=[])
    assert sorted(k["wert"] for k in antwort["person"]["kennungen"]) == sorted([PERSOENLICH, SUPPORT, PORTAL])


def test_vorschlag_nennt_sammeladressen_und_unterhaltungen_je_adresse(niko):
    s, _, v, _, _ = niko
    kennungen = {k["wert"]: k for p in s.vorschlaege(nummer=v["id"])[0]["personen"] for k in p["kennungen"]}
    assert kennungen[SUPPORT]["sammel"] is True
    assert kennungen[PERSOENLICH]["sammel"] is False and kennungen[PORTAL]["sammel"] is False
    assert {w: k["unterhaltungen"] for w, k in kennungen.items()} == {PERSOENLICH: 1, SUPPORT: 1, PORTAL: 1}
    fuer_claude = {k["wert"]: k for p in s.vorschlaege(nummer=v["id"], fuer_claude=True)[0]["personen"] for k in p["kennungen"]}
    assert all("unterhaltungen" not in k for k in fuer_claude.values())  # Claude braucht die Zählung nicht
