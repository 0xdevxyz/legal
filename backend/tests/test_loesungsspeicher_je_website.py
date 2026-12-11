"""Der Loesungsspeicher ist je Website getrennt.

Gemessen am 11.12.2026: der Loesungstext zu "Bild ohne Alt-Text" auf loqal.io
nannte reinhardt.coffee, weil der Speicher nur nach Befundtext geschluesselt
war. Zwischen zwei Konten waere das die Domain eines fremden Kunden gewesen.
"""
import asyncio
import json

import ai_review_engine as motor
from ai_solution_cache_service import AISolutionCache


class _Speicher:
    """Verhaelt sich wie AISolutionCache, haelt die Zeilen aber im Speicher."""

    def __init__(self):
        self.zeilen = {}
        self.echt = AISolutionCache(db_pool=None)

    async def get_cached_solution(self, category, title, description, use_fuzzy=True):
        fp = self.echt._generate_fingerprint(category, title, description)
        if fp in self.zeilen:
            return {"solution": self.zeilen[fp]["solution"], "match_type": "exact"}
        if use_fuzzy:
            for z in self.zeilen.values():
                if z["category"] == category:  # wie WHERE category = $1
                    return {"solution": z["solution"], "match_type": "fuzzy"}
        return None

    async def store_solution(self, category, title, description, solution, model=""):
        fp = self.echt._generate_fingerprint(category, title, description)
        self.zeilen[fp] = {"category": category, "solution": solution}
        return True


BEFUND = {
    "category": "barrierefreiheit",
    "title": "WCAG 1.1.1: Bild ohne Alt-Text",
    "description": "Dieses Bild hat keinen Alt-Text.",
}


def _lauf(monkeypatch, speicher, url, aufrufe):
    async def ki(prompt, model, max_tokens=0, **_):
        aufrufe.append(url)
        return {"ai_solution": f"Loesung fuer {url}", "steps": ["1", "2", "3"]}

    monkeypatch.setattr(motor, "solution_cache", speicher)
    monkeypatch.setattr(motor, "_call_ai_json", ki)
    return asyncio.run(motor.generate_individual_solution(dict(BEFUND), {"url": url}))


def test_fremde_website_bekommt_keinen_fremden_text(monkeypatch):
    speicher, aufrufe = _Speicher(), []
    erste = _lauf(monkeypatch, speicher, "https://reinhardt.coffee", aufrufe)
    zweite = _lauf(monkeypatch, speicher, "https://loqal.io", aufrufe)
    assert "reinhardt.coffee" in erste["ai_solution"]
    assert "reinhardt.coffee" not in json.dumps(zweite)
    assert "loqal.io" in zweite["ai_solution"]
    assert aufrufe == ["https://reinhardt.coffee", "https://loqal.io"]


def test_gegenprobe_gleiche_website_trifft_den_speicher(monkeypatch):
    speicher, aufrufe = _Speicher(), []
    _lauf(monkeypatch, speicher, "https://loqal.io", aufrufe)
    wieder = _lauf(monkeypatch, speicher, "https://www.loqal.io/preise.html", aufrufe)
    assert "loqal.io" in wieder["ai_solution"]
    assert len(aufrufe) == 1, "zweiter Lauf derselben Website muss aus dem Speicher kommen"


def test_ohne_website_wird_der_speicher_nicht_benutzt(monkeypatch):
    speicher, aufrufe = _Speicher(), []
    _lauf(monkeypatch, speicher, "", aufrufe)
    _lauf(monkeypatch, speicher, "", aufrufe)
    assert speicher.zeilen == {}
    assert len(aufrufe) == 2


def test_kategorie_passt_in_die_spalte():
    k = motor._cache_kategorie("https://" + "a" * 200 + ".de", "x" * 300)
    assert len(k) <= 100
    assert motor._cache_kategorie("loqal.io", "a") == motor._cache_kategorie("https://www.loqal.io/x", "a")
    assert motor._cache_kategorie("loqal.io", "a") != motor._cache_kategorie("reinhardt.coffee", "a")
    assert motor._cache_kategorie("", "a") is None
