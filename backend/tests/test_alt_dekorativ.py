"""alt="" ist kein fehlender Alt-Text.

Gemessen am 11.12.2026 auf loqal.io: drei Vorschaubilder mit alt="" zaehlten
im Browser-Pfad als drei kritische Verstoesse gegen WCAG 1.1.1. Die Saeule
Barrierefreiheit stand dadurch auf 0, und der Befund liess sich nur durch
falsches Beschriften dekorativer Bilder beheben.

Gegenprobe gehoert dazu: ein Bild ganz ohne alt-Attribut bleibt ein Mangel.
"""
import inspect

from compliance_engine import screenshot_service
from compliance_engine.checks.barrierefreiheit_check import _bild_braucht_alt_text


def _bild(**felder):
    basis = {
        "src": "https://example.org/bild.webp",
        "has_alt": False,
        "is_decorative": False,
        "als_dekorativ_markiert": False,
        "has_aria_label": False,
        "has_aria_labelledby": False,
    }
    basis.update(felder)
    return basis


def test_bild_ohne_alt_attribut_bleibt_mangel():
    assert _bild_braucht_alt_text(_bild()) is True


def test_alte_erfassung_ohne_neue_felder_bleibt_mangel():
    assert _bild_braucht_alt_text({"src": "x", "has_alt": False}) is True


def test_leeres_alt_ist_dekorativ_und_kein_mangel():
    assert _bild_braucht_alt_text(_bild(als_dekorativ_markiert=True)) is False


def test_aria_label_ist_textalternative():
    assert _bild_braucht_alt_text(_bild(has_aria_label=True)) is False
    assert _bild_braucht_alt_text(_bild(has_aria_labelledby=True)) is False


def test_bild_mit_alt_ist_kein_mangel():
    assert _bild_braucht_alt_text(_bild(has_alt=True)) is False


def test_erfassung_unterscheidet_fehlendes_von_leerem_alt():
    quelle = inspect.getsource(screenshot_service)
    assert "als_dekorativ_markiert" in quelle
    assert "alt is not None and alt.strip() == ''" in quelle
