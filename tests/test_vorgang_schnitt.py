"""„Ab hier gehört nichts mehr dazu“ (#616): Der Betreiber trennt eine Unterhaltung ab einer Nachricht vom Vorgang. Die gewählte und alle
späteren Nachrichten dieser Unterhaltung verlassen ihn, auch solche, die erst danach kommen; die früheren bleiben. Rückgängig stellt den
Stand vorher her, ebenso für „Gehört nicht dazu“. Alle Daten sind erfunden."""
import pytest

from inbox.regeln import Fehler
from tests.test_vorgang_zuordnung import _aufnehmen, welt  # noqa: F401  (welt ist die gemeinsame kleine Welt)

TEXTE = ("Zum Angebot Nordlicht 2027-014: Die Geschäftsführung gibt grünes Licht.",   # gehört dazu
         "Zum Angebot Nordlicht 2027-014: Lieferung am Montag passt.",                  # gehört dazu
         "Übrigens, frohe Weihnachten euch allen!",                                     # ab hier nicht mehr
         "Wie war euer Urlaub im Allgäu?")


@pytest.fixture
def chat(welt):  # noqa: F811
    """Ein WhatsApp-Chat mit Jonas (eine eigene Person, ohne weitere Unterhaltungen), dessen vier Nachrichten Claude dem Vorgang zugeordnet hat; die Akte stützt sich auf die dritte."""
    s, v, n = welt
    w = s.db.execute("SELECT id FROM konten WHERE kurzname = 'whatsapp'").fetchone()[0]
    m = [_aufnehmen(s, w, "+4917600000333", "Jonas Brandt", "", t, faden="c3", zeit=f"2027-01-13T{9 + i:02d}:00:00+01:00", kanal="whatsapp")
         for i, t in enumerate(TEXTE)]
    for i, x in enumerate(m):  # zwei per Auszug mit Vorgang, zwei per Zuordnung mit Grund (so steht die Unterhaltung auch unter den Belegen)
        s.extrakt_setzen(x, "Gehört zum Angebot.", vorgang=v if i % 2 else None)
        if not i % 2:
            s.vorgang_zuordnen(v, x, [n["angebot"]], "Nennt das Angebot")
    s.akte_schreiben("vorgang", v, "**Stand:** Freigabe ist da, Grüße zu Weihnachten.", [n["angebot"], m[2]])
    return s, v, n, m, s.nachricht(m[0])["unterhaltung"], w


def _neue(s, w, text="Zum Angebot Nordlicht 2027-014 noch eine Frage.", zeit="2027-01-14T09:00:00+01:00"):
    return _aufnehmen(s, w, "+4917600000333", "Jonas Brandt", "", text, faden="c3", zeit=zeit, kanal="whatsapp")


def test_ab_hier_nimmt_gewaehlte_und_spaetere_heraus(chat):
    s, v, n, m, u, _ = chat
    seite = s.vorgang_ab_hier(v, m[2])
    assert seite["herausnahme"]["anzahl"] == 2
    assert s.vorgang_nachrichten_ids(v) == {n["angebot"], m[0], m[1]}
    assert {x["id"] for x in seite["chat"]["nachrichten"]} == {n["angebot"], m[0], m[1]}
    assert s.extrakt(m[3])["vorgang"] is None and s.extrakt(m[1])["vorgang"]["id"] == v   # die Auszüge bleiben, die späten ohne Vorgang
    assert s.unterhaltung(u)["vorgang"] is None                                      # der neueste Auszug nennt den Vorgang nicht mehr
    assert m[2] not in seite["akte"]["belege"]
    assert [(a["gegenstand"], a["grund"]) for a in s.akten_neuschreiben(fuer_claude=True)] == [(v, "schnitt")]


def test_spaeter_eingehende_nachricht_kommt_nicht_hinein(chat):
    s, v, n, m, u, w = chat
    s.vorgang_ab_hier(v, m[2])
    neu = _neue(s, w)
    assert s.vorgang_zuordnung_kandidaten(neu, fuer_claude=True) == []               # die Regel schlägt sie nicht vor, trotz Bezug
    for versuch in (lambda: s.extrakt_setzen(neu, "Fragt nach.", vorgang=v), lambda: s.vorgang_zuordnen(v, neu, [m[0]], "Nennt das Angebot"),
                    lambda: s.punkt_schreiben(v, "offen", "Frage beantworten", [neu]),
                    lambda: s.akte_schreiben("vorgang", v, "**Stand:** neue Frage.", [n["angebot"], neu])):
        with pytest.raises(Fehler) as f:
            versuch()
        assert f.value.code == "zuordnung_zurueckgenommen"
    assert s.extrakt_setzen(neu, "Fragt nach.")["vorgang"] is None
    assert neu not in s.vorgang_nachrichten_ids(v) and s.unterhaltung(u)["vorgang"] is None
    anderer = s.vorgang_anlegen("Weihnachten", [n["nichts"]], anlass="Karten")["id"]  # in einen anderen Vorgang darf Claude sie legen
    s.vorgang_zuordnen(anderer, neu, [n["nichts"]], "Gehört hierher")
    assert neu in s.vorgang_nachrichten_ids(anderer)


def test_claude_sieht_den_vorgang_nicht_mehr_an_der_unterhaltung(chat):
    s, v, n, m, u, w = chat
    mail_u = s.nachricht(n["angebot"])["unterhaltung"]
    assert [k["id"] for k in s.vorgang_kontext(u, fuer_claude=True)] == [v]
    s.vorgang_ab_hier(v, m[2])
    neu = _neue(s, w)
    assert s.vorgang_kontext(u, fuer_claude=True) == []
    for k in s.vorgang_kontext(mail_u, fuer_claude=True):                         # vom Vorgang aus fehlt, was abgetrennt ist
        assert not {m[2], m[3], neu} & set(k["nachrichten"])


def test_rueckgaengig_stellt_alles_her(chat):
    s, v, n, m, u, _ = chat
    vorher = (s.vorgang_nachrichten_ids(v), s.vorgang(v)["belege"], s.unterhaltung(u)["vorgang"])
    h = s.vorgang_ab_hier(v, m[2])["herausnahme"]["id"]
    seite = s.vorgang_herausnahme_zurueck(h)
    assert (s.vorgang_nachrichten_ids(v), s.vorgang(v)["belege"], s.unterhaltung(u)["vorgang"]) == vorher
    assert m[2] in seite["akte"]["belege"] and s.akten_neuschreiben(fuer_claude=True) == []
    assert s.extrakt_setzen(m[3], "Wieder dabei.", vorgang=v)["vorgang"]["id"] == v
    with pytest.raises(Fehler) as f:
        s.vorgang_herausnahme_zurueck(h)                                              # ein zweites Mal gibt es nicht
    assert f.value.code == "unbekannt"


def test_gehoert_nicht_dazu_hat_ein_rueckgaengig(chat):
    s, v, n, m, u, _ = chat
    vorher = (s.vorgang_nachrichten_ids(v), s.vorgang(v)["belege"])
    seite = s.vorgang_zuordnung_zurueck(v, m[1])
    assert seite["herausnahme"]["anzahl"] == 1 and m[1] not in s.vorgang_nachrichten_ids(v)
    s.vorgang_herausnahme_zurueck(seite["herausnahme"]["id"])
    assert (s.vorgang_nachrichten_ids(v), s.vorgang(v)["belege"]) == vorher
    assert s.extrakt(m[1])["vorgang"]["id"] == v
    s.vorgang_zuordnen(v, m[1], [m[0]], "Nennt die Lieferung")                        # wieder frei, nicht mehr gesperrt


def test_nur_das_neueste_laesst_sich_zuruecknehmen(chat):
    s, v, n, m, u, _ = chat
    erste = s.vorgang_ab_hier(v, m[3])["herausnahme"]["id"]
    s.vorgang_ab_hier(v, m[1])
    with pytest.raises(Fehler) as f:
        s.vorgang_herausnahme_zurueck(erste)
    assert f.value.code == "herausnahme_spaeter"


def test_ab_hier_braucht_eine_bleibende_nachricht(welt):  # noqa: F811
    s, _, n, = welt
    w = s.db.execute("SELECT id FROM konten WHERE kurzname = 'whatsapp'").fetchone()[0]
    m = [_aufnehmen(s, w, "+4917600000444", "Mira Ost", "", t, faden="c7", zeit=f"2027-01-13T{9 + i:02d}:00:00+01:00", kanal="whatsapp")
         for i, t in enumerate(TEXTE[:2])]
    v = s.vorgang_anlegen("Nur Chat", m, anlass="Chat")["id"]
    with pytest.raises(Fehler) as f:
        s.vorgang_ab_hier(v, m[0])                                                  # sonst bliebe der Vorgang leer
    assert f.value.code == "vorgang_leer"
    assert s.vorgang_ab_hier(v, m[1])["herausnahme"]["anzahl"] == 1
    with pytest.raises(Fehler) as f:
        s.vorgang_ab_hier(v, n["angebot"])                                          # steht nicht im Vorgang
    assert f.value.code == "unbekannt"


def test_ganze_unterhaltung_heraus_wenn_anderes_bleibt(chat):
    s, v, n, m, u, _ = chat
    assert s.vorgang_ab_hier(v, m[0])["herausnahme"]["anzahl"] == 4
    assert s.vorgang_nachrichten_ids(v) == {n["angebot"]}


def test_schnitt_wandert_beim_zusammenlegen_mit(chat):
    s, v, n, m, u, w = chat
    s.vorgang_ab_hier(v, m[2])
    ziel = s.vorgang_anlegen("Nordlicht gesamt", [n["zweite"]], anlass="Büroumbau")["id"]
    s.vorgaenge_zusammenlegen(ziel, v)
    neu = _neue(s, w)
    assert not {m[2], m[3]} & s.vorgang_nachrichten_ids(ziel) and {m[0], m[1]} <= s.vorgang_nachrichten_ids(ziel)
    with pytest.raises(Fehler) as f:
        s.extrakt_setzen(neu, "Fragt nach.", vorgang=ziel)
    assert f.value.code == "zuordnung_zurueckgenommen"


def test_ohne_schnitt_kaeme_die_spaete_nachricht_hinein(chat):
    """Gegenprobe zu oben: Ohne Schnitt schlägt die Regel die späte Nachricht vor, und Claude darf sie zuordnen."""
    s, v, n, m, u, w = chat
    neu = _neue(s, w)
    assert [k["vorgang"]["id"] for k in s.vorgang_zuordnung_kandidaten(neu, fuer_claude=True)] == [v]
    assert s.extrakt_setzen(neu, "Fragt nach.", vorgang=v)["vorgang"]["id"] == v


def test_seite_sagt_je_nachricht_ob_sie_im_vorgang_steht(chat):
    """Die Nachrichten der Unterhaltung tragen für die Seite ihren Vorgang und ob „Ab hier“ geht; so stehen die Knöpfe nur dort."""
    s, v, n, m, u, _ = chat
    vorgang = lambda: {x["id"]: x["vorgang"] for x in s.nachrichten(u)["nachrichten"]}  # noqa: E731
    assert vorgang() == {x: {"id": v, "name": "Nordlicht Umbau", "ab_hier": True} for x in m}
    s.vorgang_ab_hier(v, m[2])
    assert vorgang() == {m[0]: {"id": v, "name": "Nordlicht Umbau", "ab_hier": True}, m[1]: {"id": v, "name": "Nordlicht Umbau", "ab_hier": True},
                         m[2]: None, m[3]: None}
    assert "vorgang" not in s.nachrichten(u, fuer_claude=True)["nachrichten"][0]       # nur für den Betreiber


def test_ohne_bleibende_nachricht_fehlt_ab_hier(welt):  # noqa: F811
    s, *_ = welt
    w = s.db.execute("SELECT id FROM konten WHERE kurzname = 'whatsapp'").fetchone()[0]
    m = [_aufnehmen(s, w, "+4917600000444", "Mira Ost", "", t, faden="c7", zeit=f"2027-01-13T{9 + i:02d}:00:00+01:00", kanal="whatsapp")
         for i, t in enumerate(TEXTE[:2])]
    s.vorgang_anlegen("Nur Chat", m, anlass="Chat")
    assert [x["vorgang"]["ab_hier"] for x in s.nachrichten(s.nachricht(m[0])["unterhaltung"])["nachrichten"]] == [False, True]


def test_rueckgaengig_nach_zusammenlegen_holt_alles_wieder(chat):
    """Gegenprüfung: Legt der Betreiber nach dem Schnitt einen Vorgang hinein, dessen Nachrichten hinter dem Schnitt liegen, hält der Schnitt
    sie draußen; Rückgängig holt sie alle zurück, ob per Auszug oder per Zuordnung im Vorgang."""
    s, v, n, m, _, w = chat
    a = s.vorgang_ab_hier(v, m[2])["herausnahme"]["id"]
    q = s.vorgang_anlegen("Karten", [n["nichts"]], anlass="Karten")["id"]
    neu = _neue(s, w)
    s.vorgang_zuordnen(q, neu, [n["nichts"]], "Gehört hierher")
    s.extrakt_setzen(m[3], "Fragt nach dem Urlaub.", vorgang=q)
    s.vorgaenge_zusammenlegen(v, q)
    assert not {m[3], neu} & s.vorgang_nachrichten_ids(v)                         # der Schnitt gilt auch für das Hineingelegte
    s.vorgang_herausnahme_zurueck(a)
    assert s.vorgang_nachrichten_ids(v) >= {n["angebot"], n["nichts"], *m, neu}
    assert s.extrakt(m[3])["vorgang"]["id"] == v


def test_rueckgaengig_laesst_eine_fruehere_vormerkung_der_akte_stehen(chat):
    s, v, n, m, _, _ = chat
    akte = s.db.execute("SELECT id FROM akten WHERE vorgang_id = ? AND stand = 'gilt'", (v,)).fetchone()[0]
    s.db.execute("INSERT INTO akten_neuschreiben (akte_id, grund, am) VALUES (?, 'zusammenfuehrung', '2027-01-13T12:00:00Z')", (akte,))
    s.db.commit()
    s.vorgang_herausnahme_zurueck(s.vorgang_ab_hier(v, m[2])["herausnahme"]["id"])
    assert [a["grund"] for a in s.akten_neuschreiben(fuer_claude=True)] == ["zusammenfuehrung"]
