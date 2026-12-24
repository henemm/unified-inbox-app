"""Einrichtung des iMessage-Programms auf dem iMac (Paket 10d, docs/specs/fast/imessage-dienst.md).

Legt App-Hülle, Einstellungsdatei und Startauftrag an, lädt ihn und räumt wieder auf. Nur Standardbibliothek.
Der Schlüssel steht nur in der Einstellungsdatei (0600); er wird nie ausgegeben und nie als Argument übergeben."""
from __future__ import annotations

import argparse
import getpass
import os
import plistlib
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

KENNUNG = "de.unified-inbox.imessage"
HUELLE = "Unified Inbox iMessage.app"
REPO = Path(__file__).resolve().parent.parent


def _pfade(ziel: Path) -> dict[str, Path]:
    return {
        "huelle": ziel / "Applications" / HUELLE,
        "skript": ziel / "Applications" / HUELLE / "Contents" / "MacOS" / "imessage",
        "konfig": ziel / ".config" / "unified-inbox" / "imessage.konfig",
        "auftrag": ziel / "Library" / "LaunchAgents" / f"{KENNUNG}.plist",
        "protokoll": ziel / "Library" / "Logs" / "unified-inbox-imessage.log",
    }


def _launchctl(argumente) -> int:
    return subprocess.run(["launchctl", *argumente], capture_output=True).returncode


def _schreiben(pfad: Path, inhalt: bytes, modus: int) -> None:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    if pfad.exists():
        pfad.unlink()  # neu anlegen, damit die Rechte von Anfang an stimmen
    fd = os.open(pfad, os.O_WRONLY | os.O_CREAT | os.O_EXCL, modus)
    with os.fdopen(fd, "wb") as datei:
        datei.write(inhalt)
    os.chmod(pfad, modus)


def _startskript(konfig: Path) -> bytes:
    return (f"#!/bin/sh\nset -a\n. {shlex.quote(str(konfig))}\nset +a\ncd {shlex.quote(str(REPO))} || exit 1\n"
            f"exec {shlex.quote(sys.executable)} -m imac.imessage_schieber\n").encode()


def _angaben(umgebung, schluessel_abfragen: bool) -> tuple[str, str] | None:
    adresse = umgebung.get("INBOX_ANNAHME_URL", "")
    schluessel = umgebung.get("INBOX_ANNAHME_SCHLUESSEL", "")
    if schluessel_abfragen and adresse and not schluessel and sys.stdin.isatty():
        schluessel = getpass.getpass("Schlüssel der Annahme: ")
    fehlend = [n for n, w in (("INBOX_ANNAHME_URL", adresse), ("INBOX_ANNAHME_SCHLUESSEL", schluessel)) if not w]
    if fehlend:
        print("Es fehlt: " + ", ".join(fehlend) + ". Nichts wurde angelegt.", file=sys.stderr)
        return None
    return adresse, schluessel


def installieren(ziel: Path, umgebung, launchctl) -> int:
    angaben = _angaben(umgebung, True)
    if angaben is None:
        return 2
    adresse, schluessel = angaben
    p = _pfade(ziel)
    uid = f"gui/{os.getuid()}"
    launchctl(["bootout", f"{uid}/{KENNUNG}"])  # alten Auftrag zuerst entladen; "nicht geladen" ist in Ordnung
    konfig = f"INBOX_ANNAHME_URL={shlex.quote(adresse)}\nINBOX_ANNAHME_SCHLUESSEL={shlex.quote(schluessel)}\n"
    _schreiben(p["konfig"], konfig.encode(), 0o600)
    info = {"CFBundleIdentifier": KENNUNG, "CFBundleName": "Unified Inbox iMessage", "CFBundleExecutable": "imessage",
            "CFBundlePackageType": "APPL", "CFBundleVersion": "1", "LSUIElement": True}
    _schreiben(p["huelle"] / "Contents" / "Info.plist", plistlib.dumps(info), 0o644)
    _schreiben(p["skript"], _startskript(p["konfig"]), 0o755)
    p["protokoll"].parent.mkdir(parents=True, exist_ok=True)
    auftrag = {"Label": KENNUNG, "ProgramArguments": [str(p["skript"])], "RunAtLoad": True, "KeepAlive": True,
               "StandardOutPath": str(p["protokoll"]), "StandardErrorPath": str(p["protokoll"])}
    _schreiben(p["auftrag"], plistlib.dumps(auftrag), 0o644)
    if launchctl(["bootstrap", uid, str(p["auftrag"])]) != 0:
        print("Der Startauftrag ließ sich nicht laden.", file=sys.stderr)
        return 1
    print("Eingerichtet. Als Nächstes: Festplattenvollzugriff für die App „Unified Inbox iMessage“ einschalten.")
    return 0


def entfernen(ziel: Path, launchctl, alles: bool) -> int:
    p = _pfade(ziel)
    launchctl(["bootout", f"gui/{os.getuid()}/{KENNUNG}"])
    shutil.rmtree(p["huelle"], ignore_errors=True)
    p["auftrag"].unlink(missing_ok=True)
    if alles:
        p["konfig"].unlink(missing_ok=True)
        p["protokoll"].unlink(missing_ok=True)
    print("Entfernt." + ("" if alles else " Die Einstellungen bleiben (mit --alles auch sie)."))
    return 0


def _alter(sekunden: float) -> str:
    if sekunden < 120:
        return "gerade eben"
    if sekunden < 3600:
        return f"vor {int(sekunden // 60)} Minuten"
    if sekunden < 86400:
        return f"vor {int(sekunden // 3600)} Stunden"
    return f"vor {int(sekunden // 86400)} Tagen"


def status(ziel: Path, launchctl) -> int:
    p = _pfade(ziel)
    ja = lambda b: "ja" if b else "nein"  # noqa: E731
    geladen = launchctl(["print", f"gui/{os.getuid()}/{KENNUNG}"]) == 0
    print(f"Hülle: {ja(p['skript'].is_file())}")
    print(f"Einstellungen: {ja(p['konfig'].is_file())}")
    print(f"Auftrag geladen: {ja(geladen)}")
    if p["protokoll"].is_file():
        print("Protokoll: " + _alter(time.time() - p["protokoll"].stat().st_mtime))
    else:
        print("Protokoll: noch keins")
    return 0


def haupt(argv=None, umgebung=None, launchctl=None) -> int:
    umgebung = os.environ if umgebung is None else umgebung
    launchctl = launchctl or _launchctl
    parser = argparse.ArgumentParser(prog="python3 -m imac.einrichten", description="iMessage-Programm auf dem iMac.")
    parser.add_argument("befehl", choices=["installieren", "entfernen", "status"])
    parser.add_argument("--ziel", default=str(Path.home()), help="Ordner statt des Home-Ordners (zum Testen)")
    parser.add_argument("--alles", action="store_true", help="beim Entfernen auch die Einstellungen löschen")
    a = parser.parse_args(argv)
    ziel = Path(a.ziel)
    if a.befehl == "installieren":
        return installieren(ziel, umgebung, launchctl)
    if a.befehl == "entfernen":
        return entfernen(ziel, launchctl, a.alles)
    return status(ziel, launchctl)


if __name__ == "__main__":
    sys.exit(haupt())
