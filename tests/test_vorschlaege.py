"""Vorschläge im Dienst, regelbasierter Vorschlaggeber und Konnektor-Werkzeuge (#270, Teil von #247, Lernen 3b). Noch ohne
Oberfläche; die Regelarten Domain und Betreff-Muster gibt es seit #269, Ziel bleibt „Rundschreiben“ (#252). Alle Daten sind
erfunden.

Festgelegte Schnittstelle (die Umsetzung trifft sie genau):

inbox.speicher
  Neue Schema-Stufe 32: Tabelle regel_vorschlaege (art 'domain' | 'betreff', muster, herkunft 'regeln' | 'claude', zustand
      'wartend' | 'uebernommen' | 'abgelehnt', zeit, entschieden, regel_id) und vorschlag_belege (Nachrichten).
  Speicher.regel_vorschlaege_ermitteln(wer="ich") -> list[Vorschlag]   # nur die neu angelegten; Nulllinie ohne Modell
      Eine Domain (nicht Freemail) bzw. ein Betreff-Anfang (längster gemeinsamer Wortanfang, mindestens 4 Zeichen) wird vorgeschlagen,
      wenn mindestens 3 eingehende Nachrichten von mindestens 2 Absendern in Unterhaltungen ohne Antwort, ohne bekannten Kontakt
      und ohne festgelegten Absender darauf passen und die Zahl der beantworteten Unterhaltungen kleiner ist als die der betroffenen.
  Speicher.regel_vorschlag_machen(art, wert, belege, wer="claude") -> Vorschlag
      beleg_fehlt, beleg_unbekannt (auch Nachrichten, die Claude nicht sehen darf), beleg_passt_nicht (Beleg passt nicht zum Muster
      oder ist keine eingehende Nachricht), regel_muster, vorschlag_zu_wenig, vorschlag_freemail, vorschlag_beantwortet,
      vorschlag_abgelehnt (ein Nein gilt auch später), regel_gilt (eine geltende Regel mit diesem Muster gibt es schon).
      Wartet schon ein Vorschlag mit demselben Muster, kommt er zurück.
  Speicher.regel_vorschlaege(zustand=None, fuer_claude=False) -> list[Vorschlag]      # nur_ich
  Speicher.regel_vorschlag_uebernehmen(nummer, wer="ich") -> Vorschlag   # legt die Regel an; nur_ich; vorschlag_entschieden
  Speicher.regel_vorschlag_ablehnen(nummer, wer="ich") -> Vorschlag      # nur_ich; vorschlag_entschieden
  Speicher.korrekturen(tage=30, fuer_claude=False) -> list[Korrektur]
  Vorschlag = {id, art, muster, herkunft, zustand, zeit, entschieden, regel (Nummer | None), belege [Nachrichten],
               betrifft, beantwortet, beispiele [{titel, zeit}]}; betrifft und beantwortet rechnet der Dienst (nie eine Eingabe).
  Regel trägt zusätzlich "vorschlag": {id, herkunft} | None.

inbox.konnektor: Werkzeuge korrekturen_lesen (tage) und regel_vorschlagen (art, wert, belege); kein Werkzeug zum Übernehmen.

inbox.dienst (nur mit Sitzung)
  GET /api/regel-vorschlaege?zustand=  POST /api/regel-vorschlaege/ermitteln  POST /api/regel-vorschlaege/{id}/uebernehmen  POST /api/regel-vorschlaege/{id}/nein  (Vorsicht: /api/vorschlaege gehört den Personen)
"""
import json

import pytest

from inbox import konnektor, speicher as speicher_modul, texte, texte_de, texte_en
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.speicher import Fehler
from test_dienst import MIT, SCHLUESSEL
from test_lernen_regeln import ANNA, ICH, IDA, LENA, _vor, bereich, kennung, mail, welt  # noqa: F401

WARE = [("Ware Service", "service@warenhaus-lind.example"), ("Ware Post", "post@warenhaus-lind.example"),
        ("Ware Aktion", "aktion@warenhaus-lind.example")]
DOMAIN = "warenhaus-lind.example"
ERSTE_WOERTER = ("Bestellung", "Rechnung", "Versand", "Lieferung", "Gutschein", "Umfrage")


def ware(s, konto, anzahl=3, **kw):
    """Unterhaltungen von Warenhaus Lind (zwei bis drei Adressen), je mit einem anderen ersten Betreffwort."""
    return [mail(s, konto, WARE[i % 3], betreff=f"{ERSTE_WOERTER[i]} Nr. {i}", **kw) for i in range(anzahl)]


def wochen(s, konto, absender, **kw):
    """Betreff „Wochenangebote KW n“ von verschiedenen Absendern (verschiedene Domains)."""
    return [mail(s, konto, (f"Absender {i}", f"info@laden-{i}.example"), betreff=f"Wochenangebote KW {49 + i}", **kw)
            for i in range(absender)]


def nachrichten(s, *unterhaltungen) -> list[int]:
    return [z[0] for u in unterhaltungen for z in s.db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id = ? ORDER BY id", (u,))]


def schalter_an(s):
    """Die Messung (#271) zeigt Claude besser als die Regeln; erst dann erscheinen seine Vorschläge."""
    s.db.execute("INSERT INTO vorschlag_messungen (zeit, tage, korrekturen, regeln_entfallen, regeln_falsch, claude_entfallen, claude_falsch,"
                 " claude_besser, claude_muster) VALUES ('2026-12-26T05:00:00Z', 30, 5, 0, 0, 5, 0, 1, ?)", (json.dumps([["domain", DOMAIN]]),))


def gesamt(s, tabelle="regel_vorschlaege") -> int:
    return s.db.execute(f"SELECT COUNT(*) FROM {tabelle}").fetchone()[0]


# ---- Nulllinie: regelbasierter Vorschlaggeber -----------------------------------------------------------------------

def test_nulllinie_schlaegt_domain_und_betreff_anfang_vor_und_ist_wiederholbar(welt):
    """GIVEN drei Unterhaltungen von drei Adressen bei einer Domain und drei von verschiedenen Domains mit „Wochenangebote KW …“
    WHEN der Vorschlaggeber läuft
    THEN gibt es je einen wartenden Vorschlag von den Regeln (Domain; Betreff-Anfang „Wochenangebote KW“) mit den passenden
    Nachrichten als Beleg und der vom Dienst gerechneten Zahl der Betroffenen; ein zweiter Lauf legt nichts Neues an;
    angelegt ist noch keine Regel."""
    s, k = welt
    a, b = ware(s, k["mail"]), wochen(s, k["mail"], 3)
    neu = s.regel_vorschlaege_ermitteln()
    nach_art = {v["art"]: v for v in neu}
    assert set(nach_art) == {"domain", "betreff"} and len(neu) == 2
    d, t = nach_art["domain"], nach_art["betreff"]
    assert (d["muster"], d["herkunft"], d["zustand"], d["regel"]) == (DOMAIN, "regeln", "wartend", None)
    assert d["betrifft"] == 3 and d["beantwortet"] == 0 and sorted(d["belege"]) == sorted(nachrichten(s, *a))
    assert t["muster"].casefold() == "wochenangebote kw" and t["betrifft"] == 3 and sorted(t["belege"]) == sorted(nachrichten(s, *b))
    assert len(d["beispiele"]) == 3 and {"titel", "zeit"} == set(d["beispiele"][0]) and "Geheimer" not in str(neu)
    assert s.regel_vorschlaege_ermitteln() == [] and gesamt(s) == 2 and gesamt(s, "absender_regeln") == 0
    assert all(bereich(s, u) in ("wartet", "persoenlich_neu") for u in a + b)  # ohne Übernehmen wirkt nichts


def test_nulllinie_laesst_unsicheres_aus(welt):
    """GIVEN zu wenige Nachrichten, nur ein Absender, eine Freemail-Domain, beantwortete Unterhaltungen und bekannte Kontakte
    WHEN der Vorschlaggeber läuft
    THEN schlägt er dazu nichts vor."""
    s, k = welt
    ware(s, k["mail"], anzahl=2)  # nur zwei Nachrichten
    for i in range(4):  # ein Absender allein
        mail(s, k["mail"], ("Einzel", "einzel@einzelhandel-roth.example"), betreff=f"Einzelposten{i} eins")
    for i in range(4):  # Freemail: träfe fremde Einzelpersonen
        mail(s, k["mail"], (f"Privat {i}", f"privat{i}@gmail.com"), betreff=f"Privatpost{i} zwei")
    for i in range(3):  # der Betreiber hat geantwortet
        faden = f"antwort-{i}"
        mail(s, k["mail"], (f"Shop {i}", f"info@shop-{i}.example"), faden=faden, betreff=f"Kassenzettel {i}")
        mail(s, k["mail"], ANNA, faden=faden, ausgehend=True, zeit=_vor(days=2), betreff=f"Kassenzettel {i}")
    s.person_anlegen({"name": IDA[0], "kennungen": [kennung(IDA)]})
    for i in range(3):  # bekannter Kontakt steht in jeder Unterhaltung
        faden = f"kontakt-{i}"
        mail(s, k["mail"], IDA, faden=faden, betreff=f"Familienfeier {i}")
        mail(s, k["mail"], (f"Gast {i}", f"gast@gaeste-{i}.example"), faden=faden, betreff=f"Familienfeier {i}")
    assert s.regel_vorschlaege_ermitteln() == [] and gesamt(s) == 0


def test_vorschlag_mit_antworten_sagt_beantwortet_dazu(welt):
    """GIVEN vier Unterhaltungen von Warenhaus Lind, in einer hat der Betreiber geantwortet
    WHEN der Vorschlaggeber läuft
    THEN betrifft der Vorschlag drei, davon beantwortet eine; die beantwortete Unterhaltung bleibt nach dem Übernehmen,
    wo sie ist."""
    s, k = welt
    offen = ware(s, k["mail"], anzahl=3)
    kasse = ("Ware Kasse", "kasse@warenhaus-lind.example")  # eigener Absender: die Zeile der beantworteten ist eine eigene (#382)
    offen.append(mail(s, k["mail"], kasse, faden="vier", betreff="Lieferung Nr. 3"))
    mail(s, k["mail"], kasse, faden="vier", ausgehend=True, betreff="Re: Lieferung Nr. 3", zeit=_vor(days=1))
    (v,) = s.regel_vorschlaege_ermitteln()
    assert (v["art"], v["betrifft"], v["beantwortet"]) == ("domain", 3, 1)
    s.regel_vorschlag_uebernehmen(v["id"])
    assert [bereich(s, u) for u in offen] == ["rundschreiben"] * 3 + [bereich(s, offen[3])]
    assert bereich(s, offen[3]) != "rundschreiben"


# ---- Übernehmen und Nein --------------------------------------------------------------------------------------------

def test_uebernehmen_legt_die_regel_an_mit_beleg_vorschlag_und_nur_der_betreiber(welt):
    """GIVEN ein wartender Vorschlag von den Regeln
    WHEN der Betreiber übernimmt (Claude nicht)
    THEN gilt die Regel (Unterhaltungen unter „Rundschreiben“), sie trägt den Verweis auf den Vorschlag, der Vorschlag ist
    übernommen; ein zweites Entscheiden lehnt der Dienst ab; zurückgenommen stehen die Unterhaltungen wieder wie vorher."""
    s, k = welt
    a = ware(s, k["mail"])
    (v,) = s.regel_vorschlaege_ermitteln()
    for wer in ("claude", "fremd"):
        with pytest.raises(Fehler) as f:
            s.regel_vorschlag_uebernehmen(v["id"], wer=wer)
        assert f.value.code == "nur_ich"
    assert gesamt(s, "absender_regeln") == 0
    ergebnis = s.regel_vorschlag_uebernehmen(v["id"])
    assert ergebnis["zustand"] == "uebernommen" and ergebnis["entschieden"] and ergebnis["regel"]
    (regel,) = s.regeln()
    assert regel["id"] == ergebnis["regel"] and regel["art"] == "domain" and regel["muster"] == DOMAIN
    assert regel["vorschlag"] == {"id": v["id"], "herkunft": "regeln"}
    assert [bereich(s, u) for u in a] == ["rundschreiben"] * 3
    for aufruf in (s.regel_vorschlag_uebernehmen, s.regel_vorschlag_ablehnen):
        with pytest.raises(Fehler) as f:
            aufruf(v["id"])
        assert f.value.code == "vorschlag_entschieden"
    s.regel_zuruecknehmen(regel["id"])
    assert all(bereich(s, u) != "rundschreiben" for u in a)


def test_nein_gilt_auch_spaeter_fuer_regeln_und_claude(welt):
    """GIVEN ein Vorschlag, den der Betreiber mit „Nein“ ablehnt
    WHEN der Vorschlaggeber erneut läuft oder Claude dasselbe Muster (auch anders geschrieben) vorschlägt
    THEN kommt er nicht wieder; es entsteht keine Regel."""
    s, k = welt
    a = ware(s, k["mail"])
    (v,) = s.regel_vorschlaege_ermitteln()
    with pytest.raises(Fehler) as f:
        s.regel_vorschlag_ablehnen(v["id"], wer="claude")
    assert f.value.code == "nur_ich"
    assert s.regel_vorschlag_ablehnen(v["id"])["zustand"] == "abgelehnt"
    mail(s, k["mail"], WARE[0], betreff="Gutschein neu")
    assert s.regel_vorschlaege_ermitteln() == []
    for wert in (DOMAIN, DOMAIN.upper()):
        with pytest.raises(Fehler) as f:
            s.regel_vorschlag_machen("domain", wert, nachrichten(s, *a))
        assert f.value.code == "vorschlag_abgelehnt"
    assert [x["zustand"] for x in s.regel_vorschlaege()] == ["abgelehnt"] and gesamt(s, "absender_regeln") == 0


# ---- Claude: Regel vorschlagen ----------------------------------------------------------------------------------------

def test_claude_schlaegt_nur_mit_nachpruefbaren_belegen_vor(welt):
    """GIVEN Unterhaltungen von Warenhaus Lind, eine Nachricht aus einem für Claude gesperrten Konto, eine eigene und eine,
    die nicht zur Domain passt
    WHEN Claude vorschlägt
    THEN lehnt der Dienst ohne Belege, mit unbekannten, gesperrten oder nicht passenden Belegen ab; mit passenden Belegen entsteht
    ein wartender Vorschlag von Claude, und „betrifft“ und „beantwortet“ hat der Dienst gerechnet, nicht Claude."""
    s, k = welt
    a = ware(s, k["mail"])
    gut = nachrichten(s, *a)
    gesperrt = s.konto_anlegen({"kanal": "mail", "kurzname": "zu", "bezeichnung": "zu"})["id"]
    s.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id = ?", (gesperrt,))
    versteckt = nachrichten(s, mail(s, gesperrt, ("Heimlich", "x@geheim-haus.example"), betreff="Geheim Nr. 9"))[0]
    fremd = nachrichten(s, mail(s, k["mail"], ANNA, betreff="Nicht dabei"))[0]
    eigen = nachrichten(s, mail(s, k["mail"], WARE[0], ausgehend=True, betreff="Rückfrage Nr. 7"))[0]
    for belege, code in (([], "beleg_fehlt"), (None, "beleg_fehlt"), ([999999], "beleg_unbekannt"), ([*gut, versteckt], "beleg_unbekannt"),
                         ([*gut, fremd], "beleg_passt_nicht"), ([*gut, eigen], "beleg_passt_nicht")):
        with pytest.raises(Fehler) as f:
            s.regel_vorschlag_machen("domain", DOMAIN, belege)
        assert f.value.code == code, belege
    with pytest.raises(Fehler) as f:
        s.regel_vorschlag_machen("domain", "warenhaus-lind", gut)
    assert f.value.code == "regel_muster"
    assert gesamt(s) == 0
    v = s.regel_vorschlag_machen("domain", "Warenhaus-Lind.example", gut)
    assert (v["herkunft"], v["zustand"], v["muster"], v["betrifft"], v["beantwortet"]) == ("claude", "wartend", DOMAIN, 3, 0)
    assert sorted(v["belege"]) == sorted(gut)
    assert s.regel_vorschlag_machen("domain", DOMAIN, gut[:1])["id"] == v["id"] and gesamt(s) == 1  # derselbe wartet schon
    with pytest.raises(Fehler):
        s.regel_vorschlag_machen("domain", DOMAIN, gut, wer="ich")  # nur Claude schlägt auf diesem Weg vor


def test_claude_vorschlag_prueft_dieselben_grenzen_wie_die_nulllinie(welt):
    """GIVEN wenige Treffer, eine Freemail-Domain, mehr beantwortete als offene Unterhaltungen und eine geltende Regel
    WHEN Claude vorschlägt
    THEN lehnt der Dienst ab (zu wenig, Freemail, beantwortet, Regel gilt schon); Claude kann nichts übernehmen."""
    s, k = welt
    wenig = ware(s, k["mail"], anzahl=2)
    with pytest.raises(Fehler) as f:
        s.regel_vorschlag_machen("domain", DOMAIN, nachrichten(s, *wenig))
    assert f.value.code == "vorschlag_zu_wenig"
    privat = [mail(s, k["mail"], (f"P{i}", f"p{i}@gmail.com"), betreff=f"Gruppenpost{i} drei") for i in range(3)]
    with pytest.raises(Fehler) as f:
        s.regel_vorschlag_machen("domain", "gmail.com", nachrichten(s, *privat))
    assert f.value.code == "vorschlag_freemail"
    beantwortet = []
    for i in range(3):
        faden = f"b-{i}"
        beantwortet.append(mail(s, k["mail"], (f"B{i}", f"b{i}@beantwortet-shop.example"), faden=faden, betreff=f"Posten {i}"))
        mail(s, k["mail"], ANNA, faden=faden, ausgehend=True, betreff=f"Posten {i}", zeit=_vor(days=1))
    offen = [mail(s, k["mail"], (f"C{i}", f"c{i}@beantwortet-shop.example"), betreff=f"Posten {i + 7}") for i in range(3)]
    with pytest.raises(Fehler) as f:  # offen 3, beantwortet 3: nicht weniger
        s.regel_vorschlag_machen("domain", "beantwortet-shop.example", nachrichten(s, *offen))
    assert f.value.code == "vorschlag_beantwortet"
    a = ware(s, k["mail"], anzahl=3)
    s.regel_muster_anlegen({"art": "domain", "wert": DOMAIN})
    with pytest.raises(Fehler) as f:
        s.regel_vorschlag_machen("domain", DOMAIN, nachrichten(s, *a))
    assert f.value.code == "regel_gilt"
    assert gesamt(s) == 0


# ---- Konnektor ------------------------------------------------------------------------------------------------------

@pytest.fixture
def zugang(welt):
    s, k = welt
    nummer, _ = s.zugang_anlegen("schluessel", "Claude Code am iMac")
    return s, k, nummer


def werkzeug(s, zugang, name, eingaben, sprache="de"):
    antwort = konnektor.bearbeiten(s, zugang, {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                               "params": {"name": name, "arguments": eingaben}}, sprache)["result"]
    return "\n".join(t["text"] for t in antwort["content"]), antwort["isError"]


def test_konnektor_regel_vorschlagen_lehnt_ab_und_legt_nur_vor(zugang):
    """GIVEN die Werkzeuge des Konnektors
    WHEN Claude ohne Belege, mit erfundener Zahl oder mit gültigen Belegen vorschlägt
    THEN lehnt der Dienst das Erste und Zweite ab (Text im Katalog, de und en), das Dritte legt nur einen wartenden Vorschlag an
    und nennt die vom Dienst gerechnete Zahl; es gibt kein Werkzeug zum Übernehmen; das Lesen steht im Leseprotokoll."""
    s, k, z = zugang
    a = ware(s, k["mail"])
    belege = nachrichten(s, *a)
    for sprache in ("de", "en"):
        for eingaben, code in (({"art": "domain", "wert": DOMAIN, "belege": []}, "beleg_fehlt"),
                               ({"art": "domain", "wert": DOMAIN, "belege": [999999]}, "beleg_unbekannt"),
                               ({"art": "domain", "wert": DOMAIN, "belege": belege, "betrifft": 99}, ("angabe_unbekannt", {"angaben": "art, wert, belege"})),
                               ({"art": "domain", "wert": DOMAIN}, ("angabe_fehlt", {"angabe": "belege"}))):
            code, angaben = code if isinstance(code, tuple) else (code, {})
            text, fehler = werkzeug(s, z, "regel_vorschlagen", eingaben, sprache)
            assert fehler and text == texte.text(sprache, "fehler." + code, **angaben), (eingaben, sprache)
    assert gesamt(s) == 0
    text, fehler = werkzeug(s, z, "regel_vorschlagen", {"art": "domain", "wert": DOMAIN, "belege": belege})
    schalter_an(s)
    assert not fehler and str(s.regel_vorschlaege()[0]["id"]) in text
    (v,) = s.regel_vorschlaege()
    assert (v["herkunft"], v["zustand"], v["betrifft"]) == ("claude", "wartend", 3) and gesamt(s, "absender_regeln") == 0
    assert not [n for n in konnektor.WERKZEUGE if "uebernehm" in n or "ablehn" in n or "regel_anlegen" in n]
    assert s.leseprotokoll(zugang=z)[-1]["werkzeug"] == "regel_vorschlagen"


def test_konnektor_korrekturen_lesen_mit_merkmalen_und_nachrichtenverweisen(zugang):
    """GIVEN Korrekturen des Betreibers (Nicht persönlich, Doch persönlich, eine zurückgenommen) und eine in einem gesperrten Konto
    WHEN Claude die Korrekturen liest
    THEN sieht es je Korrektur Art, Zeit, Unterhaltung, Nachrichtennummern, Domain, Betreff-Anfang und ob beantwortet, Fremdes
    zwischen den Marken; zurückgenommene und gesperrte fehlen; ältere als der Zeitraum fehlen."""
    s, k, z = zugang
    a = ware(s, k["mail"])
    s.handgriff("nicht_persoenlich", a[0])
    s.handgriff("nicht_persoenlich", a[1])
    s.handgriff("doch_persoenlich", mail(s, k["mail"], ANNA, betreff="Treffen am Samstag"))
    zurueck = s.handgriff("nicht_persoenlich", a[2])
    s.handgriff_zuruecknehmen(zurueck["id"])
    gesperrt = s.konto_anlegen({"kanal": "mail", "kurzname": "zu", "bezeichnung": "zu"})["id"]
    s.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id = ?", (gesperrt,))
    s.handgriff("nicht_persoenlich", mail(s, gesperrt, WARE[0], betreff="Geheim Nr. 5"))
    liste = s.korrekturen(fuer_claude=True)
    texte_liste = {k_["unterhaltung"] for k_ in liste}
    assert a[0] in texte_liste and a[1] in texte_liste and "Geheim" not in str(liste)
    eine = next(x for x in liste if x["unterhaltung"] == a[0])
    assert eine["art"] == "nicht_persoenlich" and eine["domains"] == [DOMAIN] and eine["geantwortet"] is False
    assert eine["nachrichten"] == nachrichten(s, a[0]) and eine["betreff_anfang"].startswith("Bestellung")
    text, fehler = werkzeug(s, z, "korrekturen_lesen", {"tage": 30})
    assert not fehler and text.count("Unterhaltung ") >= 3 and "Geheim" not in text
    assert konnektor.MARKE_ANFANG in text and DOMAIN in text
    assert werkzeug(s, z, "korrekturen_lesen", {"tage": 0})[1] is True
    assert s.leseprotokoll(zugang=z)[-1]["werkzeug"] == "korrekturen_lesen"
    with pytest.raises(Fehler):
        s.regel_vorschlaege(fuer_claude=True)  # Vorschläge und Regeln sieht nur der Betreiber


def test_texte_im_katalog_de_und_en():
    for code in ("vorschlag_zu_wenig", "vorschlag_freemail", "vorschlag_beantwortet", "vorschlag_abgelehnt", "regel_gilt",
                 "beleg_passt_nicht"):
        assert texte_de.TEXTE["fehler." + code] and texte_en.TEXTE["fehler." + code], code
    for w in ("korrekturen_lesen", "regel_vorschlagen"):
        assert texte_de.TEXTE["konnektor.werkzeug." + w] and texte_en.TEXTE["konnektor.werkzeug." + w]


# ---- Web-Schnittstelle ----------------------------------------------------------------------------------------------

@pytest.fixture
async def dienst(aiohttp_client, welt):
    s, k = welt
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), s)), s, k


async def test_dienst_ermitteln_lesen_uebernehmen_und_nein(dienst):
    """GIVEN Unterhaltungen von Warenhaus Lind und Wochenangebote
    WHEN der Betreiber über die Web-Schnittstelle ermitteln lässt, liest, einen übernimmt und einen ablehnt
    THEN antwortet der Dienst wie der Speicher; ohne Sitzung (auch mit dem Zugang von Claude) 401; Fehler mit Text de und en."""
    client, s, k = dienst
    ware(s, k["mail"])
    wochen(s, k["mail"], 3)
    _, claude = s.zugang_anlegen("schluessel", "Claude Code am iMac")
    for koepfe in ({}, {"Authorization": "Bearer falsch"}, {"Authorization": "Bearer " + claude}):
        for methode, pfad in (("get", "/api/regel-vorschlaege"), ("post", "/api/regel-vorschlaege/ermitteln"), ("post", "/api/regel-vorschlaege/1/uebernehmen"),
                              ("post", "/api/regel-vorschlaege/1/nein")):
            antwort = await getattr(client, methode)(pfad, headers=koepfe, **({"json": {}} if methode == "post" else {}))
            assert antwort.status == 401, (pfad, koepfe)
    neu = await (await client.post("/api/regel-vorschlaege/ermitteln", json={}, headers=MIT)).json()
    assert {v["art"] for v in neu["vorschlaege"]} == {"domain", "betreff"}
    assert await (await client.get("/api/regel-vorschlaege", headers=MIT)).json() == neu
    domain = next(v for v in neu["vorschlaege"] if v["art"] == "domain")
    betreff = next(v for v in neu["vorschlaege"] if v["art"] == "betreff")
    ja = await client.post(f"/api/regel-vorschlaege/{domain['id']}/uebernehmen", json={}, headers=MIT)
    assert ja.status == 200 and (await ja.json())["vorschlag"]["zustand"] == "uebernommen"
    nein = await client.post(f"/api/regel-vorschlaege/{betreff['id']}/nein", json={}, headers=MIT)
    assert (await nein.json())["vorschlag"]["zustand"] == "abgelehnt"
    nur = await (await client.get("/api/regel-vorschlaege?zustand=abgelehnt", headers=MIT)).json()
    assert [v["id"] for v in nur["vorschlaege"]] == [betreff["id"]]
    for sprache in ("de", "en"):
        zu_spaet = await client.post(f"/api/regel-vorschlaege/{domain['id']}/nein", json={}, headers=MIT | {"Accept-Language": sprache})
        assert zu_spaet.status == 400
        assert await zu_spaet.json() == {"fehler": "vorschlag_entschieden", "meldung": texte.text(sprache, "fehler.vorschlag_entschieden")}
    assert (await client.get("/api/regel-vorschlaege?zustand=quark", headers=MIT)).status == 400
    assert (await client.post("/api/regel-vorschlaege/999/nein", json={}, headers=MIT)).status == 404


async def test_durchlauf_claude_schlaegt_ueber_mcp_vor_betreiber_uebernimmt_ueber_die_schnittstelle(aiohttp_client, welt):
    """Der ganze Weg wie im Betrieb: Claude liest die Korrekturen und schlägt über /mcp mit Bearer-Schlüssel vor; der Betreiber sieht
    den wartenden Vorschlag mit den vom Dienst gerechneten Zahlen und übernimmt ihn mit Sitzung; erst dann wirkt die Regel."""
    s, k = welt
    a = ware(s, k["mail"])
    s.handgriff("nicht_persoenlich", a[0])
    _, schluessel = s.zugang_anlegen("schluessel", "Claude Code am iMac")
    client = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), s))
    koepfe = {"Authorization": "Bearer " + schluessel}

    async def aufruf(name, eingaben):
        antwort = await client.post("/mcp", headers=koepfe, json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                                                 "params": {"name": name, "arguments": eingaben}})
        ergebnis = (await antwort.json())["result"]
        return ergebnis["content"][0]["text"], ergebnis["isError"]

    text, fehler = await aufruf("korrekturen_lesen", {})
    assert not fehler and DOMAIN in text and "Nachrichten" in text
    assert (await aufruf("regel_vorschlagen", {"art": "domain", "wert": DOMAIN, "belege": []}))[1] is True
    text, fehler = await aufruf("regel_vorschlagen", {"art": "domain", "wert": DOMAIN, "belege": nachrichten(s, *a)})
    assert not fehler, text
    assert all(bereich(s, u) in ("wartet", "persoenlich_neu") for u in a[1:])  # Claude hat nichts bewirkt
    schalter_an(s)
    (v,) = (await (await client.get("/api/regel-vorschlaege?zustand=wartend", headers=MIT)).json())["vorschlaege"]
    assert (v["herkunft"], v["betrifft"], v["beantwortet"], v["nachrichten"], v["absender"]) == ("claude", 3, 0, 3, 3)
    assert (await client.post(f"/api/regel-vorschlaege/{v['id']}/uebernehmen", json={}, headers=koepfe)).status == 401
    ja = await client.post(f"/api/regel-vorschlaege/{v['id']}/uebernehmen", json={}, headers=MIT)
    assert (await ja.json())["vorschlag"]["zustand"] == "uebernommen"
    assert [bereich(s, u) for u in a] == ["rundschreiben"] * 3


# ---- Nachpruefung (unabhängige Prüfung): Lücken, die ein Nein oder die Sperre umgehen ---------------------------------

def test_nein_gilt_auch_fuer_kuerzere_und_laengere_betreff_muster(welt):
    """GIVEN ein abgelehnter Vorschlag „Wochenangebote KW“
    WHEN Claude „Wochenangebot“ (kürzer, schließt ihn ein) oder „Wochenangebote KW 49“ (enger) vorschlägt oder der Vorschlaggeber
    nach einer weiteren Mail „Wochenangebote im Januar“ den kürzeren gemeinsamen Anfang findet
    THEN kommt nichts davon als Vorschlag wieder."""
    s, k = welt
    b = wochen(s, k["mail"], 3)
    (v,) = s.regel_vorschlaege_ermitteln()
    s.regel_vorschlag_ablehnen(v["id"])
    for wert in ("Wochenangebot", "Wochenangebote KW 49", "wochenangebote kw"):
        with pytest.raises(Fehler) as f:
            s.regel_vorschlag_machen("betreff", wert, nachrichten(s, b[0]))
        assert f.value.code == "vorschlag_abgelehnt", wert
    mail(s, k["mail"], ("Neu", "info@laden-neu.example"), betreff="Wochenangebote im Januar")
    assert s.regel_vorschlaege_ermitteln() == [] and gesamt(s) == 1


def test_zurueckgenommene_uebernommene_regel_kommt_nicht_von_selbst_wieder(welt):
    """GIVEN ein übernommener Vorschlag, dessen Regel der Betreiber zurücknimmt
    WHEN der Vorschlaggeber erneut läuft oder Claude dasselbe Muster vorschlägt
    THEN gibt es keinen neuen Vorschlag (Zurücknehmen heißt Nein)."""
    s, k = welt
    a = ware(s, k["mail"])
    (v,) = s.regel_vorschlaege_ermitteln()
    regel = s.regel_vorschlag_uebernehmen(v["id"])["regel"]
    s.regel_zuruecknehmen(regel)
    assert s.regel_vorschlaege_ermitteln() == []
    with pytest.raises(Fehler) as f:
        s.regel_vorschlag_machen("domain", DOMAIN, nachrichten(s, *a))
    assert f.value.code == "vorschlag_abgelehnt" and gesamt(s) == 1


def test_wartender_vorschlag_verraet_claude_nichts_ueber_gesperrte_nachrichten(welt):
    """GIVEN ein wartender Vorschlag, der nur dank Nachrichten eines für Claude gesperrten Kontos die Untergrenze erreicht
    WHEN Claude mit der einen sichtbaren Nachricht dasselbe Muster vorschlägt
    THEN lehnt der Dienst wie ohne den Vorschlag mit „zu wenig“ ab, und das Leseprotokoll nennt nur Belege von Claude."""
    s, k = welt
    gesperrt = s.konto_anlegen({"kanal": "mail", "kurzname": "zu", "bezeichnung": "zu"})["id"]
    s.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id = ?", (gesperrt,))
    for i in range(3):
        mail(s, gesperrt, WARE[i], betreff=f"{ERSTE_WOERTER[i]} geheim")
    sichtbar = mail(s, k["mail"], WARE[0], betreff="Sichtbar Nr. 1")
    assert [v["art"] for v in s.regel_vorschlaege_ermitteln()] == ["domain"]
    with pytest.raises(Fehler) as f:
        s.regel_vorschlag_machen("domain", DOMAIN, nachrichten(s, sichtbar))
    assert f.value.code == "vorschlag_zu_wenig"


def test_betreff_vorschlag_ohne_freemail_einzelpersonen_und_mit_langem_betreff(welt):
    """GIVEN drei Mails von drei Freemail-Absendern mit „Hallo …“ und drei gleiche, sehr lange Betreffs von drei Domains
    WHEN der Vorschlaggeber läuft oder Claude „Hallo“ vorschlägt
    THEN gibt es dazu keinen Vorschlag; zum langen Betreff einen mit auf 120 Zeichen gekürztem Wortanfang."""
    s, k = welt
    hallo = [mail(s, k["mail"], (f"Privat {i}", f"privat{i}@gmx.de"), betreff=f"Hallo {w}") for i, w in enumerate(("Henning", "du", "zusammen"))]
    lang = " ".join(f"Wort{i:03d}" for i in range(30))
    assert len(lang) > 120
    [mail(s, k["mail"], (f"Lang {i}", f"info@lang-{i}.example"), betreff=lang) for i in range(3)]
    neu = s.regel_vorschlaege_ermitteln()
    assert [v["art"] for v in neu] == ["betreff"] and 4 <= len(neu[0]["muster"]) <= 120 and lang.startswith(neu[0]["muster"])
    with pytest.raises(Fehler) as f:
        s.regel_vorschlag_machen("betreff", "Hallo", nachrichten(s, *hallo))
    assert f.value.code == "vorschlag_freemail"
