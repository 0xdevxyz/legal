"""
Zusammenbau der FastAPI-Anwendung. Der Prozess, den `complyo-backend` startet.

Hier steht die Verdrahtung, nicht die Fachlichkeit: Umgebung laden, Sentry,
CORS und CSRF, Rate-Limiter, im startup-Ereignis der Datenbank-Pool, die
Dienste (Auth, Scanner, Legal-Monitor, deklarative Pruefungen) und 37 Router.

Wer eine Fachfrage klaeren will, ist hier falsch. Die Pruefungen liegen in
compliance_engine/, die Endpunkte in den *_routes.py-Modulen.

Die rund 30 eigenen Endpunkte dieser Datei sind historisch gewachsen und nach
Abschnittsmarken sortiert (Enhanced Scan, Workflow, Scan-Persistenz, Fix-Jobs,
Reporting, Audit-Log, Payment). Neue Endpunkte gehoeren in einen eigenen
Router, nicht hierher.
"""


from fastapi import FastAPI, HTTPException, Depends, status, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, EmailStr
import asyncio
from typing import Optional, Dict, Any, List
from dataclasses import asdict
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
import hashlib
from passlib.context import CryptContext as _CryptContext
_pwd_context = _CryptContext(schemes=["bcrypt"], deprecated="auto")
from csrf_middleware import CSRFMiddleware
import betriebslog
import datetime
import os
from dotenv import load_dotenv
import time as _time
import asyncpg
import json
from scan_persistenz import werte_fuer_insert
import logging

import sentry_sdk as _sentry_sdk

# ✅ Load environment variables from .env
load_dotenv()

_sentry_dsn = os.getenv("SENTRY_DSN")
if _sentry_dsn:
    _sentry_sdk.init(
        dsn=_sentry_dsn,
        traces_sample_rate=0.1,
        profiles_sample_rate=0.05,
        environment=os.getenv("ENVIRONMENT", "production"),
        release=os.getenv("GIT_COMMIT", "unknown"),
        send_default_pii=False,
    )

from prometheus_client import Counter as _PCounter, Histogram as _PHistogram, Gauge as _PGauge, generate_latest as _prom_generate, CONTENT_TYPE_LATEST as _PROM_CT
_http_requests_total = _PCounter("http_requests_total", "Total HTTP requests", ["method", "endpoint", "status"])
_http_request_duration = _PHistogram("http_request_duration_seconds", "HTTP request duration", ["method", "endpoint"])
_scan_requests_total = _PCounter("complyo_scans_total", "Scan requests", ["status"])
_fix_requests_total = _PCounter("complyo_fixes_total", "Fix generation requests", ["status"])
_openrouter_requests_total = _PCounter("complyo_openrouter_total", "OpenRouter API calls", ["status"])
_redis_health_gauge = _PGauge("complyo_redis_health", "Redis health (1=up, 0=down)")
_postgres_health_gauge = _PGauge("complyo_postgres_health", "Postgres health (1=up, 0=down)")
_5xx_errors_total = _PCounter("complyo_5xx_total", "5xx errors", ["endpoint"])
from compliance_engine.scanner import ComplianceScanner
from compliance_engine.workflow_engine import workflow_engine, UserSkillLevel
from compliance_engine.workflow_integration import init_workflow_integration
from compliance_engine.pdf_generator import pdf_generator
from compliance_engine.deep_scanner import DeepScanner
from compliance_engine.data_validator import DataValidator
from ai_fix_engine.intelligent_analyzer import IntelligentAnalyzer
from ai_fix_engine.smart_fix_generator import SmartFixGenerator
from background_worker import start_background_worker, stop_background_worker
from fastapi.responses import StreamingResponse
import io
import stripe

# Import API Routers
from lead_routes import lead_router
from public_routes import public_router
from admin_routes import admin_router
from gdpr_api import gdpr_router
from i18n_api import i18n_router
from legal_news_routes import router as legal_news_router
from fix_routes import fix_router
from fix_apply_routes import apply_router, init_apply_routes
from website_routes import router as website_router
from dashboard_routes import dashboard_router
import auth_routes  # Auth routes with AuthService
from auth_service import AuthService
import website_routes  # Website management routes
import stripe_routes  # NEW: Freemium Stripe integration
import user_routes  # User profile & domain locks
from database_service import db_service
from dependencies import get_current_user, rate_limit, get_client_ip
from email_service import email_service
from news_service import NewsService
from risk_calculator import RiskCalculator
from ai_fix_engine.unified_fix_engine import UnifiedFixEngine as FixGenerator
from export_service import ExportService
from firebase_auth import init_firebase_admin, verify_firebase_token

# New Services

# AI Compliance Module (ComploAI Guard)
from ai_compliance_routes import router as ai_compliance_router
from addon_payment_routes import router as addon_payment_router
from ai_compliance_worker import start_worker as start_ai_compliance_worker
from widget_routes import router as widget_router
# Stillgelegt 2026-07-29 vor dem Launch: Router ohne Frontend, dessen Tabellen
# nie angelegt wurden. Code bleibt im Repo — zum Reaktivieren Schema nachziehen
# (siehe tests/test_schema_completeness.py) und diese Zeilen wieder aktivieren.

# Cookie Compliance Module
from cookie_compliance_routes import router as cookie_compliance_router

# A/B Testing Module for Cookie Banner
from ab_test_routes import router as ab_test_router

# Pflichten-Report (Phase 7.2 Pflichtenradar)
from pflichten_report_routes import router as pflichten_report_router

# TCF 2.2 Module
try:
    from tcf_routes import router as tcf_router
    TCF_ROUTES_AVAILABLE = True
except ImportError:
    TCF_ROUTES_AVAILABLE = False
    print("⚠️ TCF routes not available")

# Legal Change Monitoring System
from legal_change_routes import router as legal_change_router
from legal_change_monitor import init_legal_monitor

# AI Legal System - NEW
from ai_legal_classifier import init_ai_classifier
from ai_feedback_learning import init_feedback_learning
from ai_legal_routes import router as ai_legal_router

# AUDIT-19: DPA Generator (Legal Document Routes)
from legal_document_routes import legal_document_router, init_routes as init_legal_document_routes

# Legal News Notification System - NEW
from legal_notification_service import init_legal_notification_service
from legal_notification_routes import router as legal_notification_router
from notification_routes import router as user_notification_router  # Leseweg user_legal_notifications
from eulex_service import init_eulex_service
from legal_text_routes import router as legal_text_router
from risk_radar_routes import router as risk_radar_router

# BFSG Accessibility Fix Pipeline - Anfängerfreundliche Fix-Generierung
from accessibility_fix_routes import accessibility_fix_router, init_routes as init_accessibility_routes

# Git Integration - Automatische PRs für Accessibility-Fixes
# Reaktiviert 2026-07-30 (Betreiber-Entscheidung: PR-Kanal ist der
# strategische Auslieferungsweg). Schema: Revision 0010_git_integration.
from git_routes import git_router, init_git_routes

# Alt-Text AI Generation - KI-generierte Alt-Texte für Bilder
from alt_text_routes import router as alt_text_router
from agentur_a11y_routes import router as agentur_a11y_router, init_agentur_a11y_routes
from nachweis_routes import router as nachweis_router, init_nachweis_routes
from nachweis_links_routes import router as nachweis_links_router
from einrichtung_routes import router as einrichtung_router
from vertrag_routes import router as vertrag_router
from wirkung_routes import router as wirkung_router, init_wirkung_routes
# Der Wirkungsscan: misst dieselbe Seite ohne und mit complyo-Widget.
from wirkungsscan_routes import (
    router as wirkungsscan_router, init_wirkungsscan_routes,
)

# Deep Cookie Scanner - Premium Feature
from deep_cookie_scanner_routes import router as deep_cookie_scanner_router
import deep_cookie_scanner_routes as _deep_cookie_scanner_routes

# Knowledge Base - Rechts-Updates & Gesetzes-Vault (reads the Obsidian vault
# populated by the daily knowledge_updater cron; backed by backend/knowledge engine)
from knowledge_routes import router as knowledge_router
from abmahnung_routes import router as abmahnung_router  # Abmahnung gegen die Messung halten

# Models for new endpoints
class AnalyzeRequest(BaseModel):
    url: str
    # Das Dashboard sendet beide Felder seit jeher mit — sie wurden hier nur
    # nie angenommen (Audit 11.08.): scan_token treibt die Live-Fortschritts-
    # anzeige, legal_update_id verknüpft den Scan mit dem auslösenden
    # Rechts-Update (Spalte existiert seit Migration 0015).
    scan_token: Optional[str] = None
    legal_update_id: Optional[int] = None

class ExecuteFixRequest(BaseModel):
    fix_id: str
    fix_data: Dict[str, Any]
    context: Dict[str, Any]

class ValidateFixRequest(BaseModel):
    fix_id: str
    website_url: str
    issue_category: str

class AIFixRequest(BaseModel):
    scan_id: str
    company_info: Optional[Dict[str, str]] = None
    fix_categories: Optional[List[str]] = None

class StartJourneyRequest(BaseModel):
    website_url: str
    skill_level: str = "beginner"

class CompleteStepRequest(BaseModel):
    step_id: str
    validation_data: Optional[Dict[str, Any]] = None

class CreateCheckoutSessionRequest(BaseModel):
    price_id: str
    success_url: str
    cancel_url: str

# Initialize FastAPI app
ENVIRONMENT = os.getenv("ENVIRONMENT", "production")

# Security guard: dangerous flags must not be enabled in production
if ENVIRONMENT == "production":
    if os.getenv("BYPASS_PAYMENT", "false").lower() == "true":
        raise RuntimeError("BYPASS_PAYMENT=true is not allowed in production environment!")
    if os.getenv("UNLIMITED_FIXES", "false").lower() == "true":
        import logging as _log
        _log.getLogger(__name__).warning("UNLIMITED_FIXES=true is set in production — this bypasses fix quotas!")
_docs_url = "/docs" if ENVIRONMENT != "production" else None
_redoc_url = "/redoc" if ENVIRONMENT != "production" else None
# Das Schema beschreibt jede Route samt Parametern und Datenmodellen. Am
# 13.10.2026 war es ohne Anmeldung abrufbar (333 Pfade, 144 Modelle, darunter
# alle Admin-Routen), obwohl /docs schon zu war. Ohne Schema bleiben auch
# /docs und /redoc leer.
_openapi_url = "/openapi.json" if ENVIRONMENT != "production" else None
app = FastAPI(
    title="Complyo API",
    description="KI-gestützte Website-Compliance-Plattform",
    version="2.2.0",
    docs_url=_docs_url,
    redoc_url=_redoc_url,
    openapi_url=_openapi_url,
)

# Static files für CMP-Adapter
from fastapi.staticfiles import StaticFiles
import os
public_dir = os.path.join(os.path.dirname(__file__), "public")
if os.path.exists(public_dir):
    app.mount("/public", StaticFiles(directory=public_dir), name="public")
    print(f"✅ Static files mounted at /public (directory: {public_dir})")

# Rate Limiting
# Der Schluessel des Ratenzaehlers ist die Besucher-IP, nicht die des Proxys.
# `get_remote_address` von slowapi liefert `request.client.host`; hinter nginx
# ist das fuer JEDEN Besucher dieselbe Adresse (gemessen 09.09.2026:
# 172.22.0.1). Damit teilten sich alle Besucher einen Eimer: drei
# Registrierungen pro Stunde galten fuer die ganze Plattform, und fuenf
# Fehlanmeldungen sperrten die Anmeldung fuer alle. Dieselbe Ursache wie beim
# Landing-Scanner am 12.08.2026, nur an anderer Stelle.
limiter = Limiter(key_func=get_client_ip)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS Configuration
ENVIRONMENT = os.getenv("ENVIRONMENT", "production")
_cors_origins = [
    "https://complyo.de",
    "https://www.complyo.de",
    "https://app.complyo.de",
]
if ENVIRONMENT != "production":
    _cors_origins += [
        "http://localhost:3000",
        "http://localhost:3001",
        "http://localhost:3002",
        "http://localhost:3003",
    ]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With", "X-CSRF-Token"],
    expose_headers=["X-Request-ID"]
)

_csrf_enabled = os.getenv("CSRF_PROTECTION", "true").lower() != "false"
app.add_middleware(CSRFMiddleware, enabled=_csrf_enabled)

# Öffentliche Widget-Endpoints: werden vom Cookie-Banner/Accessibility-Widget
# cross-origin von BELIEBIGEN Kundendomains via fetch() aufgerufen. Die globale
# CORSMiddleware erlaubt nur Complyo-eigene Origins, deshalb bekämen Kundenseiten
# kein Access-Control-Allow-Origin → der fetch auf die Server-Config scheitert,
# isActiveFromServer bleibt false und der Banner zeigt sich nie. Für diese
# öffentlichen, nicht-authentifizierten Read-/Telemetrie-Pfade spiegeln wir daher
# die anfragende Origin (nur, wenn die CORSMiddleware nicht ohnehin schon gesetzt hat).
_PUBLIC_WIDGET_PREFIXES = (
    "/api/cookie-compliance/config",
    "/api/cookie-compliance/services",
    "/api/cookie-compliance/consent",
    "/api/cookie-compliance/widerspruch",
    "/api/cookie-compliance/geo-check",
    "/api/cookie-compliance/reconsent-check",
    "/api/ab-tests/track",
    "/api/widgets/",
)

@app.middleware("http")
async def public_widget_cors(request: Request, call_next):
    is_public_widget = request.url.path.startswith(_PUBLIC_WIDGET_PREFIXES)
    origin = request.headers.get("origin")

    # Simple GET/POST-Requests des Widgets lösen keinen Preflight aus; ein
    # OPTIONS-Preflight (falls doch einer kommt) wird hier direkt beantwortet.
    if is_public_widget and request.method == "OPTIONS":
        return Response(status_code=204, headers={
            "Access-Control-Allow-Origin": origin or "*",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Max-Age": "86400",
            "Vary": "Origin",
        })

    response = await call_next(request)

    if is_public_widget and "access-control-allow-origin" not in response.headers:
        response.headers["Access-Control-Allow-Origin"] = origin or "*"
        response.headers["Vary"] = "Origin"

    return response

# MCP Auth-Middleware: echtes JWT auf /mcp-Endpunkten erzwingen
#
# Vorher wurde NUR geprüft, ob der Header mit "Bearer " beginnt — jeder beliebige
# String ("Bearer fake") öffnete den SSE-Stream und lieferte via tools/list die
# vollständigen Schemata der gesamten API inkl. der ungeschützten Endpunkte.
# Jetzt wird derselbe Verifikationspfad wie im übrigen Backend benutzt
# (dependencies.get_current_user: Signatur, Ablauf, aud/iss, JTI-Blacklist,
# User existiert und ist aktiv). Kein eigener jwt.decode hier.
#
# Der Pfad-Präfix "/mcp" trifft ausschliesslich den fastapi-mcp-Mount
# (siehe mcp_server.setup_mcp); es gibt keine weiteren /mcp*-Routen.
@app.middleware("http")
async def mcp_auth_middleware(request: Request, call_next):
    if request.url.path.startswith("/mcp"):
        from fastapi.security import HTTPAuthorizationCredentials
        from dependencies import get_current_user as _mcp_get_current_user, get_settings as _mcp_get_settings

        auth_header = request.headers.get("Authorization") or ""
        credentials = None
        if auth_header.startswith("Bearer "):
            credentials = HTTPAuthorizationCredentials(
                scheme="Bearer", credentials=auth_header[len("Bearer "):].strip()
            )

        try:
            _mcp_user = await _mcp_get_current_user(
                request=request,
                credentials=credentials,
                settings=_mcp_get_settings(),
            )
            # MCP-eigenes Rate-Limit: auch ein legitim authentifizierter Agent
            # soll kostenverursachende Routen (Scan, KI-Fix) nicht ungebremst
            # treiben. 30 Requests/Minute je Nutzer; ohne Redis kein Limit
            # (Auth bleibt der Gate-Keeper, Ausfall drosselt nicht auf 0).
            try:
                if _async_redis is not None:
                    _rl_key = f"mcp_rl:{_mcp_user['id']}"
                    _zaehler = await _async_redis.incr(_rl_key)
                    if _zaehler == 1:
                        await _async_redis.expire(_rl_key, 60)
                    if _zaehler > 30:
                        return JSONResponse(
                            status_code=429,
                            content={"detail": "MCP-Rate-Limit erreicht (30 Anfragen/Minute). Bitte kurz warten."},
                            headers={"Retry-After": "60"},
                        )
            except Exception as _rl_err:
                logger.warning(f"MCP-Rate-Limit nicht pruefbar: {_rl_err}")
        except HTTPException as e:
            return JSONResponse(
                status_code=e.status_code,
                content={"detail": e.detail},
                headers={"WWW-Authenticate": "Bearer"},
            )
        except Exception as e:
            logger.warning(f"MCP-Auth fehlgeschlagen: {e}")
            return JSONResponse(
                status_code=401,
                content={"detail": "MCP requires valid Bearer token authentication"},
                headers={"WWW-Authenticate": "Bearer"},
            )
    return await call_next(request)

# Request-ID Middleware (MON-003)
import uuid as _uuid
@app.middleware("http")
async def add_request_id(request: Request, call_next):
    request_id = str(_uuid.uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-API-Version"] = "1.0"
    return response

@app.middleware("http")
async def prometheus_middleware(request: Request, call_next):
    start = _time.monotonic()
    response = await call_next(request)
    duration = _time.monotonic() - start
    endpoint = request.url.path
    _http_requests_total.labels(method=request.method, endpoint=endpoint, status=str(response.status_code)).inc()
    _http_request_duration.labels(method=request.method, endpoint=endpoint).observe(duration)
    if response.status_code >= 500:
        _5xx_errors_total.labels(endpoint=endpoint).inc()
    return response

# Security
security = HTTPBearer()
JWT_SECRET = os.getenv("JWT_SECRET")
if not JWT_SECRET:
    raise RuntimeError("❌ CRITICAL: JWT_SECRET environment variable is required! Set it in your .env file.")
JWT_ALGORITHM = "HS256"

# Database
DATABASE_URL = os.getenv("DATABASE_URL")
db_pool = None
_async_redis = None
news_service = None
risk_calculator = None
export_service = None
fix_generator = None
auth_service = None

# Logger
logger = logging.getLogger(__name__)


# Erfolgreiche Gesundheitsabrufe gehoeren nicht ins Zugriffslog, siehe
# betriebslog.py. Hier und nicht im Modul selbst angehaengt, damit ein Import
# von betriebslog (etwa im Test) das Logging des Prozesses nicht umstellt.
betriebslog.installieren()


def _parse_delete_count(status: str) -> int:
    """Zeilenzahl aus dem asyncpg-Command-Tag eines DELETE ziehen ("DELETE 42" -> 42).

    Postgres erlaubt in RETURNING keine Aggregatfunktionen: `DELETE ... RETURNING
    COUNT(*)` wirft "aggregate functions are not allowed in RETURNING". Genau das
    hat den täglichen GDPR-Cleanup seit jeher bei der ERSTEN Anweisung abgebrochen
    — es wurde nie etwas gelöscht. conn.execute() liefert stattdessen das
    Command-Tag, aus dem sich die Zahl zuverlässig lesen lässt.
    """
    try:
        return int(str(status).split()[-1])
    except (ValueError, IndexError):
        return 0


# Environment variables
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
ENVIRONMENT = os.getenv("ENVIRONMENT", "production")

# Stripe

# Pydantic Models
class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class User(BaseModel):
    id: int
    email: str
    name: str
    plan: str

# Database functions
async def execute_sql_from_file(connection, filepath):
    """Reads and executes a SQL file."""
    with open(filepath, 'r') as f:
        await connection.execute(f.read())

async def init_db():
    """Initializes the database connection and schema."""
    global db_pool
    db_pool = await asyncpg.create_pool(DATABASE_URL)
    
    # Automatically apply SQL migration files from sql/ directory
    async with db_pool.acquire() as connection:
        sql_dir = os.path.join(os.path.dirname(__file__), 'sql')
        if os.path.isdir(sql_dir):
            for filename in sorted(os.listdir(sql_dir)):
                if filename.endswith('.sql'):
                    print(f"Applying migration: {filename}")
                    await execute_sql_from_file(connection, os.path.join(sql_dir, filename))
        
        backend_dir = os.path.dirname(__file__)
        new_schema_files = [
            'init_legal_updates.sql',
            'init_tracked_websites_rescan.sql',
            'init_score_history.sql',
            'init_compliance_checks.sql'
        ]
        
        for filename in new_schema_files:
            filepath = os.path.join(backend_dir, filename)
            if os.path.exists(filepath):
                try:
                    print(f"⚙️ Initializing schema: {filename}")
                    await execute_sql_from_file(connection, filepath)
                    print(f"✅ {filename} applied")
                except Exception as e:
                    print(f"⚠️ Warning applying {filename}: {e}")

        # Pflicht-Migrationen aus migrations/ idempotent sicherstellen (self-healing
        # bei jedem Deploy). Bewusst KEIN Blind-Apply des gesamten Ordners: nur
        # kuratierte, idempotente Dateien (CREATE ... IF NOT EXISTS / CREATE OR REPLACE).
        # Andere Migrationen (z. B. complete_migration.sql) sind NICHT idempotent.
        migrations_dir = os.path.join(backend_dir, 'migrations')
        ensure_migrations = [
            'create_accessibility_alt_text_fixes.sql',
            'create_alt_text_review_queue.sql',
            'create_accessibility_fix_packages.sql',
            'create_accessibility_document_fixes.sql',
            'create_accessibility_link_fixes.sql',
            'create_deep_cookie_scanner.sql',
            'add_jurisdiction.sql',
        ]
        for filename in ensure_migrations:
            filepath = os.path.join(migrations_dir, filename)
            if os.path.exists(filepath):
                try:
                    print(f"⚙️ Ensuring migration: {filename}")
                    await execute_sql_from_file(connection, filepath)
                    print(f"✅ {filename} ensured")
                except Exception as e:
                    print(f"⚠️ Warning ensuring {filename}: {e}")

async def close_db():
    global db_pool
    if db_pool:
        await db_pool.close()

@app.on_event("startup")
async def startup_event():
    await init_db()

    # Initialize async Redis client for brute-force lockout + general caching
    global _async_redis
    import redis.asyncio as _aioredis
    _redis_url = os.getenv("REDIS_URL")
    if _redis_url:
        _async_redis = await _aioredis.from_url(_redis_url, decode_responses=True)
    else:
        _async_redis = _aioredis.Redis(
            host=os.getenv("REDIS_HOST", "redis"),
            port=int(os.getenv("REDIS_PORT", 6379)),
            password=os.getenv("REDIS_PASSWORD"),
            decode_responses=True,
        )
    try:
        await _async_redis.ping()
        print("✅ Async Redis connected")
    except Exception as e:
        print(f"⚠️  Async Redis unavailable (account lockout disabled): {e}")
        _async_redis = None

    # Initialize database service for lead management
    await db_service.initialize()

    # Initialize email service
    print(f"✅ Email service initialized ({'DEMO MODE' if email_service.demo_mode else 'SMTP MODE'})")
    
    # Initialize workflow integration with the db_pool. Wire up the shared
    # singleton so workflow_engine (which imports it) uses the same db_pool.
    global workflow_integration_instance
    workflow_integration_instance = init_workflow_integration(db_pool)
    
    # Initialize Stripe service
    
    # Initialize News service
    global news_service
    news_service = NewsService(db_pool)
    
    # Initialize Widget routes with db_pool
    import widget_routes
    widget_routes.db_pool = db_pool
    print("✅ Widget routes initialized with database pool")
    
    # Initialize Public routes with db_pool
    import public_routes
    public_routes.db_pool = db_pool
    print("✅ Public routes initialized with database pool")
    
    # ✅ Initialize AI Solution Cache (Intelligent Caching System)
    from ai_solution_cache_service import AISolutionCache
    public_routes.solution_cache = AISolutionCache(db_pool)
    print("✅ AI Solution Cache initialized (70-85% API call reduction)")
    
    # Expert Service: stillgelegt 2026-07-29 (kein Frontend, Tabelle
    # expert_service_requests existiert nicht).
    
    # Start Background Worker for fix-jobs
    try:
        await start_background_worker(db_pool)
        print("✅ Background worker for fix-jobs started")
    except Exception as e:
        print(f"⚠️ Background worker start failed: {e}")

    # Start AI Compliance Worker (ComploAI Guard — scheduled scans & notifications)
    try:
        asyncio.create_task(start_ai_compliance_worker())
        print("✅ AI Compliance Worker started")
    except Exception as e:
        print(f"⚠️ AI Compliance Worker start failed: {e}")

    # Auto-fetch news on startup if older than 6 hours
    try:
        async with db_pool.acquire() as conn:
            latest_news = await conn.fetchval(
                "SELECT MAX(fetched_date) FROM legal_news WHERE is_active = TRUE"
            )
            
            should_fetch = False
            if latest_news is None:

                should_fetch = True
            else:
                import datetime
                age_hours = (datetime.datetime.now() - latest_news).total_seconds() / 3600
                if age_hours >= 6:
                    print(f"ℹ️ News are {age_hours:.1f}h old, fetching updates...")
                    should_fetch = True
                else:
                    print(f"✅ News are fresh ({age_hours:.1f}h old)")
            
            if should_fetch:
                result = await news_service.fetch_all_feeds()
                new_count = result.get('new_items', result.get('new_articles_count', 0))
                if result.get('errors') and not new_count:
                    print(f"⚠️ News fetch had errors: {result['errors']}")
                else:
                    print(f"✅ Fetched {new_count} new articles from {result.get('processed', 0)} feeds")
    
    except Exception as e:
        print(f"⚠️ News fetch failed (keeping old news): {e}")
    
    # Initialize Risk Calculator
    global risk_calculator
    risk_calculator = RiskCalculator(db_pool)

    # Initialize Fix Generator
    global fix_generator
    fix_generator = FixGenerator()

    # Initialize Export Service
    global export_service
    export_service = ExportService(db_pool)

    # Initialize Auth Service
    global auth_service
    auth_service = AuthService(db_pool, redis_client=_async_redis)
    # Set global references in auth_routes
    auth_routes.auth_service = auth_service
    auth_routes.db_pool = db_pool
    
    # Initialize BFSG Accessibility Fix routes (after auth_service is ready)
    init_accessibility_routes(db_pool, auth_service, db_service)
    print("✅ BFSG Accessibility Fix routes initialized")

    # Initialize Legal Document routes (AUDIT-19)
    init_legal_document_routes(db_pool, auth_service)
    print("✅ Legal Document routes (DPA Generator) initialized")
    
    # Git-Integration (Revision 0010): OAuth-State in Redis, Tokens verschluesselt.
    init_git_routes(db_pool, auth_service, _async_redis)

    # Initialize Firebase Admin SDK
    firebase_app = init_firebase_admin()
    if firebase_app:
        auth_routes.firebase_verify_token = verify_firebase_token
    else:
        print("⚠️ Firebase Admin SDK not initialized")
    
    # Set global references in website_routes
    website_routes.db_pool = db_pool
    website_routes.auth_service = auth_service

    # Set global references for dashboard routes
    import dashboard_routes
    dashboard_routes.db_pool = db_pool
    dashboard_routes.auth_service = auth_service

    # Set global references for fix routes
    import fix_routes
    fix_routes.db_pool = db_pool
    fix_routes.auth_service = auth_service
    fix_routes.fix_generator = fix_generator
    fix_routes.export_service = export_service

    # Wire fix_apply_routes
    from audit_service import FixAuditService
    audit_service = FixAuditService(db_pool)
    init_apply_routes(db_pool, auth_service, audit_service)

    # Set global references for legal_news_routes
    import legal_news_routes
    legal_news_routes.db_pool = db_pool
    legal_news_routes.news_service = news_service
    legal_news_routes.db_pool = db_pool

    # Include API routers
    app.include_router(public_router)
    app.include_router(lead_router)
    app.include_router(admin_router)
    app.include_router(gdpr_router)
    app.include_router(i18n_router)
    app.include_router(legal_news_router)
    app.include_router(fix_router)
    app.include_router(apply_router)  # Fix Apply (deployment, rollback, preview)
    app.include_router(website_router)  # Website management router
    app.include_router(dashboard_router)  # Dashboard metrics router
    app.include_router(auth_routes.router)  # Auth router enabled
    # payment_routes (/api/payment/*) ist am 03.09.2026 entfernt worden -
    # dritter Bezahl-Router ohne Aufrufer, mit drittem Webhook-Pfad.
    app.include_router(stripe_routes.router)  # NEW: Freemium Stripe routes
    app.include_router(user_routes.router)  # User profile & domain locks
    app.include_router(legal_text_router)  # Interner Rechtstexte-Generator (ersetzt eRecht24)
    app.include_router(risk_radar_router)  # Risiko-Radar + Frühwarner
    app.include_router(ai_compliance_router)  # AI Compliance (ComploAI Guard)
    app.include_router(addon_payment_router)  # Add-on Payments (ComploAI Guard & Priority Support)
    # Reihenfolge mit Absicht: cookie_compliance_router traegt den statischen
    # Pfad /api/cookie-compliance/scan/capabilities, widget_router den
    # dynamischen /api/cookie-compliance/scan/{site_id}. FastAPI nimmt die
    # erste passende Route — stand der dynamische vorn, wurde "capabilities"
    # als site_id gelesen und der Endpunkt antwortete mit "Kein Scan-Ergebnis
    # gefunden". Andere Ueberschneidungen zwischen beiden Routern gibt es
    # nicht (geprueft am 10.09.2026 gegen das OpenAPI-Schema); /scan/deep ist
    # POST, /scan/{site_id} ist GET.
    app.include_router(cookie_compliance_router)  # Cookie Compliance Management
    app.include_router(widget_router)  # Complyo Widgets (Cookie Consent & Accessibility)
    app.include_router(ab_test_router)  # A/B Testing for Cookie Banner
    
    # TCF 2.2 Routes
    if TCF_ROUTES_AVAILABLE:
        app.include_router(tcf_router)  # TCF 2.2 Transparency & Consent Framework
    
    app.include_router(legal_change_router)  # Legal Change Monitoring (auto-detect law changes)
    app.include_router(pflichten_report_router)  # Pflichten-Report (Phase 7.2 Pflichtenradar)
    app.include_router(ai_legal_router)  # AI Legal System - NEW
    app.include_router(legal_notification_router)  # Legal News Notifications - NEW
    app.include_router(user_notification_router)  # Nutzer-Benachrichtigungen (user_legal_notifications, Leseweg)
    app.include_router(accessibility_fix_router)  # BFSG Accessibility Fix Pipeline - NEW
    app.include_router(git_router)  # Git-Integration: PRs statt Direktschreiben
    app.include_router(alt_text_router)  # Alt-Text AI Generation - NEW
    # Portfolioweite Barrierefreiheit (Agentur-Tarif): eine Liste statt
    # zwanzig Worklists. Ohne diesen Registriereintrag laeuft der ganze
    # Agentur-Weg ins Leere — die Routen existieren dann nur auf der Platte.
    app.include_router(agentur_a11y_router)
    # Oeffentlicher Pruefnachweis — bewusst ohne Anmeldung: ein Nachweis, den
    # nur der Betreiber sieht, ist ein Bericht und kein Nachweis.
    app.include_router(nachweis_router)
    app.include_router(nachweis_links_router)  # Nachweis-Adressen fuer den angemeldeten Kunden
    app.include_router(einrichtung_router)  # Einrichtungsstand je Website, jeder Schritt gemessen
    app.include_router(vertrag_router)  # Vertragsstand und AVV-Zustimmung fuer Bestandskonten
    # Wirksamkeitsueberwachung: das Widget meldet je Seite, was angekommen ist
    # und was ins Leere lief. Oeffentlich, weil es auf Kundendomains laeuft.
    app.include_router(wirkung_router)
    app.include_router(wirkungsscan_router)
    app.include_router(deep_cookie_scanner_router)  # Deep Cookie Scanner - Premium Feature
    app.include_router(legal_document_router)  # AUDIT-19: DPA Generator
    app.include_router(knowledge_router)  # Knowledge Base - Rechts-Updates & Gesetzes-Vault
    # Abmahnung pruefen ist seit 11.09.2026 abgeschaltet: ein konkretes Schreiben
    # auszuwerten und Vorwuerfe als "bestaetigt" zu markieren, liegt zu nah an einer
    # Rechtsdienstleistung (§ 2 RDG). Der Code bleibt; COMPLYO_ABMAHNUNG_PRUEFEN=an
    # schaltet ihn wieder ein, erst nach anwaltlicher Pruefung.
    if os.getenv("COMPLYO_ABMAHNUNG_PRUEFEN", "aus") == "an":
        app.include_router(abmahnung_router)
    
    # Initialize Alt-Text routes
    init_agentur_a11y_routes(db_pool)
    init_nachweis_routes(db_pool)
    await init_wirkung_routes(db_pool)
    await init_wirkungsscan_routes(db_pool)

    import alt_text_routes
    alt_text_routes.db_pool = db_pool
    alt_text_routes.auth_service = auth_service
    logger.info("✅ Alt-Text AI routes initialized")
    
    # Initialize Legal Update Integration
    from compliance_engine.legal_update_integration import init_legal_update_integration
    init_legal_update_integration(db_pool)
    logger.info("⚖️ Legal Update Integration initialized")

    # Initialize declarative (data-driven) compliance check registry
    from compliance_engine.declarative_check_runner import init_declarative_check_registry
    init_declarative_check_registry(db_pool)
    logger.info("🧩 Declarative compliance check registry initialized")
    
    # Initialize Legal Change Monitor
    openrouter_key = os.getenv("OPENROUTER_API_KEY")
    if openrouter_key:
        init_legal_monitor(openrouter_key)
        logger.info("🔍 Legal Change Monitor initialized")
    else:
        logger.warning("⚠️ OPENROUTER_API_KEY not found. Legal Change Monitor disabled.")
    
    # Initialize AI Legal Classifier
    if openrouter_key:
        init_ai_classifier(openrouter_key)
        logger.info("🤖 AI Legal Classifier initialized")
    else:
        logger.warning("⚠️ OPENROUTER_API_KEY not found. AI Legal Classifier disabled.")
    
    # Initialize AI Feedback Learning
    init_feedback_learning(db_service)
    logger.info("📚 AI Feedback Learning initialized")
    
    # Initialize Legal Notification Service - NEW
    init_legal_notification_service(db_pool)
    logger.info("📧 Legal Notification Service initialized")
    
    # Initialize EU-Lex Service - NEW
    init_eulex_service(db_pool)
    logger.info("🇪🇺 EU-Lex Service initialized")
    
    # Set global references for user_routes
    user_routes.db_pool = db_pool
    user_routes.auth_service = auth_service
    
    # Set global references for cookie_compliance_routes
    import cookie_compliance_routes
    cookie_compliance_routes.db_pool = db_pool
    cookie_compliance_routes.auth_service = auth_service
    cookie_compliance_routes.db_service = db_service
    cookie_compliance_routes.redis_client = _async_redis
    
    # Set global references for ab_test_routes
    import ab_test_routes
    ab_test_routes.db_pool = db_pool

    _deep_cookie_scanner_routes.db_pool = db_pool

    # Set global references for ai_legal_routes
    import ai_legal_routes
    ai_legal_routes.db_pool = db_pool
    
    # Start daily AI cache cleanup background task
    async def _daily_ai_cache_cleanup():
        while True:
            try:
                await asyncio.sleep(24 * 60 * 60)
                async with db_pool.acquire() as conn:
                    deleted = _parse_delete_count(await conn.execute(
                        "DELETE FROM ai_solution_cache WHERE generation_date < NOW() - INTERVAL '30 days'"
                    ))
                    logger.info(f"AI cache cleanup: removed {deleted} entries older than 30 days")
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning(f"AI cache cleanup error: {e}")

    asyncio.create_task(_daily_ai_cache_cleanup())
    logger.info("✅ Daily AI cache cleanup task scheduled (30-day retention)")

    # GDPR: daily cleanup of expired sessions and inactive accounts
    async def _daily_gdpr_cleanup():
        # Aufräum-Statements. Reihenfolge egal — jedes wird einzeln ausgeführt,
        # damit ein fehlendes Ziel nicht den ganzen Lauf kippt.
        # Hinweis: ai_call_logs und email_verifications existieren im aktuellen
        # Schema (alembic/baseline_schema.sql) NICHT. Sie bleiben absichtlich
        # gelistet, damit der Lauf sie abdeckt, sobald sie angelegt werden — das
        # Fehlen wird pro Lauf einmal als INFO protokolliert, nicht als Fehler.
        statements = [
            ("user_sessions",
             "DELETE FROM user_sessions WHERE expires_at < NOW()"),
            ("users (inaktiv > 2 Jahre)",
             "DELETE FROM users WHERE is_active = FALSE AND updated_at < NOW() - INTERVAL '2 years'"),
            # Retention cleanup (MED-011). 24 Monate = die eine, vereinheitlichte
            # Frist (Audit 11.08.): vorher behauptete /api/gdpr/privacy-policy
            # 24 Monate, der DB-Default lag bei 3 Jahren und hier stand 1 Jahr.
            ("cookie_consent_logs",
             "DELETE FROM cookie_consent_logs WHERE timestamp < NOW() - INTERVAL '24 months'"),
            # Leads-Retention (Audit 11.08.): der Daily-Cleanup deckte leads nie
            # ab; die Spalten stammen aus Migration 0015. Löschanträge räumt der
            # zweistufige Prozess (gdpr_deletion_requests) — hier nur der
            # Sicherheitsnetz-Abbau abgelaufener bzw. bestätigt-alter Einträge.
            ("leads (Retention abgelaufen)",
             "DELETE FROM leads WHERE data_retention_until < NOW() AND deletion_requested = FALSE"),
            ("leads (Löschantrag > 30 Tage)",
             "DELETE FROM leads WHERE deletion_requested = TRUE AND deletion_requested_at < NOW() - INTERVAL '30 days'"),
            ("ai_call_logs",
             "DELETE FROM ai_call_logs WHERE created_at < NOW() - INTERVAL '90 days'"),
            ("email_verifications",
             "DELETE FROM email_verifications WHERE expires_at < NOW()"),
        ]

        await asyncio.sleep(60)
        while True:
            try:
                async with db_pool.acquire() as conn:
                    for label, sql in statements:
                        # Pro Statement eigenes try: früher scheiterte der GESAMTE
                        # Lauf am ersten Fehler (und schlief dann 24 h weiter).
                        try:
                            n = _parse_delete_count(await conn.execute(sql))
                            logger.info(f"GDPR cleanup: {label} — {n} Zeile(n) gelöscht")
                        except asyncpg.exceptions.UndefinedTableError:
                            logger.info(
                                f"GDPR cleanup: Tabelle für '{label}' existiert nicht — übersprungen"
                            )
                        except asyncio.CancelledError:
                            raise
                        except Exception as e:
                            # Bewusst nur dieses eine Statement verlieren, nicht den Lauf.
                            logger.error(f"GDPR cleanup: '{label}' fehlgeschlagen: {e}")
                await asyncio.sleep(24 * 60 * 60)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning(f"GDPR cleanup error: {e}")
                await asyncio.sleep(24 * 60 * 60)

    asyncio.create_task(_daily_gdpr_cleanup())
    logger.info("✅ Daily GDPR cleanup task scheduled")

    # Betroffenenrechte-Loop (Audit 11.08.): verschickt Löschankündigungen/
    # -bestätigungen und führt bestätigte Kontolöschungen aus. Wurde nie
    # gestartet — der Service existierte nur als Definition.
    try:
        from gdpr_retention_service import gdpr_service
        asyncio.create_task(gdpr_service.start_automated_cleanup())
        logger.info("✅ GDPR retention service loop scheduled")
    except Exception as e:
        logger.error(f"GDPR retention service konnte nicht starten: {e}")

    print("✅ All routers initialized successfully")

    # Scan-Arbeiter fuer entkoppelte Pruefungen.
    #
    # Ohne ihn nimmt /api/analyze-preview weiterhin nur synchron an — das ist
    # kein Fehlerfall, sondern der Rueckfall. Der Endpunkt fragt selbst nach,
    # ob entkoppelt gearbeitet werden kann, und entscheidet danach.
    try:
        from compliance_engine import scan_arbeiter
        await scan_arbeiter.starte()
        logger.info("✅ Scan-Arbeiter bereit")
    except Exception as e:
        logger.error(f"Scan-Arbeiter konnte nicht starten: {e}")

    # Pruefstufe des Banner-Scans (Browser nach dem HTML-Scan, begrenzte Schlange).
    # Ohne sie bleibt der Banner-Scan unveraendert; sie ist kein Fehlerfall, wenn sie fehlt.
    try:
        from compliance_engine import cookie_pruefstufe
        cookie_pruefstufe.db_pool = db_pool
        await cookie_pruefstufe.starte()
    except Exception as e:
        logger.error(f"Pruefstufe konnte nicht starten: {e}")

    # MCP Server – KI-Agenten-Integration (fastapi-mcp)
    from mcp_server import setup_mcp
    setup_mcp(app)
    logger.info("🤖 Complyo MCP Server mounted at /mcp")

@app.on_event("shutdown")
async def shutdown_event():
    # Scan-Arbeiter zuerst: er legt offene Auftraege ehrlich als gescheitert
    # ab. Ohne das stehen sie nach dem Neustart fuer immer auf `wartend` oder
    # `laeuft`, und die Anzeige beim Kunden dreht sich endlos.
    try:
        from compliance_engine import scan_arbeiter
        await scan_arbeiter.beende()
        print("✅ Scan-Arbeiter beendet")
    except Exception as e:
        print(f"⚠️ Scan-Arbeiter-Stopp fehlgeschlagen: {e}")
    try:
        from compliance_engine import cookie_pruefstufe
        await cookie_pruefstufe.beende()
    except Exception as e:
        print(f"⚠️ Pruefstufe-Stopp fehlgeschlagen: {e}")

    # Stop Background Worker
    try:
        await stop_background_worker()
        print("✅ Background worker stopped")
    except Exception as e:
        print(f"⚠️ Background worker stop failed: {e}")
    
    await close_db()
    await db_service.close()

# Utility Functions
def hash_password(password: str) -> str:
    """Hash password with bcrypt (cost factor 12). Replaces insecure SHA-256."""
    return _pwd_context.hash(password)

def verify_password(plain: str, hashed: str) -> bool:
    """Verify bcrypt password hash."""
    return _pwd_context.verify(plain, hashed)

# API Routes
@app.get("/")
async def root():
    # Ohne Anmeldung nur "laeuft": Version, Umgebung und ob KI konfiguriert ist
    # (ai_enabled) gehoeren nicht nach aussen.
    return {"status": "online"}

@app.get("/health")
async def health_check():
    import time
    from metrics import redis_health_gauge, postgres_health_gauge
    checks = {}

    # Database
    db_start = time.monotonic()
    try:
        if db_pool:
            async with db_pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            checks["database"] = {"status": "up", "latency_ms": round((time.monotonic() - db_start) * 1000, 2)}
            postgres_health_gauge.set(1)
        else:
            checks["database"] = {"status": "down", "latency_ms": None}
            postgres_health_gauge.set(0)
    except Exception as e:
        checks["database"] = {"status": "error", "error": str(e)}
        postgres_health_gauge.set(0)

    # Redis
    redis_start = time.monotonic()
    try:
        import redis as _redis
        _redis_url = os.getenv("REDIS_URL")
        if _redis_url:
            _r = _redis.from_url(_redis_url, socket_connect_timeout=1)
        else:
            _r = _redis.Redis(
                host=os.getenv("REDIS_HOST", "shared-redis"),
                port=int(os.getenv("REDIS_PORT", 6379)),
                password=os.getenv("REDIS_PASSWORD"),
                socket_connect_timeout=1
            )
        _r.ping()
        checks["redis"] = {"status": "up", "latency_ms": round((time.monotonic() - redis_start) * 1000, 2)}
        redis_health_gauge.set(1)
    except Exception:
        checks["redis"] = {"status": "down"}
        redis_health_gauge.set(0)

    # OpenRouter API key present
    checks["openrouter"] = {"status": "configured" if os.getenv("OPENROUTER_API_KEY") else "missing"}

    # Stripe
    checks["stripe"] = {"status": "configured" if os.getenv("STRIPE_SECRET_KEY") else "missing"}

    overall = "healthy" if checks["database"]["status"] == "up" else "degraded"
    # Nach aussen nur der Gesamtzustand. Latenzen und die Angabe, welche
    # Dienste konfiguriert sind, sehen die Gauges unter /metrics und
    # /api/admin/system/health. Docker-Healthcheck, Verfuegbarkeitsmessung und
    # Betriebswaechter werten nur den Statuscode aus.
    return {
        "status": overall,
        "timestamp": datetime.datetime.now().isoformat()
    }


@app.get("/metrics", include_in_schema=False)
async def metrics_endpoint(request: Request):
    _metrics_token = os.getenv("METRICS_TOKEN")
    if _metrics_token:
        auth = request.headers.get("Authorization", "")
        if auth != f"Bearer {_metrics_token}":
            raise HTTPException(status_code=401, detail="Unauthorized")
    from fastapi.responses import Response as _Resp
    return _Resp(content=_prom_generate(), media_type=_PROM_CT)


# ==================== Enhanced-Scan-Endpunkte ====================

@app.post("/api/v2/analyze/complete", dependencies=[Depends(rate_limit("analyze_complete", 3, 60))])
@limiter.limit("30/minute")
async def complete_analysis(analyze_request: AnalyzeRequest, request: Request, current_user: dict = Depends(get_current_user)):
    """
    Enhanced comprehensive website analysis with deep scanning and context extraction
    """
    try:
        url = analyze_request.url
        
        # PHASE 1: Deep Scan
        async with DeepScanner() as deep_scanner:
            scan_result = await deep_scanner.comprehensive_scan(url)
        
        # PHASE 2: Validate Completeness
        data_validator = DataValidator()
        validation = data_validator.validate_scan_completeness(scan_result)
        
        # PHASE 3: User Feedback
        feedback_message = data_validator.generate_user_feedback(validation)
        
        # PHASE 4: AI Analysis
        intelligent_analyzer = IntelligentAnalyzer()
        try:
            smart_fixes = await intelligent_analyzer.analyze_and_generate_fixes(scan_result)
        except Exception as e:
            print(f"Warning: AI analysis failed: {e}")
            smart_fixes = []
        
        # PHASE 5: Convert issues to dicts
        issues_list = []
        for issue in scan_result.get("issues", []):
            if hasattr(issue, '__dict__'):
                issues_list.append(asdict(issue))
            elif isinstance(issue, dict):
                issues_list.append(issue)
        
        scan_id = f"scan-{hashlib.md5(f'{url}{datetime.datetime.now()}'.encode()).hexdigest()[:12]}"
        
        return {
            "success": True,
            "scan_id": scan_id,
            "url": url,
            "compliance_score": scan_result.get("compliance_score", 0),
            "website_data": scan_result.get("website_data", {}),
            "seo_data": scan_result.get("seo_data", {}),
            "tech_stack": scan_result.get("tech_stack", {}),
            "structure": scan_result.get("structure", {}),
            "issues": issues_list,
            "smart_fixes": smart_fixes,
            "validation": {
                "complete": validation.get("complete", False),
                "missing_count": validation.get("missing_count", 0),
                "feedback": feedback_message
            },
            "scan_timestamp": datetime.datetime.now().isoformat()
        }
    
    except Exception as e:
        print(f"Error in complete_analysis: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Fehler bei der erweiterten Analyse"
        )


@app.post("/api/v2/fixes/execute")
@limiter.limit("10/minute")
async def execute_fix(execute_request: ExecuteFixRequest, request: Request, current_user: dict = Depends(get_current_user)):
    """
    Generate complete fix content (code/text/widget/guide)
    """
    try:
        smart_fix_generator = SmartFixGenerator()

        fix_result = await smart_fix_generator.generate(
            execute_request.fix_id, 
            execute_request.fix_data, 
            execute_request.context
        )
        
        return {
            "success": True,
            "fix": fix_result
        }
    
    except Exception as e:
        print(f"Error in execute_fix: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Fehler bei der Fix-Generierung"
        )


@app.post("/api/v2/fixes/validate")
@limiter.limit("20/minute")
async def validate_fix_live(validate_request: ValidateFixRequest, request: Request, current_user: dict = Depends(get_current_user)):
    """
    Validate if a fix has been implemented correctly via targeted re-scan
    """
    try:
        # TODO: Import LiveValidator when created
        # For now, basic validation
        
        # Re-scan website
        async with ComplianceScanner() as scanner:
            scan_result = await scanner.scan_website(validate_request.website_url)
        
        # Check if the specific issue is resolved
        # (simplified - would need more sophisticated matching)
        issues = scan_result.get("issues", [])
        
        resolved = True
        for issue in issues:
            if isinstance(issue, dict):
                if issue.get("category", "").lower() == validate_request.issue_category.lower():
                    resolved = False
                    break
        
        if resolved:
            return {
                "success": True,
                "status": "resolved",
                "message": "Problem behoben! ✅",
                "new_compliance_score": scan_result.get("compliance_score", 0)
            }
        else:
            return {
                "success": True,
                "status": "pending",
                "message": "Bitte überprüfen Sie die Implementierung",
                "suggestions": ["Stellen Sie sicher, dass der Code korrekt eingefügt wurde", "Leeren Sie ggf. den Browser-Cache"]
            }
    
    except Exception as e:
        print(f"Error in validate_fix_live: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Fehler bei der Validierung"
        )


# OLD LOGIN ROUTE - DISABLED (now using auth_routes.py)
# @app.post("/api/auth/login")
# async def login(login_data: LoginRequest):
#     try:
#         async with db_pool.acquire() as connection:
#             # Get user from database
#             user = await connection.fetchrow(
#                 "SELECT id, email, password_hash, name, plan FROM users WHERE email = $1 AND is_active = true",
#                 login_data.email
#             )
#             
#             if not user:
#                 raise HTTPException(
#                     status_code=status.HTTP_401_UNAUTHORIZED,
#                     detail="Invalid credentials"
#                 )
#             
#             # Verify password
#             if user['password_hash'] != hash_password(login_data.password):
#                 raise HTTPException(
#                     status_code=status.HTTP_401_UNAUTHORIZED,
#                     detail="Invalid credentials"
#                 )
#             
#             # Create JWT token
#             token = create_jwt_token(dict(user))
#             
#             user_response = {
#                 "id": user["id"],
#                 "email": user["email"],
#                 "name": user["name"],
#                 "plan": user["plan"]
#             }
#             
#             return {
#                 "success": True,
#                 "token": token,
#                 "user": user_response,
#                 "message": "Login successful"
#             }
#             
#     except HTTPException:
#         raise
#     except Exception as e:
#         print(f"Login error: {e}")
#         raise HTTPException(
#             status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             detail="Login failed"
#         )

# Hier standen /api/dashboard/overview und /api/projects. Beide lasen die
# Tabelle `projects`, die in dieser Datenbank nie angelegt wurde, und warfen
# deshalb bei jedem Aufruf 500. Aufgerufen hat sie niemand: der einzige
# Frontend-Aufruf (getDashboardOverview) ist in useCompliance.ts seit
# laengerem auskommentiert, /api/projects hatte gar keinen. Der Rumpf war
# Demo-Geruest mit fest verdrahteten Zahlen ("estimated_risk_saved":
# "12.500 EUR", eine erfundene Aktivitaet auf example.com von 2025).
# Gelebter Weg ist /api/v2/dashboard/metrics und /api/v2/dashboard/stats.
# Entfernt am 01.09.2026.

@app.post("/api/v2/analyze/quick", dependencies=[Depends(rate_limit("analyze_quick", 3, 60))])
async def quick_analyze_website(request: AnalyzeRequest, current_user: dict = Depends(get_current_user)):
    """
    Quick compliance scan (10-20 seconds) for instant feedback
    Returns critical issues only, runs in parallel
    """
    try:
        from compliance_engine.quick_scanner import QuickScanner
        
        async with QuickScanner() as scanner:
            scan_result = await scanner.quick_scan(request.url)
        
        if scan_result.get("error"):
            raise HTTPException(status_code=400, detail=scan_result["error_message"])
        
        # Save quick scan to database
        async with db_pool.acquire() as connection:
            scan_id = f"quick_{current_user['id']}_{int(datetime.datetime.now().timestamp())}_{_uuid.uuid4().hex[:8]}"
            # RETURNING statt "neuester Scan des Nutzers", siehe analyze_website_v2.
            new_scan = await connection.fetchrow(
                """
                INSERT INTO scan_history (
                    scan_id, user_id, url, scan_duration_ms, compliance_score, total_risk_euro,
                    critical_issues, warning_issues, total_issues, scan_data,
                    overall_score, accessibility_score, privacy_score,
                    legal_score, cookie_score, jurisdiction
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10,
                          $11, $12, $13, $14, $15, $16)
                RETURNING id
                """,
                scan_id,
                int(current_user["id"]),
                scan_result["url"],
                int(scan_result.get("scan_duration_ms") or 0),
                scan_result["compliance_score"],
                scan_result["total_risk_euro"],
                scan_result["critical_issues"],
                scan_result["warning_issues"],
                scan_result["total_issues"],
                json.dumps(scan_result, default=str),  # Store full scan result as JSONB
                # Saeulenwerte und Rechtsraum, siehe scan_persistenz.py.
                *werte_fuer_insert(scan_result)
            )
        
        return {
            "success": True,
            "scan_type": "quick",
            "data": {**scan_result, "scan_id": str(new_scan['id'])}
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Quick analysis error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Quick-Scan fehlgeschlagen"
        )

async def fuehre_v2_scan_aus(
    url: str,
    seitenbudget: int,
    current_user: dict,
    scan_token_eingang: Optional[str] = None,
    legal_update_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Fuehrt den angemeldeten Vollscan aus und gibt die Antwort als dict zurueck.

    Herausgezogen am 04.09.2026 aus analyze_website_v2, aus demselben Grund wie
    zuvor beim Vorschau-Scan: der Hintergrundarbeiter und der synchrone
    Endpunkt muessen exakt denselben Scan fahren. Zwei Kopien derselben Logik
    laufen frueher oder spaeter auseinander, und dann liefert dieselbe Website
    je nach Weg ein anderes Ergebnis.

    `seitenbudget` kommt als Parameter herein und nicht aus dem Tarif des
    angemeldeten Nutzers: der Arbeiter hat keinen Anfragekontext mehr. Es wird
    bei der Annahme berechnet und im Auftrag hinterlegt — damit gilt das
    Budget, das zum Zeitpunkt der Beauftragung galt, auch wenn der Tarif sich
    waehrend der Wartezeit aendert.

    Wirft nicht. Fehler kommen als dict mit success=False zurueck, damit der
    Arbeiter sie ablegen kann, ohne HTTP zu kennen.
    """
    try:
        # Vollwertiger Scanpfad (Audit 11.08.): vorher Single-Page ohne jede
        # Fix-Erzeugung — Multipage, KI-Review und Post-Prozessor hingen alle
        # am /api/analyze-Endpunkt, den kein Frontend aufruft.
        from public_routes import _seitenbudget
        from compliance_engine import scan_progress as _fortschritt
        scan_token = scan_token_eingang
        if scan_token and _fortschritt.token_gueltig(scan_token):
            _fortschritt.starte(scan_token)
        else:
            scan_token = None
        # Zwei Fristen, absichtlich gestaffelt (01.09.2026): Der Scanner bricht
        # bei 265 s selbst ab und liefert, was er bis dahin hat — Startseite plus
        # die fertigen Unterseiten. Das wait_for darunter ist nur noch die
        # Notbremse fuer den Fall, dass der Scanner selbst haengt. Vorher war es
        # die EINZIGE Frist: zua-zwickau.de brauchte 389 s, und der Kunde bekam
        # statt eines Teilergebnisses einen 504 ohne jeden Befund.
        SCANNER_FRIST = 265.0
        # Unternehmensprofil (Beschaeftigte, Umsatz, B2C, Online-Vertrag) fuer
        # die BFSG-Einordnung der Barrierefreiheitsbefunde. Fehlt es, bleibt
        # die Einordnung offen; der Scan laeuft unveraendert.
        from compliance_engine import unternehmensprofil as _profil
        unternehmensprofil = await _profil.lade(
            db_pool, current_user.get("id") or current_user.get("user_id")
        )
        async with ComplianceScanner() as scanner:
            scan_result = await asyncio.wait_for(
                scanner.scan_website_multipage(
                    url,
                    max_seiten=seitenbudget,
                    progress_token=scan_token,
                    zeitbudget=SCANNER_FRIST,
                    unternehmensprofil=unternehmensprofil,
                ),
                timeout=SCANNER_FRIST + 35.0
            )

        if scan_result.get("error"):
            _fortschritt.abschliessen(scan_token)
            raise HTTPException(status_code=400, detail=scan_result.get("error_message", "Scan failed"))

        # KI-Review (fail-open): verfeinert Befunde und erzeugt individuelle
        # Lösungen. Scanner-Issues sind Dicts, die Review-Engine liest per
        # .get() — kompatibel. Ein KI-Fehler darf den Scan nie brechen.
        _issues = scan_result.get("issues") or []
        if _issues:
            try:
                from public_routes import OPENROUTER_API_KEY as _openrouter_key
                if _openrouter_key:
                    from ai_review_engine import run_ai_review_pass
                    scan_result["issues"] = await run_ai_review_pass(
                        issues=_issues,
                        scan_result={
                            "url": scan_result.get("url", url),
                            "tech_stack": scan_result.get("tech_stack", {}),
                            "tracking_services": scan_result.get("tracking_services", []),
                            "detected_cookies": scan_result.get("detected_cookies", []),
                        },
                        max_reviews=20,
                        max_solutions=15,
                    )
            except Exception as _rev_err:
                logger.warning(f"KI-Review übersprungen (nicht kritisch): {_rev_err}")

        async with db_pool.acquire() as connection:
            user_id_raw = current_user.get("id") or current_user.get("user_id") or ""
            try:
                user_id_value = int(user_id_raw)
            except (ValueError, TypeError):
                logger.error(f"analyze_website_v2: cannot convert user_id '{user_id_raw}' to int")
                raise HTTPException(status_code=400, detail="Ungültige Benutzer-ID im Token")

            # Eindeutig auch bei zwei Scans desselben Kontos in derselben Sekunde:
            # scan_id ist in scan_history nicht UNIQUE, ein gemeinsamer Wert liesse
            # Berichte und KI-Fixes auf den falschen Scan zeigen.
            scan_id = f"scan_{user_id_value}_{int(datetime.datetime.now().timestamp())}_{_uuid.uuid4().hex[:8]}"
            # RETURNING statt nachtraeglichem "neuester Scan des Nutzers": laufen
            # zwei Scans gleichzeitig (Seite waehrend der Analyse gewechselt, der
            # alte Scan laeuft serverseitig weiter), bekam der fertige Scan sonst
            # die Kennung des anderen zurueck.
            new_scan = await connection.fetchrow(
                """
                INSERT INTO scan_history (
                    scan_id, user_id, url, scan_duration_ms, compliance_score, total_risk_euro,
                    critical_issues, warning_issues, total_issues, scan_data, legal_update_id,
                    overall_score, accessibility_score, privacy_score,
                    legal_score, cookie_score, jurisdiction
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11,
                          $12, $13, $14, $15, $16, $17)
                RETURNING id, scan_id
                """,
                scan_id,
                user_id_value,
                scan_result["url"],
                int(scan_result.get("scan_duration_ms") or 0),
                scan_result["compliance_score"],
                scan_result["total_risk_euro"],
                scan_result["critical_issues"],
                scan_result["warning_issues"],
                scan_result["total_issues"],
                json.dumps(scan_result, default=str),
                legal_update_id,
                # Saeulenwerte und Rechtsraum, siehe scan_persistenz.py.
                *werte_fuer_insert(scan_result)
            )
            user_id_int = user_id_value
            
            tracked_site = await connection.fetchrow(
                "SELECT id FROM tracked_websites WHERE user_id = $1 AND url = $2",
                user_id_int, scan_result["url"]
            )
            neu_angelegt = False
            if not tracked_site:
                # Erster Scan einer Adresse: als Website des Kontos anlegen,
                # solange der Tarif Platz hat (website_routes.lege_nach_scan_an).
                tracked_site, neu_angelegt = await website_routes.lege_nach_scan_an(
                    connection, user_id_int, scan_result["url"], scan_result["compliance_score"])

            if tracked_site:
                # Scanner liefert pillar_scores als Liste [{"pillar": ..., "score": ...}].
                # Frühere Version las nicht existente *_score-Keys → score_history
                # speicherte Säulen dauerhaft als 0. Hier aus der Liste in ein Dict mappen.
                _pillar_list = scan_result.get("pillar_scores") or []
                _by_pillar = {
                    p.get("pillar"): p.get("score", 0)
                    for p in _pillar_list if isinstance(p, dict)
                }
                pillar_scores = {
                    "accessibility": _by_pillar.get("accessibility", 0),
                    "gdpr": _by_pillar.get("gdpr", 0),
                    "legal": _by_pillar.get("legal", 0),
                    "cookies": _by_pillar.get("cookies", 0),
                    "critical_issues": scan_result.get("critical_issues", 0)
                }
                await connection.execute(
                    """
                    INSERT INTO score_history (website_id, user_id, overall_score, pillar_scores, scan_date)
                    VALUES ($1, $2, $3, $4, NOW())
                    """,
                    tracked_site["id"],
                    user_id_int,
                    scan_result["compliance_score"],
                    json.dumps(pillar_scores)
                )
                # Eine eben angelegte Zeile traegt Wert, Datum und scan_count 1 schon.
                if not neu_angelegt:
                    await connection.execute(
                        # rescan_* wird mitgeloescht: der Scan erfuellt die Anforderung.
                        # Bleibt das Flag stehen, markiert _flag_websites_for_rescan()
                        # die Site bei kuenftigen Legal-Updates nie wieder.
                        """
                        UPDATE tracked_websites
                        SET last_score = $1, last_scan_date = NOW(), scan_count = scan_count + 1,
                            rescan_required = FALSE, rescan_reason = NULL,
                            rescan_triggered_by = NULL, rescan_flagged_at = NULL
                        WHERE id = $2
                        """,
                        scan_result["compliance_score"], tracked_site["id"]
                    )

        # Fix-Erzeugung (Alt-Texte, Kontrast-/Struktur-Marker) — fail-open wie
        # im /api/analyze-Pfad; ein Fehler hier darf den Scan nie brechen.
        try:
            if db_pool:
                from accessibility_post_scan_processor import AccessibilityPostScanProcessor
                if scan_token:
                    _fortschritt.setze_phase(scan_token, "KI-Analysen")
                    _fortschritt.registriere_checks(scan_token, "KI-Analysen",
                                                    ["Alt-Text-Vorschläge (Bild-KI)"])
                _pp = await AccessibilityPostScanProcessor(db_pool).process_scan_results(
                    scan_id=new_scan['scan_id'],
                    user_id=str(user_id_value),
                    scan_data={'issues': scan_result.get("issues") or []},
                    site_url=scan_result.get("url", url),
                )
                if _pp.get('success'):
                    logger.info(f"Post-Processing (v2): {_pp.get('message')}")
                else:
                    logger.warning(f"Post-Processing (v2) ohne Ergebnis: {_pp.get('error') or _pp.get('message') or 'unbekannt'}")
        except Exception as _pp_err:
            logger.error(f"Accessibility-Post-Processing (v2) fehlgeschlagen: {_pp_err}")
        finally:
            # Die Live-Anzeige darf nie unfertig stehenbleiben.
            _fortschritt.abschliessen(scan_token)

        return {
            "success": True,
            "data": {**scan_result, "scan_id": new_scan['scan_id']}
        }

    except asyncio.TimeoutError:
        # Bewusst kein HTTPException: diese Funktion laeuft auch im
        # Hintergrundarbeiter, der kein HTTP kennt. Der Endpunkt macht aus
        # success=False weiterhin eine saubere Antwort, der Arbeiter legt den
        # Fehlschlag in der Auftragsablage ab.
        logger.error(f"Analysis v2 timeout for url={url}")
        return {"success": False,
                "message": "Scan-Timeout: Die Website hat nicht rechtzeitig geantwortet."}
    except HTTPException as he:
        # Der Scanner meldet fachliche Fehler noch als HTTPException (400 bei
        # scan_result["error"]). Fuer den Arbeiter wird daraus eine Nachricht.
        logger.warning(f"Analysis v2 abgebrochen fuer url={url}: {he.detail}")
        return {"success": False, "message": str(he.detail)}
    except Exception:
        logger.exception(f"Analysis v2 error for url={url}")
        return {"success": False, "message": "Analyse fehlgeschlagen"}


@app.post("/api/v2/analyze", dependencies=[Depends(rate_limit("analyze_full", 3, 60))])
async def analyze_website_v2(request: AnalyzeRequest, current_user: dict = Depends(get_current_user)):
    """Vollwertiger Compliance-Scan, synchron.

    Der Scan selbst steht in fuehre_v2_scan_aus() — dieselbe Funktion benutzt
    der Hintergrundarbeiter ueber /api/v2/analyze-auftrag.
    """
    from public_routes import _seitenbudget
    ergebnis = await fuehre_v2_scan_aus(
        url=request.url,
        seitenbudget=_seitenbudget(current_user),
        current_user=current_user,
        scan_token_eingang=getattr(request, "scan_token", None),
        legal_update_id=getattr(request, "legal_update_id", None),
    )
    if not ergebnis.get("success"):
        raise HTTPException(status_code=400, detail=ergebnis.get("message", "Analyse fehlgeschlagen"))
    return ergebnis


# ---------------------------------------------------------------------------
# Entkoppelter Vollscan fuer angemeldete Konten
# ---------------------------------------------------------------------------
#
# Bewusst als eigenes Endpunktpaar neben /api/v2/analyze, nicht als
# Umschaltung: das Dashboard ruft den synchronen Weg heute ueberall auf, und
# eine Verhaltensaenderung an einem Endpunkt, den ein ausgeliefertes Frontend
# benutzt, faellt erst beim Kunden auf.
#
# Der Grund fuer die Entkopplung ist derselbe wie beim oeffentlichen Weg am
# 03.09.: der Speicher waechst mit den WARTENDEN Anfragen, nicht nur mit den
# laufenden Browsern. Hier kommt erschwerend dazu, dass ein v2-Scan bis zu
# 265 s laufen darf — eine Verbindung, die so lange offen steht, ist die
# teuerste Sorte Wartender.


@app.post("/api/v2/analyze-auftrag", status_code=202,
          dependencies=[Depends(rate_limit("analyze_full", 3, 60))])
async def v2_scan_auftrag_annehmen(
    request: AnalyzeRequest,
    current_user: dict = Depends(get_current_user),
) -> Dict[str, Any]:
    """Nimmt einen Vollscan an und antwortet sofort mit einer Kennung."""
    from compliance_engine import scan_arbeiter, scan_auftraege
    from compliance_engine import scan_progress as _fortschritt
    from public_routes import _seitenbudget

    if not await scan_auftraege.verfuegbar():
        raise HTTPException(
            status_code=503,
            detail="Der entkoppelte Prüfweg ist gerade nicht verfügbar.",
            headers={"Retry-After": "30"},
        )

    nutzer_id = current_user.get("user_id") or current_user.get("id")

    # Seitenbudget JETZT bestimmen und im Auftrag festhalten: der Arbeiter hat
    # spaeter keinen Anfragekontext mehr, und es soll das Budget gelten, das
    # bei der Beauftragung galt — nicht eines, das sich waehrend der Wartezeit
    # durch einen Tarifwechsel geaendert hat.
    kennung = await scan_auftraege.anlegen(
        url=request.url,
        user_id=nutzer_id,
        art=scan_auftraege.ART_V2,
        zusatz={
            "seitenbudget": _seitenbudget(current_user),
            # Nur die Kennnummer, nicht das ganze Nutzerobjekt: das traegt ein
            # datetime (created_at) und ist damit nicht als JSON ablegbar. Der
            # erste Live-Versuch scheiterte genau daran — "Object of type
            # datetime is not JSON serializable", und der Kunde sah ein 503
            # ohne jeden Hinweis. Der Scan braucht ohnehin nur die Nummer, um
            # den Verlauf unter dem richtigen Konto zu speichern.
            "nutzer_id": str(nutzer_id) if nutzer_id is not None else None,
            # Tarif wie das Seitenbudget bei der Beauftragung einfrieren: er
            # bestimmt das KI-Monatsbudget, dem dieser Scan zugerechnet wird.
            "tarif": (current_user.get("plan_type") or "free"),
            "legal_update_id": getattr(request, "legal_update_id", None),
        },
    )
    if not kennung:
        raise HTTPException(status_code=503, detail="Auftrag konnte nicht angelegt werden.")

    # Die Kennung ist zugleich das Fortschritts-Token. Damit meldet der Scanner
    # seinen Fortschritt unter derselben Nummer, unter der das Ergebnis abgeholt
    # wird — das Dashboard braucht keine zweite.
    if _fortschritt.token_gueltig(kennung):
        _fortschritt.starte(kennung)

    if not await scan_arbeiter.einreihen(kennung, request.url, scan_auftraege.ART_V2):
        await scan_auftraege.markiere_fehlgeschlagen(
            kennung, "Es warten gerade zu viele Prüfungen. Bitte später erneut versuchen."
        )
        raise HTTPException(
            status_code=503,
            detail="Es warten gerade zu viele Prüfungen. Bitte in einer Minute erneut versuchen.",
            headers={"Retry-After": "60"},
        )

    logger.info(f"v2-Scan-Auftrag {kennung} angenommen: {request.url}")
    return {
        "kennung": kennung,
        "zustand": scan_auftraege.WARTEND,
        "fortschritt_pfad": f"/api/v2/analyze-progress/{kennung}",
        "ergebnis_pfad": f"/api/v2/analyze-auftrag/{kennung}",
    }


@app.get("/api/v2/analyze-auftrag/{kennung}")
async def v2_scan_auftrag_abholen(
    kennung: str,
    current_user: dict = Depends(get_current_user),
) -> Dict[str, Any]:
    """Zustand oder Ergebnis eines Vollscans.

    Antwortet mit 200 und einem Zustand, solange die Kennung dem Konto gehoert —
    auch im Fehlerfall. Ein 4xx wuerde die abholende Seite zwingen, zwischen
    "noch nicht fertig" und "kaputt" zu unterscheiden.

    Die Besitzpruefung ist keine Formalie: die Kennung ist zwar 128 Bit lang
    und praktisch nicht zu raten, aber "praktisch nicht zu raten" ist keine
    Zugriffskontrolle. Ein fremder Auftrag ist 404, nicht 403 — sonst
    verraet die Antwort, dass es ihn gibt.
    """
    from compliance_engine import scan_auftraege

    auftrag = await scan_auftraege.hole(kennung)
    nutzer_id = current_user.get("user_id") or current_user.get("id")
    if auftrag is None or not scan_auftraege.gehoert_zu(auftrag, nutzer_id):
        raise HTTPException(
            status_code=404,
            detail="Diese Prüfung ist unbekannt oder abgelaufen.",
        )

    antwort: Dict[str, Any] = {
        "kennung": kennung,
        "zustand": auftrag.get("zustand"),
        "fertig": scan_auftraege.ist_endzustand(auftrag.get("zustand")),
        "url": auftrag.get("url"),
    }
    if auftrag.get("zustand") == scan_auftraege.FERTIG:
        # Der v2-Scan liefert {success, data} — das Dashboard erwartet den
        # Inhalt von `data`, genau wie beim synchronen Weg.
        ergebnis = auftrag.get("ergebnis") or {}
        antwort["ergebnis"] = ergebnis.get("data", ergebnis)
    if auftrag.get("zustand") == scan_auftraege.FEHLGESCHLAGEN:
        antwort["fehler"] = auftrag.get("fehler")
    return antwort


@app.post("/api/v2/ai-fix")
async def generate_ai_fixes(request: AIFixRequest, current_user: dict = Depends(get_current_user)):
    """
    Generates AI-powered fixes for a given scan.
    """
    try:
        # 1. Fetch the scan results from the database
        # ✅ FIX: Verwende scan_history statt scan_results
        async with db_pool.acquire() as connection:
            scan_result = await connection.fetchrow(
                "SELECT * FROM scan_history WHERE scan_id = $1 AND user_id = $2",
                request.scan_id, current_user["id"]
            )
        
        if not scan_result:
            raise HTTPException(status_code=404, detail="Scan not found or access denied.")

        # ✅ FIX: Parse scan_data to get issues
        scan_dict = dict(scan_result)
        if scan_dict.get('scan_data'):
            # scan_data kann String oder Dict sein
            if isinstance(scan_dict['scan_data'], str):
                scan_dict['scan_data'] = json.loads(scan_dict['scan_data'])
            violations = scan_dict['scan_data'].get('issues', [])
        else:
            # Fallback: Versuche issues direkt
            violations = json.loads(scan_result.get("issues", "[]")) if scan_result.get("issues") else []

        # 2. Filter violations if categories are specified
        if request.fix_categories:
            violations = [v for v in violations if v.get('category') in request.fix_categories]

        # 3. Run fixes via UnifiedFixEngine (batch over violations)
        fix_results = []
        for violation in violations:
            context = {
                "scan_id": request.scan_id,
                "company_info": request.company_info or {}
            }
            result = await fix_generator.generate_fix(
                issue=violation,
                context=context
            )
            fix_results.append(result if isinstance(result, dict) else vars(result) if hasattr(result, '__dict__') else {"raw": str(result)})

        fix_result = {
            "scan_id": request.scan_id,
            "total_issues_fixed": len([r for r in fix_results if r.get("status") != "error"]),
            "fixes_applied": fix_results,
            "success_rate": len([r for r in fix_results if r.get("status") != "error"]) / len(violations) if violations else 1.0
        }

        # 4. ✅ DB-Speicherung entfernt - fix_jobs Tabelle wird stattdessen verwendet
        # (siehe /api/fix-jobs Endpoint für persistente Speicherung)
        
        return {
            "success": True,
            "data": fix_result
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"AI Fix error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="AI-Fix-Generierung fehlgeschlagen"
        )

# ========== WORKFLOW ENDPOINTS ==========

@app.post("/api/v2/workflow/start-journey")
async def start_user_journey(request: StartJourneyRequest, current_user: dict = Depends(get_current_user)):
    try:
        skill_level = UserSkillLevel(request.skill_level)
        journey = await workflow_engine.start_user_journey(
            user_id=str(current_user["id"]),
            website_url=request.website_url,
            skill_level=skill_level
        )
        await workflow_integration_instance.save_user_journey(journey)
        return {"success": True, "data": journey}
    except Exception as e:
        logger.exception("Failed to start journey")
        raise HTTPException(status_code=500, detail="Failed to start journey")

@app.get("/api/v2/workflow/current-step")
async def get_current_workflow_step(current_user: dict = Depends(get_current_user)):
    try:
        current_step = await workflow_engine.get_current_step(str(current_user["id"]))
        return {"success": True, "data": current_step}
    except Exception as e:
        logger.exception("Failed to get current step")
        raise HTTPException(status_code=500, detail="Failed to get current step")

@app.post("/api/v2/workflow/complete-step")
async def complete_workflow_step(request: CompleteStepRequest, current_user: dict = Depends(get_current_user)):
    try:
        result = await workflow_engine.complete_step(
            user_id=str(current_user["id"]),
            step_id=request.step_id,
            validation_data=request.validation_data
        )
        return {"success": True, "data": result}
    except Exception as e:
        logger.exception("Failed to complete step")
        raise HTTPException(status_code=500, detail="Failed to complete step")

@app.get("/api/v2/workflow/progress")
async def get_workflow_progress(current_user: dict = Depends(get_current_user)):
    try:
        progress = await workflow_engine.get_journey_progress(str(current_user["id"]))
        return {"success": True, "data": progress}
    except Exception as e:
        logger.exception("Failed to get progress")
        raise HTTPException(status_code=500, detail="Failed to get progress")

# ========== SCAN PERSISTENCE ENDPOINTS ==========

async def _saeulen_rueckmeldung(connection, user_id: int, scan_dict: dict) -> dict:
    """Offene Punkte je Saeule, Ausgangsstand und Grund einer Null fuer den
    gespeicherten Scan (saeulen_verlauf.py)."""
    import saeulen_verlauf
    return await saeulen_verlauf.rueckmeldung(
        connection, user_id, scan_dict.get("url"), scan_dict.get("scan_id"),
        scan_dict.get("issues") or [],
        saeulen_verlauf.saeulen_aus(scan_dict.get("pillar_scores")),
    )


@app.get("/api/scans/latest")
async def get_latest_scan(current_user: dict = Depends(get_current_user)):
    """
    Holt die letzten Scan-Ergebnisse für den aktuellen User
    Damit Ergebnisse nach Page-Refresh wieder angezeigt werden
    """
    try:
        async with db_pool.acquire() as connection:
            # Hole den letzten Scan
            scan = await connection.fetchrow(
                """
                SELECT 
                    scan_id,
                    url,
                    scan_data,
                    compliance_score,
                    total_risk_euro,
                    critical_issues,
                    warning_issues,
                    total_issues,
                    scan_timestamp,
                    scan_duration_ms
                FROM scan_history
                WHERE user_id = $1
                ORDER BY scan_timestamp DESC
                LIMIT 1
                """,
                int(current_user["id"])
            )
            
            if not scan:
                return {
                    "success": True,
                    "data": None
                }
            
            # Parse scan_data (JSONB)
            scan_dict = dict(scan)
            # Gespeicherte Scans tragen noch Eurobetraege je Befund; nach
            # draussen gehen sie nicht mehr (compliance_engine/rangstufe.py).
            from compliance_engine.rangstufe import ohne_eurobetraege, rang_anreichern
            if scan_dict.get('scan_data'):
                # ✅ FIX: scan_data ist ein String, muss erst geparst werden
                if isinstance(scan_dict['scan_data'], str):
                    scan_dict['scan_data'] = json.loads(scan_dict['scan_data'])
                scan_dict['issues'] = scan_dict['scan_data'].get('issues', [])
                scan_dict['recommendations'] = scan_dict['scan_data'].get('recommendations', [])
                scan_dict['pillar_scores'] = scan_dict['scan_data'].get('pillar_scores', [])
                # ✅ NEU: Issue-Gruppen für professionelle UX
                scan_dict['issue_groups'] = scan_dict['scan_data'].get('issue_groups', [])
                scan_dict['grouping_stats'] = scan_dict['scan_data'].get('grouping_stats', {})
            
            return {
                "success": True,
                "data": {
                    "scan_id": scan_dict['scan_id'],
                    "url": scan_dict['url'],
                    "compliance_score": scan_dict['compliance_score'],
                    "critical_issues": scan_dict['critical_issues'],
                    "warning_issues": scan_dict['warning_issues'],
                    "total_issues": scan_dict['total_issues'],
                    "scan_timestamp": scan_dict['scan_timestamp'].isoformat(),
                    "scan_duration_ms": scan_dict['scan_duration_ms'],
                    "issues": rang_anreichern(ohne_eurobetraege(scan_dict.get('issues', []))),
                    "recommendations": scan_dict.get('recommendations', []),
                    "pillar_scores": scan_dict.get('pillar_scores', []),
                    # Offene Punkte je Saeule, Ausgangsstand aus frueheren
                    # Scans derselben Website, Grund einer Null.
                    "pillar_details": await _saeulen_rueckmeldung(
                        connection, int(current_user["id"]), scan_dict),
                    # ✅ NEU: Issue-Gruppen für professionelle UX
                    "issue_groups": ohne_eurobetraege(scan_dict.get('issue_groups', [])),
                    "grouping_stats": scan_dict.get('grouping_stats', {})
                }
            }
    
    except Exception as e:
        print(f"Error loading latest scan: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Fehler beim Laden der Scan-Ergebnisse"
        )

@app.get("/api/scans/history")
async def get_scan_history(limit: int = 10, current_user: dict = Depends(get_current_user)):
    """
    Holt die Scan-Historie für den aktuellen User
    """
    try:
        async with db_pool.acquire() as connection:
            scans = await connection.fetch(
                """
                SELECT 
                    scan_id,
                    url,
                    compliance_score,
                    total_risk_euro,
                    critical_issues,
                    warning_issues,
                    total_issues,
                    scan_timestamp
                FROM scan_history
                WHERE user_id = $1
                ORDER BY scan_timestamp DESC
                LIMIT $2
                """,
                current_user["id"],
                limit
            )
            
            return {
                "success": True,
                "data": [dict(scan) for scan in scans]
            }
    
    except Exception as e:
        print(f"Error loading scan history: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Fehler beim Laden der Scan-Historie"
        )

# ========== FIX JOBS ENDPOINTS ==========

class CreateFixJobRequest(BaseModel):
    scan_id: str
    issue_id: str
    issue_data: Dict[str, Any]

    # Beleg der Freigabe. Ziffer 8 der AGB legt dem Kunden die Pruefung vor der
    # Veroeffentlichung auf; ein Mitverschulden nach Paragraf 254 BGB laesst
    # sich nur einwenden, wenn die Bestaetigung belegbar ist.
    fix_typ: Optional[str] = None
    hinweis_version: Optional[str] = None


async def protokolliere_fix_freigabe(user_id, job_id, request_body: "CreateFixJobRequest",
                                     http_request: Request) -> None:
    """Haelt fest, dass der Kunde den Hinweis gesehen und den Fix freigegeben hat.

    Best effort mit Absicht: schlaegt der Schreibvorgang fehl, etwa weil
    Migration 0017 noch nicht gelaufen ist, darf das den Fix NICHT abbrechen.
    Ein fehlender Nachweis ist ein Mangel, ein blockierter Fix ist ein Ausfall.
    """
    try:
        # Kein ungeprueftes X-Forwarded-For: der Header ist frei setzbar, und
        # dieser Eintrag ist der Beleg dafuer, dass der Kunde den Hinweis nach
        # Ziffer 8 AGB gesehen hat. Ein faelschbarer Beleg stuetzt kein
        # Mitverschulden nach Paragraf 254 BGB. get_client_ip prueft den Proxy.
        ip = get_client_ip(http_request)

        async with db_pool.acquire() as connection:
            await connection.execute(
                """
                INSERT INTO fix_freigaben
                    (user_id, job_id, issue_id, fix_typ, hinweis_version, ip_adresse, user_agent)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                """,
                user_id,
                str(job_id) if job_id else None,
                request_body.issue_id,
                request_body.fix_typ,
                request_body.hinweis_version,
                ip,
                http_request.headers.get("user-agent"),
            )
    except Exception as exc:
        print(f"Fix-Freigabe nicht protokolliert (job {job_id}): {exc}")


@app.post("/api/fix-jobs")
async def create_fix_job(
    request: CreateFixJobRequest,
    http_request: Request,
    current_user: dict = Depends(get_current_user)
):
    """
    Erstellt einen neuen Fix-Job für ein Issue
    Der Job läuft im Hintergrund weiter, auch bei Page-Refresh
    """
    try:
        scan_id = request.scan_id
        issue_id = request.issue_id
        issue_data = request.issue_data
        async with db_pool.acquire() as connection:
            # Prüfe ob Scan existiert und dem User gehört
            # Versuche sowohl String als auch Integer-Vergleich für user_id
            scan = None
            try:
                scan = await connection.fetchrow(
                    "SELECT scan_id FROM scan_history WHERE scan_id = $1 AND user_id = $2",
                    scan_id, current_user["id"]
                )
                if not scan:
                    # Versuche mit int-cast
                    try:
                        scan = await connection.fetchrow(
                            "SELECT scan_id FROM scan_history WHERE scan_id = $1 AND user_id = $2",
                            scan_id, int(current_user["id"])
                        )
                    except Exception:
                        pass
            except Exception as e:
                print(f"Scan lookup error (non-critical): {e}")
            
            # Gehoert der Scan nicht diesem Konto, wird seine Kennung NICHT gespeichert:
            # der Worker baut den Fix sonst aus fremden Scandaten (Adresse, alle Befunde,
            # Tracking, Technik), und scan_ids sind ratbar (scan_<konto>_<unixzeit>).
            # Gefunden in der Mandantenpruefung vom 01.12.2026. Der Auftrag laeuft dann
            # nur mit den mitgeschickten Angaben zum Befund.
            if not scan:
                scan_id = None
            
            # Erstelle Job — user_id als int casten für asyncpg-Kompatibilität
            try:
                user_id_int = int(current_user["id"])
            except (ValueError, TypeError):
                user_id_int = current_user["id"]
            
            job = await connection.fetchrow(
                """
                INSERT INTO fix_jobs (
                    user_id, scan_id, issue_id, issue_data, 
                    status, progress_percent, current_step
                )
                VALUES ($1, $2, $3, $4, 'pending', 0, 'Initialisierung...')
                RETURNING job_id, created_at
                """,
                user_id_int,
                scan_id,
                issue_id,
                json.dumps(issue_data)
            )

            await protokolliere_fix_freigabe(
                user_id_int, job['job_id'], request, http_request,
            )

            return {
                "success": True,
                "data": {
                    "job_id": job['job_id'],
                    "status": "pending",
                    "created_at": job['created_at'].isoformat()
                }
            }
    
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error creating fix job: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Fehler beim Erstellen des Fix-Jobs"
        )

def _gate_fix_result(result: dict) -> dict:
    """Auslieferungs-Gating der Review-Kette (Betreiber-Entscheidung 29.07.2026).

    validated  -> vollstaendig ausliefern (das Gate war gruen; angewendet wird
                  ohnehin nur durch den Kunden selbst).
    pending_review -> Inhalt zurueckhalten, bis ein Admin freigibt. Der Kunde
                  sieht "wird geprueft" statt des Codes.
    rejected   -> Inhalt zurueckhalten, Hinweis auf Ablehnung.

    Faelle ohne Status (Altbestand vor Revision 0009) gelten als validated —
    sie wurden bereits ausgeliefert, nachtraegliches Verstecken waere Willkuer.
    """
    if not isinstance(result, dict):
        return result
    data = result.get("data")
    container = data if isinstance(data, dict) else result
    status_wert = container.get("quality_gate_status")
    if status_wert not in ("pending_review", "rejected"):
        return result

    zensiert = dict(result)
    # Alles Inhaltliche raus, Metadaten bleiben (Modell, Zeiten, Gate-Log).
    inhalt_felder = ("code", "content", "text", "html", "css", "javascript",
                     "implementation", "steps", "guide", "widget_config", "preview")
    if isinstance(data, dict):
        neu_data = {k: v for k, v in data.items() if k not in inhalt_felder}
        neu_data["under_review"] = status_wert == "pending_review"
        neu_data["review_status"] = status_wert
        zensiert["data"] = neu_data
    else:
        zensiert = {k: v for k, v in zensiert.items() if k not in inhalt_felder}
        zensiert["under_review"] = status_wert == "pending_review"
        zensiert["review_status"] = status_wert
    return zensiert


@app.get("/api/fix-jobs/{job_id}/status")
async def get_fix_job_status(job_id: str, current_user: dict = Depends(get_current_user)):
    """
    Holt den aktuellen Status eines Fix-Jobs
    """
    try:
        async with db_pool.acquire() as connection:
            job = await connection.fetchrow(
                """
                SELECT 
                    job_id, scan_id, issue_id, status, 
                    progress_percent, current_step, result,
                    error_message, created_at, started_at, completed_at
                FROM fix_jobs
                WHERE job_id = $1 AND user_id = $2
                """,
                job_id,
                current_user["id"]
            )
            
            if not job:
                raise HTTPException(status_code=404, detail="Job not found")
            
            job_dict = dict(job)
            
            # Parse result wenn vorhanden
            if job_dict.get('result'):
                job_dict['result'] = json.loads(job_dict['result']) if isinstance(job_dict['result'], str) else job_dict['result']
                job_dict['result'] = _gate_fix_result(job_dict['result'])
            
            # Konvertiere Timestamps zu ISO-Format
            for key in ['created_at', 'started_at', 'completed_at']:
                if job_dict.get(key):
                    job_dict[key] = job_dict[key].isoformat()
            
            return {
                "success": True,
                "data": job_dict
            }
    
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error getting job status: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Fehler beim Abrufen des Job-Status"
        )

@app.get("/api/fix-jobs/active")
async def get_active_fix_jobs(current_user: dict = Depends(get_current_user)):
    """
    Holt alle aktiven (pending/processing/completed in letzten 10 Min) Fix-Jobs für den User
    """
    try:
        async with db_pool.acquire() as connection:
            # ✅ FIX: Zeige auch kürzlich abgeschlossene Jobs (10 Minuten)
            jobs = await connection.fetch(
                """
                SELECT job_id, user_id, scan_id, issue_id, issue_data,
                       status, progress_percent, current_step, result,
                       error_message, created_at, started_at, completed_at,
                       estimated_duration_seconds,
                       (created_at + (estimated_duration_seconds || ' seconds')::interval) as estimated_completion
                FROM fix_jobs
                WHERE user_id = $1
                  AND (
                    status IN ('pending', 'processing')
                    OR (status = 'completed' AND completed_at > NOW() - INTERVAL '10 minutes')
                    OR (status = 'failed' AND completed_at > NOW() - INTERVAL '10 minutes')
                  )
                ORDER BY created_at DESC
                """,
                int(current_user["id"])
            )
            
            jobs_list = []
            for job in jobs:
                job_dict = dict(job)
                # Review-Gating auch hier — der active-Endpunkt liefert result mit.
                if job_dict.get('result'):
                    parsed = json.loads(job_dict['result']) if isinstance(job_dict['result'], str) else job_dict['result']
                    job_dict['result'] = _gate_fix_result(parsed)
                # Konvertiere Timestamps
                for key in ['created_at', 'estimated_completion']:
                    if job_dict.get(key):
                        try:
                            job_dict[key] = job_dict[key].isoformat()
                        except Exception:
                            job_dict[key] = str(job_dict[key])
                jobs_list.append(job_dict)
            
            return {
                "success": True,
                "data": jobs_list
            }
    
    except Exception as e:
        print(f"Error getting active jobs: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Fehler beim Abrufen aktiver Jobs"
        )

# ========== REPORTING ENDPOINTS ==========

@app.get("/api/v2/reports/{scan_id}/download", dependencies=[Depends(rate_limit("report_download", 10, 60))])
async def download_report(scan_id: str, current_user: dict = Depends(get_current_user)):
    try:
        user_id_raw = current_user.get("id") or current_user.get("user_id") or ""
        async with db_pool.acquire() as connection:
            scan_result = await connection.fetchrow(
                "SELECT * FROM scan_history WHERE scan_id = $1 AND user_id::text = $2",
                scan_id, str(user_id_raw)
            )
        
        if not scan_result:
            raise HTTPException(status_code=404, detail="Scan not found or access denied.")

        scan_dict = dict(scan_result)
        raw_data = scan_dict.get("scan_data")
        if isinstance(raw_data, str):
            try:
                report_data = json.loads(raw_data)
            except Exception:
                report_data = scan_dict
        elif isinstance(raw_data, dict):
            report_data = raw_data
        else:
            report_data = scan_dict

        report_bytes = pdf_generator.generate_compliance_report(report_data)
        
        return StreamingResponse(io.BytesIO(report_bytes), media_type="application/pdf", headers={
            "Content-Disposition": f"attachment; filename=complyo-report-{scan_id}.pdf"
        })

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Report generation error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="PDF-Generierung fehlgeschlagen"
        )

# ========== AUDIT LOG ENDPOINTS ==========

@app.get("/api/v2/audit/log")
async def get_audit_log(
    limit: int = 50,
    offset: int = 0,
    current_user: dict = Depends(get_current_user)
):
    user_id = current_user.get("id") or current_user.get("user_id")
    try:
        async with db_pool.acquire() as conn:
            rows = await conn.fetch(
                """
                -- fix_application_audit ist die Tabelle, die audit_service tatsächlich
                -- beschreibt. Der Reader las zuvor die nie geschriebene Geistertabelle
                -- fix_audit_trail (existierte nirgends) -> immer 500. Siehe Alembic 0003.
                SELECT id, fix_id, fix_category, fix_type, action_type,
                       deployment_method, applied_at, success, error_message,
                       backup_id, rollback_available
                FROM fix_application_audit
                WHERE user_id = $1
                ORDER BY applied_at DESC
                LIMIT $2 OFFSET $3
                """,
                user_id, limit, offset
            )
        return {"audit_log": [dict(r) for r in rows], "total": len(rows)}
    except HTTPException:
        raise
    except Exception as e:
        # echten Fehler serverseitig loggen, generische Meldung an den Client
        logger.error(f"Error fetching audit log: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


@app.get("/api/v2/audit/export")
async def export_audit_log(
    current_user: dict = Depends(get_current_user)
):
    user_id = current_user.get("id") or current_user.get("user_id")
    try:
        import csv, io
        async with db_pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, fix_id, fix_category, fix_type, action_type,
                       deployment_method, applied_at, success, error_message
                FROM fix_application_audit
                WHERE user_id = $1
                ORDER BY applied_at DESC
                """,
                user_id
            )
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=[
            "id", "fix_id", "fix_category", "fix_type", "action_type",
            "deployment_method", "applied_at", "success", "error_message"
        ])
        writer.writeheader()
        for row in rows:
            writer.writerow(dict(row))
        output.seek(0)
        from fastapi.responses import StreamingResponse
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=audit_log.csv"}
        )
    except HTTPException:
        raise
    except Exception as e:
        # echten Fehler serverseitig loggen, generische Meldung an den Client
        logger.error(f"Error exporting audit log: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


# Der Block /api/v2/payments/* stand hier bis 03.09.2026: sechs Routen auf
# payment/stripe_service.py, einer abgeloesten Bezahl-Implementierung.
#
# Kein Frontend rief sie auf, und sie liefen ohnehin in 500 - stripe_service
# fragt Tabellen und Spalten ab, die es nie gab (payment_history,
# plan_setup_fees, subscriptions.plan_id, current_period_end, cancel_at).
# Der lebende Bezahlweg ist stripe_routes.py unter /api/stripe/*; der
# benutzt StripeService an keiner Stelle.
#
# Stehengelassen wurden sie beim Audit am 31.08. mit der Begruendung, im
# selben Block haenge ein Webhook. Genau der ist der Grund, sie zu
# entfernen: /api/v2/payments/webhook sah aus wie ein gueltiges Ziel fuer
# den Stripe-Eintrag, der vor dem Live-Gang noch gemacht werden muss.
# Wer ihn dort eingetragen haette, dessen erste bezahlte Rechnung waere in
# handle_invoice_paid auf einen Schreibzugriff in eine Zahlungshistorie
# gelaufen, die es als Tabelle nie gab. Der Kunde haette bezahlt, complyo
# haette es nie erfahren. Jetzt antwortet die falsche Adresse mit 404 statt
# halb zu funktionieren. Richtig ist /api/stripe/webhook.


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8002))
    uvicorn.run("main_production:app", host="0.0.0.0", port=port, reload=True)
