-- ============================================================================
-- Migration 002 (UP): Spalte body_text (TEXT) fuer den Freitext-Modus der Folien
-- Gilt fuer: bereits bestehende Datenbanken (neue Installationen: db-init/01_tables.sql)
--
-- Eigenschaften:
--   * additiv: fuegt je eine optionale (nullable) TEXT-Spalte hinzu
--   * idempotent: mehrfaches Ausfuehren ist ungefaehrlich (IF NOT EXISTS)
--   * eine Transaktion: bei einem Fehler wird nichts uebernommen
--   * bestehende Folien bleiben unveraendert (body_text = NULL)
--
-- Ausfuehren (Docker):
--   docker-compose exec -T db psql -U postgres -d aildb -v ON_ERROR_STOP=1 \
--       < db-migrations/002_slides_body_text.up.sql
-- ============================================================================

BEGIN;

ALTER TABLE generated_slides
    ADD COLUMN IF NOT EXISTS body_text TEXT;

ALTER TABLE slides
    ADD COLUMN IF NOT EXISTS body_text TEXT;

COMMIT;