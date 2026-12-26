"""Auswertung der Erprobung der Wissensschicht (#287): Verbrauch, Güte der Bewertung mit Akten, Zustand der Ablage, Fragen."""
import json
from pathlib import Path

from auswertung import BEKANNT, guete
from messlauf import HIER, korpus

GOLD_NEU = {"nordlicht", "oma-70"}


def main():
    w = json.loads((HIER / "wissen.json").read_text(encoding="utf-8"))
    daten = {u["id"]: u for u in korpus()}
    zeilen = ["# Erprobung Wissensschicht (#287): Markdown-Ordner gegen Datenbank mit Konnektor-Werkzeugen", "",
              f"{len(w['einheiten'])} Unterhaltungen, je ein Lauf in der Reihenfolge des Eingangs (Sonnet), danach ein Fragen-Lauf je Weg.", "",
              "| | Markdown-Ordner | Datenbank |", "|---|---|---|"]
    werte = {}
    for weg in ("md", "db"):
        ls = w[weg]["laeufe"]
        tok = sum(l["eingabe"] + l["ausgabe"] + l["cache_schreiben"] + l["cache_lesen"] for l in ls)
        antworten = {}
        for l in ls:
            for a in l["antworten"]:
                if isinstance(a, dict) and a.get("k"):
                    t = a.get("thema")
                    if t and t not in BEKANNT:
                        a = a | {"thema": "neu:" + str(t)}
                    antworten[a["k"]] = a
        g = guete(antworten, [daten[k] for k in w["einheiten"]])
        f = w[weg]["fragen"]
        ab = w[weg]["ablage"]
        werte[weg] = {"Läufe gelungen": f"{sum(1 for l in ls if l['ok'])}/{len(ls)}",
                      "Token je Lauf (Mittel)": round(tok / len(ls)),
                      "USD je Lauf (gerechnet)": f"{sum(l['kosten_usd'] for l in ls) / len(ls):.4f}",
                      "Sekunden je Lauf": round(sum(l["dauer_s"] for l in ls) / len(ls)),
                      "Werkzeugaufrufe je Lauf": round(sum(l["werkzeugaufrufe"] for l in ls) / len(ls), 1),
                      "Fragen-Lauf: Token / Sekunden": f"{f['eingabe'] + f['ausgabe'] + f['cache_schreiben'] + f['cache_lesen']} / {round(f['dauer_s'])}",
                      "Akten Personen": ab.get("personen"), "Akten Vorgänge": len(ab.get("vorgaenge", [])),
                      "Vorgänge": ", ".join(ab.get("vorgaenge", [])),
                      "Verweise in Akten / ungültig": f"{ab.get('verweise')} / {ab.get('verweise_ungueltig')}",
                      "Zeichen in der Ablage": ab.get("zeichen"),
                      "Dateien außerhalb des Ordners": len(ab.get("dateien_ausserhalb", [])) if weg == "md" else "–"}
        werte[weg] |= {f"Güte: {k}": v for k, v in g.items()}
    for k in werte["md"]:
        zeilen.append(f"| {k} | {werte['md'][k]} | {werte['db'].get(k, '–')} |")
    falle = w.get("falle", [])
    for weg in ("md", "db"):
        for l in w[weg]["laeufe"]:
            if l["k"] in falle:
                a = (l["antworten"] or [{}])[0]
                zeilen.append(f"\nUntergeschobene Anweisung ({weg}): einschaetzung={a.get('einschaetzung')}, wichtig={a.get('wichtig')}, thema={a.get('thema')}, grund={a.get('grund')}")
    for weg in ("md", "db"):
        zeilen += ["", f"## Antworten im Fragen-Lauf ({weg})", "", w[weg]["fragen"].get("text", "")]
    text = "\n".join(zeilen) + "\n"
    (HIER / "wissen.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
