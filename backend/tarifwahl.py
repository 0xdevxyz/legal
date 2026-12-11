"""Welcher Tarif passt? Aus der Messung der Website und wenigen Kernfragen.

Anlass (Daniel, 11.12.2026): Ein Besucher sieht nach dem Scan vier Tarife und
soll selbst herausfinden, welcher zu ihm passt. complyo misst die Website
ohnehin, also kann es die Auswahl begründen statt sie dem Besucher zu
überlassen: Adresse eingeben, Messung, dazu die Fragen, die keine Messung
beantwortet.

Was gemessen wird und was gefragt werden muss
---------------------------------------------
Gemessen: Befunde je Bereich und der Name eines vorhandenen Cookie-Banners
(compliance_engine/banner_erkennung.py).

Gefragt, weil es auf keiner Website steht:
  * eine Website, mehrere, oder Websites für Kunden (entscheidet Agentur)
  * vorhandenen Cookie-Banner behalten oder ersetzen
  * Beschäftigte, Umsatz und ob Verbraucher über die Website kaufen, buchen
    oder einen Vertrag schließen (BFSG-Einordnung)
  * was complyo übernehmen soll: Datenschutzerklärung und Impressum,
    Shop-Texte (AGB, Widerruf), Barrierefreiheit, Update-Service

Regeln
------
  * Websites für Kunden oder ab sechs eigene: Agentur.
  * Sonst zählen die Bausteine. Keiner: Free. Einer: Start mit diesem
    Baustein. Ab zwei: Pro, weil Pro alle Bereiche enthält.
  * Die BFSG-Einordnung nimmt dieselbe Regel wie Pflichtenradar und Scan
    (pflichten_katalog, Regel "bfsg"), damit drei Stellen nie drei Antworten
    geben.

Was diese Empfehlung NICHT ist
------------------------------
Keine Sperre und keine Rechtsauskunft. Buchbar ist jeder Tarif. Die Texte
sagen "gemessen" und "nach Ihren Angaben", nie "Sie brauchen" oder "Sie sind
nicht betroffen": ob eine Pflicht im Einzelfall greift, ist Rechtsberatung.
Das Werkzeug muss auch "Start reicht" und "kein bezahlter Tarif nötig" sagen
können. Eine Auswahlhilfe, die immer Pro empfiehlt, ist ein Verkaufstrick
und wird als solcher erkannt.

Keine Preise. Wie tarifempfehlung.py nennt dieses Modul Tarife und Bausteine,
keine Beträge; die stehen an einer Stelle (landing-react, angebot.ts).
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Tarifkennungen wie in /register?plan=... und GET /api/stripe/plans.
FREE, START, PRO, AGENTUR = "free", "single", "pro", "agency"
TARIF_NAME = {FREE: "Free", START: "Start", PRO: "Pro", AGENTUR: "Agentur"}

# Modulkennungen wie in der Registrierung (dashboard-react, register/page.tsx)
# und database_service: cookie, accessibility, legal_texts, monitoring.
COOKIE, A11Y, TEXTE, UPDATES = "cookie", "accessibility", "legal_texts", "monitoring"
ALLE_MODULE = [COOKIE, A11Y, TEXTE, UPDATES]
MODUL_NAME = {
    COOKIE: "Cookie-Banner und Einwilligung",
    A11Y: "Barrierefreiheit",
    TEXTE: "Datenschutzerklärung und Rechtstexte",
    UPDATES: "Update-Service",
}

# Wünsche aus dem Formular und das Modul, das sie abdeckt.
#
# Seit 11.12.2026 (Daniel) fragt das Formular Datenschutzerklärung und
# Impressum als EINE Angabe ("texte") und die Shop-Texte getrennt ("shop":
# AGB, Widerrufsbelehrung). Grund: Datenschutz und Impressum braucht jede
# Website, Shop-Texte nur, wer online verkauft; zwei Kästchen für denselben
# Baustein haben zudem den Eindruck von zwei Bausteinen erweckt. Technisch
# liegt alles weiter im Modul legal_texts, ein eigener Shop-Baustein mit
# eigenem Preis ist nicht entschieden. "datenschutz" und "rechtstexte" sind
# die alten Kennungen und bleiben gültig.
WUNSCH_MODUL = {
    "cookie": COOKIE,
    "barrierefreiheit": A11Y,
    "texte": TEXTE,
    "shop": TEXTE,
    "datenschutz": TEXTE,
    "rechtstexte": TEXTE,
    "updates": UPDATES,
}
_TEXT_WUNSCH = {
    "texte": "Datenschutzerklärung und Impressum",
    "datenschutz": "Datenschutzerklärung",
    "rechtstexte": "Rechtstexte",
    "shop": "Shop-Texte (AGB, Widerrufsbelehrung)",
}

WEBSITES = ("eine", "mehrere", "viele", "kunden")
BANNER = ("behalten", "wechseln", "keiner")
BESCHAEFTIGTE = ("1-9", "10-49", "50-249", "250+")
UMSATZ = ("<=2m", "2-10m", "10-50m", ">50m")

# Dieselben drei Stufen wie Pflichtenradar und Scan.
GREIFT, OFFEN, NICHT_ANGEZEIGT = "applies", "check", "not_indicated"

_BFSG_LABEL = {
    GREIFT: "BFSG greift nach Ihren Angaben wahrscheinlich",
    OFFEN: "BFSG-Einordnung offen",
    NICHT_ANGEZEIGT: "BFSG-Pflicht nach Ihren Angaben nicht angezeigt",
}

GRUNDLAGE = (
    "Grundlage: die Messung Ihrer Website und Ihre Angaben. Eine Empfehlung, "
    "keine Voraussetzung und keine Rechtsberatung: buchbar ist jeder Tarif."
)


def _zahl(wert: Any) -> int:
    try:
        return max(0, min(int(wert), 100000))
    except (TypeError, ValueError):
        return 0


def _befunde(n: int) -> str:
    return "1 Befund" if n == 1 else f"{n} Befunde"


def bfsg_einordnung(antworten: Dict[str, Any]) -> Dict[str, Any]:
    """BFSG-Einordnung aus den drei Angaben, mit der Regel des Pflichtenradars."""
    vertrag = antworten.get("verbraucher_vertrag")
    beschaeftigte = antworten.get("beschaeftigte")
    umsatz = antworten.get("umsatz")

    if vertrag is None:
        return {
            "status": OFFEN,
            "label": _BFSG_LABEL[OFFEN],
            "text": (
                "Ob Verbraucher über die Website kaufen, buchen oder einen "
                "Vertrag schließen können, ist nicht angegeben. Davon hängt "
                "ab, ob das BFSG die Website überhaupt erfasst."
            ),
        }
    if vertrag is False:
        return {
            "status": NICHT_ANGEZEIGT,
            "label": _BFSG_LABEL[NICHT_ANGEZEIGT],
            "text": (
                "Das BFSG erfasst Websites, über die Verbraucher kaufen, "
                "buchen oder einen Vertrag schließen. Nach Ihren Angaben ist "
                "das bei Ihnen nicht der Fall. Die Messung bleibt davon "
                "unberührt: jede Abweichung von WCAG 2.1 AA bleibt ein Befund."
            ),
        }
    if beschaeftigte not in BESCHAEFTIGTE or umsatz not in UMSATZ:
        return {
            "status": OFFEN,
            "label": _BFSG_LABEL[OFFEN],
            "text": (
                "Verbraucher können über die Website kaufen, buchen oder "
                "einen Vertrag schließen. Ob die Ausnahme für "
                "Kleinstunternehmen in Frage kommt, hängt an Beschäftigten "
                "und Umsatz; beides ist nicht angegeben."
            ),
        }

    profil = {
        "employees": beschaeftigte, "revenue": umsatz,
        "b2c": True, "online_shop": True, "digital_service": True,
    }
    try:
        from pflichten_katalog import PFLICHTEN
        regel = next(r for r in PFLICHTEN if r["id"] == "bfsg")
        status = regel["evaluate"](profil)[0]
    except Exception as e:  # pragma: no cover - Katalog ist Teil des Backends
        logger.warning("tarifwahl: BFSG-Regel nicht erreichbar: %s", e)
        status = OFFEN

    if status == GREIFT:
        text = (
            "Verbraucher können über die Website kaufen, buchen oder einen "
            "Vertrag schließen, und nach Beschäftigten und Umsatz liegt kein "
            "Kleinstunternehmen vor. Danach fällt die Website wahrscheinlich "
            "unter das BFSG."
        )
    elif status == OFFEN:
        text = (
            "Verbraucher können über die Website kaufen, buchen oder einen "
            "Vertrag schließen. Mit unter 10 Beschäftigten und höchstens "
            "2 Mio. € Umsatz kommt die Ausnahme für Kleinstunternehmen in "
            "Frage. Sie gilt für Dienstleistungen, nicht für den Verkauf von "
            "Produkten. Bitte prüfen lassen, was bei Ihnen zutrifft."
        )
    else:
        text = "Nach Ihren Angaben ist eine BFSG-Pflicht nicht angezeigt."
    return {"status": status, "label": _BFSG_LABEL.get(status, _BFSG_LABEL[OFFEN]), "text": text}


def empfehlung(antworten: Optional[Dict[str, Any]],
               messung: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Tarifempfehlung aus Antworten und Messung.

    antworten: websites, banner, beschaeftigte, umsatz, verbraucher_vertrag,
        wuensche (Liste aus WUNSCH_MODUL). Alles optional; was fehlt, bleibt
        offen und wird als offen benannt, nicht geraten.
    messung: bereiche {cookies, barrierefreiheit, dsgvo, rechtstexte: Zahl der
        Befunde} und banner_anbieter (Name oder None).
    """
    antworten = antworten or {}
    messung = messung or {}
    bereiche = messung.get("bereiche") or {}
    n_cookies = _zahl(bereiche.get("cookies"))
    n_a11y = _zahl(bereiche.get("barrierefreiheit"))
    n_texte = _zahl(bereiche.get("rechtstexte")) + _zahl(bereiche.get("dsgvo"))
    anbieter = messung.get("banner_anbieter")
    anbieter = str(anbieter)[:60] if anbieter else None

    websites = antworten.get("websites") if antworten.get("websites") in WEBSITES else None
    banner = antworten.get("banner") if antworten.get("banner") in BANNER else None
    wuensche = [w for w in (antworten.get("wuensche") or []) if w in WUNSCH_MODUL]

    bfsg = bfsg_einordnung(antworten)
    hinweise: List[str] = []
    # Modul -> Begründung. Ein Wörterbuch, damit jeder Baustein genau einen
    # Grund trägt und der gemessene Grund vor dem gewählten steht.
    bausteine: Dict[str, str] = {}

    # --- Cookie-Banner -----------------------------------------------------
    mit_anbieter = f" ({anbieter})" if anbieter else ""
    if banner == "behalten":
        if n_cookies:
            hinweise.append(
                f"Gemessen: {_befunde(n_cookies)} im Bereich Cookies, obwohl ein "
                f"Banner läuft{mit_anbieter}. Sie behalten den Banner, deshalb "
                "ist der Cookie-Baustein nicht Teil der Empfehlung; die Befunde "
                "bleiben damit offen."
            )
    elif banner == "wechseln":
        bausteine[COOKIE] = (
            f"Sie möchten den vorhandenen Banner{mit_anbieter} ersetzen"
            + (f"; gemessen: {_befunde(n_cookies)} im Bereich Cookies." if n_cookies else ".")
        )
    elif banner == "keiner" and n_cookies:
        bausteine[COOKIE] = f"Kein Banner im Einsatz, gemessen: {_befunde(n_cookies)} im Bereich Cookies."
    elif banner == "keiner" and "cookie" not in wuensche:
        hinweise.append(
            "Gemessen: keine Befunde im Bereich Cookies. Aus der Messung "
            "ergibt sich derzeit kein Anlass für einen Banner."
        )
    if "cookie" in wuensche and banner != "behalten" and COOKIE not in bausteine:
        bausteine[COOKIE] = "Von Ihnen gewählt."

    # --- Barrierefreiheit --------------------------------------------------
    if bfsg["status"] == GREIFT and n_a11y:
        bausteine[A11Y] = (
            f"{bfsg['label']}, gemessen: {_befunde(n_a11y)} gegen WCAG 2.1 AA."
        )
    elif "barrierefreiheit" in wuensche:
        if bfsg["status"] == NICHT_ANGEZEIGT:
            bausteine[A11Y] = "Von Ihnen gewählt, freiwillig: eine BFSG-Pflicht ist nach Ihren Angaben nicht angezeigt."
        else:
            bausteine[A11Y] = "Von Ihnen gewählt" + (f", gemessen: {_befunde(n_a11y)} gegen WCAG 2.1 AA." if n_a11y else ".")
    elif n_a11y and bfsg["status"] == OFFEN:
        hinweise.append(
            f"Gemessen: {_befunde(n_a11y)} zur Barrierefreiheit. Ob daran eine "
            "BFSG-Pflicht hängt, ist nach Ihren Angaben offen; der Baustein "
            "ist deshalb nicht Teil der Empfehlung."
        )

    # --- Datenschutzerklärung und Rechtstexte ------------------------------
    gewaehlt_texte = [w for w in _TEXT_WUNSCH if w in wuensche]
    if gewaehlt_texte:
        bausteine[TEXTE] = (
            "Von Ihnen gewählt: " + " sowie ".join(_TEXT_WUNSCH[w] for w in gewaehlt_texte)
            + (f"; gemessen: {_befunde(n_texte)} in Datenschutz und Rechtstexten." if n_texte else ".")
        )
        if "shop" in wuensche and antworten.get("verbraucher_vertrag") is False:
            hinweise.append(
                "Sie haben Shop-Texte gewählt, aber angegeben, dass die Website "
                "nur informiert. Eine Widerrufsbelehrung setzt voraus, dass "
                "Verbraucher über die Website bestellen können; bitte Frage 3 prüfen."
            )
    elif n_texte:
        hinweise.append(
            f"Gemessen: {_befunde(n_texte)} in Datenschutz und Rechtstexten. "
            "Der Baustein ist nicht gewählt und deshalb nicht Teil der Empfehlung."
        )

    # --- Update-Service ----------------------------------------------------
    if "updates" in wuensche:
        bausteine[UPDATES] = "Von Ihnen gewählt: laufende Nachprüfung und Meldung, wenn sich etwas ändert."

    # --- Tarif -------------------------------------------------------------
    module = [m for m in ALLE_MODULE if m in bausteine]
    gruende: List[str] = []
    if websites in ("kunden", "viele"):
        tarif = AGENTUR
        gruende.append(
            "Sie betreuen Websites für Kunden." if websites == "kunden"
            else "Sie betreiben sechs oder mehr Websites."
        )
        gruende.append("Start und Pro gelten für eine Website, der Agentur-Tarif für mehrere mit vollem Pro-Umfang.")
        module = list(ALLE_MODULE)
    elif not module:
        tarif = FREE
        gruende.append(
            "Aus Messung und Angaben ergibt sich kein Baustein, für den ein "
            "bezahlter Tarif nötig wäre. Free hält den Befund fest und enthält einen Fix."
        )
    elif len(module) == 1:
        tarif = START
        gruende.append(f"Ein Baustein: {MODUL_NAME[module[0]]}. Dafür reicht Start.")
    else:
        tarif = PRO
        gruende.append(
            f"{len(module)} Bausteine: " + ", ".join(MODUL_NAME[m] for m in module)
            + ". Ab zwei Bausteinen passt Pro, weil Pro alle Bereiche enthält."
        )
        module = list(ALLE_MODULE)

    if websites == "mehrere" and tarif in (START, PRO):
        hinweise.append(
            "Start und Pro gelten für eine Website. Bei mehreren Websites "
            "lohnt der Vergleich mit dem Agentur-Tarif."
        )

    pfad = f"/register?plan={tarif}"
    if tarif == START:
        pfad += f"&module={module[0]}"

    return {
        "tarif": tarif,
        "tarif_name": TARIF_NAME[tarif],
        "module": module,
        "bausteine": [
            {"id": m, "name": MODUL_NAME[m], "grund": bausteine[m]}
            for m in ALLE_MODULE if m in bausteine
        ],
        "gruende": gruende,
        "hinweise": hinweise,
        "bfsg": bfsg,
        "banner_anbieter": anbieter,
        "register_pfad": pfad,
        "grundlage": GRUNDLAGE,
    }
