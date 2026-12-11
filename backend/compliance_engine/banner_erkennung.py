"""Welcher Einwilligungs-Banner läuft auf der geprüften Seite?

Anlass (11.12.2026): Die Tarifauswahl auf der Ergebnisseite fragt, ob schon
ein Cookie-Banner im Einsatz ist. Wer das gefragt wird, weiß es oft nicht
oder kennt den Namen nicht. Die Seite verrät es: jeder verbreitete Banner
lädt ein Skript mit eigener Adresse oder hinterlässt eine feste Kennung im
Quelltext. Also misst der Scan es und die Frage ist vorbelegt.

Bis dahin gab es zwei Erkennungen, beide nicht für diesen Zweck:
`checks/tcf_check.detect_cmp_from_scripts` kennt nur TCF-Anbieter, und
`automated_cookie_scanner._detect_cmp` läuft nur im Browser-Scan des Widgets
und sucht "klaro" und "cookieconsent" als bloße Teilzeichenfolge.

Was dieses Modul NICHT sagt: ob der Banner richtig arbeitet. Das misst die
Cookie-Prüfung (was lädt vor der Einwilligung). Hier steht nur der Name.

Die Muster sind bewusst eng (Hostname oder Plugin-Pfad, keine Alltagswörter),
damit ein Blogartikel über Cookiebot nicht als Cookiebot-Einsatz zählt:
gesucht wird nur in Skript- und Link-Adressen, in den mitgeschnittenen
Netzwerkabrufen, in id/class-Kennungen und im Inhalt eingebetteter Skripte,
nie im Fließtext.

Eingebettete Skripte zählen seit der Live-Nachmessung vom 11.12.2026 mit:
Real Cookie Banner verschleiert seine Skriptadressen (Schutz vor
Werbeblockern), der Name steht dort nur in der eingebetteten Konfiguration;
auf devowl.io blieb die Erkennung deshalb leer. Dasselbe gilt für
Ladeschnipsel, die die Banner-Adresse per JavaScript zusammensetzen.

Grenze, die bleibt: Ein Banner, der erst über einen Tag Manager nachgeladen
wird, steht nicht im Quelltext. Ohne Browser-Rendering sieht ihn diese
Erkennung nicht (gemessen an cookiebot.com). Die Oberfläche sagt deshalb
"im Quelltext nicht gefunden", nie "es gibt keinen".
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

# (Name, Muster in Adressen, Muster in id/class-Kennungen)
# Reihenfolge = Vorrang: der eigene Banner zuerst, dann die spezifischen.
_ANBIETER: List[Tuple[str, Tuple[str, ...], Tuple[str, ...]]] = [
    ("Complyo", ("api.complyo.de/api/widgets", "complyo.de/api/widgets", "/widgets/cookie"), ("complyo-cookie",)),
    ("Cookiebot", ("consent.cookiebot.com", "consentcdn.cookiebot.com", "consent.cookiebot.eu"), ("cybotcookiebotdialog",)),
    ("Usercentrics", ("app.usercentrics.eu", "web.cmp.usercentrics.eu", "privacy-proxy.usercentrics.eu"), ("usercentrics-root", "usercentrics-cmp")),
    ("OneTrust", ("cdn.cookielaw.org", "cookie-cdn.cookiepro.com"), ("onetrust-banner-sdk", "onetrust-consent-sdk")),
    ("Borlabs Cookie", ("/borlabs-cookie/",), ("borlabscookie", "borlabs-cookie")),
    ("Real Cookie Banner", ("/real-cookie-banner/", "/real-cookie-banner-pro/", '"textdomain":"real-cookie-banner"'), ()),
    ("Complianz", ("/complianz-gdpr/", "/complianz-gdpr-premium/"), ("cmplz-cookiebanner",)),
    ("CCM19", ("ccm19.de/", "/ccm19/"), ("ccm-root",)),
    ("consentmanager", ("consentmanager.net/", "cdn.consentmanager."), ("cmpbox",)),
    ("CookieYes", ("cdn-cookieyes.com", "/cookie-law-info/"), ("cky-consent-container", "cookie-law-info-bar")),
    ("CookieFirst", ("consent.cookiefirst.com",), ("cookiefirst-root",)),
    ("Cookie-Script", ("cdn.cookie-script.com",), ("cookiescript_injected",)),
    ("iubenda", ("cdn.iubenda.com/cs", "iubenda.com/cookie-solution"), ("iubenda-cs-banner",)),
    ("Didomi", ("sdk.privacy-center.org",), ("didomi-host", "didomi-popup")),
    ("Cookie Notice", ("/cookie-notice/",), ("cookie-notice",)),
    ("GDPR Cookie Compliance", ("/gdpr-cookie-compliance/",), ("moove_gdpr_cookie_info_bar",)),
    ("Klaro", ("/klaro.js", "/klaro.min.js", "/klaro-no-css.js", "cdn.kiprotect.com/klaro"), ("klaro",)),
    ("Cookie Consent (Osano)", ("cookieconsent.min.js", "cdn.osano.com"), ("cc-window",)),
]

_ADRESSE_RE = re.compile(r"""(?:src|href|data-src)\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
_KENNUNG_RE = re.compile(r"""(?:id|class)\s*=\s*["']([^"']+)["']""", re.IGNORECASE)


# Nur echte Tags. Ein Codebeispiel im Text ("&lt;script src=...&gt;") ist
# kein Tag und damit kein Einsatz.
_LADE_TAG_RE = re.compile(r"<(?:script|link|iframe)\b[^>]*>", re.IGNORECASE)
_TAG_RE = re.compile(r"<[a-zA-Z][^>]*>")


def _adressen(html: str) -> List[str]:
    return [
        a.lower()
        for tag in _LADE_TAG_RE.findall(html or "")
        for a in _ADRESSE_RE.findall(tag)
    ]


_SKRIPT_RE = re.compile(r"<script\b[^>]*>(.*?)</script>", re.IGNORECASE | re.DOTALL)


def _skriptinhalte(html: str) -> List[str]:
    """Inhalte eingebetteter Skripte, klein geschrieben, JSON-Schrägstriche entschärft."""
    return [
        t.lower().replace("\\/", "/")
        for t in _SKRIPT_RE.findall(html or "") if t.strip()
    ]


def _kennungen(html: str) -> set:
    worte: set = set()
    for tag in _TAG_RE.findall(html or ""):
        for wert in _KENNUNG_RE.findall(tag):
            worte.update(w for w in wert.lower().split() if w)
    return worte


def erkenne(html: Optional[str], request_urls: Optional[Iterable[str]] = None) -> Optional[Dict[str, Any]]:
    """Name des Einwilligungs-Banners oder None.

    Args:
        html: Quelltext der Startseite, wenn vorhanden der gerenderte.
        request_urls: mitgeschnittene Netzwerkabrufe des Browser-Renderings.

    Returns:
        {"name": ..., "beleg": "adresse" | "skript" | "kennung"} oder None.
        None heißt "keinen der bekannten Banner gefunden", nicht "es gibt
        keinen".
    """
    adressen = _adressen(html or "")
    for u in request_urls or []:
        if isinstance(u, str):
            adressen.append(u.lower())
    kennungen = _kennungen(html or "")

    for name, in_adresse, in_kennung in _ANBIETER:
        if any(m in a for m in in_adresse for a in adressen):
            return {"name": name, "beleg": "adresse"}
    skripte = _skriptinhalte(html or "")
    for name, in_adresse, in_kennung in _ANBIETER:
        if any(m in t for m in in_adresse for t in skripte):
            return {"name": name, "beleg": "skript"}
    for name, in_adresse, in_kennung in _ANBIETER:
        if any(k == m or k.startswith(m + "-") or k.startswith(m + "_") for m in in_kennung for k in kennungen):
            return {"name": name, "beleg": "kennung"}
    return None
