import hmac
import os
import secrets
import logging
from typing import Set
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)

EXEMPT_PATHS: Set[str] = {
    "/api/auth/login",
    "/api/auth/register",
    "/api/auth/refresh",
    "/api/auth/refresh-cookie",
    "/api/auth/logout",
    "/api/auth/firebase-verify",
    "/api/auth/google",
    "/api/auth/google/callback",
    "/api/auth/apple",
    "/api/auth/apple/callback",
    "/api/auth/complete-onboarding",
    "/api/auth/verify-credentials",
    # Kontowiederherstellung und zweiter Faktor (10.09.2026). Dieselbe Lage wie
    # bei /login: der Aufrufer ist NICHT angemeldet und hat weder Sitzung noch
    # CSRF-Cookie, der Double-Submit-Check kann hier nie aufgehen. Beim ersten
    # Live-Aufruf antwortete /passwort-vergessen dann auch prompt mit
    # "CSRF token missing or invalid" — waehrend alle Tests gruen waren. Genau
    # der Fehler, der oben schon zweimal steht.
    #
    # Ungeschuetzt sind diese Routen deswegen nicht: sie haengen nicht am
    # Sitzungscookie, sondern an einem Geheimnis, das der Aufrufer mitbringt —
    # der Token aus der Mail bzw. das MFA-Zwischentoken. Ein fremder
    # Seitenbetreiber, der den Browser des Opfers hierher schickt, gewinnt
    # nichts: ohne das Geheimnis passiert nichts, und wer es hat, braucht den
    # fremden Browser nicht.
    "/api/auth/passwort-vergessen",
    "/api/auth/passwort-neu",
    "/api/auth/email-bestaetigen",
    "/api/auth/login/2fa",
    # Die beiden Stripe-Webhooks (15.09.2026). Stripe schickt seine Ereignisse
    # ohne Sitzung und ohne Cookie; der Double-Submit-Check kann hier nie
    # aufgehen, und die Schranke wies JEDES Ereignis mit 403 ab. Gemessen mit
    # einem signierten Ereignis am Tag nach dem Live-Schalten: eine Zahlung
    # haette den Tarif nicht freigeschaltet, eine Kuendigung waere nie
    # angekommen. Stripe wiederholt drei Tage lang und gibt dann auf.
    #
    # Ungeschuetzt sind die Routen dadurch nicht, im Gegenteil: sie ziehen ihre
    # Berechtigung aus der Stripe-Signatur (construct_event mit dem
    # Webhook-Geheimnis), die ein fremder Aufrufer nicht faelschen kann. Genau
    # das ist die Bedingung, unter der eine Ausnahme hier richtig ist.
    #
    # Der vorhandene Praefix "/api/webhooks/" (Mehrzahl) trifft diese Pfade
    # nicht: sie heissen /api/stripe/webhook und /api/addons/webhook.
    "/api/stripe/webhook",
    "/api/addons/webhook",
    "/api/analyze",
    "/api/analyze-preview",
    # Entkoppelter Pruefweg (04.09.2026). Er wird von derselben oeffentlichen
    # Landing aufgerufen wie /api/analyze-preview, ohne Sitzung und ohne Token —
    # der Double-Submit-Check kann hier nie aufgehen. Beim ersten Live-Versuch
    # antwortete der Endpunkt deshalb mit "CSRF token missing or invalid",
    # obwohl alle Tests gruen waren: die pruefen die Funktion, nicht die
    # Middleware davor.
    "/api/analyze-auftrag",
    # Tarifauswahl der Ergebnisseite (11.12.2026): oeffentlich, ohne Sitzung,
    # speichert nichts. Gleiche Begruendung wie beim Vorschau-Scan darueber.
    "/api/tarifwahl",
    "/api/v2/analyze",
    # Entkoppelter Vollscan (04.09.2026). Gleiche Begruendung wie beim
    # oeffentlichen Weg: das Dashboard ruft ihn wie /api/v2/analyze, und
    # der Double-Submit-Check kann dort nicht aufgehen. Beim oeffentlichen
    # Pendant ist genau das uebersehen worden — 13 gruene Tests, und der
    # erste Live-Aufruf antwortete "CSRF token missing or invalid".
    "/api/v2/analyze-auftrag",
    "/api/v2/analyze/quick",
    "/api/v2/analyze/complete",
    # Public widget telemetry endpoints — called cross-origin from customer
    # websites by the embedded banner/widget. They carry no session cookie and
    # no Bearer token, so the double-submit CSRF check can never succeed and
    # would silently drop every consent log (DSGVO Art. 7 proof of consent).
    "/api/cookie-compliance/consent",
    # Widerspruchsmeldung des Banners (Stufe 3, 01.12.2026): gleicher Fall wie /consent,
    # cross-origin von der Kundendomain. Traegt nur Hostnamen und schreibt nichts selbst.
    "/api/cookie-compliance/widerspruch",
    "/api/ab-tests/track",
    "/api/widgets/analytics",
    "/health",
    "/metrics",
}

EXEMPT_PREFIXES = (
    "/api/webhooks/",
    "/widget/",
    "/api/widget/",
    "/api/leads/",
    # Wirksamkeitsmeldung des A11y-Widgets. Gleicher Fall wie die
    # Consent-Meldung oben: sie kommt cross-origin von der Kundendomain, ohne
    # Sitzungscookie und ohne Bearer-Token — der Double-Submit-Check kann dort
    # nie aufgehen. Ohne diese Ausnahme wird jede Meldung mit 403 verworfen und
    # die Selbstueberwachung ist wirkungslos, ohne dass es jemandem auffaellt.
    # Die Meldung traegt nur Pfad und Zaehler; es gibt nichts zu missbrauchen.
    "/api/wirkung/",
    "/mcp",
)

CSRF_COOKIE_NAME = "csrf_token"
CSRF_HEADER_NAME = "x-csrf-token"
COOKIE_MAX_AGE = 60 * 60 * 8  # 8 hours

_ENVIRONMENT = os.getenv("ENVIRONMENT", "production")
_COOKIE_DOMAIN = ".complyo.de" if _ENVIRONMENT == "production" else None


class CSRFMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, enabled: bool = True):
        super().__init__(app)
        self.enabled = enabled

    async def dispatch(self, request: Request, call_next):
        if not self.enabled:
            return await call_next(request)

        if request.method in ("GET", "HEAD", "OPTIONS"):
            response = await call_next(request)
            if not request.cookies.get(CSRF_COOKIE_NAME):
                token = secrets.token_hex(32)
                cookie_kwargs = dict(
                    key=CSRF_COOKIE_NAME,
                    value=token,
                    max_age=COOKIE_MAX_AGE,
                    httponly=False,
                    secure=_ENVIRONMENT == "production",
                    samesite="lax",
                    path="/",
                )
                if _COOKIE_DOMAIN:
                    cookie_kwargs["domain"] = _COOKIE_DOMAIN
                response.set_cookie(**cookie_kwargs)
                if "content-length" in response.headers:
                    del response.headers["content-length"]
            return response

        path = request.url.path

        if path in EXEMPT_PATHS or path.startswith(EXEMPT_PREFIXES):
            return await call_next(request)

        # Requests with a Bearer JWT are already CSRF-safe: the token cannot be
        # stolen cross-origin, so the double-submit cookie check is not needed.
        auth_header = request.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            return await call_next(request)

        cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
        header_token = request.headers.get(CSRF_HEADER_NAME)

        if not cookie_token or not header_token:
            logger.warning(
                f"CSRF token missing for {request.method} {path} "
                f"(cookie={'present' if cookie_token else 'missing'}, "
                f"header={'present' if header_token else 'missing'})"
            )
            return JSONResponse(
                status_code=403,
                content={"detail": "CSRF token missing or invalid"},
            )

        if not hmac.compare_digest(cookie_token, header_token):
            logger.warning(f"CSRF token mismatch for {request.method} {path}")
            return JSONResponse(
                status_code=403,
                content={"detail": "CSRF token missing or invalid"},
            )

        return await call_next(request)
