"""Jede Adresse, die die Web-App ausliefert, steht in der nginx-Vorlage (#542).

Die Vorlage ist eine Positivliste: Was fehlt, beantwortet nginx mit 404, obwohl der Dienst es kennt (Ausfall vom
28.12.2026: /aenderungen.js, /aenderungen.json). Alle Daten sind erfunden."""
import re
from pathlib import Path

from inbox import seiten

VORLAGE = Path(__file__).parent.parent / "betrieb" / "nginx-inbox.conf"


def _orte() -> tuple[set[str], list[str]]:
    text = "\n".join(z for z in VORLAGE.read_text(encoding="utf-8").splitlines() if not z.lstrip().startswith("#"))
    genau = set(re.findall(r"location\s*=\s*(\S+)\s*\{", text))
    praefixe = re.findall(r"location\s+(/\S*)\s*\{", text)
    return genau, praefixe


def _abgedeckt(pfad: str, genau: set[str], praefixe: list[str]) -> bool:
    # `location /` ist die 404-Auffangregel und deckt nichts ab.
    return pfad in genau or any(p != "/" and pfad.startswith(p) for p in praefixe)


def fehlende(adressen) -> list[str]:
    genau, praefixe = _orte()
    return sorted(a for a in set(adressen) if not _abgedeckt(a, genau, praefixe))


# Absolute Pfade in Quelltexten: import … from '/x.js', src="/x", href="/x", fetch('/x')
VERWEISE = re.compile(r"""(?:from\s+|import\s*\(\s*|src=|href=|fetch\(\s*)["'](/[^"'#?]*)["']""")


def test_jede_adresse_der_seiten_steht_in_der_vorlage():
    adressen = [*seiten.HUELLE, *seiten.DATEIEN, seiten.MANIFEST, seiten.WORKER, seiten.TEXTE]
    assert fehlende(adressen) == []


def test_pruefung_erkennt_fehlende_adresse():
    assert fehlende(["/gibt-es-nicht.js"]) == ["/gibt-es-nicht.js"]
    assert fehlende(["/api/texte", "/hoehe.js"]) == []


def test_jeder_verweis_in_den_dateien_steht_in_der_vorlage():
    """Importe der Skripte, Startseite, Stile und sw.js: was sie laden, muss nginx durchlassen."""
    verwiesen = set()
    for datei in seiten.ORDNER.iterdir():
        if datei.suffix in (".html", ".js", ".css"):
            verwiesen.update(VERWEISE.findall(datei.read_text(encoding="utf-8")))
    assert fehlende(verwiesen) == []


def test_jede_datei_der_oberflaeche_ist_erreichbar():
    """Jede Datei im Ordner der Oberfläche hat eine Adresse in der Vorlage (ohne den Ordner selbst zu listen)."""
    adressen = ["/" if d.name == "index.html" else "/" + d.name for d in seiten.ORDNER.iterdir() if d.is_file()]
    assert fehlende(adressen) == []
