"""Nach dem Kauf muss die Sitzung den neuen Tarif aus dem Backend holen.

Konto 42 kaufte am 12.12.2026 Pro: Stripe aktiv, user_limits und user_modules
richtig, aber die Cookie-Seite zeigte weiter "Jetzt freischalten". Ursache:
next-auth sendet bei `update()` ohne Argument nur ein GET und liest das alte
Token. Erst `update({...})` ist ein POST mit trigger "update", und nur dort
fragt auth.config.ts /api/auth/session-info. Im Backend-Protokoll stand seit
dem Kauf kein einziger Abruf von session-info.
"""
import os
import re

import pytest

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_FRONTEND = os.path.join(BACKEND, "..", "dashboard-react")

ohne_frontend = pytest.mark.skipif(
    not os.path.isdir(os.path.join(_FRONTEND, "src")),
    reason="dashboard-react liegt nicht neben backend/ (Lauf im Backend-Image)",
)


def _lies(*teile):
    with open(os.path.join(_FRONTEND, "src", *teile), encoding="utf-8") as f:
        return f.read()


def _ohne_kommentare(text):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"^\s*//.*$", "", text, flags=re.M)


@ohne_frontend
@pytest.mark.parametrize("datei", [
    ("contexts", "AuthContext.tsx"),
    ("app", "subscription", "page.tsx"),
])
def test_tarifabgleich_ruft_update_mit_argument(datei):
    code = _ohne_kommentare(_lies(*datei))
    assert re.search(r"\b(update|updateSession)\(\{", code), "kein update({...}) gefunden"
    if datei[-1] == "page.tsx":
        assert not re.search(r"\bupdateSession\(\s*\)", code), \
            "updateSession() ohne Argument ist ein GET und holt den Tarif nicht"


@ohne_frontend
def test_auth_context_gleicht_tarif_per_post_ab():
    code = _ohne_kommentare(_lies("contexts", "AuthContext.tsx"))
    block = code.split("setHasSyncedPlan(true);", 1)[1][:200]
    assert "update({" in block
    refresh = code.split("const refreshUser", 1)[1][:120]
    assert "update({" in refresh


@ohne_frontend
def test_browser_kann_tarif_nicht_in_die_sitzung_schreiben():
    code = _ohne_kommentare(_lies("auth.config.ts"))
    assert "Object.assign(token, session)" not in code
    assert "session-info" in code
