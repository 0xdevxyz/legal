# -*- coding: utf-8 -*-
"""Der Scan nennt den vorhandenen Cookie-Banner, ohne ihn herbeizulesen."""
from compliance_engine.banner_erkennung import erkenne


def test_skriptadresse_cookiebot():
    html = '<script id="Cookiebot" src="https://consent.cookiebot.com/uc.js" data-cbid="x"></script>'
    assert erkenne(html)["name"] == "Cookiebot"


def test_wordpress_plugins_am_pfad():
    faelle = {
        "Borlabs Cookie": '<script src="/wp-content/plugins/borlabs-cookie/assets/javascript/borlabs-cookie.min.js"></script>',
        "Real Cookie Banner": '<script src="https://x.de/wp-content/plugins/real-cookie-banner/public/dist/banner.js"></script>',
        "Complianz": '<link rel="stylesheet" href="/wp-content/plugins/complianz-gdpr/assets/css/cookieblocker.min.css">',
        "Cookie Notice": '<script src="/wp-content/plugins/cookie-notice/js/front.min.js"></script>',
    }
    for name, html in faelle.items():
        assert erkenne(html)["name"] == name, name


def test_netzwerkabruf_reicht_ohne_quelltext():
    assert erkenne("<html></html>", ["https://app.usercentrics.eu/browser-ui/latest/loader.js"])["name"] == "Usercentrics"


def test_kennung_im_dom():
    assert erkenne('<div id="onetrust-banner-sdk" class="otFlat"></div>') == {"name": "OneTrust", "beleg": "kennung"}
    assert erkenne('<div class="klaro we_cookie_consent"></div>')["name"] == "Klaro"


def test_eigener_banner_hat_vorrang():
    html = ('<script src="https://api.complyo.de/api/widgets/cookie-compliance.js"></script>'
            '<script src="/wp-content/plugins/cookie-notice/js/front.min.js"></script>')
    assert erkenne(html)["name"] == "Complyo"


def test_fliesstext_ist_kein_einsatz():
    html = ('<p>Wir vergleichen Cookiebot, Usercentrics und Borlabs Cookie. '
            'Der Klaro Banner und consent.cookiebot.com werden erwähnt.</p>'
            '<a href="/blog/klarofall">Artikel</a><div class="klarofix"></div>')
    assert erkenne(html) is None


def test_nichts_gefunden_und_leere_eingabe():
    assert erkenne("<html><body><h1>Hallo</h1></body></html>") is None
    assert erkenne(None) is None and erkenne("", None) is None


def test_real_cookie_banner_mit_verschleierten_adressen():
    """Live-Fund 11.12.2026 (devowl.io): Skriptadressen sind Hashes, der Name
    steht nur in der eingebetteten Konfiguration, mit JSON-Schrägstrichen."""
    html = ('<script src="/wp-content/a1b2c3/dist/9f8e7d.js"></script>'
            '<script id="x-js-extra">var cfg = {"slug":"real-cookie-banner-pro",'
            '"textDomain":"real-cookie-banner","publicUrl":"https:\\/\\/x.de\\/wp-content'
            '\\/plugins\\/real-cookie-banner-pro\\/public\\/"};</script>')
    assert erkenne(html) == {"name": "Real Cookie Banner", "beleg": "skript"}


def test_ladeschnipsel_im_eingebetteten_skript():
    html = ('<script>(function(d){var s=d.createElement("script");'
            's.src="https://consent.cookiebot.com/uc.js";d.head.appendChild(s);})(document);</script>')
    assert erkenne(html) == {"name": "Cookiebot", "beleg": "skript"}


def test_codebeispiel_ausserhalb_von_skripten_zaehlt_nicht():
    html = '<pre><code>&lt;script src="https://consent.cookiebot.com/uc.js"&gt;</code></pre>'
    assert erkenne(html) is None
