-- Entscheidung Daniel 30.11.2026 (Entscheidungsrunde Punkt 22): csrf_protection in den
-- Katalog, complyo.de bleibt ohne Banner.
-- 1) Der Katalogeintrag csrf_protection kennt das Cookie von complyo selbst nicht
--    (csrf_token, Doppelcookie-Schutz der API). Idempotent.
-- 2) Die Konfiguration complyo-de fuehrt csrf_protection als essenziellen Dienst.
--    Der Banner bleibt trotzdem aus: nur essenzielle Katalogdienste halten die
--    Selbstabschaltung nicht (banner_anlass.banner_auto_aus_erlaubt, Commit nach d1c974f),
--    die Browserpruefung (sammleAnlass) bleibt die zweite Schranke.
-- Ausfuehren erst NACH dem Backend-Rollout mit dem neuen banner_anlass, sonst zeigt
-- complyo.de bis dahin einen Banner.
BEGIN;
UPDATE cookie_services
   SET cookies  = cookies || '["csrf_token"]'::jsonb,
       template = jsonb_set(template, '{cookies}', (template->'cookies') || '["csrf_token"]'::jsonb)
 WHERE service_key = 'csrf_protection'
   AND NOT cookies ? 'csrf_token';
UPDATE cookie_banner_configs
   SET services = '["csrf_protection"]'::jsonb,
       updated_at = NOW()
 WHERE site_id = 'complyo-de'
   AND NOT services ? 'csrf_protection';
COMMIT;
