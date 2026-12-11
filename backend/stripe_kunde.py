"""
Der Stripe-Kunde traegt die Firma, bevor der Checkout beginnt.

Bis zum 11.12.2026 bekam der Checkout nur die Mailadresse (`customer_email`).
Stripe legte den Kunden dann selbst an, mit dem Namen des Karteninhabers. Die
USt-IdNr.-Abfrage (stripe_steuer.py) ist freiwillig, und wer sie ueberspringt,
gibt auch keinen Firmennamen an: auf der ersten echten Rechnung stand deshalb
eine Privatperson ohne Firma. complyo verkauft nur an Unternehmer (AGB
Ziffer 1); die Firma aus dem Konto (Pflichtfeld der Registrierung) gehoert
auf Kunde und Rechnung.

Der Kunde wird je Konto einmal angelegt und wiederverwendet (Reihenfolge:
frueherer Kauf in `subscriptions`, sonst Stripe-Kunde mit derselben Mail und
`metadata.user_id`). Ein abgebrochener Checkout hinterlaesst so hoechstens
einen leeren Kunden je Konto.

Jeder Fehler hier fuehrt zurueck auf den alten Weg (`customer_email`): ein
fehlender Firmenname auf der Rechnung ist schlimmer als nichts, aber ein
abgebrochener Kauf ist schlimmer als ein fehlender Firmenname.
"""
import logging
from typing import Any, Dict, Optional

import stripe

logger = logging.getLogger(__name__)

# Steht im Checkout ueber dem Bezahlknopf. Wiederholt die Bestaetigung aus der
# Registrierung an der Stelle, an der der Vertrag geschlossen wird.
B2B_HINWEIS_IM_CHECKOUT = {
    "custom_text": {
        "submit": {
            "message": (
                "complyo richtet sich ausschließlich an Unternehmer (§ 14 BGB). "
                "Mit der Bestellung bestätigen Sie, in Ausübung Ihrer gewerblichen "
                "oder selbständigen beruflichen Tätigkeit zu handeln."
            )
        }
    },
}


def _lesen(obj, feld):
    try:
        return obj.get(feld)
    except AttributeError:
        return getattr(obj, feld, None)


async def kunde_fuer_checkout(conn, user_id: int, email: str,
                              firma: Optional[str], api_key: str) -> Optional[str]:
    """Stripe-Kunden-ID mit Firma als Name, oder None (dann customer_email nutzen)."""
    firma = (firma or "").strip()
    if len(firma) < 2:
        return None
    try:
        zeile = await conn.fetchrow(
            """SELECT stripe_customer_id FROM subscriptions
               WHERE user_id = $1 AND stripe_customer_id IS NOT NULL
               ORDER BY created_at DESC LIMIT 1""",
            int(user_id),
        )
        kunde = None
        if zeile and zeile["stripe_customer_id"]:
            kandidat = stripe.Customer.retrieve(zeile["stripe_customer_id"], api_key=api_key)
            if not _lesen(kandidat, "deleted"):
                kunde = kandidat
        if kunde is None:
            treffer = stripe.Customer.list(email=email, limit=20, api_key=api_key)
            for kandidat in _lesen(treffer, "data") or []:
                meta = _lesen(kandidat, "metadata") or {}
                if str(_lesen(meta, "user_id") or "") == str(user_id):
                    kunde = kandidat
                    break
        if kunde is None:
            kunde = stripe.Customer.create(
                email=email,
                name=firma,
                metadata={"user_id": str(user_id), "firma": firma},
                api_key=api_key,
            )
            logger.info("Stripe-Kunde %s fuer Nutzer %s angelegt", _lesen(kunde, "id"), user_id)
        elif not (_lesen(kunde, "name") or "").strip():
            # Einen vorhandenen Namen ueberschreibt complyo nicht: den hat der
            # Kunde im Checkout selbst angegeben.
            stripe.Customer.modify(_lesen(kunde, "id"), name=firma, api_key=api_key)
        return _lesen(kunde, "id")
    except Exception as exc:
        logger.error("Stripe-Kunde fuer Nutzer %s nicht bereitgestellt (%s), "
                     "Checkout laeuft ueber customer_email", user_id, exc)
        return None


def kunde_argumente(kunde_id: Optional[str], email: str) -> Dict[str, Any]:
    """Checkout-Argumente: vorhandener Kunde mit Firma oder, als Rueckfall, die Mailadresse."""
    if kunde_id:
        return {
            "customer": kunde_id,
            # Pflicht bei vorhandenem Kunden: Stripe Tax braucht die Anschrift
            # aus dem Checkout, die USt-IdNr.-Abfrage den dort genannten Namen.
            "customer_update": {"name": "auto", "address": "auto"},
        }
    return {"customer_email": email}
