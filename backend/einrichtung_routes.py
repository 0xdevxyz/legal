"""
Einrichtungsstand je Website: sechs Schritte, jeder an einer Messung.

Vorgaenger war die "Compliance-Journey" (bis 11.12.2026): 13 Schritte aus einer
Vorlage, abgehakt per Klick, Schritt 1 verlangte ein Willkommensvideo, das es
nie gab. Daraus die Regel dieses Moduls: Kein Schritt wird vom Kunden
abgehakt. Erledigt ist, was gemessen ist, und jede Antwort nennt den Beleg
(Datum, Zahl, Fundstelle). Was sich nicht messen liess, heisst "unbekannt"
und nicht "offen" und schon gar nicht "erledigt".

Quellen:
  website       tracked_websites (Zeile des Kontos)
  pruefung      tracked_websites.last_scan_date / last_score
  rechtstexte   ausgeliefertes HTML der Startseite: Links zu Impressum und
                Datenschutzerklaerung. Gemessen wird der Link, nicht der Inhalt
                (den prueft der Scan).
  banner        cookie_consent_logs der letzten 30 Tage (echte Besucher), sonst
                das ausgelieferte HTML: cookie-compliance.js mit DIESER Kennung
  ueberwachung  tracked_websites.status und last_check_date (website_monitor)
  nachweis      nur wenn es einen Pruefnachweis gibt (nachweis_routes): Link
                auf /nachweis/<site_id>/ auf der Startseite oder der verlinkten
                Seite zur Barrierefreiheit

Das HTML wird hoechstens alle 15 Minuten je Website geholt (Zwischenspeicher im
Prozess), mit "frisch" fruehestens nach 60 Sekunden erneut. Abruf ueber
sicherer_abruf.hole, jede Umleitung einzeln gegen SSRF geprueft.
"""
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

from fastapi import APIRouter, Depends

import nachweis_routes
from accessibility_fix_saver import _als_user_id
from compliance_engine import sicherer_abruf
from dependencies import get_current_user, get_db
from site_id_utils import derive_site_id

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/einrichtung", tags=["einrichtung"])

ZWISCHENSPEICHER_SEKUNDEN = 15 * 60
FRISCH_FRUEHESTENS_SEKUNDEN = 60
ABRUF_SEKUNDEN = 8
ABRUF_MAX_BYTES = 2_000_000
EINWILLIGUNGEN_TAGE = 30
# Zugesagt ist eine woechentliche Ueberwachung (Daniel, 11.12.2026). Der Schritt
# gilt als erledigt, wenn sie in den letzten sieben Tagen lief, plus ein Tag
# Spielraum fuer den Lauf selbst. Vorher 3: das mass einen Tagestakt, den
# niemand mehr zusagt.
UEBERWACHUNG_TAGE = 8
BANNER_SKRIPT = "cookie-compliance.js"
# Wie cronjobs/betriebswaechter.kennung_steht_dabei: Next-Seiten (complyo.de
# selbst) tragen die Kennung maskiert in der RSC-Nutzlast, nicht als Attribut.
KENNUNG_NAEHE = 40
KOPFZEILE = {"User-Agent": "complyo-einrichtungspruefung/1.0 (+https://complyo.de)"}

# site_id -> (zeitpunkt_monotonic, messung)
_html_speicher: Dict[str, Tuple[float, Dict[str, Any]]] = {}

_ANKER = re.compile(r"<a\b([^>]*)>(.*?)</a>", re.IGNORECASE | re.DOTALL)
_HREF = re.compile(r"""href\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
_TAG = re.compile(r"<[^>]+>")


def kennung_steht_dabei(html: str, site_id: str) -> bool:
    stelle = html.find("data-site-id")
    while stelle != -1:
        if site_id in html[stelle:stelle + len("data-site-id") + KENNUNG_NAEHE]:
            return True
        stelle = html.find("data-site-id", stelle + 1)
    return False


def anker(html: str) -> List[Tuple[str, str]]:
    """(href, sichtbarer Text) aller Links, beides klein geschrieben."""
    treffer = []
    for attribute, inhalt in _ANKER.findall(html):
        href = _HREF.search(attribute)
        text = " ".join(_TAG.sub(" ", inhalt).split())
        treffer.append(((href.group(1) if href else "").lower(), text.lower()))
    return treffer


def _verlinkt(links: List[Tuple[str, str]], woerter: Tuple[str, ...]) -> bool:
    return any(any(w in href or w in text for w in woerter) for href, text in links)


def bewerte_html(html: str, site_id: str) -> Dict[str, Any]:
    """Was die Startseite selbst zeigt. Reine Funktion, damit sie testbar ist."""
    links = anker(html)
    return {
        "impressum": _verlinkt(links, ("impressum", "imprint", "legal-notice")),
        "datenschutz": _verlinkt(links, ("datenschutz", "privacy")),
        "banner_skript": BANNER_SKRIPT in html,
        "banner_kennung": BANNER_SKRIPT in html and kennung_steht_dabei(html, site_id),
        "nachweis": f"/nachweis/{site_id}/" in html,
        "barrierefreiheit_seite": next(
            (href for href, text in links
             if href and not href.startswith(("mailto:", "tel:", "#"))
             and ("barrierefrei" in href or "barrierefrei" in text
                  or "accessibility" in href)),
            None,
        ),
    }


def _gleicher_ort(a: str, b: str) -> bool:
    def wurzel(u: str) -> str:
        return (urlparse(u).hostname or "").removeprefix("www.")
    return bool(wurzel(a)) and wurzel(a) == wurzel(b)


async def miss_html(url: str, site_id: str, frisch: bool = False) -> Dict[str, Any]:
    """Startseite holen und bewerten, mit Zwischenspeicher."""
    jetzt = time.monotonic()
    alt = _html_speicher.get(site_id)
    if alt:
        alter = jetzt - alt[0]
        if alter < ZWISCHENSPEICHER_SEKUNDEN and not (frisch and alter >= FRISCH_FRUEHESTENS_SEKUNDEN):
            return alt[1]

    ziel = url if url.startswith(("http://", "https://")) else f"https://{url}"
    messung: Dict[str, Any] = {
        "geprueft_am": datetime.now(timezone.utc).isoformat(),
        "abrufbar": False,
        "grund": "",
    }
    abruf = await sicherer_abruf.hole(None, ziel, timeout=ABRUF_SEKUNDEN,
                                      max_bytes=ABRUF_MAX_BYTES, headers=KOPFZEILE)
    if abruf is None:
        messung["grund"] = "Startseite nicht erreichbar"
    elif abruf.status >= 400:
        messung["grund"] = f"Startseite antwortet mit HTTP {abruf.status}"
    else:
        html = abruf.text()
        messung.update(bewerte_html(html, site_id))
        messung["abrufbar"] = True
        # Der Pruefnachweis steht oft in der Erklaerung zur Barrierefreiheit,
        # nicht auf der Startseite. Eine Seite weiter, nur auf derselben Domain.
        unterseite = messung.pop("barrierefreiheit_seite", None)
        if not messung["nachweis"] and unterseite:
            adresse = urljoin(abruf.url, unterseite)
            if _gleicher_ort(adresse, abruf.url):
                zweite = await sicherer_abruf.hole(None, adresse, timeout=ABRUF_SEKUNDEN,
                                                   max_bytes=ABRUF_MAX_BYTES, headers=KOPFZEILE)
                if zweite is not None and zweite.status < 400 and f"/nachweis/{site_id}/" in zweite.text():
                    messung["nachweis"] = True
                    messung["nachweis_fundstelle"] = adresse
    _html_speicher[site_id] = (jetzt, messung)
    return messung


def _datum(wert: Any) -> str:
    if not wert:
        return ""
    if isinstance(wert, str):
        try:
            wert = datetime.fromisoformat(wert)
        except ValueError:
            return wert
    return wert.strftime("%d.%m.%Y")


def _schritt(schluessel: str, zustand: str, beleg: str) -> Dict[str, str]:
    return {"schluessel": schluessel, "zustand": zustand, "beleg": beleg}


def _ist_frisch(zeitpunkt: Any, tage: int) -> bool:
    if not zeitpunkt:
        return False
    if zeitpunkt.tzinfo is None:
        zeitpunkt = zeitpunkt.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - zeitpunkt <= timedelta(days=tage)


@router.get("/stand")
async def einrichtung_stand(website_id: Optional[str] = None, frisch: bool = False,
                            user: dict = Depends(get_current_user),
                            db=Depends(get_db)) -> Dict[str, Any]:
    uid = _als_user_id(user.get("user_id") or user.get("id"))
    zeilen = []
    if uid is not None:
        async with db.acquire() as conn:
            zeilen = await conn.fetch(
                """SELECT id, url, status, last_scan_date, last_score, last_check_date
                   FROM tracked_websites WHERE user_id = $1
                   ORDER BY is_primary DESC, created_at ASC""",
                uid,
            )
    if not zeilen:
        schritte = [_schritt("website", "offen", "Noch keine Website angelegt.")]
        schritte += [_schritt(s, "wartet", "") for s in
                     ("pruefung", "rechtstexte", "banner", "ueberwachung", "nachweis")]
        return {"website": None, "schritte": schritte, "erledigt": 0, "gesamt": 6,
                "html_geprueft_am": None}

    seite = next((z for z in zeilen if str(z["id"]) == str(website_id)), zeilen[0])
    url = seite["url"]
    site_id = derive_site_id(url)
    domain = re.sub(r"^https?://(www\.)?", "", url).rstrip("/")
    schritte = [_schritt("website", "erledigt", f"{domain} ist angelegt.")]

    if seite["last_scan_date"]:
        punkte = seite["last_score"]
        schritte.append(_schritt(
            "pruefung", "erledigt",
            f"Zuletzt geprüft am {_datum(seite['last_scan_date'])}"
            + (f", {round(punkte)} von 100 Punkten." if punkte is not None else ".")))
    else:
        schritte.append(_schritt("pruefung", "offen", "Für diese Website liegt noch keine Prüfung vor."))

    # Einwilligungen zaehlen nur, wenn die Bannerkonfiguration keinem anderen
    # Konto gehoert (Erstbesitz, cookie_compliance_routes.get_user_site_ids).
    # Sonst liesse sich ueber eine fremde Adresse deren Besucherzahl ablesen.
    async with db.acquire() as conn:
        besitzer = await conn.fetchrow(
            "SELECT user_id FROM cookie_banner_configs WHERE site_id = $1", site_id)
        eigen = besitzer is None or besitzer["user_id"] in (None, uid)
        einwilligungen = None
        if eigen:
            einwilligungen = await conn.fetchrow(
                f"""SELECT count(*) AS anzahl, max(timestamp) AS zuletzt
                    FROM cookie_consent_logs
                    WHERE site_id = $1 AND timestamp > now() - interval '{EINWILLIGUNGEN_TAGE} days'""",
                site_id)

    html = await miss_html(url, site_id, frisch=frisch)
    stand_html = f" (Startseite geprüft am {_datum(html['geprueft_am'])})"

    # Rechtstexte: verlinkt oder nicht. Ob der Text selbst taugt, sagt der Scan.
    if not html["abrufbar"]:
        schritte.append(_schritt("rechtstexte", "unbekannt", html["grund"] + "."))
    else:
        fehlt = [n for n, da in (("Impressum", html["impressum"]),
                                 ("Datenschutzerklärung", html["datenschutz"])) if not da]
        if fehlt:
            schritte.append(_schritt("rechtstexte", "offen",
                                     "Auf Ihrer Startseite fehlt ein Link zu: " + ", ".join(fehlt) + "."))
        else:
            schritte.append(_schritt("rechtstexte", "erledigt",
                                     "Impressum und Datenschutzerklärung sind auf Ihrer Startseite verlinkt"
                                     + stand_html + "."))

    # Banner: echte Einwilligungen sind der staerkere Beleg als der Quelltext.
    if einwilligungen and einwilligungen["anzahl"]:
        anzahl = einwilligungen["anzahl"]
        schritte.append(_schritt(
            "banner", "erledigt",
            f"{anzahl:,}".replace(",", ".") + f" Einwilligungen von Besuchern in den letzten "
            f"{EINWILLIGUNGEN_TAGE} Tagen, zuletzt am {_datum(einwilligungen['zuletzt'])}."))
    elif not html["abrufbar"]:
        schritte.append(_schritt("banner", "unbekannt", html["grund"] + "."))
    elif html["banner_kennung"]:
        schritte.append(_schritt("banner", "erledigt",
                                 "Der Einbaucode mit Ihrer Kennung steht auf der Startseite" + stand_html + "."))
    elif html["banner_skript"]:
        schritte.append(_schritt("banner", "offen",
                                 f"Der Einbaucode steht auf der Startseite, aber nicht mit Ihrer Kennung "
                                 f"„{site_id}“. Bitte den Code aus complyo neu kopieren."))
    else:
        schritte.append(_schritt("banner", "offen", "Auf Ihrer Startseite steht noch kein Einbaucode des Banners."))

    if seite["status"] != "active":
        schritte.append(_schritt("ueberwachung", "offen", "Die wöchentliche Überwachung ist für diese Website aus."))
    elif _ist_frisch(seite["last_check_date"], UEBERWACHUNG_TAGE):
        schritte.append(_schritt("ueberwachung", "erledigt",
                                 f"Zuletzt nachgesehen am {_datum(seite['last_check_date'])}."))
    elif seite["last_check_date"]:
        schritte.append(_schritt("ueberwachung", "offen",
                                 f"Die letzte Überwachung lief am {_datum(seite['last_check_date'])}, "
                                 f"seitdem nicht mehr."))
    else:
        schritte.append(_schritt("ueberwachung", "wartet",
                                 "Die erste Überwachung läuft innerhalb einer Woche nach dem Anlegen."))

    # Pruefnachweis: nur, wenn es einen gibt. Ein Link auf 404 waere schlimmer
    # als kein Link (siehe nachweis_links_routes).
    nachweis_da = bool(nachweis_routes._geheimnis()) and bool(await nachweis_routes._daten_fuer(site_id))
    if not nachweis_da:
        schritte.append(_schritt("nachweis", "entfaellt",
                                 "Ihr Prüfnachweis entsteht, sobald die erste Reparatur zur "
                                 "Barrierefreiheit gemessen ist."))
    elif not html["abrufbar"]:
        schritte.append(_schritt("nachweis", "unbekannt", html["grund"] + "."))
    elif html["nachweis"]:
        wo = html.get("nachweis_fundstelle")
        schritte.append(_schritt("nachweis", "erledigt",
                                 ("Der Link zum Prüfnachweis steht auf " + (wo if wo else "Ihrer Startseite"))
                                 + stand_html + "."))
    else:
        schritte.append(_schritt("nachweis", "offen",
                                 "Weder auf der Startseite noch auf der Seite zur Barrierefreiheit "
                                 "steht ein Link zu Ihrem Prüfnachweis."))

    zaehlbar = [s for s in schritte if s["zustand"] != "entfaellt"]
    return {
        "website": {"id": str(seite["id"]), "url": url, "site_id": site_id},
        "schritte": schritte,
        "erledigt": sum(1 for s in zaehlbar if s["zustand"] == "erledigt"),
        "gesamt": len(zaehlbar),
        "html_geprueft_am": html["geprueft_am"],
    }
