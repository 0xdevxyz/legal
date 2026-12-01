"""
Cookie-Consent-Verwaltung, mit 49 Endpunkten das groesste Router-Modul.

Deckt den ganzen Weg ab: Banner-Konfiguration samt Fassungen, Dienste- und
Cookie-Katalog eines Kunden, eigene Dienste, Einwilligungsprotokolle,
A/B-Tests der Bannergestaltung und die Auswertung.

Die Abschnitte sind mit Trennlinien markiert; wer etwas sucht, geht danach.

Die Einwilligungsprotokolle sind der Nachweis gegenueber der Aufsicht. Sie
werden geschrieben, nicht geaendert: eine nachtraeglich korrigierte Einwilligung
ist als Nachweis wertlos.
"""

from fastapi import APIRouter, HTTPException, Depends, Request, UploadFile, File
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, validator
from typing import List, Dict, Any, Optional
import asyncpg
import hashlib
import re
from datetime import datetime, date
import json
import os
import html as _html
import logging
from fastapi.responses import StreamingResponse, HTMLResponse
import io
import csv
from cookie_scanner_service import cookie_scanner
from file_storage_service import file_storage
from agency_report_generator import AgencyReportGenerator
from compliance_engine.data_processing_countries import country_processing_info
from dependencies import rate_limit, require_admin, get_client_ip as _client_ip_geprueft
from compliance_engine.sicherer_abruf import sichere_session
from compliance_engine.grundsystem import einrichtungsweg, PLUGIN_PAKETE
from compliance_engine.markenfarben import farbvorschlag
from fastapi.responses import FileResponse
from banner_anlass import banner_auto_aus_erlaubt


async def _banner_auto_aus_felder(pool, config: dict) -> None:
    """Ergaenzt die Konfiguration um `banner_erzwingen` und `banner_auto_aus_erlaubt`.

    Die Spalte wird bewusst GETRENNT vom grossen SELECT gelesen. Stuende sie
    dort, bekaeme jede Website einen 500 statt ihrer Konfiguration, sobald das
    Backend vor der Migration 0037 ausgerollt wird, und der Banner faellt
    ueberall aus. So bleibt bei fehlender Spalte nur die Selbstabschaltung aus.

    Jeder Fehler heisst: Banner bleibt. Eine Abschaltung, die auf einem
    fehlgeschlagenen Lesevorgang beruht, waere genau die falsche Richtung.
    """
    config["banner_erzwingen"] = False
    config["banner_auto_aus_erlaubt"] = False
    config["nur_essenzielle_dienste"] = False
    site_id = config.get("site_id")
    if not site_id:
        return
    try:
        config["banner_erzwingen"] = bool(await pool.fetchval(
            "SELECT banner_erzwingen FROM cookie_banner_configs WHERE site_id = $1",
            site_id))
        dienste = config.get("services") or []
        if isinstance(dienste, str):
            dienste = json.loads(dienste)
        dienste = sorted({str(d) for d in dienste})
        # Die Konfiguration laeuft bei jedem Seitenaufruf eines Besuchers. Weitere
        # Abfragen nur, wenn alles andere die Abschaltung schon zulaesst.
        if not banner_auto_aus_erlaubt(config, 0, nur_essenzielle=bool(dienste)):
            return
        nur_essenzielle = False
        if dienste:
            # Nur essenzielle Katalogdienste (z. B. csrf_protection auf complyo.de)
            # halten den Banner nicht; die Kategorie kommt aus dem Katalog.
            essenziell = int(await pool.fetchval(
                "SELECT COUNT(DISTINCT service_key) FROM cookie_services "
                "WHERE service_key = ANY($1::text[]) AND category = 'necessary' "
                "AND is_active IS TRUE",
                dienste) or 0)
            if essenziell != len(dienste):
                return
            nur_essenzielle = True
        eigene = int(await pool.fetchval(
            "SELECT COUNT(*) FROM cookie_custom_services WHERE site_id = $1",
            site_id) or 0)
    except Exception as e:
        config["banner_erzwingen"] = False
        logger.warning(
            "[Banner] Selbstabschaltung fuer %s nicht bewertbar, Banner bleibt: %s",
            site_id, e)
        return
    config["nur_essenzielle_dienste"] = nur_essenzielle
    config["banner_auto_aus_erlaubt"] = banner_auto_aus_erlaubt(config, eigene, nur_essenzielle=nur_essenzielle)


async def _speichere_banner_erzwingen(pool, site_id: str, wert) -> None:
    """Schreibt das Opt-out. `None` heisst: nicht angefasst.

    Eigener Schreibvorgang statt eines weiteren Parameters im grossen UPDATE:
    ein Dashboard, das das Feld nicht kennt, darf das Opt-out nicht ueberschreiben,
    und eine fehlende Spalte darf das Speichern der uebrigen Einstellungen nicht
    verhindern.
    """
    if wert is None:
        return
    try:
        await pool.execute(
            "UPDATE cookie_banner_configs SET banner_erzwingen = $2 WHERE site_id = $1",
            site_id, bool(wert))
    except Exception as e:
        logger.warning("[Banner] banner_erzwingen nicht gespeichert: %s", e)


async def _markenstil_felder(pool, config: dict) -> None:
    """Ergaenzt die Konfiguration um `marken_schrift` und `marken_radius` (Schrift und
    Ecken der Website, vom Scan gemessen).

    Wie `banner_erzwingen` GETRENNT vom grossen SELECT gelesen: fehlt die Spalte
    (Backend vor der Migration 0038 ausgerollt), bekommt jede Website ihre
    Konfiguration ohne diese Felder statt eines 500. Der Banner bleibt dann bei
    Standardschrift und Standardecken.
    """
    site_id = config.get("site_id")
    if not site_id:
        return
    try:
        row = await pool.fetchrow(
            "SELECT marken_schrift, marken_radius FROM cookie_banner_configs WHERE site_id = $1",
            site_id)
    except Exception as e:
        logger.warning("[Banner] Schrift und Ecken fuer %s nicht lesbar: %s", site_id, e)
        return
    if not row:
        return
    from compliance_engine.marken_stil import bereinige_schrift
    # Noch einmal bereinigen: was in der Datenbank steht, geht in ein <style>.
    schrift = bereinige_schrift(row["marken_schrift"])
    radius = row["marken_radius"]
    if schrift:
        config["marken_schrift"] = schrift
    if isinstance(radius, int) and 0 <= radius <= 24 or radius == 100:
        config["marken_radius"] = int(radius)


async def _farben_auto_feld(pool, config: dict) -> None:
    """Ergaenzt die Konfiguration um `farben_automatisch` (folgen die Farben der Website?).

    GETRENNT vom grossen SELECT gelesen, wie `banner_erzwingen`: fehlt die Spalte
    (Backend vor der Migration 0039 ausgerollt), bekommt jede Website ihre
    Konfiguration ohne dieses Feld statt eines 500.
    """
    site_id = config.get("site_id")
    if not site_id:
        return
    try:
        wert = await pool.fetchval(
            "SELECT farben_automatisch FROM cookie_banner_configs WHERE site_id = $1", site_id)
    except Exception as e:
        logger.warning("[Banner] farben_automatisch fuer %s nicht lesbar: %s", site_id, e)
        return
    if wert is not None:
        config["farben_automatisch"] = bool(wert)


async def _speichere_markenstil(pool, site_id: str, stil: Optional[dict]) -> bool:
    """Gemessene Schrift und Ecken der Website ablegen.

    Es gibt keine Oberflaeche, in der ein Kunde sie von Hand setzt; ein neuer
    Scan darf sie deshalb erneuern. Was nicht gemessen wurde (None), bleibt wie es
    war. Jeder Fehler (etwa fehlende Spalte) heisst nur: nicht gespeichert, der
    Scan laeuft weiter.
    """
    if not stil or not site_id:
        return False
    schrift, radius = stil.get("schrift"), stil.get("radius")
    if schrift is None and radius is None:
        return False
    try:
        res = await pool.execute(
            "UPDATE cookie_banner_configs SET "
            "marken_schrift = COALESCE($2, marken_schrift), "
            "marken_radius = COALESCE($3, marken_radius) WHERE site_id = $1",
            site_id, schrift, radius)
        return bool(res) and res != "UPDATE 0"
    except Exception as e:
        logger.warning("[Scan] Schrift und Ecken fuer %s nicht gespeichert: %s", site_id, e)
        return False


async def _speichere_logo(pool, site_id: str, logo: Optional[dict]) -> bool:
    """Erkanntes Logo der Website in custom_logo_url ablegen.

    Nur, wenn dort nichts steht oder eine frueher selbst erkannte Adresse
    (Fragment #complyo-auto, compliance_engine/logo_erkennung.py). Eine von
    Hand gesetzte Adresse bleibt. Eigener Schreibvorgang wie bei
    banner_erzwingen: das Logo darf den Scan nie scheitern lassen.
    """
    gespeichert = (logo or {}).get("gespeichert")
    if not gespeichert:
        return False
    try:
        res = await pool.execute(
            "UPDATE cookie_banner_configs SET custom_logo_url = $2 "
            "WHERE site_id = $1 AND (custom_logo_url IS NULL OR custom_logo_url = '' "
            "OR custom_logo_url LIKE '%#complyo-auto%')",
            site_id, gespeichert)
        return str(res).endswith(" 1")
    except Exception as e:
        logger.warning("[Banner] Logo nicht gespeichert: %s", e)
        return False


def _enrich_third_country(service: dict) -> dict:
    """
    Reichert einen Service-Dict um Drittland-Infos an:
    requires_third_country_consent (Art. 49), unsafe_third_country_names und
    data_processing_countries. No-op, wenn für den Anbieter nichts hinterlegt ist.
    """
    info = country_processing_info(
        service_key=service.get("service_key", "") or "",
        provider=service.get("provider", "") or "",
    )
    if info:
        service["requires_third_country_consent"] = info["requires_special_consent"]
        service["unsafe_third_country_names"] = info["unsafe_country_names"]
        service["data_processing_countries"] = info["countries_named"]
    else:
        service["requires_third_country_consent"] = False
    return service

logger = logging.getLogger(__name__)

router = APIRouter()
security = HTTPBearer(auto_error=False)  # auto_error=False für optionale Auth

# Global database pool and auth service (set by main.py)
db_pool = None
auth_service = None  # Wird von main_production.py gesetzt
db_service = None  # Wird von main_production.py gesetzt für Modul-Checks
redis_client = None  # Wird von main_production.py gesetzt für Rate-Limiting

# ============================================================================
# Authentication Helpers
# ============================================================================

async def get_current_user_optional(credentials: HTTPAuthorizationCredentials = Depends(security)) -> Optional[Dict[str, Any]]:
    """Verify JWT token and return user data (optional - returns None if no auth)"""
    if not credentials:
        return None
    
    if not auth_service:
        logger.warning("Auth service not configured")
        return None

    token = credentials.credentials
    user_data = auth_service.verify_token(token)

    if not user_data:
        return None

    # Widerrufene Tokens (Logout) ablehnen — verify_token prüft die jti-Blacklist nicht
    jti = user_data.get("jti")
    if jti and redis_client:
        try:
            if await redis_client.get(f"jwt:blacklist:{jti}"):
                logger.info("Rejected blacklisted token (jti revoked)")
                return None
        except Exception as e:
            logger.warning(f"JTI blacklist check failed: {e}")

    logger.info(f"User authenticated: {user_data.get('user_id') or user_data.get('id')}")
    return user_data

async def get_current_user_required(credentials: HTTPAuthorizationCredentials = Depends(security)) -> Dict[str, Any]:
    """Verify JWT token and return user data (required - raises 401 if no auth)"""
    user = await get_current_user_optional(credentials)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user

async def require_module(user: Dict[str, Any], module_id: str) -> bool:
    """
    Check if user has access to a specific module.
    Raises 403 if module not granted.
    """
    if not db_service:
        logger.warning("Database service not configured for module checks")
        return True
    
    user_id = str(user.get("id") or user.get("user_id"))
    has_module = await db_service.check_user_module(user_id, module_id)
    
    if not has_module:
        module_names = {
            'cookie': 'Cookie & DSGVO',
            'accessibility': 'Barrierefreiheit',
            'legal_texts': 'Rechtliche Texte',
            'monitoring': 'Monitoring & Scan'
        }
        module_name = module_names.get(module_id, module_id)
        raise HTTPException(
            status_code=403, 
            detail=f"Modul '{module_name}' nicht gebucht. Bitte upgraden Sie Ihren Plan."
        )
    
    return True

async def get_user_id_from_token(user: Dict[str, Any]) -> Any:
    """Extract user_id from token and verify in database"""
    user_id_from_token = user.get("id") or user.get("user_id")
    
    if not user_id_from_token:
        logger.error(f"No user_id in token: {user}")
        raise HTTPException(status_code=403, detail="User ID not found in token")
    
    if not db_pool:
        raise HTTPException(status_code=500, detail="Database not available")
    
    async with db_pool.acquire() as conn:
        db_user = await conn.fetchrow(
            "SELECT id FROM users WHERE id::text = $1 OR email = $2 LIMIT 1",
            str(user_id_from_token),
            user.get("email", "")
        )
        
        if not db_user:
            logger.error(f"User not found in database for token: {user_id_from_token}")
            raise HTTPException(status_code=403, detail="User not found in database")
        
        return db_user["id"]

async def get_user_website_site_id(user_id: Any) -> Optional[str]:
    """Get the site_id for the user's primary website"""
    if not db_pool:
        return None
    
    async with db_pool.acquire() as conn:
        # Hole die primäre Website des Users
        website = await conn.fetchrow("""
            SELECT url FROM tracked_websites 
            WHERE user_id = $1 AND is_primary = TRUE
            LIMIT 1
        """, user_id)
        
        if website:
            # Generiere site_id aus URL
            from urllib.parse import urlparse
            parsed = urlparse(website['url'])
            hostname = parsed.netloc or parsed.path
            hostname = hostname.replace('www.', '')
            site_id = hostname.replace('.', '-').lower()
            return site_id

        return None


def _url_to_site_id(url: str) -> Optional[str]:
    """Hostname-basierte site_id aus einer URL (z.B. https://complyo.de -> complyo-de)."""
    if not url:
        return None
    from urllib.parse import urlparse
    parsed = urlparse(url if '://' in url else f'https://{url}')
    hostname = (parsed.netloc or parsed.path).replace('www.', '')
    if not hostname:
        return None
    return hostname.replace('.', '-').lower()


async def get_user_site_ids(user_id: Any) -> set:
    """Alle site_ids, die dem User gehören (tracked_websites + eigene Configs).

    Agentur-/Expert-Pläne verwalten MEHRERE Websites. Die einzelne primäre
    Website (get_user_website_site_id) reicht daher nicht, um zu prüfen, ob der
    User eine bestimmte site_id konfigurieren darf — sonst landen Saves auf der
    falschen Seite bzw. werden auf eine einzige Seite gezwungen.
    """
    if not db_pool:
        return set()
    site_ids: set = set()
    async with db_pool.acquire() as conn:
        for r in await conn.fetch("SELECT url FROM tracked_websites WHERE user_id = $1", user_id):
            sid = _url_to_site_id(r['url'])
            if sid:
                site_ids.add(sid)
        # Bereits angelegte eigene Configs ebenfalls als gültig betrachten
        for r in await conn.fetch("SELECT site_id FROM cookie_banner_configs WHERE user_id = $1", user_id):
            if r['site_id']:
                site_ids.add(r['site_id'])
        # Erstbesitz (11.11.2026): Eine Adresse im Konto anzulegen kostet nichts
        # und braucht keinen Nachweis. Solange das allein als Besitz galt, konnte
        # jedes Konto die Adresse eines fremden Kunden anlegen und danach dessen
        # Banner, Alt-Texte und Widget-Einstellungen aendern. Deshalb: hat die
        # Bannerkonfiguration einer Website schon einen Besitzer, zaehlt die
        # Website nur fuer ihn. Verwaiste Zeilen (user_id NULL) bleiben
        # uebernehmbar; ein geloeschtes Konto nimmt seine Zeilen mit (ON DELETE
        # CASCADE). Ein gewollter Wechsel des Besitzers ist Handarbeit des
        # Betreibers (user_id der Zeile umsetzen), kein Selbstbedienungsweg.
        if site_ids:
            vergeben = await conn.fetch(
                "SELECT site_id FROM cookie_banner_configs "
                "WHERE site_id = ANY($1::text[]) AND user_id IS NOT NULL AND user_id <> $2",
                sorted(site_ids), user_id,
            )
            fremd = {r['site_id'] for r in vergeben}
            if fremd:
                logger.warning(f"User {user_id}: {len(fremd)} Website(s) gehoeren einem anderen Konto und zaehlen nicht als eigene")
            site_ids -= fremd
    return site_ids


async def fremd_vergeben(site_id: Optional[str], user_id: Any, pool) -> bool:
    """True, wenn die Bannerkonfiguration dieser Website einem ANDEREN Konto gehoert."""
    if not site_id:
        return False
    row = await pool.fetchrow(
        "SELECT user_id FROM cookie_banner_configs WHERE site_id = $1", site_id
    )
    if not row:
        return False
    besitzer = row['user_id']
    return besitzer is not None and besitzer != user_id


async def scan_schreibziel(user_id: Any, kandidat: Optional[str], pool) -> Optional[str]:
    """Wohin der Cookie-Scan seine Dienstliste schreiben darf. None = nirgends.

    Befund 10.11.2026: `POST /api/cookie-compliance/scan` schrieb `services`
    fuer jede uebergebene site_id, auch ohne Anmeldung. Die Kennung steht im
    Einbaucode jeder Kundenseite; ein Fremder konnte damit die Dienstliste
    eines Kundenbanners leeren oder ersetzen. Gemessen wird weiter fuer jeden,
    gespeichert nur noch hier entlang:

    - ohne Anmeldung: nie.
    - gehoert die angefragte Website dem Konto (get_user_site_ids): dorthin.
      Agenturkonten treffen damit die gewaehlte Website und nicht mehr die
      primaere.
    - gehoert sie einem ANDEREN Konto (fremd_vergeben): nirgends.
    - sonst die primaere Website des Kontos (abweichende Schreibweise, www,
      Unterseite; bisheriges Verhalten fuer Einzelkonten).
    - Konto ganz ohne Website: nur neu anlegen, nie eine vorhandene Zeile
      anfassen (sie gehoert jemand anderem oder ist verwaist).
    """
    if user_id is None or not kandidat:
        return None
    eigene = await get_user_site_ids(user_id)
    if kandidat in eigene:
        return kandidat
    # Gehoert die gemessene Website einem anderen Konto, bleibt es bei der Messung.
    # Der Rueckfall auf die primaere Website wuerde sonst die Dienstliste der
    # eigenen Website mit der einer fremden ueberschreiben.
    if await fremd_vergeben(kandidat, user_id, pool):
        return None
    primaer = await get_user_website_site_id(user_id)
    if primaer:
        return primaer
    if eigene:
        return None
    vorhanden = await pool.fetchrow(
        "SELECT id FROM cookie_banner_configs WHERE site_id = $1", kandidat
    )
    return None if vorhanden else kandidat


async def require_site_access(
    site_id: str,
    credentials: HTTPAuthorizationCredentials,
    module: str = 'cookie',
) -> tuple:
    """Auth + Ownership für alles, was an einer fremden site_id nichts zu suchen hat.

    Gibt (user, user_id) zurück oder wirft 401/403. Anders als das Save-Muster in
    `save_banner_config` wird hier NICHT auf die eigene Site zurückgefallen — bei
    Lese-/Export-/Löschzugriffen wäre ein stiller Fallback sinnlos und bei fremder
    site_id schlicht falsch.

    Absichtlich NICHT hier anzuwenden: die Endpunkte, die das ausgelieferte Widget
    ohne Login braucht (`GET /config/{site_id}`, `POST /consent`, `GET /geo-check`,
    `GET /reconsent-check/{site_id}`, `GET /services`), die öffentliche
    Cookie-Richtlinie und `POST /revoke` (Widerruf durch den Website-Besucher).
    """
    user = await get_current_user_required(credentials)
    user_id = await get_user_id_from_token(user)
    await require_module(user, module)

    owned_site_ids = await get_user_site_ids(user_id)
    if site_id not in owned_site_ids:
        # Kein Unterschied zwischen "fremd" und "existiert nicht" — sonst wird die
        # Fehlermeldung zum Site-Scanner.
        logger.warning(f"User {user_id} denied access to site_id '{site_id}'")
        raise HTTPException(status_code=403, detail="Kein Zugriff auf diese Website")

    return user, user_id

async def require_site_access_user(site_id: str, user: dict, module: str = 'cookie') -> Any:
    """Zugehoerigkeitspruefung fuer Routen, die den Nutzer bereits als dict haben.

    Pendant zu `require_site_access`, das die Anmeldedaten selbst aufloest.
    Beides gibt es, weil die Routen historisch in zwei Stilen geschrieben sind;
    ein Stil ohne Pruefung ist kein dritter Stil, sondern ein Loch.
    """
    user_id = user.get("user_id") or user.get("id")
    await require_module(user, module)
    if site_id not in await get_user_site_ids(user_id):
        logger.warning(f"User {user_id} denied access to site_id '{site_id}'")
        raise HTTPException(status_code=403, detail="Kein Zugriff auf diese Website")
    return user_id

# ============================================================================
# Pydantic Models
# ============================================================================

class ConsentCategories(BaseModel):
    necessary: bool = True
    functional: bool = False
    analytics: bool = False
    marketing: bool = False
    # Art. 49 Abs. 1 lit. a DSGVO — gesonderte Einwilligung in die
    # Datenverarbeitung in unsicheren Drittländern. Wird im JSONB-Feld
    # consent_categories mitprotokolliert (kein Schema-Migrationsbedarf).
    third_country_consent: bool = False

class ConsentLog(BaseModel):
    site_id: str = Field(..., min_length=1, max_length=255)
    visitor_id: str = Field(..., min_length=1, max_length=255)
    consent_categories: ConsentCategories
    services_accepted: Optional[List[str]] = []
    language: str = Field(default="de", max_length=10)
    banner_shown: bool = True
    user_agent: Optional[str] = None
    device_fingerprint: Optional[str] = None  # Privacy-friendly alternative to IP

    # ip_address war hier ein Feld, das der Client mitschicken konnte, und
    # log_consent hat es der selbst ermittelten Adresse vorgezogen. Damit
    # bestimmte der Einwilligende, was im Nachweis ueber ihn steht. Das Feld ist
    # entfernt statt stillschweigend ignoriert: wer es weiter schickt, soll
    # nicht glauben, es habe Wirkung. Das ausgelieferte Banner-Skript
    # (widgets/cookie_banner_v2.js) hat es nie geschickt.

    @validator('site_id', 'visitor_id')
    def validate_ids(cls, v):
        if not v or len(v.strip()) == 0:
            raise ValueError('ID cannot be empty')
        return v.strip()

class BannerTexts(BaseModel):
    # Alle Felder optional + extra erlaubt: Der Banner-Text wird je nach
    # Sprache/Scan mit unterschiedlichen Schluesseln gespeichert (z.B.
    # privacy_link/imprint_link statt privacy_policy/imprint, plus Kategorie-
    # Texte analytics/marketing/...). Ein strenges Schema fuehrte dazu, dass
    # jeder erneute Speichern-Vorgang mit HTTP 422 abgewiesen wurde und z.B.
    # Layout-/Positionsaenderungen nie persistiert wurden. Texte sind reine
    # Anzeige-Strings — sie duerfen die Speicherung niemals blockieren.
    title: Optional[str] = ""
    description: Optional[str] = ""
    accept_all: Optional[str] = ""
    reject_all: Optional[str] = ""
    accept_selected: Optional[str] = ""
    settings: Optional[str] = ""
    privacy_policy: Optional[str] = ""
    imprint: Optional[str] = ""

    class Config:
        extra = "allow"

class BannerConfig(BaseModel):
    site_id: str = Field(..., min_length=1, max_length=255)
    layout: str = Field(default="banner_bottom")
    primary_color: str = Field(default="#6366f1")
    accent_color: str = Field(default="#8b5cf6")
    text_color: str = Field(default="#333333")
    bg_color: str = Field(default="#ffffff")
    button_style: str = Field(default="rounded")
    position: str = Field(default="bottom")
    width_mode: str = Field(default="full")
    # WICHTIG: texts als plain dict (NICHT Dict[str, BannerTexts]).
    # Pydantic v2 würde die Werte sonst in BannerTexts-Model-Instanzen wandeln,
    # die json.dumps(config.texts) beim Speichern mit TypeError ("Object of type
    # BannerTexts is not JSON serializable") abbricht → POST /config liefert 500
    # und KEINE Banner-Einstellung (Layout/Position/Texte) wird je persistiert.
    texts: Dict[str, Dict[str, Any]]
    services: List[str] = []
    show_on_pages: Dict[str, Any] = {"all": True, "exclude": []}
    geo_restriction: Dict[str, Any] = {"enabled": False, "countries": []}
    auto_block_scripts: bool = True
    respect_dnt: bool = True
    cookie_lifetime_days: int = 365
    show_branding: bool = True
    custom_logo_url: Optional[str] = None
    consent_mode_enabled: Optional[bool] = True
    gtm_container_id: Optional[str] = None
    privacy_policy_url: Optional[str] = None
    cookie_policy_url: Optional[str] = None
    imprint_url: Optional[str] = None
    # None = Dashboard kennt das Feld nicht oder hat es nicht angefasst: der
    # gespeicherte Wert bleibt (siehe _speichere_banner_erzwingen).
    banner_erzwingen: Optional[bool] = None
    # None = nicht mitgeschickt: das Kennzeichen bleibt, ausser der Designer
    # speichert andere Farben (dann faellt es, siehe save_config).
    farben_automatisch: Optional[bool] = None

    class Config:
        extra = "allow"

class BannerConfigUpdate(BaseModel):
    layout: Optional[str] = None
    primary_color: Optional[str] = None
    accent_color: Optional[str] = None
    text_color: Optional[str] = None
    bg_color: Optional[str] = None
    button_style: Optional[str] = None
    position: Optional[str] = None
    width_mode: Optional[str] = None
    texts: Optional[Dict[str, Dict[str, str]]] = None
    services: Optional[List[str]] = None
    show_on_pages: Optional[Dict[str, Any]] = None
    geo_restriction: Optional[Dict[str, Any]] = None
    auto_block_scripts: Optional[bool] = None
    respect_dnt: Optional[bool] = None
    cookie_lifetime_days: Optional[int] = None
    show_branding: Optional[bool] = None
    custom_logo_url: Optional[str] = None
    banner_erzwingen: Optional[bool] = None
    farben_automatisch: Optional[bool] = None

class ServiceTemplate(BaseModel):
    service_key: str
    name: str
    category: str
    provider: Optional[str] = None
    template: Dict[str, Any]
    plan_required: str = "ai"

class ClientAssignRequest(BaseModel):
    client_name: Optional[str] = Field(None, max_length=255)
    client_email: Optional[str] = Field(None, max_length=255)

class CustomServiceInput(BaseModel):
    """Customer-defined cookie service (Borlabs-style custom cookies)."""
    name: str = Field(..., min_length=1, max_length=255)
    category: str = Field(default="functional", max_length=50)
    provider: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    domains: List[str] = []
    cookies: List[str] = []
    legal_basis: Optional[str] = None
    privacy_url: Optional[str] = None
    cookie_lifetime: Optional[str] = Field(None, max_length=100)

    @validator('category')
    def validate_category(cls, v):
        allowed = {'necessary', 'functional', 'analytics', 'marketing'}
        if v not in allowed:
            raise ValueError(f"category must be one of {allowed}")
        return v

    @validator('domains', 'cookies', pre=True)
    def clean_list(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            v = [v]
        return [str(x).strip() for x in v if str(x).strip()]

# ============================================================================
# Helper Functions
# ============================================================================

def _as_list(val) -> List[str]:
    """Normalize a JSONB column (str or list) into a list of strings."""
    if val is None:
        return []
    if isinstance(val, str):
        try:
            val = json.loads(val)
        except Exception:
            return [val] if val.strip() else []
    if isinstance(val, list):
        return [str(x) for x in val]
    return []

def hash_ip_address(ip: str) -> str:
    """Die IP-Adresse des Besuchers als Hashwert, mit Pfeffer.

    Warum der Pfeffer noetig ist: ein blanker SHA-256 ueber eine IPv4-Adresse
    ist keine Einbahnstrasse. Es gibt rund 4,3 Milliarden Moeglichkeiten, und
    die durchzurechnen kostet auf handelsueblicher Hardware Minuten. Ohne
    Zusatzwert ist der gespeicherte Wert also rueckrechenbar, und wer die
    Datenbank hat, hat damit die Klartext-Adressen.

    Der AVV nannte den Wert bis zum 23.09.2026 einen "gekuerzten Hashwert".
    Er war weder gekuerzt noch anonym. Eine Anlage 2, die eine Massnahme
    beschreibt, die es so nicht gibt, ist schlimmer als gar keine: sie laedt
    dazu ein, sich auf sie zu verlassen.

    Der Pfeffer steht in der Umgebung, nicht in der Datenbank. Wer nur den
    Datenbankabzug hat, kann damit nichts zurueckrechnen.

    **Fail-open mit Warnung, nicht fail-closed.** Ohne gesetzten Pfeffer wird
    weiter protokolliert, nur eben so schwach wie vorher. Der Grund ist die
    Reihenfolge der Schaeden: eine Einwilligung, die mangels Pfeffer gar nicht
    erst festgehalten wird, vernichtet den Nachweis nach Art. 7 Abs. 1 DSGVO
    fuer den Kunden, und zwar sofort und unwiederbringlich. Ein schwacher
    Hashwert ist ein Mangel, ein fehlender Nachweis ist ein Ausfall.

    Aeltere Zeilen lassen sich nicht nachtraeglich umrechnen, die
    Ausgangsadresse liegt nicht mehr vor. Der Wechsel wirkt nur nach vorn.
    """
    if not ip:
        return ""
    pfeffer = os.getenv("COMPLYO_IP_PFEFFER", "").strip()
    if not pfeffer:
        logger.warning(
            "COMPLYO_IP_PFEFFER ist nicht gesetzt. Der Hashwert der IP-Adresse "
            "bleibt rueckrechenbar; Anlage 2.3 des AVV trifft dann nicht zu."
        )
    return hashlib.sha256((pfeffer + ip).encode()).hexdigest()


def truncate_user_agent(ua_string):
    """DSGVO-compliant UA truncation to browser family + major version.
    Returns 'Browser/Version' (e.g. 'Chrome/120') or 'unknown' on no match.
    Priority order: more-specific browsers (Edge/Edg, OPR, CriOS, FxiOS,
    SamsungBrowser, UCBrowser, MSIE/Trident) MUST win over Chrome/Safari
    because Chrome UAs contain 'Safari/' and Edge UAs contain 'Chrome/'.
    We collect all matches then select by priority rank.
    AUDIT-03 — Phase 1, v2.0 milestone.
    """
    if not ua_string:
        return "unknown"
    # Priority list: index 0 = highest priority
    priority = [
        "Edge", "Edg", "OPR", "CriOS", "FxiOS",
        "SamsungBrowser", "UCBrowser", "MSIE", "Trident",
        "Firefox", "Opera", "Chrome", "Safari",
    ]
    pattern = re.compile(
        r'(Edge|Edg|OPR|CriOS|FxiOS|SamsungBrowser|UCBrowser|MSIE|Trident|Chrome|Firefox|Safari|Opera)[\/ ](\d+)'
    )
    matches = pattern.findall(ua_string)
    if not matches:
        return "unknown"
    # Select the match with the highest priority rank
    best = min(matches, key=lambda m: priority.index(m[0]) if m[0] in priority else 99)
    browser = best[0]
    if browser == "Edg":
        browser = "Edge"
    elif browser in ("Trident", "MSIE"):
        browser = "IE"
    return f"{browser}/{best[1]}"


def get_client_ip(request: Request) -> Optional[str]:
    """IP des Besuchers, aber nur aus vertrauenswuerdiger Quelle.

    Hier stand ein blankes X-Forwarded-For. Diesen Header setzt der Client selbst;
    wer ihn faelscht, schreibt sich eine beliebige IP ins Einwilligungsprotokoll,
    und ein Nachweis, der sich faelschen laesst, ist gegenueber der Aufsicht
    keiner. dependencies.get_client_ip glaubt dem Header nur, wenn die Anfrage von
    einem Proxy aus TRUSTED_PROXIES kommt, und meldet eine unbekannte Proxy-IP von
    sich aus im Log.

    Der Rueckgabetyp bleibt Optional[str]: "unknown" wird zu None, damit die
    Aufrufer wie bisher auf den Device-Fingerprint ausweichen statt den Wort-
    laut "unknown" zu hashen.
    """
    ip = _client_ip_geprueft(request)
    return ip if ip and ip != "unknown" else None

async def get_db_connection():
    """Get database connection from app state"""
    global db_pool
    if db_pool is None:
        raise HTTPException(status_code=500, detail="Database not initialized")
    return db_pool


# Offensichtlich unangepasste site_ids: der Platzhalter aus dem Einbau-Snippet
# sowie Werte, die entstehen, wenn ein Plugin/Template die Variable nicht fuellt.
_PLACEHOLDER_SITE_IDS = {
    "site_id_placeholder", "", "null", "undefined", "none",
    "{site_id}", "your-site-id",
}


def reject_placeholder_site_id(site_id: str, request: Optional[Request] = None) -> None:
    """
    Lehnt offensichtlich unangepasste site_ids mit 400 ab.

    Hintergrund: Mindestens ein Kunde hat das Snippet mit 'SITE_ID_PLACEHOLDER'
    installiert — der Config-Endpoint lieferte dafuer 200 mit Default-Config,
    und der Einbaufehler blieb unsichtbar. Das WARN-Log enthaelt den Referer,
    damit der Betreiber den betroffenen Kunden identifizieren kann.
    """
    if (site_id or "").strip().lower() not in _PLACEHOLDER_SITE_IDS:
        return
    referer = "unbekannt"
    if request is not None:
        referer = request.headers.get("referer") or request.headers.get("origin") or "unbekannt"
    logger.warning(
        f"[Cookie-Config] Platzhalter-site_id '{site_id}' abgelehnt — "
        f"Snippet wurde nicht angepasst. Referer: {referer}"
    )
    raise HTTPException(
        status_code=400,
        detail=(
            "Ungueltige site_id: Der Platzhalter aus dem Einbau-Snippet wurde nicht "
            "ersetzt. Bitte data-site-id im <script>-Tag auf die eigene Site-ID "
            "setzen (zu finden im Complyo-Dashboard unter Einbau)."
        ),
    )


def compute_config_hash(services) -> str:
    """
    Stabiler Hash ueber die einwilligungsrelevanten Teile der Banner-Config.

    Bewusst NUR die Services: neue/entfernte Dienste (= Zwecke) erfordern eine
    neue Einwilligung, Design- oder Textaenderungen nicht. Der Hash wird beim
    Config-Save gespeichert und im reconsent-check mit dem Hash verglichen,
    unter dem der Besucher zuletzt eingewilligt hat.

    Die Reihenfolge der Services ist irrelevant (nur der Bestand zaehlt),
    daher werden die Element-Repraesentationen sortiert.
    """
    items = sorted(
        json.dumps(s, sort_keys=True, ensure_ascii=False, default=str)
        for s in (services or [])
    )
    payload = "[" + ",".join(items) + "]"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()

# ============================================================================
# Consent Logging Endpoints
# ============================================================================

class WiderspruchMeldung(BaseModel):
    """Meldung des Widgets: Hosts ohne passenden Dienst im Banner (Stufe 3, E3)."""
    site_id: str = Field(..., min_length=3, max_length=120, pattern=r"^[a-z0-9][a-z0-9-]*$")
    hosts: List[str] = Field(default_factory=list, max_length=30)
    quelle: str = Field("blocker", pattern=r"^(blocker|anlass)$")


@router.post("/api/cookie-compliance/widerspruch", status_code=202,
             dependencies=[Depends(rate_limit("cookie_widerspruch", 10, 60))])
async def widerspruch_melden(meldung: WiderspruchMeldung,
                             db_pool: asyncpg.Pool = Depends(get_db_connection)):
    """Oeffentlich wie /consent (laeuft auf der Kundendomain). Traegt nur Hostnamen,
    keine Besucherdaten. Schreibt nie selbst in den Banner: sie reiht nur eine
    Pruefstufe im Browser ein, die nach derselben Regel ergaenzt wie der Wochenlauf
    (compliance_engine.cookie_pruefstufe.widerspruch)."""
    from compliance_engine import cookie_pruefstufe
    erg = await cookie_pruefstufe.widerspruch(db_pool, meldung.site_id, meldung.hosts, meldung.quelle)
    return {"zustand": erg.get("zustand")}


@router.post("/api/cookie-compliance/consent")
async def log_consent(
    consent: ConsentLog,
    request: Request,
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Log cookie consent decision (DSGVO-compliant)
    
    - Pseudonymizes visitor_id
    - Hashes IP address
    - Stores consent categories & services
    - Auto-expires after 3 years
    """
    try:
        # AUDIT-19: Rate-Limiting (max 100 Consent-Logs/Minute pro Site-ID)
        if not await check_rate_limit(consent.site_id):
            raise HTTPException(status_code=429, detail="Rate limit exceeded: max 100 consents per minute per site")

        # Die IP bestimmt der Server, nicht der Einwilligende. Vorher stand hier
        # `consent.ip_address or ...`: ein Feld aus dem Request-Body, das Vorrang
        # hatte. Ein Nachweis, in den der Betroffene selbst hineinschreibt, ist
        # gegenueber der Aufsicht wertlos.
        ip_address = get_client_ip(request)
        ip_hash = hash_ip_address(ip_address) if ip_address else None
        
        # Ebenso der User-Agent: der Header ist das, was der Server tatsaechlich
        # gesehen hat. consent.user_agent bleibt nur der Rueckfall, wenn kein
        # Header ankommt, statt wie bisher die bevorzugte Quelle zu sein.
        raw_ua = request.headers.get("User-Agent") or consent.user_agent or ""
        user_agent = truncate_user_agent(raw_ua)  # AUDIT-03: DSGVO-compliant truncation
        
        # Konfigurationszeile UND Fassung holen.
        #
        # `revision_id` hiess so, enthielt aber die ID der Konfigurationszeile.
        # Die bleibt gleich, waehrend der Banner sich aendert — zu keiner
        # Einwilligung liess sich damit sagen, welcher Banner dem Besucher
        # vorlag. Art. 7 Abs. 1 DSGVO verlangt genau diesen Nachweis.
        #
        # Die Fassung fuehrt der Trigger `trigger_banner_revision` mit; sie
        # wird ab jetzt in `banner_revision` mitgeschrieben. Die alte Spalte
        # bleibt unveraendert, damit die bereits erfassten Zeilen nicht
        # nachtraeglich etwas anderes bedeuten.
        config_query = """
            SELECT id, revision FROM cookie_banner_configs
            WHERE site_id = $1
        """
        config_row = await db_pool.fetchrow(config_query, consent.site_id)
        revision_id = config_row['id'] if config_row else 1
        # Vorsichtiger Zugriff: das Protokollieren einer Einwilligung ist der
        # empfindlichste Schreibweg im ganzen System. Es darf nicht daran
        # scheitern, dass eine Spalte fehlt — dann lieber ohne Fassung
        # protokollieren als gar nicht.
        banner_revision = (
            config_row["revision"]
            if config_row is not None and "revision" in config_row
            else None
        )
        
        # Insert consent log (with optional device fingerprint as IP alternative)
        insert_query = """
            INSERT INTO cookie_consent_logs (
                site_id, visitor_id, consent_categories, services_accepted,
                ip_address_hash, device_fingerprint, user_agent, revision_id, language,
                banner_shown, banner_revision
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
            RETURNING id, timestamp
        """
        
        # Use device fingerprint if provided, otherwise fall back to IP hash
        device_fp = consent.device_fingerprint if consent.device_fingerprint else None
        
        result = await db_pool.fetchrow(
            insert_query,
            consent.site_id,
            consent.visitor_id,
            json.dumps(consent.consent_categories.dict()),
            json.dumps(consent.services_accepted) if consent.services_accepted else None,
            ip_hash,
            device_fp,
            user_agent,
            revision_id,
            consent.language,
            consent.banner_shown,
            banner_revision
        )
        
        # Update statistics (upsert)
        today = date.today()
        stats_query = """
            INSERT INTO cookie_compliance_stats (
                site_id, date, total_impressions,
                accepted_all, accepted_partial, rejected_all,
                accepted_analytics, accepted_marketing, accepted_functional
            )
            VALUES ($1, $2, 1, $3, $4, $5, $6, $7, $8)
            ON CONFLICT (site_id, date) DO UPDATE SET
                total_impressions = cookie_compliance_stats.total_impressions + 1,
                accepted_all = cookie_compliance_stats.accepted_all + EXCLUDED.accepted_all,
                accepted_partial = cookie_compliance_stats.accepted_partial + EXCLUDED.accepted_partial,
                rejected_all = cookie_compliance_stats.rejected_all + EXCLUDED.rejected_all,
                accepted_analytics = cookie_compliance_stats.accepted_analytics + EXCLUDED.accepted_analytics,
                accepted_marketing = cookie_compliance_stats.accepted_marketing + EXCLUDED.accepted_marketing,
                accepted_functional = cookie_compliance_stats.accepted_functional + EXCLUDED.accepted_functional,
                updated_at = NOW()
        """
        
        # Determine consent type
        categories = consent.consent_categories
        all_accepted = categories.analytics and categories.marketing and categories.functional
        rejected = not (categories.analytics or categories.marketing or categories.functional)
        partial = not all_accepted and not rejected
        
        await db_pool.execute(
            stats_query,
            consent.site_id,
            today,
            1 if all_accepted else 0,
            1 if partial else 0,
            1 if rejected else 0,
            1 if categories.analytics else 0,
            1 if categories.marketing else 0,
            1 if categories.functional else 0
        )

        # Reconsent-Steuerung: Nach der ersten neuen Einwilligung das
        # site-weite requires_reconsent-Flag zuruecksetzen. Besucher, die noch
        # unter einem aelteren Config-Stand eingewilligt haben, faengt weiterhin
        # der Hash-Vergleich im reconsent-check-Endpoint ab.
        # Bewusst ueber eine eigene Connection (acquire), damit der Stats-Upsert
        # oben der einzige direkte Pool-execute dieses Endpoints bleibt.
        try:
            async with db_pool.acquire() as conn:
                await conn.execute(
                    "UPDATE cookie_banner_configs SET requires_reconsent = false "
                    "WHERE site_id = $1 AND requires_reconsent = true",
                    consent.site_id,
                )
        except Exception as reconsent_err:
            # Nicht fatal (z.B. Migration ausstehend) — das Consent-Log selbst
            # ist zu diesem Zeitpunkt bereits erfolgreich gespeichert.
            logger.warning(f"[Consent] requires_reconsent nicht zurueckgesetzt: {reconsent_err}")

        return {
            "success": True,
            "consent_id": result['id'],
            "timestamp": result['timestamp'].isoformat(),
            "message": "Consent logged successfully"
        }
        
    except HTTPException:
        # Eigene HTTPExceptions (z.B. 429 Rate-Limit) unverändert durchreichen —
        # sonst wandelt der Handler unten sie in ein 500 um.
        raise
    except Exception as e:
        print(f"Error logging consent: {e}")
        raise HTTPException(status_code=500, detail="Failed to log consent")

# ============================================================================
# Banner Configuration Endpoints
# ============================================================================

@router.get("/api/cookie-compliance/my-config")
async def get_my_config(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Get the user's existing cookie banner configuration.
    
    WICHTIG: 1 Account = 1 Website!
    Jeder User kann nur EINE Website mit Cookie-Banner absichern.
    
    Returns:
    - has_config: true wenn bereits konfiguriert
    - data: bestehende Config oder null
    """
    try:
        # Authentifizierung
        user = await get_current_user_required(credentials)
        user_id = await get_user_id_from_token(user)
        
        # Hole auch die site_id der registrierten Website
        registered_site_id = await get_user_website_site_id(user_id)
        
        query = """
            SELECT
                id, site_id, user_id,
                layout, primary_color, accent_color, text_color, bg_color,
                button_style, position, width_mode,
                texts, services, show_on_pages, geo_restriction,
                auto_block_scripts, respect_dnt, cookie_lifetime_days,
                show_branding, custom_logo_url,
                consent_mode_enabled, consent_mode_default, gtm_enabled, gtm_container_id,
                privacy_policy_url, cookie_policy_url, imprint_url,
                is_active, created_at, updated_at,
                scan_completed_at, last_scan_url
            FROM cookie_banner_configs
            WHERE user_id = $1 AND is_active = true
            ORDER BY created_at DESC
            LIMIT 1
        """

        row = await db_pool.fetchrow(query, user_id)
        
        if not row:
            # ✅ Verwaiste Config (user_id IS NULL) beanspruchen, falls eine zur
            #    registrierten Website passende Zeile existiert (z.B. durch einen
            #    früheren Scan ohne user_id). Verhindert die Ersteinrichtungs-Schleife.
            if registered_site_id:
                claimed = await db_pool.execute("""
                    UPDATE cookie_banner_configs
                    SET user_id = $1, updated_at = NOW()
                    WHERE site_id = $2 AND user_id IS NULL
                """, user_id, registered_site_id)
                if claimed and claimed != "UPDATE 0":
                    logger.info(f"Claimed orphaned config {registered_site_id} for user {user_id}")
                    row = await db_pool.fetchrow(query, user_id)

            # ✅ Wenn registered_site_id existiert, erstelle automatisch eine Config
            if not row and registered_site_id:
                logger.info(f"Creating default config for site_id: {registered_site_id}")
                
                # Hole die Website-URL
                website_url = await db_pool.fetchval("""
                    SELECT url FROM tracked_websites 
                    WHERE user_id = $1 AND is_primary = TRUE
                    LIMIT 1
                """, user_id)
                
                default_texts = {
                    "de": {
                        "title": "Datenschutz-Präferenz",
                        "description": "Wir benötigen Ihre Einwilligung, bevor Sie unsere Website weiter besuchen können.\n\nWenn Sie unter 16 Jahre alt sind und Ihre Einwilligung zu optionalen Services geben möchten, müssen Sie Ihre Erziehungsberechtigten um Erlaubnis bitten.\n\nWir verwenden Cookies und andere Technologien auf unserer Website. Einige von ihnen sind essenziell, während andere uns helfen, diese Website und Ihre Erfahrung zu verbessern.",
                        "accept_all": "Alle akzeptieren",
                        "reject_all": "Nur essenzielle Cookies akzeptieren",
                        "accept_selected": "Speichern",
                        "settings": "Individuelle Datenschutzeinstellungen",
                        "necessary": "Essenziell",
                        "necessaryDesc": "Essenzielle Services ermöglichen grundlegende Funktionen.",
                        "functional": "Funktional",
                        "functionalDesc": "Funktionale Cookies speichern Ihre Präferenzen.",
                        "analytics": "Statistiken",
                        "analyticsDesc": "Statistik-Cookies helfen uns zu verstehen, wie Besucher interagieren.",
                        "marketing": "Externe Medien",
                        "marketingDesc": "Inhalte von Videoplattformen und Social-Media werden standardmäßig blockiert.",
                        "privacy_link": "Datenschutzerklärung",
                        "imprint_link": "Impressum"
                    }
                }
                
                # Erstelle die Config
                await db_pool.execute("""
                    INSERT INTO cookie_banner_configs (
                        site_id, user_id, layout, primary_color, accent_color,
                        text_color, bg_color, button_style, position, width_mode,
                        texts, services, show_on_pages, geo_restriction,
                        auto_block_scripts, respect_dnt, cookie_lifetime_days,
                        show_branding, is_active, last_scan_url
                    )
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18, $19, $20)
                    ON CONFLICT (site_id) DO NOTHING
                """,
                    registered_site_id,
                    user_id,
                    'box_modal',
                    '#7c3aed',
                    '#8b5cf6',
                    '#333333',
                    '#ffffff',
                    'rounded',
                    'center',
                    'boxed',
                    json.dumps(default_texts),
                    json.dumps([]),
                    json.dumps({"all": True, "exclude": []}),
                    json.dumps({"enabled": False, "countries": []}),
                    True,
                    True,
                    365,
                    True,
                    True,
                    website_url
                )
                
                # Lade die neu erstellte Config
                row = await db_pool.fetchrow(query, user_id)
            
            if not row:
                return {
                    "success": True,
                    "has_config": False,
                    "data": None,
                    "registered_site_id": registered_site_id,
                    "message": "Keine Konfiguration gefunden - bitte zuerst eine Website registrieren"
                }
        
        config = dict(row)
        
        # Parse JSON fields
        if isinstance(config.get('texts'), str):
            config['texts'] = json.loads(config['texts'])
        if isinstance(config.get('services'), str):
            config['services'] = json.loads(config['services'])
        if isinstance(config.get('show_on_pages'), str):
            config['show_on_pages'] = json.loads(config['show_on_pages'])
        if isinstance(config.get('geo_restriction'), str):
            config['geo_restriction'] = json.loads(config['geo_restriction'])
        if isinstance(config.get('consent_mode_default'), str):
            config['consent_mode_default'] = json.loads(config['consent_mode_default'])

        config['scan_completed'] = config.get('scan_completed_at') is not None

        # Das Dashboard zeigt den Schalter "Banner immer anzeigen" mit dem Ist-Wert.
        await _banner_auto_aus_felder(db_pool, config)
        await _markenstil_felder(db_pool, config)
        await _farben_auto_feld(db_pool, config)

        # Convert datetime to ISO string
        for field in ['scan_completed_at', 'created_at', 'updated_at']:
            if config.get(field):
                config[field] = config[field].isoformat()
        
        return {
            "success": True,
            "has_config": True,
            "data": config,
            "registered_site_id": registered_site_id,  # Site-ID der registrierten Website
            "message": "Konfiguration gefunden - 1 Website bereits registriert"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in get_my_config: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


@router.get("/api/cookie-compliance/config/{site_id}")
async def get_banner_config(
    site_id: str,
    request: Request,
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Get cookie banner configuration for a site
    
    Returns complete banner configuration including:
    - Design settings (colors, layout)
    - Texts (multi-language)
    - Active services
    - Advanced settings
    """
    # Unangepasstes Snippet sofort sichtbar machen (400 + WARN mit Referer)
    # statt still eine Default-Config zu liefern. Bewusst VOR dem try-Block:
    # das except unten wandelt HTTPExceptions in 500 um.
    reject_placeholder_site_id(site_id, request)
    try:
        query = """
            SELECT
                id, site_id, user_id,
                layout, primary_color, accent_color, text_color, bg_color,
                button_style, position, width_mode,
                texts, services, show_on_pages, geo_restriction,
                auto_block_scripts, respect_dnt, cookie_lifetime_days,
                show_branding, custom_logo_url,
                consent_mode_enabled, consent_mode_default, gtm_enabled, gtm_container_id,
                privacy_policy_url, cookie_policy_url, imprint_url,
                is_active, created_at, updated_at,
                scan_completed_at, last_scan_url
            FROM cookie_banner_configs
            WHERE site_id = $1 AND is_active = true
        """

        row = await db_pool.fetchrow(query, site_id)
        
        if not row:
            # Return default configuration - OHNE scan_completed
            default_description = """Wir benötigen Ihre Einwilligung, bevor Sie unsere Website weiter besuchen können.

Wenn Sie unter 16 Jahre alt sind und Ihre Einwilligung zu optionalen Services geben möchten, müssen Sie Ihre Erziehungsberechtigten um Erlaubnis bitten.

Wir verwenden Cookies und andere Technologien auf unserer Website. Einige von ihnen sind essenziell, während andere uns helfen, diese Website und Ihre Erfahrung zu verbessern. Personenbezogene Daten können verarbeitet werden (z. B. IP-Adressen), z. B. für personalisierte Anzeigen und Inhalte oder die Messung von Anzeigen und Inhalten. Weitere Informationen über die Verwendung Ihrer Daten finden Sie in unserer Datenschutzerklärung. Es besteht keine Verpflichtung, in die Verarbeitung Ihrer Daten einzuwilligen, um dieses Angebot zu nutzen. Sie können Ihre Auswahl jederzeit unter Einstellungen widerrufen oder anpassen. Bitte beachten Sie, dass aufgrund individueller Einstellungen möglicherweise nicht alle Funktionen der Website verfügbar sind.

Einige Services verarbeiten personenbezogene Daten in den USA. Mit Ihrer Einwilligung zur Nutzung dieser Services willigen Sie auch in die Verarbeitung Ihrer Daten in den USA gemäß Art. 49 (1) lit. a DSGVO ein. Der EuGH stuft die USA als ein Land mit unzureichendem Datenschutz nach EU-Standards ein. Es besteht beispielsweise die Gefahr, dass US-Behörden personenbezogene Daten in Überwachungsprogrammen verarbeiten, ohne dass für Europäerinnen und Europäer eine Klagemöglichkeit besteht."""

            return {
                "success": True,
                "data": {
                    "site_id": site_id,
                    "layout": "banner_bottom",
                    "primary_color": "#6366f1",
                    "accent_color": "#8b5cf6",
                    "text_color": "#333333",
                    "bg_color": "#ffffff",
                    "button_style": "rounded",
                    "position": "bottom",
                    "width_mode": "full",
                    "texts": {
                        "de": {
                            "title": "Datenschutz-Präferenz",
                            "description": default_description,
                            "accept_all": "Alle akzeptieren",
                            "reject_all": "Nur essenzielle Cookies akzeptieren",
                            "accept_selected": "Speichern",
                            "settings": "Individuelle Datenschutzeinstellungen",
                            "necessary": "Essenziell",
                            "necessaryDesc": "Essenzielle Services ermöglichen grundlegende Funktionen und sind für das ordnungsgemäße Funktionieren der Website erforderlich.",
                            "functional": "Funktional",
                            "functionalDesc": "Funktionale Cookies speichern Ihre Präferenzen wie Sprache und Region für ein verbessertes Nutzungserlebnis.",
                            "analytics": "Statistiken",
                            "analyticsDesc": "Statistik-Cookies helfen Webseiten-Besitzern zu verstehen, wie Besucher mit Webseiten interagieren, indem Informationen anonym gesammelt und gemeldet werden.",
                            "marketing": "Externe Medien",
                            "marketingDesc": "Inhalte von Videoplattformen und Social-Media-Plattformen werden standardmäßig blockiert. Wenn externe Services akzeptiert werden, ist für den Zugriff auf diese Inhalte keine manuelle Einwilligung mehr erforderlich.",
                            "privacy_link": "Datenschutzerklärung",
                            "imprint_link": "Impressum"
                        }
                    },
                    "services": [],
                    "show_on_pages": {"all": True, "exclude": []},
                    "geo_restriction": {"enabled": False, "countries": []},
                    "auto_block_scripts": True,
                    "respect_dnt": True,
                    "cookie_lifetime_days": 365,
                    "show_branding": True,
                    "custom_logo_url": None,
                    "consent_mode_enabled": True,
                    "consent_mode_default": {
                        "ad_storage": "denied",
                        "analytics_storage": "denied",
                        "ad_user_data": "denied",
                        "ad_personalization": "denied"
                    },
                    "gtm_enabled": False,
                    "gtm_container_id": None,
                    "privacy_policy_url": None,
                    "cookie_policy_url": public_cookie_policy_url(site_id),
                    "imprint_url": None,
                    "revision": 1,
                    "is_active": False,  # ✅ FIX: Default ist FALSE - Banner nur zeigen wenn im Backend konfiguriert!
                    "scan_completed": False,
                    "scan_completed_at": None,
                    "last_scan_url": None,
                    "banner_erzwingen": False,
                    "banner_auto_aus_erlaubt": False
                },
                "message": "Default configuration - no banner configured yet"
            }
        
        # Convert row to dict and parse JSON fields
        config = dict(row)
        
        # Parse JSONB fields if they are strings
        if isinstance(config.get('texts'), str):
            config['texts'] = json.loads(config['texts'])
        if isinstance(config.get('services'), str):
            config['services'] = json.loads(config['services'])
        if isinstance(config.get('show_on_pages'), str):
            config['show_on_pages'] = json.loads(config['show_on_pages'])
        if isinstance(config.get('geo_restriction'), str):
            config['geo_restriction'] = json.loads(config['geo_restriction'])
        if isinstance(config.get('consent_mode_default'), str):
            config['consent_mode_default'] = json.loads(config['consent_mode_default'])

        # ✅ Füge scan_completed Status hinzu
        config['scan_completed'] = config.get('scan_completed_at') is not None

        # Darf das Widget den Banner weglassen, wenn die Seite selbst nichts zeigt?
        await _banner_auto_aus_felder(db_pool, config)
        await _markenstil_felder(db_pool, config)
        await _farben_auto_feld(db_pool, config)

        # "Über Cookies"-Link: Wenn der Kunde keine eigene Cookie-Richtlinie-URL
        # gesetzt hat, auf die von Complyo gehostete öffentliche Seite zeigen.
        if not config.get('cookie_policy_url'):
            config['cookie_policy_url'] = public_cookie_policy_url(site_id)

        # Convert datetime to ISO string
        if config.get('scan_completed_at'):
            config['scan_completed_at'] = config['scan_completed_at'].isoformat()
        if config.get('created_at'):
            config['created_at'] = config['created_at'].isoformat()
        if config.get('updated_at'):
            config['updated_at'] = config['updated_at'].isoformat()

        # 🔒 Laufzeit-Lizenzprüfung: Wurde die Website im Dashboard entfernt,
        # signalisiert license_active=false → der Banner zeigt einen Hinweis
        # statt zu funktionieren (Anti-Missbrauch gegen optimieren+löschen).
        from license_check import evaluate_license
        _license = await evaluate_license(db_pool, site_id, request)
        config['license_active'] = _license['active']
        config['license'] = _license

        return {
            "success": True,
            "data": config
        }
        
    except Exception as e:
        print(f"Error getting banner config: {e}")
        raise HTTPException(status_code=500, detail="Failed to get configuration")

class ExtractColorsRequest(BaseModel):
    url: str = Field(..., description="URL der Website, deren Markenfarben ausgelesen werden sollen")


@router.post("/api/cookie-compliance/extract-colors")
async def extract_colors(
    payload: ExtractColorsRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """
    Liest die dominanten Markenfarben einer Website live aus und gibt sie als
    Banner-Vorschlag zurück — OHNE die Konfiguration zu speichern. Der Nutzer
    übernimmt die Farben im Designer und speichert sie erst bewusst.

    Spiegelt das Scraping-Pattern aus website_routes.py (Erstanlage einer Site).
    """
    # Auth + Modul-Check: nur zahlende Cookie-Kunden dürfen scrapen. Eine
    # Zugehoerigkeitspruefung gibt es hier bewusst nicht — die Route liest eine
    # beliebige oeffentliche Adresse aus (Farbvorschlag vor der Erstanlage), es
    # gibt keine fremden Daten zu erreichen. Der SSRF-Schutz steht unten.
    user = await get_current_user_required(credentials)
    await require_module(user, 'cookie')

    try:
        from website_crawler import WebsiteCrawler
        from bs4 import BeautifulSoup
        from ssrf_protection import validate_url, SSRFError
        import aiohttp

        crawl_url = payload.url if payload.url.startswith('http') else f'https://{payload.url}'
        try:
            crawl_url = validate_url(crawl_url)
        except SSRFError:
            raise HTTPException(status_code=400, detail="URL ist nicht erlaubt (SSRF-Schutz).")

        timeout = aiohttp.ClientTimeout(total=10)
        async with sichere_session(timeout=timeout) as session:
            async with session.get(
                crawl_url,
                headers={'User-Agent': 'Mozilla/5.0 (compatible; ComplyoBot/1.0)'},
                allow_redirects=True
            ) as resp:
                if resp.status != 200:
                    raise HTTPException(
                        status_code=502,
                        detail=f"Website nicht erreichbar (HTTP {resp.status})."
                    )
                html = await resp.text()

        # Erst die gerenderte Seite: was der Besucher sieht (Knoepfe, Kopf,
        # Flaechen), nicht was im CSS am haeufigsten steht. Faellt der Browser
        # aus, bleibt der Quelltext-Extraktor darunter der Rueckfall.
        from compliance_engine.markenfarben_gerendert import markenfarben_gerendert
        gerendert = await markenfarben_gerendert(crawl_url)
        if gerendert and gerendert.get('scraped'):
            vorschlag = farbvorschlag(gerendert)
            logger.info(f"✅ Farben gerendert fuer {payload.url}: {gerendert['primary_color']} / {gerendert['accent_color']}")
            return {
                "success": True,
                "scraped": True,
                "quelle": "gerendert",
                "colors": vorschlag['farben'],
                "angepasst": vorschlag['angepasst'],
                "candidates": gerendert.get('raw_candidates', []),
                "rollen": gerendert.get('rollen', {}),
            }

        soup = BeautifulSoup(html, 'lxml')
        # Externe Stylesheets mitlesen: bei CMS-Seiten stehen die Markenfarben
        # als CSS-Variablen im Stylesheet, nicht im HTML. Dieselbe Quelle wie
        # beim Cookie-Scan, damit Knopf und Scan dasselbe Ergebnis liefern.
        try:
            external_css = await cookie_scanner._fetch_stylesheet_css(soup, crawl_url)
        except Exception as e:
            logger.warning(f"Stylesheets fuer Farbvorschlag nicht lesbar ({payload.url}): {e}")
            external_css = ''
        colors = WebsiteCrawler().extract_brand_colors(soup, html + '\n' + external_css)
        vorschlag = farbvorschlag(colors)

        if not colors.get('scraped'):
            return {
                "success": True,
                "scraped": False,
                "message": "Keine eindeutigen Markenfarben gefunden, Standardvorschlag beibehalten.",
                "colors": vorschlag['farben'],
                "angepasst": [],
            }

        logger.info(f"✅ Farben live gescrapt für {payload.url}: {colors['primary_color']} / {colors['accent_color']}")
        return {
            "success": True,
            "scraped": True,
            "quelle": "quelltext",
            # Lesbar gemacht wie beim Scan: zu helle Knopffarben abgedunkelt,
            # Anpassungen ausgewiesen (Designer zeigt sie an).
            "colors": vorschlag['farben'],
            "angepasst": vorschlag['angepasst'],
            "candidates": colors.get('raw_candidates', []),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.warning(f"Live-Farb-Scraping fehlgeschlagen für {payload.url}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Farben konnten nicht ausgelesen werden")


@router.post("/api/cookie-compliance/config")
async def create_or_update_config(
    config: BannerConfig,
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Create or update cookie banner configuration
    
    Requires authentication (user_id from session)
    Requires 'cookie' module to be active
    """
    try:
        # Authentifizierung
        user = await get_current_user_required(credentials)
        user_id = await get_user_id_from_token(user)
        
        # Modul-Check: User muss Cookie-Modul gebucht haben
        await require_module(user, 'cookie')
        
        # Ownership-Prüfung (Multi-Site-fähig): Die site_id muss dem User gehören.
        # Agentur/Expert verwalten mehrere Websites — daher NICHT auf die einzelne
        # primäre Website zwingen, sondern gegen ALLE Sites des Users prüfen.
        # Schützt zugleich vor Cross-Tenant-Writes auf fremde site_ids.
        owned_site_ids = await get_user_site_ids(user_id)
        if config.site_id not in owned_site_ids:
            # Gehoert die Konfiguration einem anderen Konto, wird nichts gespeichert,
            # auch nicht ersatzweise an der eigenen Website: der Rueckfall wuerde die
            # eigene Konfiguration mit Einstellungen ueberschreiben, die fuer eine
            # andere Website gedacht waren. Bis zum 11.11.2026 kam ein Konto ganz
            # ohne Website hier sogar ungeprueft durch (`owned_site_ids and ...`)
            # und konnte den Banner jeder fremden Site umschreiben.
            # Ein Konto ohne jede Website darf nur neu anlegen: eine vorhandene Zeile
            # ist dann entweder fremd oder verwaist, in beiden Faellen nicht seine.
            zeile = await db_pool.fetchrow(
                "SELECT user_id FROM cookie_banner_configs WHERE site_id = $1", config.site_id
            )
            if zeile and (zeile['user_id'] is not None or not owned_site_ids):
                logger.warning(f"User {user_id} denied saving foreign site_id '{config.site_id}'")
                raise HTTPException(status_code=403, detail="Kein Zugriff auf diese Website")
            if owned_site_ids:
                fallback = await get_user_website_site_id(user_id) or next(iter(owned_site_ids))
                logger.warning(
                    f"User {user_id} tried to configure foreign site_id '{config.site_id}'. "
                    f"Falling back to '{fallback}'."
                )
                config.site_id = fallback
        
        # Reconsent-Steuerung: Hash der einwilligungsrelevanten Config (Services).
        # Aendert sich der Hash gegenueber dem gespeicherten Stand, muessen die
        # Besucher neu einwilligen (requires_reconsent = true). Zurueckgesetzt
        # wird das Flag in log_consent nach der ersten neuen Einwilligung;
        # Besucher mit altem Stand faengt weiterhin der Hash-Vergleich im
        # reconsent-check-Endpoint ab.
        new_config_hash = compute_config_hash(config.services)

        async def _persist_config_hash():
            try:
                await db_pool.execute(
                    """
                    UPDATE cookie_banner_configs SET
                        requires_reconsent = CASE
                            WHEN config_hash IS NOT NULL
                                 AND config_hash IS DISTINCT FROM $2
                            THEN true ELSE requires_reconsent END,
                        config_hash = $2
                    WHERE site_id = $1
                    """,
                    config.site_id, new_config_hash,
                )
            except Exception as hash_err:
                # Nicht fatal: Fehlt die Spalte requires_reconsent noch
                # (Migration ausstehend), soll der Config-Save trotzdem
                # funktionieren — dann wenigstens den Hash aktualisieren.
                logger.warning(
                    f"[Cookie-Config] requires_reconsent nicht aktualisiert "
                    f"({hash_err}) — versuche nur config_hash."
                )
                try:
                    await db_pool.execute(
                        "UPDATE cookie_banner_configs SET config_hash = $2 WHERE site_id = $1",
                        config.site_id, new_config_hash,
                    )
                except Exception as hash_err2:
                    logger.warning(f"[Cookie-Config] config_hash nicht aktualisiert: {hash_err2}")

        # Check if config exists
        check_query = ("SELECT id, custom_logo_url, primary_color, accent_color, text_color, bg_color "
                       "FROM cookie_banner_configs WHERE site_id = $1")
        existing = await db_pool.fetchrow(check_query, config.site_id)

        # Logo: None heisst "nicht mitgeschickt" und aendert nichts (sonst loescht
        # jedes Speichern aus einem Dashboard ohne dieses Feld das erkannte Logo),
        # "" entfernt es, alles andere muss eine http(s)-Adresse sein.
        from compliance_engine.logo_erkennung import bereinige_eingabe
        logo_eingabe = bereinige_eingabe(config.custom_logo_url)
        if logo_eingabe is None:
            config.custom_logo_url = existing.get('custom_logo_url') if existing else None
        else:
            config.custom_logo_url = logo_eingabe or None

        if existing:
            # Update existing
            update_query = """
                UPDATE cookie_banner_configs SET
                    layout = $2, primary_color = $3, accent_color = $4,
                    text_color = $5, bg_color = $6, button_style = $7,
                    position = $8, width_mode = $9, texts = $10,
                    services = $11, show_on_pages = $12, geo_restriction = $13,
                    auto_block_scripts = $14, respect_dnt = $15,
                    cookie_lifetime_days = $16, show_branding = $17,
                    custom_logo_url = $18,
                    consent_mode_enabled = $19, gtm_container_id = $20,
                    privacy_policy_url = $21, cookie_policy_url = $22, imprint_url = $23,
                    user_id = COALESCE(user_id, $24),
                    updated_at = NOW()
                WHERE site_id = $1
                RETURNING id, revision
            """

            result = await db_pool.fetchrow(
                update_query,
                config.site_id,
                config.layout,
                config.primary_color,
                config.accent_color,
                config.text_color,
                config.bg_color,
                config.button_style,
                config.position,
                config.width_mode,
                json.dumps(config.texts),
                json.dumps(config.services),
                json.dumps(config.show_on_pages),
                json.dumps(config.geo_restriction),
                config.auto_block_scripts,
                config.respect_dnt,
                config.cookie_lifetime_days,
                config.show_branding,
                config.custom_logo_url,
                config.consent_mode_enabled,
                config.gtm_container_id,
                config.privacy_policy_url,
                config.cookie_policy_url,
                config.imprint_url,
                user_id
            )

            # Reconsent-Hash nach dem eigentlichen Update pflegen (siehe oben)
            await _persist_config_hash()
            await _speichere_banner_erzwingen(db_pool, config.site_id, config.banner_erzwingen)
            # Farben: wer im Designer andere Farben speichert, hat sie gewaehlt, ab
            # dann folgt die Konfiguration der Website nicht mehr. Eine ausdrueckliche
            # Angabe des Dashboards (Schalter) gewinnt.
            from compliance_engine.farben_nachziehen import (
                FELDER as _FARBFELDER, kennzeichen_nach_speichern, setze_automatisch)
            try:
                _gespeichert = await db_pool.fetchval(
                    "SELECT farben_automatisch FROM cookie_banner_configs WHERE site_id = $1",
                    config.site_id)
            except Exception:
                _gespeichert = None
            _neu = kennzeichen_nach_speichern(
                _gespeichert, config.farben_automatisch,
                any(str(existing.get(f) or '').lower() != str(getattr(config, f) or '').lower()
                    for f in _FARBFELDER))
            await setze_automatisch(db_pool, config.site_id, _neu)

            return {
                "success": True,
                "message": "Configuration updated",
                "config_id": result['id'],
                "revision": result['revision']
            }
        else:
            # Create new
            insert_query = """
                INSERT INTO cookie_banner_configs (
                    site_id, user_id, layout, primary_color, accent_color,
                    text_color, bg_color, button_style, position, width_mode,
                    texts, services, show_on_pages, geo_restriction,
                    auto_block_scripts, respect_dnt, cookie_lifetime_days,
                    show_branding, custom_logo_url,
                    consent_mode_enabled, gtm_container_id,
                    privacy_policy_url, cookie_policy_url, imprint_url
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18, $19, $20, $21, $22, $23, $24)
                RETURNING id, revision
            """

            result = await db_pool.fetchrow(
                insert_query,
                config.site_id,
                user_id,
                config.layout,
                config.primary_color,
                config.accent_color,
                config.text_color,
                config.bg_color,
                config.button_style,
                config.position,
                config.width_mode,
                json.dumps(config.texts),
                json.dumps(config.services),
                json.dumps(config.show_on_pages),
                json.dumps(config.geo_restriction),
                config.auto_block_scripts,
                config.respect_dnt,
                config.cookie_lifetime_days,
                config.show_branding,
                config.custom_logo_url,
                config.consent_mode_enabled,
                config.gtm_container_id,
                config.privacy_policy_url,
                config.cookie_policy_url,
                config.imprint_url
            )
            
            # Erst-Save: Hash setzen (config_hash war NULL → kein Reconsent)
            await _persist_config_hash()
            await _speichere_banner_erzwingen(db_pool, config.site_id, config.banner_erzwingen)
            # Neu angelegt aus dem Designer: die Farben sind gewaehlt (Kennzeichen aus),
            # ausser das Dashboard schaltet "folgt der Website" ausdruecklich ein.
            from compliance_engine.farben_nachziehen import setze_automatisch as _setze_auto
            await _setze_auto(db_pool, config.site_id, config.farben_automatisch)

            return {
                "success": True,
                "message": "Configuration created",
                "config_id": result['id'],
                "revision": result['revision']
            }
        
    except HTTPException:
        # 401/403 sind Antworten, keine Stoerung. Ohne diese Zeile wurde jede
        # Ablehnung zu einem 500 "Failed to save configuration".
        raise
    except Exception as e:
        print(f"Error saving banner config: {e}")
        raise HTTPException(status_code=500, detail="Failed to save configuration")

@router.patch("/api/cookie-compliance/config/{site_id}")
async def update_config_partial(
    site_id: str,
    updates: BannerConfigUpdate,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Partially update banner configuration
    
    Requires authentication - validates that site_id belongs to user
    Requires 'cookie' module to be active
    """
    try:
        # Authentifizierung
        user = await get_current_user_required(credentials)
        user_id = await get_user_id_from_token(user)
        
        # Modul-Check: User muss Cookie-Modul gebucht haben
        await require_module(user, 'cookie')
        
        # Zugehoerigkeit ueber ALLE Websites des Kontos. Die alte Pruefung
        # verglich nur mit der primaeren Website und liess durch, wenn gar
        # keine registriert war (`registered_site_id and ...`) — ein frisches
        # Konto konnte damit den Banner jeder fremden Site umschreiben.
        if site_id not in await get_user_site_ids(user_id):
            raise HTTPException(
                status_code=403,
                detail="Kein Zugriff auf diese Website"
            )
        # Build dynamic update query
        update_fields = []
        values = [site_id]
        param_idx = 2
        
        for field, value in updates.dict(exclude_unset=True).items():
            # Kennzeichen "Farben folgen der Website" getrennt und fehlertolerant
            # schreiben (siehe unten), nie als Spalte im grossen UPDATE.
            if field == "farben_automatisch":
                continue
            if value is not None:
                if isinstance(value, (dict, list)):
                    update_fields.append(f"{field} = ${param_idx}::jsonb")
                    values.append(json.dumps(value))
                else:
                    update_fields.append(f"{field} = ${param_idx}")
                    values.append(value)
                param_idx += 1
        
        if not update_fields and updates.farben_automatisch is None:
            raise HTTPException(status_code=400, detail="No fields to update")

        if update_fields:
            update_query = f"""
                UPDATE cookie_banner_configs SET
                    {', '.join(update_fields)},
                    updated_at = NOW()
                WHERE site_id = $1
                RETURNING id, revision
            """
            result = await db_pool.fetchrow(update_query, *values)
        else:
            # Nur das Kennzeichen: nichts am Banner ist zu aendern.
            result = await db_pool.fetchrow(
                "SELECT id, revision FROM cookie_banner_configs WHERE site_id = $1", site_id)

        if not result:
            raise HTTPException(status_code=404, detail="Configuration not found")

        # Farben von Hand geaendert: ab dann folgt die Konfiguration der Website nicht
        # mehr. Eine ausdrueckliche Angabe (Schalter im Dashboard) gewinnt.
        from compliance_engine.farben_nachziehen import (
            FELDER as _FARBFELDER, kennzeichen_nach_speichern, setze_automatisch)
        try:
            _gespeichert = await db_pool.fetchval(
                "SELECT farben_automatisch FROM cookie_banner_configs WHERE site_id = $1", site_id)
        except Exception:
            _gespeichert = None
        await setze_automatisch(db_pool, site_id, kennzeichen_nach_speichern(
            _gespeichert, updates.farben_automatisch,
            any(getattr(updates, f, None) is not None for f in _FARBFELDER)))
        
        return {
            "success": True,
            "message": "Configuration updated",
            "config_id": result['id'],
            "revision": result['revision']
        }
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error updating config: {e}")
        raise HTTPException(status_code=500, detail="Failed to update")

# ============================================================================
# Service Templates Endpoints
# ============================================================================

@router.get("/api/cookie-compliance/services")
async def get_available_services(
    category: Optional[str] = None,
    plan: Optional[str] = None,
    site_id: Optional[str] = None,
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Get available cookie service templates

    Query params:
    - category: Filter by category (analytics, marketing, functional, necessary)
    - plan: Filter by required plan (ai, expert)
    - site_id: If given, the site's custom services are appended (is_custom=true)
    """
    try:
        query = """
            SELECT 
                id, service_key, name, category, provider,
                description, cookies, template, plan_required, is_active,
                created_at, updated_at, privacy_url,
                provider_address, provider_privacy_url, provider_cookie_url, provider_description
            FROM cookie_services
            WHERE is_active = true
        """
        
        params = []
        if category:
            query += f" AND category = ${len(params) + 1}"
            params.append(category)
        
        if plan:
            # Include services for this plan and lower
            if plan == "expert":
                query += " AND plan_required IN ('ai', 'expert')"
            else:
                query += f" AND plan_required = ${len(params) + 1}"
                params.append(plan)
        
        query += " ORDER BY category, name"
        
        rows = await db_pool.fetch(query, *params)

        services = [dict(row) for row in rows]

        # Append the site's custom services (shaped like catalogue rows).
        # Wrapped defensively so a missing table never breaks the catalogue.
        if site_id:
            try:
                custom_rows = await db_pool.fetch(
                    """
                    SELECT service_key, name, category, provider, description,
                           domains, cookies, legal_basis, privacy_url, cookie_lifetime
                    FROM cookie_custom_services
                    WHERE site_id = $1 AND is_active = true
                    ORDER BY category, name
                    """,
                    site_id,
                )
                for cr in custom_rows:
                    cr = dict(cr)
                    if category and cr['category'] != category:
                        continue
                    domains = _as_list(cr.get('domains'))
                    cookies = _as_list(cr.get('cookies'))
                    services.append({
                        "id": None,
                        "service_key": cr['service_key'],
                        "name": cr['name'],
                        "category": cr['category'],
                        "provider": cr.get('provider'),
                        "description": cr.get('description'),
                        "cookies": cookies,
                        "template": {
                            "id": cr['service_key'],
                            "name": cr['name'],
                            "category": cr['category'],
                            "domains": domains,
                            "cookies": cookies,
                            "legal_basis": cr.get('legal_basis'),
                            "privacy_policy_url": cr.get('privacy_url'),
                            "cookie_lifetime": cr.get('cookie_lifetime'),
                        },
                        "plan_required": "ai",
                        "is_active": True,
                        "privacy_url": cr.get('privacy_url'),
                        "is_custom": True,
                    })
            except Exception as ce:
                logger.warning(f"Custom services unavailable for {site_id}: {ce}")

        # Drittland-Flag pro Service (Art. 49) anhängen — für Banner-Anzeige
        # und Content-Blocker-Gating.
        services = [_enrich_third_country(s) for s in services]

        # Group by category
        grouped = {}
        for service in services:
            cat = service['category']
            if cat not in grouped:
                grouped[cat] = []
            grouped[cat].append(service)

        return {
            "success": True,
            "total": len(services),
            "services": services,
            "grouped": grouped
        }

    except Exception as e:
        print(f"Error getting services: {e}")
        raise HTTPException(status_code=500, detail="Failed to get services")

@router.get("/api/cookie-compliance/services/{service_key}")
async def get_service_detail(
    service_key: str,
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Get detailed information about a specific service
    """
    try:
        query = """
            SELECT 
                id, service_key, name, category, provider,
                template, plan_required, is_active,
                created_at, updated_at
            FROM cookie_services
            WHERE service_key = $1 AND is_active = true
        """
        
        row = await db_pool.fetchrow(query, service_key)
        
        if not row:
            raise HTTPException(status_code=404, detail="Service not found")
        
        return {
            "success": True,
            "data": dict(row)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error getting service: {e}")
        raise HTTPException(status_code=500, detail="Failed to get service")

# ============================================================================
# Custom Services Endpoints (kundeneigene Dienst-Definitionen)
# ============================================================================

def _slugify(name: str) -> str:
    slug = re.sub(r'[^a-z0-9]+', '_', (name or '').lower()).strip('_')
    return slug or 'service'

@router.get("/api/cookie-compliance/custom-services/{site_id}")
async def list_custom_services(
    site_id: str,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """List the site's custom service definitions."""
    user = await get_current_user_required(credentials)
    # Zugehoerigkeit, nicht nur Anmeldung: bis zum 10.09.2026 genuegte ein
    # beliebiges Konto mit gebuchtem Cookie-Modul, um die eigenen Dienste
    # FREMDER Websites zu lesen, anzulegen, zu aendern und zu loeschen.
    await require_site_access(site_id, credentials)
    try:
        rows = await db_pool.fetch(
            """
            SELECT service_key, name, category, provider, description,
                   domains, cookies, legal_basis, privacy_url, cookie_lifetime,
                   is_active, created_at, updated_at
            FROM cookie_custom_services
            WHERE site_id = $1
            ORDER BY category, name
            """,
            site_id,
        )
        data = []
        for r in rows:
            r = dict(r)
            r['domains'] = _as_list(r.get('domains'))
            r['cookies'] = _as_list(r.get('cookies'))
            data.append(r)
        return {"success": True, "total": len(data), "data": data}
    except asyncpg.UndefinedTableError:
        return {"success": True, "total": 0, "data": []}
    except Exception as e:
        logger.error(f"Error listing custom services: {e}")
        raise HTTPException(status_code=500, detail="Failed to list custom services")

@router.post("/api/cookie-compliance/custom-services/{site_id}")
async def create_custom_service(
    site_id: str,
    payload: CustomServiceInput,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """Create a custom service for a site. service_key is derived from the name."""
    user = await get_current_user_required(credentials)
    # Zugehoerigkeit, nicht nur Anmeldung: bis zum 10.09.2026 genuegte ein
    # beliebiges Konto mit gebuchtem Cookie-Modul, um die eigenen Dienste
    # FREMDER Websites zu lesen, anzulegen, zu aendern und zu loeschen.
    await require_site_access(site_id, credentials)
    try:
        user_id = None
        try:
            user_id = await get_user_id_from_token(user)
        except Exception:
            pass

        base_key = f"custom_{_slugify(payload.name)}"
        # Ensure uniqueness within the site
        existing = await db_pool.fetch(
            "SELECT service_key FROM cookie_custom_services WHERE site_id = $1 AND service_key LIKE $2",
            site_id, base_key + '%',
        )
        existing_keys = {r['service_key'] for r in existing}
        service_key = base_key
        i = 2
        while service_key in existing_keys:
            service_key = f"{base_key}_{i}"
            i += 1

        row = await db_pool.fetchrow(
            """
            INSERT INTO cookie_custom_services
                (site_id, user_id, service_key, name, category, provider, description,
                 domains, cookies, legal_basis, privacy_url, cookie_lifetime)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8::jsonb,$9::jsonb,$10,$11,$12)
            RETURNING service_key
            """,
            site_id, user_id, service_key, payload.name, payload.category,
            payload.provider, payload.description,
            json.dumps(payload.domains), json.dumps(payload.cookies),
            payload.legal_basis, payload.privacy_url, payload.cookie_lifetime,
        )
        return {"success": True, "service_key": row['service_key']}
    except asyncpg.UndefinedTableError:
        raise HTTPException(status_code=503, detail="Custom-Services-Tabelle noch nicht eingerichtet.")
    except Exception as e:
        logger.error(f"Error creating custom service: {e}")
        raise HTTPException(status_code=500, detail="Failed to create custom service")

@router.put("/api/cookie-compliance/custom-services/{site_id}/{service_key}")
async def update_custom_service(
    site_id: str,
    service_key: str,
    payload: CustomServiceInput,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """Update an existing custom service."""
    user = await get_current_user_required(credentials)
    # Zugehoerigkeit, nicht nur Anmeldung: bis zum 10.09.2026 genuegte ein
    # beliebiges Konto mit gebuchtem Cookie-Modul, um die eigenen Dienste
    # FREMDER Websites zu lesen, anzulegen, zu aendern und zu loeschen.
    await require_site_access(site_id, credentials)
    try:
        result = await db_pool.execute(
            """
            UPDATE cookie_custom_services
            SET name=$3, category=$4, provider=$5, description=$6,
                domains=$7::jsonb, cookies=$8::jsonb, legal_basis=$9,
                privacy_url=$10, cookie_lifetime=$11, updated_at=now()
            WHERE site_id=$1 AND service_key=$2
            """,
            site_id, service_key, payload.name, payload.category, payload.provider,
            payload.description, json.dumps(payload.domains), json.dumps(payload.cookies),
            payload.legal_basis, payload.privacy_url, payload.cookie_lifetime,
        )
        if result.endswith('0'):
            raise HTTPException(status_code=404, detail="Custom service not found")
        return {"success": True, "service_key": service_key}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating custom service: {e}")
        raise HTTPException(status_code=500, detail="Failed to update custom service")

@router.delete("/api/cookie-compliance/custom-services/{site_id}/{service_key}")
async def delete_custom_service(
    site_id: str,
    service_key: str,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """Delete a custom service."""
    user = await get_current_user_required(credentials)
    # Zugehoerigkeit, nicht nur Anmeldung: bis zum 10.09.2026 genuegte ein
    # beliebiges Konto mit gebuchtem Cookie-Modul, um die eigenen Dienste
    # FREMDER Websites zu lesen, anzulegen, zu aendern und zu loeschen.
    await require_site_access(site_id, credentials)
    try:
        result = await db_pool.execute(
            "DELETE FROM cookie_custom_services WHERE site_id=$1 AND service_key=$2",
            site_id, service_key,
        )
        if result.endswith('0'):
            raise HTTPException(status_code=404, detail="Custom service not found")
        return {"success": True}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting custom service: {e}")
        raise HTTPException(status_code=500, detail="Failed to delete custom service")

# ============================================================================
# Statistics Endpoints
# ============================================================================

@router.get("/api/cookie-compliance/stats/{site_id}")
async def get_site_statistics(
    site_id: str,
    days: int = 30,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Get consent statistics for a site
    
    Query params:
    - days: Number of days to include (default 30)
    """
    await require_site_access(site_id, credentials)
    try:
        days = max(1, min(days, 365))
        stats_query = """
            SELECT 
                date, total_impressions,
                accepted_all, accepted_partial, rejected_all,
                accepted_analytics, accepted_marketing, accepted_functional
            FROM cookie_compliance_stats
            WHERE site_id = $1 
                AND date >= CURRENT_DATE - ($2 * INTERVAL '1 day')
            ORDER BY date DESC
        """
        
        rows = await db_pool.fetch(stats_query, site_id, days)
        
        daily_stats = [dict(row) for row in rows]
        
        # Calculate totals
        total_impressions = sum(s['total_impressions'] for s in daily_stats)
        total_accepted_all = sum(s['accepted_all'] for s in daily_stats)
        total_accepted_partial = sum(s['accepted_partial'] for s in daily_stats)
        total_rejected_all = sum(s['rejected_all'] for s in daily_stats)
        
        # Calculate rates
        acceptance_rate = (total_accepted_all / total_impressions * 100) if total_impressions > 0 else 0
        partial_rate = (total_accepted_partial / total_impressions * 100) if total_impressions > 0 else 0
        rejection_rate = (total_rejected_all / total_impressions * 100) if total_impressions > 0 else 0
        
        # Category stats
        total_analytics = sum(s['accepted_analytics'] for s in daily_stats)
        total_marketing = sum(s['accepted_marketing'] for s in daily_stats)
        total_functional = sum(s['accepted_functional'] for s in daily_stats)
        
        analytics_rate = (total_analytics / total_impressions * 100) if total_impressions > 0 else 0
        marketing_rate = (total_marketing / total_impressions * 100) if total_impressions > 0 else 0
        functional_rate = (total_functional / total_impressions * 100) if total_impressions > 0 else 0
        
        return {
            "success": True,
            "site_id": site_id,
            "period_days": days,
            "summary": {
                "total_impressions": total_impressions,
                "accepted_all": total_accepted_all,
                "accepted_partial": total_accepted_partial,
                "rejected_all": total_rejected_all,
                "acceptance_rate": round(acceptance_rate, 2),
                "partial_rate": round(partial_rate, 2),
                "rejection_rate": round(rejection_rate, 2)
            },
            "categories": {
                "analytics": {
                    "total": total_analytics,
                    "rate": round(analytics_rate, 2)
                },
                "marketing": {
                    "total": total_marketing,
                    "rate": round(marketing_rate, 2)
                },
                "functional": {
                    "total": total_functional,
                    "rate": round(functional_rate, 2)
                }
            },
            "daily_stats": daily_stats
        }
        
    except Exception as e:
        print(f"Error getting statistics: {e}")
        raise HTTPException(status_code=500, detail="Failed to get statistics")

@router.get("/api/cookie-compliance/consents/{site_id}")
async def get_consent_logs(
    site_id: str,
    limit: int = 100,
    offset: int = 0,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Get consent logs for a site (for DSGVO documentation)

    Authentifiziert + Ownership: Consent-Protokolle sind personenbezogen und
    dürfen nur vom Betreiber der jeweiligen Site gelesen werden.

    Query params:
    - limit: Number of records (default 100, max 1000)
    - offset: Pagination offset
    """
    await require_site_access(site_id, credentials)
    try:
        if limit > 1000:
            limit = 1000
        
        # Get logs
        query = """
            SELECT 
                id, site_id, visitor_id, consent_categories,
                services_accepted, language, banner_shown,
                revision_id, timestamp
            FROM cookie_consent_logs
            WHERE site_id = $1
            ORDER BY timestamp DESC
            LIMIT $2 OFFSET $3
        """
        
        rows = await db_pool.fetch(query, site_id, limit, offset)
        
        # Count total
        count_query = "SELECT COUNT(*) as total FROM cookie_consent_logs WHERE site_id = $1"
        count_row = await db_pool.fetchrow(count_query, site_id)
        total = count_row['total']
        
        logs = [dict(row) for row in rows]
        
        return {
            "success": True,
            "total": total,
            "limit": limit,
            "offset": offset,
            "data": logs
        }
        
    except Exception as e:
        print(f"Error getting consent logs: {e}")
        raise HTTPException(status_code=500, detail="Failed to get logs")

@router.get("/api/cookie-compliance/consents/{site_id}/export")
async def export_consent_logs_csv(
    site_id: str,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Export consent logs as CSV for DSGVO proof-of-consent documentation (Art. 7).

    Authenticated + Ownership + requires the Cookie module. Excel-compatible UTF-8 (BOM),
    semicolon-separated. Contains pseudonymized data only (hashed IP, truncated UA).
    """
    await require_site_access(site_id, credentials)
    try:
        query = """
            SELECT id, visitor_id, consent_categories, services_accepted,
                   ip_address_hash, user_agent, language, banner_shown,
                   revision_id, banner_revision, timestamp
            FROM cookie_consent_logs
            WHERE site_id = $1
            ORDER BY timestamp DESC
        """
        rows = await db_pool.fetch(query, site_id)

        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=';')
        writer.writerow([
            'ID', 'Zeitstempel (UTC)', 'Visitor-ID', 'Notwendig', 'Funktional',
            'Statistik', 'Marketing', 'Akzeptierte Services', 'IP-Hash',
            'User-Agent', 'Sprache', 'Banner angezeigt', 'Konfig-ID',
            'Banner-Fassung'
        ])
        for r in rows:
            cats = r['consent_categories']
            if isinstance(cats, str):
                try:
                    cats = json.loads(cats)
                except Exception:
                    cats = {}
            cats = cats or {}
            services = r['services_accepted']
            if isinstance(services, str):
                try:
                    services = json.loads(services)
                except Exception:
                    services = None
            services_str = ', '.join(services) if isinstance(services, list) else ''
            writer.writerow([
                r['id'],
                r['timestamp'].isoformat() if r['timestamp'] else '',
                r['visitor_id'] or '',
                'ja' if cats.get('necessary') else 'nein',
                'ja' if cats.get('functional') else 'nein',
                'ja' if cats.get('analytics') else 'nein',
                'ja' if cats.get('marketing') else 'nein',
                services_str,
                r['ip_address_hash'] or '',
                r['user_agent'] or '',
                r['language'] or '',
                'ja' if r['banner_shown'] else 'nein',
                r['revision_id'] if r['revision_id'] is not None else '',
                # Leer heisst: vor dem 10.09.2026 erfasst, damals wurde die
                # Fassung nicht mitgeschrieben. Eine Zahl zu erfinden waere
                # ein Nachweis, der bei der ersten Nachfrage bricht.
                r['banner_revision'] if r['banner_revision'] is not None else 'nicht erfasst'
            ])

        # Prepend BOM so Excel renders UTF-8 (umlauts) correctly.
        csv_bytes = ('﻿' + buf.getvalue()).encode('utf-8')
        filename = f"consent-log_{site_id}_{date.today().isoformat()}.csv"
        return StreamingResponse(
            io.BytesIO(csv_bytes),
            media_type='text/csv',
            headers={'Content-Disposition': f'attachment; filename="{filename}"'}
        )
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error exporting consent logs: {e}")
        raise HTTPException(status_code=500, detail="Failed to export")

# ============================================================================
# Utility Endpoints
# ============================================================================

@router.delete("/api/cookie-compliance/consents/expired")
async def delete_expired_consents(
    admin: dict = Depends(require_admin),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Manually trigger deletion of expired consent logs (DSGVO: older than 3 years)

    **Nur Admin.** Die SQL-Funktion löscht site-übergreifend über ALLE Kunden —
    das ist keine Selbstbedienung, sondern ein Betriebs-Werkzeug. Vorher war der
    Endpunkt unauthentifiziert und damit ein Weg, fremde Consent-Nachweise
    (Art. 7 DSGVO) zu vernichten.

    Hinweis: Es gibt aktuell KEINEN Cron, der das automatisch aufruft — die
    Aufbewahrungsfrist wird also nur durchgesetzt, wenn jemand den Endpunkt
    manuell triggert. Siehe data/features/cookie-consent-management.md.
    """
    try:
        query = "SELECT delete_expired_consents()"
        await db_pool.execute(query)
        
        return {
            "success": True,
            "message": "Expired consents deleted"
        }
        
    except Exception as e:
        print(f"Error deleting expired consents: {e}")
        raise HTTPException(status_code=500, detail="Failed to delete")

# ============================================================================
# Grundsystem und Plugin-Pakete (Ersteinrichtung nach CMS)
# ============================================================================

PLUGIN_VERZEICHNIS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plugins")


@router.get("/api/cookie-compliance/plugin/{cms}", dependencies=[Depends(rate_limit("plugin_download", 20, 60))])
async def plugin_herunterladen(cms: str):
    """
    Liefert das fertige Plugin-Paket fuer WordPress oder Joomla.

    Oeffentlich und ohne Anmeldung: das Paket enthaelt kein Geheimnis, die
    Site-ID traegt der Kunde im Plugin selbst ein (bzw. das Plugin leitet sie
    aus der Domain ab, nach derselben Regel wie license_check.url_to_site_id).
    GET ist nicht CSRF-pflichtig, eine EXEMPT-Ausnahme ist nicht noetig.

    Die Zips werden mit scripts/plugins-paketieren.py aus wordpress-plugin/ und
    joomla-plugin/ gebaut; tests/test_grundsystem_einrichtung.py prueft, dass
    sie zum Quellstand passen.
    """
    paket = PLUGIN_PAKETE.get((cms or "").lower())
    if not paket:
        raise HTTPException(status_code=404, detail="Fuer dieses Grundsystem gibt es kein Plugin-Paket")
    pfad = os.path.join(PLUGIN_VERZEICHNIS, paket["datei"])
    if not os.path.isfile(pfad):
        logger.error(f"[Plugin] Paket fehlt im Image: {pfad}")
        raise HTTPException(status_code=503, detail="Plugin-Paket ist derzeit nicht verfuegbar")
    return FileResponse(
        pfad,
        media_type="application/zip",
        filename=paket["datei"],
        headers={"Cache-Control": "public, max-age=3600"},
    )


@router.get("/api/cookie-compliance/grundsystem")
async def grundsystem_der_eigenen_website(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Grundsystem der registrierten Website aus dem letzten Hauptscan, damit der
    Integrations-Tab auch ohne frischen Cookie-Scan den richtigen Weg zeigt.
    Kein neuer Abruf der Kundenseite, keine neue Spalte: der Hauptscan legt
    detected_cms bereits in scan_history.scan_data ab.
    """
    user = await get_current_user_required(credentials)
    user_id = await get_user_id_from_token(user)

    detected = None
    try:
        row = await db_pool.fetchrow(
            """SELECT scan_data FROM scan_history
               WHERE user_id = $1
               ORDER BY created_at DESC
               LIMIT 1""",
            user_id,
        )
        if row and row["scan_data"]:
            daten = row["scan_data"]
            if isinstance(daten, str):
                daten = json.loads(daten)
            detected = (daten or {}).get("detected_cms")
    except Exception as e:
        logger.warning(f"[Grundsystem] Letzter Scan nicht lesbar fuer user {user_id}: {e}")

    return {"success": True, **einrichtungsweg(detected)}


@router.post("/api/cookie-compliance/scan", dependencies=[Depends(rate_limit("cookie_scan", 5, 60))])
async def scan_website(
    request: Request,
    data: Dict[str, str],
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Scannt eine Website und erkennt automatisch verwendete Cookie-Services.
    Speichert die gefundenen Services automatisch in der Banner-Konfiguration.
    
    Body:
    - url: Website URL zum Scannen
    - site_id: (optional) Site-ID für die Konfiguration
    
    Returns:
    - detected_services: Liste erkannter Services
    - config_updated: Boolean ob Config aktualisiert wurde
    """
    try:
        url = data.get('url')
        if not url:
            raise HTTPException(status_code=400, detail="URL required")
        
        # Site-ID aus URL generieren wenn nicht angegeben
        try:
            abgeleitet = _url_to_site_id(url) or 'unknown-site'
        except Exception:
            abgeleitet = 'unknown-site'
        site_id = data.get('site_id') or abgeleitet

        # ✅ Authentifizierten User ermitteln (optional): Die gespeicherte Config
        #    MUSS dem User zugeordnet werden (user_id), sonst findet /my-config sie
        #    nicht (filtert auf user_id) und die Ersteinrichtung läuft in eine Schleife.
        user_id = None
        # Gespeichert wird nur am eigenen Ziel (scan_schreibziel). Ohne Anmeldung
        # oder an einer fremden Website bleibt es bei der Messung; jeder Fehler
        # beim Ermitteln heisst ebenfalls: nicht speichern.
        schreibziel = None
        try:
            user = await get_current_user_optional(credentials)
            if user:
                user_id = await get_user_id_from_token(user)
                schreibziel = await scan_schreibziel(user_id, site_id, db_pool)
                if schreibziel:
                    site_id = schreibziel
        except Exception as e:
            schreibziel = None
            logger.warning(f"[Scan] Could not resolve user_id (anonymous scan): {e}")

        if user_id is None:
            speicherung = "ohne_anmeldung"
        elif schreibziel is None:
            speicherung = "fremde_website"
        else:
            speicherung = "gespeichert"
        if schreibziel is None:
            # Ohne Schreibziel zaehlt nur die gemessene Adresse. Eine site_id aus
            # dem Rumpf wuerde sonst den Stand der Browser-Pruefung einer fremden
            # Website mit den Ergebnissen einer anderen Adresse ueberschreiben.
            site_id = abgeleitet

        logger.warning(
            f"[Scan] START url={url} site_id={site_id} user_id={user_id} speicherung={speicherung}"
        )

        # Scan website
        scan_result = await cookie_scanner.scan_website(url)

        if scan_result.get('error'):
            logger.warning(f"[Scan] scanner returned error for {url}: {scan_result.get('error')}")
            return {
                "success": False,
                "error": scan_result['error'],
                "url": url
            }
        
        # Match detected services with database services
        matched_services = []
        service_keys_found = []
        
        if scan_result['detected_services']:
            service_keys = scan_result['detected_services']
            
            query = """
                SELECT service_key, name, category, description, cookies
                FROM cookie_services
                WHERE service_key = ANY($1::text[]) AND is_active = true
            """
            
            rows = await db_pool.fetch(query, service_keys)
            
            for row in rows:
                service_keys_found.append(row['service_key'])
                matched_services.append({
                    'service_key': row['service_key'],
                    'name': row['name'],
                    'category': row['category'],
                    'description': row['description'],
                    'confidence': scan_result['confidence'].get(row['service_key'], 0.5)
                })
        
        # Installiert, aber nicht genutzt (compliance_engine/plugin_nutzung.py):
        # bleibt aus services, geht aber mit Namen und Grund an den Assistenten.
        inaktive_dienste = []
        inaktiv_roh = scan_result.get('inaktive_dienste') or {}
        if inaktiv_roh:
            namen = {
                r['service_key']: r['name'] for r in await db_pool.fetch(
                    "SELECT service_key, name FROM cookie_services WHERE service_key = ANY($1::text[])",
                    list(inaktiv_roh.keys()),
                )
            }
            inaktive_dienste = [
                {'service_key': k, 'name': namen.get(k, k), 'grund': g}
                for k, g in inaktiv_roh.items()
            ]

        # Markenfarben der Website als Startwerte: nur beim ANLEGEN einer
        # Konfiguration. Eine bestehende behaelt ihre Farben (der Kunde kann
        # sie bewusst gewaehlt haben); sie bekommt den Vorschlag nur in der
        # Antwort und im Designer per Knopf.
        # Gerendert vor Quelltext: der Browser sieht die Knopf- und Kopffarbe,
        # der Quelltext-Extraktor zaehlt nur, was im CSS am haeufigsten steht.
        # Derselbe Durchlauf liest das Logo der Website (logo_erkennung.py): es
        # steht im Einstellungsfenster des Banners an der Stelle des Absenders.
        logo: Dict[str, Any] = {}
        stil: Dict[str, Any] = {}
        gerendert = None
        try:
            from compliance_engine.markenfarben_gerendert import markenfarben_gerendert
            gerendert = await markenfarben_gerendert(
                url if url.startswith('http') else f'https://{url}', timeout_s=20.0,
                logo_ziel=logo, stil_ziel=stil,
            )
            if gerendert and gerendert.get('scraped'):
                scan_result['brand_colors'] = gerendert
        except Exception as e:
            logger.warning(f"[Scan] gerenderte Markenfarben uebersprungen: {e}")
        farben = farbvorschlag(scan_result.get('brand_colors'))
        farben_gespeichert = False

        # ✅ AUTOMATISCH: Speichere gefundene Services in cookie_banner_configs
        config_updated = False
        if schreibziel:
            # Prüfe ob Config existiert
            existing = await db_pool.fetchrow(
                "SELECT id FROM cookie_banner_configs WHERE site_id = $1",
                site_id
            )
            
            if existing:
                # Update existierende Config mit gefundenen Services.
                # user_id heilen, falls die Zeile zuvor verwaist angelegt wurde.
                res = await db_pool.execute("""
                    UPDATE cookie_banner_configs SET
                        services = $2::jsonb,
                        scan_completed_at = NOW(),
                        last_scan_url = $3,
                        user_id = COALESCE(user_id, $4),
                        updated_at = NOW()
                    WHERE site_id = $1
                """, site_id, json.dumps(service_keys_found), url, user_id)
                config_updated = True
                logger.warning(f"[Scan] ✅ UPDATE site_id={site_id} result={res} services={len(service_keys_found)}")
            else:
                # Erstelle neue Config mit gefundenen Services (inkl. user_id,
                # damit /my-config sie zuverlässig findet).
                if farben['quelle'] == 'website':
                    # Dieselben Farben wie beim Nachziehen (nicht abgedunkelt), sonst
                    # wuerde die Konfiguration beim ersten Nachziehen springen.
                    from compliance_engine.farben_nachziehen import vorschlag_aus_scan as _roh
                    f = _roh(scan_result.get('brand_colors')) or farben['farben']
                    res = await db_pool.execute("""
                        INSERT INTO cookie_banner_configs (
                            site_id, user_id, services, scan_completed_at, last_scan_url, is_active,
                            primary_color, accent_color, text_color, bg_color
                        ) VALUES ($1, $2, $3::jsonb, NOW(), $4, true, $5, $6, $7, $8)
                    """, site_id, user_id, json.dumps(service_keys_found), url,
                        f['primary_color'], f['accent_color'], f['text_color'], f['bg_color'])
                    farben_gespeichert = True
                    # Der Scan hat die Farben gelesen, niemand sie gewaehlt: ab jetzt
                    # folgt die Konfiguration der Website (compliance_engine/farben_nachziehen.py).
                    from compliance_engine.farben_nachziehen import setze_automatisch as _auto
                    await _auto(db_pool, site_id, True)
                else:
                    res = await db_pool.execute("""
                        INSERT INTO cookie_banner_configs (
                            site_id, user_id, services, scan_completed_at, last_scan_url, is_active
                        ) VALUES ($1, $2, $3::jsonb, NOW(), $4, true)
                    """, site_id, user_id, json.dumps(service_keys_found), url)
                config_updated = True
                logger.warning(f"[Scan] ✅ INSERT site_id={site_id} result={res} services={len(service_keys_found)}")
        else:
            logger.warning(
                f"[Scan] nicht gespeichert ({speicherung}): url={url} site_id={site_id} user_id={user_id}"
            )

        logo_gespeichert = False
        if config_updated and logo.get("gespeichert"):
            logo_gespeichert = await _speichere_logo(db_pool, site_id, logo)
        stil_gespeichert = False
        if config_updated and stil:
            stil_gespeichert = await _speichere_markenstil(db_pool, site_id, stil)
        # Bestehende Konfiguration mit Kennzeichen "folgt der Website": Farben nachziehen.
        # Von Hand gewaehlte (Kennzeichen aus) bleiben unberuehrt. Fehler heissen nur:
        # nicht nachgezogen.
        farben_nachgezogen = None
        if config_updated and not farben_gespeichert and gerendert:
            try:
                from compliance_engine.farben_nachziehen import nachziehen as _nachziehen
                farben_nachgezogen = await _nachziehen(db_pool, site_id, gerendert)
            except Exception as e:
                logger.warning(f"[Scan] Farben nicht nachgezogen fuer {site_id}: {e}")

        # Drittlandtransfer-Findings (abmahnfähig, KEIN Cookie-Problem) durchreichen.
        # Diese erscheinen unabhängig davon, ob Banner-Cookies gefunden wurden —
        # damit der Scanner bei extern geladenen Google Fonts & Co. nicht länger
        # fälschlich "keine relevanten Cookies" meldet.
        privacy_findings = scan_result.get('privacy_findings', [])
        # Kein Eurobetrag nach draussen (compliance_engine/rangstufe.py).
        from compliance_engine.rangstufe import ohne_eurobetraege
        privacy_findings = ohne_eurobetraege(privacy_findings)

        logger.warning(
            f"[Scan] DONE site_id={site_id} config_updated={config_updated} "
            f"total_found={len(matched_services)} privacy_findings={len(privacy_findings)}"
        )
        # Grundsystem und Einrichtungsweg: WordPress und Joomla bekommen das
        # fertige Plugin, alles andere den Schnipsel mit dem passenden Hinweis.
        grundsystem = einrichtungsweg(scan_result.get('detected_cms'))

        # Pruefstufe im Browser: NACH der Antwort-Vorbereitung und nur als
        # Auftrag in eine begrenzte Schlange. Sie darf diesen Scan nie
        # aufhalten oder scheitern lassen (compliance_engine/cookie_pruefstufe.py).
        # Gemessen wird fuer jeden, ergaenzt (anwenden_ja) nur, wo auch der
        # HTML-Scan speichern durfte.
        pruefstufe = {"zustand": "aus"}
        if site_id and site_id != 'unknown-site':
            try:
                from compliance_engine import cookie_pruefstufe
                pruefstufe = await cookie_pruefstufe.einreihen(
                    site_id, scan_result.get('url') or url, pool=db_pool,
                    html_keys=service_keys_found, anwenden_ja=config_updated,
                    prio=(cookie_pruefstufe.PRIO_NUTZER if user_id
                          else cookie_pruefstufe.PRIO_ANONYM),
                )
            except Exception as e:
                logger.warning(f"[Scan] Pruefstufe nicht einreihbar fuer {site_id}: {e}")

        return {
            "success": True,
            "url": url,
            "site_id": site_id,
            "pruefstufe": pruefstufe,
            "detected_services": matched_services,
            "total_found": len(matched_services),
            "inaktive_dienste": inaktive_dienste,
            "privacy_findings": privacy_findings,
            **grundsystem,
            "farben": farben['farben'],
            "farben_quelle": farben['quelle'],
            "farben_angepasst": farben['angepasst'],
            "farben_gespeichert": farben_gespeichert,
            "farben_nachgezogen": ({"zustand": farben_nachgezogen.get("zustand"),
                                    "felder": farben_nachgezogen.get("felder")}
                                   if farben_nachgezogen else None),
            "logo": ({"url": logo.get("url"), "quelle": logo.get("quelle"), "grund": logo.get("grund")}
                     if logo.get("url") else None),
            "logo_gespeichert": logo_gespeichert,
            "stil": ({"schrift": stil.get("schrift"), "radius": stil.get("radius")} if stil else None),
            "stil_gespeichert": stil_gespeichert,
            "privacy_findings_count": len(privacy_findings),
            "config_updated": config_updated,
            # gespeichert | ohne_anmeldung | fremde_website (siehe scan_schreibziel)
            "speicherung": speicherung,
            "scan_timestamp": scan_result.get('scan_timestamp'),
            "raw_detection": {
                'scripts_count': len(scan_result.get('scripts', [])),
                'iframes_count': len(scan_result.get('iframes', []))
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error scanning website: {e}")
        raise HTTPException(status_code=500, detail="Scan failed")


@router.get("/api/cookie-compliance/scan/pruefstufe/{site_id}",
            dependencies=[Depends(rate_limit("cookie_pruefstufe_status", 60, 60))])
async def pruefstufe_status(site_id: str):
    """Stand der Browser-Pruefung zu einer Seite (wartend, laeuft, fertig, fehlgeschlagen).

    Die Pruefung ergaenzt den Banner nur um Dienste, die der Browser eindeutig
    gesehen hat. `neu` sind die ergaenzten, `mehrdeutig` und `unbekannte_fremdhosts`
    die Pruefliste fuer den Menschen.
    """
    import re as _re
    if not _re.fullmatch(r"[A-Za-z0-9._-]{1,120}", site_id):
        raise HTTPException(status_code=400, detail="Ungueltige site_id")
    from compliance_engine import cookie_pruefstufe
    stand = await cookie_pruefstufe.status(site_id)
    return {"success": True, "site_id": site_id,
            "pruefstufe": stand or {"zustand": "unbekannt"}}


@router.post("/api/cookie-compliance/monitor/check/{site_id}")
async def monitor_website_check(
    site_id: str,
    data: Dict[str, Any],
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Vergleicht einen frischen Scan mit der gespeicherten Baseline.
    Gibt hinzugekommene und entfernte Services zurück.
    """
    await require_site_access(site_id, credentials)
    try:
        url = data.get('url')
        if not url:
            raise HTTPException(status_code=400, detail="URL required")

        # Gespeicherte Services aus der Config laden
        config_row = await db_pool.fetchrow("""
            SELECT services, last_scan_url, scan_completed_at
            FROM cookie_banner_configs
            WHERE site_id = $1
        """, site_id)

        stored_services: list = []
        if config_row and config_row['services']:
            raw = config_row['services']
            if isinstance(raw, str):
                raw = json.loads(raw)
            if isinstance(raw, list):
                stored_services = raw

        # Frischen Scan durchführen
        scan_result = await cookie_scanner.scan_website(url)

        if scan_result.get('error'):
            return {"success": False, "error": scan_result['error']}

        # Erkannte Services mit DB abgleichen
        new_service_keys = scan_result.get('detected_services', [])
        matched_services = []
        if new_service_keys:
            rows = await db_pool.fetch("""
                SELECT service_key, name, category
                FROM cookie_services
                WHERE service_key = ANY($1::text[]) AND is_active = true
            """, new_service_keys)
            matched_services = [dict(row) for row in rows]

        current_keys = {s['service_key'] for s in matched_services}
        stored_keys = set(stored_services)

        new_services = [s for s in matched_services if s['service_key'] not in stored_keys]
        removed_services = list(stored_keys - current_keys)
        has_changes = bool(new_services or removed_services)

        return {
            "success": True,
            "site_id": site_id,
            "has_changes": has_changes,
            "new_services": new_services,
            "removed_services": removed_services,
            "current_services": matched_services,
            "baseline_services": stored_services,
            "scan_timestamp": scan_result.get('scan_timestamp'),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Monitor check error for {site_id}: {e}")
        raise HTTPException(status_code=500, detail="Monitor check failed")


@router.post("/api/cookie-compliance/scan/deep", dependencies=[Depends(rate_limit("cookie_deep", 3, 60))])
async def scan_website_deep(
    request: Request,
    data: Dict[str, Any],
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Deep Scan einer Website mit Headless Browser
    
    Erkennt:
    - Alle Cookies (First & Third Party)
    - Local Storage Eintraege
    - Session Storage Eintraege
    - Third-Party Requests
    - Dynamisch geladene Scripts
    
    Body:
    - url: Website URL zum Scannen
    - wait_time: (optional) Wartezeit in ms nach Page Load (default: 3000)
    
    Returns:
    - Umfassendes Scan-Ergebnis mit allen Tracking-Daten
    """
    try:
        url = data.get('url')
        if not url:
            raise HTTPException(status_code=400, detail="URL required")
        
        wait_time = data.get('wait_time', 3000)
        
        # Check if headless scanning is available
        # Note: Deep scan requires Playwright which is not installed
        return {
            "success": False,
            "error": "Headless scanning not available. Use light scan instead.",
            "url": url,
            "fallback_available": True
        }
        
        # Deep scan disabled - use light scan via /scan endpoint
        # Ab hier lag toter Code: der Aufruf kehrt oben zurueck, weil
        # Playwright im Image fehlt. Die 59 Zeilen dahinter waren seit
        # jeher unerreichbar und sind am 2026-08-31 entfernt worden. Wer
        # den Tiefenscan reaktiviert, holt sie aus der Historie.
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error in deep scan: {e}")
        raise HTTPException(status_code=500, detail="Deep scan failed")


def _pruefstufe_laeuft() -> bool:
    try:
        from compliance_engine import cookie_pruefstufe
        return cookie_pruefstufe.laeuft()
    except Exception:
        return False


@router.get("/api/cookie-compliance/scan/capabilities")
async def get_scan_capabilities():
    """
    Gibt die verfuegbaren Scan-Capabilities zurueck
    
    Returns:
    - light_scan: Immer verfuegbar (HTTP-basiert)
    - deep_scan: Verfuegbar wenn Playwright installiert
    - features: Liste der Features pro Scan-Typ
    """
    return {
        "success": True,
        "capabilities": {
            "light_scan": {
                "available": True,
                "description": "HTTP-basierter Scan ohne Browser-Rendering",
                "features": [
                    "Script-Erkennung via HTML-Parsing",
                    "Iframe-Erkennung",
                    "Pattern-basierte Service-Erkennung",
                    "Schnell (< 5 Sekunden)"
                ]
            },
            "deep_scan": {
                # Seit der Pruefstufe laeuft der Browser nach dem Scan als begrenzter
                # Hintergrundauftrag (cookie_pruefstufe); der Endpunkt /scan/deep
                # selbst bleibt aus.
                "available": _pruefstufe_laeuft(),
                "description": "Headless Browser Scan mit vollstaendiger JS-Ausfuehrung",
                "features": [
                    "Echtes Browser-Rendering",
                    "Cookie-Auslesen (First & Third Party)",
                    "Local Storage Scanning",
                    "Session Storage Scanning",
                    "Third-Party Request Tracking",
                    "Dynamisch geladene Scripts",
                    "Genauere Erkennung (10-30 Sekunden)"
                ]
            }
        }
    }


@router.get("/api/cookie-compliance/blocking-config/{site_id}")
async def get_blocking_config(
    site_id: str,
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Get blocking configuration for auto-blocking script
    Returns all services with their blocking patterns
    """
    try:
        # Get banner config to know which services are active
        config_query = """
            SELECT services, auto_block_scripts
            FROM cookie_banner_configs
            WHERE site_id = $1 AND is_active = true
        """
        config = await db_pool.fetchrow(config_query, site_id)
        
        if not config:
            # Return empty config if not set up yet
            return {
                "success": True,
                "site_id": site_id,
                "auto_block": False,
                "services": []
            }
        
        # `services` ist jsonb, und der Verbindungspool setzt keinen
        # jsonb-Codec: asyncpg liefert die Spalte als ZEICHENKETTE. Vorher
        # stand hier `config['services']` roh, `len('[]')` ergab 2, und der
        # Aufruf ging mit einem String in `ANY($1::text[])`. Ergebnis: dieser
        # Endpunkt antwortete fuer JEDE Site mit 500. Die uebrigen Leser
        # derselben Spalte parsen laengst; nur hier fehlte es.
        roh = config['services']
        if isinstance(roh, str):
            try:
                roh = json.loads(roh)
            except (ValueError, TypeError):
                roh = []
        selected_services = [str(x) for x in roh] if isinstance(roh, (list, tuple)) else []
        auto_block = config['auto_block_scripts'] if config['auto_block_scripts'] is not None else True
        
        # Get service details with blocking info
        if selected_services and len(selected_services) > 0:
            services_query = """
                SELECT 
                    service_key,
                    name,
                    category,
                    script_patterns,
                    iframe_patterns,
                    cookie_names,
                    local_storage_keys,
                    block_method
                FROM cookie_services
                WHERE service_key = ANY($1::text[]) AND is_active = true
            """
            rows = await db_pool.fetch(services_query, selected_services)
        else:
            rows = []
        
        services_data = []
        for row in rows:
            services_data.append({
                'service_key': row['service_key'],
                'name': row['name'],
                'category': row['category'],
                'script_patterns': row['script_patterns'] or [],
                'iframe_patterns': row['iframe_patterns'] or [],
                'cookie_names': row['cookie_names'] or [],
                'local_storage_keys': row['local_storage_keys'] or [],
                'block_method': row['block_method'] or 'script_rewrite'
            })
        
        return {
            "success": True,
            "site_id": site_id,
            "auto_block": auto_block,
            "services": services_data
        }
        
    except Exception as e:
        print(f"Error getting blocking config: {e}")
        raise HTTPException(status_code=500, detail="Failed to get blocking configuration")

@router.get("/api/cookie-compliance/health")
async def health_check(db_pool: asyncpg.Pool = Depends(get_db_connection)):
    """
    Health check endpoint
    """
    try:
        # Test database connection
        await db_pool.fetchval("SELECT COUNT(*) FROM cookie_services WHERE is_active = true")
        
        return {
            "success": True,
            "status": "healthy",
            "timestamp": datetime.now().isoformat()
        }
        
    except Exception as e:
        # Die Meldung kann Verbindungsdaten enthalten: ins Log, nicht in die Antwort.
        print(f"Cookie-Health fehlgeschlagen: {e}")
        return {
            "success": False,
            "status": "unhealthy",
            "timestamp": datetime.now().isoformat()
        }


# ============================================================================
# Phase 1: Google Consent Mode v2, Jugendschutz, TCF
# ============================================================================

@router.get("/api/cookie-compliance/consent-mode-config/{site_id}")
async def get_consent_mode_config(
    site_id: str,
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Get Google Consent Mode v2 configuration
    Pflicht seit März 2024 für Google Services
    """
    try:
        query = """
            SELECT 
                consent_mode_enabled,
                consent_mode_default,
                gtm_enabled,
                gtm_container_id
            FROM cookie_banner_configs
            WHERE site_id = $1 AND is_active = true
        """
        row = await db_pool.fetchrow(query, site_id)
        
        if not row:
            return {
                "success": True,
                "data": {
                    "consent_mode_enabled": True,
                    "consent_mode_default": {
                        "ad_storage": "denied",
                        "analytics_storage": "denied",
                        "ad_user_data": "denied",
                        "ad_personalization": "denied"
                    },
                    "gtm_enabled": False,
                    "gtm_container_id": None
                }
            }
        
        return {
            "success": True,
            "data": {
                "consent_mode_enabled": row['consent_mode_enabled'],
                "consent_mode_default": row['consent_mode_default'] or {
                    "ad_storage": "denied",
                    "analytics_storage": "denied",
                    "ad_user_data": "denied",
                    "ad_personalization": "denied"
                },
                "gtm_enabled": row.get('gtm_enabled', False),
                "gtm_container_id": row.get('gtm_container_id')
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in get_consent_mode_config: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


@router.post("/api/cookie-compliance/consent-mode-config")
async def update_consent_mode_config(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Update Google Consent Mode v2 configuration
    """
    try:
        data = await request.json()
        site_id = data.get('site_id')
        
        if not site_id:
            raise HTTPException(status_code=400, detail="site_id required")

        await require_site_access(site_id, credentials)
        
        query = """
            UPDATE cookie_banner_configs SET
                consent_mode_enabled = COALESCE($2, consent_mode_enabled),
                consent_mode_default = COALESCE($3, consent_mode_default),
                gtm_enabled = COALESCE($4, gtm_enabled),
                gtm_container_id = COALESCE($5, gtm_container_id),
                updated_at = NOW()
            WHERE site_id = $1
            RETURNING id
        """
        
        result = await db_pool.fetchrow(
            query,
            site_id,
            data.get('consent_mode_enabled'),
            json.dumps(data.get('consent_mode_default')) if data.get('consent_mode_default') else None,
            data.get('gtm_enabled'),
            data.get('gtm_container_id')
        )
        
        return {"success": True, "updated": result is not None}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in update_consent_mode_config: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


@router.get("/api/cookie-compliance/age-verification/{site_id}")
async def get_age_verification_config(
    site_id: str,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Get age verification (Jugendschutz) configuration
    Art. 8 DSGVO - Altersgrenzen für Minderjährige
    """
    await require_site_access(site_id, credentials)
    try:
        query = """
            SELECT 
                age_verification_enabled,
                age_verification_min_age
            FROM cookie_banner_configs
            WHERE site_id = $1 AND is_active = true
        """
        row = await db_pool.fetchrow(query, site_id)
        
        # Länderspezifische Altersgrenzen nach DSGVO
        country_age_limits = {
            "DE": 16, "AT": 14, "BE": 13, "BG": 14, "HR": 16,
            "CY": 14, "CZ": 15, "DK": 13, "EE": 13, "FI": 13,
            "FR": 15, "GR": 15, "HU": 16, "IE": 16, "IT": 14,
            "LV": 13, "LT": 14, "LU": 16, "MT": 13, "NL": 16,
            "PL": 16, "PT": 13, "RO": 16, "SK": 16, "SI": 16,
            "ES": 14, "SE": 13, "GB": 13, "CH": 16
        }
        
        if not row:
            return {
                "success": True,
                "data": {
                    "enabled": False,
                    "min_age": 16,
                    "country_age_limits": country_age_limits
                }
            }
        
        return {
            "success": True,
            "data": {
                "enabled": row['age_verification_enabled'] or False,
                "min_age": row['age_verification_min_age'] or 16,
                "country_age_limits": country_age_limits
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in get_age_verification_config: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


@router.post("/api/cookie-compliance/age-verification")
async def update_age_verification_config(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Update age verification configuration
    """
    try:
        data = await request.json()
        site_id = data.get('site_id')
        
        if not site_id:
            raise HTTPException(status_code=400, detail="site_id required")

        await require_site_access(site_id, credentials)
        
        query = """
            UPDATE cookie_banner_configs SET
                age_verification_enabled = COALESCE($2, age_verification_enabled),
                age_verification_min_age = COALESCE($3, age_verification_min_age),
                updated_at = NOW()
            WHERE site_id = $1
            RETURNING id
        """
        
        result = await db_pool.fetchrow(
            query,
            site_id,
            data.get('enabled'),
            data.get('min_age')
        )
        
        return {"success": True, "updated": result is not None}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in update_age_verification_config: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


# TCF 2.2 Endpoints (UI vorbereitet)
@router.get("/api/cookie-compliance/tcf/vendors")
async def get_tcf_vendors(
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Get available TCF vendors
    """
    try:
        query = """
            SELECT 
                vendor_id, name, purposes, legitimate_interests,
                special_purposes, features, special_features, policy_url
            FROM tcf_vendors
            WHERE is_active = true
            ORDER BY name
        """
        rows = await db_pool.fetch(query)
        
        vendors = []
        for row in rows:
            vendors.append({
                "vendor_id": row['vendor_id'],
                "name": row['name'],
                "purposes": list(row['purposes']) if row['purposes'] else [],
                "legitimate_interests": list(row['legitimate_interests']) if row['legitimate_interests'] else [],
                "special_purposes": list(row['special_purposes']) if row['special_purposes'] else [],
                "features": list(row['features']) if row['features'] else [],
                "special_features": list(row['special_features']) if row['special_features'] else [],
                "policy_url": row['policy_url'] or ""
            })
        
        purposes = [
            {"id": 1, "name": "Speicherung von und Zugriff auf Informationen", "description": "Cookies, Geräte- oder ähnliche Online-Kennungen"},
            {"id": 2, "name": "Einfache Anzeigen", "description": "Anzeige von Werbung"},
            {"id": 3, "name": "Anzeigenauswahl, -schaltung und -berichterstattung", "description": "Personalisierte Werbung"},
            {"id": 4, "name": "Personalisierung von Inhalten", "description": "Auswahl personalisierter Inhalte"},
            {"id": 5, "name": "Messung", "description": "Messung der Anzeigen- und Inhaltsleistung"},
            {"id": 6, "name": "Anwendung von Marktforschung", "description": "Erkenntnisse über Zielgruppen"},
            {"id": 7, "name": "Entwicklung und Verbesserung von Produkten", "description": "Entwicklung neuer Produkte"},
            {"id": 8, "name": "Auswahl einfacher Anzeigen", "description": "Grundlegende Anzeigenauswahl"},
            {"id": 9, "name": "Erstellung eines personalisierten Anzeigenprofils", "description": "Profil für personalisierte Werbung"},
            {"id": 10, "name": "Auswahl personalisierter Anzeigen", "description": "Personalisierte Anzeigen basierend auf Profil"}
        ]
        
        return {
            "success": True,
            "vendors": vendors,
            "purposes": purposes,
            "tcf_version": "2.2",
            "vendor_count": len(vendors)
        }
    except Exception as e:
        logger.exception("TCF vendor fetch failed")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail="TCF vendor fetch failed")


@router.get("/api/cookie-compliance/tcf/config/{site_id}")
async def get_tcf_config(
    site_id: str,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Get TCF configuration for a site
    """
    await require_site_access(site_id, credentials)
    try:
        query = """
            SELECT 
                tcf_enabled,
                tcf_vendors
            FROM cookie_banner_configs
            WHERE site_id = $1 AND is_active = true
        """
        row = await db_pool.fetchrow(query, site_id)
        
        if not row:
            return {
                "success": True,
                "data": {
                    "tcf_enabled": False,
                    "tcf_vendors": [],
                    "notice": "TCF erfordert Registrierung bei IAB Europe als CMP"
                }
            }
        
        tcf_vendors = row['tcf_vendors']
        if isinstance(tcf_vendors, str):
            tcf_vendors = json.loads(tcf_vendors)
        
        return {
            "success": True,
            "data": {
                "tcf_enabled": row['tcf_enabled'] or False,
                "tcf_vendors": tcf_vendors or [],
                "notice": "TCF erfordert Registrierung bei IAB Europe als CMP"
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in get_tcf_config: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


@router.post("/api/cookie-compliance/tcf/config")
async def update_tcf_config(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Update TCF configuration
    """
    try:
        data = await request.json()
        site_id = data.get('site_id')
        
        if not site_id:
            raise HTTPException(status_code=400, detail="site_id required")

        await require_site_access(site_id, credentials)
        
        query = """
            UPDATE cookie_banner_configs SET
                tcf_enabled = COALESCE($2, tcf_enabled),
                tcf_vendors = COALESCE($3, tcf_vendors),
                updated_at = NOW()
            WHERE site_id = $1
            RETURNING id
        """
        
        result = await db_pool.fetchrow(
            query,
            site_id,
            data.get('tcf_enabled'),
            json.dumps(data.get('tcf_vendors')) if data.get('tcf_vendors') else None
        )
        
        return {"success": True, "updated": result is not None}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in update_tcf_config: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


# ============================================================================
# Phase 2: Geo-Restriction, Consent Forwarding
# ============================================================================

@router.get("/api/cookie-compliance/geo-check")
async def geo_check(
    request: Request,
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Detect visitor's country for geo-restriction
    Uses IP-based geolocation
    """
    try:
        # Kein blankes X-Forwarded-For: der Header ist faelschbar, und ohne
        # request.client (interne Aufrufe) lief die alte Zeile in einen
        # AttributeError. Ohne ermittelbare IP wird nur der Cache uebersprungen,
        # die Erkennung laeuft weiter.
        client_ip = get_client_ip(request)
        
        # Hash IP for privacy
        ip_hash = hashlib.sha256(client_ip.encode()).hexdigest()[:16] if client_ip else None
        
        # Cache-Zugriff darf die Erkennung nicht mitreissen: faellt der Cache aus,
        # wird trotzdem ausgewertet, nur eben ohne Zwischenspeicher.
        cached = None
        if ip_hash:
            try:
                cache_query = """
                    SELECT country_code FROM geo_ip_cache 
                    WHERE ip_hash = $1 AND cached_at > NOW() - INTERVAL '24 hours'
                """
                cached = await db_pool.fetchrow(cache_query, ip_hash)
            except Exception as cache_err:
                logger.warning(f"geo-check: Cache nicht lesbar ({cache_err})")
        
        if cached:
            return {
                "success": True,
                "country_code": cached['country_code'],
                "cached": True
            }
        
        # Simple IP-based detection (can be enhanced with MaxMind)
        country_code = "DE"  # Default
        
        # Try to detect from common headers
        cf_country = request.headers.get('CF-IPCountry')
        if cf_country:
            country_code = cf_country
        
        if ip_hash:
            try:
                cache_insert = """
                    INSERT INTO geo_ip_cache (ip_hash, country_code)
                    VALUES ($1, $2)
                    ON CONFLICT (ip_hash) DO UPDATE SET 
                        country_code = $2, cached_at = NOW()
                """
                await db_pool.execute(cache_insert, ip_hash, country_code)
            except Exception as cache_err:
                logger.warning(f"geo-check: Cache nicht schreibbar ({cache_err})")
        
        return {
            "success": True,
            "country_code": country_code,
            "cached": False
        }
    except Exception as e:
        # Oeffentlicher Endpunkt: die Fehlermeldung bleibt im Log. Sie enthielt
        # bisher den DB-Fehler im Klartext und gab damit Schemadetails preis.
        logger.error(f"geo-check fehlgeschlagen: {e}")
        return {
            "success": True,
            "country_code": "DE",  # konservativer Rueckfall: Banner wird gezeigt
            "cached": False
        }


@router.get("/api/cookie-compliance/geo-restriction/{site_id}")
async def get_geo_restriction_config(
    site_id: str,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Get geo-restriction configuration
    """
    await require_site_access(site_id, credentials)
    try:
        query = """
            SELECT 
                geo_restriction_enabled,
                geo_countries
            FROM cookie_banner_configs
            WHERE site_id = $1 AND is_active = true
        """
        row = await db_pool.fetchrow(query, site_id)
        
        # EU/EEA countries that require cookie consent
        eu_countries = [
            "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR",
            "DE", "GR", "HU", "IE", "IT", "LV", "LT", "LU", "MT", "NL",
            "PL", "PT", "RO", "SK", "SI", "ES", "SE", "GB", "CH", "NO", "IS", "LI"
        ]
        
        if not row:
            return {
                "success": True,
                "data": {
                    "enabled": False,
                    "countries": [],
                    "eu_countries": eu_countries,
                    "mode": "show_all"  # show_all, show_in_countries, hide_in_countries
                }
            }
        
        return {
            "success": True,
            "data": {
                "enabled": row['geo_restriction_enabled'] or False,
                "countries": row['geo_countries'] or [],
                "eu_countries": eu_countries,
                "mode": "show_in_countries"
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in get_geo_restriction_config: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


@router.post("/api/cookie-compliance/geo-restriction")
async def update_geo_restriction(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Update geo-restriction settings
    """
    try:
        data = await request.json()
        site_id = data.get('site_id')
        
        if not site_id:
            raise HTTPException(status_code=400, detail="site_id required")

        await require_site_access(site_id, credentials)
        
        query = """
            UPDATE cookie_banner_configs SET
                geo_restriction_enabled = COALESCE($2, geo_restriction_enabled),
                geo_countries = COALESCE($3, geo_countries),
                updated_at = NOW()
            WHERE site_id = $1
            RETURNING id
        """
        
        result = await db_pool.fetchrow(
            query,
            site_id,
            data.get('enabled'),
            data.get('countries')
        )
        
        return {"success": True, "updated": result is not None}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in update_geo_restriction: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


# Consent Forwarding
@router.get("/api/cookie-compliance/forwarding/{site_id}")
async def get_forwarding_config(
    site_id: str,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Get consent forwarding configuration
    """
    await require_site_access(site_id, credentials)
    try:
        query = """
            SELECT 
                forwarding_enabled,
                forwarding_target_sites
            FROM cookie_banner_configs
            WHERE site_id = $1 AND is_active = true
        """
        row = await db_pool.fetchrow(query, site_id)
        
        if not row:
            return {
                "success": True,
                "data": {
                    "enabled": False,
                    "target_sites": [],
                    "mode": "one_way"  # one_way, two_way
                }
            }
        
        return {
            "success": True,
            "data": {
                "enabled": row['forwarding_enabled'] or False,
                "target_sites": row['forwarding_target_sites'] or [],
                "mode": "one_way"
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in get_forwarding_config: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


@router.post("/api/cookie-compliance/forwarding")
async def update_forwarding_config(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Update consent forwarding settings
    """
    try:
        data = await request.json()
        site_id = data.get('site_id')
        
        if not site_id:
            raise HTTPException(status_code=400, detail="site_id required")

        await require_site_access(site_id, credentials)
        
        query = """
            UPDATE cookie_banner_configs SET
                forwarding_enabled = COALESCE($2, forwarding_enabled),
                forwarding_target_sites = COALESCE($3, forwarding_target_sites),
                updated_at = NOW()
            WHERE site_id = $1
            RETURNING id
        """
        
        result = await db_pool.fetchrow(
            query,
            site_id,
            data.get('enabled'),
            data.get('target_sites')
        )
        
        return {"success": True, "updated": result is not None}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in update_forwarding_config: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


# ============================================================================
# Phase 5: Cookie Policy Generator, Revision System, Import/Export
# ============================================================================

# Öffentliche Basis-URL, unter der die gehostete Cookie-Richtlinie erreichbar ist.
# Das Widget verlinkt "Über Cookies" hierauf, wenn der Kunde keine eigene URL setzt.
COOKIE_POLICY_BASE_URL = os.getenv("PUBLIC_API_BASE", "https://api.complyo.de").rstrip("/")


def public_cookie_policy_url(site_id: str) -> str:
    """Gehostete, öffentlich abrufbare Cookie-Richtlinie für eine site_id."""
    return f"{COOKIE_POLICY_BASE_URL}/cookie-richtlinie/{site_id}"


def _parse_service_cookies(raw) -> list:
    """cookie_services.cookies ist JSONB; ohne json-Codec kommt es als str zurück."""
    if not raw:
        return []
    parsed = raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except Exception:
            return []
    return parsed if isinstance(parsed, list) else []


def _parse_json_obj(raw) -> dict:
    """JSONB-Objektspalte (z.B. cookie_services.template) robust als dict laden."""
    if not raw:
        return {}
    parsed = raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except Exception:
            return {}
    return parsed if isinstance(parsed, dict) else {}


async def _load_cookie_policy(db_pool: asyncpg.Pool, site_id: str, lang: str = "de"):
    """
    Lädt die aktive Banner-Config + konfigurierte Dienste und baut ein
    strukturiertes Cookie-Policy-Dict. Gemeinsame Quelle für JSON- und HTML-Ausgabe.

    Returns: (policy: dict, configured: bool)
    """
    de = (lang == "de")
    config_query = """
        SELECT c.*,
               array_agg(s.name ORDER BY s.name) FILTER (WHERE s.name IS NOT NULL)        AS service_names,
               array_agg(s.category ORDER BY s.name) FILTER (WHERE s.name IS NOT NULL)    AS service_categories,
               array_agg(s.provider ORDER BY s.name) FILTER (WHERE s.name IS NOT NULL)    AS service_providers,
               array_agg(s.description ORDER BY s.name) FILTER (WHERE s.name IS NOT NULL) AS service_descriptions,
               array_agg(s.cookies ORDER BY s.name) FILTER (WHERE s.name IS NOT NULL)     AS service_cookies,
               array_agg(s.cookie_names ORDER BY s.name) FILTER (WHERE s.name IS NOT NULL) AS service_cookie_names,
               array_agg(s.template ORDER BY s.name) FILTER (WHERE s.name IS NOT NULL)     AS service_templates
        FROM cookie_banner_configs c
        LEFT JOIN LATERAL jsonb_array_elements_text(c.services) AS svc_key ON true
        LEFT JOIN cookie_services s ON s.service_key = svc_key
        WHERE c.site_id = $1 AND c.is_active = true
        GROUP BY c.id
    """
    row = await db_pool.fetchrow(config_query, site_id)

    policy = {
        "title": "Cookie-Richtlinie" if de else "Cookie Policy",
        "last_updated": datetime.now().isoformat(),
        "site_id": site_id,
        "website": (row.get("last_scan_url") if row else None),
        "privacy_policy_url": (row.get("privacy_policy_url") if row else None),
        "imprint_url": (row.get("imprint_url") if row else None),
        "sections": [],
    }

    if not row:
        policy["sections"] = [
            {
                "title": "Einleitung" if de else "Introduction",
                "content": "Diese Website verwendet Cookies und ähnliche Technologien, um die Benutzererfahrung zu verbessern." if de else "This website uses cookies and similar technologies to improve user experience.",
            },
            {
                "title": "Ihre Rechte" if de else "Your Rights",
                "content": "Sie können Ihre Einwilligung jederzeit widerrufen." if de else "You can withdraw your consent at any time.",
            },
        ]
        return policy, False

    policy["sections"].append({
        "title": "Einleitung" if de else "Introduction",
        "content": "Diese Website verwendet Cookies und ähnliche Technologien, um die Benutzererfahrung zu verbessern und bestimmte Funktionen bereitzustellen." if de else "This website uses cookies and similar technologies to improve user experience and provide certain features.",
    })

    categories = {
        "necessary": {"name": "Notwendig" if de else "Necessary", "services": []},
        "functional": {"name": "Funktional" if de else "Functional", "services": []},
        "analytics": {"name": "Statistik" if de else "Statistics", "services": []},
        "marketing": {"name": "Marketing", "services": []},
        # Unbekannte/unkategorisierte Dienste werden angezeigt statt still
        # verworfen — und consent-seitig wie marketing behandelt (das Widget
        # laedt nur necessary vor der Einwilligung; fail-safe).
        "uncategorized": {"name": "Sonstige" if de else "Other", "services": []},
    }

    if row['service_names'] and row['service_names'][0]:
        for i, name in enumerate(row['service_names']):
            if name:
                cat = row['service_categories'][i] if row['service_categories'] else 'functional'
                if cat in categories:
                    # Template (JSONB) trägt die reichen Cookie-Metadaten:
                    # Zweck, Speicherdauer, Rechtsgrundlage, Drittländer.
                    tmpl = _parse_json_obj(row['service_templates'][i]) if row.get('service_templates') else {}
                    desc = (row['service_descriptions'][i] if row['service_descriptions'] else "") \
                        or tmpl.get('description_de' if de else 'description_en') \
                        or tmpl.get('description_de') or tmpl.get('description_en') or ""
                    # Cookie-Namen: bevorzugt explizite cookie_names-Spalte, sonst cookies, sonst template.cookies
                    cookie_list = _parse_service_cookies(row['service_cookie_names'][i] if row.get('service_cookie_names') else None) \
                        or _parse_service_cookies(row['service_cookies'][i] if row['service_cookies'] else None) \
                        or (tmpl.get('cookies') if isinstance(tmpl.get('cookies'), list) else [])
                    countries = tmpl.get('data_processing_countries') or []
                    if not isinstance(countries, list):
                        countries = []
                    categories[cat]["services"].append({
                        "name": name,
                        "provider": row['service_providers'][i] if row['service_providers'] else "",
                        "description": desc,
                        "cookies": cookie_list,
                        "duration": tmpl.get('cookie_lifetime') or "",
                        "legal_basis": tmpl.get('legal_basis') or "",
                        "countries": countries,
                    })

    for cat_key, cat_data in categories.items():
        if cat_data["services"]:
            policy["sections"].append({"title": cat_data["name"], "services": cat_data["services"]})

    policy["sections"].append({
        "title": "Ihre Rechte" if de else "Your Rights",
        "content": "Sie können Ihre Einwilligung jederzeit widerrufen, indem Sie auf den Cookie-Einstellungen-Link klicken." if de else "You can withdraw your consent at any time by clicking the cookie settings link.",
    })

    return policy, True


@router.get("/api/cookie-compliance/policy/{site_id}")
async def generate_cookie_policy(
    site_id: str,
    lang: str = "de",
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Generate cookie policy document from configured services (JSON).
    """
    try:
        policy, configured = await _load_cookie_policy(db_pool, site_id, lang)
        return {"success": True, "policy": policy, "format": "json", "configured": configured}
    except Exception as e:
        logger.exception("Policy generation failed")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail="Policy generation failed")


def _render_cookie_policy_html(policy: dict, lang: str = "de") -> str:
    """Rendert das Policy-Dict als eigenständige, öffentlich anzeigbare HTML-Seite."""
    de = (lang == "de")
    esc = _html.escape
    site_id = policy.get("site_id", "")
    website = policy.get("website") or site_id

    try:
        stamp = datetime.fromisoformat(policy["last_updated"]).strftime("%d.%m.%Y")
    except Exception:
        stamp = policy.get("last_updated", "")

    blocks = []
    for section in policy.get("sections", []):
        title = esc(section.get("title", ""))
        if section.get("content"):
            blocks.append(f'<section><h2>{title}</h2><p>{esc(section["content"])}</p></section>')
            continue
        # Service-Kategorie mit Dienst-/Cookie-Tabelle (devowl-artig, aus Katalog-Metadaten)
        rows = []
        for svc in section.get("services", []):
            cookie_items = []
            for c in svc.get("cookies", []):
                if isinstance(c, dict):
                    cookie_items.append(str(c.get("name") or c.get("key") or ""))
                else:
                    cookie_items.append(str(c))
            cookies_html = esc(", ".join(ci for ci in cookie_items if ci)) or "—"

            purpose_cell = esc(svc.get("description", "")) or "—"
            countries = svc.get("countries") or []
            if countries:
                note = ("Datenübermittlung in Drittländer: " if de else "Data transfer to third countries: ") + ", ".join(str(x) for x in countries)
                purpose_cell += f'<br><span class="muted">{esc(note)}</span>'

            rows.append(
                "<tr>"
                f"<td>{esc(svc.get('name',''))}</td>"
                f"<td>{esc(svc.get('provider',''))}</td>"
                f"<td>{purpose_cell}</td>"
                f"<td>{cookies_html}</td>"
                f"<td>{esc(svc.get('duration','') or '—')}</td>"
                f"<td>{esc(svc.get('legal_basis','') or '—')}</td>"
                "</tr>"
            )
        thead = (
            "<thead><tr><th>Dienst</th><th>Anbieter</th><th>Zweck</th><th>Cookies</th><th>Speicherdauer</th><th>Rechtsgrundlage</th></tr></thead>"
            if de else
            "<thead><tr><th>Service</th><th>Provider</th><th>Purpose</th><th>Cookies</th><th>Storage period</th><th>Legal basis</th></tr></thead>"
        )
        blocks.append(
            f'<section><h2>{title}</h2>'
            f'<div class="table-wrap"><table>{thead}<tbody>{"".join(rows)}</tbody></table></div></section>'
        )

    legal_basis = (
        "<section><h2>Rechtsgrundlage</h2><p>Das Speichern und Auslesen von Cookies erfolgt nach "
        "§ 25 TDDDG. Technisch notwendige Cookies sind ohne Einwilligung zulässig "
        "(Art. 6 Abs. 1 lit. f DSGVO); alle übrigen Cookies setzen wir nur mit Ihrer "
        "Einwilligung (Art. 6 Abs. 1 lit. a DSGVO).</p></section>"
    ) if de else (
        "<section><h2>Legal basis</h2><p>Storing and reading cookies is based on Art. 6 GDPR. "
        "Strictly necessary cookies do not require consent; all other cookies are only set with your consent.</p></section>"
    )

    extra_links = []
    if policy.get("privacy_policy_url"):
        label = "Datenschutzerklärung" if de else "Privacy Policy"
        extra_links.append(f'<a href="{esc(policy["privacy_policy_url"])}">{label}</a>')
    if policy.get("imprint_url"):
        label = "Impressum" if de else "Imprint"
        extra_links.append(f'<a href="{esc(policy["imprint_url"])}">{label}</a>')
    links_html = (" · ".join(extra_links)) if extra_links else ""

    stand_label = "Stand" if de else "Last updated"
    intro_controller = (
        f"<p class=\"muted\">{('Diese Cookie-Richtlinie gilt für' if de else 'This cookie policy applies to')} "
        f"<strong>{esc(website)}</strong>.</p>"
    )

    return f"""<!DOCTYPE html>
<html lang="{esc(lang)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>{esc(policy.get('title',''))}</title>
<style>
  :root {{ color-scheme: light; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
         line-height: 1.6; color: #1f2937; background: #f8fafc; margin: 0; padding: 2rem 1rem; }}
  .container {{ max-width: 860px; margin: 0 auto; background: #fff; border-radius: 14px;
               box-shadow: 0 4px 24px rgba(0,0,0,.06); padding: 2.5rem; }}
  h1 {{ font-size: 1.9rem; margin: 0 0 .25rem; }}
  h2 {{ font-size: 1.25rem; margin: 2rem 0 .75rem; color: #111827; }}
  p {{ margin: .5rem 0; }}
  .muted {{ color: #6b7280; font-size: .9rem; }}
  .table-wrap {{ overflow-x: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: .85rem; margin-top: .5rem; }}
  th, td {{ text-align: left; padding: .55rem .6rem; border: 1px solid #e5e7eb; vertical-align: top; }}
  th {{ background: #f9fafb; font-weight: 600; }}
  .footer {{ margin-top: 2.5rem; padding-top: 1rem; border-top: 1px solid #e5e7eb;
            font-size: .85rem; color: #6b7280; }}
  .footer a {{ color: #4f46e5; text-decoration: none; }}
  .footer a:hover {{ text-decoration: underline; }}
</style>
</head>
<body>
  <div class="container">
    <h1>{esc(policy.get('title',''))}</h1>
    <p class="muted">{stand_label}: {esc(stamp)}</p>
    {intro_controller}
    {''.join(blocks)}
    {legal_basis}
    <div class="footer">
      {links_html}{(' · ' if links_html else '')}<span>Cookie-Compliance by Complyo</span>
    </div>
  </div>
</body>
</html>"""


@router.get("/cookie-richtlinie/{site_id}", response_class=HTMLResponse)
async def public_cookie_policy_page(
    site_id: str,
    lang: str = "de",
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Öffentlich abrufbare Cookie-Richtlinie als HTML-Seite.
    Ziel des "Über Cookies"-Links im Cookie-Banner. Kein Login erforderlich.
    """
    try:
        policy, _configured = await _load_cookie_policy(db_pool, site_id, lang)
        html_out = _render_cookie_policy_html(policy, lang)
        return HTMLResponse(content=html_out, headers={"Cache-Control": "public, max-age=300"})
    except Exception as e:
        logger.exception("Cookie policy page failed")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail="Cookie policy page failed")


@router.get("/api/cookie-compliance/revisions/{site_id}")
async def get_config_revisions(
    site_id: str,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Get configuration revision history
    """
    await require_site_access(site_id, credentials)
    try:
        # Die Tabelle heisst `cookie_banner_revisions`, nicht
        # `cookie_consent_revisions`. Der Endpunkt lief deshalb seit jeher in
        # einen 500er, obwohl die Daten da sind: der Trigger
        # `trigger_banner_revision` legt bei jeder Aenderung einen
        # Schnappschuss ab. Ein Nachweis, den niemand abrufen kann, ist keiner.
        query = """
            SELECT revision, config_snapshot, services_snapshot,
                   change_reason, created_at
            FROM cookie_banner_revisions
            WHERE site_id = $1
            ORDER BY revision DESC
            LIMIT 50
        """
        rows = await db_pool.fetch(query, site_id)

        revisions = []
        for row in rows:
            revisions.append({
                "revision": row['revision'],
                "snapshot": row['config_snapshot'],
                "services": row['services_snapshot'],
                "changes": row['change_reason'],
                "created_at": row['created_at'].isoformat() if row['created_at'] else None
            })
        
        return {
            "success": True,
            "revisions": revisions,
            "total": len(revisions)
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in get_config_revisions: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


@router.get("/api/cookie-compliance/export/{site_id}")
async def export_config(
    site_id: str,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Export complete configuration as JSON
    """
    await require_site_access(site_id, credentials)
    try:
        query = """
            SELECT * FROM cookie_banner_configs
            WHERE site_id = $1 AND is_active = true
        """
        row = await db_pool.fetchrow(query, site_id)
        
        if not row:
            return {"success": False, "error": "Configuration not found"}
        
        config = dict(row)
        
        # Remove internal fields
        for field in ['id', 'user_id', 'created_at', 'updated_at', 'is_active']:
            config.pop(field, None)
        
        # Convert datetime fields
        if config.get('scan_completed_at'):
            config['scan_completed_at'] = config['scan_completed_at'].isoformat()
        
        return {
            "success": True,
            "export": {
                "version": "1.0",
                "exported_at": datetime.now().isoformat(),
                "site_id": site_id,
                "config": config
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in export_config: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


@router.post("/api/cookie-compliance/import")
async def import_config(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Import configuration from JSON
    """
    try:
        data = await request.json()
        site_id = data.get('site_id')
        import_data = data.get('import')
        
        if not site_id or not import_data:
            raise HTTPException(status_code=400, detail="site_id and import data required")

        await require_site_access(site_id, credentials)
        
        config = import_data.get('config', {})
        
        # Check if config exists
        existing = await db_pool.fetchrow(
            "SELECT id FROM cookie_banner_configs WHERE site_id = $1",
            site_id
        )
        
        if existing:
            # Update existing
            query = """
                UPDATE cookie_banner_configs SET
                    layout = $2,
                    primary_color = $3,
                    accent_color = $4,
                    text_color = $5,
                    bg_color = $6,
                    services = $7,
                    texts = $8,
                    consent_mode_enabled = $9,
                    consent_mode_default = $10,
                    updated_at = NOW()
                WHERE site_id = $1
                RETURNING id
            """
            result = await db_pool.fetchrow(
                query,
                site_id,
                config.get('layout', 'box_modal'),
                config.get('primary_color', '#7c3aed'),
                config.get('accent_color', '#9333ea'),
                config.get('text_color', '#333333'),
                config.get('bg_color', '#ffffff'),
                # services ist JSONB — der Pool hat keinen json-Codec, rohe Liste => DataError
                json.dumps(config.get('services', [])),
                json.dumps(config.get('texts', {})),
                config.get('consent_mode_enabled', True),
                json.dumps(config.get('consent_mode_default', {}))
            )
        else:
            return {"success": False, "error": "Site not found. Create configuration first."}
        
        return {
            "success": True,
            "imported": True,
            "site_id": site_id
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in import_config: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


# ============================================================================
# Phase 6: Auto-Reconsent, Bannerless Mode
# ============================================================================

@router.get("/api/cookie-compliance/reconsent-check/{site_id}")
async def check_reconsent_required(
    site_id: str,
    config_hash: str = None,
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Check if reconsent is required due to config changes

    Zwei ODER-verknuepfte Wahrheiten:
    1. Hash-Vergleich: Der Client schickt den config_hash, unter dem der
       Besucher zuletzt eingewilligt hat — weicht er vom gespeicherten ab,
       hat sich die Config geaendert → Reconsent.
    2. Site-weites Flag requires_reconsent: wird beim Config-Save mit
       geaendertem Hash gesetzt und in log_consent zurueckgesetzt.
    """
    try:
        query = """
            SELECT config_hash, requires_reconsent
            FROM cookie_banner_configs
            WHERE site_id = $1 AND is_active = true
        """
        try:
            row = await db_pool.fetchrow(query, site_id)
        except asyncpg.exceptions.UndefinedColumnError:
            # Migration fuer requires_reconsent noch nicht eingespielt —
            # dann ist der Hash-Vergleich die alleinige Wahrheit.
            logger.warning(
                "[Reconsent] Spalte requires_reconsent fehlt (Migration ausstehend) — "
                "nutze nur den Hash-Vergleich."
            )
            row = await db_pool.fetchrow(
                """
                SELECT config_hash, false AS requires_reconsent
                FROM cookie_banner_configs
                WHERE site_id = $1 AND is_active = true
                """,
                site_id,
            )

        if not row:
            return {"success": True, "requires_reconsent": False}

        current_hash = row['config_hash']
        requires_reconsent = row['requires_reconsent'] or False

        # Compare hashes if provided
        if config_hash and current_hash and config_hash != current_hash:
            requires_reconsent = True

        return {
            "success": True,
            "requires_reconsent": requires_reconsent,
            "current_hash": current_hash
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in check_reconsent_required: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


@router.get("/api/cookie-compliance/bannerless/{site_id}")
async def get_bannerless_config(
    site_id: str,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db_pool: asyncpg.Pool = Depends(get_db_connection)
):
    """
    Get bannerless mode configuration
    Only content blockers, no cookie banner
    """
    await require_site_access(site_id, credentials)
    try:
        query = """
            SELECT bannerless_mode
            FROM cookie_banner_configs
            WHERE site_id = $1 AND is_active = true
        """
        row = await db_pool.fetchrow(query, site_id)
        
        return {
            "success": True,
            "bannerless_mode": row['bannerless_mode'] if row else False
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in get_bannerless_config: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


# =============================================================================
# AUDIT-16/17: Consent Revocation & Revocation Analytics
# =============================================================================

class RevocationRequest(BaseModel):
    site_id: str = Field(..., min_length=1, max_length=255)
    visitor_id: str = Field(..., min_length=1, max_length=255)
    reason: Optional[str] = None

_revocation_rate_cache: Dict[str, Any] = {}

@router.post("/api/cookie-compliance/revoke")
async def revoke_consent(
    revocation: RevocationRequest,
    request: Request,
):
    """AUDIT-16: Widerruf einer erteilten Einwilligung (DSGVO Art. 7 Abs. 3)."""
    if not db_pool:
        return {"success": True, "message": "Revocation recorded (no db)"}
    try:
        await db_pool.execute(
            """INSERT INTO cookie_consent_logs
               (site_id, visitor_id, consent_categories, action, timestamp, user_agent)
               VALUES ($1, $2, $3, 'revoke', NOW(), $4)""",
            revocation.site_id,
            revocation.visitor_id,
            json.dumps({"necessary": True, "functional": False, "analytics": False, "marketing": False}),
            truncate_user_agent(request.headers.get("user-agent", ""))
        )
        return {"success": True, "action": "revoke", "site_id": revocation.site_id}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in revoke_consent: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


@router.get("/api/cookie-compliance/revocation-stats/{site_id}")
async def get_revocation_stats(
    site_id: str,
    days: int = 30,
    current_user: Dict = Depends(get_current_user_required),
):
    """AUDIT-17: Acceptance vs. Revocation Rate der letzten N Tage."""
    await require_site_access_user(site_id, current_user)
    if not db_pool:
        return {"site_id": site_id, "acceptance_rate": 0.0, "revocation_rate": 0.0, "total": 0, "days": days}
    try:
        rows = await db_pool.fetch(
            """SELECT action, COUNT(*) as cnt
               FROM cookie_consent_logs
               WHERE site_id = $1
                 AND timestamp >= NOW() - ($2 * INTERVAL '1 day')
               GROUP BY action""",
            site_id, days
        )
        counts = {r["action"]: r["cnt"] for r in rows}
        total = sum(counts.values())
        accept_count = counts.get("accept", 0) + counts.get(None, 0)
        revoke_count = counts.get("revoke", 0)
        return {
            "site_id": site_id,
            "days": days,
            "total": total,
            "accept_count": accept_count,
            "revoke_count": revoke_count,
            "acceptance_rate": round(accept_count / total, 4) if total else 0.0,
            "revocation_rate": round(revoke_count / total, 4) if total else 0.0,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in get_revocation_stats: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


# =============================================================================
# AUDIT-18: Per-Service Consent Tracking bereits im ConsentLog.services_accepted
# Zusätzlicher Endpoint: Per-Service Breakdown aus Logs
# =============================================================================

@router.get("/api/cookie-compliance/service-stats/{site_id}")
async def get_service_consent_stats(
    site_id: str,
    days: int = 30,
    current_user: Dict = Depends(get_current_user_required),
):
    """AUDIT-18: Per-Service Consent-Statistiken (welche Services wie oft akzeptiert)."""
    await require_site_access_user(site_id, current_user)
    if not db_pool:
        return {"site_id": site_id, "services": {}, "days": days}
    try:
        rows = await db_pool.fetch(
            """SELECT services_accepted
               FROM cookie_consent_logs
               WHERE site_id = $1
                 AND action IS DISTINCT FROM 'revoke'
                 AND timestamp >= NOW() - ($2 * INTERVAL '1 day')
                 AND services_accepted IS NOT NULL""",
            site_id, days
        )
        service_counts: Dict[str, int] = {}
        for row in rows:
            services = row["services_accepted"]
            if isinstance(services, str):
                try:
                    services = json.loads(services)
                except Exception:
                    continue
            if isinstance(services, list):
                for svc in services:
                    service_counts[svc] = service_counts.get(svc, 0) + 1
        return {"site_id": site_id, "days": days, "services": service_counts}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in get_service_consent_stats: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


# =============================================================================
# AUDIT-19: Rate-Limiting (max 100 Consent-Logs/Minute pro Site-ID)
# Redis Sliding Window (ZADD/ZREMRANGEBYSCORE)
# =============================================================================

import time as _time

_RATE_LIMIT_MAX = 100
_RATE_LIMIT_WINDOW_SECONDS = 60


async def check_rate_limit(site_id: str) -> bool:
    """Returns True if within rate limit, False if exceeded. Uses Redis ZADD sliding window."""
    if not redis_client:
        return True
    now = _time.time()
    key = f"rate_limit:consent:{site_id}"
    pipe = redis_client.pipeline()
    pipe.zremrangebyscore(key, 0, now - _RATE_LIMIT_WINDOW_SECONDS)
    pipe.zadd(key, {str(now): now})
    pipe.zcard(key)
    pipe.expire(key, _RATE_LIMIT_WINDOW_SECONDS * 2)
    results = await pipe.execute()
    count = results[2]
    if count > _RATE_LIMIT_MAX:
        await redis_client.zrem(key, str(now))
        return False
    return True


# =============================================================================
# AUDIT-24: Agency-Dashboard — Aggregierte Consent-Statistiken
# =============================================================================

@router.get("/api/cookie-compliance/agency/stats")
async def get_agency_stats(
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """AUDIT-24: Aggregierte Consent-Statistiken über alle verwalteten Sites."""
    user = await get_current_user_required(credentials)
    if not db_pool:
        return {"sites": [], "totals": {"total_impressions": 0, "acceptance_rate": 0.0}}
    user_id = int(user.get("id") or user.get("user_id"))
    try:
        rows = await db_pool.fetch(
            """SELECT
                 s.site_id,
                 s.total_impressions,
                 s.accepted_all,
                 s.rejected_all,
                 s.accepted_partial,
                 s.date
               FROM cookie_compliance_stats s
               INNER JOIN cookie_banner_configs c ON c.site_id = s.site_id AND c.user_id = $1
               WHERE s.date >= CURRENT_DATE - INTERVAL '30 days'
               ORDER BY s.date DESC""",
            user_id
        )
        site_map: Dict[str, Any] = {}
        for r in rows:
            sid = r["site_id"]
            if sid not in site_map:
                site_map[sid] = {"site_id": sid, "total_impressions": 0, "accepted_all": 0, "rejected_all": 0, "accepted_partial": 0}
            site_map[sid]["total_impressions"] += r["total_impressions"] or 0
            site_map[sid]["accepted_all"] += r["accepted_all"] or 0
            site_map[sid]["rejected_all"] += r["rejected_all"] or 0
            site_map[sid]["accepted_partial"] += r["accepted_partial"] or 0
        sites = list(site_map.values())
        for s in sites:
            total = s["total_impressions"]
            s["acceptance_rate"] = round((s["accepted_all"] + s["accepted_partial"]) / total, 4) if total else 0.0
        total_impressions = sum(s["total_impressions"] for s in sites)
        accepted = sum(s["accepted_all"] + s["accepted_partial"] for s in sites)
        return {
            "sites": sites,
            "totals": {
                "total_impressions": total_impressions,
                "acceptance_rate": round(accepted / total_impressions, 4) if total_impressions else 0.0,
                "site_count": len(sites),
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fehler in get_agency_stats: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Interner Fehler")


# =============================================================================
# AGENCY-01: Client attribution per site (Phase 10)
# =============================================================================

@router.patch("/api/cookie-compliance/agency/sites/{site_id}/client")
async def assign_client_to_site(
    site_id: str,
    body: ClientAssignRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """AGENCY-01: Assign client_name + client_email to a site owned by this agency."""
    user = await get_current_user_required(credentials)
    user_id = int(user.get("id") or user.get("user_id"))
    if not db_pool:
        raise HTTPException(status_code=503, detail="Datenbank nicht verfügbar.")
    result = await db_pool.execute(
        """UPDATE cookie_banner_configs
           SET client_name = $1,
               client_email = $2,
               updated_at = NOW()
           WHERE site_id = $3 AND user_id = $4""",
        body.client_name, body.client_email, site_id, user_id,
    )
    # asyncpg returns 'UPDATE N' string — 0 means site not owned by user
    if isinstance(result, str) and result.strip().upper().endswith(" 0"):
        raise HTTPException(status_code=404, detail="Site nicht gefunden oder nicht zugewiesen.")
    return {"ok": True, "site_id": site_id, "client_name": body.client_name, "client_email": body.client_email}


# =============================================================================
# AGENCY-02: Per-client grouping endpoint (Phase 10)
# Companion to /agency/stats — adds grouped view; existing endpoint untouched.
# =============================================================================

@router.get("/api/cookie-compliance/agency/clients")
async def get_agency_clients(
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """AGENCY-02: Aggregated stats grouped by client_name for the current agency."""
    user = await get_current_user_required(credentials)
    user_id = int(user.get("id") or user.get("user_id"))
    if not db_pool:
        return {"clients": []}
    rows = await db_pool.fetch(
        """SELECT
             c.client_name,
             c.client_email,
             COUNT(DISTINCT c.site_id)                                          AS site_count,
             COALESCE(SUM(s.total_impressions), 0)                              AS total_impressions,
             COALESCE(SUM(s.accepted_all + s.accepted_partial), 0)              AS total_accepted
           FROM cookie_banner_configs c
           LEFT JOIN cookie_compliance_stats s
                  ON s.site_id = c.site_id
                 AND s.date >= CURRENT_DATE - INTERVAL '30 days'
           WHERE c.user_id = $1 AND c.client_name IS NOT NULL
           GROUP BY c.client_name, c.client_email
           ORDER BY c.client_name""",
        user_id,
    )
    clients = []
    for r in rows:
        total = r["total_impressions"] or 0
        accepted = r["total_accepted"] or 0
        clients.append({
            "client_name": r["client_name"],
            "client_email": r["client_email"],
            "site_count": r["site_count"],
            "total_impressions": total,
            "total_accepted": accepted,
            "acceptance_rate": round(accepted / total, 4) if total else 0.0,
        })
    return {"clients": clients}


# =============================================================================
# AGENCY-03: Logo upload (Phase 10) — PNG only, 2 MB max
# =============================================================================

@router.post("/api/cookie-compliance/agency/logo")
async def upload_agency_logo(
    file: UploadFile = File(...),
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """AGENCY-03: Upload agency logo (PNG only, max 2 MB) and store path on users row."""
    user = await get_current_user_required(credentials)
    user_id = int(user.get("id") or user.get("user_id"))
    content = await file.read()
    if file.content_type != "image/png":
        raise HTTPException(status_code=400, detail="Nur PNG-Logos werden unterstützt (kein SVG/JPEG).")
    if len(content) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Logo zu groß (max 2 MB).")
    if not db_pool:
        raise HTTPException(status_code=503, detail="Datenbank nicht verfügbar.")
    info = await file_storage.save_file(
        user_id=user_id,
        file_content=content,
        original_filename=file.filename or "logo.png",
        system_id="logos",
    )
    await db_pool.execute(
        "UPDATE users SET agency_logo_path = $1 WHERE id = $2",
        info["relative_path"], user_id,
    )
    return {"relative_path": info["relative_path"], "filename": info["filename"]}


@router.get("/api/cookie-compliance/agency/logo")
async def get_agency_logo(
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """AGENCY-03: Return the logo URL if the agency has uploaded one."""
    user = await get_current_user_required(credentials)
    user_id = int(user.get("id") or user.get("user_id"))
    if not db_pool:
        return {"logo_url": None}
    row = await db_pool.fetchrow(
        "SELECT agency_logo_path FROM users WHERE id = $1", user_id
    )
    if not row or not row["agency_logo_path"]:
        return {"logo_url": None}
    return {"logo_url": "/api/cookie-compliance/agency/logo/file"}


@router.get("/api/cookie-compliance/agency/logo/file")
async def serve_agency_logo_file(
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """AGENCY-03: Serve the stored agency logo PNG via FileStorageService."""
    from fastapi.responses import Response as FastAPIResponse
    user = await get_current_user_required(credentials)
    user_id = int(user.get("id") or user.get("user_id"))
    if not db_pool:
        raise HTTPException(status_code=503, detail="Datenbank nicht verfügbar.")
    row = await db_pool.fetchrow(
        "SELECT agency_logo_path FROM users WHERE id = $1", user_id
    )
    if not row or not row["agency_logo_path"]:
        raise HTTPException(status_code=404, detail="Kein Logo hochgeladen.")
    logo_bytes = await file_storage.get_file(row["agency_logo_path"])
    if logo_bytes is None:
        raise HTTPException(status_code=404, detail="Logo-Datei nicht gefunden.")
    return FastAPIResponse(content=logo_bytes, media_type="image/png")


# =============================================================================
# AGENCY-02 + AGENCY-03: PDF report download per client (Phase 10)
# =============================================================================

_agency_pdf_generator = AgencyReportGenerator()


@router.get("/api/cookie-compliance/agency/client-report/{client_name}")
async def download_client_report(
    client_name: str,
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """AGENCY-02 + AGENCY-03: Stream a branded PDF report for one client."""
    user = await get_current_user_required(credentials)
    user_id = int(user.get("id") or user.get("user_id"))
    if not db_pool:
        raise HTTPException(status_code=503, detail="Datenbank nicht verfuegbar.")

    # 1. Fetch per-site rows for this client. last_scan_url is on cookie_banner_configs.
    #    Latest compliance_score per site via scan_history LEFT JOIN LATERAL.
    rows = await db_pool.fetch(
        """SELECT
             c.site_id,
             c.last_scan_url,
             sh.compliance_score,
             sh.scan_data
           FROM cookie_banner_configs c
           LEFT JOIN LATERAL (
               SELECT compliance_score, scan_data
               FROM scan_history
               WHERE user_id = c.user_id
                 AND url = c.last_scan_url
               ORDER BY scan_timestamp DESC
               LIMIT 1
           ) sh ON true
           WHERE c.user_id = $1 AND c.client_name = $2""",
        user_id, client_name,
    )

    # 2. Build the sites list for the generator.
    severity_rank = {"critical": 0, "high": 1, "medium": 2, "warning": 2, "low": 3, "info": 4}
    sites = []
    for r in rows:
        scan_data = r["scan_data"] or {}
        detected = scan_data.get("detected_issues", []) if isinstance(scan_data, dict) else []
        sorted_issues = sorted(
            detected,
            key=lambda i: severity_rank.get((i.get("severity") or "low").lower(), 9),
        )
        top_3 = [
            (i.get("title") or i.get("description") or "Unbekanntes Issue")
            for i in sorted_issues[:3]
        ]
        sites.append({
            "url": r["last_scan_url"] or r["site_id"],
            "compliance_score": r["compliance_score"],
            "top_issues": top_3,
        })

    # 3. Fetch agency logo bytes (if uploaded).
    logo_row = await db_pool.fetchrow(
        "SELECT agency_logo_path FROM users WHERE id = $1", user_id,
    )
    logo_bytes = None
    if logo_row and logo_row["agency_logo_path"]:
        logo_bytes = await file_storage.get_file(logo_row["agency_logo_path"])

    # 4. Generate the PDF.
    pdf_bytes = _agency_pdf_generator.generate(
        client_name=client_name,
        sites=sites,
        agency_logo_bytes=logo_bytes,
    )

    # 5. Stream it.
    safe_name = "".join(c for c in client_name if c.isalnum() or c in "-_") or "report"
    headers = {
        "Content-Disposition": f'attachment; filename="complyo_report_{safe_name}.pdf"',
    }
    return StreamingResponse(io.BytesIO(pdf_bytes), media_type="application/pdf", headers=headers)
