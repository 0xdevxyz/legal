"""
Fix-Auftrag mit fremder scan_id (Mandantenpruefung 01.12.2026).

POST /api/fix-jobs pruefte zwar, ob der Scan dem Konto gehoert, legte den Auftrag
aber "trotzdem" mit der fremden scan_id an. Der Hintergrund-Worker lud den Scan dann
nur ueber die Kennung (ohne Konto) und baute den Fix aus fremden Scandaten: Adresse,
alle Befunde, Tracking-Dienste, Technik. scan_ids sind ratbar (scan_<konto>_<unixzeit>).
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _Conn:
    def __init__(self):
        self.abfragen = []

    async def fetchrow(self, sql, *args):
        self.abfragen.append((" ".join(sql.split()), args))
        # Der Scan gehoert Konto 1: nur mit passender Kennung UND passendem Konto
        if "user_id = $2" in sql and args == ("scan_1_1700000000", 1):
            return {"scan_data": {"issues": [{"title": "Geheim", "category": "x"}]}, "url": "https://a.example"}
        if "user_id" not in sql and args and args[0] == "scan_1_1700000000":
            return {"scan_data": {"issues": [{"title": "Geheim", "category": "x"}]}, "url": "https://a.example"}
        return None


def _worker():
    import background_worker as bw
    return bw.BackgroundWorker.__new__(bw.BackgroundWorker)


def test_worker_laedt_fremden_scan_nicht():
    w = _worker()
    conn = _Conn()
    kontext = asyncio.run(w._load_context(conn, "scan_1_1700000000", {"title": "Impressum fehlt"}, 2))
    assert "Geheim" not in str(kontext) and "a.example" not in str(kontext)
    assert all("user_id = $2" in sql for sql, _ in conn.abfragen)


def test_worker_laedt_eigenen_scan():
    w = _worker()
    kontext = asyncio.run(w._load_context(_Conn(), "scan_1_1700000000", {"title": "Impressum fehlt"}, 1))
    assert "a.example" in str(kontext)


def test_ohne_konto_kein_scan_kontext():
    w = _worker()
    conn = _Conn()
    kontext = asyncio.run(w._load_context(conn, "scan_1_1700000000", {"title": "x"}, None))
    assert conn.abfragen == [] and "a.example" not in str(kontext)


def test_route_speichert_fremde_scan_id_nicht():
    quelle = open(os.path.join(BACKEND, "main_production.py"), encoding="utf-8").read()
    rumpf = quelle[quelle.index("INSERT INTO fix_jobs") - 3000:quelle.index("INSERT INTO fix_jobs")]
    assert "if not scan:\n                scan_id = None" in rumpf
