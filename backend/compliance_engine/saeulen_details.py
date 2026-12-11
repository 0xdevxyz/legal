"""
Rueckmeldung je Saeule: was ist offen, und warum steht eine Saeule auf 0.

Der Punktestand einer Saeule faellt ab vier gezaehlten kritischen Befunden
auf 0 und bleibt dort, ein fehlendes Kernelement setzt sie unabhaengig vom
Rest auf 0 (score_calculator.py). Gemessen am 11.12.2026 an loqal.io: fuenf
kritische Befunde, Saeule 0; wer zwei davon behob, sah nach dem naechsten
Scan dieselbe Null. Die Bewertung bleibt, wie sie ist. Dieses Modul sagt
nur dazu, was die Zahl nicht zeigen kann.

Eine Quelle fuer Scan-Ergebnis und Dashboard: gezaehlt wird mit denselben
Regeln wie im ScoreCalculator (categorize, count_effective_severities).
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Dict, Iterable, List, Optional

from .score_calculator import ScoreCalculator


def _als_objekt(issue: Any) -> Any:
    if isinstance(issue, dict):
        return SimpleNamespace(
            category=issue.get("category") or "",
            severity=issue.get("severity") or "",
            title=issue.get("title") or "",
            is_missing=bool(issue.get("is_missing")),
        )
    return issue


def berechne(
    issues: Iterable[Any],
    saeulen: Optional[Iterable[str]] = None,
) -> Dict[str, Dict[str, Any]]:
    """Je Saeule: offene Befunde und, falls sie auf 0 steht, der Grund.

    Rueckgabe je Saeule:
        kritisch    Zahl der kritischen Befunde, wie sie in der Liste stehen
        warnungen   Zahl der Warnungen
        punkte      Punktestand nach denselben Regeln wie im Scan
        grund_null  None oder
                    {"art": "kern_fehlt", "titel": ...}
                    {"art": "abzug", "kritisch_gezaehlt": n, "frei_ab": m}
                    frei_ab: so viele gezaehlte kritische Befunde duerfen
                    hoechstens offen sein, damit die Zahl ueber 0 steigt
    """
    ids: List[str] = list(saeulen) if saeulen else list(ScoreCalculator.PILLAR_IDS)
    koerbe: Dict[str, List[Any]] = {pid: [] for pid in ids}
    for roh in issues or []:
        issue = _als_objekt(roh)
        saeule = ScoreCalculator.categorize(getattr(issue, "category", ""))
        if saeule in koerbe:
            koerbe[saeule].append(issue)

    abzug_k = ScoreCalculator.SEVERITY_DEDUCTIONS["critical"]
    abzug_w = ScoreCalculator.SEVERITY_DEDUCTIONS["warning"]
    ergebnis: Dict[str, Dict[str, Any]] = {}
    for pid, liste in koerbe.items():
        kritisch = sum(1 for i in liste if getattr(i, "severity", "") == "critical")
        warnungen = sum(1 for i in liste if getattr(i, "severity", "") == "warning")
        k_gez, w_gez = ScoreCalculator.count_effective_severities(liste)
        kern = next(
            (i for i in liste
             if getattr(i, "is_missing", False) and getattr(i, "severity", "") == "critical"),
            None,
        )
        punkte = ScoreCalculator.calculate_pillar_score(
            critical_count=k_gez, warning_count=w_gez, has_missing_core=kern is not None,
        )
        grund: Optional[Dict[str, Any]] = None
        if punkte == 0:
            if kern is not None:
                grund = {"art": "kern_fehlt", "titel": getattr(kern, "title", "") or ""}
            else:
                rest = 100 - w_gez * abzug_w  # was die Warnungen uebrig lassen
                # Ohne kritische Befunde gilt der Boden fuer reine Warnungen,
                # 0 offene kritische reichen also immer.
                frei_ab = max(0, (rest - 1) // abzug_k) if rest > 0 else 0
                grund = {"art": "abzug", "kritisch_gezaehlt": k_gez, "frei_ab": frei_ab}
        ergebnis[pid] = {
            "kritisch": kritisch,
            "warnungen": warnungen,
            "punkte": punkte,
            "grund_null": grund,
        }
    return ergebnis


def mit_ausgangsstand(
    aktuell: Dict[str, Dict[str, Any]],
    fruehere: Iterable[Dict[str, Dict[str, Any]]],
) -> Dict[str, Dict[str, Any]]:
    """Traegt je Saeule den Ausgangsstand nach: die hoechste Zahl kritischer
    Befunde aus den frueheren Scans derselben Website (mindestens der
    heutige Stand). Daraus wird im Dashboard "2 von 5 kritischen Punkten
    offen". Ohne fruehere Scans ist der Ausgangsstand der heutige Stand."""
    for pid, werte in aktuell.items():
        hoechst = werte.get("kritisch", 0)
        for alt in fruehere or []:
            hoechst = max(hoechst, int((alt.get(pid) or {}).get("kritisch", 0)))
        werte["kritisch_ausgang"] = hoechst
    return aktuell
