import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Eye, EyeOff, GraduationCap, Lock, ShieldCheck, User } from 'lucide-react';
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
  const [instituteName, setInstituteName] = useState('BrightInfoTech');

  useEffect(() => {
    apiRequest<{ institute_name: string }>('/auth/branding')
      .then((b) => setInstituteName(b.institute_name))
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
        showToast('Signed in successfully.', 'success');
        navigate('/student/dashboard');
      }
    } catch (err: any) {
      setError(err?.message || 'Authentication failed. Please check your credentials.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-[100dvh] flex flex-col lg:flex-row bg-slate-50 dark:bg-slate-950 overflow-x-clip">
      {/* Left Brand Panel */}
      <div className="lg:w-1/2 relative overflow-hidden bg-gradient-to-br from-navy-950 via-navy-800 to-indigo-700 animate-gradient-hero text-white p-8 lg:p-14 flex flex-col justify-between">
        <div className="pointer-events-none absolute -top-24 -left-24 w-72 h-72 rounded-full bg-indigo-500/20 blur-3xl animate-float-slow" />
        <div
          className="pointer-events-none absolute -bottom-24 -right-24 w-80 h-80 rounded-full bg-sky-400/15 blur-3xl animate-float-slow"
          style={{ animationDelay: '2.5s' }}
        />

        <div className="relative z-10 animate-page-enter">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-xl bg-white/15 backdrop-blur flex items-center justify-center border border-white/20 shadow-lg">
              <GraduationCap className="w-6 h-6 text-indigo-200" />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight">{instituteName}</h1>
              <p className="text-xs text-indigo-200">AI-Powered Python Examination Portal</p>
            </div>
          </div>

          <div className="mt-14 max-w-md">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 text-xs font-medium text-indigo-100 border border-white/15 backdrop-blur-sm">
              <ShieldCheck className="w-3.5 h-3.5" />
              {mode === 'admin' ? 'Restricted Instructor & Admin Portal' : 'Invite-Only Student Examination Portal'}
            </span>
            <h2 className="mt-5 text-3xl lg:text-4xl font-bold leading-tight">
              {mode === 'admin'
                ? 'Manage Python Assessments with Precision & AI.'
                : 'Your Online Python Coding & MCQ Assessment Hub.'}
            </h2>
            <p className="mt-4 text-sm text-indigo-100/90 leading-relaxed">
              {mode === 'admin'
                ? 'Generate syllabus-aligned questions, issue unique exam papers per student, monitor live sessions, and analyze coding evaluations effortlessly.'
                : 'Sign in using the credentials assigned by BrightInfoTech. Self-registration is disabled to maintain strict examination integrity.'}
            </p>
          </div>
        </div>

        <div className="relative z-10 mt-10 pt-6 border-t border-white/15 flex items-center justify-between text-xs text-indigo-200">
          <span>Python 3 Sandbox • Monaco IDE • Server-Synced Timer</span>
          <span>v1.0</span>
        </div>
      </div>

      {/* Right Login Card */}
      <div className="flex-1 flex items-center justify-center p-6 sm:p-12">
        <div
          key={mode}
          className="w-full max-w-md bg-white dark:bg-slate-900 rounded-2xl shadow-xl border border-slate-200 dark:border-slate-800 p-8 animate-page-enter"
        >
          <div className="mb-6">
            <h3 className="text-2xl font-bold text-slate-900 dark:text-white">
              {mode === 'admin' ? 'Admin Sign In' : 'Student Sign In'}
            </h3>
            <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
              {mode === 'admin'
                ? 'Enter your authorized instructor email and password.'
                : 'Enter the username/email and password provided by your instructor.'}
            </p>
          </div>

          {error && (
            <div className="mb-4 rounded-xl bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-800 px-4 py-3 text-sm text-rose-700 dark:text-rose-200 animate-modal-enter">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} autoComplete="off" className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-slate-700 dark:text-slate-200 mb-1.5">
                {mode === 'admin' ? 'Admin Email' : 'Username or Email'}
              </label>
              <div className="relative">
                <User className="w-4 h-4 text-slate-400 absolute left-3.5 top-3.5" />
                <input
                  id={`${mode}-login-identifier`}
                  name={`${mode}-login-identifier`}
                  type={mode === 'admin' ? 'email' : 'text'}
                  autoComplete="off"
                  required
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder={mode === 'admin' ? 'admin@brightinfotech.com' : 'e.g. aarav_s'}
                  className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 pl-10 pr-4 py-2.5 text-sm text-slate-900 dark:text-white focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 outline-none"
                />
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700 dark:text-slate-200 mb-1.5">
                Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-3.5" />
                <input
                  id={`${mode}-login-password`}
                  name={`${mode}-login-password`}
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="new-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 pl-10 pr-10 py-2.5 text-sm text-slate-900 dark:text-white focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((s) => !s)}
                  className="absolute right-3 top-3 text-slate-400 hover:text-slate-600"
                  aria-label="Toggle password visibility"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-xl bg-indigo-600 hover:bg-indigo-700 active:scale-[0.99] disabled:opacity-60 text-white font-semibold py-2.5 text-sm shadow-sm hover:shadow-md transition"
            >
              {submitting ? 'Signing in...' : mode === 'admin' ? 'Access Admin Dashboard' : 'Access Student Portal'}
            </button>
          </form>

          <div className="mt-6 pt-5 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
            <span>Public registration disabled</span>
            {mode === 'student' ? (
              <button
                type="button"
                onClick={() => navigate('/admin/login')}
                className="text-indigo-600 hover:underline font-medium"
              >
                Instructor / Admin Login →
              </button>
            ) : (
              <button
                type="button"
                onClick={() => navigate('/login')}
                className="text-indigo-600 hover:underline font-medium"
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
