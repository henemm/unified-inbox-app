"""Versionswort (#439): zwei Wörter aus der Kennung der Hülle. Die Listen stehen in `version.js`; hier wird der Stand festgehalten.

Die Listen dürfen nach der ersten Auslieferung nie geändert werden (Länge, Reihenfolge, Wörter): jede Änderung ändert alle Namen."""
import re
from pathlib import Path

JS = (Path(__file__).parent.parent / "inbox" / "oberflaeche" / "version.js").read_text(encoding="utf-8")


def _liste(name: str) -> list[str]:
    roh = re.search(rf"export const {name} = \[(.*?)\];", JS, re.S).group(1)
    return re.findall(r"'([^']+)'", roh)


VORN, HINTEN = _liste("VORN"), _liste("HINTEN")


def versionswort(kennung: str) -> str:
    """Dieselbe Rechnung wie `versionswort()` in version.js."""
    try:
        zahl = int(kennung[:8], 16)
    except ValueError:
        return ""
    return f"{VORN[zahl % len(VORN)]}-{HINTEN[(zahl // len(VORN)) % len(HINTEN)]}"


def test_listen_sind_fest():
    assert (len(VORN), len(HINTEN)) == (76, 77)
    assert VORN[0] == "Adler" and VORN[-1] == "Zimt" and HINTEN[0] == "Anker" and HINTEN[-1] == "Zug"
    assert len(set(VORN)) == len(VORN) and len(set(HINTEN)) == len(HINTEN)
    assert not set(VORN) & set(HINTEN)


def test_bekannter_name_zur_festen_kennung():
    assert versionswort("3f9a1c5e7b20") == "Flieder-Teich"
    assert versionswort("000000000000") == "Adler-Anker"
    assert versionswort("ffffffffffff") == "Maulwurf-Lichtung"
    assert versionswort("kein hex") == ""


def test_name_hat_keine_umlaut_ersatzschreibung_und_ist_kurz():
    for w in VORN + HINTEN:
        assert re.fullmatch(r"[A-ZÄÖÜ][a-zäöüß]+", w) and len(w) <= 10, w
