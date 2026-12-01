-- ============================================================================
-- Migration 002 (UP): Spalte fact_check (JSONB) fuer Quellenpruefung
-- Ticket:   SCRUM-63 (Epic: SCRUM-62, Konzept: SCRUM-13)
-- Gilt fuer: bereits bestehende Datenbanken (neue Installationen: db-init/01_tables.sql)
--
-- Eigenschaften:
--   * additiv: fuegt nur je eine optionale (nullable) JSONB-Spalte hinzu
--   * idempotent: mehrfaches Ausfuehren ist ungefaehrlich (IF NOT EXISTS)
--   * eine Transaktion: bei einem Fehler wird nichts uebernommen
--   * bestehende Fragen bleiben unveraendert (fact_check = NULL)
--
-- Ausfuehren (Docker):
--   docker-compose exec -T db psql -U postgres -d aildb -v ON_ERROR_STOP=1 \
--       < db-migrations/002_add_fact_check.up.sql
-- ============================================================================

BEGIN;

ALTER TABLE generated_questions
    ADD COLUMN IF NOT EXISTS fact_check JSONB;

ALTER TABLE questions
    ADD COLUMN IF NOT EXISTS fact_check JSONB;

COMMIT;
