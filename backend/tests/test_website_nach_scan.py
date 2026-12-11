"""
Der erste angemeldete Vollscan legt die Website des Kontos an.

Anlass (12.12.2026, Konto 42, Tarif Pro): Adresse im Eingabefeld des Dashboards
eingetragen, Scan lief durch und stand im Verlauf, aber tracked_websites blieb
leer. Nur der Einrichtungsassistent legte die Zeile an. Die Einrichtung zeigte
"0 von 6, Noch keine Website angelegt", neben einem Score fuer dieselbe Seite.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import website_routes as wr  # noqa: E402

ZEILE = "11111111-1111-1111-1111-111111111111"


class Verbindung:
    def __init__(self, vorhanden=None, grenze=(1, 0), seiten=0, insert_fehler=None):
        self.vorhanden = vorhanden
        self.grenze = grenze
        self.seiten = seiten
        self.insert_fehler = insert_fehler
        self.inserts = []
        self.ausgefuehrt = []

    async def fetchrow(self, query, *args):
        q = " ".join(query.split())
        if q.startswith("SELECT id FROM tracked_websites"):
            return self.vorhanden
        if q.startswith("SELECT websites_max"):
            return {"websites_max": self.grenze[0], "websites_count": self.grenze[1]}
        if q.startswith("INSERT INTO tracked_websites"):
            if self.insert_fehler:
                raise self.insert_fehler
            self.inserts.append(args)
            return {"id": ZEILE, "url": args[1], "last_score": args[2],
                    "last_scan_date": args[3], "scan_count": args[6],
                    "is_primary": args[4], "jurisdiction": args[5]}
        return None

    async def fetchval(self, query, *args):
        return self.seiten

    async def execute(self, query, *args):
        self.ausgefuehrt.append(" ".join(query.split()))


@pytest.fixture(autouse=True)
def ohne_banner(monkeypatch):
    aufrufe = []

    async def banner(conn, user_id, url):
        aufrufe.append((user_id, url))

    monkeypatch.setattr(wr, "lege_banner_konfiguration_an", banner)
    return aufrufe


@pytest.mark.asyncio
async def test_erster_scan_legt_primaere_website_an(ohne_banner):
    conn = Verbindung()
    zeile, neu = await wr.lege_nach_scan_an(conn, 42, "https://loqal.io", 80)
    assert neu is True and zeile["id"] == ZEILE
    konto, url, wert, _datum, primaer, _recht, anzahl = conn.inserts[0]
    assert (konto, url, wert, primaer, anzahl) == (42, "https://loqal.io", 80, True, 1)
    assert any("websites_count = websites_count + 1" in q for q in conn.ausgefuehrt)
    assert ohne_banner == [(42, "https://loqal.io")]


@pytest.mark.asyncio
async def test_tarifgrenze_erreicht_legt_nichts_an(ohne_banner):
    conn = Verbindung(grenze=(1, 1), seiten=1)
    assert await wr.lege_nach_scan_an(conn, 42, "https://zweite.de", 70) == (None, False)
    assert conn.inserts == [] and ohne_banner == []


@pytest.mark.asyncio
async def test_gleiche_seite_mit_www_bekommt_keine_zweite_zeile(ohne_banner):
    conn = Verbindung(vorhanden={"id": ZEILE})
    zeile, neu = await wr.lege_nach_scan_an(conn, 42, "https://www.loqal.io/", 80)
    assert zeile["id"] == ZEILE and neu is False
    assert conn.inserts == []


@pytest.mark.asyncio
async def test_fehler_beim_anlegen_bricht_den_scan_nicht(ohne_banner):
    conn = Verbindung(insert_fehler=RuntimeError("unique violation"))
    assert await wr.lege_nach_scan_an(conn, 42, "https://loqal.io", 80) == (None, False)
    assert ohne_banner == []


def test_scan_ruft_das_anlegen_auf():
    """Der Vollscan muss den Weg auch gehen, nicht nur der Assistent."""
    pfad = os.path.join(os.path.dirname(__file__), "..", "main_production.py")
    quelle = open(pfad, encoding="utf-8").read()
    start = quelle.index("async def fuehre_v2_scan_aus(")
    ende = quelle.index("\nasync def ", start + 10)
    assert "website_routes.lege_nach_scan_an(" in quelle[start:ende]


def test_adresse_ist_je_konto_eindeutig_nicht_global():
    pfad = os.path.join(os.path.dirname(__file__), "..", "alembic", "versions",
                        "20261212_0041_website_je_konto_eindeutig.py")
    quelle = open(pfad, encoding="utf-8").read()
    assert "DROP CONSTRAINT IF EXISTS tracked_websites_url_key" in quelle
    assert "UNIQUE (user_id, url)" in quelle
