# -*- coding: utf-8 -*-
"""Die Landing zeigt dieselben Preise, die der Checkout bucht.

Preisrunde 01.12.2026 (Daniel, Variante A): Start 29, Pro 59, Agentur 299.
Startseite, Preistabelle, Agentur-Abschnitt, Ergebnisseite und Rechner lesen
ihre Beträge aus landing-react/src/components/kampagne/angebot.ts. Der
Checkout liest GET /api/stripe/plans (stripe_routes.py). Laufen beide
auseinander, steht "59 gezeigt, 89 gebucht" wieder auf der Seite.
"""
import os
import re

import pytest

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WURZEL = os.path.dirname(BACKEND)
ANGEBOT = os.path.join(WURZEL, "landing-react", "src", "components", "kampagne", "angebot.ts")

landing_da = pytest.mark.skipif(not os.path.exists(ANGEBOT), reason="landing-react nicht eingehaengt")


def _angebot():
    text = open(ANGEBOT, encoding="utf-8").read()
    werte = {}
    for name, wert in re.findall(r"export const (\w+) = '([\d.]+) €';", text):
        werte[name] = int(wert.replace(".", ""))
    return werte


def _plans():
    quelle = open(os.path.join(BACKEND, "stripe_routes.py"), encoding="utf-8").read()
    abschnitt = quelle[quelle.index('@router.get("/plans")'):]
    preise = {}
    for t in re.finditer(r'"id":\s*"(\w+)".*?"price_monthly":\s*(\d+),\s*"price_yearly":\s*(\d+)',
                         abschnitt, re.S):
        preise.setdefault(t.group(1), (int(t.group(2)), int(t.group(3))))
    return preise


@landing_da
def test_pro_und_agentur_wie_im_checkout():
    a, p = _angebot(), _plans()
    assert (a["PREIS_PRO"], a["PREIS_PRO_JAHR"]) == p["pro"], (a, p["pro"])
    assert (a["AGENTUR_PREIS_MONAT"], a["AGENTUR_PREIS_JAHR"]) == p["agency"], (a, p["agency"])


@landing_da
def test_start_ist_der_einzelsaeulen_preis():
    """Start ist technisch der Tarif single, 29 EUR je Säule im Stripe-Katalog."""
    skript = open(os.path.join(WURZEL, "scripts", "stripe-live-umschalten.py"), encoding="utf-8").read()
    m = re.search(r'"complyo_single_monthly",\s*"[^"]+",\s*(\d+),', skript)
    assert m and int(m.group(1)) == _angebot()["PREIS_START"] * 100


@landing_da
def test_kein_early_access_mehr_auf_der_landing():
    """Der Gutschein zieht 40 EUR ab. Auf 59 EUR waeren das 19 EUR im Monat."""
    kampagne = os.path.dirname(ANGEBOT)
    for wurzel, _, dateien in os.walk(os.path.dirname(kampagne)):
        for d in dateien:
            if d.endswith(".tsx") and d not in ("WartelistenFormular.tsx", "PlatzZaehler.tsx"):
                text = open(os.path.join(wurzel, d), encoding="utf-8").read()
                assert "PREIS_EARLY" not in text and "PLAETZE" not in text, d
