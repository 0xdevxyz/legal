"""Stufe 1b: Fristen stehen in der richtigen Zeitform (12.12.2026).

Ein Stichtag in der Zukunftsform, der schon verstrichen ist, sagt dem Kunden
das Gegenteil der Wahrheit. "ab <Datum>" stellt fristen_aktuell() an der
Ausgabe selbst um. "bis <Datum>" laesst sich nicht umformen: Ist das Datum
vorbei, muss der Satz sagen, dass die Frist abgelaufen ist.
"""
import re
from datetime import date

from pflichten_katalog import PFLICHTEN, evaluate_pflichten, fristen_aktuell

BIS = re.compile(r"\bbis (\d{4}-\d{2}-\d{2})")
AB = re.compile(r"\b[Aa]b (\d{4}-\d{2}-\d{2})")
JAHR = re.compile(r"\b[Aa]b (20\d{2})\b(?!-)")
VORBEI = re.compile(r"abgelaufen|war bis|verstrichen")


def verstrichene_bis_fristen(heute: date):
    funde = []
    for regel in PFLICHTEN:
        for feld in ("deadline", "todo"):
            for teil in re.split(r"[;.] ", regel.get(feld) or ""):
                for m in BIS.finditer(teil):
                    if date.fromisoformat(m.group(1)) < heute and not VORBEI.search(teil):
                        funde.append(f"{regel['id']}.{feld}: {teil.strip()[:90]}")
    return funde


def test_keine_verstrichene_bis_frist_in_zukunftsform():
    assert not verstrichene_bis_fristen(date.today())


def test_waechter_schlaegt_bei_verstrichener_frist_an(monkeypatch):
    regel = dict(PFLICHTEN[0], id="probe", deadline="Registrierung bis 2026-03-06 beim BSI", todo="")
    import sys
    monkeypatch.setattr(sys.modules[__name__], "PFLICHTEN", [regel])
    assert verstrichene_bis_fristen(date(2026, 12, 12))
    assert not verstrichene_bis_fristen(date(2026, 3, 1))


def test_ab_wird_am_stichtag_zu_seit():
    text = "Versand ab 2027-01-01 bei \u00fcber 800.000 \u20ac, ab 2028-01-01 f\u00fcr alle"
    assert fristen_aktuell(text, date(2026, 12, 31)) == text
    am_tag = fristen_aktuell(text, date(2027, 1, 2))
    assert "seit 2027-01-01" in am_tag and "ab 2028-01-01" in am_tag
    assert fristen_aktuell("Ab 2027-01-12 verboten", date(2027, 1, 12)).startswith("Seit ")


def test_ausgabe_des_katalogs_ohne_verstrichenes_ab(monkeypatch):
    # Kuenstliches Datum 13.01.2027: E-Rechnung und Data Act sind dann Gegenwart.
    import pflichten_katalog

    class Morgen(date):
        @classmethod
        def today(cls):
            return date(2027, 1, 13)

    monkeypatch.setattr(pflichten_katalog, "date", Morgen)
    ergebnis = evaluate_pflichten({"provides_cloud_service": True})
    liste = ergebnis.get("items") or []
    assert liste, f"Katalogausgabe hat eine andere Form: {list(ergebnis)[:6]}"
    for r in liste:
        for feld in ("deadline", "todo", "why"):
            for m in AB.finditer(r[feld] or ""):
                assert date.fromisoformat(m.group(1)) > date(2027, 1, 13), f"{r['id']}.{feld}: {m.group(0)}"


def test_keine_jahreszahl_ohne_tag_in_zukunftsform():
    # "ab 2027" ohne Tag kann niemand automatisch umstellen.
    funde = [f"{r['id']}.{f}" for r in PFLICHTEN for f in ("deadline", "todo") if JAHR.search(r.get(f) or "")]
    assert not funde, funde
