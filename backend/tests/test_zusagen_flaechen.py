"""Stufe 1.8 und 1.9 des Versprechen-Abgleichs (12.12.2026).

Saetze, die einen Rechtszustand behaupten, den complyo nicht pruefen kann,
standen im Dashboard, in den PDF-Berichten, in den Plugins und in Texten,
die auf Kundenseiten ausgeliefert werden. Der Waechter haelt die Flaechen
fest, die test_werbeaussagen (nur Landing) nicht liest.
"""
import re
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[2]
BACKEND = WURZEL / "backend"
DASH = WURZEL / "dashboard-react" / "src"

frontend_da = pytest.mark.skipif(not DASH.exists(), reason="Dashboard-Quelltext nicht eingebunden")
plugins_da = pytest.mark.skipif(not (WURZEL / "joomla-plugin").exists(), reason="Plugins nicht eingebunden")

# Wortlaute, die ein Ergebnis zusagen statt eine Messung zu beschreiben.
ZUSAGEN = [
    r"abmahnf\u00e4hig", r"abmahnsicher", r"erf\u00fcllt alle", r"L\u00fccken sind geschlossen",
    r"KI-gepr\u00fcft<", r"Rechts?sichere Texte zum", r"\u2713 Bestanden",
    r"Pflicht f\u00fcr alle Websites", r"f\u00fcr die meisten Websites verpflichtend",
]


def _dashboard_dateien():
    return [p for p in DASH.rglob("*.tsx")] + [p for p in DASH.rglob("*.ts")]


@frontend_da
@pytest.mark.parametrize("muster", ZUSAGEN)
def test_dashboard_ohne_zustandszusage(muster):
    rx = re.compile(muster.encode().decode("unicode_escape"))
    treffer = []
    for p in _dashboard_dateien():
        for nr, zeile in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            roh = zeile.strip()
            if roh.startswith(("//", "*", "/*", "{/*")):
                continue
            if rx.search(zeile):
                treffer.append(f"{p.relative_to(DASH)}:{nr}")
    assert not treffer, f"Zustandszusage im Dashboard: {treffer}"


@frontend_da
def test_dashboard_hat_keine_zweite_datenschutzerklaerung():
    seite = (DASH / "app" / "privacy" / "page.tsx").read_text(encoding="utf-8")
    assert "redirect(" in seite and "complyo.de/datenschutz" in seite
    assert "Adresse wird erg" not in seite and "OpenAI" not in seite


def test_passus_nennt_bfsg_nur_bei_bfsg_pflicht():
    from complyo_privacy_clause import build_complyo_privacy_clause
    ohne = build_complyo_privacy_clause({"a11y_widget_active": True})
    mit = build_complyo_privacy_clause({"a11y_widget_active": True, "bfsg_pflichtig": True})
    assert "lit. f" in ohne and "lit. c" not in ohne and "BFSG" not in ohne
    assert "lit. c" in mit and "BFSG" in mit


def test_impressumsvorlage_ohne_os_plattform():
    # Die OS-Plattform der Kommission ist seit 20.07.2025 abgeschaltet.
    vorlage = (WURZEL / "knowledge" / "templates" / "legal" / "imprint_de.md")
    if not vorlage.exists():
        pytest.skip("Vorlagen nicht eingebunden")
    assert "ec.europa.eu/consumers/odr" not in vorlage.read_text(encoding="utf-8")


def test_banner_standardtext_auf_stand_dpf():
    text = (BACKEND / "cookie_compliance_routes.py").read_text(encoding="utf-8")
    assert "Der EuGH stuft die USA" not in text
    assert "Data Privacy Framework" in text
    widget = (BACKEND / "widgets" / "cookie_banner_v2.js").read_text(encoding="utf-8")
    assert "Data Privacy Framework" in widget


def test_kein_erfundener_paragraf_und_kein_betrag():
    text = (BACKEND / "public_routes.py").read_text(encoding="utf-8")
    assert "35b UWG" not in text
    assert "5b Abs. 3 UWG" in text


@pytest.mark.parametrize("satz", [
    "rechtlichen Anforderungen werden erf", "rechtssicher gestalten",
    "DSGVO-konform konfigurieren", "vollst\u00e4ndige Compliance",
])
def test_pdf_bericht_ohne_zustandszusage(satz):
    text = (BACKEND / "pdf_report_generator.py").read_text(encoding="utf-8")
    assert satz.encode().decode("unicode_escape") not in text


@plugins_da
@pytest.mark.parametrize("wort", ["DSGVO-konform", "GDPR-compliant", "Level AA Barrierefreiheits-Widget",
                                   "Level AA accessibility widget", "TCF 2.2 aktivieren", "Enable IAB TCF"])
def test_plugins_ohne_konformitaetszusage(wort):
    treffer = []
    for ordner in ("joomla-plugin", "wordpress-plugin"):
        for p in (WURZEL / ordner).rglob("*"):
            if p.suffix in (".php", ".ini", ".xml", ".txt") and wort in p.read_text(encoding="utf-8", errors="ignore"):
                treffer.append(str(p.relative_to(WURZEL)))
    assert not treffer, f"'{wort}' in {treffer}"


def test_wissensdatei_impressum_nennt_das_geltende_gesetz():
    # Diese Datei geht als Rechtsgrundlage in jeden erzeugten Impressumstext.
    datei = WURZEL / "knowledge" / "laws" / "Impressumspflicht.md"
    if not datei.exists():
        pytest.skip("Wissen nicht eingebunden")
    text = datei.read_text(encoding="utf-8")
    assert "nach \u00a7 5 DDG" in text and "nach \u00a7 5 TMG" not in text
