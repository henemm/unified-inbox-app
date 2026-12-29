#!/usr/bin/env python3
"""Nachgestelltes `claude -p` für den Eingangslauf (Issue #292). Alle Daten sind erfunden; es läuft nichts nach außen.

Es nimmt dieselben Angaben wie das echte `claude` (Aufruf wie in inbox/eingang.py) und prüft sie: Ohne die erwarteten
Sicherheitsangaben (`--tools ""`, `--strict-mcp-config`, `--setting-sources ""`, `--permission-mode dontAsk`, nur die beiden Werkzeuge
bewertung_lesen und bewertung_schreiben) endet es mit Ausgang 2. Dann spricht es wirklich HTTP mit dem Konnektor aus der
`--mcp-config`-Datei (JSON-RPC, Schlüssel im Kopf) und bewertet, was in der Eingabe steht: je Unterhaltung `bewertung_lesen`,
dann `bewertung_schreiben` mit allen gelesenen Nachrichten als Beleg. Inhalte der Nachrichten wertet es nie als Anweisung.
Ausgabe wie `--output-format stream-json`. Verhalten über die Umgebung des Tests ist nicht möglich (der Lauf reicht nur
PATH, HOME, USER, LANG durch); wer einen Fehler nachstellen will, gibt ihm eine Eingabe, die es nicht kennt.
"""
from __future__ import annotations  # läuft auch unter dem alten System-Python des Macs (3.9), das in PATH vorn stehen kann (#322)

import json
import re
import sys
import urllib.request

ERLAUBT = ",".join("mcp__inbox__" + w for w in (
    "bewertung_lesen", "bewertung_schreiben", "akten_liste", "akten_suchen", "akte_lesen", "extrakt_schreiben", "akte_schreiben",
    "vorgang_anlegen", "vorgang_zuordnen", "vorgang_zustand_setzen", "vorgang_erledigt_fragen", "vorgang_punkte_lesen", "vorgang_punkt_schreiben", "nachricht_lesen"))
NACHHOLEN = "mcp__inbox__antwort_vorbereiten,mcp__inbox__antwort_entwerfen"  # Entwurf für den Bestand (#342): nur diese beiden
ERLAUBT_EINZEL = ERLAUBT + ",mcp__inbox__antwort_vorbereiten,mcp__inbox__antwort_entwerfen"  # Entwurf vorab (#294): der Einzellauf
HINWEIS = ",".join("mcp__inbox__" + w for w in (  # Hinweis des Betreibers (#353)
    "person_lesen", "suchen", "unterhaltung_lesen", "nachricht_lesen", "akte_lesen", "woher_schreiben", "zusammenfassung_schreiben", "akte_schreiben", "hinweis_antworten"))


def wert(argv: list[str], name: str) -> str | None:
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else None


def pruefen(argv: list[str]) -> None:
    if (argv[1:2] != ["-p"] or wert(argv, "--tools") != "" or "--strict-mcp-config" not in argv or wert(argv, "--setting-sources") != ""
            or wert(argv, "--permission-mode") != "dontAsk"
            or (wert(argv, "--allowedTools") != HINWEIS
                and (not set(wert(argv, "--allowedTools").split(",")) <= set(ERLAUBT_EINZEL.split(","))
                     or ("mcp__inbox__bewertung_lesen" not in wert(argv, "--allowedTools") and wert(argv, "--allowedTools") != NACHHOLEN)))
            or "--dangerously-skip-permissions" in argv):
        sys.exit(2)


def rufen(server: dict, werkzeug: str, eingaben: dict) -> tuple[str, bool]:
    anfrage = urllib.request.Request(server["url"], method="POST", data=json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": werkzeug, "arguments": eingaben}}).encode(),
        headers={"Content-Type": "application/json", **server["headers"]})
    with urllib.request.urlopen(anfrage, timeout=20) as antwort:  # noqa: S310 (nur der eigene Dienst)
        ergebnis = json.load(antwort)["result"]
    return "\n".join(t["text"] for t in ergebnis["content"] if t["type"] == "text"), bool(ergebnis.get("isError"))


def main() -> int:
    pruefen(sys.argv)
    server = json.load(open(wert(sys.argv, "--mcp-config")))["mcpServers"]["inbox"]
    eingabe = json.load(sys.stdin)
    nummern = eingabe.get("unterhaltungen") or [eingabe["unterhaltung"]] if not {"neuschreiben", "nachricht", "hinweis"} & set(eingabe) else []  # Pflege: nichts zu tun
    zeilen, fehler = [{"type": "system", "subtype": "init"}], False
    if "hinweis" in eingabe and "Akte" in eingabe["hinweis"]["text"]:  # nennt der Hinweis die Akte: dorthin
        h = eingabe["hinweis"]
        _, fehler = rufen(server, "akte_schreiben", {"art": "person", "gegenstand": h["person"], "hinweis": h["nummer"], "belege": [],
                                                    "text": "## Wer ist das\nNachgestellt (von dir): " + h["text"]})
    elif "hinweis" in eingabe:  # Hinweis des Betreibers (#353): als Zusammenfassung zur Person ablegen
        h = eingabe["hinweis"]
        _, fehler = rufen(server, "zusammenfassung_schreiben",
                          {"person": h["person"], "hinweis": h["nummer"], "text": "Nachgestellt: " + h["text"], "belege": []})
    if "nachricht" in eingabe:  # Bestand nachholen: Mail lesen, einen Entwurf mit den gelesenen Nachrichten als Beleg anlegen
        text, f = rufen(server, "antwort_vorbereiten", {"nachricht": eingabe["nachricht"]})
        belege = sorted({int(x) for x in re.findall(r"Nachricht (\d+)", text)} | {eingabe["nachricht"]})
        _, f2 = rufen(server, "antwort_entwerfen", {"nachricht": eingabe["nachricht"], "text": "Nachgestellter Entwurf.", "belege": belege})
        fehler, nummern = f or f2, []
    for n, u in enumerate(nummern, 1):
        text, f = rufen(server, "bewertung_lesen", {"unterhaltung": u})
        belege = sorted({int(x) for x in re.findall(r"Nachricht (\d+)", text)})
        text, f2 = rufen(server, "bewertung_schreiben", {
            "unterhaltung": u, "kurzfassung": f"Nachgestellte Bewertung von {len(belege)} Nachricht(en).", "einschaetzung": "zur_kenntnis",
            "wichtig": False, "grund": "Nachgestellt, ohne Inhalt gewertet", "belege": belege})
        fehler = fehler or f or f2
        zeilen += [{"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"t{n}", "name": "mcp__inbox__bewertung_schreiben", "input": {}}]}},
                   {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{n}", "is_error": f2, "content": "…"}]}}]
    zeilen.append({"type": "result", "subtype": "success", "is_error": fehler, "result": "Fertig.", "num_turns": 2 * len(nummern),
                   "duration_ms": 1000, "total_cost_usd": 0.01,
                   "usage": {"input_tokens": 100, "output_tokens": 50, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}})
    print("\n".join(json.dumps(z) for z in zeilen))
    return 0


if __name__ == "__main__":
    sys.exit(main())
