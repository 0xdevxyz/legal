"""Zusagen, die im Betrieb still ausgefallen waren (Abgleich 11.12.2026).

Gemessen am 11.12.2026: Der Rechts-Monitor und der Rechtstext-Generator standen
seit dem 01.12., weil der Anbieter das fest eingetragene Modell nicht mehr
lieferte. Der Monitor schrieb trotzdem jeden Tag 'completed'. Die Glocke eines
Kontos mit 17 Websites zeigte 494 ungelesene Meldungen, 488 davon zu laengst
archivierten Updates. Diese Tests halten fest, was seitdem gilt.
"""
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


def _pool(conn):
    pool = MagicMock()
    ctx = MagicMock()
    ctx.__aenter__ = AsyncMock(return_value=conn)
    ctx.__aexit__ = AsyncMock(return_value=False)
    pool.acquire = MagicMock(return_value=ctx)
    return pool


# ---------------------------------------------------------------------------
# Glocke: nur was einer Katalogregel zugeordnet ist, hoechstens eine je Konto
# ---------------------------------------------------------------------------

class TestBenachrichtigungNurMitKatalogregel:
    @pytest.mark.asyncio
    async def test_update_ohne_katalogregel_meldet_nichts(self):
        from compliance_engine.legal_update_integration import LegalUpdateIntegration

        conn = MagicMock()
        conn.fetchrow = AsyncMock(return_value={
            "title": "Nord-Stream-Prozess, Tag 14",
            "description": "Bericht aus dem Gerichtssaal",
            "update_type": "low",
        })
        conn.fetch = AsyncMock(return_value=[{"user_id": 5}])
        conn.execute = AsyncMock(return_value="INSERT 0 1")
        integration = LegalUpdateIntegration(_pool(conn))

        angelegt = await integration.create_scan_notification_for_users(1, ["legal_texts"])

        assert angelegt == 0
        conn.execute.assert_not_called()

    @pytest.mark.asyncio
    async def test_update_mit_katalogregel_meldet_einmal_je_konto(self):
        from compliance_engine.legal_update_integration import LegalUpdateIntegration

        conn = MagicMock()
        conn.fetchrow = AsyncMock(return_value={
            "title": "Neue Vorgaben zum Cookie-Banner und zur Einwilligung",
            "description": "TDDDG, Cookie Consent",
            "update_type": "cookie_compliance",
        })
        # Ein Konto, wie viele Websites es auch hat: die Abfrage liefert Konten.
        conn.fetch = AsyncMock(return_value=[{"user_id": 5}])
        conn.execute = AsyncMock(return_value="INSERT 0 1")
        integration = LegalUpdateIntegration(_pool(conn))

        angelegt = await integration.create_scan_notification_for_users(7, ["cookie"])

        assert angelegt == 1
        assert conn.execute.call_count == 1
        sql = conn.execute.call_args.args[0]
        assert "NOT EXISTS" in sql, "ohne Dublettenschutz laeuft die Glocke wieder voll"
        abfrage = conn.fetch.call_args.args[0]
        assert "tw.id" not in abfrage.split("FROM")[0], (
            "Die Auswahl darf keine Zeile je Website mehr liefern"
        )

    def test_keine_zeile_je_website_mehr(self):
        quelle = (BACKEND / "compliance_engine" / "legal_update_integration.py").read_text()
        rumpf = quelle.split("async def create_scan_notification_for_users")[1].split("\n    async def ")[0]
        assert "user['website_id']" not in rumpf
        assert "map_update_to_rules" in rumpf


class TestMonitorMeldetNichtDoppelt:
    def test_offene_meldung_wird_erneuert_statt_neu_angelegt(self):
        quelle = (BACKEND / "cronjobs" / "website_monitor.py").read_text()
        i_update = quelle.index("UPDATE user_legal_notifications")
        i_insert = quelle.index("INSERT INTO user_legal_notifications")
        assert i_update < i_insert, "erst die offene Meldung erneuern, dann neu anlegen"
        assert "is_read = FALSE" in quelle[i_update:i_insert]


# ---------------------------------------------------------------------------
# KI: Modellname an einer Stelle, Rueckfall statt stillem Ausfall
# ---------------------------------------------------------------------------

class TestModellRueckfall:
    def test_abgeloeste_namen_werden_ersetzt(self):
        import ki_zugang
        assert ki_zugang.modell_aufloesen("anthropic/claude-sonnet-4.5") == ki_zugang.MODELL_TEXT
        assert ki_zugang.modell_aufloesen("anthropic/claude-haiku-4.5") == "anthropic/claude-haiku-4.5"

    def test_nur_fehlendes_modell_loest_rueckfall_aus(self):
        import ki_zugang
        assert ki_zugang.modell_nicht_lieferbar(404, "No allowed providers are available")
        assert ki_zugang.modell_nicht_lieferbar(400, "x is not a valid model ID")
        assert not ki_zugang.modell_nicht_lieferbar(429, "rate limit")
        assert not ki_zugang.modell_nicht_lieferbar(402, "insufficient credits")
        assert not ki_zugang.modell_nicht_lieferbar(500, "upstream")

    @pytest.mark.asyncio
    async def test_chat_geht_die_kette_weiter(self):
        import ki_zugang

        gerufen = []

        async def einmal(*, model, **kw):
            gerufen.append(model)
            if len(gerufen) == 1:
                return ki_zugang.KIAntwort(erfolg=False, modell=model,
                                           fehler="HTTP 404", modell_fehlt=True)
            return ki_zugang.KIAntwort(erfolg=True, inhalt="ok", modell=model)

        with patch.object(ki_zugang, "_chat_einmal", einmal):
            antwort = await ki_zugang.chat(
                model=ki_zugang.MODELL_TEXT, messages=[], zweck="Probe")

        assert antwort.erfolg
        assert gerufen == ki_zugang.TEXT_RUECKFALLKETTE[:2]

    @pytest.mark.asyncio
    async def test_anderer_fehler_wechselt_das_modell_nicht(self):
        import ki_zugang

        gerufen = []

        async def einmal(*, model, **kw):
            gerufen.append(model)
            return ki_zugang.KIAntwort(erfolg=False, modell=model, fehler="HTTP 429")

        with patch.object(ki_zugang, "_chat_einmal", einmal):
            antwort = await ki_zugang.chat(
                model=ki_zugang.MODELL_TEXT, messages=[], zweck="Probe")

        assert not antwort.erfolg
        assert len(gerufen) == 1

    def test_kein_abgeloester_name_ausserhalb_der_engstelle(self):
        import ki_zugang
        treffer = []
        for pfad in sorted(BACKEND.rglob("*.py")):
            rel = pfad.relative_to(BACKEND).as_posix()
            if rel.startswith("tests/") or "__pycache__" in rel or "_archive" in rel:
                continue
            if rel in ("ki_zugang.py", "compliance_engine/ai_budget.py"):
                continue  # Engstelle und Preisliste duerfen die Namen kennen
            text = pfad.read_text(errors="ignore")
            for name in ki_zugang.ABGELOEST:
                if f'"{name}"' in text or f"'{name}'" in text:
                    treffer.append(f"{rel}: {name}")
        assert not treffer, (
            "Diese Dateien nennen ein Modell, das der Anbieter nicht mehr liefert. "
            "ki_zugang.MODELL_TEXT nehmen: " + "; ".join(treffer)
        )


# ---------------------------------------------------------------------------
# Monitor und Generator: Ausfall ist Ausfall
# ---------------------------------------------------------------------------

class TestAusfallBleibtNichtStill:
    @pytest.mark.asyncio
    async def test_monitor_wirft_bei_ki_ausfall(self):
        from legal_change_monitor import LegalChangeMonitor

        monitor = LegalChangeMonitor("k", db_pool=MagicMock())
        monitor._fetch_news_since_last_run = AsyncMock(return_value=[{"id": 1, "title": "x"}])
        monitor._call_ai_api = AsyncMock(side_effect=RuntimeError("HTTP 404"))

        with pytest.raises(RuntimeError):
            await monitor.monitor_legal_changes()

    @pytest.mark.asyncio
    async def test_platzhalter_wird_nicht_gespeichert(self):
        from legal_text_generator import DocumentType, LegalTextGenerator

        conn = MagicMock()
        conn.execute = AsyncMock()
        conn.fetchval = AsyncMock(return_value=99)
        gen = LegalTextGenerator(_pool(conn))
        platzhalter = gen._fallback_template("x")
        assert 'data-document-status="incomplete"' in platzhalter

        doc_id = await gen._save(
            user_id=5, doc_type=DocumentType.IMPRINT, language="de",
            html_content=platzhalter, legal_update_id=None,
            regeneration_trigger="manual", user_data={},
        )

        assert doc_id is None
        conn.execute.assert_not_called(), "die aktive Fassung darf nicht abgeloest werden"
        conn.fetchval.assert_not_called()

    @pytest.mark.asyncio
    async def test_automatische_neufassung_ist_aus(self, monkeypatch):
        from legal_change_monitor import LegalChangeMonitor

        monkeypatch.delenv("RECHTSTEXT_AUTO_NEUFASSUNG", raising=False)
        monitor = LegalChangeMonitor("k", db_pool=MagicMock())
        ergebnis = await monitor.on_legal_change(MagicMock(), "1")
        assert ergebnis.get("skipped") is True


# ---------------------------------------------------------------------------
# Betriebswaechter: sieht den Ausfall, den er elf Tage nicht sah
# ---------------------------------------------------------------------------

class TestWaechterSiehtStilleUpdates:
    def setup_method(self):
        pytest.importorskip("feedparser")

    def test_meldungen_ohne_updates_ist_ein_befund(self):
        from datetime import datetime, timedelta
        from cronjobs import betriebswaechter as bw
        jetzt = datetime(2026, 12, 11, 12, 0)
        befund = bw.bewerte_update_stille(jetzt - timedelta(days=11), 70, jetzt)
        assert befund and befund[0] == "rechts-updates-stille"

    def test_frisches_update_ist_kein_befund(self):
        from datetime import datetime, timedelta
        from cronjobs import betriebswaechter as bw
        jetzt = datetime(2026, 12, 11, 12, 0)
        assert bw.bewerte_update_stille(jetzt - timedelta(days=2), 70, jetzt) is None

    def test_ohne_meldungen_schweigt_die_pruefung(self):
        from datetime import datetime, timedelta
        from cronjobs import betriebswaechter as bw
        jetzt = datetime(2026, 12, 11, 12, 0)
        assert bw.bewerte_update_stille(jetzt - timedelta(days=30), 3, jetzt) is None

    @pytest.mark.asyncio
    async def test_modellprobe_meldet_fehlendes_modell(self):
        import ki_zugang
        from cronjobs import betriebswaechter as bw

        async def einmal(*, model, **kw):
            return ki_zugang.KIAntwort(erfolg=False, modell=model,
                                       fehler="HTTP 404: No allowed providers",
                                       modell_fehlt=True)

        with patch.object(ki_zugang, "_chat_einmal", einmal):
            befunde = await bw.pruefe_ki_modelle(stunde=bw.KI_PROBE_STUNDE_UTC)
        assert len(befunde) == 2
        assert befunde[0][0].startswith("ki-modell-fehlt:")

    @pytest.mark.asyncio
    async def test_modellprobe_laeuft_nur_einmal_am_tag(self):
        from cronjobs import betriebswaechter as bw
        assert await bw.pruefe_ki_modelle(stunde=(bw.KI_PROBE_STUNDE_UTC + 1) % 24) == []


# --- Stufe 1, 12.12.2026: Neuscan-Markierung nur bei Katalogregel -----------

def test_update_ohne_katalogregel_markiert_keine_website():
    from compliance_engine.legal_update_integration import LegalUpdateIntegration as L
    assert not L._betrifft_katalogregel({"title": "Strafprozess um Nord Stream beginnt", "description": "", "update_type": ""})
    assert L._betrifft_katalogregel({"title": "KI-Verordnung: Kennzeichnungspflicht nach Art. 50", "description": "AI Act", "update_type": ""})
