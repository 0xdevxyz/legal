"""
Complyo Website Compliance Scanner
Comprehensive scanner for German website compliance (DSGVO, Impressum, Cookies, Accessibility)
"""

import aiohttp
import asyncio
from bs4 import BeautifulSoup
from typing import Dict, List, Any, Optional
from urllib.parse import urlparse
import re
from datetime import datetime
from dataclasses import dataclass, asdict, fields
import ssl
import certifi
import logging

logger = logging.getLogger(__name__)

# Import modulare Checks
from compliance_engine.checks import (
    check_impressum_compliance,
    check_datenschutz_compliance,
    check_cookie_compliance,
    check_barrierefreiheit_compliance,
    check_agb_compliance,
    check_shop_compliance,
    check_uwg_compliance,
    check_ai_act_transparency,
)
from compliance_engine.checks.ki_bild_nachweis_check import check_ki_bild_nachweis
from compliance_engine.checks.shop_check import detect_shop
from compliance_engine.browser_renderer import smart_fetch_html, detect_client_rendering
from compliance_engine.sicherer_abruf import hole
from compliance_engine.checks.cookie_check import consent_render_needed

# Import declarative (data-driven) checks — automatisch befüllbar durch den Legal-Change-Monitor
from compliance_engine.declarative_check_runner import run_declarative_checks
from compliance_engine import scan_kontext

# Import Legal Update Integration
# Das Modul importieren, NICHT den Namen: `from x import singleton` bindet
# den Wert im Augenblick des Imports — und das ist None, bevor
# main_production den Dienst anlegt. Die spaetere Zuweisung im anderen
# Modul erreicht diese Bindung nie.
# Wirkung hier: `if legal_update_integration:` war IMMER falsch — die
# aktiven Rechtsaenderungen wurden nie auf ein Scanergebnis angewendet.
from compliance_engine import legal_update_integration as _rechtsupdates

# Import Issue Grouper
from compliance_engine.issue_grouper import IssueGrouper

# Import TCF 2.2 Support
try:
    from compliance_engine.checks.tcf_check import check_tcf_compliance
    from compliance_engine.tcf_vendor_analyzer import tcf_vendor_analyzer
    TCF_AVAILABLE = True
except ImportError:
    TCF_AVAILABLE = False
    logger.warning("⚠️ TCF 2.2 module not available")

# Import centralized Score Calculator (✅ FIX: Einzige Source of Truth)
from compliance_engine.score_calculator import ScoreCalculator, PillarStatus
from compliance_engine.sicherer_abruf import sichere_session
from compliance_engine.context import ScanContext
from compliance_engine import messprotokoll as _messprotokoll
# Rechtsraum-Wissen "de", deshalb neben pflichten_katalog.py und nicht im
# Pruefkern (siehe tests/test_rechtsraum_waechter.py).
import bfsg_einordnung as _bfsg
from compliance_engine.jurisdictions import (
    DEFAULT_JURISDICTION,
    active_checks,
    active_pillars,
)
from compliance_engine.rechtsgrundlagen import (
    ANBIETERKENNZEICHNUNG,
    BARRIEREFREIHEIT_TECHNISCH,
    COOKIE_EINWILLIGUNG,
    DIREKTWERBUNG,
    grundlage,
)


def _grundlage_fuer_saeule(saeule: str) -> str:
    """Die Rechtsgrundlage eines saeulenweiten KI-Befundes.

    Vorher stand hier fest "DSGVO / DDG / BFSG": eine Aufzaehlung dreier
    Gesetze, von denen je nach Saeule hoechstens eines passte, und zwei davon
    ausserhalb Deutschlands gar nicht. Jetzt entscheidet die Saeule.
    """
    if saeule == "accessibility":
        return grundlage(BARRIEREFREIHEIT_TECHNISCH)
    if saeule == "cookies":
        return grundlage(COOKIE_EINWILLIGUNG)
    if saeule == "legal":
        return grundlage(ANBIETERKENNZEICHNUNG)
    return "DSGVO"


def _saeulen_details_modul():
    from . import saeulen_details
    return saeulen_details


@dataclass
class ComplianceIssue:
    category: str
    severity: str  # "critical", "warning", "info"
    title: str
    description: str
    risk_euro: int
    recommendation: str
    legal_basis: str
    auto_fixable: bool = False
    is_missing: bool = False  # True wenn komplettes Hauptelement fehlt
    screenshot_url: Optional[str] = None  # Screenshot des problematischen Elements
    element_html: Optional[str] = None  # HTML des Elements
    fix_code: Optional[str] = None  # Vorgeschlagener Fix-Code
    suggested_alt: Optional[str] = None  # AI-generierter Alt-Text
    image_src: Optional[str] = None  # Bild-URL
    effort: str = ""  # Bearbeitungsaufwand (v4.0): gering | mittel | experte
    metadata: Dict = None  # Zusätzliche Metadaten
    
    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}

# Bekannte Fremd-Schreibweisen -> die drei Stufen, die der ScoreCalculator kennt.
# Alles Unbekannte wird bewusst zu 'warning' statt still zu verschwinden.
_SEVERITY_ALIASE = {
    "critical": "critical",
    "error": "critical",
    "high": "critical",
    "serious": "critical",
    "warning": "warning",
    "moderate": "warning",
    "medium": "warning",
    "minor": "warning",
    "info": "info",
    "low": "info",
    "notice": "info",
}


def normalize_severities(issues: "List[ComplianceIssue]") -> "List[ComplianceIssue]":
    """
    Bringt jeden Befund auf critical/warning/info.

    Ohne das faellt ein Befund mit einer fremden Stufe (z.B. 'error') komplett
    aus Score UND Saeulen-Status heraus — er steht in der Liste, kostet aber
    nichts. Ein unbekannter Wert wird zu 'warning' hochgezogen, damit ein
    Mangel im Zweifel zaehlt statt zu verschwinden.
    """
    for issue in issues:
        roh = (getattr(issue, "severity", "") or "").strip().lower()
        normalisiert = _SEVERITY_ALIASE.get(roh)
        if normalisiert is None:
            logger.warning(
                f"Unbekannte Severity '{roh}' in '{getattr(issue, 'title', '')}' "
                f"— als 'warning' gewertet"
            )
            normalisiert = "warning"
        issue.severity = normalisiert
        # Ein Hinweis traegt kein Bussgeldrisiko. Die Risikosumme steht dem
        # Kunden als "Abmahnrisiko" gegenueber; ein Hinweis zur Handpruefung
        # ("Guetezeichen ohne verlinkten Nachweis erkannt", 1.000 EUR auf
        # osteopathie-limbach.de am 16.09.2026) hat darin nichts verloren,
        # weil niemand gemessen hat, ob ein Mangel vorliegt. Die Quellen
        # sind bereinigt; diese Zeile haelt die Regel, wenn die naechste
        # Quelle sie vergisst.
        if normalisiert == "info" and getattr(issue, "risk_euro", 0):
            issue.risk_euro = 0
    return issues


_DEDUP_UMLAUTE = (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"))


# "WCAG 1.2.2: " am Titelanfang beschreibt die Norm, nicht den Mangel —
# derselbe Fund mit und ohne dieses Praefix ist ein Fund.
_WCAG_PRAEFIX = re.compile(r"^\s*wcag\s*[\d.]+\s*[:\-–]\s*")


# Ein Mangel, den ein Check je nach Seite in zwei Fassungen meldet. Die
# Barrierefreiheitserklaerung fehlt auf der Startseite als Hinweis ("nur
# Pflicht fuer B2C-Dienste") und auf der Buchungsseite als Warnung ("BFSG
# §14"); beide standen am 16.09.2026 nebeneinander im selben Bericht von
# panoart360.de und osteopathie-limbach.de. Es ist EINE fehlende Erklaerung,
# und die strengere Fassung hat recht, weil sie den Beleg gesehen hat.
_MANGEL_STAEMME = ("barrierefreiheitserklaerungfehlt",)


def _dedup_key(issue) -> str:
    """
    Formunabhaengiger Schluessel eines Befunds.

    Zahlen, Trennzeichen und Umlaute fallen weg, damit "4 Formular-Felder ohne
    Label" und "4 Formularfelder ohne Label" als derselbe Mangel erkannt werden.

    Gruppiert wird ueber die SAEULE, nicht die Kategorie: "Video ohne
    Untertitel" kam einmal aus 'barrierefreiheit' und einmal aus
    'media_accessibility' — zwei Kategorien, eine Saeule, ein Mangel.
    """
    text = (getattr(issue, "title", "") or "").lower()
    text = _WCAG_PRAEFIX.sub("", text)
    for umlaut, ersatz in _DEDUP_UMLAUTE:
        text = text.replace(umlaut, ersatz)
    text = re.sub(r"[^a-z]", "", text)
    for stamm in _MANGEL_STAEMME:
        if text.startswith(stamm):
            text = stamm
            break
    saeule = ScoreCalculator.categorize(getattr(issue, "category", "") or "")
    return f"{saeule}|{text}"


# Felder, die einen Befund an ein konkretes Element binden. Traegt ein Issue
# eines davon, ist es eine Fundstelle mit eigenen Fix-Daten — keine
# Doppelmeldung, auch wenn zehn Geschwister denselben Titel haben.
_FUNDSTELLEN_FELDER = ("image_src", "suggested_alt", "fix_code", "screenshot_url")


def _ist_einzelfundstelle(issue) -> bool:
    """True, wenn der Befund ein konkretes Element mit eigenen Fix-Daten meint."""
    return any(
        (getattr(issue, feld, None) or "").strip()
        for feld in _FUNDSTELLEN_FELDER
    )


_SEVERITY_RANG = {"critical": 3, "warning": 2, "info": 1}


_LANDMARK_HEURISTIK_RE = re.compile(r'^\d+ Landmark-Regions fehlen$')


def _unterdruecke_globale_landmark_dopplung(issues: list) -> list:
    """Der ARIA-Checker-Sammelbefund weicht axe, sobald axe irgendwo auf der
    Site zu Landmarks gesprochen hat.

    Innerhalb EINER Seite unterdrueckt `check_barrierefreiheit_compliance`
    bereits den groben ARIA-Checker-Befund ("N Landmark-Regions fehlen"),
    wenn axe auf DERSELBEN Seite ein LANDMARKS-Merkmal gemeldet hat (siehe
    `_axe_merkmale` dort). Im Mehrseiten-Scan laeuft axe aus Zeitgruenden
    aber nicht auf jeder Unterseite — dann bleibt der grobe Befund fuer genau
    diese Seite stehen, waehrend eine ANDERE Seite bereits axes praezisen
    Befund traegt ("Kein <main>-Bereich vorhanden"). Im zusammengefuehrten
    Bericht standen beide Formulierungen nebeneinander, gemessen am
    16.09.2026 auf panoart360.de: axe auf der Startseite und /referenzen,
    der Sammelbefund auf /impressum, /impressum.html und dem Blogartikel.

    Hat axe auf IRGENDEINER Seite zu Landmarks gesprochen, ist die grobe
    Sammelmeldung fuer die ganze Site kein Erkenntnisgewinn mehr — axe hat
    das praezisere Bild bereits geliefert. Die Fundstellen der axe-Befunde
    bleiben davon unberuehrt.
    """
    def _feature_id(issue):
        meta = getattr(issue, "metadata", None) or {}
        return meta.get("feature_id") if isinstance(meta, dict) else None

    axe_hat_landmarks_gesagt = any(
        _feature_id(issue) == "LANDMARKS" for issue in issues
    )
    if not axe_hat_landmarks_gesagt:
        return issues

    return [
        issue for issue in issues
        if not _LANDMARK_HEURISTIK_RE.match(getattr(issue, "title", "") or "")
    ]


def dedupe_issues(issues: "List[ComplianceIssue]") -> "List[ComplianceIssue]":
    """
    Fasst Mehrfachmeldungen desselben Mangels zu einer zusammen.

    Es gewinnt die schwerwiegendste Variante — ein Mangel, den ein Checker als
    critical und ein anderer als warning meldet, bleibt critical. Die Reihenfolge
    der uebrigen Befunde bleibt erhalten.
    """
    beste = {}
    reihenfolge = []
    fundstellen = {}  # key -> Seiten, auf denen derselbe Mangel auftrat

    def _seite_von(iss):
        meta = getattr(iss, "metadata", None) or {}
        return meta.get("page_url")

    for issue in issues:
        if _ist_einzelfundstelle(issue):
            # Konkretes Element mit eigenen Fix-Daten — jede Fundstelle bleibt
            # erhalten, sonst verliert die Alt-Text-Pipeline ihre Bilder.
            reihenfolge.append(id(issue))
            beste[id(issue)] = issue
            continue
        key = _dedup_key(issue)
        if not key.split("|", 1)[1]:
            # kein verwertbarer Titel → nicht zusammenfassen
            reihenfolge.append(id(issue))
            beste[id(issue)] = issue
            continue

        seite = _seite_von(issue)
        if seite:
            fundstellen.setdefault(key, [])
            if seite not in fundstellen[key]:
                fundstellen[key].append(seite)

        vorhanden = beste.get(key)
        if vorhanden is None:
            beste[key] = issue
            reihenfolge.append(key)
            continue
        neu_rang = _SEVERITY_RANG.get(getattr(issue, "severity", ""), 0)
        alt_rang = _SEVERITY_RANG.get(getattr(vorhanden, "severity", ""), 0)
        if neu_rang > alt_rang:
            beste[key] = issue

    # Fundstellen an den ueberlebenden Befund heften. Das ist der eigentliche
    # Gewinn der Mehrseiten-Pruefung: nicht MEHR Befunde, sondern zu wissen,
    # auf welchen Seiten derselbe Mangel zu beheben ist.
    ergebnis = []
    for k in reihenfolge:
        iss = beste[k]
        seiten = fundstellen.get(k) or []
        if len(seiten) > 1:
            iss.metadata = {
                **(iss.metadata or {}),
                "fundstellen": seiten,
                "seiten_betroffen": len(seiten),
            }
        ergebnis.append(iss)
    return ergebnis


def _zeitnot_hinweis(nicht_geschafft: "List[str]") -> Dict[str, Any]:
    """
    Beschreibt offen gebliebene Unterseiten fuer den Report.

    Ein Teilergebnis darf nicht so aussehen wie ein vollstaendiges: sonst liest
    der Kunde "3 Seiten geprueft, alles sauber", wo in Wahrheit 17 Seiten nie
    angefasst wurden.
    """
    if not nicht_geschafft:
        return {}
    return {
        "unvollstaendig": True,
        "nicht_geprueft": nicht_geschafft,
        "zeitnot_hinweis": (
            f"{len(nicht_geschafft)} Unterseite(n) konnten im Zeitrahmen dieses "
            f"Scans nicht geprueft werden. Die Bewertung stuetzt sich auf die "
            f"tatsaechlich geprueften Seiten."
        ),
    }


# Registry-Namen, die ein einzelnes Pruefmodul mitbedient.
# Siehe jurisdictions.JURISDICTION_PROFILES.
MODUL_DECKT_AB = {"shop": ("pangv", "widerruf")}


def _banner_anbieter(html, request_urls):
    """Banner-Name fuer das Scan-Ergebnis; ein Fehler hier darf nie den Scan kosten."""
    try:
        from compliance_engine.banner_erkennung import erkenne
        return erkenne(html, request_urls)
    except Exception as e:  # pragma: no cover
        logger.warning("Banner-Erkennung fehlgeschlagen: %s", e)
        return None


class ComplianceScanner:
    def __init__(self):
        self.session = None
        self._startseiten_html = None
        
    async def __aenter__(self):
        # Create SSL context
        ssl_context = ssl.create_default_context(cafile=certifi.where())
        connector = aiohttp.TCPConnector(ssl=ssl_context)
        self.session = sichere_session(
            timeout=aiohttp.ClientTimeout(total=55),
            connector=connector,
            headers={
                'User-Agent': 'Complyo-Scanner/2.0 (Compliance Bot; +https://complyo.de/scanner)'
            }
        )
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    # ------------------------------------------------------------------
    # Mehrseiten-Pruefung
    # ------------------------------------------------------------------
    # Checks, die pro Unterseite etwas Neues finden koennen. Alles andere
    # (SSL, Security-Header, Cookie-Banner, Impressums-Existenz, KI-Systeme)
    # gilt seitenweit und wird nur auf der Startseite geprueft.
    SEITENSPEZIFISCHE_KATEGORIEN = {
        "barrierefreiheit", "media_accessibility", "tastaturbedienung",
        "kontraste", "shop", "uwg", "datenschutz",
        # KI-Bilder stehen auf Unterseiten haeufiger als auf der Startseite
        # (Leistungsseiten, Blog). Ohne diesen Eintrag faellt jeder Fund
        # ausserhalb der Startseite stumm heraus.
        "ai_act_transparency",
    }

    # Zeitbudgets (eingefuehrt 01.09.2026 nach dem Totalausfall an
    # zua-zwickau.de: 389 s Scan gegen 300 s Endpunkt-Abbruch = kein Ergebnis).
    #
    # Der Grundsatz: ein langsamer Einzelcheck kostet seinen eigenen Befund,
    # nicht den ganzen Scan. Ein Teilergebnis ist immer besser als ein Fehler.
    CHECK_ZEITBUDGET = 60.0        # je Einzelcheck auf einer Unterseite
    SEITE_ZEITBUDGET = 90.0        # je Unterseite insgesamt
    SEITENSUCHE_ZEITBUDGET = 45.0  # fuer das Finden der Unterseiten
    # Gesamtbudget eines Mehrseiten-Scans. Muss unter dem Abbruch des Aufrufers
    # liegen (/api/v2/analyze bricht bei 300 s ab): laeuft ZUERST unsere Frist
    # ab, liefern wir ein Teilergebnis; laeuft zuerst seine ab, faellt alles weg.
    GESAMT_ZEITBUDGET = 265.0
    # Was der Unterseiten-Phase mindestens bleibt, auch wenn Startseite und
    # Seitensuche schon viel verbraucht haben — sonst waere sie wertlos.
    MEHRSEITEN_MINDESTZEIT = 30.0

    async def _pruefe_unterseite(self, seite_url: str, klasse: str) -> "List[ComplianceIssue]":
        """
        Schlanke Pruefung einer Unterseite.

        Gibt Issues zurueck, die bereits mit der Fundstelle versehen sind —
        ohne page_url waere im Report nicht erkennbar, WO der Mangel sitzt,
        und der Nutzer muesste jede Seite selbst suchen.
        """
        from .checks.barrierefreiheit_check import check_barrierefreiheit_compliance_smart
        from .checks.ki_bild_nachweis_check import check_ki_bild_nachweis
        from .checks.shop_check import check_shop_compliance
        from .declarative_check_runner import run_declarative_checks

        issues: "List[ComplianceIssue]" = []
        try:
            seite = await self._fetch_page(seite_url)
            if not seite or seite.get("status_code", 0) >= 400:
                logger.info(f"Unterseite nicht auswertbar: {seite_url}")
                return []
            html = seite["content"]
            soup = BeautifulSoup(html, "html.parser")
        except Exception as e:
            logger.warning(f"Unterseite {seite_url} nicht abrufbar: {e}")
            return []

        # Jeder Check bekommt sein eigenes Budget. Reisst einer es, faellt SEIN
        # Befund weg und die uebrigen Checks liefern weiter — vorher zog ein
        # haengender Check die ganze Seite und damit den ganzen Scan mit.
        async def _mit_budget(name: str, koroutine):
            try:
                return await asyncio.wait_for(koroutine, timeout=self.CHECK_ZEITBUDGET)
            except asyncio.TimeoutError:
                logger.warning(
                    f"⏱️ Check '{name}' auf {seite_url} nach {self.CHECK_ZEITBUDGET:.0f}s "
                    f"abgebrochen — die uebrigen Checks laufen weiter."
                )
                return []

        aufgaben = [_mit_budget(
            "barrierefreiheit",
            check_barrierefreiheit_compliance_smart(seite_url, html, self.session),
        )]
        # Shop-Pflichten nur dort, wo verkauft wird — auf einer Impressumsseite
        # nach dem Bestellbutton zu suchen, ergibt keinen Sinn.
        if klasse in ("interaktion", "angebot"):
            aufgaben.append(_mit_budget(
                "shop", check_shop_compliance(seite_url, soup, self.session)))
        # Unterseiten werden ohne Browser geholt; der Kontext stuetzt sich hier
        # auf das statische HTML. Das ist die schwaechere, aber ehrliche Quelle:
        # was nicht belegt ist, wird nicht behauptet.
        unterseiten_kontext = scan_kontext.ermittle(soup, html=html)
        aufgaben.append(_mit_budget(
            "declarative",
            run_declarative_checks(
                seite_url, soup, self.session, kontext=unterseiten_kontext
            ),
        ))
        aufgaben.append(_mit_budget("ki_bild", check_ki_bild_nachweis(
            seite_url, soup, self.session,
            bereits_geprueft=getattr(self, "_ki_bilder_gesehen", None),
        )))

        ergebnisse = await asyncio.gather(*aufgaben, return_exceptions=True)

        known = {fld.name for fld in fields(ComplianceIssue)}
        for erg in ergebnisse:
            if isinstance(erg, Exception):
                logger.warning(f"Check auf {seite_url} fehlgeschlagen: {erg}")
                continue
            for roh in (erg or []):
                if isinstance(roh, ComplianceIssue):
                    issue = roh
                else:
                    kwargs = {k: v for k, v in roh.items() if k in known}
                    extra = {k: v for k, v in roh.items() if k not in known}
                    issue = ComplianceIssue(**kwargs)
                    if extra:
                        issue.metadata = {**(issue.metadata or {}), **extra}
                if issue.category not in self.SEITENSPEZIFISCHE_KATEGORIEN:
                    continue
                # Fundstelle festhalten
                issue.metadata = {**(issue.metadata or {}), "page_url": seite_url}
                issues.append(issue)
        return issues

    async def scan_website_multipage(
        self, url: str, max_seiten: int = 10, progress_token: "Optional[str]" = None,
        zeitbudget: "Optional[float]" = None,
        unternehmensprofil: "Optional[Dict[str, Any]]" = None,
    ) -> Dict[str, Any]:
        """
        Prueft Startseite plus die rechtlich relevantesten Unterseiten.

        Args:
            url:        Startseite
            max_seiten: Budget fuer Unterseiten (0 = wie scan_website)
            zeitbudget: Sekunden fuer den GESAMTEN Scan (Startseite + Seitensuche
                        + Unterseiten). Was die Startseite verbraucht hat, geht
                        von der Unterseiten-Phase ab; laeuft die Frist ab, werden
                        die offenen Seiten abgebrochen und das Ergebnis der
                        fertigen Seiten ausgeliefert (Teilergebnis statt
                        Totalausfall). None = GESAMT_ZEITBUDGET.

        Returns:
            Das Ergebnis von scan_website, ergaenzt um die Unterseiten-Befunde
            und einen Block `pages_scanned`. Score und Saeulen werden ueber
            ALLE Seiten neu berechnet.
        """
        from .page_discovery import entdecke_seiten

        beginn = datetime.now()
        gesamtbudget = self.GESAMT_ZEITBUDGET if zeitbudget is None else zeitbudget
        def _restzeit() -> float:
            return gesamtbudget - (datetime.now() - beginn).total_seconds()

        ergebnis = await self.scan_website(
            url, progress_token=progress_token, unternehmensprofil=unternehmensprofil,
        )
        if max_seiten <= 0 or ergebnis.get("scan_status") == "error" or ergebnis.get("error"):
            return ergebnis

        try:
            entdeckung = await asyncio.wait_for(
                entdecke_seiten(
                    url,
                    html=getattr(self, "_startseiten_html", None),
                    session=self.session,
                    max_seiten=max_seiten,
                ),
                timeout=max(5.0, min(self.SEITENSUCHE_ZEITBUDGET, _restzeit())),
            )
        except asyncio.TimeoutError:
            logger.warning(
                f"⏱️ Seitensuche fuer {url} abgebrochen (Restzeit aufgebraucht) — "
                f"Ergebnis der Startseite wird ausgeliefert."
            )
            return ergebnis
        except Exception as e:
            logger.warning(f"Seitensuche fehlgeschlagen, bleibe bei der Startseite: {e}")
            return ergebnis

        if not entdeckung.seiten:
            ergebnis["pages_scanned"] = {
                "total": 1, "urls": [url],
                "note": "Keine weiteren prüfenswerten Unterseiten gefunden.",
            }
            return ergebnis

        # Unterseiten parallel, aber gedrosselt — wir sind Gast auf fremden Servern.
        from . import scan_progress as _fortschritt
        from urllib.parse import urlparse as _urlparse

        def _seitenlabel(u: str) -> str:
            pfad = _urlparse(u).path or "/"
            return "Startseite" if pfad in ("", "/") else pfad

        if progress_token:
            _fortschritt.setze_phase(progress_token, "Unterseiten werden geprüft")
            _fortschritt.registriere_checks(
                progress_token, "Mehrseiten-Prüfung",
                ["Unterseiten entdecken (Sitemap)"] + [_seitenlabel(s.url) for s in entdeckung.seiten],
            )
            _fortschritt.melde(progress_token, "Mehrseiten-Prüfung", "Unterseiten entdecken (Sitemap)")

        semaphor = asyncio.Semaphore(4)

        async def eine(seite):
            async with semaphor:
                try:
                    return await asyncio.wait_for(
                        self._pruefe_unterseite(seite.url, seite.klasse),
                        timeout=self.SEITE_ZEITBUDGET,
                    )
                except asyncio.TimeoutError:
                    logger.warning(
                        f"⏱️ Unterseite {seite.url} nach {self.SEITE_ZEITBUDGET:.0f}s "
                        f"abgebrochen — der Scan laeuft mit den uebrigen Seiten weiter."
                    )
                    return []
                finally:
                    _fortschritt.melde(progress_token, "Mehrseiten-Prüfung", _seitenlabel(seite.url))

        # Frist fuer die gesamte Unterseiten-Phase. Was bis dahin fertig ist,
        # kommt ins Ergebnis; der Rest wird abgebrochen. Ein Kunde mit 40
        # Unterseiten im Tarif bekommt so einen ehrlichen Teilbefund statt
        # eines HTTP 504, hinter dem gar nichts steht.
        frist = max(self.MEHRSEITEN_MINDESTZEIT, _restzeit())
        # Reihenfolge bleibt die der Seitensuche (nach rechtlicher Relevanz) —
        # asyncio.wait gibt Mengen zurueck, der Report soll aber nicht bei jedem
        # Lauf eine andere Seitenliste zeigen.
        laeufe = [(seite, asyncio.ensure_future(eine(seite))) for seite in entdeckung.seiten]
        fertig, offen = await asyncio.wait([t for _, t in laeufe], timeout=frist)
        for task in offen:
            task.cancel()
        if offen:
            await asyncio.gather(*offen, return_exceptions=True)
            logger.warning(
                f"⏱️ Mehrseiten-Frist ({frist:.0f}s) erreicht: {len(offen)} von "
                f"{len(entdeckung.seiten)} Unterseiten nicht geprueft — "
                f"Teilergebnis wird ausgeliefert."
            )

        neue: "List[ComplianceIssue]" = []
        geprueft = [url]
        nicht_geschafft = []
        for seite, task in laeufe:
            if task not in fertig:
                nicht_geschafft.append(seite.url)
                continue
            try:
                liste = task.result()
            except Exception as e:
                logger.warning(f"Unterseite {seite.url} fehlgeschlagen: {e}")
                continue
            geprueft.append(seite.url)
            neue.extend(liste)

        # Messprotokoll der Unterseiten mit dem der Startseite zusammenfuehren;
        # die Rohsaetze bleiben nicht im Ergebnis (scan_data wuerde sonst je
        # Seite um die ganze Regelliste wachsen).
        neue, neue_saetze = _messprotokoll.ziehe(neue)
        alle_saetze = list(ergebnis.pop("messprotokoll", None) or []) + neue_saetze
        ergebnis["positive_checks"] = _messprotokoll.positive_checks(
            alle_saetze, seiten_gesamt=len(geprueft),
            ausser=_messprotokoll.verletzte_regeln(
                list(ergebnis.get("issues") or []) + list(neue)
            ),
        )

        if not neue:
            ergebnis["pages_scanned"] = {
                "total": len(geprueft), "urls": geprueft,
                **_zeitnot_hinweis(nicht_geschafft),
            }
            return ergebnis

        # Bestehende Startseiten-Issues zurueckholen und zusammenfuehren.
        alt_dicts = ergebnis.get("issues") or []
        known = {fld.name for fld in fields(ComplianceIssue)}
        alt: "List[ComplianceIssue]" = []
        for d in alt_dicts:
            kwargs = {k: v for k, v in d.items() if k in known}
            extra = {k: v for k, v in d.items() if k not in known}
            iss = ComplianceIssue(**kwargs)
            if extra:
                iss.metadata = {**(iss.metadata or {}), **extra}
            iss.metadata = {**(iss.metadata or {}), "page_url": iss.metadata.get("page_url", url)}
            alt.append(iss)

        alle = normalize_severities(alt + neue)
        alle = _unterdruecke_globale_landmark_dopplung(alle)
        # Derselbe Mangel auf fuenf Unterseiten ist EINE Aufgabe, nicht fuenf.
        # dedupe_issues fasst ueber die Saeule zusammen; die erste Fundstelle
        # bleibt erhalten, die Anzahl merken wir uns separat.
        vor_dedup = len(alle)
        alle = dedupe_issues(alle)
        # Unterseiten-Befunde tragen die Einordnung der Startseite nach;
        # fuer die Startseiten-Befunde ist der Aufruf idempotent.
        alle = _bfsg.anwenden(alle, ergebnis.get("bfsg_einordnung"))
        # Verbraucherpflichten nach Profil (b2b_profil.py), nur Rechtsraum "de".
        if (ergebnis.get("jurisdiction") or "de") == "de":
            import b2b_profil as _b2b_profil
            alle = _b2b_profil.anwenden(alle, unternehmensprofil)

        # Ungeprüfte Säulen aus dem Erst-Scan durchreichen: scheiterte dort z.B.
        # der axe-Check, lag für die Säule KEINE Evidenz vor (Status UNVERIFIED).
        # Ohne diese Menge rechnete der Mehrseiten-Rescore die Säule wieder auf
        # 100/compliant hoch — genau die falsche Entwarnung, die das
        # UNVERIFIED-Prinzip verhindern soll. Liefern Unterseiten Issues für die
        # Säule, gewinnen die Issues (echte Evidenz schlägt fehlende Evidenz).
        unverified_pillars = {
            pillar for pillar, status in (ergebnis.get("pillar_status") or {}).items()
            if status == PillarStatus.UNVERIFIED
        }

        _scores = ScoreCalculator.compute_with_status(alle, unverified_pillars)
        ergebnis["issues"] = [asdict(i) for i in alle]
        ergebnis["overall_score"] = _scores["overall_score"]
        ergebnis["compliance_score"] = _scores["overall_score"]
        # EIN Format für pillar_scores: dieselbe Liste wie beim Einzelseiten-Scan
        # (scan_website, s.u.). Vorher stand hier das rohe Dict {pillar: score} —
        # je nach Scan-Weg landeten dadurch zwei Formate in score_history, und
        # das Dashboard fand seine Säulen nicht (.find() auf einem Dict).
        ergebnis["pillar_scores"] = [
            {
                "pillar": pillar,
                "score": round(score),
                "status": _scores["pillar_status"].get(pillar),
            }
            for pillar, score in _scores["pillar_scores"].items()
        ]
        ergebnis["pillar_status"] = _scores["pillar_status"]
        # Was je Saeule offen ist und warum eine Saeule auf 0 steht.
        from . import saeulen_details as _saeulen_details
        ergebnis["pillar_details"] = _saeulen_details.berechne(
            alle, _scores["pillar_scores"].keys())
        ergebnis["total_issues"] = len(alle)
        ergebnis["critical_issues"] = len([i for i in alle if i.severity == "critical"])
        ergebnis["warning_issues"] = len([i for i in alle if i.severity == "warning"])
        ergebnis["total_risk_euro"] = sum(i.risk_euro for i in alle)
        ergebnis["pages_scanned"] = {
            "total": len(geprueft),
            "urls": geprueft,
            "subpage_issues": len(neue),
            "merged_duplicates": vor_dedup - len(alle),
            "sitemap_used": entdeckung.sitemap_gefunden,
            "note": entdeckung.hinweis or None,
            **_zeitnot_hinweis(nicht_geschafft),
        }
        logger.info(
            f"Mehrseiten-Scan {url}: {len(geprueft)} Seiten, {len(neue)} Unterseiten-Befunde, "
            f"{vor_dedup - len(alle)} zusammengefasst, Score {_scores['overall_score']}"
        )
        return ergebnis

    async def scan_website(
        self,
        url: str,
        progress_token: "Optional[str]" = None,
        jurisdiction: str = DEFAULT_JURISDICTION,
        unternehmensprofil: "Optional[Dict[str, Any]]" = None,
    ) -> Dict[str, Any]:
        """Vollstaendiger Compliance-Scan einer Website.

        `jurisdiction` entscheidet, welche Pruefungen laufen und welche Saeulen
        in den Punktestand eingehen (siehe jurisdictions.py). Die Vorgabe "de"
        liefert dasselbe Ergebnis wie vor dem Umbau; dafuer gibt es einen Test,
        der die Pruefliste des Profils gegen die frueher fest verdrahtete Liste
        haelt.

        Warum das nicht optional ist: bis zum 23.09.2026 lief jede Website
        durch dieselben deutschen Pruefungen. Ein niederlaendischer Kunde bekam
        Befunde, die ihm die Verletzung des deutschen
        Barrierefreiheitsstaerkungsgesetzes vorwarfen.
        """
        kontext = ScanContext(
            url=url, jurisdiction=jurisdiction, session=self.session,
            unternehmensprofil=unternehmensprofil,
        )
        aktive_pruefungen = set(active_checks(kontext.jurisdiction))
        logger.info(
            "Rechtsraum %s: %d Pruefungen aktiv", kontext.jurisdiction,
            len(aktive_pruefungen),
        )
        start_time = datetime.now()
        issues = []
        # Nie das HTML des vorigen Scans weiterreichen — dieselbe Scanner-Instanz
        # kann mehrere Websites nacheinander pruefen.
        self._startseiten_html = None
        from . import scan_progress as _fortschritt
        _fortschritt.setze_phase(progress_token, "Seite wird geladen")
        
        try:
            # Normalize URL
            if not url.startswith(('http://', 'https://')):
                url = 'https://' + url
            
            # Fetch main page
            main_page = await self._fetch_page(url)
            if not main_page:
                return self._create_error_response(
                    url, "Website nicht erreichbar (Verbindungsfehler/Timeout).",
                    reason="unreachable",
                )

            status_code = main_page.get('status_code', 0)
            soup = BeautifulSoup(main_page['content'], 'html.parser')
            main_page_headers = main_page.get('headers', {})

            # ⚠️ Fehlerstatus, ABER vollständige Seite ausgeliefert: Viele (WordPress-)
            # Seiten setzen wegen eines PHP-Fatals/Plugin-Fehlers im Shutdown einen
            # 500er, rendern den Body aber komplett. Browser zeigen die Seite normal an
            # und alle Compliance-Inhalte sind vorhanden → wir scannen den gelieferten
            # Inhalt, statt irreführend abzubrechen. Echte Wartung/Down (502/503/504),
            # Zugriffssperren (401/403) und 404 bleiben weiterhin "nicht scanbar".
            body = main_page.get('content') or ""
            title_tag = soup.title.string.strip() if (soup.title and soup.title.string) else ""
            delivers_full_page = (
                status_code not in (401, 403, 404, 502, 503, 504)
                and len(body) > 3000
                and '</html>' in body.lower()
                and soup.find('body') is not None
                and bool(title_tag)
            )
            if status_code >= 400 and delivers_full_page:
                logger.warning(
                    f"⚠️ {url} antwortet mit HTTP {status_code}, liefert aber eine "
                    f"vollständige Seite ({len(body)} Bytes, Titel: '{title_tag[:60]}') "
                    f"— Scan wird trotz Fehlerstatus durchgeführt."
                )
                status_code = 200  # als scanbar behandeln; Inhalt ist vollständig vorhanden

            # 🚧 Nicht scanbar: HTTP-Fehlerstatus → Hinweis statt irreführendem Score.
            # Grundsystem (CMS) trotzdem aus dem ausgelieferten HTML erkennen.
            if status_code >= 400:
                cms = self._detect_cms(soup, main_page_headers)
                if status_code in (502, 503, 504):
                    reason, notice = "maintenance", (
                        f"Die Website ist aktuell nicht erreichbar (HTTP {status_code}, "
                        f"vermutlich Wartungsmodus) und kann daher derzeit nicht auf "
                        f"Compliance geprüft werden. Eine Prüfung ist nur bei produktiv "
                        f"erreichbaren Seiten möglich — bitte wiederholen Sie den Scan nach "
                        f"Wiederherstellung. Hinweis: Auch Wartungsseiten müssen bereits ein "
                        f"Impressum und einen Link zur Datenschutzerklärung bereitstellen."
                    )
                elif status_code in (401, 403):
                    reason, notice = "blocked", (
                        f"Zugriff verweigert (HTTP {status_code}). Die Seite ist passwort-/"
                        f"firewall-geschützt und konnte nicht gescannt werden."
                    )
                elif status_code == 404:
                    reason, notice = "not_found", (
                        f"Seite nicht gefunden (HTTP 404). Bitte prüfen Sie die URL."
                    )
                else:
                    reason, notice = "http_error", (
                        f"Die Website antwortete mit HTTP {status_code} und konnte nicht "
                        f"vollständig gescannt werden."
                    )
                if cms:
                    notice += f" Erkanntes Grundsystem: {cms}."
                return self._create_error_response(
                    url, notice, reason=reason, status_code=status_code, detected_cms=cms,
                )

            # Render once if browser is needed, share HTML across all checks.
            # Zusätzlich zum klassischen CSR-Trigger wird auch gerendert, wenn ein
            # (i.d.R. JS-injizierter) Cookie-Banner/Consent/Tracking vermutet wird,
            # der im statischen HTML nicht sichtbar ist — sonst können dessen echte
            # Buttons nicht funktional geprüft werden (Custom-Banner & Fehlkonfig.).
            rendered_html = main_page['content']
            consent_buttons = None  # Button-Metriken aus dem Render (Dark-Pattern-Prüfung)
            render_request_urls = None  # echte Netzwerk-Requests (Drittlandtransfer-Erkennung)
            needs_render = detect_client_rendering(main_page['content'])[0]
            render_reason = "client-side rendering"
            if not needs_render and consent_render_needed(soup):
                needs_render = True
                render_reason = "consent/cookie-banner detection"
            if needs_render:
                logger.info(f"🌐 Browser rendering needed ({render_reason}) — fetching once for all checks")
                try:
                    rendered_html, render_meta = await smart_fetch_html(url, main_page['content'], force=True)
                    logger.info("✅ Single browser render complete")
                    soup = BeautifulSoup(rendered_html, 'html.parser')
                    if isinstance(render_meta, dict):
                        consent_buttons = render_meta.get('consent_buttons')
                        render_request_urls = render_meta.get('request_urls')
                except Exception as e:
                    logger.warning(f"⚠️ Browser render failed ({e}); fallback auf statisches HTML")

            # Fuer die Seitensuche im Mehrseiten-Scan aufheben: sie braucht genau
            # dieses HTML, um die internen Links zu lesen, und holte die
            # Startseite sonst ein zweites Mal (3-5 s, an schlechten Tagen mehr).
            self._startseiten_html = rendered_html

            # 🔎 Grundsystem (CMS) + Produktiv-Status erkennen
            detected_cms = self._detect_cms(soup, main_page_headers)
            is_placeholder, placeholder_kind = self._detect_placeholder(soup)
            scan_notice = None
            if is_placeholder:
                scan_notice = (
                    f"Diese Seite befindet sich aktuell im {placeholder_kind}-Modus "
                    f"(Platzhalter-/Baustellenseite) und kann daher noch nicht vollständig "
                    f"auf Compliance geprüft werden. Eine vollständige Prüfung ist nur bei "
                    f"produktiv geschalteten (live erreichbaren) Seiten möglich — bitte "
                    f"wiederholen Sie den Scan, sobald die Website online ist. "
                    f"Wichtig: Auch Wartungs- und Baustellenseiten müssen bereits ein "
                    f"Impressum sowie einen Link zur Datenschutzerklärung bereitstellen, "
                    f"sobald sie öffentlich erreichbar sind."
                )
                if detected_cms:
                    scan_notice += (
                        f" Grundsystem erkannt: {detected_cms} — nach Veröffentlichung sind "
                        f"zusätzlich i.d.R. ein Cookie-Banner und eine vollständige "
                        f"Datenschutzerklärung erforderlich."
                    )

            # Die Pruefungen laufen nebenlaeufig, aber nur die, die im
            # Rechtsraum gelten. Erzeugt wird eine Koroutine erst, wenn ihre
            # Pruefung aktiv ist: eine erzeugte und nie erwartete Koroutine
            # waere eine Warnung im Log und verbrauchter Speicher.
            #
            # Benannt statt positionsweise. Die fruehere Fassung reichte
            # dreizehn Aufgaben in fester Reihenfolge an asyncio.gather und
            # packte das Ergebnis in derselben Reihenfolge wieder aus. Sobald
            # eine davon entfallen kann, verschiebt sich alles dahinter, und
            # der Impressum-Befund landet in der Cookie-Variablen.
            aufgaben: "Dict[str, Any]" = {}

            def _wenn(name: str, koroutine):
                if name in aktive_pruefungen:
                    aufgaben[name] = koroutine
                else:
                    koroutine.close()

            # barrierefreiheit: ohne Session = nur diese Seite, kein Mehrseitenscan
            _wenn("barrierefreiheit", check_barrierefreiheit_compliance(url, soup, None))
            _wenn("impressum", check_impressum_compliance(url, soup, self.session))
            _wenn("datenschutz", check_datenschutz_compliance(url, soup, self.session, request_urls=render_request_urls))
            _wenn("cookie", check_cookie_compliance(url, soup, self.session, consent_buttons=consent_buttons, request_urls=render_request_urls))
            _wenn("agb", check_agb_compliance(url, soup, self.session))
            # Belegte Tatsachen dieser Seite. Bedingte Pflichten (Ablehnen-Knopf,
            # USA-Hinweis, Newsletter) werden daran geprueft statt an Stichwoertern
            # im Werbetext — siehe compliance_engine/scan_kontext.py.
            seiten_kontext = scan_kontext.ermittle(
                soup, html=rendered_html, request_urls=render_request_urls
            )
            logger.info(
                "Scan-Kontext %s: %s",
                url,
                ", ".join(k for k, v in seiten_kontext.items() if v) or "keine Tatsache belegt",
            )
            # Ein Modul kann mehrere Registry-Namen bedienen: shop_check deckt
            # Preisangaben und Widerruf ab und laeuft, sobald einer von beiden
            # gilt. Die Zuordnung steht als Konstante da, damit der Waechter in
            # tests/test_engine_rechtsraum.py sie lesen kann; eine Bedingung im
            # Fliesstext haette er nicht gefunden und die beiden Namen still
            # als unverdrahtet gemeldet.
            if set(MODUL_DECKT_AB["shop"]) & aktive_pruefungen:
                aufgaben["shop"] = check_shop_compliance(url, soup, self.session)

            _wenn("deklarativ", run_declarative_checks(
                url, soup, self.session, kontext=seiten_kontext,
                jurisdiction=kontext.jurisdiction,
            ))
            _wenn("uwg", check_uwg_compliance(url, soup, self.session))
            _wenn("ssl", self._check_ssl_security(url, main_page_headers))
            _wenn("kontakt", self._check_contact_data(url, soup))
            _wenn("social", self._check_social_media_plugins(url, soup))
            _wenn("ai_act", check_ai_act_transparency(url, soup, request_urls=render_request_urls))
            # Ueber alle Seiten mitgefuehrt: dasselbe Bild auf zehn Unterseiten
            # ist ein Befund, nicht zehn.
            self._ki_bilder_gesehen = set()
            _wenn("ki_bild", check_ki_bild_nachweis(
                url, soup, self.session, bereits_geprueft=self._ki_bilder_gesehen
            ))

            if progress_token:
                _fortschritt.setze_phase(progress_token, "Prüfungen laufen")
                _n = _fortschritt.nach
                _RECHT = "Rechtstexte & Pflichtangaben"
                _DSC = "Datenschutz & Cookies"
                _A11Y = "Barrierefreiheit (BFSG)"
                _TECH = "Technik & Sicherheit"
                _BESCHRIFTUNG = {
                    "barrierefreiheit": (_A11Y, "axe-core & WCAG-Heuristiken (~100 Regeln)"),
                    "impressum":  (_RECHT, "Impressum"),
                    "agb":        (_RECHT, "AGB & Widerruf"),
                    "shop":       (_RECHT, "Shop-Pflichten (Button-Lösung, §312k)"),
                    "uwg":        (_RECHT, "Werbekennzeichnung (UWG)"),
                    "deklarativ": (_RECHT, "Aktuelle Rechts-Checks (EUR-Lex)"),
                    "datenschutz": (_DSC, "Datenschutzerklärung & Drittlandtransfer"),
                    "cookie":     (_DSC, "Cookie-Banner & Tracking (Netzwerk-Evidenz)"),
                    "ssl":        (_TECH, "SSL & Security-Header"),
                    "kontakt":    (_TECH, "Kontaktformular (Art. 13)"),
                    "social":     (_TECH, "Social-Media-Plugins"),
                    "ai_act":     (_TECH, "KI-Systeme & AI-Act-Transparenz"),
                    "ki_bild":    (_TECH, "Bilder auf KI-Nachweis (Art. 50)"),
                }
                for _name, (_gruppe, _text) in _BESCHRIFTUNG.items():
                    if _name in aufgaben:
                        aufgaben[_name] = _n(aufgaben[_name], progress_token, _gruppe, _text)

            _namen = list(aufgaben)
            _ergebnisse = await asyncio.gather(
                *aufgaben.values(), return_exceptions=True
            )
            nach_name = dict(zip(_namen, _ergebnisse))

            # Eine nicht gelaufene Pruefung liefert eine leere Liste, keine
            # Ausnahme. Der Unterschied traegt: eine Ausnahme bedeutet "haette
            # laufen sollen, ging schief" und macht die Saeule ungeprueft, eine
            # leere Liste bedeutet "gilt hier nicht" und wird ueber
            # active_pillars ohnehin nicht gewertet.
            barriere_issues = nach_name.get("barrierefreiheit", [])
            # Messprotokoll (axe-Regeln ohne Abweichung) vor der Bewertung
            # herausziehen: es ist Beleg, kein Befund. Siehe messprotokoll.py.
            protokoll_saetze: "List[Dict[str, Any]]" = []
            if isinstance(barriere_issues, list):
                barriere_issues, protokoll_saetze = _messprotokoll.ziehe(barriere_issues)
            impressum_issues = nach_name.get("impressum", [])
            datenschutz_issues = nach_name.get("datenschutz", [])
            cookie_issues = nach_name.get("cookie", [])
            agb_issues = nach_name.get("agb", [])
            shop_issues = nach_name.get("shop", [])
            declarative_issues = nach_name.get("deklarativ", [])
            uwg_issues = nach_name.get("uwg", [])
            ssl_issues = nach_name.get("ssl", [])
            contact_issues = nach_name.get("kontakt", [])
            social_issues = nach_name.get("social", [])
            ai_act_issues = nach_name.get("ai_act", [])
            ki_bild_issues = nach_name.get("ki_bild", [])

            # ✅ v4.0 evidenz-basiert: Wenn der PRIMÄR-Check einer Säule abstürzt
            # (Exception, Seite nicht auswertbar), liegt KEINE Evidenz vor → die
            # Säule gilt als "ungeprüft" und darf NICHT als 100 (bestanden)
            # durchrutschen. Mapping Primär-Check → Säule:
            primary_check_by_pillar = {
                "accessibility": barriere_issues,
                "legal":         impressum_issues,
                "gdpr":          datenschutz_issues,
                "cookies":       cookie_issues,
            }
            unverified_pillars = {
                pillar for pillar, res in primary_check_by_pillar.items()
                if isinstance(res, Exception)
            }
            if unverified_pillars:
                logger.warning(f"⚠️ Ungeprüfte Säulen (Primär-Check fehlgeschlagen): {unverified_pillars}")

            for check_issues in [barriere_issues, impressum_issues, datenschutz_issues,
                                  cookie_issues, agb_issues, shop_issues, declarative_issues, uwg_issues,
                                  ssl_issues, contact_issues, social_issues, ai_act_issues,
                                  ki_bild_issues]:
                if isinstance(check_issues, Exception):
                    logger.warning(f"Check failed (non-critical): {check_issues}")
                    continue
                for issue_dict in check_issues:
                    if isinstance(issue_dict, ComplianceIssue):
                        issues.append(issue_dict)
                    else:
                        # Defensiv: Checks liefern Dicts mit teils zusaetzlichen
                        # Feldern (z.B. wcag_criterion aus dem ARIA-Tiefen-Check).
                        # Ein unbekanntes Feld darf NIE den gesamten Scan crashen
                        # — unbekannte Keys wandern nach metadata, bekannte werden
                        # direkt uebernommen.
                        known = {fld.name for fld in fields(ComplianceIssue)}
                        kwargs = {k: v for k, v in issue_dict.items() if k in known}
                        extra = {k: v for k, v in issue_dict.items() if k not in known}
                        if extra:
                            meta = kwargs.get('metadata') or {}
                            if isinstance(meta, dict):
                                kwargs['metadata'] = {**meta, **extra}
                        issues.append(ComplianceIssue(**kwargs))

            # Widget-Kennzeichen direkt messen, nicht aus einem Befundtitel ableiten.
            #
            # Hier stand eine Suche nach dem Titel 'Kein Barrierefreiheits-Tool/
            # Widget gefunden'. Diesen Titel gab es nicht — der Befund hiess
            # 'Hinweis: Kein Assistenz-Widget gefunden'. Die Bedingung war also
            # immer falsch und das Kennzeichen fuer JEDE Seite True, auch ohne
            # Widget. Aufgefallen am 09.09.2026, als der Befund entfiel.
            from compliance_engine.checks.barrierefreiheit_check import hat_assistenz_widget
            has_accessibility_widget = hat_assistenz_widget(soup)

            # ✅ TCF 2.2: Vendor Analysis (optional, additional data)
            tcf_data = {}
            if TCF_AVAILABLE:
                try:
                    tcf_data = await check_tcf_compliance(url, soup, main_page['content'])
                    detected_vendors = await tcf_vendor_analyzer.analyze_vendors_on_page(soup, main_page['content'])
                    tcf_data["detected_vendors"] = detected_vendors
                    tcf_data["vendor_count"] = len(detected_vendors)
                    logger.info(f"✅ TCF 2.2 Check completed: {tcf_data.get('cmp_name', 'No CMP')}, {len(detected_vendors)} vendors")
                except Exception as e:
                    logger.warning(f"⚠️ TCF analysis failed: {e}")
                    tcf_data = {"has_tcf": False, "error": str(e)}
            
            # Anreicherung mit KI-Compliance-Beschreibungen (interner Generator)
            issues = await self._enrich_with_internal_descriptions(issues)

            # 🤖 v4.0 KI-Verifikation: NUR ungeprüfte Säulen gegen den realen
            # Seiteninhalt prüfen (Kostenkontrolle). Ergebnis fließt VOR dem Scoring
            # zurück: bestätigt-konform → Säule wird geprüft+ok, bestätigt-fehlend →
            # critical is_missing-Issue. Schlägt die KI fehl, bleibt die Säule UNVERIFIED.
            if unverified_pillars:
                issues, unverified_pillars = await self._ai_verify_unverified_pillars(
                    soup, issues, unverified_pillars
                )

            # Erst die Stufen vereinheitlichen, dann zusammenfassen: sonst
            # verliert ein 'error'-Befund gegen ein 'warning'-Duplikat.
            issues = normalize_severities(issues)

            # Doppelmeldungen zusammenfassen, BEVOR bewertet und angezeigt wird —
            # sonst kostet ein Mangel doppelt und steht zweimal im Report.
            issues = dedupe_issues(issues)

            # BFSG-Einordnung: Unternehmensprofil (Beschaeftigte, Umsatz, B2C,
            # Online-Vertrag) plus Seitenmerkmale entscheiden, ob an den
            # Barrierefreiheitsbefunden eine BFSG-Pflicht haengt. Die Messung
            # bleibt; Betrag und Rechtsgrundlage folgen der Einordnung.
            from compliance_engine.checks.barrierefreiheit_check import _bfsg_anwendungsbereich
            try:
                _seitenmerkmale = bool(_bfsg_anwendungsbereich(soup))
            except Exception:  # pragma: no cover - Heuristik darf den Scan nie kippen
                _seitenmerkmale = False
            # Nur im Rechtsraum "de": das BFSG ist deutsches Recht. Ein
            # niederlaendischer Kunde bekommt keine Einordnung (None) und
            # unveraenderte Befunde.
            einordnung = (
                _bfsg.einordnen(kontext.unternehmensprofil, seitenmerkmale=_seitenmerkmale)
                if kontext.jurisdiction == "de" else None
            )
            issues = _bfsg.anwenden(issues, einordnung)
            # Verbraucherpflichten des Shop-Checks nach Profil: nennt das
            # Profil ein reines B2B-Angebot und fehlt die Klausel auf der
            # Website, wird aus den kritischen Befunden eine Warnung.
            if kontext.jurisdiction == "de":
                import b2b_profil as _b2b_profil
                issues = _b2b_profil.anwenden(issues, kontext.unternehmensprofil)

            # ✅ v4.0 Klassifizierung: Bearbeitungsaufwand pro Issue (für Hinweise/Priorisierung)
            for _issue in issues:
                if not _issue.effort:
                    _issue.effort = ScoreCalculator.classify_effort(
                        severity=_issue.severity,
                        auto_fixable=_issue.auto_fixable,
                        is_missing=_issue.is_missing,
                    )

            # ✅ FIX v4.0: Evidenz-basierter Gesamtscore = Mittelwert der 4 Säulen,
            # ungeprüfte Säulen zählen NICHT als bestanden (Status UNVERIFIED).
            aktive_saeulen = active_pillars(kontext.jurisdiction)
            _scores = ScoreCalculator.compute_with_status(
                issues, unverified_pillars, aktive_saeulen=aktive_saeulen,
            )
            compliance_score = _scores["overall_score"]
            _pillar_scores = _scores["pillar_scores"]
            _pillar_status = _scores["pillar_status"]
            
            # Calculate overall risk
            total_risk_euro = sum(issue.risk_euro for issue in issues)
            critical_issues = len([i for i in issues if i.severity == "critical"])
            warning_issues = len([i for i in issues if i.severity == "warning"])
            
            # End timing
            end_time = datetime.now()
            scan_duration = int((end_time - start_time).total_seconds() * 1000)
            
            scan_results = {
                "url": url,
                "scan_timestamp": start_time,
                "scan_duration_ms": scan_duration,
                "compliance_score": compliance_score,
                "total_risk_euro": total_risk_euro,
                "critical_issues": critical_issues,
                "warning_issues": warning_issues,
                "total_issues": len(issues),
                "issues": [asdict(issue) for issue in issues],
                "pillar_scores": [
                    {
                        "pillar": pillar,
                        "score": round(score),
                        "status": _pillar_status.get(pillar),
                    }
                    for pillar, score in _pillar_scores.items()
                ],
                "pillar_status": _pillar_status,
                # Was je Saeule offen ist und warum eine Saeule auf 0 steht.
                "pillar_details": _saeulen_details_modul().berechne(
                    issues, _pillar_scores.keys()),
                # BFSG-Einordnung und Messprotokoll, siehe bfsg_einordnung.py
                # und messprotokoll.py. positive_checks sind geprüfte Regeln
                # ohne Abweichung, keine aus Abwesenheit geschlossenen Erfolge.
                "bfsg_einordnung": einordnung,
                "positive_checks": _messprotokoll.positive_checks(
                    protokoll_saetze, seiten_gesamt=1,
                    ausser=_messprotokoll.verletzte_regeln(issues),
                ),
                "messprotokoll": protokoll_saetze,
                # Der Rechtsraum gehoert an die Zahl, nicht in die Fussnote.
                #
                # Gemessen am 23.09.2026 auf panoart360.de: im Profil "de" 50
                # Punkte ueber vier Saeulen, im Profil "eu" 34 ueber drei. Der
                # EU-Wert liegt NIEDRIGER, obwohl die Website dieselbe ist und
                # kein einziger Befund hinzukam: die gut bewertete Saeule
                # "legal" faellt weg, weil es dort keine Impressumspflicht nach
                # deutschem Recht gibt.
                #
                # Das ist richtig gerechnet und trotzdem gefaehrlich. Zwei
                # Punktestaende aus verschiedenen Rechtsraeumen nebeneinander
                # legen einen Vergleich nahe, den die Zahlen nicht hergeben.
                # Wer sie vergleichen will, muss wenigstens sehen, dass er es
                # nicht darf.
                "jurisdiction": kontext.jurisdiction,
                "gewertete_saeulen": aktive_saeulen,
                "score_hinweis": (
                    "Der Punktestand ist das Mittel ueber die Saeulen, die im "
                    f"Rechtsraum '{kontext.jurisdiction}' gelten "
                    f"({', '.join(aktive_saeulen)}). Punktestaende aus "
                    "verschiedenen Rechtsraeumen sind deshalb nicht "
                    "miteinander vergleichbar."
                ),
                # Ehrlichkeits-Layer: Automatik-Grenzen + manuelle Pruef-Anleitungen
                # ("erkennen ODER anleiten" — nichts bleibt stillschweigend offen).
                "pillar_notes": _scores.get("pillar_notes", {}),
                "manual_checks": _scores.get("manual_checks", []),
                "recommendations": self._generate_recommendations(issues),
                "next_steps": self._generate_next_steps(issues),
                "has_accessibility_widget": has_accessibility_widget,
                "tcf_data": tcf_data,
                # Name eines vorhandenen Einwilligungs-Banners (Cookiebot,
                # Borlabs ...). Die Tarifauswahl der Ergebnisseite belegt damit
                # ihre Frage vor. Sagt nichts darueber, ob der Banner richtig
                # arbeitet; das misst die Cookie-Pruefung.
                "banner_anbieter": _banner_anbieter(rendered_html, render_request_urls),
                "score_breakdown": ScoreCalculator.get_score_breakdown(issues),
                # v4.0: Produktiv-Status & Grundsystem
                "detected_cms": detected_cms,
                "is_placeholder": is_placeholder,
                "scan_notice": scan_notice,
                # Phase 7.1: explizite Regulierungs-Reports (Lead-Magnet)
                "bfsg_report": self._build_bfsg_report(
                    issues, _pillar_scores, _pillar_status,
                    is_shop=detect_shop(soup),
                    has_widget=has_accessibility_widget,
                    einordnung=einordnung,
                ),
                "ai_act_report": self._build_ai_act_report(
                    ai_act_issues if not isinstance(ai_act_issues, Exception) else []
                ),
            }
            
            # 🆕 LEGAL UPDATE INTEGRATION: Anwendung aktueller Gesetzesänderungen
            if _rechtsupdates.legal_update_integration:
                try:
                    # Lade aktive Legal Updates
                    await _rechtsupdates.legal_update_integration.get_active_legal_updates()
                    # Wende Updates auf Scan-Ergebnisse an
                    scan_results = _rechtsupdates.legal_update_integration.apply_updates_to_scan_results(scan_results)
                    logger.info(f"✅ Legal Updates auf Scan angewendet")
                except Exception as e:
                    logger.warning(f"⚠️ Legal Update Integration fehlgeschlagen: {e}")
            
            # 🆕 ISSUE GROUPING: Intelligente Gruppierung für bessere UX
            try:
                grouper = IssueGrouper()
                scan_results = grouper.enrich_scan_results(scan_results)
                logger.info(f"✅ Issue-Gruppierung abgeschlossen: {scan_results.get('grouping_stats', {}).get('total_groups', 0)} Gruppen, {scan_results.get('grouping_stats', {}).get('grouping_rate', 0):.1f}% gruppiert")
            except Exception as e:
                logger.error(f"❌ Issue-Gruppierung fehlgeschlagen: {e}", exc_info=True)
            
            return scan_results
            
        except Exception as e:
            return self._create_error_response(url, f"Scanner-Fehler: {str(e)}")
    
    @staticmethod
    def _build_bfsg_report(issues, pillar_scores, pillar_status,
                           is_shop: bool, has_widget: bool,
                           einordnung: "Optional[Dict[str, Any]]" = None) -> Dict[str, Any]:
        """
        Phase 7.1: Expliziter BFSG-Report für den Lead-Magnet.

        Haftungs-Design: keine individuelle Rechtsaussage („Sie sind
        betroffen"), sondern belegte Indizien + Selbst-Check-Framing (RDG).
        """
        a11y_issues = [
            i for i in issues
            if ScoreCalculator.categorize(i.category) == "accessibility"
        ]
        statement_found = not any(
            "barrierefreiheitserkl" in (i.title or "").lower() and i.is_missing
            for i in issues
        )
        return {
            "law": "Barrierefreiheitsstärkungsgesetz (BFSG)",
            "in_force_since": "2025-06-28",
            "deadline_passed": True,
            "enforcement_note": (
                "Das BFSG gilt seit 28.06.2025. Marktüberwachungsbehörden können "
                "Dienste untersagen; Bußgelder bis 100.000 € (§ 37 BFSG)."
            ),
            "likely_in_scope": is_shop or (einordnung or {}).get("status") == _bfsg.GREIFT,
            # Einordnung nach Profil und Seitenmerkmalen (bfsg_einordnung.py).
            # Liegt ein Profil vor, ist sie die massgebliche Aussage; die
            # Shop-Heuristik darunter bleibt fuer den Vorschau-Scan ohne Konto.
            "einordnung": einordnung,
            "scope_note": (
                (einordnung or {}).get("text")
                if (einordnung or {}).get("profil_vorhanden") else
                "Auf dieser Website wurden Shop-/E-Commerce-Merkmale erkannt — "
                "elektronischer Geschäftsverkehr für Verbraucher fällt in den "
                "BFSG-Anwendungsbereich (§ 1 Abs. 3 Nr. 5 BFSG). "
                "Kleinstunternehmen (<10 MA und ≤2 Mio. € Umsatz) können bei "
                "Dienstleistungen ausgenommen sein — bitte selbst prüfen."
                if is_shop else
                "Keine eindeutigen Shop-/E-Commerce-Merkmale erkannt. Ob das BFSG "
                "gilt, hängt von Ihren Dienstleistungen ab (z. B. Terminbuchung, "
                "Kundenkonto, Verträge online) — bitte selbst prüfen."
            ),
            "saeulen_beschriftung": (einordnung or {}).get("saeulen_beschriftung"),
            "score": round(pillar_scores.get("accessibility", 0)),
            "status": pillar_status.get("accessibility"),
            "critical_issues": len([i for i in a11y_issues if i.severity == "critical"]),
            "warning_issues": len([i for i in a11y_issues if i.severity == "warning"]),
            "risk_euro": sum(i.risk_euro for i in a11y_issues),
            "has_accessibility_widget": has_widget,
            "statement_found": statement_found,
            "disclaimer": (
                "Automatisierter Selbst-Check auf Basis technischer Merkmale — "
                "keine Rechtsberatung. Jede Feststellung nennt ihre Quelle im "
                "jeweiligen Issue."
            ),
        }

    @staticmethod
    def _build_ai_act_report(ai_act_issues) -> Dict[str, Any]:
        """Phase 7.1: AI-Act-Transparenz-Zusammenfassung (Art. 50 KI-VO)."""
        def _meta(i):
            return i.metadata if isinstance(i, ComplianceIssue) else i.get("metadata", {})
        def _sev(i):
            return i.severity if isinstance(i, ComplianceIssue) else i.get("severity")
        providers = [
            {
                "provider": _meta(i).get("provider"),
                "confidence": _meta(i).get("confidence"),
                "evidence": _meta(i).get("evidence"),
                "action_needed": _sev(i) == "warning",
            }
            for i in ai_act_issues
        ]
        return {
            "law": "EU AI Act (VO (EU) 2024/1689), Art. 50 Transparenzpflichten",
            "fines_note": (
                "Verstöße gegen Transparenzpflichten sind seit 02.08.2026 "
                "bußgeldbewehrt (bis 15 Mio. € bzw. 3 % Jahresumsatz, Art. 99 KI-VO)."
            ),
            "ai_systems_detected": len(providers),
            "providers": providers,
            "action_needed": any(p["action_needed"] for p in providers),
            "disclaimer": (
                "Automatisierte Erkennung eingebundener Chat-/KI-Systeme mit "
                "Confidence und Fundstelle — keine Rechtsberatung."
            ),
        }

    async def _fetch_page(self, url: str) -> Optional[Dict[str, Any]]:
        """
        Fetch webpage content. Gibt Status UND Inhalt zurück (auch bei 4xx/5xx,
        damit der Aufrufer 'nicht scanbar'-Fälle erkennen und das Grundsystem
        analysieren kann). None nur bei echtem Verbindungsfehler.

        Läuft über sicherer_abruf: die Startseite darf per Umleitung nicht ins
        interne Netz zeigen (Sicherheitsreview 2026-08-31).
        """
        abruf = await hole(self.session, url)
        if abruf is None:
            return None
        return {
            'url': abruf.url,
            'status_code': abruf.status,
            'content': abruf.text(),
            'headers': abruf.headers,
        }
    
    async def _check_ssl_security(self, url: str, response_headers: dict = None) -> List[ComplianceIssue]:
        """SSL/TLS-Sicherheitsprüfung — HTTPS, Redirect und Zertifikats-Grundprüfung"""
        issues = []

        parsed = urlparse(url)
        is_https = parsed.scheme == 'https'

        if not is_https:
            issues.append(ComplianceIssue(
                category='security',
                severity='critical',
                title='Keine HTTPS-Verschlüsselung',
                description=(
                    'Die Website wird über unverschlüsseltes HTTP ausgeliefert. '
                    'Alle übertragenen Daten (inkl. Formulareingaben) sind im Klartext lesbar. '
                    'HTTPS ist nach DSGVO Art. 32 (technische Sicherheitsmaßnahmen) verpflichtend.'
                ),
                risk_euro=5000,
                legal_basis='DSGVO Art. 32',
                recommendation=(
                    'Aktivieren Sie HTTPS mit einem gültigen TLS-Zertifikat (z.B. kostenlos via Let\'s Encrypt). '
                    'Richten Sie eine automatische HTTP→HTTPS-Weiterleitung ein.'
                ),
            ))
            return issues

        # HTTPS: prüfe ob HTTP-Version auf HTTPS weiterleitet
        http_url = url.replace('https://', 'http://', 1)
        try:
            ssl_ctx = ssl.create_default_context(cafile=certifi.where())
            connector = aiohttp.TCPConnector(ssl=ssl_ctx)
            async with sichere_session(connector=connector) as tmp:
                async with tmp.get(
                    http_url,
                    timeout=aiohttp.ClientTimeout(total=8),
                    allow_redirects=False
                ) as resp:
                    if resp.status not in (301, 302, 307, 308):
                        issues.append(ComplianceIssue(
                            category='security',
                            severity='warning',
                            title='Kein HTTP→HTTPS Redirect',
                            description=(
                                f'Die HTTP-Version der Website ({http_url}) leitet nicht automatisch '
                                f'auf HTTPS weiter (Status: {resp.status}). Nutzer die http:// '
                                f'eingeben landen auf der unverschlüsselten Version.'
                            ),
                            risk_euro=1000,
                            legal_basis='DSGVO Art. 32, BSI IT-Grundschutz',
                            recommendation=(
                                'Konfigurieren Sie einen permanenten 301-Redirect von HTTP auf HTTPS '
                                'auf Webserver- oder CDN-Ebene.'
                            ),
                        ))
        except Exception:
            pass

        # Prüfe ob Mixed Content wahrscheinlich vorkommt (http:// in Script/Link-src)
        try:
            async with self.session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                if resp.status == 200:
                    html = await resp.text()
                    mixed_count = len(re.findall(r'src=["\']http://|href=["\']http://', html))
                    if mixed_count > 0:
                        issues.append(ComplianceIssue(
                            category='security',
                            severity='warning',
                            title=f'Mixed Content erkannt ({mixed_count} unsichere Ressourcen)',
                            description=(
                                f'{mixed_count} Ressourcen werden über HTTP statt HTTPS geladen. '
                                'Mixed Content untergräbt die HTTPS-Verschlüsselung und wird von '
                                'modernen Browsern blockiert. Anders als die HTTP-Header ist das '
                                'eine Basis-Anforderung: APP.3.2.A11 sagt "Mixed Content DARF '
                                'NICHT verwendet werden".'
                            ),
                            risk_euro=500,
                            legal_basis='BSI IT-Grundschutz APP.3.2.A11 (Basis-Anforderung), DSGVO Art. 32 Abs. 1 lit. a',
                            recommendation='Ersetzen Sie alle http://-URLs in Scripts, Stylesheets und Bildern durch https://.',
                        ))
        except Exception:
            pass

        # Einordnung der vier Header-Befunde, am 18.09.2026 an der Quelle
        # geprueft. Vorher stand hier "DSGVO Art. 32, BSI IT-Grundschutz TLS.1"
        # bzw. "DSGVO Art. 32, OWASP Top 10". Beides war falsch:
        #
        # * Einen IT-Grundschutz-Baustein "TLS.1" gibt es nicht. Die Bausteine
        #   tragen die Praefixe ISMS, ORP, CON, OPS, DER, APP, SYS, IND, NET,
        #   INF. Die Quelle fuer HTTP-Header ist APP.3.1.A21 "Sichere
        #   HTTP-Konfiguration bei Webanwendungen"; sie zaehlt genau
        #   Content-Security-Policy, Strict-Transport-Security, Content-Type,
        #   X-Content-Type-Options und Cache-Control auf.
        # * Die OWASP Top 10 sind eine Verbandsliste, keine Rechtsgrundlage.
        #   Sie neben eine Norm zu stellen laesst beides gleich verbindlich
        #   aussehen.
        # * A21 ist eine STANDARD-Anforderung ("SOLLTEN"). Das BSI definiert
        #   Basis- und Standard-Anforderungen zusammen als Stand der Technik.
        #   Art. 32 Abs. 1 DSGVO verlangt Massnahmen "unter Beruecksichtigung
        #   des Stands der Technik" und nur, soweit personenbezogene Daten
        #   verarbeitet werden. Ein fehlender Header ist deshalb eine
        #   Abweichung vom Stand der Technik, kein festgestellter Verstoss -
        #   und traegt keinen Eurobetrag, weil es dafuer kein Bussgeld und
        #   keine Abmahnpraxis gibt, auf die man sich berufen koennte.
        #
        # Mixed Content steht bewusst anders da: APP.3.2.A11 ist eine
        # BASIS-Anforderung und sagt "DARF NICHT".
        EINORDNUNG_HTTP_HEADER = (
            'Der BSI-Baustein APP.3.1.A21 fuehrt diesen Header als '
            'Standard-Anforderung ("SOLLTE"), also als Stand der Technik. '
            'Art. 32 Abs. 1 DSGVO verlangt Massnahmen nach dem Stand der '
            'Technik, sobald die Website personenbezogene Daten verarbeitet. '
            'Ein fehlender Header allein ist damit eine Abweichung vom Stand '
            'der Technik, kein festgestellter Verstoss.'
        )

        # Check HTTP security headers
        if response_headers:
            headers_lower = {k.lower(): v for k, v in response_headers.items()}

            if 'strict-transport-security' not in headers_lower:
                issues.append(ComplianceIssue(
                    category='security',
                    severity='warning',
                    title='HSTS-Header fehlt (Strict-Transport-Security)',
                    description=(
                        'Der HTTP-Header "Strict-Transport-Security" (HSTS) ist nicht gesetzt. '
                        'HSTS weist Browser an, die Website ausschließlich über HTTPS zu laden '
                        'und verhindert SSL-Stripping-Angriffe. '
                        + EINORDNUNG_HTTP_HEADER
                    ),
                    risk_euro=0,
                    legal_basis='BSI IT-Grundschutz APP.3.1.A21 (Stand der Technik), im Rahmen von DSGVO Art. 32 Abs. 1',
                    recommendation='Setzen Sie den Header: Strict-Transport-Security: max-age=31536000; includeSubDomains',
                ))

            if 'content-security-policy' not in headers_lower:
                issues.append(ComplianceIssue(
                    category='security',
                    severity='warning',
                    title='Content-Security-Policy-Header fehlt',
                    description=(
                        'Der Content-Security-Policy (CSP) Header ist nicht gesetzt. '
                        'CSP verhindert Cross-Site-Scripting (XSS) und andere Injection-Angriffe. '
                        + EINORDNUNG_HTTP_HEADER
                    ),
                    risk_euro=0,
                    legal_basis='BSI IT-Grundschutz APP.3.1.A21 (Stand der Technik), im Rahmen von DSGVO Art. 32 Abs. 1',
                    recommendation='Implementieren Sie eine Content-Security-Policy, die nur vertrauenswürdige Quellen erlaubt.',
                ))

            if 'x-content-type-options' not in headers_lower:
                issues.append(ComplianceIssue(
                    category='security',
                    severity='info',
                    title='X-Content-Type-Options-Header fehlt',
                    description=(
                        'Der X-Content-Type-Options: nosniff Header fehlt. Er verhindert '
                        'MIME-Type-Sniffing durch Browser. ' + EINORDNUNG_HTTP_HEADER
                    ),
                    risk_euro=0,
                    legal_basis='BSI IT-Grundschutz APP.3.1.A21 (Stand der Technik), im Rahmen von DSGVO Art. 32 Abs. 1',
                    recommendation='Setzen Sie: X-Content-Type-Options: nosniff',
                ))

            if 'x-frame-options' not in headers_lower and 'content-security-policy' not in headers_lower:
                issues.append(ComplianceIssue(
                    category='security',
                    severity='warning',
                    title='Clickjacking-Schutz fehlt (X-Frame-Options)',
                    description=(
                        'Weder X-Frame-Options noch frame-ancestors in CSP sind gesetzt. '
                        'Die Seite könnte in einem iframe eingebettet und für Clickjacking-Angriffe '
                        'missbraucht werden. APP.3.1.A21 nennt Clickjacking als den Angriff, den '
                        'die HTTP-Header abwehren sollen; X-Frame-Options selbst zählt die '
                        'Anforderung nicht auf, frame-ancestors in der CSP deckt denselben Fall ab. '
                        + EINORDNUNG_HTTP_HEADER
                    ),
                    risk_euro=0,
                    legal_basis='BSI IT-Grundschutz APP.3.1.A21 (Stand der Technik), im Rahmen von DSGVO Art. 32 Abs. 1',
                    recommendation='Setzen Sie: X-Frame-Options: SAMEORIGIN oder frame-ancestors in der CSP.',
                ))

            # Hosting-Standort (DSGVO Art. 44 / Art. 28): Erkennbare US-Cloud-/CDN-
            # Marker in den Response-Headern deuten auf Datenverarbeitung außerhalb
            # der EU hin. Verlässlich extern nur über Header indizierbar → info,
            # damit der Nutzer Hosting-Standort und AVV mit dem Anbieter prüft.
            us_host_markers = {
                'CloudFront (AWS)':   ['x-amz-cf-id', 'x-amz-cf-pop'],
                'Amazon S3/AWS':      ['x-amz-request-id', 'x-amz-id-2'],
                'Vercel':             ['x-vercel-id', 'x-vercel-cache'],
                'Netlify':            ['x-nf-request-id'],
                'GitHub Pages':       ['x-github-request-id'],
                'Google Cloud':       ['x-goog-generation', 'x-guploader-uploadid'],
                'Heroku':             ['x-heroku-dynos-in-use'],
            }
            detected_hosts = [
                name for name, keys in us_host_markers.items()
                if any(k in headers_lower for k in keys)
            ]
            # 'Server'-Header zusätzlich auswerten (z. B. AmazonS3, Vercel)
            server_hdr = headers_lower.get('server', '').lower()
            for name, needle in (('Amazon S3/AWS', 'amazons3'), ('Vercel', 'vercel'), ('Google Cloud', 'gws')):
                if needle in server_hdr and name not in detected_hosts:
                    detected_hosts.append(name)

            if detected_hosts:
                issues.append(ComplianceIssue(
                    category='datenschutz',
                    severity='info',
                    title='Hosting/CDN außerhalb der EU prüfen',
                    description=(
                        'Die Response-Header deuten auf einen US-/Nicht-EU-Anbieter hin: '
                        f'{", ".join(detected_hosts)}. Werden dort personenbezogene Daten '
                        '(inkl. Server-Logs mit IP) verarbeitet, ist dies ein Drittlandtransfer '
                        'und erfordert eine Rechtsgrundlage sowie einen AVV.'
                    ),
                    risk_euro=0,
                    legal_basis='DSGVO Art. 44 ff., Art. 28',
                    recommendation=(
                        'Prüfen Sie den tatsächlichen Verarbeitungsstandort, schließen Sie einen '
                        'AVV mit dem Anbieter ab und dokumentieren Sie die Transfer-Grundlage '
                        '(EU-US DPF / SCCs). Alternativ: EU-Hosting wählen.'
                    ),
                ))

        return issues

    async def _check_contact_data(self, base_url: str, soup: BeautifulSoup) -> List[ComplianceIssue]:
        """
        Prüft ob Kontaktdaten erreichbar sind.
        Ergänzt den Impressum-Check — sucht nach einer dedizierten Kontaktseite
        und grundlegenden Kontaktmöglichkeiten (Email/Formular/Telefon).
        """
        issues = []
        html_lower = str(soup).lower()

        # Kontakt-Link auf der Hauptseite vorhanden?
        contact_link_patterns = [
            '/kontakt', '/contact', '/kontaktformular', '/contact-us',
            '/support', '/hilfe', '/help',
        ]
        contact_link_texts = [
            'kontakt', 'contact', 'kontaktieren', 'schreiben sie uns',
            'write to us', 'get in touch', 'support',
        ]

        has_contact_link = False
        for a_tag in soup.find_all('a', href=True):
            href = a_tag.get('href', '').lower()
            text = a_tag.get_text(strip=True).lower()
            if any(p in href for p in contact_link_patterns):
                has_contact_link = True
                break
            if any(t in text for t in contact_link_texts):
                has_contact_link = True
                break

        # Email-Adresse direkt sichtbar?
        has_email = bool(re.search(r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}', html_lower))

        # Kontaktformular vorhanden?
        has_form = bool(soup.find('form'))

        if not has_contact_link and not has_email and not has_form:
            issues.append(ComplianceIssue(
                category='contact',
                severity='warning',
                title='Kein Kontaktweg erkennbar',
                description=(
                    'Auf der Website ist keine Email-Adresse, kein Kontaktformular und kein '
                    'Kontakt-Link auffindbar. Nutzer und Behörden müssen eine einfache '
                    'Kontaktmöglichkeit vorfinden (u.a. für DSGVO-Anfragen wie Auskunft/Löschung).'
                ),
                risk_euro=1000,
                legal_basis=('DSGVO Art. 12 Abs. 1 (Transparenz), '
                             + grundlage(ANBIETERKENNZEICHNUNG, detail='Abs. 1 Nr. 2')),
                recommendation=(
                    'Fügen Sie mindestens eine Email-Adresse oder ein Kontaktformular hinzu. '
                    'Eine dedizierte /kontakt Seite ist Best Practice.'
                ),
            ))

        # ── Formular-Datenschutz (DSGVO Art. 13 bei Datenerhebung) ──────────
        # Erhebt ein Formular personenbezogene Daten, muss am Erhebungspunkt auf
        # die Datenschutzerklärung hingewiesen werden (Art. 13). Wir prüfen pro
        # Formular, ob es personenbezogene Felder hat UND ob ein Datenschutz-/
        # Einwilligungs-Bezug im Formular selbst erkennbar ist (Checkbox oder
        # Datenschutz-/Einwilligungs-Hinweis). Newsletter-Anmeldungen werden
        # zusätzlich auf Double-Opt-In/Einwilligung hingewiesen.
        personal_field_names = (
            'name', 'mail', 'email', 'e-mail', 'tel', 'phone', 'telefon',
            'nachricht', 'message', 'betreff', 'subject', 'anrede', 'vorname',
            'nachname', 'adresse', 'address', 'strasse', 'plz', 'ort',
        )
        form_privacy_flagged = False
        newsletter_flagged = False

        for form in soup.find_all('form'):
            form_text = form.get_text(' ', strip=True).lower()
            form_html = str(form).lower()

            inputs = form.find_all(['input', 'textarea', 'select'])
            input_types = {(i.get('type') or '').lower() for i in form.find_all('input')}
            has_textarea = bool(form.find('textarea'))
            has_email_field = 'email' in input_types or bool(
                re.search(r'name=["\'][^"\']*(mail|email)', form_html)
            )

            # Personenbezogenes Formular? (Such-/Filterleisten ausschließen)
            is_search = (
                'search' in input_types
                or (form.get('role') or '').lower() == 'search'
                or 'search' in (form.get('class') and ' '.join(form.get('class')).lower() or '')
            )
            collects_personal = (
                not is_search
                and (
                    has_textarea
                    or has_email_field
                    or 'tel' in input_types
                    or any(
                        kw in (i.get('name') or '').lower() or kw in (i.get('id') or '').lower()
                        or kw in (i.get('placeholder') or '').lower()
                        for i in inputs for kw in personal_field_names
                    )
                )
            )
            if not collects_personal:
                continue

            is_newsletter = bool(re.search(
                r'newsletter|abonnier|subscribe|anmeld.*(news|verteiler)|verteiler',
                form_text + ' ' + form_html
            ))
            has_privacy_ref = bool(re.search(
                r'datenschutz|privacy|einwillig|consent|zustimm', form_html
            )) or bool(form.find('input', attrs={'type': 'checkbox'}))

            # (#4) Newsletter ohne erkennbaren Einwilligungs-/DOI-Bezug
            if is_newsletter and not newsletter_flagged:
                newsletter_flagged = True
                if not has_privacy_ref:
                    issues.append(ComplianceIssue(
                        category='datenschutz',
                        severity='warning',
                        title='Newsletter-Anmeldung ohne erkennbare Einwilligung',
                        description=(
                            'Es wurde eine Newsletter-/E-Mail-Anmeldung gefunden, aber kein '
                            'Einwilligungs-Bezug (Checkbox / Datenschutz-Hinweis) im Formular. '
                            'Newsletter-Versand erfordert eine nachweisbare Einwilligung und '
                            'ein Double-Opt-In-Verfahren (Bestätigungsmail).'
                        ),
                        risk_euro=2000,
                        legal_basis=('DSGVO Art. 6 Abs. 1 lit. a, Art. 7; '
                                     + grundlage(DIREKTWERBUNG)),
                        recommendation=(
                            'Ergänzen Sie eine aktive Einwilligungs-Checkbox mit Verweis auf die '
                            'Datenschutzerklärung und richten Sie ein Double-Opt-In ein '
                            '(Bestätigungs-Mail, deren Klick protokolliert wird).'
                        ),
                    ))
                continue

            # (#3) Personenbezogenes Formular ohne Datenschutz-Hinweis am Erhebungspunkt
            if collects_personal and not has_privacy_ref and not form_privacy_flagged:
                form_privacy_flagged = True
                issues.append(ComplianceIssue(
                    category='datenschutz',
                    severity='warning',
                    title='Formular ohne Datenschutzhinweis (Art. 13)',
                    description=(
                        'Ein Formular erhebt personenbezogene Daten, ohne dass am Erhebungspunkt '
                        'ein Datenschutz-Hinweis oder eine Einwilligungs-Checkbox erkennbar ist. '
                        'Nach DSGVO Art. 13 müssen Betroffene bereits bei der Datenerhebung über '
                        'die Verarbeitung informiert werden.'
                    ),
                    risk_euro=1500,
                    legal_basis='DSGVO Art. 13',
                    recommendation=(
                        'Fügen Sie direkt am Formular einen kurzen Datenschutzhinweis mit Link zur '
                        'Datenschutzerklärung hinzu (ggf. zusätzlich eine Einwilligungs-Checkbox, '
                        'wenn keine andere Rechtsgrundlage greift).'
                    ),
                ))

        return issues

    async def _check_social_media_plugins(self, base_url: str, soup: BeautifulSoup) -> List[ComplianceIssue]:
        """
        Prüft auf eingebettete Social-Media-Plugins die ohne Consent Daten übertragen.
        Erkennt sowohl iframe-Embeds als auch script-basierte Einbindungen.
        """
        issues = []

        # ⚠️ YouTube wird hier NICHT geprüft — Video-Embeds (inkl. korrektem
        # youtube-nocookie-Ausschluss) deckt privacy_transfer_findings als
        # eigenständiges Datenschutz-Issue ab. Doppelte Erfassung würde sonst
        # ein Issue in zwei Säulen erzeugen und youtube-nocookie fälschlich flaggen.
        social_patterns = {
            'Facebook': [r'facebook\.com/plugins', r'connect\.facebook\.net', r'facebook\.com/tr'],
            'Twitter/X': [r'platform\.twitter\.com', r'syndication\.twitter\.com'],
            'Instagram': [r'instagram\.com/embed', r'cdninstagram\.com'],
            'LinkedIn': [r'platform\.linkedin\.com', r'snap\.licdn\.com'],
            'TikTok': [r'tiktok\.com/embed', r'analytics\.tiktok\.com'],
            'Pinterest': [r'assets\.pinterest\.com', r'pinterest\.com/v3'],
        }

        found_platforms = []
        for platform, patterns in social_patterns.items():
            for element in soup.find_all(['iframe', 'script', 'img'], src=True):
                src = element.get('src', '').lower()
                if any(re.search(p, src, re.I) for p in patterns):
                    if platform not in found_platforms:
                        found_platforms.append(platform)
                    break

        if found_platforms:
            issues.append(ComplianceIssue(
                category='social_media',
                severity='warning',
                title=f'Social-Media-Inhalte ohne Consent ({", ".join(found_platforms)})',
                description=(
                    f'Folgende Social-Media-Inhalte werden direkt eingebettet: {", ".join(found_platforms)}. '
                    f'Dabei werden beim Laden der Seite automatisch Daten an die jeweiligen Anbieter '
                    f'übertragen, auch ohne Nutzerinteraktion und ohne Einwilligung.'
                ),
                risk_euro=2000,
                legal_basis='DSGVO Art. 6 Abs. 1, EuGH C-40/17 (Fashion ID)',
                recommendation=(
                    'Nutzen Sie die Zwei-Klick-Lösung oder laden Sie Social-Media-Inhalte erst '
                    'nach expliziter Einwilligung. Alternativ: eingebettete Inhalte durch '
                    'datenschutzfreundliche Alternativen ersetzen (z.B. youtube-nocookie.com).'
                ),
            ))

        return issues

    def _generate_recommendations(self, issues: List[ComplianceIssue]) -> List[str]:
        """Generate prioritized recommendations based on issues found"""
        recommendations = []
        
        # Group by severity
        critical_issues = [i for i in issues if i.severity == "critical"]
        warning_issues = [i for i in issues if i.severity == "warning"]
        
        if critical_issues:
            recommendations.append("🚨 Kritische Probleme sofort beheben:")
            for issue in critical_issues[:3]:  # Top 3 critical
                recommendations.append(f"   • {issue.recommendation}")
        
        if warning_issues:
            recommendations.append("⚠️ Weitere Verbesserungen:")
            for issue in warning_issues[:3]:  # Top 3 warnings
                recommendations.append(f"   • {issue.recommendation}")
        
        return recommendations
    
    def _generate_next_steps(self, issues: List[ComplianceIssue]) -> List[Dict[str, Any]]:
        """Generate actionable next steps"""
        steps = []
        
        auto_fixable_issues = [i for i in issues if i.auto_fixable and i.severity == "critical"]
        
        if auto_fixable_issues:
            steps.append({
                "title": "KI-Automatisierung nutzen",
                "description": "Diese Probleme können automatisch behoben werden",
                "action": "ai_fix",
                "count": len(auto_fixable_issues)
            })
        
        manual_issues = [i for i in issues if not i.auto_fixable]
        if manual_issues:
            steps.append({
                "title": "Experten-Beratung empfohlen", 
                "description": "Diese Probleme erfordern individuelle Beratung",
                "action": "expert_consultation",
                "count": len(manual_issues)
            })
        
        return steps
    
    # Säule → (Kategorie, Anzeigename) für KI-bestätigte Mangel-Issues
    _PILLAR_ISSUE_META = {
        "legal":         ("impressum",       "Pflichtangaben (Impressum/Rechtstexte)"),
        "gdpr":          ("datenschutz",     "Datenschutzerklärung"),
        "cookies":       ("cookies",         "Cookie-Consent"),
        "accessibility": ("barrierefreiheit", "Barrierefreiheit"),
    }

    async def _ai_verify_unverified_pillars(self, soup, issues, unverified_pillars):
        """
        KI-Verifikation der ungeprüften Säulen gegen den realen Seitentext.
        Gibt (issues, verbleibende_unverified_pillars) zurück.

        - KI bestätigt konform  → Säule aus unverified entfernen (zählt als geprüft).
        - KI bestätigt fehlend  → critical is_missing-Issue ergänzen (Säule = 0).
        - KI nicht verfügbar    → Säule bleibt unverified (kein Risiko, Scan läuft weiter).
        """
        try:
            from ai_review_engine import ai_verify_pillar
        except Exception:
            return issues, unverified_pillars

        page_text = soup.get_text(" ", strip=True)
        still_unverified = set(unverified_pillars)

        for pillar in list(unverified_pillars):
            meta = self._PILLAR_ISSUE_META.get(pillar)
            if not meta:
                continue
            category, label = meta
            try:
                verdict = await ai_verify_pillar(pillar, page_text)
            except Exception as e:
                logger.warning(f"⚠️ KI-Verifikation '{pillar}' fehlgeschlagen: {e}")
                verdict = None

            if not verdict:
                continue  # bleibt UNVERIFIED

            if verdict["compliant"]:
                still_unverified.discard(pillar)
                logger.info(f"✅ KI bestätigt Säule '{pillar}' als konform (conf={verdict['confidence']})")
            else:
                still_unverified.discard(pillar)
                missing = ", ".join(verdict.get("missing", [])) or verdict.get("reason", "")
                issues.append(ComplianceIssue(
                    category=category,
                    severity="critical",
                    title=f"{label} fehlt oder unzureichend (KI-geprüft)",
                    description=(
                        f"Die KI-Prüfung des Seiteninhalts ergab, dass die Anforderung nicht erfüllt ist. "
                        f"{verdict.get('reason', '')}".strip()
                    ),
                    risk_euro=3000,
                    recommendation=f"Ergänzen/vervollständigen Sie: {missing}" if missing else "Inhalt vervollständigen.",
                    legal_basis=_grundlage_fuer_saeule(pillar),
                    auto_fixable=False,
                    is_missing=True,
                    metadata={"ai_verified": True, "confidence": verdict.get("confidence")},
                ))
                logger.info(f"⚠️ KI bestätigt Säule '{pillar}' als NICHT konform")

        return issues, still_unverified

    async def _enrich_with_internal_descriptions(self, issues: List[ComplianceIssue]) -> List[ComplianceIssue]:
        """
        Anreicherung der technisch erkannten Issues mit KI-generierten Compliance-Beschreibungen.
        Nutzt internen AI-Classifier (ai_legal_classifier) ohne externe API-Abhängigkeit.
        """
        try:
            return issues
        except Exception as e:
            logger.warning(f"Beschreibungs-Anreicherung fehlgeschlagen: {e}")
            return issues
    
    @staticmethod
    def _detect_cms(soup, headers: dict = None) -> Optional[str]:
        """
        Erkennt das Grundsystem (CMS) aus HTML-Signaturen und HTTP-Headern.
        Wichtig auch bei Platzhalter-/Fehlerseiten: das darunterliegende System
        (z.B. WordPress) bestimmt, welche Compliance-Pflichten nach Go-Live gelten.

        Die Signaturen liegen in compliance_engine.grundsystem, damit der
        Cookie-Scan dieselbe Erkennung benutzt (Ersteinrichtung nach Grundsystem).
        """
        from compliance_engine.grundsystem import erkenne_grundsystem
        return erkenne_grundsystem(str(soup), headers)

    @staticmethod
    def _detect_placeholder(soup) -> "tuple[bool, str]":
        """
        Erkennt Platzhalter-/Baustellen-/Coming-Soon-Seiten (HTTP 200, aber kein
        produktiver Inhalt). Gibt (is_placeholder, art) zurück.
        """
        title = (soup.title.get_text() if soup.title else "").lower()
        headings = " ".join(
            h.get_text(" ", strip=True) for h in soup.find_all(["h1", "h2"])
        ).lower()
        body_text = soup.get_text(" ", strip=True).lower()
        link_count = len(soup.find_all("a", href=True))

        # ⚠️ Wichtig gegen False Positives: Ein Signalwort ("maintenance",
        # "baustelle", …) allein reicht NICHT. Solche Wörter kommen auf produktiven
        # Seiten völlig legitim im Fließtext vor (z.B. Blog-Teaser "Predictive
        # Maintenance" oder "…während das Team auf der Baustelle ist"). Eine echte
        # Wartungs-/Baustellen-/Coming-Soon-Seite ist strukturell "dünn" (kaum Links,
        # wenig Text) UND trägt das Signalwort prominent im Titel/H1/H2. Eine Seite
        # mit voller Navigation, Footer und viel Inhalt wird daher NIE als Platzhalter
        # gewertet, egal welches Wort irgendwo im Text auftaucht.
        is_content_rich = link_count > 10 or len(body_text) > 2000
        prominent = f"{title} {headings}"

        patterns = {
            "Wartungs": ["wartungsmodus", "wartungsarbeiten", "maintenance", "under maintenance", "kurzfristig nicht verfügbar"],
            "Baustellen": ["under construction", "im aufbau", "baustelle", "seite im aufbau", "website is being built"],
            "Coming-Soon": ["coming soon", "demnächst", "in kürze online", "launching soon", "bald verfügbar", "wir sind bald für sie da"],
        }
        for kind, kws in patterns.items():
            # Signalwort prominent (Titel/Überschrift) → bewusstes Placeholder-Signal,
            # aber nur werten, wenn die Seite nicht produktiv-voll ist.
            if not is_content_rich and any(kw in prominent for kw in kws):
                return True, kind
            # Signalwort nur im Fließtext → ausschließlich bei strukturell dünner Seite,
            # sonst ist es fast immer regulärer Inhalt.
            if len(body_text) < 600 and link_count <= 3 and any(kw in body_text for kw in kws):
                return True, kind

        # Sehr wenig Inhalt + kaum Links → wahrscheinlich Platzhalter
        if len(body_text) < 400 and link_count <= 2:
            return True, "Platzhalter"
        return False, ""

    def _create_error_response(
        self, url: str, error_message: str,
        reason: str = "error", status_code: int = 0,
        detected_cms: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create error response structure (mit Klassifizierung für klare UI-Hinweise)."""
        return {
            "url": url,
            "scan_timestamp": datetime.now(),
            "error": True,
            "error_message": error_message,
            "error_reason": reason,        # unreachable|maintenance|blocked|not_found|http_error
            "status_code": status_code,
            "not_scannable": True,
            "detected_cms": detected_cms,
            "compliance_score": 0,
            "total_risk_euro": 0,
            "issues": [],
            "recommendations": [error_message],
        }

# Async context manager usage example:
# async with ComplianceScanner() as scanner:
#     result = await scanner.scan_website("https://example.com")