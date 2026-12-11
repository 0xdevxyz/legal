#!/usr/bin/env python3
"""
Website-Ueberwachung: ein Scan pro Woche und Website
====================================================
Zugesagt ist ueberall "woechentlich" (Daniel, 11.12.2026: "wir machen es
einheitlich woechentlich. Warum sollten wir es taeglich machen?"). Seit dem
12.12.2026 tut der Lauf auch nichts anderes mehr: jede beobachtete Website wird
einmal pro Woche vollstaendig gescannt.

Was es bis dahin gab und warum es weg ist (Messung 11.12.2026 ueber 14 Tage,
11 bis 17 Websites, 85 Vollscans):

  * Leichter Check jede Nacht (Startseite holen, Fingerabdruck vergleichen)
    mit Vollscan bei Aenderung: 28 Scans. Zwei Websites wurden tagelang jede
    Nacht voll gescannt, weil sich ihre Startseite jeden Tag aendert.
  * Vollscan aller Websites nach jeder eingestuften Rechtsaenderung
    (`rescan_required`): 44 Scans. Der Rechts-Monitor stuft alle paar Tage
    etwas ein und markiert dann jede aktive Website.
  * Turnus nach `scan_frequency`: 8 Scans. Die Spalte stand bei allen auf
    weekly, kein Endpunkt aendert sie.

Das war an zwei Stellen mehr als zugesagt und an einer weniger: die
Faelligkeit verglich Zeitstempel, und weil ein Scan erst Minuten nach dem
Start des Laufs endet, war eine Website nach sieben Tagen nie "sieben Tage
alt". Der Turnus lag in Wahrheit bei acht Tagen.

Jetzt gilt eine Regel:

    Faellig ist eine Website, wenn ihr letzter Scan durch die Ueberwachung
    sieben Kalendertage (UTC) zurueckliegt.

Der Cron startet weiter jede Nacht, er ist aber nur der Zeitgeber. Findet er
nichts Faelliges, liest er eine Tabelle und endet, ohne eine Kundenseite
abzurufen und ohne etwas zu schreiben. Dass er jede Nacht nachsieht, hat zwei
Gruende: faellt eine Nacht aus oder scheitert ein Scan, holt die naechste ihn
nach (ein Lauf nur an einem festen Wochentag liesse die Website dann 14 Tage
liegen), und neue Websites verteilen sich ueber die Woche, statt sich an
einem Tag zu stauen.

Eine neue Rechtslage loest keinen Scan ausser der Reihe mehr aus. Die Marke
`rescan_required` bleibt stehen, der naechste Wochen-Scan ist der Neu-Check
und loescht sie. Wer frueher Gewissheit will, scannt im Dashboard von Hand;
die Meldung "Neu scannen empfohlen" sagt genau das.

Verschlechtert sich der Score oder kommt ein kritischer Befund dazu, wird eine
Benachrichtigung geschrieben.

Aufruf:
    python3 cronjobs/website_monitor.py          scannt, was heute faellig ist
    python3 cronjobs/website_monitor.py --plan   zeigt nur, wer wann faellig ist
"""

import asyncio
import logging
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).parent.parent))

import asyncpg

# Erst nach dem sys.path-Eintrag oben importierbar: der Cron laeuft als Skript
# aus cronjobs/, nicht als Teil des Pakets.
from compliance_engine import ai_budget

_log_handlers = [logging.StreamHandler()]
try:
    _log_handlers.append(logging.FileHandler("/var/log/complyo-website-monitor.log", mode="a"))
except OSError:
    pass

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=_log_handlers,
)
logger = logging.getLogger("website_monitor")

DATABASE_URL = os.getenv("DATABASE_URL", "")

# Der Prueftakt, fuer alle Websites gleich. `scan_frequency` in tracked_websites
# wird nicht mehr gelesen: zugesagt ist ein Takt, also gibt es einen.
# tests/test_pruef_takt.py haelt die Zahl gegen die Zusage fest.
PRUEF_TAKT_TAGE = 7

# Gleichzeitige Scans. Bewusst niedrig: die Scans laufen gegen fremde
# Server und teilen sich einen Browser.
PARALLELE_SCANS = 3

# Ab wieviel Punkten Verschlechterung benachrichtigt wird. Kleine Schwankungen
# (z.B. ein zusaetzliches Deko-Bild ohne Alt-Text) sollen niemanden wecken.
SCHWELLE_VERSCHLECHTERUNG = 5


# Reservierte Namen aus RFC 2606 und RFC 6761. Sie gehoeren niemandem, loesen
# teils gar nicht auf, und eine Compliance-Pruefung an ihnen misst nichts.
#
# Gefunden am 15.09.2026: `https://example.com` stand seit dem 24.05. aktiv in
# tracked_websites (Konto smoketest@complyo.dev) und wurde 27-mal voll
# gescannt, inklusive Unterseiten. Ein Smoketest, der Betriebskosten erzeugt,
# ist kein Smoketest mehr. Die Zeile selbst ist stillgelegt; diese Sperre sorgt
# dafuer, dass der naechste Testeintrag nicht wieder mitlaeuft.
RESERVIERTE_ENDUNGEN = (".test", ".example", ".invalid", ".localhost")
RESERVIERTE_NAMEN = ("example.com", "example.net", "example.org", "localhost")


def ist_beispieldomain(url: str) -> bool:
    """Reservierter Name, an dem eine Pruefung nichts messen kann?"""
    wirt = (url or "").split("://")[-1].split("/")[0].split(":")[0].strip().lower()
    if not wirt:
        return False
    if wirt.startswith("www."):
        wirt = wirt[4:]
    if wirt in RESERVIERTE_NAMEN:
        return True
    return wirt.endswith(RESERVIERTE_ENDUNGEN)


def _naiv_utc(zeit: Optional[datetime]) -> Optional[datetime]:
    """Zeitstempel ohne Zone, in UTC. Die Spalten sind `timestamp` ohne Zone
    und die Datenbank laeuft in UTC; kommt doch einmal einer mit Zone, wird er
    umgerechnet statt falsch verglichen."""
    if zeit is not None and zeit.tzinfo is not None:
        return zeit.astimezone(timezone.utc).replace(tzinfo=None)
    return zeit


def _bezug(site: dict) -> Optional[datetime]:
    """
    Der Zeitpunkt, ab dem die Woche zaehlt.

    Im Normalfall der letzte Scan durch die Ueberwachung (`last_check_date`).
    Ein Scan von Hand im Dashboard verschiebt ihn nicht: die Ueberwachung haelt
    ihren eigenen Rhythmus, und am oeffentlichen Nachweis ist "zuletzt von der
    Ueberwachung angesehen" damit nie aelter als eine Woche.

    Zwei Faelle brauchen das aeltere der beiden Daten:

      * Neue Website. Die Ueberwachung hat sie noch nie gescannt, es gibt nur
        den ersten Scan aus dem Dashboard (`last_scan_date`, seit 389fc96 legt
        dieser Scan die Zeile an). Die Woche zaehlt ab dort.
      * Bestand vom 11.12.2026. Bis dahin stempelte der leichte Check
        `last_check_date` jede Nacht, ohne zu scannen. Solche Zeilen tragen ein
        Sichtdatum, das juenger ist als ihr letzter Scan. Zaehlte das
        Sichtdatum, laege zwischen zwei Scans einmalig mehr als eine Woche.

    Nach dem ersten Wochen-Scan sind beide Daten gleich, und das aeltere ist
    von da an immer `last_check_date`.
    """
    scan = _naiv_utc(site.get("last_scan_date"))
    sicht = _naiv_utc(site.get("last_check_date"))
    if scan and sicht:
        return min(scan, sicht)
    return scan


def _faellig(site: dict, heute: Optional[date] = None) -> "tuple[bool, str]":
    """Ist der Wochen-Scan dieser Website heute dran? Nennt den Grund.

    Verglichen werden Kalendertage, nicht Zeitstempel: ein Scan vom Montag
    04:33 ist am naechsten Montag um 04:30 faellig, obwohl bis zur vollen
    Woche drei Minuten fehlen. Mit Zeitstempeln rutschte der Turnus auf acht
    Tage.
    """
    heute = heute or datetime.utcnow().date()
    bezug = _bezug(site)
    if bezug is None:
        # Ohne jeden Scan gibt es nichts, ab dem eine Woche zaehlen koennte.
        return True, "noch nie gescannt"

    faellig_am = bezug.date() + timedelta(days=PRUEF_TAKT_TAGE)
    if heute < faellig_am:
        return False, f"nächster Wochen-Scan am {faellig_am:%d.%m.%Y}"

    grund = "Wochen-Scan"
    verzug = (heute - faellig_am).days
    if verzug > 0:
        grund += f", {verzug} Tag(e) nachgeholt"
    if site.get("rescan_required"):
        grund += f", zugleich Neu-Check nach Rechtsänderung ({site.get('rescan_reason') or 'ohne Angabe'})"
    return True, grund


def _einstufen(row, heute: date) -> "Optional[tuple[dict, str, bool, str]]":
    """(Zeile, Adresse, faellig, Grund). None bei reservierten Beispielnamen."""
    site = dict(row)
    url = site["url"]
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    if ist_beispieldomain(url):
        # Nicht still ueberspringen: wer den Eintrag angelegt hat, soll im Log
        # sehen, warum nichts passiert.
        logger.info(f"   {url}: reservierter Beispielname, wird nicht gescannt")
        return None

    faellig, grund = _faellig(site, heute)
    return site, url, faellig, grund


async def _scanne(url: str, budget: int) -> Optional[dict]:
    from compliance_engine.scanner import ComplianceScanner

    try:
        async with ComplianceScanner() as scanner:
            return await scanner.scan_website_multipage(url, max_seiten=budget)
    except Exception as e:
        logger.warning(f"   Scan fehlgeschlagen für {url}: {type(e).__name__}: {e}")
        return None


async def _benachrichtige(conn, site: dict, alt: Optional[float], neu: float, kritisch: int):
    """
    Schreibt eine Benachrichtigung — aber nur, wenn es etwas zu sagen gibt.

    Erster Testlauf als Warnung: zua-zwickau.de bekam eine Meldung bei
    28 -> 68 — einer VERBESSERUNG — weil "kritische Befunde vorhanden" als
    Ausloeser galt. Gemeldet wird jetzt nur, was schlechter wurde: Score-Sturz
    oder MEHR kritische Befunde als beim letzten Scan. Eine Meldung "alles wie
    gestern" ist keine Information, sondern Rauschen, das Nutzer abschalten
    laesst.
    """
    if not site.get("notification_enabled", True):
        return
    if alt is None:
        return

    verschlechtert = (alt - neu) >= SCHWELLE_VERSCHLECHTERUNG

    kritisch_gestiegen = False
    if kritisch > 0:
        try:
            # Audit 11.08.: vorher `WHERE website_id = $1 ORDER BY scan_date`
            # — scan_history.website_id war in allen Zeilen NULL (uuid-vs-int-
            # Drift) und die Spalte heißt scan_timestamp; die Query warf immer
            # und der Alarm blieb still. Jetzt zusätzlich über user_id+url
            # joinen. Kein OFFSET: dieser Cron schreibt selbst kein
            # scan_history, die neueste Zeile IST der letzte erfasste Scan.
            vorher = await conn.fetchval(
                """
                SELECT critical_issues FROM scan_history
                WHERE website_id = $1 OR (user_id = $2 AND url = $3)
                ORDER BY scan_timestamp DESC LIMIT 1
                """,
                site["id"], site["user_id"], site["url"],
            )
            kritisch_gestiegen = vorher is not None and kritisch > vorher
        except Exception:
            # Kein Verlauf auffindbar -> lieber still bleiben als falsch alarmieren
            kritisch_gestiegen = False

    if not verschlechtert and not kritisch_gestiegen:
        return

    try:
        typ = "score_drop" if verschlechtert else "critical_increase"
        # Eine offene Meldung je Website und Art genuegt. Bis 11.12.2026 kam
        # bei jedem Lauf eine neue Zeile dazu (281 mal "mehr kritische
        # Befunde" in einem Konto). Besteht schon eine ungelesene, wird nur
        # ihr Datum erneuert.
        erneuert = await conn.execute(
            """
            UPDATE user_legal_notifications
            SET created_at = now()
            WHERE user_id = $1 AND website_id = $2 AND notification_type = $3
              AND legal_update_id IS NULL AND is_read = FALSE
            """,
            site["user_id"], site["id"], typ,
        )
        if str(erneuert).endswith(" 0"):
            await conn.execute(
                """
                INSERT INTO user_legal_notifications
                    (user_id, website_id, notification_type, created_at)
                VALUES ($1, $2, $3, now())
                """,
                site["user_id"], site["id"], typ,
            )
        logger.info(
            f"   Benachrichtigung: {site['url']} {alt:.0f} → {neu:.0f} "
            f"({kritisch} kritisch)"
        )
    except Exception as e:
        # Nie den ganzen Lauf an einer Benachrichtigung scheitern lassen.
        logger.warning(f"   Benachrichtigung fehlgeschlagen: {e}")


async def main(nur_plan: bool = False) -> int:
    """Scannt, was heute faellig ist. Mit `nur_plan` wird nur gelistet."""
    if not DATABASE_URL:
        logger.error("DATABASE_URL fehlt — Abbruch")
        return 1

    pool = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=5)
    gescannt = fehlgeschlagen = 0

    try:
        async with pool.acquire() as conn:
            if not nur_plan:
                # Der Job soll ohne separaten Migrationsschritt lauffaehig sein.
                await conn.execute(
                    "ALTER TABLE tracked_websites "
                    "ADD COLUMN IF NOT EXISTS last_check_date TIMESTAMP"
                )
            sites = await conn.fetch(
                """
                SELECT tw.id, tw.url, tw.user_id,
                       tw.notification_enabled, tw.last_scan_date, tw.last_check_date,
                       tw.last_score, tw.rescan_required, tw.rescan_reason,
                       COALESCE(u.plan_type, 'free') AS plan_type
                FROM tracked_websites tw
                LEFT JOIN users u ON u.id = tw.user_id
                WHERE tw.status = 'active'
                ORDER BY COALESCE(tw.last_check_date, tw.last_scan_date,
                                  '1970-01-01'::timestamp) ASC
                """
            )

        heute = datetime.utcnow().date()
        eingestuft = [e for e in (_einstufen(r, heute) for r in sites) if e]
        faellige = [e for e in eingestuft if e[2]]
        beispielnamen = len(sites) - len(eingestuft)

        logger.info(
            f"Website-Überwachung: {len(eingestuft)} aktive Website(s), "
            f"{len(faellige)} heute fällig"
            + (" (nur Plan, es wird nichts gescannt)" if nur_plan else "")
        )
        for _site, url, faellig, grund in eingestuft:
            if nur_plan or not faellig:
                logger.info(f"   {url}: {'FÄLLIG, ' if faellig else ''}{grund}")
        if nur_plan:
            return 0

        semaphor = asyncio.Semaphore(PARALLELE_SCANS)

        async def eine(site: dict, url: str, grund: str):
            nonlocal gescannt, fehlgeschlagen
            logger.info(f"   {url}: {grund} → Scan")
            # Die KI-Kosten dieses Scans gehoeren dem Konto, dessen Website hier
            # ueberwacht wird — nicht dem Topf fuer anonyme Vorschau-Scans, in
            # dem sie bis zum 08.09.2026 gelandet sind.
            with ai_budget.konto_setzen(site.get("user_id"), site.get("plan_type")):
                async with semaphor:
                    ergebnis = await _scanne(url, budget=10)
            if not ergebnis:
                # Nichts stempeln: die Website bleibt faellig und ist in der
                # naechsten Nacht wieder dran.
                fehlgeschlagen += 1
                return

            gescannt += 1
            score = ergebnis.get("overall_score") or ergebnis.get("compliance_score") or 0
            kritisch = ergebnis.get("critical_issues", 0)
            alt = site.get("last_score")

            async with pool.acquire() as conn:
                await conn.execute(
                    """
                    UPDATE tracked_websites
                    SET last_score = $2, last_scan_date = now(), last_check_date = now(),
                        scan_count = COALESCE(scan_count, 0) + 1,
                        rescan_required = FALSE, updated_at = now()
                    WHERE id = $1
                    """,
                    site["id"], float(score),
                )
                try:
                    # Auf das Ziel-Dict-Format normalisieren (Spiegel von
                    # main_production): der Scanner liefert die Listenform
                    # [{pillar, score, status}], score_history soll aber
                    # einheitlich das Dict inkl. critical_issues tragen.
                    _liste = ergebnis.get("pillar_scores") or []
                    _by = {p.get("pillar"): p.get("score", 0)
                           for p in _liste if isinstance(p, dict)}
                    _pillar_dict = {
                        "accessibility": _by.get("accessibility", 0),
                        "gdpr": _by.get("gdpr", 0),
                        "legal": _by.get("legal", 0),
                        "cookies": _by.get("cookies", 0),
                        "critical_issues": int(kritisch or 0),
                    }
                    await conn.execute(
                        """
                        INSERT INTO score_history (website_id, user_id, overall_score, pillar_scores)
                        VALUES ($1, $2, $3, $4)
                        """,
                        site["id"], site["user_id"], float(score),
                        __import__("json").dumps(_pillar_dict),
                    )
                except Exception as e:
                    logger.warning(f"   Score-Verlauf nicht geschrieben: {e}")

                await _benachrichtige(conn, site, alt, float(score), kritisch)

        ergebnisse = await asyncio.gather(
            *[eine(site, url, grund) for site, url, _f, grund in faellige],
            return_exceptions=True,
        )
        # Bis 12.12.2026 verschluckte gather() jede Ausnahme: ein Fehler nach
        # dem Scan (etwa beim Schreiben) stand in keinem Log.
        for (_site, url, _f, _g), ergebnis in zip(faellige, ergebnisse):
            if isinstance(ergebnis, BaseException):
                fehlgeschlagen += 1
                logger.warning(f"   {url}: abgebrochen mit {type(ergebnis).__name__}: {ergebnis}")

        logger.info(
            f"Fertig: {len(eingestuft)} aktiv, {len(faellige)} fällig, "
            f"{gescannt} gescannt, {fehlgeschlagen} fehlgeschlagen, "
            f"{len(eingestuft) - len(faellige)} nicht fällig"
            + (f", {beispielnamen} Beispielname(n) ausgelassen" if beispielnamen else "")
        )
        if fehlgeschlagen:
            logger.warning(
                f"{fehlgeschlagen} Scan(s) ohne Ergebnis: bleiben fällig und "
                f"sind im nächsten Lauf wieder dran"
            )
        return 0
    finally:
        await pool.close()


if __name__ == "__main__":
    import argparse

    _p = argparse.ArgumentParser(description="Website-Überwachung: ein Scan pro Woche und Website")
    _p.add_argument("--plan", action="store_true",
                    help="nur zeigen, welche Website wann fällig ist; scannt und schreibt nichts")
    sys.exit(asyncio.run(main(nur_plan=_p.parse_args().plan)) or 0)
