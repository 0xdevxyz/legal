"""
Website Crawler für Complyo AI Fix Generation
Extrahiert Struktur und Kontext von Websites für personalisierte Fixes
Mit Caching-Support für bessere Performance und geringere API-Kosten
"""

import aiohttp
from bs4 import BeautifulSoup
from typing import Dict, Any, List, Optional
from urllib.parse import urljoin, urlparse
from datetime import datetime, timedelta
import asyncpg
import json
import re
import logging
import colorsys
from ssrf_protection import validate_url, SSRFError
from compliance_engine.sicherer_abruf import sichere_session

logger = logging.getLogger(__name__)

# Standardpaletten der Plattformen zählen nie als Markenfarbe. WordPress schreibt
# seine zwölf Preset-Farben als --wp--preset--color--* in jede Seite
# (global-styles-inline-css), Elementor seine vier Kit-Standardwerte, und der
# WordPress-Knopf hat #32373c. Als CSS-Variablen bekamen sie die höchste
# Gewichtung und gewannen auf jeder WordPress-Seite: spedition-mahn.de bekam am
# 19.10.2026 cyan-bluish-gray/pale-pink statt ihres Gelbs. Eigene Paletten eines
# Themes (andere Werte, gleiche Variablennamen) bleiben erlaubt, gefiltert wird
# nach Wert.
PLATTFORM_STANDARDFARBEN = frozenset({
    # WordPress-Kernpalette (wp-includes/theme.json); Schwarz und Weiß daraus
    # bleiben erlaubt, sie sind neutral und liefern Text- und Hintergrundfarbe.
    '#abb8c3', '#f78da7', '#cf2e2e', '#ff6900', '#fcb900', '#7bdcb5',
    '#00d084', '#8ed1fc', '#0693e3', '#9b51e0',
    # WordPress-Standardknopf (.wp-element-button)
    '#32373c',
    # Elementor-Kit-Standard (primary, secondary, text, accent)
    '#6ec1e4', '#54595f', '#7a7a7a', '#61ce70',
    # Knoepfe fremder Plattformen (Social-Media, Messenger, Kartendienste): sie
    # stehen auf vielen Seiten neben der Marke und sind nie deren Farbe
    # (panoart360.de: WhatsApp-Gruen #25d366 als Akzent, 22.10.2026).
    '#25d366', '#128c7e', '#075e54',            # WhatsApp
    '#1877f2', '#3b5998', '#4267b2',            # Facebook
    '#e4405f', '#c13584', '#833ab4', '#405de6',  # Instagram
    '#1da1f2', '#0a66c2', '#0077b5',            # X/Twitter, LinkedIn
    '#e60023', '#bd081c', '#0088cc', '#4285f4',  # Pinterest, Telegram, Google
    # Bootstrap 4/5 Grundfarben (primary, success, info, danger, secondary)
    '#007bff', '#0d6efd', '#28a745', '#198754', '#17a2b8', '#0dcaf0',
    '#dc3545', '#6c757d',
})

# Style-Blöcke, die WordPress selbst ausgibt und die keine Kundenfarben tragen.
WP_KERN_STYLE_IDS = frozenset({'global-styles-inline-css', 'classic-theme-styles-inline-css'})


class WebsiteCrawler:
    def __init__(self, timeout: int = 30, db_pool: Optional[asyncpg.Pool] = None):
        self.timeout = timeout
        self.user_agent = 'Mozilla/5.0 (compatible; ComplyoBot/1.0; +https://complyo.de/bot)'
        self.db_pool = db_pool
        self.cache_max_age_hours = 168  # 7 days
    
    async def crawl_website(self, url: str) -> Dict[str, Any]:
        """
        Hauptfunktion: Crawlt Website und extrahiert strukturierte Daten
        
        Args:
            url: URL der zu crawlenden Website
            
        Returns:
            Dict mit Website-Struktur, CMS-Info, Compliance-Status
        """
        try:
            logger.info(f"Crawling website: {url}")

            # SSRF protection — validate URL before any network access
            try:
                url = validate_url(url)
            except SSRFError as e:
                logger.warning(f"SSRF blocked crawl for '{url}': {e}")
                return self._get_fallback_structure(url)

            # Normalisiere URL (validate_url already adds scheme if missing)
            if not url.startswith(('http://', 'https://')):
                url = 'https://' + url
            
            # Fetch HTML
            html_content = await self._fetch_html(url)
            if not html_content:
                return self._get_fallback_structure(url)
            
            # Parse HTML
            soup = BeautifulSoup(html_content, 'lxml')
            
            # Extrahiere alle Informationen
            structure = {
                'url': url,
                'domain': urlparse(url).netloc,
                'cms': self._detect_cms(soup, html_content),
                'structure': self._extract_structure(soup, url),
                'legal_pages': self._find_legal_pages(soup, url),
                'cookies': self._detect_cookies(soup),
                'accessibility': self._check_accessibility(soup),
                'meta_tags': self._extract_meta_tags(soup),
                'scripts': self._extract_scripts(soup),
                'footer': self._extract_footer(soup),
                'navigation': self._extract_navigation(soup),
                'technology_stack': self._detect_technology(soup, html_content),
                'brand_colors': self.extract_brand_colors(soup, html_content)
            }
            
            logger.info(f"✅ Crawling completed for {url}")
            return structure
            
        except Exception as e:
            logger.error(f"❌ Crawling error for {url}: {e}")
            return self._get_fallback_structure(url)
    
    async def _fetch_html(self, url: str) -> Optional[str]:
        """Fetched HTML-Inhalt der Website"""
        try:
            headers = {
                'User-Agent': self.user_agent,
                'Accept': 'text/html,application/xhtml+xml',
                'Accept-Language': 'de-DE,de;q=0.9,en;q=0.8'
            }
            
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            async with sichere_session(timeout=timeout) as session:
                async with session.get(url, headers=headers, allow_redirects=True) as response:
                    if response.status == 200:
                        return await response.text()
                    else:
                        logger.warning(f"HTTP {response.status} for {url}")
                        return None
        except Exception as e:
            logger.error(f"Fetch error: {e}")
            return None
    
    def _detect_cms(self, soup: BeautifulSoup, html: str) -> Dict[str, Any]:
        """Erkennt verwendetes CMS-System (erweitert)"""
        cms_info = {
            'detected': False,
            'type': 'custom',
            'version': None,
            'confidence': 0.0,
            'plugin_available': False,  # Ob Complyo-Plugin verfügbar ist
            'auto_fix_possible': False  # Ob Auto-Fixes möglich sind
        }
        
        # WordPress Detection (verbessert)
        wordpress_indicators = [
            'wp-content' in html,
            'wp-includes' in html,
            'wp-json' in html,
            bool(soup.find('link', rel='https://api.w.org/')),
            bool(soup.find('meta', attrs={'name': 'generator', 'content': re.compile('WordPress')}))
        ]
        
        if sum(wordpress_indicators) >= 2:
            cms_info.update({
                'detected': True,
                'type': 'wordpress',
                'confidence': 0.95,
                'plugin_available': True,
                'auto_fix_possible': True
            })
            
            # Version erkennen
            generator = soup.find('meta', attrs={'name': 'generator'})
            if generator and 'WordPress' in generator.get('content', ''):
                version_match = re.search(r'WordPress (\d+\.\d+(?:\.\d+)?)', generator.get('content', ''))
                if version_match:
                    cms_info['version'] = version_match.group(1)
        
        # Shopify Detection (verbessert)
        shopify_indicators = [
            'cdn.shopify.com' in html,
            'Shopify.theme' in html,
            'shopify-analytics' in html,
            bool(soup.find('meta', property='og:type', content='shopify.product'))
        ]
        
        if sum(shopify_indicators) >= 2:
            cms_info.update({
                'detected': True,
                'type': 'shopify',
                'confidence': 0.95,
                'plugin_available': True,  # Shopify App geplant
                'auto_fix_possible': True
            })
        
        # Wix Detection (verbessert)
        wix_indicators = [
            'wix.com' in html,
            '_wix' in html,
            'static.wixstatic.com' in html,
            bool(soup.find('meta', attrs={'name': 'generator', 'content': re.compile('Wix')}))
        ]
        
        if sum(wix_indicators) >= 2:
            cms_info.update({
                'detected': True,
                'type': 'wix',
                'confidence': 0.9,
                'plugin_available': False,  # Wix ist closed
                'auto_fix_possible': False  # Nur Widget möglich
            })
        
        # Joomla Detection
        joomla_indicators = [
            'Joomla' in html,
            '/components/com_' in html,
            '/templates/' in html and 'joomla' in html.lower(),
            bool(soup.find('meta', attrs={'name': 'generator', 'content': re.compile('Joomla')}))
        ]
        
        if sum(joomla_indicators) >= 2:
            cms_info.update({
                'detected': True,
                'type': 'joomla',
                'confidence': 0.85,
                'plugin_available': False,
                'auto_fix_possible': False
            })
            
        # Drupal Detection
        drupal_indicators = [
            '/sites/default/' in html,
            '/sites/all/' in html,
            'Drupal' in html,
            bool(soup.find('meta', attrs={'name': 'Generator', 'content': re.compile('Drupal')}))
        ]
        
        if sum(drupal_indicators) >= 2:
            cms_info.update({
                'detected': True,
                'type': 'drupal',
                'confidence': 0.85,
                'plugin_available': False,
                'auto_fix_possible': False
            })
        
        # TYPO3 Detection
        if 'typo3' in html.lower() or 'typo3conf' in html:
            cms_info.update({
                'detected': True,
                'type': 'typo3',
                'confidence': 0.8,
                'plugin_available': False,
                'auto_fix_possible': False
            })
        
        # Magento Detection
        magento_indicators = [
            'Mage.' in html,
            '/skin/frontend/' in html,
            '/media/catalog/' in html,
            'magento' in html.lower()
        ]
        
        if sum(magento_indicators) >= 2:
            cms_info.update({
                'detected': True,
                'type': 'magento',
                'confidence': 0.85,
                'plugin_available': False,
                'auto_fix_possible': False
            })
        
        # Squarespace Detection
        if 'squarespace' in html.lower() or 'sqsp.com' in html:
            cms_info.update({
                'detected': True,
                'type': 'squarespace',
                'confidence': 0.9,
                'plugin_available': False,
                'auto_fix_possible': False
            })
        
        # Webflow Detection
        if 'webflow' in html.lower() or 'wf-page' in html:
            cms_info.update({
                'detected': True,
                'type': 'webflow',
                'confidence': 0.9,
                'plugin_available': False,
                'auto_fix_possible': False
            })
        
        return cms_info
    
    def _extract_structure(self, soup: BeautifulSoup, base_url: str) -> Dict[str, Any]:
        """Extrahiert HTML-Struktur der Seite"""
        return {
            'has_header': bool(soup.find(['header', 'div'], class_=re.compile('header', re.I))),
            'has_footer': bool(soup.find(['footer', 'div'], class_=re.compile('footer', re.I))),
            'has_nav': bool(soup.find('nav')),
            'main_content_id': self._find_main_content_id(soup),
            'layout_type': self._detect_layout_type(soup),
            'total_links': len(soup.find_all('a')),
            'total_images': len(soup.find_all('img')),
            'has_forms': bool(soup.find('form'))
        }
    
    def _find_legal_pages(self, soup: BeautifulSoup, base_url: str) -> Dict[str, Optional[str]]:
        """Findet Links zu rechtlichen Seiten (Impressum, Datenschutz, etc.)"""
        legal_pages = {
            'impressum': None,
            'datenschutz': None,
            'agb': None,
            'widerruf': None,
            'cookies': None
        }
        
        # Suche alle Links
        for link in soup.find_all('a', href=True):
            href = link.get('href', '').lower()
            text = link.get_text().lower().strip()
            
            # Impressum
            if any(keyword in href or keyword in text for keyword in ['impressum', 'imprint', 'legal-notice']):
                legal_pages['impressum'] = urljoin(base_url, link['href'])
            
            # Datenschutz
            elif any(keyword in href or keyword in text for keyword in ['datenschutz', 'privacy', 'dsgvo', 'gdpr']):
                legal_pages['datenschutz'] = urljoin(base_url, link['href'])
            
            # AGB
            elif any(keyword in href or keyword in text for keyword in ['agb', 'terms', 'conditions', 'nutzungsbedingungen']):
                legal_pages['agb'] = urljoin(base_url, link['href'])
            
            # Widerruf
            elif any(keyword in href or keyword in text for keyword in ['widerruf', 'cancellation', 'withdrawal']):
                legal_pages['widerruf'] = urljoin(base_url, link['href'])
            
            # Cookie-Richtlinie
            elif any(keyword in href or keyword in text for keyword in ['cookie', 'cookies']):
                legal_pages['cookies'] = urljoin(base_url, link['href'])
        
        return legal_pages
    
    def _detect_cookies(self, soup: BeautifulSoup) -> Dict[str, Any]:
        """Detektiert Cookie-Banner und Cookie-Nutzung"""
        return {
            'has_cookie_banner': self._has_cookie_banner(soup),
            'cookie_scripts': self._find_cookie_scripts(soup),
            'tracking_detected': self._detect_tracking(soup)
        }
    
    def _has_cookie_banner(self, soup: BeautifulSoup) -> bool:
        """Prüft ob Cookie-Banner vorhanden"""
        cookie_indicators = [
            soup.find(id=re.compile('cookie', re.I)),
            soup.find(class_=re.compile('cookie', re.I)),
            soup.find(string=re.compile('cookie', re.I))
        ]
        return any(cookie_indicators)
    
    def _find_cookie_scripts(self, soup: BeautifulSoup) -> List[str]:
        """Findet Cookie-relevante Scripts"""
        cookie_scripts = []
        for script in soup.find_all('script', src=True):
            src = script['src'].lower()
            if any(keyword in src for keyword in ['cookie', 'consent', 'gdpr', 'cookiebot', 'onetrust']):
                cookie_scripts.append(script['src'])
        return cookie_scripts
    
    def _detect_tracking(self, soup: BeautifulSoup) -> Dict[str, bool]:
        """Erkennt verwendete Tracking-Dienste"""
        html_str = str(soup).lower()
        return {
            'google_analytics': 'google-analytics.com' in html_str or 'gtag' in html_str or 'ga(' in html_str,
            'google_tag_manager': 'googletagmanager.com' in html_str,
            'facebook_pixel': 'facebook.net' in html_str or 'fbq(' in html_str,
            'matomo': 'matomo' in html_str or 'piwik' in html_str,
            'hotjar': 'hotjar.com' in html_str
        }
    
    def _check_accessibility(self, soup: BeautifulSoup) -> Dict[str, Any]:
        """Prüft grundlegende Barrierefreiheits-Features"""
        images = soup.find_all('img')
        images_with_alt = sum(1 for img in images if img.get('alt'))
        
        return {
            'has_lang_attribute': bool(soup.html and soup.html.get('lang')),
            'images_with_alt': images_with_alt,
            'images_without_alt': len(images) - images_with_alt,
            'alt_text_coverage': (images_with_alt / len(images) * 100) if images else 100,
            'has_skip_links': bool(soup.find('a', href='#main') or soup.find('a', href='#content')),
            'has_aria_labels': bool(soup.find(attrs={'aria-label': True})),
            'heading_structure': self._check_heading_structure(soup)
        }
    
    def _check_heading_structure(self, soup: BeautifulSoup) -> Dict[str, int]:
        """Prüft Überschriften-Hierarchie"""
        return {
            'h1_count': len(soup.find_all('h1')),
            'h2_count': len(soup.find_all('h2')),
            'h3_count': len(soup.find_all('h3')),
            'h4_count': len(soup.find_all('h4'))
        }
    
    def _extract_meta_tags(self, soup: BeautifulSoup) -> Dict[str, Optional[str]]:
        """Extrahiert wichtige Meta-Tags"""
        meta_tags = {
            'title': soup.title.string if soup.title else None,
            'description': None,
            'charset': None,
            'viewport': None,
            'robots': None
        }
        
        for meta in soup.find_all('meta'):
            name = meta.get('name', '').lower()
            property_attr = meta.get('property', '').lower()
            content = meta.get('content', '')
            
            if name == 'description' or property_attr == 'og:description':
                meta_tags['description'] = content
            elif meta.get('charset'):
                meta_tags['charset'] = meta.get('charset')
            elif name == 'viewport':
                meta_tags['viewport'] = content
            elif name == 'robots':
                meta_tags['robots'] = content
        
        return meta_tags
    
    def _extract_scripts(self, soup: BeautifulSoup) -> Dict[str, List[str]]:
        """Extrahiert verwendete Scripts"""
        external_scripts = []
        inline_scripts_count = 0
        
        for script in soup.find_all('script'):
            if script.get('src'):
                external_scripts.append(script['src'])
            else:
                inline_scripts_count += 1
        
        return {
            'external': external_scripts[:20],  # Limit für Performance
            'inline_count': inline_scripts_count
        }
    
    def _extract_footer(self, soup: BeautifulSoup) -> Dict[str, Any]:
        """Extrahiert Footer-Informationen"""
        footer = soup.find(['footer', 'div'], class_=re.compile('footer', re.I))
        
        if footer:
            links = [a.get_text().strip() for a in footer.find_all('a') if a.get_text().strip()]
            return {
                'exists': True,
                'has_legal_links': any(keyword in ' '.join(links).lower() for keyword in ['impressum', 'datenschutz', 'agb']),
                'link_count': len(links),
                'links': links[:15]  # Erste 15 Links
            }
        
        return {'exists': False}
    
    def _extract_navigation(self, soup: BeautifulSoup) -> Dict[str, Any]:
        """Extrahiert Navigation-Struktur"""
        nav = soup.find('nav')
        
        if nav:
            links = [a.get_text().strip() for a in nav.find_all('a') if a.get_text().strip()]
            return {
                'exists': True,
                'type': 'nav_element',
                'link_count': len(links),
                'links': links
            }
        
        return {'exists': False}
    
    def _detect_technology(self, soup: BeautifulSoup, html: str) -> Dict[str, bool]:
        """Erkennt verwendete Technologien"""
        return {
            'jquery': 'jquery' in html.lower(),
            'react': '_react' in html.lower() or 'react' in html.lower(),
            'vue': 'vue.js' in html.lower() or '__vue__' in html.lower(),
            'bootstrap': 'bootstrap' in html.lower(),
            'tailwind': 'tailwind' in html.lower(),
            'nextjs': '__next' in html.lower() or '_next' in html.lower()
        }
    
    def _find_main_content_id(self, soup: BeautifulSoup) -> Optional[str]:
        """Findet ID des Haupt-Content-Bereichs"""
        main = soup.find(['main', 'div'], id=re.compile('main|content', re.I))
        if main and main.get('id'):
            return main.get('id')
        return None
    
    def _detect_layout_type(self, soup: BeautifulSoup) -> str:
        """Erkennt Layout-Typ der Seite"""
        # Vereinfachte Erkennung
        if soup.find('aside') or soup.find('div', class_=re.compile('sidebar', re.I)):
            return 'sidebar'
        return 'single-column'
    
    def extract_brand_colors(self, soup: BeautifulSoup, html: str) -> Dict[str, Any]:
        """
        Extrahiert dominante Markenfarben der Website aus CSS-Variablen,
        Inline-Styles und häufig verwendeten Farbwerten als Banner-Vorschlag.
        
        Returns:
            Dict mit primary_color, accent_color, text_color, bg_color
            sowie raw_candidates (alle gefundenen Farben nach Häufigkeit sortiert)
        """
        hex_pattern = re.compile(r'#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b')
        rgb_pattern = re.compile(r'rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)')
        css_var_color_pattern = re.compile(
            r'--[a-zA-Z0-9_-]*(?:color|primary|accent|brand|main|highlight)[a-zA-Z0-9_-]*\s*:\s*(#[0-9a-fA-F]{3,6}|rgb\([^)]+\))',
            re.IGNORECASE
        )

        color_freq: Dict[str, int] = {}

        def _normalize_hex(h: str) -> str:
            h = h.lstrip('#')
            if len(h) == 3:
                h = ''.join(c * 2 for c in h)
            return '#' + h.lower()

        def _rgb_to_hex(r: int, g: int, b: int) -> str:
            return '#{:02x}{:02x}{:02x}'.format(r, g, b)

        def _register(color: str, weight: int = 1) -> None:
            if color in PLATTFORM_STANDARDFARBEN:
                return
            color_freq[color] = color_freq.get(color, 0) + weight

        NEAR_WHITE = {'#ffffff', '#fefefe', '#fdfdfd', '#f9f9f9', '#f8f8f8', '#f5f5f5', '#f0f0f0', '#eeeeee'}
        NEAR_BLACK = {'#000000', '#010101', '#111111', '#1a1a1a', '#222222', '#333333'}

        def _is_neutral(color: str) -> bool:
            c = color.lower()
            if c in NEAR_WHITE or c in NEAR_BLACK:
                return True
            try:
                r = int(c[1:3], 16)
                g = int(c[3:5], 16)
                b = int(c[5:7], 16)
                h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
                return s < 0.12
            except Exception:
                return False

        # 1. CSS-Variablen (höchste Gewichtung — Entwickler definieren dort Markenfarben)
        for match in css_var_color_pattern.finditer(html):
            val = match.group(1).strip()
            if val.startswith('#'):
                _register(_normalize_hex(val), weight=5)
            else:
                rgb_m = rgb_pattern.match(val)
                if rgb_m:
                    _register(_rgb_to_hex(int(rgb_m.group(1)), int(rgb_m.group(2)), int(rgb_m.group(3))), weight=5)

        # 2. Inline-Styles an semantisch relevanten Tags
        semantic_tags = soup.find_all(['header', 'nav', 'button', 'a', 'h1', 'h2'])
        for tag in semantic_tags[:200]:
            style = tag.get('style', '')
            for h in hex_pattern.findall(style):
                _register(_normalize_hex(h), weight=3)
            for rgb_m in rgb_pattern.finditer(style):
                _register(_rgb_to_hex(int(rgb_m.group(1)), int(rgb_m.group(2)), int(rgb_m.group(3))), weight=3)

        # 2b. Eigene <style>-Blöcke der Seite (Theme-Customizer, wp-custom-css,
        #     handgeschriebenes CSS): bei klassischen WordPress-Themes stehen die
        #     Kundenfarben genau dort. WordPress-Kernblöcke (Presets, Emoji,
        #     Bildgrößen) bleiben außen vor.
        for style_tag in soup.find_all('style'):
            style_id = (style_tag.get('id') or '').strip()
            if style_id in WP_KERN_STYLE_IDS:
                continue
            if style_id.startswith('wp-') and style_id != 'wp-custom-css':
                continue
            css_text = style_tag.string or style_tag.get_text() or ''
            # Nur bunte Farben: Text- und Hintergrundwahl (Neutralfarben) bleibt
            # wie bisher, sonst kippt ein Theme mit viel Grau den Banner auf #eeeeee.
            for h in hex_pattern.findall(css_text):
                farbe = _normalize_hex(h)
                if not _is_neutral(farbe):
                    _register(farbe, weight=3)
            for rgb_m in rgb_pattern.finditer(css_text):
                farbe = _rgb_to_hex(int(rgb_m.group(1)), int(rgb_m.group(2)), int(rgb_m.group(3)))
                if not _is_neutral(farbe):
                    _register(farbe, weight=3)

        # 3. Alle Hex-Farben im HTML (niedrigste Gewichtung)
        for h in hex_pattern.findall(html):
            _register(_normalize_hex(h), weight=1)

        # Sortiert nach Häufigkeit, Neutralfarben herausgefiltert
        chromatic = sorted(
            [(c, f) for c, f in color_freq.items() if not _is_neutral(c)],
            key=lambda x: x[1],
            reverse=True
        )
        chromatic_colors = [c for c, _ in chromatic]

        # Fallback-Defaults
        default_primary = '#7c3aed'
        default_accent = '#8b5cf6'
        default_text = '#333333'
        default_bg = '#ffffff'

        primary = chromatic_colors[0] if len(chromatic_colors) > 0 else default_primary
        accent = chromatic_colors[1] if len(chromatic_colors) > 1 else default_accent

        # Helle Hintergrundfarbe aus Near-White-Kandidaten
        bg_candidates = sorted(
            [(c, f) for c, f in color_freq.items() if c.lower() in NEAR_WHITE],
            key=lambda x: x[1],
            reverse=True
        )
        bg = bg_candidates[0][0] if bg_candidates else default_bg

        # Dunkle Textfarbe aus Near-Black-Kandidaten
        text_candidates = sorted(
            [(c, f) for c, f in color_freq.items() if c.lower() in NEAR_BLACK],
            key=lambda x: x[1],
            reverse=True
        )
        text = text_candidates[0][0] if text_candidates else default_text

        return {
            'primary_color': primary,
            'accent_color': accent,
            'text_color': text,
            'bg_color': bg,
            'raw_candidates': chromatic_colors[:10],
            'scraped': len(chromatic_colors) > 0
        }

    def _get_fallback_structure(self, url: str) -> Dict[str, Any]:
        """Fallback-Struktur wenn Crawling fehlschlägt"""
        return {
            'url': url,
            'domain': urlparse(url).netloc,
            'crawl_failed': True,
            'cms': {'detected': False, 'type': 'unknown'},
            'structure': {},
            'legal_pages': {},
            'cookies': {},
            'accessibility': {},
            'meta_tags': {},
            'scripts': {},
            'footer': {},
            'navigation': {},
            'technology_stack': {}
        }
    
    async def get_cached_structure(self, url: str) -> Optional[Dict[str, Any]]:
        """
        Holt gecachte Website-Struktur aus DB (wenn frisch genug)
        
        Returns:
            Gecachte Struktur oder None
        """
        if not self.db_pool:
            return None
        
        try:
            async with self.db_pool.acquire() as conn:
                cache = await conn.fetchrow(
                    """
                    SELECT structure_data, crawled_at
                    FROM website_structures
                    WHERE url = $1
                      AND is_stale = FALSE
                      AND crawled_at >= $2
                    ORDER BY crawled_at DESC
                    LIMIT 1
                    """,
                    url,
                    datetime.now() - timedelta(hours=self.cache_max_age_hours)
                )
                
                if cache:
                    age_hours = (datetime.now() - cache['crawled_at']).total_seconds() / 3600
                    logger.info(f"✅ Cache hit for {url} (age: {age_hours:.1f}h)")
                    return json.loads(cache['structure_data']) if isinstance(cache['structure_data'], str) else cache['structure_data']
                else:
                    logger.info(f"ℹ️ Cache miss for {url}")
                    return None
        except Exception as e:
            logger.error(f"Cache retrieval error: {e}")
            return None
    
    async def save_structure_to_cache(
        self, 
        url: str, 
        structure: Dict[str, Any],
        website_id: Optional[int] = None
    ) -> bool:
        """
        Speichert Website-Struktur in DB-Cache
        
        Args:
            url: Website URL
            structure: Crawler-Daten
            website_id: Optional tracked_websites ID
        
        Returns:
            True bei Erfolg, False bei Fehler
        """
        if not self.db_pool:
            return False
        
        try:
            cms_info = structure.get('cms', {})
            legal_pages = structure.get('legal_pages', {})
            tracking = structure.get('cookies', {}).get('tracking_detected', {})
            accessibility = structure.get('accessibility', {})
            tech_stack = structure.get('technology_stack', {})
            
            async with self.db_pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO website_structures (
                        website_id, url, structure_data, cms_type, cms_version, cms_confidence,
                        has_legal_pages, tracking_services, accessibility_score, technology_stack,
                        crawled_at, is_stale
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
                    ON CONFLICT (website_id)
                    DO UPDATE SET
                        structure_data = EXCLUDED.structure_data,
                        cms_type = EXCLUDED.cms_type,
                        cms_version = EXCLUDED.cms_version,
                        cms_confidence = EXCLUDED.cms_confidence,
                        has_legal_pages = EXCLUDED.has_legal_pages,
                        tracking_services = EXCLUDED.tracking_services,
                        accessibility_score = EXCLUDED.accessibility_score,
                        technology_stack = EXCLUDED.technology_stack,
                        crawled_at = EXCLUDED.crawled_at,
                        is_stale = FALSE,
                        updated_at = CURRENT_TIMESTAMP
                    """,
                    website_id,
                    url,
                    json.dumps(structure),
                    cms_info.get('type'),
                    cms_info.get('version'),
                    cms_info.get('confidence', 0.0),
                    json.dumps(legal_pages),
                    json.dumps(tracking),
                    int(accessibility.get('alt_text_coverage', 0)),
                    json.dumps(tech_stack),
                    datetime.now(),
                    False
                )
                logger.info(f"✅ Cached structure for {url}")
                return True
        except Exception as e:
            logger.error(f"Cache save error: {e}")
            return False

# Utility-Funktion für einfachen Zugriff
async def crawl_website(url: str, db_pool: Optional[asyncpg.Pool] = None, use_cache: bool = True) -> Dict[str, Any]:
    """
    Convenience-Funktion für schnellen Website-Crawl mit optionalem Caching
    
    Args:
        url: Website URL
        db_pool: Optional Database Pool für Caching
        use_cache: Nutze Cache wenn verfügbar (default: True)
    """
    crawler = WebsiteCrawler(db_pool=db_pool)
    
    # Versuche Cache wenn aktiviert
    if use_cache and db_pool:
        cached = await crawler.get_cached_structure(url)
        if cached:
            return cached
    
    # Crawl und cache
    structure = await crawler.crawl_website(url)
    if db_pool and not structure.get('crawl_failed'):
        await crawler.save_structure_to_cache(url, structure)
    
    return structure

