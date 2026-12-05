-- ==============================================================================
-- BrightInfoTech - Default Institute Settings Seed
-- Admin account should be created using backend/scripts/seed_admin.py
-- with INITIAL_ADMIN_EMAIL and INITIAL_ADMIN_PASSWORD from environment variables.
-- ==============================================================================

INSERT INTO institute_settings (
    institute_name,
    default_ai_provider,
    default_email_provider,
    default_passing_percentage,
    default_duration_minutes,
    auto_release_results,
    default_instructions
)
SELECT
    'BrightInfoTech',
    'grok',
    'resend',
    40.00,
    60,
    FALSE,
    '1. Ensure a stable internet connection before starting.\n2. Webcam access is required during the exam (microphone is never used).\n3. Do not switch tabs or exit fullscreen mode.\n4. Your answers and code are auto-saved continuously.'
WHERE NOT EXISTS (SELECT 1 FROM institute_settings);
