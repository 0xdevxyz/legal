"""
Gestalt des Cookie-Banners ab Widget 3.0.0, im echten Browser.

Der Banner wurde am 04.12.2026 neu aufgebaut: ein Reiter je Kategorie, Dienste
als aufklappbare Zeilen mit Schalter, drei gleich grosse Knoepfe, darunter
"Zurueck" und die Rechtslinks. Bewacht wird hier, was dabei entschieden wurde
und was man beim naechsten Eingriff leicht wieder verliert:

  * Die Kundenseite ueberschreibt den Banner nicht. Auf spedition-mahn.de
    faerbte das Theme alle drei Knoepfe goldgelb und setzte einen Schatten
    darunter; jede Angabe des Banners traegt deshalb !important (hart()).
  * Annehmen und Ablehnen sind gleich gross und gleich gefaerbt, in beiden
    Ebenen. Keiner der beiden Wege ist der leichtere.
  * Ein Reiter erscheint nur, wenn in der Kategorie etwas steht. Ein leerer
    Reiter fragt nach einer Einwilligung ohne Anlass.
  * Die gesonderte Drittland-Einwilligung steht nur da, wenn ein Dienst sie
    verlangt, und sie wird gespeichert (der Blocker sperrt sonst weiter).
  * "Zurueck" und Escape fuehren zum Banner zurueck, solange er noch auf eine
    Entscheidung wartet.

Chromium muss installiert sein. Lokal: COMPLYO_TEST_CHROMIUM auf die Programmdatei.
"""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

_BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _lies(*teile):
    with open(os.path.join(_BACKEND, *teile), encoding="utf-8") as fh:
        return fh.read()


# Ein Theme, das alles global und mit !important umstellt.
FEIND = """<style>
button{background:#d4a017 !important;color:#fff !important;border-radius:0 !important;
  box-shadow:4px 4px 0 #000 !important;text-transform:uppercase !important;letter-spacing:2px !important;
  padding:20px 30px !important;font-family:Impact,sans-serif !important}
button:focus{outline:none !important}
button:hover,.seite button:hover,#seite button:hover{background-color:#cc9900 !important;color:#111 !important}
h2,h3{font-family:Impact,sans-serif;text-transform:uppercase;color:#b00020;margin:40px 0}
a{color:#b00020 !important;text-decoration:none !important}
p{margin:0 0 30px} *{box-sizing:content-box} input{width:100%;height:50px;border:3px solid red}
dl,dt,dd{margin:20px;padding:20px;border:2px solid #000}
</style>"""

SEITE = """<!doctype html><html lang="de"><head><meta charset="utf-8"><title>Probe</title>{kopf}
<script src="/bundle.js" data-site-id="test-de"></script></head>
<body id="seite" class="seite"><main><h1>Probe</h1><p>Inhalt der Seite.</p></main></body></html>"""

# Beide eigenen Widgets auf einer Seite, wie auf zua-zwickau.de, loqal.io, steinhau.de.
SEITE_BEIDE = """<!doctype html><html lang="de"><head><meta charset="utf-8"><title>Probe</title>
<script src="/bundle.js" data-site-id="test-de"></script></head>
<body style="margin:0;min-height:200vh"><main><h1>Probe</h1><p>Inhalt der Seite.</p></main>
<script src="/a11y.js" data-site-id="test-de"></script></body></html>"""

KATALOG = [
    {"service_key": "wordpress", "name": "WordPress", "category": "necessary",
     "provider": "Websitebetreiber", "description": "Betrieb der Website.", "cookies": "[]",
     "template": json.dumps({"cookies": ["wordpress_test_cookie"], "cookie_lifetime": "Sitzung"}),
     "requires_third_country_consent": False},
    {"service_key": "google_analytics_ga4", "name": "Google Analytics 4", "category": "analytics",
     "provider": "Google LLC", "provider_address": "Gordon House, Dublin 4, Irland", "description": None,
     "cookies": "[]", "privacy_url": "https://policies.google.com/privacy",
     "template": json.dumps({"cookies": ["_ga", "_gid"], "cookie_lifetime": "2 Jahre",
                             "description_de": "Besucherstatistik.",
                             "legal_basis": "Art. 6 Abs. 1 lit. a DSGVO"}),
     "requires_third_country_consent": True,
     "data_processing_countries": [{"code": "US", "name": "Vereinigte Staaten", "safe": False}]},
    {"service_key": "google_maps", "name": "Google Maps", "category": "functional",
     "provider": "Google LLC", "cookies": "[]", "template": "{}",
     "requires_third_country_consent": True},
]


@pytest.fixture(scope="module")
def umgebung():
    bundle = (_lies("widgets", "locales", "translations.js") + "\n" +
              _lies("widgets", "cookie_banner_v2.js"))

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _s(self, code, typ, body=b""):
            self.send_response(code)
            self.send_header("Content-Type", typ)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            p = self.path.split("?")[0]
            if p == "/bundle.js":
                self._s(200, "application/javascript", bundle.encode())
            elif p == "/feind.html":
                self._s(200, "text/html; charset=utf-8", SEITE.format(kopf=FEIND).encode())
            elif p == "/a11y.js":
                self._s(200, "application/javascript", _lies("widgets", "accessibility-v6.js").encode())
            elif p == "/beide.html":
                self._s(200, "text/html; charset=utf-8", SEITE_BEIDE.encode())
            elif p == "/sauber.html":
                self._s(200, "text/html; charset=utf-8", SEITE.format(kopf="").encode())
            else:
                self._s(404, "text/plain", b"nein")

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    browser = pw.chromium.launch(
        args=["--no-sandbox"], executable_path=os.environ.get("COMPLYO_TEST_CHROMIUM") or None)
    yield f"http://127.0.0.1:{srv.server_address[1]}", browser
    browser.close()
    pw.stop()
    srv.shutdown()


def _seite(umgebung, name="feind", dienste=("wordpress", "google_analytics_ga4"), breite=1280, hoehe=900, **konfig):
    basis, browser = umgebung
    ctx = browser.new_context(viewport={"width": breite, "height": hoehe}, locale="de-DE")
    page = ctx.new_page()
    fehler = []

    def abfangen(route):
        u = route.request.url
        if u.startswith(basis):
            return route.continue_()
        if "api.complyo.de/api/cookie-compliance/config/" in u:
            daten = {"site_id": "test-de", "layout": "box_modal", "is_active": True,
                     "services": list(dienste), "license_active": True, "scan_completed": True,
                     "primary_color": "#1d4ed8", "accent_color": "#1e40af",
                     "bg_color": "#ffffff", "text_color": "#222222", "show_branding": True}
            daten.update(konfig)
            return route.fulfill(status=200, content_type="application/json",
                                 body=json.dumps({"success": True, "data": daten}))
        if "api.complyo.de/api/cookie-compliance/services" in u:
            return route.fulfill(status=200, content_type="application/json",
                                 body=json.dumps({"success": True, "services": KATALOG, "total": len(KATALOG)}))
        if "complyo.de" in u:
            return route.fulfill(status=200, content_type="application/json", body='{"success":false}')
        return route.fulfill(status=404, content_type="text/plain", body="nein")

    page.route("**/*", abfangen)
    page.on("pageerror", lambda e: fehler.append(str(e)[:300]))
    page.goto(f"{basis}/{name}.html")
    page.wait_for_selector("#complyo-accept-all", timeout=8000)
    page.wait_for_timeout(450)
    return page, ctx, fehler


def _oeffne(page):
    page.click("#complyo-settings")
    page.wait_for_selector("#complyo-settings-modal.cps-show", timeout=4000)
    page.wait_for_timeout(300)


STIL_JS = """(sel) => {
  const e = document.querySelector(sel); const cs = getComputedStyle(e); const r = e.getBoundingClientRect();
  return { bg: cs.backgroundColor, farbe: cs.color, ecke: cs.borderTopLeftRadius, schatten: cs.boxShadow,
           gross: cs.textTransform, sperrung: cs.letterSpacing, schrift: cs.fontFamily,
           b: Math.round(r.width), h: Math.round(r.height) };
}"""

BLAU = "rgb(29, 78, 216)"


class TestKundenseiteUeberschreibtNichts:
    def test_knoepfe_im_banner_behalten_farbe_und_form(self, umgebung):
        page, ctx, fehler = _seite(umgebung)
        try:
            for sel in ("#complyo-accept-all", "#complyo-reject-all"):
                s = page.evaluate(STIL_JS, sel)
                assert s["bg"] == BLAU, (sel, s)
                assert s["farbe"] == "rgb(255, 255, 255)", (sel, s)
                assert s["schatten"] == "none" and s["gross"] == "none" and s["sperrung"] == "normal", (sel, s)
                assert "Impact" not in s["schrift"], (sel, s)
            assert not fehler, fehler
        finally:
            ctx.close()

    def test_knoepfe_und_reiter_im_fenster_ebenso(self, umgebung):
        page, ctx, fehler = _seite(umgebung)
        try:
            _oeffne(page)
            for sel in ("#cps-accept-all", "#cps-reject-all", "#cps-save"):
                s = page.evaluate(STIL_JS, sel)
                assert s["bg"] == BLAU and s["schatten"] == "none" and s["gross"] == "none", (sel, s)
            reiter = page.evaluate(STIL_JS, ".cps-tab")
            assert reiter["bg"] == "rgba(0, 0, 0, 0)" and reiter["gross"] == "none", reiter
            titel = page.evaluate(STIL_JS, ".cps-item-title")
            assert titel["farbe"] == "rgb(34, 34, 34)" and titel["gross"] == "none", titel
            assert not fehler, fehler
        finally:
            ctx.close()

    def test_maus_darueber_faerbt_nichts_um(self, umgebung):
        """button:hover { background … !important } des Themes ist genauer als eine Klasse.

        Gemessen auf spedition-mahn.de am 04.12.2026: Einstellungsknopf, Reiter,
        Dienstzeilen und "Zurueck" wurden unter der Maus goldgelb. hart() hebt
        deshalb jede Auswahl ueber Klassen und eine Kennung des Themes.
        """
        page, ctx, _ = _seite(umgebung)
        try:
            page.hover("#complyo-settings")
            page.wait_for_timeout(250)
            assert page.evaluate(STIL_JS, "#complyo-settings")["bg"] == "rgba(0, 0, 0, 0)"
            page.hover("#complyo-accept-all")
            page.wait_for_timeout(250)
            s = page.evaluate(STIL_JS, "#complyo-accept-all")
            assert s["bg"] == BLAU and s["farbe"] == "rgb(255, 255, 255)", s
            _oeffne(page)
            for sel in (".cps-tab:not(.cps-active)", ".cps-expand-btn", "#cps-zurueck"):
                page.hover(sel)
                page.wait_for_timeout(250)
                s = page.evaluate(STIL_JS, sel)
                assert s["bg"] == "rgba(0, 0, 0, 0)", (sel, s)
                assert s["farbe"] != "rgb(17, 17, 17)", (sel, s)
            page.hover("#cps-reject-all")
            page.wait_for_timeout(250)
            s = page.evaluate(STIL_JS, "#cps-reject-all")
            assert s["bg"] == BLAU and s["farbe"] == "rgb(255, 255, 255)", s
        finally:
            ctx.close()

    def test_auswahl_wird_angehoben_und_pseudoelement_bleibt_hinten(self, umgebung):
        page, ctx, _ = _seite(umgebung, name="sauber")
        try:
            aus = page.evaluate("""() => window.ComplyoCookieBanner.hart(
                '/* k */ .a, .b::before { top: 0 } @media (max-width: 9px) { .c:is(.x, .y) { left: 0; } }')""")
            schub = ":not(#complyo-0):not(#complyo-1)"
            assert ".a" + schub + "," in aus and ".b" + schub + "::before" in aus, aus
            assert ".c:is(.x, .y)" + schub in aus and "top: 0 !important;" in aus, aus
            assert "/*" not in aus and "@media (max-width: 9px)" in aus, aus
        finally:
            ctx.close()

    def test_fokus_bleibt_sichtbar(self, umgebung):
        """button:focus { outline: none !important } der Seite darf den Rahmen nicht entfernen."""
        page, ctx, _ = _seite(umgebung)
        try:
            _oeffne(page)
            page.keyboard.press("Tab")
            page.keyboard.press("Tab")
            rahmen = page.evaluate("""() => {
              const e = document.activeElement; const cs = getComputedStyle(e);
              return { drin: !!e.closest('#complyo-settings-modal'), art: cs.outlineStyle, breite: cs.outlineWidth };
            }""")
            assert rahmen["drin"], rahmen
            assert rahmen["art"] == "solid" and rahmen["breite"] == "2px", rahmen
        finally:
            ctx.close()

    def test_keyframes_bleiben_gueltig(self, umgebung):
        """!important in @keyframes macht die Angabe ungueltig, hart() laesst sie deshalb aus."""
        page, ctx, _ = _seite(umgebung, name="sauber")
        try:
            aus = page.evaluate("""() => window.ComplyoCookieBanner.hart(
                'a { color: red; margin: 0 !important; } @keyframes x { 0% { opacity: 0; } 100% { opacity: 1; } }')""")
            assert "color: red !important;" in aus
            assert "margin: 0 !important;" in aus and "!important !important" not in aus
            assert "0% { opacity: 0; }" in aus and "100% { opacity: 1; }" in aus
        finally:
            ctx.close()


class TestGleichwertigeKnoepfe:
    @pytest.mark.parametrize("breite", [1280, 375])
    def test_annehmen_und_ablehnen_gleich_gross_und_gleich_gefaerbt(self, umgebung, breite):
        page, ctx, _ = _seite(umgebung, name="sauber", breite=breite)
        try:
            a, b = page.evaluate(STIL_JS, "#complyo-accept-all"), page.evaluate(STIL_JS, "#complyo-reject-all")
            assert (a["b"], a["bg"], a["farbe"]) == (b["b"], b["bg"], b["farbe"]), (a, b)
            assert abs(a["h"] - b["h"]) <= 1 or breite == 375, (a, b)
            _oeffne(page)
            a, b = page.evaluate(STIL_JS, "#cps-accept-all"), page.evaluate(STIL_JS, "#cps-reject-all")
            assert (a["b"], a["h"], a["bg"], a["farbe"]) == (b["b"], b["h"], b["bg"], b["farbe"]), (a, b)
            quer = page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")
            assert quer, "Das Fenster macht die Seite breiter als den Bildschirm."
        finally:
            ctx.close()


ZEILEN_JS = """(sel) => {
  const e = document.querySelector(sel); const r = document.createRange(); r.selectNodeContents(e);
  const oben = new Set(Array.from(r.getClientRects()).filter(q => q.width > 0).map(q => Math.round(q.top)));
  return { text: e.textContent.trim(), zeilen: oben.size, h: Math.round(e.getBoundingClientRect().height) };
}"""


class TestKurzeKnopftexte:
    """Daniel, 04.12.2026: "Nur essenzielle Cookies akzeptieren" brach bei 375 px auf
    drei Zeilen um und nahm der Dienstliste im Fenster den Platz. Die Vorgabe ist
    jetzt kurz; jeder Knopf steht auch am kleinsten Handy auf einer Zeile."""

    @pytest.mark.parametrize("breite,hoehe", [(390, 844), (375, 667), (360, 640)])
    def test_jeder_knopf_steht_auf_einer_zeile(self, umgebung, breite, hoehe):
        page, ctx, _ = _seite(umgebung, name="sauber", breite=breite, hoehe=hoehe)
        try:
            banner = {sel: page.evaluate(ZEILEN_JS, sel)
                      for sel in ("#complyo-accept-all", "#complyo-reject-all", "#complyo-settings")}
            assert banner["#complyo-reject-all"]["text"] == "Nur notwendige", banner
            assert banner["#complyo-settings"]["text"] == "Einstellungen", banner
            assert all(m["zeilen"] == 1 for m in banner.values()), banner
            _oeffne(page)
            fenster = {sel: page.evaluate(ZEILEN_JS, sel)
                       for sel in ("#cps-accept-all", "#cps-reject-all", "#cps-save")}
            assert fenster["#cps-reject-all"]["text"] == "Nur notwendige", fenster
            assert all(m["zeilen"] == 1 for m in fenster.values()), fenster
            liste = page.evaluate(
                "() => Math.round(document.querySelector('#complyo-settings-modal .cps-content').getBoundingClientRect().height)")
            assert liste >= hoehe * 0.3, f"Dienstliste nur {liste} px hoch bei {breite}x{hoehe}"
        finally:
            ctx.close()

    def test_eigener_text_des_kunden_bleibt_stehen(self, umgebung):
        eigen = {"de": {"reject_all": "Ohne Cookies weiter", "settings": "Mehr erfahren"}}
        page, ctx, _ = _seite(umgebung, name="sauber", texts=eigen)
        try:
            assert page.evaluate(ZEILEN_JS, "#complyo-reject-all")["text"] == "Ohne Cookies weiter"
            assert page.evaluate(ZEILEN_JS, "#complyo-settings")["text"] == "Mehr erfahren"
        finally:
            ctx.close()


class TestReiter:
    def test_nur_kategorien_mit_inhalt_bekommen_einen_reiter(self, umgebung):
        page, ctx, _ = _seite(umgebung, name="sauber")
        try:
            _oeffne(page)
            reiter = page.evaluate("() => [...document.querySelectorAll('.cps-tab')].map(t => t.dataset.tab)")
            assert reiter == ["necessary", "analytics"], reiter
        finally:
            ctx.close()

    def test_dienst_klappt_auf_und_zeigt_seine_angaben(self, umgebung):
        page, ctx, _ = _seite(umgebung, name="sauber")
        try:
            _oeffne(page)
            page.click('.cps-tab[data-tab="analytics"]')
            knopf = page.locator("#cps-panel-analytics .cps-expand-btn").first
            assert knopf.get_attribute("aria-expanded") == "false"
            knopf.click()
            assert knopf.get_attribute("aria-expanded") == "true"
            text = page.inner_text("#cps-panel-analytics")
            for erwartet in ("Besucherstatistik.", "Google LLC", "Dublin", "_ga", "2 Jahre",
                             "Art. 6 Abs. 1 lit. a", "Vereinigte Staaten"):
                assert erwartet in text, (erwartet, text)
        finally:
            ctx.close()

    def test_schalter_speichert_die_kategorie(self, umgebung):
        page, ctx, _ = _seite(umgebung, name="sauber")
        try:
            _oeffne(page)
            page.click('.cps-tab[data-tab="analytics"]')
            page.check("#cat-analytics", force=True)
            dienst = page.evaluate(
                "() => document.querySelector('[data-service-toggle=\"google_analytics_ga4\"]').checked")
            assert dienst is True, "Der Schalter der Kategorie stellt ihre Dienste nicht mit."
            page.click("#cps-save")
            page.wait_for_timeout(500)
            e = page.evaluate("() => window.complyo.getConsent()")
            assert e["analytics"] is True and e["functional"] is False and e["marketing"] is False, e
            assert e["third_country"] is False, e
            assert page.evaluate("() => !!document.getElementById('complyo-settings-modal')") is False
        finally:
            ctx.close()


class TestDrittland:
    def test_steht_da_wenn_ein_dienst_sie_verlangt_und_wird_gespeichert(self, umgebung):
        page, ctx, _ = _seite(umgebung, name="sauber")
        try:
            _oeffne(page)
            assert page.locator("#cps-third-country").count() == 1
            page.check("#cps-third-country", force=True)
            page.click("#cps-save")
            page.wait_for_timeout(500)
            assert page.evaluate("() => window.complyo.getConsent().third_country") is True
        finally:
            ctx.close()

    def test_fehlt_wenn_kein_dienst_sie_verlangt(self, umgebung):
        page, ctx, _ = _seite(umgebung, name="sauber", dienste=("wordpress",), banner_erzwingen=True)
        try:
            _oeffne(page)
            assert page.locator("#cps-third-country").count() == 0
            assert page.evaluate("() => [...document.querySelectorAll('.cps-tab')].map(t => t.dataset.tab)") == ["necessary"]
        finally:
            ctx.close()


class TestZurueck:
    def test_banner_tritt_zurueck_und_kommt_wieder(self, umgebung):
        page, ctx, _ = _seite(umgebung, name="sauber")
        try:
            _oeffne(page)
            sichtbar = "() => getComputedStyle(document.querySelector('.complyo-cookie-banner')).display"
            assert page.evaluate(sichtbar) == "none"
            page.click("#cps-zurueck")
            page.wait_for_timeout(400)
            assert page.evaluate("() => !!document.getElementById('complyo-settings-modal')") is False
            assert page.evaluate(sichtbar) != "none"
            assert page.evaluate("() => window.complyo.getConsent()") is None, "Zurueck darf nichts speichern."
        finally:
            ctx.close()

    def test_escape_schliesst_und_zweites_oeffnen_stapelt_nicht(self, umgebung):
        page, ctx, _ = _seite(umgebung, name="sauber")
        try:
            page.evaluate("() => { window.complyo.openPreferences(); window.complyo.openPreferences(); }")
            page.wait_for_selector("#complyo-settings-modal.cps-show", timeout=4000)
            assert page.evaluate("() => document.querySelectorAll('.cps-modal').length") == 1
            page.keyboard.press("Escape")
            page.wait_for_timeout(400)
            assert page.evaluate("() => document.querySelectorAll('.cps-modal').length") == 0
            assert page.evaluate("() => !!document.querySelector('.complyo-cookie-banner')") is True
        finally:
            ctx.close()


# Raster ueber die ganze Flaeche: an jedem Punkt muss das oberste Element zur
# Flaeche gehoeren. Die eigene Abdunklung zaehlt nicht (runde Ecken der Karte).
RASTER_JS = """(sel) => {
  const wurzel = document.querySelector(sel);
  if (!wurzel) return { fehlt: true };
  const r = wurzel.getBoundingClientRect(), vw = innerWidth, vh = innerHeight;
  const fremd = {}; let punkte = 0;
  for (let y = Math.max(r.top, 0) + 2; y < Math.min(r.bottom, vh) - 1; y += 6) {
    for (let x = Math.max(r.left, 0) + 2; x < Math.min(r.right, vw) - 1; x += 6) {
      punkte++;
      const e = document.elementFromPoint(x, y);
      if (!e || wurzel.contains(e) || e.closest('.complyo-cookie-banner, #complyo-settings-backdrop')) continue;
      let w = e; while (w.parentElement && w.parentElement !== document.body
                        && w.parentElement !== document.documentElement) w = w.parentElement;
      const name = w.tagName + (w.id ? '#' + w.id : '');
      fremd[name] = (fremd[name] || 0) + 1;
    }
  }
  const widget = document.getElementById('complyo-a11y-widget');
  const k = widget && widget.querySelector('.complyo-toggle-btn');
  const kr = k ? k.getBoundingClientRect() : null;
  return { punkte, fremd, flaeche: [r.left, r.top, r.right, r.bottom],
           knopf: kr && { oben: kr.top, unten: kr.bottom, sichtbar: kr.width > 0,
                          schneidet: kr.width > 0 && kr.right > r.left && kr.left < r.right && kr.bottom > r.top && kr.top < r.bottom,
                          im_bild: kr.top >= 0 && kr.bottom <= vh },
           art: widget ? widget.dataset.complyoEinwilligung : null };
}"""

KARTE = ".complyo-cookie-banner .complyo-box-layout, .complyo-cookie-banner .complyo-banner-layout"
FENSTER = "#complyo-settings-modal"


def _beide(umgebung, breite, hoehe, **konfig):
    page, ctx, fehler = _seite(umgebung, name="beide", breite=breite, hoehe=hoehe, **konfig)
    page.wait_for_selector("#complyo-a11y-widget", state="attached", timeout=8000)
    page.wait_for_timeout(900)   # Einblenden plus zweiter Durchlauf des Knopfs
    return page, ctx, fehler


class TestNichtsUeberdeckt:
    """Daniel, 04.12.2026: es darf nichts ueberdeckt werden.

    Gemessen an Kundenseiten: der eigene Barrierefreiheits-Knopf (z-index
    2147483647 an <html>) lag ueber der Leiste (zua-zwickau.de, alle Groessen)
    und ab 375x667 ueber der Ecke von Karte und Einstellungsfenster (loqal.io,
    steinhau.de). Er rueckt jetzt ueber die Leiste oder tritt zurueck.
    """

    @pytest.mark.parametrize("breite,hoehe,layout", [
        (1280, 800, "banner_bottom"), (390, 844, "banner_bottom"), (360, 640, "banner_bottom"),
        (1280, 800, "box_modal"), (390, 844, "box_modal"), (375, 667, "box_modal"), (360, 640, "box_modal"),
    ])
    def test_banner_und_fenster_liegen_frei(self, umgebung, breite, hoehe, layout):
        page, ctx, fehler = _beide(umgebung, breite, hoehe, layout=layout,
                                   dienste=("wordpress", "google_analytics_ga4", "google_maps"))
        try:
            banner = page.evaluate(RASTER_JS, KARTE)
            assert banner["punkte"] > 500 and not banner["fremd"], ("Banner", banner)
            assert not (banner["knopf"] and banner["knopf"]["schneidet"]), ("Banner", banner)
            _oeffne(page)
            page.wait_for_timeout(600)
            fenster = page.evaluate(RASTER_JS, FENSTER)
            assert fenster["punkte"] > 500 and not fenster["fremd"], ("Fenster", fenster)
            assert not (fenster["knopf"] and fenster["knopf"]["schneidet"]), ("Fenster", fenster)
            page.keyboard.press("Escape")
            page.wait_for_timeout(900)
            wieder = page.evaluate(RASTER_JS, KARTE)
            assert not wieder["fremd"], ("Banner nach Zurueck", wieder)
            assert not fehler, fehler
        finally:
            ctx.close()

    def test_knopf_rueckt_am_desktop_ueber_die_leiste_und_bleibt_bedienbar(self, umgebung):
        page, ctx, _ = _beide(umgebung, 1280, 800, layout="banner_bottom")
        try:
            m = page.evaluate(RASTER_JS, KARTE)
            assert m["art"] == "gehoben" and m["knopf"]["sichtbar"] and m["knopf"]["im_bild"], m
            assert m["knopf"]["unten"] <= m["flaeche"][1] - 8, m
            page.click("#complyo-a11y-widget .complyo-toggle-btn")
            page.wait_for_selector("#complyo-panel:not([hidden])", timeout=3000)
        finally:
            ctx.close()

    @pytest.mark.parametrize("breite,hoehe,layout", [(390, 844, "banner_bottom"), (360, 640, "box_modal")])
    def test_knopf_tritt_zurueck_und_kommt_nach_der_entscheidung_wieder(self, umgebung, breite, hoehe, layout):
        page, ctx, _ = _beide(umgebung, breite, hoehe, layout=layout)
        try:
            m = page.evaluate(RASTER_JS, KARTE)
            assert m["art"] == "verborgen" and not m["knopf"]["sichtbar"], m
            page.click("#complyo-reject-all")
            page.wait_for_timeout(1200)
            lage = page.evaluate("""() => { const w = document.getElementById('complyo-a11y-widget');
              const r = w.querySelector('.complyo-toggle-btn').getBoundingClientRect();
              return { art: w.dataset.complyoEinwilligung, b: r.width, unten_frei: innerHeight - r.bottom }; }""")
            assert lage["art"] == "frei" and lage["b"] > 0 and abs(lage["unten_frei"] - 20) <= 1, lage
        finally:
            ctx.close()

    def test_knopf_bleibt_stehen_wo_er_nichts_beruehrt(self, umgebung):
        page, ctx, _ = _beide(umgebung, 1280, 800, layout="box_modal")
        try:
            m = page.evaluate(RASTER_JS, KARTE)
            assert m["art"] == "frei" and m["knopf"]["sichtbar"] and not m["knopf"]["schneidet"], m
            assert abs((800 - m["knopf"]["unten"]) - 20) <= 1, m
        finally:
            ctx.close()
