"""
Umsatzsteuer im Stripe-Checkout (Entscheidung Daniel, 30.11.2026, Punkt 15).

Die Preise sind netto angelegt (tax_behavior=exclusive, complyo verkauft nur
an Unternehmer, AGB Ziffer 1). Ohne diese Optionen stand auf jeder Rechnung
der Nettobetrag ohne Steuer.

- automatic_tax: Stripe Tax rechnet die Steuer aus der Rechnungsanschrift.
  Kunde in Deutschland: 19 % (auch B2B, im Inland gibt es kein Reverse Charge).
  Kunde in einem anderen EU-Land mit gültiger USt-IdNr.: 0 % mit Hinweis
  "Reverse Charge" auf der Rechnung.
- tax_id_collection: Der Checkout fragt die USt-IdNr. ab, Stripe prüft das
  Format (und bei EU-Nummern VIES) und schreibt sie auf die Rechnung.

Voraussetzung im Stripe-Konto: Tax-Einstellungen aktiv (Sitz der Firma) und
eine Registrierung für DE. Ohne Registrierung rechnet Stripe 0 % und der
Checkout läuft trotzdem durch; deshalb prüft
`scripts/stripe-live-umschalten.py pruefen` die Registrierung mit.

Ein Dict statt einer Funktion, damit alle drei Checkout-Stellen (Tarif,
Add-on-Abo, Add-on-Einmalzahlung) dieselben Optionen per ** übernehmen und
der Wächter tests/test_stripe_steuer.py sie an einer Stelle findet.
"""

STEUER_IM_CHECKOUT = {
    "automatic_tax": {"enabled": True},
    "tax_id_collection": {"enabled": True},
}
