import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  Calendar,
  CheckCircle2,
  Clock,
  Code2,
  FileCode2,
  History,
  Play,
  Search,
  Sparkles,
} from 'lucide-react';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { Modal } from '../components/Modal';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';

interface PracticeSummary {
  total_assigned: number;
  not_started: number;
  in_progress: number;
  completed: number;
  total_submissions: number;
}

interface PracticeQuestionCard {
  id: string;
  title: string;
  language: string;
  topic: string;
  difficulty: 'easy' | 'medium' | 'hard';
  short_description: string;
  assigned_date?: string | null;
  completion_status: 'not_started' | 'in_progress' | 'completed';
  attempts_count: number;
  best_passed_tests: number;
  total_tests: number;
}

interface PracticeSubmissionRow {
  id: string;
  question_id: string;
  question_title: string;
  topic: string;
  submission_status: string;
  passed_test_cases: number;
  total_test_cases: number;
  language: string;
  execution_time_ms: number;
  attempts_count: number;
  submitted_code: string;
  error_message?: string | null;
  submitted_at?: string | null;
}

const CATEGORY_TABS = [
  { id: 'All Questions', matchTopics: null },
  { id: 'Assigned Practice', matchTopics: null },
  { id: 'Variables', matchTopics: ['Variables', 'Data Types'] },
  { id: 'Operators', matchTopics: ['Operators'] },
  { id: 'Conditions', matchTopics: ['Conditional Statements'] },
  { id: 'Loops', matchTopics: ['Loops', 'Nested Loops'] },
  { id: 'Functions', matchTopics: ['Functions'] },
  { id: 'Data Structures', matchTopics: ['Lists', 'Tuples', 'Sets', 'Dictionaries', 'Strings'] },
];

const ALL_TOPICS = [
  'Variables',
  'Data Types',
  'Operators',
  'Conditional Statements',
  'Loops',
  'Nested Loops',
  'Functions',
  'Lists',
  'Tuples',
  'Sets',
  'Dictionaries',
  'Strings',
  'File Handling',
  'Other Python Topics',
];

export const StudentPracticeArenaPage: React.FC = () => {
  const { showToast } = useToast();
  const navigate = useNavigate();
  const [viewTab, setViewTab] = useState<'questions' | 'submissions'>('questions');
  const [summary, setSummary] = useState<PracticeSummary>({
    total_assigned: 0,
    not_started: 0,
    in_progress: 0,
    completed: 0,
    total_submissions: 0,
  });
  const [questions, setQuestions] = useState<PracticeQuestionCard[]>([]);
  const [submissions, setSubmissions] = useState<PracticeSubmissionRow[]>([]);
  const [loading, setLoading] = useState(true);

  const [activeCategory, setActiveCategory] = useState('All Questions');
  const [search, setSearch] = useState('');
  const [topicFilter, setTopicFilter] = useState('');
  const [difficultyFilter, setDifficultyFilter] = useState('');
  const [inspectSubmission, setInspectSubmission] = useState<PracticeSubmissionRow | null>(null);

  const loadArena = async () => {
    setLoading(true);
    try {
      const [qRes, sRes] = await Promise.all([
        apiRequest<{ summary: PracticeSummary; questions: PracticeQuestionCard[] }>('/student/practice/questions'),
        apiRequest<PracticeSubmissionRow[]>('/student/practice/submissions').catch(() => []),
      ]);
      if (qRes?.summary) setSummary(qRes.summary);
      setQuestions(Array.isArray(qRes?.questions) ? qRes.questions : []);
      setSubmissions(Array.isArray(sRes) ? sRes : []);
    } catch (err: any) {
      showToast(err.message || 'Failed to load Practice Arena', 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadArena();
  }, []);

  const filteredQuestions = useMemo(() => {
    const cat = CATEGORY_TABS.find((c) => c.id === activeCategory);
    const qLower = search.trim().toLowerCase();
    return questions.filter((q) => {
      if (cat?.matchTopics && !cat.matchTopics.includes(q.topic)) return false;
      if (topicFilter && q.topic !== topicFilter) return false;
      if (difficultyFilter && q.difficulty !== difficultyFilter) return false;
      if (qLower) {
        return (
          q.title.toLowerCase().includes(qLower) ||
          q.topic.toLowerCase().includes(qLower) ||
          q.short_description.toLowerCase().includes(qLower)
        );
      }
      return true;
    });
  }, [questions, activeCategory, topicFilter, difficultyFilter, search]);

  if (loading) return <LoadingSpinner label="Loading DRISHTI Practice Arena..." />;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="rounded-2xl bg-white border border-neutral-200 p-6 shadow-sm flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-orange-600">
            <Code2 className="w-3.5 h-3.5" /> Self-Paced Python Coding
          </span>
          <h1 className="text-2xl font-bold text-neutral-900 mt-1">Practice Arena</h1>
          <p className="text-sm text-neutral-500 mt-0.5">
            Solve instructor-assigned Python challenges, run custom inputs, check test cases, and track your coding mastery.
          </p>
        </div>

        <div className="inline-flex rounded-xl bg-neutral-100 p-1 border border-neutral-200 self-start">
          <button
            type="button"
            onClick={() => setViewTab('questions')}
            className={`inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs font-semibold transition ${
              viewTab === 'questions' ? 'bg-orange-600 text-white shadow-sm' : 'text-neutral-700'
            }`}
          >
            <Sparkles className="w-3.5 h-3.5" /> Practice Questions ({questions.length})
          </button>
          <button
            type="button"
            onClick={() => setViewTab('submissions')}
            className={`inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs font-semibold transition ${
              viewTab === 'submissions' ? 'bg-neutral-900 text-white shadow-sm' : 'text-neutral-700'
            }`}
          >
            <History className="w-3.5 h-3.5" /> My Submissions ({submissions.length})
          </button>
        </div>
      </div>

      {/* 5 Summary KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3.5">
        <div className="rounded-2xl bg-white border border-neutral-200 p-4 shadow-sm">
          <div className="text-xs font-medium text-neutral-500">Total Assigned</div>
          <div className="text-2xl font-bold text-neutral-900 mt-1">{summary.total_assigned}</div>
        </div>
        <div className="rounded-2xl bg-white border border-neutral-200 p-4 shadow-sm">
          <div className="text-xs font-medium text-neutral-500">Not Started</div>
          <div className="text-2xl font-bold text-neutral-700 mt-1">{summary.not_started}</div>
        </div>
        <div className="rounded-2xl bg-white border border-neutral-200 p-4 shadow-sm">
          <div className="text-xs font-medium text-amber-700">In Progress</div>
          <div className="text-2xl font-bold text-amber-600 mt-1">{summary.in_progress}</div>
        </div>
        <div className="rounded-2xl bg-white border border-neutral-200 p-4 shadow-sm">
          <div className="text-xs font-medium text-emerald-700">Completed</div>
          <div className="text-2xl font-bold text-emerald-600 mt-1">{summary.completed}</div>
        </div>
        <div className="rounded-2xl bg-white border border-neutral-200 p-4 shadow-sm col-span-2 sm:col-span-1">
          <div className="text-xs font-medium text-orange-700">Total Submissions</div>
          <div className="text-2xl font-bold text-orange-600 mt-1">{summary.total_submissions}</div>
        </div>
      </div>

      {viewTab === 'questions' ? (
        <>
          {/* Category Pills */}
          <div className="flex flex-wrap gap-2">
            {CATEGORY_TABS.map((cat) => (
              <button
                key={cat.id}
                type="button"
                onClick={() => setActiveCategory(cat.id)}
                className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold transition ${
                  activeCategory === cat.id
                    ? 'bg-orange-600 text-white shadow-sm'
                    : 'bg-white border border-neutral-200 text-neutral-700 hover:bg-neutral-50'
                }`}
              >
                {cat.id}
              </button>
            ))}
          </div>

          {/* Search & Dropdown Filters */}
          <div className="flex flex-col sm:flex-row gap-3">
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-neutral-400 absolute left-3.5 top-3" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search practice problems by title, topic, or description..."
                className="w-full rounded-xl border border-neutral-200 bg-white pl-10 pr-4 py-2 text-sm outline-none focus:border-orange-500"
              />
            </div>
            <select
              value={topicFilter}
              onChange={(e) => setTopicFilter(e.target.value)}
              className="rounded-xl border border-neutral-200 bg-white px-3.5 py-2 text-sm outline-none"
            >
              <option value="">All Topics</option>
              {ALL_TOPICS.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
            <select
              value={difficultyFilter}
              onChange={(e) => setDifficultyFilter(e.target.value)}
              className="rounded-xl border border-neutral-200 bg-white px-3.5 py-2 text-sm outline-none"
            >
              <option value="">All Difficulties</option>
              <option value="easy">Easy</option>
              <option value="medium">Medium</option>
              <option value="hard">Hard</option>
            </select>
          </div>

          {/* Question Cards */}
          {filteredQuestions.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-neutral-300 bg-white p-12 text-center space-y-2">
              <FileCode2 className="w-8 h-8 text-orange-500 mx-auto" />
              <p className="text-sm font-semibold text-neutral-800">No assigned practice questions match your filter</p>
              <p className="text-xs text-neutral-500">
                Questions published to you or your batch by your instructor appear here automatically.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {filteredQuestions.map((q) => {
                const statusBadge =
                  q.completion_status === 'completed'
                    ? 'bg-emerald-100 text-emerald-700'
                    : q.completion_status === 'in_progress'
                    ? 'bg-amber-100 text-amber-800'
                    : 'bg-neutral-100 text-neutral-700';
                const statusText =
                  q.completion_status === 'completed'
                    ? 'Completed'
                    : q.completion_status === 'in_progress'
                    ? 'In Progress'
                    : 'Not Started';

                const diffBadge =
                  q.difficulty === 'easy'
                    ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                    : q.difficulty === 'medium'
                    ? 'bg-amber-50 text-amber-700 border-amber-200'
                    : 'bg-rose-50 text-rose-700 border-rose-200';

                return (
                  <div
                    key={q.id}
                    className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm flex flex-col justify-between gap-4 hover:border-orange-300 transition"
                  >
                    <div className="space-y-2.5">
                      <div className="flex items-start justify-between gap-2">
                        <span className="px-2.5 py-0.5 rounded-full bg-orange-50 text-orange-700 text-[11px] font-semibold">
                          {q.topic}
                        </span>
                        <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold ${statusBadge}`}>
                          {statusText}
                        </span>
                      </div>

                      <h2 className="text-base font-bold text-neutral-900 leading-snug">{q.title}</h2>
                      <p className="text-xs text-neutral-600 line-clamp-3">{q.short_description}</p>

                      <div className="flex flex-wrap items-center gap-2 pt-1 text-xs">
                        <span className={`px-2 py-0.5 rounded-md border text-[11px] font-semibold capitalize ${diffBadge}`}>
                          {q.difficulty}
                        </span>
                        {q.assigned_date && (
                          <span className="inline-flex items-center gap-1 text-[11px] text-neutral-500">
                            <Calendar className="w-3 h-3" /> {new Date(q.assigned_date).toLocaleDateString()}
                          </span>
                        )}
                        {q.attempts_count > 0 && (
                          <span className="text-[11px] text-neutral-500">
                            • {q.best_passed_tests}/{q.total_tests} best tests
                          </span>
                        )}
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={() => navigate(`/student/practice/${q.id}`)}
                      className={`w-full inline-flex items-center justify-center gap-2 rounded-xl py-2.5 text-xs font-semibold transition shadow-sm ${
                        q.completion_status === 'completed'
                          ? 'bg-neutral-900 hover:bg-neutral-800 text-white'
                          : 'bg-orange-600 hover:bg-orange-700 text-white'
                      }`}
                    >
                      <Play className="w-3.5 h-3.5" />
                      {q.completion_status === 'not_started'
                        ? 'Start Practice'
                        : q.completion_status === 'in_progress'
                        ? 'Continue Practice'
                        : 'Practice Again'}
                      <ArrowRight className="w-3.5 h-3.5" />
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </>
      ) : (
        /* MY SUBMISSIONS TAB */
        <div className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm">
          <h2 className="text-base font-bold text-neutral-900 mb-4">My Submissions</h2>
          {submissions.length === 0 ? (
            <div className="py-10 text-center text-sm text-neutral-500">
              You haven&apos;t submitted any solutions in Practice Arena yet.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-neutral-50 uppercase text-neutral-500">
                  <tr>
                    <th className="p-3">Question</th>
                    <th className="p-3">Submitted Date</th>
                    <th className="p-3">Status</th>
                    <th className="p-3">Test Cases</th>
                    <th className="p-3">Language / Time</th>
                    <th className="p-3">Attempts</th>
                    <th className="p-3 text-right">Code</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-neutral-100">
                  {submissions.map((sub) => (
                    <tr key={sub.id} className="hover:bg-neutral-50">
                      <td className="p-3">
                        <div className="font-bold text-neutral-900">{sub.question_title}</div>
                        <div className="text-neutral-500">{sub.topic}</div>
                      </td>
                      <td className="p-3 text-neutral-600">
                        {sub.submitted_at ? new Date(sub.submitted_at).toLocaleString() : '-'}
                      </td>
                      <td className="p-3">
                        <span
                          className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full font-semibold ${
                            sub.submission_status === 'Accepted'
                              ? 'bg-emerald-100 text-emerald-700'
                              : 'bg-rose-100 text-rose-700'
                          }`}
                        >
                          {sub.submission_status === 'Accepted' && <CheckCircle2 className="w-3 h-3" />}
                          {sub.submission_status}
                        </span>
                      </td>
                      <td className="p-3 font-mono font-semibold">
                        {sub.passed_test_cases} / {sub.total_test_cases}
                      </td>
                      <td className="p-3 text-neutral-600">
                        <span className="capitalize">{sub.language}</span> •{' '}
                        <span className="inline-flex items-center gap-1">
                          <Clock className="w-3 h-3" /> {sub.execution_time_ms} ms
                        </span>
                      </td>
                      <td className="p-3 font-semibold">{sub.attempts_count}</td>
                      <td className="p-3 text-right space-x-2">
                        <button
                          type="button"
                          onClick={() => setInspectSubmission(sub)}
                          className="text-orange-600 font-semibold hover:underline"
                        >
                          Inspect Code
                        </button>
                        <button
                          type="button"
                          onClick={() => navigate(`/student/practice/${sub.question_id}`)}
                          className="text-neutral-700 font-semibold hover:underline"
                        >
                          Open
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      <Modal
        open={Boolean(inspectSubmission)}
        onClose={() => setInspectSubmission(null)}
        title={inspectSubmission ? `Submission — ${inspectSubmission.question_title}` : ''}
        subtitle={
          inspectSubmission
            ? `${inspectSubmission.submission_status} • ${inspectSubmission.passed_test_cases}/${inspectSubmission.total_test_cases} tests passed`
            : undefined
        }
        size="xl"
        footer={
          <button
            type="button"
            onClick={() => setInspectSubmission(null)}
            className="px-4 py-2 rounded-xl bg-neutral-900 text-white text-sm font-semibold"
          >
            Close
          </button>
        }
      >
        {inspectSubmission && (
          <div className="space-y-3">
            {inspectSubmission.error_message && (
              <pre className="rounded-xl bg-rose-50 border border-rose-200 p-3 text-xs text-rose-800 font-mono whitespace-pre-wrap">
                {inspectSubmission.error_message}
              </pre>
            )}
            <pre className="rounded-xl bg-neutral-900 text-emerald-300 p-4 text-xs font-mono overflow-x-auto max-h-80">
              {inspectSubmission.submitted_code}
            </pre>
          </div>
        )}
      </Modal>
    </div>
  );
};
