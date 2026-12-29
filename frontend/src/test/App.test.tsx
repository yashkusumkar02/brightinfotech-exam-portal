import { describe, expect, it, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { AppRoutes } from '../App';
import { AuthProvider } from '../contexts/AuthContext';
import { ThemeProvider } from '../contexts/ThemeContext';
import { ToastProvider } from '../contexts/ToastContext';
import { analyzeVideoFrame } from '../utils/proctoring';

// Mock Monaco Editor for jsdom unit tests
vi.mock('@monaco-editor/react', () => ({
  default: ({ value, onChange }: { value: string; onChange: (val: string) => void }) => (
    <textarea
      data-testid="monaco-mock"
      value={value}
      onChange={(e) => onChange(e.target.value)}
    />
  ),
}));

function renderWithRoute(route: string) {
  return render(
    <ThemeProvider>
      <ToastProvider>
        <AuthProvider>
          <MemoryRouter initialEntries={[route]}>
            <AppRoutes />
          </MemoryRouter>
        </AuthProvider>
      </ToastProvider>
    </ThemeProvider>,
  );
}

describe('BrightInfoTech Exam Portal Frontend', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => ({ institute_name: 'BrightInfoTech' }),
    }) as any;
  });

  it('renders Student Login page with registration disabled', async () => {
    renderWithRoute('/login');
    expect(await screen.findByText('Student Sign In')).toBeInTheDocument();
    expect(screen.getByText(/Public registration disabled/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Access Student Portal/i })).toBeInTheDocument();
  });

  it('renders Admin Login page and blocks unauthenticated /admin/overview', async () => {
    renderWithRoute('/admin/overview');
    expect(await screen.findByText('Admin Sign In')).toBeInTheDocument();
  });

  it('renders Exam Room with Question Navigator, Monaco Editor, Timer, and Video-Only Camera', async () => {
    localStorage.setItem('bit_token', 'fake-student-jwt');
    localStorage.setItem('bit_role', 'student');

    const getUserMediaMock = vi.fn().mockResolvedValue({
      getTracks: () => [{ stop: vi.fn() }],
      getVideoTracks: () => [{ onended: null }],
    });
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: getUserMediaMock },
    });

    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/student/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            id: 'stu-1',
            student_code: 'BIT-0001',
            username: 'aarav',
            email: 'aarav@example.com',
            full_name: 'Aarav Sharma',
            role: 'student',
          }),
        });
      }
      if (url.includes('/student/attempts/att-1/paper')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            attempt_id: 'att-1',
            exam_id: 'ex-1',
            exam_title: 'Python Loops Test',
            allow_navigation: true,
            started_at: new Date().toISOString(),
            expires_at: new Date(Date.now() + 1800 * 1000).toISOString(),
            server_now: new Date().toISOString(),
            remaining_seconds: 1800,
            questions: [
              {
                question_id: 'q1',
                question_order: 1,
                topic: 'Variables',
                difficulty: 'easy',
                question_type: 'mcq',
                question_text: 'Which is a valid integer literal?',
                marks: 2,
                options: ['42', '"42"', '42.0', 'True'],
                public_test_cases: [],
                marked_for_review: false,
                visited: true,
              },
              {
                question_id: 'q2',
                question_order: 2,
                topic: 'Conditionals',
                difficulty: 'medium',
                question_type: 'coding',
                question_text: 'Print Even or Odd.',
                constraints: '1 <= n <= 10^6',
                input_description: 'Single integer n',
                output_description: 'Even or Odd',
                marks: 5,
                options: [],
                starter_code: 'n = int(input())\n',
                public_test_cases: [{ input: '10', expected_output: 'Even', weight: 1 }],
                marked_for_review: false,
                visited: false,
              },
            ],
          }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => ({ saved: true, recorded: true }),
      });
    }) as any;

    renderWithRoute('/student/attempts/att-1');

    expect(await screen.findByText('Python Loops Test')).toBeInTheDocument();
    expect(screen.getByText('Which is a valid integer literal?')).toBeInTheDocument();

    // Verify camera requested VIDEO ONLY and NEVER audio
    await waitFor(() => {
      expect(getUserMediaMock).toHaveBeenCalledWith({ video: true, audio: false });
    });

    // Navigate to Question 2 (Coding with Monaco Editor + constraints, zero AI controls)
    fireEvent.click(screen.getByRole('button', { name: '2' }));
    expect(await screen.findByTestId('monaco-mock')).toBeInTheDocument();
    expect(screen.getByText(/1 <= n <= 10\^6/)).toBeInTheDocument();
    expect(screen.queryByText(/Generate Question Papers/i)).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Run Code/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Submit Examination/i })).toBeInTheDocument();
  });

  it('allows Admin to configure multi-provider AI Settings including Ollama without Resend', async () => {
    localStorage.setItem('bit_token', 'fake-admin-jwt');
    localStorage.setItem('bit_role', 'admin');

    const providersList = [
      {
        id: 1,
        provider: 'groq',
        display_name: 'Groq',
        is_enabled: true,
        priority_order: 1,
        role: 'primary',
        model_name: 'llama-3.3-70b-versatile',
        base_url: null as string | null,
        api_key_present: false,
        api_key_masked: null as string | null,
        is_verified: false,
        connection_status: 'unconfigured',
        last_error: null,
      },
      {
        id: 2,
        provider: 'ollama',
        display_name: 'Ollama (Local)',
        is_enabled: true,
        priority_order: 2,
        role: 'fallback',
        model_name: 'llama3.2',
        base_url: 'http://localhost:11434/v1',
        api_key_present: false,
        api_key_masked: null,
        is_verified: false,
        connection_status: 'unverified',
        last_error: null,
      },
    ];

    const baseSettings = {
      institute_name: 'BrightInfoTech',
      logo_url: null,
      support_email: 'admin@brightinfotech.com',
      default_ai_provider: 'groq',
      ai_model: 'llama-3.3-70b-versatile',
      ai_base_url: null,
      default_passing_percentage: 40,
      default_duration_minutes: 60,
      auto_release_results: false,
      default_instructions: 'Read carefully.',
      timezone: 'Asia/Kolkata',
      ai_providers: providersList,
      integrations_status: {
        ai_api_key_present: false,
        ai_connection_verified: false,
        enabled_providers_count: 2,
        sandbox_mode: 'local_isolated',
      },
    };

    globalThis.fetch = vi.fn().mockImplementation((url: string, opts?: RequestInit) => {
      if (url.includes('/auth/admin/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'adm-1', email: 'admin@brightinfotech.com', full_name: 'Admin', role: 'admin' }),
        });
      }
      if (url.includes('/admin/settings') && (!opts?.method || opts.method === 'GET')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => baseSettings,
        });
      }
      if (url.includes('/admin/ai-providers') && (!opts?.method || opts.method === 'GET')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => providersList,
        });
      }
      if (url.includes('/admin/ai-providers/groq') && opts?.method === 'PUT') {
        providersList[0].api_key_present = true;
        providersList[0].api_key_masked = 'gsk_••••7890';
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => providersList[0],
        });
      }
      if (url.includes('/admin/ai-providers/groq/test')) {
        providersList[0].is_verified = true;
        providersList[0].connection_status = 'connected';
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ status: 'connected', provider: 'groq', model: 'llama-3.3-70b-versatile', latency_ms: 42, message: 'Connected cleanly' }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => ({}),
      });
    }) as any;

    renderWithRoute('/admin/settings');

    expect(await screen.findByText('Multi-Provider AI Engine & Failover Console')).toBeInTheDocument();
    expect(screen.getAllByText('Ollama (Local)').length).toBeGreaterThanOrEqual(1);
    expect(screen.queryByText(/Resend Email Service/i)).not.toBeInTheDocument();

    const groqKeyInput = screen.getByLabelText('Groq API Key');
    fireEvent.change(groqKeyInput, { target: { value: 'gsk_TestKey1234567890' } });

    const testBtns = screen.getAllByRole('button', { name: /Test Connection/i });
    fireEvent.click(testBtns[0]);

    const matched = await screen.findAllByText(/Connected cleanly/i);
    expect(matched.length).toBeGreaterThanOrEqual(1);
  });

  it('renders Question Bank in DRISHTI Admin sidebar and enforces 3 question types & IST window', async () => {
    localStorage.setItem('bit_token', 'fake-admin-jwt');
    localStorage.setItem('bit_role', 'admin');

    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/admin/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'adm-1', email: 'admin@brightinfotech.com', full_name: 'Admin', role: 'admin' }),
        });
      }
      if (url.includes('/admin/exams')) {
        return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => [] });
      }
      if (url.includes('/admin/batches') || url.includes('/admin/students') || url.includes('/admin/ai-providers')) {
        return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => [] });
      }
      return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({}) });
    }) as any;

    renderWithRoute('/admin/exams');
    expect(await screen.findByText('Smart Pre-Generated Examinations')).toBeInTheDocument();
    expect(screen.getAllByText('Question Bank').length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('Code Visualization Analytics').length).toBeGreaterThanOrEqual(1);

    fireEvent.click(screen.getByRole('button', { name: /Create Smart Exam/i }));
    expect(await screen.findByText(/Create Smart Pre-Generated Examination/i)).toBeInTheDocument();
    expect(screen.getByText(/22:00 IST/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /3\. Distribution/i }));
    expect(await screen.findByText(/MCQ Count/i)).toBeInTheDocument();
    expect(screen.getByText(/Output Prediction Count/i)).toBeInTheDocument();
    expect(screen.getByText(/Programming \/ Coding Count/i)).toBeInTheDocument();
    expect(screen.queryByText(/Multiple Select Count/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Conceptual Question Count/i)).not.toBeInTheDocument();
  });

  it('renders StudentDashboardPage cleanly with batches and missing optional fields', async () => {
    localStorage.setItem('bit_token', 'fake-student-jwt');
    localStorage.setItem('bit_role', 'student');

    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/student/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'stu-1', student_code: 'BIT-0001', username: 'aarav', email: 'a@b.com', full_name: 'Aarav', role: 'student' }),
        });
      }
      if (url.includes('/student/dashboard')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            student: { id: 'stu-1', student_code: 'BIT-0001', full_name: 'Aarav', email: 'a@b.com', batches: [{ id: 'b1', name: 'Batch A' }] },
            available_exams: [],
            upcoming_exams: [],
            completed_exams: [],
            results: [],
          }),
        });
      }
      return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({}) });
    }) as any;

    renderWithRoute('/student/dashboard');
    expect(await screen.findByText('Batch: Batch A')).toBeInTheDocument();
    expect(screen.getByText('Previous Results')).toBeInTheDocument();
  });

  it('analyzes video frames locally for dark/obstructed vs normal lighting and face visibility', async () => {
    const fakeVideo = { readyState: 4, videoWidth: 320, videoHeight: 240 } as unknown as HTMLVideoElement;

    // 1. Pitch dark / obstructed canvas pixels (all zeros)
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
      drawImage: vi.fn(),
      getImageData: () => ({ data: new Uint8ClampedArray(96 * 72 * 4).fill(5) }),
    } as any);
    const darkRes = await analyzeVideoFrame(fakeVideo);
    expect(darkRes.frameReady).toBe(true);
    expect(darkRes.obstructed).toBe(true);
    expect(darkRes.lightingStatus).toBe('dark');
    expect(darkRes.faceStatus).toBe('no_face');

    // 2. Normal bright + varied scene + FaceDetector returning 2 faces
    const varied = new Uint8ClampedArray(96 * 72 * 4);
    for (let i = 0; i < varied.length; i += 4) {
      const v = 90 + ((i / 4) % 90);
      varied[i] = v;
      varied[i + 1] = v;
      varied[i + 2] = v;
      varied[i + 3] = 255;
    }
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
      drawImage: vi.fn(),
      getImageData: () => ({ data: varied }),
    } as any);
    (window as any).FaceDetector = class {
      async detect() {
        return [{ boundingBox: { x: 1, y: 1, width: 10, height: 10 } }, { boundingBox: { x: 20, y: 1, width: 10, height: 10 } }];
      }
    };
    const multiRes = await analyzeVideoFrame(fakeVideo);
    expect(multiRes.lightingStatus).toBe('ok');
    expect(multiRes.faceStatus).toBe('multiple_faces');
    delete (window as any).FaceDetector;
  });

  it('renders AdminOverviewPage security, AI concurrency, and email delivery metrics', async () => {
    localStorage.setItem('bit_token', 'fake-admin-jwt');
    localStorage.setItem('bit_role', 'admin');
    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/admin/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'adm-1', email: 'admin@brightinfotech.com', full_name: 'Admin', role: 'admin' }),
        });
      }
      if (url.includes('/admin/overview')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            metrics: {
              total_students: 25,
              active_students: 25,
              logged_in_students_24h: 12,
              total_batches: 2,
              total_exams: 3,
              upcoming_exams: 1,
              active_exams: 1,
              completed_exams: 1,
              total_attempts: 10,
              active_attempts: 4,
              flagged_attempts: 1,
              failed_auth_24h: 2,
              pending_invitations: 0,
              failed_invitations: 0,
              average_score: 78.5,
              pass_percentage: 90,
            },
            ai_health: {
              recent_runs: 10,
              success_count: 10,
              failure_count: 0,
              total_tokens: 18500,
              estimated_cost_usd: 0.014,
              active_generations: 2,
              queued_requests: 1,
              max_concurrency: 4,
            },
            email_health: { queued: 0, sending: 0, sent: 5, delivered: 20, bounced: 0, failed: 0, skipped: 0 },
            security_events: [
              { id: 's1', event_type: 'student_login_failed', actor_role: 'student', actor_identifier: 'test_u', created_at: new Date().toISOString() },
            ],
            recent_activity: [],
            performance_chart: [],
          }),
        });
      }
      return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({}) });
    }) as any;

    renderWithRoute('/admin/overview');
    expect(await screen.findByText('Email Outbox & Delivery Status')).toBeInTheDocument();
    expect(screen.getByText('Recent Security & Audit Events')).toBeInTheDocument();
    expect(screen.getByText('student_login_failed')).toBeInTheDocument();
  });

  it('renders Excel code distribution controls and Exam Access Codes section in AdminExamsPage', async () => {
    localStorage.setItem('bit_token', 'fake-admin-jwt');
    localStorage.setItem('bit_role', 'admin');

    const sampleExam = {
      id: 'ex-excel-1',
      title: 'Excel Distribution Python Test',
      description: '',
      course_name: 'Python Programming',
      batch_id: 'b-1',
      batch_name: 'Batch A',
      syllabus_topics: ['Variables', 'Loops'],
      exam_date: '2026-12-03',
      start_time: '09:00:00',
      end_time: '23:00:00',
      duration_minutes: 60,
      total_marks: 20,
      passing_marks: 8,
      passing_percentage: 40,
      mcq_count: 4,
      output_count: 0,
      coding_count: 0,
      easy_count: 4,
      medium_count: 0,
      hard_count: 0,
      difficulty: 'easy',
      negative_marking_enabled: false,
      negative_marks_per_wrong: 0,
      randomize_questions: true,
      randomize_options: true,
      allow_navigation: true,
      papers_ready: true,
      max_attempts: 1,
      warning_threshold: 5,
      results_released: false,
      instructions: 'Keep webcam on.',
      status: 'scheduled',
      assigned_student_count: 2,
      allocated_student_count: 0,
      attempt_count: 0,
      created_at: new Date().toISOString(),
    };

    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/admin/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'adm-1', email: 'admin@brightinfotech.com', full_name: 'Admin', role: 'admin' }),
        });
      }
      if (url.endsWith('/admin/exams')) {
        return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => [sampleExam] });
      }
      if (url.includes('/admin/exams/ex-excel-1/codes')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            exam_id: 'ex-excel-1',
            exam_title: sampleExam.title,
            total_eligible: 2,
            total_generated: 2,
            not_started: 2,
            started: 0,
            completed: 0,
            revoked: 0,
            codes: [
              {
                sr_no: 1,
                student_id: 'stu-1',
                student_name: 'Aarav Sharma',
                student_code: 'BIT-0001-A',
                batch_name: 'Batch A',
                access_code: 'BT-ABCD-1234',
                exam_status_label: 'Not Started',
                is_active: true,
                is_used: false,
              },
            ],
          }),
        });
      }
      if (url.includes('/admin/batches') || url.includes('/admin/students')) {
        return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => [] });
      }
      return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({}) });
    }) as any;

    renderWithRoute('/admin/exams');
    expect(await screen.findByText('Excel Distribution Python Test')).toBeInTheDocument();
    expect(screen.getByTitle('Download Student Exam Codes (Excel)')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /View/i }));
    fireEvent.click(await screen.findByRole('button', { name: /6\. Access Codes & Excel/i }));
    expect(await screen.findByText(/Exam Access Codes \(Excel Export\)/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Generate Codes/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Download Student Instructions/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /View Student Codes/i }));
    expect(await screen.findByText('BT-ABCD-1234')).toBeInTheDocument();
  });

  it('renders Archived Exams, Examination Reports, and Centralized Audit Logs pages', async () => {
    localStorage.setItem('bit_token', 'fake-admin-jwt');
    localStorage.setItem('bit_role', 'admin');

    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/admin/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'adm-1', email: 'admin@brightinfotech.com', full_name: 'Admin', role: 'admin' }),
        });
      }
      if (url.includes('/admin/exams/archived')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => [
            {
              exam_id: 'arch-1',
              exam_name: 'Archived Midterm',
              course_name: 'Python',
              exam_date: '2026-12-01',
              created_at: new Date().toISOString(),
              archived_at: new Date().toISOString(),
              archived_by_email: 'admin@brightinfotech.com',
              assigned_students: 10,
              attempted_students: 8,
              completed_students: 7,
              status: 'archived',
              pre_archive_status: 'completed',
            },
          ],
        });
      }
      if (url.includes('/admin/exams?include_archived=true')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => [{ id: 'ex-rep-1', title: 'Proctored Python Final', status: 'completed', is_archived: false }],
        });
      }
      if (url.includes('/admin/exams/ex-rep-1/reports')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            exam_id: 'ex-rep-1',
            exam_name: 'Proctored Python Final',
            overall: {
              total_assigned: 1,
              total_started: 1,
              total_completed: 1,
              not_attempted: 0,
              disqualified: 0,
              average_score_percentage: 85,
              highest_score_percentage: 85,
              lowest_score_percentage: 85,
              completion_percentage: 100,
              average_completion_seconds: 1200,
            },
            students: [
              {
                student_id: 'stu-1',
                student_name: 'Aarav Sharma',
                registration_id: 'BIT-0001',
                batch: 'Batch A',
                attempt_id: 'att-1',
                attempt_status: 'submitted',
                total_questions: 10,
                questions_attempted: 10,
                correct_answers: 9,
                incorrect_answers: 1,
                unanswered_questions: 0,
                total_marks: 50,
                marks_obtained: 42.5,
                percentage: 85,
                passed: true,
                time_taken_seconds: 1200,
                proctoring: {
                  risk_score: 32,
                  risk_level: 'Medium Risk',
                  total_suspicious_events: 2,
                  evidence_count: 0,
                  camera_permission_status: 'Granted (Video Only)',
                  camera_monitoring_status: 'active',
                  no_face_events: 1,
                  multiple_face_events: 0,
                  tab_switch_events: 1,
                  fullscreen_exit_events: 0,
                  camera_interruption_events: 0,
                  clipboard_nav_events: 0,
                  timeline: [
                    { event_type: 'tab_switch', label: 'Tab switched', timestamp: new Date().toISOString(), duration_seconds: 6 },
                  ],
                },
              },
            ],
          }),
        });
      }
      if (url.includes('/admin/audit-logs')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => [
            {
              id: 'aud-1',
              event_type: 'exam_archived',
              actor_role: 'admin',
              actor_identifier: 'admin@brightinfotech.com',
              target_type: 'exam',
              target_id: 'arch-1',
              details: { title: 'Archived Midterm' },
              created_at: new Date().toISOString(),
            },
          ],
        });
      }
      if (url.includes('/admin/system/security-status')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            database_engine: 'sqlite',
            wal_enabled: true,
            postgres_recommended: true,
            app_env: 'test',
            https_recommended_in_production: true,
            jwt_revocation_enabled: true,
            error_sanitization_enabled: true,
            cors_restricted: true,
            password_hash_algorithm: 'bcrypt',
          }),
        });
      }
      return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => [] });
    }) as any;

    const u1 = renderWithRoute('/admin/archived-exams');
    expect(await screen.findByText('Archived Midterm')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Restore/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Delete Permanently/i })).toBeInTheDocument();
    u1.unmount();

    const u2 = renderWithRoute('/admin/reports');
    expect(await screen.findByText(/Medium Risk \(32\/100\)/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Download Excel Report/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Download PDF Report/i })).toBeInTheDocument();
    u2.unmount();

    renderWithRoute('/admin/audit-logs');
    expect(await screen.findByText('exam_archived')).toBeInTheDocument();
    expect(screen.getByText(/Server-side JTI Active/i)).toBeInTheDocument();
  });

  it('clears credentials across Student/Admin login switch and requires confirmation before logout', async () => {
    const uLogin = renderWithRoute('/login');
    const stuUser = (await screen.findByPlaceholderText('e.g. aarav_s')) as HTMLInputElement;
    const stuPass = screen.getByPlaceholderText('••••••••') as HTMLInputElement;
    fireEvent.change(stuUser, { target: { value: 'suyashk' } });
    fireEvent.change(stuPass, { target: { value: 'SecretPass!1' } });
    expect(stuUser.value).toBe('suyashk');

    fireEvent.click(screen.getByRole('button', { name: /Instructor \/ Admin Login/i }));
    const admEmail = (await screen.findByPlaceholderText('admin@brightinfotech.com')) as HTMLInputElement;
    const admPass = screen.getByPlaceholderText('••••••••') as HTMLInputElement;
    expect(admEmail.value).toBe('');
    expect(admPass.value).toBe('');
    uLogin.unmount();

    // Student logout requires confirmation
    localStorage.setItem('bit_token', 'fake-student-jwt');
    localStorage.setItem('bit_role', 'student');
    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/student/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'stu-1', student_code: 'BIT-0001', username: 'suyashk', email: 's@example.com', full_name: 'Suyash' }),
        });
      }
      if (url.includes('/student/dashboard')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ student: { id: 'stu-1', full_name: 'Suyash', batches: [] }, available_exams: [], upcoming_exams: [], completed_exams: [], results: [] }),
        });
      }
      return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({ ok: true }) });
    }) as any;

    const uStu = renderWithRoute('/student/dashboard');
    fireEvent.click(await screen.findByRole('button', { name: /Sign Out/i }));
    expect(await screen.findByText('Sign Out of Student Portal?')).toBeInTheDocument();
    expect(localStorage.getItem('bit_token')).toBe('fake-student-jwt');

    fireEvent.click(screen.getByRole('button', { name: /Cancel/i }));
    expect(screen.queryByText('Sign Out of Student Portal?')).not.toBeInTheDocument();
    expect(localStorage.getItem('bit_token')).toBe('fake-student-jwt');

    fireEvent.click(screen.getByRole('button', { name: /Sign Out/i }));
    fireEvent.click(await screen.findByRole('button', { name: /Yes, Sign Out/i }));
    await waitFor(() => {
      expect(localStorage.getItem('bit_token')).toBeNull();
    });
    uStu.unmount();

    // Admin logout requires confirmation
    localStorage.setItem('bit_token', 'fake-admin-jwt');
    localStorage.setItem('bit_role', 'admin');
    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/admin/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'adm-1', email: 'admin@brightinfotech.com', full_name: 'Admin' }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => ({ metrics: {}, performance_chart: [], recent_activity: [] }),
      });
    }) as any;

    renderWithRoute('/admin/overview');
    fireEvent.click(await screen.findByRole('button', { name: /Sign Out/i }));
    expect(await screen.findByText('Sign Out of Admin Console?')).toBeInTheDocument();
    fireEvent.click(await screen.findByRole('button', { name: /Yes, Sign Out/i }));
    await waitFor(() => {
      expect(localStorage.getItem('bit_token')).toBeNull();
    });
  });

  it('renders modals in a portal with pinned header/footer, scrollable body, and reference-counted background scroll lock', async () => {
    localStorage.setItem('bit_token', 'fake-admin-jwt');
    localStorage.setItem('bit_role', 'admin');

    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/admin/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'adm-1', email: 'admin@brightinfotech.com', full_name: 'Admin' }),
        });
      }
      if (url.includes('/admin/exams')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => [],
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => [],
      });
    }) as any;

    renderWithRoute('/admin/exams');
    fireEvent.click(await screen.findByRole('button', { name: /Create Smart Exam/i }));

    const dialog = await screen.findByRole('dialog');
    // Verify portal renders directly inside document.body outside animated page wrappers
    expect(dialog.closest('.animate-page-enter')).toBeNull();
    expect(dialog.className).toContain('flex-col');
    expect(dialog.className).toContain('max-h-[calc(100dvh-20px)]');
    expect(document.body.style.overflow).toBe('hidden');

    // Open a stacked ConfirmDialog (Sign Out) while outer modal is open -> closing inner keeps lock, closing outer unlocks
    fireEvent.click(screen.getByRole('button', { name: /Sign Out/i }));
    expect(await screen.findByText('Sign Out of Admin Console?')).toBeInTheDocument();
    expect(document.body.style.overflow).toBe('hidden');

    // Escape closes top-most ConfirmDialog first, leaving Create Exam modal & scroll lock active
    fireEvent.keyDown(window, { key: 'Escape' });
    await waitFor(() => {
      expect(screen.queryByText('Sign Out of Admin Console?')).not.toBeInTheDocument();
    });
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(document.body.style.overflow).toBe('hidden');

    // Closing final modal restores body scroll completely
    fireEvent.keyDown(window, { key: 'Escape' });
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    });
    expect(document.body.style.overflow).toBe('');
  });

  it('displays Completed badge instead of Scheduled for submitted exams and renders post-submission confirmation', async () => {
    localStorage.setItem('bit_token', 'fake-student-jwt');
    localStorage.setItem('bit_role', 'student');

    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/student/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            id: 'stu-1',
            student_code: 'BIT-0001-99C0',
            username: 'suyash',
            email: 'suyash@example.com',
            full_name: 'Suyash Kusumkar',
            role: 'student',
          }),
        });
      }
      if (url.includes('/student/dashboard')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            student: {
              id: 'stu-1',
              student_code: 'BIT-0001-99C0',
              username: 'suyash',
              email: 'suyash@example.com',
              full_name: 'Suyash Kusumkar',
              batches: [{ id: 'b-1', name: 'Batch A' }],
            },
            available_exams: [],
            upcoming_exams: [],
            completed_exams: [
              {
                id: 'ex-1',
                title: 'Python Mid-Sem',
                course_name: 'Python Programming',
                exam_date: '2026-12-04',
                start_time: '09:00:00',
                end_time: '23:00:00',
                duration_minutes: 60,
                total_marks: 50,
                status: 'scheduled',
                student_status: 'completed',
                display_status: 'Completed',
                attempt_status: 'submitted',
                submission_status: 'Submitted',
                evaluation_status: 'pending',
                submitted_at: '2026-12-04T10:15:00Z',
                results_released: false,
              },
            ],
            results: [],
          }),
        });
      }
      if (url.includes('/student/attempts/att-submitted/paper')) {
        return Promise.resolve({
          ok: false,
          status: 400,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ detail: 'Attempt is already submitted.' }),
        });
      }
      if (url.includes('/student/attempts/att-submitted/submission')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            attempt_id: 'att-submitted',
            exam_id: 'ex-1',
            exam_title: 'Python Mid-Sem',
            course_name: 'Python Programming',
            status: 'submitted',
            display_status: 'Completed',
            evaluation_status: 'evaluated',
            submitted_at: '2026-12-04T10:15:00Z',
            results_released: false,
          }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => ({ institute_name: 'BrightInfoTech' }),
      });
    }) as any;

    const viewDash = renderWithRoute('/student/dashboard');
    expect(await screen.findByText('Python Mid-Sem')).toBeInTheDocument();
    expect(screen.getByText('Completed')).toBeInTheDocument();
    expect(screen.getByText('Evaluation Pending')).toBeInTheDocument();
    expect(screen.queryByText('Starts at scheduled window')).not.toBeInTheDocument();
    viewDash.unmount();

    renderWithRoute('/student/attempts/att-submitted');
    expect(await screen.findByText('EXAMINATION SUBMITTED SUCCESSFULLY')).toBeInTheDocument();
    expect(screen.getByText('Your answers have been saved successfully.')).toBeInTheDocument();
  });

  it('displays per-category Question Bank Readiness, missing summary, and targeted recovery actions in Admin Exams', async () => {
    localStorage.setItem('bit_token', 'fake-admin-jwt');
    localStorage.setItem('bit_role', 'admin');

    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/admin/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'adm-1', email: 'admin@brightinfotech.com', full_name: 'Admin' }),
        });
      }
      if (url.endsWith('/admin/exams')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => [
            {
              id: 'ex-35',
              title: '35-Question Recovery Exam',
              course_name: 'Python Programming',
              syllabus_topics: ['Variables', 'Loops', 'Functions'],
              exam_date: '2026-12-04',
              start_time: '09:00:00',
              end_time: '23:00:00',
              duration_minutes: 60,
              total_marks: 50,
              passing_marks: 20,
              passing_percentage: 40,
              mcq_count: 10,
              output_count: 10,
              coding_count: 15,
              easy_count: 7,
              medium_count: 18,
              hard_count: 10,
              difficulty: 'mixed',
              assigned_student_count: 1,
              allocated_student_count: 0,
              papers_ready: false,
              status: 'draft',
              results_released: false,
              max_attempts: 1,
              warning_threshold: 5,
              randomize_questions: true,
              randomize_options: true,
              allow_navigation: true,
              negative_marking_enabled: false,
              negative_marks_per_wrong: 0,
              created_at: '2026-12-04T08:00:00Z',
            },
          ],
        });
      }
      if (url.includes('/generation-status')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            job_id: 'job-35',
            status: 'partial_failed',
            total_required_bank_questions: 35,
            live_validated_questions: 33,
            live_ready_papers: 0,
            live_assigned_students: 1,
            papers_ready: false,
            readiness: {
              ready_for_papers: false,
              bank_complete: false,
              total_required: 35,
              total_validated: 33,
              total_missing: 2,
              missing_summary: ['2 Output Prediction questions'],
              categories: {
                mcq: { question_type: 'mcq', label: 'MCQ', required: 10, generated: 10, validated: 10, duplicate: 0, rejected: 0, missing: 0, status: 'complete' },
                output_based: { question_type: 'output_based', label: 'Output Prediction', required: 10, generated: 12, validated: 8, duplicate: 3, rejected: 1, missing: 2, status: 'incomplete' },
                coding: { question_type: 'coding', label: 'Coding', required: 15, generated: 15, validated: 15, duplicate: 0, rejected: 0, missing: 0, status: 'complete' },
              },
            },
          }),
        });
      }
      if (url.includes('/generation-logs')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => [
            {
              id: 'lg-1',
              stage: 'question_bank',
              question_type_target: 'output_based',
              provider: 'openrouter',
              model: 'openai/gpt-4o-mini',
              status: 'warning',
              batch_status: 'BATCH_FAILED',
              requested_count: 2,
              validated_count: 0,
              saved_count: 0,
              duplicate_count: 2,
              rejected_count: 0,
              total_tokens: 900,
              message: '[API_SUCCESS / PARSE_SUCCESS -> 0 SAVED]',
            },
          ],
        });
      }
      if (url.includes('/admin/batches') || url.includes('/admin/students') || url.includes('/admin/ai-providers')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => [],
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => ({ codes: [], total_generated: 0 }),
      });
    }) as any;

    renderWithRoute('/admin/exams');
    fireEvent.click(await screen.findByRole('button', { name: /Prepare Papers/i }));

    expect(await screen.findByText('Question Bank Readiness by Category')).toBeInTheDocument();
    expect(screen.getByText('Output Prediction')).toBeInTheDocument();
    expect(screen.getByText('2 Output Prediction questions')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Generate Missing Questions \(2\)/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Retry Failed Categories/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Assemble Papers \(DB Only\)/i })).toBeDisabled();
    expect(screen.getByText('BATCH_FAILED')).toBeInTheDocument();
  });

  it('issues FINAL WARNING on 1st tab switch and auto-ends exam on 2nd tab switch', async () => {
    localStorage.setItem('bit_token', 'fake-student-jwt');
    localStorage.setItem('bit_role', 'student');
    sessionStorage.setItem('bit_exam_session_att-tab-2', 'tok-tab-2');

    let tabCall = 0;
    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/student/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'stu-1', student_code: 'BIT-0001-AAAA', full_name: 'Candidate One' }),
        });
      }
      if (url.includes('/student/attempts/att-tab-2/paper')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            attempt_id: 'att-tab-2',
            exam_id: 'ex-tab',
            exam_title: 'Strict Proctoring Exam',
            allow_navigation: true,
            require_camera_proctoring: false,
            require_fullscreen: false,
            monitor_tab_switch: true,
            max_tab_switches: 2,
            tab_switch_count: 0,
            warning_threshold: 5,
            warning_count: 0,
            remaining_seconds: 1800,
            questions: [
              {
                question_id: 'q-1',
                question_order: 1,
                topic: 'Variables',
                difficulty: 'easy',
                question_type: 'mcq',
                question_text: 'Sample question?',
                marks: 2,
                options: ['A', 'B', 'C', 'D'],
                public_test_cases: [],
                marked_for_review: false,
                visited: true,
              },
            ],
          }),
        });
      }
      if (url.includes('/student/attempts/att-tab-2/monitoring')) {
        tabCall += 1;
        if (tabCall === 1) {
          return Promise.resolve({
            ok: true,
            status: 200,
            headers: new Headers({ 'content-type': 'application/json' }),
            json: async () => ({
              recorded: true,
              warning_count: 1,
              warning_threshold: 5,
              tab_switch_count: 1,
              max_tab_switches: 2,
              is_final_warning: true,
              exam_terminated: false,
              auto_submitted: false,
            }),
          });
        }
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            recorded: true,
            warning_count: 2,
            warning_threshold: 5,
            tab_switch_count: 2,
            max_tab_switches: 2,
            is_final_warning: false,
            exam_terminated: true,
            auto_submitted: true,
            termination_reason: 'Exceeded maximum allowed tab switches (2/2). Your examination has ended and was automatically submitted.',
            submission_receipt: {
              attempt_id: 'att-tab-2',
              exam_title: 'Strict Proctoring Exam',
              course_name: 'Python Programming',
              status: 'auto_submitted',
              results_released: false,
              termination_reason: 'Exceeded maximum allowed tab switches (2/2). Your examination has ended and was automatically submitted.',
            },
          }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => ({ institute_name: 'BrightInfoTech' }),
      });
    }) as any;

    renderWithRoute('/student/attempts/att-tab-2');
    expect(await screen.findByText('Sample question?')).toBeInTheDocument();

    // Simulate 1st tab switch (document.hidden = true)
    Object.defineProperty(document, 'hidden', { configurable: true, get: () => true });
    document.dispatchEvent(new Event('visibilitychange'));

    expect(await screen.findByText('FINAL WARNING: Tab Switch Detected')).toBeInTheDocument();
    expect(screen.getByText(/1 \/ 2 \(Next switch ends exam!\)/i)).toBeInTheDocument();

    // Advance past 1200ms cooldown and trigger 2nd tab switch
    const realNow = Date.now;
    Date.now = () => realNow() + 2000;
    try {
      document.dispatchEvent(new Event('visibilitychange'));
      expect(await screen.findByText('EXAMINATION ENDED & AUTO-SUBMITTED')).toBeInTheDocument();
      expect(screen.getAllByText(/Exceeded maximum allowed tab switches \(2\/2\)/i).length).toBeGreaterThanOrEqual(1);
    } finally {
      Date.now = realNow;
      Object.defineProperty(document, 'hidden', { configurable: true, get: () => false });
    }
  });

  it('renders enterprise published Result Scorecard with failure analysis, weak areas, and question review', async () => {
    localStorage.setItem('bit_token', 'fake-student-jwt');
    localStorage.setItem('bit_role', 'student');

    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/student/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'stu-1', student_code: 'BIT-0001-AAAA', full_name: 'Candidate One' }),
        });
      }
      if (url.includes('/student/results/att-res-1')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            report_id: 'rep-1',
            attempt_id: 'att-res-1',
            exam_id: 'ex-1',
            exam_title: 'Python Diagnostic Exam',
            course_name: 'Python Programming',
            student_name: 'Candidate One',
            student_code: 'BIT-0001-AAAA',
            total_marks: 100,
            obtained_marks: 32,
            passing_marks: 40,
            passing_percentage: 40,
            marks_shortfall: 8,
            percentage: 32,
            accuracy_percentage: 45,
            passed: false,
            mcq_score: 20,
            coding_score: 12,
            correct_count: 5,
            incorrect_count: 6,
            unanswered_count: 4,
            time_taken_seconds: 1800,
            failure_reasons: [
              'Score 32/100 (32%) is 8 marks below the passing cutoff of 40 marks (40%).',
              'Coding test failures caused by: Syntax Error (2).',
            ],
            weak_areas: [
              {
                topic: 'Recursion',
                obtained: 2,
                total: 20,
                percentage: 10,
                marks_lost: 18,
                priority: 'Critical',
                action_tip: 'Review base-case termination and stack frames in Recursion.',
              },
            ],
            strong_areas: [
              { topic: 'Variables', obtained: 18, total: 20, percentage: 90 },
            ],
            section_breakdown: [
              { section: 'mcq', label: 'MCQ (Single Choice)', questions: 10, correct: 4, incorrect: 4, unanswered: 2, obtained: 20, total: 50, percentage: 40 },
              { section: 'coding', label: 'Python Programming', questions: 5, correct: 1, incorrect: 2, unanswered: 2, obtained: 12, total: 50, percentage: 24 },
            ],
            topic_breakdown: [
              { topic: 'Recursion', obtained: 2, total: 20, percentage: 10 },
              { topic: 'Variables', obtained: 18, total: 20, percentage: 90 },
            ],
            difficulty_breakdown: [],
            cohort_stats: {
              rank: 18,
              total_candidates: 25,
              percentile: 28,
              cohort_average_percentage: 58.4,
              cohort_highest_percentage: 94.0,
              cohort_pass_rate: 68.0,
            },
            proctoring_summary: {
              warning_count: 2,
              warning_threshold: 5,
              tab_switch_count: 2,
              max_tab_switches: 2,
              flagged_for_review: true,
              submission_status: 'auto_submitted',
              termination_reason: 'Exceeded maximum allowed tab switches (2/2).',
            },
            question_review: [
              {
                question_order: 1,
                question_id: 'q-rec',
                question_type: 'mcq',
                topic: 'Recursion',
                difficulty: 'medium',
                question_text: 'What causes RecursionError?',
                max_marks: 5,
                marks_awarded: 0,
                status: 'incorrect',
                selected_option: 'Infinite loop',
                correct_answer: 'Missing base case',
                explanation: 'Python raises RecursionError when call depth exceeds sys.getrecursionlimit().',
              },
            ],
            generated_at: '2026-12-05T05:00:00Z',
          }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => ({ institute_name: 'BrightInfoTech' }),
      });
    }) as any;

    renderWithRoute('/student/results/att-res-1');
    expect(await screen.findByText('FAILED / NOT QUALIFIED')).toBeInTheDocument();
    expect(screen.getByText(/8 marks short of passing cutoff/i)).toBeInTheDocument();
    expect(screen.getByText(/Why You Did Not Pass/i)).toBeInTheDocument();
    expect(screen.getByText(/Weak Areas Requiring Focus/i)).toBeInTheDocument();
    expect(screen.getByText(/Critical • 10%/i)).toBeInTheDocument();
    expect(screen.getByText(/#18\/25/i)).toBeInTheDocument();
    expect(screen.getByText('What causes RecursionError?')).toBeInTheDocument();
    expect(screen.getByText('Missing base case')).toBeInTheDocument();
  });

  it('preserves multiline Sample Input/Output and auto-populates Custom Stdin on Tuple/Set coding questions', async () => {
    localStorage.setItem('bit_token', 'fake-student-jwt');
    localStorage.setItem('bit_role', 'student');
    sessionStorage.setItem('bit_exam_session_att-tuple-1', 'tok-tuple-1');

    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/student/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'stu-t1', student_code: 'BIT-0002-TUP', full_name: 'Aarav Sharma' }),
        });
      }
      if (url.includes('/student/attempts/att-tuple-1/paper')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            attempt_id: 'att-tuple-1',
            exam_id: 'ex-tuple',
            exam_title: 'Python Start to Sets Exam',
            allow_navigation: true,
            require_camera_proctoring: false,
            require_fullscreen: false,
            monitor_tab_switch: false,
            max_tab_switches: 2,
            tab_switch_count: 0,
            warning_threshold: 5,
            warning_count: 0,
            remaining_seconds: 1800,
            questions: [
              {
                question_id: 'q-set-1',
                question_order: 1,
                topic: 'Sets',
                difficulty: 'hard',
                question_type: 'coding',
                question_text: 'Find sorted intersection of Set A and Set B.',
                marks: 5,
                options: [],
                starter_code: '# Write your code here\n',
                input_description: 'Line 1: Set A integers\nLine 2: Set B integers',
                output_description: 'Sorted common values or NONE',
                constraints: '1 <= N <= 100',
                public_test_cases: [
                  { input: '1 2 3 4\n3 4 5 6', expected_output: '3 4', weight: 1 },
                  { input: '10 20 30\n40 50', expected_output: 'NONE', weight: 1 },
                ],
                marked_for_review: false,
                visited: true,
              },
            ],
          }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => ({ institute_name: 'BrightInfoTech' }),
      });
    }) as any;

    renderWithRoute('/student/attempts/att-tuple-1');
    expect(await screen.findByText('Find sorted intersection of Set A and Set B.')).toBeInTheDocument();
    const stdinBox = screen.getByPlaceholderText('Enter test input lines...') as HTMLTextAreaElement;
    // Automatically pre-filled with Sample #1 multi-line stdin
    expect(stdinBox.value).toBe('1 2 3 4\n3 4 5 6');

    const loadBtns = screen.getAllByRole('button', { name: /Load into Stdin/i });
    expect(loadBtns).toHaveLength(2);
    fireEvent.click(loadBtns[1]);
    expect(stdinBox.value).toBe('10 20 30\n40 50');
  });

  it('renders complete DRISHTI branding with all three equal modules on Student and Admin Login', async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => ({
        institute_name: 'DRISHTI',
        product_name: 'Interactive Coding & Learning Platform',
        tagline: 'Learn to Code. Visualize Logic. Practice. Master Programming.',
      }),
    }) as any;

    const studentView = renderWithRoute('/login');
    expect(await screen.findByText('Student Sign In')).toBeInTheDocument();
    expect(screen.getAllByText(/DRISHTI/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Learn to Code\. Visualize Logic\. Practice\. Master Programming\./i)).toBeInTheDocument();
    expect(screen.getByText(/LEARN → VISUALIZE → PRACTICE → EXAMINE/i)).toBeInTheDocument();
    expect(screen.getByText('Code Visualizer')).toBeInTheDocument();
    expect(screen.getByText('Practice Arena')).toBeInTheDocument();
    expect(screen.getByText('Examinations')).toBeInTheDocument();
    studentView.unmount();

    renderWithRoute('/admin/login');
    expect(await screen.findByText('Admin Sign In')).toBeInTheDocument();
    expect(screen.getByText('Instructor & Administrator Console')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Access Admin Dashboard/i })).toBeInTheDocument();
    expect(screen.getByText('Code Visualizer')).toBeInTheDocument();
    expect(screen.getByText('Practice Arena')).toBeInTheDocument();
    expect(screen.getByText('Examinations')).toBeInTheDocument();
  });

  it('executes Code Visualizer trace and steps forward/backward through Variable Inspector', async () => {
    localStorage.setItem('bit_token', 'fake-student-jwt');
    localStorage.setItem('bit_role', 'student');

    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/student/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'stu-v1', student_code: 'BIT-VIZ', full_name: 'Drishti Student' }),
        });
      }
      if (url.includes('/student/visualizer/templates')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => [
            {
              id: 'tpl-1',
              slug: 'variables-arithmetic',
              title: 'Variables & Arithmetic',
              category: 'Fundamentals',
              difficulty: 'beginner',
              description: 'Track x and y',
              code_content: 'x = 10\ny = 20\nprint(x + y)',
              default_stdin: '',
              concepts: ['variables'],
            },
          ],
        });
      }
      if (url.includes('/student/visualizer/execute')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            session_id: 'vis-1',
            status: 'completed',
            error_type: null,
            error_message: null,
            error_line: null,
            execution_time_ms: 14,
            concepts: ['variables', 'io_output'],
            source_lines: ['x = 10', 'y = 20', 'print(x + y)'],
            stdout: '30',
            total_steps: 2,
            steps: [
              {
                step: 1,
                line: 1,
                event: 'line',
                function: '<module>',
                source_line: 'x = 10',
                variables: { x: { type: 'int', value: 10, repr: '10' } },
                created_vars: ['x'],
                updated_vars: [],
                changed_vars: ['x'],
                removed_vars: [],
                call_stack: [{ function: '<module>', line: 1, variables: { x: { type: 'int', value: 10, repr: '10' } } }],
                loop_info: null,
                condition_info: null,
                stdout: '',
              },
              {
                step: 2,
                line: 3,
                event: 'line',
                function: '<module>',
                source_line: 'print(x + y)',
                variables: {
                  x: { type: 'int', value: 10, repr: '10' },
                  y: { type: 'int', value: 20, repr: '20' },
                },
                created_vars: ['y'],
                updated_vars: [],
                changed_vars: ['y'],
                removed_vars: [],
                call_stack: [{ function: '<module>', line: 3, variables: {} }],
                loop_info: null,
                condition_info: null,
                stdout: '30\n',
              },
            ],
          }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => [],
      });
    }) as any;

    renderWithRoute('/student/visualizer');
    expect(await screen.findByText('DRISHTI Interactive Python Code Visualizer')).toBeInTheDocument();
    expect(screen.getAllByText('Code Visualizer').length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('Examinations').length).toBeGreaterThanOrEqual(1);

    fireEvent.click(screen.getByRole('button', { name: /Run & Visualize/i }));
    expect(await screen.findByText(/Step 1 of 2/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Next Step/i }));
    expect(await screen.findByText(/Step 2 of 2/i)).toBeInTheDocument();
    expect(screen.getByText('30')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Prev Step/i }));
    expect(await screen.findByText(/Step 1 of 2/i)).toBeInTheDocument();
  });

  it('renders Batch-Wise Student Grid & Code Visualization Analytics for Admin', async () => {
    localStorage.setItem('bit_token', 'fake-admin-jwt');
    localStorage.setItem('bit_role', 'admin');

    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/admin/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'adm-1', email: 'admin@brightinfotech.com', full_name: 'Admin' }),
        });
      }
      if (url.includes('/admin/students/directory')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            batches: [
              {
                id: 'b-alpha',
                name: 'DRISHTI Alpha',
                course_name: 'Python Core',
                is_active: true,
                total_students: 1,
                active_students: 1,
                inactive_students: 0,
              },
            ],
            students: [
              {
                id: 'stu-1',
                student_code: 'BIT-1001',
                username: 'aarav',
                email: 'aarav@example.com',
                full_name: 'Aarav Sharma',
                is_active: true,
                batches: [{ id: 'b-alpha', name: 'DRISHTI Alpha' }],
                created_at: new Date().toISOString(),
                exams_completed: 2,
                average_score: 88,
                visualization_sessions: 7,
              },
            ],
          }),
        });
      }
      if (url.includes('/admin/visualizer/analytics')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            summary: {
              total_sessions: 19,
              active_students_using_visualizer: 6,
              total_steps_traced: 420,
              error_count: 2,
              error_rate_pct: 10.5,
            },
            top_concepts: [{ concept: 'loops', count: 12 }],
            top_templates: [{ title: 'For Loop Table', count: 9 }],
            error_breakdown: [{ error_type: 'ZeroDivisionError', count: 2 }],
            batch_activity: [{ batch_id: 'b-alpha', batch_name: 'DRISHTI Alpha', total_students: 1, active_visualizer_students: 1, session_count: 19 }],
            student_activity: [
              {
                student_id: 'stu-1',
                full_name: 'Aarav Sharma',
                student_code: 'BIT-1001',
                batch_name: 'DRISHTI Alpha',
                session_count: 7,
                total_steps: 140,
                error_count: 0,
                top_concepts: ['loops'],
              },
            ],
            daily_trend: [{ date: '2026-12-24', sessions: 5 }],
          }),
        });
      }
      return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => [] });
    }) as any;

    renderWithRoute('/admin/students');
    expect(await screen.findByText('Aarav Sharma')).toBeInTheDocument();
    expect(screen.getAllByText('DRISHTI Alpha').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole('button', { name: /View Students/i })).toBeInTheDocument();

    renderWithRoute('/admin/visualizer-analytics');
    expect(await screen.findByText('Total Visualizations')).toBeInTheDocument();
    expect(screen.getByText('420')).toBeInTheDocument();
  });

  it('defaults Code Visualizer to Learn Mode, checks Quick Check quiz, and allows switching to Developer Mode', async () => {
    localStorage.setItem('bit_token', 'fake-student-jwt');
    localStorage.setItem('bit_role', 'student');

    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/student/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'stu-learn', student_code: 'BIT-LRN', full_name: 'Beginner Student' }),
        });
      }
      if (url.includes('/student/visualizer/templates')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => [],
        });
      }
      if (url.includes('/student/visualizer/execute')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            session_id: 'vis-learn-1',
            status: 'completed',
            execution_time_ms: 12,
            concepts: ['variables', 'conditionals'],
            source_lines: ['age = 18', 'if age >= 18:', '    print("Eligible")'],
            stdout: 'Eligible\n',
            total_steps: 2,
            steps: [
              {
                step: 1,
                line: 1,
                event: 'line',
                function: '<module>',
                source_line: 'age = 18',
                variables: {},
                created_vars: [],
                updated_vars: [],
                changed_vars: [],
                removed_vars: [],
                call_stack: [{ function: '<module>', line: 1, variables: {} }],
                stdout: '',
              },
              {
                step: 2,
                line: 2,
                event: 'line',
                function: '<module>',
                source_line: 'if age >= 18:',
                variables: { age: { type: 'int', value: 18, repr: '18' } },
                created_vars: ['age'],
                updated_vars: [],
                changed_vars: ['age'],
                removed_vars: [],
                call_stack: [{ function: '<module>', line: 2, variables: { age: { type: 'int', value: 18, repr: '18' } } }],
                condition_info: { expression: 'age >= 18', result: true, line: 2 },
                stdout: '',
              },
            ],
            teaching_steps: [
              {
                step: 1,
                raw_step: 1,
                line: 1,
                event: 'line',
                function: '<module>',
                source_line: 'age = 18',
                title: 'Creating Variable age',
                concept_badge: 'Variables & Data Types',
                what_line_means: 'Python creates a variable called age and stores 18 inside it.',
                what_python_doing: 'Think of age as a labelled box holding 18.',
                why_written: 'Variables let Python remember values.',
                what_happens_after: 'Box age now contains 18.',
                what_happens_next: 'Next, Python checks if age >= 18.',
                real_world_example: 'Like putting 18 inside a labelled box.',
                teacher_tip: 'Plain digits create an Integer.',
                visual_model: { kind: 'variable_box', name: 'age', after: '18', friendly_type: 'Integer (Whole Number)', action: 'created' },
                variable_changes: [{ name: 'age', before: null, after: '18', value: 18, type: 'int', friendly_type: 'Integer (Whole Number)', status: 'created' }],
                globals: { age: { type: 'int', value: 18, repr: '18' } },
                call_stack: [
                  { frame_id: 'main', function: '<module>', call_signature: 'Main Block', line: 1, variables: { age: { type: 'int', value: 18, repr: '18' } } },
                ],
                stdout: '',
                new_stdout: '',
                checkpoint: {
                  id: 'cp-1',
                  question: 'Will age >= 18 evaluate to TRUE or FALSE?',
                  options: ['TRUE', 'FALSE'],
                  correct_index: 0,
                  explanation: '18 >= 18 is TRUE!',
                },
              },
              {
                step: 2,
                raw_step: 2,
                line: 2,
                event: 'call',
                function: 'factorial',
                active_frame_id: 'frame_1',
                source_line: 'def factorial(x):',
                title: 'Calling factorial(4)',
                concept_badge: 'Functions',
                what_line_means: 'Python calls factorial(4).',
                what_python_doing: 'Creating local frame for factorial(4).',
                why_written: 'Functions group reusable steps.',
                what_happens_after: 'factorial(4) starts.',
                what_happens_next: 'Checks x == 1.',
                real_world_example: 'Like asking a helper.',
                teacher_tip: 'Local variables stay private.',
                visual_model: { kind: 'function_call', function_name: 'factorial', parameters: [{ name: 'x', value: '4' }], line: 2 },
                variable_changes: [{ name: 'x', before: null, after: '4', value: 4, type: 'int', friendly_type: 'Integer (Whole Number)', status: 'created' }],
                globals: { age: { type: 'int', value: 18, repr: '18' } },
                call_stack: [
                  { frame_id: 'main', function: '<module>', call_signature: 'Main Block', line: 2, variables: { age: { type: 'int', value: 18, repr: '18' } } },
                  { frame_id: 'frame_1', caller_frame_id: 'main', function: 'factorial', call_signature: 'factorial(4)', line: 2, variables: { x: { type: 'int', value: 4, repr: '4' } } },
                ],
                calling: { from_frame_id: 'main', from_function: '<module>', to_frame_id: 'frame_1', to_signature: 'factorial(4)', call_args: [{ name: 'x', repr: '4' }] },
                stdout: '',
                new_stdout: '',
                checkpoint: null,
              },
            ],
          }),
        });
      }
      return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => [] });
    }) as any;

    renderWithRoute('/student/visualizer');
    expect(await screen.findByText(/Beginner Classroom Mode/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Run & Visualize/i }));
    expect(await screen.findByText('Creating Variable age')).toBeInTheDocument();
    expect(screen.getByText('Main Block')).toBeInTheDocument();
    expect(screen.getByText('NEW BOX')).toBeInTheDocument();

    // Quick Check interactive answer
    fireEvent.click(screen.getByLabelText('TRUE'));
    fireEvent.click(screen.getByRole('button', { name: /Check Answer/i }));
    expect(await screen.findByText(/Great job! That is correct\./i)).toBeInTheDocument();

    // Step forward to function call frame & step backward restoring previous snapshot
    fireEvent.click(screen.getByRole('button', { name: /Next Step/i }));
    expect(await screen.findByText('factorial(4)')).toBeInTheDocument();
    expect(screen.getAllByText(/Calls factorial\(4\)/i).length).toBeGreaterThanOrEqual(1);

    fireEvent.click(screen.getByRole('button', { name: /Prev Step/i }));
    expect(await screen.findByText('Creating Variable age')).toBeInTheDocument();

    // Switch to Developer Mode
    fireEvent.click(screen.getByRole('button', { name: /Developer Mode/i }));
    expect(await screen.findByText(/Execution Event Log/i)).toBeInTheDocument();
  });

  it('renders Practice Management for Admin and Practice Arena + Coding Workspace for Student', async () => {
    localStorage.setItem('bit_token', 'fake-student-jwt');
    localStorage.setItem('bit_role', 'student');

    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/student/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'stu-p1', student_code: 'BIT-PRAC', full_name: 'Practice Student' }),
        });
      }
      if (url.includes('/student/practice/questions/pq-1/hints/reveal')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            hints_revealed: 1,
            total_hints: 1,
            revealed_hints: [{ hint_order: 1, hint_text: 'Use % 2' }],
          }),
        });
      }
      if (url.includes('/student/practice/questions/pq-1/submit')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            submission_id: 'sub-1',
            submission_status: 'Accepted',
            passed_test_cases: 2,
            total_test_cases: 2,
            execution_time_ms: 15,
            completion_status: 'completed',
            attempts_count: 1,
            results: [],
          }),
        });
      }
      if (url.includes('/student/practice/questions/pq-1')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            question: {
              id: 'pq-1',
              title: 'Even or Odd',
              language: 'python',
              topic: 'Conditional Statements',
              difficulty: 'easy',
              description: 'Print Even or Odd.',
              input_format: 'Single integer',
              output_format: 'Even or Odd',
              constraints: 'n >= 0',
              example_input: '4',
              example_output: 'Even',
              explanation: '4 % 2 == 0',
              starter_code: 'n = int(input())\n',
              public_test_cases: [{ case_number: 1, input_data: '4', expected_output: 'Even' }],
              total_test_cases: 2,
              hidden_test_cases_count: 1,
              total_hints: 1,
              revealed_hints: [],
            },
            attempt: { status: 'not_started', saved_code: 'n = int(input())\n', attempts_count: 0, hints_revealed: 0, best_passed_tests: 0 },
            submissions: [],
          }),
        });
      }
      if (url.includes('/student/practice/questions')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            summary: { total_assigned: 1, not_started: 1, in_progress: 0, completed: 0, total_submissions: 0 },
            questions: [
              {
                id: 'pq-1',
                title: 'Even or Odd',
                language: 'python',
                topic: 'Conditional Statements',
                difficulty: 'easy',
                short_description: 'Print Even or Odd.',
                completion_status: 'not_started',
                attempts_count: 0,
                best_passed_tests: 0,
                total_tests: 2,
              },
            ],
          }),
        });
      }
      return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => [] });
    }) as any;

    renderWithRoute('/student/practice');
    expect(await screen.findByText('Even or Odd')).toBeInTheDocument();
    expect(screen.getAllByText('Practice Arena').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole('button', { name: /Start Practice/i })).toBeInTheDocument();

    renderWithRoute('/student/practice/pq-1');
    expect(await screen.findByText('Problem Statement')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Reveal Hint 1/i }));
    expect(await screen.findByText(/Use % 2/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Submit Solution/i }));
    expect(await screen.findByText('Accepted')).toBeInTheDocument();
  });

  it('renders Exam-style Active Students & Batches assignment inside Admin Practice Management', async () => {
    localStorage.setItem('bit_token', 'fake-admin-jwt');
    localStorage.setItem('bit_role', 'admin');

    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/admin/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'adm-1', email: 'admin@brightinfotech.com', full_name: 'Admin' }),
        });
      }
      if (url.includes('/admin/practice/questions')) {
        return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => [] });
      }
      if (url.includes('/admin/batches')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => [{ id: 'b1', name: 'Batch Alpha', course_name: 'Python', is_active: true, student_count: 1 }],
        });
      }
      if (url.includes('/admin/students')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => [
            { id: 's1', student_code: 'BIT-01', username: 'active_stu', email: 'a@b.com', full_name: 'Active Student', is_active: true, batches: [{ id: 'b1', name: 'Batch Alpha' }], created_at: new Date().toISOString() },
            { id: 's2', student_code: 'BIT-02', username: 'inactive_stu', email: 'i@b.com', full_name: 'Inactive Student', is_active: false, batches: [{ id: 'b1', name: 'Batch Alpha' }], created_at: new Date().toISOString() },
          ],
        });
      }
      return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({}) });
    }) as any;

    renderWithRoute('/admin/practice');
    expect((await screen.findAllByText('Practice Management')).length).toBeGreaterThanOrEqual(2);
    fireEvent.click(screen.getByRole('button', { name: /Create Practice Question/i }));
    expect(await screen.findByText(/Assign Active Students & Batches/i)).toBeInTheDocument();
    expect(screen.getByText('Active Student')).toBeInTheDocument();
    expect(screen.queryByText('Inactive Student')).not.toBeInTheDocument();
  });

  it('allows Admin to trigger AI Practice Question Generation reusing configured Exam AI Providers', async () => {
    localStorage.setItem('bit_token', 'fake-admin-jwt');
    localStorage.setItem('bit_role', 'admin');
    let aiBody: any = null;

    globalThis.fetch = vi.fn().mockImplementation((url: string, opts?: RequestInit) => {
      if (url.includes('/auth/admin/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'adm-1', email: 'admin@brightinfotech.com', full_name: 'Admin' }),
        });
      }
      if (url.includes('/admin/practice/questions/ai-generate') && opts?.method === 'POST') {
        aiBody = JSON.parse(String(opts.body || '{}'));
        return Promise.resolve({
          ok: true,
          status: 201,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            generated_count: 3,
            requested_count: 3,
            provider_used: 'openrouter',
            model_used: 'openai/gpt-4o-mini',
            questions: [],
          }),
        });
      }
      if (url.includes('/admin/practice/questions')) {
        return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => [] });
      }
      if (url.includes('/admin/ai-providers')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => [
            {
              id: 1,
              provider: 'openrouter',
              display_name: 'OpenRouter',
              is_enabled: true,
              role: 'primary',
              model_name: 'openai/gpt-4o-mini',
              api_key_present: true,
            },
          ],
        });
      }
      if (url.includes('/admin/batches')) {
        return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => [] });
      }
      if (url.includes('/admin/students')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => [
            { id: 's1', student_code: 'BIT-01', username: 'stu1', email: 's1@example.com', full_name: 'Student One', is_active: true, batches: [], created_at: new Date().toISOString() },
          ],
        });
      }
      return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({}) });
    }) as any;

    renderWithRoute('/admin/practice');
    expect((await screen.findAllByText('Practice Management')).length).toBeGreaterThanOrEqual(2);
    fireEvent.click(screen.getByRole('button', { name: /AI Generate Questions/i }));
    expect(await screen.findByText(/AI Generate Practice Questions/i)).toBeInTheDocument();
    expect(screen.getByText(/Shared with Exam AI Engine/i)).toBeInTheDocument();
    expect(screen.getByText(/2\. What Have Students Learned So Far\?/i)).toBeInTheDocument();
    expect(screen.getAllByText(/openai\/gpt-4o-mini/i).length).toBeGreaterThanOrEqual(1);

    fireEvent.click(screen.getByRole('button', { name: /Beginner Preset/i }));
    fireEvent.click(screen.getByRole('button', { name: '5' }));
    fireEvent.click(screen.getByRole('button', { name: /Generate 5 Question\(s\)/i }));
    await waitFor(() => {
      expect(aiBody).not.toBeNull();
    });
    expect(aiBody.count).toBe(5);
    expect(aiBody.language).toBe('python');
    expect(aiBody.question_type).toBe('basic_coding');
    expect(Array.isArray(aiBody.completed_topics)).toBe(true);
    expect(aiBody.completed_topics).not.toContain('Lists');
    expect(aiBody.status).toBe('draft');
    expect(aiBody.assign_all).toBe(true);
  });

  it('renders Standard Examination (Camera Disabled) without requesting getUserMedia when camera proctoring is disabled for the student', async () => {
    localStorage.setItem('bit_token', 'fake-stu-jwt');
    localStorage.setItem('bit_role', 'student');
    const mockGetUserMedia = vi.fn();
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: mockGetUserMedia },
    });

    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/student/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'stu-11', student_code: 'BIT-0011', username: 'no_cam', email: 's11@example.com', full_name: 'Student Eleven', role: 'student' }),
        });
      }
      if (url.includes('/student/exams/exam-nocam/instructions')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            exam_id: 'exam-nocam',
            title: 'No-Cam Python Test',
            course_name: 'Python Programming',
            exam_date: '2026-12-26',
            start_time: '09:00',
            end_time: '23:00',
            duration_minutes: 60,
            total_marks: 20,
            total_questions: 5,
            require_camera_proctoring: false,
            require_microphone: false,
            require_fullscreen: true,
            monitor_tab_switch: true,
            status: 'scheduled',
          }),
        });
      }
      return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({}) });
    }) as any;

    renderWithRoute('/student/exams/exam-nocam');
    expect(await screen.findByText(/Standard Examination \(Camera Disabled\)/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Enable Camera Preview/i })).not.toBeInTheDocument();
    expect(mockGetUserMedia).not.toHaveBeenCalled();
  });

  it('supports Day-wise Delete Day and Bulk Delete Selected in Admin Practice Management', async () => {
    localStorage.setItem('bit_token', 'fake-admin-jwt');
    localStorage.setItem('bit_role', 'admin');
    let bulkDeletePayload: any = null;
    const sampleQuestions = [
      {
        id: 'pq-d1',
        title: 'Range Inclusion Check',
        language: 'python',
        topic: 'Conditional Statements',
        difficulty: 'easy',
        description: 'Determine if a number lies within a given inclusive range.',
        status: 'published',
        assign_all: false,
        batch_ids: ['b5'],
        batch_names: ['Batch 5'],
        student_ids: [],
        eligible_students: 2,
        test_cases_count: 3,
        hidden_test_cases_count: 1,
        hints_count: 3,
        submissions_count: 1,
        completed_count: 1,
        in_progress_count: 0,
        validation_summary: { curriculum_compatible: true },
        is_approved: true,
        group_date: '2026-12-28',
      },
      {
        id: 'pq-d2',
        title: 'Simple Multiplication Table',
        language: 'python',
        topic: 'Loops',
        difficulty: 'medium',
        description: 'Print multiplication table from 1 to 10.',
        status: 'draft',
        assign_all: false,
        batch_ids: ['b5'],
        batch_names: ['Batch 5'],
        student_ids: [],
        eligible_students: 2,
        test_cases_count: 3,
        hidden_test_cases_count: 1,
        hints_count: 3,
        submissions_count: 0,
        completed_count: 0,
        in_progress_count: 0,
        validation_summary: { curriculum_compatible: true },
        is_approved: true,
        group_date: '2026-12-28',
      },
    ];

    globalThis.fetch = vi.fn().mockImplementation((url: string, opts?: RequestInit) => {
      if (url.includes('/auth/admin/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'adm-1', email: 'admin@brightinfotech.com', full_name: 'Admin' }),
        });
      }
      if (url.includes('/admin/practice/questions/bulk-delete') && opts?.method === 'POST') {
        bulkDeletePayload = JSON.parse(String(opts.body || '{}'));
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ deleted_count: bulkDeletePayload.question_ids?.length || 0, question_ids: bulkDeletePayload.question_ids || [] }),
        });
      }
      if (url.includes('/admin/practice/questions')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => (bulkDeletePayload ? [] : sampleQuestions),
        });
      }
      return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => [] });
    }) as any;

    renderWithRoute('/admin/practice');
    expect(await screen.findByText('Range Inclusion Check')).toBeInTheDocument();
    expect(screen.getByText('Simple Multiplication Table')).toBeInTheDocument();

    // Selecting a question reveals Delete Selected
    fireEvent.click(screen.getByLabelText(/Select Range Inclusion Check/i));
    expect(screen.getByRole('button', { name: /Delete Selected \(1\)/i })).toBeInTheDocument();

    // More actions menu exposes Regenerate with AI and Add to Exam Bank
    fireEvent.click(screen.getByLabelText(/More actions for Range Inclusion Check/i));
    expect(await screen.findByText(/Regenerate with AI/i)).toBeInTheDocument();
    expect(screen.getByText(/Add to Exam Bank/i)).toBeInTheDocument();

    // Delete Day button triggers confirmation modal and calls bulk-delete for the whole day
    fireEvent.click(screen.getByRole('button', { name: /Delete Day \(2\)/i }));
    expect(await screen.findByText(/Delete Multiple Practice Questions/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Delete 2 Question\(s\)/i }));

    await waitFor(() => {
      expect(bulkDeletePayload).not.toBeNull();
    });
    expect(bulkDeletePayload.question_ids).toEqual(['pq-d1', 'pq-d2']);
  });

  it('renders Data Analytics Management for Admin and Data Analytics Practice + Workspace for Student', async () => {
    localStorage.setItem('bit_token', 'fake-admin-jwt');
    localStorage.setItem('bit_role', 'admin');

    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/admin/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ id: 'adm-1', email: 'admin@brightinfotech.com', full_name: 'Admin' }),
        });
      }
      if (url.includes('/admin/analytics/overview')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            metadata: { libraries: [{ id: 'numpy', label: 'NumPy' }], practice_levels: [], question_types: [], topic_statuses: [] },
            counts: { courses: 1, modules_total: 12, modules_published: 1, topics_total: 14, topics_taught: 3, questions_total: 2, questions_published: 1, practice_sets_total: 1, practice_sets_published: 1, datasets_total: 7, submissions_total: 4, open_feedback: 0 },
          }),
        });
      }
      if (url.includes('/admin/analytics/courses')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => [{ id: 'c1', title: 'Python for Data Analytics', description: 'Course', modules: [] }],
        });
      }
      if (url.includes('/admin/analytics/progress')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ summary: {}, topic_performance: [], batch_performance: [], student_rows: [] }),
        });
      }
      return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => [] });
    }) as any;

    renderWithRoute('/admin/data-analytics');
    expect((await screen.findAllByText('Data Analytics Management')).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/Instructor Safety & Curriculum Control Workflow/i)).toBeInTheDocument();

    // Verify Student Data Analytics Dashboard & Locked Pandas Module
    localStorage.setItem('bit_token', 'fake-stu-jwt');
    localStorage.setItem('bit_role', 'student');

    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/student/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            id: 'stu-da1',
            student_code: 'BIT-DA1',
            full_name: 'DA Learner',
            data_analytics_access: {
              has_access: true,
              access_source: 'batch_enabled',
              override_mode: 'inherit',
              learning_status: 'learning',
              enabled_libraries: ['numpy'],
            },
          }),
        });
      }
      if (url.includes('/student/analytics/dashboard')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            summary: { total_assigned_questions: 2, completed_questions: 1, pending_questions: 1, correct_answers: 1, incorrect_answers: 0, practice_streak: 1 },
            modules: [
              { id: 'm-np', title: 'Module 5: Reshaping Arrays', library: 'numpy', stage_number: 2, description: 'Reshape arrays.', status: 'in_progress', is_accessible: true, total_questions: 2, completed_questions: 1 },
              { id: 'm-pd', title: 'Stage 3A: Pandas Series', library: 'pandas', stage_number: 3, description: 'Locked.', status: 'locked', is_accessible: false, total_questions: 0, completed_questions: 0 },
            ],
            practice_sets: [],
            topic_mastery: [],
            recommendations: [],
          }),
        });
      }
      if (url.includes('/student/analytics/modules/m-np')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            module: { id: 'm-np', title: 'Module 5: Reshaping Arrays', library: 'numpy', stage_number: 2, description: 'Reshape arrays.' },
            taught_topics: [{ id: 't1', name: 'reshape()' }],
            lessons: [
              {
                id: 'l1',
                title: 'Reshaping 1D Arrays into 2D Grids',
                concept_what: 'Changes shape cleanly.',
                concept_why: 'Prepares rows and cols.',
                analogy: 'Eggs into cartons.',
                example_code: 'import numpy as np\narr = np.arange(1, 7)\ngrid = arr.reshape(2, 3)\nprint(grid)',
                line_explanations: [],
                mistakes: [],
              },
            ],
            questions: [],
            practice_sets: [],
          }),
        });
      }
      if (url.includes('/student/analytics/visualize')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            status: 'completed',
            stdout: '[[1 2 3]\n [4 5 6]]\n',
            visual_objects: [],
            charts: [],
            steps: [
              {
                step_index: 1,
                line_number: 2,
                code_line: 'arr = np.arange(1, 7)',
                operation_tag: 'arange',
                changed_vars: ['arr'],
                highlights: [],
                stdout: '',
                visual_objects: [{ name: 'arr', kind: 'ndarray', shape: [6], ndim: 1, size: 6, dtype: 'int64', data: [1, 2, 3, 4, 5, 6], changed: true }],
                teacher_explanation: 'Created 1D NumPy array arr with 6 numbers.',
              },
              {
                step_index: 2,
                line_number: 3,
                code_line: 'grid = arr.reshape(2, 3)',
                operation_tag: 'reshape',
                changed_vars: ['grid'],
                highlights: [],
                stdout: '',
                visual_objects: [
                  { name: 'arr', kind: 'ndarray', shape: [6], ndim: 1, size: 6, dtype: 'int64', data: [1, 2, 3, 4, 5, 6], changed: false },
                  { name: 'grid', kind: 'ndarray', shape: [2, 3], ndim: 2, size: 6, dtype: 'int64', data: [[1, 2, 3], [4, 5, 6]], changed: true },
                ],
                teacher_explanation: 'Rearranged arr into 2 rows x 3 columns in grid.',
              },
            ],
          }),
        });
      }
      return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({}) });
    }) as any;

    renderWithRoute('/student/data-analytics');
    expect(await screen.findByText(/Data Analytics Learning & Practice/i)).toBeInTheDocument();
    expect(screen.getByText('Module 5: Reshaping Arrays')).toBeInTheDocument();
    expect(screen.getByText(/Locked by Instructor/i)).toBeInTheDocument();

    // Open unlocked module & step through live step-by-step Data Visualizer
    fireEvent.click(screen.getByRole('button', { name: /Open Lessons & Practice/i }));
    expect(await screen.findByText('Step 1 of 2')).toBeInTheDocument();
    expect(screen.getByText('Created 1D NumPy array arr with 6 numbers.')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Next Step/i }));
    expect(await screen.findByText('Step 2 of 2')).toBeInTheDocument();
    expect(screen.getByText('Reshaped 1D→2D')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Prev Step/i }));
    expect(await screen.findByText('Step 1 of 2')).toBeInTheDocument();
  });

  it('hides Data Analytics Practice tab for disabled batches and blocks direct URL access', async () => {
    localStorage.setItem('bit_token', 'fake-stu-disabled');
    localStorage.setItem('bit_role', 'student');

    const disabledAccess = {
      has_access: false,
      access_source: 'batch_disabled',
      override_mode: 'inherit',
      learning_status: 'not_started',
      enabled_libraries: [],
    };

    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/student/me')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            id: 'stu-b4',
            student_code: 'BIT-B4',
            full_name: 'Batch 4 Learner',
            data_analytics_access: disabledAccess,
          }),
        });
      }
      if (url.includes('/student/dashboard')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            student: {
              id: 'stu-b4',
              student_code: 'BIT-B4',
              username: 'stu_b4',
              full_name: 'Batch 4 Learner',
              email: 'b4@example.com',
              batches: [{ id: 'b4', name: 'Batch 4' }],
              data_analytics_access: disabledAccess,
            },
            data_analytics_access: disabledAccess,
            upcoming_exams: [],
            available_exams: [],
            completed_exams: [],
            results: [],
          }),
        });
      }
      if (url.includes('/student/analytics/dashboard')) {
        return Promise.resolve({
          ok: false,
          status: 403,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ detail: 'Data Analytics Practice is not enabled for your batch or account.' }),
        });
      }
      return Promise.resolve({ ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => [] });
    }) as any;

    renderWithRoute('/student/dashboard');
    expect((await screen.findAllByText('Batch 4 Learner')).length).toBeGreaterThanOrEqual(1);
    expect(screen.queryByText('Data Analytics Practice')).not.toBeInTheDocument();

    // Direct URL visit must show Access Restricted, never the Data Analytics curriculum
    renderWithRoute('/student/data-analytics');
    expect(await screen.findByText('Access Restricted')).toBeInTheDocument();
    expect(screen.queryByText(/Open Lessons & Practice/i)).not.toBeInTheDocument();
  });
});
