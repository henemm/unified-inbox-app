#!/usr/bin/env python3
"""Nachgestelltes `claude -p` für „Frag Claude zu diesem Vorgang“ (Issue #425). Alle Daten sind erfunden; es läuft nichts nach außen.

Es prüft wie das echte `claude` die Sicherheitsangaben (`--tools ""`, `--strict-mcp-config`, `--setting-sources ""`, `--permission-mode dontAsk`, genau die
vier Werkzeuge mit frage_) und endet sonst mit Ausgang 2. Dann spricht es wirklich HTTP mit dem Konnektor der Frage (`--mcp-config`, Schlüssel im
Kopf). Verhalten nach der Frage: normal liest es und antwortet mit den Nachrichten, die das erste längere Wort der Frage enthalten (findet es keine,
gibt es keine Antwort ab); „Erfinde: …“ gibt eine Antwort ohne Beleg und eine mit ungelesenem Beleg ab; „Fremd: <Nummer> …“ nennt eine Nachricht außerhalb des
Vorgangs als Beleg; „Zweimal: …“ antwortet zweimal. Ausgabe wie `--output-format stream-json`.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request

NAMEN = ",".join("mcp__inbox__" + w for w in ("frage_vorgang_lesen", "frage_nachrichten_lesen", "frage_nachricht_lesen", "frage_antwort_geben"))


def wert(argv, name):
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else None


def pruefen(argv):
    if (argv[1:2] != ["-p"] or wert(argv, "--tools") != "" or "--strict-mcp-config" not in argv or wert(argv, "--setting-sources") != ""
            or wert(argv, "--permission-mode") != "dontAsk" or wert(argv, "--allowedTools") != NAMEN or "--dangerously-skip-permissions" in argv):
        sys.exit(2)


ABGELEHNT = []  # Texte der abgelehnten Werkzeugaufrufe, wie sie im Strom des echten claude stehen


def rufen(server, werkzeug, eingaben):
    anfrage = urllib.request.Request(server["url"], method="POST", data=json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": werkzeug, "arguments": eingaben}}).encode(),
        headers={"Content-Type": "application/json", **server["headers"]})
    with urllib.request.urlopen(anfrage, timeout=20) as antwort:  # noqa: S310 (nur der eigene Dienst)
        ergebnis = json.load(antwort)["result"]
    text = "\n".join(t["text"] for t in ergebnis["content"] if t["type"] == "text")
    if ergebnis.get("isError"):
        ABGELEHNT.append(text)
    return text, bool(ergebnis.get("isError"))


def main():
    pruefen(sys.argv)
    server = json.load(open(wert(sys.argv, "--mcp-config")))["mcpServers"]["inbox"]
    frage = json.load(sys.stdin)["frage"]
    rufen(server, "frage_vorgang_lesen", {})
    text, _ = rufen(server, "frage_nachrichten_lesen", {})
    bloecke = re.split(r"(?m)^(?=Nachricht \d+)", text)
    schluessel = next((w for w in re.findall(r"\w{6,}", frage) if w not in ("Erfinde", "Zweimal", "Fremd")), "")
    treffer = sorted(int(re.match(r"Nachricht (\d+)", b).group(1)) for b in bloecke if re.match(r"Nachricht \d+", b) and schluessel and schluessel in b)
    fehler = False
    if frage.startswith("Erfinde"):
        _, f1 = rufen(server, "frage_antwort_geben", {"text": "Erfunden.", "belege": []})
        _, f2 = rufen(server, "frage_antwort_geben", {"text": "Erfunden.", "belege": [999999]})
        fehler = not (f1 and f2)  # beide müssen abgelehnt werden
    elif frage.startswith("Fremd"):
        _, f = rufen(server, "frage_antwort_geben", {"text": "Aus dem Nichts.", "belege": [int(frage.split()[1])]})
        fehler = not f
    elif treffer:
        _, f = rufen(server, "frage_antwort_geben", {"text": "Nachgestellte Antwort zu " + schluessel + ".", "belege": treffer})
        fehler = f
        if frage.startswith("Zweimal"):
            _, f2 = rufen(server, "frage_antwort_geben", {"text": "Noch einmal.", "belege": treffer})
            fehler = fehler or not f2
    zeilen = [{"type": "system", "subtype": "init"},
              *({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{i}", "is_error": True, "content": t}]}}
                for i, t in enumerate(ABGELEHNT)),
              {"type": "result", "subtype": "success", "is_error": fehler, "result": "Fertig.", "num_turns": 4, "duration_ms": 1000, "total_cost_usd": 0.02,
               "usage": {"input_tokens": 120, "output_tokens": 60, "cache_creation_input_tokens": 10, "cache_read_input_tokens": 5}}]
    print("\n".join(json.dumps(z) for z in zeilen))
    return 0


if __name__ == "__main__":
    sys.exit(main())
