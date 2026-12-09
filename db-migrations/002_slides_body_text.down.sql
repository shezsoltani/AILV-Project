-- ============================================================================
-- Migration 002 (DOWN): Ruecknahme von 002_slides_body_text.up.sql
--
-- ACHTUNG - DATENVERLUST:
--   Alle Freitexte (body_text) in generated_slides und slides gehen verloren.
--   Titel, Bullets, Beispiele, Decks und User bleiben erhalten.
--
-- Ausfuehren (Docker):
--   docker-compose exec -T db psql -U postgres -d aildb -v ON_ERROR_STOP=1 \
--       < db-migrations/002_slides_body_text.down.sql
-- ============================================================================

BEGIN;

ALTER TABLE generated_slides
    DROP COLUMN IF EXISTS body_text;

ALTER TABLE slides
    DROP COLUMN IF EXISTS body_text;

COMMIT;