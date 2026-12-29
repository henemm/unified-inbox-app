"""Vorgänge 2 (#418, Teil von Epic #426): neue Nachrichten über Kanäle und Konten einem Vorgang zuordnen. Die Regel (gleiche Person plus
Bezug auf Betreff oder Anhang) ist die Nulllinie; Claude ordnet mit Beleg zu; „Gehört nicht dazu“ nimmt zurück, Zurückgenommenes kommt nie
wieder. Alle Daten sind erfunden."""
import itertools

import pytest

from inbox import regeln
from inbox.regeln import Fehler
from inbox.speicher import SCHEMA, Speicher

_nr = itertools.count(1)
ICH = {"art": "mail", "wert": "robin@keller.example", "name": "Robin Keller"}


# ---- Die Regel ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("roh, kern", [
    ("AW: Angebot Nordlicht 2027-014", "angebot nordlicht 2027 014"),
    ("Re: WG: Angebot Nordlicht 2027-014", "angebot nordlicht 2027 014"),
    ("Fwd: Büroumbau – Zeitplan", "buroumbau zeitplan"),
    ("", ""), (None, ""),
])
def test_betreff_kern_ohne_vorsatz_und_zeichen(roh, kern):
    assert regeln.betreff_kern(roh) == kern


def _n(betreff="", text="", anhaenge=()):
    return {"betreff": betreff, "text": text, "anhaenge": [{"name": a, "groesse": g} for a, g in anhaenge]}


@pytest.mark.parametrize("neu, alt, bezug", [
    (_n("AW: Angebot Nordlicht 2027-014"), _n("Angebot Nordlicht 2027-014"), "betreff"),
    (_n("Zwei Dateien", anhaenge=[("Raumprogramm-2027.pdf", 900)]), _n("Anderes", anhaenge=[("raumprogramm-2027.pdf", 900)]), "anhang"),
    (_n("", "Der Entwurf Planungsvertrag Nordlicht ist unterschrieben."), _n("Planungsvertrag Nordlicht"), "nennt"),
    (_n("", "Ich schaue mir das Raumprogramm-2027 an."), _n("Hallo", anhaenge=[("Raumprogramm-2027.pdf", 900)]), "nennt"),
    (_n("Betreff"), _n("Betreff"), None),                              # zu allgemein
    (_n("Termin"), _n("Termin"), None),                                # ein Wort, kurz
    (_n("Zwei Dateien", anhaenge=[("bild.png", 10)]), _n("x", anhaenge=[("bild.png", 20)]), None),  # gleicher Name, andere Datei
    (_n("Urlaub Lindenhof"), _n("Angebot Nordlicht 2027-014"), None),
])
def test_bezug_betreff_anhang_oder_nennung(neu, alt, bezug):
    assert regeln.zuordnung_bezug(neu, alt) == bezug


# ---- Eine kleine Welt ---------------------------------------------------------------------------------------------------

def _aufnehmen(s, konto, von, name, betreff, text, *, faden, zeit, anhaenge=(), kanal="mail", ausgehend=False):
    nr = next(_nr)
    gegenueber = {"art": "mail" if kanal == "mail" else "telefon", "wert": von, "name": name}
    roh = {"kennung": f"<m{nr}@t.example>" if kanal == "mail" else f"c{nr}", "zeit": zeit, "betreff": betreff, "text": text,
           "anhaenge": [{"name": a, "art": "application/pdf", "groesse": g} for a, g in anhaenge],
           "richtung": "ausgehend" if ausgehend else "eingehend"}
    if kanal == "mail":
        roh |= {"unterhaltung": {"kennung": faden, "art": "direkt"}, "von": ICH if ausgehend else gegenueber, "an": [gegenueber if ausgehend else ICH]}
    else:
        roh |= {"unterhaltung": {"kennung": faden, "art": "direkt", "beteiligte": [gegenueber]},
                "von": {"art": "telefon", "wert": "+491713920001"} if ausgehend else gegenueber}
    return s.rohnachricht_aufnehmen(konto, roh)["nachricht"]


@pytest.fixture
def welt(speicher):
    s = speicher
    konten = {k: s.konto_anlegen({"kanal": c, "kurzname": k, "bezeichnung": k})["id"] for k, c in (("mail", "mail"), ("whatsapp", "whatsapp"))}
    s.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    s.eigene_kennung_anlegen({"art": "telefon", "wert": "+491713920001"})
    m, w = konten["mail"], konten["whatsapp"]
    n = {}
    n["angebot"] = _aufnehmen(s, m, "svenja@nordlicht.example", "Svenja Hartmann", "Angebot Nordlicht 2027-014", "Anbei das Angebot.", faden="f1",
                              zeit="2027-01-11T10:00:00+01:00", anhaenge=[("Angebot-2027-014.pdf", 5000)])
    n["zweite"] = _aufnehmen(s, m, "svenja@nordlicht.example", "Svenja Hartmann", "Büroumbau 2. Etage", "Zeitplan folgt.", faden="f2",
                             zeit="2027-01-11T11:00:00+01:00")
    n["antwort"] = _aufnehmen(s, m, "svenja@nordlicht.example", "Svenja Hartmann", "AW: Angebot Nordlicht 2027-014", "Passt, wir bestellen.", faden="f3",
                              zeit="2027-01-12T09:00:00+01:00")
    n["chat"] = _aufnehmen(s, w, "+4917600000111", "Svenja Hartmann", "", "Zum Angebot Nordlicht 2027-014: Die Geschäftsführung gibt grünes Licht.",
                           faden="c1", zeit="2027-01-12T09:30:00+01:00", kanal="whatsapp")
    n["fremd"] = _aufnehmen(s, m, "lena@steuer.example", "Lena Voigt", "AW: Angebot Nordlicht 2027-014", "Falsche Fährte.", faden="f4",
                            zeit="2027-01-12T10:00:00+01:00")
    n["nichts"] = _aufnehmen(s, m, "svenja@nordlicht.example", "Svenja Hartmann", "Ihre Weihnachtskarte", "Danke!", faden="f5",
                             zeit="2027-01-12T11:00:00+01:00")
    s.db.execute("UPDATE nachrichten SET aufgenommen = '2027-01-12T11:30:00Z'")
    mail_person, chat_person = (s.db.execute("SELECT person_id FROM kennungen WHERE wert = ?", (w,)).fetchone()[0]
                                for w in ("svenja@nordlicht.example", "+4917600000111"))
    s.personen_zusammenfuehren(mail_person, chat_person)  # der Betreiber hat Mail und WhatsApp als eine Person bestätigt
    vorgang = s.vorgang_anlegen("Nordlicht Umbau", [n["angebot"]], anlass="Angebot an Nordlicht")["id"]
    return s, vorgang, n


def _namen(speicher, vorgang):
    return [e["nachricht"] for e in speicher.vorgang_seite(vorgang)["zeitleiste"]]


# ---- Kandidaten nach der Regel ------------------------------------------------------------------------------------------

def test_regel_findet_gleiche_person_mit_bezug_auch_ueber_den_kanal(welt):
    s, v, n = welt
    for schluessel, bezug in (("antwort", "betreff"), ("chat", "nennt")):
        k = s.vorgang_zuordnung_kandidaten(n[schluessel], fuer_claude=True)
        assert [(x["vorgang"]["id"], x["bezug"], x["beleg"]) for x in k] == [(v, bezug, n["angebot"])], schluessel


def test_regel_braucht_person_und_bezug(welt):
    s, v, n = welt
    assert s.vorgang_zuordnung_kandidaten(n["fremd"], fuer_claude=True) == []   # gleicher Betreff, andere Person
    assert s.vorgang_zuordnung_kandidaten(n["nichts"], fuer_claude=True) == []  # gleiche Person, kein Bezug
    assert s.vorgang_zuordnung_kandidaten(n["zweite"], fuer_claude=True) == []


# ---- Zuordnen mit Beleg -------------------------------------------------------------------------------------------------

def test_zuordnen_stellt_die_nachricht_in_den_verlauf_des_vorgangs(welt):
    s, v, n = welt
    z = s.vorgang_zuordnen(v, n["chat"], [n["angebot"]], "Nennt das Angebot Nordlicht 2027-014 aus der Mail.")
    assert (z["vorgang"], z["nachricht"], z["belege"], z["wer"]) == (v, n["chat"], sorted([n["angebot"], n["chat"]]), "claude")
    assert s.vorgang(v, fuer_claude=True)["belege"] == sorted([n["angebot"], n["chat"]])
    # eine andere Person im selben Vorgang: ihre Unterhaltung sieht Claude beim Bewerten der Mail mit (#417)
    s.vorgang_zuordnen(v, n["fremd"], [n["angebot"]], "Die Steuerberaterin antwortet auf dasselbe Angebot.")
    mail_u = s.nachricht(n["angebot"], fuer_claude=True)["unterhaltung"]
    assert [k["unterhaltungen"] for k in s.vorgang_kontext(mail_u, fuer_claude=True)] == [[s.nachricht(n["fremd"], fuer_claude=True)["unterhaltung"]]]


def test_zuordnen_ohne_beleg_aus_dem_vorgang_wird_abgelehnt(welt):
    s, v, n = welt
    for belege, code in (([], "beleg_fehlt"), ([n["zweite"]], "zuordnung_beleg"), ([n["chat"]], "zuordnung_beleg"), ([999999], "beleg_unbekannt")):
        with pytest.raises(Fehler) as f:
            s.vorgang_zuordnen(v, n["chat"], belege, "Grund")
        assert f.value.code == code, belege
    with pytest.raises(Fehler) as f:
        s.vorgang_zuordnen(v, n["chat"], [n["angebot"]], "")
    assert f.value.code == "eingabe"
    with pytest.raises(Fehler) as f:
        s.vorgang_zuordnen(999, n["chat"], [n["angebot"]], "Grund")
    assert f.value.code == "unbekannt"
    assert s.vorgang(v)["belege"] == [n["angebot"]]


def test_zuordnen_ist_wiederholbar_und_ein_zweiter_beleg_zaehlt(welt):
    s, v, n = welt
    s.vorgang_zuordnen(v, n["chat"], [n["angebot"]], "Erster Grund")
    s.vorgang_zuordnen(v, n["antwort"], [n["angebot"]], "Antwort auf das Angebot")
    s.vorgang_zuordnen(v, n["chat"], [n["antwort"]], "Zweiter Grund, Beleg ist jetzt die Antwort")
    assert s.vorgang(v)["belege"] == sorted([n["angebot"], n["chat"], n["antwort"]])


def test_ausgenommenes_sieht_claude_nicht(welt):
    s, v, n = welt
    konto = s.db.execute("SELECT u.konto_id FROM nachrichten m JOIN unterhaltungen u ON u.id = m.unterhaltung_id WHERE m.id = ?", (n["chat"],)).fetchone()[0]
    s.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id = ?", (konto,))
    with pytest.raises(Fehler) as f:
        s.vorgang_zuordnen(v, n["chat"], [n["angebot"]], "Grund")
    assert f.value.code == "beleg_unbekannt"


def test_der_auszug_behaelt_den_vorgang(welt):
    s, v, n = welt
    s.extrakt_setzen(n["chat"], "Nordlicht gibt grünes Licht.")
    s.vorgang_zuordnen(v, n["chat"], [n["angebot"]], "Nennt das Angebot")
    assert s.extrakt(n["chat"], fuer_claude=True)["vorgang"]["id"] == v           # ein vorhandener Auszug wandert in den Vorgang
    s.extrakt_setzen(n["chat"], "Neu geschrieben, ohne Vorgang.")                 # das Neuschreiben ohne Vorgang verliert die Zuordnung nicht
    assert s.extrakt(n["chat"], fuer_claude=True)["vorgang"]["id"] == v
    assert _namen(s, v) == [n["chat"]]


def test_ohne_vorgang_vom_auszug_gilt_die_zuordnung_nur_fuer_einen_geltenden_eintrag(welt):
    s, v, n = welt
    s.vorgang_zuordnen(v, n["chat"], [n["angebot"]], "Nennt das Angebot")
    s.extrakt_setzen(n["chat"], "Später geschrieben.")
    assert _namen(s, v) == [n["chat"]]


# ---- Gehört nicht dazu --------------------------------------------------------------------------------------------------

def _zugeordnet(s, v, n):
    s.extrakt_setzen(n["chat"], "Nordlicht gibt grünes Licht.")
    s.vorgang_zuordnen(v, n["chat"], [n["angebot"]], "Nennt das Angebot")
    s.vorgang_zuordnen(v, n["antwort"], [n["angebot"]], "Antwort auf das Angebot")
    s.extrakt_setzen(n["antwort"], "Nordlicht bestellt.")


def test_gehoert_nicht_dazu_nimmt_zurueck_und_nur_diese(welt):
    s, v, n = welt
    _zugeordnet(s, v, n)
    assert sorted(_namen(s, v)) == sorted([n["chat"], n["antwort"]])
    seite = s.vorgang_zuordnung_zurueck(v, n["chat"])
    assert sorted(_namen(s, v)) == [n["antwort"]] and [e["nachricht"] for e in seite["zeitleiste"]] == [n["antwort"]]
    assert s.vorgang(v)["belege"] == sorted([n["angebot"], n["antwort"]])
    assert s.extrakt(n["chat"])["vorgang"] is None                                 # der Auszug bleibt, nur ohne Vorgang
    assert s.vorgang_zuordnung_kandidaten(n["chat"], fuer_claude=True) == []       # die Regel schlägt es nicht wieder vor


def test_zurueckgenommenes_kommt_nicht_wieder(welt):
    s, v, n = welt
    _zugeordnet(s, v, n)
    s.vorgang_zuordnung_zurueck(v, n["chat"])
    with pytest.raises(Fehler) as f:
        s.vorgang_zuordnen(v, n["chat"], [n["angebot"]], "Nochmal versucht")
    assert f.value.code == "zuordnung_zurueckgenommen"
    with pytest.raises(Fehler) as f:
        s.extrakt_setzen(n["chat"], "Wieder mit Vorgang.", vorgang=v)
    assert f.value.code == "zuordnung_zurueckgenommen"
    assert s.extrakt_setzen(n["chat"], "Ohne Vorgang geht.")["vorgang"] is None
    assert s.vorgang(v)["belege"] == sorted([n["angebot"], n["antwort"]])


def test_zurueckgenommen_gilt_nur_fuer_diesen_vorgang(welt):
    s, v, n = welt
    _zugeordnet(s, v, n)
    s.vorgang_zuordnung_zurueck(v, n["chat"])
    anderer = s.vorgang_anlegen("Weihnachtskarten", [n["nichts"]], anlass="Karten")["id"]
    s.vorgang_zuordnen(anderer, n["chat"], [n["nichts"]], "Gehört hierher")
    assert n["chat"] in s.vorgang(anderer)["belege"]


def test_zurueck_nur_fuer_was_im_vorgang_steht(welt):
    s, v, n = welt
    with pytest.raises(Fehler) as f:
        s.vorgang_zuordnung_zurueck(v, n["chat"])
    assert f.value.code == "unbekannt"
    with pytest.raises(Fehler) as f:
        s.vorgang_zuordnung_zurueck(999, n["chat"])
    assert f.value.code == "unbekannt"


def test_der_letzte_beleg_bleibt_stehen(welt):
    s, v, n = welt
    s.vorgang_zuordnung_zurueck(v, n["angebot"])   # der einzige Beleg: der Vorgang bleibt für Claude sichtbar
    assert s.vorgang(v, fuer_claude=True)["belege"] == [n["angebot"]]


def test_zusammenlegen_nimmt_die_zuordnungen_mit(welt):
    s, v, n = welt
    _zugeordnet(s, v, n)
    s.vorgang_zuordnung_zurueck(v, n["chat"])
    ziel = s.vorgang_anlegen("Karten", [n["nichts"]], anlass="Karten")["id"]
    s.vorgaenge_zusammenlegen(ziel, v)
    assert n["antwort"] in s.vorgang(ziel)["belege"]
    with pytest.raises(Fehler) as f:
        s.vorgang_zuordnen(ziel, n["chat"], [n["antwort"]], "Nochmal")
    assert f.value.code == "zuordnung_zurueckgenommen"


def test_die_zeitleiste_nennt_den_grund_der_zuordnung(welt):
    s, v, n = welt
    _zugeordnet(s, v, n)
    e = {x["nachricht"]: x for x in s.vorgang_seite(v)["zeitleiste"]}
    assert e[n["chat"]]["zuordnung"] == {"grund": "Nennt das Angebot", "belege": sorted([n["angebot"], n["chat"]]), "wer": "claude",
                                         "am": e[n["chat"]]["zuordnung"]["am"]}


# ---- Schema -------------------------------------------------------------------------------------------------------------

def test_schema_hat_die_tabellen_der_zuordnung(speicher):
    namen = {z[0] for z in speicher.db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"vorgang_zuordnungen", "vorgang_zuordnung_belege"} <= namen
    assert speicher.db.execute("PRAGMA user_version").fetchone()[0] == len(SCHEMA)


# ---- Konnektor ----------------------------------------------------------------------------------------------------------

def test_werkzeug_ordnet_zu_und_nennt_die_belege(welt):
    from inbox import konnektor
    s, v, n = welt
    text, geliefert = konnektor.vorgang_zuordnen(s, {"vorgang": v, "nachricht": n["chat"], "grund": "Nennt das Angebot", "belege": [n["angebot"]]}, "de")
    assert f"Nachricht {n['chat']}" in text and f"Vorgang {v}" in text
    assert geliefert == {"nachrichten": sorted([n["angebot"], n["chat"]])}
    with pytest.raises(Fehler) as f:
        konnektor.vorgang_zuordnen(s, {"vorgang": v, "nachricht": n["chat"], "grund": "Nochmal", "belege": [n["zweite"]]}, "de")
    assert f.value.code == "zuordnung_beleg"


def test_bewertung_zeigt_die_vorschlaege_der_regel(welt):
    from inbox import konnektor
    s, v, n = welt
    u = s.nachricht(n["antwort"], fuer_claude=True)["unterhaltung"]
    text, geliefert = konnektor.bewertung_lesen(s, {"unterhaltung": u}, "de")
    assert f"Nachricht {n['antwort']} gehört zu Vorgang {v} „Nordlicht Umbau“" in text and "derselbe Betreff" in text
    assert n["angebot"] in geliefert["nachrichten"]    # der Beleg der Regel zählt als geliefert
    s.vorgang_zuordnen(v, n["antwort"], [n["angebot"]], "Antwort auf das Angebot")
    text, _ = konnektor.bewertung_lesen(s, {"unterhaltung": u}, "de")
    assert f"Nachricht {n['antwort']} gehört" not in text  # schon zugeordnet: kein Vorschlag mehr


def test_offene_nachrichten_nennen_vorgaenge_und_gleiche_person(welt):
    s, v, n = welt
    u = s.nachricht(n["nichts"], fuer_claude=True)["unterhaltung"]
    o = s.vorgang_zuordnung_offen(u, fuer_claude=True)
    assert n["nichts"] in o["nachrichten"] and n["angebot"] not in o["nachrichten"]   # die Anlage steht schon im Vorgang
    assert o["vorgaenge"] == [{"id": v, "name": "Nordlicht Umbau"}]
    gleich = {g["nachricht"]: g["vorgaenge"] for g in o["gleiche_person"]}
    assert gleich[n["nichts"]] == [v] and n["fremd"] not in gleich                    # Lena Voigt kommt im Vorgang nicht vor
    s.vorgang_zuordnen(v, n["antwort"], [n["angebot"]], "Antwort auf das Angebot")
    assert n["antwort"] not in s.vorgang_zuordnung_offen(u, fuer_claude=True)["nachrichten"]


# ---- Befunde der unabhängigen Prüfung ---------------------------------------------------------------------------------

def test_zusammenlegen_bringt_zurueckgenommenes_nicht_zurueck(welt):
    s, v, n = welt
    _zugeordnet(s, v, n)
    s.vorgang_zuordnung_zurueck(v, n["chat"])
    q = s.vorgang_anlegen("Karten", [n["nichts"]], anlass="Karten")["id"]
    s.vorgang_zuordnen(q, n["chat"], [n["nichts"]], "Gehört hierher")
    s.extrakt_setzen(n["chat"], "Chat", vorgang=q)
    s.vorgaenge_zusammenlegen(v, q)
    assert n["chat"] not in s.vorgang(v)["belege"] and n["chat"] not in _namen(s, v)


def test_zusammenlegen_spiegelfall_zurueck_in_der_quelle(welt):
    s, v, n = welt
    _zugeordnet(s, v, n)
    q = s.vorgang_anlegen("Karten", [n["nichts"]], anlass="Karten")["id"]
    s.vorgang_zuordnen(q, n["antwort"], [n["nichts"]], "Auch hier")
    s.vorgang_zuordnung_zurueck(q, n["antwort"])
    s.vorgaenge_zusammenlegen(v, q)
    assert n["antwort"] not in _namen(s, v) and n["antwort"] not in s.vorgang(v)["belege"]


def test_ausgenommener_beleg_taucht_in_der_regel_nicht_auf(welt):
    s, v, n = welt
    s.extrakt_setzen(n["fremd"], "Fremd", vorgang=v)   # steht nur über den Auszug im Vorgang
    konto = s.db.execute("SELECT u.konto_id FROM nachrichten m JOIN unterhaltungen u ON u.id = m.unterhaltung_id WHERE m.id = ?", (n["fremd"],)).fetchone()[0]
    s.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id = ?", (konto,))
    assert n["fremd"] not in s._vorgang_nachrichten(s.db, v, True)
    assert all(k["beleg"] != n["fremd"] for k in s.vorgang_zuordnung_kandidaten(n["antwort"], fuer_claude=True))


def test_zweite_zuordnung_verschiebt_den_auszug_nicht(welt):
    s, v, n = welt
    _zugeordnet(s, v, n)
    q = s.vorgang_anlegen("Karten", [n["nichts"]], anlass="Karten")["id"]
    s.vorgang_zuordnen(q, n["chat"], [n["nichts"]], "Auch hier")
    assert n["chat"] in _namen(s, v)


# ---- „Gehört nicht dazu“ auf jedem Weg hinein (#615) ----------------------------------------------------------------------

def _hinein(s, v, n, weg):
    """Die drei Wege, auf denen eine Nachricht in einen Vorgang kommt: Beleg der Anlage, Auszug mit Vorgang (so ordnet der Eingangslauf
    im Betrieb fast alles zu), Zuordnung mit Grund."""
    if weg == "beleg":
        v = s.vorgang_anlegen("Nordlicht Zeitplan", [n["angebot"], n["chat"]], anlass="Angebot und Freigabe")["id"]
        s.extrakt_setzen(n["chat"], "Nordlicht gibt grünes Licht.", vorgang=v)
    elif weg == "auszug":
        s.extrakt_setzen(n["chat"], "Nordlicht gibt grünes Licht.", vorgang=v)
    else:
        s.extrakt_setzen(n["chat"], "Nordlicht gibt grünes Licht.")
        s.vorgang_zuordnen(v, n["chat"], [n["angebot"]], "Nennt das Angebot")
    s.akte_schreiben("vorgang", v, "**Stand:** Angebot liegt vor, Freigabe ist da.", [n["angebot"], n["chat"]])
    s.punkt_schreiben(v, "vereinbart", "Bestellung nach Freigabe", [n["chat"]])
    s.punkt_schreiben(v, "offen", "Angebot prüfen", [n["angebot"], n["chat"]])
    return v


@pytest.mark.parametrize("weg", ["beleg", "auszug", "zuordnung"])
def test_gehoert_nicht_dazu_ist_ueberall_weg_auf_jedem_weg(welt, weg):
    s, v, n = welt
    v = _hinein(s, v, n, weg)
    u = s.nachricht(n["chat"])["unterhaltung"]
    assert n["chat"] in s.vorgang_nachrichten_ids(v) and s.unterhaltung(u)["vorgang"]["id"] == v
    seite = s.vorgang_zuordnung_zurueck(v, n["chat"])
    assert n["chat"] not in s.vorgang_nachrichten_ids(v)
    assert n["chat"] not in {x["id"] for x in seite["chat"]["nachrichten"]} and n["chat"] not in {e["nachricht"] for e in seite["zeitleiste"]}
    assert n["chat"] not in seite["akte"]["belege"] and n["chat"] not in {b["nachricht"] for b in seite["akte"]["beleg_verweise"]}
    assert [(p["text"], p["belege"]) for p in seite["punkte"]] == [("Angebot prüfen", [n["angebot"]])]   # ohne Beleg fällt der Punkt weg
    assert s.unterhaltung(u)["vorgang"] is None
    assert [(a["art"], a["gegenstand"], a["grund"]) for a in s.akten_neuschreiben(fuer_claude=True)] == [("vorgang", v, "zuordnung_zurueck")]
    for versuch in (lambda: s.akte_schreiben("vorgang", v, "**Stand:** wieder mit Freigabe.", [n["angebot"], n["chat"]]),
                    lambda: s.punkt_schreiben(v, "offen", "Freigabe bestätigen", [n["chat"]])):
        with pytest.raises(Fehler) as f:
            versuch()
        assert f.value.code == "zuordnung_zurueckgenommen"
    s.akte_schreiben("vorgang", v, "**Stand:** Angebot liegt vor.", [n["angebot"]])     # neu geschrieben: die Vormerkung ist erledigt
    assert s.akten_neuschreiben(fuer_claude=True) == []


def test_marke_folgt_dem_neuesten_auszug(welt):
    """Die Marke nennt den Vorgang nur, wenn der neueste Auszug der Unterhaltung ihn nennt; ein späterer Gruß ohne Vorgang beendet sie (#615)."""
    s, v, n = welt
    m = s.konto_anlegen({"kanal": "whatsapp", "kurzname": "w2", "bezeichnung": "w2"})["id"]
    alt = _aufnehmen(s, m, "+4917600000222", "Jonas Brandt", "", "Das Angebot Nordlicht 2027-014 passt.", faden="c9", zeit="2027-01-12T08:00:00+01:00", kanal="whatsapp")
    s.extrakt_setzen(alt, "Angebot passt.", vorgang=v)
    u = s.nachricht(alt)["unterhaltung"]
    assert s.unterhaltung(u)["vorgang"]["id"] == v
    gruss = _aufnehmen(s, m, "+4917600000222", "Jonas Brandt", "", "Frohe Weihnachten!", faden="c9", zeit="2027-01-13T08:00:00+01:00", kanal="whatsapp")
    assert s.unterhaltung(u)["vorgang"]["id"] == v                                    # ohne Auszug zählt der Gruß noch nicht
    s.extrakt_setzen(gruss, "Wünscht frohe Weihnachten.")
    assert s.unterhaltung(u)["vorgang"] is None
