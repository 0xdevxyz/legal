"""
Stripe Integration Routes für Freemium-Modell
Handles Checkout Sessions, Webhooks und Subscription Management
"""

import stripe
import stripe.checkout
import stripe.billing_portal
import stripe.apps
import stripe.issuing
import stripe.radar
import stripe.reporting
import stripe.sigma
import stripe.terminal
import stripe.treasury
import stripe.identity
import stripe.tax
import stripe.financial_connections
import stripe.climate
import stripe.test_helpers
import os
from fastapi import APIRouter, HTTPException, Depends, Request, Header
from fastapi.security import HTTPBearer
from pydantic import BaseModel
from typing import Optional, List
import json
import re
import logging
import uuid

from database_service import DatabaseService
from herkunft import kauf_festhalten
from stripe_steuer import STEUER_IM_CHECKOUT
from stripe_kunde import kunde_fuer_checkout, kunde_argumente, B2B_HINWEIS_IM_CHECKOUT

logger = logging.getLogger(__name__)

# Development Mode für Zahlungssimulation
DEV_MODE = os.getenv("DEV_MODE", "false").lower() in ("true", "1", "yes")
BYPASS_PAYMENT = os.getenv("BYPASS_PAYMENT", "false").lower() in ("true", "1", "yes")
ENVIRONMENT = os.getenv("ENVIRONMENT", "production")

# Hard guard: DEV_MODE/BYPASS_PAYMENT must never be active in production
if (DEV_MODE or BYPASS_PAYMENT) and ENVIRONMENT == "production":
    raise RuntimeError(
        "CRITICAL: DEV_MODE or BYPASS_PAYMENT is enabled in production! "
        "Set DEV_MODE=false and BYPASS_PAYMENT=false in your production .env"
    )

# Stripe API Key aus Umgebungsvariablen — no fallback, fail fast if missing
_stripe_key = os.getenv("STRIPE_SECRET_KEY")
_webhook_secret = os.getenv("STRIPE_WEBHOOK_SECRET")
if not _stripe_key:
    raise RuntimeError("STRIPE_SECRET_KEY environment variable is required!")
if not _webhook_secret:
    raise RuntimeError("STRIPE_WEBHOOK_SECRET environment variable is required!")

stripe.api_key = _stripe_key
STRIPE_WEBHOOK_SECRET = _webhook_secret

# Stripe Price IDs (müssen in Stripe Dashboard erstellt werden)
# free:           kostenlos — 1 Domain, 1 Fix
# pro:            49€/Monat, 490€/Jahr — 1 Domain, alle 4 Säulen
# agency:         299€/Monat, 2.990€/Jahr — 25 Domains
# single:         19€/Monat — 1 Säule nach Wahl
# Preisrunde vom 01.12.2026 (Daniel, Variante A): Einstieg 29 (Einzelsaeule),
# Pro 89->59, Agentur 599->299, Early Access entfaellt. Davor:
# Preisrunde vom 07.09.2026 ("Weg B", wertbasiert): Pro 49->89, Agentur
# 299->599, Monitoring 19->39, Einzelsaeule 19->29. Die alten Price-IDs stehen
# auskommentiert in der .env; zahlende Bestandskunden gab es zu dem Zeitpunkt
# keine, deshalb war kein Bestandsschutz noetig.
STRIPE_PRICES = {
    "pro_monthly":     os.getenv("STRIPE_PRICE_PRO_MONTHLY", None),      # 59€/Monat
    "pro_yearly":      os.getenv("STRIPE_PRICE_PRO_YEARLY", None),       # 590€/Jahr
    "agency_monthly":  os.getenv("STRIPE_PRICE_AGENCY_MONTHLY", None),   # 299€/Monat
    "agency_yearly":   os.getenv("STRIPE_PRICE_AGENCY_YEARLY", None),    # 2.990€/Jahr
    "single_monthly":  os.getenv("STRIPE_PRICE_SINGLE_MODULE", None),    # 29€/Monat
    "monitor_monthly": os.getenv("STRIPE_PRICE_MONITOR_MONTHLY", None),  # 39€/Monat
    "monitor_yearly":  os.getenv("STRIPE_PRICE_MONITOR_YEARLY", None),   # 390€/Jahr
    # ── Agency Add-ons (greifen, wenn die 25 Projekte voll sind) ──────────────
    #
    # Jeder Preis hat seine EIGENE Variable, ohne Rueckfall auf einen fremden
    # Preis. Korrigiert am 14.09.2026, vor dem Anlegen der Live-Preise:
    #
    # `agency_extra` ist der Zusatzplatz fuer EINE Website zu 29 EUR/Monat
    # (Agentur-Seite, Knopf "+1 Website"). `agency_sites_extra` im Add-on-
    # Katalog ist ein anderes Produkt: 25 Sites zu 200 EUR/Monat. Bis heute
    # lasen beide dieselben zwei Variablennamen wechselseitig. Wer die
    # 200-EUR-Kennung eingetragen haette, haette damit den 29-EUR-Knopf auf
    # 200 EUR gestellt — dieselbe Klasse Fehler wie "49 EUR gezeigt, 89 EUR
    # gebucht" vom 10.09.
    #
    # Und kein Rueckfall auf STRIPE_PRICE_SINGLE_MODULE mehr: der lieferte
    # zufaellig denselben Betrag, haette aber bei der naechsten Preisrunde
    # still den Einzelsaeulen-Preis fuer einen Agentur-Zusatzplatz gebucht.
    # Fehlt die Kennung, lehnt der Checkout ab: "Dieser Tarif ist derzeit
    # nicht buchbar" statt eines falschen Betrags.
    "agency_extra_monthly": os.getenv("STRIPE_PRICE_AGENCY_EXTRA_SITE"),
    # agency2: weitere 25 Websites, 299 EUR/Monat (Agentur-Seite, "Agency Plan 2")
    "agency2_monthly": os.getenv("STRIPE_PRICE_AGENCY2_MONTHLY"),
    "agency2_yearly":  os.getenv("STRIPE_PRICE_AGENCY2_YEARLY"),
}

# Gutschein fuer den Early-Access-Nachlass: 40 Euro auf zwoelf Monate, auf den
# regulaeren Pro-Preis. Kein eigener Preis mehr (siehe Checkout weiter unten).
#
# Warum ein Gutschein und kein zweiter Preis: ein wiederkehrender Preis laeuft
# unbefristet. Die Kampagne verspricht zwoelf Monate. Ein Gutschein mit
# `duration=repeating, duration_in_months=12` ist die einzige Form, in der
# Stripe eine Befristung von sich aus beendet.
EARLY_ACCESS_GUTSCHEIN = os.getenv("STRIPE_COUPON_EARLY_ACCESS", "").strip() or None


# Websites-Limit je Plan (für user_limits nach Checkout)
PLAN_WEBSITES_MAX = {
    "free":   1,
    "single": 1,
    "pro":    1,
    # Monitoring: 10 beobachtete Websites. Der zweistufige Wachdienst
    # (Leichtcheck taeglich, Vollscan nur bei Grund) macht das wirtschaftlich.
    "monitor": 10,
    "agency": 25,
    "expert": 1,
    "update": 1,
}

# Add-on-Pläne: erhöhen NUR das Website-Limit additiv, plan_type bleibt 'agency'.
# Werden gekauft, wenn das 25-Projekte-Limit eines Agency-Accounts erreicht ist.
ADDON_PLANS = {
    "agency_extra": 1,    # +1 Website (19€/Monat)
    "agency2":      25,   # +25 Websites
}

# Die vier Säulen, die ein Plan freischalten kann.
ALL_MODULES = ['cookie', 'accessibility', 'legal_texts', 'monitoring']

# Nur diese Pläne sind per Selbstbedienung buchbar. Alles andere wird abgelehnt,
# statt still auf pro_monthly zurückzufallen (sonst zahlt der Kunde 49€ für einen
# Plan, den er nie gewählt hat).
SELF_SERVE_PLANS = {'single', 'pro', 'agency', 'agency_extra', 'agency2', 'monitor'}


def _resolve_modules(plan, modules=None):
    """Welche Säulen schaltet dieser Plan frei?"""
    if plan in ('pro', 'agency', 'expert', 'update'):
        return list(ALL_MODULES)
    if plan == 'single':
        return [m for m in (modules or []) if m in ALL_MODULES]
    return []


def is_addon_plan(plan: str) -> bool:
    return plan in ADDON_PLANS


def _parse_modules_metadata(raw):
    """Liest die Säulen-Liste aus Stripe-Metadata (JSON-String) defensiv aus."""
    if not raw:
        return []
    try:
        value = json.loads(raw)
    except (ValueError, TypeError):
        logger.warning(f"Unlesbare modules-Metadata: {raw!r}")
        return []
    return [m for m in value if isinstance(m, str)] if isinstance(value, list) else []


async def _apply_plan_activation(conn, user_id, plan, customer_id, subscription_id, modules=None):
    """
    Aktiviert einen Plan oder ein Add-on idempotent (Single Source of Truth für
    Webhook und verify-checkout-Fallback).

    - Reguläre Pläne: setzen plan_type + websites_max absolut.
    - Add-ons (agency_extra/agency2): erhöhen websites_max additiv, plan_type
      bleibt 'agency'. Der Ledger-Eintrag wird ebenfalls als 'agency' geführt,
      damit /subscription-status weiterhin den Basisplan anzeigt.

    Gibt True zurück, wenn eine NEUE Subscription aktiviert wurde (sonst False —
    z. B. bei Webhook-Retries für dieselbe subscription_id).
    """
    # Aus Stripe-Metadata kommt user_id als String — die Spalten sind integer.
    user_id = int(user_id)

    # Säulen immer setzen (idempotenter UPSERT), auch wenn die Subscription
    # bereits bekannt ist: so wird ein fehlgeschlagener erster Versuch nachgeholt.
    if not is_addon_plan(plan):
        for module_id in _resolve_modules(plan, modules):
            await conn.execute(
                """
                INSERT INTO user_modules
                    (user_id, module_id, status, stripe_subscription_id)
                VALUES ($1, $2, 'active', $3)
                ON CONFLICT (user_id, module_id) DO UPDATE
                    SET status                 = 'active',
                        stripe_subscription_id = $3,
                        cancelled_at           = NULL,
                        updated_at             = NOW()
                """,
                user_id, module_id, subscription_id,
            )

    existing = await conn.fetchrow(
        "SELECT id FROM subscriptions WHERE stripe_subscription_id = $1", subscription_id
    )
    if existing:
        await conn.execute(
            "UPDATE subscriptions SET status='active', updated_at=CURRENT_TIMESTAMP "
            "WHERE stripe_subscription_id = $1",
            subscription_id,
        )
        return False

    if is_addon_plan(plan):
        await conn.execute(
            "UPDATE user_limits SET websites_max = COALESCE(websites_max, 0) + $2 "
            "WHERE user_id = $1",
            user_id, ADDON_PLANS[plan],
        )
        ledger_plan = "agency"
    else:
        websites_max = PLAN_WEBSITES_MAX.get(plan, 1)
        await conn.execute(
            "UPDATE user_limits SET plan_type=$1, fixes_limit=999999, "
            "websites_max=$3, exports_max=999 WHERE user_id=$2",
            plan, user_id, websites_max,
        )
        ledger_plan = plan

    await conn.execute(
        """
        INSERT INTO subscriptions
            (user_id, stripe_customer_id, stripe_subscription_id, plan_type, status)
        VALUES ($1, $2, $3, $4, 'active')
        ON CONFLICT (stripe_subscription_id) DO UPDATE
            SET status='active', updated_at=CURRENT_TIMESTAMP
        """,
        user_id, customer_id, subscription_id, ledger_plan,
    )
    return True

logger.info(f"🔧 Payment System - DEV_MODE: {DEV_MODE}, BYPASS_PAYMENT: {BYPASS_PAYMENT}")

router = APIRouter(prefix="/api/stripe", tags=["stripe"])
db_service = DatabaseService()
security = HTTPBearer()

from dependencies import get_current_user
from vertrag_pflicht import aktuelle_annahme, HINWEIS_FEHLT
import kaufbestaetigung


async def _ensure_db():
    if db_service.pool is None:
        await db_service.initialize()
    return db_service

class CheckoutRequest(BaseModel):
    plan: str = "pro"  # 'pro' 
    billing_period: str = "monthly"  # 'monthly' or 'yearly'
    modules: List[str] = []  # Pflicht bei plan='single' — bestimmt Preis und Freischaltung
    domain: Optional[str] = None  # Domain für Domain-Lock
    success_url: str
    cancel_url: str
    # utm-Parameter, mit denen der Kaeufer auf complyo.de ankam. Optional und
    # ungeprueft vom Client; gefiltert wird in _herkunft_metadaten.
    herkunft: Optional[dict] = None


# Herkunft eines Kaufs (28.09.2026). Die Entscheidungsregel nach Woche 45
# zaehlt Kaeufe je Kanal; bis dahin kam kein Kanal im Kaufweg an. Die Werte
# stammen aus der Adresszeile eines Fremden und landen in Stripe-Metadaten,
# deshalb Positivliste und enges Zeichenmuster. Alles andere faellt still weg:
# eine fehlende Herkunft darf nie einen Kauf verhindern.
_HERKUNFT_SCHLUESSEL = ("utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term")
_HERKUNFT_MUSTER = re.compile(r"^[A-Za-z0-9_.:-]{1,120}$")


def _herkunft_metadaten(herkunft) -> dict:
    if not isinstance(herkunft, dict):
        return {}
    ergebnis = {}
    for schluessel in _HERKUNFT_SCHLUESSEL:
        wert = herkunft.get(schluessel)
        if isinstance(wert, str) and _HERKUNFT_MUSTER.match(wert):
            ergebnis[schluessel] = wert
    return ergebnis

class PortalRequest(BaseModel):
    return_url: str

@router.post("/create-checkout")
async def create_checkout_session(
    request: CheckoutRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Erstellt eine Stripe Checkout Session für das Upgrade
    Im DEV_MODE: Simuliert erfolgreiche Zahlung ohne echten Stripe-Call
    """
    try:
        user_id = current_user.get('user_id') or current_user.get('id')
        if user_id is not None:
            try:
                user_id = int(user_id)
            except (ValueError, TypeError):
                user_id = None

        if not user_id:
            raise HTTPException(status_code=401, detail="Unauthorized")

        await _ensure_db()

        async with db_service.pool.acquire() as conn:
            _user_row = await conn.fetchrow(
                "SELECT email, company FROM users WHERE id = $1", user_id
            )
        if not _user_row:
            raise HTTPException(status_code=401, detail="User not found")
        user_email = _user_row['email']

        # Kein Kauf ohne protokollierte Annahme (Unternehmer, AGB, AVV in der
        # aktuellen Fassung), siehe vertrag_pflicht.py. Ein Lesefehler ist 503
        # und kein Durchwinken: ein Kauf ohne Nachweis ist der Fall, den diese
        # Pruefung verhindern soll.
        try:
            async with db_service.pool.acquire() as conn:
                _annahme = await aktuelle_annahme(conn, user_id)
        except Exception as exc:
            logger.error("Vertragsannahme fuer Nutzer %s nicht lesbar: %s", user_id, exc)
            raise HTTPException(
                status_code=503,
                detail="Der Kauf kann gerade nicht gestartet werden. Bitte versuchen Sie es in einigen Minuten erneut.",
            )
        if not _annahme:
            raise HTTPException(status_code=409, detail=HINWEIS_FEHLT)
        
        # 🚀 DEV MODE: Simuliere Zahlung und aktiviere direkt
        if DEV_MODE or BYPASS_PAYMENT:
            logger.warning(f"⚠️ DEV_MODE: Simuliere Zahlung für User {user_id}")
            
            # Generiere Mock Session ID
            mock_session_id = f"cs_test_dev_{uuid.uuid4().hex[:24]}"
            mock_subscription_id = f"sub_dev_{uuid.uuid4().hex[:24]}"
            mock_customer_id = f"cus_dev_{uuid.uuid4().hex[:24]}"
            
            # Upgrade User direkt in der Datenbank (additiv für Add-ons via Helper)
            await _ensure_db()
            async with db_service.pool.acquire() as conn:
                await _apply_plan_activation(
                    conn, user_id, request.plan, mock_customer_id, mock_subscription_id,
                    modules=request.modules,
                )

                # Unlock Domain falls vorhanden
                if request.domain:
                    logger.info(f"DEV_MODE: Unlocking domain {request.domain} for user {user_id}")
                    await conn.execute(
                        "SELECT unlock_domain($1, $2)",
                        user_id, request.domain
                    )

            logger.info(f"✅ DEV_MODE: User {user_id} upgraded to {request.plan}" +
                       (f" (domain: {request.domain})" if request.domain else ""))
            
            # Redirect direkt zur Success-URL
            success_url = request.success_url.replace("{CHECKOUT_SESSION_ID}", mock_session_id)
            return {
                'checkout_url': success_url,
                'session_id': mock_session_id,
                'dev_mode': True,
                'message': '⚠️ Entwicklungsmodus: Zahlung wurde simuliert'
            }
        
        # ✅ PRODUCTION MODE: Echter Stripe Checkout
        # Wähle passenden Price ID
        if request.plan not in SELF_SERVE_PLANS:
            logger.warning(
                f"Checkout abgelehnt — Plan {request.plan!r} ist nicht buchbar (user {user_id})"
            )
            raise HTTPException(
                status_code=400,
                detail=f"Der Plan '{request.plan}' kann nicht online gebucht werden.",
            )

        if request.billing_period not in ('monthly', 'yearly'):
            raise HTTPException(
                status_code=400,
                detail="Abrechnungszeitraum muss 'monthly' oder 'yearly' sein.",
            )

        checkout_modules = _resolve_modules(request.plan, request.modules)
        if request.plan == 'single' and not checkout_modules:
            raise HTTPException(
                status_code=400,
                detail="Bitte mindestens eine Säule auswählen.",
            )

        price_key = f"{request.plan}_{request.billing_period}"

        # Early Access: die ersten 100 bestaetigten Wartelisten-Plaetze zahlen
        # Pro fuer 49 statt 89, **zwoelf Monate**. Der Anspruch haengt am
        # bestaetigten Platz (platz_nr), nicht an der blossen Anmeldung — sonst
        # koennte sich jeder den Preis durch einen Listeneintrag nehmen.
        # Gilt nur monatlich: fuer den Jahrespreis gibt es kein Early-Access-Angebot.
        #
        # Umgestellt am 23.09.2026 von einem eigenen 49-Euro-Preis auf den
        # regulaeren Preis mit Gutschein. Grund: ein wiederkehrender Preis endet
        # nicht von selbst. Der alte Weg haette den Nachlass dauerhaft gewaehrt,
        # obwohl die Kampagnenseite zwoelf Monate verspricht ("Danach gilt der
        # regulaere Preis, und du kannst monatlich kuendigen"). Bei 100 Plaetzen
        # und 40 Euro Unterschied waeren das ab dem 13. Monat 4.000 Euro im
        # Monat, die nie abgerechnet worden waeren.
        rabatte = []
        if request.plan == "pro" and request.billing_period == "monthly":
            if await _hat_early_access_platz(user_email):
                if EARLY_ACCESS_GUTSCHEIN:
                    rabatte = [{"coupon": EARLY_ACCESS_GUTSCHEIN}]
                    logger.info(
                        "Early-Access-Gutschein %s fuer %s angewandt",
                        EARLY_ACCESS_GUTSCHEIN, user_email,
                    )
                else:
                    # Rueckfall auf den vollen Preis, nicht auf einen Dauerrabatt.
                    # Die Rangfolge steht in tests/test_stripe_namen.py: ein
                    # stillschweigend gewaehrter Dauerrabatt ist schlimmer als der
                    # volle Preis, und der volle Preis schlimmer als nichts.
                    # Dass es nie so weit kommt, sichert
                    # tests/test_konfig_erreicht_code.py.
                    logger.error(
                        "STRIPE_COUPON_EARLY_ACCESS fehlt. %s hat einen "
                        "Early-Access-Platz, wird aber zum vollen Preis gebucht.",
                        user_email,
                    )

        price_id = STRIPE_PRICES.get(price_key)
        
        if not price_id:
            logger.error(f"Keine Stripe-Price-ID für {price_key} konfiguriert")
            raise HTTPException(
                status_code=500,
                detail="Dieser Tarif ist derzeit nicht buchbar. Bitte kontaktiere den Support.",
            )
        
        # Erstelle Checkout Session
        checkout_metadata = {
            'user_id': user_id,
            'plan': request.plan,
            'billing_period': request.billing_period,
            'modules': json.dumps(checkout_modules),
        }
        
        # Herkunft (utm) fuer die Auswertung je Kanal, siehe _herkunft_metadaten
        checkout_metadata.update(_herkunft_metadaten(request.herkunft))

        # Domain hinzufügen falls vorhanden
        if request.domain:
            checkout_metadata['domain'] = request.domain
            logger.info(f"Domain added to checkout metadata: {request.domain}")
        
        logger.info(f"Checkout success_url={request.success_url}")
        # Kunde mit Firma aus dem Konto, damit sie auf der Rechnung steht
        # (stripe_kunde.py). Ohne Firma oder bei Fehler: customer_email.
        async with db_service.pool.acquire() as conn:
            _kunde_id = await kunde_fuer_checkout(
                conn, user_id, user_email, _user_row['company'], _stripe_key)
        checkout_session = stripe.checkout.Session.create(
            **kunde_argumente(_kunde_id, user_email),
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
            line_items=[{
                'price': price_id,
                'quantity': len(checkout_modules) if request.plan == 'single' else 1,
            }],
            mode='subscription',
            success_url=request.success_url,
            cancel_url=request.cancel_url,
            metadata=checkout_metadata,
            subscription_data={
                'metadata': checkout_metadata
            },
            # Stripe laesst `discounts` und `allow_promotion_codes` nicht
            # zusammen zu. Liegt ein Gutschein an, gilt er; sonst darf der Kunde
            # einen Aktionscode eintippen.
            **({'discounts': rabatte} if rabatte else {'allow_promotion_codes': True}),
            billing_address_collection='required',
            # Stripe Tax und USt-IdNr., siehe stripe_steuer.py
            **STEUER_IM_CHECKOUT,
            **B2B_HINWEIS_IM_CHECKOUT,
            locale='de',
            api_key=_stripe_key
        )
        
        logger.info(f"Created checkout session for user {user_id}: {checkout_session.id}")
        
        return {
            'checkout_url': checkout_session.url,
            'session_id': checkout_session.id
        }
        
    except HTTPException:
        raise
    except stripe.error.StripeError as e:
        logger.error(f"Stripe error creating checkout: {e}")
        raise HTTPException(
            status_code=502,
            detail="Der Zahlungsanbieter ist gerade nicht erreichbar. Bitte später erneut versuchen.",
        )
    except Exception as e:
        logger.error(f"Error creating checkout: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="Checkout konnte nicht gestartet werden.",
        )

@router.post("/create-portal-session")
async def create_portal_session(
    request: PortalRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Erstellt eine Stripe Customer Portal Session für Subscription Management
    """
    try:
        user_id = current_user.get('user_id') or current_user.get('id')
        if user_id is not None:
            try:
                user_id = int(user_id)
            except (ValueError, TypeError):
                user_id = None

        if not user_id:
            raise HTTPException(status_code=401, detail="Unauthorized")

        # Hole Stripe Customer ID aus DB
        await _ensure_db()
        async with db_service.pool.acquire() as conn:
            result = await conn.fetchrow(
                """
                SELECT stripe_customer_id 
                FROM subscriptions 
                WHERE user_id = $1 AND status = 'active'
                ORDER BY created_at DESC 
                LIMIT 1
                """,
                user_id
            )
            
            if not result or not result['stripe_customer_id']:
                raise HTTPException(
                    status_code=404, 
                    detail="No active subscription found"
                )
            
            customer_id = result['stripe_customer_id']
        
        # Erstelle Portal Session
        portal_session = stripe.billing_portal.Session.create(
            customer=customer_id,
            return_url=request.return_url,
            api_key=_stripe_key
        )
        
        return {'portal_url': portal_session.url}
        
    except stripe.error.StripeError as e:
        logger.error(f"Stripe error creating portal: {e}")
        raise HTTPException(status_code=500, detail="Stripe error")
    except Exception as e:
        logger.error(f"Error creating portal: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/subscription-status")
async def get_subscription_status(current_user: dict = Depends(get_current_user)):
    user_id = current_user.get('user_id') or current_user.get('id')
    try:
        await _ensure_db()
        async with db_service.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT s.plan_type, s.status, s.stripe_subscription_id, s.created_at,
                       ul.fixes_limit, ul.websites_max
                FROM subscriptions s
                LEFT JOIN user_limits ul ON ul.user_id = s.user_id
                WHERE s.user_id = $1
                ORDER BY s.created_at DESC LIMIT 1
                """,
                user_id
            )
        if not row:
            return {"plan_type": "free", "status": "inactive", "has_subscription": False}
        return {
            "plan_type": row["plan_type"],
            "status": row["status"],
            "has_subscription": True,
            "stripe_subscription_id": row["stripe_subscription_id"],
            "fixes_limit": row["fixes_limit"],
            "websites_max": row["websites_max"],
        }
    except Exception as e:
        logger.error(f"Error getting subscription status: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/verify-checkout")
async def verify_checkout_session(
    session_id: str,
    current_user: dict = Depends(get_current_user)
):
    """
    Wird von der Success-URL aufgerufen um den Plan nach Zahlung zu aktivieren.
    Fallback falls Webhook nicht konfiguriert ist.
    """
    user_id = current_user.get('user_id') or current_user.get('id')
    if user_id is not None:
        try:
            user_id = int(user_id)
        except (ValueError, TypeError):
            raise HTTPException(status_code=400, detail="Ungültige Benutzer-ID")

    # DEV_MODE: Mock-Sessions direkt aus DB prüfen, kein Stripe-Call
    if session_id.startswith("cs_test_dev_"):
        await _ensure_db()
        async with db_service.pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT plan_type FROM subscriptions WHERE user_id = $1 ORDER BY created_at DESC LIMIT 1",
                user_id
            )
        if row:
            logger.info(f"DEV_MODE verify-checkout: user={user_id} plan={row['plan_type']}")
            return {"activated": True, "plan": row["plan_type"], "already_active": True}
        return {"activated": False, "reason": "DEV_MODE: Kein Abo gefunden"}

    try:
        import stripe.checkout
        session = stripe.checkout.Session.retrieve(session_id, api_key=_stripe_key)
    except Exception as e:
        logger.error(f"Stripe session retrieve error: {e}")
        raise HTTPException(status_code=400, detail="Session nicht gefunden")

    if session.get('payment_status') != 'paid':
        return {"activated": False, "reason": "Zahlung noch nicht abgeschlossen"}

    _meta = session.get('metadata', {}) or {}
    plan = _meta.get('plan', 'pro')
    session_modules = _parse_modules_metadata(_meta.get('modules'))
    customer_id = session.get('customer')
    subscription_id = session.get('subscription')

    await _ensure_db()
    async with db_service.pool.acquire() as conn:
        newly_activated = await _apply_plan_activation(
            conn, user_id, plan, customer_id, subscription_id, modules=session_modules
        )
        # Tarif und Herkunft (utm) des Kaufs fuer die Kanalmessung. Best effort
        # und idempotent, unabhaengig davon, ob die Freischaltung neu war.
        await kauf_festhalten(conn, user_id, subscription_id, plan, _meta)
        # Bestellbestaetigung genau einmal je Kauf: nur wenn diese Stelle die
        # Subscription neu angelegt hat (sonst hat es der Webhook getan).
        if newly_activated and not is_addon_plan(plan):
            await kaufbestaetigung.sende(conn, user_id, plan, session)

    if not newly_activated:
        return {"activated": True, "plan": plan, "already_active": True}

    logger.info(f"Plan activated via verify-checkout: user={user_id}, plan={plan}")
    return {"activated": True, "plan": plan}


@router.get("/payment-history")
async def get_payment_history(current_user: dict = Depends(get_current_user)):
    user_id = current_user.get('user_id') or current_user.get('id')
    try:
        await _ensure_db()
        async with db_service.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT stripe_subscription_id, plan_type, status, created_at
                FROM subscriptions
                WHERE user_id = $1
                ORDER BY created_at DESC
                LIMIT 20
                """,
                user_id
            )
        return {"history": [dict(r) for r in rows]}
    except Exception as e:
        logger.error(f"Error getting payment history: {e}")
        raise HTTPException(status_code=500, detail=str(e))


async def _hat_early_access_platz(email: str) -> bool:
    """Haelt diese Adresse einen der Early-Access-Plaetze?

    Zaehlt nur der bestaetigte Platz: `platz_nr` wird beim Klick im
    Bestaetigungslink aus einer Sequenz vergeben, eine blosse Anmeldung reicht
    nicht. Die Grenze kommt aus derselben Umgebungsvariable wie der Zaehler auf
    der Kampagnenseite, damit Anzeige und Kaufweg nicht auseinanderlaufen.

    Fail-closed: Bei einem Fehler gilt der regulaere Preis. Ein zu Unrecht
    voller Preis laesst sich erstatten, ein zu Unrecht gewaehrter Dauerrabatt
    nicht ohne Gespraech zuruecknehmen.
    """
    plaetze = int(os.getenv("EARLY_ACCESS_PLAETZE", "100"))
    try:
        await _ensure_db()
        async with db_service.pool.acquire() as conn:
            platz = await conn.fetchval(
                """
                SELECT platz_nr FROM waitlist_leads
                WHERE lower(email) = lower($1) AND platz_nr IS NOT NULL
                ORDER BY platz_nr ASC LIMIT 1
                """,
                email,
            )
        return platz is not None and int(platz) <= plaetze
    except Exception as e:
        logger.warning(f"Early-Access-Pruefung fehlgeschlagen fuer {email}: {e}")
        return False


@router.get("/plans")
async def get_plans():
    # Diese Liste ist die eine Quelle fuer Preis UND Leistungszeilen der
    # Tarifkarten im Dashboard (/subscription, /register). Bis 11.12.2026 trug
    # /subscription eine eigene Liste: 19 und 49 EUR statt 29 und 59, dazu
    # "SLA Garantie", "Dedicated Account Manager" und "Unbegrenzte KI-Fixes"
    # (das KI-Budget je Konto ist gedeckelt). Wer hier eine Zeile ergaenzt,
    # sagt eine Leistung zu: nur schreiben, was das Produkt heute tut, und als
    # Messung oder Vorlage, nie als Zustand ("konform", "rechtssicher").
    # `listed: False` heisst: buchbar ueber einen alten Link, aber nicht mehr
    # in der Tarifauswahl gezeigt (Preisrunde 01.12.2026: Start, Pro, Agentur).
    return {
        "plans": [
            {"id": "free", "name": "Free", "price_monthly": 0, "price_yearly": 0, "websites_max": 1, "fixes_limit": 1,
             "listed": False},
            {"id": "single", "name": "Start", "price_monthly": 29, "price_yearly": 0, "websites_max": 1,
             "listed": True, "price_unit": "je Säule und Monat",
             "description": "Eine Säule nach Wahl für eine Website",
             "features": [
                 "Eine Säule nach Wahl: Cookie-Banner, Barrierefreiheit, Rechtstexte oder Monitoring",
                 "1 Website",
                 "Weitere Säulen einzeln zubuchbar",
             ],
             "price_id_monthly": STRIPE_PRICES.get("single_monthly")},
            {"id": "monitor", "name": "Monitoring", "price_monthly": 39, "price_yearly": 390, "websites_max": 10, "fixes_limit": 0,
             "listed": False,
             "price_id_monthly": STRIPE_PRICES.get("monitor_monthly"), "price_id_yearly": STRIPE_PRICES.get("monitor_yearly")},
            {"id": "pro", "name": "Pro", "price_monthly": 59, "price_yearly": 590, "websites_max": 1, "fixes_limit": 999999,
             "listed": True, "price_unit": "im Monat",
             "description": "Alle vier Säulen für eine Website",
             "features": [
                 "Alle vier Säulen: Cookie-Banner, Barrierefreiheit, Rechtstexte, Monitoring",
                 "1 Website",
                 "Änderungsvorschläge und Reparaturen zur Laufzeit",
                 "Rechtstext-Vorlagen, KI-gestützt, keine Rechtsberatung",
                 "Prüfbericht als PDF",
             ],
             "price_id_monthly": STRIPE_PRICES.get("pro_monthly"), "price_id_yearly": STRIPE_PRICES.get("pro_yearly")},
            {"id": "agency", "name": "Agentur", "price_monthly": 299, "price_yearly": 2990, "websites_max": 25, "fixes_limit": 999999,
             "listed": True, "price_unit": "im Monat",
             "description": "Für Agenturen mit mehreren Kundenwebsites",
             "features": [
                 "Umfang wie Pro",
                 "Bis zu 25 Websites",
                 "Übersicht über alle Websites in einem Konto",
             ],
             "price_id_monthly": STRIPE_PRICES.get("agency_monthly"), "price_id_yearly": STRIPE_PRICES.get("agency_yearly")},
        ]
    }


@router.post("/webhook")
async def stripe_webhook(
    request: Request,
    stripe_signature: Optional[str] = Header(None)
):
    """
    Stripe Webhook Handler für Subscription Events
    """
    try:
        payload = await request.body()
        
        # Verify Stripe signature
        try:
            event = stripe.Webhook.construct_event(
                payload, stripe_signature, STRIPE_WEBHOOK_SECRET
            )
        except ValueError as e:
            logger.error(f"Invalid webhook payload: {e}")
            raise HTTPException(status_code=400, detail="Invalid payload")
        except stripe.error.SignatureVerificationError as e:
            logger.error(f"Invalid webhook signature: {e}")
            raise HTTPException(status_code=400, detail="Invalid signature")
        
        logger.info(f"Received Stripe webhook: {event['type']}")
        
        # Handle different event types
        if event['type'] == 'checkout.session.completed':
            await handle_checkout_completed(event['data']['object'])
            
        elif event['type'] == 'customer.subscription.created':
            await handle_subscription_created(event['data']['object'])
            
        elif event['type'] == 'customer.subscription.updated':
            await handle_subscription_updated(event['data']['object'])
            
        elif event['type'] == 'customer.subscription.deleted':
            await handle_subscription_deleted(event['data']['object'])
            
        elif event['type'] == 'invoice.payment_succeeded':
            await handle_payment_succeeded(event['data']['object'])
            
        elif event['type'] == 'invoice.payment_failed':
            await handle_payment_failed(event['data']['object'])
        
        return {'status': 'success'}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error processing webhook: {e}")
        raise HTTPException(status_code=500, detail=str(e))

async def handle_checkout_completed(session):
    """Handle successful checkout - upgrade user and unlock domain"""
    try:
        user_id = session['metadata'].get('user_id')
        plan = session['metadata'].get('plan', 'pro')
        modules = _parse_modules_metadata(session['metadata'].get('modules'))
        domain = session['metadata'].get('domain')  # Domain aus Metadata
        customer_id = session['customer']
        subscription_id = session['subscription']
        
        if not user_id:
            logger.error("No user_id in checkout session metadata")
            return
        
        await _ensure_db()

        async with db_service.pool.acquire() as conn:
            neu_aktiviert = await _apply_plan_activation(conn, user_id, plan, customer_id, subscription_id, modules=modules)
            # Bestellbestaetigung genau einmal je Kauf, siehe kaufbestaetigung.py.
            # Best effort, wirft nie: eine gescheiterte Mail darf keine
            # Stripe-Wiederholung ausloesen.
            if neu_aktiviert and not is_addon_plan(plan):
                await kaufbestaetigung.sende(conn, user_id, plan, session)

            # Tarif und Herkunft (utm) des Kaufs fuer die Kanalmessung (Woche 41).
            # Best effort: ein Fehler hier meldet sich nur im Log und loest
            # keine Stripe-Wiederholung aus, die Freischaltung steht schon.
            await kauf_festhalten(conn, user_id, subscription_id, plan, session['metadata'])

            # Unlock Domain falls vorhanden
            if domain:
                logger.info(f"Unlocking domain {domain} for user {user_id}")
                await conn.execute(
                    "SELECT unlock_domain($1, $2)",
                    user_id, domain
                )
                logger.info(f"✅ Domain {domain} unlocked for user {user_id}")

        logger.info(f"✅ User {user_id} upgraded to {plan}" + (f" (domain: {domain})" if domain else ""))
        
    except Exception as e:
        # Weiterreichen, nicht schlucken (15.09.2026). Der Webhook antwortete
        # bisher auch dann mit 200, wenn die Freischaltung scheiterte: Stripe
        # hielt das Ereignis fuer zugestellt und wiederholte nie. Der Kunde
        # haette bezahlt und nichts bekommen, und im Log stuende eine Zeile,
        # die niemand liest.
        #
        # Mit 500 wiederholt Stripe ueber drei Tage mit wachsendem Abstand.
        # Eine voruebergehende Stoerung (Datenbank kurz weg) heilt damit von
        # selbst; eine dauerhafte meldet Stripe dem Kontoinhaber.
        logger.error(f"Error handling checkout completed: {e}")
        raise

async def handle_subscription_created(subscription):
    """
    Abo angelegt. Bewusst ohne Schreibzugriff.

    Dieses Ereignis kommt, BEVOR die Zahlung feststeht (Status `incomplete`,
    etwa waehrend der 3-D-Secure-Freigabe). Bis zum 11.12.2026 versuchte der
    Handler, hier schon eine Zeile `subscriptions` mit `pro`/`active`
    anzulegen, und scheiterte nur an einem Typfehler (user_id als Text).
    Haette er funktioniert, waere zweierlei falsch gewesen: ein Abo galte als
    aktiv, bevor bezahlt ist, und `_apply_plan_activation` haette die Zeile
    beim eigentlichen Kauf als "schon bekannt" gewertet und `user_limits`
    nie auf den gekauften Tarif gestellt.

    Die Freischaltung hat genau einen Weg: `checkout.session.completed`
    (und `verify-checkout` als Rueckfall). Hier wird nur festgehalten.
    """
    metadata = subscription.get('metadata') or {}
    logger.info(
        "Abo %s angelegt (Status %s, Nutzer %s); Freischaltung folgt mit dem Checkout",
        subscription.get('id'), subscription.get('status'), metadata.get('user_id'),
    )

async def handle_subscription_updated(subscription):
    """Handle subscription update"""
    try:
        subscription_id = subscription['id']
        status = subscription['status']
        
        await _ensure_db()
        
        async with db_service.pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE subscriptions
                SET status = $1, updated_at = CURRENT_TIMESTAMP
                WHERE stripe_subscription_id = $2
                """,
                status, subscription_id
            )
            
        logger.info(f"Subscription {subscription_id} updated to {status}")
        
    except Exception as e:
        logger.error(f"Error handling subscription updated: {e}")

async def handle_subscription_deleted(subscription):
    """Handle subscription cancellation"""
    try:
        subscription_id = subscription['id']
        customer_id = subscription['customer']
        
        await _ensure_db()
        
        async with db_service.pool.acquire() as conn:
            # Get user_id
            result = await conn.fetchrow(
                "SELECT user_id FROM subscriptions WHERE stripe_subscription_id = $1",
                subscription_id
            )
            
            if not result:
                logger.warning(f"No subscription found for {subscription_id}")
                return
            
            user_id = result['user_id']
            
            # Downgrade to free plan
            await conn.execute(
                """
                UPDATE user_limits
                SET 
                    plan_type = 'free',
                    fixes_limit = 1,
                    websites_max = 1,
                    exports_max = 5
                WHERE user_id = $1
                """,
                user_id
            )
            
            # Die gebuchten Saeulen mit abschalten (15.09.2026).
            #
            # Vorher endete die Kuendigung hier: `user_limits` stand auf free,
            # die Zeilen in `user_modules` blieben auf 'active'. Der Zugang
            # wird aber aus BEIDEN abgeleitet (`_module_zugang` nimmt die
            # gebuchten Module und legt die des Tarifs dazu), also behielt ein
            # gekuendigtes Konto alle vier Saeulen weiter. Gemessen mit einem
            # signierten Kuendigungs-Ereignis, einen Tag nach dem
            # Live-Schalten.
            #
            # Nur die Module DIESER Subscription: wer daneben eine
            # Einzelsaeule gebucht hat, soll sie behalten.
            abgeschaltet = await conn.execute(
                """
                UPDATE user_modules
                SET status = 'cancelled', cancelled_at = NOW(), updated_at = NOW()
                WHERE user_id = $1 AND stripe_subscription_id = $2
                  AND status = 'active'
                """,
                user_id, subscription_id
            )

            # Update subscription status
            await conn.execute(
                """
                UPDATE subscriptions
                SET status = 'canceled', updated_at = CURRENT_TIMESTAMP
                WHERE stripe_subscription_id = $1
                """,
                subscription_id
            )
            
        logger.info(f"User {user_id} downgraded to free (subscription canceled), "
                    f"Saeulen abgeschaltet: {abgeschaltet}")
        
    except Exception as e:
        logger.error(f"Error handling subscription deleted: {e}")

async def handle_payment_succeeded(invoice):
    """Handle successful payment"""
    try:
        subscription_id = invoice.get('subscription')
        
        if subscription_id:
            await _ensure_db()
            async with db_service.pool.acquire() as conn:
                await conn.execute(
                    """
                    UPDATE subscriptions
                    SET status = 'active', updated_at = CURRENT_TIMESTAMP
                    WHERE stripe_subscription_id = $1
                    """,
                    subscription_id
                )
                
        logger.info(f"Payment succeeded for subscription {subscription_id}")
        
    except Exception as e:
        logger.error(f"Error handling payment succeeded: {e}")

async def handle_payment_failed(invoice):
    """Handle failed payment"""
    try:
        subscription_id = invoice.get('subscription')
        
        if subscription_id:
            await _ensure_db()
            async with db_service.pool.acquire() as conn:
                await conn.execute(
                    """
                    UPDATE subscriptions
                    SET status = 'past_due', updated_at = CURRENT_TIMESTAMP
                    WHERE stripe_subscription_id = $1
                    """,
                    subscription_id
                )
                
        logger.warning(f"Payment failed for subscription {subscription_id}")
        
    except Exception as e:
        logger.error(f"Error handling payment failed: {e}")

