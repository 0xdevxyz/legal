"""
Waechter fuer die Wochen-Crons mit Marke (scripts/cron-lauf.sh, eingetragen 01.12.2026):
farben (Bannerfarben nachziehen) und pruefstand. Drei Zustaende muessen unterscheidbar
sein: gelaufen und gut, gelaufen und gescheitert, nicht gelaufen.
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
pytest.importorskip("feedparser")

from cronjobs import betriebswaechter as bw  # noqa: E402

JETZT = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def _marke(tmp_path, name, exit_code=0, vor_stunden=1):
    ende = (JETZT - timedelta(hours=vor_stunden)).strftime("%Y-%m-%dT%H:%M:%SZ")
    (tmp_path / f"cron-{name}.json").write_text(json.dumps({"name": name, "exit": exit_code, "ende": ende}))


@pytest.fixture
def marken(tmp_path, monkeypatch):
    monkeypatch.setattr(bw, "CRON_MARKEN_DIR", tmp_path)
    # Die Faelle unten pruefen das Verhalten an zwei Crons. Welche Crons im
    # Betrieb erwartet werden, haelt test_erwartete_crons fest.
    monkeypatch.setattr(bw, "CRON_ERWARTET", {"farben": 8 * 24, "pruefstand": 8 * 24})
    return tmp_path


def test_erwartete_crons():
    """Wissens-Updater und EUR-Lex standen vom 11.11. bis 11.12.2026 still
    (Rechtefehler nach dem Serverumzug). Seitdem laufen sie mit Marke."""
    assert {"farben", "pruefstand", "wissen", "eurlex", "websitemonitor"} <= set(bw.CRON_ERWARTET)
    assert bw.CRON_ERWARTET["wissen"] <= 48


def _schluessel(befunde):
    return sorted(k for k, _ in befunde)


def test_alles_gut_kein_befund(marken):
    _marke(marken, "farben")
    _marke(marken, "pruefstand")
    assert bw.pruefe_cronlaeufe(JETZT) == []


def test_nie_gelaufen_ist_ein_befund(marken):
    _marke(marken, "farben")
    assert _schluessel(bw.pruefe_cronlaeufe(JETZT)) == ["cron-pruefstand-nie-gelaufen"]


def test_zu_alt_ist_ein_befund(marken):
    _marke(marken, "farben", vor_stunden=9 * 24)
    _marke(marken, "pruefstand")
    assert _schluessel(bw.pruefe_cronlaeufe(JETZT)) == ["cron-farben-veraltet"]


def test_fehlschlag_ist_ein_befund_mit_eigenem_text_fuer_den_pruefstand(marken):
    _marke(marken, "farben", exit_code=2)
    _marke(marken, "pruefstand", exit_code=1)
    befunde = dict(bw.pruefe_cronlaeufe(JETZT))
    assert "cron-farben-exit-2" in befunde
    assert "Verdachtsart" in befunde["cron-pruefstand-exit-1"]


def test_kaputte_marke(marken):
    (marken / "cron-farben.json").write_text("{kaputt")
    _marke(marken, "pruefstand")
    assert _schluessel(bw.pruefe_cronlaeufe(JETZT)) == ["cron-farben-marke-unlesbar"]


def test_ist_in_main_verdrahtet():
    quelle = open(bw.__file__, encoding="utf-8").read()
    assert "befunde.extend(pruefe_cronlaeufe())" in quelle


def test_wrapper_schreibt_marke_auch_bei_fehlschlag(tmp_path):
    import subprocess
    skript = os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "cron-lauf.sh")
    env = dict(os.environ, CRON_MARKEN_DIR=str(tmp_path))
    r = subprocess.run(["sh", skript, "probe", "sh", "-c", "exit 3"], env=env, capture_output=True)
    assert r.returncode == 3
    marke = json.loads((tmp_path / "cron-probe.json").read_text())
    assert marke["exit"] == 3 and marke["ende"].endswith("Z")
