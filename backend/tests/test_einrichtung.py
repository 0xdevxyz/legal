"""
Einrichtungsstand: jeder Schritt an einer Messung, keiner per Klick.

Vorgaenger war die Journey mit dem Willkommensvideo, das es nie gab (bis
11.12.2026). Diese Tests halten fest, was sie ersetzt: Erledigt heisst
gemessen, mit Beleg; nicht messbar heisst "unbekannt"; und es gibt keinen Weg,
einen Schritt von aussen abzuhaken.
"""
import os
import sys
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import einrichtung_routes as er  # noqa: E402
import nachweis_routes as nw  # noqa: E402
from compliance_engine.sicherer_abruf import Abruf  # noqa: E402
from dependencies import get_current_user, get_db  # noqa: E402

NUTZER = {"id": 7, "user_id": 7, "email": "k@example.de"}
JETZT = datetime.utcnow()

SEITE = {
    "id": "11111111-1111-1111-1111-111111111111",
    "url": "https://www.beispiel.de",
    "status": "active",
    "last_scan_date": JETZT - timedelta(days=1),
    "last_score": 63.4,
    "last_check_date": JETZT - timedelta(hours=5),
}

HTML_VOLL = """
<html><body>
<script src="https://api.complyo.de/api/widgets/cookie-compliance.js" data-site-id="beispiel-de"></script>
<footer>
  <a href="/impressum">Impressum</a>
  <a href="/datenschutz/">Datenschutz</a>
  <a href="https://complyo.de/nachweis/beispiel-de/abc123">Prüfnachweis zur Barrierefreiheit</a>
</footer>
</body></html>
"""


def _pool(zeilen, fetchrow_werte):
    conn = AsyncMock()
    conn.fetch = AsyncMock(return_value=zeilen)
    conn.fetchrow = AsyncMock(side_effect=list(fetchrow_werte))
    pool = MagicMock()
    pool.acquire.return_value.__aenter__ = AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__ = AsyncMock(return_value=None)
    return pool, conn


def _client(zeilen, fetchrow_werte=(None, None), user=NUTZER):
    pool, conn = _pool(zeilen, fetchrow_werte)
    app = FastAPI()
    app.include_router(er.router)
    if user is not None:
        app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: pool
    return TestClient(app), conn


@pytest.fixture(autouse=True)
def _sauber(monkeypatch):
    er._html_speicher.clear()
    monkeypatch.setenv("COMPLYO_NACHWEIS_SECRET", "geheim")

    async def _daten(site_id):
        return {"gemessen_am": "2026-12-01 08:00"} if site_id == "beispiel-de" else None

    monkeypatch.setattr(nw, "_daten_fuer", _daten)
    yield
    er._html_speicher.clear()


def _abruf(monkeypatch, html=HTML_VOLL, status=200, aufrufe=None):
    async def hole(session, url, **kw):
        if aufrufe is not None:
            aufrufe.append(url)
        if html is None:
            return None
        return Abruf(status=status, url=url, body=html.encode())
    monkeypatch.setattr(er.sicherer_abruf, "hole", hole)


def _nach_schluessel(antwort):
    return {s["schluessel"]: s for s in antwort["schritte"]}


class TestHtmlBewertung:
    def test_alles_gefunden(self):
        m = er.bewerte_html(HTML_VOLL, "beispiel-de")
        assert m["impressum"] and m["datenschutz"] and m["banner_kennung"] and m["nachweis"]

    def test_fremde_kennung_ist_kein_einbau(self):
        html = HTML_VOLL.replace('data-site-id="beispiel-de"', 'data-site-id="nachbar-de"')
        m = er.bewerte_html(html, "beispiel-de")
        assert m["banner_skript"] and not m["banner_kennung"]

    def test_kennung_maskiert_in_next_nutzlast(self):
        # complyo.de selbst: next/script, Kennung in der RSC-Nutzlast maskiert
        html = '<script>self.__next_f.push([1,"cookie-compliance.js\\",\\"data-site-id\\":\\"complyo-de\\""])</script>'
        assert er.bewerte_html(html, "complyo-de")["banner_kennung"]

    def test_fehlender_datenschutzlink(self):
        html = '<a href="/impressum">Impressum</a><a href="/kontakt">Kontakt</a>'
        m = er.bewerte_html(html, "beispiel-de")
        assert m["impressum"] and not m["datenschutz"]

    def test_linktext_zaehlt_auch_ohne_sprechende_adresse(self):
        html = '<a href="/?page_id=3">Datenschutz&shy;erklärung</a><a href="/p/9"><span>Impressum</span></a>'
        m = er.bewerte_html(html, "beispiel-de")
        assert m["impressum"] and m["datenschutz"]


class TestStand:
    def test_ohne_website_nur_erster_schritt_offen(self, monkeypatch):
        _abruf(monkeypatch)
        client, _ = _client([])
        a = client.get("/api/einrichtung/stand").json()
        s = _nach_schluessel(a)
        assert s["website"]["zustand"] == "offen"
        assert {s[k]["zustand"] for k in ("pruefung", "banner", "nachweis")} == {"wartet"}
        assert a["erledigt"] == 0

    def test_alles_gemessen_mit_belegen(self, monkeypatch):
        _abruf(monkeypatch)
        einwilligungen = {"anzahl": 2756, "zuletzt": JETZT}
        client, _ = _client([SEITE], ({"user_id": 7}, einwilligungen))
        a = client.get("/api/einrichtung/stand").json()
        s = _nach_schluessel(a)
        assert all(x["zustand"] == "erledigt" for x in a["schritte"]), a["schritte"]
        assert "63 von 100" in s["pruefung"]["beleg"]
        assert "2.756 Einwilligungen" in s["banner"]["beleg"]
        assert a["erledigt"] == a["gesamt"] == 6

    def test_banner_aus_html_wenn_keine_einwilligungen(self, monkeypatch):
        _abruf(monkeypatch)
        client, _ = _client([SEITE], (None, {"anzahl": 0, "zuletzt": None}))
        s = _nach_schluessel(client.get("/api/einrichtung/stand").json())
        assert s["banner"]["zustand"] == "erledigt"
        assert "Einbaucode mit Ihrer Kennung" in s["banner"]["beleg"]

    def test_fremder_banner_besitzer_verraet_keine_besucherzahl(self, monkeypatch):
        _abruf(monkeypatch, html="<html></html>")
        client, conn = _client([SEITE], ({"user_id": 99},))
        s = _nach_schluessel(client.get("/api/einrichtung/stand").json())
        # Nur die Besitzabfrage, keine Zaehlung der Einwilligungen
        assert conn.fetchrow.await_count == 1
        assert s["banner"]["zustand"] == "offen"
        assert "Einwilligung" not in s["banner"]["beleg"]

    def test_seite_nicht_erreichbar_heisst_unbekannt_nicht_offen(self, monkeypatch):
        _abruf(monkeypatch, html=None)
        client, _ = _client([SEITE], (None, {"anzahl": 0, "zuletzt": None}))
        s = _nach_schluessel(client.get("/api/einrichtung/stand").json())
        for k in ("rechtstexte", "banner", "nachweis"):
            assert s[k]["zustand"] == "unbekannt", k

    def test_ohne_pruefnachweis_entfaellt_der_schritt_und_zaehlt_nicht(self, monkeypatch):
        _abruf(monkeypatch)
        andere = dict(SEITE, url="https://ohne-nachweis.de")
        client, _ = _client([andere], (None, {"anzahl": 0, "zuletzt": None}))
        a = client.get("/api/einrichtung/stand").json()
        assert _nach_schluessel(a)["nachweis"]["zustand"] == "entfaellt"
        assert a["gesamt"] == 5

    def test_nachweis_auf_der_seite_zur_barrierefreiheit(self, monkeypatch):
        start = '<a href="/impressum">Impressum</a><a href="/datenschutz">Datenschutz</a>' \
                '<a href="/barrierefreiheit">Barrierefreiheit</a>'
        erklaerung = '<a href="https://complyo.de/nachweis/beispiel-de/abc">Prüfnachweis</a>'
        aufrufe = []

        async def hole(session, url, **kw):
            aufrufe.append(url)
            return Abruf(status=200, url=url,
                         body=(erklaerung if url.endswith("/barrierefreiheit") else start).encode())
        monkeypatch.setattr(er.sicherer_abruf, "hole", hole)
        client, _ = _client([SEITE], (None, {"anzahl": 0, "zuletzt": None}))
        s = _nach_schluessel(client.get("/api/einrichtung/stand").json())
        assert s["nachweis"]["zustand"] == "erledigt"
        assert aufrufe == ["https://www.beispiel.de", "https://www.beispiel.de/barrierefreiheit"]

    def test_unterseite_auf_fremder_domain_wird_nicht_geholt(self, monkeypatch):
        start = '<a href="https://anderer-host.example/barrierefreiheit">Barrierefreiheit</a>'
        aufrufe = []
        _abruf(monkeypatch, html=start, aufrufe=aufrufe)
        client, _ = _client([SEITE], (None, {"anzahl": 0, "zuletzt": None}))
        client.get("/api/einrichtung/stand")
        assert aufrufe == ["https://www.beispiel.de"]

    def test_ueberwachung_veraltet_ist_offen(self, monkeypatch):
        _abruf(monkeypatch)
        alt = dict(SEITE, last_check_date=JETZT - timedelta(days=9))
        client, _ = _client([alt], (None, {"anzahl": 0, "zuletzt": None}))
        s = _nach_schluessel(client.get("/api/einrichtung/stand").json())
        assert s["ueberwachung"]["zustand"] == "offen"

    def test_ueberwachung_der_letzten_woche_ist_erledigt(self, monkeypatch):
        # Zugesagt ist woechentlich: ein Lauf vor sechs Tagen haelt die Zusage.
        _abruf(monkeypatch)
        woche = dict(SEITE, last_check_date=JETZT - timedelta(days=6))
        client, _ = _client([woche], (None, {"anzahl": 0, "zuletzt": None}))
        s = _nach_schluessel(client.get("/api/einrichtung/stand").json())
        assert s["ueberwachung"]["zustand"] == "erledigt"

    def test_ueberwachung_aus_nennt_den_wochentakt(self, monkeypatch):
        _abruf(monkeypatch)
        aus = dict(SEITE, status="inactive")
        client, _ = _client([aus], (None, {"anzahl": 0, "zuletzt": None}))
        s = _nach_schluessel(client.get("/api/einrichtung/stand").json())
        assert s["ueberwachung"]["zustand"] == "offen"
        assert "wöchentliche Überwachung" in s["ueberwachung"]["beleg"]

    def test_erste_ueberwachung_verspricht_keine_nacht(self, monkeypatch):
        _abruf(monkeypatch)
        neu = dict(SEITE, last_check_date=None)
        client, _ = _client([neu], (None, {"anzahl": 0, "zuletzt": None}))
        s = _nach_schluessel(client.get("/api/einrichtung/stand").json())
        assert s["ueberwachung"]["zustand"] == "wartet"
        assert "innerhalb einer Woche" in s["ueberwachung"]["beleg"]
        assert "Nacht" not in s["ueberwachung"]["beleg"]

    def test_zwischenspeicher_holt_nicht_bei_jedem_aufruf(self, monkeypatch):
        aufrufe = []
        _abruf(monkeypatch, aufrufe=aufrufe)
        for _ in range(3):
            client, _ = _client([SEITE], (None, {"anzahl": 0, "zuletzt": None}))
            client.get("/api/einrichtung/stand?frisch=true")
        assert aufrufe == ["https://www.beispiel.de"]

    def test_website_id_waehlt_die_seite_des_kontos(self, monkeypatch):
        _abruf(monkeypatch)
        zweite = dict(SEITE, id="22222222-2222-2222-2222-222222222222", url="https://zweite.de")
        client, _ = _client([SEITE, zweite], (None, {"anzahl": 0, "zuletzt": None}))
        a = client.get(f"/api/einrichtung/stand?website_id={zweite['id']}").json()
        assert a["website"]["site_id"] == "zweite-de"


class TestKeinAbhakenVonAussen:
    def test_kein_schreibender_weg(self):
        # Der Kern des Ersatzes: es gibt nichts, womit ein Schritt als erledigt
        # markiert werden koennte. Erledigt ist, was gemessen wurde.
        methoden = {m for r in er.router.routes for m in getattr(r, "methods", set())}
        assert methoden <= {"GET", "HEAD"}

    def test_ohne_anmeldung_kein_stand(self):
        client, _ = _client([SEITE], user=None)
        assert client.get("/api/einrichtung/stand").status_code in (401, 403)
