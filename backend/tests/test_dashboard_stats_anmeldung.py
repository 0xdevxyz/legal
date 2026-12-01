"""
GET /api/v2/dashboard/stats lieferte bis 01.12.2026 ohne Anmeldung die letzten
zehn Scans jedes Kontos (?user_id=N, Vorgabe 1). Gefunden in der zweiten
Sicherheits-Nachtschicht von aussen. Waechter: die Route verlangt eine Anmeldung
und nimmt die Kontokennung nie aus der Abfrage.
"""
import inspect
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import dashboard_routes  # noqa: E402
from dependencies import get_current_user  # noqa: E402


def test_stats_verlangt_anmeldung_und_keine_user_id_aus_der_abfrage():
    sig = inspect.signature(dashboard_routes.get_dashboard_stats)
    assert "user_id" not in sig.parameters
    abh = [p.default for p in sig.parameters.values()]
    assert any(getattr(d, "dependency", None) is get_current_user for d in abh)


def test_keine_route_im_dashboard_router_nimmt_user_id_aus_der_abfrage():
    for route in dashboard_routes.dashboard_router.routes:
        namen = {p.name for p in route.dependant.query_params}
        assert "user_id" not in namen, f"{route.path} nimmt user_id aus der Abfrage"


def test_aussenwaechter_fragt_ohne_anmeldung_nach():
    """Der Betriebswaechter prueft stuendlich von aussen, dass diese Route 401/403 liefert."""
    import pytest
    pytest.importorskip("feedparser")
    from cronjobs import betriebswaechter as bw
    assert any(p.startswith("/api/v2/dashboard/stats") for p in bw.ROUTEN_NUR_ANGEMELDET)
    assert set(bw.ROUTEN_ANGEMELDET) <= set(bw.ROUTEN_NUR_ANGEMELDET)
    assert "await pruefe_aussen_ohne_anmeldung()" in open(bw.__file__, encoding="utf-8").read()
