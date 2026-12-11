"""
Tests fuer die Website-Ueberwachung (cronjobs/website_monitor.py).

Seit dem 12.12.2026 gilt eine Regel: jede beobachtete Website wird einmal pro
Woche gescannt (Daniel: "wir machen es einheitlich woechentlich", "umbauen fuer
den naechtlichen Lauf auf einmal pro Woche"). Diese Tests halten fest,

  * wann eine Website faellig ist und wann nicht,
  * dass nichts anderes mehr einen Scan ausloest (kein Fingerabdruck, keine
    Rechtsaenderung, keine Frequenzspalte),
  * dass der Lauf an einem Tag ohne Faelligkeit nichts schreibt und keine
    Kundenseite anfasst,
  * dass ein gescheiterter Scan faellig bleibt.
"""
import asyncio
import os
import sys
from datetime import date, datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import cronjobs.website_monitor as wm
from cronjobs.website_monitor import (
    PRUEF_TAKT_TAGE,
    SCHWELLE_VERSCHLECHTERUNG,
    _bezug,
    _faellig,
)

HEUTE = date(2026, 12, 21)                       # ein Montag
LAUF = datetime(2026, 12, 21, 4, 30)             # der Cron startet 04:30 UTC


def _vor(tage, stunde=4, minute=33):
    """Zeitstempel `tage` Kalendertage vor HEUTE, kurz nach dem Start des Laufs."""
    tag = HEUTE - timedelta(days=tage)
    return datetime(tag.year, tag.month, tag.day, stunde, minute)


def _site(**kwargs):
    basis = {
        "id": 1,
        "url": "https://www.beispiel-kunde.de",
        "user_id": 7,
        "plan_type": "pro",
        "notification_enabled": True,
        "last_score": 80.0,
        "rescan_required": False,
        "rescan_reason": None,
        "last_scan_date": _vor(3),
        "last_check_date": _vor(3),
    }
    basis.update(kwargs)
    return basis


class TestFaelligkeit:
    def test_takt_ist_eine_woche(self):
        assert PRUEF_TAKT_TAGE == 7

    def test_innerhalb_der_woche_nicht_faellig(self):
        for tage in range(0, 7):
            faellig, grund = _faellig(_site(last_scan_date=_vor(tage), last_check_date=_vor(tage)), HEUTE)
            assert not faellig, f"nach {tage} Tagen darf noch kein Scan laufen"
            assert grund.startswith("nächster Wochen-Scan am ")

    def test_grund_nennt_den_naechsten_termin(self):
        _, grund = _faellig(_site(last_scan_date=_vor(3), last_check_date=_vor(3)), HEUTE)
        assert grund == "nächster Wochen-Scan am 25.12.2026"

    def test_am_siebten_kalendertag_faellig(self):
        """Der Fall, an dem der alte Vergleich scheiterte: der letzte Scan endete
        04:33, der Lauf startet 04:30. Bis zur vollen Woche fehlen drei Minuten,
        faellig ist die Website trotzdem, sonst wird aus der Woche acht Tage."""
        letzter = _vor(7, 4, 33)
        assert LAUF - letzter < timedelta(days=7)
        faellig, grund = _faellig(_site(last_scan_date=letzter, last_check_date=letzter), HEUTE)
        assert faellig
        assert grund == "Wochen-Scan"

    def test_ausgefallene_nacht_wird_nachgeholt(self):
        faellig, grund = _faellig(_site(last_scan_date=_vor(9), last_check_date=_vor(9)), HEUTE)
        assert faellig
        assert "2 Tag(e) nachgeholt" in grund

    def test_nie_gescannt_ist_sofort_dran(self):
        faellig, grund = _faellig(_site(last_scan_date=None, last_check_date=None), HEUTE)
        assert faellig
        assert grund == "noch nie gescannt"

    def test_sichtdatum_ohne_scan_zaehlt_nicht_als_scan(self):
        """Altbestand: der leichte Check hat gestempelt, gescannt wurde nie."""
        faellig, grund = _faellig(_site(last_scan_date=None, last_check_date=_vor(1)), HEUTE)
        assert faellig
        assert grund == "noch nie gescannt"


class TestBezug:
    def test_handscan_verschiebt_den_wochen_scan_nicht(self):
        """Die Ueberwachung haelt ihren Rhythmus: am oeffentlichen Nachweis ist
        'zuletzt von der Ueberwachung angesehen' sonst aelter als eine Woche."""
        site = _site(last_check_date=_vor(7), last_scan_date=_vor(1, 21, 38))
        assert _bezug(site) == _vor(7)
        assert _faellig(site, HEUTE)[0]

    def test_neue_website_zaehlt_ab_dem_ersten_scan(self):
        """Seit 389fc96 legt der erste Scan die Zeile an: last_scan_date gesetzt,
        last_check_date leer. Die erste Ueberwachung kommt eine Woche spaeter,
        so wie es die Einrichtungskarte sagt ('innerhalb einer Woche')."""
        neu = _site(last_check_date=None, last_scan_date=_vor(3))
        assert _bezug(neu) == _vor(3)
        assert not _faellig(neu, HEUTE)[0]
        assert _faellig(_site(last_check_date=None, last_scan_date=_vor(7)), HEUTE)[0]

    def test_bestand_mit_juengerem_sichtdatum_zaehlt_ab_dem_scan(self):
        """Stand 11.12.2026: sechs Websites mit Scan am 09.12. und Sichtdatum am
        11.12. (leichter Check). Zaehlte das Sichtdatum, laegen einmalig neun
        Tage zwischen zwei Scans."""
        bestand = _site(last_scan_date=_vor(7), last_check_date=_vor(5))
        assert _bezug(bestand) == _vor(7)
        assert _faellig(bestand, HEUTE)[0]

    def test_zeitstempel_mit_zone_wird_umgerechnet(self):
        """23:30 UTC am Vortag ist in Berlin schon der naechste Tag. Gezaehlt
        wird in UTC, wie die Datenbank speichert."""
        berlin = timezone(timedelta(hours=1))
        mit_zone = datetime(2026, 12, 14, 0, 30, tzinfo=berlin)      # = 13.12. 23:30 UTC
        site = _site(last_scan_date=mit_zone, last_check_date=mit_zone)
        assert _bezug(site) == datetime(2026, 12, 13, 23, 30)
        assert _faellig(site, date(2026, 12, 20))[0]
        assert not _faellig(site, date(2026, 12, 19))[0]


class TestNichtsAnderesLoestEinenScanAus:
    def test_neue_rechtslage_kein_scan_ausser_der_reihe(self):
        """Der Rechts-Monitor markiert bei jeder eingestuften Aenderung ALLE
        aktiven Websites. Bis 11.12.2026 scannte der Lauf sie dann in derselben
        Nacht: 44 von 85 Vollscans in 14 Tagen."""
        markiert = _site(rescan_required=True, rescan_reason="KI-Verordnung")
        faellig, grund = _faellig(markiert, HEUTE)
        assert not faellig
        assert "Rechts" not in grund

    def test_der_wochen_scan_ist_der_neu_check(self):
        markiert = _site(last_scan_date=_vor(7), last_check_date=_vor(7),
                         rescan_required=True, rescan_reason="KI-Verordnung")
        faellig, grund = _faellig(markiert, HEUTE)
        assert faellig
        assert grund == "Wochen-Scan, zugleich Neu-Check nach Rechtsänderung (KI-Verordnung)"

    @pytest.mark.parametrize("frequenz", ["daily", "monthly", "manual", "", None])
    def test_frequenzspalte_aendert_nichts(self, frequenz):
        innerhalb = _site(scan_frequency=frequenz)
        faellig_nach_woche = _site(scan_frequency=frequenz,
                                   last_scan_date=_vor(7), last_check_date=_vor(7))
        assert not _faellig(innerhalb, HEUTE)[0]
        assert _faellig(faellig_nach_woche, HEUTE)[0]

    def test_kein_abruf_und_kein_fingerabdruck_mehr_im_lauf(self):
        quelle = open(wm.__file__, encoding="utf-8").read()
        for rest in ("_fingerabdruck", "content_fingerprint", "aiohttp", "BeautifulSoup",
                     "FREQUENZ_TAGE", "tw.scan_frequency"):
            assert rest not in quelle, f"{rest} gehoert zum taeglichen Check, den es nicht mehr gibt"
        assert not hasattr(wm, "_hole")
        assert not hasattr(wm, "_vollscan_noetig")

    def test_schwelle_ist_sinnvoll(self):
        assert 1 <= SCHWELLE_VERSCHLECHTERUNG <= 15


# ---------------------------------------------------------------------------
# Der Lauf selbst, gegen eine Attrappe der Datenbank
# ---------------------------------------------------------------------------

class _Verbindung:
    def __init__(self, zeilen, protokoll):
        self._zeilen, self._protokoll = zeilen, protokoll

    async def fetch(self, sql, *args):
        self._protokoll.append(("fetch", " ".join(sql.split()), args))
        return self._zeilen

    async def execute(self, sql, *args):
        self._protokoll.append(("execute", " ".join(sql.split()), args))
        return "UPDATE 1"

    async def fetchval(self, sql, *args):
        self._protokoll.append(("fetchval", " ".join(sql.split()), args))
        return None


class _Zugriff:
    def __init__(self, verbindung):
        self._verbindung = verbindung

    async def __aenter__(self):
        return self._verbindung

    async def __aexit__(self, *_):
        return False


class _Pool:
    def __init__(self, zeilen):
        self.protokoll = []
        self._verbindung = _Verbindung(zeilen, self.protokoll)
        self.geschlossen = False

    def acquire(self):
        return _Zugriff(self._verbindung)

    async def close(self):
        self.geschlossen = True


class _FesteZeit(datetime):
    @classmethod
    def utcnow(cls):
        return LAUF


def _lauf(monkeypatch, zeilen, scan_ergebnis=None, nur_plan=False):
    """Fuehrt main() gegen die Attrappe aus. Gibt (rueckgabe, pool, gescannte Adressen)."""
    pool = _Pool(zeilen)
    gescannt = []

    async def pool_bauen(*_a, **_k):
        return pool

    async def scanne(url, budget):
        gescannt.append((url, budget))
        return scan_ergebnis(url) if callable(scan_ergebnis) else scan_ergebnis

    monkeypatch.setattr(wm, "DATABASE_URL", "postgresql://attrappe")
    monkeypatch.setattr(wm.asyncpg, "create_pool", pool_bauen)
    monkeypatch.setattr(wm, "_scanne", scanne)
    monkeypatch.setattr(wm, "datetime", _FesteZeit)
    rueckgabe = asyncio.run(wm.main(nur_plan=nur_plan))
    return rueckgabe, pool, gescannt


def _schreibend(pool):
    return [sql for art, sql, _ in pool.protokoll
            if art == "execute" and not sql.startswith("ALTER TABLE")]


ERGEBNIS = {"overall_score": 82, "critical_issues": 0,
            "pillar_scores": [{"pillar": "gdpr", "score": 90}]}


class TestLauf:
    def test_tag_ohne_faelligkeit_schreibt_nichts_und_scannt_nichts(self, monkeypatch):
        """Der Kern des Umbaus. Bis 11.12.2026 holte der Lauf jede Nacht jede
        Startseite und stempelte `last_check_date`; am Nachweis stand dadurch
        jeden Tag ein neues 'zuletzt angesehen'."""
        zeilen = [_site(id=i, url=f"https://kunde{i}.de") for i in range(1, 6)]
        rueckgabe, pool, gescannt = _lauf(monkeypatch, zeilen, ERGEBNIS)
        assert rueckgabe == 0
        assert gescannt == []
        assert _schreibend(pool) == []
        assert pool.geschlossen

    def test_nur_die_faellige_website_wird_gescannt_und_gestempelt(self, monkeypatch):
        zeilen = [
            _site(id=1, url="https://frisch.de"),
            _site(id=2, url="faellig.de", last_scan_date=_vor(7), last_check_date=_vor(7)),
        ]
        rueckgabe, pool, gescannt = _lauf(monkeypatch, zeilen, ERGEBNIS)
        assert rueckgabe == 0
        assert gescannt == [("https://faellig.de", 10)]
        stempel = [(sql, args) for art, sql, args in pool.protokoll
                   if art == "execute" and sql.startswith("UPDATE tracked_websites")]
        assert len(stempel) == 1
        sql, args = stempel[0]
        assert args == (2, 82.0)
        assert "last_scan_date = now()" in sql and "last_check_date = now()" in sql
        assert "rescan_required = FALSE" in sql

    def test_gescheiterter_scan_stempelt_nicht_und_bleibt_faellig(self, monkeypatch):
        zeilen = [_site(id=2, url="https://faellig.de",
                        last_scan_date=_vor(7), last_check_date=_vor(7))]
        rueckgabe, pool, gescannt = _lauf(monkeypatch, zeilen, None)
        assert rueckgabe == 0
        assert len(gescannt) == 1
        assert _schreibend(pool) == []

    def test_ausnahme_in_einem_scan_haelt_die_anderen_nicht_auf(self, monkeypatch):
        def ergebnis(url):
            if "kaputt" in url:
                raise RuntimeError("Browser weg")
            return ERGEBNIS

        zeilen = [
            _site(id=1, url="https://kaputt.de", last_scan_date=_vor(7), last_check_date=_vor(7)),
            _site(id=2, url="https://heil.de", last_scan_date=_vor(7), last_check_date=_vor(7)),
        ]
        rueckgabe, pool, gescannt = _lauf(monkeypatch, zeilen, ergebnis)
        assert rueckgabe == 0
        assert len(gescannt) == 2
        gestempelt = [args[0] for art, sql, args in pool.protokoll
                      if art == "execute" and sql.startswith("UPDATE tracked_websites")]
        assert gestempelt == [2]

    def test_markierte_website_wartet_auf_ihren_wochen_scan(self, monkeypatch):
        """Stand 11.12.2026 abends: alle 17 aktiven Websites tragen
        rescan_required (KI-Verordnung). Der Lauf darf sie deshalb nicht alle
        in derselben Nacht scannen."""
        zeilen = [_site(id=i, url=f"https://kunde{i}.de", rescan_required=True,
                        rescan_reason="KI-Verordnung") for i in range(1, 18)]
        _, pool, gescannt = _lauf(monkeypatch, zeilen, ERGEBNIS)
        assert gescannt == []
        assert _schreibend(pool) == []

    def test_beispielname_wird_nie_gescannt(self, monkeypatch):
        zeilen = [_site(id=9, url="https://example.com", last_scan_date=None, last_check_date=None)]
        _, pool, gescannt = _lauf(monkeypatch, zeilen, ERGEBNIS)
        assert gescannt == []
        assert _schreibend(pool) == []

    def test_plan_scannt_nicht_und_schreibt_gar_nichts(self, monkeypatch):
        zeilen = [_site(id=2, url="https://faellig.de",
                        last_scan_date=_vor(7), last_check_date=_vor(7))]
        rueckgabe, pool, gescannt = _lauf(monkeypatch, zeilen, ERGEBNIS, nur_plan=True)
        assert rueckgabe == 0
        assert gescannt == []
        assert [art for art, _, _ in pool.protokoll] == ["fetch"]

    def test_abfrage_nimmt_nur_aktive_websites(self, monkeypatch):
        _, pool, _ = _lauf(monkeypatch, [], ERGEBNIS)
        abfragen = [sql for art, sql, _ in pool.protokoll if art == "fetch"]
        assert len(abfragen) == 1
        assert "WHERE tw.status = 'active'" in abfragen[0]
        assert "tw.last_check_date" in abfragen[0]
