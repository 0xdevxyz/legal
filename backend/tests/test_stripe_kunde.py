# -*- coding: utf-8 -*-
"""Die Firma aus dem Konto steht auf Stripe-Kunde und Rechnung.

Erster echter Kauf (11.12.2026): Kundin ohne Firmenname und ohne USt-IdNr. in
Stripe, weil der Checkout nur die Mailadresse bekam. complyo verkauft nur an
Unternehmer; der Kunde wird deshalb vor dem Checkout mit der Firma angelegt.
"""
import ast
import asyncio
import os
from unittest.mock import patch

import stripe_kunde
from stripe_kunde import kunde_fuer_checkout, kunde_argumente, B2B_HINWEIS_IM_CHECKOUT

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _Conn:
    def __init__(self, zeile=None, fehler=None):
        self.zeile, self.fehler = zeile, fehler

    async def fetchrow(self, *a):
        if self.fehler:
            raise self.fehler
        return self.zeile


def _lauf(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


def test_ohne_firma_bleibt_es_bei_der_mailadresse():
    with patch.object(stripe_kunde.stripe, "Customer") as kunde:
        assert _lauf(kunde_fuer_checkout(_Conn(), 7, "a@b.de", " ", "k")) is None
        assert not kunde.create.called
    assert kunde_argumente(None, "a@b.de") == {"customer_email": "a@b.de"}


def test_neuer_kunde_traegt_die_firma():
    with patch.object(stripe_kunde.stripe, "Customer") as kunde:
        kunde.list.return_value = {"data": []}
        kunde.create.return_value = {"id": "cus_neu"}
        assert _lauf(kunde_fuer_checkout(_Conn(), 7, "a@b.de", "Muster GmbH", "k")) == "cus_neu"
        kw = kunde.create.call_args.kwargs
        assert kw["name"] == "Muster GmbH" and kw["email"] == "a@b.de"
        assert kw["metadata"]["user_id"] == "7"


def test_kunde_wird_wiederverwendet_statt_neu_angelegt():
    with patch.object(stripe_kunde.stripe, "Customer") as kunde:
        kunde.list.return_value = {"data": [
            {"id": "cus_fremd", "metadata": {"user_id": "8"}, "name": "X"},
            {"id": "cus_alt", "metadata": {"user_id": "7"}, "name": ""},
        ]}
        assert _lauf(kunde_fuer_checkout(_Conn(), 7, "a@b.de", "Muster GmbH", "k")) == "cus_alt"
        assert not kunde.create.called
        assert kunde.modify.call_args.kwargs["name"] == "Muster GmbH"


def test_frueherer_kauf_geht_vor_und_name_bleibt():
    with patch.object(stripe_kunde.stripe, "Customer") as kunde:
        kunde.retrieve.return_value = {"id": "cus_kauf", "name": "Selbst genannt"}
        conn = _Conn({"stripe_customer_id": "cus_kauf"})
        assert _lauf(kunde_fuer_checkout(conn, 7, "a@b.de", "Muster GmbH", "k")) == "cus_kauf"
        assert not kunde.list.called and not kunde.create.called and not kunde.modify.called


def test_fehler_bricht_den_kauf_nicht_ab():
    with patch.object(stripe_kunde.stripe, "Customer") as kunde:
        kunde.list.side_effect = RuntimeError("Stripe weg")
        assert _lauf(kunde_fuer_checkout(_Conn(), 7, "a@b.de", "Muster GmbH", "k")) is None
    assert _lauf(kunde_fuer_checkout(_Conn(fehler=RuntimeError("DB")), 7, "a@b.de", "Muster", "k")) is None


def test_vorhandener_kunde_braucht_customer_update():
    arg = kunde_argumente("cus_1", "a@b.de")
    assert arg == {"customer": "cus_1", "customer_update": {"name": "auto", "address": "auto"}}


def test_hinweis_nennt_unternehmer_und_passt_in_stripe():
    text = B2B_HINWEIS_IM_CHECKOUT["custom_text"]["submit"]["message"]
    assert "Unternehmer" in text and "§ 14 BGB" in text
    assert len(text) <= 1200


def test_jeder_checkout_zeigt_den_hinweis_und_der_tarifkauf_nutzt_den_kunden():
    gefunden = 0
    for datei in ("stripe_routes.py", "addon_payment_routes.py"):
        with open(os.path.join(BACKEND, datei), encoding="utf-8") as fh:
            baum = ast.parse(fh.read())
        for k in ast.walk(baum):
            if (isinstance(k, ast.Call) and isinstance(k.func, ast.Attribute)
                    and k.func.attr == "create"
                    and ast.unparse(k.func.value).endswith("checkout.Session")):
                gefunden += 1
                entpackt = [ast.unparse(x.value) for x in k.keywords if x.arg is None]
                assert "B2B_HINWEIS_IM_CHECKOUT" in entpackt, f"{datei}:{k.lineno}"
                if datei == "stripe_routes.py":
                    assert any(e.startswith("kunde_argumente(") for e in entpackt)
                    assert "customer_email" not in {x.arg for x in k.keywords}
    assert gefunden == 3
