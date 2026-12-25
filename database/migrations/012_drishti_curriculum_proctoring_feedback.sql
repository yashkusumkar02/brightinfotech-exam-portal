-- 012: DRISHTI Curriculum-Aware AI, Per-Student Proctoring, Exam Security & Practice Feedback

ALTER TABLE exams ADD COLUMN IF NOT EXISTS coding_language VARCHAR(40) NOT NULL DEFAULT 'python';
ALTER TABLE exams ADD COLUMN IF NOT EXISTS proctor_browser_visibility BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE exams ADD COLUMN IF NOT EXISTS proctor_copy_paste_restrict BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE exams ADD COLUMN IF NOT EXISTS proctor_camera_disconnect_alert BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE exams ADD COLUMN IF NOT EXISTS proctor_auto_submit_timer BOOLEAN NOT NULL DEFAULT TRUE;

ALTER TABLE exam_assignments ADD COLUMN IF NOT EXISTS camera_proctoring_enabled BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE exam_attempts ADD COLUMN IF NOT EXISTS camera_proctoring_required BOOLEAN NOT NULL DEFAULT TRUE;

ALTER TABLE exam_monitoring_events ADD COLUMN IF NOT EXISTS confidence_score FLOAT NOT NULL DEFAULT 1.0;
ALTER TABLE exam_monitoring_events ADD COLUMN IF NOT EXISTS review_status VARCHAR(30) NOT NULL DEFAULT 'pending';
ALTER TABLE exam_monitoring_events ADD COLUMN IF NOT EXISTS review_notes TEXT;
ALTER TABLE exam_monitoring_events ADD COLUMN IF NOT EXISTS reviewed_by VARCHAR(36);
ALTER TABLE exam_monitoring_events ADD COLUMN IF NOT EXISTS reviewed_at TIMESTAMPTZ;

ALTER TABLE practice_questions ADD COLUMN IF NOT EXISTS curriculum_topics JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE practice_questions ADD COLUMN IF NOT EXISTS validation_summary JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE practice_questions ADD COLUMN IF NOT EXISTS reference_solution TEXT;
ALTER TABLE practice_questions ADD COLUMN IF NOT EXISTS is_approved BOOLEAN NOT NULL DEFAULT TRUE;

ALTER TABLE question_bank ADD COLUMN IF NOT EXISTS validation_summary JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE question_bank ADD COLUMN IF NOT EXISTS sort_order INTEGER NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS practice_feedback (
    id VARCHAR(36) PRIMARY KEY,
    question_id VARCHAR(36) NOT NULL REFERENCES practice_questions(id) ON DELETE CASCADE,
    student_id VARCHAR(36) NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    category VARCHAR(60) NOT NULL,
    comment TEXT NOT NULL DEFAULT '',
    status VARCHAR(30) NOT NULL DEFAULT 'open',
    admin_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_practice_feedback_question ON practice_feedback(question_id);
CREATE INDEX IF NOT EXISTS ix_practice_feedback_student ON practice_feedback(student_id);
