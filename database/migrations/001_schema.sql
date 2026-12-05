-- ==============================================================================
-- BrightInfoTech - AI-Powered Python Examination Portal
-- Migration 001: Core Relational Schema (PostgreSQL / Supabase)
-- ==============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Reusable updated_at trigger
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- 1. Admins
CREATE TABLE IF NOT EXISTS admins (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Students (Admin-created only; public registration disabled)
CREATE TABLE IF NOT EXISTS students (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    student_code TEXT NOT NULL UNIQUE,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    phone TEXT,
    password_hash TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Batches
CREATE TABLE IF NOT EXISTS batches (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL UNIQUE,
    course_name TEXT NOT NULL DEFAULT 'Python Programming',
    description TEXT,
    start_date DATE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. Batch-Student Membership
CREATE TABLE IF NOT EXISTS batch_students (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    batch_id UUID NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_batch_student UNIQUE (batch_id, student_id)
);

-- 5. Exams
CREATE TABLE IF NOT EXISTS exams (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title TEXT NOT NULL,
    description TEXT,
    course_name TEXT NOT NULL DEFAULT 'Python Programming',
    batch_id UUID REFERENCES batches(id) ON DELETE SET NULL,
    syllabus_topics JSONB NOT NULL DEFAULT '[]'::jsonb,
    exam_date DATE NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    duration_minutes INTEGER NOT NULL CHECK (duration_minutes > 0),
    total_marks NUMERIC(8,2) NOT NULL CHECK (total_marks > 0),
    passing_marks NUMERIC(8,2) NOT NULL CHECK (passing_marks >= 0),
    mcq_count INTEGER NOT NULL DEFAULT 0 CHECK (mcq_count >= 0),
    coding_count INTEGER NOT NULL DEFAULT 0 CHECK (coding_count >= 0),
    output_count INTEGER NOT NULL DEFAULT 0 CHECK (output_count >= 0),
    debugging_count INTEGER NOT NULL DEFAULT 0 CHECK (debugging_count >= 0),
    difficulty TEXT NOT NULL DEFAULT 'medium' CHECK (difficulty IN ('easy', 'medium', 'hard', 'mixed')),
    negative_marking_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    negative_marks_per_wrong NUMERIC(6,2) NOT NULL DEFAULT 0,
    randomize_questions BOOLEAN NOT NULL DEFAULT TRUE,
    randomize_options BOOLEAN NOT NULL DEFAULT TRUE,
    allow_navigation BOOLEAN NOT NULL DEFAULT TRUE,
    max_attempts INTEGER NOT NULL DEFAULT 1 CHECK (max_attempts >= 1),
    results_released BOOLEAN NOT NULL DEFAULT FALSE,
    instructions TEXT,
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'scheduled', 'live', 'completed', 'cancelled')),
    created_by UUID REFERENCES admins(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. Exam Assignments
CREATE TABLE IF NOT EXISTS exam_assignments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    exam_id UUID NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_exam_assignment UNIQUE (exam_id, student_id)
);

-- 7. Question Bank
CREATE TABLE IF NOT EXISTS question_bank (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    course_name TEXT NOT NULL DEFAULT 'Python Programming',
    topic TEXT NOT NULL,
    difficulty TEXT NOT NULL CHECK (difficulty IN ('easy', 'medium', 'hard')),
    question_type TEXT NOT NULL CHECK (question_type IN ('mcq', 'output_based', 'debugging', 'coding')),
    question_text TEXT NOT NULL,
    code_snippet TEXT,
    marks NUMERIC(6,2) NOT NULL CHECK (marks > 0),
    options JSONB NOT NULL DEFAULT '[]'::jsonb,
    correct_answer TEXT,
    explanation TEXT,
    starter_code TEXT,
    public_test_cases JSONB NOT NULL DEFAULT '[]'::jsonb,
    hidden_test_cases JSONB NOT NULL DEFAULT '[]'::jsonb,
    execution_timeout_sec INTEGER NOT NULL DEFAULT 5,
    memory_limit_mb INTEGER NOT NULL DEFAULT 128,
    is_ai_generated BOOLEAN NOT NULL DEFAULT FALSE,
    is_approved BOOLEAN NOT NULL DEFAULT TRUE,
    created_by UUID REFERENCES admins(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. Exam Question Allocations (Unique, Deterministic Paper Per Student)
CREATE TABLE IF NOT EXISTS exam_question_allocations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    exam_id UUID NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    question_id UUID NOT NULL REFERENCES question_bank(id) ON DELETE RESTRICT,
    question_order INTEGER NOT NULL,
    option_order JSONB NOT NULL DEFAULT '[]'::jsonb,
    allocated_marks NUMERIC(6,2) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_exam_student_question UNIQUE (exam_id, student_id, question_id)
);

-- 9. Exam Access Codes (Stores SHA-256/HMAC Hash Only)
CREATE TABLE IF NOT EXISTS exam_access_codes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    exam_id UUID NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    code_hash TEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    is_used BOOLEAN NOT NULL DEFAULT FALSE,
    used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_exam_student_code UNIQUE (exam_id, student_id)
);

-- 10. Exam Attempts
CREATE TABLE IF NOT EXISTS exam_attempts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    exam_id UUID NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    attempt_number INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'in_progress' CHECK (status IN ('in_progress', 'submitted', 'auto_submitted', 'expired')),
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    submitted_at TIMESTAMPTZ,
    camera_consent_given BOOLEAN NOT NULL DEFAULT FALSE,
    total_score NUMERIC(8,2) NOT NULL DEFAULT 0,
    mcq_score NUMERIC(8,2) NOT NULL DEFAULT 0,
    coding_score NUMERIC(8,2) NOT NULL DEFAULT 0,
    max_score NUMERIC(8,2) NOT NULL DEFAULT 0,
    percentage NUMERIC(6,2) NOT NULL DEFAULT 0,
    passed BOOLEAN NOT NULL DEFAULT FALSE,
    warning_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_attempt_number UNIQUE (exam_id, student_id, attempt_number)
);

-- 11. Student Answers
CREATE TABLE IF NOT EXISTS student_answers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    attempt_id UUID NOT NULL REFERENCES exam_attempts(id) ON DELETE CASCADE,
    question_id UUID NOT NULL REFERENCES question_bank(id) ON DELETE RESTRICT,
    selected_option TEXT,
    submitted_code TEXT,
    marked_for_review BOOLEAN NOT NULL DEFAULT FALSE,
    visited BOOLEAN NOT NULL DEFAULT TRUE,
    is_correct BOOLEAN,
    marks_awarded NUMERIC(6,2) NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_attempt_question_answer UNIQUE (attempt_id, question_id)
);

-- 12. Coding Submissions (Run & Final Submit History)
CREATE TABLE IF NOT EXISTS coding_submissions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    attempt_id UUID NOT NULL REFERENCES exam_attempts(id) ON DELETE CASCADE,
    question_id UUID NOT NULL REFERENCES question_bank(id) ON DELETE RESTRICT,
    student_id UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    source_code TEXT NOT NULL,
    stdin_input TEXT NOT NULL DEFAULT '',
    is_final_submission BOOLEAN NOT NULL DEFAULT FALSE,
    stdout_output TEXT,
    stderr_output TEXT,
    exit_code INTEGER,
    execution_time_ms INTEGER,
    status TEXT NOT NULL DEFAULT 'completed',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 13. Coding Evaluations (Test Case Scoring)
CREATE TABLE IF NOT EXISTS coding_evaluations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    submission_id UUID NOT NULL REFERENCES coding_submissions(id) ON DELETE CASCADE,
    attempt_id UUID NOT NULL REFERENCES exam_attempts(id) ON DELETE CASCADE,
    question_id UUID NOT NULL REFERENCES question_bank(id) ON DELETE RESTRICT,
    total_tests INTEGER NOT NULL,
    passed_tests INTEGER NOT NULL,
    failed_tests INTEGER NOT NULL,
    total_weight NUMERIC(8,2) NOT NULL,
    earned_weight NUMERIC(8,2) NOT NULL,
    marks_awarded NUMERIC(6,2) NOT NULL,
    max_marks NUMERIC(6,2) NOT NULL,
    execution_time_ms INTEGER NOT NULL DEFAULT 0,
    test_results JSONB NOT NULL DEFAULT '[]'::jsonb,
    evaluated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_coding_eval_attempt_q UNIQUE (attempt_id, question_id)
);

-- 14. Exam Monitoring Events (Camera Status, Tab Switch, Visibility, Fullscreen)
CREATE TABLE IF NOT EXISTS exam_monitoring_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    attempt_id UUID NOT NULL REFERENCES exam_attempts(id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 15. Email Logs
CREATE TABLE IF NOT EXISTS email_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    exam_id UUID NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    recipient_email TEXT NOT NULL,
    subject TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('sent', 'failed', 'skipped_no_credentials')),
    provider_message_id TEXT,
    error_message TEXT,
    sent_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 16. Result Reports
CREATE TABLE IF NOT EXISTS result_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    attempt_id UUID NOT NULL UNIQUE REFERENCES exam_attempts(id) ON DELETE CASCADE,
    exam_id UUID NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    total_marks NUMERIC(8,2) NOT NULL,
    obtained_marks NUMERIC(8,2) NOT NULL,
    percentage NUMERIC(6,2) NOT NULL,
    passed BOOLEAN NOT NULL,
    mcq_score NUMERIC(8,2) NOT NULL DEFAULT 0,
    coding_score NUMERIC(8,2) NOT NULL DEFAULT 0,
    correct_count INTEGER NOT NULL DEFAULT 0,
    incorrect_count INTEGER NOT NULL DEFAULT 0,
    unanswered_count INTEGER NOT NULL DEFAULT 0,
    topic_breakdown JSONB NOT NULL DEFAULT '[]'::jsonb,
    improvement_suggestions JSONB NOT NULL DEFAULT '[]'::jsonb,
    time_taken_seconds INTEGER NOT NULL DEFAULT 0,
    generated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 17. Institute Settings
CREATE TABLE IF NOT EXISTS institute_settings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institute_name TEXT NOT NULL DEFAULT 'BrightInfoTech',
    logo_url TEXT,
    support_email TEXT,
    default_ai_provider TEXT NOT NULL DEFAULT 'grok',
    ai_model TEXT NOT NULL DEFAULT 'grok-4.7',
    ai_base_url TEXT,
    ai_api_key_encrypted TEXT,
    ai_connection_verified BOOLEAN NOT NULL DEFAULT FALSE,
    ai_last_verified_at TIMESTAMPTZ,
    default_email_provider TEXT NOT NULL DEFAULT 'resend',
    default_passing_percentage NUMERIC(5,2) NOT NULL DEFAULT 40.00,
    default_duration_minutes INTEGER NOT NULL DEFAULT 60,
    auto_release_results BOOLEAN NOT NULL DEFAULT FALSE,
    default_instructions TEXT NOT NULL DEFAULT 'Read each question carefully. Camera permission is required throughout the examination.',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_students_active ON students(is_active);
CREATE INDEX IF NOT EXISTS idx_batch_students_batch ON batch_students(batch_id);
CREATE INDEX IF NOT EXISTS idx_batch_students_student ON batch_students(student_id);
CREATE INDEX IF NOT EXISTS idx_exams_status_date ON exams(status, exam_date);
CREATE INDEX IF NOT EXISTS idx_question_bank_filter ON question_bank(course_name, topic, difficulty, question_type, is_approved);
CREATE INDEX IF NOT EXISTS idx_allocations_exam_student ON exam_question_allocations(exam_id, student_id);
CREATE INDEX IF NOT EXISTS idx_attempts_exam_student ON exam_attempts(exam_id, student_id);
CREATE INDEX IF NOT EXISTS idx_monitoring_attempt ON exam_monitoring_events(attempt_id, occurred_at);
CREATE INDEX IF NOT EXISTS idx_email_logs_exam ON email_logs(exam_id, student_id);
CREATE INDEX IF NOT EXISTS idx_result_reports_exam_student ON result_reports(exam_id, student_id);
