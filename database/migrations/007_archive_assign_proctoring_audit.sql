-- Migration 007: Exam Archive, Multi-Batch Assignments, AI Proctoring Config, Evidence Review, Token Revocation & Admin Audit Logs

ALTER TABLE exams ADD COLUMN IF NOT EXISTS batch_ids JSON NOT NULL DEFAULT '[]';
ALTER TABLE exams ADD COLUMN IF NOT EXISTS is_archived BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE exams ADD COLUMN IF NOT EXISTS archived_at TIMESTAMP;
ALTER TABLE exams ADD COLUMN IF NOT EXISTS archived_by VARCHAR(36);
ALTER TABLE exams ADD COLUMN IF NOT EXISTS pre_archive_status VARCHAR(20);
ALTER TABLE exams ADD COLUMN IF NOT EXISTS monitor_tab_switch BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE exams ADD COLUMN IF NOT EXISTS detect_multiple_faces BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE exams ADD COLUMN IF NOT EXISTS detect_no_face BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE exams ADD COLUMN IF NOT EXISTS require_microphone BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE exams ADD COLUMN IF NOT EXISTS capture_evidence BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE exams ADD COLUMN IF NOT EXISTS evidence_retention_days INTEGER NOT NULL DEFAULT 30;

CREATE INDEX IF NOT EXISTS ix_exams_is_archived ON exams(is_archived);

ALTER TABLE exam_monitoring_events ADD COLUMN IF NOT EXISTS exam_id VARCHAR(36);
ALTER TABLE exam_monitoring_events ADD COLUMN IF NOT EXISTS duration_seconds INTEGER NOT NULL DEFAULT 0;

ALTER TABLE security_audit_logs ADD COLUMN IF NOT EXISTS target_type VARCHAR(50);
ALTER TABLE security_audit_logs ADD COLUMN IF NOT EXISTS target_id VARCHAR(64);

CREATE TABLE IF NOT EXISTS proctoring_evidences (
    id VARCHAR(36) PRIMARY KEY,
    exam_id VARCHAR(36) NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    attempt_id VARCHAR(36) NOT NULL REFERENCES exam_attempts(id) ON DELETE CASCADE,
    student_id VARCHAR(36) NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    event_id VARCHAR(36),
    event_type VARCHAR(64) NOT NULL,
    image_data_url TEXT NOT NULL,
    captured_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_proctoring_evidences_exam ON proctoring_evidences(exam_id);
CREATE INDEX IF NOT EXISTS ix_proctoring_evidences_attempt ON proctoring_evidences(attempt_id);

CREATE TABLE IF NOT EXISTS revoked_auth_tokens (
    id VARCHAR(36) PRIMARY KEY,
    jti VARCHAR(64) UNIQUE NOT NULL,
    subject_id VARCHAR(36) NOT NULL,
    role VARCHAR(20) NOT NULL,
    revoked_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP
);
