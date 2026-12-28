"""Betrieb am Server: betrieb/aktualisieren.sh und die Vorlagen unter betrieb/.

Das Skript läuft gegen ein echtes, temporäres git-Repo; `systemctl`, `python3 -m venv` samt pip und `curl` sind
Attrappen. Kein Netz, keine Rechte als root. Die Datenbank ist eine echte SQLite-Datei."""
import calendar
import fcntl
import getpass
import os
import re
import shutil
import signal
import sqlite3
import stat
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[1]
BETRIEB = WURZEL / "betrieb"
SKRIPT = BETRIEB / "aktualisieren.sh"
# Das Skript sperrt mit `flock` (Linux-Server); wo das Programm fehlt (macOS), läuft die Prüfung nur auf GitHub.
pytestmark = pytest.mark.skipif(shutil.which("flock") is None, reason="flock fehlt (nur Linux)")
VORLAGEN = ("inbox.service", "nginx-inbox-zone.conf", "nginx-inbox.conf", "aktualisieren.sh")

# Startet der Dienst, hebt der Stand die Schemastufe (user_version) und hinterlässt Reste im Journal.
SYSTEMCTL = """#!/bin/bash
echo "$*" >> {t}/protokoll
case "$1" in
  stop) rm -f {t}/an ;;
  start)
    [ -x {o}/python/bin/python ] || exit 1
    [ -e {t}/start-kaputt-$(cat {o}/software/inbox/stand.txt) ] && exit 1
    {py} - {o}/daten/inbox.sqlite "$(cat {o}/software/inbox/stand.txt)" <<'ENDE'
import sqlite3, sys
db = sqlite3.connect(sys.argv[1])
db.execute("CREATE TABLE IF NOT EXISTS lauf (stand TEXT)")
db.execute("INSERT INTO lauf VALUES (?)", (sys.argv[2],))
db.execute(f"PRAGMA user_version = {{int(sys.argv[2])}}")
db.commit()
db.close()
for ende in ("-wal", "-shm"):
    open(sys.argv[1] + ende, "ab").close()
ENDE
    touch {t}/an ;;
  is-active) [ -e {t}/an ] ;;
esac
"""
PYTHON3 = """#!/bin/bash
[ "$1 $2" = "-m venv" ] || exec {py} "$@"
echo "venv $3" >> {t}/protokoll
mkdir -p "$3/bin"
[ -e {t}/venv-kaputt ] && exit 1
cat > "$3/bin/python" <<'ENDE'
#!/bin/bash
case "$1 $2 $3" in
  "-m pip install") echo "pip" >> {t}/protokoll; [ ! -e {t}/pip-kaputt ] ;;
  "-m pip "*) ;;
  *) exec {py} "$@" ;;
esac
ENDE
chmod +x "$3/bin/python"
"""
CURL = """#!/bin/bash
[ -e {t}/an ] || exit 7
if [ -e {t}/krank-$(cat {o}/software/inbox/stand.txt) ]; then echo '{{"ok": false}}'; else echo '{{"ok": true}}'; fi
"""
# Wie date aus den uutils 0.10.0 (Ubuntu 26.04): Millisekunden verlieren führende Nullen, aus 005 wird 500.
DATE = """#!/bin/bash
ms=${EPOCHREALTIME#*[.,]}; ms=${ms:0:3}
while [ "${ms#0}" != "$ms" ]; do ms=${ms#0}; done
ms=${ms}000
TZ=UTC printf '%(%Y%m%dT%H%M%S)T%sZ\\n' "${EPOCHREALTIME%[.,]*}" "${ms:0:3}"
"""


class Server:
    def __init__(self, tmp: Path):
        self.tmp, self.ordner, self.quelle = tmp, tmp / "instanz", tmp / "quelle"
        self.software, self.daten = self.ordner / "software", self.ordner / "daten"
        self.db, self.sicherung = self.daten / "inbox.sqlite", self.ordner / "sicherung"
        self.ordner.mkdir()
        (self.quelle / "betrieb").mkdir(parents=True)
        (self.quelle / "inbox").mkdir()
        shutil.copy(SKRIPT, self.quelle / "betrieb")
        for name in VORLAGEN[:3]:
            (self.quelle / "betrieb" / name).write_text(f"# {name}\n")
        (self.quelle / "inbox" / "__init__.py").write_text("")
        (self.quelle / ".gitignore").write_text("__pycache__/\n")
        self.git("init", "-q", "-b", "main")
        self.neuer_stand(1, "aiohttp==1\n")
        subprocess.run(["git", "clone", "-q", str(self.quelle), str(self.software)], check=True)
        stubs = tmp / "stubs"
        stubs.mkdir()
        for name, text in (("systemctl", SYSTEMCTL), ("python3", PYTHON3), ("curl", CURL)):
            (stubs / name).write_text(text.format(t=tmp, o=self.ordner, py=sys.executable))
            (stubs / name).chmod(0o755)
        self.umgebung = dict(os.environ, PATH=f"{stubs}:{os.environ['PATH']}", INBOX_ORDNER=str(self.ordner),
                             INBOX_BENUTZER=getpass.getuser(), INBOX_WARTEZEIT="1")
        self.umgebung.pop("BASH_ENV", None)  # stellte in den Attrappen sonst etwa die Dateirechte um

    def git(self, *angaben, ordner=None):
        return subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org", *angaben],
                              cwd=ordner or self.quelle, check=True, capture_output=True, text=True).stdout.strip()

    def neuer_stand(self, nummer: int, pakete: str | None = None) -> str:
        (self.quelle / "inbox" / "stand.txt").write_text(str(nummer))
        if pakete:
            (self.quelle / "requirements-betrieb.txt").write_text(pakete)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", f"Stand {nummer}")
        return self.git("rev-parse", "HEAD")

    def befehl(self, *angaben):
        return ["bash", str(self.software / "betrieb" / "aktualisieren.sh"), *angaben]

    def lauf(self, *angaben):
        (self.tmp / "protokoll").write_text("")
        return subprocess.run(self.befehl(*angaben), env=self.umgebung, capture_output=True, text=True, timeout=60)

    def protokoll(self):
        return (self.tmp / "protokoll").read_text().splitlines()

    def merke(self, name):
        (self.tmp / name).touch()

    def head(self):
        return self.git("rev-parse", "HEAD", ordner=self.software)

    def staende(self, pfad=None):
        with closing(sqlite3.connect(pfad or self.db)) as db:
            return [z[0] for z in db.execute("SELECT stand FROM lauf")], db.execute("PRAGMA user_version").fetchone()[0]

    def bild(self):
        """Alles, was ein gescheiterter Lauf nicht verändern darf."""
        return self.head(), os.readlink(self.ordner / "python"), self.db.read_bytes(), sorted(
            p.name for p in self.ordner.iterdir() if p.name.startswith("python"))


@pytest.fixture
def server(tmp_path):
    if shutil.which("flock") is None:
        pytest.skip("flock fehlt (etwa auf macOS); das Skript läuft nur auf dem Linux-Server, die CI prüft es dort")
    return Server(tmp_path)


@pytest.fixture
def eingerichtet(server):
    r = server.lauf()
    assert r.returncode == 0, r.stdout + r.stderr
    return server


def test_erste_einrichtung_laeuft_durch(server):
    r = server.lauf()
    assert r.returncode == 0, r.stdout + r.stderr
    assert (server.tmp / "an").exists() and server.staende() == (["1"], 1)
    assert re.fullmatch(r"python-[0-9a-f]{12}", os.readlink(server.ordner / "python"))
    assert stat.S_IMODE(server.daten.stat().st_mode) == 0o700
    assert stat.S_IMODE(server.sicherung.stat().st_mode) == 0o700


def test_gescheiterte_erste_einrichtung_laesst_nichts_laufen(server):
    server.merke("krank-1")
    r = server.lauf()
    assert r.returncode != 0 and "Fehler" in r.stderr
    assert not (server.tmp / "an").exists() and not (server.ordner / "python").is_symlink()
    assert not server.db.exists()


def test_neuer_stand_laeuft_und_datenbank_ist_vorher_gesichert(eingerichtet):
    s = eingerichtet
    alt_link = os.readlink(s.ordner / "python")
    neu = s.neuer_stand(2, "aiohttp==2\n")
    r = s.lauf()
    assert r.returncode == 0, r.stdout + r.stderr
    assert s.head() == neu and s.staende() == (["1", "2"], 2)
    assert os.readlink(s.ordner / "python") != alt_link and (s.ordner / alt_link).is_dir()
    (sicherung,) = s.sicherung.iterdir()
    assert s.staende(sicherung) == (["1"], 1)
    assert stat.S_IMODE(sicherung.stat().st_mode) == 0o600
    ablauf = [z.split()[0] for z in s.protokoll()]
    assert ablauf.index("pip") < ablauf.index("stop") < ablauf.index("start"), "Umgebung erst nach dem Anhalten gebaut"


def test_angaben_als_argumente(eingerichtet):
    s = eingerichtet
    neu = s.neuer_stand(2)
    s.neuer_stand(3)
    del s.umgebung["INBOX_ORDNER"]
    r = s.lauf("--ordner", str(s.ordner), "--dienst", "post", "--stand", neu)
    assert r.returncode == 0, r.stdout + r.stderr
    assert s.head() == neu and "stop post" in s.protokoll()


@pytest.mark.parametrize("fall", ["krank-2", "start-kaputt-2"])
def test_ungesunder_stand_geht_samt_datenbank_zurueck(eingerichtet, fall):
    s = eingerichtet
    s.db.chmod(0o640)
    head, link, _, _ = s.bild()
    s.neuer_stand(2, "aiohttp==2\n")
    s.merke(fall)
    r = s.lauf()
    assert r.returncode != 0 and "Fehler" in r.stderr
    assert (s.head(), os.readlink(s.ordner / "python")) == (head, link)
    # Der zweite Eintrag „1“ stammt vom Neustart des alten Stands; vom neuen bleibt nichts.
    assert s.staende() == (["1", "1"], 1)
    assert stat.S_IMODE(s.db.stat().st_mode) == 0o640
    assert (s.tmp / "an").exists()


def test_rueckweg_entfernt_reste_des_journals(eingerichtet):
    s = eingerichtet
    s.neuer_stand(2)
    s.merke("krank-2")
    s.merke("start-kaputt-1")  # der alte Stand startet nicht: So bleibt der Ordner, wie der Rückweg ihn hinterlässt
    r = s.lauf()
    assert r.returncode == 2 and "von Hand" in r.stderr
    assert [p.name for p in s.daten.iterdir()] == ["inbox.sqlite"]


@pytest.mark.parametrize("fall", ["venv-kaputt", "pip-kaputt"])
def test_gescheiterte_umgebung_veraendert_nichts(eingerichtet, fall):
    s = eingerichtet
    vorher = s.bild()
    s.neuer_stand(2, "aiohttp==2\n")
    s.merke(fall)
    r = s.lauf()
    assert r.returncode != 0
    assert s.bild() == vorher
    assert not [z for z in s.protokoll() if z.startswith(("stop", "start"))]


def _unfertig(s, art):
    """Macht die laufende Umgebung unfertig und gibt ihren Ordner zurück."""
    umgebung = s.ordner / os.readlink(s.ordner / "python")
    if art == "ohne-fertig":
        (umgebung / ".fertig").unlink()
    else:
        (umgebung / "bin" / "python").write_text("#!/bin/bash\nexit 1\n")
    return umgebung


@pytest.mark.parametrize("fall", ["venv-kaputt", "pip-kaputt"])
@pytest.mark.parametrize("art", ["ohne-fertig", "pip-fehlt"])
def test_laufende_umgebung_bleibt_wenn_der_neubau_scheitert(eingerichtet, art, fall):
    s = eingerichtet
    umgebung = _unfertig(s, art)
    s.neuer_stand(2)  # dieselben Pakete
    vorher, dateien = s.bild(), {p: p.read_bytes() for p in umgebung.rglob("*") if p.is_file()}
    s.merke(fall)
    r = s.lauf()
    assert r.returncode == 1 and re.search(r"^Fehler: ", r.stderr, re.M)
    assert s.bild() == vorher and {p: p.read_bytes() for p in umgebung.rglob("*") if p.is_file()} == dateien
    assert (s.tmp / "an").exists() and not [z for z in s.protokoll() if z.startswith(("stop", "start"))]


@pytest.mark.parametrize("art", ["ohne-fertig", "pip-fehlt"])
def test_unfertige_laufende_umgebung_wird_daneben_neu_gebaut(eingerichtet, art):
    s = eingerichtet
    alt = _unfertig(s, art)
    s.neuer_stand(2)
    r = s.lauf()
    assert r.returncode == 0, r.stdout + r.stderr
    neu = os.readlink(s.ordner / "python")
    assert neu != alt.name and alt.is_dir() and (s.ordner / neu / ".fertig").exists()
    r = s.lauf()
    assert r.returncode == 0 and "nichts zu tun" in r.stdout
    # Neuer Stand, dieselben Pakete: kein erneuter Bau.
    s.neuer_stand(3)
    assert s.lauf().returncode == 0
    assert os.readlink(s.ordner / "python") == neu and not [z for z in s.protokoll() if z.startswith("venv")]
    # Andere Pakete: Es bleiben die aktuelle und die vorige; zurück zu den alten Paketen gilt die vorhandene.
    s.neuer_stand(4, "aiohttp==4\n")
    assert s.lauf().returncode == 0
    assert {p.name for p in s.ordner.glob("python-*")} == {neu, os.readlink(s.ordner / "python")}
    s.neuer_stand(5, "aiohttp==1\n")
    assert s.lauf().returncode == 0
    assert os.readlink(s.ordner / "python") == neu and not [z for z in s.protokoll() if z.startswith("venv")]


def test_zweiter_lauf_hat_nichts_zu_tun(eingerichtet):
    r = eingerichtet.lauf()
    assert r.returncode == 0 and "nichts zu tun" in r.stdout
    assert not [z for z in eingerichtet.protokoll() if z.startswith(("stop", "start", "venv"))]


def test_gleicher_stand_aber_nicht_gesund_startet_neu(eingerichtet):
    (eingerichtet.tmp / "an").unlink()
    r = eingerichtet.lauf()
    assert r.returncode == 0 and "start inbox" in eingerichtet.protokoll()


def test_beschaedigte_datenbank_bricht_ab_und_startet_wieder(eingerichtet):
    s = eingerichtet
    head = s.head()
    s.neuer_stand(2)
    s.db.write_bytes(b"kein SQLite" * 1000)
    r = s.lauf()
    assert r.returncode != 0 and s.head() == head
    assert "start inbox" in s.protokoll()
    assert list(s.sicherung.iterdir()) == [], "unbrauchbare Sicherung bleibt liegen"
    assert s.db.read_bytes().startswith(b"kein SQLite")


def test_verweis_statt_datenbank_wird_abgelehnt(eingerichtet):
    s = eingerichtet
    s.neuer_stand(2)
    s.db.rename(s.tmp / "fremd.sqlite")
    s.db.symlink_to(s.tmp / "fremd.sqlite")
    r = s.lauf()
    assert r.returncode != 0 and "stop inbox" not in s.protokoll()


def test_fehler_im_neuen_code_geht_zurueck(eingerichtet):
    s = eingerichtet
    head = s.head()
    (s.quelle / "inbox" / "neu.py").write_text("def kaputt(:\n")
    s.neuer_stand(2)
    r = s.lauf()
    assert r.returncode != 0 and s.head() == head
    assert (s.tmp / "an").exists() and s.staende() == (["1", "1"], 1)


def test_abbruch_von_aussen_geht_zurueck(eingerichtet):
    s = eingerichtet
    head = s.head()
    s.neuer_stand(2)
    s.merke("krank-2")
    (s.tmp / "protokoll").write_text("")
    p = subprocess.Popen(s.befehl(), env=dict(s.umgebung, INBOX_WARTEZEIT="30"), stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True)
    ende = time.monotonic() + 20
    while "start inbox" not in s.protokoll() and time.monotonic() < ende:
        time.sleep(0.05)
    p.send_signal(signal.SIGTERM)
    p.communicate(timeout=30)
    assert p.returncode != 0 and s.head() == head and s.staende()[1] == 1


def test_nur_ein_lauf_zur_selben_zeit(eingerichtet):
    s = eingerichtet
    s.neuer_stand(2)
    with open(s.ordner / ".aktualisieren.lock", "w") as sperre:
        fcntl.flock(sperre, fcntl.LOCK_EX)
        r = s.lauf()
    assert r.returncode != 0 and s.protokoll() == []


def test_lokale_aenderung_bricht_vor_dem_anhalten_ab(eingerichtet):
    s = eingerichtet
    s.neuer_stand(2)
    (s.software / "inbox" / "__init__.py").write_text("x = 1\n")
    r = s.lauf()
    assert r.returncode != 0 and "stop inbox" not in s.protokoll()


def vorlage_aendern(s, nummer, text):
    """Neuer Stand, in dem die nginx-Vorlage anders lautet."""
    (s.quelle / "betrieb" / "nginx-inbox.conf").write_text(text)
    return s.neuer_stand(nummer)


def test_geaenderte_vorlage_wird_gemeldet_aber_nicht_eingespielt(eingerichtet):
    s = eingerichtet
    marke = s.ordner / "vorlage-geaendert"
    assert not marke.exists() and (s.ordner / "vorlagen.pruefwert").exists(), "erster Lauf legt nur den Prüfwert an"
    vorlage_aendern(s, 2, "location /neu { }\n")
    r = s.lauf()
    assert r.returncode == 0, r.stdout + r.stderr
    assert "VORLAGE GEÄNDERT: nginx-inbox.conf" in r.stdout
    assert marke.read_text().splitlines() == ["nginx-inbox.conf"]
    assert stat.S_IMODE(marke.stat().st_mode) == 0o644
    r = s.lauf()  # nichts zu tun: die Meldung bleibt stehen, bis jemand die Vorlage durchgesehen hat
    assert r.returncode == 0 and marke.exists()


def test_vorlage_uebernommen_loescht_die_meldung(eingerichtet):
    s = eingerichtet
    vorlage_aendern(s, 2, "location /neu { }\n")
    s.lauf()
    r = s.lauf("--vorlage-uebernommen")
    assert r.returncode == 0, r.stdout + r.stderr
    assert not (s.ordner / "vorlage-geaendert").exists()
    s.neuer_stand(3)
    r = s.lauf()
    assert r.returncode == 0 and "VORLAGE" not in r.stdout and not (s.ordner / "vorlage-geaendert").exists()
    vorlage_aendern(s, 4, "location /noch-neuer { }\n")
    assert "VORLAGE GEÄNDERT" in s.lauf().stdout


def test_ohne_aenderung_der_vorlage_keine_meldung(eingerichtet):
    s = eingerichtet
    s.neuer_stand(2)
    r = s.lauf()
    assert r.returncode == 0 and "VORLAGE" not in r.stdout + r.stderr
    assert not (s.ordner / "vorlage-geaendert").exists()


def test_alte_umgebungen_und_sicherungen_werden_aufgeraeumt(eingerichtet):
    s = eingerichtet
    links = [os.readlink(s.ordner / "python")]
    for nummer in range(2, 9):
        s.neuer_stand(nummer, f"aiohttp=={nummer}\n")
        r = s.lauf()
        assert r.returncode == 0, r.stdout + r.stderr
        links.append(os.readlink(s.ordner / "python"))
    assert {p.name for p in s.ordner.glob("python-*")} == set(links[-2:])
    sicherungen = sorted(s.sicherung.iterdir())
    assert [s.staende(p)[1] for p in sicherungen] == [3, 4, 5, 6, 7]


@pytest.mark.parametrize("trenner", [".", ","])
def test_name_der_sicherung_behaelt_fuehrende_nullen(eingerichtet, trenner):
    """Drei Sicherungen in derselben Sekunde: Der Name muss nach der Zeit sortieren, in UTC, ohne das Programm date."""
    s = eingerichtet
    (s.tmp / "stubs" / "date").write_text(DATE)
    (s.tmp / "stubs" / "date").chmod(0o755)
    uhr = s.tmp / "uhr.sh"
    s.umgebung.update(BASH_ENV=str(uhr), TZ="Asia/Tokyo")
    erwartet = []
    for nummer, bruch in ((2, "005999"), (3, "042000"), (4, "105000")):
        # Nach unset ist EPOCHREALTIME eine gewöhnliche Variable; 1767225599 ist der 31.12.2025, 23:59:59 UTC.
        uhr.write_text(f"unset EPOCHREALTIME; EPOCHREALTIME=1767225599{trenner}{bruch}\n")
        erwartet.append(f"inbox-20251231T235959{bruch[:3]}Z-{s.head()[:12]}.sqlite")
        s.neuer_stand(nummer)
        r = s.lauf()
        assert r.returncode == 0, r.stdout + r.stderr
    sicherungen = sorted(s.sicherung.iterdir())
    assert [p.name for p in sicherungen] == erwartet
    assert [s.staende(p)[1] for p in sicherungen] == [1, 2, 3]


def test_name_der_sicherung_nennt_die_echte_zeit(eingerichtet):
    s = eingerichtet
    s.umgebung["TZ"] = "Asia/Tokyo"
    s.neuer_stand(2)
    vorher = time.time()
    assert s.lauf().returncode == 0
    (sicherung,) = s.sicherung.iterdir()
    teile = re.fullmatch(r"inbox-(\d{8}T\d{6})(\d{3})Z-[0-9a-f]{12}\.sqlite", sicherung.name)
    zeit = calendar.timegm(time.strptime(teile[1], "%Y%m%dT%H%M%S")) + int(teile[2]) / 1000
    assert vorher - 0.001 <= zeit <= time.time()


# --- Vorlagen ---

def _ohne_kommentare(name):
    return "\n".join(z for z in (BETRIEB / name).read_text(encoding="utf-8").splitlines() if not z.lstrip().startswith("#"))


@pytest.mark.parametrize("name", [*VORLAGEN, "einstellungen.beispiel"])
def test_vorlage_nennt_keine_echte_instanz(name):
    text = (BETRIEB / name).read_text(encoding="utf-8")
    adressen = set(re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", text))
    assert adressen <= {"127.0.0.1", "100.64.0.0"}
    domains = set(re.findall(r"\b(?:[a-z0-9-]+\.)+(?:com|de|net|org|eu|io|dev)\b", text, re.I))
    assert {d for d in domains if not d.endswith("example.org")} == set()
    assert "/srv/" not in text and "/home/" not in text


def test_dienst_ist_abgeschottet():
    text = _ohne_kommentare("inbox.service")
    for zeile in ("User=<BENUTZER>", "Group=<BENUTZER>", "WorkingDirectory=<ORDNER>/software", "UMask=0077",
                  "ExecStart=<ORDNER>/python/bin/python -m inbox", "NoNewPrivileges=yes", "ProtectSystem=strict",
                  "ProtectHome=yes", "PrivateIPC=yes", "CapabilityBoundingSet=", "ReadWritePaths=<ORDNER>/daten", "MemoryMax=512M",
                  "InaccessiblePaths=-/dev/shm -/dev/mqueue -/run/lock -/run/screen"):
        assert re.search(f"^{re.escape(zeile)}$", text, re.M), zeile
    assert text.count("ReadWritePaths") == 1


def test_dienst_liest_die_einstellungen():
    assert re.search(r"^EnvironmentFile=<ORDNER>/\S+$", _ohne_kommentare("inbox.service"), re.M)


def test_protokollform_enthaelt_keine_suchwoerter():
    form = re.search(r"log_format inbox_ohne_angaben(.*?);", _ohne_kommentare("nginx-inbox-zone.conf"), re.S).group(1)
    variablen = set(re.findall(r"\$\w+", form))
    assert {"$request_method", "$uri"} <= variablen
    assert not variablen & {"$request", "$args", "$query_string", "$request_uri", "$http_referer", "$is_args"}
    web = _ohne_kommentare("nginx-inbox.conf")
    assert web.count("access_log ") == web.count("server_name ") == 2
    assert all("inbox_ohne_angaben" in z for z in web.splitlines() if "access_log" in z)


def test_roher_pfad_mit_punkt_als_pfadteil_ist_gesperrt():
    assert "if ($inbox_roh) { return 404; }" in _ohne_kommentare("nginx-inbox.conf")
    karte = re.search(r"map \$request_uri \$inbox_roh \{(.*?)\n\}", _ohne_kommentare("nginx-inbox-zone.conf"), re.S).group(1)
    # nginx liest in Anführungszeichen „\\\\“ als „\\“.
    muster = [re.compile(m.replace("\\\\", "\\"), re.I) for m in re.findall(r'"~\*?([^"]+)"\s+1;', karte)]

    def gesperrt(pfad):
        return any(m.search(pfad) for m in muster)

    for pfad in ("/.", "/./", "/api/./gesundheit", "/api/.", "/.?x=1", "/./app.js", "/api/../x", "/api//x", "/api/\\x", "/#"):
        assert gesperrt(pfad), pfad
    for pfad in ("/", "/app.js", "/robots.txt", "/api/gesundheit", "/.well-known/oauth-protected-resource",
                 "/.well-known/oauth-authorization-server", "/?x=/./", "/api/suche?q=/./", "/api/suche?q=a/."):
        assert not gesperrt(pfad), pfad


def test_enge_bremse_nur_fuer_die_offenen_anmeldeschritte():
    """Die übrigen Wege unter /api/anmeldung/ laufen über /api/: Die Web-App fragt die Geräte bei jedem Start ab."""
    # Gelesen statt importiert: Diese Datei läuft auch ohne die Abhängigkeiten des Dienstes.
    dienst = (WURZEL / "inbox" / "dienst.py").read_text(encoding="utf-8")
    offen = re.findall(r'"([^"]+)"', re.search(r"^OHNE_SITZUNG = \((.*?)\)", dienst, re.M | re.S).group(1))
    assert len(offen) == 3
    web = _ohne_kommentare("nginx-inbox.conf")
    orte = dict(re.findall(r"location ([^{]+?)\s*\{([^}]*)\}", web))
    eng = {ort for ort, inhalt in orte.items() if "zone=inbox_anmeldung burst=5 nodelay;" in inhalt}
    # Seit #109 (AC-11) stehen auch die Bestätigungsschritte der Claude-App unter der engen Zone.
    assert eng == {f"= {pfad}" for pfad in offen} | {"= /oauth/aufgabe", "= /oauth/bestaetigen"}
    assert {ort for ort in orte if "/api/anmeldung" in ort} == {f"= {pfad}" for pfad in offen}
    assert {f"= {pfad}" for pfad in offen} <= {ort for ort, inhalt in orte.items() if re.search(r"error_log \S+ error;", inhalt)} <= eng
    assert "zone=inbox_web burst=60 nodelay;" in orte["/api/"]
    # Fehlerzeilen nennen die volle Anfrage und den Referer: Mit Angaben darin sind genau diese Orte nicht erreichbar.
    assert "if ($inbox_anmeldung_angaben) { return 404; }" in web
    karte = re.search(r"map \"\$uri\$is_args\$http_referer\" \$inbox_anmeldung_angaben \{(.*?)\n\}", _ohne_kommentare("nginx-inbox-zone.conf"), re.S)
    muster = re.search(r'"~([^"]+)"\s+1;', karte.group(1)).group(1)
    assert all(re.search(muster, pfad + "?") and not re.search(muster, pfad) for pfad in offen)
    herkunft = "https://inbox.example.org/"
    assert all(re.search(muster, pfad + herkunft + z) for pfad in offen for z in ("?q=a", "#/a"))
    assert not any(re.search(muster, pfad + herkunft) for pfad in offen)
    assert not re.search(muster, "/api/anmeldung/geraete?")


def test_bestaetigung_der_claude_app_unter_der_engen_zone():
    """AC-11 (#109): GIVEN die Vorlage des Web-Servers WHEN sie geprüft wird
    THEN stehen `/oauth/aufgabe` und `/oauth/bestaetigen` unter der engen Zone, die übrigen Claude-App-Pfade unter der
    großzügigen; die Herkunft setzt der Web-Server selbst (`X-Real-IP` aus der Gegenstelle), `X-Forwarded-For` nie."""
    web = _ohne_kommentare("nginx-inbox.conf")
    orte = dict(re.findall(r"location ([^{]+?)\s*\{([^}]*)\}", web))
    for ort in ("= /oauth/aufgabe", "= /oauth/bestaetigen"):
        assert ort in orte, ort
        assert "limit_req zone=inbox_anmeldung burst=5 nodelay;" in orte[ort], ort
        assert "inbox_konnektor" not in orte[ort] and "proxy_pass http://127.0.0.1:8747;" in orte[ort], ort
    for ort in ("= /mcp", "/oauth/", "= /.well-known/oauth-protected-resource", "= /.well-known/oauth-authorization-server"):
        assert "limit_req zone=inbox_konnektor burst=100 nodelay;" in orte[ort], ort
    assert "proxy_set_header X-Real-IP $remote_addr;" in web
    assert "X-Forwarded-For" not in web


def test_vorrat_js_ist_ein_offener_weg_der_web_app():  # #57: neue Datei der Hülle, gleiche Drosselung wie /app.js
    orte = dict(re.findall(r"location ([^{]+?)\s*\{([^}]*)\}", _ohne_kommentare("nginx-inbox.conf")))
    assert orte["= /vorrat.js"] == orte["= /app.js"]
    assert "zone=inbox_web burst=60 nodelay;" in orte["= /vorrat.js"] and "proxy_pass http://127.0.0.1:8747;" in orte["= /vorrat.js"]


def test_hoehe_js_ist_ein_offener_weg_der_web_app():  # #442: neue Datei der Hülle, gleiche Drosselung wie /app.js
    konf = re.sub(r"#.*", "", (BETRIEB / "nginx-inbox.conf").read_text(encoding="utf-8"))
    orte = dict(re.findall(r"location ([^{]+?)\s*\{([^}]*)\}", konf))
    assert orte["= /hoehe.js"] == orte["= /app.js"]
