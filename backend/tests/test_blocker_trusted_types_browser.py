"""
Content Blocker und Trusted Types, im echten Browser.

Anlass (01.12.2026, gemeldet von der Frontend-Sitzung, gesehen auf
complyo.de/cookie-checker/): Next.js setzt script.src ueber die Trusted-Types-Policy
"nextjs#bundler", also mit einem TrustedScriptURL-Objekt statt einer Zeichenkette.
Der src-Hook des Blockers rief darauf toLowerCase() auf und warf; der Chunk lud nie,
Next meldete "Failed to fetch RSC payload" und fiel auf volle Seitenladungen zurueck.
Das trifft jede Kundenseite mit Next.js.

Geprueft wird: der eigene Chunk laedt, der Tracker wird trotzdem blockiert, und kein
Fehler aus dem Blocker erreicht die Seite.

Chromium muss installiert sein. Lokal: COMPLYO_TEST_CHROMIUM auf die Programmdatei.
"""
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

_BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SEITE = """<!doctype html><html><head><meta charset="utf-8">
<script src="/blocker.js" data-site-id="test-de"></script>
</head><body>
<script>
  window.fehlerListe = [];
  window.addEventListener('error', (e) => window.fehlerListe.push(String(e.message)));
  const politik = trustedTypes.createPolicy('nextjs#bundler', { createScriptURL: (s) => s });
  const eigen = document.createElement('script');
  eigen.src = politik.createScriptURL('/chunk.js');
  document.head.appendChild(eigen);
  const fremd = document.createElement('script');
  fremd.src = politik.createScriptURL('https://www.googletagmanager.com/gtag/js?id=G-TEST');
  document.head.appendChild(fremd);
  window.fremdesSkript = fremd;
</script>
</body></html>"""


@pytest.fixture(scope="module")
def server():
    blocker = open(os.path.join(_BACKEND, "widgets", "content_blocker.js"), encoding="utf-8").read()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path.startswith("/blocker.js"):
                typ, body = "application/javascript", blocker
            elif self.path.startswith("/chunk.js"):
                typ, body = "application/javascript", "window.chunkGeladen = true;"
            else:
                typ, body = "text/html; charset=utf-8", SEITE
            daten = body.encode()
            self.send_response(200)
            self.send_header("Content-Type", typ)
            self.send_header("Content-Length", str(len(daten)))
            self.end_headers()
            self.wfile.write(daten)

    s = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}"
    s.shutdown()


def test_trusted_script_url_laedt_eigenen_chunk_und_blockt_tracker(server):
    pw_mod = pytest.importorskip("playwright.sync_api")
    with pw_mod.sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(args=["--no-sandbox"],
                                         executable_path=os.environ.get("COMPLYO_TEST_CHROMIUM") or None)
        except Exception as e:  # pragma: no cover
            pytest.skip(f"kein Chromium: {e}")
        page = browser.new_page()
        seitenfehler, dritte = [], []
        page.on("pageerror", lambda e: seitenfehler.append(str(e)))
        page.on("request", lambda r: dritte.append(r.url) if "googletagmanager" in r.url else None)
        # Kein Weg nach aussen: API und Tracker abfangen (der Blocker holt Katalog/Lizenz).
        page.route("https://**/*", lambda route: route.abort())
        page.goto(server + "/")
        page.wait_for_function("window.chunkGeladen === true", timeout=5000)
        geblockt = page.evaluate("window.fremdesSkript.getAttribute('data-complyo-blocked')")
        fehler = page.evaluate("window.fehlerListe")
        browser.close()
    assert not [f for f in seitenfehler + fehler if "toLowerCase" in f], seitenfehler + fehler
    assert geblockt == "true", "Tracker per TrustedScriptURL wurde nicht blockiert"
    assert dritte == [], f"Anfrage an den Tracker trotz Blocker: {dritte}"
