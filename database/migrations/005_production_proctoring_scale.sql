-- ==============================================================================
-- Migration 005: Production Access Codes, Persistent Email Outbox,
-- AI Token & Cost Tracking, Live Camera Proctoring State, and Security Audits
-- ==============================================================================

ALTER TABLE exams
    ADD COLUMN IF NOT EXISTS require_camera_proctoring BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS require_fullscreen BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS allow_question_pool_reuse BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS max_tokens_budget INTEGER NOT NULL DEFAULT 200000,
    ADD COLUMN IF NOT EXISTS max_tokens_per_student INTEGER NOT NULL DEFAULT 12000;

ALTER TABLE exam_access_codes
    ADD COLUMN IF NOT EXISTS batch_id UUID,
    ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS revoked_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS failed_attempts INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS locked_until TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS issued_at TIMESTAMPTZ NOT NULL DEFAULT NOW();

ALTER TABLE exam_attempts
    ADD COLUMN IF NOT EXISTS camera_status VARCHAR(30) NOT NULL DEFAULT 'unknown',
    ADD COLUMN IF NOT EXISTS face_status VARCHAR(30) NOT NULL DEFAULT 'unknown',
    ADD COLUMN IF NOT EXISTS lighting_status VARCHAR(30) NOT NULL DEFAULT 'unknown',
    ADD COLUMN IF NOT EXISTS fullscreen_active BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS last_activity_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ADD COLUMN IF NOT EXISTS flagged_for_review BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE email_logs DROP CONSTRAINT IF EXISTS email_logs_status_check;
ALTER TABLE email_logs
    ADD CONSTRAINT email_logs_status_check
    CHECK (status IN ('pending', 'queued', 'sending', 'sent', 'delivered', 'bounced', 'failed', 'skipped_no_credentials'));

ALTER TABLE email_logs
    ADD COLUMN IF NOT EXISTS outbox_id UUID,
    ADD COLUMN IF NOT EXISTS provider_response JSONB NOT NULL DEFAULT '{}'::jsonb;

ALTER TABLE ai_generation_logs
    ADD COLUMN IF NOT EXISTS prompt_tokens INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS completion_tokens INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS total_tokens INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS estimated_cost_usd NUMERIC(10,6) NOT NULL DEFAULT 0.0,
    ADD COLUMN IF NOT EXISTS from_pool_count INTEGER NOT NULL DEFAULT 0;

ALTER TABLE institute_settings
    ADD COLUMN IF NOT EXISTS max_ai_concurrency INTEGER NOT NULL DEFAULT 4,
    ADD COLUMN IF NOT EXISTS default_max_tokens_per_student INTEGER NOT NULL DEFAULT 12000,
    ADD COLUMN IF NOT EXISTS resend_webhook_secret_encrypted TEXT;

CREATE TABLE IF NOT EXISTS email_outbox (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    exam_id UUID NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    email_log_id UUID,
    recipient_email TEXT NOT NULL,
    subject TEXT NOT NULL,
    html_body TEXT NOT NULL,
    invitation_type TEXT NOT NULL DEFAULT 'invitation',
    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('pending', 'queued', 'sending', 'sent', 'delivered', 'bounced', 'failed', 'skipped_no_credentials')),
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    next_retry_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    locked_at TIMESTAMPTZ,
    provider_message_id TEXT,
    provider_response JSONB NOT NULL DEFAULT '{}'::jsonb,
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS security_audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_role VARCHAR(30) NOT NULL,
    actor_id UUID,
    actor_identifier TEXT,
    event_type VARCHAR(64) NOT NULL,
    exam_id UUID,
    ip_address VARCHAR(64),
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_outbox_status_next_retry ON email_outbox(status, next_retry_at);
CREATE INDEX IF NOT EXISTS idx_access_codes_code_hash ON exam_access_codes(code_hash);
CREATE INDEX IF NOT EXISTS idx_sec_audit_event_created ON security_audit_logs(event_type, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_monitoring_attempt_occurred ON exam_monitoring_events(attempt_id, occurred_at DESC);
