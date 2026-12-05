-- ==============================================================================
-- Migration 003: Admin-managed encrypted AI API key & connection verification
-- ==============================================================================

ALTER TABLE institute_settings
    ADD COLUMN IF NOT EXISTS ai_model TEXT NOT NULL DEFAULT 'grok-4.7',
    ADD COLUMN IF NOT EXISTS ai_base_url TEXT,
    ADD COLUMN IF NOT EXISTS ai_api_key_encrypted TEXT,
    ADD COLUMN IF NOT EXISTS ai_connection_verified BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS ai_last_verified_at TIMESTAMPTZ;
