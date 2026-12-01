"""
Browser-SSRF (Nachtschicht 01.12.2026, H1): jeder Browser, den complyo auf eine
fremde Seite loslaesst, traegt die Route-Wache aus compliance_engine/browser_wache.py.
Vorher hatte nur der Tiefenscan eine; der anonyme Gratis-Check rendert ueber
browser_renderer ohne Wache, ein Skript der Seite konnte complyo-backend:8002,
172.22.0.x oder den Metadaten-Dienst anfragen.
"""
import asyncio
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from compliance_engine import browser_wache as bw  # noqa: E402

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.mark.parametrize("host", [
    "complyo-backend", "postgres", "redis", "localhost", "127.0.0.1", "10.0.0.5", "172.22.0.1",
    "169.254.169.254", "[::1]", "metadata.google.internal", "foo.local", "x.internal",
])
def test_intern(host, monkeypatch):
    monkeypatch.delenv("SSRF_PRUEFSTAND_LOOPBACK", raising=False)
    assert bw.host_ist_intern(host) is True


@pytest.mark.parametrize("host", ["complyo.de", "www.googletagmanager.com", "8.8.8.8", "fonts.gstatic.com"])
def test_extern(host):
    assert bw.host_ist_intern(host) is False


class _Route:
    def __init__(self, url):
        self.request = type("R", (), {"url": url})()
        self.ergebnis = None

    async def abort(self, grund=None):
        self.ergebnis = "abort"

    async def fallback(self):
        self.ergebnis = "fallback"


@pytest.mark.parametrize("url,erwartet", [
    ("http://complyo-backend:8002/api/admin", "abort"),
    ("http://169.254.169.254/latest/meta-data/", "abort"),
    ("https://www.google-analytics.com/g/collect", "fallback"),
    ("data:text/html,hallo", "fallback"),
])
def test_route_wache(url, erwartet, monkeypatch):
    monkeypatch.delenv("SSRF_PRUEFSTAND_LOOPBACK", raising=False)
    r = _Route(url)
    asyncio.run(bw.route_wache(r))
    assert r.ergebnis == erwartet


# Jede Datei, die Seiten oeffnet, setzt die Wache (oder nutzt die eigene des Tiefenscans,
# die dieselbe Regel host_ist_intern aufruft).
def _quellen():
    for wurzel, ordner, dateien in os.walk(BACKEND):
        if any(t in wurzel.split(os.sep) for t in ("tests", "tools", "_archive_pre_baseline", "venv",
                                                    "node_modules", "alembic", "__pycache__")):
            continue
        for name in dateien:
            if name.endswith(".py") and ".bak" not in name:
                pfad = os.path.join(wurzel, name)
                yield os.path.relpath(pfad, BACKEND), open(pfad, encoding="utf-8", errors="replace").read()


def test_jede_browserseite_traegt_die_wache():
    ohne = []
    for rel, quelle in _quellen():
        if rel.endswith("browser_wache.py"):
            continue
        if not re.search(r"\.new_page\(|\.new_context\(", quelle):
            continue
        if "chromium.launch" not in quelle and "browser.new_" not in quelle and "self.browser.new_" not in quelle:
            continue
        if "_browser_wache(" not in quelle and "self._route_wache" not in quelle:
            ohne.append(rel)
    assert not ohne, f"Browser ohne Route-Wache: {ohne}"


def test_tiefenscan_nutzt_dieselbe_regel():
    from compliance_engine.deep_cookie_scanner import DeepCookieScanner
    assert DeepCookieScanner.host_ist_intern("complyo-backend") is True
