"""
Markenfarben der Kundenwebsite als Startwerte fuer das Cookie-Banner.

Die Extraktion (WebsiteCrawler.extract_brand_colors) gab es schon, aber nur
hinter einem Knopf im Banner-Designer. Beim ersten Cookie-Scan laeuft sie
jetzt mit, und eine neue Konfiguration startet mit den Farben der Website
statt mit dem Standard-Violett.

Was dieses Modul dazutut: die Lesbarkeitspruefung. Der Banner setzt weisse
Schrift auf die Primaerfarbe (Knoepfe), vgl. AccessibilityScore.tsx. Eine
helle Markenfarbe (Cyan, Gelb, Hellgruen) wuerde ungeprueft einen Banner
erzeugen, der die eigene Kontrastregel reisst. Deshalb wird eine zu helle
Primaer- oder Akzentfarbe im selben Farbton abgedunkelt, bis 4,5:1 gegen
Weiss erreicht sind, und die Anpassung wird ausgewiesen.
"""

import colorsys
from typing import Any, Dict, List, Optional

MINDESTKONTRAST = 4.5
# WCAG 1.4.11: Flaeche eines Bedienelements gegen seine Umgebung.
FLAECHENKONTRAST = 3.0
STANDARD = {
    "primary_color": "#7c3aed",
    "accent_color": "#8b5cf6",
    "text_color": "#333333",
    "bg_color": "#ffffff",
}


def _hex_zu_rgb(farbe: str):
    h = (farbe or "").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        raise ValueError(f"keine Hex-Farbe: {farbe!r}")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _rgb_zu_hex(r: int, g: int, b: int) -> str:
    return "#{:02x}{:02x}{:02x}".format(
        max(0, min(255, int(round(r)))),
        max(0, min(255, int(round(g)))),
        max(0, min(255, int(round(b)))),
    )


def relative_leuchtdichte(farbe: str) -> float:
    """WCAG 2.x, dieselbe Formel wie getLuminance im Dashboard."""
    def kanal(c: int) -> float:
        v = c / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = _hex_zu_rgb(farbe)
    return 0.2126 * kanal(r) + 0.7152 * kanal(g) + 0.0722 * kanal(b)


def kontrast(farbe_a: str, farbe_b: str) -> float:
    l1 = relative_leuchtdichte(farbe_a)
    l2 = relative_leuchtdichte(farbe_b)
    hell, dunkel = max(l1, l2), min(l1, l2)
    return (hell + 0.05) / (dunkel + 0.05)


def abdunkeln_bis_lesbar(farbe: str, gegen: str = "#ffffff", ziel: float = MINDESTKONTRAST) -> str:
    """
    Senkt die Helligkeit im selben Farbton, bis der Kontrast gegen `gegen`
    mindestens `ziel` erreicht. Erfuellt die Farbe das schon, kommt sie
    unveraendert zurueck. Ergebnis ist eine dunklere Stufe der Markenfarbe,
    nicht eine fremde Farbe.
    """
    if kontrast(farbe, gegen) >= ziel:
        return farbe.lower()
    r, g, b = _hex_zu_rgb(farbe)
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    for _ in range(60):
        l *= 0.93
        rr, gg, bb = colorsys.hls_to_rgb(h, l, s)
        kandidat = _rgb_zu_hex(rr * 255, gg * 255, bb * 255)
        if kontrast(kandidat, gegen) >= ziel:
            return kandidat
    return "#1f2937"


def farbvorschlag(brand_colors: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Macht aus dem Extraktionsergebnis einen pruefbaren Vorschlag.

    Rueckgabe:
      farben:    primary_color, accent_color, text_color, bg_color
      quelle:    "website" wenn die Seite eigene Farben hatte, sonst "standard"
      angepasst: Liste von {feld, von, zu, grund} fuer jede Aenderung (nur noch die Textfarbe)
      hinweise:  Liste von {feld, farbe, rand, grund}: Knopf unter 3:1 zum Bannergrund
    """
    if not brand_colors or not brand_colors.get("scraped"):
        return {"farben": dict(STANDARD), "quelle": "standard", "angepasst": [], "hinweise": []}

    farben = {}
    angepasst: List[Dict[str, str]] = []
    for feld in ("primary_color", "accent_color", "text_color", "bg_color"):
        wert = str(brand_colors.get(feld) or STANDARD[feld]).lower()
        try:
            _hex_zu_rgb(wert)
        except ValueError:
            wert = STANDARD[feld]
        farben[feld] = wert

    # Haupt- und Akzentfarbe bleiben, wie die Website sie zeigt (Entscheidung E1,
    # Daniel 30.11.2026). Bis dahin wurden sie fuer weisse Schrift auf 4,5:1
    # abgedunkelt; das Widget waehlt die Knopfschrift aber selbst (lesbareSchrift,
    # schwarz oder weiss je nach Flaeche), die Regel war doppelt und machte aus Gelb
    # #fdeb1e Olive #7e7401 (7 von 10 Seiten, gemessen 22.10.2026).
    # Einzige verbleibende Pruefung: Flaechenkontrast des Knopfes gegen den
    # Bannergrund (WCAG 1.4.11, 3:1). Darunter bleibt die Farbe ebenfalls; das
    # Widget zieht dann einen Rand in der minimal nachgedunkelten Markenfarbe
    # (cookie_banner_v2.js, knopfRand). Ausgewiesen wird es unter `hinweise`,
    # nicht unter `angepasst`, denn die Farbe aendert sich nicht.
    hinweise: List[Dict[str, str]] = []
    for feld in ("primary_color", "accent_color"):
        k = kontrast(farben[feld], farben["bg_color"])
        if k < FLAECHENKONTRAST:
            hinweise.append({
                "feld": feld,
                "farbe": farben[feld],
                "rand": abdunkeln_bis_lesbar(farben[feld], farben["bg_color"], FLAECHENKONTRAST),
                "grund": f"Flaechenkontrast zum Bannergrund {k:.2f}:1 unter {FLAECHENKONTRAST}:1, "
                         f"Knopf bekommt einen Rand",
            })

    # Fliesstext auf Bannerhintergrund.
    if kontrast(farben["text_color"], farben["bg_color"]) < MINDESTKONTRAST:
        vorher = farben["text_color"]
        farben["text_color"] = abdunkeln_bis_lesbar(vorher, farben["bg_color"])
        if farben["text_color"] != vorher:
            angepasst.append({
                "feld": "text_color", "von": vorher, "zu": farben["text_color"],
                "grund": f"Kontrast zum Bannerhintergrund war {kontrast(vorher, farben['bg_color']):.2f}:1",
            })

    return {"farben": farben, "quelle": "website", "angepasst": angepasst, "hinweise": hinweise}


# ---------------------------------------------------------------------------
# Barrierefreiheits-Widget: Token aus der Primaerfarbe des Banners
# ---------------------------------------------------------------------------

def _dunkler(farbe: str, faktor: float) -> str:
    r, g, b = _hex_zu_rgb(farbe)
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    rr, gg, bb = colorsys.hls_to_rgb(h, l * faktor, s)
    return _rgb_zu_hex(rr * 255, gg * 255, bb * 255)


def _mit_weiss_mischen(farbe: str, anteil_weiss: float) -> str:
    r, g, b = _hex_zu_rgb(farbe)
    return _rgb_zu_hex(
        r + (255 - r) * anteil_weiss,
        g + (255 - g) * anteil_weiss,
        b + (255 - b) * anteil_weiss,
    )


def widget_farbtoken(primary: Optional[str]) -> Optional[Dict[str, Any]]:
    """
    Leitet die Farbtoken des Barrierefreiheits-Widgets aus der Primaerfarbe des
    Cookie-Banners ab, mit denselben zwei Rollen wie im Widget-CSS
    (accessibility-v6.js): Schriftrolle auf weissem Panel und Flaechenrolle
    fuer den Knopf.

    Regeln, jede messbar:
    - Schriftrolle (accent): die Primaerfarbe, bei Bedarf im selben Ton
      abgedunkelt, bis 4,5:1 gegen Weiss stehen.
    - Flaechenrolle (accent_solid): die reine Primaerfarbe, wenn darauf weisse
      ODER dunkle Schrift 4,5:1 erreicht; die Schriftfarbe wird entsprechend
      gewaehlt. Erreicht keine von beiden den Wert (mittlere Graustufen),
      faellt der Knopf auf die dunkle Stufe mit weisser Schrift zurueck.
    - Hover eine Stufe dunkler, Tint eine helle Mischung mit Weiss.

    None, wenn keine gueltige Hex-Farbe uebergeben wurde: dann bleibt das
    Widget im complyo-Standard.
    """
    if not primary:
        return None
    try:
        _hex_zu_rgb(primary)
    except ValueError:
        return None
    p = primary.strip().lower()
    if len(p) == 4:
        p = "#" + "".join(c * 2 for c in p[1:])

    accent = abdunkeln_bis_lesbar(p, "#ffffff")
    if kontrast(p, "#ffffff") >= MINDESTKONTRAST:
        solid, on_solid = p, "#ffffff"
    elif kontrast(p, "#111827") >= MINDESTKONTRAST:
        solid, on_solid = p, "#111827"
    else:
        solid, on_solid = accent, "#ffffff"

    return {
        "quelle": "banner",
        "primary_color": p,
        "accent": accent,
        "accent_hover": _dunkler(accent, 0.8),
        "accent_tint": _mit_weiss_mischen(accent, 0.9),
        "accent_border": accent,
        "accent_solid": solid,
        "accent_solid_hover": _dunkler(solid, 0.85),
        "on_accent_solid": on_solid,
        "kontrast_knopf": round(kontrast(solid, on_solid), 2),
        "kontrast_schrift": round(kontrast(accent, "#ffffff"), 2),
    }
