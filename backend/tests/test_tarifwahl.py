# -*- coding: utf-8 -*-
"""Die Tarifauswahl empfiehlt aus Messung und Angaben, nicht immer Pro.

Anlass (11.12.2026): Auswahlhilfe auf der Ergebnisseite. Bewacht wird vor
allem, was sie glaubwürdig macht: sie muss auch Free und Start empfehlen
können, sie erfindet keine BFSG-Pflicht, und sie nennt keine Preise.
"""
import os
import re

import tarifwahl as t
from csrf_middleware import EXEMPT_PATHS

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _m(cookies=0, a11y=0, dsgvo=0, texte=0, anbieter=None):
    return {"bereiche": {"cookies": cookies, "barrierefreiheit": a11y,
                         "dsgvo": dsgvo, "rechtstexte": texte},
            "banner_anbieter": anbieter}


class TestTarif:
    def test_nichts_gewaehlt_nichts_gemessen_ist_free(self):
        e = t.empfehlung({"websites": "eine", "banner": "keiner",
                          "verbraucher_vertrag": False}, _m())
        assert e["tarif"] == t.FREE and e["module"] == []
        assert e["register_pfad"] == "/register?plan=free"

    def test_nur_banner_ist_start_mit_cookie(self):
        e = t.empfehlung({"websites": "eine", "banner": "keiner",
                          "verbraucher_vertrag": False}, _m(cookies=3))
        assert e["tarif"] == t.START and e["module"] == [t.COOKIE]
        assert e["register_pfad"] == "/register?plan=single&module=cookie"

    def test_nur_update_service_ist_start_mit_monitoring(self):
        e = t.empfehlung({"websites": "eine", "banner": "behalten",
                          "verbraucher_vertrag": False, "wuensche": ["updates"]}, _m())
        assert (e["tarif"], e["module"]) == (t.START, [t.UPDATES])
        assert e["register_pfad"].endswith("module=monitoring")

    def test_datenschutz_und_rechtstexte_sind_ein_baustein(self):
        e = t.empfehlung({"websites": "eine", "banner": "behalten",
                          "wuensche": ["datenschutz", "rechtstexte"]}, _m())
        assert (e["tarif"], e["module"]) == (t.START, [t.TEXTE])

    def test_zwei_bausteine_sind_pro_mit_allen_modulen(self):
        e = t.empfehlung({"websites": "eine", "banner": "wechseln",
                          "wuensche": ["datenschutz"]}, _m(cookies=1, anbieter="Cookiebot"))
        assert e["tarif"] == t.PRO and e["module"] == t.ALLE_MODULE
        assert [b["id"] for b in e["bausteine"]] == [t.COOKIE, t.TEXTE]
        assert "Cookiebot" in e["bausteine"][0]["grund"]

    def test_kunden_und_viele_websites_sind_agentur(self):
        for w in ("kunden", "viele"):
            e = t.empfehlung({"websites": w}, _m())
            assert e["tarif"] == t.AGENTUR, w
            assert e["register_pfad"] == "/register?plan=agency"

    def test_mehrere_websites_bekommen_hinweis_statt_agentur(self):
        e = t.empfehlung({"websites": "mehrere", "wuensche": ["updates"]}, _m())
        assert e["tarif"] == t.START
        assert any("Agentur" in h for h in e["hinweise"])


class TestBanner:
    def test_behalten_nimmt_cookie_heraus_und_nennt_offene_befunde(self):
        e = t.empfehlung({"websites": "eine", "banner": "behalten",
                          "wuensche": ["cookie"]}, _m(cookies=4, anbieter="Borlabs Cookie"))
        assert t.COOKIE not in e["module"] and e["tarif"] == t.FREE
        assert any("4 Befunde" in h and "Borlabs Cookie" in h for h in e["hinweise"])

    def test_kein_banner_ohne_befund_erfindet_keinen_bedarf(self):
        e = t.empfehlung({"websites": "eine", "banner": "keiner"}, _m())
        assert t.COOKIE not in e["module"]
        assert any("kein Anlass" in h for h in e["hinweise"])


class TestBfsg:
    def test_kein_vertrag_ist_nicht_angezeigt(self):
        b = t.bfsg_einordnung({"verbraucher_vertrag": False,
                               "beschaeftigte": "50-249", "umsatz": "10-50m"})
        assert b["status"] == t.NICHT_ANGEZEIGT

    def test_kleinstunternehmen_mit_vertrag_bleibt_offen(self):
        b = t.bfsg_einordnung({"verbraucher_vertrag": True,
                               "beschaeftigte": "1-9", "umsatz": "<=2m"})
        assert b["status"] == t.OFFEN and "Kleinstunternehmen" in b["text"]

    def test_groesser_mit_vertrag_greift(self):
        b = t.bfsg_einordnung({"verbraucher_vertrag": True,
                               "beschaeftigte": "10-49", "umsatz": "<=2m"})
        assert b["status"] == t.GREIFT

    def test_fehlende_angaben_sind_offen_nicht_geraten(self):
        assert t.bfsg_einordnung({})["status"] == t.OFFEN
        assert t.bfsg_einordnung({"verbraucher_vertrag": True})["status"] == t.OFFEN

    def test_greift_mit_befunden_setzt_barrierefreiheit(self):
        e = t.empfehlung({"websites": "eine", "banner": "behalten", "verbraucher_vertrag": True,
                          "beschaeftigte": "10-49", "umsatz": "2-10m"}, _m(a11y=7))
        assert e["module"] == [t.A11Y] and e["tarif"] == t.START
        assert "7 Befunde" in e["bausteine"][0]["grund"]

    def test_offen_setzt_barrierefreiheit_nicht_von_selbst(self):
        e = t.empfehlung({"websites": "eine", "banner": "behalten", "verbraucher_vertrag": True,
                          "beschaeftigte": "1-9", "umsatz": "<=2m"}, _m(a11y=7))
        assert t.A11Y not in e["module"]
        assert any("offen" in h for h in e["hinweise"])

    def test_freiwillig_gewaehlt_wird_so_benannt(self):
        e = t.empfehlung({"websites": "eine", "banner": "behalten", "verbraucher_vertrag": False,
                          "wuensche": ["barrierefreiheit"]}, _m(a11y=2))
        assert e["module"] == [t.A11Y]
        assert "freiwillig" in e["bausteine"][0]["grund"]


class TestHaftungslinie:
    def _alle_texte(self):
        texte = []
        for vertrag in (None, True, False):
            for besch, ums in ((None, None), ("1-9", "<=2m"), ("50-249", "10-50m")):
                for banner in (None,) + t.BANNER:
                    for web in t.WEBSITES:
                        e = t.empfehlung(
                            {"websites": web, "banner": banner, "verbraucher_vertrag": vertrag,
                             "beschaeftigte": besch, "umsatz": ums,
                             "wuensche": list(t.WUNSCH_MODUL)},
                            _m(2, 3, 1, 1, "Cookiebot"))
                        texte += e["gruende"] + e["hinweise"] + [b["grund"] for b in e["bausteine"]]
                        texte += [e["bfsg"]["text"], e["bfsg"]["label"], e["grundlage"]]
        return texte

    def test_keine_zustandsbehauptung_und_kein_urteil(self):
        verboten = re.compile(
            r"rechtssicher|abmahnsicher|konform|sie sind nicht betroffen|"
            r"sie brauchen|sie müssen|pflicht erfüllt", re.I)
        for text in self._alle_texte():
            assert not verboten.search(text), text

    def test_keine_preise_im_modul(self):
        for text in self._alle_texte():
            assert "€/Monat" not in text and not re.search(r"\b(29|59|299)\s*€", text), text

    def test_kein_gedankenstrich(self):
        for text in self._alle_texte():
            assert "–" not in text and "—" not in text, text

    def test_unbekannte_eingaben_werden_verworfen(self):
        e = t.empfehlung({"websites": "<script>", "banner": 7, "wuensche": ["x", "updates"],
                          "beschaeftigte": "viele", "verbraucher_vertrag": True},
                         {"bereiche": {"cookies": "abc"}, "banner_anbieter": "A" * 500})
        assert e["module"] == [t.UPDATES] and len(e["banner_anbieter"]) <= 60
        assert e["bfsg"]["status"] == t.OFFEN


class TestRoute:
    def test_oeffentliche_route_ist_von_csrf_ausgenommen(self):
        assert "/api/tarifwahl" in EXEMPT_PATHS

    def test_route_ist_begrenzt_und_speichert_nichts(self):
        quelle = open(os.path.join(BACKEND, "public_routes.py"), encoding="utf-8").read()
        anfang = quelle.index('@public_router.post("/tarifwahl"')
        block = quelle[anfang:quelle.index("class AuftragAntwort", anfang)]
        assert 'rate_limit("tarifwahl"' in block
        assert "db_pool" not in block and "INSERT" not in block

    def test_vorschau_reicht_banner_anbieter_durch(self):
        quelle = open(os.path.join(BACKEND, "public_routes.py"), encoding="utf-8").read()
        assert '"banner_anbieter": (scan_result.get("banner_anbieter") or {}).get("name")' in quelle


class TestTexteUndShop:
    """Seit 11.12.2026: Datenschutz und Impressum eine Angabe, Shop getrennt."""

    def test_texte_allein_ist_start_mit_legal_texts(self):
        e = t.empfehlung({"websites": "eine", "banner": "behalten", "wuensche": ["texte"]}, _m())
        assert e["tarif"] == "single"
        assert e["register_pfad"] == "/register?plan=single&module=legal_texts"
        assert "Datenschutzerklärung und Impressum" in e["bausteine"][0]["grund"]

    def test_texte_und_shop_bleiben_ein_baustein(self):
        e = t.empfehlung({"websites": "eine", "banner": "behalten",
                          "verbraucher_vertrag": True, "wuensche": ["texte", "shop"]}, _m())
        assert e["tarif"] == "single"
        assert [b["id"] for b in e["bausteine"]] == ["legal_texts"]
        assert "Widerrufsbelehrung" in e["bausteine"][0]["grund"]

    def test_shop_ohne_verbrauchervertrag_gibt_hinweis(self):
        e = t.empfehlung({"websites": "eine", "banner": "behalten",
                          "verbraucher_vertrag": False, "wuensche": ["shop"]}, _m())
        assert any("Frage 3" in h for h in e["hinweise"])
