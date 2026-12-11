"""
Saeulendetails eines Scans plus Ausgangsstand aus den frueheren Scans
derselben Website (compliance_engine/saeulen_details.py rechnet, dieses
Modul liest die Historie).

Gelesen werden hoechstens 20 Scans der letzten 90 Tage, je Befund nur
Kategorie, Stufe, Titel und is_missing. Ein Fehler darf die Antwort nie
kippen: dann fehlt der Ausgangsstand, der Scan wird trotzdem angezeigt.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, Iterable, List, Optional

from compliance_engine import saeulen_details

logger = logging.getLogger(__name__)

_FRUEHERE_SCANS = """
    SELECT (SELECT jsonb_agg(jsonb_build_object(
                'category', i->>'category', 'severity', i->>'severity',
                'title', i->>'title', 'is_missing', (i->>'is_missing') = 'true'))
            FROM jsonb_array_elements(
                CASE WHEN jsonb_typeof(s.scan_data->'issues') = 'array'
                     THEN s.scan_data->'issues' ELSE '[]'::jsonb END) i) AS befunde
    FROM scan_history s
    WHERE s.user_id = $1 AND s.url = $2 AND s.scan_id <> $3
      AND s.scan_timestamp > NOW() - INTERVAL '90 days'
    ORDER BY s.scan_timestamp DESC
    LIMIT 20
"""


async def rueckmeldung(
    connection,
    user_id: Any,
    url: Optional[str],
    scan_id: Optional[str],
    issues: Iterable[Any],
    saeulen: Optional[List[str]] = None,
) -> Dict[str, Dict[str, Any]]:
    try:
        aktuell = saeulen_details.berechne(issues or [], saeulen)
    except Exception as e:
        logger.warning("Saeulendetails nicht berechenbar: %r", e)
        return {}
    fruehere: List[Dict[str, Dict[str, Any]]] = []
    try:
        if connection is not None and user_id not in (None, "") and url:
            zeilen = await connection.fetch(_FRUEHERE_SCANS, int(user_id), url, scan_id or "")
            for z in zeilen:
                befunde = z["befunde"]
                if isinstance(befunde, str):
                    befunde = json.loads(befunde)
                fruehere.append(saeulen_details.berechne(befunde or [], saeulen))
    except Exception as e:
        logger.warning("Ausgangsstand der Saeulen nicht lesbar: %r", e)
    return saeulen_details.mit_ausgangsstand(aktuell, fruehere)


def saeulen_aus(pillar_scores: Any) -> Optional[List[str]]:
    """Die Saeulen, die der Scan gewertet hat (Rechtsraum), oder None."""
    ids = [p.get("pillar") for p in (pillar_scores or [])
           if isinstance(p, dict) and p.get("pillar")]
    return ids or None
