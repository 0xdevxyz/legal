"""
Kein Konto und kein Kauf ohne protokollierte Vertragsannahme (11.12.2026).

Pruefung des Kaufwegs gegen die Liste "Haken, Nachweis, Dokumente":
  1. Die AGB standen nur in einer Fusszeile, nicht im Haken.
  2. Die Fusszeile liess den Kunden der Datenschutzerklaerung "zustimmen".
  3. Der Server pruefte weder Unternehmer-Bestaetigung noch Fassungen, und der
     Checkout fragte nicht nach einer Annahme.
  4. Fiel das Protokoll aus, lief der Kauf ohne Nachweis weiter.
  5. Die Firma war optional.
  6. Es gab keine eigene Bestellbestaetigung, nur Stripes Beleg.
  9. Die Google-Registrierung ging ohne Haken in den Checkout.
"""
import asyncio
import os
import re
import sys
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

os.environ.setdefault("STRIPE_WEBHOOK_SECRET", "whsec_test")
os.environ.setdefault("STRIPE_SECRET_KEY", "sk_test_dummy")

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPO = os.path.dirname(BACKEND)
sys.path.insert(0, BACKEND)

import kaufbestaetigung  # noqa: E402
import vertrag_pflicht  # noqa: E402
from vertragsstand import AGB_VERSION, AVV_VERSION  # noqa: E402

REGISTRIERUNG = os.path.join(REPO, "dashboard-react", "src", "app", "register", "page.tsx")
SOCIAL = os.path.join(REPO, "dashboard-react", "src", "components", "SocialLoginButtons.tsx")
frontend_da = pytest.mark.skipif(
    not os.path.exists(REGISTRIERUNG), reason="dashboard-react nicht eingehaengt")


def _lauf(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


def _conn(zeile):
    conn = MagicMock()
    conn.fetchrow = AsyncMock(return_value=zeile)
    return conn


GUT = {"agb_version": AGB_VERSION, "avv_version": AVV_VERSION,
       "unternehmer_bestaetigt": True,
       "angenommen_am": datetime(2026, 12, 11, 10, 3, tzinfo=timezone.utc)}


class TestAktuelleAnnahme:
    def test_vollstaendig_und_aktuell(self):
        assert _lauf(vertrag_pflicht.aktuelle_annahme(_conn(GUT), 7)) == GUT

    def test_keine_zeile(self):
        assert _lauf(vertrag_pflicht.aktuelle_annahme(_conn(None), 7)) is None

    @pytest.mark.parametrize("aenderung", [
        {"unternehmer_bestaetigt": False},
        {"agb_version": "2026-09-01"},
        {"agb_version": None},
        {"avv_version": None},
        {"avv_version": "2025-01-01"},
    ])
    def test_unvollstaendig_oder_veraltet(self, aenderung):
        assert _lauf(vertrag_pflicht.aktuelle_annahme(_conn({**GUT, **aenderung}), 7)) is None

    def test_datenbankfehler_wird_nicht_zu_ja(self):
        conn = MagicMock()
        conn.fetchrow = AsyncMock(side_effect=RuntimeError("weg"))
        with pytest.raises(RuntimeError):
            _lauf(vertrag_pflicht.aktuelle_annahme(conn, 7))


# ---------------------------------------------------------------------------
# Checkout
# ---------------------------------------------------------------------------

class _Pool:
    def __init__(self, conn):
        self.conn = conn

    def acquire(self):
        conn = self.conn

        class _K:
            async def __aenter__(self):
                return conn

            async def __aexit__(self, *a):
                return False

        return _K()


def _checkout(monkeypatch, annahme, fehler=None):
    import stripe_routes

    conn = MagicMock()
    conn.fetchrow = AsyncMock(return_value={"email": "k@example.de"})
    monkeypatch.setattr(stripe_routes.db_service, "pool", _Pool(conn), raising=False)
    monkeypatch.setattr(stripe_routes, "_ensure_db", AsyncMock())
    if fehler:
        monkeypatch.setattr(stripe_routes, "aktuelle_annahme", AsyncMock(side_effect=fehler))
    else:
        monkeypatch.setattr(stripe_routes, "aktuelle_annahme", AsyncMock(return_value=annahme))
    angelegt = MagicMock(side_effect=AssertionError("Stripe darf nicht erreicht werden"))
    monkeypatch.setattr(stripe_routes.stripe.checkout.Session, "create", angelegt)
    anfrage = stripe_routes.CheckoutRequest(
        plan="pro", success_url="https://app.complyo.de/ok", cancel_url="https://app.complyo.de/nein")
    return stripe_routes.create_checkout_session(anfrage, {"user_id": 7})


class TestCheckoutVerlangtAnnahme:
    def test_ohne_annahme_409_und_kein_stripe_aufruf(self, monkeypatch):
        with pytest.raises(HTTPException) as e:
            _lauf(_checkout(monkeypatch, None))
        assert e.value.status_code == 409
        assert "AGB" in e.value.detail

    def test_lesefehler_ist_503_nicht_durchwinken(self, monkeypatch):
        with pytest.raises(HTTPException) as e:
            _lauf(_checkout(monkeypatch, None, fehler=RuntimeError("Tabelle weg")))
        assert e.value.status_code == 503

    def test_pruefung_steht_vor_dev_modus_und_stripe(self):
        text = open(os.path.join(BACKEND, "stripe_routes.py"), encoding="utf-8").read()
        rumpf = text[text.index("async def create_checkout_session"):]
        rumpf = rumpf[:rumpf.index("@router.post(\"/create-portal-session\")")]
        pruefung = rumpf.index("aktuelle_annahme(conn, user_id)")
        assert pruefung < rumpf.index("if DEV_MODE or BYPASS_PAYMENT")
        assert pruefung < rumpf.index("stripe.checkout.Session.create(")


# ---------------------------------------------------------------------------
# Registrierung
# ---------------------------------------------------------------------------

class TestRegistrierungVerlangtBestaetigung:
    """Am Quelltext: die Ablehnung steht VOR dem Anlegen des Kontos."""

    def _rumpf(self):
        text = open(os.path.join(BACKEND, "auth_routes.py"), encoding="utf-8").read()
        rumpf = text[text.index("async def register(request: Request, body: RegisterRequest)"):]
        return rumpf[:rumpf.index("await auth_service.register_user(")]

    def test_unternehmer(self):
        assert "if not body.unternehmer_bestaetigt:" in self._rumpf()

    def test_fassungen(self):
        assert ("body.agb_version != AGB_VERSION or body.avv_version != AVV_VERSION"
                in self._rumpf())

    def test_firma(self):
        assert '(body.company or "").strip()' in self._rumpf()

    def test_protokoll_meldet_ob_es_geschrieben_hat(self):
        import auth_routes
        pool = MagicMock()
        pool.acquire.side_effect = RuntimeError("Datenbank weg")
        alt = auth_routes.db_pool
        auth_routes.db_pool = pool
        try:
            anfrage = MagicMock()
            anfrage.headers = {}
            ok = _lauf(auth_routes.protokolliere_vertragsannahme(
                1, "a@example.de", anfrage, True, AGB_VERSION, AVV_VERSION))
        finally:
            auth_routes.db_pool = alt
        assert ok is False


# ---------------------------------------------------------------------------
# Bestellbestaetigung
# ---------------------------------------------------------------------------

class TestBestellbestaetigung:
    def test_nennt_tarif_preis_kuendigung_und_fassungen(self):
        betreff, html, text = kaufbestaetigung.baue("Erika Muster", "pro", "monthly", 5900, GUT)
        assert "Pro" in betreff
        for stueck in ("59,00 € netto je Monat", "zuzüglich Umsatzsteuer",
                       "30 Tagen zum Ende eines Abrechnungszeitraums",
                       "https://complyo.de/agb", "https://complyo.de/avv",
                       "Fassung vom 01.10.2026" if AGB_VERSION == "2026-10-01" else "Fassung vom",
                       "11.12.2026, 11:03 Uhr"):
            assert stueck in text, stueck
        assert "59,00 € netto je Monat" in html

    def test_ohne_betrag_keine_erfundene_zahl(self):
        _, _, text = kaufbestaetigung.baue("E", "pro", "monthly", None, GUT)
        assert "Preis:" not in text

    def test_name_wird_maskiert(self):
        _, html, _ = kaufbestaetigung.baue("<script>x</script>", "pro", "monthly", 5900, GUT)
        assert "<script>x" not in html

    def test_behauptet_keinen_zustand(self):
        _, _, text = kaufbestaetigung.baue("E", "pro", "monthly", 5900, GUT)
        for wort in ("rechtssicher", "konform", "abmahnsicher"):
            assert wort not in text.lower()

    def test_sende_wirft_nie(self):
        conn = MagicMock()
        conn.fetchrow = AsyncMock(side_effect=RuntimeError("weg"))
        assert _lauf(kaufbestaetigung.sende(conn, 7, "pro", {})) is False

    def test_haengt_an_beiden_wegen_und_nur_bei_neuem_abo(self):
        text = open(os.path.join(BACKEND, "stripe_routes.py"), encoding="utf-8").read()
        assert text.count("await kaufbestaetigung.sende(conn, user_id, plan, session)") == 2
        assert "if newly_activated and not is_addon_plan(plan):" in text
        assert "if neu_aktiviert and not is_addon_plan(plan):" in text


# ---------------------------------------------------------------------------
# Formular
# ---------------------------------------------------------------------------

@frontend_da
class TestFormular:
    def _seite(self):
        return open(REGISTRIERUNG, encoding="utf-8").read()

    def test_agb_stehen_im_haken(self):
        seite = self._seite()
        haken = seite[seite.index('id="vertrag"'):]
        haken = haken[:haken.index("</label>")]
        assert "https://complyo.de/agb" in haken
        assert "https://complyo.de/avv" in haken
        assert "required" in haken

    def test_knopf_braucht_beide_haken(self):
        assert "disabled={isSubmitting || !istUnternehmer || !vertragAngenommen}" in self._seite()

    def test_keine_zustimmung_zur_datenschutzerklaerung(self):
        seite = re.sub(r"\{/\*.*?\*/\}", "", self._seite(), flags=re.S)
        fuss = seite[seite.index('<p className="lg-legal">'):]
        fuss = fuss[:fuss.index("</p>")]
        assert "stimmen" not in fuss and "akzeptier" not in fuss
        assert "https://complyo.de/datenschutz" in fuss

    def test_firma_ist_pflicht(self):
        zeile = next(z for z in self._seite().splitlines() if "id: 'company'" in z and "feld(" in z)
        assert "pflicht: true" in zeile and "optional" not in zeile

    def test_kuendigungsfrist_steht_in_der_uebersicht(self):
        assert "Frist von 30 Tagen zum Ende" in self._seite()

    def test_google_registrierung_braucht_die_haken(self):
        knopf = open(SOCIAL, encoding="utf-8").read()
        assert knopf.count("if (mode === 'register' && !vertragBestaetigt)") == 2
        assert "/api/auth/vertrag-annehmen" in knopf
        assert knopf.index("/api/auth/vertrag-annehmen") < knopf.index("/api/stripe/create-checkout")
        assert "vertragBestaetigt={istUnternehmer && vertragAngenommen}" in self._seite()
