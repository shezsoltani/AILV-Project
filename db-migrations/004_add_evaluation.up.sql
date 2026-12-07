-- ============================================================================
-- Migration 004 (UP): Evaluierung mit Test-Sets
-- Ticket:   SCRUM-19 (Epic SCRUM-72)
-- Gilt fuer: bereits bestehende Datenbanken (neue Installationen: db-init/01_tables.sql)
--
-- Eigenschaften:
--   * additiv: legt nur 4 neue Tabellen an, aendert KEINE bestehende Tabelle
--   * idempotent: mehrfaches Ausfuehren ist ungefaehrlich (IF NOT EXISTS)
--   * eine Transaktion: bei einem Fehler wird nichts uebernommen
--   * Loeschen eines Test-Sets loescht Fragen, Laeufe und Ergebnisse mit (CASCADE)
--   * unabhaengig von 001, 002, 003 und 006 (braucht nur users und jobs)
--
-- Ausfuehren (Docker, nur lokal; FH-Umgebung macht InnoLab 3):
--   docker-compose exec -T db psql -U postgres -d aildb -v ON_ERROR_STOP=1 \
--       < db-migrations/004_add_evaluation.up.sql
-- ============================================================================

BEGIN;

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Test-Set, gehoert genau einem Benutzer
CREATE TABLE IF NOT EXISTS evaluation_test_sets (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    language VARCHAR(8) NOT NULL DEFAULT 'de',
    description TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    CONSTRAINT chk_eval_test_set_name_not_blank CHECK (length(btrim(name)) > 0),
    CONSTRAINT chk_eval_test_set_language CHECK (language IN ('de', 'en'))
    );

CREATE INDEX IF NOT EXISTS idx_evaluation_test_sets_user_id ON evaluation_test_sets (user_id);

-- Testfrage mit erwarteter Antwort und optionalem Kontext (max. 5000 Zeichen)
CREATE TABLE IF NOT EXISTS evaluation_items (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    test_set_id UUID NOT NULL REFERENCES evaluation_test_sets(id) ON DELETE CASCADE,
    position INT NOT NULL,
    question TEXT NOT NULL,
    expected_answer TEXT NOT NULL,
    context TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    CONSTRAINT chk_eval_item_question_not_blank CHECK (length(btrim(question)) > 0),
    CONSTRAINT chk_eval_item_expected_not_blank CHECK (length(btrim(expected_answer)) > 0),
    CONSTRAINT chk_eval_item_context_length CHECK (context IS NULL OR length(context) <= 5000),
    CONSTRAINT chk_eval_item_position CHECK (position >= 1)
    );

CREATE INDEX IF NOT EXISTS idx_evaluation_items_test_set_id ON evaluation_items (test_set_id);

-- Testlauf: ein Modell beantwortet alle Fragen eines Test-Sets (befuellt SCRUM-73)
CREATE TABLE IF NOT EXISTS evaluation_runs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    test_set_id UUID NOT NULL REFERENCES evaluation_test_sets(id) ON DELETE CASCADE,
    provider VARCHAR(50) NOT NULL,
    model VARCHAR(100) NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'pending',
    job_id UUID REFERENCES jobs(id) ON DELETE SET NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    finished_at TIMESTAMP WITH TIME ZONE,
    CONSTRAINT chk_eval_run_status CHECK (status IN ('pending', 'running', 'completed', 'failed'))
    );

CREATE INDEX IF NOT EXISTS idx_evaluation_runs_test_set_id ON evaluation_runs (test_set_id);

-- Ergebnis pro Testfrage und Lauf. score leer = konnte nicht bewertet werden.
CREATE TABLE IF NOT EXISTS evaluation_results (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    run_id UUID NOT NULL REFERENCES evaluation_runs(id) ON DELETE CASCADE,
    item_id UUID NOT NULL REFERENCES evaluation_items(id) ON DELETE CASCADE,
    answer TEXT,
    score DOUBLE PRECISION,
    matched BOOLEAN NOT NULL DEFAULT FALSE,
    duration_ms INT,
    error TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    CONSTRAINT chk_eval_result_score CHECK (score IS NULL OR (score >= 0 AND score <= 1)),
    CONSTRAINT chk_eval_result_duration CHECK (duration_ms IS NULL OR duration_ms >= 0),
    CONSTRAINT uq_eval_result_run_item UNIQUE (run_id, item_id)
    );

CREATE INDEX IF NOT EXISTS idx_evaluation_results_item_id ON evaluation_results (item_id);

COMMIT;
