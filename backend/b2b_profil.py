"""
Verbraucherpflichten des Shop-Checks nach Unternehmensprofil einordnen.

Widerrufsbelehrung (§§ 312g, 355 BGB) und Kuendigungsknopf (§ 312k BGB)
setzen einen Verbrauchervertrag voraus. Der Shop-Check erkennt ein reines
B2B-Angebot nur an einer ausdruecklichen Klausel auf der Website oder in
den AGB. Das Unternehmensprofil (company_profiles, Feld b2c) las er nicht:
ein Konto, das dort "kein Angebot an Verbraucher" angegeben hat, bekam
trotzdem zwei kritische Befunde und die Saeule Pflichttexte auf 0
(gemessen 11.12.2026 an loqal.io).

Linie (Entscheidung Daniel, 11.12.2026): Die Selbstauskunft streicht den
Befund nicht. Sie macht aus den kritischen Verbraucherbefunden EINE Warnung
"Verbraucherausschluss auf der Website nicht erkennbar". Der Mangel ist dann
nicht die fehlende Widerrufsbelehrung, sondern dass die Website nicht sagt,
was das Profil sagt. Steht die Klausel auf der Website, meldet der
Shop-Check selbst "Als reines B2B-Angebot eingestuft" und dieses Modul hat
nichts zu tun.

Es urteilt nicht (RDG): die Texte sagen "nach Ihren Angaben" und "pruefen".

Ort: neben bfsg_einordnung.py, nicht in compliance_engine/, und nur im
Rechtsraum "de" aufgerufen.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional

TITEL = "Verbraucherausschluss auf der Website nicht erkennbar"

# Befunde des Shop-Checks, die einen Verbrauchervertrag voraussetzen.
_VERBRAUCHER_BEFUND = re.compile(r"widerruf|k(?:ü|ue)ndigungsbutton|k(?:ü|ue)ndigungsknopf", re.I)


def _lies(issue: Any, name: str, default: Any = None) -> Any:
    if isinstance(issue, dict):
        return issue.get(name, default)
    return getattr(issue, name, default)


def _setze(issue: Any, name: str, wert: Any) -> None:
    if isinstance(issue, dict):
        issue[name] = wert
    else:
        setattr(issue, name, wert)


def profil_sagt_b2b(profil: Optional[Dict[str, Any]]) -> bool:
    """True nur bei ausdruecklichem Nein auf die Frage nach Verbrauchern.
    Ein fehlendes Profil oder eine offene Antwort ist kein Nein."""
    return isinstance(profil, dict) and profil.get("b2c") is False


def _ist_verbraucherbefund(issue: Any) -> bool:
    return (
        (_lies(issue, "category") or "").lower() == "shop"
        and _lies(issue, "severity") in ("critical", "warning")
        and bool(_VERBRAUCHER_BEFUND.search(_lies(issue, "title") or ""))
    )


def anwenden(issues: Iterable[Any], profil: Optional[Dict[str, Any]]) -> List[Any]:
    """Fasst die Verbraucherbefunde zu einer Warnung zusammen, wenn das Profil
    ein reines B2B-Angebot nennt. Idempotent; ohne B2B-Profil unveraendert."""
    liste = list(issues or [])
    if not profil_sagt_b2b(profil):
        return liste
    betroffen = [i for i in liste if _ist_verbraucherbefund(i)]
    if not betroffen:
        return liste

    traeger = betroffen[0]
    ersetzt = [(_lies(i, "title") or "") for i in betroffen]
    _setze(traeger, "severity", "warning")
    _setze(traeger, "title", TITEL)
    _setze(traeger, "description", (
        "Nach Ihren Profilangaben richtet sich das Angebot nicht an Verbraucher. "
        "Auf der Website und in den AGB steht dazu keine ausdrückliche Klarstellung, "
        "und die Seite zeigt Merkmale eines Abo- oder Bestellangebots. Ohne die "
        "Klarstellung wäre von Verbrauchergeschäft auszugehen; dann wären "
        "Widerrufsbelehrung und Kündigungsschaltfläche zu prüfen."
    ))
    _setze(traeger, "recommendation", (
        "Nehmen Sie den Ausschluss von Verbrauchern ausdrücklich in die AGB auf und "
        "wiederholen Sie ihn dort, wo bestellt oder gebucht wird (zum Beispiel: "
        "\"Das Angebot richtet sich ausschließlich an Unternehmer im Sinne des § 14 BGB.\"). "
        "Trifft die Profilangabe nicht zu, korrigieren Sie bitte das Profil."
    ))
    _setze(traeger, "legal_basis", "§ 13, § 14 BGB (Verbraucher / Unternehmer)")
    _setze(traeger, "risk_euro", 0)
    _setze(traeger, "is_missing", False)
    _setze(traeger, "auto_fixable", False)
    meta = _lies(traeger, "metadata") or {}
    if not isinstance(meta, dict):
        meta = {}
    meta["b2b_profil"] = {"ersetzt": ersetzt, "quelle": "Unternehmensprofil (b2c: nein)"}
    _setze(traeger, "metadata", meta)

    rest = [i for i in betroffen[1:]]
    return [i for i in liste if not any(i is r for r in rest)]
