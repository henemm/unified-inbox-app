"""Vorschlagsliste in einem Durchgang (#272): dieselben Zahlen wie die frühere Abfrage je Muster, und die Rechenarbeit wächst nicht
mit dem Quadrat der Länge einer Unterhaltung. Alle Daten sind erfunden."""
import random

from inbox import regeln, speicher as speicher_modul
from test_lernen_regeln import ANNA, IDA, LENA, _vor, kennung, mail, welt  # noqa: F401

MUSTER = [("domain", "laden.example"), ("domain", "shop.example"), ("domain", "nirgends.example"), ("domain", "beirat.example"),
          ("betreff", "Ihre Wochenpost"), ("betreff", "ihre wochenpost nr."), ("betreff", "IHRE WOCHENPOST"), ("betreff", "Größe zählt"),
          ("betreff", "Angebot")]
BETREFFS = ("Ihre  Wochenpost Nr. 1", "ihre wochenpost nr. 2", "GRÖSSE ZÄHLT heute", "Gro\u0308ße zählt", "Angebot", "Ang", "", "Re: Angebot")
ABSENDER = (("A", "a@laden.example"), ("B", "b@laden.example"), ("C", "c@Shop.example"), ("D", "d@sub.shop.example"),
            ("E", "e@gmail.com"), ANNA, IDA, LENA)


def gemischt(s, konten):
    """Unterhaltungen mit ein bis vier Nachrichten, teils beantwortet, mit Kontakt, mit festgelegtem Absender, mit Korrekturen."""
    zufall = random.Random(272)
    s.person_anlegen({"name": IDA[0], "kennungen": [kennung(IDA)]})
    alle = []
    for i in range(200):
        faden = f"g{i}"
        for _ in range(zufall.randint(1, 3)):
            u = mail(s, konten["mail"], zufall.choice(ABSENDER), faden=faden, betreff=zufall.choice(BETREFFS), zeit=_vor(days=zufall.randint(1, 50)))
        if zufall.random() < 0.2:
            mail(s, konten["mail"], ABSENDER[0], faden=faden, ausgehend=True)
        alle.append(u)
    s.absender_persoenlich(kennung(LENA), True)
    for u in zufall.sample(alle, 6):
        s.handgriff("nicht_persoenlich", u)
    for art in ("doch_persoenlich", "stimmt_nicht"):  # legt den Absender als persönlich fest, darum ein eigener
        s.handgriff(art, mail(s, konten["mail"], ("F", f"{art}@laden.example"), betreff="Ihre Wochenpost Nr. 3"))


def frueher_bilanz(s, art, muster, fuer_claude):
    """Die Abfrage je Muster, wie sie bis #272 im Speicher stand."""
    zeilen = s.db.execute(
        "SELECT n.id, n.absender_id, mk.art AS k_art, mk.wert AS k_wert, u.id AS u_id, u.titel, u.letzte_zeit, (" + speicher_modul._OHNE_ANTWORT
        + ") AS offen FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id JOIN konten k ON k.id = u.konto_id"
        " LEFT JOIN kennungen mk ON mk.id = n.absender_id WHERE " + s._VORSCHLAG_PASST + " AND" + s._VORSCHLAG_BASIS
        + (speicher_modul._FUER_CLAUDE if fuer_claude else "") + " ORDER BY n.zeit DESC, n.id DESC", (art, muster, muster)).fetchall()
    offen = [z for z in zeilen if z["offen"]]
    unterhaltungen = {z["u_id"]: z for z in sorted(offen, key=lambda z: (z["letzte_zeit"], z["u_id"]), reverse=True)}
    return {"betrifft": len(unterhaltungen), "beantwortet": len({z["u_id"] for z in zeilen if not z["offen"]}),
            "nachrichten": [z["id"] for z in offen], "absender": len({z["absender_id"] for z in offen}),
            "freemail": sum(1 for z in offen if z["k_art"] == "mail" and z["k_wert"].rsplit("@", 1)[-1].lower() in regeln.FREEMAIL),
            "beispiele": [{"titel": z["titel"], "zeit": z["letzte_zeit"]} for z in list(unterhaltungen.values())[:3]]}


def frueher_treffer(s, art, wert, seit):
    return {z[0] for z in s.db.execute(
        "SELECT u.id FROM unterhaltungen u WHERE u.art NOT IN ('gruppe', 'automatisch', 'an_mich') AND NOT" + speicher_modul._KONTAKT
        + " AND " + speicher_modul._muster_passt("?2", "?3") + " AND (EXISTS (SELECT 1 FROM nachrichten rn WHERE rn.unterhaltung_id = u.id"
        " AND rn.zeit >= ?1) OR EXISTS (SELECT 1 FROM handgriffe h WHERE h.unterhaltung_id = u.id AND h.zurueck IS NULL AND h.zeit >= ?1))",
        (seit, art, wert))}


def test_ein_durchgang_rechnet_dasselbe_wie_die_abfrage_je_muster(welt):
    """GIVEN gemischte Unterhaltungen
    WHEN die Bilanzen und die Treffer des Rückblicks für alle Muster zusammen gerechnet werden
    THEN sind sie gleich denen der früheren Abfrage je Muster, auch für Claude."""
    s, k = welt
    gemischt(s, k)
    for fuer_claude in (False, True):
        neu = s._vorschlag_bilanzen(MUSTER, fuer_claude)
        assert neu == {m: frueher_bilanz(s, *m, fuer_claude) for m in MUSTER}
    assert neu[("domain", "laden.example")]["betrifft"] > 0 and neu[("betreff", "Größe zählt")]["nachrichten"]
    seit = regeln.offen_seit(speicher_modul._jetzt(), 30)
    assert {m: set(t) for m, t in s._rueckblick_treffer(MUSTER, seit).items()} == {m: frueher_treffer(s, *m, seit) for m in MUSTER}


def schritte(s, aufruf) -> int:
    """Rechenschritte der Datenbank während eines Aufrufs, in Hunderten (unabhängig vom Rechner)."""
    zaehler = [0]

    def zaehlen():
        zaehler[0] += 1
        return 0

    s.db.set_progress_handler(zaehlen, 100)
    try:
        aufruf()
    finally:
        s.db.set_progress_handler(None, 100)
    return zaehler[0]


def test_liste_wird_bei_langer_unterhaltung_nicht_quadratisch_teurer(welt):
    """GIVEN drei Vorschläge und eine einzige sehr lange Unterhaltung
    WHEN sie viermal so lang wird
    THEN kostet die Liste höchstens etwa viermal so viel Arbeit (quadratisch wären es sechzehnmal)."""
    s, k = welt
    for d in range(3):
        for i in range(3):
            mail(s, k["mail"], (f"L{i}", f"l{i}@firma-{d}.example"), betreff=f"Post {d}{i}")
    assert len(s.regel_vorschlaege_ermitteln()) >= 3

    def verlaengern(bis, von=0):
        for i in range(von, bis):
            mail(s, k["mail"], ("V", "v@verlauf.example"), faden="lang", betreff="Verlauf")

    verlaengern(100)
    kurz = schritte(s, s.regel_vorschlaege)
    verlaengern(400, von=100)
    lang = schritte(s, s.regel_vorschlaege)
    assert lang < 8 * kurz, (kurz, lang)
