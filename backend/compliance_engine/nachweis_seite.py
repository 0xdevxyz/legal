"""
Die lesbare Fassung des Prüfnachweises.

Eine JSON-Antwort ist ein Beleg für Entwickler. Der Nachweis wird aber an eine
Prüfstelle geschickt, an einen Anwalt, an einen Besucher, der eine Barriere
gemeldet hat. Für die muss er lesbar sein — sonst ist er nur ein Datensatz.

Bewusst eine einzelne, eigenständige Seite ohne Aufbauten: kein
JavaScript-Rahmen, keine Schriften von fremden Servern, kein Analyse-Skript.
Ein Nachweis, der selbst Daten an Dritte abgibt, wäre ein schlechter Witz —
und ein Nachweis über Barrierefreiheit, der selbst nicht barrierefrei ist,
wäre schlimmer. Die Seite hat deshalb `lang`, eine Überschriftenordnung, einen
Sprunglink, echte Tabellenköpfe und Kontraste über 7:1.
"""
import html
import re
from typing import Any, Dict, List


# Die Sprache der Texte auf diesen Seiten. Bewusst eine Konstante und kein
# Ableiten aus dem Rechtsraum: das lang-Attribut beschreibt, in welcher Sprache
# der Text geschrieben ist, nicht welches Recht gilt. Ein oesterreichischer
# Kunde bekommt deutsche Texte, ein niederlaendischer bekaeme sie bis Block 3
# ebenfalls. Erst wenn der Textkatalog steht, darf hier etwas anderes stehen.
SPRACHE_DES_INHALTS = "de"


def _e(text: Any) -> str:
    return html.escape(str(text if text is not None else ""))


def _tabelle(kopf: List[str], zeilen: List[List[str]], beschriftung: str) -> str:
    kopfzeilen = "".join(f'<th scope="col">{_e(k)}</th>' for k in kopf)
    koerper = "".join(
        "<tr>" + "".join(f"<td>{z}</td>" for z in zeile) + "</tr>" for zeile in zeilen
    )
    return (
        f"<table><caption>{_e(beschriftung)}</caption>"
        f"<thead><tr>{kopfzeilen}</tr></thead><tbody>{koerper}</tbody></table>"
    )


STIL = """
:root { color-scheme: light dark; }
*, *::before, *::after { box-sizing: border-box; }
body { margin: 0; padding: 2rem 1rem 4rem; font: 16px/1.6 system-ui, -apple-system,
       "Segoe UI", Roboto, sans-serif; color: #1a1a1a; background: #fff; }
main { max-width: 52rem; margin: 0 auto; }
h1 { font-size: 1.6rem; line-height: 1.25; margin: 0 0 .25rem; }
h2 { font-size: 1.15rem; margin: 2.5rem 0 .75rem; padding-top: .75rem;
     border-top: 1px solid #d8d8d8; }
p, li { max-width: 42rem; }
.kopf { color: #444; margin: 0 0 2rem; }
.kennzahl { display: flex; flex-wrap: wrap; gap: 1.5rem; margin: 1.5rem 0;
            padding: 1.25rem; background: #f4f4f5; border-radius: .5rem; }
.kennzahl div { min-width: 8rem; }
.kennzahl b { display: block; font-size: 1.8rem; line-height: 1.1; }
.kennzahl span { color: #444; font-size: .875rem; }
table { border-collapse: collapse; width: 100%; margin: 1rem 0; font-size: .95rem; }
caption { text-align: left; color: #444; font-size: .875rem; padding-bottom: .5rem; }
th, td { text-align: left; padding: .5rem .75rem; border-bottom: 1px solid #e2e2e2;
         vertical-align: top; }
th { background: #f4f4f5; font-weight: 600; }
td.zahl, th.zahl { text-align: right; font-variant-numeric: tabular-nums; }
code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: .9em;
       background: #f0f0f1; padding: .1em .35em; border-radius: .25rem; }
.hinweis { background: #f4f4f5; border-left: 4px solid #6b6b6b; padding: 1rem 1.25rem;
           margin: 1.5rem 0; }
.offen { background: #fdf6e7; border-left: 4px solid #8a6100; }
.fuss { margin-top: 3rem; padding-top: 1rem; border-top: 1px solid #d8d8d8;
        color: #444; font-size: .875rem; }
a { color: #0b4f9e; }
a:focus-visible, .sprung:focus { outline: 3px solid #0b4f9e; outline-offset: 2px; }
.sprung { position: absolute; left: -9999px; top: 0; background: #0b4f9e; color: #fff;
          padding: .5rem 1rem; z-index: 10; }
.sprung:focus { left: .5rem; top: .5rem; }
@media (prefers-color-scheme: dark) {
  body { background: #121214; color: #ececee; }
  h2 { border-color: #3a3a3e; }
  .kopf, caption, .fuss, .kennzahl span { color: #b9b9bd; }
  .kennzahl, th, code { background: #1e1e21; }
  th, td { border-color: #34343a; }
  .hinweis { background: #1e1e21; border-color: #7a7a82; }
  .offen { background: #2a2214; border-color: #d3a343; }
  a { color: #8ab8ee; }
}
"""


def nachweis_als_html(n: Dict[str, Any], sprache: str = SPRACHE_DES_INHALTS) -> str:
    """Rendert das Protokoll als eigenständige, barrierefreie Seite.

    `sprache` setzt das lang-Attribut. Es beschreibt die Sprache des TEXTES auf
    dieser Seite, nicht den Rechtsraum des Kunden. Wer hier "en" setzt, ohne die
    Texte zu übersetzen, erzeugt auf der eigenen Nachweisseite einen Verstoß
    gegen WCAG 3.1.1, und zwar ausgerechnet dort, wo complyo seine Messung
    vorzeigt.
    """
    s = n["summe"]
    betrieb = n.get("im_betrieb") or {}

    regel_zeilen = [
        [f"<code>{_e(z['regel'])}</code>",
         f'<span class="zahl">{z["vorher"]}</span>',
         f'<span class="zahl">{z["nachher"]}</span>',
         f'<span class="zahl">{z["behoben"]}</span>']
        for z in n["je_regel"]
    ]

    offen_html = ""
    if n["offen"]:
        punkte = "".join(
            f"<li><strong><code>{_e(o['regel'])}</code></strong> "
            f"({_e(o['fundstellen'])} Fundstellen): {_e(o['grund'])}</li>"
            for o in n["offen"]
        )
        offen_html = (
            '<h2 id="offen">Was nicht behoben wurde</h2>'
            '<div class="hinweis offen"><p>Diese Abweichungen bestehen fort. '
            "Für jede steht hier, warum sie nicht automatisch behoben wurde.</p>"
            f"<ul>{punkte}</ul></div>"
        )
    else:
        offen_html = ('<h2 id="offen">Was nicht behoben wurde</h2>'
                      "<p>In der automatisierten Prüfung sind keine Abweichungen "
                      "offen geblieben.</p>")

    # Geprueft und nachgemessen, aber noch nicht freigegeben. Gehoert in das
    # technische Protokoll — nicht in die Barrierefreiheitserklaerung: die ist
    # die Aussage des Betreibers ueber den Zustand seiner Website, nicht ueber
    # unseren Arbeitsstand.
    vorbereitet_html = ""
    if n.get("vorbereitet"):
        punkte = "".join(
            f"<li><strong><code>{_e(v['regel'])}</code></strong>: "
            f"{_e(v['fundstellen'])} Fundstellen, nach der Reparatur gemessen "
            f"{_e(v['nach_reparatur_gemessen'])} — {_e(v['stand'])}</li>"
            for v in n["vorbereitet"]
        )
        vorbereitet_html = (
            '<h2 id="vorbereitet">Geprüft, aber nicht ausgeliefert</h2>'
            "<p>Für die folgenden Abweichungen liegt eine Reparatur vor, die im "
            "Browser nachgemessen wurde. Sie ist <strong>nicht aktiv</strong>, "
            "weil die Freigabe des Betreibers aussteht — und zählt oben deshalb "
            "als offen.</p>"
            f"<ul>{punkte}</ul>"
        )

    reparaturen = n.get("reparaturen") or []
    rep_html = ""
    if reparaturen:
        rep_html = _tabelle(
            ["Regel", "Änderung", "Ort", "Begründung"],
            [[f"<code>{_e(r['regel'])}</code>", _e(r["was"]),
              f"<code>{_e(r['wo'])}</code>", _e(r["warum"])]
             for r in reparaturen[:60]],
            f"{len(reparaturen)} ausgelieferte Reparaturen"
            + (" (60 gezeigt)" if len(reparaturen) > 60 else ""),
        )

    betrieb_html = ""
    if betrieb.get("seiten_beobachtet"):
        # "Ziele nicht gefunden" stand hier bis zum 25.09.2026 als dritte
        # Kennzahl, mit dem Hinweis, das deute auf eine Aenderung an der
        # Website hin. Das war ein Fehlalarm, und zwar auf der Seite, mit der
        # complyo seine Messgenauigkeit vorzeigt.
        #
        # Der Grund: eine freigegebene Reparatur gilt fuer die Stelle, an der
        # sie gemessen wurde. Dass der Alternativtext des Startseitenbildes auf
        # /impressum/ nicht greift, ist der Normalfall und kein Mangel. Gemessen
        # am 25.09. auf complyo.de: 25 angewendet, 33 "nicht gefunden", und
        # kein einziger davon war ein Mangel.
        #
        # Was etwas aussagt, ist die Reichweite: auf wie vielen beobachteten
        # Seiten ueberhaupt etwas ankommt.
        mit_wirkung = betrieb.get("seiten_mit_wirkung")
        verworfen = betrieb.get("meldungen_verworfen") or 0
        betrieb_html = (
            '<h2 id="betrieb">Wirksamkeit im Betrieb</h2>'
            "<p>Der Prüflauf oben misst einen Zeitpunkt. Zusätzlich meldet das "
            "eingebundene Element bei <strong>jedem echten Seitenaufruf</strong>, "
            "welche Reparaturen tatsächlich angekommen sind — auf allen "
            "Unterseiten, nicht nur auf der geprüften.</p>"
            '<div class="kennzahl">'
            f"<div><b>{betrieb['seiten_beobachtet']}</b><span>Seiten beobachtet</span></div>"
            + (f"<div><b>{mit_wirkung}</b><span>davon mit angewendeter Reparatur</span></div>"
               if mit_wirkung is not None else "")
            + f"<div><b>{betrieb['reparaturen_angewendet']}</b><span>Reparaturen angewendet</span></div>"
            "</div>"
            f"<p>Zuletzt bestätigt am {_e(betrieb['zuletzt_bestaetigt'])}.</p>"
            "<p>Eine Reparatur gilt für die Stelle, an der sie gemessen wurde. "
            "Dass sie auf anderen Unterseiten nicht greift, ist der Normalfall "
            "und kein Mangel; diese Fälle sind hier deshalb nicht als Fehler "
            "gezählt.</p>"
            + (f'<div class="hinweis offen"><p>{verworfen} Meldungen waren in sich '
               "unstimmig (es wurden mehr Ziele als verfehlt gemeldet, als es zu "
               "treffen gab) und sind in diesen Zahlen nicht enthalten.</p></div>"
               if verworfen else "")
        )
    elif betrieb.get("hinweis"):
        betrieb_html = ('<h2 id="betrieb">Wirksamkeit im Betrieb</h2>'
                        f"<p>{_e(betrieb['hinweis'])}</p>")

    bilder = ""
    if n.get("bildbeschreibungen_live"):
        bilder = (
            f"<p><strong>{n['bildbeschreibungen_live']} Bildbeschreibungen</strong> "
            f"sind hinterlegt und freigegeben. Automatische Prüfwerkzeuge erfassen "
            f"diese nicht, weil ein leeres <code>alt</code>-Attribut als gültig gilt.</p>"
        )
    # Die offenen gehoeren daneben, nicht weggelassen: dieser Nachweis
    # unterscheidet sich von einem Siegel dadurch, dass er die eigenen Luecken
    # zeigt. Eine davon wegzulassen, weil sie unfertig aussieht, gaebe genau
    # das auf.
    if n.get("bildbeschreibungen_offen"):
        bilder += (
            f"<p>Für <strong>{n['bildbeschreibungen_offen']} weitere Bilder</strong> "
            f"liegt ein Vorschlag vor, der noch nicht freigegeben ist. Bis dahin "
            f"sind diese Bilder für Screenreader nicht beschrieben.</p>"
        )

    # Wann die Seite zuletzt gescannt und angesehen wurde, steht neben dem Datum
    # der Reparaturmessung. Ohne diese Zeile liest sich "Stand 15.09." wie ein
    # veralteter Nachweis, obwohl die Seite seitdem gescannt wurde. Fehlt ein
    # Datum, fehlt auch seine Angabe: nichts erfinden.
    lp = n.get("letzte_pruefung") or {}
    angaben = []
    if lp.get("gescannt_am"):
        angaben.append(f"Zuletzt gescannt: {_e(lp['gescannt_am'])} UTC")
    if lp.get("ueberwacht_am"):
        angaben.append(f"Zuletzt von der Überwachung angesehen: {_e(lp['ueberwacht_am'])} UTC")
    pruefung_html = ""
    if angaben:
        pruefung_html = (
            f'<p class="kopf" id="letzte-pruefung">{" · ".join(angaben)}</p>'
            f'<p>{_e(lp.get("hinweis") or "")}</p>'
        )

    return f"""<!doctype html>
<html lang="{_e(sprache)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Prüfnachweis Barrierefreiheit: {_e(n['site_url'])}</title>
<meta name="robots" content="noindex">
<style>{STIL}</style>
</head>
<body>
<a class="sprung" href="#inhalt">Zum Inhalt springen</a>
<main id="inhalt">
  <h1>Prüfnachweis Barrierefreiheit</h1>
  <p class="kopf">{_e(n['site_url'])} · Stand {_e(n['gemessen_am'])}</p>
  {pruefung_html}

  <div class="kennzahl">
    <div><b>{s['vorher']}</b><span>Abweichungen vorher</span></div>
    <div><b>{s['behoben']}</b><span>davon behoben</span></div>
    <div><b>{s['quote']}&nbsp;%</b><span>Behebungsquote</span></div>
    <div><b>{s['nachher']}</b><span>offen</span></div>
  </div>

  <h2 id="methode">Wie gemessen wurde</h2>
  <p>{_e(n['methode'])}</p>
  <p>Prüfwerkzeug: <code>{_e(n['pruefwerkzeug'])}</code>, Regelsatz
     {_e(n['regelsatz'])}.</p>
  {bilder}

  <h2 id="regeln">Ergebnis je Regel</h2>
  {_tabelle(["Regel", "vorher", "nachher", "behoben"], regel_zeilen,
            "Fundstellen vor und nach der Reparatur")}

  {offen_html}
  {vorbereitet_html}

  <h2 id="reparaturen">Was geändert wurde</h2>
  {rep_html or "<p>Keine Reparaturen ausgeliefert.</p>"}

  {betrieb_html}

  <div class="hinweis">
    <p>{_e(n['hinweis'])}</p>
  </div>

  <p class="fuss">Dieses Protokoll wird aus Messwerten erzeugt und kann jederzeit
  neu erstellt werden. Es ist kein Siegel und bescheinigt keine vollständige
  Konformität — es zeigt, was geprüft wurde, was sich geändert hat und was
  offen ist.</p>
</main>
</body>
</html>"""


# ---------------------------------------------------------------------------
# Die Barrierefreiheitserklaerung als Seite
# ---------------------------------------------------------------------------
#
# Die Erklaerung entsteht als Markdown (siehe nachweis_generator), damit der
# Betreiber sie in seine eigene Website uebernehmen kann. Bis zum 11.09.2026
# gab es sie aber NUR so: als JSON mit einem Markdown-Feld. Wer den Link aus
# dem Dashboard weitergab, schickte einen Datensatz. Hier wird derselbe Text
# zu einer eigenstaendigen Seite, nach denselben Regeln wie das Protokoll.
#
# Der Umsetzer ist absichtlich klein: Ueberschriften, Listen, Absaetze,
# **fett**, Trennlinie, Adressen. Alles andere bleibt Text. Eine
# Markdown-Bibliothek liesse rohes HTML durch, und zwei der Eingaben
# (`anbieter`, `kontakt`) kommen ungeprueft aus der Adresszeile.

_FETT = re.compile(r"\*\*(.+?)\*\*")
# Kein & im Muster: nach dem Escapen stuende dort `&amp;`, und eine Adresse
# mit Abfrageteil zoege das Entity in den Link. Die Nachweis-Adresse hat
# keinen Abfrageteil; alles andere bleibt einfach Text.
_ADRESSE = re.compile(r"https?://[^\s<>\"'&]+")


def _zeile_zu_html(text: str) -> str:
    """Erst escapen, dann auszeichnen. In dieser Reihenfolge, sonst kommt
    rohes HTML aus der Abfragezeichenkette durch."""
    sicher = _e(text)

    def _link(m: "re.Match[str]") -> str:
        adresse = m.group(0).rstrip(".,;:)")
        rest = m.group(0)[len(adresse):]
        return f'<a href="{adresse}">{adresse}</a>{rest}'

    sicher = _ADRESSE.sub(_link, sicher)
    return _FETT.sub(r"<strong>\1</strong>", sicher)


def markdown_zu_html(md: str) -> str:
    """
    Der kleine, sichere Umsetzer fuer die Erklaerung.

    Versteht `#`, `##`, `- `, `---`, Leerzeilen als Absatzgrenze und
    `**fett**`. Zeilen innerhalb eines Absatzes werden mit Zeilenumbruch
    verbunden: die Kopfzeilen der Erklaerung (Geltungsbereich, Anbieter,
    Stand) stehen im Markdown untereinander und sollen es auch auf der Seite.
    """
    bloecke: List[str] = []
    absatz: List[str] = []
    liste: List[str] = []

    def absatz_schliessen() -> None:
        if absatz:
            bloecke.append("<p>" + "<br>\n".join(_zeile_zu_html(z) for z in absatz) + "</p>")
            absatz.clear()

    def liste_schliessen() -> None:
        if liste:
            bloecke.append("<ul>" + "".join(f"<li>{_zeile_zu_html(p)}</li>" for p in liste) + "</ul>")
            liste.clear()

    for roh in md.splitlines():
        zeile = roh.strip()
        if not zeile:
            absatz_schliessen()
            liste_schliessen()
        elif zeile.startswith("## "):
            absatz_schliessen()
            liste_schliessen()
            bloecke.append(f"<h2>{_zeile_zu_html(zeile[3:])}</h2>")
        elif zeile.startswith("# "):
            absatz_schliessen()
            liste_schliessen()
            bloecke.append(f"<h1>{_zeile_zu_html(zeile[2:])}</h1>")
        elif zeile == "---":
            absatz_schliessen()
            liste_schliessen()
            bloecke.append("<hr>")
        elif zeile.startswith("- "):
            absatz_schliessen()
            liste.append(zeile[2:])
        else:
            liste_schliessen()
            absatz.append(zeile)
    absatz_schliessen()
    liste_schliessen()
    return "\n".join(bloecke)


def erklaerung_als_html(markdown: str, site_url: str,
                        sprache: str = SPRACHE_DES_INHALTS) -> str:
    """Die Erklaerung als eigenstaendige, barrierefreie Seite.

    Zu `sprache` gilt dasselbe wie bei `nachweis_als_html`: sie beschreibt den
    Text, nicht den Rechtsraum.
    """
    return f"""<!doctype html>
<html lang="{_e(sprache)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Erklärung zur Barrierefreiheit · {_e(site_url)}</title>
<meta name="robots" content="noindex">
<style>{STIL}</style>
</head>
<body>
<a class="sprung" href="#inhalt">Zum Inhalt springen</a>
<main id="inhalt">
{markdown_zu_html(markdown)}
</main>
</body>
</html>"""
