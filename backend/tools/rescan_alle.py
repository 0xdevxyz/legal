"""Alle aktiven Banner-Konfigurationen neu scannen: HTML-Scan plus Pruefstufe im Browser.

Wozu (Plan complyo-banner-verlaesslich, Stufe 2, Entscheidung E2 vom 30.11.2026):
Dienste entstanden bis dahin nur durch einen Handscan im Assistenten. Vier
Konfigurationen waren nie gescannt, vier vor dem Katalog-Fix vom 19.10.; nach einer
Katalogaenderung lief kein Rescan. Dieses Werkzeug laeuft nach jeder Katalogaenderung
und einmalig fuer den Bestand.

Aufruf im Backend-Container (Browser und Datenbank sind dort):

    docker exec complyo-backend python tools/rescan_alle.py                 # Trockenlauf
    docker exec complyo-backend python tools/rescan_alle.py --anwenden      # schreibt
    docker exec complyo-backend python tools/rescan_alle.py --site loqal-io --anwenden

Regeln:
- Nur HINZUFUEGEN, nie entfernen (wie die Pruefstufe). Was ein Kunde im Dashboard
  entfernt hat, kommt nur zurueck, wenn es auf der Seite wieder laeuft.
- Mit neuen Diensten zieht config_hash nach, Besucher werden neu gefragt
  (cookie_pruefstufe.anwenden).
- scan_completed_at wird nur bei erfolgreichem HTML-Scan gesetzt.
- Eine Seite nach der anderen, ein Browser: das Backend teilt sich den Speicher mit
  den Scans der Kunden.
- Mail an den Inhaber nur mit --mail.
"""
import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import asyncpg  # noqa: E402

from compliance_engine import cookie_pruefstufe as ps  # noqa: E402


async def _html_dienste(pool, url):
    from cookie_scanner_service import cookie_scanner
    erg = await cookie_scanner.scan_website(url)
    if erg.get("error"):
        return None, str(erg["error"])[:120]
    schluessel = list(erg.get("detected_services") or [])
    if not schluessel:
        return [], None
    rows = await pool.fetch(
        "SELECT service_key FROM cookie_services WHERE service_key = ANY($1::text[]) AND is_active = true",
        schluessel)
    return sorted(r["service_key"] for r in rows), None


async def eine_seite(pool, site_id, url, anwenden, mail):
    vorher = await ps._bestehende_dienste(pool, site_id) or []
    zeile = {"site_id": site_id, "url": url, "vorher": vorher, "html": None, "browser_neu": [],
             "ergaenzt": [], "fehler": []}
    html, fehler = await _html_dienste(pool, url)
    if fehler:
        zeile["fehler"].append(f"HTML: {fehler}")
    else:
        zeile["html"] = html
        if anwenden:
            zeile["ergaenzt"] += await ps.anwenden(pool, site_id, html)
            await pool.execute(
                "UPDATE cookie_banner_configs SET scan_completed_at = NOW(), "
                "last_scan_url = COALESCE(NULLIF(last_scan_url, ''), $2) WHERE site_id = $1",
                site_id, url)
    try:
        erg = await ps.pruefe_sofort(pool, site_id, url, html_keys=html or [], anwenden_ja=anwenden)
        zeile["browser_neu"] = erg["bewertung"]["neu"]
        zeile["ergaenzt"] += erg["hinzugefuegt"]
        zeile["unbekannte_fremdhosts"] = list(erg["bewertung"].get("unbekannte_fremdhosts") or [])[:5]
    except Exception as e:
        zeile["fehler"].append(f"Browser: {str(e)[:120]}")
    if anwenden and mail and zeile["ergaenzt"]:
        await ps.melde_neue_dienste(pool, site_id, zeile["ergaenzt"], url)
    zeile["nachher"] = await ps._bestehende_dienste(pool, site_id) or []
    return zeile


async def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--anwenden", action="store_true", help="schreiben (sonst Trockenlauf)")
    p.add_argument("--site", action="append", help="nur diese site_id (mehrfach moeglich)")
    p.add_argument("--mail", action="store_true", help="Inhaber per Mail informieren, wenn ergaenzt")
    a = p.parse_args()
    pool = await asyncpg.create_pool(os.environ["DATABASE_URL"], min_size=1, max_size=2)
    try:
        rows = await pool.fetch(
            "SELECT site_id, last_scan_url FROM cookie_banner_configs WHERE is_active = true ORDER BY site_id")
        fehler = 0
        for row in rows:
            if a.site and row["site_id"] not in a.site:
                continue
            url = ps.url_fuer(row["site_id"], row["last_scan_url"])
            if not url:
                print(f"{row['site_id']:<30} uebersprungen (keine Adresse)")
                continue
            z = await eine_seite(pool, row["site_id"], url, a.anwenden, a.mail)
            fehler += bool(z["fehler"])
            print(f"{z['site_id']:<30} vorher={z['vorher']} html={z['html']} browser_neu={z['browser_neu']} "
                  f"{'ergaenzt' if a.anwenden else 'wuerde ergaenzen'}="
                  f"{z['ergaenzt'] if a.anwenden else sorted(set((z['html'] or []) + z['browser_neu']) - set(z['vorher']))} "
                  f"nachher={z['nachher']}" + (f" FEHLER {z['fehler']}" if z["fehler"] else ""))
        return 1 if fehler else 0
    finally:
        await pool.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
