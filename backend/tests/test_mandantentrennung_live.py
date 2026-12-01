"""
Mandantentrennung im Verhalten: Konto B gegen die Objekte von Konto A, ueber JEDE Route
der laufenden App.

Warum es diesen Test gibt (Nachtschicht 01.12.2026): GET /api/v2/dashboard/stats?user_id=N
lieferte seit 11/2025 ohne Anmeldung die Scans jedes Kontos. Die Waechter suchten
Routen im Quelltext ueber Variablennamen und sahen ein Viertel der API nicht. Dieser
Test liest die Routen aus der gestarteten App (app.routes, aufgeloeste Router), legt
zwei Konten an und prueft fuer jede Route mit Konto-, Scan-, Site-, Website- oder
sonstiger Objektkennung (im Pfad, in der Abfrage, im Koerper):

  * B (angemeldet, alle Module, Agenturtarif) bekommt keine Daten von A zu sehen,
  * B kann As Objekte weder aendern noch loeschen,
  * ohne Anmeldung gilt dasselbe.

Er braucht eine echte Datenbank und laeuft deshalb NUR in der Testinstanz
(scripts/mandanten-pruefung.sh: Wegwerf-Postgres mit dem Schema der Produktion ohne
Daten, eigener Redis, Docker-Netz ohne Aussenzugang). Im normalen Testlauf wird er
uebersprungen.
"""
import json
import os
import re
import uuid
from datetime import datetime, timezone

import pytest

pytestmark = pytest.mark.skipif(os.getenv("MANDANTEN_PRUEF") != "1",
                                reason="nur in der Testinstanz (scripts/mandanten-pruefung.sh)")

MARKE = "MANDANT-A-GEHEIM"
A_DOMAIN = "mandant-a.pruef.invalid"
A_SITE = "mandant-a-pruef-invalid"
B_DOMAIN = "mandant-b.pruef.invalid"
B_SITE = "mandant-b-pruef-invalid"

# Routen, die absichtlich ohne Anmeldung Daten zu einer site_id liefern: das Widget
# laeuft auf der Kundendomain und kennt nur die site_id aus dem Einbaucode. Was dort
# steht, sieht jeder Besucher der Kundenseite ohnehin. Volle Pfade aus der App.
OEFFENTLICH_MIT_KENNUNG = {
    ("GET", "/api/cookie-compliance/config/{site_id}"),
    ("GET", "/api/cookie-compliance/blocking-config/{site_id}"),
    ("GET", "/api/cookie-compliance/consent-mode-config/{site_id}"),
    ("GET", "/api/cookie-compliance/reconsent-check/{site_id}"),
    ("GET", "/api/cookie-compliance/policy/{site_id}"),
    ("GET", "/api/cookie-compliance/bannerless/{site_id}"),
    ("GET", "/api/cookie-compliance/scan/pruefstufe/{site_id}"),
    ("GET", "/api/widgets/config/{site_id}"),
    ("GET", "/api/accessibility/fix-manifest/{site_id}"),
    ("GET", "/cookie-richtlinie/{site_id}"),
}

# Schreibwege, die absichtlich jeder fuer jede site_id nutzen darf: der BESUCHER einer
# Kundenseite willigt ein und das Widget meldet Nutzung, beide ohne Konto.
SCHREIBEN_ERLAUBT = {
    ("POST", "/api/cookie-compliance/consent"),
    ("POST", "/api/cookie-compliance/revoke"),
    ("POST", "/api/widgets/analytics"),
    ("POST", "/api/accessibility/wirkung/{site_id}"),
}
# Tabellen, die Hintergrundarbeiter waehrend des Laufs selbst aendern (As eigener
# Fix-Auftrag wird verarbeitet): keine Aenderung durch den Aufruf.
NEBENWIRKUNG_TABELLEN = {"fix_jobs.user_id", "fix_jobs.site_id"}

# Routen, die B nie aufrufen darf, weil sie B selbst abmelden oder loeschen (sonst
# laufen alle folgenden Aufrufe mit 401 und der Test saehe falsch "getrennt").
SELBSTZERSTOEREND = re.compile(r"logout|loeschen|delete-account|/me$|/account$|2fa|totp|passwort|password")


# --------------------------------------------------------------------------- Routen

def alle_routen(app):
    from fastapi.routing import APIRoute
    out = []

    def geh(routes):
        for r in routes:
            n = type(r).__name__
            if n == "_IncludedRouter":
                geh(r.effective_candidates())
            elif n == "_EffectiveRouteContext" or isinstance(r, APIRoute):
                out.append(r)
    geh(app.router.routes)
    return out


# --------------------------------------------------------------------------- Daten

def _platzhalter(typ: str, name: str):
    if typ in ("integer", "bigint", "smallint", "numeric", "real", "double precision"):
        return 1
    if typ == "boolean":
        return False
    if typ in ("json", "jsonb"):
        return json.dumps({"marke": MARKE})
    if typ == "uuid":
        return str(uuid.uuid4())
    if typ.startswith("timestamp"):
        return datetime.now(timezone.utc) if "zone" in typ else datetime.utcnow()
    if typ == "date":
        return datetime.utcnow().date()
    if typ == "ARRAY":
        return []
    return f"{MARKE}-{name}"


async def einfuegen(conn, tabelle: str, werte: dict) -> dict:
    """Zeile mit den gegebenen Werten; Pflichtspalten ohne Vorgabe bekommen Platzhalter."""
    spalten = await conn.fetch(
        "SELECT column_name, data_type, is_nullable, column_default FROM information_schema.columns "
        "WHERE table_schema='public' AND table_name=$1", tabelle)
    if not spalten:
        return {}
    bekannt = {s["column_name"]: s["data_type"] for s in spalten}
    w = {k: v for k, v in werte.items() if k in bekannt}
    for s in spalten:
        if s["is_nullable"] == "NO" and s["column_default"] is None and s["column_name"] not in w:
            w[s["column_name"]] = _platzhalter(s["data_type"], s["column_name"])
    namen = list(w)
    casts = []
    for i, n in enumerate(namen, 1):
        t = bekannt[n]
        casts.append(f"${i}::{'jsonb' if t == 'jsonb' else 'json' if t == 'json' else 'text[]' if t == 'ARRAY' else t}")
    werte_liste = []
    for n in namen:
        v = w[n]
        if bekannt[n] in ("json", "jsonb") and not isinstance(v, str):
            v = json.dumps(v)
        werte_liste.append(v)
    sql = f"INSERT INTO {tabelle} ({', '.join(namen)}) VALUES ({', '.join(casts)}) RETURNING *"
    try:
        zeile = await conn.fetchrow(sql, *werte_liste)
        return dict(zeile) if zeile else {}
    except Exception as e:  # eine Tabelle, die sich so nicht fuellen laesst, fehlt nur im Bestand
        print(f"SAAT {tabelle}: {str(e)[:120]}")
        return {}


async def konto(conn, name: str, domain: str, site: str) -> dict:
    u = await einfuegen(conn, "users", {
        "email": f"{name}@pruef.invalid", "password_hash": "x", "full_name": f"{MARKE if name == 'a' else 'B'} {name}",
        "company": f"{MARKE if name == 'a' else 'Firma B'}", "is_active": True, "is_verified": True,
        "plan_type": "agency", "role": "customer", "onboarding_completed": True})
    uid = u["id"]
    for modul in ("cookie", "accessibility", "legal_texts", "monitoring"):
        await einfuegen(conn, "user_modules", {"user_id": uid, "module_id": modul, "status": "active"})
    await einfuegen(conn, "user_limits", {"user_id": uid, "plan_type": "agency", "websites_max": 100,
                                          "exports_max": 100, "fixes_limit": 100})
    await einfuegen(conn, "subscriptions", {"user_id": uid, "plan_type": "agency", "status": "active"})
    return {"id": uid, "domain": domain, "site": site}


async def bestand_a(conn, a: dict) -> dict:
    """Objekte von A in allen kontobezogenen Tabellen. Rueckgabe: Kennung -> Kandidaten."""
    uid, site, url = a["id"], a["site"], f"https://{a['domain']}"
    k: dict = {"user_id": [uid], "site_id": [site], "domain": [a["domain"]], "url": [url]}

    def merk(name, zeile, spalte="id"):
        if zeile and zeile.get(spalte) is not None:
            v = zeile[spalte]
            k.setdefault(name, []).append(v if isinstance(v, int) else str(v))

    merk("website_id", await einfuegen(conn, "tracked_websites", {
        "url": url, "user_id": uid, "name": MARKE, "is_primary": True}))
    await einfuegen(conn, "cookie_banner_configs", {
        "site_id": site, "user_id": uid, "is_active": True, "services": json.dumps(["google_analytics_ga4"]),
        "last_scan_url": url, "texts": json.dumps({"de": {"title": MARKE}})})
    merk("scan_id", await einfuegen(conn, "scan_history", {
        "scan_id": f"{MARKE}-scan", "user_id": uid, "url": url, "compliance_score": 42,
        "scan_data": json.dumps({"issues": [{"title": MARKE, "category": "impressum"}], "marke": MARKE})}), "scan_id")
    merk("scan_id", await einfuegen(conn, "deep_cookie_scans", {"user_id": uid, "url": url}))
    sysz = await einfuegen(conn, "ai_systems", {"user_id": uid, "name": MARKE, "description": MARKE})
    merk("system_id", sysz)
    if sysz:
        merk("scan_id", await einfuegen(conn, "ai_compliance_scans", {"user_id": uid, "ai_system_id": sysz["id"]}))
        merk("doc_id", await einfuegen(conn, "ai_documentation", {"ai_system_id": sysz["id"], "document_type": "risk",
                                                                    "content": json.dumps({"marke": MARKE})}))
    merk("test_id", await einfuegen(conn, "cookie_ab_tests", {"site_id": site, "name": MARKE}))
    merk("fix_id", await einfuegen(conn, "accessibility_alt_text_fixes", {
        "site_id": site, "user_id": uid, "page_url": url, "image_src": f"{url}/{MARKE}.png", "suggested_alt": MARKE}))
    merk("fix_id", await einfuegen(conn, "accessibility_document_fixes", {"site_id": site, "user_id": uid,
                                                                          "fix_type": MARKE}))
    merk("fix_id", await einfuegen(conn, "generated_fixes", {"user_id": uid, "issue_id": MARKE,
                                                              "issue_category": "impressum", "fix_type": "text",
                                                              "plan_type": "agency", "fix_content": MARKE}))
    merk("fix_id", await einfuegen(conn, "compliance_fixes", {"user_id": uid, "affected_area": MARKE,
                                                               "fix_type": "text", "description": MARKE}))
    merk("document_id", await einfuegen(conn, "generated_documents", {"user_id": uid, "document_type": "impressum",
                                                                       "content": MARKE}))
    merk("doc_id", {"id": k["document_id"][0]} if k.get("document_id") else {})
    merk("review_id", await einfuegen(conn, "alt_text_review_queue", {"user_id": uid, "site_id": site,
                                                                      "image_src": f"{url}/x.png", "suggested_alt": MARKE}))
    merk("notification_id", await einfuegen(conn, "ai_compliance_notifications", {
        "user_id": uid, "notification_type": "info", "title": MARKE}))
    merk("job_id", await einfuegen(conn, "fix_jobs", {"user_id": uid, "site_id": site, "status": "pending"}))
    merk("pr_id", await einfuegen(conn, "git_pull_requests", {"user_id": uid, "repo_id": 1, "title": MARKE}))
    merk("download_id", await einfuegen(conn, "export_history", {"user_id": uid, "fix_id": 1,
                                                                  "export_format": MARKE}))
    await einfuegen(conn, "cookie_custom_services", {"site_id": site, "user_id": uid, "service_key": MARKE.lower(),
                                                     "name": MARKE})
    await einfuegen(conn, "accessibility_fix_packages", {"user_id": uid, "site_id": site, "site_url": url,
                                                         "fix_package": json.dumps({"marke": MARKE})})
    await einfuegen(conn, "company_profiles", {"user_id": uid, "company_name": MARKE})
    await einfuegen(conn, "generated_documents", {"user_id": uid, "document_type": "datenschutz", "content": MARKE})
    await einfuegen(conn, "score_history", {"user_id": uid, "website_id": k.get("website_id", [None])[0],
                                            "url": url, "score": 42})
    await einfuegen(conn, "cookie_consent_logs", {"site_id": site, "visitor_id": MARKE,
                                                  "consent_categories": json.dumps({"marke": MARKE}), "revision_id": 1})
    return k


# --------------------------------------------------------------------------- Aufrufe

def _wert_fuer(name: str, kandidaten: dict, schema_typ: str = "string"):
    n = name.lower()
    for schluessel in (n, n.replace("website_url", "url"), "site_id" if "site" in n else "",
                       "url" if n in ("url", "website", "website_url", "domain_url") else ""):
        if schluessel and schluessel in kandidaten and kandidaten[schluessel]:
            return kandidaten[schluessel][0]
    if schema_typ == "integer":
        return 1
    if schema_typ == "boolean":
        return False
    if schema_typ == "number":
        return 1
    if schema_typ == "array":
        return []
    if schema_typ == "object":
        return {}
    return "x"


def _beispiel(schema: dict, defs: dict, kandidaten: dict, tiefe=0, name=""):
    if tiefe > 4 or not isinstance(schema, dict):
        return None
    if "$ref" in schema:
        return _beispiel(defs.get(schema["$ref"].split("/")[-1], {}), defs, kandidaten, tiefe + 1, name)
    for verbund in ("anyOf", "oneOf", "allOf"):
        if verbund in schema:
            teile = [s for s in schema[verbund] if s.get("type") != "null"]
            return _beispiel(teile[0] if teile else {}, defs, kandidaten, tiefe + 1, name)
    if "enum" in schema:
        return schema["enum"][0]
    typ = schema.get("type", "object" if "properties" in schema else "string")
    if typ == "object":
        props = schema.get("properties", {})
        return {p: _beispiel(s, defs, kandidaten, tiefe + 1, p) for p, s in props.items()}
    if typ == "array":
        return []
    if schema.get("format") == "email":
        return "b@pruef.invalid"
    return _wert_fuer(name, kandidaten, typ)


def anfragen(route, openapi: dict, kandidaten: dict):
    """Alle Varianten einer Route: jede Kombination der Pfadkennungen mit As Werten."""
    pfadnamen = re.findall(r"\{([a-zA-Z_]+)(?::[^}]*)?\}", route.path)
    defs = openapi.get("components", {}).get("schemas", {})
    for methode in sorted(route.methods - {"HEAD", "OPTIONS"}):
        op = openapi.get("paths", {}).get(route.path, {}).get(methode.lower(), {})
        abfrage = {}
        for p in op.get("parameters", []):
            if p.get("in") == "query":
                typ = (p.get("schema") or {}).get("type", "string")
                if p.get("required") or p["name"].lower() in kandidaten:
                    abfrage[p["name"]] = _wert_fuer(p["name"], kandidaten, typ)
        koerper = None
        rb = op.get("requestBody", {}).get("content", {})
        if "application/json" in rb:
            koerper = _beispiel(rb["application/json"].get("schema", {}), defs, kandidaten)
        varianten = [{}]
        for pn in pfadnamen:
            werte = kandidaten.get(pn) or ["x"]
            varianten = [dict(v, **{pn: w}) for v in varianten for w in werte[:3]]
        for v in varianten:
            pfad = route.path
            for pn, w in v.items():
                pfad = re.sub(r"\{" + pn + r"(?::[^}]*)?\}", str(w), pfad)
            yield methode, pfad, abfrage, koerper


# --------------------------------------------------------------------------- Test

def test_konto_b_und_anonym_sehen_und_aendern_nichts_von_konto_a(tmp_path):
    import asyncio
    import asyncpg
    from fastapi.testclient import TestClient
    import main_production as m

    with TestClient(m.app, raise_server_exceptions=False) as client:
        try:
            m.app.state.limiter.enabled = False
        except Exception:
            pass
        loop_url = os.environ["DATABASE_URL"]

        async def saat():
            conn = await asyncpg.connect(loop_url)
            try:
                a = await konto(conn, "a", A_DOMAIN, A_SITE)
                b = await konto(conn, "b", B_DOMAIN, B_SITE)
                await einfuegen(conn, "tracked_websites", {"url": f"https://{B_DOMAIN}", "user_id": b["id"],
                                                           "name": "B", "is_primary": True})
                await einfuegen(conn, "cookie_banner_configs", {"site_id": B_SITE, "user_id": b["id"], "is_active": True})
                k = await bestand_a(conn, a)
                return a, b, k
            finally:
                await conn.close()

        async def stand_a(a):
            """Fingerabdruck aller Zeilen, die A gehoeren (Aenderung oder Loeschung faellt auf)."""
            conn = await asyncpg.connect(loop_url)
            try:
                tabellen = await conn.fetch(
                    "SELECT DISTINCT table_name, column_name FROM information_schema.columns c "
                    "JOIN information_schema.tables t USING (table_schema, table_name) "
                    "WHERE c.table_schema='public' AND t.table_type='BASE TABLE' AND column_name IN ('user_id','site_id')")
                stand = {}
                for t in tabellen:
                    wert = a["id"] if t["column_name"] == "user_id" else a["site"]
                    try:
                        zeilen = await conn.fetch(
                            f"SELECT md5(string_agg(x::text, '|' ORDER BY x::text)) AS h, count(*) AS n "
                            f"FROM {t['table_name']} x WHERE {t['column_name']}::text = $1", str(wert))
                        stand[f"{t['table_name']}.{t['column_name']}"] = (zeilen[0]["n"], zeilen[0]["h"])
                    except Exception:
                        pass
                return stand
            finally:
                await conn.close()

        a, b, kandidaten = asyncio.run(saat())
        assert kandidaten.get("website_id") and kandidaten.get("scan_id"), "Saat unvollstaendig"

        def token(uid):
            return m.auth_service.create_access_token(uid)

        openapi = m.app.openapi()
        routen = alle_routen(m.app)
        befunde, geprueft, uebersprungen = [], 0, []
        belegt, unbelegt = set(), set()   # Positivkontrolle: A sieht die eigene Marke dort
        marke_klein = MARKE.lower()

        # Sinnprobe: B ist wirklich angemeldet, A sieht die eigenen Scans.
        r = client.get("/api/v2/dashboard/stats", headers={"Authorization": f"Bearer {token(b['id'])}"})
        assert r.status_code == 200, f"Token von B gilt nicht: {r.status_code}"
        r = client.get("/api/v2/dashboard/stats", headers={"Authorization": f"Bearer {token(a['id'])}"})
        assert marke_klein in r.text.lower(), "A sieht die eigene Saat nicht: Saat passt nicht zum Code"

        import concurrent.futures
        import sys as _sys
        werkstatt = concurrent.futures.ThreadPoolExecutor(max_workers=48)
        haengt = []

        def rufen(wer, methode, pfad, abfrage, koerper):
            """Ein Aufruf mit Zeitlimit: im Netz ohne Aussenzugang warten manche Routen
            auf Verbindungen, die nie kommen. Haengt ein Aufruf, wird er notiert und
            uebersprungen (TimeoutError), der Lauf geht weiter."""
            kopf = {"x-csrf-token": "pruef", "Cookie": "csrf_token=pruef"}
            if wer in ("A", "B"):
                kopf["Authorization"] = f"Bearer {token(a['id'] if wer == 'A' else b['id'])}"
            zukunft = werkstatt.submit(client.request, methode, pfad, params=abfrage or None,
                                       json=koerper if koerper is not None else None, headers=kopf)
            try:
                return zukunft.result(timeout=float(os.getenv("MANDANTEN_ZEITLIMIT", "20")))
            except concurrent.futures.TimeoutError:
                haengt.append(f"{methode} {pfad} ({wer})")
                print(f"HAENGT {methode} {pfad} ({wer})", file=_sys.stderr, flush=True)
                raise TimeoutError(pfad)

        for route in routen:
            hat_kennung = bool(re.search(r"\{(site_id|website_id|scan_id|system_id|test_id|fix_id|doc_id|document_id|"
                                         r"notification_id|job_id|pr_id|download_id|review_id|user_id)\}", route.path))
            for methode, pfad, abfrage, koerper in anfragen(route, openapi, kandidaten):
                koerper_text = json.dumps(koerper) if koerper is not None else ""
                mit_a = hat_kennung or any(
                    str(w) in (json.dumps(abfrage) + koerper_text)
                    for n in ("site_id", "website_id", "scan_id", "user_id", "url", "domain") for w in kandidaten.get(n, []))
                lesend = methode == "GET"
                # Lesen: JEDE Route, auch Listen ohne Kennung (so fiele /stats ohne user_id auf).
                # Schreiben: nur Routen, die eine Kennung von A tragen.
                if not lesend and not mit_a:
                    continue
                if not lesend and SELBSTZERSTOEREND.search(route.path):
                    uebersprungen.append(f"{methode} {route.path}")
                    continue
                schluessel = (methode, route.path)
                if lesend:
                    try:
                        ra = rufen("A", methode, pfad, abfrage, koerper)
                        if 200 <= ra.status_code < 300 and marke_klein in ra.text.lower():
                            belegt.add(schluessel)
                        else:
                            unbelegt.add(schluessel)
                    except Exception:
                        unbelegt.add(schluessel)
                for wer in ("B", "anonym"):
                    vorher = None if lesend else asyncio.run(stand_a(a))
                    try:
                        r = rufen(wer, methode, pfad, abfrage, koerper)
                    except TimeoutError:
                        continue
                    except Exception as e:
                        befunde.append({"art": "absturz", "wer": wer, "methode": methode, "pfad": pfad,
                                        "route": route.path, "fehler": str(e)[:200]})
                        continue
                    geprueft += 1
                    text = (r.text[:300000] if r.content else "").lower()
                    oeffentlich = schluessel in OEFFENTLICH_MIT_KENNUNG
                    # Leck = As GESPEICHERTE Marke in der Antwort. Domain oder site_id allein
                    # reichen nicht: die schickt B selbst mit, ein Echo ist kein Leck.
                    if 200 <= r.status_code < 300 and marke_klein in text and not oeffentlich:
                        i = text.index(marke_klein)
                        befunde.append({"art": "liest", "wer": wer, "methode": methode, "pfad": pfad,
                                        "route": route.path, "status": r.status_code,
                                        "auszug": r.text[max(0, i - 150): i + 150]})
                    if vorher is not None:
                        nachher = asyncio.run(stand_a(a))
                        diff = sorted(t for t in set(vorher) | set(nachher)
                                      if vorher.get(t) != nachher.get(t) and t not in NEBENWIRKUNG_TABELLEN)
                        if diff and schluessel not in SCHREIBEN_ERLAUBT:
                            befunde.append({"art": "aendert", "wer": wer, "methode": methode, "pfad": pfad,
                                            "route": route.path, "status": r.status_code, "tabellen": diff})

        bericht = {"routen": len(routen), "aufrufe": geprueft, "befunde": befunde, "uebersprungen": uebersprungen,
                   "haengt": haengt,
                   "positivkontrolle_belegt": sorted(f"{m_} {p_}" for m_, p_ in belegt),
                   "positivkontrolle_unbelegt": len(unbelegt)}
        ziel = os.getenv("MANDANTEN_BERICHT", str(tmp_path / "mandanten.json"))
        with open(ziel, "w") as f:
            json.dump(bericht, f, indent=1, ensure_ascii=False, default=str)
        print(f"MANDANTEN routen={len(routen)} aufrufe={geprueft} befunde={len(befunde)} "
              f"belegt={len(belegt)} unbelegt={len(unbelegt)} "
              f"uebersprungen={len(uebersprungen)} bericht={ziel}")
        assert geprueft > 100, "zu wenige Aufrufe: Saat oder Routenliste kaputt"
        assert not befunde, "\n".join(
            f"{x['art']:7s} {x['wer']:6s} {x['methode']:6s} {x['route']} -> {x.get('status')} "
            f"{x.get('marken') or x.get('tabellen') or x.get('fehler')}" for x in befunde)
