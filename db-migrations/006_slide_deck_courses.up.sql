-- ============================================================================
-- Migration 006 (UP): Zuordnung von Foliendecks zu Lehrveranstaltungen (LV)
-- Ticket:   SCRUM-85 (Epic SCRUM-30, gleiches Modell wie question_courses aus 001)
-- Gilt fuer: bereits bestehende Datenbanken (neue Installationen: db-init/01_tables.sql)
--
-- Eigenschaften:
--   * additiv: legt nur 1 neue Tabelle an, aendert KEINE bestehende Tabelle
--   * idempotent: mehrfaches Ausfuehren ist ungefaehrlich (IF NOT EXISTS)
--   * eine Transaktion: bei einem Fehler wird nichts uebernommen
--   * bestehende Foliendecks bekommen keine LV (keine Zeilen in slide_deck_courses)
--   * setzt Migration 001 (Tabelle courses) voraus
--
-- Ausfuehren (Docker, nur lokal; FH-Umgebung macht InnoLab 3):
--   docker-compose exec -T db psql -U postgres -d aildb -v ON_ERROR_STOP=1 \
--       < db-migrations/006_slide_deck_courses.up.sql
-- ============================================================================

BEGIN;

-- Zuordnung Foliendeck <-> LV (N:M). Primaerschluessel verhindert doppelte Zuordnung.
-- Loeschen einer LV oder eines Decks entfernt NUR die Zuordnungszeile,
-- nie die jeweils andere Seite.
CREATE TABLE IF NOT EXISTS slide_deck_courses (
    deck_id UUID NOT NULL REFERENCES slide_decks(id) ON DELETE CASCADE,
    course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    PRIMARY KEY (deck_id, course_id)
);

-- Filter "Decks einer LV" (deck_id ist durch den Primaerschluessel abgedeckt)
CREATE INDEX IF NOT EXISTS idx_slide_deck_courses_course_id ON slide_deck_courses (course_id);

COMMIT;
