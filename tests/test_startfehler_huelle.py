"""Hülle des Startfehler-Fängers (#445): offener Weg, in der Hülle, vor dem Modul geladen, Texte in beiden Sprachen."""
import re
from pathlib import Path

from inbox import texte
from inbox.seiten import DATEIEN, HUELLE, OFFEN
from test_betrieb import BETRIEB

ORDNER = Path(__file__).parent.parent / "inbox" / "oberflaeche"


def test_faenger_ist_offene_huelle():
    assert "/startfehler.js" in DATEIEN and "/startfehler.js" in HUELLE and "/startfehler.js" in OFFEN


def test_faenger_laedt_vor_dem_modul_und_ohne_inline_skript():
    html = (ORDNER / "index.html").read_text(encoding="utf-8")
    assert html.index('src="/startfehler.js"') < html.index('type="module"')
    assert "<script>" not in html  # strenge CSP ohne unsafe-inline (PWA-12)


def test_app_setzt_den_merker_als_letztes_im_start():
    app = (ORDNER / "app.js").read_text(encoding="utf-8")
    assert re.search(r"window\.__startFertig = true;[^\n]*\n\}\s*\n\s*fahrtStarten", app)


def test_texte_in_beiden_sprachen():
    for sprache in ("de", "en"):
        for k in ("titel", "satz", "neu_laden"):
            assert texte.KATALOGE[sprache][f"web.startfehler.{k}"]


def test_nginx_laesst_den_faenger_durch():
    konf = re.sub(r"#.*", "", (BETRIEB / "nginx-inbox.conf").read_text(encoding="utf-8"))
    orte = dict(re.findall(r"location ([^{]+?)\s*\{([^}]*)\}", konf))
    assert orte["= /startfehler.js"] == orte["= /app.js"]
