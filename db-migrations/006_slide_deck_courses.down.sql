-- ============================================================================
-- Migration 006 (DOWN): Zuordnung Foliendeck <-> LV wieder entfernen
-- Ticket:   SCRUM-85
--
-- Entfernt nur die Tabelle slide_deck_courses (und damit alle Zuordnungen).
-- Foliendecks, Folien und Lehrveranstaltungen bleiben unveraendert.
--
-- Ausfuehren (Docker, nur lokal):
--   docker-compose exec -T db psql -U postgres -d aildb -v ON_ERROR_STOP=1 \
--       < db-migrations/006_slide_deck_courses.down.sql
-- ============================================================================

BEGIN;

DROP INDEX IF EXISTS idx_slide_deck_courses_course_id;
DROP TABLE IF EXISTS slide_deck_courses;

COMMIT;
