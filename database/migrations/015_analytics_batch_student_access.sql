-- 015_analytics_batch_student_access.sql
-- Batch-wise and student-wise Data Analytics tab visibility and library permissions.
-- All batches default to disabled (no row or is_enabled = FALSE) until explicitly enabled by an admin.

CREATE TABLE IF NOT EXISTS analytics_batch_access (
    id VARCHAR(36) PRIMARY KEY,
    batch_id VARCHAR(36) NOT NULL UNIQUE REFERENCES batches(id) ON DELETE CASCADE,
    is_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    learning_status VARCHAR(40) NOT NULL DEFAULT 'not_started',
    enabled_libraries JSON NOT NULL DEFAULT '[]',
    updated_by VARCHAR(36) REFERENCES admins(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analytics_student_access (
    id VARCHAR(36) PRIMARY KEY,
    student_id VARCHAR(36) NOT NULL UNIQUE REFERENCES students(id) ON DELETE CASCADE,
    override_mode VARCHAR(20) NOT NULL DEFAULT 'inherit',
    enabled_libraries JSON NOT NULL DEFAULT '[]',
    reason VARCHAR(255),
    updated_by VARCHAR(36) REFERENCES admins(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
