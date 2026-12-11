"""
Add-On Payment Routes - ComploAI Guard & Priority Support
"""

from fastapi import APIRouter, HTTPException, Depends, Request
from fastapi.security import HTTPBearer
from pydantic import BaseModel
from typing import Dict, Any, Optional
import stripe
import os
import logging
import json
import smtplib
from email.mime.text import MIMEText

from database_service import db_service
from dependencies import get_current_user
from adressen import dashboard_url
from stripe_steuer import STEUER_IM_CHECKOUT
from stripe_kunde import B2B_HINWEIS_IM_CHECKOUT

router = APIRouter(prefix="/api/addons", tags=["Add-Ons"])
security = HTTPBearer()
logger = logging.getLogger(__name__)

SALES_EMAIL = os.getenv("SALES_EMAIL", "sales@complyo.de")

def _notify_sales(subject: str, body: str) -> None:
    """Send a plain-text notification email to the sales team. Silent on failure."""
    smtp_host = os.getenv("SMTP_HOST", "")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USERNAME", "")
    smtp_pass = os.getenv("SMTP_PASSWORD", "")
    if not all([smtp_host, smtp_user, smtp_pass]):
        logger.info(f"[DEMO] Sales notification (no SMTP): {subject} | {body}")
        return
    try:
        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = subject
        msg["From"] = smtp_user
        msg["To"] = SALES_EMAIL
        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, [SALES_EMAIL], msg.as_string())
    except Exception as e:
        logger.error(f"Failed to send sales notification: {e}")

async def get_current_user_id(current_user: dict = Depends(get_current_user)):
    """
    Get current user ID. Nutzt die kanonische Auth-Dependency korrekt via Depends
    (vorher wurde get_current_user manuell mit 'credentials' aufgerufen, wodurch der
    request-Parameter falsch belegt war → 'Depends' object has no attribute 'credentials').
    """
    return current_user["id"]

# Stripe Configuration
# Derselbe Schluessel wie im Hauptbezahlweg. Hier stand `STRIPE_API_KEY`,
# gesetzt ist aber `STRIPE_SECRET_KEY` (gemessen 10.09.2026): der
# Add-on-Kaufweg hatte damit gar keinen Schluessel und haette auch mit
# gepflegter Preis-ID nichts verkauft. Der alte Name bleibt als Rueckfall,
# falls ihn jemand in einer anderen Umgebung gesetzt hat.
stripe.api_key = os.getenv("STRIPE_SECRET_KEY") or os.getenv("STRIPE_API_KEY", "")
_addon_webhook_secret = os.getenv("STRIPE_WEBHOOK_SECRET_ADDONS", "")
if not _addon_webhook_secret:
    raise RuntimeError("STRIPE_WEBHOOK_SECRET_ADDONS environment variable is required!")
STRIPE_WEBHOOK_SECRET = _addon_webhook_secret
# Stripe-Ruecksprung ins Dashboard, nicht auf die Startseite (adressen.py).
FRONTEND_URL = dashboard_url()

# ==================== PRICING CONFIGURATION ====================

MONTHLY_ADDONS = {
    "comploai_guard": {
        "name": "ComploAI Guard",
        "tagline": "EU AI Act Compliance Modul",
        "price_monthly": 99,
        "currency": "eur",
        "features": [
            "EU AI Act Compliance Checks",
            "Automatische Risiko-Klassifizierung",
            "10 KI-Systeme (Starter/Professional)",
            "25 KI-Systeme (Business)",
            "Unbegrenzt (Enterprise)",
            "AI-System-Inventory",
            "Automatische Dokumentations-Generierung",
            "AI Act PDF Reports",
            "Deadline-Tracking",
            "Compliance-Scores"
        ],
        "limits_by_plan": {
            "starter": {"ai_systems": 10},
            "professional": {"ai_systems": 10},
            "business": {"ai_systems": 25},
            "enterprise": {"ai_systems": -1}
        },
        "stripe_price_id": os.getenv("STRIPE_PRICE_COMPLOAI_GUARD"),
        "badge": "NEW",
        # Bis 07.10.2026 stand hier eine Werbeaussage mit einem bezifferten
        # Bussgeld, das sich nicht belegen laesst (compliance_engine/rangstufe.py).
        "discount_text": "Pflichten aus der KI-Verordnung im Blick",
        "compatible_plans": ["starter", "professional", "business", "enterprise"]
    },
    "priority_support": {
        "name": "Priority Support",
        "tagline": "Erstklassiger Support rund um die Uhr",
        "price_monthly": 89,
        "currency": "eur",
        "features": [
            "24/7 Support (auch Wochenende)",
            "Response-Zeit < 2 Stunden",
            "Direkter Telefon-Support",
            "Dedizierter Support-Spezialist",
            "Slack/Teams-Integration",
            "Monatliches Compliance-Review (30 Min)",
            "Priorisierte Feature-Requests"
        ],
        "stripe_price_id": os.getenv("STRIPE_PRICE_PRIORITY_SUPPORT"),
        "badge": "PREMIUM",
        "compatible_plans": ["starter", "professional", "business", "enterprise"]
    },
    "agency_sites_extra": {
        "name": "Extra Sites Paket",
        "tagline": "25 weitere Client-Sites für Ihr Agentur-Dashboard",
        # 599 statt 200 seit dem 14.09.2026, 299 seit dem 01.12.2026
        # (Entscheidungen Daniel). Dasselbe Angebot gibt es auf der
        # Agentur-Seite als "Agency Plan 2": zweimal 25 Projekte, vorher zu
        # zwei Preisen. Ein Waechtertest haelt beide Betraege zusammen.
        "price_monthly": 299,
        "currency": "eur",
        "features": [
            "25 zusätzliche verwaltete Sites",
            "Gleiche Features wie Basis-Paket",
            "Sofort aktiv nach Buchung",
        ],
        "limits_by_plan": {
            "agency": {"extra_sites": 25},
        },
        # NUR dieser Name. STRIPE_PRICE_AGENCY_EXTRA_SITE gehoert zu einem
        # ANDEREN Produkt (Zusatzplatz fuer eine Website, 29 EUR/Monat auf der
        # Agentur-Seite). Bis zum 14.09.2026 lasen beide Stellen beide Namen
        # wechselseitig; wer diesen 200-EUR-Preis eingetragen haette, haette
        # den 29-EUR-Knopf auf 200 EUR gestellt.
        "stripe_price_id": os.getenv("STRIPE_PRICE_AGENCY_SITES_EXTRA"),
        "badge": "ADD-ON",
        "compatible_plans": ["agency"],
    }
}

ONETIME_ADDONS = {
    "expert_ai_audit": {
        "name": "Expert AI Act Audit",
        "price": 2999,
        "currency": "eur",
        "description": "Vollständiges AI Act Audit durch zertifizierte Compliance-Experten",
        "includes": [
            "Audit aller KI-Systeme (bis zu 20)",
            "Detaillierte Risiko-Analyse",
            "Rechtsgutachten",
            "Handlungsempfehlungen",
            "3 Stunden Beratungsgespräch",
            "Follow-up nach 3 Monaten"
        ],
        "duration": "2-3 Wochen",
        "stripe_price_id": os.getenv("STRIPE_PRICE_EXPERT_AUDIT")
    },
    "implementation_support": {
        "name": "AI Act Implementation Support",
        "price": 1999,
        "currency": "eur",
        "description": "4 Wochen Begleitung bei der Umsetzung der AI Act Anforderungen",
        "includes": [
            "Wöchentliche 2h Consulting-Calls",
            "Review der Dokumentation",
            "Template-Bereitstellung",
            "Schulung des Teams",
            "Email-Support während Laufzeit"
        ],
        "duration": "4 Wochen",
        "stripe_price_id": os.getenv("STRIPE_PRICE_IMPLEMENTATION")
    },
    "custom_integration": {
        "name": "Custom Integration",
        "price": 3999,
        "currency": "eur",
        "description": "Maßgeschneiderte Integration in Ihre bestehenden Systeme",
        "includes": [
            "API-Integration in Ihre Tools",
            "SSO/SAML Setup",
            "Custom Webhooks",
            "Dedizierter Entwickler (20h)",
            "3 Monate Wartung inklusive"
        ],
        "duration": "4-6 Wochen",
        "stripe_price_id": os.getenv("STRIPE_PRICE_CUSTOM_INTEGRATION")
    }
}

# Add-ons, die zugesagt, aber nicht lieferbar sind. Sie stehen weder im
# oeffentlichen Katalog, noch lassen sie sich kaufen.
#
# Abgleich Versprechen gegen Tatsachen, 11.12.2026: der Katalog fuehrte
# "24/7 Support", "Response-Zeit < 2 Stunden", "Dedizierter Support-Spezialist"
# und ein "AI Act Audit durch zertifizierte Compliance-Experten" mit
# "Rechtsgutachten", zwei davon mit hinterlegtem Stripe-Preis, also kaufbar.
# Hinter keinem steht Personal, der Expertenservice ist seit 29.07.2026
# stillgelegt, und ein Rechtsgutachten duerfte complyo ohne Anwalt gar nicht
# verkaufen (RDG). Die Eintraege bleiben im Woerterbuch, damit der Webhook
# einen Altkauf noch zuordnen kann. Wieder anbieten heisst: Leistung
# nachweislich bereitstellen, Text pruefen, dann hier austragen.
NICHT_LIEFERBAR = frozenset({
    "priority_support",
    "expert_ai_audit",
    "implementation_support",
    "custom_integration",
})


def _lieferbar(katalog: dict) -> dict:
    return {k: v for k, v in katalog.items() if k not in NICHT_LIEFERBAR}


# ==================== REQUEST/RESPONSE MODELS ====================

class AddAddonRequest(BaseModel):
    addon_key: str
    # DEPRECATED und WIRKUNGSLOS: Der Plan wird ausschliesslich serverseitig aus der
    # DB ermittelt (resolve_addon_plan). Frueher bestimmte dieses Body-Feld die Limits
    # — ein Professional-Kunde konnte "enterprise" senden und unbegrenzte Limits zum
    # Professional-Preis bekommen (Rechteausweitung). Das Feld bleibt nur im Model,
    # damit der bestehende Frontend-Aufruf (dashboard-react/src/lib/ai-compliance-api.ts)
    # nicht mit einem Validierungsfehler bricht. Es wird nirgends gelesen.
    user_plan: Optional[str] = None


# ==================== PLAN-AUFLÖSUNG (serverseitig) ====================

# Namensraum-Mapping: Das übrige System speichert in `subscriptions.plan_type`
# Werte wie free/single/pro/premium/agency/expert/update/enterprise/complete
# (vgl. stripe_routes.PLAN_WEBSITES_MAX und deep_cookie_scanner_routes.check_premium_plan).
# Der Add-on-Katalog oben nutzt dagegen starter/professional/business/enterprise
# (+ agency für agency_sites_extra). Diese Tabelle übersetzt explizit.
PLAN_TYPE_TO_ADDON_PLAN = {
    # kein/kleinster bezahlter Umfang → starter
    "free": "starter",
    "single": "starter",
    "update": "starter",
    "starter": "starter",
    # Pro-Ebene
    "pro": "professional",
    "professional": "professional",
    # gehobene Einzelplätze
    "premium": "business",
    "business": "business",
    "expert": "business",
    "complete": "business",
    # Agentur / Enterprise
    "agency": "agency",
    "enterprise": "enterprise",
}

# Unbekannter/fehlender Plan → konservativster (kleinster) Limit-Satz, nie der grösste.
FALLBACK_ADDON_PLAN = "starter"


async def resolve_addon_plan(user_id: int) -> str:
    """
    Ermittelt den Add-on-Katalog-Plan des Users serverseitig aus der DB.

    Quelle: aktive Zeile in `subscriptions` (neueste zuerst) — dieselbe Quelle,
    aus der deep_cookie_scanner_routes.check_premium_plan sein Premium-Gate zieht.
    Kein Vertrauen in Client-Angaben. Bei fehlender/unbekannter Subscription oder
    DB-Fehler gilt der kleinste Limit-Satz.
    """
    plan_type = None
    try:
        async with db_service.get_connection() as conn:
            plan_type = await conn.fetchval(
                """
                SELECT plan_type FROM subscriptions
                WHERE user_id = $1 AND status = 'active'
                ORDER BY created_at DESC LIMIT 1
                """,
                user_id,
            )
    except Exception as e:
        logger.error(f"Plan-Auflösung für user {user_id} fehlgeschlagen: {e}")
        return FALLBACK_ADDON_PLAN

    if not plan_type:
        return FALLBACK_ADDON_PLAN
    return PLAN_TYPE_TO_ADDON_PLAN.get(str(plan_type).strip().lower(), FALLBACK_ADDON_PLAN)

class CheckoutResponse(BaseModel):
    checkout_url: str
    session_id: str

class AddonStatusResponse(BaseModel):
    addon_key: str
    addon_name: str
    status: str
    price_monthly: float
    limits: Dict[str, Any]
    started_at: str
    expires_at: Optional[str]

# ==================== ENDPOINTS ====================

@router.get("/catalog")
async def get_addons_catalog():
    """
    Hole den kompletten Add-on-Katalog
    """
    # `buchbar` sagt ehrlich, ob der Kaufweg existiert.
    #
    # Ohne dieses Feld zeigt der Katalog "ComploAI Guard, 99 EUR/Monat" wie
    # jedes andere Angebot — und der Kaufknopf laeuft in einen 503, weil
    # STRIPE_PRICE_COMPLOAI_GUARD leer ist (Stand 10.09.2026 betrifft das fuenf
    # der acht Add-ons). Ein Angebot, das man nicht kaufen kann, gehoert nicht
    # als kaufbares angezeigt.
    def _mit_buchbarkeit(katalog: dict) -> dict:
        angereichert = {}
        for schluessel, eintrag in katalog.items():
            kopie = dict(eintrag)
            kopie["buchbar"] = bool(eintrag.get("stripe_price_id"))
            angereichert[schluessel] = kopie
        return angereichert

    return {
        "monthly_addons": _mit_buchbarkeit(_lieferbar(MONTHLY_ADDONS)),
        "onetime_addons": _mit_buchbarkeit(_lieferbar(ONETIME_ADDONS))
    }

@router.get("/my-addons")
async def get_my_addons(
    user_id: int = Depends(get_current_user_id)
):
    """
    Hole alle aktiven Add-ons des Users
    """
    addons = await db_service.get_user_addons(user_id)
    
    return {
        "addons": addons,
        "total_monthly_cost": sum(a['price_monthly'] for a in addons if a['status'] == 'active')
    }

@router.post("/subscribe/{addon_key}", response_model=CheckoutResponse)
async def subscribe_to_addon(
    addon_key: str,
    data: AddAddonRequest,
    user_id: int = Depends(get_current_user_id)
):
    """
    Abonniere ein monatliches Add-on
    """
    
    # Check if addon exists
    if addon_key not in MONTHLY_ADDONS or addon_key in NICHT_LIEFERBAR:
        raise HTTPException(
            status_code=404,
            detail=f"Add-on '{addon_key}' nicht gefunden"
        )
    
    addon = MONTHLY_ADDONS[addon_key]
    
    # Check if already subscribed
    has_addon = await db_service.check_user_addon(user_id, addon_key)
    if has_addon:
        raise HTTPException(
            status_code=400,
            detail=f"Sie haben '{addon['name']}' bereits abonniert"
        )
    
    # Get user email for Stripe
    async with db_service.get_connection() as conn:
        user_row = await conn.fetchrow("SELECT email FROM users WHERE id = $1", user_id)
    user_email = user_row["email"] if user_row else ""

    # Limits ausschliesslich aus dem serverseitig ermittelten Plan ableiten.
    # data.user_plan wird bewusst ignoriert (siehe AddAddonRequest).
    user_plan = await resolve_addon_plan(user_id)
    limits = addon.get("limits_by_plan", {}).get(user_plan, {})
    
    if not addon.get('stripe_price_id'):
        raise HTTPException(
            status_code=503,
            detail=f"Add-on '{addon_key}' ist noch nicht buchbar: keine Stripe-Preis-ID konfiguriert.",
        )

    # Create Stripe checkout session
    try:
        checkout_session = stripe.checkout.Session.create(
            # Keine feste Liste der Bezahlarten. Welche moeglich sind,
            # entscheidet das Stripe-Dashboard (Automatic payment methods);
            # Stripe zeigt dem Kunden dann, was fuer sein Land und die
            # Waehrung freigeschaltet ist.
            #
            # Vorher stand hier ['card', 'sepa_debit']. Im Testmodus ist SEPA
            # automatisch aktiv, im Live-Konto war es das nicht: beim ersten
            # Aufruf nach dem Umschalten am 14.09.2026 antwortete JEDER
            # Checkout mit 400 "The payment method type provided: sepa_debit
            # is invalid" und der Kunde sah "Der Zahlungsanbieter ist gerade
            # nicht erreichbar". Eine fest verdrahtete Liste bricht bei jeder
            # Bezahlart, die im Konto (noch) nicht freigeschaltet ist.
            mode='subscription',
            customer_email=user_email,
            line_items=[{
                'price': addon['stripe_price_id'],
                'quantity': 1,
            }],
            metadata={
                'user_id': user_id,
                'addon_key': addon_key,
                'addon_name': addon['name'],
                'limits': json.dumps(limits)
            },
            success_url=f"{FRONTEND_URL}/dashboard/addons?success=true&session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{FRONTEND_URL}/dashboard/addons?canceled=true",
            allow_promotion_codes=True,
            billing_address_collection='required',
            # Stripe Tax und USt-IdNr., siehe stripe_steuer.py
            **STEUER_IM_CHECKOUT,
            **B2B_HINWEIS_IM_CHECKOUT,
            locale='de'
        )
        
        return CheckoutResponse(
            checkout_url=checkout_session.url,
            session_id=checkout_session.id
        )
    
    except stripe.error.StripeError as e:
        logger.error(f"Stripe error creating checkout: {e}")
        raise HTTPException(
            status_code=500,
            detail="Fehler beim Erstellen der Checkout-Session"
        )

@router.post("/purchase/{addon_key}", response_model=CheckoutResponse)
async def purchase_onetime_addon(
    addon_key: str,
    user_id: int = Depends(get_current_user_id)
):
    """
    Kaufe ein einmaliges Add-on
    """
    
    # Check if addon exists
    if addon_key not in ONETIME_ADDONS or addon_key in NICHT_LIEFERBAR:
        raise HTTPException(
            status_code=404,
            detail=f"Add-on '{addon_key}' nicht gefunden"
        )
    
    addon = ONETIME_ADDONS[addon_key]
    
    # Get user email
    async with db_service.get_connection() as conn:
        user_row = await conn.fetchrow("SELECT email FROM users WHERE id = $1", user_id)
    user_email = user_row["email"] if user_row else ""

    if not addon.get('stripe_price_id'):
        raise HTTPException(
            status_code=503,
            detail=f"Add-on '{addon_key}' ist noch nicht buchbar: keine Stripe-Preis-ID konfiguriert.",
        )

    # Create Stripe checkout session for one-time payment
    try:
        checkout_session = stripe.checkout.Session.create(
            # Keine feste Liste der Bezahlarten. Welche moeglich sind,
            # entscheidet das Stripe-Dashboard (Automatic payment methods);
            # Stripe zeigt dem Kunden dann, was fuer sein Land und die
            # Waehrung freigeschaltet ist.
            #
            # Vorher stand hier ['card', 'sepa_debit']. Im Testmodus ist SEPA
            # automatisch aktiv, im Live-Konto war es das nicht: beim ersten
            # Aufruf nach dem Umschalten am 14.09.2026 antwortete JEDER
            # Checkout mit 400 "The payment method type provided: sepa_debit
            # is invalid" und der Kunde sah "Der Zahlungsanbieter ist gerade
            # nicht erreichbar". Eine fest verdrahtete Liste bricht bei jeder
            # Bezahlart, die im Konto (noch) nicht freigeschaltet ist.
            mode='payment',
            customer_email=user_email,
            line_items=[{
                'price': addon['stripe_price_id'],
                'quantity': 1,
            }],
            metadata={
                'user_id': user_id,
                'addon_key': addon_key,
                'addon_name': addon['name'],
                'addon_type': 'onetime'
            },
            success_url=f"{FRONTEND_URL}/dashboard/addons?success=true&session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{FRONTEND_URL}/dashboard/addons?canceled=true",
            allow_promotion_codes=True,
            billing_address_collection='required',
            # Stripe Tax und USt-IdNr., siehe stripe_steuer.py
            **STEUER_IM_CHECKOUT,
            **B2B_HINWEIS_IM_CHECKOUT,
            locale='de'
        )
        
        return CheckoutResponse(
            checkout_url=checkout_session.url,
            session_id=checkout_session.id
        )
    
    except stripe.error.StripeError as e:
        logger.error(f"Stripe error creating checkout: {e}")
        raise HTTPException(
            status_code=500,
            detail="Fehler beim Erstellen der Checkout-Session"
        )

@router.post("/cancel/{addon_key}")
async def cancel_addon(
    addon_key: str,
    user_id: int = Depends(get_current_user_id)
):
    """
    Kündige ein Add-on
    """
    
    # Check if user has this addon
    has_addon = await db_service.check_user_addon(user_id, addon_key)
    if not has_addon:
        raise HTTPException(
            status_code=404,
            detail="Add-on nicht gefunden oder bereits gekündigt"
        )
    
    # Get addon details to cancel Stripe subscription
    addons = await db_service.get_user_addons(user_id)
    addon = next((a for a in addons if a['addon_key'] == addon_key), None)
    
    if not addon:
        raise HTTPException(status_code=404, detail="Add-on nicht gefunden")
    
    # Cancel in Stripe if subscription exists
    if addon.get('stripe_subscription_id'):
        try:
            stripe.Subscription.modify(
                addon['stripe_subscription_id'],
                cancel_at_period_end=True
            )
        except stripe.error.StripeError as e:
            logger.error(f"Error canceling Stripe subscription: {e}")
            # Continue anyway to cancel in our database
    
    # Cancel in database
    success = await db_service.cancel_user_addon(user_id, addon_key)
    
    if not success:
        raise HTTPException(
            status_code=500,
            detail="Fehler beim Kündigen des Add-ons"
        )
    
    return {
        "message": f"Add-on '{addon['addon_name']}' erfolgreich gekündigt",
        "addon_key": addon_key,
        "status": "cancelled"
    }

# ==================== WEBHOOKS ====================

@router.post("/webhook")
async def addon_webhook(request: Request):
    """
    Handle Stripe webhooks for add-ons
    """
    
    payload = await request.body()
    sig_header = request.headers.get('stripe-signature')
    
    if not sig_header:
        raise HTTPException(400, "Missing stripe-signature header")
    
    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, STRIPE_WEBHOOK_SECRET
        )
    except ValueError as e:
        logger.error(f"Invalid payload: {e}")
        raise HTTPException(400, "Invalid payload")
    except stripe.error.SignatureVerificationError as e:
        logger.error(f"Invalid signature: {e}")
        raise HTTPException(400, "Invalid signature")
    
    # Handle events
    event_type = event['type']
    logger.info(f"Received Add-on Stripe webhook: {event_type}")
    
    if event_type == 'checkout.session.completed':
        await handle_addon_checkout_completed(event['data']['object'])
    elif event_type == 'customer.subscription.updated':
        await handle_addon_subscription_updated(event['data']['object'])
    elif event_type == 'customer.subscription.deleted':
        await handle_addon_subscription_cancelled(event['data']['object'])
    elif event_type == 'invoice.payment_failed':
        await handle_addon_payment_failed(event['data']['object'])
    elif event_type == 'invoice.payment_succeeded':
        await handle_addon_payment_succeeded(event['data']['object'])
    else:
        logger.info(f"Unhandled event type: {event_type}")
    
    return {"status": "success"}

async def handle_addon_checkout_completed(session):
    """Handle successful add-on checkout"""
    
    # Stripe stellt `checkout.session.completed` an BEIDE Endpunkte zu, auch
    # fuer den Kauf eines Haupttarifs. Der traegt kein `addon_key`. Bis zum
    # 11.12.2026 stand hier ein blanker Zugriff: beim ersten echten Kauf
    # antwortete dieser Endpunkt mit 500 (KeyError), Stripe wiederholte, und
    # ein Endpunkt, der dauerhaft scheitert, wird von Stripe abgeschaltet.
    # Den Haupttarif schaltet /api/stripe/webhook frei, hier ist nichts zu tun.
    metadata = session.get('metadata') or {}
    addon_key = metadata.get('addon_key')
    user_id = metadata.get('user_id')
    if not addon_key or not user_id:
        logger.info("Checkout %s ist kein Add-on-Kauf, uebersprungen", session.get('id'))
        return
    addon_name = metadata.get('addon_name') or addon_key
    addon_type = metadata.get('addon_type', 'monthly')
    
    logger.info(f"Add-on checkout completed: user={user_id}, addon={addon_key}")
    
    if addon_type == 'monthly':
        # Monthly subscription
        subscription_id = session.get('subscription')
        limits = json.loads(session['metadata'].get('limits', '{}'))
        
        addon_config = MONTHLY_ADDONS.get(addon_key, {})
        price = addon_config.get('price_monthly', 0)
        
        # Create add-on in database
        await db_service.create_user_addon(
            user_id=user_id,
            addon_key=addon_key,
            addon_name=addon_name,
            price_monthly=price,
            limits=limits,
            stripe_subscription_id=subscription_id
        )
        
        logger.info(f"Created monthly add-on subscription: {addon_key} for user {user_id}")

        # Site-Kontingent-Add-ons müssen das Website-Limit auch tatsächlich erhöhen.
        # Bisher legte der Webhook nur eine user_addons-Zeile an — der Kunde zahlte
        # 200€/Monat und bekam keine einzige zusätzliche Site. Gleiches additives
        # Muster wie stripe_routes._apply_plan_activation (agency_extra +1, agency2 +25);
        # plan_type bleibt unverändert.
        extra_sites = limits.get("extra_sites")
        if extra_sites:
            try:
                async with db_service.get_connection() as conn:
                    await conn.execute(
                        "UPDATE user_limits SET websites_max = COALESCE(websites_max, 0) + $2 "
                        "WHERE user_id = $1",
                        int(user_id), int(extra_sites),
                    )
                logger.info(f"websites_max um {extra_sites} erhöht (user={user_id}, addon={addon_key})")
            except Exception as e:
                logger.error(f"Konnte websites_max für user {user_id} nicht erhöhen: {e}")
    
    else:
        # One-time purchase — notify sales team
        addon_config = ONETIME_ADDONS.get(addon_key, {})
        price = addon_config.get("price", 0)
        customer_email = session.get("customer_details", {}).get("email", "unbekannt")
        _notify_sales(
            subject=f"Neue One-Time-Buchung: {addon_name}",
            body=(
                f"Neues One-Time-Addon gebucht:\n\n"
                f"Addon: {addon_name} ({addon_key})\n"
                f"Preis: {price}€\n"
                f"User-ID: {user_id}\n"
                f"Kunden-Email: {customer_email}\n"
                f"Stripe Session: {session.get('id', 'n/a')}\n"
            )
        )
        logger.info(f"One-time add-on purchased: {addon_key} by user {user_id}")

async def handle_addon_subscription_updated(subscription):
    """Handle add-on subscription updates"""
    subscription_id = subscription['id']
    status = subscription.get('status', 'unknown')
    try:
        async with db_service.get_connection() as conn:
            await conn.execute(
                """
                UPDATE user_addons
                SET status = $1
                WHERE stripe_subscription_id = $2
                """,
                status,
                subscription_id
            )
        logger.info(f"Add-on subscription updated: {subscription_id} → {status}")
    except Exception as e:
        logger.error(f"Error updating add-on subscription {subscription_id}: {e}")

async def handle_addon_subscription_cancelled(subscription):
    """Handle add-on subscription cancellation"""
    subscription_id = subscription['id']
    try:
        async with db_service.get_connection() as conn:
            # Erst lesen, was dieses Add-on gegeben hat, dann abmelden.
            #
            # Das Website-Kontingent muss mit zurueck (15.09.2026). Der Kauf
            # erhoeht `websites_max` additiv; die Kuendigung setzte bisher nur
            # `user_addons.status` und liess das Kontingent stehen. Wer also
            # das Extra-Sites-Paket einen Monat lang bucht, behielt die 25
            # Plaetze fuer immer. Spiegelbild des Fehlers, den die Kuendigung
            # im Hauptkaufweg hatte.
            #
            # Nur die aktive Zeile zaehlt: sonst zieht eine wiederholte
            # Zustellung desselben Ereignisses das Kontingent mehrfach ab.
            zeile = await conn.fetchrow(
                """
                UPDATE user_addons
                SET status = 'cancelled', cancelled_at = NOW()
                WHERE stripe_subscription_id = $1 AND status = 'active'
                RETURNING user_id, addon_key, limits
                """,
                subscription_id
            )
            if not zeile:
                logger.info(f"Add-on subscription cancelled (war schon abgemeldet): {subscription_id}")
                return

            grenzen = zeile["limits"]
            if isinstance(grenzen, str):
                try:
                    grenzen = json.loads(grenzen)
                except (ValueError, TypeError):
                    grenzen = {}
            extra_sites = (grenzen or {}).get("extra_sites")
            if extra_sites:
                # GREATEST(...,1): ein Konto behaelt mindestens seinen einen
                # Platz, auch wenn die Buchhaltung einmal aus dem Tritt kommt.
                neu_max = await conn.fetchval(
                    """
                    UPDATE user_limits
                    SET websites_max = GREATEST(COALESCE(websites_max, 0) - $2, 1)
                    WHERE user_id = $1
                    RETURNING websites_max
                    """,
                    int(zeile["user_id"]), int(extra_sites)
                )
                logger.info(
                    f"Add-on {zeile['addon_key']} gekuendigt: {extra_sites} Plaetze "
                    f"zurueckgenommen, user {zeile['user_id']} steht jetzt auf {neu_max}"
                )
        logger.info(f"Add-on subscription cancelled: {subscription_id}")
    except Exception as e:
        logger.error(f"Error cancelling add-on subscription {subscription_id}: {e}")

async def handle_addon_payment_failed(invoice):
    """Handle failed add-on payment"""
    subscription_id = invoice.get('subscription')
    if not subscription_id:
        logger.warning(f"Add-on payment_failed invoice {invoice['id']} has no subscription")
        return
    try:
        async with db_service.get_connection() as conn:
            await conn.execute(
                """
                UPDATE user_addons
                SET status = 'past_due'
                WHERE stripe_subscription_id = $1
                """,
                subscription_id
            )
        logger.warning(f"Add-on payment failed for subscription {subscription_id} — status set to past_due")
    except Exception as e:
        logger.error(f"Error handling payment_failed for subscription {subscription_id}: {e}")

async def handle_addon_payment_succeeded(invoice):
    """Handle successful add-on payment"""
    logger.info(f"Add-on payment succeeded: {invoice['id']}")
    # Subscription stays active

