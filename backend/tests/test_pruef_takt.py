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

Seit dem 12.12.2026 läuft auch nichts anderes mehr (Daniel: "umbauen für den
nächtlichen Lauf auf einmal pro Woche"): die Überwachung scannt jede Website
einmal pro Woche, der tägliche Änderungs-Check und der Scan außer der Reihe
nach einer Rechtsänderung sind weg. Was zugesagt wird, darf nicht mehr sein als
das, was läuft.

Dieser Test hält drei Dinge fest:
  1. Auf den genannten Flächen steht kein Tages- oder Dauertakt, und keine
     Fläche verspricht einen sofortigen Neu-Check bei neuer Rechtslage.
  2. Die Zusage ist gedeckt: ein Scan pro Woche und Website, und die
     Einrichtung misst die Überwachung gegen eine Woche.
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
    # Erklärvideo v9: seit 12.12.2026 "Geprüft wird jede Woche neu."
    "landing-react/src/components/Erklaervideo.tsx",
    "landing-react/public/videos/complyo-erklaervideo.de.vtt",
    # Vergleichstabelle: "Bei neuem Urteil oder Gesetz"
    "landing-react/src/components/landing/entscheidung/WegeVergleich.tsx",
]

# Noch nicht umgestellte Flächen, je Datei mit Grund. Derzeit leer: das
# Erklärvideo ist seit dem 12.12.2026 umgestellt. Neue Einträge nur mit Grund;
# sobald "täglich" dort weg ist, schlägt test_offene_flaechen_sind_noch_offen
# an: dann den Eintrag nach FLAECHEN ziehen, damit er bewacht ist.
NOCH_OFFEN: dict = {}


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

    def test_ueberwachung_scannt_jede_website_einmal_pro_woche(self):
        quelle = _lies("backend/cronjobs/website_monitor.py")
        takt = re.search(r"^PRUEF_TAKT_TAGE\s*=\s*(\d+)", quelle, re.MULTILINE)
        assert takt and int(takt.group(1)) == 7
        # Ein Takt für alle. Frequenzspalte und täglicher Fingerabdruck dürfen
        # keinen Scan mehr auslösen (Verhalten: tests/test_website_monitor.py).
        for rest in ("FREQUENZ_TAGE", "_fingerabdruck", "content_fingerprint"):
            assert rest not in quelle, f"{rest} gehört zum täglichen Check, den es nicht mehr gibt"

    def test_einrichtung_misst_gegen_eine_woche(self):
        quelle = _lies("backend/einrichtung_routes.py")
        tage = re.search(r"^UEBERWACHUNG_TAGE\s*=\s*(\d+)", quelle, re.MULTILINE)
        # Sieben Tage Zusage plus ein Tag Spielraum für den Lauf selbst. Weniger
        # mäße einen Takt, den niemand zusagt; mehr ließe eine ausgefallene
        # Woche als erledigt durchgehen.
        assert tage and int(tage.group(1)) == 8


class TestNeueRechtslage:
    """Eine Rechtsänderung löst keinen Scan außer der Reihe mehr aus.

    Bis 11.12.2026 markierte der Rechts-Monitor bei jeder eingestuften Änderung
    alle aktiven Websites, und der nächtliche Lauf scannte sie in derselben
    Nacht (44 von 85 Vollscans in 14 Tagen). Seit dem Umbau auf einen Scan pro
    Woche ist der nächste Wochen-Scan der Neu-Check. Zugesagt werden darf
    deshalb nur noch das.
    """

    SOFORT = re.compile(r"sobald sich die Rechtslage", re.IGNORECASE)
    QUELLEN = ("landing-react/src", "dashboard-react/src")

    def test_keine_flaeche_verspricht_den_sofortigen_neu_check(self):
        treffer, gelesen = [], 0
        for quelle in self.QUELLEN:
            wurzel = os.path.join(WURZEL, quelle)
            assert os.path.isdir(wurzel), f"{quelle} fehlt. Der Test braucht das ganze Repo."
            for ordner, _unter, dateien in os.walk(wurzel):
                for name in dateien:
                    if not name.endswith((".tsx", ".ts")):
                        continue
                    gelesen += 1
                    pfad = os.path.join(ordner, name)
                    with open(pfad, encoding="utf-8") as f:
                        for nr, zeile in enumerate(f, 1):
                            if self.SOFORT.search(zeile):
                                treffer.append(f"{os.path.relpath(pfad, WURZEL)}:{nr}: {zeile.strip()[:110]}")
        assert gelesen > 100, "zu wenige Dateien gelesen, der Test bewacht sonst nichts"
        assert not treffer, (
            "Der Neu-Check kommt mit dem nächsten Wochen-Scan, nicht sofort:\n  "
            + "\n  ".join(treffer)
        )

    def test_vergleich_nennt_den_wochen_scan(self):
        quelle = _lies("landing-react/src/components/landing/entscheidung/WegeVergleich.tsx")
        assert "Neu-Check im nächsten Wochen-Scan." in quelle

    def test_lauf_kennt_die_marke_nur_noch_als_hinweis(self):
        """rescan_required darf im Lauf keine Bedingung fürs Scannen sein."""
        quelle = _lies("backend/cronjobs/website_monitor.py")
        rumpf = quelle[quelle.index("def _faellig("):quelle.index("def _einstufen(")]
        vor_der_frist = rumpf[:rumpf.index("if heute < faellig_am:")]
        assert "rescan_required" not in vor_der_frist
