-- DRISHTI Practice Arena Migration (Independent Python Coding Practice & Analytics)

CREATE TABLE IF NOT EXISTS practice_questions (
    id VARCHAR(36) PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    language VARCHAR(40) NOT NULL DEFAULT 'python',
    topic VARCHAR(100) NOT NULL DEFAULT 'Variables',
    difficulty VARCHAR(20) NOT NULL DEFAULT 'easy',
    description TEXT NOT NULL,
    input_format TEXT DEFAULT '',
    output_format TEXT DEFAULT '',
    constraints TEXT DEFAULT '',
    example_input TEXT DEFAULT '',
    example_output TEXT DEFAULT '',
    explanation TEXT DEFAULT '',
    starter_code TEXT DEFAULT '',
    status VARCHAR(20) NOT NULL DEFAULT 'draft',
    execution_timeout_sec INTEGER NOT NULL DEFAULT 5,
    memory_limit_mb INTEGER NOT NULL DEFAULT 128,
    created_by VARCHAR(36) REFERENCES admins(id) ON DELETE SET NULL,
    published_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_practice_questions_status ON practice_questions(status);
CREATE INDEX IF NOT EXISTS ix_practice_questions_topic ON practice_questions(topic);
CREATE INDEX IF NOT EXISTS ix_practice_questions_difficulty ON practice_questions(difficulty);

CREATE TABLE IF NOT EXISTS practice_assignments (
    id VARCHAR(36) PRIMARY KEY,
    question_id VARCHAR(36) NOT NULL REFERENCES practice_questions(id) ON DELETE CASCADE,
    assignment_scope VARCHAR(20) NOT NULL DEFAULT 'batch',
    batch_id VARCHAR(36) REFERENCES batches(id) ON DELETE CASCADE,
    student_id VARCHAR(36) REFERENCES students(id) ON DELETE CASCADE,
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_practice_assignments_question_id ON practice_assignments(question_id);
CREATE INDEX IF NOT EXISTS ix_practice_assignments_batch_id ON practice_assignments(batch_id);
CREATE INDEX IF NOT EXISTS ix_practice_assignments_student_id ON practice_assignments(student_id);

CREATE TABLE IF NOT EXISTS practice_test_cases (
    id VARCHAR(36) PRIMARY KEY,
    question_id VARCHAR(36) NOT NULL REFERENCES practice_questions(id) ON DELETE CASCADE,
    input_data TEXT NOT NULL DEFAULT '',
    expected_output TEXT NOT NULL DEFAULT '',
    is_hidden BOOLEAN NOT NULL DEFAULT FALSE,
    sort_order INTEGER NOT NULL DEFAULT 1
);

CREATE INDEX IF NOT EXISTS ix_practice_test_cases_question_id ON practice_test_cases(question_id);

CREATE TABLE IF NOT EXISTS practice_hints (
    id VARCHAR(36) PRIMARY KEY,
    question_id VARCHAR(36) NOT NULL REFERENCES practice_questions(id) ON DELETE CASCADE,
    hint_order INTEGER NOT NULL DEFAULT 1,
    hint_text TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_practice_hints_question_id ON practice_hints(question_id);

CREATE TABLE IF NOT EXISTS practice_attempts (
    id VARCHAR(36) PRIMARY KEY,
    question_id VARCHAR(36) NOT NULL REFERENCES practice_questions(id) ON DELETE CASCADE,
    student_id VARCHAR(36) NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    status VARCHAR(30) NOT NULL DEFAULT 'not_started',
    last_code TEXT DEFAULT '',
    attempts_count INTEGER NOT NULL DEFAULT 0,
    hints_revealed INTEGER NOT NULL DEFAULT 0,
    best_passed_tests INTEGER NOT NULL DEFAULT 0,
    total_tests INTEGER NOT NULL DEFAULT 0,
    last_execution_status VARCHAR(40),
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_practice_attempt_question_student UNIQUE (question_id, student_id)
);

CREATE INDEX IF NOT EXISTS ix_practice_attempts_question_id ON practice_attempts(question_id);
CREATE INDEX IF NOT EXISTS ix_practice_attempts_student_id ON practice_attempts(student_id);

CREATE TABLE IF NOT EXISTS practice_submissions (
    id VARCHAR(36) PRIMARY KEY,
    question_id VARCHAR(36) NOT NULL REFERENCES practice_questions(id) ON DELETE CASCADE,
    student_id VARCHAR(36) NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    attempt_id VARCHAR(36) REFERENCES practice_attempts(id) ON DELETE SET NULL,
    language VARCHAR(40) NOT NULL DEFAULT 'python',
    submitted_code TEXT NOT NULL DEFAULT '',
    submission_status VARCHAR(40) NOT NULL,
    passed_test_cases INTEGER NOT NULL DEFAULT 0,
    total_test_cases INTEGER NOT NULL DEFAULT 0,
    execution_time_ms INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    test_results JSONB NOT NULL DEFAULT '[]'::jsonb,
    submitted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_practice_submissions_question_id ON practice_submissions(question_id);
CREATE INDEX IF NOT EXISTS ix_practice_submissions_student_id ON practice_submissions(student_id);
CREATE INDEX IF NOT EXISTS ix_practice_submissions_submitted_at ON practice_submissions(submitted_at);
