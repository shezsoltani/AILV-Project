-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- USERS table (for future extensions)
CREATE TABLE users (
                       id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                       username VARCHAR(100) UNIQUE NOT NULL,
                       email VARCHAR(255) UNIQUE NOT NULL,
                       password_hash VARCHAR(255) NOT NULL,
                       created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS generation_requests (
                                                   id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    request_type VARCHAR(20) NOT NULL DEFAULT 'questions', -- 'questions' | 'slides'
    topic TEXT NOT NULL,
    language VARCHAR(10) NOT NULL,
    count INT NOT NULL DEFAULT 1,           -- Anzahl Fragen (nur bei request_type='questions')
    slide_count INT NULL,                   -- Anzahl Folien  (nur bei request_type='slides')
    types JSONB NOT NULL DEFAULT '[]'::jsonb,
    difficulty_distribution JSONB NULL,
    target_audience TEXT NULL,
    context_text TEXT NULL,
    upload_context TEXT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    CONSTRAINT chk_request_type CHECK (request_type IN ('questions', 'slides'))
    );

CREATE INDEX idx_generation_requests_user_id ON generation_requests (user_id);

CREATE TABLE IF NOT EXISTS prompts (
                                       id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    request_id UUID NOT NULL REFERENCES generation_requests(id) ON DELETE CASCADE,
    stage VARCHAR(50) NOT NULL,        -- e.g. SKELETON, CONTENT, IMPROVE
    prompt_text TEXT,
    response_text TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now()
    );

CREATE INDEX idx_prompts_request_id ON prompts (request_id);

CREATE TABLE IF NOT EXISTS generated_questions (
                                                   id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    request_id UUID NOT NULL
    REFERENCES generation_requests(id) ON DELETE CASCADE,
    prompt_id UUID NOT NULL
    REFERENCES prompts(id) ON DELETE CASCADE,
    stage VARCHAR(50) NOT NULL,  -- z.B. SKELETON, CONTENT, IMPROVE
    type VARCHAR(50),
    difficulty VARCHAR(20),
    stem TEXT,
    choices JSONB,
    correct_index INT,
    correct_indices JSONB,
    answer TEXT,                  -- for SHORT_ANSWER: correct answer
    rationale TEXT,
    fact_check JSONB,             -- optionales Fact-Checking-Ergebnis (SCRUM-63)
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now()
    );

-- QUESTIONS table (finalized items)
CREATE TABLE IF NOT EXISTS questions (
                                         id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    request_id UUID NOT NULL REFERENCES generation_requests(id) ON DELETE CASCADE,
    prompt_id UUID REFERENCES prompts(id) ON DELETE SET NULL,
    type VARCHAR(50),
    difficulty VARCHAR(20),
    stem TEXT,
    choices JSONB,
    correct_index INT,
    correct_indices JSONB,
    answer TEXT,                        -- for SHORT_ANSWER: correct answer
    rationale TEXT,
    fact_check JSONB,                   -- optionales Fact-Checking-Ergebnis (SCRUM-63)
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now()
    );

CREATE INDEX idx_questions_request_id ON questions (request_id);

-- COURSES (Lehrveranstaltungen, gehoeren genau einem Benutzer)
-- Hinweis: bestehende Datenbanken erhalten diese Tabellen ueber
-- db-migrations/001_add_courses.up.sql (diese Datei laeuft nur bei leerer DB).
CREATE TABLE IF NOT EXISTS courses (
                                       id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    CONSTRAINT chk_course_name_not_blank CHECK (length(btrim(name)) > 0)
    );

CREATE INDEX IF NOT EXISTS idx_courses_user_id ON courses (user_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_courses_user_name ON courses (user_id, lower(name));

-- QUESTION_COURSES (Zuordnung Frage <-> LV, N:M, optional)
-- Loeschen einer LV oder Frage entfernt nur die Zuordnung, nie die andere Seite.
CREATE TABLE IF NOT EXISTS question_courses (
                                                question_id UUID NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    PRIMARY KEY (question_id, course_id)
    );

CREATE INDEX IF NOT EXISTS idx_question_courses_course_id ON question_courses (course_id);

-- GENERATED_SLIDES (temporÃ¤re LLM-Ausgabe)
CREATE TABLE IF NOT EXISTS generated_slides (
                                                id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    request_id UUID NOT NULL REFERENCES generation_requests(id) ON DELETE CASCADE,
    prompt_id UUID NOT NULL REFERENCES prompts(id) ON DELETE CASCADE,
    stage VARCHAR(50) NOT NULL,
    position INT NOT NULL,
    slide_type VARCHAR(50),
    title TEXT,
    bullets JSONB,
    examples JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now()
    );

CREATE INDEX idx_generated_slides_request_id ON generated_slides(request_id);

-- SLIDE_DECKS (finale Foliensammlung)
CREATE TABLE IF NOT EXISTS slide_decks (
                                           id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    request_id UUID REFERENCES generation_requests(id) ON DELETE SET NULL,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now()
    );

CREATE INDEX idx_slide_decks_user_id ON slide_decks(user_id);

-- SLIDES (einzelne Folien eines Decks)
CREATE TABLE IF NOT EXISTS slides (
                                      id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    deck_id UUID NOT NULL REFERENCES slide_decks(id) ON DELETE CASCADE,
    position INT NOT NULL,
    slide_type VARCHAR(50),
    title TEXT,
    bullets JSONB,
    examples JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now()
    );

CREATE INDEX idx_slides_deck_id ON slides(deck_id);

-- SLIDE_DECK_COURSES (Zuordnung Foliendeck <-> LV, N:M, optional, SCRUM-85)
-- Loeschen einer LV oder eines Decks entfernt nur die Zuordnung, nie die andere Seite.
CREATE TABLE IF NOT EXISTS slide_deck_courses (
    deck_id UUID NOT NULL REFERENCES slide_decks(id) ON DELETE CASCADE,
    course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    PRIMARY KEY (deck_id, course_id)
    );

CREATE INDEX IF NOT EXISTS idx_slide_deck_courses_course_id ON slide_deck_courses (course_id);

CREATE TABLE IF NOT EXISTS prompt_templates (
                                                id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    stage VARCHAR(50) NOT NULL,          -- z.B. 'SKELETON', 'CONTENT', 'IMPROVE'
    language VARCHAR(8) DEFAULT 'de',
    template TEXT NOT NULL              -- der eigentliche Prompt-Text (mit Platzhaltern)
    );

CREATE INDEX IF NOT EXISTS idx_prompt_templates_stage ON prompt_templates(stage);
CREATE INDEX IF NOT EXISTS idx_prompt_templates_language ON prompt_templates(language);

CREATE TABLE IF NOT EXISTS password_reset_tokens (
                                                     id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token VARCHAR(255) UNIQUE NOT NULL,
    expires_at TIMESTAMP NOT NULL,
    used BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

CREATE INDEX idx_password_reset_user_id
    ON password_reset_tokens(user_id);

CREATE TABLE IF NOT EXISTS jobs (
                                    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    job_type VARCHAR(50) NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'pending',
    progress INT NOT NULL DEFAULT 0,
    stage_label VARCHAR(100),
    batch_current INT NOT NULL DEFAULT 0,
    batch_total INT NOT NULL DEFAULT 1,
    batch_retrying BOOLEAN NOT NULL DEFAULT FALSE,
    request_data JSONB,
    result_data JSONB,
    error_message TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    CONSTRAINT chk_job_status CHECK (status IN ('pending', 'running', 'completed', 'failed')),
    CONSTRAINT chk_job_progress CHECK (progress >= 0 AND progress <= 100)
    );

CREATE INDEX idx_jobs_user_id ON jobs(user_id);
CREATE INDEX idx_jobs_status  ON jobs(status);

-- ============================================================================
-- EVALUIERUNG (SCRUM-19, Epic SCRUM-72): Test-Sets, Testfragen, Testlaeufe, Ergebnisse
-- Loeschen eines Test-Sets loescht seine Fragen, Laeufe und Ergebnisse mit.
-- Die Evaluierung ist unabhaengig vom Fragenarchiv.
-- ============================================================================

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
