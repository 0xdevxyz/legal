"""Eine Route-Wache fuer jeden Browser, den complyo auf fremde Seiten loslaesst.

Befund Nachtschicht 01.12.2026 (H1): Die SSRF-Schranke vom 10.09. (sicherer_abruf,
ssrf_protection.validate_url) prueft nur die Startadresse und alles, was ueber
aiohttp/requests geht. Im Browser laedt die gepruefte Seite danach beliebige
Unterressourcen, folgt Umleitungen und fuehrt eigenes JavaScript aus. Ein Skript der
Seite konnte so `http://complyo-backend:8002/...`, 172.22.0.x oder den
Metadaten-Dienst anfragen, und das ueber den anonymen Gratis-Check der Startseite.
Eine Wache hatte nur der Tiefenscan (deep_cookie_scanner._route_wache).

Hier steht sie einmal, fuer alle: `await schuetze(page_oder_context)` direkt nach dem
Anlegen. Blockiert werden Anfragen an offensichtlich interne Ziele (ohne DNS, der
Handler laeuft je Anfrage): Namen ohne Punkt (Docker-Dienstnamen wie complyo-backend,
postgres, redis), localhost/.internal/.local, Metadaten-Namen und jede IP-Adresse, die
nicht global ist. Alles andere geht weiter (route.fallback, damit spaeter gesetzte
eigene Handler eines Moduls weiter greifen).
"""
import ipaddress
import logging
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

_INTERNE_NAMEN = {"localhost", "metadata", "metadata.google", "metadata.google.internal"}


def _loopback_erlaubt() -> bool:
    try:
        from ssrf_protection import _pruefstand_erlaubt_loopback
        return _pruefstand_erlaubt_loopback()
    except Exception:  # pragma: no cover
        return False


def host_ist_intern(host: str) -> bool:
    """True fuer Ziele, die ein Browser auf einer fremden Seite nie anfragen darf."""
    h = (host or "").lower().rstrip(".").strip("[]")
    if not h:
        return False
    # Nur der Pruefstand (SSRF_PRUEFSTAND_LOOPBACK=1) darf Loopback scannen.
    if _loopback_erlaubt() and h in ("localhost", "127.0.0.1", "::1"):
        return False
    if h in _INTERNE_NAMEN or h.endswith((".localhost", ".internal", ".local")):
        return True
    try:
        return not ipaddress.ip_address(h).is_global
    except ValueError:
        pass
    # Ein Name ohne Punkt loest nur im Docker-Netz auf (complyo-backend, postgres, redis).
    return "." not in h


async def route_wache(route) -> None:
    """Interne Ziele abbrechen, alles andere weiterreichen. Haengt nie."""
    try:
        url = route.request.url
        schema = urlparse(url).scheme
        if schema in ("http", "https", "ws", "wss") and host_ist_intern(urlparse(url).hostname or ""):
            logger.warning(f"Browser-Wache: internes Ziel blockiert: {url[:120]}")
            await route.abort("blockedbyclient")
            return
        await route.fallback()
    except Exception:
        try:
            await route.fallback()
        except Exception:
            pass


async def schuetze(ziel) -> None:
    """Wache auf eine Playwright-Page oder einen BrowserContext setzen."""
    await ziel.route("**/*", route_wache)
