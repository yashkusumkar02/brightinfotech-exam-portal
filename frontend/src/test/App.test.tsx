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

  it('removes Question Bank from Admin sidebar navigation and enforces 3 question types & IST window', async () => {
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
    expect(screen.queryByText('Question Bank')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Create Smart Exam/i }));
    expect(await screen.findByText(/Create Smart Pre-Generated Examination/i)).toBeInTheDocument();
    expect(screen.getByText(/MCQ Count/i)).toBeInTheDocument();
    expect(screen.getByText(/Output Prediction Count/i)).toBeInTheDocument();
    expect(screen.getByText(/Programming \/ Coding Count/i)).toBeInTheDocument();
    expect(screen.getByText(/22:00 IST/i)).toBeInTheDocument();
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
});
