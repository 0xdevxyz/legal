"""Kurze Knopftexte als Vorgabe (Daniel, 04.12.2026).

Die Vorgabe steht an fuenf Stellen: zweimal beim Anlegen einer Konfiguration,
einmal in der Antwort ohne Konfiguration, im Widget und im Designer des
Dashboards. Bleibt eine davon lang, kommt der lange Text mit der naechsten
Anlage oder dem naechsten Speichern zurueck.
"""
import importlib.util
import sys
import types
from pathlib import Path
from unittest import mock

import pytest

BACKEND = Path(__file__).resolve().parent.parent
ALT = (
    "Nur essenzielle Cookies akzeptieren",
    "Individuelle Datenschutzeinstellungen",
    "Accept essential cookies only",
    "Individual privacy settings",
)
STELLEN = (
    BACKEND / "website_routes.py",
    BACKEND / "cookie_compliance_routes.py",
    BACKEND / "widgets" / "cookie_banner_v2.js",
    BACKEND.parent / "dashboard-react" / "src" / "components" / "cookie-compliance" / "CookieBannerDesigner.tsx",
)


def _migration():
    pfad = BACKEND / "alembic" / "versions" / "20261204_0040_knopftexte_kurz.py"
    spec = importlib.util.spec_from_file_location("knopftexte_kurz", pfad)
    modul = importlib.util.module_from_spec(spec)
    try:
        import alembic.op  # noqa: F401
        spec.loader.exec_module(modul)
    except ImportError:
        # Ohne installiertes alembic (Testlauf ausserhalb des Images) reicht ein
        # leerer Platzhalter: geprueft werden nur die Anweisungen, nicht der Lauf.
        ersatz = types.ModuleType("alembic")
        ersatz.op = types.SimpleNamespace(execute=lambda sql: None)
        with mock.patch.dict(sys.modules, {"alembic": ersatz}):
            spec.loader.exec_module(modul)
    return modul


@pytest.mark.parametrize("stelle", STELLEN, ids=lambda p: p.name)
def test_keine_lange_vorgabe_mehr(stelle):
    if not stelle.exists():   # das Backend-Image enthaelt das Dashboard nicht
        pytest.skip(f"{stelle.name} liegt in diesem Baum nicht")
    text = stelle.read_text(encoding="utf-8")
    assert not [a for a in ALT if a in text]


def test_vorgabe_beim_anlegen_ist_kurz():
    for name in ("website_routes.py", "cookie_compliance_routes.py"):
        text = (BACKEND / name).read_text(encoding="utf-8")
        assert '"reject_all": "Nur notwendige"' in text, name
        assert '"settings": "Einstellungen"' in text, name
    assert text.count('"reject_all": "Nur notwendige"') == 2   # Anlage und Antwort ohne Konfiguration


def test_widget_vorgabe_ist_kurz():
    js = (BACKEND / "widgets" / "cookie_banner_v2.js").read_text(encoding="utf-8")
    assert "continueWithout: 'Nur notwendige'" in js
    assert "settingsLink: 'Einstellungen'" in js


def test_migration_stellt_nur_die_woertliche_alte_vorgabe_um():
    m = _migration()
    assert m.down_revision == "0039_farben_automatisch"
    sqls = list(m.anweisungen())
    assert len(sqls) == 4
    for (sprache, feld, alt, neu), sql in zip(m.UMSTELLUNG, sqls):
        assert alt in ALT and len(neu) < len(alt)
        assert f"'{{{sprache},{feld}}}'" in sql and f"'\"{neu}\"'::jsonb" in sql
        # nur der genaue alte Text, kein LIKE: eigene Texte bleiben stehen
        assert sql.rstrip().endswith(f"-> '{sprache}' ->> '{feld}' = '{alt}'")
        assert "revision" not in sql
