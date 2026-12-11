"""
Bestellbestaetigung nach dem Kauf eines Tarifs.

Bis zum 11.12.2026 bekam ein Kaeufer nur den Zahlungsbeleg von Stripe.
§ 312i Abs. 1 Nr. 3 BGB verlangt (auch zwischen Unternehmern) die
unverzuegliche Bestaetigung der Bestellung auf elektronischem Weg, und der
Kunde muss die Vertragsbestimmungen abrufen und speichern koennen. Die Mail
nennt deshalb Tarif, Nettopreis, Kuendigungsfrist und die Fassungen von AGB
und AVV, die das Konto angenommen hat, mit Zeitpunkt und Adresse der Texte.

Aufgerufen aus stripe_routes, sobald `_apply_plan_activation` eine NEUE
Subscription meldet (einmal je Kauf, auch wenn Webhook und verify-checkout
beide laufen). Best effort: scheitert die Mail, steht die Freischaltung
trotzdem, und Stripe darf deswegen nichts wiederholen.

Die Mail behauptet nichts ueber den Zustand der Website des Kunden
(Haftungslinie): nur was gebucht wurde und welche Texte gelten.
"""
import asyncio
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import mail_layout
from vertrag_pflicht import aktuelle_annahme

logger = logging.getLogger(__name__)

TARIFNAMEN = {
    "single": "Start",
    "pro": "Pro",
    "agency": "Agentur",
    "agency_extra": "Agentur, zusätzliche Website",
    "agency2": "Agentur, Folgepaket",
    "monitor": "Monitoring",
}
KUENDIGUNG = "mit einer Frist von 30 Tagen zum Ende eines Abrechnungszeitraums (AGB Ziffer 7)"
AGB_URL = "https://complyo.de/agb"
AVV_URL = "https://complyo.de/avv"
DASHBOARD_URL = "https://app.complyo.de/dashboard"
_BERLIN = ZoneInfo("Europe/Berlin")


def _datum(fassung: Optional[str]) -> str:
    """'2026-10-01' wird '01.10.2026'. Alles andere bleibt, wie es ist."""
    try:
        return datetime.strptime(fassung or "", "%Y-%m-%d").strftime("%d.%m.%Y")
    except ValueError:
        return fassung or ""


def _betrag(cent: Any) -> Optional[str]:
    try:
        wert = int(cent)
    except (TypeError, ValueError):
        return None
    return f"{wert // 100},{wert % 100:02d} €"


def zeilen(plan: str, abrechnung: str, netto_cent: Any,
           annahme: Optional[Dict[str, Any]]) -> List[Tuple[str, str]]:
    """Die Angaben der Bestellung als (Bezeichnung, Wert), ohne HTML."""
    z: List[Tuple[str, str]] = [("Tarif", TARIFNAMEN.get(plan, plan))]
    betrag = _betrag(netto_cent)
    je = "Jahr" if abrechnung == "yearly" else "Monat"
    if betrag:
        z.append(("Preis", f"{betrag} netto je {je}, zuzüglich Umsatzsteuer"))
    z.append(("Abrechnung", "jährlich" if abrechnung == "yearly" else "monatlich"))
    z.append(("Kündigung", KUENDIGUNG))
    if annahme:
        z.append(("AGB", f"Fassung vom {_datum(annahme.get('agb_version'))}, {AGB_URL}"))
        z.append(("Auftragsverarbeitungsvertrag",
                  f"Fassung vom {_datum(annahme.get('avv_version'))}, {AVV_URL}"))
        am = annahme.get("angenommen_am")
        if isinstance(am, datetime):
            if am.tzinfo is None:
                am = am.replace(tzinfo=ZoneInfo("UTC"))
            z.append(("Angenommen am", am.astimezone(_BERLIN).strftime("%d.%m.%Y, %H:%M Uhr")))
    return z


def baue(name: str, plan: str, abrechnung: str, netto_cent: Any,
         annahme: Optional[Dict[str, Any]]) -> Tuple[str, str, str]:
    """Betreff, HTML und Text der Bestellbestaetigung."""
    tarif = TARIFNAMEN.get(plan, plan)
    angaben = zeilen(plan, abrechnung, netto_cent, annahme)
    betreff = f"complyo: Ihre Bestellung, Tarif {tarif}"
    einleitung = (
        f"Hallo {name}, vielen Dank für Ihre Bestellung. Ihr Tarif ist "
        "freigeschaltet, Sie können direkt loslegen."
    )
    schluss = (
        "Die Rechnung erhalten Sie gesondert über unseren Zahlungsdienstleister Stripe. "
        "Bitte bewahren Sie diese Nachricht auf, sie nennt die Vertragstexte, "
        "die für Ihre Bestellung gelten. Bei Fragen antworten Sie gern einfach auf diese Mail."
    )
    esc = mail_layout.escape
    html = mail_layout.seite(
        betreff,
        "Ihr Tarif ist freigeschaltet.",
        mail_layout.kopf("Ihre Bestellung", f"Tarif {esc(tarif)} ist freigeschaltet"),
        mail_layout.text(esc(einleitung)),
        mail_layout.angaben([(esc(b), esc(w)) for b, w in angaben], "Ihre Bestellung"),
        mail_layout.aktion("", "Zum Dashboard", DASHBOARD_URL),
        mail_layout.text(esc(schluss)),
        mail_layout.gruss(),
        mail_layout.fuss(
            f"{mail_layout.ANBIETER['geschaeftsbezeichnung']} · "
            f"{mail_layout.ANBIETER['strasse']} · {mail_layout.ANBIETER['plz_ort']}"
        ),
    )
    text = (
        f"{einleitung}\n\n"
        + "\n".join(f"{b}: {w}" for b, w in angaben)
        + f"\n\nZum Dashboard: {DASHBOARD_URL}\n\n{schluss}\n\nViele Grüße\nIhr complyo-Team\n"
    )
    return betreff, html, text


async def sende(conn, user_id: Any, plan: str, session: Any) -> bool:
    """Schickt die Bestellbestaetigung. Nie eine Ausnahme nach aussen."""
    try:
        nutzer = await conn.fetchrow(
            "SELECT email, full_name FROM users WHERE id = $1", int(user_id))
        if not nutzer or not nutzer["email"]:
            logger.error("Bestellbestaetigung: Konto %s ohne Adresse", user_id)
            return False
        try:
            annahme = await aktuelle_annahme(conn, int(user_id))
        except Exception as exc:
            logger.error("Bestellbestaetigung: Annahme fuer %s nicht lesbar: %s", user_id, exc)
            annahme = None

        meta = (session.get("metadata") if hasattr(session, "get") else None) or {}
        netto = session.get("amount_subtotal") if hasattr(session, "get") else None
        betreff, html, text = baue(
            nutzer["full_name"] or nutzer["email"], plan,
            meta.get("billing_period") or "monthly", netto, annahme,
        )
        from email_service import email_service
        ok = await asyncio.to_thread(
            email_service._send_email, nutzer["email"], betreff, html, text)
        if not ok:
            logger.error("Bestellbestaetigung an Konto %s nicht versendet", user_id)
        return bool(ok)
    except Exception as exc:
        logger.error("Bestellbestaetigung fuer Konto %s gescheitert: %s", user_id, exc)
        return False
