-- ==============================================================================
-- Migration 004: On-Demand AI Generation, 6 Question Types, Anti-Cheat,
-- Resend Delivery Tracking, Automated Reminders, and Analytics
-- ==============================================================================

ALTER TABLE exams
    ADD COLUMN IF NOT EXISTS syllabus_text TEXT,
    ADD COLUMN IF NOT EXISTS multiple_select_count INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS conceptual_count INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS easy_count INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS medium_count INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS hard_count INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS passing_percentage NUMERIC(5,2) NOT NULL DEFAULT 40.00,
    ADD COLUMN IF NOT EXISTS warning_threshold INTEGER NOT NULL DEFAULT 5,
    ADD COLUMN IF NOT EXISTS remind_24h BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS remind_1h BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS remind_on_start BOOLEAN NOT NULL DEFAULT FALSE;

-- Update question_bank CHECK constraint for new question types (multiple_select, conceptual)
ALTER TABLE question_bank DROP CONSTRAINT IF EXISTS question_bank_question_type_check;
ALTER TABLE question_bank
    ADD CONSTRAINT question_bank_question_type_check
    CHECK (question_type IN ('mcq', 'multiple_select', 'output_based', 'debugging', 'coding', 'conceptual'));

ALTER TABLE question_bank
    ADD COLUMN IF NOT EXISTS exam_id UUID REFERENCES exams(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS attempt_id UUID,
    ADD COLUMN IF NOT EXISTS student_id UUID,
    ADD COLUMN IF NOT EXISTS question_fingerprint TEXT,
    ADD COLUMN IF NOT EXISTS acceptable_answers JSONB NOT NULL DEFAULT '[]'::jsonb;

ALTER TABLE exam_attempts
    ADD COLUMN IF NOT EXISTS active_session_token TEXT;

ALTER TABLE student_answers
    ADD COLUMN IF NOT EXISTS selected_options JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS text_answer TEXT;

ALTER TABLE email_logs DROP CONSTRAINT IF EXISTS email_logs_status_check;
ALTER TABLE email_logs
    ADD CONSTRAINT email_logs_status_check
    CHECK (status IN ('sent', 'delivered', 'failed', 'bounced', 'skipped_no_credentials'));

ALTER TABLE email_logs
    ADD COLUMN IF NOT EXISTS invitation_type TEXT NOT NULL DEFAULT 'invitation',
    ADD COLUMN IF NOT EXISTS delivered_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS provider_event TEXT,
    ADD COLUMN IF NOT EXISTS retry_count INTEGER NOT NULL DEFAULT 0;

ALTER TABLE result_reports
    ADD COLUMN IF NOT EXISTS difficulty_breakdown JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS accuracy_percentage NUMERIC(6,2) NOT NULL DEFAULT 0.0,
    ADD COLUMN IF NOT EXISTS ai_insights JSONB NOT NULL DEFAULT '[]'::jsonb;

ALTER TABLE institute_settings
    ADD COLUMN IF NOT EXISTS fallback_ai_provider TEXT,
    ADD COLUMN IF NOT EXISTS fallback_ai_model TEXT,
    ADD COLUMN IF NOT EXISTS fallback_ai_base_url TEXT,
    ADD COLUMN IF NOT EXISTS fallback_ai_api_key_encrypted TEXT,
    ADD COLUMN IF NOT EXISTS fallback_ai_verified BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS fallback_ai_last_verified_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS resend_api_key_encrypted TEXT,
    ADD COLUMN IF NOT EXISTS resend_from_email TEXT,
    ADD COLUMN IF NOT EXISTS resend_verified BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS resend_last_verified_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS default_warning_threshold INTEGER NOT NULL DEFAULT 5;

CREATE TABLE IF NOT EXISTS exam_reminders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    exam_id UUID NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    reminder_type TEXT NOT NULL CHECK (reminder_type IN ('24h', '1h', 'start')),
    sent_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_exam_student_reminder UNIQUE (exam_id, student_id, reminder_type)
);

CREATE TABLE IF NOT EXISTS ai_generation_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    exam_id UUID REFERENCES exams(id) ON DELETE SET NULL,
    student_id UUID REFERENCES students(id) ON DELETE SET NULL,
    attempt_id UUID,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    used_fallback BOOLEAN NOT NULL DEFAULT FALSE,
    status TEXT NOT NULL CHECK (status IN ('success', 'failed')),
    question_count INTEGER NOT NULL DEFAULT 0,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_qbank_exam_fp ON question_bank(exam_id, question_fingerprint);
CREATE INDEX IF NOT EXISTS idx_ai_gen_logs_exam ON ai_generation_logs(exam_id, created_at);
CREATE INDEX IF NOT EXISTS idx_email_logs_provider_msg ON email_logs(provider_message_id);
