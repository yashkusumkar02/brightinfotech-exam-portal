export type UserRole = 'admin' | 'student';

export interface DataAnalyticsAccessInfo {
  has_access: boolean;
  access_source: string;
  override_mode: 'inherit' | 'grant' | 'restrict';
  learning_status: string;
  enabled_libraries: string[];
  reason?: string | null;
}

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  username?: string;
  student_code?: string;
  batches?: { id: string; name: string }[];
  data_analytics_access?: DataAnalyticsAccessInfo;
}

export interface Batch {
  id: string;
  name: string;
  course_name: string;
  description?: string | null;
  start_date?: string | null;
  is_active: boolean;
  student_count: number;
  analytics_enabled?: boolean;
  analytics_status?: string;
  analytics_libraries?: string[];
  created_at: string;
}

export interface Student {
  id: string;
  student_code: string;
  username: string;
  email: string;
  full_name: string;
  phone?: string | null;
  is_active: boolean;
  batches: { id: string; name: string }[];
  created_at: string;
}

export interface TestCaseItem {
  input: string;
  expected_output: string;
  weight: number;
  description?: string | null;
}

export type QuestionType = 'mcq' | 'output_based' | 'coding';
export type DifficultyLevel = 'easy' | 'medium' | 'hard';

export type ExamStatus =
  | 'draft'
  | 'published'
  | 'scheduled'
  | 'active'
  | 'live'
  | 'completed'
  | 'cancelled'
  | 'archived';

export interface Exam {
  id: string;
  title: string;
  description?: string | null;
  course_name: string;
  coding_language?: string;
  batch_id?: string | null;
  batch_ids?: string[];
  batch_name?: string | null;
  assigned_student_ids?: string[];
  proctoring_enabled_student_ids?: string[];
  proctoring_disabled_student_ids?: string[];
  syllabus_topics: string[];
  has_syllabus_document?: boolean;
  exam_date: string;
  start_time: string;
  end_time: string;
  duration_minutes: number;
  total_marks: number;
  passing_marks: number;
  passing_percentage: number;
  mcq_count: number;
  output_count: number;
  coding_count: number;
  easy_count: number;
  medium_count: number;
  hard_count: number;
  difficulty: string;
  negative_marking_enabled: boolean;
  negative_marks_per_wrong: number;
  randomize_questions: boolean;
  randomize_options: boolean;
  allow_navigation: boolean;
  require_camera_proctoring?: boolean;
  require_fullscreen?: boolean;
  monitor_tab_switch?: boolean;
  detect_multiple_faces?: boolean;
  detect_no_face?: boolean;
  require_microphone?: boolean;
  capture_evidence?: boolean;
  proctor_browser_visibility?: boolean;
  proctor_copy_paste_restrict?: boolean;
  proctor_camera_disconnect_alert?: boolean;
  proctor_auto_submit_timer?: boolean;
  evidence_retention_days?: number;
  allow_question_pool_reuse?: boolean;
  max_tokens_budget?: number | null;
  max_tokens_per_student?: number | null;
  question_bank_version?: number;
  papers_ready?: boolean;
  selected_ai_provider?: string | null;
  selected_ai_model?: string | null;
  paper_reserve_ratio?: number;
  reference_study_material?: string | null;
  latest_start_time?: string | null;
  max_attempts: number;
  warning_threshold: number;
  max_tab_switches?: number;
  results_released: boolean;
  instructions?: string | null;
  status: ExamStatus;
  is_archived?: boolean;
  archived_at?: string | null;
  archived_by?: string | null;
  pre_archive_status?: string | null;
  assigned_student_count: number;
  allocated_student_count: number;
  attempt_count?: number;
  completed_count?: number;
  created_at: string;
}

export interface StudentQuestionView {
  question_id: string;
  question_order: number;
  topic: string;
  difficulty: string;
  question_type: QuestionType;
  question_text: string;
  code_snippet?: string | null;
  marks: number;
  options: string[];
  starter_code?: string | null;
  constraints?: string | null;
  input_description?: string | null;
  output_description?: string | null;
  public_test_cases: TestCaseItem[];
  selected_option?: string | null;
  selected_options?: string[];
  text_answer?: string | null;
  submitted_code?: string | null;
  marked_for_review: boolean;
  visited: boolean;
}

export interface ExamSessionData {
  attempt_id: string;
  exam_id: string;
  exam_title: string;
  coding_language?: string;
  allow_navigation: boolean;
  require_camera_proctoring?: boolean;
  require_fullscreen?: boolean;
  monitor_tab_switch?: boolean;
  detect_multiple_faces?: boolean;
  detect_no_face?: boolean;
  require_microphone?: boolean;
  capture_evidence?: boolean;
  proctor_browser_visibility?: boolean;
  proctor_copy_paste_restrict?: boolean;
  proctor_camera_disconnect_alert?: boolean;
  proctor_auto_submit_timer?: boolean;
  warning_threshold?: number;
  warning_count?: number;
  max_tab_switches?: number;
  tab_switch_count?: number;
  session_token?: string | null;
  started_at: string;
  expires_at: string;
  server_now: string;
  remaining_seconds: number;
  questions: StudentQuestionView[];
}

export interface WeakAreaItem {
  topic: string;
  obtained: number;
  total: number;
  percentage: number;
  marks_lost: number;
  questions_missed?: number;
  priority: 'Critical' | 'Needs Focus' | string;
  action_tip: string;
}

export interface SectionBreakdownItem {
  section: string;
  label: string;
  questions?: number;
  correct?: number;
  incorrect?: number;
  unanswered?: number;
  obtained: number;
  total: number | null;
  percentage: number | null;
}

export interface CohortStats {
  rank: number;
  total_candidates: number;
  percentile: number;
  cohort_average_percentage: number;
  cohort_highest_percentage: number;
  cohort_pass_rate: number;
}

export interface ProctoringSummary {
  warning_count: number;
  warning_threshold: number;
  tab_switch_count: number;
  max_tab_switches: number;
  flagged_for_review: boolean;
  submission_status: string;
  termination_reason?: string | null;
}

export interface QuestionReviewItem {
  question_order: number;
  question_id: string;
  question_type: QuestionType;
  topic: string;
  difficulty: string;
  question_text: string;
  code_snippet?: string | null;
  max_marks: number;
  marks_awarded: number;
  status: 'correct' | 'partial' | 'incorrect' | 'unanswered';
  selected_option?: string | null;
  correct_answer?: string | null;
  explanation?: string | null;
  coding_passed_tests?: number;
  coding_total_tests?: number;
  coding_error_types?: string[];
}

export interface ResultSummary {
  report_id: string;
  attempt_id: string;
  exam_id: string;
  exam_title: string;
  course_name?: string;
  results_released?: boolean;
  student_id?: string;
  student_name?: string;
  student_code?: string;
  student_email?: string;
  batch_name?: string;
  total_marks: number;
  obtained_marks: number;
  passing_marks?: number;
  passing_percentage?: number;
  marks_shortfall?: number;
  percentage: number;
  accuracy_percentage?: number;
  passed: boolean;
  mcq_score: number;
  coding_score: number;
  correct_count?: number;
  incorrect_count?: number;
  unanswered_count?: number;
  time_taken_seconds: number;
  topic_breakdown: Record<string, any> | { topic: string; obtained?: number; earned?: number; total?: number; possible?: number; percentage: number }[];
  difficulty_breakdown?: Record<string, any> | { difficulty: string; questions: number; obtained: number; total: number; percentage: number }[];
  section_breakdown?: SectionBreakdownItem[];
  weak_areas?: WeakAreaItem[];
  strong_areas?: { topic: string; obtained: number; total: number; percentage: number }[];
  failure_reasons?: string[];
  cohort_stats?: CohortStats;
  proctoring_summary?: ProctoringSummary;
  question_review?: QuestionReviewItem[];
  improvement_suggestions?: string[];
  ai_insights?: string[] | string | null;
  generated_at: string;
}
