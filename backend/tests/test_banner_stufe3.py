"""
Banner Stufe 3 (Plan complyo-banner-verlaesslich, Entscheidung E3 vom 30.11.2026):
der Banner ist nie leer, und Widersprueche zwischen Blocker und Bannerliste kommen an.

- Das Widget zeigt Hosts, die der Blocker zurueckhaelt (oder die auf einer Seite mit
  leerer Liste laden), in ihrer Kategorie als "noch nicht zugeordnet", getrennt von
  den echten Diensten, und meldet sie einmal je Aufruf an
  POST /api/cookie-compliance/widerspruch.
- Die Route ist oeffentlich (Kundendomain), schreibt aber NIE selbst in den Banner:
  sie reiht nur eine Pruefstufe im Browser mit Anwenden ein, hoechstens einmal je
  Website und Abstand. Sonst koennte jeder fremde Banner aufblaehen.
- Der Betriebswaechter meldet eingebundene Banner, deren Konfiguration nie gescannt
  wurde (leere Kategorien).
"""
import asyncio
import json
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from compliance_engine import cookie_pruefstufe as ps  # noqa: E402

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KATALOG = [{"service_key": "google_analytics_ga4", "name": "GA4", "category": "analytics", "provider": "",
            "template": json.dumps({"domains": ["www.googletagmanager.com", "google-analytics.com"]})}]


class _Pool:
    def __init__(self, dienste, aktiv=True):
        self.dienste, self.aktiv = dienste, aktiv

    async def fetchrow(self, sql, site_id):
        if "cookie_banner_configs" in sql:
            return {"services": json.dumps(self.dienste), "last_scan_url": "https://kunde.de", "is_active": self.aktiv}
        return None

    async def fetch(self, sql, *a):
        return KATALOG


class _Redis:
    def __init__(self):
        self.d = {}

    async def set(self, k, v, ex=None, nx=False):
        if nx and k in self.d:
            return None
        self.d[k] = v
        return True


@pytest.fixture
def umgebung(monkeypatch):
    eingereiht = []

    async def einreihen(site_id, url, **k):
        eingereiht.append((site_id, url, k.get("anwenden_ja"), k.get("quelle")))
        return {"zustand": ps.WARTEND}

    r = _Redis()

    async def redis():
        return r
    monkeypatch.setattr(ps, "einreihen", einreihen)
    monkeypatch.setattr(ps, "_redis", redis)
    ps._katalog_cache.update(zeit=0.0, katalog=[], index={})
    return eingereiht


def test_fehlender_katalogdienst_loest_pruefung_mit_anwenden_aus(umgebung):
    erg = asyncio.run(ps.widerspruch(_Pool(["wordpress"]), "kunde-de", ["www.googletagmanager.com"]))
    assert erg["zustand"] == "geprueft_wird"
    assert erg["fehlend"] == ["google_analytics_ga4"]
    assert umgebung == [("kunde-de", "https://kunde.de", True, "widerspruch")]


def test_bekannter_dienst_loest_nichts_aus(umgebung):
    erg = asyncio.run(ps.widerspruch(_Pool(["google_analytics_ga4"]), "kunde-de", ["www.googletagmanager.com"]))
    assert erg["zustand"] == "bekannt" and umgebung == []


def test_leere_liste_mit_fremdem_host_loest_pruefung_aus(umgebung):
    erg = asyncio.run(ps.widerspruch(_Pool([]), "kunde-de", ["cdn.unbekannt.example"]))
    assert erg["zustand"] == "geprueft_wird" and len(umgebung) == 1


def test_hoechstens_einmal_je_abstand(umgebung):
    pool = _Pool([])
    asyncio.run(ps.widerspruch(pool, "kunde-de", ["cdn.unbekannt.example"]))
    erg = asyncio.run(ps.widerspruch(pool, "kunde-de", ["cdn.unbekannt.example"]))
    assert erg["zustand"] == "bereits_gemeldet" and len(umgebung) == 1


def test_inaktive_konfiguration_und_muell_werden_ignoriert(umgebung):
    assert asyncio.run(ps.widerspruch(_Pool([], aktiv=False), "kunde-de", ["a.example"]))["zustand"] == "unbekannt"
    assert asyncio.run(ps.widerspruch(_Pool([]), "kunde-de", ["<script>", "", "x"]))["zustand"] == "nichts"
    assert umgebung == []


def test_route_schreibt_nie_selbst_in_den_banner():
    quelle = open(os.path.join(BACKEND, "compliance_engine", "cookie_pruefstufe.py"), encoding="utf-8").read()
    rumpf = quelle[quelle.index("async def widerspruch("):quelle.index("async def starte(")]
    assert "UPDATE" not in rumpf and "anwenden(" not in rumpf
    routen = open(os.path.join(BACKEND, "cookie_compliance_routes.py"), encoding="utf-8").read()
    assert '"/api/cookie-compliance/widerspruch"' in routen
    assert 'rate_limit("cookie_widerspruch"' in routen
    csrf = open(os.path.join(BACKEND, "csrf_middleware.py"), encoding="utf-8").read()
    assert '"/api/cookie-compliance/widerspruch"' in csrf


def test_widget_zeigt_und_meldet_getrennt_von_den_diensten():
    js = open(os.path.join(BACKEND, "widgets", "cookie_banner_v2.js"), encoding="utf-8").read()
    assert "erfasseWiderspruch()" in js and "zeigeUndMeldeWiderspruch(" in js
    assert "/api/cookie-compliance/widerspruch" in js
    assert "this.ungepruefteHosts" in js
    # nie in serviceDetails (die gehen in die Einwilligung)
    rumpf = js[js.index("zeigeUndMeldeWiderspruch(funde, quelle) {"):js.index("// Selbstabschaltung: Anlass")]
    assert "serviceDetails" not in rumpf
    assert "Weitere Anbieter, die diese Website lädt" in js


def test_waechter_banner_leer():
    pytest.importorskip("feedparser")
    from cronjobs import betriebswaechter as bw
    html = '<script src="https://api.complyo.de/api/widgets/cookie-compliance.js" data-site-id="kunde-de"></script>'
    assert "nie gescannt" in bw.bewerte_banner_leer("kunde-de", 200, html)
    assert bw.bewerte_banner_leer("kunde-de", 200, "<html>ohne</html>") == ""
    assert bw.bewerte_banner_leer("kunde-de", 200, html.replace("kunde-de", "nachbar-de")) == ""
    assert "await pruefe_banner_leer()" in open(bw.__file__, encoding="utf-8").read()
