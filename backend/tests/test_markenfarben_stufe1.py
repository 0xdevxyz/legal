"""
Banner Stufe 1 (Plan complyo-banner-verlaesslich, Entscheidung E1 vom 30.11.2026):
die Bannerfarbe ist die Marke der Website.

Vier Ursachen, gemessen am 22.10.2026 an den zehn Websites des Kontos 5, je ein Waechter:

1. farbvorschlag dunkelte Haupt- und Akzentfarbe fuer weisse Schrift ab, obwohl das Widget
   die Knopfschrift selbst waehlt: Gelb #fdeb1e wurde Olive. Jetzt bleibt die Farbe; unter
   3:1 Flaechenkontrast zum Bannergrund gibt es nur einen Hinweis und im Widget einen Rand.
2. Der Consent-Selektor schloss alles mit "complyo" in id/class aus, also auch
   <main id="complyo-main"> aus unserer eigenen Strukturreparatur (loqal.io: "nichts Buntes").
3. Links zaehlten je Element und ueberstimmten Knoepfe (complyo.de: Navigationsgrau).
4. Plattform-Knoepfe (WhatsApp-Gruen) galten als Akzent.

Der Browser-Teil braucht Chromium. Lokal: COMPLYO_TEST_CHROMIUM auf die Programmdatei.
"""
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from compliance_engine.markenfarben import farbvorschlag, kontrast
from compliance_engine.markenfarben_gerendert import (
    CONSENT_SELEKTOR, ROLLEN_KAPPE, bewerte_farbproben,
)

_BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _roh(primary, accent="#203556", text="#222222", bg="#ffffff"):
    return {"scraped": True, "primary_color": primary, "accent_color": accent,
            "text_color": text, "bg_color": bg}


# --------------------------------------------------------------------------- 1

class TestMarkeBleibt:
    def test_gelb_bleibt_gelb(self):
        v = farbvorschlag(_roh("#fdeb1e", "#e0ce01"))
        assert v["farben"]["primary_color"] == "#fdeb1e"
        assert v["farben"]["accent_color"] == "#e0ce01"
        assert v["angepasst"] == []

    def test_mint_bleibt_mint(self):
        v = farbvorschlag(_roh("#7dd3c8", "#1f2937"))
        assert v["farben"]["primary_color"] == "#7dd3c8"

    def test_unter_drei_zu_eins_nur_hinweis_mit_rand(self):
        v = farbvorschlag(_roh("#fdeb1e"))
        felder = [h["feld"] for h in v["hinweise"]]
        assert felder == ["primary_color"]
        rand = v["hinweise"][0]["rand"]
        assert kontrast(rand, "#ffffff") >= 3.0
        # minimal: nicht bis 4,5:1 abgedunkelt, sonst ist es wieder Olive
        assert kontrast(rand, "#ffffff") < 4.0

    def test_dunkle_marke_ohne_hinweis(self):
        v = farbvorschlag(_roh("#006666", "#005151"))
        assert v["hinweise"] == []
        assert v["farben"]["primary_color"] == "#006666"

    def test_unlesbarer_text_wird_weiter_angepasst(self):
        """Fliesstext auf Bannergrund bleibt eine echte Pflicht (4,5:1)."""
        v = farbvorschlag(_roh("#006666", text="#dddddd", bg="#ffffff"))
        assert [a["feld"] for a in v["angepasst"]] == ["text_color"]
        assert kontrast(v["farben"]["text_color"], "#ffffff") >= 4.5


# --------------------------------------------------------------------------- 3, 4

class TestGewichtung:
    def test_viele_links_schlagen_keinen_knopf(self):
        proben = [{"rolle": "link", "farbe": "rgb(75, 85, 99)"} for _ in range(300)]
        proben += [{"rolle": "link", "farbe": "rgb(168, 95, 0)"} for _ in range(30)]
        proben += [{"rolle": "knopf", "farbe": "rgb(17, 24, 39)"} for _ in range(3)]
        erg = bewerte_farbproben(proben)
        assert erg["primary_color"] == "#111827"

    def test_kappe_je_rolle_und_farbe(self):
        viele = [{"rolle": "knopf", "farbe": "rgb(200, 20, 20)"} for _ in range(50)]
        wenige = [{"rolle": "knopf", "farbe": "rgb(20, 20, 200)"} for _ in range(ROLLEN_KAPPE)]
        kopf = [{"rolle": "kopf", "farbe": "rgb(20, 20, 200)"}]
        erg = bewerte_farbproben(viele + wenige + kopf)
        assert erg["primary_color"] == "#1414c8"

    def test_whatsapp_gruen_ist_nie_akzent(self):
        from website_crawler import PLATTFORM_STANDARDFARBEN
        assert "#25d366" in PLATTFORM_STANDARDFARBEN
        proben = [{"rolle": "knopf", "farbe": "rgb(247, 154, 72)"} for _ in range(3)]
        proben += [{"rolle": "knopf", "farbe": "rgb(37, 211, 102)"} for _ in range(5)]
        erg = bewerte_farbproben(proben, PLATTFORM_STANDARDFARBEN)
        assert erg["primary_color"] == "#f79a48"
        assert erg["accent_color"] != "#25d366"


# --------------------------------------------------------------------------- 2

def test_selektor_schliesst_eigene_strukturreparatur_nicht_aus():
    assert '[id*="complyo"' not in CONSENT_SELEKTOR
    assert '[class*="complyo"' not in CONSENT_SELEKTOR
    assert "#complyo-banner" in CONSENT_SELEKTOR
    assert "#complyo-a11y-widget" in CONSENT_SELEKTOR


SEITE = """<!doctype html><html class="complyo-high-contrast"><body class="complyo-scaled-text">
<header style="background:#fff;height:60px">Kopf</header>
<main id="complyo-main">
  <h1>Willkommen</h1>
  <a class="btn" href="#" style="display:inline-block;padding:12px;background:rgb(25,231,208)">Audit sichern</a>
  <button class="btn" style="background:rgb(25,231,208)">Los</button>
</main>
<div id="complyo-banner" class="complyo-cookie-banner">
  <button class="complyo-btn complyo-btn-primary" style="background:rgb(200,0,120)">Alle akzeptieren</button>
  <button class="complyo-btn" style="background:rgb(200,0,120)">Nur essenzielle</button>
</div>
<div id="complyo-a11y-widget"><button style="background:rgb(200,0,120)">A11y</button></div>
</body></html>"""


class _H(BaseHTTPRequestHandler):
    def do_GET(self):
        daten = SEITE.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(daten)))
        self.end_headers()
        self.wfile.write(daten)

    def log_message(self, *a):
        pass


def test_browser_main_complyo_main_zaehlt_banner_nicht():
    pw_mod = pytest.importorskip("playwright.sync_api")
    from compliance_engine import markenfarben_gerendert as mg

    server = HTTPServer(("127.0.0.1", 0), _H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with pw_mod.sync_playwright() as pw:
            try:
                browser = pw.chromium.launch(
                    args=["--no-sandbox"], executable_path=os.environ.get("COMPLYO_TEST_CHROMIUM") or None)
            except Exception as e:  # pragma: no cover - ohne Chromium
                pytest.skip(f"kein Chromium: {e}")
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            proben = page.evaluate(mg.PROBEN_JS, CONSENT_SELEKTOR)
            browser.close()
    finally:
        server.shutdown()
    erg = bewerte_farbproben(proben)
    assert erg is not None, "nichts Buntes: <main id=complyo-main> wurde ausgeschlossen"
    assert erg["primary_color"] == "#19e7d0"
    assert "#c80078" not in erg["raw_candidates"], "eigener Banner/Widget-Knopf als Marke gezaehlt"


# --------------------------------------------------------------------------- Widget

def test_widget_rand_statt_abdunkeln():
    js = open(os.path.join(_BACKEND, "widgets", "cookie_banner_v2.js"), encoding="utf-8").read()
    assert "static knopfRand(" in js
    regel = re.search(r"\.complyo-btn-primary \{(.*?)\n\s*\}\n", js, re.S).group(1)
    assert "${primaryColor}" in regel and "${primaryRand}" in regel
