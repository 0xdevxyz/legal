"""
Der Prüftakt heißt überall wöchentlich.

Daniel am 11.12.2026: "wir machen es einheitlich wöchentlich. Warum sollten wir
es täglich machen? Bitte an allen Punkten nachschärfen und abgleichen."

Hintergrund: Zugesagt war an mehreren Stellen "täglich" (Video: "Geprüft wird
täglich neu", Dashboard: "Tägliche Überwachung", Erste Schritte: "täglich auf
Änderungen geprüft"). Gemessen am selben Tag: alle 17 beobachteten Websites
stehen auf `weekly`, der volle Scan läuft wöchentlich; täglich läuft nur ein
Fingerabdruck-Vergleich der Startseite. Die Zusage war also halb wahr. Seitdem
nennt jede Fläche denselben Takt, und der ist gedeckt.

Was läuft, darf mehr sein als zugesagt (der stille Änderungs-Check). Was
zugesagt wird, darf nicht mehr sein als das, was läuft.

Dieser Test hält drei Dinge fest:
  1. Auf den genannten Flächen steht kein Tages- oder Dauertakt.
  2. Die Zusage ist gedeckt: Standardfrequenz des Vollscans sieben Tage, und
     die Einrichtung misst die Überwachung gegen eine Woche.
  3. Die Flächen, die noch umgestellt werden müssen, stehen namentlich hier
     und fallen auf, sobald sie umgestellt sind (dann nach FLAECHEN ziehen).
"""
import os
import re

import pytest

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# Tages- und Dauertakt in jeder Schreibweise. "kontinuierlich" und "laufend"
# stehen bewusst nicht hier: sie nennen keinen Takt.
TAKT_WOERTER = re.compile(
    r"t[äa]e?glich|jeden\s+Tag|jede\s+Nacht|24\s*/\s*7|rund\s+um\s+die\s+Uhr",
    re.IGNORECASE,
)

# Flächen, auf denen der Kunde etwas über den Prüftakt liest, samt dem Code,
# der diese Sätze erzeugt.
FLAECHEN = [
    "dashboard-react/src/components/dashboard/EinrichtungsKarte.tsx",
    "dashboard-react/src/app/docs/erste-schritte/page.tsx",
    "dashboard-react/src/components/accessibility/NachweisLinks.tsx",
    "backend/einrichtung_routes.py",
    "backend/nachweis_routes.py",
    "backend/nachweis_links_routes.py",
    "backend/compliance_engine/nachweis_generator.py",
    "backend/compliance_engine/nachweis_seite.py",
    "backend/compliance_engine/workflow_engine.py",
]

# Noch nicht umgestellt, mit Grund. Der Wortlaut dieser Dateien muss dem Ton
# des Videos gleichen; er ändert sich erst mit der neuen Sprachaufnahme.
# Sobald "täglich" dort weg ist, schlägt test_offene_flaechen_sind_noch_offen
# an: dann den Eintrag nach FLAECHEN ziehen, damit er bewacht ist.
NOCH_OFFEN = {
    "landing-react/src/components/Erklaervideo.tsx":
        "Transkript des Erklärvideos v9, Satz 'Geprüft wird täglich neu.'",
    "landing-react/public/videos/complyo-erklaervideo.de.vtt":
        "Untertitel des Erklärvideos v9, derselbe Satz",
}


def _lies(rel: str) -> str:
    pfad = os.path.join(WURZEL, rel)
    # Kein skip: eine fehlende Datei hieße, dass hier nichts bewacht wird.
    assert os.path.isfile(pfad), f"{rel} fehlt. Der Test braucht das ganze Repo (scripts/tests-lokal.sh)."
    with open(pfad, encoding="utf-8") as f:
        return f.read()


@pytest.mark.parametrize("rel", FLAECHEN)
def test_kein_tagestakt_auf_der_flaeche(rel):
    treffer = [
        f"{rel}:{nr}: {zeile.strip()[:120]}"
        for nr, zeile in enumerate(_lies(rel).splitlines(), 1)
        if TAKT_WOERTER.search(zeile)
    ]
    assert not treffer, (
        "Der Prüftakt heißt überall wöchentlich (Daniel, 11.12.2026). "
        "Diese Zeilen nennen einen Tages- oder Dauertakt:\n  " + "\n  ".join(treffer)
    )


@pytest.mark.parametrize("rel", sorted(NOCH_OFFEN))
def test_offene_flaechen_sind_noch_offen(rel):
    assert TAKT_WOERTER.search(_lies(rel)), (
        f"{rel} nennt keinen Tagestakt mehr. Gut: jetzt den Eintrag aus NOCH_OFFEN "
        f"nach FLAECHEN ziehen, damit die Datei bewacht ist."
    )


class TestWortlaut:
    def test_einrichtungskarte_nennt_die_woche(self):
        quelle = _lies("dashboard-react/src/components/dashboard/EinrichtungsKarte.tsx")
        assert "ueberwachung: 'Wöchentliche Überwachung'" in quelle

    def test_erste_schritte_nennt_die_woche(self):
        quelle = _lies("dashboard-react/src/app/docs/erste-schritte/page.tsx")
        assert "wöchentlich neu geprüft" in quelle


class TestZusageIstGedeckt:
    """Wöchentlich zusagen geht nur, wenn wöchentlich geprüft wird."""

    def test_vollscan_laeuft_spaetestens_nach_sieben_tagen(self):
        quelle = _lies("backend/cronjobs/website_monitor.py")
        standard = re.search(r"^FREQUENZ_STANDARD\s*=\s*(\d+)", quelle, re.MULTILINE)
        woche = re.search(r'"weekly"\s*:\s*(\d+)', quelle)
        assert standard and int(standard.group(1)) <= 7
        assert woche and int(woche.group(1)) <= 7

    def test_einrichtung_misst_gegen_eine_woche(self):
        quelle = _lies("backend/einrichtung_routes.py")
        tage = re.search(r"^UEBERWACHUNG_TAGE\s*=\s*(\d+)", quelle, re.MULTILINE)
        # Sieben Tage Zusage plus ein Tag Spielraum für den Lauf selbst. Weniger
        # mäße einen Takt, den niemand zusagt; mehr ließe eine ausgefallene
        # Woche als erledigt durchgehen.
        assert tage and int(tage.group(1)) == 8
