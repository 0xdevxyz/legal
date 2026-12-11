"""
Website Management Routes - Complyo
Handles tracked websites with persistence and limits
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import List, Dict, Any, Optional, Union
from datetime import datetime
from uuid import UUID
import asyncpg
import json
import re
import traceback
import logging
from dependencies import get_current_user
from compliance_engine.jurisdictions import (
    DEFAULT_JURISDICTION,
    is_supported_jurisdiction,
    normalize_jurisdiction,
)
from compliance_engine.sicherer_abruf import sichere_session

logger = logging.getLogger(__name__)

# Global references (set in main_production.py)
db_pool = None
auth_service = None

router = APIRouter(prefix="/api/v2/websites", tags=["websites"])


def _kritische_aus_pillar_scores(wert: Any) -> int:
    """
    Liest die critical-Zählung aus einem score_history-Eintrag — robust für
    den Altbestand, der in DREI Gestalten vorliegt:

      - Dict  {"accessibility": .., "critical_issues": ..}   (Writer in
        main_production; das Zielformat)
      - Dict ohne "critical_issues"                          (website_monitor,
        alter Mehrseiten-Rescore: rohes {pillar: score})
      - Liste [{"pillar": .., "score": ..}, ...]             (website_monitor,
        Einzelseiten-Ergebnis)

    Dazu kommt: asyncpg liefert JSONB ohne registrierten Codec als STRING —
    der frühere `isinstance(.., dict)`-Check lief deshalb auf JEDER Zeile ins
    Leere und meldete critical=0. Erst parsen, dann unterscheiden.

    Für Formen ohne critical-Information ist 0 "unbekannt", nicht "keine".
    """
    if isinstance(wert, str):
        try:
            wert = json.loads(wert)
        except (ValueError, TypeError):
            return 0
    if isinstance(wert, dict):
        try:
            return int(wert.get("critical_issues") or 0)
        except (ValueError, TypeError):
            return 0
    return 0

def _adresskern(url: str) -> str:
    """Adresse ohne Schema, ``www.`` und abschliessende Schraegstriche, klein.

    Muss zum regexp_replace in ``save_website`` passen: dieselbe Seite steht mal
    als ``https://x.de``, mal als ``https://www.x.de/`` in scan_history.
    """
    return re.sub(r"^https?://(www\.)?|/+$", "", (url or "").strip().lower())


# Pydantic Models
class WebsiteCreate(BaseModel):
    url: str
    # Der Score ist ein ERGEBNIS, keine Eigenschaft beim Anlegen.
    #
    # Als Pflichtfeld war er eine Sackgasse: eine Agentur, die zwanzig
    # Kundenseiten einpflegt und danach scannen will, bekam 422 "Field
    # required". Nur der Weg "erst scannen, dann anlegen" funktionierte —
    # genau der, den die Oberflaeche zufaellig geht.
    #
    # Jetzt optional mit 0 (= noch nicht bewertet). Aufrufer, die einen Score
    # mitschicken, verhalten sich unveraendert; die Aenderung kann nichts
    # brechen, sie erlaubt nur mehr.
    score: int = 0
    # "de" | "eu" — Feld weggelassen = Wert unangetastet lassen (bzw. Account-Default
    # erben beim Anlegen); explizit null/"" = Override löschen.
    jurisdiction: Optional[str] = None

class TrackedWebsite(BaseModel):
    id: Union[str, int, UUID]
    url: str
    last_score: int
    last_scan_date: Optional[str] = None
    scan_count: int
    is_primary: bool
    jurisdiction: Optional[str] = None  # Pro-Site-Override (None = Account-Default)
    effective_jurisdiction: Optional[str] = None  # aufgelöst: Site-Override oder Account-Default

class WebsitesResponse(BaseModel):
    success: bool
    websites: List[TrackedWebsite]

class WebsiteResponse(BaseModel):
    success: bool
    website: TrackedWebsite

@router.get("", response_model=WebsitesResponse)
async def get_websites(user=Depends(get_current_user)):
    """Get all tracked websites for the current user"""
    try:
        user_id = user["id"]

        async with db_pool.acquire() as conn:
            # Get tracked websites (inkl. effektiver Jurisdiction: Site-Override oder Account-Default)
            rows = await conn.fetch("""
                SELECT 
                    tw.id,
                    tw.url,
                    tw.last_score,
                    tw.last_scan_date,
                    tw.scan_count,
                    tw.is_primary,
                    tw.created_at,
                    tw.jurisdiction,
                    ul.jurisdiction AS account_jurisdiction
                FROM tracked_websites tw
                LEFT JOIN user_limits ul ON ul.user_id = tw.user_id
                WHERE tw.user_id = $1
                ORDER BY tw.is_primary DESC, tw.last_scan_date DESC
            """, user_id)
            
            websites = [
                {
                    "id": str(row["id"]),
                    "url": row["url"],
                    "last_score": int(row["last_score"]) if row["last_score"] is not None else 0,
                    "last_scan_date": row["last_scan_date"].isoformat() if row["last_scan_date"] else None,
                    "scan_count": int(row.get("scan_count", 0)) if row.get("scan_count") is not None else 0,
                    "is_primary": bool(row.get("is_primary", False)),
                    "jurisdiction": row.get("jurisdiction"),
                    "effective_jurisdiction": normalize_jurisdiction(
                        row.get("jurisdiction") or row.get("account_jurisdiction")
                    ),
                }
                for row in rows
            ]
            
            return {
                "success": True,
                "websites": websites
            }
            
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Error fetching websites: {str(e)}")
        print(traceback.format_exc())
        raise HTTPException(status_code=500, detail="Failed to fetch websites")

async def lege_zeile_an(conn, user_id, url: str, score, datum, anzahl: int = 1,
                        jurisdiction: Optional[str] = None):
    """Neue Zeile in tracked_websites, zaehlt user_limits.websites_count hoch.

    Die erste Website eines Kontos wird die primaere. Die Tarifgrenze prueft der
    Aufrufer: save_website antwortet mit 403, der Scan legt still nichts an.
    """
    website_count = await conn.fetchval(
        "SELECT COUNT(*) FROM tracked_websites WHERE user_id = $1", user_id)
    is_primary = (website_count == 0)
    # jurisdiction mit anlegen: ein beim Anlegen mitgesendeter Override ging
    # frueher verloren. NULL = kein Override (Account-Default gilt).
    website = await conn.fetchrow("""
        INSERT INTO tracked_websites (
            user_id, url, last_score, last_scan_date,
            scan_count, is_primary, jurisdiction
        )
        VALUES ($1, $2, $3, $4, $7, $5, $6)
        RETURNING
            id, url, last_score, last_scan_date,
            scan_count, is_primary, jurisdiction
    """, user_id, url, score, datum, is_primary, jurisdiction, anzahl)
    await conn.execute("""
        UPDATE user_limits
        SET websites_count = websites_count + 1
        WHERE user_id = $1
    """, user_id)
    return website


async def lege_banner_konfiguration_an(conn, user_id, url: str) -> None:
    """Vorgabe-Konfiguration des Banners fuer eine neu angelegte Website.

    Legt nichts an, wenn es zur Kennung schon eine gibt (Erstbesitz bleibt).
    Ein Fehler hier ist nicht kritisch und bricht das Anlegen nicht.
    """
    try:
        from urllib.parse import urlparse
        import json

        # Generate site_id from URL
        parsed_url = urlparse(url if url.startswith('http') else f'https://{url}')
        hostname = parsed_url.netloc or parsed_url.path
        hostname = hostname.replace('www.', '')
        site_id = hostname.replace('.', '-').lower()

        # Prüfe ob bereits eine Config existiert
        existing_config = await conn.fetchrow(
            "SELECT id FROM cookie_banner_configs WHERE site_id = $1",
            site_id
        )

        if not existing_config:
            # Farben der Website scrapen für Banner-Vorschlag
            scraped_primary = '#7c3aed'
            scraped_accent = '#8b5cf6'
            scraped_text = '#333333'
            scraped_bg = '#ffffff'
            try:
                from website_crawler import WebsiteCrawler
                from bs4 import BeautifulSoup
                from ssrf_protection import validate_url, SSRFError
                _crawl_url = url if url.startswith('http') else f'https://{url}'
                try:
                    _crawl_url = validate_url(_crawl_url)
                except SSRFError:
                    _crawl_url = None
                # Derselbe Weg wie Scan und Designer: erst die gerenderte
                # Seite (was Besucher sehen), Marke ungedunkelt; nur wenn
                # der Browser nichts liefert, der Quelltext-Extraktor.
                _gerendert_farben = None
                if _crawl_url:
                    from compliance_engine.markenfarben_gerendert import markenfarben_vorschlag
                    _gerendert_farben = await markenfarben_vorschlag(_crawl_url, timeout_s=15.0)
                if _gerendert_farben:
                    scraped_primary = _gerendert_farben['primary_color']
                    scraped_accent = _gerendert_farben['accent_color']
                    scraped_text = _gerendert_farben['text_color']
                    scraped_bg = _gerendert_farben['bg_color']
                    logger.info(f"✅ Farben gerendert für {url}: {scraped_primary} / {scraped_accent}")
                elif _crawl_url:
                    import aiohttp as _aiohttp
                    _timeout = _aiohttp.ClientTimeout(total=10)
                    async with sichere_session(timeout=_timeout) as _session:
                        async with _session.get(
                            _crawl_url,
                            headers={'User-Agent': 'Mozilla/5.0 (compatible; ComplyoBot/1.0)'},
                            allow_redirects=True
                        ) as _resp:
                            if _resp.status == 200:
                                _html = await _resp.text()
                                _soup = BeautifulSoup(_html, 'lxml')
                                _crawler = WebsiteCrawler()
                                _colors = _crawler.extract_brand_colors(_soup, _html)
                                if _colors.get('scraped'):
                                    scraped_primary = _colors['primary_color']
                                    scraped_accent = _colors['accent_color']
                                    scraped_text = _colors['text_color']
                                    scraped_bg = _colors['bg_color']
                                    logger.info(f"✅ Farben gescrapt für {url}: {scraped_primary} / {scraped_accent}")
            except Exception as _color_err:
                logger.warning(f"Farb-Scraping fehlgeschlagen (nicht kritisch): {_color_err}")

            # Erstelle Default-Cookie-Banner-Konfiguration
            default_texts = {
                "de": {
                    "title": "Datenschutz-Präferenz",
                    "description": "Wir benötigen Ihre Einwilligung, bevor Sie unsere Website weiter besuchen können.\n\nWenn Sie unter 16 Jahre alt sind und Ihre Einwilligung zu optionalen Services geben möchten, müssen Sie Ihre Erziehungsberechtigten um Erlaubnis bitten.\n\nWir verwenden Cookies und andere Technologien auf unserer Website. Einige von ihnen sind essenziell, während andere uns helfen, diese Website und Ihre Erfahrung zu verbessern.",
                    "accept_all": "Alle akzeptieren",
                    "reject_all": "Nur notwendige",
                    "accept_selected": "Speichern",
                    "settings": "Einstellungen",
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

            await conn.execute("""
                INSERT INTO cookie_banner_configs (
                    site_id, user_id, layout, primary_color, accent_color,
                    text_color, bg_color, button_style, position, width_mode,
                    texts, services, show_on_pages, geo_restriction,
                    auto_block_scripts, respect_dnt, cookie_lifetime_days,
                    show_branding, is_active, last_scan_url
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18, $19, $20)
            """,
                site_id,
                user_id,
                'box_modal',        # Default Layout
                scraped_primary,    # Primary Color (gescrapt oder Fallback)
                scraped_accent,     # Accent Color (gescrapt oder Fallback)
                scraped_text,       # Text Color
                scraped_bg,         # Background Color
                'rounded',    # Button Style
                'center',     # Position
                'boxed',      # Width Mode
                json.dumps(default_texts),
                json.dumps([]),  # Services - leer, wird durch Scan gefüllt
                json.dumps({"all": True, "exclude": []}),
                json.dumps({"enabled": False, "countries": []}),
                True,         # Auto-block scripts
                True,         # Respect DNT
                365,          # Cookie lifetime
                True,         # Show branding
                True,         # Is active
                url      # Last scan URL
            )
            logger.info(f"✅ Cookie-Banner-Config erstellt für site_id: {site_id}")
    except Exception as e:
        logger.warning(f"Cookie-Banner-Config konnte nicht erstellt werden: {e}")
        # Nicht kritisch - kann später manuell erstellt werden


async def lege_nach_scan_an(conn, user_id: int, url: str, score):
    """Website nach dem ersten angemeldeten Vollscan anlegen, wenn Platz ist.

    Anlass (12.12.2026, Konto 42): Wer die Adresse im Eingabefeld des
    Dashboards eintrug, bekam einen Scan samt Verlauf, aber keine Zeile in
    tracked_websites. Die legte nur der Einrichtungsassistent an. Folge: das
    Dashboard zeigte den Score, die Einrichtung blieb bei "Noch keine Website
    angelegt", und die woechentliche Ueberwachung lief nie an.

    Gibt (Zeile, neu_angelegt) zurueck. Zeile ist None, wenn die Tarifgrenze
    erreicht ist (der Scan einer weiteren Adresse bleibt ein einzelner Scan)
    oder das Anlegen scheitert.
    Wirft nicht, der Scan ist an dieser Stelle schon gespeichert.
    """
    try:
        # Dieselbe Seite steht mal mit, mal ohne www. oder Schraegstrich da:
        # dann gehoert der Scan an die vorhandene Zeile, keine zweite.
        vorhanden = await conn.fetchrow(
            """SELECT id FROM tracked_websites
               WHERE user_id = $1
                 AND regexp_replace(lower(url), '^https?://(www\\.)?|/+$', '', 'g') = $2
               ORDER BY is_primary DESC, created_at ASC LIMIT 1""",
            user_id, _adresskern(url))
        if vorhanden:
            return vorhanden, False
        grenze = await conn.fetchrow(
            "SELECT websites_max, websites_count FROM user_limits WHERE user_id = $1", user_id)
        if grenze and grenze["websites_count"] >= grenze["websites_max"]:
            return None, False
        website = await lege_zeile_an(conn, user_id, url, score, datetime.utcnow())
    except Exception as e:
        logger.error(f"Website {url} nach Scan nicht angelegt (Konto {user_id}): {e}")
        return None, False
    logger.info(f"Website {url} nach erstem Scan angelegt (Konto {user_id})")
    await lege_banner_konfiguration_an(conn, user_id, url)
    return website, True


@router.post("", response_model=WebsiteResponse)
async def save_website(data: WebsiteCreate, user=Depends(get_current_user)):
    """Save or update a tracked website"""
    try:
        user_id = user["id"]

        # Jurisdiction validieren.
        # Drei Fälle unterscheiden:
        #   - Feld nicht mitgesendet  -> jurisdiction_sent=False  -> Wert unangetastet lassen
        #   - explizit null oder ""   -> jurisdiction_sent=True, site_jurisdiction=None -> Override löschen
        #   - "de"/"eu"               -> jurisdiction_sent=True, site_jurisdiction=Wert  -> Override setzen
        jurisdiction_sent = "jurisdiction" in data.model_fields_set
        site_jurisdiction = None
        if data.jurisdiction:
            if not is_supported_jurisdiction(data.jurisdiction):
                raise HTTPException(
                    status_code=400,
                    detail=f"Unbekannte Jurisdiction '{data.jurisdiction}' (unterstützt: de, eu)"
                )
            site_jurisdiction = normalize_jurisdiction(data.jurisdiction)

        async with db_pool.acquire() as conn:
            # Check if website already exists
            existing = await conn.fetchrow("""
                SELECT id, scan_count, is_primary
                FROM tracked_websites
                WHERE user_id = $1 AND url = $2
            """, user_id, data.url)
            
            if existing:
                # Update existing website.
                # $5 = "Feld wurde mitgesendet?" — nur dann wird jurisdiction überhaupt
                # angefasst. So löscht ein Request ohne jurisdiction den Override NICHT,
                # ein Request mit explizitem null löscht ihn dagegen sehr wohl.
                website = await conn.fetchrow("""
                    UPDATE tracked_websites
                    SET
                        last_score = $1,
                        last_scan_date = $2,
                        scan_count = scan_count + 1,
                        jurisdiction = CASE WHEN $5 THEN $4 ELSE jurisdiction END
                    WHERE id = $3
                    RETURNING
                        id, url, last_score, last_scan_date,
                        scan_count, is_primary, jurisdiction
                """, data.score, datetime.utcnow(), existing["id"], site_jurisdiction, jurisdiction_sent)
            else:
                # Check user limits
                user_limits = await conn.fetchrow("""
                    SELECT websites_max, websites_count
                    FROM user_limits
                    WHERE user_id = $1
                """, user_id)
                
                if user_limits and user_limits["websites_count"] >= user_limits["websites_max"]:
                    raise HTTPException(
                        status_code=403,
                        detail=f"Website limit reached ({user_limits['websites_max']} websites)"
                    )
                
                # War die Seite schon gescannt, bevor sie getrackt wurde (Scan auf der
                # Startseite, Onboarding), gehoeren Wert und Datum des letzten Scans an
                # die neue Zeile. Sonst steht sie mit dem Platzhalter 0 und scan_count 1
                # als "geprueft mit 0" im Portfolio, obwohl Scans vorliegen: am
                # 06.10.2026 zeigte zahnarztpraxis-mittweida.de 0 bei drei Scans bis 73.
                # Nur beim Platzhalter (0): ein mitgesendeter echter Wert bleibt.
                start_score = data.score
                start_datum = datetime.utcnow()
                start_anzahl = 1
                if not data.score:
                    try:
                        konto = int(user_id)
                    except (ValueError, TypeError):
                        konto = None
                    vorher = None
                    if konto is not None:
                        vorher = await conn.fetchrow("""
                            SELECT compliance_score, scan_timestamp,
                                   COUNT(*) OVER () AS anzahl
                            FROM scan_history
                            WHERE user_id = $1
                              AND regexp_replace(lower(url), '^https?://(www\\.)?|/+$', '', 'g') = $2
                            ORDER BY scan_timestamp DESC
                            LIMIT 1
                        """, konto, _adresskern(data.url))
                    if vorher and vorher["compliance_score"] is not None:
                        start_score = int(round(float(vorher["compliance_score"])))
                        start_datum = vorher["scan_timestamp"] or start_datum
                        start_anzahl = int(vorher["anzahl"] or 1)

                website = await lege_zeile_an(
                    conn, user_id, data.url, start_score, start_datum, start_anzahl, site_jurisdiction)

                
                await lege_banner_konfiguration_an(conn, user_id, data.url)
                
                # Trigger Legal Text Generator für neue Website
                try:
                    from legal_text_generator import get_legal_text_generator
                    generator = get_legal_text_generator(conn)
                    logger.info(f"Legal Text Generator bereit für Website #{website['id']}")
                except Exception as e:
                    logger.warning(f"Legal Text Generator init fehlgeschlagen: {e}")
            
            # Account-Default für die Auflösung der effektiven Jurisdiction
            account_jurisdiction = await conn.fetchval("""
                SELECT jurisdiction FROM user_limits WHERE user_id = $1
            """, user_id)

            return {
                "success": True,
                "website": {
                    "id": str(website["id"]),
                    "url": website["url"],
                    "last_score": int(website["last_score"]) if website["last_score"] is not None else 0,
                    "last_scan_date": website["last_scan_date"].isoformat() if website["last_scan_date"] else None,
                    "scan_count": int(website.get("scan_count", 0)) if website.get("scan_count") is not None else 0,
                    "is_primary": bool(website.get("is_primary", False)),
                    "jurisdiction": website.get("jurisdiction"),
                    "effective_jurisdiction": normalize_jurisdiction(
                        website.get("jurisdiction") or account_jurisdiction
                    ),
                }
            }
            
    except HTTPException:
        raise
    except asyncpg.UniqueViolationError:
        # `tracked_websites.url` ist GLOBAL eindeutig — eine Domain gehoert
        # genau einem Konto. Das ist Absicht und passt zum Rest: Fixes,
        # Fix-Manifest und Pruefnachweis haengen alle an der site_id (der
        # Domain), nicht am Konto. Zwei Konten mit derselben Domain wuerden
        # sich Freigaben und Nachweis teilen.
        #
        # Falsch war nur die Antwort. Der Kunde bekam HTTP 500 "Failed to save
        # website" — ohne jeden Hinweis, was er tun soll. Beim Audit-Durchstich
        # ist genau das passiert, und es ist der wahrscheinlichste Fall
        # ueberhaupt: die Domain wurde frueher unter einem Testkonto oder von
        # der betreuenden Agentur angelegt.
        logger.info("Domain %s ist bereits einem anderen Konto zugeordnet", data.url)
        raise HTTPException(
            status_code=409,
            detail=(f"Die Domain {data.url} ist bereits einem complyo-Konto "
                    f"zugeordnet. Eine Domain kann immer nur von einem Konto "
                    f"betreut werden. Wenn sie Ihnen gehört, übernimmt der "
                    f"Support sie für Sie: support@complyo.de"),
        )
    except Exception as e:
        logger.error("Website %s konnte nicht gespeichert werden: %r",
                     getattr(data, "url", "?"), e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to save website")

@router.delete("/{website_id}")
async def delete_website(website_id: str, user=Depends(get_current_user)):
    """Delete a tracked website"""
    try:
        # ✅ FIX: Verwende Helper-Funktion für user_id
        user_id = user["id"]
        
        # Convert website_id to UUID
        try:
            from uuid import UUID as UUIDType
            website_uuid = UUIDType(website_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid website ID format")
        
        async with db_pool.acquire() as conn:
            # Check if website exists and belongs to user
            website = await conn.fetchrow("""
                SELECT id, is_primary
                FROM tracked_websites
                WHERE id = $1 AND user_id = $2
            """, website_uuid, user_id)
            
            if not website:
                raise HTTPException(status_code=404, detail="Website not found")

            # Plan-Typ bestimmen: Einzel-Pläne haben eine dauerhaft verknüpfte
            # Primärseite (Single-Domain-Lock). Agentur/Expert verwalten mehrere
            # Seiten frei und dürfen jede Seite — auch die primäre — entfernen.
            plan_row = await conn.fetchrow(
                "SELECT plan_type FROM user_limits WHERE user_id = $1", user_id
            )
            plan_type = (plan_row["plan_type"] if plan_row else None) or "free"
            is_agency = plan_type in ("agency", "expert")

            if website["is_primary"] and not is_agency:
                raise HTTPException(
                    status_code=403,
                    detail="Die primäre Website kann nicht gelöscht werden. Diese Verknüpfung ist dauerhaft. Bitte kontaktieren Sie den Support unter support@complyo.de für Änderungen."
                )

            # Delete website
            await conn.execute("""
                DELETE FROM tracked_websites
                WHERE id = $1
            """, website_uuid)

            # War die gelöschte Seite primär (nur bei Agentur/Expert möglich),
            # eine verbleibende Seite zur neuen Primärseite befördern, damit das
            # Dashboard weiterhin eine Standardseite hat.
            if website["is_primary"]:
                await conn.execute("""
                    UPDATE tracked_websites
                    SET is_primary = TRUE
                    WHERE id = (
                        SELECT id FROM tracked_websites
                        WHERE user_id = $1
                        ORDER BY created_at ASC
                        LIMIT 1
                    )
                """, user_id)

            # Zaehler aus dem Bestand setzen statt herunterzuzaehlen: am
            # 11.12.2026 stand er bei einem Agenturkonto auf 14 bei 17 Seiten.
            await conn.execute("""
                UPDATE user_limits
                SET websites_count = (
                    SELECT count(*) FROM tracked_websites WHERE user_id = $1
                )
                WHERE user_id = $1
            """, user_id)

            return {"success": True, "message": "Website deleted"}
            
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Error deleting website: {str(e)}")
        print(traceback.format_exc())
        raise HTTPException(status_code=500, detail="Failed to delete website")

@router.get("/{website_id}/last-scan")
async def get_last_scan(
    website_id: str,
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Get last scan for a website"""
    try:
        # ✅ FIX: Verwende Helper-Funktion für user_id
        user_id = user["id"]
        
        # Convert website_id to UUID
        try:
            from uuid import UUID as UUIDType
            website_uuid = UUIDType(website_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid website ID format")
        
        async with db_pool.acquire() as conn:
            # Verify website belongs to user
            website = await conn.fetchrow("""
                SELECT id FROM tracked_websites
                WHERE id = $1 AND user_id = $2
            """, website_uuid, user_id)
            
            if not website:
                raise HTTPException(status_code=404, detail="Website not found")
            
            # Get last scan
            scan = await conn.fetchrow("""
                SELECT scan_id, scan_data, compliance_score, 
                       critical_issues, warning_issues, total_risk_euro, scan_timestamp
                FROM scan_history
                WHERE website_id = $1
                ORDER BY scan_timestamp DESC
                LIMIT 1
            """, website_uuid)
            
            if not scan:
                raise HTTPException(status_code=404, detail="No scan history found")
            
            # Gespeicherte Scans tragen noch Eurobetraege je Befund; nach
            # draussen gehen sie nicht mehr (compliance_engine/rangstufe.py).
            from compliance_engine.rangstufe import ohne_eurobetraege
            daten = scan['scan_data']
            if isinstance(daten, str):
                try:
                    daten = json.loads(daten)
                except Exception:
                    daten = {}
            return {
                "success": True,
                "scan": {
                    "scan_id": scan['scan_id'],
                    "data": ohne_eurobetraege(daten),
                    "compliance_score": scan['compliance_score'],
                    "critical_issues": scan['critical_issues'],
                    "warning_issues": scan['warning_issues'],
                    "scan_timestamp": scan['scan_timestamp'].isoformat()
                }
            }
            
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Error getting last scan: {str(e)}")
        print(traceback.format_exc())
        raise HTTPException(status_code=500, detail="Failed to get last scan")

@router.get("/{website_id}/score-history")
async def get_score_history(
    website_id: str,
    days: int = 30,
    user=Depends(get_current_user)
):
    """
    Get score history for a website
    
    Args:
        website_id: Website ID
        days: Number of days to look back (default: 30)
    
    Returns:
        List of score history entries
    """
    try:
        user_id = user["id"]
        
        try:
            from uuid import UUID as UUIDType
            website_uuid = UUIDType(website_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid website ID format")
        
        async with db_pool.acquire() as conn:
            website = await conn.fetchrow("""
                SELECT id, url FROM tracked_websites
                WHERE id = $1 AND user_id = $2
            """, website_uuid, user_id)
            
            if not website:
                raise HTTPException(status_code=404, detail="Website not found")
            
            history = await conn.fetch("""
                SELECT 
                    scan_date as date,
                    overall_score as score,
                    pillar_scores,
                    id
                FROM score_history
                WHERE website_id = $1 AND user_id = $2
                  AND scan_date >= NOW() - ($3 || ' days')::INTERVAL
                ORDER BY scan_date ASC
            """, website_uuid, user_id, days)
            
            if not history:
                history = await conn.fetch("""
                    SELECT 
                        COALESCE(scan_date, scan_timestamp, created_at) as date,
                        COALESCE(overall_score, compliance_score)::int as score,
                        critical_issues as critical_count,
                        scan_data
                    FROM scan_history
                    WHERE (website_id = $1 OR url = $2) AND user_id = $3
                      AND COALESCE(scan_date, scan_timestamp, created_at) >= NOW() - ($4 || ' days')::INTERVAL
                    ORDER BY COALESCE(scan_date, scan_timestamp, created_at) ASC
                """, website_uuid, website["url"], user_id, days)
                
                return [
                    {
                        "date": entry["date"].isoformat() if entry["date"] else None,
                        "score": int(entry["score"]) if entry["score"] else 0,
                        "critical_count": entry["critical_count"] or 0,
                        "scan_type": "scan"
                    }
                    for entry in history
                ]
            
            result = []
            for entry in history:
                critical_count = _kritische_aus_pillar_scores(entry["pillar_scores"])
                result.append({
                    "date": entry["date"].isoformat() if entry["date"] else None,
                    "score": entry["score"] or 0,
                    "critical_count": critical_count,
                    "scan_type": "scored"
                })
            return result
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting score history: {e}")
        raise HTTPException(status_code=500, detail="Failed to get score history")


@router.get("/{website_id}/scan-status")
async def get_scan_status(
    website_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Gibt Rescan-Status einer Website zurück.
    Wird vom RescanRequiredBanner im Dashboard abgefragt.

    Returns:
        {
            rescan_required: bool,
            rescan_reason: str | null,
            last_scan: str | null,
            triggered_by: { id, title } | null
        }
    """
    try:
        user_id = current_user["id"]
        async with db_pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT
                    tw.rescan_required,
                    tw.rescan_reason,
                    tw.rescan_triggered_by,
                    lu.title AS legal_update_title,
                    sh.scan_date AS last_scan
                FROM tracked_websites tw
                LEFT JOIN legal_updates lu ON tw.rescan_triggered_by = lu.id
                LEFT JOIN LATERAL (
                    SELECT scan_date FROM scan_history
                    WHERE website_id = tw.id
                    ORDER BY scan_date DESC
                    LIMIT 1
                ) sh ON TRUE
                WHERE tw.id = $1::uuid
                  AND tw.user_id = $2
                """,
                website_id,
                user_id,
            )

            if not row:
                raise HTTPException(status_code=404, detail="Website nicht gefunden")

            triggered_by = None
            if row["rescan_triggered_by"]:
                triggered_by = {
                    "id": row["rescan_triggered_by"],
                    "title": row["legal_update_title"],
                }

            return {
                "rescan_required": bool(row["rescan_required"]),
                "rescan_reason": row["rescan_reason"],
                "last_scan": row["last_scan"].isoformat() if row["last_scan"] else None,
                "triggered_by": triggered_by,
            }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"get_scan_status error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Fehler beim Laden des Scan-Status")

