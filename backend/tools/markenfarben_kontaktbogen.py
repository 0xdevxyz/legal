"""Kontaktbogen der Markenfarben: Screenshot plus erkannte Farben je Website, alt gegen neu.

Wozu: Jede Aenderung an der Farberkennung (compliance_engine/markenfarben_gerendert.py,
compliance_engine/markenfarben.py) wirkt auf alle Kundenseiten. Ein Wächtertest prueft nur,
was seine Attrappe nachbildet. Der Kontaktbogen legt fuer echte Seiten den Screenshot neben
die erkannten Farben, einmal mit dem alten und einmal mit dem neuen Code, damit man mit
eigenen Augen sieht, ob die Marke getroffen ist (Abnahmemass Plan Banner Stufe 1: mindestens
9 von 10 Hauptfarben stimmen mit dem Screenshot).

Zwei Schritte:

    # 1. messen, je Code-Stand einmal (--backend zeigt auf den backend-Ordner des Stands)
    python tools/markenfarben_kontaktbogen.py messen --name alt --backend /pfad/alt/backend \
        --aus ./bogen --sites-datei seiten.txt
    python tools/markenfarben_kontaktbogen.py messen --name neu --aus ./bogen --sites-datei seiten.txt

    # 2. Bogen bauen (HTML, dazu PNG, wenn ein Browser da ist)
    python tools/markenfarben_kontaktbogen.py bogen --aus ./bogen alt neu

Kundenadressen gehoeren nicht ins Repo: die Seitenliste kommt aus einer Datei oder von der
Kommandozeile. Lokal ohne "playwright install": COMPLYO_CHROMIUM auf ein Chromium setzen.
Die Seiten werden nacheinander gelesen, ein Browser, keine Last.
"""
import argparse
import asyncio
import html
import importlib
import json
import os
import sys
from typing import Any, Dict, List

FELDER = ("primary_color", "accent_color", "text_color", "bg_color")
KURZ = {"primary_color": "Haupt", "accent_color": "Akzent", "text_color": "Text", "bg_color": "Grund"}


def _dateiname(url: str) -> str:
    return url.split("//", 1)[-1].strip("/").replace("/", "_").replace(".", "-")


def _lade_code(backend: str):
    """Module aus dem angegebenen backend-Ordner laden (alter oder neuer Stand)."""
    backend = os.path.abspath(backend)
    sys.path.insert(0, backend)
    for name in list(sys.modules):
        if name.startswith("compliance_engine") or name == "website_crawler":
            del sys.modules[name]
    mg = importlib.import_module("compliance_engine.markenfarben_gerendert")
    mf = importlib.import_module("compliance_engine.markenfarben")
    try:
        plattform = importlib.import_module("website_crawler").PLATTFORM_STANDARDFARBEN
    except Exception as e:  # pragma: no cover - fehlende Pakete lokal
        print(f"Hinweis: website_crawler nicht ladbar ({e}), ohne Plattformfarben", file=sys.stderr)
        plattform = frozenset()
    return mg, mf, plattform


async def messen(urls: List[str], backend: str, aus: str, name: str) -> Dict[str, Any]:
    from playwright.async_api import async_playwright

    mg, mf, plattform = _lade_code(backend)
    os.makedirs(aus, exist_ok=True)
    ergebnis: Dict[str, Any] = {}
    start = {}
    if os.getenv("COMPLYO_CHROMIUM"):
        start["executable_path"] = os.getenv("COMPLYO_CHROMIUM")
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True, args=["--no-sandbox", "--disable-gpu"], **start)
        try:
            for url in urls:
                ctx = await browser.new_context(viewport={"width": 1280, "height": 900}, locale="de-DE")
                page = await ctx.new_page()
                eintrag: Dict[str, Any] = {}
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=20000)
                    try:
                        await page.wait_for_load_state("networkidle", timeout=4000)
                    except Exception:
                        pass
                    await asyncio.sleep(0.8)
                    bild = f"{_dateiname(url)}.png"
                    if not os.path.exists(os.path.join(aus, bild)):
                        await page.screenshot(path=os.path.join(aus, bild), full_page=False)
                    eintrag["bild"] = bild
                    roh = await mg.markenfarben_aus_seite(page, plattform)
                    if roh:
                        eintrag["roh"] = {f: roh.get(f) for f in FELDER}
                        eintrag["kandidaten"] = roh.get("raw_candidates", [])[:6]
                        eintrag["rollen"] = roh.get("rollen", {})
                        v = mf.farbvorschlag(roh)
                        eintrag["vorschlag"] = v["farben"]
                        eintrag["angepasst"] = v["angepasst"]
                    else:
                        eintrag["roh"] = None
                except Exception as e:
                    eintrag["fehler"] = str(e)[:200]
                finally:
                    await ctx.close()
                ergebnis[url] = eintrag
                roh = eintrag.get("roh")
                print(f"{name} {url}: " + (
                    f"roh {roh['primary_color']}/{roh['accent_color']} -> "
                    f"{eintrag['vorschlag']['primary_color']}/{eintrag['vorschlag']['accent_color']}"
                    if roh else eintrag.get("fehler", "nichts Buntes")))
        finally:
            await browser.close()
    with open(os.path.join(aus, f"{name}.json"), "w") as f:
        json.dump(ergebnis, f, indent=1, ensure_ascii=False)
    return ergebnis


def _felder_html(eintrag: Dict[str, Any], schluessel: str) -> str:
    farben = eintrag.get(schluessel)
    if not farben:
        return f"<div class='leer'>{html.escape(eintrag.get('fehler', 'nichts Buntes'))}</div>"
    teile = []
    for f in FELDER:
        wert = html.escape(str(farben.get(f)))
        teile.append(f"<span class='feld'><i style='background:{wert}'></i>{KURZ[f]}<br><code>{wert}</code></span>")
    return "".join(teile)


def bogen(aus: str, namen: List[str]) -> str:
    staende = {}
    for n in namen:
        with open(os.path.join(aus, f"{n}.json")) as f:
            staende[n] = json.load(f)
    urls = list(dict.fromkeys(u for s in staende.values() for u in s))
    zeilen = []
    for url in urls:
        bild = next((s[url].get("bild") for s in staende.values() if url in s and s[url].get("bild")), None)
        zellen = []
        for n in namen:
            e = staende[n].get(url, {})
            angepasst = e.get("angepasst") or []
            hinweis = "".join(
                f"<div class='angepasst'>{html.escape(a['feld'])}: {html.escape(a['von'])} &rarr; "
                f"{html.escape(a['zu'])}</div>" for a in angepasst)
            zellen.append(
                f"<td><b>{html.escape(n)}</b><div class='zeile'>{_felder_html(e, 'vorschlag')}</div>{hinweis}"
                f"<div class='kand'>Kandidaten: {html.escape(', '.join(e.get('kandidaten') or []))}</div></td>")
        zeilen.append(
            f"<tr><td class='bild'><div class='url'>{html.escape(url)}</div>"
            + (f"<img src='{html.escape(bild)}'>" if bild else "") + "</td>" + "".join(zellen) + "</tr>")
    seite = f"""<!doctype html><meta charset="utf-8"><title>Markenfarben Kontaktbogen</title>
<style>
body{{font:13px system-ui,sans-serif;margin:16px;background:#fff;color:#111}}
table{{border-collapse:collapse}} td{{border-top:1px solid #ddd;padding:8px;vertical-align:top}}
td.bild img{{width:420px;border:1px solid #ccc}} .url{{font-weight:600;margin-bottom:4px}}
.zeile{{display:flex;gap:6px;margin:6px 0}} .feld{{text-align:center;font-size:11px}}
.feld i{{display:block;width:64px;height:40px;border:1px solid #999;border-radius:4px}}
.angepasst{{color:#a00;font-size:11px}} .kand{{color:#555;font-size:11px;max-width:300px}}
.leer{{color:#a00}}
</style>
<h1>Markenfarben: {' gegen '.join(html.escape(n) for n in namen)}</h1>
<p>Gezeigt wird der Vorschlag (farbvorschlag), also was der Banner bekaeme. Rot: Anpassungen mit Grund.</p>
<table>{''.join(zeilen)}</table>"""
    ziel = os.path.join(aus, "bogen.html")
    with open(ziel, "w") as f:
        f.write(seite)
    return ziel


async def _als_png(html_datei: str) -> str:
    from playwright.async_api import async_playwright
    start = {}
    if os.getenv("COMPLYO_CHROMIUM"):
        start["executable_path"] = os.getenv("COMPLYO_CHROMIUM")
    png = html_datei[:-5] + ".png"
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True, args=["--no-sandbox"], **start)
        page = await browser.new_page(viewport={"width": 1500, "height": 900})
        await page.goto("file://" + os.path.abspath(html_datei))
        await page.screenshot(path=png, full_page=True)
        await browser.close()
    return png


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="befehl", required=True)
    m = sub.add_parser("messen")
    m.add_argument("--name", required=True)
    m.add_argument("--aus", required=True)
    m.add_argument("--backend", default=os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
    m.add_argument("--sites-datei")
    m.add_argument("urls", nargs="*")
    b = sub.add_parser("bogen")
    b.add_argument("--aus", required=True)
    b.add_argument("--ohne-png", action="store_true")
    b.add_argument("namen", nargs="+")
    a = p.parse_args(argv)
    if a.befehl == "messen":
        urls = list(a.urls)
        if a.sites_datei:
            with open(a.sites_datei) as f:
                urls += [z.strip() for z in f if z.strip() and not z.startswith("#")]
        urls = [u if u.startswith("http") else f"https://{u}" for u in urls]
        if not urls:
            p.error("keine Seiten angegeben")
        asyncio.run(messen(urls, a.backend, a.aus, a.name))
        return 0
    ziel = bogen(a.aus, a.namen)
    print(ziel)
    if not a.ohne_png:
        print(asyncio.run(_als_png(ziel)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
