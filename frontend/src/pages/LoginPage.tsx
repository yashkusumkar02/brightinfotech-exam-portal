import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ClipboardCheck,
  Eye,
  EyeOff,
  Lock,
  ShieldCheck,
  Terminal,
  User,
} from 'lucide-react';
import { DrishtiLogo } from '../components/DrishtiLogo';
import { useAuth } from '../contexts/AuthContext';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';

interface LoginPageProps {
  mode: 'student' | 'admin';
}

export const LoginPage: React.FC<LoginPageProps> = ({ mode }) => {
  const { loginAdmin, loginStudent, user, role } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [instituteName, setInstituteName] = useState('DRISHTI');

  useEffect(() => {
    apiRequest<{ institute_name: string }>('/auth/branding')
      .then((b) => {
        if (b?.institute_name && b.institute_name !== 'BrightInfoTech') {
          setInstituteName(b.institute_name);
        }
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    setIdentifier('');
    setPassword('');
    setShowPassword(false);
    setError('');
  }, [mode]);

  useEffect(() => {
    if (user && role === 'admin') navigate('/admin/overview', { replace: true });
    if (user && role === 'student') navigate('/student/dashboard', { replace: true });
  }, [user, role, navigate]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      if (mode === 'admin') {
        await loginAdmin(identifier, password);
        setIdentifier('');
        setPassword('');
        showToast('Welcome back, Administrator!', 'success');
        navigate('/admin/overview');
      } else {
        await loginStudent(identifier, password);
        setIdentifier('');
        setPassword('');
        showToast('Signed in to DRISHTI.', 'success');
        navigate('/student/dashboard');
      }
    } catch (err: any) {
      setError(err?.message || 'Authentication failed. Please check your credentials.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-[100dvh] flex flex-col lg:flex-row bg-[#F6F7F9] dark:bg-neutral-950 overflow-x-clip">
      {/* Left Brand Panel - DRISHTI Dark Navy & Orange */}
      <div className="lg:w-[54%] bg-[#1E2A38] text-white p-6 sm:p-8 lg:p-12 xl:p-14 flex flex-col justify-between border-b lg:border-b-0 lg:border-r border-white/10">
        <div className="animate-page-enter">
          <div className="flex items-center justify-between gap-4 flex-wrap">
            <DrishtiLogo dark subtitle="Interactive Coding & Learning Platform" />
            {instituteName !== 'DRISHTI' && (
              <span className="text-xs font-medium text-neutral-300 bg-white/10 px-2.5 py-1 rounded-lg border border-white/10">
                {instituteName}
              </span>
            )}
          </div>

          <div className="mt-8 lg:mt-10 max-w-2xl">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#F06418]/15 px-3 py-1 text-xs font-semibold text-orange-300 border border-[#F06418]/35">
              <ShieldCheck className="w-3.5 h-3.5 text-[#F06418]" />
              {mode === 'admin' ? 'Instructor & Administrator Console' : 'Interactive Coding & Learning Hub'}
            </span>

            <h1 className="mt-4 text-2xl sm:text-3xl xl:text-[34px] font-bold tracking-tight text-white leading-tight">
              Learn to Code. Visualize Logic. Practice. Master Programming.
            </h1>

            <p className="mt-3.5 text-sm text-slate-300 leading-relaxed max-w-xl">
              A complete learning ecosystem to understand programming concepts, visualize code execution, solve coding challenges, and evaluate programming skills.
            </p>

            {/* Core Learning Flow Strip */}
            <div className="mt-5 inline-flex items-center gap-2 rounded-xl bg-[#253445] border border-[#F06418]/30 px-3.5 py-2 text-[11px] sm:text-xs font-bold tracking-wider text-orange-300">
              <span>LEARN → VISUALIZE → PRACTICE → EXAMINE</span>
            </div>

            {/* Three Equally Prominent Core Module Cards */}
            <div className="mt-6 grid grid-cols-1 sm:grid-cols-3 gap-3.5 text-xs">
              <div className="rounded-xl bg-[#253445] border border-white/10 hover:border-[#F06418]/50 p-4 flex flex-col transition-colors">
                <div className="w-8 h-8 rounded-lg bg-[#F06418]/15 border border-[#F06418]/30 flex items-center justify-center mb-3">
                  <Eye className="w-4 h-4 text-[#F06418]" />
                </div>
                <h3 className="font-semibold text-sm text-white">Code Visualizer</h3>
                <p className="mt-1.5 text-slate-300 leading-relaxed">
                  Explore Python execution step by step. Understand variables, loops, functions, memory, and program flow through interactive visualization.
                </p>
              </div>

              <div className="rounded-xl bg-[#253445] border border-white/10 hover:border-[#F06418]/50 p-4 flex flex-col transition-colors">
                <div className="w-8 h-8 rounded-lg bg-[#F06418]/15 border border-[#F06418]/30 flex items-center justify-center mb-3">
                  <Terminal className="w-4 h-4 text-[#F06418]" />
                </div>
                <h3 className="font-semibold text-sm text-white">Practice Arena</h3>
                <p className="mt-1.5 text-slate-300 leading-relaxed">
                  Solve instructor-assigned coding challenges, write Python programs, run custom inputs, test solutions, and improve problem-solving skills.
                </p>
              </div>

              <div className="rounded-xl bg-[#253445] border border-white/10 hover:border-[#F06418]/50 p-4 flex flex-col transition-colors">
                <div className="w-8 h-8 rounded-lg bg-[#F06418]/15 border border-[#F06418]/30 flex items-center justify-center mb-3">
                  <ClipboardCheck className="w-4 h-4 text-[#F06418]" />
                </div>
                <h3 className="font-semibold text-sm text-white">Examinations</h3>
                <p className="mt-1.5 text-slate-300 leading-relaxed">
                  Attempt structured programming assessments, complete scheduled examinations, and track performance through detailed results.
                </p>
              </div>
            </div>
          </div>
        </div>

        <div className="mt-8 pt-5 border-t border-white/10 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
          <span>DRISHTI (दृष्टि) • Interactive Coding &amp; Learning Platform</span>
          <span>Code Visualizer • Practice Arena • Examinations</span>
        </div>
      </div>

      {/* Right Login Card - Light Neutral Panel */}
      <div className="flex-1 flex items-center justify-center bg-[#F6F7F9] dark:bg-neutral-950 p-6 sm:p-10 lg:p-12">
        <div
          key={mode}
          className="w-full max-w-md bg-white dark:bg-neutral-900 rounded-2xl shadow-sm border border-neutral-200 dark:border-neutral-800 p-8 animate-page-enter"
        >
          <div className="mb-6">
            <h2 className="text-2xl font-bold text-neutral-900 dark:text-white">
              {mode === 'admin' ? 'Admin Sign In' : 'Student Sign In'}
            </h2>
            <p className="mt-1 text-sm text-neutral-500 dark:text-neutral-400">
              {mode === 'admin'
                ? 'Enter your authorized instructor email and password.'
                : 'Enter the username/email and password assigned by your institute.'}
            </p>
          </div>

          {error && (
            <div className="mb-4 rounded-xl bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-800 px-4 py-3 text-sm text-rose-700 dark:text-rose-200 animate-modal-enter">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} autoComplete="off" className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-neutral-700 dark:text-neutral-200 mb-1.5">
                {mode === 'admin' ? 'Admin Email' : 'Username or Email'}
              </label>
              <div className="relative">
                <User className="w-4 h-4 text-neutral-400 absolute left-3.5 top-3.5" />
                <input
                  id={`${mode}-login-identifier`}
                  name={`${mode}-login-identifier`}
                  type={mode === 'admin' ? 'email' : 'text'}
                  autoComplete="off"
                  required
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder={mode === 'admin' ? 'admin@brightinfotech.com' : 'e.g. aarav_s'}
                  className="w-full rounded-xl border border-neutral-300 dark:border-neutral-700 bg-white dark:bg-neutral-800 pl-10 pr-4 py-2.5 text-sm text-neutral-900 dark:text-white focus:border-orange-500 focus:ring-2 focus:ring-orange-500/20 outline-none"
                />
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-neutral-700 dark:text-neutral-200 mb-1.5">
                Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-neutral-400 absolute left-3.5 top-3.5" />
                <input
                  id={`${mode}-login-password`}
                  name={`${mode}-login-password`}
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="new-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-xl border border-neutral-300 dark:border-neutral-700 bg-white dark:bg-neutral-800 pl-10 pr-10 py-2.5 text-sm text-neutral-900 dark:text-white focus:border-orange-500 focus:ring-2 focus:ring-orange-500/20 outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((s) => !s)}
                  className="absolute right-3 top-3 text-neutral-400 hover:text-neutral-600"
                  aria-label="Toggle password visibility"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-xl bg-[#F06418] hover:bg-[#d85510] active:scale-[0.99] disabled:opacity-60 text-white font-semibold py-2.5 text-sm shadow-sm transition"
            >
              {submitting ? 'Signing in...' : mode === 'admin' ? 'Access Admin Dashboard' : 'Access Student Portal'}
            </button>
          </form>

          <div className="mt-6 pt-5 border-t border-neutral-100 dark:border-neutral-800 flex items-center justify-between text-xs text-neutral-500 dark:text-neutral-400">
            <span>Public registration disabled</span>
            {mode === 'student' ? (
              <button
                type="button"
                onClick={() => navigate('/admin/login')}
                className="text-orange-600 hover:underline font-medium"
              >
                Instructor / Admin Login →
              </button>
            ) : (
              <button
                type="button"
                onClick={() => navigate('/login')}
                className="text-orange-600 hover:underline font-medium"
              >
                ← Student Login
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
