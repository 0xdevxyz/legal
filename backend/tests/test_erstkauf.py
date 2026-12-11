"""
Die vier Befunde des ersten echten Kaufs (11.12.2026), als Waechter.

1. Der Add-on-Webhook antwortete auf den Kauf eines Haupttarifs mit 500:
   `checkout.session.completed` geht an beide Endpunkte, der Haupttarif traegt
   kein `addon_key`, und der Handler griff blank darauf zu.
2. `customer.subscription.created` versuchte, vor der Zahlung ein aktives Abo
   anzulegen, und scheiterte nur an einem Typfehler.
3. Die Registrierung schrieb den GEWUENSCHTEN Tarif nach `user_limits`. Wer den
   Checkout abbrach, hatte Pro, ohne zu zahlen.
4. Die protokollierte AGB-Fassung (2026-09-01) passte weder zum "Stand" der
   AGB-Seite noch zur letzten Aenderung des Textes.
"""
import asyncio
import os
import re
import sys

import pytest

os.environ.setdefault("STRIPE_WEBHOOK_SECRET", "whsec_test")
os.environ.setdefault("STRIPE_SECRET_KEY", "sk_test_dummy")

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPO = os.path.dirname(BACKEND)
sys.path.insert(0, BACKEND)


def _lauf(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


class _Verbindung:
    def __init__(self, vorhanden=False):
        self.vorhanden = vorhanden
        self.befehle = []

    async def fetchval(self, sql, *args):
        return self.vorhanden

    async def execute(self, sql, *args):
        self.befehle.append((sql, args))

    async def fetchrow(self, sql, *args):
        return None


class _Pool:
    def __init__(self, verbindung):
        self.verbindung = verbindung

    def acquire(self):
        verbindung = self.verbindung

        class _Kontext:
            async def __aenter__(self):
                return verbindung

            async def __aexit__(self, *a):
                return False

        return _Kontext()


class TestRegistrierungVerschenktKeinenTarif:
    @pytest.mark.parametrize("wunsch", ["pro", "agency", "expert", "update", "single", "monitor"])
    def test_bezahltarif_startet_auf_free(self, monkeypatch, wunsch):
        import auth_routes
        verbindung = _Verbindung()
        monkeypatch.setattr(auth_routes, "db_pool", _Pool(verbindung))
        _lauf(auth_routes.init_user_limits(4711, wunsch))
        assert len(verbindung.befehle) == 1
        sql, args = verbindung.befehle[0]
        assert "INSERT INTO user_limits" in sql
        assert args[0] == 4711
        assert args[1] == "free", f"Tarifwunsch {wunsch!r} wurde ohne Zahlung vergeben"

    def test_free_bleibt_free(self, monkeypatch):
        import auth_routes
        verbindung = _Verbindung()
        monkeypatch.setattr(auth_routes, "db_pool", _Pool(verbindung))
        _lauf(auth_routes.init_user_limits(4711, "free"))
        assert verbindung.befehle[0][1][1] == "free"

    def test_vollzugang_entsteht_nur_im_kaufweg(self):
        """Ausser dem Kaufweg setzt niemand einen Bezahltarif in user_limits."""
        quelle = open(os.path.join(BACKEND, "stripe_routes.py"), encoding="utf-8").read()
        assert "UPDATE user_limits SET plan_type=$1" in quelle


class TestAddonWebhookBeiHaupttarif:
    def test_checkout_ohne_addon_key_ist_kein_fehler(self, monkeypatch):
        import addon_payment_routes as a

        async def darf_nicht(*args, **kwargs):
            raise AssertionError("Haupttarif-Kauf hat ein Add-on angelegt")

        monkeypatch.setattr(a.db_service, "create_user_addon", darf_nicht, raising=False)
        sitzung = {
            "id": "cs_test_haupttarif",
            "subscription": "sub_test",
            "metadata": {"user_id": "41", "plan": "pro", "modules": "[]"},
        }
        _lauf(a.handle_addon_checkout_completed(sitzung))

    def test_checkout_ganz_ohne_metadaten(self):
        import addon_payment_routes as a
        _lauf(a.handle_addon_checkout_completed({"id": "cs_test_leer", "metadata": None}))

    def test_kein_blanker_zugriff_mehr(self):
        quelle = open(os.path.join(BACKEND, "addon_payment_routes.py"), encoding="utf-8").read()
        assert "session['metadata']['addon_key']" not in quelle
        assert "session['metadata']['user_id']" not in quelle


class TestAboAngelegtSchreibtNichts:
    def test_kein_datenbankzugriff_vor_der_zahlung(self, monkeypatch):
        import stripe_routes as s

        async def darf_nicht(*args, **kwargs):
            raise AssertionError("subscription.created hat die Datenbank angefasst")

        monkeypatch.setattr(s, "_ensure_db", darf_nicht)
        _lauf(s.handle_subscription_created({
            "id": "sub_test", "customer": "cus_test", "status": "incomplete",
            "metadata": {"user_id": "41"},
        }))

    def test_legt_kein_aktives_abo_an(self):
        quelle = open(os.path.join(BACKEND, "stripe_routes.py"), encoding="utf-8").read()
        anfang = quelle.index("async def handle_subscription_created")
        ende = quelle.index("async def handle_subscription_updated")
        assert "INSERT INTO subscriptions" not in quelle[anfang:ende]


MONATE = {
    "Januar": 1, "Februar": 2, "März": 3, "April": 4, "Mai": 5, "Juni": 6,
    "Juli": 7, "August": 8, "September": 9, "Oktober": 10, "November": 11,
    "Dezember": 12,
}
AGB_SEITE = os.path.join(REPO, "landing-react", "src", "app", "agb", "page.tsx")


@pytest.mark.skipif(not os.path.exists(AGB_SEITE), reason="Landing nicht im Baum (Backend-Image)")
class TestAgbStandGleichFassung:
    def test_seite_nennt_die_protokollierte_fassung(self):
        from vertragsstand import AGB_VERSION
        text = open(AGB_SEITE, encoding="utf-8").read()
        treffer = re.search(r"Stand: (\d{1,2})\. (\w+) (\d{4})", text)
        assert treffer, "Die AGB-Seite nennt keinen Stand"
        tag, monat, jahr = treffer.groups()
        stand = f"{jahr}-{MONATE[monat]:02d}-{int(tag):02d}"
        assert stand == AGB_VERSION, (
            f"AGB-Seite sagt {stand}, protokolliert wird {AGB_VERSION}: der Nachweis "
            f"nennt eine Fassung, die so nicht angezeigt wird")
