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
    
    const VERSION = '3.0.3';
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
            continueWithout: 'Nur notwendige',
            settingsLink: 'Einstellungen',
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
                this.meldeFlaeche();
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
        
        /**
         * Farben, aus denen Banner und Einstellungsfenster gebaut sind.
         *
         * Alles leitet sich aus den vier Angaben der Konfiguration ab (Grund,
         * Schrift, Hauptfarbe, Akzent). Linien, leise Flaechen und die Spur der
         * Schalter sind Mischungen aus Schrift und Grund, damit das Fenster auf
         * hellem wie auf dunklem Grund ruhig bleibt und keine feste Graustufe
         * neben einer Kundenfarbe steht.
         */
        palette() {
            const K = this.constructor;
            const hexOk = (v) => typeof v === 'string' && K._kanaele(v) !== null;
            const bgColor = hexOk(this.config.bgColor) ? this.config.bgColor.trim() : DEFAULT_CONFIG.bgColor;
            const textColor = hexOk(this.config.textColor) ? this.config.textColor.trim() : DEFAULT_CONFIG.textColor;
            const primaryColor = hexOk(this.config.primaryColor) ? this.config.primaryColor.trim() : DEFAULT_CONFIG.primaryColor;
            const mische = (anteil) => {
                const a = K._kanaele(textColor), b = K._kanaele(bgColor);
                return K._hex(a.map((v, i) => v * anteil + b[i] * (1 - anteil)));
            };
            // Spur eines ausgeschalteten Schalters: gerade so kraeftig, dass sie
            // sich mit 3:1 vom Grund abhebt (WCAG 1.4.11), nicht kraeftiger.
            let spur = mische(0.4);
            for (let a = 0.4; a <= 1.0001; a += 0.05) {
                spur = mische(a);
                const k = K.kontrast(spur, bgColor);
                if (k !== null && k >= 3) break;
            }
            return {
                bgColor, textColor, primaryColor,
                primaryTextColor: K.lesbareSchrift(primaryColor),
                primaryRand: K.knopfRand(primaryColor, bgColor),
                linkColor: K.lesbareMarkenschrift(primaryColor, bgColor),
                leiseColor: K.gedaempfteSchrift(textColor, bgColor),
                linie: mische(0.14),
                flaeche: mische(0.05),
                spur
            };
        }

        /**
         * Macht aus dem Stil-Text Regeln, die eine Kundenseite nicht
         * ueberschreibt: jede Angabe bekommt !important.
         *
         * Themes stellen Knoepfe, Ueberschriften und Listen gern global und mit
         * !important um (spedition-mahn.de: alle drei Bannerknoepfe goldgelb mit
         * Theme-Schatten, panoart360.de: Fokusrahmen entfernt). Eine Regel ohne
         * !important verliert dagegen, egal wie genau der Selektor ist. Die
         * Angaben in @keyframes bleiben, wie sie sind: dort macht !important
         * die Angabe ungueltig.
         */
        static hart(css) {
            // Zwei Kennungen, die es nie gibt: sie heben jede Auswahl ueber alles,
            // was ein Theme mit Klassen und einer Kennung erreicht. Ohne sie gewinnt
            // "button:hover { background: … !important }" der Seite gegen unsere
            // Regel mit nur einer Klasse (gemessen auf spedition-mahn.de, 04.12.2026).
            const SCHUB = ':not(#complyo-0):not(#complyo-1)';
            const wichtig = (angaben) => {
                let a = angaben;
                if (a.trim() && !a.trim().endsWith(';')) a = a.replace(/\s*$/, ';');
                return a.replace(/;/g, ' !important;')
                    .replace(/(\s*!important)+\s*!important/g, ' !important');
            };
            const staerke = (auswahl) => {
                const teile = [];
                let tiefe = 0, start = 0;
                for (let i = 0; i < auswahl.length; i++) {
                    const z = auswahl[i];
                    if (z === '(' || z === '[') tiefe++;
                    else if (z === ')' || z === ']') tiefe--;
                    else if (z === ',' && tiefe === 0) { teile.push(auswahl.slice(start, i)); start = i + 1; }
                }
                teile.push(auswahl.slice(start));
                return teile.map((t) => {
                    const e = t.trim();
                    if (!e) return e;
                    // Pseudoelemente (::before) muessen am Ende stehen bleiben.
                    const p = e.indexOf('::');
                    return p === -1 ? e + SCHUB : e.slice(0, p) + SCHUB + e.slice(p);
                }).filter(Boolean).join(', ');
            };
            const lauf = (stueck) => {
                let aus = '', i = 0;
                while (i < stueck.length) {
                    const auf = stueck.indexOf('{', i);
                    if (auf === -1) { aus += stueck.slice(i); break; }
                    let tiefe = 1, j = auf + 1;
                    while (j < stueck.length && tiefe > 0) {
                        if (stueck[j] === '{') tiefe++;
                        else if (stueck[j] === '}') tiefe--;
                        j++;
                    }
                    if (tiefe > 0) { aus += stueck.slice(i); break; }
                    const kopf = stueck.slice(i, auf), rumpf = stueck.slice(auf + 1, j - 1), k = kopf.trim();
                    if (/^@(-webkit-)?keyframes/i.test(k) || /^@font-face/i.test(k)) {
                        // !important macht eine Angabe in @keyframes ungueltig.
                        aus += kopf + '{' + rumpf + '}';
                    } else if (k.charAt(0) === '@') {
                        aus += kopf + '{' + lauf(rumpf) + '}';
                    } else {
                        aus += '\n' + staerke(kopf) + ' {' + wichtig(rumpf) + '}';
                    }
                    i = j;
                }
                return aus;
            };
            return lauf(String(css).replace(/\/\*[\s\S]*?\*\//g, ''));
        }

        getStyles() {
            const { bgColor, textColor, primaryColor, primaryTextColor, primaryRand,
                    linkColor, leiseColor, linie } = this.palette();

            return this.constructor.hart(`
                /* Complyo Cookie Banner v${VERSION} */
                .complyo-cookie-banner {
                    font-family: var(--complyo-font, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif);
                    font-size: 15px;
                    line-height: 1.55;
                    color: ${textColor};
                    text-align: left;
                    -webkit-font-smoothing: antialiased;
                }

                /* Alles im Banner beginnt beim Standard des Browsers, nicht bei
                   den Regeln der Kundenseite. */
                .complyo-cookie-banner * {
                    all: revert;
                    box-sizing: border-box;
                    font-family: inherit;
                }

                .complyo-cookie-banner.complyo-pausiert {
                    display: none;
                }

                /* Leiste unten oder oben */
                .complyo-banner-layout {
                    display: block;
                    position: fixed;
                    left: 0;
                    right: 0;
                    z-index: 999999;
                    background: ${bgColor};
                    color: ${textColor};
                    padding: 24px 28px 16px;
                    border: 0 solid ${linie};
                    box-shadow: 0 -12px 40px rgba(0, 0, 0, 0.14);
                    opacity: 0;
                    transition: opacity 0.25s ease, transform 0.3s ease;
                    max-height: 85vh;
                    overflow-y: auto;
                }

                .complyo-banner-layout.complyo-position-bottom {
                    bottom: 0;
                    border-top-width: 1px;
                    transform: translateY(24px);
                }

                .complyo-banner-layout.complyo-position-top {
                    top: 0;
                    border-bottom-width: 1px;
                    box-shadow: 0 12px 40px rgba(0, 0, 0, 0.14);
                    transform: translateY(-24px);
                }

                .complyo-banner-layout.complyo-show {
                    opacity: 1;
                    transform: translateY(0);
                }

                /* Fenster in der Mitte */
                .complyo-box-layout {
                    display: block;
                    position: fixed;
                    top: 50%;
                    left: 50%;
                    transform: translate(-50%, -48%);
                    z-index: 1000000;
                    width: calc(100% - 32px);
                    max-width: 680px;
                    max-height: 88vh;
                    overflow-y: auto;
                    background: ${bgColor};
                    color: ${textColor};
                    padding: 30px 32px 18px;
                    border: 1px solid ${linie};
                    border-radius: var(--complyo-radius-card, 12px);
                    box-shadow: 0 24px 70px rgba(0, 0, 0, 0.28);
                    opacity: 0;
                    transition: opacity 0.25s ease, transform 0.3s ease;
                }

                .complyo-box-layout.complyo-show {
                    opacity: 1;
                    transform: translate(-50%, -50%);
                }

                .complyo-backdrop {
                    display: block;
                    position: fixed;
                    top: 0;
                    left: 0;
                    right: 0;
                    bottom: 0;
                    background: rgba(17, 20, 24, 0.55);
                    z-index: 999998;
                    opacity: 0;
                    transition: opacity 0.25s ease;
                }

                .complyo-backdrop.complyo-show {
                    opacity: 1;
                }

                .complyo-content {
                    display: block;
                    max-width: 1160px;
                    margin: 0 auto;
                }

                .complyo-main {
                    display: grid;
                    grid-template-columns: minmax(0, 1fr) 300px;
                    gap: 28px 40px;
                    align-items: center;
                }

                .complyo-box-layout .complyo-main {
                    grid-template-columns: minmax(0, 1fr);
                    gap: 24px;
                }

                .complyo-text {
                    display: block;
                    min-width: 0;
                }

                .complyo-title {
                    display: block;
                    margin: 0 0 10px;
                    padding: 0;
                    font-size: 21px;
                    font-weight: 700;
                    line-height: 1.25;
                    letter-spacing: -0.01em;
                    color: ${textColor};
                }

                /* Der Text scrollt in seinem Feld, Titel und Knoepfe bleiben
                   stehen. So fuellt ein langer Einwilligungstext nie die Seite. */
                .complyo-lesetext {
                    display: block;
                    max-height: 132px;
                    overflow-y: auto;
                    padding: 0 12px 22px 0;
                    scrollbar-width: thin;
                    scrollbar-color: ${linie} transparent;
                    -webkit-mask-image: linear-gradient(to bottom, #000 calc(100% - 26px), transparent);
                    mask-image: linear-gradient(to bottom, #000 calc(100% - 26px), transparent);
                }

                .complyo-box-layout .complyo-lesetext {
                    max-height: min(34vh, 250px);
                }

                .complyo-description {
                    display: block;
                    margin: 0 0 10px;
                    padding: 0;
                    font-size: 14.5px;
                    font-weight: 400;
                    line-height: 1.6;
                    color: ${leiseColor};
                    white-space: pre-line;
                }

                .complyo-description:last-child {
                    margin-bottom: 0;
                }

                .complyo-description a {
                    color: ${linkColor};
                    text-decoration: underline;
                }

                .complyo-age-notice {
                    display: block;
                    margin: 10px 0 0;
                    padding: 10px 14px;
                    border-left: 3px solid ${linie};
                    font-size: 14px;
                    line-height: 1.55;
                    color: ${leiseColor};
                }

                .complyo-actions {
                    display: grid;
                    grid-template-columns: minmax(0, 1fr);
                    gap: 10px;
                }

                /* Im Fenster: Annehmen und Ablehnen nebeneinander, die
                   Einstellungen in voller Breite darunter. Drei Spalten waeren
                   fuer die langen Beschriftungen zu schmal. */
                .complyo-box-layout .complyo-actions {
                    grid-template-columns: repeat(2, minmax(0, 1fr));
                    gap: 12px;
                }

                /* Drei gleich grosse Knoepfe: Annehmen und Ablehnen sehen gleich
                   aus, keiner ist der leichtere Weg. */
                .complyo-btn {
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    width: 100%;
                    min-height: 48px;
                    margin: 0;
                    padding: 10px 16px;
                    font-size: 15px;
                    font-weight: 600;
                    line-height: 1.25;
                    letter-spacing: 0;
                    text-align: center;
                    text-transform: none;
                    text-decoration: none;
                    text-shadow: none;
                    white-space: normal;
                    overflow-wrap: break-word;
                    hyphens: manual;
                    cursor: pointer;
                    border: 1px solid transparent;
                    border-radius: var(--complyo-radius-btn, 10px);
                    box-shadow: none;
                    transition: filter 0.15s ease, background-color 0.15s ease;
                    -webkit-appearance: none;
                    appearance: none;
                }

                .complyo-btn-primary {
                    background: ${primaryColor};
                    color: ${primaryTextColor};
                    border-color: ${primaryRand};
                }

                .complyo-btn-secondary {
                    background: ${primaryColor};
                    color: ${primaryTextColor};
                    border-color: ${primaryRand};
                }

                .complyo-btn-primary:hover,
                .complyo-btn-secondary:hover {
                    filter: brightness(0.93);
                }

                .complyo-btn-link {
                    background: transparent;
                    color: ${linkColor};
                    border-color: ${linie};
                }

                .complyo-btn-link:hover {
                    border-color: ${linkColor};
                }

                .complyo-box-layout .complyo-btn-link {
                    grid-column: 1 / -1;
                }

                .complyo-btn:focus-visible,
                .complyo-footer a:focus-visible,
                .complyo-branding-link:focus-visible,
                .complyo-lesetext:focus-visible {
                    outline: 2px solid ${linkColor};
                    outline-offset: 2px;
                }

                .complyo-fuss {
                    display: flex;
                    flex-wrap: wrap;
                    align-items: center;
                    justify-content: space-between;
                    gap: 8px 24px;
                    margin: 18px 0 0;
                    padding: 14px 0 0;
                    border-top: 1px solid ${linie};
                }

                .complyo-footer {
                    display: flex;
                    flex-wrap: wrap;
                    gap: 6px 20px;
                    font-size: 13.5px;
                }

                .complyo-footer a {
                    color: ${leiseColor};
                    text-decoration: underline;
                    text-underline-offset: 3px;
                }

                .complyo-footer a:hover {
                    color: ${textColor};
                }

                .complyo-branding {
                    display: flex;
                    align-items: center;
                    gap: 6px;
                    font-size: 12px;
                    line-height: 1;
                }

                .complyo-branding-prefix {
                    color: ${leiseColor};
                }

                .complyo-branding-link {
                    display: inline-flex;
                    align-items: center;
                    text-decoration: none;
                }

                .complyo-branding-logo {
                    display: block;
                    height: 14px;
                    width: auto;
                    max-width: 90px;
                    margin: 0;
                    padding: 0;
                    border: 0;
                    border-radius: 0;
                    box-shadow: none;
                }

                @media (max-width: 860px) {
                    .complyo-main {
                        grid-template-columns: minmax(0, 1fr);
                        gap: 20px;
                    }
                }

                @media (max-width: 600px) {
                    .complyo-banner-layout {
                        padding: 20px 18px 12px;
                    }
                    .complyo-box-layout {
                        padding: 22px 20px 14px;
                        width: calc(100% - 20px);
                        max-height: 92vh;
                    }
                    .complyo-box-layout .complyo-actions {
                        grid-template-columns: minmax(0, 1fr);
                        gap: 10px;
                    }
                    .complyo-box-layout .complyo-btn-link {
                        grid-column: auto;
                    }
                    .complyo-title {
                        font-size: 19px;
                    }
                    .complyo-lesetext,
                    .complyo-box-layout .complyo-lesetext {
                        max-height: 30vh;
                    }
                    .complyo-fuss {
                        margin-top: 14px;
                        padding-top: 12px;
                    }
                }

                @media (prefers-reduced-motion: reduce) {
                    .complyo-banner-layout,
                    .complyo-box-layout,
                    .complyo-backdrop {
                        transition: none;
                    }
                }
            `);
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

            // Der Einwilligungstext steht in einem eigenen Feld, das scrollt.
            // tabindex und role: wer die Maus nicht benutzt, kaeme sonst nicht
            // an die unteren Zeilen.
            banner.innerHTML = `
                <div class="complyo-content">
                    <div class="complyo-main">
                        <div class="complyo-text">
                            <h2 id="complyo-banner-title" class="complyo-title">${sanitizeText(t.title)}</h2>
                            <div class="complyo-lesetext" tabindex="0" role="region" aria-label="${sanitizeText(this.ui('hinweistext'))}">
                                <p id="complyo-banner-desc" class="complyo-description">${sanitizeText(t.description)}</p>
                                ${t.description2 ? `<p class="complyo-description">${sanitizeText(t.description2)}</p>` : ''}
                                ${t.ageNotice ? `<div class="complyo-age-notice">${sanitizeText(t.ageNotice)}</div>` : ''}
                            </div>
                        </div>
                        <div class="complyo-actions">
                            <button
                                type="button"
                                id="complyo-accept-all"
                                class="complyo-btn complyo-btn-primary complyo-btn-${sanitizeText(this.config.buttonStyle)}"
                                aria-label="${sanitizeText(t.acceptAll)}"
                            >${sanitizeText(t.acceptAll)}</button>
                            <button
                                type="button"
                                id="complyo-reject-all"
                                class="complyo-btn complyo-btn-secondary complyo-btn-${sanitizeText(this.config.buttonStyle)}"
                                aria-label="${sanitizeText(t.continueWithout)}"
                            >${sanitizeText(t.continueWithout)}</button>
                            <button
                                type="button"
                                id="complyo-settings"
                                class="complyo-btn complyo-btn-link complyo-btn-${sanitizeText(this.config.buttonStyle)}"
                                aria-label="${sanitizeText(t.settingsLink)}"
                            >${sanitizeText(t.settingsLink)}</button>
                        </div>
                    </div>
                    <div class="complyo-fuss">
                        <div class="complyo-footer">
                            <a href="${privacyUrl}" target="_blank" rel="noopener">${sanitizeText(t.privacyPolicy)}</a>
                            <a href="${cookiePolicyUrl}" target="_blank" rel="noopener">${sanitizeText(t.cookiePolicy)}</a>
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
        
        /**
         * Sagt den anderen eigenen Widgets, dass Banner oder Einstellungs-
         * fenster gekommen oder gegangen sind. Der Barrierefreiheits-Knopf
         * haengt mit dem hoechsten z-index an <html> und laege sonst ueber
         * der Flaeche; er rueckt daraufhin aus dem Weg (accessibility-v6.js,
         * startEinwilligungsWaechter).
         */
        meldeFlaeche() {
            try {
                document.dispatchEvent(new CustomEvent('complyo:einwilligungsflaeche'));
            } catch (e) { /* alte Browser: der Knopf beobachtet zusaetzlich <body> */ }
        }

        openSettings() {
            // Ein zweiter Klick (Fussleistenlink, schwebender Knopf) oeffnet kein
            // zweites Fenster ueber dem ersten.
            if (document.getElementById('complyo-settings-modal')) return;
            this.settingsOpen = true;
            this._fokusVorEinstellungen = document.activeElement;
            // Solange die Einstellungen offen sind, tritt der Banner zurueck.
            // "Zurueck" bringt ihn wieder.
            const banner = document.querySelector('.complyo-cookie-banner');
            if (banner) banner.classList.add('complyo-pausiert');
            this.renderSettingsModal();
            this.meldeFlaeche();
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
                banner.querySelectorAll('.complyo-show').forEach((el) => el.classList.remove('complyo-show'));
                this.meldeFlaeche();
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
                modal.classList.remove('cps-show');
                // Die Kennung sofort freigeben: wer gleich wieder oeffnet, bekommt
                // ein neues Fenster und nicht das, das gerade ausblendet.
                modal.removeAttribute('id');
                setTimeout(() => modal.remove(), 200);
            }

            if (backdrop) {
                backdrop.classList.remove('cps-show');
                backdrop.removeAttribute('id');
                setTimeout(() => backdrop.remove(), 200);
            }

            if (this._einstellungenTaste) {
                document.removeEventListener('keydown', this._einstellungenTaste, true);
                this._einstellungenTaste = null;
            }

            // Der Banner kommt zurueck, falls er noch auf eine Entscheidung wartet.
            const banner = document.querySelector('.complyo-cookie-banner');
            if (banner) banner.classList.remove('complyo-pausiert');

            const zurueck = this._fokusVorEinstellungen;
            this._fokusVorEinstellungen = null;
            if (this.settingsOpen && zurueck && document.contains(zurueck) && typeof zurueck.focus === 'function') {
                try { zurueck.focus(); } catch (e) { /* Fokus ist Komfort, kein Muss */ }
            }

            this.settingsOpen = false;
            this.meldeFlaeche();
        }

        renderSettingsModal() {
            this.selectedServices = this.selectedServices || {};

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
            modal.setAttribute('tabindex', '-1');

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

            try { modal.focus({ preventScroll: true }); } catch (e) { /* aeltere Browser */ }
        }

        injectSettingsStyles() {
            if (document.getElementById('complyo-settings-styles')) return;

            // Jede Farbe ist gegen den Grund des Fensters gerechnet, nicht
            // geraten: Schrift AUF der Markenfarbe (Knoepfe, Schalter) und
            // Markenfarbe ALS Schrift (aktiver Reiter, Links). Bis zum 18.09.2026
            // stand beides fest verdrahtet im Stil (weiss auf #25bac8 = 2,34:1).
            const { bgColor, textColor, primaryColor, primaryTextColor, primaryRand,
                    linkColor, leiseColor, linie, flaeche, spur } = this.palette();

            const style = document.createElement('style');
            style.id = 'complyo-settings-styles';
            style.textContent = this.constructor.hart(`
                /* Complyo Einstellungsfenster v${VERSION} */
                .cps-backdrop {
                    display: block;
                    position: fixed;
                    top: 0;
                    left: 0;
                    right: 0;
                    bottom: 0;
                    background: rgba(17, 20, 24, 0.55);
                    /* MUSS ueber dem Banner liegen (Box-Layout = 1000000). */
                    z-index: 2147483646;
                    opacity: 0;
                    transition: opacity 0.2s ease;
                }
                .cps-backdrop.cps-show {
                    opacity: 1;
                }

                .cps-modal {
                    position: fixed;
                    top: 50%;
                    left: 50%;
                    transform: translate(-50%, -49%);
                    display: flex;
                    flex-direction: column;
                    width: calc(100% - 32px);
                    max-width: 720px;
                    max-height: min(90vh, 780px);
                    margin: 0;
                    padding: 0;
                    overflow: hidden;
                    /* ueber Banner (1000000) UND eigenem Hintergrund */
                    z-index: 2147483647;
                    background: ${bgColor};
                    color: ${textColor};
                    border: 1px solid ${linie};
                    border-radius: var(--complyo-radius-card, 12px);
                    box-shadow: 0 24px 70px rgba(0, 0, 0, 0.3);
                    font-family: var(--complyo-font, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif);
                    font-size: 15px;
                    line-height: 1.55;
                    text-align: left;
                    opacity: 0;
                    transition: opacity 0.2s ease, transform 0.2s ease;
                    outline: none;
                    -webkit-font-smoothing: antialiased;
                }
                .cps-modal.cps-show {
                    opacity: 1;
                    transform: translate(-50%, -50%);
                }

                /* Alles im Fenster beginnt beim Standard des Browsers, nicht bei
                   den Regeln der Kundenseite. */
                .cps-modal * {
                    all: revert;
                    box-sizing: border-box;
                    font-family: inherit;
                }

                /* Kopf */
                .cps-header {
                    display: flex;
                    align-items: center;
                    justify-content: space-between;
                    gap: 16px;
                    flex: 0 0 auto;
                    padding: 22px 28px 18px;
                }
                .cps-header-left {
                    display: flex;
                    align-items: center;
                    gap: 14px;
                    min-width: 0;
                }
                .cps-logo {
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    flex: 0 0 auto;
                    width: 34px;
                    height: 34px;
                    background: ${primaryColor};
                    color: ${primaryTextColor};
                    border: 1px solid ${primaryRand};
                    border-radius: 50%;
                    font-weight: 700;
                    font-size: 15px;
                    line-height: 1;
                }
                /* Logo der Website statt des Buchstabens. */
                .cps-logo-bild {
                    display: inline-flex;
                    align-items: center;
                    flex: 0 0 auto;
                    height: 34px;
                    max-width: 150px;
                }
                .cps-logo-bild img {
                    display: block;
                    width: auto;
                    height: auto;
                    max-width: 150px;
                    max-height: 34px;
                    margin: 0;
                    padding: 0;
                    border: 0;
                    border-radius: 0;
                    box-shadow: none;
                    object-fit: contain;
                }
                /* Fuer dunklen Grund gezeichnetes (helles) Logo: dunkle Unterlage,
                   sonst waere es auf einem hellen Fenster unsichtbar. */
                .cps-logo-bild--dunkel {
                    background: #111827;
                    border-radius: 8px;
                    padding: 5px 9px;
                }
                .cps-logo-bild--dunkel img {
                    max-height: 24px;
                    max-width: 132px;
                }
                .cps-title {
                    display: block;
                    margin: 0;
                    padding: 0;
                    font-size: 20px;
                    font-weight: 700;
                    line-height: 1.25;
                    letter-spacing: -0.01em;
                    color: ${textColor};
                }

                /* Reiter: eine Kategorie je Reiter */
                .cps-tabs {
                    display: flex;
                    flex: 0 0 auto;
                    gap: 4px;
                    margin: 0;
                    padding: 0 20px;
                    border-top: 1px solid ${linie};
                    border-bottom: 1px solid ${linie};
                    overflow-x: auto;
                    scrollbar-width: none;
                }
                .cps-tabs::-webkit-scrollbar {
                    display: none;
                }
                .cps-tab {
                    display: block;
                    flex: 0 0 auto;
                    position: relative;
                    margin: 0;
                    padding: 15px 12px;
                    background: transparent;
                    color: ${leiseColor};
                    border: 0;
                    border-radius: 0;
                    box-shadow: none;
                    font-size: 15px;
                    font-weight: 600;
                    line-height: 1.3;
                    letter-spacing: 0;
                    text-transform: none;
                    text-shadow: none;
                    white-space: nowrap;
                    cursor: pointer;
                    -webkit-appearance: none;
                    appearance: none;
                }
                .cps-tab::after {
                    content: "";
                    position: absolute;
                    left: 12px;
                    right: 12px;
                    bottom: -1px;
                    height: 3px;
                    background: transparent;
                    border-radius: 3px 3px 0 0;
                }
                .cps-tab:hover {
                    color: ${textColor};
                }
                .cps-tab.cps-active {
                    color: ${linkColor};
                }
                .cps-tab.cps-active::after {
                    background: ${linkColor};
                }

                /* Inhalt */
                .cps-content {
                    display: block;
                    flex: 1 1 auto;
                    min-height: 0;
                    overflow-y: auto;
                    padding: 20px 28px 8px;
                    scrollbar-width: thin;
                    scrollbar-color: ${linie} transparent;
                }
                .cps-intro {
                    display: block;
                    margin: 0;
                    padding: 0 0 18px;
                    border-bottom: 1px solid ${linie};
                    font-size: 14.5px;
                    line-height: 1.6;
                    color: ${leiseColor};
                }
                .cps-tab-panel {
                    display: none;
                }
                .cps-tab-panel.cps-active {
                    display: block;
                }

                /* Kategorie: Name, Erklaerung, Schalter */
                .cps-kategorie {
                    display: flex;
                    align-items: flex-start;
                    justify-content: space-between;
                    gap: 24px;
                    padding: 18px 0;
                }
                .cps-kategorie-text {
                    display: block;
                    min-width: 0;
                }
                .cps-item-title {
                    display: block;
                    margin: 0 0 4px;
                    padding: 0;
                    font-size: 16px;
                    font-weight: 700;
                    line-height: 1.3;
                    letter-spacing: 0;
                    text-transform: none;
                    color: ${textColor};
                }
                .cps-item-desc {
                    display: block;
                    margin: 0;
                    padding: 0;
                    font-size: 14.5px;
                    line-height: 1.6;
                    color: ${leiseColor};
                }

                /* Dienst: aufklappbare Zeile mit eigenem Schalter */
                .cps-dienst {
                    display: block;
                    border-top: 1px solid ${linie};
                }
                .cps-dienst-kopf {
                    display: flex;
                    align-items: center;
                    justify-content: space-between;
                    gap: 16px;
                }
                .cps-expand-btn {
                    display: flex;
                    align-items: center;
                    flex: 1 1 auto;
                    gap: 12px;
                    min-width: 0;
                    min-height: 52px;
                    margin: 0;
                    padding: 12px 0;
                    background: transparent;
                    color: ${textColor};
                    border: 0;
                    border-radius: 0;
                    box-shadow: none;
                    font-size: 15px;
                    font-weight: 600;
                    line-height: 1.3;
                    letter-spacing: 0;
                    text-align: left;
                    text-transform: none;
                    text-shadow: none;
                    white-space: normal;
                    cursor: pointer;
                    -webkit-appearance: none;
                    appearance: none;
                }
                /* Pfeil aus zwei Kanten statt als SVG: der Pfad eines SVG ist in
                   Chromium eine CSS-Eigenschaft und fiele dem Zuruecksetzen oben
                   zum Opfer. */
                .cps-pfeil {
                    display: block;
                    flex: 0 0 auto;
                    width: 8px;
                    height: 8px;
                    margin: 0 4px 0 2px;
                    border: 0 solid ${leiseColor};
                    border-top-width: 2px;
                    border-right-width: 2px;
                    transform: rotate(45deg);
                    transition: transform 0.15s ease;
                }
                .cps-expand-btn[aria-expanded="true"] .cps-pfeil {
                    transform: rotate(135deg);
                }
                .cps-dienst-name {
                    display: block;
                    min-width: 0;
                    overflow-wrap: anywhere;
                }

                .cps-item-details {
                    display: none;
                    margin: 0;
                    padding: 2px 0 18px 28px;
                }
                .cps-item-details.cps-expanded {
                    display: block;
                }
                .cps-details-row {
                    display: grid;
                    grid-template-columns: 170px minmax(0, 1fr);
                    gap: 4px 20px;
                    margin: 0;
                    padding: 6px 0;
                    font-size: 14.5px;
                    line-height: 1.55;
                }
                .cps-details-row--link {
                    grid-template-columns: minmax(0, 1fr);
                    padding-top: 10px;
                }
                .cps-details-label {
                    display: block;
                    margin: 0;
                    padding: 0;
                    font-weight: 600;
                    color: ${leiseColor};
                }
                .cps-details-value {
                    display: block;
                    margin: 0;
                    padding: 0;
                    color: ${textColor};
                    overflow-wrap: anywhere;
                }
                .cps-details-value a,
                .cps-item-desc a {
                    color: ${linkColor};
                    text-decoration: underline;
                    text-underline-offset: 3px;
                }
                .cps-code {
                    display: inline-block;
                    margin: 0 4px 4px 0;
                    padding: 1px 7px;
                    background: ${flaeche};
                    color: ${textColor};
                    border: 0;
                    border-radius: 4px;
                    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace;
                    font-size: 13px;
                    line-height: 1.6;
                }

                .cps-ungeprueft {
                    display: block;
                    border-top: 1px solid ${linie};
                    padding: 16px 0 8px;
                }
                .cps-details-title {
                    display: block;
                    margin: 0 0 6px;
                    padding: 0;
                    font-size: 14.5px;
                    font-weight: 700;
                    color: ${textColor};
                }
                .cps-leer {
                    display: block;
                    margin: 0;
                    padding: 16px 0;
                    border-top: 1px solid ${linie};
                    font-size: 14.5px;
                    color: ${leiseColor};
                }

                /* Schalter */
                .cps-toggle {
                    display: inline-block;
                    flex: 0 0 auto;
                    position: relative;
                    width: 52px;
                    height: 30px;
                    margin: 0;
                    padding: 0;
                    cursor: pointer;
                }
                .cps-toggle--klein {
                    width: 44px;
                    height: 26px;
                }
                .cps-toggle input {
                    position: absolute;
                    top: 0;
                    left: 0;
                    width: 100%;
                    height: 100%;
                    margin: 0;
                    padding: 0;
                    border: 0;
                    opacity: 0;
                    cursor: pointer;
                    z-index: 1;
                    -webkit-appearance: none;
                    appearance: none;
                }
                .cps-toggle-slider {
                    display: block;
                    position: absolute;
                    top: 0;
                    left: 0;
                    right: 0;
                    bottom: 0;
                    background: ${spur};
                    border: 1px solid ${spur};
                    border-radius: 100px;
                    transition: background-color 0.15s ease, border-color 0.15s ease;
                }
                .cps-toggle-slider::before {
                    content: "";
                    position: absolute;
                    top: 3px;
                    left: 3px;
                    width: 22px;
                    height: 22px;
                    background: ${bgColor};
                    border-radius: 50%;
                    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.25);
                    transition: transform 0.15s ease, background-color 0.15s ease;
                }
                .cps-toggle--klein .cps-toggle-slider::before {
                    width: 18px;
                    height: 18px;
                }
                .cps-toggle input:checked + .cps-toggle-slider {
                    background: ${primaryColor};
                    border-color: ${primaryRand === 'transparent' ? primaryColor : primaryRand};
                }
                .cps-toggle input:checked + .cps-toggle-slider::before {
                    background: ${primaryTextColor};
                    transform: translateX(22px);
                }
                .cps-toggle--klein input:checked + .cps-toggle-slider::before {
                    transform: translateX(18px);
                }
                .cps-toggle input:disabled {
                    cursor: not-allowed;
                }
                .cps-toggle input:disabled + .cps-toggle-slider {
                    opacity: 0.6;
                }

                /* Drittland-Einwilligung: steht fest ueber den Knoepfen */
                .cps-drittland {
                    display: block;
                    flex: 0 0 auto;
                    margin: 0;
                    padding: 12px 28px;
                    border-top: 1px solid ${linie};
                    background: ${flaeche};
                }
                .cps-drittland-kopf {
                    display: flex;
                    align-items: center;
                    justify-content: space-between;
                    gap: 16px;
                }
                .cps-drittland .cps-expand-btn {
                    min-height: 32px;
                    padding: 4px 0;
                    font-size: 14.5px;
                }
                .cps-drittland .cps-item-details {
                    padding: 6px 68px 6px 28px;
                }

                /* Fuss: drei gleich grosse Knoepfe, darunter Zurueck und Links */
                .cps-footer {
                    display: block;
                    flex: 0 0 auto;
                    margin: 0;
                    padding: 18px 28px 16px;
                    border-top: 1px solid ${linie};
                }
                .cps-knoepfe {
                    display: grid;
                    grid-template-columns: repeat(3, minmax(0, 1fr));
                    gap: 12px;
                }
                .cps-footer-btn {
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    width: 100%;
                    min-height: 48px;
                    margin: 0;
                    padding: 10px 14px;
                    background: ${primaryColor};
                    color: ${primaryTextColor};
                    border: 1px solid ${primaryRand};
                    border-radius: var(--complyo-radius-btn, 10px);
                    box-shadow: none;
                    font-size: 15px;
                    font-weight: 600;
                    line-height: 1.25;
                    letter-spacing: 0;
                    text-align: center;
                    text-transform: none;
                    text-shadow: none;
                    white-space: normal;
                    overflow-wrap: break-word;
                    hyphens: manual;
                    cursor: pointer;
                    transition: filter 0.15s ease;
                    -webkit-appearance: none;
                    appearance: none;
                }
                .cps-footer-btn:hover {
                    filter: brightness(0.93);
                }
                .cps-fusszeile {
                    display: flex;
                    flex-wrap: wrap;
                    align-items: center;
                    justify-content: space-between;
                    gap: 8px 20px;
                    margin: 14px 0 0;
                    font-size: 13.5px;
                }
                .cps-zurueck {
                    display: inline-block;
                    margin: 0;
                    padding: 4px 0;
                    background: transparent;
                    color: ${textColor};
                    border: 0;
                    border-radius: 0;
                    box-shadow: none;
                    font-size: 14.5px;
                    font-weight: 700;
                    line-height: 1.3;
                    letter-spacing: 0;
                    text-transform: none;
                    text-decoration: underline;
                    text-underline-offset: 3px;
                    cursor: pointer;
                    -webkit-appearance: none;
                    appearance: none;
                }
                .cps-links {
                    display: flex;
                    flex-wrap: wrap;
                    align-items: center;
                    gap: 6px 20px;
                }
                .cps-links a {
                    color: ${leiseColor};
                    text-decoration: underline;
                    text-underline-offset: 3px;
                }
                .cps-links a:hover {
                    color: ${textColor};
                }
                .cps-marke {
                    display: inline-flex;
                    align-items: center;
                    gap: 6px;
                    font-size: 12px;
                    line-height: 1;
                    color: ${leiseColor};
                }
                .cps-marke a {
                    display: inline-flex;
                    align-items: center;
                    text-decoration: none;
                }
                .cps-marke img {
                    display: block;
                    height: 13px;
                    width: auto;
                    max-width: 84px;
                    margin: 0;
                    padding: 0;
                    border: 0;
                    border-radius: 0;
                    box-shadow: none;
                }

                /* Verlauf */
                .cps-uid {
                    display: block;
                    margin: 10px 0 0;
                    padding: 0;
                    font-size: 12.5px;
                    color: ${leiseColor};
                    overflow-wrap: anywhere;
                }

                /* Fokus sichtbar, auch wenn die Kundenseite ihn global entfernt */
                .cps-tab:focus-visible,
                .cps-expand-btn:focus-visible,
                .cps-footer-btn:focus-visible,
                .cps-zurueck:focus-visible,
                .cps-links a:focus-visible,
                .cps-marke a:focus-visible,
                .cps-details-value a:focus-visible,
                .cps-content:focus-visible {
                    outline: 2px solid ${linkColor};
                    outline-offset: 2px;
                }
                .cps-tab:focus-visible {
                    outline-offset: -3px;
                }
                .cps-toggle input:focus-visible + .cps-toggle-slider {
                    outline: 2px solid ${linkColor};
                    outline-offset: 2px;
                }

                @media (max-width: 600px) {
                    .cps-modal {
                        width: calc(100% - 16px);
                        max-height: 94vh;
                    }
                    .cps-header {
                        padding: 18px 18px 14px;
                    }
                    .cps-title {
                        font-size: 18px;
                    }
                    .cps-tabs {
                        padding: 0 10px;
                    }
                    .cps-tab {
                        padding: 13px 10px;
                        font-size: 14.5px;
                    }
                    .cps-content {
                        padding: 16px 18px 6px;
                    }
                    .cps-details-row {
                        grid-template-columns: minmax(0, 1fr);
                        gap: 0;
                    }
                    .cps-item-details {
                        padding-left: 0;
                    }
                    .cps-drittland {
                        padding: 10px 18px;
                    }
                    .cps-drittland .cps-item-details {
                        padding: 6px 0;
                    }
                    .cps-footer {
                        padding: 14px 18px 12px;
                    }
                    /* Annehmen und Ablehnen nebeneinander und gleich gross,
                       Speichern darunter: so bleibt auf dem Handy Platz fuer
                       die Dienste. */
                    .cps-knoepfe {
                        grid-template-columns: repeat(2, minmax(0, 1fr));
                        gap: 8px;
                    }
                    .cps-btn-save {
                        grid-column: 1 / -1;
                    }
                    .cps-footer-btn {
                        min-height: 44px;
                        padding: 8px 10px;
                        font-size: 14.5px;
                    }
                    .cps-fusszeile {
                        margin-top: 10px;
                    }
                    .cps-logo-bild {
                        max-width: 110px;
                    }
                    .cps-logo-bild img {
                        max-width: 110px;
                    }
                    .cps-logo-bild--dunkel img {
                        max-width: 92px;
                    }
                }

                @media (prefers-reduced-motion: reduce) {
                    .cps-modal,
                    .cps-backdrop,
                    .cps-pfeil,
                    .cps-toggle-slider,
                    .cps-toggle-slider::before {
                        transition: none;
                    }
                }
            `);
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

        /**
         * Feste Beschriftungen des Fensters (Reiter, Zeilen der Dienste).
         * Deutsch fuer deutschsprachige Besucher, sonst Englisch. Die Texte
         * des Kunden (Titel, Knoepfe, Kategorien) kommen weiter aus
         * this.config.texts und damit aus der Uebersetzungstabelle.
         */
        ui(schluessel) {
            const de = {
                hinweistext: 'Hinweise zur Einwilligung',
                kategorien: 'Kategorien',
                intro: 'Hier finden Sie eine Übersicht über alle verwendeten Dienste. Sie können Ihre Auswahl jederzeit ändern oder widerrufen.',
                zulassen: 'zulassen',
                immerAktiv: 'immer aktiv',
                zweck: 'Zweck',
                anbieter: 'Anbieter',
                cookies: 'Cookies',
                keineCookies: 'Es werden keine Cookies gesetzt.',
                speicherdauer: 'Speicherdauer',
                rechtsgrundlage: 'Rechtsgrundlage',
                uebertragung: 'Datenübertragung',
                datenschutz: 'Datenschutzerklärung des Anbieters',
                keineDienste: 'In dieser Kategorie ist kein Dienst eingetragen.',
                weitere: 'Weitere Anbieter, die diese Website lädt',
                weitereText: 'Noch keinem bekannten Dienst zugeordnet; die Zuordnung wird geprüft.',
                drittland: 'Datenübertragung in Drittländer zulassen',
                drittlandText: 'Einige Dienste verarbeiten Daten in Ländern außerhalb der EU und des EWR ohne anerkanntes Datenschutzniveau (z. B. USA, soweit der Anbieter nicht nach dem EU-US Data Privacy Framework zertifiziert ist). Mit dieser gesonderten Einwilligung nach Art. 49 Abs. 1 lit. a DSGVO stimmen Sie dieser Übermittlung ausdrücklich zu. Sie ist freiwillig und jederzeit widerrufbar. Ohne sie bleiben die betroffenen Dienste gesperrt.',
                verlauf: 'Verlauf',
                verlaufTitel: 'Ihre Einwilligung',
                datum: 'Datum',
                einwilligungen: 'Einwilligungen',
                nurEssenziell: 'Nur essenzielle Dienste',
                version: 'Version',
                kennung: 'Kennung',
                keineEinwilligung: 'Es ist noch keine Einwilligung gespeichert.',
                zurueck: 'Zurück',
                schliessen: 'Schließen'
            };
            const en = {
                hinweistext: 'Consent information',
                kategorien: 'Categories',
                intro: 'Here you find an overview of all services in use. You can change or withdraw your choice at any time.',
                zulassen: 'allow',
                immerAktiv: 'always active',
                zweck: 'Purpose',
                anbieter: 'Provider',
                cookies: 'Cookies',
                keineCookies: 'No cookies are set.',
                speicherdauer: 'Retention',
                rechtsgrundlage: 'Legal basis',
                uebertragung: 'Data transfer',
                datenschutz: 'Privacy policy of the provider',
                keineDienste: 'No service is listed in this category.',
                weitere: 'Other providers loaded by this website',
                weitereText: 'Not yet assigned to a known service; the assignment is being checked.',
                drittland: 'Allow data transfer to third countries',
                drittlandText: 'Some services process data in countries outside the EU and the EEA without a recognised level of data protection (e.g. USA, where the provider is not certified under the EU-US Data Privacy Framework). With this separate consent under Art. 49 (1) (a) GDPR you expressly agree to this transfer. It is voluntary and can be withdrawn at any time. Without it the services concerned stay blocked.',
                verlauf: 'History',
                verlaufTitel: 'Your consent',
                datum: 'Date',
                einwilligungen: 'Consents',
                nurEssenziell: 'Essential services only',
                version: 'Version',
                kennung: 'ID',
                keineEinwilligung: 'No consent has been stored yet.',
                zurueck: 'Back',
                schliessen: 'Close'
            };
            const sprache = this.currentLanguage || 'de';
            const tabelle = sprache === 'de' ? de : en;
            return tabelle[schluessel] || de[schluessel] || schluessel;
        }

        /** Die vier Kategorien mit Namen und Erklaerung aus den Texten des Kunden. */
        kategorien() {
            const t = this.config.texts || {};
            return [
                { key: 'necessary', name: t.necessary || 'Essenziell', desc: t.necessaryDesc || '', required: true },
                { key: 'functional', name: t.functional || 'Funktional', desc: t.functionalDesc || '' },
                { key: 'analytics', name: t.analytics || 'Statistiken', desc: t.analyticsDesc || '' },
                { key: 'marketing', name: t.marketing || 'Marketing', desc: t.marketingDesc || '' }
            ];
        }

        /**
         * Kategorien, die einen Reiter bekommen: Essenziell immer, die anderen
         * nur, wenn dort ein Dienst steht oder die Seite einen Anbieter laedt,
         * den der Blocker zurueckhaelt. Ein Reiter ohne Inhalt fragt nach einer
         * Einwilligung, fuer die es keinen Anlass gibt.
         */
        sichtbareKategorien() {
            return this.kategorien().filter((kat) => {
                if (kat.required) return true;
                const dienste = (this.serviceDetails || {})[kat.key] || [];
                const hosts = (this.ungepruefteHosts || {})[kat.key] || [];
                return dienste.length > 0 || hosts.length > 0;
            });
        }

        /** Verlangt mindestens ein eingetragener Dienst die Drittland-Einwilligung? */
        brauchtDrittland() {
            return Object.keys(this.serviceDetails || {}).some((kat) =>
                (this.serviceDetails[kat] || []).some((s) => s && s.requires_third_country_consent === true));
        }

        schalterHTML({ id, label, kategorie, dienst, an, gesperrt, klein }) {
            return `
                <label class="cps-toggle${klein ? ' cps-toggle--klein' : ''}">
                    <input type="checkbox" role="switch"
                           ${id ? `id="${sanitizeText(id)}"` : ''}
                           aria-label="${sanitizeText(label)}"
                           data-category="${sanitizeText(kategorie)}"
                           ${dienst ? `data-service-toggle="${sanitizeText(dienst)}"` : 'data-kategorie-schalter="1"'}
                           ${an || gesperrt ? 'checked' : ''}
                           ${gesperrt ? 'disabled' : ''}>
                    <span class="cps-toggle-slider" aria-hidden="true"></span>
                </label>
            `;
        }

        pfeilHTML() {
            return '<span class="cps-pfeil" aria-hidden="true"></span>';
        }

        zeileHTML(label, wertHTML) {
            return `
                <div class="cps-details-row">
                    <dt class="cps-details-label">${sanitizeText(label)}</dt>
                    <dd class="cps-details-value">${wertHTML}</dd>
                </div>
            `;
        }

        dienstHTML(service, kat, nr) {
            const schluessel = service.service_key || service.name;
            const an = this.categorySelections[kat.key] || false;
            const cookies = (service.cookies || [])
                .map((c) => (typeof c === 'string' ? c : (c && c.name)) || '')
                .filter(Boolean);
            const ohneCookies = /^keine cookies/i.test(service.cookie_lifetime || '');
            const laender = (service.processing_countries || []).filter(Boolean);
            // Die Anschrift nennt oft schon die Gesellschaft ("Meta Platforms
            // Ireland Ltd., 4 Grand Canal Square"). Dann steht der Name sonst
            // doppelt da.
            const erstesWort = (v) => String(v || '').trim().split(/[\s,]+/)[0].toLowerCase();
            const anbieter = service.provider_address && erstesWort(service.provider_address) === erstesWort(service.provider)
                ? service.provider_address
                : [service.provider, service.provider_address].filter(Boolean).join(', ');
            let zeilen = '';
            if (service.description) zeilen += this.zeileHTML(this.ui('zweck'), sanitizeText(service.description));
            if (anbieter) zeilen += this.zeileHTML(this.ui('anbieter'), sanitizeText(anbieter));
            if (cookies.length) {
                zeilen += this.zeileHTML(this.ui('cookies'),
                    cookies.map((c) => `<code class="cps-code">${sanitizeText(c)}</code>`).join(''));
            } else if (ohneCookies) {
                zeilen += this.zeileHTML(this.ui('cookies'), sanitizeText(this.ui('keineCookies')));
            }
            if (service.cookie_lifetime && !ohneCookies) {
                zeilen += this.zeileHTML(this.ui('speicherdauer'), sanitizeText(service.cookie_lifetime));
            }
            if (service.legal_basis) zeilen += this.zeileHTML(this.ui('rechtsgrundlage'), sanitizeText(service.legal_basis));
            if (laender.length) zeilen += this.zeileHTML(this.ui('uebertragung'), sanitizeText(laender.join(', ')));
            if (/^https:\/\//i.test(service.privacy_url || '')) {
                zeilen += `
                    <div class="cps-details-row cps-details-row--link">
                        <dd class="cps-details-value"><a href="${sanitizeUrl(service.privacy_url)}" target="_blank" rel="noopener noreferrer">${sanitizeText(this.ui('datenschutz'))}</a></dd>
                    </div>
                `;
            }
            const ziel = `svc-${sanitizeText(kat.key)}-${nr}`;
            return `
                <div class="cps-dienst cps-service-item" data-service="${sanitizeText(schluessel)}" data-category="${sanitizeText(kat.key)}">
                    <div class="cps-dienst-kopf">
                        <button type="button" class="cps-expand-btn" data-expand="${ziel}"
                                aria-expanded="false" aria-controls="details-${ziel}">
                            ${this.pfeilHTML()}
                            <span class="cps-dienst-name">${sanitizeText(service.name || schluessel)}</span>
                        </button>
                        ${this.schalterHTML({
                            label: `${service.name || schluessel} ${kat.required ? this.ui('immerAktiv') : this.ui('zulassen')}`,
                            kategorie: kat.key, dienst: schluessel, an, gesperrt: !!kat.required, klein: true
                        })}
                    </div>
                    <dl class="cps-item-details" id="details-${ziel}">
                        ${zeilen}
                    </dl>
                </div>
            `;
        }

        kategorieHTML(kat) {
            const dienste = (this.serviceDetails || {})[kat.key] || [];
            const ungeprueft = (this.ungepruefteHosts || {})[kat.key] || [];
            return `
                <div class="cps-kategorie" data-category="${sanitizeText(kat.key)}">
                    <div class="cps-kategorie-text">
                        <h3 class="cps-item-title">${sanitizeText(kat.name)}</h3>
                        ${kat.desc ? `<p class="cps-item-desc">${sanitizeText(kat.desc)}</p>` : ''}
                    </div>
                    ${this.schalterHTML({
                        id: `cat-${kat.key}`,
                        label: `${kat.name} ${kat.required ? this.ui('immerAktiv') : this.ui('zulassen')}`,
                        kategorie: kat.key, an: this.categorySelections[kat.key] || false, gesperrt: !!kat.required
                    })}
                </div>
                ${dienste.map((s, nr) => this.dienstHTML(s, kat, nr)).join('')}
                ${dienste.length === 0 && ungeprueft.length === 0
                    ? `<p class="cps-leer">${sanitizeText(this.ui('keineDienste'))}</p>` : ''}
                ${ungeprueft.length > 0 ? `
                    <div class="cps-ungeprueft">
                        <div class="cps-details-title">${sanitizeText(this.ui('weitere'))} (${ungeprueft.length})</div>
                        <dl class="cps-ungeprueft-liste">
                            ${ungeprueft.map((h) => this.zeileHTML(h, sanitizeText(this.ui('weitereText')))).join('')}
                        </dl>
                    </div>
                ` : ''}
            `;
        }

        drittlandHTML() {
            if (!this.brauchtDrittland()) return '';
            return `
                <div class="cps-drittland cps-thirdcountry-item" data-category="thirdCountry">
                    <div class="cps-drittland-kopf">
                        <button type="button" class="cps-expand-btn" data-expand="drittland"
                                aria-expanded="false" aria-controls="details-drittland">
                            ${this.pfeilHTML()}
                            <span class="cps-dienst-name">${sanitizeText(this.ui('drittland'))}</span>
                        </button>
                        <label class="cps-toggle cps-toggle--klein">
                            <input type="checkbox" role="switch" id="cps-third-country"
                                   aria-label="${sanitizeText(this.ui('drittland'))}"
                                   data-category="thirdCountry"
                                   ${this.categorySelections.thirdCountry ? 'checked' : ''}>
                            <span class="cps-toggle-slider" aria-hidden="true"></span>
                        </label>
                    </div>
                    <div class="cps-item-details" id="details-drittland">
                        <p class="cps-item-desc">${sanitizeText(this.ui('drittlandText'))}</p>
                    </div>
                </div>
            `;
        }

        renderSettingsHTML() {
            const t = this.config.texts || {};
            const privacyUrl = sanitizeUrl(this.config.privacyPolicyUrl || '/datenschutz');
            const imprintUrl = sanitizeUrl(this.config.imprintUrl || '/impressum');
            const kategorien = this.sichtbareKategorien();
            const mitVerlauf = !!(this.consent && this.consent.timestamp);
            // Wartet der Banner noch auf eine Entscheidung, fuehrt der Weg zurueck
            // zu ihm. Sonst (schwebender Knopf, Link im Fuss der Seite) schliesst
            // derselbe Knopf das Fenster.
            const zurueck = document.querySelector('.complyo-cookie-banner') ? this.ui('zurueck') : this.ui('schliessen');
            const reiter = (schluessel, name, aktiv) => `
                <button type="button" class="cps-tab${aktiv ? ' cps-active' : ''}" role="tab"
                        id="cps-tab-${sanitizeText(schluessel)}" data-tab="${sanitizeText(schluessel)}"
                        aria-selected="${aktiv ? 'true' : 'false'}" aria-controls="cps-panel-${sanitizeText(schluessel)}"
                        tabindex="${aktiv ? '0' : '-1'}">${sanitizeText(name)}</button>`;
            const feld = (schluessel, inhalt, aktiv) => `
                <div class="cps-tab-panel${aktiv ? ' cps-active' : ''}" role="tabpanel"
                     id="cps-panel-${sanitizeText(schluessel)}" data-panel="${sanitizeText(schluessel)}"
                     aria-labelledby="cps-tab-${sanitizeText(schluessel)}">
                    ${inhalt}
                </div>`;
            return `
                <!-- Header -->
                <div class="cps-header">
                    <div class="cps-header-left">
                        ${this.logoHTML()}
                        <h2 class="cps-title" id="complyo-settings-title">${sanitizeText(t.title || 'Privatsphäre-Einstellungen')}</h2>
                    </div>
                </div>

                <!-- Description -->
                <div class="cps-tabs" role="tablist" aria-label="${sanitizeText(this.ui('kategorien'))}">
                    ${kategorien.map((kat, i) => reiter(kat.key, kat.name, i === 0)).join('')}
                    ${mitVerlauf ? reiter('history', this.ui('verlauf'), false) : ''}
                </div>

                <!-- Inhalt: scrollt, deshalb mit der Tastatur erreichbar -->
                <div class="cps-content" id="cps-services-list" tabindex="0" role="region"
                     aria-label="${sanitizeText(t.title || 'Privatsphäre-Einstellungen')}">
                    <p class="cps-intro">${sanitizeText(this.ui('intro'))}</p>
                    ${kategorien.map((kat, i) => feld(kat.key, this.kategorieHTML(kat), i === 0)).join('')}
                    ${mitVerlauf ? feld('history', this.renderHistoryTab(), false) : ''}
                </div>

                ${this.drittlandHTML()}

                <!-- Footer -->
                <div class="cps-footer">
                    <div class="cps-knoepfe">
                        <button type="button" class="cps-footer-btn cps-btn-accept" id="cps-accept-all">${sanitizeText(t.acceptAll || 'Alle akzeptieren')}</button>
                        <button type="button" class="cps-footer-btn cps-btn-reject" id="cps-reject-all">${sanitizeText(t.continueWithout || 'Nur notwendige')}</button>
                        <button type="button" class="cps-footer-btn cps-btn-save" id="cps-save">${sanitizeText(t.acceptSelected || 'Auswahl speichern')}</button>
                    </div>
                    <div class="cps-fusszeile">
                        <button type="button" class="cps-zurueck" id="cps-zurueck">${sanitizeText(zurueck)}</button>
                        <span class="cps-links">
                            <a href="${privacyUrl}" target="_blank" rel="noopener">${sanitizeText(t.privacyPolicy || 'Datenschutzerklärung')}</a>
                            <a href="${imprintUrl}" target="_blank" rel="noopener">${sanitizeText(t.imprint || 'Impressum')}</a>
                            ${this.config.showBranding ? `
                                <span class="cps-marke">Powered by
                                    <a href="https://complyo.de" target="_blank" rel="noopener" aria-label="complyo">
                                        <img src="${this.brandingLogoUrl()}" alt="complyo" height="13" loading="lazy" decoding="async" />
                                    </a>
                                </span>
                            ` : ''}
                        </span>
                    </div>
                </div>
            `;
        }

        renderHistoryTab() {
            const consent = this.consent;
            if (!consent || !consent.timestamp) {
                return `<p class="cps-leer">${sanitizeText(this.ui('keineEinwilligung'))}</p>`;
            }
            return `
                <div class="cps-kategorie">
                    <div class="cps-kategorie-text">
                        <h3 class="cps-item-title">${sanitizeText(this.ui('verlaufTitel'))}</h3>
                    </div>
                </div>
                <dl class="cps-item-details cps-expanded cps-verlauf">
                    ${this.zeileHTML(this.ui('datum'), sanitizeText(this.formatDate(consent.timestamp)))}
                    ${this.zeileHTML(this.ui('einwilligungen'), this.formatConsentServices(consent))}
                    ${this.zeileHTML(this.ui('version'), sanitizeText(consent.version || 1))}
                    ${this.zeileHTML(this.ui('kennung'), sanitizeText(this.visitorId || '–'))}
                </dl>
            `;
        }

        getCategoryName(key) {
            const kat = this.kategorien().find((k) => k.key === key);
            return kat ? kat.name : key;
        }

        formatConsentServices(consent) {
            const teile = [];
            this.kategorien().forEach((kat) => {
                const erteilt = kat.required ? consent.necessary !== false : consent[kat.key] === true;
                if (!erteilt) return;
                const dienste = (this.serviceDetails || {})[kat.key] || [];
                if (!dienste.length) return;
                teile.push(`<strong>${sanitizeText(kat.name)}:</strong> ` +
                    dienste.map((s) => sanitizeText(s.name)).join(', '));
            });
            return teile.join('<br>') || sanitizeText(this.ui('nurEssenziell'));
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
            // Reiter: Klick und Pfeiltasten
            const reiter = Array.from(modal.querySelectorAll('.cps-tab'));
            const zeige = (tab, fokus) => {
                reiter.forEach((t) => {
                    const aktiv = t === tab;
                    t.classList.toggle('cps-active', aktiv);
                    t.setAttribute('aria-selected', aktiv ? 'true' : 'false');
                    t.setAttribute('tabindex', aktiv ? '0' : '-1');
                });
                modal.querySelectorAll('.cps-tab-panel').forEach((p) => {
                    p.classList.toggle('cps-active', p.dataset.panel === tab.dataset.tab);
                });
                const inhalt = modal.querySelector('.cps-content');
                if (inhalt) inhalt.scrollTop = 0;
                if (fokus) tab.focus();
                if (tab.scrollIntoView) {
                    try { tab.scrollIntoView({ block: 'nearest', inline: 'nearest' }); } catch (e) { /* aeltere Browser */ }
                }
            };
            reiter.forEach((tab, i) => {
                tab.addEventListener('click', () => zeige(tab, false));
                tab.addEventListener('keydown', (e) => {
                    let ziel = null;
                    if (e.key === 'ArrowRight') ziel = reiter[(i + 1) % reiter.length];
                    else if (e.key === 'ArrowLeft') ziel = reiter[(i - 1 + reiter.length) % reiter.length];
                    else if (e.key === 'Home') ziel = reiter[0];
                    else if (e.key === 'End') ziel = reiter[reiter.length - 1];
                    if (ziel) {
                        e.preventDefault();
                        zeige(ziel, true);
                    }
                });
            });

            // Aufklappen der Dienste
            modal.querySelectorAll('.cps-expand-btn').forEach((btn) => {
                btn.addEventListener('click', () => {
                    const details = modal.querySelector(`#details-${btn.dataset.expand}`);
                    if (!details) return;
                    const offen = details.classList.toggle('cps-expanded');
                    btn.setAttribute('aria-expanded', offen ? 'true' : 'false');
                });
            });

            // Schalter einer Kategorie: stellt ihre Dienste mit
            modal.querySelectorAll('[data-kategorie-schalter]').forEach((schalter) => {
                schalter.addEventListener('change', (e) => {
                    if (e.target.disabled) return;
                    const kategorie = e.target.dataset.category;
                    this.categorySelections[kategorie] = e.target.checked;
                    modal.querySelectorAll(`[data-service-toggle][data-category="${kategorie}"]`).forEach((t) => {
                        if (!t.disabled) t.checked = e.target.checked;
                    });
                });
            });

            // Schalter eines Dienstes: die Kategorie gilt nur als erteilt, wenn
            // alle ihre Dienste an sind. Gespeichert wird je Kategorie.
            modal.querySelectorAll('[data-service-toggle]').forEach((schalter) => {
                schalter.addEventListener('change', (e) => {
                    const kategorie = e.target.dataset.category;
                    const alle = Array.from(modal.querySelectorAll(`[data-service-toggle][data-category="${kategorie}"]`));
                    const alleAn = alle.every((t) => t.checked || t.disabled);
                    const kopf = modal.querySelector(`#cat-${kategorie}`);
                    if (kopf && !kopf.disabled) {
                        kopf.checked = alleAn;
                        this.categorySelections[kategorie] = alleAn;
                    }
                });
            });

            // Gesonderte Einwilligung in die Uebermittlung in Drittlaender
            const drittland = modal.querySelector('#cps-third-country');
            if (drittland) {
                drittland.addEventListener('change', (e) => {
                    this.categorySelections.thirdCountry = e.target.checked;
                });
            }

            // Knoepfe im Fuss
            const saveBtn = modal.querySelector('#cps-save');
            const acceptAllBtn = modal.querySelector('#cps-accept-all');
            const rejectAllBtn = modal.querySelector('#cps-reject-all');
            const zurueckBtn = modal.querySelector('#cps-zurueck');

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

            if (zurueckBtn) {
                zurueckBtn.addEventListener('click', () => this.closeSettings());
            }

            // Escape schliesst, Tab bleibt im Fenster (aria-modal).
            this._einstellungenTaste = (e) => {
                if (!document.getElementById('complyo-settings-modal')) return;
                if (e.key === 'Escape') {
                    e.preventDefault();
                    this.closeSettings();
                    return;
                }
                if (e.key !== 'Tab') return;
                const erreichbar = Array.from(modal.querySelectorAll(
                    'a[href], button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])'
                )).filter((el) => el.offsetParent !== null);
                if (!erreichbar.length) return;
                const erstes = erreichbar[0], letztes = erreichbar[erreichbar.length - 1];
                const aktiv = document.activeElement;
                if (e.shiftKey && (aktiv === erstes || aktiv === modal || !modal.contains(aktiv))) {
                    e.preventDefault();
                    letztes.focus();
                } else if (!e.shiftKey && (aktiv === letztes || !modal.contains(aktiv))) {
                    e.preventDefault();
                    erstes.focus();
                }
            };
            document.addEventListener('keydown', this._einstellungenTaste, true);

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
            
            // Styles passend zum Accessibility-Button (rechts). Jede Angabe mit
            // !important: Themes stellen Knoepfe global um (Farbe, Schatten,
            // Abstand), und eine einfache Inline-Angabe verliert dagegen.
            const stil = {
                'position': 'fixed',
                'bottom': '20px',
                'left': '20px',
                'width': '48px',
                'height': '48px',
                'min-width': '0',
                'min-height': '0',
                'margin': '0',
                'padding': '0',
                'border-radius': '12px',
                'background': primaryColor,
                'color': primaryTextColor,
                'border': 'none',
                'box-shadow': `0 4px 14px ${primaryColor}50`,
                'cursor': 'pointer',
                'display': 'flex',
                'align-items': 'center',
                'justify-content': 'center',
                'z-index': '999997',
                'transition': 'transform 0.2s ease, box-shadow 0.2s ease',
                'transform': 'translateY(0)'
            };
            Object.keys(stil).forEach((k) => button.style.setProperty(k, stil[k], 'important'));
            
            // Hover-Effekt
            button.addEventListener('mouseenter', () => {
                button.style.setProperty('transform', 'translateY(-2px)', 'important');
                button.style.setProperty('box-shadow', `0 6px 20px ${primaryColor}60`, 'important');
            });
            button.addEventListener('mouseleave', () => {
                button.style.setProperty('transform', 'translateY(0)', 'important');
                button.style.setProperty('box-shadow', `0 4px 14px ${primaryColor}50`, 'important');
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

