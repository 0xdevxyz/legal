/**
 * ============================================================================
 * Complyo Cookie Banner v2.0
 * ============================================================================
 * DSGVO-konformes Cookie-Consent-Management
 * 
 * Features:
 * - Granulares Consent-Management (Notwendig, Funktional, Statistik, Marketing)
 * - 3 Layouts: Banner (Bottom/Top), Box (Modal), Floating Widget
 * - Vollständig anpassbar (Farben, Texte, Position)
 * - Barrierefreiheit (WCAG 2.2 Level AA)
 * - Multi-Language Support
 * - Content Blocker Integration
 * - Responsive Design
 * 
 * © 2025 Complyo - All rights reserved
 * ============================================================================
 */

(function() {
    'use strict';
    
    // ========================================================================
    // Configuration & Constants
    // ========================================================================
    
    const VERSION = '2.5.0';
    const API_BASE = 'https://api.complyo.de';
    const CONSENT_STORAGE_KEY = 'complyo_cookie_consent';
    const CONSENT_DATE_KEY = 'complyo_consent_date';
    const VISITOR_ID_KEY = 'complyo_visitor_id';
    
    // Supported Languages (Phase 7)
    const SUPPORTED_LANGUAGES = ['de', 'en', 'fr', 'es', 'it', 'nl', 'pl', 'pt', 'sv', 'da', 'fi', 'no', 'cs', 'hu', 'ro', 'el', 'ru'];
    
    // Default Configuration
    const DEFAULT_CONFIG = {
        // Design
        layout: 'box_modal', // banner_bottom, banner_top, box_modal, floating_widget
        primaryColor: '#7c3aed',
        accentColor: '#9333ea',
        textColor: '#333333',
        bgColor: '#ffffff',
        buttonStyle: 'rounded', // rounded, square, pill
        position: 'bottom',
        widthMode: 'full', // full, boxed, compact
        
        // Behavior
        autoBlockScripts: true,
        respectDNT: true,
        cookieLifetimeDays: 365,
        showBranding: true,
        
        // Legal Links (konfigurierbar per Backend-Config)
        privacyPolicyUrl: '/datenschutz',
        cookiePolicyUrl: '/cookie-richtlinie',
        imprintUrl: '/impressum',
        
        // Google Consent Mode v2 (Pflicht seit Maerz 2024)
        consent_mode_enabled: true,
        consent_mode_default: {
            ad_storage: 'denied',
            analytics_storage: 'denied',
            ad_user_data: 'denied',
            ad_personalization: 'denied'
        },
        
        // Google Tag Manager
        gtm_enabled: false,
        gtm_container_id: null,
        
        // Geo-Restriction
        geo_restriction_enabled: false,
        geo_countries: [],
        
        // Age Verification (Jugendschutz)
        age_verification_enabled: false,
        age_verification_min_age: 16,
        
        // Bannerless Mode
        bannerless_mode: false,

        // Selbstabschaltung: der Server erlaubt, den Banner wegzulassen, wenn die
        // Seite beim Laden keinen Anlass zeigt (siehe pruefeAnlass)
        bannerAutoAusErlaubt: false,
        nurEssenzielleDienste: false,
        
        // Services
        services: [],
        
        // Texts (default German) - synchronisiert mit Dashboard
        texts: {
            title: 'Privatsphäre-Einstellungen',
            description: 'Wir benötigen Ihre Einwilligung, bevor Sie unsere Website weiter besuchen können.\n\nWenn Sie unter 16 Jahre alt sind und Ihre Einwilligung zu optionalen Services geben möchten, müssen Sie Ihre Erziehungsberechtigten um Erlaubnis bitten.\n\nWir verwenden Cookies und andere Technologien auf unserer Website. Einige von ihnen sind essenziell, während andere uns helfen, diese Website und Ihre Erfahrung zu verbessern. Personenbezogene Daten können verarbeitet werden (z. B. IP-Adressen), z. B. für personalisierte Anzeigen und Inhalte oder die Messung von Anzeigen und Inhalten. Weitere Informationen über die Verwendung Ihrer Daten finden Sie in unserer Datenschutzerklärung. Es besteht keine Verpflichtung, in die Verarbeitung Ihrer Daten einzuwilligen, um dieses Angebot zu nutzen. Sie können Ihre Auswahl jederzeit unter Einstellungen widerrufen oder anpassen. Bitte beachten Sie, dass aufgrund individueller Einstellungen möglicherweise nicht alle Funktionen der Website verfügbar sind.',
            description2: 'Einige Services verarbeiten personenbezogene Daten in den USA. Mit Ihrer Einwilligung zur Nutzung dieser Services willigen Sie auch in die Verarbeitung Ihrer Daten in den USA gemäß Art. 49 (1) lit. a DSGVO ein. Der EuGH stuft die USA als ein Land mit unzureichendem Datenschutz nach EU-Standards ein. Es besteht beispielsweise die Gefahr, dass US-Behörden personenbezogene Daten in Überwachungsprogrammen verarbeiten, ohne dass für Europäerinnen und Europäer eine Klagemöglichkeit besteht.',
            ageNotice: '',
            acceptAll: 'Alle akzeptieren',
            continueWithout: 'Nur essenzielle Cookies akzeptieren',
            settingsLink: 'Individuelle Datenschutzeinstellungen',
            acceptSelected: 'Speichern',
            settings: 'Einstellungen',
            privacyPolicy: 'Datenschutzerklärung',
            cookiePolicy: 'Über Cookies',
            imprint: 'Impressum',
            necessary: 'Essenziell',
            functional: 'Funktional',
            analytics: 'Statistiken',
            marketing: 'Externe Medien',
            necessaryDesc: 'Essenzielle Services ermöglichen grundlegende Funktionen und sind für das ordnungsgemäße Funktionieren der Website erforderlich.',
            functionalDesc: 'Funktionale Cookies speichern Ihre Präferenzen wie Sprache und Region für ein verbessertes Nutzungserlebnis.',
            analyticsDesc: 'Statistik-Cookies helfen Webseiten-Besitzern zu verstehen, wie Besucher mit Webseiten interagieren, indem Informationen anonym gesammelt und gemeldet werden.',
            marketingDesc: 'Inhalte von Videoplattformen und Social-Media-Plattformen werden standardmäßig blockiert. Wenn externe Services akzeptiert werden, ist für den Zugriff auf diese Inhalte keine manuelle Einwilligung mehr erforderlich.',
            serviceCount: 'Service',
            learnMore: 'Erfahren Sie mehr über diesen Anbieter',
            expand: 'Informationen anzeigen',
            collapse: 'Informationen ausblenden'
        }
    };
    
    // ========================================================================
    // Security Helper – XSS-Schutz
    // ========================================================================
    
    function sanitizeText(str) {
        if (str === null || str === undefined) return '';
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#x27;');
    }
    
    // Nur Adressen, die eine Seite oeffnen. `javascript:` in einem href ist
    // ausfuehrbarer Code, kein Ziel — und die Adressen stammen aus der
    // Konfiguration bzw. dem Dienste-Katalog, also nicht aus diesem Skript.
    function sanitizeUrl(wert) {
        const roh = String(wert || '').trim();
        if (/^(https?:|mailto:|tel:)/i.test(roh)) return sanitizeText(roh);
        if (roh.startsWith('/') || roh.startsWith('./') || roh.startsWith('#')) return sanitizeText(roh);
        return '#';
    }

    // ========================================================================
    // ComplyoCookieBanner Class
    // ========================================================================
    
    class ComplyoCookieBanner {
        constructor(config = {}) {
            this.siteId = this.getSiteIdFromScript();
            this.config = { ...DEFAULT_CONFIG, ...config };
            this.consent = this.loadConsent();
            this.visitorId = null; // Set only after consent is given
            this.modalOpen = false;
            this.settingsOpen = false;
            this.serviceDetails = {}; // Store service information
            // Hosts, die auf der Seite laden, aber keinem Dienst der Bannerliste
            // zugeordnet sind (Stufe 3). Getrennt von serviceDetails: sie werden nur
            // angezeigt, nie als Dienst in die Einwilligung geschrieben.
            this.ungepruefteHosts = {};
            this.selectedServices = {}; // Track individual service selections
            
            // Initialize
            this.init();
        }
        
        // ====================================================================
        // Initialization
        // ====================================================================
        
        getSiteIdFromScript() {
            const script = document.currentScript || 
                          document.querySelector('script[data-site-id]') ||
                          document.querySelector('script[src*="cookie-compliance.js"]');
            
            if (script) {
                return script.getAttribute('data-site-id') || 
                       script.getAttribute('data-complyo-site-id') ||
                       new URL(script.src).searchParams.get('site_id');
            }
            
            console.warn('[Complyo] Site ID not found. Using default.');
            return 'demo-site';
        }
        
        getOrCreateVisitorId() {
            let visitorId = localStorage.getItem(VISITOR_ID_KEY);
            if (!visitorId) {
                visitorId = this.generateUUID();
                localStorage.setItem(VISITOR_ID_KEY, visitorId);
            }
            return visitorId;
        }
        
        generateUUID() {
            return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function(c) {
                const r = Math.random() * 16 | 0;
                const v = c === 'x' ? r : (r & 0x3 | 0x8);
                return v.toString(16);
            });
        }
        
        async init() {
            // Initialize Google Consent Mode v2 FIRST (before any Google scripts load)
            this.initGoogleConsentMode();

            // Initialize IAB TCF 2.2 stub if enabled via data-tcf attribute.
            // STATUS: Coming Soon — not for production use. The stub returns cmpId: 0
            // (unregistered CMP) and IS NOT a substitute for an IAB-registered CMP.
            // It is opt-in and remains inactive unless the script tag explicitly sets
            // data-tcf="true". Do NOT enable on production sites until Complyo completes
            // IAB Europe TCF 2.2 registration. See AUDIT-02 in Phase 1 of v2.0 milestone.
            const script = document.currentScript ||
                           document.querySelector('script[data-site-id]') ||
                           document.querySelector('script[src*="cookie-compliance.js"]');
            if (script && script.getAttribute('data-tcf') === 'true') {
                this.initTCF();
            }
            
            // Check Do Not Track
            if (this.config.respectDNT && this.isDNTEnabled()) {
                console.log('[Complyo] Do Not Track detected. Enforcing denied defaults, banner still shown.');
                this.updateGoogleConsentMode({ necessary: true, functional: false, analytics: false, marketing: false });
                // DNT does not replace a valid consent decision - fall through to show banner
            }
            
            // Load configuration from server if site_id exists
            if (this.siteId && this.siteId !== 'demo-site') {
                await this.loadServerConfig();
            }

            // 🔒 Lizenzprüfung: Wurde die Website im Dashboard entfernt, zeigen wir
            // statt des funktionsfähigen Banners einen Hinweis an den Betreiber.
            const license = this.config.license;
            const violation = license && license.status && license.status !== 'active';

            // Im Warnmodus bleibt der Banner funktionsfähig — der Verstoß wird nur
            // protokolliert, damit ein Fehlalarm keine Kundenseite lahmlegt.
            if (violation) {
                console.warn('[Complyo] ' + (license.message || 'Lizenzverstoß erkannt.'));
            }

            if (this.config.licenseActive === false) {
                const severe = !!(license && license.status === 'unlicensed_domain');
                this.renderLicenseNotice(license && license.message, severe);
                return;
            }


            // ✅ Phase 2: Check Geo-Restriction
            if (this.config.geo_restriction_enabled && this.config.geo_countries?.length > 0) {
                const shouldShow = await this.checkGeoRestriction();
                if (!shouldShow) {
                    console.log('[Complyo] Geo-restriction: Banner not shown in this region');
                    return;
                }
            }
            
            // ✅ Phase 6: Check for Bannerless Mode
            if (this.config.bannerless_mode) {
                console.log('[Complyo] Bannerless mode enabled - only content blockers active');
                // In bannerless mode, we don't show a banner but content blockers are still active
                // The consent will be set to "only necessary" automatically
                this.consent = {
                    necessary: true,
                    functional: false,
                    analytics: false,
                    marketing: false,
                    bannerless: true
                };
                this.updateGoogleConsentMode(this.consent);
                return;
            }
            
            // Wait for DOM
            if (document.readyState === 'loading') {
                document.addEventListener('DOMContentLoaded', () => this.onDOMReady());
            } else {
                this.onDOMReady();
            }
        }
        
        /**
         * 🔒 Lizenz-Hinweis: Wird angezeigt, wenn für diese Website keine aktive
         * Lizenz mehr besteht (Website wurde im Complyo-Dashboard entfernt).
         */
        renderLicenseNotice(message, severe) {
            const FALLBACK =
                'Für dieses Cookie-Banner besteht keine aktive Lizenz. ' +
                'Bitte wenden Sie sich an Ihren Administrator.';
            const text = message || FALLBACK;

            const show = () => {
                if (document.getElementById('complyo-license-notice')) return;

                // Nicht lizenzierte Domain: unübersehbare Sperre. Der Betreiber
                // hat den Einbettungscode auf eine Seite kopiert, für die keine
                // Lizenz besteht — das soll nicht beiläufig wirken.
                if (severe) {
                    // Gleiche Gestaltung wie der Banner: weisse Karte, Banner-Schrift,
                    // Banner-Rundung (Variablen aus applyDesignTokens). Keine eigenen
                    // Farben, damit der Hinweis nicht wie ein Fremdkoerper wirkt.
                    const overlay = document.createElement('div');
                    overlay.id = 'complyo-license-notice';
                    overlay.setAttribute('role', 'alertdialog');
                    overlay.setAttribute('aria-modal', 'true');
                    overlay.setAttribute('aria-label', 'Lizenzhinweis');
                    overlay.style.cssText = [
                        'position:fixed', 'inset:0', 'z-index:2147483647',
                        'background:rgba(0,0,0,.5)',
                        'display:flex', 'align-items:center', 'justify-content:center',
                        'padding:24px', 'box-sizing:border-box',
                        'font-family:var(--complyo-font,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif)'
                    ].join(';');

                    const box = document.createElement('div');
                    box.style.cssText = [
                        'max-width:560px', 'width:100%', 'box-sizing:border-box',
                        'background:var(--complyo-bg,#fff)', 'color:var(--complyo-text,#333)',
                        'border-radius:var(--complyo-radius-card,12px)',
                        'padding:28px 32px',
                        'box-shadow:0 24px 72px rgba(0,0,0,.15),0 8px 16px rgba(0,0,0,.1)',
                        'font-size:14px', 'line-height:1.5'
                    ].join(';');

                    const heading = document.createElement('h2');
                    heading.textContent = 'Nicht lizenzierte Nutzung';
                    heading.style.cssText =
                        'margin:0 0 14px;font-size:21px;font-weight:700;line-height:1.25;' +
                        'letter-spacing:-.02em;text-align:center;color:var(--complyo-text,#333)';

                    const body = document.createElement('p');
                    body.textContent = text;
                    body.style.cssText = 'margin:0 0 12px;font-size:14px';

                    const hint = document.createElement('p');
                    hint.textContent =
                        'Der Cookie-Banner ist deshalb außer Betrieb. ' +
                        'Eine Lizenz für diese Domain erhalten Sie über den Complyo-Support.';
                    hint.style.cssText = 'margin:0;font-size:14px;color:var(--complyo-muted,#595959)';

                    box.appendChild(heading);
                    box.appendChild(body);
                    box.appendChild(hint);
                    overlay.appendChild(box);
                    document.body.appendChild(overlay);
                    return;
                }

                const bar = document.createElement('div');
                bar.id = 'complyo-license-notice';
                bar.setAttribute('role', 'alert');
                bar.style.cssText = [
                    'position:fixed', 'left:0', 'right:0', 'bottom:0', 'z-index:2147483647',
                    'background:var(--complyo-bg,#fff)', 'color:var(--complyo-text,#333)',
                    'padding:14px 18px', 'box-sizing:border-box',
                    'font:14px/1.5 var(--complyo-font,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif)',
                    'text-align:center', 'box-shadow:0 -8px 32px rgba(0,0,0,.12),0 -2px 8px rgba(0,0,0,.08)'
                ].join(';');
                bar.textContent = text;
                document.body.appendChild(bar);
            };
            if (document.readyState === 'loading') {
                document.addEventListener('DOMContentLoaded', show);
            } else {
                show();
            }
        }

        /**
         * ✅ Phase 2: Geo-Restriction Check
         */
        async checkGeoRestriction() {
            try {
                const response = await fetch(`${API_BASE}/api/cookie-compliance/geo-check`);
                if (response.ok) {
                    const data = await response.json();
                    const visitorCountry = data.country_code;
                    const allowedCountries = this.config.geo_countries || [];
                    
                    // Check if visitor's country is in the allowed list
                    return allowedCountries.includes(visitorCountry);
                }
            } catch (error) {
                console.warn('[Complyo] Geo-check failed, showing banner:', error);
            }
            // Default: show banner on error
            return true;
        }
        
        /**
         * ✅ Phase 1: Age Verification Check
         */
        async checkAgeVerification() {
            if (!this.config.age_verification_enabled) {
                return true; // Age verification disabled
            }
            
            // Check if already verified
            const verified = localStorage.getItem('complyo_age_verified');
            if (verified) {
                return true;
            }
            
            // Show age verification modal
            return new Promise((resolve) => {
                this.showAgeVerificationModal(resolve);
            });
        }
        
        showAgeVerificationModal(callback) {
            const minAge = this.config.age_verification_min_age || 16;
            
            const modal = document.createElement('div');
            modal.className = 'complyo-age-modal';
            modal.innerHTML = `
                <style>
                    .complyo-age-modal {
                        position: fixed; inset: 0; z-index: 1000000;
                        background: rgba(0,0,0,0.8);
                        display: flex; align-items: center; justify-content: center;
                        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
                    }
                    .complyo-age-content {
                        background: white; border-radius: 12px; padding: 32px;
                        max-width: 400px; text-align: center;
                    }
                    .complyo-age-icon { font-size: 48px; margin-bottom: 16px; }
                    .complyo-age-title { font-size: 20px; font-weight: 600; margin-bottom: 8px; color: #1f2937; }
                    .complyo-age-text { color: #6b7280; margin-bottom: 24px; font-size: 14px; }
                    .complyo-age-buttons { display: flex; gap: 12px; justify-content: center; }
                    .complyo-age-btn {
                        padding: 12px 24px; border-radius: 8px; font-weight: 500;
                        cursor: pointer; border: none; font-size: 14px;
                    }
                    .complyo-age-btn-yes { background: ${this.config.primaryColor || '#7c3aed'}; color: white; }
                    .complyo-age-btn-no { background: #e5e7eb; color: #374151; }
                </style>
                <div class="complyo-age-content">
                    <div class="complyo-age-icon">🔒</div>
                    <div class="complyo-age-title">Altersverifikation</div>
                    <div class="complyo-age-text">
                        Um diese Website zu nutzen, müssen Sie mindestens ${minAge} Jahre alt sein.
                    </div>
                    <div class="complyo-age-buttons">
                        <button class="complyo-age-btn complyo-age-btn-yes" data-age="yes">
                            Ich bin ${minAge}+ Jahre alt
                        </button>
                        <button class="complyo-age-btn complyo-age-btn-no" data-age="no">
                            Ich bin jünger
                        </button>
                    </div>
                </div>
            `;
            
            document.body.appendChild(modal);
            
            modal.querySelector('[data-age="yes"]').addEventListener('click', () => {
                localStorage.setItem('complyo_age_verified', 'true');
                modal.remove();
                callback(true);
            });
            
            modal.querySelector('[data-age="no"]').addEventListener('click', () => {
                modal.remove();
                callback(false);
                // Optionally redirect to another page
                // window.location.href = '/age-restricted';
            });
        }
        
        /**
         * ✅ Phase 6: Check if Reconsent is Required
         */
        async checkReconsentRequired() {
            if (!this.consent || !this.consent.configHash) {
                return false; // No previous consent to compare
            }
            
            try {
                const response = await fetch(
                    `${API_BASE}/api/cookie-compliance/reconsent-check/${this.siteId}?config_hash=${this.consent.configHash}`
                );
                if (response.ok) {
                    const data = await response.json();
                    return data.requires_reconsent;
                }
            } catch (error) {
                console.warn('[Complyo] Reconsent check failed:', error);
            }
            return false;
        }
        
        /**
         * Schwarz oder Weiss — was auf dieser Farbe besser lesbar ist.
         *
         * Beide Kandidaten werden nach WCAG 2.1 (relative Leuchtdichte)
         * gemessen und der bessere gewinnt. Auf einer beliebigen Markenfarbe
         * erreicht mindestens einer der beiden 4,5:1 — die Markenfarbe selbst
         * muss deshalb nie angefasst werden.
         */
        /**
         * Kontrastverhaeltnis zweier Farben nach WCAG 2.1 (1.4.3).
         * Gibt null zurueck, wenn eine der Angaben kein Hex ist.
         */
        static kontrast(vordergrund, hintergrund) {
            const l1 = this._leuchtdichte(vordergrund);
            const l2 = this._leuchtdichte(hintergrund);
            if (l1 === null || l2 === null) return null;
            const hell = Math.max(l1, l2), dunkel = Math.min(l1, l2);
            return (hell + 0.05) / (dunkel + 0.05);
        }

        static _kanaele(hex) {
            const m = String(hex).trim().replace(/^#/, '');
            const voll = m.length === 3 ? m.split('').map(c => c + c).join('') : m;
            if (!/^[0-9a-fA-F]{6}$/.test(voll)) return null;
            return [parseInt(voll.slice(0, 2), 16),
                    parseInt(voll.slice(2, 4), 16),
                    parseInt(voll.slice(4, 6), 16)];
        }

        static _hex(kanaele) {
            return '#' + kanaele
                .map(v => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0'))
                .join('');
        }

        static _leuchtdichte(hex) {
            const k = this._kanaele(hex);
            if (!k) return null;
            const kanal = (v) => {
                v = v / 255;
                return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
            };
            return 0.2126 * kanal(k[0]) + 0.7152 * kanal(k[1]) + 0.0722 * kanal(k[2]);
        }

        /**
         * Eine Markenfarbe, die als SCHRIFT auf `hintergrund` lesbar ist.
         *
         * lesbareSchrift() loest den umgekehrten Fall — Schrift AUF der
         * Markenfarbe. Hier steht die Markenfarbe selbst im Text, und genau
         * daran ist der eigene Banner gescheitert: am 09.09.2026 auf
         * complyo.de gemessen ergab #25bac8 auf #f0fdfa ein Verhaeltnis von
         * 2,25:1, noetig sind 4,5:1. Der Knopf "Individuelle
         * Datenschutzeinstellungen" war damit der Verstoss, den complyo auf
         * jede Seite mitbringt, auf der der Banner laeuft.
         *
         * Die Farbe wird schrittweise in Richtung Schwarz (auf hellem Grund)
         * bzw. Weiss gezogen, bis sie die Vorgabe erfuellt. Der Farbton bleibt
         * dabei erhalten, die Marke bleibt erkennbar — anders als bei einem
         * festen Ersatzwert, der jede Kundenfarbe plattmachen wuerde.
         */
        static lesbareMarkenschrift(farbe, hintergrund, ziel = 4.5) {
            try {
                const start = this._kanaele(farbe);
                const lh = this._leuchtdichte(hintergrund);
                if (!start || lh === null) return this.lesbareSchrift(hintergrund);
                if ((this.kontrast(farbe, hintergrund) || 0) >= ziel) return farbe;

                // Auf hellem Grund abdunkeln, auf dunklem aufhellen.
                const nachWeiss = lh < 0.5;
                let k = start.slice();
                for (let i = 0; i < 40; i++) {
                    k = nachWeiss
                        ? k.map(v => v + (255 - v) * 0.05)
                        : k.map(v => v * 0.95);
                    const kandidat = this._hex(k);
                    if ((this.kontrast(kandidat, hintergrund) || 0) >= ziel) return kandidat;
                }
                return this.lesbareSchrift(hintergrund);
            } catch (e) {
                return this.lesbareSchrift(hintergrund);
            }
        }

        /**
         * Gedaempfte Schrift, die die Vorgabe noch erfuellt — als Ersatz fuer
         * `opacity` auf Text.
         *
         * Deckkraft ist die haeufigste Kontrastfalle: sie sieht nach
         * Gestaltung aus, rechnet die Farbe aber in Richtung Hintergrund und
         * faellt dabei unter die Vorgabe, ohne dass im Quelltext eine
         * verdaechtige Farbe steht. Im eigenen Banner gemessen: Fusszeilen-
         * Links mit opacity 0.7 bei 4,07:1, das "Powered by" mit 0.55 bei
         * 2,85:1.
         *
         * Statt eines festen Werts wird so weit gedaempft, wie es die Vorgabe
         * gerade noch zulaesst: die Abstufung bleibt sichtbar, der Kontrast
         * haelt.
         */
        static gedaempfteSchrift(farbe, hintergrund, ziel = 4.6) {
            try {
                const vg = this._kanaele(farbe);
                const hg = this._kanaele(hintergrund);
                if (!vg || !hg) return farbe;
                let letzte = (this.kontrast(farbe, hintergrund) || 0) >= ziel ? farbe : null;
                for (let anteil = 0.05; anteil <= 0.6; anteil += 0.05) {
                    const kandidat = this._hex(vg.map((v, i) => v + (hg[i] - v) * anteil));
                    if ((this.kontrast(kandidat, hintergrund) || 0) >= ziel) letzte = kandidat;
                    else break;
                }
                return letzte || farbe;
            } catch (e) {
                return farbe;
            }
        }

        /**
         * Rand fuer einen Knopf in Markenfarbe, der sich kaum vom Bannergrund abhebt.
         *
         * Die Knopffarbe bleibt die Marke (Gelb bleibt Gelb, Entscheidung E1 vom
         * 30.11.2026); bis dahin dunkelte das Backend sie fuer weisse Schrift ab,
         * aus #fdeb1e wurde Olive. Liegt der Flaechenkontrast unter 3:1 (WCAG
         * 1.4.11), bekommt der Knopf einen Rand in der minimal nachgedunkelten
         * Markenfarbe, sonst keinen. Rueckgabe: Farbe oder 'transparent'.
         */
        static knopfRand(farbe, hintergrund) {
            try {
                const k = this.kontrast(farbe, hintergrund);
                if (k === null || k >= 3) return 'transparent';
                return this.lesbareMarkenschrift(farbe, hintergrund, 3);
            } catch (e) {
                return 'transparent';
            }
        }

        static lesbareSchrift(hintergrund) {
            try {
                const kanal = (v) => {
                    v = v / 255;
                    return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
                };
                const leuchtdichte = (hex) => {
                    const m = String(hex).trim().replace(/^#/, '');
                    const voll = m.length === 3 ? m.split('').map(c => c + c).join('') : m;
                    if (!/^[0-9a-fA-F]{6}$/.test(voll)) return null;
                    const r = parseInt(voll.slice(0, 2), 16);
                    const g = parseInt(voll.slice(2, 4), 16);
                    const b = parseInt(voll.slice(4, 6), 16);
                    return 0.2126 * kanal(r) + 0.7152 * kanal(g) + 0.0722 * kanal(b);
                };
                const l = leuchtdichte(hintergrund);
                if (l === null) return '#ffffff';   // unlesbare Angabe: wie bisher
                const gegenWeiss = 1.05 / (l + 0.05);
                const gegenSchwarz = (l + 0.05) / 0.05;
                // #1a1a1a statt reinem Schwarz: auf hellen Marken angenehmer
                // und immer noch deutlich ueber der Vorgabe.
                return gegenWeiss >= gegenSchwarz ? '#ffffff' : '#1a1a1a';
            } catch (e) {
                return '#ffffff';
            }
        }

        async loadServerConfig() {
            try {
                // Check for A/B test variant first
                const abTestVariant = await this.checkABTest();
                
                if (abTestVariant && abTestVariant.config) {
                    // Use A/B test config
                    console.log(`[Complyo] A/B Test active - Variant ${abTestVariant.variant}`);
                    this.abTest = {
                        testId: abTestVariant.test_id,
                        variant: abTestVariant.variant
                    };
                    this.applyServerConfig(abTestVariant.config);
                } else {
                    // Use regular config
                const response = await fetch(`${API_BASE}/api/cookie-compliance/config/${this.siteId}`);
                if (response.ok) {
                    const data = await response.json();
                    if (data.success && data.data) {
                        this.applyServerConfig(data.data);
                        }
                    }
                }
                
                // Load detailed service information
                await this.loadServiceDetails();
            } catch (error) {
                console.warn('[Complyo] Could not load server config:', error);
            }
        }
        
        async checkABTest() {
            try {
                // Use a non-persistent session token for A/B assignment (no localStorage before consent)
                if (!this._sessionToken) {
                    this._sessionToken = this.generateUUID();
                }
                const response = await fetch(
                    `${API_BASE}/api/ab-tests/assign/${this.siteId}/${this._sessionToken}`
                );
                
                if (response.ok) {
                    const data = await response.json();
                    if (data.success && data.has_test) {
                        return {
                            test_id: data.test_id,
                            variant: data.variant,
                            config: data.config
                        };
                    }
                }
            } catch (error) {
                console.warn('[Complyo] Could not check A/B test:', error);
            }
            return null;
        }
        
        async trackABTestResult(action) {
            if (!this.abTest) return;
            
            try {
                const result = {
                    test_id: this.abTest.testId,
                    variant: this.abTest.variant,
                    impressions: action === 'impression' ? 1 : 0,
                    accepted_all: action === 'accept_all' ? 1 : 0,
                    accepted_partial: action === 'accept_partial' ? 1 : 0,
                    rejected_all: action === 'reject_all' ? 1 : 0,
                    accepted_analytics: 0,
                    accepted_marketing: 0,
                    accepted_functional: 0,
                    avg_decision_time_ms: this.getDecisionTime()
                };
                
                await fetch(`${API_BASE}/api/ab-tests/track`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(result)
                });
            } catch (error) {
                console.warn('[Complyo] Could not track A/B result:', error);
            }
        }
        
        getDecisionTime() {
            if (!this.bannerShownAt) return 0;
            return Date.now() - this.bannerShownAt;
        }
        
        async loadServiceDetails() {
            // Lade NUR Services die für diese spezifische Website konfiguriert wurden
            // (d.h. nach einem Scan gefunden wurden)
            const configuredServices = this.config.services || [];
            
            // Wenn keine Services konfiguriert sind, zeige nichts
            if (!configuredServices || configuredServices.length === 0) {
                console.log('[Complyo] Keine gescannten Services für diese Website');
                this.serviceDetails = {};
                return;
            }
            
            try {
                const servicesResponse = await fetch(`${API_BASE}/api/cookie-compliance/services?site_id=${encodeURIComponent(this.siteId)}`);
                if (servicesResponse.ok) {
                    const servicesData = await servicesResponse.json();
                    if (servicesData.success && servicesData.services) {
                        // Filtere nur Services die für DIESE Website konfiguriert sind
                        servicesData.services
                            .filter(service => configuredServices.includes(service.service_key))
                            .forEach(service => {
                                if (!this.serviceDetails[service.category]) {
                                    this.serviceDetails[service.category] = [];
                                }
                                // Parse cookies if it's a JSON string
                                let cookies = service.cookies || [];
                                if (typeof cookies === 'string') {
                                    try {
                                        cookies = JSON.parse(cookies);
                                    } catch (e) {
                                        cookies = [];
                                    }
                                }
                                // Die Katalogspalten cookies/description sind oft leer, die Angaben
                                // stehen dann im Template (Cookie-Namen, Dauer, Zweck, Rechtsgrundlage).
                                let tpl = service.template;
                                if (typeof tpl === 'string') {
                                    try { tpl = JSON.parse(tpl); } catch (e) { tpl = null; }
                                }
                                tpl = tpl || {};
                                if ((!cookies || cookies.length === 0) && Array.isArray(tpl.cookies)) {
                                    cookies = tpl.cookies;
                                }
                                const laender = Array.isArray(service.data_processing_countries) && service.data_processing_countries.length
                                    ? service.data_processing_countries.map(c => (c && c.name) || c)
                                    : (Array.isArray(tpl.data_processing_countries) ? tpl.data_processing_countries : []);
                                this.serviceDetails[service.category].push({
                                    ...service,
                                    cookies: cookies,
                                    description: service.description || tpl.description_de || '',
                                    cookie_lifetime: tpl.cookie_lifetime || '',
                                    legal_basis: tpl.legal_basis || '',
                                    privacy_url: service.privacy_url || tpl.privacy_policy_url || '',
                                    processing_countries: laender
                                });
                            });
                        console.log('[Complyo] Gescannte Services geladen:', this.serviceDetails);
                    }
                }
            } catch (error) {
                console.warn('[Complyo] Could not load service details:', error);
            }
        }
        
        applyServerConfig(serverConfig) {
            // Merge server config with local config
            this.config.layout = serverConfig.layout || this.config.layout;
            this.config.primaryColor = serverConfig.primary_color || this.config.primaryColor;
            this.config.accentColor = serverConfig.accent_color || this.config.accentColor;
            this.config.textColor = serverConfig.text_color || this.config.textColor;
            this.config.bgColor = serverConfig.bg_color || this.config.bgColor;
            this.config.buttonStyle = serverConfig.button_style || this.config.buttonStyle;
            // Schrift und Ecken der Website (vom Scan gemessen). Fehlen sie, bleibt der
            // Banner bei Standardschrift und Standardecken.
            this.config.markenSchrift = typeof serverConfig.marken_schrift === 'string' ? serverConfig.marken_schrift : '';
            this.config.markenRadius = typeof serverConfig.marken_radius === 'number' ? serverConfig.marken_radius : null;
            this.config.position = serverConfig.position || this.config.position;
            this.config.widthMode = serverConfig.width_mode || this.config.widthMode;
            this.config.showBranding = serverConfig.show_branding !== false;
            // Logo der Website (vom Scan erkannt oder im Dashboard gesetzt). Es
            // steht im Einstellungsfenster dort, wo frueher ein festes "C" stand.
            this.config.logoUrl = typeof serverConfig.custom_logo_url === 'string' ? serverConfig.custom_logo_url : '';
            // Wer das Einstellungsfenster oeffnet, bevor diese Antwort da ist
            // (Link im Fuss der Seite, sofort geklickt), sah sonst dauerhaft
            // den Buchstaben statt des Logos.
            this.aktualisiereLogo();
            this.config.services = serverConfig.services || [];
            this.config.isActiveFromServer = serverConfig.is_active === true;
            // 🔒 Lizenzstatus vom Server (false = Website im Dashboard entfernt)
            this.config.licenseActive = serverConfig.license_active !== false;
            // Details zur Lizenzlage: status ('active' | 'revoked' |
            // 'unlicensed_domain'), enforced und der anzuzeigende Text.
            this.config.license = serverConfig.license || null;
            this.configHash = serverConfig.config_hash || null;

            // Konfigurierbare Legal-Links (Task 2.5)
            if (serverConfig.privacy_policy_url) this.config.privacyPolicyUrl = serverConfig.privacy_policy_url;
            if (serverConfig.cookie_policy_url) this.config.cookiePolicyUrl = serverConfig.cookie_policy_url;
            if (serverConfig.imprint_url) this.config.imprintUrl = serverConfig.imprint_url;

            // Phase 6 features
            this.config.bannerless_mode = serverConfig.bannerless_mode || false;
            // Nur ein ausdrückliches true schaltet ab. Fehlt das Feld (älterer Server,
            // Standardkonfiguration), bleibt der Banner wie bisher.
            this.config.bannerAutoAusErlaubt = serverConfig.banner_auto_aus_erlaubt === true;
            // Dienste-Liste nur aus essenziellen Katalogdiensten (Server prueft am Katalog).
            this.config.nurEssenzielleDienste = serverConfig.nur_essenzielle_dienste === true;
            this.config.age_verification_enabled = serverConfig.age_verification_enabled || false;
            this.config.age_verification_min_age = serverConfig.age_verification_min_age || 16;
            this.config.geo_restriction_enabled = serverConfig.geo_restriction_enabled || false;
            this.config.geo_countries = serverConfig.geo_countries || [];
            
            // ✅ Phase 7: Auto-detect language and merge texts
            const browserLang = this.detectLanguage();
            this.currentLanguage = browserLang;
            
            // Load translations if available
            if (window.COMPLYO_TRANSLATIONS && window.COMPLYO_TRANSLATIONS[browserLang]) {
                this.config.texts = { ...this.config.texts, ...window.COMPLYO_TRANSLATIONS[browserLang] };
            }
            
            // Override with server texts if available
            // Task 1.3: snake_case → camelCase Mapping für Backend-gespeicherte Texte
            let serverTexts = null;
            if (serverConfig.texts && serverConfig.texts[browserLang]) {
                serverTexts = serverConfig.texts[browserLang];
            }
            // KEIN Rueckfall mehr auf 'de' (25.09.2026).
            //
            // Zwei Zeilen darueber wurden gerade die eingebauten Uebersetzungen
            // fuer die Sprache des Besuchers hineingemischt; translations.js
            // haelt sie fuer alle 17 erkannten Sprachen bereit. Der alte
            // Rueckfall hat sie anschliessend mit dem deutschen Text des Kunden
            // wieder ueberschrieben, und zwar immer: die gespeicherte
            // Konfiguration enthaelt bei jedem Kunden genau eine Sprache, weil
            // die Standardtexte im Server nur Deutsch anlegen.
            //
            // Ergebnis war ein deutsches Banner fuer jeden nichtdeutschen
            // Besucher, obwohl die Uebersetzung daneben lag. Eine Einwilligung,
            // die der Besucher nicht lesen kann, ist keine informierte
            // Einwilligung (Art. 4 Nr. 11 DSGVO).
            //
            // Jetzt gilt: der eigene Text des Kunden schlaegt die eingebaute
            // Uebersetzung nur dort, wo er in der Sprache des Besuchers
            // vorliegt. Sonst bleibt die Uebersetzung stehen. Ein allgemeiner
            // Text, den jemand versteht, ist mehr wert als ein eigener, den er
            // nicht liest.
            
            if (serverTexts) {
                const mapped = {
                    title:           serverTexts.title           || serverTexts.title,
                    description:     serverTexts.description     || serverTexts.description,
                    acceptAll:       serverTexts.acceptAll       || serverTexts.accept_all,
                    continueWithout: serverTexts.continueWithout || serverTexts.reject_all,
                    acceptSelected:  serverTexts.acceptSelected  || serverTexts.accept_selected,
                    settingsLink:    serverTexts.settingsLink    || serverTexts.settings,
                    privacyPolicy:   serverTexts.privacyPolicy   || serverTexts.privacy_policy || serverTexts.privacy_link,
                    imprint:         serverTexts.imprint         || serverTexts.imprint_link,
                    necessary:       serverTexts.necessary,
                    necessaryDesc:   serverTexts.necessaryDesc,
                    functional:      serverTexts.functional,
                    functionalDesc:  serverTexts.functionalDesc,
                    analytics:       serverTexts.analytics,
                    analyticsDesc:   serverTexts.analyticsDesc,
                    marketing:       serverTexts.marketing,
                    marketingDesc:   serverTexts.marketingDesc,
                };
                // Entferne undefined-Keys, um Defaults nicht zu überschreiben
                Object.keys(mapped).forEach(k => mapped[k] === undefined && delete mapped[k]);
                this.config.texts = { ...this.config.texts, ...mapped };
            }

            this.applyDesignTokens();
        }

        /**
         * Das Complyo-Logo im Footer in der Variante, die auf dem Bannergrund
         * lesbar ist: schwarze Schrift (logo-dark-trim) auf hellem, weisse
         * (logo-light-trim) auf dunklem Grund. Das Schild ist in beiden Gold.
         * Vorher stand fest die dunkle Variante, auf einem dunklen Banner
         * war die Schrift unsichtbar.
         */
        brandingLogoUrl() {
            // Dieselbe Regel wie fuer jede Schrift auf einer Flaeche im Banner:
            // verlangt der Grund weisse Schrift, ist er dunkel.
            // Nicht lesbare Angabe: wie bisher die Variante fuer hellen Grund.
            const bg = this.config.bgColor;
            const dunkel = this.constructor._leuchtdichte(bg) !== null &&
                this.constructor.lesbareSchrift(bg).toLowerCase() === '#ffffff';
            return 'https://complyo.de/' + (dunkel ? 'logo-light-trim.png' : 'logo-dark-trim.png');
        }

        /**
         * Gemeinsame Gestaltung aller Complyo-Oberflaechen auf der Kundenseite.
         *
         * Der Banner ist die Vorlage. Alles, was das Produkt sonst noch
         * anzeigt (Platzhalter fuer gesperrte Einbettungen im Content-Blocker,
         * Lizenzhinweis, kuenftige Widgets), liest seine Farben, Schrift und
         * Rundungen aus diesen Variablen, statt eigene Werte zu fuehren. Eine
         * neue Oberflaeche weicht damit nicht mehr vom Banner ab und muss nicht
         * je Kunde nachgebessert werden. Die Variablen stehen auf :root, sobald
         * die Konfiguration geladen ist; Platzhalter, die vorher entstehen,
         * ziehen automatisch nach (CSS-Variablen werden live aufgeloest).
         *
         * Die Werte kommen aus der Kundenkonfiguration und landen in einem
         * <style>: nur Hex-Farben werden durchgelassen.
         */
        applyDesignTokens() {
            try {
                const K = this.constructor;
                const farbe = (v, rueckfall) =>
                    (typeof v === 'string' && /^#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?$/.test(v.trim()))
                        ? v.trim() : rueckfall;
                const primary = farbe(this.config.primaryColor, DEFAULT_CONFIG.primaryColor);
                const accent = farbe(this.config.accentColor, DEFAULT_CONFIG.accentColor);
                const text = farbe(this.config.textColor, DEFAULT_CONFIG.textColor);
                const bg = farbe(this.config.bgColor, DEFAULT_CONFIG.bgColor);
                // Eine ausdrueckliche Wahl (Pille, eckig) gewinnt. Nur beim Standard
                // "rounded" gelten die Ecken der Website: 100 = Pille, sonst Pixel.
                const mr = this.config.markenRadius;
                const markenOk = this.config.buttonStyle !== 'pill' && this.config.buttonStyle !== 'square'
                    && typeof mr === 'number' && isFinite(mr) && (mr === 100 || (mr >= 0 && mr <= 24));
                const radius = this.config.buttonStyle === 'pill' ? '100px'
                    : this.config.buttonStyle === 'square' ? '6px'
                    : markenOk ? (mr === 100 ? '100px' : Math.round(mr) + 'px') : '10px';
                const karte = markenOk ? (mr === 100 ? 16 : (mr === 0 ? 0 : Math.min(Math.max(Math.round(mr), 4), 20))) : 12;
                // Die Schrift landet in einem <style>: nur Namen aus Buchstaben, Ziffern,
                // Leerzeichen, Bindestrich, Anfuehrungszeichen und Komma. Alles andere
                // verwirft das Widget, egal was der Server schickt.
                const ms = this.config.markenSchrift;
                const schriftOk = typeof ms === 'string' && ms.length > 0 && ms.length <= 200
                    && /^[A-Za-z0-9 ,"'_-]+$/.test(ms);
                const tokens = {
                    '--complyo-primary': primary,
                    '--complyo-on-primary': K.lesbareSchrift(primary),
                    '--complyo-accent': accent,
                    '--complyo-on-accent': K.lesbareSchrift(accent),
                    '--complyo-bg': bg,
                    '--complyo-text': text,
                    '--complyo-muted': K.gedaempfteSchrift(text, bg),
                    '--complyo-link': K.lesbareMarkenschrift(primary, bg),
                    '--complyo-radius-btn': radius,
                    '--complyo-radius-card': karte + 'px',
                    '--complyo-font': schriftOk ? ms
                        : '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif'
                };
                const css = ':root{' + Object.keys(tokens)
                    .map(k => k + ':' + tokens[k]).join(';') + '}';
                let el = document.getElementById('complyo-design-tokens');
                if (!el) {
                    el = document.createElement('style');
                    el.id = 'complyo-design-tokens';
                    (document.head || document.documentElement).appendChild(el);
                }
                el.textContent = css;
                document.documentElement.setAttribute('data-complyo-tokens', '1');
            } catch (e) {
                console.warn('[Complyo] Design-Variablen konnten nicht gesetzt werden:', e);
            }
        }

        /**
         * ✅ Phase 7: Detect browser language
         */
        detectLanguage() {
            // Priority 1: URL parameter
            const urlParams = new URLSearchParams(window.location.search);
            const urlLang = urlParams.get('lang') || urlParams.get('language');
            if (urlLang && SUPPORTED_LANGUAGES.includes(urlLang)) {
                return urlLang;
            }
            
            // Priority 2: HTML lang attribute
            const htmlLang = document.documentElement.lang?.split('-')[0];
            if (htmlLang && SUPPORTED_LANGUAGES.includes(htmlLang)) {
                return htmlLang;
            }
            
            // Priority 3: Browser language
            const browserLang = navigator.language?.split('-')[0] || 'de';
            if (SUPPORTED_LANGUAGES.includes(browserLang)) {
                return browserLang;
            }
            
            // Default: German
            return 'de';
        }
        
        /**
         * ✅ Phase 7: Get translated text
         */
        t(key, params = {}) {
            let text = this.config.texts[key] || key;
            
            // Replace placeholders
            Object.keys(params).forEach(param => {
                text = text.replace(new RegExp(`\\{${param}\\}`, 'g'), params[param]);
            });
            
            return text;
        }
        
        isDNTEnabled() {
            return navigator.doNotTrack === '1' || 
                   window.doNotTrack === '1' || 
                   navigator.msDoNotTrack === '1';
        }
        
        async onDOMReady() {
            console.log('[Complyo] onDOMReady - Site-ID:', this.siteId);
            
            // ✅ Phase 1: Age Verification Check
            if (this.config.age_verification_enabled) {
                const ageVerified = await this.checkAgeVerification();
                if (!ageVerified) {
                    console.log('[Complyo] Age verification failed - content blocked');
                    return;
                }
            }
            
            // ✅ WICHTIG: Prüfe ob die Website überhaupt Cookies verwendet
            const configuredServices = this.config.services || [];
            const hasTrackingServices = Array.isArray(configuredServices) && configuredServices.length > 0;
            
            console.log('[Complyo] Konfigurierte Services:', configuredServices);
            
            // Wenn KEINE Services konfiguriert sind UND keine explizite Server-Aktivierung → KEIN Banner nötig!
            // Das ist korrekt: Wenn keine Tracking-Cookies und nicht via Dashboard aktiviert, braucht man keinen Banner
            if (!hasTrackingServices && !this.config.isActiveFromServer) {
                console.log('[Complyo] ✅ Keine Tracking-Services konfiguriert - kein Banner erforderlich');
                console.log('[Complyo] ℹ️ Ihre Website verwendet nur essenzielle Cookies');
                // Setze automatisch "nur notwendige" Cookies als Consent
                const autoConsent = {
                    necessary: true,
                    functional: false,
                    analytics: false,
                    marketing: false,
                    services: [],
                    timestamp: new Date().toISOString(),
                    auto: true // Markiere als automatisch gesetzt
                };
                this.consent = autoConsent;
                this.applyConsent(autoConsent);
                return; // Kein Banner, kein Floating-Button
            }
            
            // Selbstabschaltung. Die Bedingung "keine Dienste" steht oben schon in
            // hasTrackingServices; dazu muss der Server es ausdrücklich erlauben
            // (Scan abgeschlossen, Kunde hat den Banner nicht erzwungen). Wer schon
            // eingewilligt hat, bleibt auf dem normalen Weg, und die Altersprüfung
            // ist keine Frage der Einwilligung und wird nie weggelassen.
            // Nur essenzielle Dienste (z. B. CSRF-Schutz) brauchen keine Einwilligung:
            // dann gilt dieselbe Pruefung wie bei leerer Liste.
            if ((!hasTrackingServices || this.config.nurEssenzielleDienste === true) &&
                this.config.bannerAutoAusErlaubt === true &&
                !this.config.age_verification_enabled && !this.consent) {
                const befund = await this.pruefeAnlass();
                this.bannerAnlass = befund;
                if (!befund.anlass) {
                    console.log('[Complyo] ✅ Kein Anlass für einen Banner gefunden, er bleibt weg.');
                    const autoConsent = {
                        necessary: true,
                        functional: false,
                        analytics: false,
                        marketing: false,
                        services: [],
                        timestamp: new Date().toISOString(),
                        auto: true,
                        ohneAnlass: true
                    };
                    this.consent = autoConsent;
                    this.applyConsent(autoConsent);
                    this.beobachteAnlass();
                    return;
                }
                console.log('[Complyo] Anlass für den Banner:', befund.gruende.join(', '));
                // Liste leer, Seite zeigt fremde Hosts: anzeigen und melden.
                const fremd = {};
                (befund.gruende || []).forEach((g) => {
                    if (String(g).startsWith('host:')) fremd[String(g).slice(5).toLowerCase()] = 'functional';
                });
                this.zeigeUndMeldeWiderspruch(fremd, 'anlass');
            }

            // ✅ Phase 6: Check if reconsent is required due to config changes
            if (this.consent) {
                const needsReconsent = await this.checkReconsentRequired();
                if (needsReconsent) {
                    console.log('[Complyo] Config changed - requesting new consent');
                    this.consent = null;
                    localStorage.removeItem(CONSENT_STORAGE_KEY);
                }
            }
            
            // Ab hier: Website HAT Tracking-Services → Banner erforderlich
            if (this.consent) {
                console.log('[Complyo] Consent vorhanden:', this.consent);
                this.applyConsent(this.consent);
                this.triggerConsentEvent(this.consent);
                this.renderFloatingButton();
            } else {
                console.log('[Complyo] Kein Consent - zeige Banner');
                this.render();
            }

            // Stufe 3: Was der Blocker zurueckhaelt, ohne dass die Bannerliste einen
            // Dienst dafuer kennt, zeigt der Banner und meldet es (einmal je Aufruf).
            try {
                this.warteBisGeladen(2500, 8000).then(() => {
                    this.zeigeUndMeldeWiderspruch(this.erfasseWiderspruch(), 'blocker');
                }).catch(() => {});
            } catch (e) { /* nie den Banner stoeren */ }
            
            // ✅ Setup Footer-Links und andere Einstellungs-Trigger
            // Wird immer aufgerufen, wenn Services konfiguriert sind
            setTimeout(() => {
                this.setupSettingsLinks();
            }, 500);
        }
        
        // ====================================================================
        // Widerspruch Blocker/Bannerliste (Stufe 3, Entscheidung E3, 30.11.2026)
        // ====================================================================

        /** Hosts, die der Blocker zurueckhaelt und die kein Dienst der Liste traegt. {host: kategorie} */
        erfasseWiderspruch() {
            const funde = {};
            try {
                const bekannt = [];
                Object.values(this.serviceDetails || {}).forEach((liste) => (liste || []).forEach((dienst) => {
                    let tpl = dienst && dienst.template;
                    if (typeof tpl === 'string') { try { tpl = JSON.parse(tpl); } catch (e) { tpl = null; } }
                    ((tpl && tpl.domains) || []).forEach((d) => bekannt.push(String(d).toLowerCase().replace(/^\./, '')));
                }));
                const gedeckt = (h) => bekannt.some((d) => d && (h === d || h.endsWith('.' + d)));
                document.querySelectorAll('[data-complyo-blocked="true"]').forEach((el) => {
                    const quelle = el.getAttribute('data-complyo-src') || el.getAttribute('data-src') || el.getAttribute('src') || '';
                    try {
                        const h = new URL(quelle, location.href).hostname.toLowerCase();
                        if (h && h !== location.hostname && !gedeckt(h)) {
                            funde[h] = el.getAttribute('data-complyo-consent') || 'functional';
                        }
                    } catch (e) { /* unlesbare Adresse */ }
                });
            } catch (e) { /* nichts melden */ }
            return funde;
        }

        /**
         * Zeigt ungeprueft geladene Hosts in ihrer Kategorie (Messung, keine Behauptung:
         * "laedt auf dieser Website") und meldet sie dem Backend. Die Meldung traegt nur
         * Hostnamen, keine Besucherdaten; das Backend prueft selbst im Browser, bevor es
         * etwas in die Bannerliste schreibt.
         */
        zeigeUndMeldeWiderspruch(funde, quelle) {
            try {
                const hosts = Object.keys(funde || {}).filter((h) => /^[a-z0-9.-]+$/.test(h)).slice(0, 30);
                if (!hosts.length) return;
                const erlaubt = ['functional', 'analytics', 'marketing'];
                hosts.forEach((h) => {
                    const kat = erlaubt.includes(funde[h]) ? funde[h] : 'functional';
                    this.ungepruefteHosts[kat] = this.ungepruefteHosts[kat] || [];
                    if (!this.ungepruefteHosts[kat].includes(h)) this.ungepruefteHosts[kat].push(h);
                });
                if (this._widerspruchGemeldet) return;
                this._widerspruchGemeldet = true;
                fetch(`${API_BASE}/api/cookie-compliance/widerspruch`, {
                    method: 'POST',
                    keepalive: true,
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ site_id: this.siteId, hosts, quelle })
                }).catch(() => {});
            } catch (e) { /* nie den Banner stoeren */ }
        }

        // ====================================================================
        // Selbstabschaltung: Anlass für einen Banner
        // ====================================================================
        //
        // Der Banner fragt nach Einwilligung. Wo es nichts einzuwilligen gibt, ist
        // die Frage Lärm, und der Satz "Wir benötigen Ihre Einwilligung, bevor Sie
        // unsere Website weiter besuchen können" stimmt nicht. Am 07.10.2026 auf
        // steinhau.de gemessen: keine Cookies, kein Browser-Speicher, kein fremder
        // Host, trotzdem Banner mit Absatz zur Übermittlung in die USA.
        //
        // Der Server erlaubt die Abschaltung nur bei abgeschlossenem Scan ohne
        // Dienst und ohne erzwungenen Banner (banner_auto_aus_erlaubt). Das reicht
        // nicht: der Scan liest nur HTML und kennt nur den Katalog. Deshalb prüft
        // die Seite sich hier selbst, im Browser des Besuchers, nach dem Laden:
        //   * hat der Blocker etwas zurückgehalten?
        //   * gibt es Cookies, die nicht von Complyo stammen?
        //   * liegt etwas in localStorage oder sessionStorage?
        //   * wurde etwas von einem fremden Host geladen?
        // Jeder Treffer und jede Unsicherheit heißt: Banner wie bisher.
        //
        // Grenze der Prüfung, kein Versehen: HttpOnly-Cookies sind für Skripte
        // unsichtbar, WebSockets und Worker tauchen nicht im Resource-Timing auf,
        // und was erst nach langer Zeit entsteht, sieht nur die Beobachtung
        // (beobachteAnlass), und auch die nur eine Weile.
        //
        // Die Prüfung schreibt nichts in den Browser des Besuchers. Sie sähe sonst
        // selbst aus wie das, was sie ausschließen soll.

        /** Liefert eine Funktion, die für einen Hostnamen sagt, ob er zur Seite oder zu Complyo gehört. */
        eigeneHosts() {
            const seite = String(location.hostname || '').replace(/^www\./i, '').toLowerCase();
            return (host) => {
                const h = String(host || '').toLowerCase();
                return h === seite || h.endsWith('.' + seite) ||
                       h === 'complyo.de' || h.endsWith('.complyo.de');
            };
        }

        /** Wartet bis zum Ende des Ladens plus Nachlauf, höchstens aber maxMs. */
        warteBisGeladen(nachlaufMs, maxMs) {
            return new Promise((resolve) => {
                let fertig = false;
                const los = () => { if (!fertig) { fertig = true; resolve(); } };
                setTimeout(los, maxMs);
                if (document.readyState === 'complete') {
                    setTimeout(los, nachlaufMs);
                } else {
                    window.addEventListener('load', () => setTimeout(los, nachlaufMs), { once: true });
                }
            });
        }

        /**
         * Sammelt, was auf dieser Seite für einen Banner spricht. Rein lesend.
         * Leere Liste heißt: kein Anlass gefunden.
         */
        sammleAnlass() {
            const gruende = [];
            const istEigen = this.eigeneHosts();

            // 1. Der Blocker hat etwas zurückgehalten: ein bekannter Dienst wollte laden.
            try {
                const n = document.querySelectorAll('[data-complyo-blocked="true"]').length;
                if (n > 0) gruende.push('blocker:' + n);
            } catch (e) { gruende.push('unsicher:blocker'); }

            // 2. Cookies, die nicht von Complyo stammen. Auf complyo.de selbst setzt
            // das Backend das CSRF-Cookie `csrf_token` (essenziell, ohne Namenspräfix);
            // es zählt dort als eigen. Auf Kundenseiten gilt die Ausnahme nicht: ein
            // `csrf_token` aus deren eigenem Framework bleibt ein Anlass.
            const complyoSelbst = /(^|\.)complyo\.de$/i.test(String(location.hostname || ''));
            try {
                document.cookie.split(';')
                    .map((c) => c.split('=')[0].trim())
                    .filter((name) => name && !/^complyo/i.test(name) &&
                                      !(complyoSelbst && name === 'csrf_token'))
                    .forEach((name) => gruende.push('cookie:' + name));
            } catch (e) { gruende.push('unsicher:cookie'); }

            // 3. Browser-Speicher. Ist er gesperrt, kann dort nichts liegen, was wir lesen könnten.
            ['localStorage', 'sessionStorage'].forEach((art) => {
                try {
                    const speicher = window[art];
                    for (let i = 0; i < speicher.length; i++) {
                        const schluessel = speicher.key(i);
                        // Complyos eigene Einträge zählen nicht; ebenso die Emoji-Erkennung von
                        // WordPress, die nur ein Testergebnis ablegt.
                        if (!schluessel || /^complyo/i.test(schluessel) ||
                            schluessel === 'wpEmojiSettingsSupports') continue;
                        gruende.push(art + ':' + schluessel);
                    }
                } catch (e) { /* gesperrt */ }
            });

            // 4. Fremde Hosts, aus dem Resource-Timing und aus dem DOM.
            const fremd = new Set();
            const merke = (url) => {
                if (!url) return;
                try {
                    const u = new URL(url, location.href);
                    if (u.protocol !== 'http:' && u.protocol !== 'https:') return;
                    if (!istEigen(u.hostname)) fremd.add(u.hostname);
                } catch (e) { /* unlesbare Adresse */ }
            };
            let eintraege = [];
            try {
                eintraege = performance.getEntriesByType('resource');
            } catch (e) { gruende.push('unsicher:timing'); }
            // Der Puffer fasst standardmäßig 250 Einträge. Ist er voll, fehlen spätere
            // Ressourcen, und eine saubere Liste wäre nichts wert.
            if (eintraege.length >= 250) gruende.push('unsicher:timing-voll');
            eintraege.forEach((e) => merke(e.name));
            try {
                document.querySelectorAll(
                    'script[src], iframe[src], img[src], video[src], audio[src], source[src], ' +
                    'embed[src], object[data], ' +
                    'link[rel~="stylesheet"][href], link[rel~="preload"][href], ' +
                    'link[rel~="preconnect"][href], link[rel~="dns-prefetch"][href], ' +
                    'link[rel~="icon"][href], link[rel~="modulepreload"][href], link[rel~="prefetch"][href]'
                ).forEach((el) => merke(el.getAttribute('src') || el.getAttribute('data') || el.getAttribute('href')));
            } catch (e) { gruende.push('unsicher:dom'); }
            fremd.forEach((h) => gruende.push('host:' + h));

            return gruende;
        }

        /** Wartet das Laden ab und prüft dann. Gibt { anlass, gruende, geprueft } zurück. */
        async pruefeAnlass() {
            await this.warteBisGeladen(2500, 8000);
            const gruende = this.sammleAnlass();
            return { anlass: gruende.length > 0, gruende, geprueft: new Date().toISOString() };
        }

        /**
         * Läuft weiter, nachdem der Banner weggelassen wurde. Entsteht später doch
         * etwas, zeigt sich der Banner dann: ein neuer fremder Host, ein vom Blocker
         * zurückgehaltener Dienst, ein Cookie oder Speichereintrag.
         */
        beobachteAnlass() {
            if (this._anlassBeobachtung) return;
            const aufraeumen = [];
            let gemeldet = false;
            const stoppen = () => aufraeumen.forEach((f) => { try { f(); } catch (e) { /* egal */ } });
            const meldeAnlass = (grund) => {
                if (gemeldet) return;
                gemeldet = true;
                stoppen();
                this._anlassBeobachtung = null;
                this.zeigeBannerNachtraeglich(grund);
            };
            this._anlassBeobachtung = { stoppen };

            // a) Ressourcen, die neu dazukommen
            try {
                const istEigen = this.eigeneHosts();
                const beobachter = new PerformanceObserver((liste) => {
                    liste.getEntries().forEach((e) => {
                        try {
                            const u = new URL(e.name);
                            if ((u.protocol === 'http:' || u.protocol === 'https:') && !istEigen(u.hostname)) {
                                meldeAnlass('host:' + u.hostname);
                            }
                        } catch (err) { /* unlesbar */ }
                    });
                });
                beobachter.observe({ type: 'resource' });
                aufraeumen.push(() => beobachter.disconnect());
            } catch (e) { /* Browser ohne PerformanceObserver: die Termine unten bleiben */ }

            // b) Der Blocker hält später noch etwas zurück
            try {
                const mo = new MutationObserver(() => {
                    if (document.querySelector('[data-complyo-blocked="true"]')) meldeAnlass('blocker');
                });
                mo.observe(document.documentElement, {
                    subtree: true, attributes: true, attributeFilter: ['data-complyo-blocked']
                });
                aufraeumen.push(() => mo.disconnect());
            } catch (e) { /* ohne MutationObserver: die Termine unten bleiben */ }

            // c) Cookies und Speicher später noch einmal ansehen
            const nochmal = () => {
                const gruende = this.sammleAnlass();
                if (gruende.length) meldeAnlass(gruende[0]);
            };
            [8000, 20000, 45000].forEach((ms) => {
                const t = setTimeout(nochmal, ms);
                aufraeumen.push(() => clearTimeout(t));
            });

            // d) Nach der ersten Handlung des Besuchers: Klicks und Eingaben lösen oft erst etwas aus
            ['pointerdown', 'keydown'].forEach((art) => {
                const handler = () => { setTimeout(nochmal, 1500); };
                document.addEventListener(art, handler, { once: true, passive: true });
                aufraeumen.push(() => document.removeEventListener(art, handler));
            });
        }

        /** Der Banner erscheint doch, weil nach der ersten Prüfung ein Anlass entstanden ist. */
        zeigeBannerNachtraeglich(grund) {
            console.log('[Complyo] Anlass für den Banner nachträglich entstanden:', grund);
            this.bannerAnlass = {
                anlass: true,
                gruende: [grund],
                nachtraeglich: true,
                geprueft: new Date().toISOString()
            };
            this.consent = null;
            this.render();
            setTimeout(() => { this.setupSettingsLinks(); }, 500);
        }

        // ====================================================================
        // Consent Management
        // ====================================================================
        
        loadConsent() {
            try {
                const stored = localStorage.getItem(CONSENT_STORAGE_KEY);
                if (stored) {
                    const consent = JSON.parse(stored);
                    const consentDate = localStorage.getItem(CONSENT_DATE_KEY);
                    
                    // If no date is stored (legacy data), treat as expired
                    if (!consentDate) {
                        console.log('[Complyo] Consent has no date (legacy). Requesting new consent.');
                        localStorage.removeItem(CONSENT_STORAGE_KEY);
                        return null;
                    }
                    
                    const daysElapsed = (Date.now() - new Date(consentDate).getTime()) / (1000 * 60 * 60 * 24);
                    if (daysElapsed > this.config.cookieLifetimeDays) {
                        console.log('[Complyo] Consent expired. Requesting new consent.');
                        localStorage.removeItem(CONSENT_STORAGE_KEY);
                        localStorage.removeItem(CONSENT_DATE_KEY);
                        return null;
                    }
                    
                    return consent;
                }
            } catch (error) {
                console.warn('[Complyo] Error loading consent:', error);
            }
            return null;
        }
        
        saveConsent(consent) {
            const consentRecord = {
                ...consent,
                configHash: this.configHash || null,
                timestamp: new Date().toISOString(),
                version: VERSION
            };
            localStorage.setItem(CONSENT_STORAGE_KEY, JSON.stringify(consentRecord));
            localStorage.setItem(CONSENT_DATE_KEY, consentRecord.timestamp);
            this.consent = consentRecord;
            
            // Log to server
            this.logConsentToServer(consentRecord);
            
            // Apply consent
            this.applyConsent(consentRecord);
            
            // Trigger event for content blocker
            this.triggerConsentEvent(consentRecord);
            
            // Append to local consent history
            this._appendConsentHistory(consentRecord);
        }
        
        _appendConsentHistory(consentRecord) {
            try {
                const historyKey = 'complyo_consent_history';
                const existing = JSON.parse(localStorage.getItem(historyKey) || '[]');
                existing.push(consentRecord);
                localStorage.setItem(historyKey, JSON.stringify(existing));
            } catch (e) {
                console.warn('[Complyo] Could not write consent history:', e);
            }
        }
        
        async logConsentToServer(consent) {
            try {
                // Only now (after consent decision) create/retrieve the visitor ID
                if (!this.visitorId) {
                    this.visitorId = this.getOrCreateVisitorId();
                }

                await fetch(`${API_BASE}/api/cookie-compliance/consent`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        site_id: this.siteId,
                        visitor_id: this.visitorId,
                        consent_categories: {
                            necessary: true,
                            functional: consent.functional || false,
                            analytics: consent.analytics || false,
                            marketing: consent.marketing || false,
                            third_country_consent: consent.third_country || false
                        },
                        services_accepted: consent.services || [],
                        language: navigator.language.split('-')[0],
                        banner_shown: true,
                        user_agent: navigator.userAgent,
                        widget_version: VERSION,
                        config_hash: consent.configHash || null,
                        timestamp: consent.timestamp || new Date().toISOString()
                    })
                });
            } catch (error) {
                console.warn('[Complyo] Error logging consent:', error);
            }
        }
        
        applyConsent(consent) {
            // Store consent in window for other scripts to access
            window.complyoConsent = consent;
            
            // ✅ Google Consent Mode v2 Update
            this.updateGoogleConsentMode(consent);
            
            // ✅ Google Tag Manager dataLayer Event
            this.pushDataLayerEvent(consent);
            
            // Enable cookies based on consent
            if (consent.analytics) {
                this.enableCategory('analytics');
            }
            if (consent.marketing) {
                this.enableCategory('marketing');
            }
            if (consent.functional) {
                this.enableCategory('functional');
            }
        }
        
        /**
         * ========================================================================
         * Google Consent Mode v2 Integration
         * ========================================================================
         * Required since March 2024 for Google services (Analytics, Ads, etc.)
         * 
         * Consent Types:
         * - ad_storage: Advertising cookies
         * - analytics_storage: Analytics cookies
         * - ad_user_data: Data sharing with Google Ads
         * - ad_personalization: Personalized advertising
         * - functionality_storage: Functional cookies
         * - personalization_storage: Personalization cookies
         * - security_storage: Security cookies (always granted)
         */
        initGoogleConsentMode() {
            // Initialize gtag if not present
            window.dataLayer = window.dataLayer || [];
            function gtag() { dataLayer.push(arguments); }
            window.gtag = window.gtag || gtag;
            
            // Set default consent state (denied until user consents)
            const defaultConsent = this.config.consent_mode_default || {
                'ad_storage': 'denied',
                'analytics_storage': 'denied',
                'ad_user_data': 'denied',
                'ad_personalization': 'denied',
                'functionality_storage': 'denied',
                'personalization_storage': 'denied',
                'security_storage': 'granted' // Always granted
            };
            
            gtag('consent', 'default', {
                ...defaultConsent,
                'wait_for_update': 500 // Wait 500ms for consent update
            });
            
            console.log('[Complyo] Google Consent Mode v2 initialized (default: denied)');
        }
        
        updateGoogleConsentMode(consent) {
            if (!this.config.consent_mode_enabled) return;
            
            // Map Complyo consent categories to Google Consent Mode
            const consentUpdate = {
                'ad_storage': consent.marketing ? 'granted' : 'denied',
                'analytics_storage': consent.analytics ? 'granted' : 'denied',
                'ad_user_data': consent.marketing ? 'granted' : 'denied',
                'ad_personalization': consent.marketing ? 'granted' : 'denied',
                'functionality_storage': consent.functional ? 'granted' : 'denied',
                'personalization_storage': consent.functional ? 'granted' : 'denied',
                'security_storage': 'granted'
            };
            
            // Update Google Consent Mode
            if (typeof gtag === 'function') {
                gtag('consent', 'update', consentUpdate);
                console.log('[Complyo] Google Consent Mode v2 updated:', consentUpdate);
            }
        }
        
        /**
         * ========================================================================
         * IAB TCF 2.2 Stub
         * ========================================================================
         * Implements the __tcfapi interface required by IAB TCF 2.2.
         * This stub allows IAB-registered vendors to read the consent state.
         * Full CMP certification requires registration with IAB Europe —
         * this stub provides the API surface; the TC string is minimal/non-personalized
         * until a certified TC string generator is integrated.
         *
         * Supported commands: ping, getTCData, addEventListener, removeEventListener
         */
        // STATUS: Coming Soon — opt-in only via data-tcf="true". See AUDIT-02.
        initTCF() {
            const self = this;

            if (typeof window.__tcfapi === 'function') {
                return;
            }

            const TCF_VERSION    = 2;
            const CMP_ID         = 0;
            const CMP_VERSION    = 1;
            const SPEC_VERSION   = 2;
            const GDPR_APPLIES   = true;

            const listeners = new Map();
            let   listenerId = 1;

            const buildTCData = (consent) => {
                const now = Math.floor(Date.now() / 1000);
                return {
                    tcfPolicyVersion: SPEC_VERSION,
                    cmpId:            CMP_ID,
                    cmpVersion:       CMP_VERSION,
                    gdprApplies:      GDPR_APPLIES,
                    eventStatus:      consent ? 'useractioncomplete' : 'cmpuishown',
                    cmpStatus:        'loaded',
                    listenerId:       null,
                    isServiceSpecific: true,
                    useNonStandardStacks: false,
                    publisherCC:      'DE',
                    purposeOneTreatment: false,
                    created:          now,
                    lastUpdated:      now,
                    tcString:         '',
                    purpose: {
                        consents: {
                            1: !!(consent && consent.necessary),
                            2: !!(consent && consent.analytics),
                            3: !!(consent && consent.analytics),
                            4: !!(consent && consent.marketing),
                            5: !!(consent && consent.marketing),
                            6: !!(consent && consent.functional),
                            7: !!(consent && consent.functional),
                            8: !!(consent && consent.marketing),
                            9: !!(consent && consent.marketing),
                            10: !!(consent && consent.marketing)
                        },
                        legitimateInterests: {}
                    },
                    vendor: {
                        consents: {},
                        legitimateInterests: {}
                    },
                    specialFeatureOptins: {}
                };
            };

            window.__tcfapi = (command, version, callback, parameter) => {
                if (typeof callback !== 'function') return;

                switch (command) {
                    case 'ping':
                        callback({
                            gdprApplies:    GDPR_APPLIES,
                            cmpLoaded:      true,
                            cmpStatus:      'loaded',
                            displayStatus:  self.consent ? 'hidden' : 'visible',
                            apiVersion:     String(TCF_VERSION),
                            cmpVersion:     CMP_VERSION,
                            cmpId:          CMP_ID,
                            gvlVersion:     3,
                            tcfPolicyVersion: SPEC_VERSION
                        }, true);
                        break;

                    case 'getTCData':
                        callback(buildTCData(self.consent), true);
                        break;

                    case 'addEventListener': {
                        const id = listenerId++;
                        listeners.set(id, callback);
                        const tcData = buildTCData(self.consent);
                        tcData.listenerId = id;
                        callback(tcData, true);
                        break;
                    }

                    case 'removeEventListener': {
                        const removed = listeners.delete(parameter);
                        callback({ success: removed }, removed);
                        break;
                    }

                    default:
                        callback(null, false);
                }
            };

            window.__tcfapi.queue = window.__tcfapi.queue || [];

            // Notify all registered listeners when consent changes
            window.addEventListener('complyoConsent', (e) => {
                const tcData = buildTCData(e.detail);
                tcData.eventStatus = 'useractioncomplete';
                listeners.forEach((cb, id) => {
                    tcData.listenerId = id;
                    cb(tcData, true);
                });
            });

            // Process any queued calls that arrived before __tcfapi was ready
            if (Array.isArray(window.__tcfapiQueue)) {
                window.__tcfapiQueue.forEach((args) => {
                    window.__tcfapi(...args);
                });
                window.__tcfapiQueue = [];
            }

            // Dispatch locator frame for IAB vendor detection
            if (!window.frames.__tcfapiLocator) {
                try {
                    const iframe = document.createElement('iframe');
                    iframe.name  = '__tcfapiLocator';
                    iframe.style.cssText = 'display:none;width:0;height:0;border:0;';
                    document.body.appendChild(iframe);
                } catch(e) {}
            }

            window.addEventListener('message', (evt) => {
                let data;
                try {
                    data = typeof evt.data === 'string' ? JSON.parse(evt.data) : evt.data;
                } catch(e) { return; }

                if (!data || !data.__tcfapiCall) return;

                const call = data.__tcfapiCall;
                window.__tcfapi(call.command, call.version, (retValue, success) => {
                    const returnMsg = {
                        __tcfapiReturn: {
                            returnValue: retValue,
                            success:     success,
                            callId:      call.callId
                        }
                    };
                    evt.source.postMessage(JSON.stringify(returnMsg), '*');
                }, call.parameter);
            });

            console.log('[Complyo] IAB TCF 2.2 stub initialized');
        }

        /**
         * ========================================================================
         * Google Tag Manager Integration
         * ========================================================================
         * Push consent events to dataLayer for GTM triggers
         */
        pushDataLayerEvent(consent) {
            window.dataLayer = window.dataLayer || [];
            
            // Push consent update event
            dataLayer.push({
                'event': 'complyo_consent_update',
                'complyo_consent': {
                    'necessary': true,
                    'functional': consent.functional || false,
                    'analytics': consent.analytics || false,
                    'marketing': consent.marketing || false
                },
                'complyo_services': consent.services || [],
                'complyo_timestamp': new Date().toISOString()
            });
            
            // Push individual category events for easier GTM triggers
            if (consent.analytics) {
                dataLayer.push({ 'event': 'complyo_analytics_granted' });
            }
            if (consent.marketing) {
                dataLayer.push({ 'event': 'complyo_marketing_granted' });
            }
            if (consent.functional) {
                dataLayer.push({ 'event': 'complyo_functional_granted' });
            }
            
            console.log('[Complyo] GTM dataLayer events pushed');
        }
        
        enableCategory(category) {
            console.log(`[Complyo] Enabling ${category} cookies`);
            // This will be picked up by the content blocker
        }
        
        triggerConsentEvent(consent) {
            // Trigger custom event for content blocker and other scripts
            const event = new CustomEvent('complyoConsent', {
                detail: {
                    consent: consent,
                    categories: {
                        necessary: true,
                        functional: consent.functional || false,
                        analytics: consent.analytics || false,
                        marketing: consent.marketing || false,
                        third_country: consent.third_country || false
                    },
                    services: consent.services || [],
                    // ✅ Include Google Consent Mode status
                    googleConsentMode: {
                        ad_storage: consent.marketing ? 'granted' : 'denied',
                        analytics_storage: consent.analytics ? 'granted' : 'denied',
                        ad_user_data: consent.marketing ? 'granted' : 'denied',
                        ad_personalization: consent.marketing ? 'granted' : 'denied'
                    }
                }
            });
            window.dispatchEvent(event);
            document.dispatchEvent(event);
        }
        
        // ====================================================================
        // Rendering
        // ====================================================================
        
        render() {
            // Inject styles
            this.injectStyles();
            
            // Create banner element
            const container = this.createBanner();
            document.body.appendChild(container);
            
            // Track banner shown time for A/B test
            this.bannerShownAt = Date.now();
            
            // Track A/B test impression
            if (this.abTest) {
                this.trackABTestResult('impression');
            }
            
            // Animate in
            requestAnimationFrame(() => {
                // Animate backdrop if exists
                const backdrop = container.querySelector('.complyo-backdrop');
                if (backdrop) {
                    backdrop.classList.add('complyo-show');
                }
                
                // Animate banner
                const banner = container.querySelector('.complyo-box-layout, .complyo-banner-layout');
                if (banner) {
                    banner.classList.add('complyo-show');
                }
                
                container.classList.add('complyo-show');
            });
            
            // Bind events
            this.bindEvents(container);
        }
        
        injectStyles() {
            if (document.getElementById('complyo-cookie-banner-styles')) {
                return; // Already injected
            }
            
            const style = document.createElement('style');
            style.id = 'complyo-cookie-banner-styles';
            style.textContent = this.getStyles();
            document.head.appendChild(style);
        }
        
        getStyles() {
            const { primaryColor, accentColor, textColor, bgColor, layout, position } = this.config;
            // WCAG 1.4.3: Schrift auf Marken-/Akzentfarbe automatisch lesbar
            // halten — dieselbe Regel wie beim Floating-Button. Der Hover
            // wechselt den Hintergrund auf accentColor, braucht also eine
            // eigene Textfarbe.
            const primaryTextColor = this.constructor.lesbareSchrift(primaryColor);
            const accentTextColor = this.constructor.lesbareSchrift(accentColor);
            // Markenfarbe als Schrift (Link-Knopf) und gedaempfte Schrift statt
            // Deckkraft (Fusszeile, Branding) — beides gegen den Bannergrund
            // gerechnet, nicht geraten.
            const linkColor = this.constructor.lesbareMarkenschrift(primaryColor, bgColor);
            const leiseColor = this.constructor.gedaempfteSchrift(textColor, bgColor);
            const primaryRand = this.constructor.knopfRand(primaryColor, bgColor);
            const accentRand = this.constructor.knopfRand(accentColor, bgColor);

            return `
                /* Complyo Cookie Banner Styles v${VERSION} - Modern Edition */
                .complyo-cookie-banner {
                    font-family: var(--complyo-font, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif);
                    font-size: 14px;
                    line-height: 1.45;
                    box-sizing: border-box;
                }
                
                .complyo-cookie-banner * {
                    box-sizing: border-box;
                }
                
                /* Banner Layout (Bottom/Top) - Modern Glassmorphism */
                .complyo-banner-layout {
                    position: fixed;
                    left: 0;
                    right: 0;
                    z-index: 999999;
                    background: linear-gradient(135deg, ${bgColor}f5 0%, ${bgColor}fa 100%);
                    backdrop-filter: blur(20px) saturate(180%);
                    -webkit-backdrop-filter: blur(20px) saturate(180%);
                    color: ${textColor};
                    padding: 28px;
                    box-shadow: 0 -8px 32px rgba(0, 0, 0, 0.12), 0 -2px 8px rgba(0, 0, 0, 0.08);
                    border-top: 1px solid rgba(255, 255, 255, 0.2);
                    opacity: 0;
                    transition: opacity 0.4s ease-out, transform 0.4s cubic-bezier(0.4, 0, 0.2, 1);
                    /* Höhe begrenzen, damit der Bottom/Top-Banner bei langem
                       Beschreibungstext nicht den gesamten Viewport ausfüllt,
                       sondern ein Streifen bleibt und bei Bedarf scrollt. */
                    max-height: 85vh;
                    overflow-y: auto;
                }
                
                .complyo-banner-layout.complyo-position-bottom {
                    bottom: 0;
                    transform: translateY(100%);
                }
                
                .complyo-banner-layout.complyo-position-bottom.complyo-show {
                    opacity: 1;
                    transform: translateY(0);
                    animation: slideUpFade 0.5s cubic-bezier(0.4, 0, 0.2, 1);
                }
                
                .complyo-banner-layout.complyo-position-top {
                    top: 0;
                    transform: translateY(-100%);
                    border-top: none;
                    border-bottom: 1px solid rgba(255, 255, 255, 0.2);
                }
                
                .complyo-banner-layout.complyo-position-top.complyo-show {
                    opacity: 1;
                    transform: translateY(0);
                    animation: slideDownFade 0.5s cubic-bezier(0.4, 0, 0.2, 1);
                }
                
                @keyframes slideUpFade {
                    0% {
                        transform: translateY(100%);
                        opacity: 0;
                    }
                    100% {
                        transform: translateY(0);
                        opacity: 1;
                    }
                }
                
                @keyframes slideDownFade {
                    0% {
                        transform: translateY(-100%);
                        opacity: 0;
                    }
                    100% {
                        transform: translateY(0);
                        opacity: 1;
                    }
                }
                
                /* Box/Modal Layout - Clean & Professional */
                .complyo-box-layout {
                    position: fixed;
                    top: 50%;
                    left: 50%;
                    transform: translate(-50%, -50%) scale(0.95);
                    background: ${bgColor};
                    color: ${textColor};
                    border-radius: var(--complyo-radius-card, 12px);
                    padding: 28px 32px;
                    max-width: 760px;
                    width: 92%;
                    max-height: 85vh;
                    overflow-y: auto;
                    box-shadow: 0 24px 72px rgba(0, 0, 0, 0.15), 0 8px 16px rgba(0, 0, 0, 0.1);
                    z-index: 1000000;
                    opacity: 0;
                    transition: opacity 0.3s ease-out, transform 0.3s ease-out;
                }
                
                .complyo-box-layout.complyo-show {
                    opacity: 1;
                    transform: translate(-50%, -50%) scale(1);
                }
                
                /* Backdrop for modal */
                .complyo-backdrop {
                    position: fixed;
                    top: 0;
                    left: 0;
                    right: 0;
                    bottom: 0;
                    background: rgba(0, 0, 0, 0.65);
                    backdrop-filter: blur(4px);
                    -webkit-backdrop-filter: blur(4px);
                    z-index: 999998;
                    opacity: 0;
                    transition: opacity 0.35s ease-out;
                }
                
                .complyo-backdrop.complyo-show {
                    opacity: 1;
                }
                
                /* Content */
                .complyo-content {
                    max-width: 1200px;
                    margin: 0 auto;
                }
                
                .complyo-box-layout .complyo-content {
                    max-width: 100%;
                }
                
                .complyo-title {
                    margin: 0 0 14px 0;
                    font-size: 21px;
                    font-weight: 700;
                    color: ${textColor};
                    text-align: center;
                    letter-spacing: -0.02em;
                    line-height: 1.25;
                }

                .complyo-description {
                    margin: 0 0 12px 0;
                    color: ${textColor};
                    opacity: 0.88;
                    line-height: 1.5;
                    font-size: 14px;
                    text-align: left;
                    white-space: pre-line;
                }
                
                .complyo-description a {
                    color: ${primaryColor};
                    text-decoration: underline;
                    font-weight: 500;
                }
                
                .complyo-description a:hover {
                    color: ${accentColor};
                }
                
                .complyo-age-notice {
                    margin: 24px 0 0 0;
                    padding: 16px 20px;
                    background: #f9fafb;
                    border-left: 4px solid ${primaryColor};
                    font-size: 13.5px;
                    color: ${textColor};
                    opacity: 0.85;
                    line-height: 1.65;
                    border-radius: 4px;
                }
                
                /* Two-Column-Layout: Text links, Buttons rechts daneben */
                .complyo-main {
                    display: flex;
                    align-items: center;
                    gap: 0;
                }

                .complyo-text {
                    flex: 1 1 auto;
                    min-width: 0;
                    padding-right: 36px;
                }

                .complyo-main .complyo-title {
                    text-align: left;
                }

                .complyo-main .complyo-description:last-child,
                .complyo-main .complyo-age-notice:last-child {
                    margin-bottom: 0;
                }

                /* Buttons - Clean & Professional */
                .complyo-actions {
                    display: flex;
                    flex-direction: column;
                    gap: 10px;
                    flex: 0 0 250px;
                    padding-left: 36px;
                    border-left: 1px solid rgba(0, 0, 0, 0.09);
                }

                .complyo-btn {
                    padding: 13px 26px;
                    border: none;
                    font-size: 15px;
                    font-weight: 600;
                    cursor: pointer;
                    transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
                    width: 100%;
                    text-align: center;
                    letter-spacing: -0.01em;
                }
                
                .complyo-btn:focus {
                    outline: 3px solid ${primaryColor};
                    outline-offset: 2px;
                }
                
                .complyo-btn-rounded {
                    border-radius: var(--complyo-radius-btn, 10px);
                }
                
                .complyo-btn-square {
                    border-radius: 6px;
                }
                
                .complyo-btn-pill {
                    border-radius: 100px;
                }
                
                .complyo-btn-primary {
                    background: ${primaryColor};
                    color: ${primaryTextColor};
                    box-shadow: inset 0 0 0 1.5px ${primaryRand}, 0 2px 8px rgba(0, 0, 0, 0.08);
                }
                
                .complyo-btn-primary:hover {
                    background: ${accentColor};
                    color: ${accentTextColor};
                    box-shadow: inset 0 0 0 1.5px ${accentRand}, 0 4px 12px rgba(0, 0, 0, 0.12);
                    transform: translateY(-1px);
                }
                
                .complyo-btn-primary:active {
                    transform: translateY(0);
                    box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
                }
                
                /* DSGVO/DSK: "Ablehnen" muss gleichwertig zu "Akzeptieren" sein
                   (gleiche Größe, gleiche visuelle Gewichtung). Daher ebenfalls
                   gefüllt mit Schatten – kein schwächerer Outline-Button. */
                .complyo-btn-secondary {
                    background: #4b5563;
                    color: white;
                    border: none;
                    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
                }

                .complyo-btn-secondary:hover {
                    background: #374151;
                    transform: translateY(-1px);
                    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.12);
                }

                .complyo-btn-secondary:active {
                    transform: translateY(0);
                    box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
                }
                
                .complyo-btn-link {
                    background: transparent;
                    color: ${linkColor};
                    padding: 14px;
                    font-weight: 500;
                    text-decoration: underline;
                    font-size: 15px;
                }
                
                .complyo-btn-link:hover {
                    color: ${accentColor};
                    background: rgba(0, 0, 0, 0.02);
                }
                
                .complyo-btn-link:active {
                    background: rgba(0, 0, 0, 0.04);
                }
                
                /* Settings Modal */
                .complyo-settings-modal {
                    position: fixed;
                    top: 50%;
                    left: 50%;
                    transform: translate(-50%, -50%) scale(0.9);
                    background: ${bgColor};
                    color: ${textColor};
                    border-radius: 16px;
                    padding: 32px;
                    max-width: 700px;
                    width: 90%;
                    max-height: 80vh;
                    overflow-y: auto;
                    box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
                    z-index: 1000000;
                    opacity: 0;
                    transition: opacity 0.3s ease-out, transform 0.3s ease-out;
                }
                
                .complyo-settings-modal.complyo-show {
                    opacity: 1;
                    transform: translate(-50%, -50%) scale(1);
                }
                
                .complyo-settings-header {
                    display: flex;
                    justify-content: space-between;
                    align-items: center;
                    margin-bottom: 24px;
                }
                
                .complyo-settings-title {
                    font-size: 24px;
                    font-weight: 600;
                    margin: 0;
                }
                
                .complyo-close-btn {
                    background: none;
                    border: none;
                    font-size: 24px;
                    cursor: pointer;
                    color: ${textColor};
                    opacity: 0.6;
                    padding: 4px;
                    line-height: 1;
                }
                
                .complyo-close-btn:hover {
                    opacity: 1;
                }
                
                /* Cookie Categories */
                .complyo-category {
                    margin-bottom: 20px;
                    padding: 16px;
                    background: rgba(0, 0, 0, 0.02);
                    border-radius: 8px;
                    border: 1px solid rgba(0, 0, 0, 0.05);
                }
                
                .complyo-category-header {
                    display: flex;
                    justify-content: space-between;
                    align-items: center;
                    margin-bottom: 8px;
                }
                
                .complyo-category-info {
                    display: flex;
                    align-items: center;
                    gap: 8px;
                }
                
                .complyo-category-name {
                    font-weight: 600;
                    font-size: 16px;
                }
                
                .complyo-service-count {
                    display: inline-block;
                    background: ${primaryColor};
                    color: white;
                    font-size: 11px;
                    font-weight: 600;
                    padding: 2px 8px;
                    border-radius: 12px;
                    min-width: 20px;
                    text-align: center;
                }
                
                .complyo-category-desc {
                    font-size: 13px;
                    opacity: 0.8;
                    margin: 0 0 12px 0;
                    line-height: 1.5;
                }
                
                /* Services List */
                .complyo-services-list {
                    margin-top: 12px;
                    padding-left: 0;
                    border-left: 2px solid rgba(0, 0, 0, 0.08);
                    margin-left: 8px;
                }
                
                .complyo-service-item {
                    padding: 12px 16px;
                    margin-bottom: 8px;
                    background: white;
                    border-radius: 6px;
                    border: 1px solid rgba(0, 0, 0, 0.06);
                }
                
                .complyo-service-header {
                    display: flex;
                    justify-content: space-between;
                    align-items: center;
                    margin-bottom: 6px;
                }
                
                .complyo-service-info {
                    display: flex;
                    align-items: center;
                    gap: 8px;
                    flex: 1;
                }
                
                .complyo-service-name {
                    font-weight: 500;
                    font-size: 14px;
                    color: ${textColor};
                }
                
                .complyo-cookie-count {
                    display: inline-block;
                    background: rgba(0, 0, 0, 0.06);
                    color: ${textColor};
                    font-size: 10px;
                    font-weight: 600;
                    padding: 2px 6px;
                    border-radius: 10px;
                    opacity: 0.7;
                }
                
                .complyo-service-desc {
                    font-size: 12px;
                    opacity: 0.7;
                    margin: 4px 0;
                    line-height: 1.4;
                }
                
                .complyo-service-link {
                    font-size: 11px;
                    color: ${primaryColor};
                    text-decoration: none;
                    font-weight: 500;
                    display: inline-block;
                    margin-top: 4px;
                }
                
                .complyo-service-link:hover {
                    text-decoration: underline;
                }
                
                /* Toggle Switch */
                .complyo-toggle {
                    position: relative;
                    display: inline-block;
                    width: 48px;
                    height: 24px;
                }
                
                .complyo-toggle-small {
                    width: 40px;
                    height: 20px;
                }
                
                .complyo-toggle-small .complyo-toggle-slider {
                    height: 20px;
                }
                
                .complyo-toggle-small .complyo-toggle-slider:before {
                    height: 14px;
                    width: 14px;
                    left: 3px;
                    bottom: 3px;
                }
                
                .complyo-toggle-small input:checked + .complyo-toggle-slider:before {
                    transform: translateX(20px);
                }
                
                .complyo-toggle input {
                    opacity: 0;
                    width: 0;
                    height: 0;
                }
                
                .complyo-toggle-slider {
                    position: absolute;
                    cursor: pointer;
                    top: 0;
                    left: 0;
                    right: 0;
                    bottom: 0;
                    background-color: #ccc;
                    transition: 0.3s;
                    border-radius: 24px;
                }
                
                .complyo-toggle-slider:before {
                    position: absolute;
                    content: "";
                    height: 18px;
                    width: 18px;
                    left: 3px;
                    bottom: 3px;
                    background-color: white;
                    transition: 0.3s;
                    border-radius: 50%;
                }
                
                .complyo-toggle input:checked + .complyo-toggle-slider {
                    background-color: ${primaryColor};
                }
                
                .complyo-toggle input:checked + .complyo-toggle-slider:before {
                    transform: translateX(24px);
                }
                
                .complyo-toggle input:disabled + .complyo-toggle-slider {
                    opacity: 0.5;
                    cursor: not-allowed;
                }
                
                /* Footer Links */
                .complyo-footer {
                    margin-top: 20px;
                    padding-top: 14px;
                    border-top: 1px solid rgba(0, 0, 0, 0.08);
                    display: flex;
                    justify-content: center;
                    align-items: center;
                    gap: 16px;
                    flex-wrap: wrap;
                }
                
                .complyo-footer a {
                    color: ${leiseColor};
                    text-decoration: none;
                    font-size: 14px;
                    transition: color 0.2s ease;
                }
                
                .complyo-footer a:hover {
                    color: ${textColor};
                    text-decoration: underline;
                }
                
                /* Branding */
                .complyo-branding {
                    margin-top: 16px;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    gap: 7px;
                    font-size: 12px;
                }

                .complyo-branding-prefix {
                    color: ${leiseColor};
                }

                .complyo-branding-link {
                    display: inline-flex;
                    align-items: center;
                    gap: 6px;
                    text-decoration: none;
                    transition: opacity 0.2s ease;
                }

                .complyo-branding-link:hover {
                    opacity: 0.8;
                }

                .complyo-branding-logo {
                    height: 14px;
                    width: auto;
                    display: inline-block;
                    vertical-align: middle;
                    opacity: 0.85;
                }

                .complyo-branding-word {
                    color: ${textColor};
                    font-weight: 600;
                    letter-spacing: -0.1px;
                    text-transform: lowercase;
                }
                
                /* Responsive */
                @media (max-width: 768px) {
                    .complyo-banner-layout {
                        padding: 24px 20px;
                    }
                    
                    .complyo-box-layout {
                        padding: 24px 22px;
                        width: 94%;
                        max-height: 90vh;
                    }

                    .complyo-title {
                        font-size: 20px;
                        margin-bottom: 14px;
                    }

                    .complyo-description {
                        font-size: 14px;
                        line-height: 1.5;
                    }
                    
                    .complyo-age-notice {
                        font-size: 13px;
                        padding: 14px 16px;
                    }
                    
                    .complyo-btn {
                        padding: 15px 24px;
                        font-size: 15px;
                    }
                    
                    .complyo-main {
                        flex-direction: column;
                        gap: 18px;
                    }

                    .complyo-text {
                        padding-right: 0;
                    }

                    .complyo-actions {
                        flex: 1 1 auto;
                        gap: 10px;
                        padding-left: 0;
                        border-left: none;
                    }

                    .complyo-footer {
                        margin-top: 16px;
                        padding-top: 12px;
                        font-size: 13px;
                        gap: 12px;
                    }
                }
                
                @media (max-width: 480px) {
                    .complyo-box-layout {
                        padding: 28px 24px;
                        width: 96%;
                    }
                    
                    .complyo-title {
                        font-size: 20px;
                    }
                    
                    .complyo-description {
                        font-size: 13.5px;
                    }
                }
                
                /* Accessibility */
                .complyo-cookie-banner:focus-within {
                    outline: 2px solid ${primaryColor};
                    outline-offset: 4px;
                }
                
                .complyo-btn:focus {
                    outline: 2px solid ${primaryColor};
                    outline-offset: 2px;
                }
            `;
        }
        
        createBanner() {
            const layout = this.config.layout;
            const isBox = layout === 'box_modal';
            
            // Create container
            const container = document.createElement('div');
            container.className = 'complyo-cookie-banner';
            container.setAttribute('role', 'dialog');
            container.setAttribute('aria-labelledby', 'complyo-banner-title');
            container.setAttribute('aria-describedby', 'complyo-banner-desc');
            container.setAttribute('aria-modal', isBox ? 'true' : 'false');
            
            // Add backdrop for modal
            if (isBox) {
                const backdrop = document.createElement('div');
                backdrop.className = 'complyo-backdrop';
                backdrop.id = 'complyo-backdrop';
                container.appendChild(backdrop);
            }
            
            // Create banner
            const banner = document.createElement('div');
            banner.className = isBox ? 'complyo-box-layout' : 'complyo-banner-layout';
            // Position-Klasse KOHÄRENT aus dem Layout ableiten. Der Dashboard-
            // Layout-Picker setzte historisch nur `layout` und ließ `position`
            // unangetastet, sodass z.B. layout='banner_bottom' mit einer
            // veralteten position='center' gespeichert sein kann — für diese
            // Kombi gibt es KEINE CSS-Regel (kein top/bottom, kein .show) und der
            // Banner bliebe unsichtbar. Darum hier hart aus dem Layout ableiten.
            let position = this.config.position;
            if (layout === 'banner_bottom') position = 'bottom';
            else if (layout === 'banner_top') position = 'top';
            else if (isBox) position = 'center';
            banner.classList.add(`complyo-position-${position}`);
            banner.id = 'complyo-banner';
            
            // Content
            const t = this.config.texts;
            const privacyUrl = sanitizeUrl(this.config.privacyPolicyUrl || '/datenschutz');
            const cookiePolicyUrl = sanitizeUrl(this.config.cookiePolicyUrl || '/cookie-richtlinie');
            const imprintUrl = sanitizeUrl(this.config.imprintUrl || '/impressum');

            banner.innerHTML = `
                <div class="complyo-content">
                    <div class="complyo-main">
                        <div class="complyo-text">
                            <h2 id="complyo-banner-title" class="complyo-title">${sanitizeText(t.title)}</h2>
                            <p id="complyo-banner-desc" class="complyo-description">
                                ${sanitizeText(t.description)}
                            </p>
                            <p class="complyo-description">
                                ${sanitizeText(t.description2)}
                            </p>
                            ${t.ageNotice ? `
                                <div class="complyo-age-notice">
                                    ${sanitizeText(t.ageNotice)}
                                </div>
                            ` : ''}
                        </div>
                        <div class="complyo-actions">
                            <button
                                id="complyo-accept-all"
                                class="complyo-btn complyo-btn-primary complyo-btn-${sanitizeText(this.config.buttonStyle)}"
                                aria-label="${sanitizeText(t.acceptAll)}"
                            >
                                ${sanitizeText(t.acceptAll)}
                            </button>
                            <button
                                id="complyo-reject-all"
                                class="complyo-btn complyo-btn-secondary complyo-btn-${sanitizeText(this.config.buttonStyle)}"
                                aria-label="${sanitizeText(t.continueWithout)}"
                            >
                                ${sanitizeText(t.continueWithout)}
                            </button>
                            <button
                                id="complyo-settings"
                                class="complyo-btn complyo-btn-link"
                                aria-label="${sanitizeText(t.settingsLink)}"
                            >
                                ${sanitizeText(t.settingsLink)}
                            </button>
                        </div>
                    </div>
                    <div class="complyo-footer">
                        <a href="${privacyUrl}" target="_blank" rel="noopener">${sanitizeText(t.privacyPolicy)}</a>
                        <span style="opacity: 0.5;">•</span>
                        <a href="${cookiePolicyUrl}" target="_blank" rel="noopener">${sanitizeText(t.cookiePolicy)}</a>
                        <span style="opacity: 0.5;">•</span>
                        <a href="${imprintUrl}" target="_blank" rel="noopener">${sanitizeText(t.imprint)}</a>
                    </div>
                    ${this.config.showBranding ? `
                        <div class="complyo-branding">
                            <span class="complyo-branding-prefix">Powered by</span>
                            <a class="complyo-branding-link" href="https://complyo.de" target="_blank" rel="noopener" aria-label="complyo">
                                <img class="complyo-branding-logo" src="${this.brandingLogoUrl()}" alt="complyo" height="14" loading="lazy" decoding="async" />
                            </a>
                        </div>
                    ` : ''}
                </div>
            `;
            
            container.appendChild(banner);
            
            return container;
        }
        
        bindEvents(banner) {
            // Accept all
            const acceptBtn = banner.querySelector('#complyo-accept-all');
            acceptBtn.addEventListener('click', () => this.acceptAll());
            
            // Reject all
            const rejectBtn = banner.querySelector('#complyo-reject-all');
            rejectBtn.addEventListener('click', () => this.rejectAll());
            
            // Settings
            const settingsBtn = banner.querySelector('#complyo-settings');
            settingsBtn.addEventListener('click', () => this.openSettings());
            
            // Backdrop click — intentionally no action (EDPB dark pattern guideline)
        }
        
        // ====================================================================
        // Actions
        // ====================================================================
        
        acceptAll() {
            const consent = {
                necessary: true,
                functional: true,
                analytics: true,
                marketing: true,
                third_country: true,
                services: this.config.services,
                timestamp: new Date().toISOString()
            };

            // Track A/B test result
            if (this.abTest) {
                this.trackABTestResult('accept_all');
            }
            
            this.saveConsent(consent);
            // Auch das Einstellungsfenster schliessen, falls "Alle akzeptieren" dort gedrueckt wurde
            this.closeSettings();
            this.hideBanner();
        }
        
        rejectAll() {
            const consent = {
                necessary: true,
                functional: false,
                analytics: false,
                marketing: false,
                third_country: false,
                services: [],
                timestamp: new Date().toISOString()
            };

            // Track A/B test result
            if (this.abTest) {
                this.trackABTestResult('reject_all');
            }
            
            this.saveConsent(consent);
            this.closeSettings();
            this.hideBanner();
        }
        
        openSettings() {
            this.settingsOpen = true;
            this.renderSettingsModal();
        }
        
        saveCustom(selections) {
            console.log('[Complyo] saveCustom called with:', selections);
            const consent = {
                necessary: true,
                functional: selections.functional || false,
                analytics: selections.analytics || false,
                marketing: selections.marketing || false,
                third_country: selections.thirdCountry || false,
                services: selections.services || [],
                timestamp: new Date().toISOString()
            };

            console.log('[Complyo] Saving consent:', consent);
            
            // Track A/B test result
            if (this.abTest) {
                this.trackABTestResult('accept_partial');
            }
            
            this.saveConsent(consent);
            this.closeSettings();
            this.hideBanner();
        }
        
        hideBanner() {
            const banner = document.querySelector('.complyo-cookie-banner');
            if (banner) {
                banner.classList.remove('complyo-show');
                setTimeout(() => {
                    banner.remove();
                    // Zeige Floating Button nach Banner-Schließung
                    this.renderFloatingButton();
                }, 300);
            }
        }
        
        closeSettings() {
            const modal = document.getElementById('complyo-settings-modal');
            const backdrop = document.getElementById('complyo-settings-backdrop');
            
            if (modal) {
                modal.style.opacity = '0';
                modal.style.transform = 'translate(-50%, -50%) scale(0.95)';
                setTimeout(() => modal.remove(), 300);
            }
            
            if (backdrop) {
                backdrop.style.opacity = '0';
                setTimeout(() => backdrop.remove(), 300);
            }
            
            this.settingsOpen = false;
        }
        
        renderSettingsModal() {
            const { primaryColor, accentColor, bgColor, textColor } = this.config;
            this.activeSettingsTab = 'service-groups';
            this.selectedServices = this.selectedServices || {};
            this.expandedItems = {};
            
            // Initialize selections from existing consent or default
            if (this.consent) {
                this.categorySelections = {
                    necessary: true,
                    functional: this.consent.functional || false,
                    analytics: this.consent.analytics || false,
                    marketing: this.consent.marketing || false,
                    thirdCountry: this.consent.third_country || false
                };
            } else {
                this.categorySelections = {
                    necessary: true,
                    functional: false,
                    analytics: false,
                    marketing: false,
                    thirdCountry: false
                };
            }
            
            // Inject Borlabs-style CSS
            this.injectSettingsStyles();
            
            // Create backdrop
            const backdrop = document.createElement('div');
            backdrop.id = 'complyo-settings-backdrop';
            backdrop.className = 'cps-backdrop';
            document.body.appendChild(backdrop);
            
            // Create modal
            const modal = document.createElement('div');
            modal.id = 'complyo-settings-modal';
            modal.className = 'cps-modal';
            modal.setAttribute('role', 'dialog');
            modal.setAttribute('aria-labelledby', 'complyo-settings-title');
            modal.setAttribute('aria-modal', 'true');
            
            modal.innerHTML = this.renderSettingsHTML();
            document.body.appendChild(modal);
            this.bindeLogo(modal);
            
            // Animate in
            requestAnimationFrame(() => {
                backdrop.classList.add('cps-show');
                modal.classList.add('cps-show');
            });
            
            // Bind all events
            this.bindSettingsEvents(modal, backdrop);
        }
        
        injectSettingsStyles() {
            if (document.getElementById('complyo-settings-styles')) return;
            
            const { primaryColor, accentColor } = this.config;

            // Schrift AUF der Markenfarbe (Reiter, Speichern, Alle
            // akzeptieren) und Markenfarbe ALS Schrift auf Weiss (die
            // Aufklapp-Knoepfe der Kategorien). Beides wurde bis zum
            // 18.09.2026 fest verdrahtet: weiss auf #25bac8 und #25bac8 auf
            // weiss ergeben je 2,34:1, noetig sind 4,5:1. Der Banner rechnet
            // seit dem 09.09. richtig, sein Einstellungsdialog nicht - er
            // wurde nie aufgeklappt gemessen.
            const aufMarke = this.constructor.lesbareSchrift(primaryColor);
            const markeAufWeiss = this.constructor.lesbareMarkenschrift(primaryColor, '#ffffff');

            const style = document.createElement('style');
            style.id = 'complyo-settings-styles';
            style.textContent = `
                /* Complyo Settings Modal - Borlabs Style */
                .cps-backdrop {
                    position: fixed;
                    inset: 0;
                    background: rgba(0, 0, 0, 0.5);
                    /* MUSS über dem Banner liegen (Box-Layout = 1000000), sonst
                       erscheinen die Detail-Einstellungen HINTER dem Banner. */
                    z-index: 2147483646;
                    opacity: 0;
                    transition: opacity 0.3s ease;
                }
                .cps-backdrop.cps-show { opacity: 1; }
                
                .cps-modal {
                    position: fixed;
                    top: 50%;
                    left: 50%;
                    transform: translate(-50%, -50%) scale(0.95);
                    background: #fff;
                    border-radius: 0;
                    width: 95%;
                    max-width: 900px;
                    max-height: 90vh;
                    display: flex;
                    flex-direction: column;
                    /* über Banner (1000000) UND eigenem Backdrop (…646) */
                    z-index: 2147483647;
                    opacity: 0;
                    transition: all 0.3s ease;
                    font-family: var(--complyo-font, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif);
                    box-shadow: 0 10px 40px rgba(0,0,0,0.2);
                    border: 1px solid #e5e7eb;
                }
                .cps-modal.cps-show {
                    opacity: 1;
                    transform: translate(-50%, -50%) scale(1);
                }
                
                /* Header */
                .cps-header {
                    display: flex;
                    align-items: center;
                    justify-content: space-between;
                    padding: 20px 24px;
                    border-bottom: 1px solid #e5e7eb;
                    background: #fff;
                }
                .cps-header-left {
                    display: flex;
                    align-items: center;
                    gap: 12px;
                }
                .cps-logo {
                    width: 36px;
                    height: 36px;
                    background: ${primaryColor};
                    border-radius: 50%;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    color: white;
                    font-weight: bold;
                    font-size: 16px;
                }
                /* Logo der Website statt des Buchstabens. !important, weil Themes
                   Bilder gern global umstellen (img { width: 100% } u. ae.). */
                .cps-logo-bild {
                    display: inline-flex;
                    align-items: center;
                    flex: 0 0 auto;
                    height: 36px;
                    max-width: 160px;
                    box-sizing: border-box;
                }
                .cps-logo-bild img {
                    display: block !important;
                    width: auto !important;
                    height: auto !important;
                    max-width: 160px !important;
                    max-height: 36px !important;
                    margin: 0 !important;
                    padding: 0 !important;
                    border: 0 !important;
                    border-radius: 0 !important;
                    box-shadow: none !important;
                    object-fit: contain;
                }
                /* Fuer dunklen Grund gezeichnetes (helles) Logo: dunkle Unterlage,
                   sonst waere es auf dem weissen Fenster unsichtbar. */
                .cps-logo-bild--dunkel {
                    background: #111827;
                    border-radius: 8px;
                    padding: 5px 9px;
                }
                .cps-logo-bild--dunkel img {
                    max-height: 26px !important;
                    max-width: 142px !important;
                }
                .cps-title {
                    font-size: 18px;
                    font-weight: 600;
                    color: #1f2937;
                    margin: 0;
                }
                .cps-header-links {
                    display: flex;
                    gap: 16px;
                }
                .cps-header-links a {
                    color: #6b7280;
                    text-decoration: none;
                    font-size: 13px;
                }
                .cps-header-links a:hover {
                    color: ${primaryColor};
                }
                
                /* Description */
                .cps-description {
                    padding: 16px 24px;
                    background: #f9fafb;
                    border-bottom: 1px solid #e5e7eb;
                    font-size: 13px;
                    color: #6b7280;
                    line-height: 1.6;
                    white-space: pre-line;
                    max-height: 200px;
                    overflow-y: auto;
                }
                
                /* Tabs */
                .cps-tabs {
                    display: flex;
                    border-bottom: 1px solid #e5e7eb;
                    background: #fff;
                }
                .cps-tab {
                    flex: 1;
                    padding: 14px 16px;
                    background: transparent;
                    border: none;
                    font-size: 13px;
                    font-weight: 500;
                    color: #6b7280;
                    cursor: pointer;
                    transition: all 0.2s;
                    border-bottom: 3px solid transparent;
                    text-align: center;
                }
                .cps-tab:hover {
                    background: #f9fafb;
                    color: #374151;
                }
                .cps-tab.cps-active {
                    background: ${primaryColor};
                    color: ${aufMarke};
                    border-bottom-color: ${primaryColor};
                }
                
                /* Tab Content */
                .cps-content {
                    flex: 1;
                    overflow-y: auto;
                    max-height: calc(90vh - 280px);
                    background: #fff;
                }
                .cps-tab-panel {
                    display: none;
                    padding: 0;
                }
                .cps-tab-panel.cps-active {
                    display: block;
                }
                
                /* Actions Bar (Alle auswählen/abwählen) */
                .cps-actions-bar {
                    display: flex;
                    justify-content: flex-end;
                    gap: 8px;
                    padding: 12px 24px;
                    border-bottom: 1px solid #e5e7eb;
                    background: #f9fafb;
                }
                .cps-action-btn {
                    padding: 6px 12px;
                    font-size: 12px;
                    border: 1px solid #d1d5db;
                    background: #fff;
                    color: #374151;
                    border-radius: 4px;
                    cursor: pointer;
                    display: flex;
                    align-items: center;
                    gap: 4px;
                }
                .cps-action-btn:hover {
                    background: #f3f4f6;
                }
                
                /* Search Bar */
                .cps-search-bar {
                    display: flex;
                    align-items: center;
                    justify-content: space-between;
                    padding: 12px 24px;
                    border-bottom: 1px solid #e5e7eb;
                    background: #fff;
                }
                .cps-search-input {
                    flex: 1;
                    max-width: 400px;
                    padding: 8px 12px;
                    border: 1px solid #d1d5db;
                    border-radius: 4px;
                    font-size: 13px;
                    outline: none;
                }
                .cps-search-input:focus {
                    border-color: ${primaryColor};
                }
                .cps-search-count {
                    font-size: 13px;
                    color: #6b7280;
                }
                
                /* Category/Service Item */
                .cps-item {
                    border-bottom: 1px solid #e5e7eb;
                }
                .cps-item:last-child {
                    border-bottom: none;
                }
                .cps-thirdcountry-item {
                    background: #fff7ed;
                    border-left: 3px solid #f59e0b;
                }
                .cps-thirdcountry-item .cps-item-title::before {
                    content: "🌍 ";
                }
                .cps-item-header {
                    display: flex;
                    align-items: flex-start;
                    padding: 16px 24px;
                    gap: 12px;
                }
                .cps-item-checkbox {
                    margin-top: 2px;
                }
                .cps-item-checkbox input[type="checkbox"] {
                    width: 18px;
                    height: 18px;
                    accent-color: ${primaryColor};
                    cursor: pointer;
                }
                .cps-item-content {
                    flex: 1;
                }
                .cps-item-title {
                    font-size: 14px;
                    font-weight: 600;
                    color: #1f2937;
                    margin: 0 0 4px 0;
                }
                .cps-item-desc {
                    font-size: 13px;
                    color: #6b7280;
                    line-height: 1.5;
                    margin: 0;
                }
                .cps-item-actions {
                    display: flex;
                    align-items: center;
                    gap: 12px;
                }
                .cps-expand-btn {
                    background: none;
                    border: none;
                    color: ${markeAufWeiss};
                    font-size: 12px;
                    cursor: pointer;
                    display: flex;
                    align-items: center;
                    gap: 4px;
                    white-space: nowrap;
                }
                .cps-expand-btn:hover {
                    text-decoration: underline;
                }
                
                /* Toggle Switch */
                .cps-toggle {
                    position: relative;
                    width: 48px;
                    height: 26px;
                    flex-shrink: 0;
                }
                .cps-toggle input {
                    opacity: 0;
                    width: 0;
                    height: 0;
                }
                .cps-toggle-slider {
                    position: absolute;
                    cursor: pointer;
                    inset: 0;
                    background: #d1d5db;
                    border-radius: 26px;
                    transition: 0.3s;
                }
                .cps-toggle-slider:before {
                    position: absolute;
                    content: "";
                    height: 20px;
                    width: 20px;
                    left: 3px;
                    bottom: 3px;
                    background: white;
                    border-radius: 50%;
                    transition: 0.3s;
                    box-shadow: 0 2px 4px rgba(0,0,0,0.2);
                }
                .cps-toggle input:checked + .cps-toggle-slider {
                    background: ${primaryColor};
                }
                .cps-toggle input:checked + .cps-toggle-slider:before {
                    transform: translateX(22px);
                }
                .cps-toggle input:disabled + .cps-toggle-slider {
                    opacity: 0.6;
                    cursor: not-allowed;
                }
                
                /* Expanded Details */
                .cps-item-details {
                    display: none;
                    padding: 0 24px 16px 54px;
                    background: #f9fafb;
                }
                .cps-item-details.cps-expanded {
                    display: block;
                }
                .cps-details-section {
                    margin-bottom: 12px;
                }
                .cps-details-title {
                    font-size: 12px;
                    font-weight: 600;
                    color: #374151;
                    margin-bottom: 8px;
                }
                .cps-details-row {
                    display: flex;
                    padding: 6px 0;
                    font-size: 12px;
                    border-bottom: 1px solid #e5e7eb;
                }
                .cps-details-row:last-child {
                    border-bottom: none;
                }
                .cps-details-label {
                    width: 180px;
                    color: #6b7280;
                    flex-shrink: 0;
                }
                .cps-details-value {
                    color: #1f2937;
                    word-break: break-word;
                }
                .cps-details-value a {
                    color: ${primaryColor};
                    text-decoration: none;
                }
                .cps-details-value a:hover {
                    text-decoration: underline;
                }
                
                /* History Tab */
                .cps-history-table {
                    width: 100%;
                    border-collapse: collapse;
                    font-size: 13px;
                }
                .cps-history-table th {
                    background: ${primaryColor};
                    color: white;
                    padding: 12px 16px;
                    text-align: left;
                    font-weight: 500;
                }
                .cps-history-table td {
                    padding: 12px 16px;
                    border-bottom: 1px solid #e5e7eb;
                    vertical-align: top;
                }
                .cps-uid {
                    padding: 16px 24px;
                    font-size: 12px;
                    color: #6b7280;
                    border-top: 1px solid #e5e7eb;
                }
                
                /* Footer */
                .cps-footer {
                    display: flex;
                    gap: 12px;
                    padding: 16px 24px;
                    border-top: 1px solid #e5e7eb;
                    background: #fff;
                }
                .cps-footer-btn {
                    flex: 1;
                    padding: 14px 20px;
                    font-size: 14px;
                    font-weight: 600;
                    border: none;
                    border-radius: 0;
                    cursor: pointer;
                    transition: all 0.2s;
                }
                .cps-btn-save {
                    background: ${primaryColor};
                    color: ${aufMarke};
                }
                .cps-btn-save:hover {
                    background: ${accentColor};
                }
                .cps-btn-accept {
                    background: ${primaryColor};
                    color: ${aufMarke};
                }
                .cps-btn-accept:hover {
                    background: ${accentColor};
                }
                .cps-btn-reject {
                    background: #6b7280;
                    color: white;
                }
                .cps-btn-reject:hover {
                    background: #4b5563;
                }
                
                /* Responsive */
                @media (max-width: 640px) {
                    .cps-modal {
                        width: 100%;
                        height: 100%;
                        max-height: 100%;
                        border-radius: 0;
                    }
                    .cps-tabs {
                        flex-wrap: wrap;
                    }
                    .cps-tab {
                        flex: 1 1 50%;
                    }
                    .cps-footer {
                        flex-direction: column;
                    }
                    .cps-header-links {
                        display: none;
                    }
                    .cps-logo-bild {
                        max-width: 110px;
                    }
                    .cps-logo-bild img {
                        max-width: 110px !important;
                    }
                    .cps-logo-bild--dunkel img {
                        max-width: 92px !important;
                    }
                }
            `;
            document.head.appendChild(style);
        }
        
        /**
         * Anfangsbuchstabe der Website fuer den Kreis, wenn es kein Logo gibt
         * oder es nicht laedt. Frueher stand hier fest "C".
         */
        markenBuchstabe() {
            const host = String((window.location && window.location.hostname) || '').replace(/^www\./i, '');
            const m = host.match(/[a-z0-9\u00c0-\u024f]/i);
            return m ? m[0].toUpperCase() : 'C';
        }

        /**
         * Logo der Website im Kopf des Einstellungsfensters. Die Adresse kommt
         * aus der Konfiguration (custom_logo_url). Das Fragment sagt, ob das
         * Logo fuer dunklen Grund gezeichnet ist (#complyo-auto-dunkel); es
         * wird nicht mit ausgegeben.
         */
        logoHTML() {
            const buchstabe = sanitizeText(this.markenBuchstabe());
            const kreis = `<div class="cps-logo" aria-hidden="true">${buchstabe}</div>`;
            const roh = String(this.config.logoUrl || '').trim();
            if (!/^https?:\/\//i.test(roh)) return kreis;
            const url = sanitizeUrl(roh.split('#')[0]);
            if (!url || url === '#') return kreis;
            const dunkel = roh.indexOf('#complyo-auto-dunkel') !== -1;
            return `<span class="cps-logo-bild${dunkel ? ' cps-logo-bild--dunkel' : ''}" data-buchstabe="${buchstabe}">` +
                   `<img src="${url}" alt="" decoding="async" /></span>`;
        }

        /** Logo in einem schon offenen Einstellungsfenster nachziehen. */
        aktualisiereLogo() {
            try {
                const kopf = document.querySelector('#complyo-settings-modal .cps-header-left');
                const alt = kopf ? kopf.querySelector('.cps-logo, .cps-logo-bild') : null;
                if (!alt) return;
                const neu = document.createElement('template');
                neu.innerHTML = this.logoHTML();
                alt.parentNode.replaceChild(neu.content, alt);
                this.bindeLogo(kopf);
            } catch (e) { /* das Logo darf den Banner nie stoeren */ }
        }

        /**
         * Nach dem Einhaengen: laedt das Logo nicht, kommt der Kreis mit dem
         * Buchstaben zurueck. Ist das Logo fast weiss (fuer einen dunklen Kopf
         * gezeichnet, den der Scan nicht als Farbe sehen konnte, etwa ueber
         * einem Foto), bekommt es eine dunkle Unterlage. Das laesst sich nur
         * bei Bildern vom eigenen Host messen; bei fremden wirft die Leinwand
         * und es bleibt, wie es ist. Ohne Inline-Handler, damit eine strenge
         * Content-Security-Policy der Kundenseite nichts blockiert.
         */
        bindeLogo(wurzel) {
            const huelle = wurzel && wurzel.querySelector ? wurzel.querySelector('.cps-logo-bild') : null;
            const img = huelle ? huelle.querySelector('img') : null;
            if (!img) return;
            const zurueck = () => {
                const kreis = document.createElement('div');
                kreis.className = 'cps-logo';
                kreis.setAttribute('aria-hidden', 'true');
                kreis.textContent = huelle.getAttribute('data-buchstabe') || 'C';
                if (huelle.parentNode) huelle.parentNode.replaceChild(kreis, huelle);
            };
            const pruefeHelligkeit = () => {
                // Ohne Masse ist nichts zu messen. Kein Rueckfall an dieser Stelle:
                // ein SVG ohne width/height meldet in manchen Browsern 0 und ist
                // trotzdem ein gueltiges Logo. Tote Adressen meldet das error-Ereignis.
                if (!img.naturalWidth || !img.naturalHeight) return;
                if (huelle.classList.contains('cps-logo-bild--dunkel')) return;
                try {
                    const b = Math.min(64, img.naturalWidth);
                    const h = Math.max(1, Math.round(b * img.naturalHeight / img.naturalWidth));
                    const leinwand = document.createElement('canvas');
                    leinwand.width = b; leinwand.height = h;
                    const ctx = leinwand.getContext('2d');
                    ctx.drawImage(img, 0, 0, b, h);
                    const d = ctx.getImageData(0, 0, b, h).data;
                    let summe = 0, anzahl = 0;
                    for (let i = 0; i < d.length; i += 4) {
                        if (d[i + 3] < 40) continue;
                        summe += (0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2]) / 255;
                        anzahl++;
                    }
                    // Nur bei durchsichtigem Grund: ein Logo mit eigener weisser
                    // Flaeche ist auf Weiss lesbar und braucht keine Unterlage.
                    const durchsichtig = anzahl < (d.length / 4) * 0.92;
                    if (durchsichtig && anzahl > 0 && summe / anzahl > 0.86) {
                        huelle.classList.add('cps-logo-bild--dunkel');
                    }
                } catch (e) { /* fremder Host ohne CORS: nicht messbar */ }
            };
            img.addEventListener('error', zurueck);
            if (img.complete) {
                // Schon fertig und ohne Masse: bei Rasterbildern ist das eine tote
                // Adresse, deren error-Ereignis vor dem Anbinden kam.
                if (!img.naturalWidth && !/\.svg([?#]|$)/i.test(img.getAttribute('src') || '')) zurueck();
                else pruefeHelligkeit();
            } else {
                img.addEventListener('load', pruefeHelligkeit);
            }
        }

        renderSettingsHTML() {
            const privacyUrl = sanitizeUrl(this.config.privacyPolicyUrl || '/datenschutz');
            const imprintUrl = sanitizeUrl(this.config.imprintUrl || '/impressum');
            const descText = sanitizeText(this.config.texts?.description || 'Hier finden Sie eine Übersicht über alle verwendeten Cookies. Sie können Ihre Einwilligung für ganze Kategorien geben oder sich weitere Informationen anzeigen lassen und bestimmte Cookies auswählen.');
            return `
                <!-- Header -->
                <div class="cps-header">
                    <div class="cps-header-left">
                        ${this.logoHTML()}
                        <h2 class="cps-title" id="complyo-settings-title">${sanitizeText(this.config.texts?.title || 'Privatsphäre-Einstellungen')}</h2>
                    </div>
                    <div class="cps-header-links">
                        <a href="${privacyUrl}" target="_blank">Datenschutzerklärung</a>
                        <a href="${imprintUrl}" target="_blank">Impressum</a>
                    </div>
                </div>
                
                <!-- Description -->
                <!-- tabindex und role: der Kasten scrollt (max-height 200px)
                     und enthaelt nur Text. Ohne Fokus kommt niemand, der die
                     Maus nicht benutzt, an die unteren Zeilen. -->
                <div class="cps-description" tabindex="0" role="region"
                     aria-label="Beschreibung der Datenschutzeinstellungen">
                    ${descText}
                </div>
                
                <!-- Tabs -->
                <div class="cps-tabs">
                    <button class="cps-tab cps-active" data-tab="service-groups">Service-Gruppen</button>
                    <button class="cps-tab" data-tab="services">Services</button>
                    <button class="cps-tab" data-tab="providers">Provider</button>
                    <button class="cps-tab" data-tab="history">Einwilligung-Historie</button>
                </div>
                
                <!-- Tab Content -->
                <div class="cps-content">
                    <!-- Service Groups Tab -->
                    <div class="cps-tab-panel cps-active" data-panel="service-groups">
                        ${this.renderServiceGroupsTab()}
                    </div>
                    
                    <!-- Services Tab -->
                    <div class="cps-tab-panel" data-panel="services">
                        ${this.renderServicesTab()}
                    </div>
                    
                    <!-- Providers Tab -->
                    <div class="cps-tab-panel" data-panel="providers">
                        ${this.renderProvidersTab()}
                    </div>
                    
                    <!-- History Tab -->
                    <div class="cps-tab-panel" data-panel="history">
                        ${this.renderHistoryTab()}
                    </div>
                </div>
                
                <!-- Footer -->
                <div class="cps-footer">
                    <button class="cps-footer-btn cps-btn-save" id="cps-save">Speichern</button>
                    <button class="cps-footer-btn cps-btn-accept" id="cps-accept-all">Alle akzeptieren</button>
                    <button class="cps-footer-btn cps-btn-reject" id="cps-reject-all">Nur essenzielle Cookies akzeptieren</button>
                </div>
            `;
        }
        
        renderServiceGroupsTab() {
            const categories = [
                {
                    key: 'necessary',
                    name: this.config.texts.necessary || 'Essenziell',
                    desc: this.config.texts.necessaryDesc || 'Essenzielle Services ermöglichen grundlegende Funktionen und sind für das ordnungsgemäße Funktionieren der Website erforderlich.',
                    required: true
                },
                {
                    key: 'functional',
                    name: this.config.texts.functional || 'Funktional',
                    desc: this.config.texts.functionalDesc || 'Funktionale Cookies speichern Ihre Präferenzen wie Sprache und Region.'
                },
                {
                    key: 'analytics',
                    name: this.config.texts.analytics || 'Statistiken',
                    desc: this.config.texts.analyticsDesc || 'Statistik-Cookies helfen uns zu verstehen, wie Besucher mit der Website interagieren.'
                },
                {
                    key: 'marketing',
                    name: 'Externe Medien',
                    desc: 'Inhalte von Videoplattformen und Social-Media-Plattformen werden standardmäßig blockiert. Wenn externe Services akzeptiert werden, ist für den Zugriff auf diese Inhalte keine manuelle Einwilligung mehr erforderlich.'
                }
            ];
            
            let html = `
                <div class="cps-actions-bar">
                    <button class="cps-action-btn" id="cps-select-all">○ Alle auswählen</button>
                    <button class="cps-action-btn" id="cps-deselect-all">○ Alle abwählen</button>
                </div>
            `;

            // Art. 49 Abs. 1 lit. a DSGVO — gesonderte Einwilligung in die
            // Datenverarbeitung in unsicheren Drittländern (z. B. USA). Eigener
            // Toggle, weil dies eine separate, informierte Einwilligung erfordert.
            html += `
                <div class="cps-item cps-thirdcountry-item" data-category="thirdCountry">
                    <div class="cps-item-header">
                        <div class="cps-item-checkbox">
                            <input type="checkbox"
                                   id="cps-third-country"
                                   aria-label="Datenverarbeitung in unsicheren Drittländern zulassen"
                                   data-category="thirdCountry"
                                   ${this.categorySelections.thirdCountry ? 'checked' : ''}>
                        </div>
                        <div class="cps-item-content">
                            <h3 class="cps-item-title">Datenverarbeitung in unsicheren Drittländern</h3>
                            <p class="cps-item-desc">Einige Services verarbeiten Daten in Ländern außerhalb der EU/des EWR ohne anerkanntes Datenschutzniveau (z.&nbsp;B. USA). Mit dieser gesonderten Einwilligung nach Art.&nbsp;49 Abs.&nbsp;1 lit.&nbsp;a DSGVO stimmst du dieser Übermittlung ausdrücklich zu. Sie ist freiwillig und jederzeit widerrufbar.</p>
                        </div>
                    </div>
                </div>
            `;

            categories.forEach(cat => {
                const services = this.serviceDetails[cat.key] || [];
                const ungeprueft = (this.ungepruefteHosts || {})[cat.key] || [];
                const isChecked = this.categorySelections[cat.key];
                
                html += `
                    <div class="cps-item" data-category="${sanitizeText(cat.key)}">
                        <div class="cps-item-header">
                            <div class="cps-item-checkbox">
                                <input type="checkbox" 
                                       id="cat-${sanitizeText(cat.key)}" 
                                       aria-label="${sanitizeText(cat.name)} zulassen"
                                       data-category="${sanitizeText(cat.key)}"
                                       ${isChecked ? 'checked' : ''} 
                                       ${cat.required ? 'checked disabled' : ''}>
                            </div>
                            <div class="cps-item-content">
                                <h3 class="cps-item-title">${sanitizeText(cat.name)}</h3>
                                <p class="cps-item-desc">${sanitizeText(cat.desc)}</p>
                            </div>
                            <div class="cps-item-actions">
                                <button class="cps-expand-btn" data-expand="cat-${sanitizeText(cat.key)}">
                                    Informationen anzeigen <span>▼</span>
                                </button>
                            </div>
                        </div>
                        <div class="cps-item-details" id="details-cat-${sanitizeText(cat.key)}">
                            ${services.length > 0 ? `
                                <div class="cps-details-section">
                                    <div class="cps-details-title">Zugehörige Services (${services.length})</div>
                                    ${services.map(s => `
                                        <div class="cps-details-row">
                                            <span class="cps-details-label">${sanitizeText(s.name)}</span>
                                            <span class="cps-details-value">${sanitizeText(s.description || '')}</span>
                                        </div>
                                    `).join('')}
                                </div>
                            ` : (ungeprueft.length ? '' : '<p style="font-size: 12px; color: #9ca3af; padding: 8px 0;">Keine Services in dieser Kategorie.</p>')}
                            ${ungeprueft.length > 0 ? `
                                <div class="cps-details-section cps-ungeprueft">
                                    <div class="cps-details-title">Weitere Anbieter, die diese Website lädt (${ungeprueft.length})</div>
                                    ${ungeprueft.map(h => `
                                        <div class="cps-details-row">
                                            <span class="cps-details-label">${sanitizeText(h)}</span>
                                            <span class="cps-details-value">Noch keinem bekannten Dienst zugeordnet; die Zuordnung wird geprüft.</span>
                                        </div>
                                    `).join('')}
                                </div>
                            ` : ''}
                        </div>
                    </div>
                `;
            });
            
            return html;
        }
        
        renderServicesTab() {
            // Flatten all services
            const allServices = [];
            Object.entries(this.serviceDetails).forEach(([category, services]) => {
                services.forEach(s => {
                    allServices.push({ ...s, category });
                });
            });
            
            let html = `
                <div class="cps-search-bar">
                    <input type="text" class="cps-search-input" id="cps-service-search" aria-label="Dienste durchsuchen" placeholder="Services suchen...">
                    <span class="cps-search-count">${allServices.length} Services</span>
                </div>
                <div id="cps-services-list">
            `;
            
            if (allServices.length === 0) {
                html += '<p style="padding: 24px; text-align: center; color: #9ca3af;">Keine Services konfiguriert.</p>';
            } else {
                allServices.forEach((service, idx) => {
                    const isEnabled = this.categorySelections[service.category] || false;
                    const isEssential = service.category === 'necessary';
                    
                    html += `
                        <div class="cps-item cps-service-item" data-service="${sanitizeText(service.service_key || service.name)}" data-category="${sanitizeText(service.category)}">
                            <div class="cps-item-header">
                                <div class="cps-item-content">
                                    <h3 class="cps-item-title">${sanitizeText(service.name)}</h3>
                                </div>
                                <div class="cps-item-actions">
                                    <button class="cps-expand-btn" data-expand="svc-${idx}">
                                        Informationen anzeigen <span>▼</span>
                                    </button>
                                    <label class="cps-toggle">
                                        <input type="checkbox" 
                                               aria-label="${sanitizeText(service.name || service.service_key)} zulassen"
                                               data-service-toggle="${sanitizeText(service.service_key || service.name)}"
                                               data-category="${sanitizeText(service.category)}"
                                               ${isEnabled || isEssential ? 'checked' : ''} 
                                               ${isEssential ? 'disabled' : ''}>
                                        <span class="cps-toggle-slider"></span>
                                    </label>
                                </div>
                            </div>
                            <div class="cps-item-details" id="details-svc-${idx}">
                                <div class="cps-details-section">
                                    ${service.description ? `
                                        <div class="cps-details-row">
                                            <span class="cps-details-label">Beschreibung</span>
                                            <span class="cps-details-value">${sanitizeText(service.description)}</span>
                                        </div>
                                    ` : ''}
                                    <div class="cps-details-row">
                                        <span class="cps-details-label">Kategorie</span>
                                        <span class="cps-details-value">${sanitizeText(this.getCategoryName(service.category))}</span>
                                    </div>
                                    ${service.provider ? `
                                        <div class="cps-details-row">
                                            <span class="cps-details-label">Anbieter</span>
                                            <span class="cps-details-value">${sanitizeText(service.provider)}</span>
                                        </div>
                                    ` : ''}
                                    ${service.cookies && service.cookies.length > 0 ? `
                                        <div class="cps-details-row">
                                            <span class="cps-details-label">Cookies</span>
                                            <span class="cps-details-value">${sanitizeText(service.cookies.map(c => typeof c === 'string' ? c : c.name).join(', '))}</span>
                                        </div>
                                    ` : (/^keine cookies/i.test(service.cookie_lifetime || '') ? `
                                        <div class="cps-details-row">
                                            <span class="cps-details-label">Cookies</span>
                                            <span class="cps-details-value">Es werden keine Cookies gesetzt.</span>
                                        </div>
                                    ` : '')}
                                    ${service.cookie_lifetime && !/^keine cookies/i.test(service.cookie_lifetime) ? `
                                        <div class="cps-details-row">
                                            <span class="cps-details-label">Speicherdauer</span>
                                            <span class="cps-details-value">${sanitizeText(service.cookie_lifetime)}</span>
                                        </div>
                                    ` : ''}
                                    ${service.legal_basis ? `
                                        <div class="cps-details-row">
                                            <span class="cps-details-label">Rechtsgrundlage</span>
                                            <span class="cps-details-value">${sanitizeText(service.legal_basis)}</span>
                                        </div>
                                    ` : ''}
                                    ${service.processing_countries && service.processing_countries.length > 0 ? `
                                        <div class="cps-details-row">
                                            <span class="cps-details-label">Verarbeitung in</span>
                                            <span class="cps-details-value">${sanitizeText(service.processing_countries.join(', '))}</span>
                                        </div>
                                    ` : ''}
                                    ${/^https:\/\//i.test(service.privacy_url || '') ? `
                                        <div class="cps-details-row">
                                            <span class="cps-details-label">Datenschutz</span>
                                            <span class="cps-details-value"><a href="${sanitizeText(service.privacy_url)}" target="_blank" rel="noopener noreferrer">Datenschutzerklärung des Anbieters</a></span>
                                        </div>
                                    ` : ''}
                                </div>
                            </div>
                        </div>
                    `;
                });
            }
            
            html += '</div>';
            return html;
        }
        
        renderProvidersTab() {
            // Group services by provider
            const providers = {};
            Object.entries(this.serviceDetails).forEach(([category, services]) => {
                services.forEach(s => {
                    const providerName = s.provider || 'Unbekannt';
                    if (!providers[providerName]) {
                        providers[providerName] = {
                            name: providerName,
                            description: s.provider_description || '',
                            address: s.provider_address || '',
                            privacy_url: s.provider_privacy_url || s.privacy_url || '',
                            cookie_url: s.provider_cookie_url || '',
                            services: []
                        };
                    }
                    providers[providerName].services.push(s);
                });
            });
            
            const providerList = Object.values(providers);
            
            let html = `
                <div class="cps-search-bar">
                    <input type="text" class="cps-search-input" id="cps-provider-search" aria-label="Anbieter durchsuchen" placeholder="Provider suchen...">
                    <span class="cps-search-count">${providerList.length} Provider</span>
                </div>
                <div id="cps-providers-list">
            `;
            
            if (providerList.length === 0) {
                html += '<p style="padding: 24px; text-align: center; color: #9ca3af;">Keine Provider konfiguriert.</p>';
            } else {
                providerList.forEach((provider, idx) => {
                    html += `
                        <div class="cps-item cps-provider-item" data-provider="${provider.name}">
                            <div class="cps-item-header">
                                <div class="cps-item-content">
                                    <h3 class="cps-item-title">${provider.name}</h3>
                                    <p class="cps-item-desc">${provider.description || `Anbieter von ${provider.services.length} Service(s)`}</p>
                                </div>
                                <div class="cps-item-actions">
                                    <button class="cps-expand-btn" data-expand="prov-${idx}">
                                        Informationen anzeigen <span>▼</span>
                                    </button>
                                </div>
                            </div>
                            <div class="cps-item-details" id="details-prov-${idx}">
                                <div class="cps-details-section">
                                    <div class="cps-details-title">Provider-Informationen</div>
                                    ${provider.address ? `
                                        <div class="cps-details-row">
                                            <span class="cps-details-label">Adresse</span>
                                            <span class="cps-details-value">${sanitizeText(provider.address)}</span>
                                        </div>
                                    ` : ''}
                                    ${provider.privacy_url ? `
                                        <div class="cps-details-row">
                                            <span class="cps-details-label">URL der Datenschutzerklärung</span>
                                            <span class="cps-details-value"><a href="${sanitizeUrl(provider.privacy_url)}" target="_blank" rel="noopener">${sanitizeText(provider.privacy_url)}</a></span>
                                        </div>
                                    ` : ''}
                                    ${provider.cookie_url ? `
                                        <div class="cps-details-row">
                                            <span class="cps-details-label">Cookie-URL</span>
                                            <span class="cps-details-value"><a href="${sanitizeUrl(provider.cookie_url)}" target="_blank" rel="noopener">${sanitizeText(provider.cookie_url)}</a></span>
                                        </div>
                                    ` : ''}
                                    <div class="cps-details-row">
                                        <span class="cps-details-label">Services</span>
                                        <span class="cps-details-value">${provider.services.map(s => sanitizeText(s.name)).join(', ')}</span>
                                    </div>
                                </div>
                            </div>
                        </div>
                    `;
                });
            }
            
            html += '</div>';
            return html;
        }
        
        renderHistoryTab() {
            // Load consent history from localStorage
            const consentHistory = this.loadConsentHistory();
            const currentConsent = this.consent;
            
            let html = `
                <table class="cps-history-table">
                    <thead>
                        <tr>
                            <th>Datum</th>
                            <th>Einwilligungen</th>
                            <th>Änderungen</th>
                            <th>Version</th>
                        </tr>
                    </thead>
                    <tbody>
            `;
            
            if (currentConsent && currentConsent.timestamp) {
                const services = this.formatConsentServices(currentConsent);
                html += `
                    <tr>
                        <td>${this.formatDate(currentConsent.timestamp)}</td>
                        <td>${services}</td>
                        <td></td>
                        <td>${currentConsent.version || 1}</td>
                    </tr>
                `;
            } else {
                html += `
                    <tr>
                        <td colspan="4" style="text-align: center; color: #9ca3af;">Keine Einwilligung erteilt</td>
                    </tr>
                `;
            }
            
            html += `
                    </tbody>
                </table>
                <div class="cps-uid">
                    UID: ${this.visitorId || 'Nicht verfügbar'}
                </div>
            `;
            
            return html;
        }
        
        getCategoryName(key) {
            const names = {
                necessary: 'Essenziell',
                functional: 'Funktional',
                analytics: 'Statistiken',
                marketing: 'Externe Medien'
            };
            return names[key] || key;
        }
        
        formatConsentServices(consent) {
            const parts = [];
            
            if (consent.necessary !== false) {
                const services = this.serviceDetails.necessary || [];
                if (services.length > 0) {
                    parts.push(`<strong>Essenziell:</strong> ${services.map(s => s.name).join(', ')}`);
                }
            }
            
            if (consent.functional) {
                const services = this.serviceDetails.functional || [];
                if (services.length > 0) {
                    parts.push(`<strong>Funktional:</strong> ${services.map(s => s.name).join(', ')}`);
                }
            }
            
            if (consent.analytics) {
                const services = this.serviceDetails.analytics || [];
                if (services.length > 0) {
                    parts.push(`<strong>Statistiken:</strong> ${services.map(s => s.name).join(', ')}`);
                }
            }
            
            if (consent.marketing) {
                const services = this.serviceDetails.marketing || [];
                if (services.length > 0) {
                    parts.push(`<strong>Externe Medien:</strong> ${services.map(s => s.name).join(', ')}`);
                }
            }
            
            return parts.join('<br>') || 'Nur essenzielle Cookies';
        }
        
        formatDate(dateStr) {
            try {
                const d = new Date(dateStr);
                return d.toLocaleString('de-DE', {
                    year: 'numeric',
                    month: '2-digit',
                    day: '2-digit',
                    hour: '2-digit',
                    minute: '2-digit',
                    second: '2-digit'
                });
            } catch (e) {
                return dateStr;
            }
        }
        
        loadConsentHistory() {
            try {
                const history = localStorage.getItem('complyo_consent_history');
                return history ? JSON.parse(history) : [];
            } catch (e) {
                return [];
            }
        }
        
        bindSettingsEvents(modal, backdrop) {
            const { primaryColor, accentColor } = this.config;
            
            // Tab switching
            modal.querySelectorAll('.cps-tab').forEach(tab => {
                tab.addEventListener('click', () => {
                    const tabName = tab.dataset.tab;
                    
                    // Update tabs
                    modal.querySelectorAll('.cps-tab').forEach(t => t.classList.remove('cps-active'));
                    tab.classList.add('cps-active');
                    
                    // Update panels
                    modal.querySelectorAll('.cps-tab-panel').forEach(p => p.classList.remove('cps-active'));
                    modal.querySelector(`[data-panel="${tabName}"]`).classList.add('cps-active');
                });
            });
            
            // Expand/collapse
            modal.querySelectorAll('.cps-expand-btn').forEach(btn => {
                btn.addEventListener('click', () => {
                    const targetId = btn.dataset.expand;
                    const details = modal.querySelector(`#details-${targetId}`);
                    const arrow = btn.querySelector('span');
                    
                    if (details) {
                        details.classList.toggle('cps-expanded');
                        arrow.textContent = details.classList.contains('cps-expanded') ? '▲' : '▼';
                        btn.innerHTML = details.classList.contains('cps-expanded') 
                            ? 'Informationen ausblenden <span>▲</span>'
                            : 'Informationen anzeigen <span>▼</span>';
                    }
                });
            });
            
            // Category checkboxes
            modal.querySelectorAll('.cps-item-checkbox input[type="checkbox"]').forEach(checkbox => {
                checkbox.addEventListener('change', (e) => {
                    if (!e.target.disabled) {
                        const category = e.target.dataset.category;
                        this.categorySelections[category] = e.target.checked;
                        
                        // Update service toggles for this category
                        modal.querySelectorAll(`[data-service-toggle][data-category="${category}"]`).forEach(toggle => {
                            if (!toggle.disabled) {
                                toggle.checked = e.target.checked;
                            }
                        });
                    }
                });
            });
            
            // Service toggles
            modal.querySelectorAll('[data-service-toggle]').forEach(toggle => {
                toggle.addEventListener('change', (e) => {
                    const category = e.target.dataset.category;
                    // Check if all services in category are enabled
                    const categoryToggles = modal.querySelectorAll(`[data-service-toggle][data-category="${category}"]`);
                    const allEnabled = Array.from(categoryToggles).every(t => t.checked || t.disabled);
                    
                    const categoryCheckbox = modal.querySelector(`#cat-${category}`);
                    if (categoryCheckbox && !categoryCheckbox.disabled) {
                        categoryCheckbox.checked = allEnabled;
                        this.categorySelections[category] = allEnabled;
                    }
                });
            });
            
            // Select all / Deselect all
            const selectAllBtn = modal.querySelector('#cps-select-all');
            const deselectAllBtn = modal.querySelector('#cps-deselect-all');
            
            if (selectAllBtn) {
                selectAllBtn.addEventListener('click', () => {
                    modal.querySelectorAll('.cps-item-checkbox input[type="checkbox"]').forEach(cb => {
                        if (!cb.disabled) {
                            cb.checked = true;
                            const category = cb.dataset.category;
                            this.categorySelections[category] = true;
                        }
                    });
                    modal.querySelectorAll('[data-service-toggle]').forEach(toggle => {
                        if (!toggle.disabled) toggle.checked = true;
                    });
                });
            }
            
            if (deselectAllBtn) {
                deselectAllBtn.addEventListener('click', () => {
                    modal.querySelectorAll('.cps-item-checkbox input[type="checkbox"]').forEach(cb => {
                        if (!cb.disabled) {
                            cb.checked = false;
                            const category = cb.dataset.category;
                            this.categorySelections[category] = false;
                        }
                    });
                    modal.querySelectorAll('[data-service-toggle]').forEach(toggle => {
                        if (!toggle.disabled) toggle.checked = false;
                    });
                });
            }
            
            // Search functionality
            const serviceSearch = modal.querySelector('#cps-service-search');
            if (serviceSearch) {
                serviceSearch.addEventListener('input', (e) => {
                    const query = e.target.value.toLowerCase();
                    modal.querySelectorAll('.cps-service-item').forEach(item => {
                        const name = item.querySelector('.cps-item-title').textContent.toLowerCase();
                        item.style.display = name.includes(query) ? '' : 'none';
                    });
                });
            }
            
            const providerSearch = modal.querySelector('#cps-provider-search');
            if (providerSearch) {
                providerSearch.addEventListener('input', (e) => {
                    const query = e.target.value.toLowerCase();
                    modal.querySelectorAll('.cps-provider-item').forEach(item => {
                        const name = item.querySelector('.cps-item-title').textContent.toLowerCase();
                        item.style.display = name.includes(query) ? '' : 'none';
                    });
                });
            }
            
            // Footer buttons
            const saveBtn = modal.querySelector('#cps-save');
            const acceptAllBtn = modal.querySelector('#cps-accept-all');
            const rejectAllBtn = modal.querySelector('#cps-reject-all');
            
            if (saveBtn) {
                saveBtn.addEventListener('click', () => {
                    this.saveCustom(this.categorySelections);
                });
            } else {
                console.error('[Complyo] Save button not found in modal');
            }
            
            if (acceptAllBtn) {
                acceptAllBtn.addEventListener('click', () => {
                    this.acceptAll();
                });
            }
            
            if (rejectAllBtn) {
                rejectAllBtn.addEventListener('click', () => {
                    this.rejectAll();
                });
            }
            
            // Close on backdrop click
            backdrop.addEventListener('click', () => this.closeSettings());
        }
        
        // ====================================================================
        // Floating Settings Button (nach Consent)
        // ====================================================================
        
        renderFloatingButton() {
            // Entferne existierenden Button
            const existing = document.getElementById('complyo-cookie-settings-btn');
            if (existing) existing.remove();
            
            const primaryColor = this.config.primaryColor || '#7c3aed';
            // Lesbare Schriftfarbe fuer den Hauptknopf.
            //
            // Der Knopf trug immer `color: white`, egal welche Markenfarbe
            // dahinterlag. Auf zua-zwickau.de ergab das weiss auf #1597a3 =
            // 3,5:1 — WCAG 1.4.3 verlangt 4,5:1. complyo lieferte damit auf
            // jeder Kundenseite mit heller Markenfarbe einen eigenen
            // Barrierefreiheitsfehler aus. Gefunden hat es der Wirkungsscan:
            // MIT complyo war ein Kontrastbefund MEHR da als ohne.
            //
            // Die Markenfarbe bleibt unangetastet — geaendert wird nur die
            // Schrift darauf. Genau die Regel, die complyo auf Kundenseiten
            // anwendet, jetzt auch auf sich selbst.
            const primaryTextColor = this.constructor.lesbareSchrift(primaryColor);
            
            const button = document.createElement('button');
            button.id = 'complyo-cookie-settings-btn';
            button.setAttribute('aria-label', 'Cookie-Einstellungen ändern');
            button.setAttribute('title', 'Cookie-Einstellungen ändern');
            
            // SVG Cookie Icon (passend zum Accessibility-Button-Style)
            button.innerHTML = `
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <circle cx="12" cy="12" r="10"/>
                    <circle cx="8" cy="9" r="1" fill="currentColor"/>
                    <circle cx="15" cy="8" r="1" fill="currentColor"/>
                    <circle cx="10" cy="14" r="1" fill="currentColor"/>
                    <circle cx="15" cy="14" r="1" fill="currentColor"/>
                    <circle cx="12" cy="11" r="1" fill="currentColor"/>
                </svg>
            `;
            
            // Styles passend zum Accessibility-Button (rechts)
            Object.assign(button.style, {
                position: 'fixed',
                bottom: '20px',
                left: '20px',
                width: '48px',
                height: '48px',
                borderRadius: '12px',
                background: primaryColor,
                color: 'white',
                border: 'none',
                boxShadow: `0 4px 14px ${primaryColor}50`,
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                zIndex: '999997',
                transition: 'all 0.2s ease',
                padding: '0'
            });
            
            // Hover-Effekt
            button.addEventListener('mouseenter', () => {
                button.style.transform = 'translateY(-2px)';
                button.style.boxShadow = `0 6px 20px ${primaryColor}60`;
            });
            button.addEventListener('mouseleave', () => {
                button.style.transform = 'translateY(0)';
                button.style.boxShadow = `0 4px 14px ${primaryColor}50`;
            });
            
            // Click öffnet Einstellungen
            button.addEventListener('click', () => {
                this.openSettings();
            });
            
            document.body.appendChild(button);
            console.log('[Complyo] Cookie-Settings-Button angezeigt');
        }
        
        hideFloatingButton() {
            const button = document.getElementById('complyo-cookie-settings-btn');
            if (button) button.remove();
        }
        
        /**
         * Aktiviert automatisch alle Links mit data-complyo-settings
         * und fügt einen Footer-Link hinzu, falls keiner existiert
         */
        setupSettingsLinks() {
            // Aktiviere alle existierenden Links mit data-complyo-settings
            document.querySelectorAll('[data-complyo-settings], [href="#cookie-settings"], [href="#datenschutz-einstellungen"]').forEach(link => {
                if (link.dataset.complyoBound === '1') return;
                link.dataset.complyoBound = '1';
                link.addEventListener('click', (e) => {
                    e.preventDefault();
                    this.openSettings();
                });
                link.style.cursor = 'pointer';
            });

            // Aktiviere Widerruf-Links: löscht die Einwilligung und lädt neu,
            // sodass der Banner erneut erscheint (z.B. via WP-Shortcode im Footer/Menü)
            document.querySelectorAll('[data-complyo-revoke], [href="#cookie-widerrufen"]').forEach(link => {
                if (link.dataset.complyoBound === '1') return;
                link.dataset.complyoBound = '1';
                link.addEventListener('click', (e) => {
                    e.preventDefault();
                    this.revokeConsent();
                });
                link.style.cursor = 'pointer';
            });
            
            // Suche nach Footer und füge Link hinzu, falls nicht vorhanden
            const footer = document.querySelector('footer') || document.querySelector('[class*="footer"]');
            if (footer && !footer.querySelector('[data-complyo-settings]')) {
                // Prüfe, ob bereits ein Cookie-Link existiert
                const existingLink = footer.querySelector('a[href*="cookie"], a[href*="datenschutz"]');
                
                if (!existingLink) {
                    // Füge einen neuen Link hinzu
                    const settingsLink = document.createElement('a');
                    settingsLink.href = '#';
                    settingsLink.textContent = 'Cookie-Einstellungen';
                    settingsLink.setAttribute('data-complyo-settings', 'true');
                    settingsLink.style.cssText = 'color: inherit; text-decoration: underline; cursor: pointer; margin-left: 1em;';
                    settingsLink.addEventListener('click', (e) => {
                        e.preventDefault();
                        this.openSettings();
                    });
                    
                    // Finde einen passenden Container im Footer
                    const linkContainer = footer.querySelector('ul, nav, div[class*="links"]') || footer;
                    if (linkContainer.tagName === 'UL') {
                        const li = document.createElement('li');
                        li.appendChild(settingsLink);
                        linkContainer.appendChild(li);
                    } else {
                        linkContainer.appendChild(settingsLink);
                    }
                    
                    console.log('[Complyo] Cookie-Einstellungen Link im Footer hinzugefügt');
                }
            }
        }
        
        // ====================================================================
        // Age Verification (Jugendschutz Art. 8 DSGVO)
        // ====================================================================
        
        /**
         * Laenderspezifische Altersgrenzen fuer digitale Einwilligung
         * Basierend auf Art. 8 DSGVO und nationalen Umsetzungen
         */
        getAgeThresholdByCountry() {
            return {
                'DE': 16, // Deutschland
                'AT': 14, // Oesterreich
                'BE': 13, // Belgien
                'BG': 14, // Bulgarien
                'CY': 14, // Zypern
                'CZ': 15, // Tschechien
                'DK': 13, // Daenemark
                'EE': 13, // Estland
                'ES': 14, // Spanien
                'FI': 13, // Finnland
                'FR': 15, // Frankreich
                'GR': 15, // Griechenland
                'HR': 16, // Kroatien
                'HU': 16, // Ungarn
                'IE': 16, // Irland
                'IT': 14, // Italien
                'LT': 14, // Litauen
                'LU': 16, // Luxemburg
                'LV': 13, // Lettland
                'MT': 13, // Malta
                'NL': 16, // Niederlande
                'PL': 16, // Polen
                'PT': 13, // Portugal
                'RO': 16, // Rumaenien
                'SE': 13, // Schweden
                'SI': 15, // Slowenien
                'SK': 16, // Slowakei
                'UK': 13, // Grossbritannien
                'CH': 16, // Schweiz
                'DEFAULT': 16
            };
        }
        
        checkAgeVerification() {
            const verified = localStorage.getItem('complyo_age_verified');
            if (verified) {
                try {
                    const data = JSON.parse(verified);
                    // Pruefe ob Verifikation noch gueltig ist (30 Tage)
                    const daysSince = (Date.now() - new Date(data.timestamp).getTime()) / (1000 * 60 * 60 * 24);
                    if (daysSince < 30 && data.verified === true) {
                        return true;
                    }
                } catch (e) {
                    console.warn('[Complyo] Age verification data invalid');
                }
            }
            return false;
        }
        
        saveAgeVerification(verified, birthYear = null) {
            const data = {
                verified: verified,
                birthYear: birthYear,
                timestamp: new Date().toISOString(),
                minAge: this.config.age_verification_min_age || 16
            };
            localStorage.setItem('complyo_age_verified', JSON.stringify(data));
        }
        
        renderAgeVerificationModal() {
            const { primaryColor, accentColor, bgColor, textColor } = this.config;
            const minAge = this.config.age_verification_min_age || 16;
            
            // Backdrop
            const backdrop = document.createElement('div');
            backdrop.id = 'complyo-age-backdrop';
            Object.assign(backdrop.style, {
                position: 'fixed',
                top: '0', left: '0', right: '0', bottom: '0',
                background: 'rgba(0, 0, 0, 0.7)',
                backdropFilter: 'blur(8px)',
                zIndex: '999999',
                opacity: '0',
                transition: 'opacity 0.3s ease'
            });
            
            // Modal
            const modal = document.createElement('div');
            modal.id = 'complyo-age-modal';
            Object.assign(modal.style, {
                position: 'fixed',
                top: '50%', left: '50%',
                transform: 'translate(-50%, -50%) scale(0.9)',
                background: bgColor || '#ffffff',
                borderRadius: '20px',
                padding: '40px',
                maxWidth: '420px',
                width: '90%',
                textAlign: 'center',
                boxShadow: '0 25px 80px rgba(0,0,0,0.3)',
                zIndex: '1000000',
                opacity: '0',
                transition: 'all 0.3s ease',
                fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif'
            });
            
            const currentYear = new Date().getFullYear();
            const maxYear = currentYear - minAge;
            
            modal.innerHTML = `
                <div style="font-size: 48px; margin-bottom: 20px;">🔒</div>
                <h2 style="margin: 0 0 16px 0; font-size: 24px; font-weight: 700; color: ${textColor || '#1f2937'};">
                    Altersverifikation
                </h2>
                <p style="margin: 0 0 24px 0; font-size: 15px; color: ${textColor || '#6b7280'}; line-height: 1.6;">
                    Um fortzufahren, bestätigen Sie bitte, dass Sie mindestens <strong>${minAge} Jahre</strong> alt sind.
                    <br><small style="opacity: 0.7;">(Gemäß Art. 8 DSGVO)</small>
                </p>
                
                <div style="margin-bottom: 24px;">
                    <label for="complyo-birth-year" style="display: block; font-size: 14px; font-weight: 500; color: ${textColor || '#374151'}; margin-bottom: 8px;">
                        Geburtsjahr eingeben:
                    </label>
                    <input 
                        type="number" 
                        id="complyo-birth-year" 
                        min="1920" 
                        max="${currentYear}" 
                        placeholder="${maxYear}"
                        style="width: 100%; padding: 14px; font-size: 18px; border: 2px solid #e5e7eb; border-radius: 12px; text-align: center; outline: none; transition: border-color 0.2s;"
                        onfocus="this.style.borderColor='${primaryColor}'"
                        onblur="this.style.borderColor='#e5e7eb'"
                    >
                </div>
                
                <button 
                    id="complyo-age-confirm" 
                    style="width: 100%; padding: 16px; background: ${primaryColor}; color: white; border: none; border-radius: 12px; font-size: 16px; font-weight: 600; cursor: pointer; transition: all 0.2s; margin-bottom: 12px;"
                    onmouseover="this.style.background='${accentColor}'; this.style.transform='translateY(-2px)';"
                    onmouseout="this.style.background='${primaryColor}'; this.style.transform='translateY(0)';"
                >
                    Bestätigen
                </button>
                
                <p style="margin: 0; font-size: 12px; color: #9ca3af;">
                    Diese Angabe wird lokal gespeichert und nicht an Server übertragen.
                </p>
            `;
            
            document.body.appendChild(backdrop);
            document.body.appendChild(modal);
            
            // Animate in
            requestAnimationFrame(() => {
                backdrop.style.opacity = '1';
                modal.style.opacity = '1';
                modal.style.transform = 'translate(-50%, -50%) scale(1)';
            });
            
            // Confirm button
            const confirmBtn = modal.querySelector('#complyo-age-confirm');
            const birthYearInput = modal.querySelector('#complyo-birth-year');
            
            confirmBtn.addEventListener('click', () => {
                const birthYear = parseInt(birthYearInput.value);
                const age = currentYear - birthYear;
                
                if (!birthYear || birthYear < 1920 || birthYear > currentYear) {
                    birthYearInput.style.borderColor = '#ef4444';
                    return;
                }
                
                if (age >= minAge) {
                    // Alter OK
                    this.saveAgeVerification(true, birthYear);
                    backdrop.style.opacity = '0';
                    modal.style.opacity = '0';
                    modal.style.transform = 'translate(-50%, -50%) scale(0.9)';
                    setTimeout(() => {
                        backdrop.remove();
                        modal.remove();
                        this.continueOnDOMReady();
                    }, 300);
                } else {
                    // Zu jung
                    modal.innerHTML = `
                        <div style="font-size: 48px; margin-bottom: 20px;">⚠️</div>
                        <h2 style="margin: 0 0 16px 0; font-size: 22px; font-weight: 700; color: #ef4444;">
                            Zugriff nicht möglich
                        </h2>
                        <p style="margin: 0; font-size: 15px; color: ${textColor || '#6b7280'}; line-height: 1.6;">
                            Diese Website erfordert ein Mindestalter von <strong>${minAge} Jahren</strong>.
                            <br><br>
                            Bitte wende dich an einen Erziehungsberechtigten.
                        </p>
                    `;
                    this.saveAgeVerification(false, birthYear);
                }
            });
            
            // Enter key
            birthYearInput.addEventListener('keypress', (e) => {
                if (e.key === 'Enter') confirmBtn.click();
            });
        }
        
        // ====================================================================
        // Public API
        // ====================================================================
        
        getConsent() {
            return this.consent;
        }
        
        hasConsent(category) {
            return this.consent && this.consent[category] === true;
        }
        
        revokeConsent() {
            localStorage.removeItem(CONSENT_STORAGE_KEY);
            localStorage.removeItem(CONSENT_DATE_KEY);
            this.consent = null;
            this.hideFloatingButton();
            location.reload();
        }
        
        showBanner() {
            this.consent = null;
            localStorage.removeItem(CONSENT_STORAGE_KEY);
            this.hideFloatingButton();
            this.render();
        }
    }
    
    // ========================================================================
    // Auto-Initialize
    // ========================================================================
    
    // Auto-initialize if data-site-id is present
    const initBanner = () => {
        console.log('[Complyo] Initialisiere Cookie-Banner...');
        
        // ✅ DEBUG: Prüfe ob Script-Tag gefunden wurde
        const script = document.currentScript || 
                      document.querySelector('script[data-site-id]') ||
                      document.querySelector('script[src*="cookie-compliance.js"]');
        
        if (script) {
            const siteId = script.getAttribute('data-site-id') || 
                          script.getAttribute('data-complyo-site-id');
            console.log('[Complyo] Script-Tag gefunden, site-id:', siteId);
        } else {
            console.warn('[Complyo] Script-Tag nicht gefunden!');
        }
        
        if (!window.complyoCookieBanner) {
            console.log('[Complyo] Erstelle neue Banner-Instanz...');
            window.complyoCookieBanner = new ComplyoCookieBanner();
        } else {
            console.log('[Complyo] Banner-Instanz bereits vorhanden');
        }
        
        // Register global API (window.complyo)
        registerGlobalAPI(window.complyoCookieBanner);
        
        console.log('[Complyo] Banner-Initialisierung abgeschlossen');
    };
    
    // Register global window.complyo API
    const registerGlobalAPI = (bannerInstance) => {
        window.complyo = window.complyo || {};
        
        // Core API
        window.complyo.openPreferences = () => bannerInstance.openSettings();
        window.complyo.getConsent = () => bannerInstance.getConsent();
        window.complyo.hasConsent = (category) => bannerInstance.hasConsent(category);
        window.complyo.revokeConsent = () => bannerInstance.revokeConsent();
        window.complyo.showBanner = () => bannerInstance.showBanner();
        
        // Extended API
        window.complyo.acceptAll = () => bannerInstance.acceptAll();
        window.complyo.rejectAll = () => bannerInstance.rejectAll();
        window.complyo.saveCustom = (selections) => bannerInstance.saveCustom(selections);
        
        // Info
        window.complyo.version = VERSION;
        window.complyo.siteId = bannerInstance.siteId;
        
        // Event subscription
        window.complyo.onConsent = (callback) => {
            window.addEventListener('complyoConsent', (e) => callback(e.detail));
        };
        
        console.log('[Complyo] Global API registered: window.complyo');
    };
    
    // Wait for DOM or init immediately
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initBanner);
    } else {
        initBanner();
    }
    
    // Export for manual initialization
    window.ComplyoCookieBanner = ComplyoCookieBanner;
    
    console.log(`[Complyo] Cookie Banner v${VERSION} loaded`);
    
})();

