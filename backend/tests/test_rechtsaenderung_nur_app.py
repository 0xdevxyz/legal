"""
Rechtsaenderungen meldet complyo nur in der App (Entscheidung Daniel, 30.11.2026).

Die Benachrichtigung entsteht weiter (Dashboard), eine Mail geht nur mit
COMPLYO_RECHTSAENDERUNG_MAIL=1 hinaus. Waechter fuer beide Mailwege des Dienstes:
process_new_legal_changes (Sofortmail) und notify_rescan_required (critical/high).
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import legal_notification_service as lns  # noqa: E402


class _Conn:
    def __init__(self):
        self.ausgefuehrt = []

    async def fetch(self, sql, *a):
        return [{"id": 1, "severity": "critical", "title": "Neu", "published_date": None}]

    async def fetchrow(self, sql, *a):
        return {"user_id": 7, "email": "kunde@example.com"}

    async def fetchval(self, sql, *a):
        return 99

    async def execute(self, sql, *a):
        self.ausgefuehrt.append(" ".join(sql.split()))


class _Pool:
    def __init__(self):
        self.conn = _Conn()

    def acquire(self):
        pool = self

        class _Ctx:
            async def __aenter__(self):
                return pool.conn

            async def __aexit__(self, *a):
                return False
        return _Ctx()


def _dienst(monkeypatch):
    svc = lns.LegalNewsNotificationService(_Pool())
    gesendet = []

    async def _mail(*a, **k):
        gesendet.append(a)
        return True

    async def _betroffene(conn, news):
        return [{"id": 7, "email": "kunde@example.com"}]

    async def _sofort(user, news):
        return True

    monkeypatch.setattr(svc, "_send_email", _mail)
    monkeypatch.setattr(svc, "_send_notification_email", _mail)
    monkeypatch.setattr(svc, "_get_affected_users", _betroffene)
    monkeypatch.setattr(svc, "_should_send_instant", _sofort)
    return svc, gesendet


def test_vorgabe_ist_aus(monkeypatch):
    monkeypatch.delenv("COMPLYO_RECHTSAENDERUNG_MAIL", raising=False)
    assert lns.mail_erlaubt() is False


def test_neue_rechtsaenderung_nur_benachrichtigung(monkeypatch):
    monkeypatch.delenv("COMPLYO_RECHTSAENDERUNG_MAIL", raising=False)
    svc, gesendet = _dienst(monkeypatch)
    erg = asyncio.run(svc.process_new_legal_changes())
    assert erg["notifications_created"] == 1
    assert erg["emails_sent"] == 0
    assert gesendet == []


def test_rescan_hinweis_ohne_mail_auch_bei_critical(monkeypatch):
    monkeypatch.delenv("COMPLYO_RECHTSAENDERUNG_MAIL", raising=False)
    svc, gesendet = _dienst(monkeypatch)
    asyncio.run(svc.notify_rescan_required("w1", {"id": 3, "title": "BFSG"}, severity="critical"))
    assert any("user_legal_notifications" in s for s in svc.db_pool.conn.ausgefuehrt)
    assert gesendet == []


def test_mit_schalter_geht_die_mail(monkeypatch):
    monkeypatch.setenv("COMPLYO_RECHTSAENDERUNG_MAIL", "1")
    svc, gesendet = _dienst(monkeypatch)
    asyncio.run(svc.process_new_legal_changes())
    assert len(gesendet) == 1
