-- Migration 009: AI Question Recovery Telemetry, 2-Strike Tab Switch Policy, and Diagnostic Result Scorecards
-- Safe & idempotent additive migration preserving all existing data.

ALTER TABLE question_bank ADD COLUMN IF NOT EXISTS structural_fingerprint VARCHAR(128);
ALTER TABLE question_bank ADD COLUMN IF NOT EXISTS generated_by_provider VARCHAR(80);

ALTER TABLE exam_generation_jobs ADD COLUMN IF NOT EXISTS duplicate_questions INTEGER NOT NULL DEFAULT 0;
ALTER TABLE exam_generation_jobs ADD COLUMN IF NOT EXISTS rejected_questions INTEGER NOT NULL DEFAULT 0;

ALTER TABLE exam_generation_logs ADD COLUMN IF NOT EXISTS batch_status VARCHAR(40);
ALTER TABLE exam_generation_logs ADD COLUMN IF NOT EXISTS question_type_target VARCHAR(40);
ALTER TABLE exam_generation_logs ADD COLUMN IF NOT EXISTS requested_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE exam_generation_logs ADD COLUMN IF NOT EXISTS generated_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE exam_generation_logs ADD COLUMN IF NOT EXISTS parsed_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE exam_generation_logs ADD COLUMN IF NOT EXISTS validated_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE exam_generation_logs ADD COLUMN IF NOT EXISTS duplicate_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE exam_generation_logs ADD COLUMN IF NOT EXISTS rejected_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE exam_generation_logs ADD COLUMN IF NOT EXISTS saved_count INTEGER NOT NULL DEFAULT 0;

ALTER TABLE exams ADD COLUMN IF NOT EXISTS max_tab_switches INTEGER NOT NULL DEFAULT 2;

ALTER TABLE exam_attempts ADD COLUMN IF NOT EXISTS tab_switch_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE exam_attempts ADD COLUMN IF NOT EXISTS termination_reason TEXT;

ALTER TABLE result_reports ADD COLUMN IF NOT EXISTS passing_marks FLOAT NOT NULL DEFAULT 0.0;
ALTER TABLE result_reports ADD COLUMN IF NOT EXISTS section_breakdown JSON NOT NULL DEFAULT '[]';
ALTER TABLE result_reports ADD COLUMN IF NOT EXISTS weak_areas JSON NOT NULL DEFAULT '[]';
ALTER TABLE result_reports ADD COLUMN IF NOT EXISTS failure_reasons JSON NOT NULL DEFAULT '[]';
