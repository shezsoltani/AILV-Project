-- ============================================================================
-- Migration 003 (DOWN): Ruecknahme von 003_fact_check_templates.up.sql
-- Ticket:   SCRUM-14
--
-- ACHTUNG:
--   Loescht die FACT_CHECK Prompt-Vorlagen (de und en).
--   Alle anderen Vorlagen bleiben unveraendert erhalten.
--
-- Ausfuehren (Docker):
--   docker-compose exec -T db psql -U postgres -d aildb -v ON_ERROR_STOP=1 \
--       < db-migrations/003_fact_check_templates.down.sql
-- ============================================================================

BEGIN;

DELETE FROM prompt_templates WHERE stage = 'FACT_CHECK' AND language = 'de';
DELETE FROM prompt_templates WHERE stage = 'FACT_CHECK' AND language = 'en';

COMMIT;
