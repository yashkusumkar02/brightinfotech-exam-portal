-- Migration 006: Excel-Based Unique Exam Code Generation & Distribution

ALTER TABLE exam_access_codes ADD COLUMN IF NOT EXISTS code_encrypted TEXT;

CREATE UNIQUE INDEX IF NOT EXISTS uq_exam_code_hash ON exam_access_codes(exam_id, code_hash);
CREATE INDEX IF NOT EXISTS ix_exam_access_codes_exam_active ON exam_access_codes(exam_id, is_active);
