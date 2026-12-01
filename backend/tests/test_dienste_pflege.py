"""
Banner Stufe 2 (Plan complyo-banner-verlaesslich, Entscheidung E2 vom 30.11.2026):
die Dienste im Banner pflegen sich selbst.

- Der Wochenlauf der Pruefstufe ergaenzt, was der Browser sieht (nur hinzufuegen),
  statt nur eine Logzeile "ABWEICHUNG" zu schreiben.
- Er nimmt alle aktiven Konfigurationen, auch nie gescannte (Adresse aus der site_id).
- Mit neuen Diensten zieht config_hash nach und requires_reconsent geht an: Besucher
  mit alter Einwilligung werden neu gefragt. Bis 01.12.2026 blieb der Hash stehen.
- Der Hash ist derselbe wie beim Speichern im Dashboard.
"""
import asyncio
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from compliance_engine import cookie_pruefstufe as ps  # noqa: E402


def test_hash_wie_beim_speichern_im_dashboard():
    import cookie_compliance_routes as r
    for dienste in ([], ["wordpress"], ["google_analytics_ga4", "wordpress", "google_fonts"]):
        assert ps.config_hash(dienste) == r.compute_config_hash(dienste)
    assert ps.config_hash(["a", "b"]) == ps.config_hash(["b", "a"])


class _Pool:
    def __init__(self, dienste):
        self.dienste = list(dienste)
        self.geschrieben = []

    async def fetchrow(self, sql, site_id):
        return {"services": json.dumps(self.dienste)}

    async def execute(self, sql, *args):
        self.geschrieben.append((" ".join(sql.split()), args))
        self.dienste = json.loads(args[1])
        return "UPDATE 1"


def test_anwenden_zieht_hash_nach_und_fordert_neu_einwilligung():
    pool = _Pool(["wordpress"])
    zusatz = asyncio.run(ps.anwenden(pool, "kunde-de", ["google_analytics_ga4"]))
    assert zusatz == ["google_analytics_ga4"]
    sql, args = pool.geschrieben[0]
    assert "config_hash = $4" in sql
    assert "requires_reconsent = CASE" in sql
    assert args[3] == ps.config_hash(["wordpress", "google_analytics_ga4"])


@pytest.mark.parametrize("site_id,last,erwartet", [
    ("loqal-io", "https://loqal.io", "https://loqal.io"),
    ("complyo-de", "complyo.de", "https://complyo.de"),
    ("osteopathie-limbach-de", None, "https://osteopathie-limbach.de"),
    ("reinhardt-coffee", "", "https://reinhardt.coffee"),
    ("example-com", None, None),
    ("kaputt", None, None),
])
def test_url_fuer(site_id, last, erwartet):
    assert ps.url_fuer(site_id, last) == erwartet


def test_wochenlauf_ergaenzt_und_nimmt_alle_aktiven(monkeypatch):
    gesehen = []

    class Pool:
        async def fetch(self, sql, *a):
            assert "last_scan_url IS NOT NULL" not in sql
            return [{"site_id": "osteopathie-limbach-de", "last_scan_url": None},
                    {"site_id": "loqal-io", "last_scan_url": "https://loqal.io"}]

    class Redis:
        async def get(self, k):
            return None

    async def _redis():
        return Redis()

    async def einreihen(sid, url, **k):
        gesehen.append((sid, url, k["anwenden_ja"], k["quelle"]))
        return {"zustand": ps.WARTEND}

    class Q:
        def qsize(self):
            return 0

    monkeypatch.setattr(ps, "db_pool", Pool())
    monkeypatch.setattr(ps, "_redis", _redis)
    monkeypatch.setattr(ps, "_queue", Q())
    monkeypatch.setattr(ps, "einreihen", einreihen)
    monkeypatch.setattr(ps, "WOCHE_ANWENDEN", True)
    ps._woche_starts.clear()
    asyncio.run(ps._woche_runde())
    assert ("osteopathie-limbach-de", "https://osteopathie-limbach.de", True, "woche") in gesehen
    assert ("loqal-io", "https://loqal.io", True, "woche") in gesehen


def test_mail_ohne_inhaber_wirft_nicht():
    class Pool:
        async def fetchrow(self, *a):
            return None

        async def fetch(self, *a):
            return []
    assert asyncio.run(ps.melde_neue_dienste(Pool(), "kunde-de", ["hotjar"], "https://kunde.de")) is False
