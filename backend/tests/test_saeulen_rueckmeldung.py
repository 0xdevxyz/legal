"""Rueckmeldung je Saeule und B2B-Profil im Shop-Check (11.12.2026).

Ausgangsfall loqal.io: Barrierefreiheit mit fuenf kritischen Befunden auf 0,
Pflichttexte auf 0 wegen fehlender Widerrufsbelehrung trotz B2B-Profil.
Die Bewertung bleibt unveraendert; geprueft wird, dass die Rueckmeldung zur
Bewertung passt und die Selbstauskunft keinen Befund ersatzlos streicht.
"""
import b2b_profil
from compliance_engine import saeulen_details
from compliance_engine.score_calculator import ScoreCalculator


def _b(category, severity, title, is_missing=False):
    return {"category": category, "severity": severity, "title": title, "is_missing": is_missing}


LOQAL = [
    _b("barrierefreiheit", "critical", "WCAG 1.1.1: Bild ohne Alt-Text"),
    _b("barrierefreiheit", "critical", "WCAG 1.1.1: Bild ohne Alt-Text"),
    _b("barrierefreiheit", "critical", "WCAG 1.1.1: Bild ohne Alt-Text"),
    _b("barrierefreiheit", "critical", "Video ohne Untertitel"),
    _b("barrierefreiheit", "critical", "Barrierefreiheitserklärung fehlt"),
    _b("barrierefreiheit", "warning", "aria-expanded ohne aria-controls"),
    _b("shop", "critical", "Widerrufsbelehrung fehlt (Online-Shop erkannt)", True),
    _b("shop", "critical", "Kündigungsbutton für Abo-Dienste fehlt (BGB §312k)"),
    _b("cookies", "info", "Kein Cookie-Banner erkannt"),
]


class TestSaeulenDetails:
    def test_zaehlt_wie_die_liste_und_nennt_abzug_als_grund(self):
        d = saeulen_details.berechne(LOQAL)
        a11y = d["accessibility"]
        assert a11y["kritisch"] == 5 and a11y["warnungen"] == 1
        assert a11y["punkte"] == 0
        assert a11y["grund_null"]["art"] == "abzug"
        # 100 - 8 = 92 bleiben; 3 kritische (75) lassen 17 Punkte, 4 keine.
        assert a11y["grund_null"]["frei_ab"] == 3

    def test_fehlendes_kernelement_ist_der_grund(self):
        legal = saeulen_details.berechne(LOQAL)["legal"]
        assert legal["punkte"] == 0
        assert legal["grund_null"] == {
            "art": "kern_fehlt", "titel": "Widerrufsbelehrung fehlt (Online-Shop erkannt)"}

    def test_saeule_ueber_null_hat_keinen_grund(self):
        d = saeulen_details.berechne(LOQAL)
        assert d["cookies"]["punkte"] == 100 and d["cookies"]["grund_null"] is None
        zwei = saeulen_details.berechne(LOQAL[3:5])["accessibility"]
        assert zwei["punkte"] == 50 and zwei["grund_null"] is None

    def test_punkte_stimmen_mit_dem_scorecalculator_ueberein(self):
        from types import SimpleNamespace
        objekte = [SimpleNamespace(**b) for b in LOQAL]
        erwartet = ScoreCalculator.compute_with_status(objekte)["pillar_scores"]
        d = saeulen_details.berechne(LOQAL)
        assert {k: v["punkte"] for k, v in d.items()} == erwartet

    def test_frei_ab_haelt_was_es_sagt(self):
        d = saeulen_details.berechne(LOQAL)["accessibility"]
        frei = d["grund_null"]["frei_ab"]
        rest = [b for b in LOQAL if b["category"] == "barrierefreiheit"]
        kritisch = [b for b in rest if b["severity"] == "critical" and "Alt-Text" not in b["title"]]
        warn = [b for b in rest if b["severity"] == "warning"]
        # zwei verschiedene kritische Typen = 2 gezaehlt <= frei
        assert len(kritisch) <= frei
        assert saeulen_details.berechne(kritisch + warn)["accessibility"]["punkte"] > 0

    def test_ausgangsstand_ist_hoechster_frueherer_stand(self):
        heute = saeulen_details.berechne(LOQAL[3:5])
        frueher = [saeulen_details.berechne(LOQAL), saeulen_details.berechne(LOQAL[:2])]
        d = saeulen_details.mit_ausgangsstand(heute, frueher)
        assert d["accessibility"]["kritisch"] == 2
        assert d["accessibility"]["kritisch_ausgang"] == 5

    def test_ohne_fruehere_scans_ist_ausgang_der_heutige_stand(self):
        d = saeulen_details.mit_ausgangsstand(saeulen_details.berechne(LOQAL), [])
        assert d["accessibility"]["kritisch_ausgang"] == 5


class TestB2bProfil:
    def test_b2b_profil_macht_eine_warnung_aus_den_kritischen(self):
        neu = b2b_profil.anwenden([dict(b) for b in LOQAL], {"b2c": False})
        shop = [b for b in neu if b["category"] == "shop"]
        assert len(shop) == 1
        assert shop[0]["severity"] == "warning"
        assert shop[0]["title"] == b2b_profil.TITEL
        assert shop[0]["is_missing"] is False
        assert len(shop[0]["metadata"]["b2b_profil"]["ersetzt"]) == 2
        # Die Saeule faellt nicht mehr auf 0, bleibt aber unter 100.
        punkte = saeulen_details.berechne(neu)["legal"]["punkte"]
        assert 0 < punkte < 100

    def test_gegenprobe_ohne_b2b_angabe_bleibt_alles(self):
        for profil in (None, {}, {"b2c": True}, {"b2c": None}, {"employees": "1-9"}):
            neu = b2b_profil.anwenden([dict(b) for b in LOQAL], profil)
            assert [b["title"] for b in neu] == [b["title"] for b in LOQAL], profil
            assert sum(1 for b in neu if b["severity"] == "critical") == 7

    def test_andere_befunde_bleiben_unberuehrt(self):
        befunde = [dict(b) for b in LOQAL] + [_b("shop", "critical", "AGB fehlen (Online-Shop erkannt)", True)]
        neu = b2b_profil.anwenden(befunde, {"b2c": False})
        titel = [b["title"] for b in neu]
        assert "AGB fehlen (Online-Shop erkannt)" in titel
        assert sum(1 for b in neu if b["category"] == "barrierefreiheit") == 6

    def test_idempotent(self):
        einmal = b2b_profil.anwenden([dict(b) for b in LOQAL], {"b2c": False})
        zweimal = b2b_profil.anwenden(einmal, {"b2c": False})
        assert [b["title"] for b in zweimal] == [b["title"] for b in einmal]

    def test_ohne_verbraucherbefund_keine_warnung(self):
        neu = b2b_profil.anwenden([dict(b) for b in LOQAL[:6]], {"b2c": False})
        assert all(b["title"] != b2b_profil.TITEL for b in neu)


class TestVerlauf:
    """saeulen_verlauf.rueckmeldung: Ausgangsstand aus der Historie."""

    class _Verbindung:
        def __init__(self, zeilen=None, fehler=False):
            self.zeilen, self.fehler, self.aufrufe = zeilen or [], fehler, []

        async def fetch(self, sql, *args):
            self.aufrufe.append(args)
            if self.fehler:
                raise RuntimeError("Datenbank weg")
            return [{"befunde": z} for z in self.zeilen]

    def _lauf(self, verbindung, issues):
        import asyncio
        import saeulen_verlauf
        return asyncio.run(saeulen_verlauf.rueckmeldung(
            verbindung, 5, "https://loqal.io", "scan_5_1", issues, None))

    def test_frueherer_hoeherer_stand_wird_ausgang(self):
        import json
        v = self._Verbindung([LOQAL, json.dumps(LOQAL[:2])])  # jsonb kommt auch als Text
        d = self._lauf(v, LOQAL[3:5])
        assert d["accessibility"]["kritisch"] == 2
        assert d["accessibility"]["kritisch_ausgang"] == 5
        assert v.aufrufe == [(5, "https://loqal.io", "scan_5_1")]

    def test_lesefehler_kippt_die_antwort_nicht(self):
        d = self._lauf(self._Verbindung(fehler=True), LOQAL)
        assert d["accessibility"]["kritisch"] == 5
        assert d["accessibility"]["kritisch_ausgang"] == 5

    def test_ohne_verbindung_nur_der_heutige_stand(self):
        d = self._lauf(None, LOQAL)
        assert d["legal"]["grund_null"]["art"] == "kern_fehlt"
