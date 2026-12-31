"""Meldet Ausfälle bekannter Wackeltests am zugehörigen Ticket (#347).

Läuft nach jedem nicht grünen Lauf von „Tests“ (.github/workflows/wackeltests.yml), je Versuch einmal; ein Neustart des Laufs verdeckt
den Ausfall also nicht. Ein Ticket gehört zu einem Test, wenn es das Etikett `wackeltest` trägt und den Testnamen in Titel oder
Text nennt. Geschlossene Tickets werden dabei wieder geöffnet. Protokolle sind Daten: Sie werden nur zitiert, nie ausgeführt.
"""
import json
import os
import re
import urllib.request

ETIKETT = "wackeltest"
SPUR_LAENGE = 12000  # Zeichen je Ausfall, vom Ende her: dort steht der Fehler (ein Kommentar fasst 65536)
_VORSPANN = re.compile(r"^\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z ?")
_FARBE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_KOPF = re.compile(r"^_+ (?:ERROR at \w+ of )?(?:\w+\.)*(test_\w+)(?:\[(.*)\])? _+$")
_ENDE = re.compile(r"^(=+ .* =+|\d+ (failed|passed|error).* in .*|##\[error\].*)$")


def ausfaelle(protokoll: str) -> list[tuple[str, str, str]]:
    """(Test, Browser oder andere Variante, Fehlerspur) je ausgefallenem Test im Protokoll eines Jobs."""
    ergebnis, offen = [], None
    for zeile in protokoll.splitlines():
        zeile = _FARBE.sub("", _VORSPANN.sub("", zeile))
        kopf = _KOPF.match(zeile)
        if kopf or _ENDE.match(zeile):
            offen = None
        if kopf:
            offen = []
            ergebnis.append((kopf[1], kopf[2] or "", offen))
        elif offen is not None:
            offen.append(zeile)
    return [(test, variante, "\n".join(spur).strip()) for test, variante, spur in ergebnis]


def ticket_zu(test: str, tickets: list[dict]) -> dict | None:
    """Das Ticket zum Test: ein offenes vor einem geschlossenen, sonst das neueste."""
    passend = [t for t in tickets if re.search(rf"\b{re.escape(test)}\b", f"{t['title']}\n{t.get('body') or ''}")]
    return max(passend, key=lambda t: (t["state"] == "open", t["number"]), default=None)


def kommentar(lauf: dict, treffer: list[tuple[str, str, str, str]]) -> str:
    """Der Text am Ticket; `treffer` sind (Job, Test, Variante, Spur)."""
    adresse = f"{lauf['html_url']}/attempts/{lauf['run_attempt']}"
    teile = [f"**Ausfall in der CI** (automatisch gemeldet): [Lauf {lauf['id']}, Versuch {lauf['run_attempt']}]({adresse}), "
             f"Stand {lauf['head_sha'][:10]}, {lauf['run_started_at']}.\n\n"
             "Der Ausfall kann auch an der geprüften Änderung liegen; das zeigt die Spur."]
    for job, test, variante, spur in treffer:
        if len(spur) > SPUR_LAENGE:
            spur = "[Anfang gekürzt]\n" + spur[-SPUR_LAENGE:]
        variante = variante.replace("`", "'")
        teile.append(f"`{test}`, Browser: {f'`{variante}`' if variante else 'keiner'}, {job}\n\n"
                     f"```text\n{spur.replace('```', chr(39) * 3)}\n```")
    return "\n\n".join(teile)[:65000]


def melden(github, lauf_nr: str, versuch: str) -> list[int]:
    """Kommentiert je betroffenem Ticket einmal und öffnet geschlossene; gibt die Nummern zurück."""
    lauf = github("GET", f"/actions/runs/{lauf_nr}/attempts/{versuch}")
    jobs = github("GET", f"/actions/runs/{lauf_nr}/attempts/{versuch}/jobs?per_page=100")["jobs"]
    tickets = [t for t in github("GET", f"/issues?labels={ETIKETT}&state=all&per_page=100") if "pull_request" not in t]
    je_ticket: dict[int, list] = {}
    for job in jobs:
        if job["conclusion"] != "failure":
            continue
        for test, variante, spur in ausfaelle(github("GET", f"/actions/jobs/{job['id']}/logs")):
            ticket = ticket_zu(test, tickets)
            print(f"{job['name']}: {test}[{variante}] -> {'#' + str(ticket['number']) if ticket else 'kein Wackeltest-Ticket'}")
            if ticket:
                je_ticket.setdefault(ticket["number"], []).append((job["name"], test, variante, spur))
    zustand = {t["number"]: t["state"] for t in tickets}
    for nummer, treffer in je_ticket.items():
        github("POST", f"/issues/{nummer}/comments", {"body": kommentar(lauf, treffer)})
        if zustand[nummer] == "closed":
            github("PATCH", f"/issues/{nummer}", {"state": "open"})
    return list(je_ticket)


def _github(methode: str, pfad: str, daten: dict | None = None):
    anfrage = urllib.request.Request(f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}{pfad}", method=methode,
                                     data=json.dumps(daten).encode() if daten else None, headers={"Accept": "application/vnd.github+json"})
    # Protokolle liegen hinter einer Weiterleitung zu einem fremden Speicher: Der Schlüssel geht nicht mit.
    anfrage.add_unredirected_header("Authorization", f"Bearer {os.environ['GITHUB_TOKEN']}")
    with urllib.request.urlopen(anfrage, timeout=60) as antwort:
        text = antwort.read().decode("utf-8", errors="replace")
    return text if pfad.endswith("/logs") else json.loads(text)


if __name__ == "__main__":
    print("Gemeldet:", melden(_github, os.environ["LAUF"], os.environ["VERSUCH"]) or "nichts")
