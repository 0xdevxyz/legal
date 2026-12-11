"""
Kein Kauf ohne protokollierte Vertragsannahme.

Bis zum 11.12.2026 hing der Nachweis allein am Formular der Registrierung:
der Haken war im Browser Pflicht, der Server pruefte ihn nicht, und
`/api/stripe/create-checkout` fragte nicht danach. Wer das Formular umging
(eigener Aufruf, Google-Registrierung) oder dessen Protokollzeile nicht
geschrieben wurde (`protokolliere_vertragsannahme` ist best effort), konnte
kaufen, ohne dass complyo Unternehmereigenschaft, AGB und AVV belegen kann.
Ohne diesen Beleg traegt der Ausschluss von Verbrauchern nicht (Widerruf,
§ 312j, § 312k BGB), und ohne AVV darf complyo keine Besucherdaten
verarbeiten.

Geprueft wird die juengste Zeile des Kontos in `vertragsannahmen`: als
Unternehmer bestaetigt, AGB und AVV in der aktuellen Fassung. Gelesen wird
dieselbe Zeile wie in vertrag_routes (`/api/auth/vertragsstand`).
"""
from typing import Any, Dict, Optional

from vertragsstand import AGB_VERSION, AVV_VERSION

HINWEIS_FEHLT = (
    "Bitte bestätigen Sie zuerst die AGB und den Auftragsverarbeitungsvertrag. "
    "Melden Sie sich dazu im Dashboard an, dort erscheint die Bestätigung."
)


async def aktuelle_annahme(conn, user_id: int) -> Optional[Dict[str, Any]]:
    """Die juengste Annahme des Kontos, wenn sie vollstaendig und aktuell ist, sonst None.

    Datenbankfehler reicht die Funktion weiter. Der Aufrufer entscheidet, und
    im Kaufweg heisst das: kein Kauf (503), nicht „wird schon stimmen“.
    """
    zeile = await conn.fetchrow(
        """SELECT agb_version, avv_version, unternehmer_bestaetigt, angenommen_am
           FROM vertragsannahmen
           WHERE user_id = $1
           ORDER BY angenommen_am DESC, id DESC
           LIMIT 1""",
        int(user_id),
    )
    if not zeile:
        return None
    zeile = dict(zeile)
    if not zeile.get("unternehmer_bestaetigt"):
        return None
    if zeile.get("agb_version") != AGB_VERSION or zeile.get("avv_version") != AVV_VERSION:
        return None
    return zeile
