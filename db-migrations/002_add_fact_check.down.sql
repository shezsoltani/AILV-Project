-- ============================================================================
-- Migration 002 (DOWN): Ruecknahme von 002_add_fact_check.up.sql
-- Ticket:   SCRUM-63
--
-- ACHTUNG - DATENVERLUST:
--   Alle gespeicherten Fact-Checking-Ergebnisse (fact_check) in
--   generated_questions und questions gehen verloren.
--   Fragen, Antworten, Begruendungen, Requests, LVs und User bleiben erhalten.
--
-- VORHER SICHERUNG ERSTELLEN:
--   docker-compose exec -T db pg_dump -U postgres -d aildb \
--       > backup_vor_002_down_$(date +%Y%m%d_%H%M%S).sql
--
-- Ausfuehren (Docker):
--   docker-compose exec -T db psql -U postgres -d aildb -v ON_ERROR_STOP=1 \
--       < db-migrations/002_add_fact_check.down.sql
-- ============================================================================

BEGIN;

ALTER TABLE generated_questions
    DROP COLUMN IF EXISTS fact_check;

ALTER TABLE questions
    DROP COLUMN IF EXISTS fact_check;

COMMIT;
