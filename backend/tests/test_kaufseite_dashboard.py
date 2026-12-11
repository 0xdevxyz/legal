"""Kaufseite, Add-on-Katalog und Presseschau sagen nichts zu, was nicht gilt.

Abgleich Versprechen gegen Tatsachen, 11.12.2026. Gemessen:
  * /subscription im Dashboard zeigte 19 und 49 EUR statt 29 und 59, dazu
    "SLA Garantie", "Dedicated Account Manager", "Unbegrenzte KI-Fixes".
  * Der oeffentliche Add-on-Katalog bot "24/7 Support", "Response-Zeit < 2
    Stunden" und ein "Rechtsgutachten" an, zwei Eintraege waren kaufbar.
  * /api/legal/news lieferte einen Strafprozessbericht als kritische Meldung.
"""
import os
import re
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
WURZEL = BACKEND.parent
sys.path.insert(0, str(BACKEND))

KAUFSEITE = WURZEL / "dashboard-react" / "src" / "app" / "subscription" / "page.tsx"
frontend_da = pytest.mark.skipif(not KAUFSEITE.exists(), reason="dashboard-react nicht eingehaengt")

# Zusagen, hinter denen keine Leistung steht. Gilt fuer Kaufseite und Katalog.
OHNE_DECKUNG = [
    "SLA", "Account Manager", "24/7", "Unbegrenzte KI", "Auto-Update",
    "Rechtsgutachten", "zertifizierte", "Response-Zeit", "rund um die Uhr",
    "White-Label", "Garantie",
]


def _plans_quelle() -> str:
    quelle = (BACKEND / "stripe_routes.py").read_text(encoding="utf-8")
    abschnitt = quelle[quelle.index('@router.get("/plans")'):]
    return abschnitt[:abschnitt.index("\n@router.post")]


class TestKaufseite:
    @frontend_da
    def test_kein_preis_im_bauteil(self):
        text = KAUFSEITE.read_text(encoding="utf-8")
        treffer = re.findall(r"price:\s*\d+|\b\d{2,4}\s?€", text)
        assert not treffer, (
            f"Feste Betraege auf der Kaufseite: {treffer}. Preise kommen aus "
            "GET /api/stripe/plans, derselben Quelle wie der Checkout.")
        assert "/api/stripe/plans" in text

    @frontend_da
    @pytest.mark.parametrize("wort", OHNE_DECKUNG)
    def test_keine_zusage_ohne_deckung_im_bauteil(self, wort):
        assert wort not in KAUFSEITE.read_text(encoding="utf-8"), (
            f"'{wort}' steht auf der Kaufseite. Leistungszeilen kommen aus dem Backend.")

    @frontend_da
    @pytest.mark.parametrize("wort", OHNE_DECKUNG + ["automatischer Aktualisierung"])
    def test_keine_zusage_ohne_deckung_im_paywall_dialog(self, wort):
        dialog = KAUFSEITE.parents[2] / "components" / "dashboard" / "StripePaywallModal.tsx"
        assert wort not in dialog.read_text(encoding="utf-8"), (
            f"'{wort}' steht im Paywall-Dialog, dem letzten Bildschirm vor dem Kauf.")

    @pytest.mark.parametrize("wort", OHNE_DECKUNG + ["konform", "rechtssicher", "abmahnsicher"])
    def test_keine_zusage_ohne_deckung_in_der_tarifliste(self, wort):
        zeilen = [z for z in _plans_quelle().splitlines() if not z.strip().startswith("#")]
        assert wort.lower() not in "\n".join(zeilen).lower()

    def test_tarifliste_fuehrt_start_pro_agentur(self):
        q = _plans_quelle()
        gezeigt = re.findall(r'"id":\s*"(\w+)"[^{}]*?"listed":\s*True', q, re.S)
        assert gezeigt == ["single", "pro", "agency"], gezeigt
        assert re.search(r'"id":\s*"single",\s*"name":\s*"Start",\s*"price_monthly":\s*29\b', q)


class TestAddonKatalog:
    def _modul(self, monkeypatch):
        monkeypatch.setenv("STRIPE_WEBHOOK_SECRET_ADDONS", "whsec_test")
        monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_dummy")
        return pytest.importorskip("addon_payment_routes")

    def test_nicht_lieferbares_steht_nicht_im_katalog(self, monkeypatch):
        m = self._modul(monkeypatch)
        monatlich = m._lieferbar(m.MONTHLY_ADDONS)
        einmalig = m._lieferbar(m.ONETIME_ADDONS)
        assert "priority_support" not in monatlich
        assert not einmalig, f"Einmal-Add-ons ohne Lieferfaehigkeit im Katalog: {list(einmalig)}"

    def test_katalog_ohne_zusage_ohne_deckung(self, monkeypatch):
        m = self._modul(monkeypatch)
        text = repr(m._lieferbar(m.MONTHLY_ADDONS)) + repr(m._lieferbar(m.ONETIME_ADDONS))
        for wort in OHNE_DECKUNG:
            assert wort not in text, f"'{wort}' steht im ausgelieferten Add-on-Katalog"

    def test_kaufweg_lehnt_nicht_lieferbares_ab(self):
        quelle = (BACKEND / "addon_payment_routes.py").read_text(encoding="utf-8")
        assert quelle.count("or addon_key in NICHT_LIEFERBAR") == 2, (
            "Beide Kaufendpunkte (Abo und Einmalkauf) muessen nicht lieferbare Add-ons ablehnen")


class TestPresseschau:
    def setup_method(self):
        pytest.importorskip("feedparser")

    def test_fremde_themen_fallen_heraus(self):
        import news_service as ns
        assert not ns.betrifft_webseitenrecht("Nord-Stream-Prozess, Tag 14", "Zeuge sagt aus")
        assert not ns.betrifft_webseitenrecht("Elektronische Aufenthaltsüberwachung", "Fußfessel")
        assert ns.betrifft_webseitenrecht("EuGH zum Cookie-Banner", "")
        assert ns.betrifft_webseitenrecht("BFSG: Marktüberwachung prüft", "")

    def test_keine_stufe_kritisch_aus_stichwoertern(self):
        import news_service as ns
        dienst = ns.NewsService.__new__(ns.NewsService) if hasattr(ns, "NewsService") else None
        klasse = dienst or next(
            v.__new__(v) for v in vars(ns).values()
            if isinstance(v, type) and hasattr(v, "_classify_news"))
        art, stufe = klasse._classify_news("Urteil: Bußgeld und Strafe nach Verstoß", "Klage, Abmahnung", [])
        assert stufe == "info" and art != "critical"

    def test_auslieferung_filtert_und_stuft_nicht(self):
        quelle = (BACKEND / "news_service.py").read_text(encoding="utf-8")
        rumpf = quelle.split("async def get_recent_news")[1].split("async def get_news_stats")[0]
        assert "~* $1" in rumpf and "THEMEN_MUSTER" in rumpf
        assert '"severity": "info"' in rumpf
