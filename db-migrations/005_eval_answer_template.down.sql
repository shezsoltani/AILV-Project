-- ============================================================================
-- Migration 005 (DOWN): Ruecknahme von 005_eval_answer_template.up.sql
-- Ticket:   SCRUM-73
--
-- Entfernt nur die Vorlage EVAL_ANSWER (de und en). Testlaeufe koennen danach
-- nicht mehr gestartet werden; gespeicherte Ergebnisse bleiben erhalten.
--
-- Ausfuehren (Docker):
--   docker-compose exec -T db psql -U postgres -d aildb -v ON_ERROR_STOP=1 \
--       < db-migrations/005_eval_answer_template.down.sql
-- ============================================================================

BEGIN;

DELETE FROM prompt_templates WHERE stage = 'EVAL_ANSWER' AND language = 'de';
DELETE FROM prompt_templates WHERE stage = 'EVAL_ANSWER' AND language = 'en';

COMMIT;
