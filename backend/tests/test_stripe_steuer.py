# -*- coding: utf-8 -*-
"""Jeder Checkout rechnet die Umsatzsteuer über Stripe Tax und fragt die USt-IdNr. ab.

Entscheidung Daniel, 30.11.2026 (Punkt 15): Stripe Tax mit Reverse Charge
statt fester 19 %. Die Preise sind netto (tax_behavior=exclusive). Fehlt
automatic_tax an einer Stelle, steht auf genau dieser Rechnung der
Nettobetrag ohne Steuer, und das fällt erst bei der Umsatzsteuer-Voranmeldung
auf.
"""
import ast
import os

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KAUFWEGE = ("stripe_routes.py", "addon_payment_routes.py")


def _checkout_aufrufe(datei):
    with open(os.path.join(BACKEND, datei), encoding="utf-8") as fh:
        baum = ast.parse(fh.read())
    for knoten in ast.walk(baum):
        if (isinstance(knoten, ast.Call)
                and isinstance(knoten.func, ast.Attribute)
                and knoten.func.attr == "create"
                and ast.unparse(knoten.func.value).endswith("checkout.Session")):
            yield knoten


def test_optionen_sind_gesetzt():
    from stripe_steuer import STEUER_IM_CHECKOUT
    assert STEUER_IM_CHECKOUT["automatic_tax"] == {"enabled": True}
    assert STEUER_IM_CHECKOUT["tax_id_collection"] == {"enabled": True}


def test_jeder_checkout_uebernimmt_die_steueroptionen():
    gefunden = 0
    for datei in KAUFWEGE:
        for aufruf in _checkout_aufrufe(datei):
            gefunden += 1
            entpackt = [ast.unparse(k.value) for k in aufruf.keywords if k.arg is None]
            assert "STEUER_IM_CHECKOUT" in entpackt, (
                f"{datei}:{aufruf.lineno} legt einen Checkout ohne Stripe Tax an. "
                f"Die Rechnung zeigt dann den Nettobetrag ohne Umsatzsteuer.")
            namen = {k.arg for k in aufruf.keywords if k.arg}
            assert "billing_address_collection" in namen, (
                f"{datei}:{aufruf.lineno}: Stripe Tax braucht die Rechnungsanschrift")
            # Eine eigene Steuerangabe daneben würde Stripe Tax übersteuern
            assert not namen & {"automatic_tax", "tax_id_collection", "tax_rates"}, (
                f"{datei}:{aufruf.lineno} setzt Steueroptionen an STEUER_IM_CHECKOUT vorbei")
    assert gefunden == 3, f"Erwartet 3 Checkout-Stellen, gefunden {gefunden}"
