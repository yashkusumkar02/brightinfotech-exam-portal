-- 014_drishti_data_analytics.sql
-- Independent DRISHTI Data Analytics Learning & Practice Module Tables

CREATE TABLE IF NOT EXISTS analytics_courses (
    id VARCHAR(36) PRIMARY KEY,
    slug VARCHAR(120) UNIQUE NOT NULL,
    title VARCHAR(200) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    is_published BOOLEAN NOT NULL DEFAULT FALSE,
    is_archived BOOLEAN NOT NULL DEFAULT FALSE,
    created_by VARCHAR(36) REFERENCES admins(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analytics_modules (
    id VARCHAR(36) PRIMARY KEY,
    course_id VARCHAR(36) NOT NULL REFERENCES analytics_courses(id) ON DELETE CASCADE,
    slug VARCHAR(120) NOT NULL,
    title VARCHAR(200) NOT NULL,
    library VARCHAR(60) NOT NULL DEFAULT 'numpy',
    stage_number INTEGER NOT NULL DEFAULT 1,
    sort_order INTEGER NOT NULL DEFAULT 1,
    description TEXT NOT NULL DEFAULT '',
    is_published BOOLEAN NOT NULL DEFAULT FALSE,
    is_archived BOOLEAN NOT NULL DEFAULT FALSE,
    published_levels JSON NOT NULL DEFAULT '["learn_understand"]',
    created_by VARCHAR(36) REFERENCES admins(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_analytics_module_slug UNIQUE (course_id, slug)
);

CREATE TABLE IF NOT EXISTS analytics_lessons (
    id VARCHAR(36) PRIMARY KEY,
    module_id VARCHAR(36) NOT NULL REFERENCES analytics_modules(id) ON DELETE CASCADE,
    slug VARCHAR(120) NOT NULL,
    title VARCHAR(200) NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 1,
    learning_objectives JSON NOT NULL DEFAULT '[]',
    concept_what TEXT NOT NULL DEFAULT '',
    concept_why TEXT NOT NULL DEFAULT '',
    concept_when TEXT NOT NULL DEFAULT '',
    analogy TEXT NOT NULL DEFAULT '',
    example_code TEXT NOT NULL DEFAULT '',
    example_expected_output TEXT NOT NULL DEFAULT '',
    line_explanations JSON NOT NULL DEFAULT '[]',
    predict_code TEXT NOT NULL DEFAULT '',
    predict_options JSON NOT NULL DEFAULT '[]',
    predict_answer VARCHAR(255) NOT NULL DEFAULT '',
    predict_explanation TEXT NOT NULL DEFAULT '',
    summary_takeaways JSON NOT NULL DEFAULT '[]',
    common_mistakes JSON NOT NULL DEFAULT '[]',
    reference_material TEXT NOT NULL DEFAULT '',
    is_published BOOLEAN NOT NULL DEFAULT FALSE,
    created_by VARCHAR(36) REFERENCES admins(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analytics_topics (
    id VARCHAR(36) PRIMARY KEY,
    module_id VARCHAR(36) NOT NULL REFERENCES analytics_modules(id) ON DELETE CASCADE,
    lesson_id VARCHAR(36) REFERENCES analytics_lessons(id) ON DELETE SET NULL,
    name VARCHAR(200) NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 1,
    status VARCHAR(40) NOT NULL DEFAULT 'not_taught',
    allowed_functions JSON NOT NULL DEFAULT '[]',
    allowed_concepts JSON NOT NULL DEFAULT '[]',
    prerequisite_topic_ids JSON NOT NULL DEFAULT '[]',
    updated_by VARCHAR(36) REFERENCES admins(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analytics_prerequisites (
    id VARCHAR(36) PRIMARY KEY,
    topic_id VARCHAR(36) NOT NULL REFERENCES analytics_topics(id) ON DELETE CASCADE,
    prerequisite_topic_id VARCHAR(36) NOT NULL REFERENCES analytics_topics(id) ON DELETE CASCADE,
    CONSTRAINT uq_analytics_prereq_pair UNIQUE (topic_id, prerequisite_topic_id)
);

CREATE TABLE IF NOT EXISTS analytics_topic_permissions (
    id VARCHAR(36) PRIMARY KEY,
    topic_id VARCHAR(36) NOT NULL REFERENCES analytics_topics(id) ON DELETE CASCADE,
    batch_id VARCHAR(36) REFERENCES batches(id) ON DELETE CASCADE,
    can_practice BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analytics_examples (
    id VARCHAR(36) PRIMARY KEY,
    lesson_id VARCHAR(36) NOT NULL REFERENCES analytics_lessons(id) ON DELETE CASCADE,
    title VARCHAR(200) NOT NULL,
    code TEXT NOT NULL DEFAULT '',
    expected_output TEXT NOT NULL DEFAULT '',
    explanation TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS analytics_learning_materials (
    id VARCHAR(36) PRIMARY KEY,
    lesson_id VARCHAR(36) NOT NULL REFERENCES analytics_lessons(id) ON DELETE CASCADE,
    title VARCHAR(200) NOT NULL,
    material_type VARCHAR(40) NOT NULL DEFAULT 'notes',
    content TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analytics_datasets (
    id VARCHAR(36) PRIMARY KEY,
    slug VARCHAR(120) UNIQUE NOT NULL,
    name VARCHAR(200) NOT NULL,
    filename VARCHAR(120) NOT NULL,
    category VARCHAR(80) NOT NULL DEFAULT 'General',
    difficulty VARCHAR(20) NOT NULL DEFAULT 'easy',
    description TEXT NOT NULL DEFAULT '',
    row_count INTEGER NOT NULL DEFAULT 0,
    column_count INTEGER NOT NULL DEFAULT 0,
    columns_meta JSON NOT NULL DEFAULT '[]',
    sample_rows JSON NOT NULL DEFAULT '[]',
    file_size_bytes INTEGER NOT NULL DEFAULT 0,
    csv_content TEXT NOT NULL DEFAULT '',
    is_published BOOLEAN NOT NULL DEFAULT TRUE,
    created_by VARCHAR(36) REFERENCES admins(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analytics_dataset_versions (
    id VARCHAR(36) PRIMARY KEY,
    dataset_id VARCHAR(36) NOT NULL REFERENCES analytics_datasets(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL DEFAULT 1,
    csv_content TEXT NOT NULL DEFAULT '',
    row_count INTEGER NOT NULL DEFAULT 0,
    created_by VARCHAR(36) REFERENCES admins(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analytics_practice_sets (
    id VARCHAR(36) PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    course_id VARCHAR(36) REFERENCES analytics_courses(id) ON DELETE SET NULL,
    module_id VARCHAR(36) REFERENCES analytics_modules(id) ON DELETE SET NULL,
    library VARCHAR(60) NOT NULL DEFAULT 'numpy',
    practice_level VARCHAR(40) NOT NULL DEFAULT 'guided_coding',
    difficulty VARCHAR(20) NOT NULL DEFAULT 'easy',
    topic_ids JSON NOT NULL DEFAULT '[]',
    status VARCHAR(30) NOT NULL DEFAULT 'draft',
    assign_all BOOLEAN NOT NULL DEFAULT FALSE,
    available_from TIMESTAMPTZ,
    deadline_at TIMESTAMPTZ,
    ai_assistant_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    ai_reveal_solution_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    created_by VARCHAR(36) REFERENCES admins(id) ON DELETE SET NULL,
    published_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analytics_questions (
    id VARCHAR(36) PRIMARY KEY,
    practice_set_id VARCHAR(36) REFERENCES analytics_practice_sets(id) ON DELETE SET NULL,
    course_id VARCHAR(36) REFERENCES analytics_courses(id) ON DELETE SET NULL,
    module_id VARCHAR(36) REFERENCES analytics_modules(id) ON DELETE SET NULL,
    topic_id VARCHAR(36) REFERENCES analytics_topics(id) ON DELETE SET NULL,
    library VARCHAR(60) NOT NULL DEFAULT 'numpy',
    topic_name VARCHAR(200) NOT NULL DEFAULT '',
    subtopic VARCHAR(200) NOT NULL DEFAULT '',
    practice_level VARCHAR(40) NOT NULL DEFAULT 'guided_coding',
    question_type VARCHAR(40) NOT NULL DEFAULT 'guided_coding',
    difficulty VARCHAR(20) NOT NULL DEFAULT 'easy',
    title VARCHAR(255) NOT NULL,
    question_text TEXT NOT NULL,
    learning_objective TEXT NOT NULL DEFAULT '',
    instructions TEXT NOT NULL DEFAULT '',
    code_snippet TEXT,
    starter_code TEXT NOT NULL DEFAULT '',
    reference_solution TEXT,
    input_format TEXT NOT NULL DEFAULT '',
    output_format TEXT NOT NULL DEFAULT '',
    constraints TEXT NOT NULL DEFAULT '',
    example_input TEXT NOT NULL DEFAULT '',
    example_output TEXT NOT NULL DEFAULT '',
    explanation TEXT NOT NULL DEFAULT '',
    options JSON NOT NULL DEFAULT '[]',
    correct_answer TEXT NOT NULL DEFAULT '',
    required_concepts JSON NOT NULL DEFAULT '[]',
    required_functions JSON NOT NULL DEFAULT '[]',
    prerequisite_topics JSON NOT NULL DEFAULT '[]',
    curriculum_validation_status VARCHAR(30) NOT NULL DEFAULT 'valid',
    validation_notes TEXT NOT NULL DEFAULT '',
    eval_mode VARCHAR(30) NOT NULL DEFAULT 'whitespace',
    dataset_id VARCHAR(36) REFERENCES analytics_datasets(id) ON DELETE SET NULL,
    execution_timeout_sec INTEGER NOT NULL DEFAULT 8,
    memory_limit_mb INTEGER NOT NULL DEFAULT 512,
    sort_order INTEGER NOT NULL DEFAULT 1,
    status VARCHAR(30) NOT NULL DEFAULT 'draft',
    is_approved BOOLEAN NOT NULL DEFAULT FALSE,
    is_ai_generated BOOLEAN NOT NULL DEFAULT FALSE,
    created_by VARCHAR(36) REFERENCES admins(id) ON DELETE SET NULL,
    published_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analytics_question_options (
    id VARCHAR(36) PRIMARY KEY,
    question_id VARCHAR(36) NOT NULL REFERENCES analytics_questions(id) ON DELETE CASCADE,
    option_text TEXT NOT NULL,
    is_correct BOOLEAN NOT NULL DEFAULT FALSE,
    sort_order INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS analytics_hints (
    id VARCHAR(36) PRIMARY KEY,
    question_id VARCHAR(36) NOT NULL REFERENCES analytics_questions(id) ON DELETE CASCADE,
    hint_order INTEGER NOT NULL DEFAULT 1,
    hint_text TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS analytics_test_cases (
    id VARCHAR(36) PRIMARY KEY,
    question_id VARCHAR(36) NOT NULL REFERENCES analytics_questions(id) ON DELETE CASCADE,
    input_data TEXT NOT NULL DEFAULT '',
    expected_output TEXT NOT NULL DEFAULT '',
    is_hidden BOOLEAN NOT NULL DEFAULT FALSE,
    sort_order INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS analytics_reference_solutions (
    id VARCHAR(36) PRIMARY KEY,
    question_id VARCHAR(36) NOT NULL UNIQUE REFERENCES analytics_questions(id) ON DELETE CASCADE,
    solution_code TEXT NOT NULL,
    last_verified_status VARCHAR(30) NOT NULL DEFAULT 'pending',
    last_verified_output TEXT NOT NULL DEFAULT '',
    verified_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS analytics_question_datasets (
    id VARCHAR(36) PRIMARY KEY,
    question_id VARCHAR(36) NOT NULL REFERENCES analytics_questions(id) ON DELETE CASCADE,
    dataset_id VARCHAR(36) NOT NULL REFERENCES analytics_datasets(id) ON DELETE CASCADE,
    CONSTRAINT uq_analytics_q_dataset UNIQUE (question_id, dataset_id)
);

CREATE TABLE IF NOT EXISTS analytics_assignments (
    id VARCHAR(36) PRIMARY KEY,
    practice_set_id VARCHAR(36) NOT NULL REFERENCES analytics_practice_sets(id) ON DELETE CASCADE,
    assignment_scope VARCHAR(20) NOT NULL DEFAULT 'batch',
    batch_id VARCHAR(36) REFERENCES batches(id) ON DELETE CASCADE,
    student_id VARCHAR(36) REFERENCES students(id) ON DELETE CASCADE,
    assigned_by VARCHAR(36) REFERENCES admins(id) ON DELETE SET NULL,
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analytics_assignment_batches (
    id VARCHAR(36) PRIMARY KEY,
    practice_set_id VARCHAR(36) NOT NULL REFERENCES analytics_practice_sets(id) ON DELETE CASCADE,
    batch_id VARCHAR(36) NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
    CONSTRAINT uq_analytics_set_batch UNIQUE (practice_set_id, batch_id)
);

CREATE TABLE IF NOT EXISTS analytics_assignment_students (
    id VARCHAR(36) PRIMARY KEY,
    practice_set_id VARCHAR(36) NOT NULL REFERENCES analytics_practice_sets(id) ON DELETE CASCADE,
    student_id VARCHAR(36) NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    CONSTRAINT uq_analytics_set_student UNIQUE (practice_set_id, student_id)
);

CREATE TABLE IF NOT EXISTS analytics_attempts (
    id VARCHAR(36) PRIMARY KEY,
    question_id VARCHAR(36) NOT NULL REFERENCES analytics_questions(id) ON DELETE CASCADE,
    practice_set_id VARCHAR(36) REFERENCES analytics_practice_sets(id) ON DELETE SET NULL,
    student_id VARCHAR(36) NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    status VARCHAR(30) NOT NULL DEFAULT 'not_started',
    last_code TEXT NOT NULL DEFAULT '',
    selected_answer TEXT NOT NULL DEFAULT '',
    attempts_count INTEGER NOT NULL DEFAULT 0,
    correct_count INTEGER NOT NULL DEFAULT 0,
    hints_revealed INTEGER NOT NULL DEFAULT 0,
    best_passed_tests INTEGER NOT NULL DEFAULT 0,
    total_tests INTEGER NOT NULL DEFAULT 0,
    time_taken_sec INTEGER NOT NULL DEFAULT 0,
    last_error_type VARCHAR(80),
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_analytics_attempt_q_stu UNIQUE (question_id, student_id)
);

CREATE TABLE IF NOT EXISTS analytics_submissions (
    id VARCHAR(36) PRIMARY KEY,
    question_id VARCHAR(36) NOT NULL REFERENCES analytics_questions(id) ON DELETE CASCADE,
    attempt_id VARCHAR(36) REFERENCES analytics_attempts(id) ON DELETE SET NULL,
    student_id VARCHAR(36) NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    submitted_code TEXT NOT NULL DEFAULT '',
    submitted_answer TEXT NOT NULL DEFAULT '',
    submission_status VARCHAR(40) NOT NULL,
    is_correct BOOLEAN NOT NULL DEFAULT FALSE,
    passed_test_cases INTEGER NOT NULL DEFAULT 0,
    total_test_cases INTEGER NOT NULL DEFAULT 0,
    execution_time_ms INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    friendly_error TEXT,
    chart_images JSON NOT NULL DEFAULT '[]',
    test_results JSON NOT NULL DEFAULT '[]',
    submitted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analytics_topic_progress (
    id VARCHAR(36) PRIMARY KEY,
    topic_id VARCHAR(36) NOT NULL REFERENCES analytics_topics(id) ON DELETE CASCADE,
    student_id VARCHAR(36) NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    questions_attempted INTEGER NOT NULL DEFAULT 0,
    correct_answers INTEGER NOT NULL DEFAULT 0,
    incorrect_answers INTEGER NOT NULL DEFAULT 0,
    coding_attempts INTEGER NOT NULL DEFAULT 0,
    successful_submissions INTEGER NOT NULL DEFAULT 0,
    failed_submissions INTEGER NOT NULL DEFAULT 0,
    hints_used INTEGER NOT NULL DEFAULT 0,
    total_time_sec INTEGER NOT NULL DEFAULT 0,
    common_errors JSON NOT NULL DEFAULT '{}',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_analytics_topic_stu UNIQUE (topic_id, student_id)
);

CREATE TABLE IF NOT EXISTS analytics_student_mastery (
    id VARCHAR(36) PRIMARY KEY,
    topic_id VARCHAR(36) NOT NULL REFERENCES analytics_topics(id) ON DELETE CASCADE,
    student_id VARCHAR(36) NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    mastery_status VARCHAR(30) NOT NULL DEFAULT 'not_started',
    accuracy_pct FLOAT NOT NULL DEFAULT 0.0,
    streak_count INTEGER NOT NULL DEFAULT 0,
    recommended_action VARCHAR(255) NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_analytics_mastery_stu UNIQUE (topic_id, student_id)
);

CREATE TABLE IF NOT EXISTS analytics_feedback (
    id VARCHAR(36) PRIMARY KEY,
    question_id VARCHAR(36) REFERENCES analytics_questions(id) ON DELETE CASCADE,
    practice_set_id VARCHAR(36) REFERENCES analytics_practice_sets(id) ON DELETE CASCADE,
    student_id VARCHAR(36) NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    category VARCHAR(60) NOT NULL,
    comment TEXT NOT NULL DEFAULT '',
    status VARCHAR(30) NOT NULL DEFAULT 'open',
    admin_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analytics_generation_requests (
    id VARCHAR(36) PRIMARY KEY,
    course_id VARCHAR(36) REFERENCES analytics_courses(id) ON DELETE SET NULL,
    module_id VARCHAR(36) REFERENCES analytics_modules(id) ON DELETE SET NULL,
    library VARCHAR(60) NOT NULL DEFAULT 'numpy',
    practice_level VARCHAR(40) NOT NULL DEFAULT 'guided_coding',
    difficulty VARCHAR(20) NOT NULL DEFAULT 'easy',
    requested_count INTEGER NOT NULL DEFAULT 5,
    generated_count INTEGER NOT NULL DEFAULT 0,
    rejected_count INTEGER NOT NULL DEFAULT 0,
    provider_used VARCHAR(50),
    model_used VARCHAR(150),
    total_tokens INTEGER NOT NULL DEFAULT 0,
    status VARCHAR(30) NOT NULL DEFAULT 'completed',
    rejection_notes JSON NOT NULL DEFAULT '[]',
    created_by VARCHAR(36) REFERENCES admins(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analytics_generated_questions (
    id VARCHAR(36) PRIMARY KEY,
    generation_request_id VARCHAR(36) NOT NULL REFERENCES analytics_generation_requests(id) ON DELETE CASCADE,
    question_id VARCHAR(36) REFERENCES analytics_questions(id) ON DELETE SET NULL,
    raw_title VARCHAR(255) NOT NULL DEFAULT '',
    accepted BOOLEAN NOT NULL DEFAULT TRUE,
    rejection_reason TEXT
);

CREATE TABLE IF NOT EXISTS analytics_validation_results (
    id VARCHAR(36) PRIMARY KEY,
    question_id VARCHAR(36) NOT NULL REFERENCES analytics_questions(id) ON DELETE CASCADE,
    is_valid BOOLEAN NOT NULL DEFAULT TRUE,
    validation_summary JSON NOT NULL DEFAULT '{}',
    error_reason TEXT,
    checked_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
