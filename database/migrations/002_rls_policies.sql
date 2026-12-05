-- ==============================================================================
-- BrightInfoTech - AI-Powered Python Examination Portal
-- Migration 002: Row Level Security (RLS) Policies for Supabase PostgreSQL
-- ==============================================================================
-- Note: The FastAPI backend connects using a privileged service role / DB owner
-- and enforces strict JWT RBAC at the API layer. Enabling RLS protects against
-- any direct Supabase PostgREST / anon key access.

ALTER TABLE admins ENABLE ROW LEVEL SECURITY;
ALTER TABLE students ENABLE ROW LEVEL SECURITY;
ALTER TABLE batches ENABLE ROW LEVEL SECURITY;
ALTER TABLE batch_students ENABLE ROW LEVEL SECURITY;
ALTER TABLE exams ENABLE ROW LEVEL SECURITY;
ALTER TABLE exam_assignments ENABLE ROW LEVEL SECURITY;
ALTER TABLE question_bank ENABLE ROW LEVEL SECURITY;
ALTER TABLE exam_question_allocations ENABLE ROW LEVEL SECURITY;
ALTER TABLE exam_access_codes ENABLE ROW LEVEL SECURITY;
ALTER TABLE exam_attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE student_answers ENABLE ROW LEVEL SECURITY;
ALTER TABLE coding_submissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE coding_evaluations ENABLE ROW LEVEL SECURITY;
ALTER TABLE exam_monitoring_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE email_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE result_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE institute_settings ENABLE ROW LEVEL SECURITY;

-- Deny all direct PostgREST anon access by default; allow service_role full access.
-- Authenticated student JWTs (if Supabase Auth is used directly) are restricted to
-- their own rows only and NEVER permitted to read question_bank answer keys or access codes.

CREATE POLICY "student_own_profile" ON students
    FOR SELECT USING (auth.uid() = id);

CREATE POLICY "student_own_assignments" ON exam_assignments
    FOR SELECT USING (auth.uid() = student_id);

CREATE POLICY "student_own_allocations" ON exam_question_allocations
    FOR SELECT USING (auth.uid() = student_id);

CREATE POLICY "student_own_attempts" ON exam_attempts
    FOR SELECT USING (auth.uid() = student_id);

CREATE POLICY "student_own_answers" ON student_answers
    FOR ALL USING (
        EXISTS (
            SELECT 1 FROM exam_attempts ea
            WHERE ea.id = student_answers.attempt_id AND ea.student_id = auth.uid()
        )
    );

CREATE POLICY "student_own_coding_submissions" ON coding_submissions
    FOR SELECT USING (auth.uid() = student_id);

CREATE POLICY "student_own_released_results" ON result_reports
    FOR SELECT USING (
        auth.uid() = student_id AND EXISTS (
            SELECT 1 FROM exams e WHERE e.id = result_reports.exam_id AND e.results_released = TRUE
        )
    );
