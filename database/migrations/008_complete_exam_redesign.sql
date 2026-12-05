-- Migration 008: BrightInfoTech Complete Exam Engine Redesign
-- Modules 1-12: Pre-generated Question Banks, Versioned Student Papers,
-- Persistent Generation Jobs/Logs, Multi-Provider AI Config, and No Resend Dependency.
-- Safe & additive migration: preserves all existing exams, students, access codes, attempts, and reports.

ALTER TABLE exams ADD COLUMN IF NOT EXISTS question_bank_version INTEGER NOT NULL DEFAULT 1;
ALTER TABLE exams ADD COLUMN IF NOT EXISTS papers_ready BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE exams ADD COLUMN IF NOT EXISTS selected_ai_provider VARCHAR(50);
ALTER TABLE exams ADD COLUMN IF NOT EXISTS selected_ai_model VARCHAR(150);
ALTER TABLE exams ADD COLUMN IF NOT EXISTS paper_reserve_ratio FLOAT NOT NULL DEFAULT 1.5;
ALTER TABLE exams ADD COLUMN IF NOT EXISTS reference_study_material TEXT;

ALTER TABLE question_bank ADD COLUMN IF NOT EXISTS exam_generation_job_id VARCHAR(36);
ALTER TABLE question_bank ADD COLUMN IF NOT EXISTS question_bank_version INTEGER NOT NULL DEFAULT 1;
ALTER TABLE question_bank ADD COLUMN IF NOT EXISTS reference_solution TEXT;
ALTER TABLE question_bank ADD COLUMN IF NOT EXISTS constraints TEXT;
ALTER TABLE question_bank ADD COLUMN IF NOT EXISTS input_description TEXT;
ALTER TABLE question_bank ADD COLUMN IF NOT EXISTS output_description TEXT;
ALTER TABLE question_bank ADD COLUMN IF NOT EXISTS syllabus_topic_verified BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE question_bank ADD COLUMN IF NOT EXISTS validation_status VARCHAR(20) NOT NULL DEFAULT 'valid';

ALTER TABLE exam_question_allocations ADD COLUMN IF NOT EXISTS paper_id VARCHAR(36);
ALTER TABLE exam_question_allocations ADD COLUMN IF NOT EXISTS paper_version INTEGER NOT NULL DEFAULT 1;

CREATE TABLE IF NOT EXISTS ai_provider_configurations (
    id VARCHAR(36) PRIMARY KEY,
    provider VARCHAR(50) UNIQUE NOT NULL,
    display_name VARCHAR(100) NOT NULL,
    is_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    priority_order INTEGER NOT NULL DEFAULT 10,
    role VARCHAR(20) NOT NULL DEFAULT 'alternative',
    model_name VARCHAR(150) NOT NULL DEFAULT '',
    base_url TEXT,
    api_key_encrypted TEXT,
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    connection_status VARCHAR(20) NOT NULL DEFAULT 'unverified',
    last_error TEXT,
    last_verified_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS exam_generation_jobs (
    id VARCHAR(36) PRIMARY KEY,
    exam_id VARCHAR(36) NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    status VARCHAR(30) NOT NULL DEFAULT 'pending',
    question_bank_version INTEGER NOT NULL DEFAULT 1,
    provider_selected VARCHAR(50),
    model_selected VARCHAR(150),
    provider_used VARCHAR(80),
    total_required_bank_questions INTEGER NOT NULL DEFAULT 0,
    questions_generated INTEGER NOT NULL DEFAULT 0,
    questions_validated INTEGER NOT NULL DEFAULT 0,
    questions_reused INTEGER NOT NULL DEFAULT 0,
    failed_questions INTEGER NOT NULL DEFAULT 0,
    assigned_students_total INTEGER NOT NULL DEFAULT 0,
    papers_generated INTEGER NOT NULL DEFAULT 0,
    papers_failed INTEGER NOT NULL DEFAULT 0,
    failed_student_ids JSON NOT NULL DEFAULT '[]',
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    estimated_cost_usd FLOAT NOT NULL DEFAULT 0.0,
    token_budget INTEGER,
    error_message TEXT,
    started_at TIMESTAMP WITH TIME ZONE,
    completed_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_exam_generation_jobs_exam_id ON exam_generation_jobs(exam_id);

CREATE TABLE IF NOT EXISTS exam_generation_logs (
    id VARCHAR(36) PRIMARY KEY,
    job_id VARCHAR(36) REFERENCES exam_generation_jobs(id) ON DELETE CASCADE,
    exam_id VARCHAR(36) NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    provider VARCHAR(50),
    model VARCHAR(150),
    stage VARCHAR(40) NOT NULL,
    status VARCHAR(20) NOT NULL,
    questions_count INTEGER NOT NULL DEFAULT 0,
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    estimated_cost_usd FLOAT NOT NULL DEFAULT 0.0,
    message TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_exam_generation_logs_exam_id ON exam_generation_logs(exam_id);

CREATE TABLE IF NOT EXISTS student_exam_papers (
    id VARCHAR(36) PRIMARY KEY,
    exam_id VARCHAR(36) NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    student_id VARCHAR(36) NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    paper_version INTEGER NOT NULL DEFAULT 1,
    question_bank_version INTEGER NOT NULL DEFAULT 1,
    status VARCHAR(20) NOT NULL DEFAULT 'ready',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    total_marks FLOAT NOT NULL DEFAULT 0.0,
    question_count INTEGER NOT NULL DEFAULT 0,
    provider_used VARCHAR(80),
    error_message TEXT,
    generated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_exam_student_paper_version UNIQUE (exam_id, student_id, paper_version)
);
CREATE INDEX IF NOT EXISTS ix_student_exam_papers_exam_stu ON student_exam_papers(exam_id, student_id, is_active);

CREATE TABLE IF NOT EXISTS student_exam_paper_questions (
    id VARCHAR(36) PRIMARY KEY,
    paper_id VARCHAR(36) NOT NULL REFERENCES student_exam_papers(id) ON DELETE CASCADE,
    exam_id VARCHAR(36) NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    student_id VARCHAR(36) NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    question_id VARCHAR(36) NOT NULL REFERENCES question_bank(id) ON DELETE RESTRICT,
    question_order INTEGER NOT NULL,
    option_order JSON NOT NULL DEFAULT '[]',
    allocated_marks FLOAT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_paper_question UNIQUE (paper_id, question_id)
);

-- ============================================================
-- ROLLBACK INSTRUCTIONS (manual reversal if downgrading schema):
-- ============================================================
-- DROP TABLE IF EXISTS student_exam_paper_questions;
-- DROP TABLE IF EXISTS student_exam_papers;
-- DROP TABLE IF EXISTS exam_generation_logs;
-- DROP TABLE IF EXISTS exam_generation_jobs;
-- DROP TABLE IF EXISTS ai_provider_configurations;
-- ALTER TABLE exam_question_allocations DROP COLUMN IF EXISTS paper_version;
-- ALTER TABLE exam_question_allocations DROP COLUMN IF EXISTS paper_id;
-- ALTER TABLE question_bank DROP COLUMN IF EXISTS validation_status;
-- ALTER TABLE question_bank DROP COLUMN IF EXISTS syllabus_topic_verified;
-- ALTER TABLE question_bank DROP COLUMN IF EXISTS output_description;
-- ALTER TABLE question_bank DROP COLUMN IF EXISTS input_description;
-- ALTER TABLE question_bank DROP COLUMN IF EXISTS constraints;
-- ALTER TABLE question_bank DROP COLUMN IF EXISTS reference_solution;
-- ALTER TABLE question_bank DROP COLUMN IF EXISTS question_bank_version;
-- ALTER TABLE question_bank DROP COLUMN IF EXISTS exam_generation_job_id;
-- ALTER TABLE exams DROP COLUMN IF EXISTS reference_study_material;
-- ALTER TABLE exams DROP COLUMN IF EXISTS paper_reserve_ratio;
-- ALTER TABLE exams DROP COLUMN IF EXISTS selected_ai_model;
-- ALTER TABLE exams DROP COLUMN IF EXISTS selected_ai_provider;
-- ALTER TABLE exams DROP COLUMN IF EXISTS papers_ready;
-- ALTER TABLE exams DROP COLUMN IF EXISTS question_bank_version;
