"""
Der Nachweis nennt neben dem Datum der Reparaturmessung, wann die Seite zuletzt
gescannt und angesehen wurde.

Anlass (11.12.2026): complyo.de war am selben Tag mit 100/100 gescannt, der
öffentliche Nachweis stand trotzdem auf "Stand 2026-09-15". Ein Scan ohne neue
Befunde schreibt keine Messung, das Datum bleibt also stehen. Wer es liest,
hält den Nachweis für veraltet, und das Erklärvideo sagt "Geprüft wird täglich
neu". Das Datum der Messung umzudeuten wäre falsch, deshalb steht daneben, was
gemessen wurde.

Gesichert wird:
  - das Messdatum bleibt, was es ist (gemessen_am wird nicht überschrieben)
  - die neuen Daten kommen aus tracked_websites und stehen als UTC da
  - fehlt ein Datum, steht keine Angabe dafür auf der Seite (nichts erfinden)
  - die Seite erklärt, warum zwei Daten nebeneinander stehen
"""
import asyncio
import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import nachweis_routes  # noqa: E402
from compliance_engine.nachweis_generator import (  # noqa: E402
    LETZTE_PRUEFUNG_HINWEIS, baue_nachweis,
)
from compliance_engine.nachweis_seite import nachweis_als_html  # noqa: E402

BASIS = dict(
    site_id="beispiel-de", site_url="https://beispiel.de",
    messung_vorher={"color-contrast": 7}, messung_nachher={},
    fixes=[], gemessen_am="2026-09-15 21:36",
)


def _roh(**kw):
    return baue_nachweis(**{**BASIS, **kw})


def _seite(**kw):
    return nachweis_als_html(_roh(**kw))


class TestGenerator:
    def test_messdatum_bleibt_unberuehrt(self):
        n = _roh(gescannt_am="2026-12-11 21:41", ueberwacht_am="2026-12-11 04:31")
        assert n["gemessen_am"] == "2026-09-15 21:36"

    def test_neue_daten_stehen_im_protokoll(self):
        n = _roh(gescannt_am="2026-12-11 21:41", ueberwacht_am="2026-12-11 04:31")
        lp = n["letzte_pruefung"]
        assert lp["gescannt_am"] == "2026-12-11 21:41"
        assert lp["ueberwacht_am"] == "2026-12-11 04:31"
        assert lp["zeitzone"] == "UTC"

    def test_ohne_angabe_bleiben_beide_leer(self):
        lp = _roh()["letzte_pruefung"]
        assert lp["gescannt_am"] is None and lp["ueberwacht_am"] is None

    def test_hinweis_nennt_den_grund_ohne_zustand_zu_behaupten(self):
        # Messung benennen, keinen Zustand behaupten (Haftungslinie).
        h = LETZTE_PRUEFUNG_HINWEIS
        assert "Reparaturmessung" in h and "keine neue Messung" in h
        for verboten in ("täglich", "lückenlos", "immer", "stets", "konform"):
            assert verboten not in h.lower()


class TestSeite:
    def test_beide_daten_stehen_auf_der_seite(self):
        html = _seite(gescannt_am="2026-12-11 21:41", ueberwacht_am="2026-12-11 04:31")
        assert 'id="letzte-pruefung"' in html
        assert "Zuletzt gescannt: 2026-12-11 21:41 UTC" in html
        assert "Zuletzt von der Überwachung angesehen: 2026-12-11 04:31 UTC" in html
        assert "Stand 2026-09-15 21:36" in html  # das Messdatum steht weiter da

    def test_hinweis_steht_neben_den_daten(self):
        html = _seite(gescannt_am="2026-12-11 21:41")
        assert "keine neue Messung" in html

    def test_nur_ein_datum_nur_eine_angabe(self):
        html = _seite(gescannt_am="2026-12-11 21:41")
        assert "Zuletzt gescannt" in html
        assert "Überwachung angesehen" not in html

    def test_ohne_daten_keine_zeile(self):
        html = _seite()
        assert 'id="letzte-pruefung"' not in html
        assert "Zuletzt gescannt" not in html

    def test_alte_protokolle_ohne_das_feld_rendern_weiter(self):
        # Ein gespeichertes oder zwischengespeichertes Protokoll aus der Zeit
        # davor hat den Schlüssel nicht.
        n = _roh()
        n.pop("letzte_pruefung")
        html = nachweis_als_html(n)
        assert "Prüfnachweis Barrierefreiheit" in html
        assert 'id="letzte-pruefung"' not in html

    def test_ausgabe_ist_maskiert(self):
        html = _seite(gescannt_am='<script>alert(1)</script>')
        assert "<script>alert(1)</script>" not in html


class _Zeile(dict):
    pass


class _FalscheVerbindung:
    """Nimmt die Abfrage entgegen und liefert vorgegebene Zeitpunkte."""

    def __init__(self, zeile):
        self.zeile = zeile
        self.sql = None
        self.argumente = None

    async def fetchrow(self, sql, *args):
        self.sql, self.argumente = sql, args
        return self.zeile


class TestAbfrage:
    def test_liest_beide_spalten_als_utc_text(self):
        conn = _FalscheVerbindung(_Zeile(
            gescannt=datetime(2026, 12, 11, 21, 41, 32, 913745),
            gesehen=datetime(2026, 12, 11, 4, 31, 33, 177423),
        ))
        erg = asyncio.run(nachweis_routes._letzte_pruefung(conn, "beispiel-de"))
        assert erg == {"gescannt_am": "2026-12-11 21:41", "ueberwacht_am": "2026-12-11 04:31"}
        assert conn.argumente == ("beispiel-de",)

    def test_verglichen_wird_ueber_die_vorwaerts_gerechnete_site_id(self):
        # Wie _site_url: nie aus der site_id eine Adresse zurückrechnen.
        conn = _FalscheVerbindung(_Zeile(gescannt=None, gesehen=None))
        asyncio.run(nachweis_routes._letzte_pruefung(conn, "beispiel-de"))
        assert "tracked_websites" in conn.sql
        assert "regexp_replace" in conn.sql
        assert "LIKE" not in conn.sql.upper()

    def test_fehlende_werte_bleiben_leer(self):
        conn = _FalscheVerbindung(_Zeile(gescannt=None, gesehen=None))
        erg = asyncio.run(nachweis_routes._letzte_pruefung(conn, "beispiel-de"))
        assert erg == {"gescannt_am": None, "ueberwacht_am": None}

    def test_keine_zeile_gibt_leere_werte_statt_fehler(self):
        conn = _FalscheVerbindung(None)
        erg = asyncio.run(nachweis_routes._letzte_pruefung(conn, "beispiel-de"))
        assert erg == {"gescannt_am": None, "ueberwacht_am": None}


class TestVerdrahtung:
    """Die Route muss die Daten wirklich bis in das Protokoll tragen."""

    def _quelle(self):
        pfad = os.path.join(os.path.dirname(__file__), "..", "nachweis_routes.py")
        with open(pfad, encoding="utf-8") as f:
            return f.read()

    def test_daten_fuer_liefert_beide_schluessel(self):
        q = self._quelle()
        assert '"gescannt_am": pruefung["gescannt_am"]' in q
        assert '"ueberwacht_am": pruefung["ueberwacht_am"]' in q

    def test_oeffentlicher_nachweis_reicht_sie_weiter(self):
        q = self._quelle()
        assert 'gescannt_am=daten.get("gescannt_am")' in q
        assert 'ueberwacht_am=daten.get("ueberwacht_am")' in q

    def test_abfrage_laeuft_in_derselben_verbindung(self):
        q = self._quelle()
        assert re.search(r"pruefung = await _letzte_pruefung\(conn, site_id\)", q)
