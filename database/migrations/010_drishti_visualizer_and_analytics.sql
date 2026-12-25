-- DRISHTI Phase 11 Migration: Interactive Code Visualization & Analytics Tables
-- Preserves all existing examination, student, batch, result, and audit tables.

CREATE TABLE IF NOT EXISTS visualization_templates (
    id VARCHAR(36) PRIMARY KEY,
    slug VARCHAR(100) UNIQUE NOT NULL,
    title VARCHAR(200) NOT NULL,
    category VARCHAR(80) NOT NULL,
    difficulty VARCHAR(20) NOT NULL DEFAULT 'beginner',
    description TEXT NOT NULL,
    code_content TEXT NOT NULL,
    default_stdin TEXT NOT NULL DEFAULT '',
    concepts JSON NOT NULL DEFAULT '[]',
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS visualization_sessions (
    id VARCHAR(36) PRIMARY KEY,
    student_id VARCHAR(36) REFERENCES students(id) ON DELETE CASCADE,
    batch_id VARCHAR(36) REFERENCES batches(id) ON DELETE SET NULL,
    template_id VARCHAR(36) REFERENCES visualization_templates(id) ON DELETE SET NULL,
    title VARCHAR(200) NOT NULL DEFAULT 'Custom Python Program',
    code_hash VARCHAR(64) NOT NULL,
    source_code_preview TEXT NOT NULL DEFAULT '',
    concept_tags JSON NOT NULL DEFAULT '[]',
    status VARCHAR(30) NOT NULL DEFAULT 'completed',
    error_type VARCHAR(80),
    error_message TEXT,
    total_steps INTEGER NOT NULL DEFAULT 0,
    execution_time_ms INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_viz_sessions_student ON visualization_sessions(student_id);
CREATE INDEX IF NOT EXISTS ix_viz_sessions_batch ON visualization_sessions(batch_id);
CREATE INDEX IF NOT EXISTS ix_viz_sessions_created ON visualization_sessions(created_at);

CREATE TABLE IF NOT EXISTS visualization_execution_steps (
    id VARCHAR(36) PRIMARY KEY,
    session_id VARCHAR(36) NOT NULL REFERENCES visualization_sessions(id) ON DELETE CASCADE,
    step_index INTEGER NOT NULL,
    line_number INTEGER NOT NULL,
    event_type VARCHAR(30) NOT NULL,
    function_name VARCHAR(120) NOT NULL DEFAULT '<module>',
    variables_snapshot JSON NOT NULL DEFAULT '{}',
    call_stack JSON NOT NULL DEFAULT '[]',
    stdout_snapshot TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_viz_steps_session ON visualization_execution_steps(session_id);

CREATE TABLE IF NOT EXISTS visualization_activity (
    id VARCHAR(36) PRIMARY KEY,
    student_id VARCHAR(36) REFERENCES students(id) ON DELETE CASCADE,
    batch_id VARCHAR(36) REFERENCES batches(id) ON DELETE SET NULL,
    session_id VARCHAR(36) REFERENCES visualization_sessions(id) ON DELETE CASCADE,
    concept VARCHAR(80) NOT NULL,
    event_action VARCHAR(40) NOT NULL DEFAULT 'run',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_viz_activity_student ON visualization_activity(student_id);
CREATE INDEX IF NOT EXISTS ix_viz_activity_concept ON visualization_activity(concept);
