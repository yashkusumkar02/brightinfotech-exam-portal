import React, { useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  Award,
  BookOpen,
  ClipboardCheck,
  Code2,
  Database,
  Eye,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Sun,
  UserCircle2,
  X,
} from 'lucide-react';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { DrishtiLogo } from '../components/DrishtiLogo';
import { useAuth } from '../contexts/AuthContext';
import { useTheme } from '../contexts/ThemeContext';
import { useToast } from '../contexts/ToastContext';

const studentNavItems = [
  { to: '/student/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/student/visualizer', label: 'Code Visualizer', icon: Eye },
  { to: '/student/practice', label: 'Practice Arena', icon: Code2 },
  { to: '/student/data-analytics', label: 'Data Analytics Practice', icon: Database },
  { to: '/student/exams', label: 'Examinations', icon: ClipboardCheck },
  { to: '/student/results', label: 'My Results', icon: Award },
  { to: '/student/resources', label: 'Learning Resources', icon: BookOpen },
  { to: '/student/profile', label: 'My Profile', icon: UserCircle2 },
];

export const StudentLayout: React.FC = () => {
  const { user, logout } = useAuth();
  const { darkMode, toggleDarkMode } = useTheme();
  const { showToast } = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [showLogoutConfirm, setShowLogoutConfirm] = useState(false);

  const handleConfirmLogout = () => {
    setShowLogoutConfirm(false);
    logout();
    showToast('Signed out of Student Portal.', 'info');
    navigate('/login', { replace: true });
  };

  return (
    <div className="min-h-screen flex bg-[#F6F7F9] dark:bg-neutral-950 text-neutral-800 dark:text-neutral-100">
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 bg-[#1F2937] text-white flex flex-col border-r border-neutral-800 transition-transform lg:static lg:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex items-center justify-between px-5 py-5 border-b border-white/10">
          <button
            type="button"
            onClick={() => {
              navigate('/student/dashboard');
              setSidebarOpen(false);
            }}
            className="text-left"
          >
            <DrishtiLogo dark subtitle="Interactive Coding & Learning" />
          </button>
          <button onClick={() => setSidebarOpen(false)} className="lg:hidden text-neutral-300" aria-label="Close menu">
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          {studentNavItems
            .filter((item) => item.to !== '/student/data-analytics' || Boolean(user?.data_analytics_access?.has_access))
            .map((item) => {
              const Icon = item.icon;
              return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition ${
                    isActive
                      ? 'bg-orange-600 text-white shadow-sm'
                      : 'text-neutral-300 hover:bg-white/10 hover:text-white'
                  }`
                }
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="p-4 border-t border-white/10 space-y-2.5">
          <div className="rounded-xl bg-white/5 border border-white/10 px-3 py-2">
            <div className="text-xs font-semibold text-white truncate">{user?.full_name}</div>
            <div className="text-[11px] font-mono text-orange-300 truncate">{user?.student_code}</div>
          </div>
          <button
            onClick={() => setShowLogoutConfirm(true)}
            className="w-full flex items-center justify-center gap-2 rounded-xl bg-white/10 hover:bg-rose-600/80 active:scale-[0.98] px-3 py-2 text-xs font-semibold transition"
          >
            <LogOut className="w-4 h-4" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 bg-white dark:bg-neutral-900 border-b border-neutral-200 dark:border-neutral-800 px-4 sm:px-6 flex items-center justify-between sticky top-0 z-20">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setSidebarOpen(true)}
              className="lg:hidden p-2 rounded-lg text-neutral-600 dark:text-neutral-300 hover:bg-neutral-100 dark:hover:bg-neutral-800"
              aria-label="Open menu"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="min-w-0">
              <span className="text-sm font-bold text-neutral-900 dark:text-white truncate block">
                DRISHTI (दृष्टि) – Interactive Coding &amp; Learning Platform
              </span>
              <span className="hidden sm:block text-[11px] text-neutral-500 dark:text-neutral-400">
                Learn to Code. Visualize Logic. Practice. Master Programming.
              </span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={toggleDarkMode}
              className="p-2 rounded-lg border border-neutral-200 dark:border-neutral-700 text-neutral-600 dark:text-neutral-300 hover:bg-orange-50 dark:hover:bg-neutral-800"
              aria-label="Toggle theme"
            >
              {darkMode ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
            <div className="hidden sm:flex items-center gap-2">
              <div className="w-8 h-8 rounded-full bg-orange-100 dark:bg-orange-950 text-orange-700 dark:text-orange-300 flex items-center justify-center font-bold text-xs">
                {user?.full_name?.slice(0, 2).toUpperCase() || 'ST'}
              </div>
              <div className="text-right">
                <div className="text-xs font-semibold text-neutral-900 dark:text-white leading-tight">{user?.full_name}</div>
                <div className="text-[11px] text-neutral-500 font-mono">{user?.student_code}</div>
              </div>
            </div>
          </div>
        </header>

        <main
          className={`flex-1 min-w-0 w-full mx-auto ${
            location.pathname.startsWith('/student/visualizer')
              ? 'max-w-full px-3 sm:px-5 py-4'
              : 'max-w-7xl px-4 sm:px-6 py-6 sm:py-8'
          }`}
        >
          <div key={location.pathname} className="animate-page-enter min-w-0">
            <Outlet />
          </div>
        </main>

        <footer className="border-t border-neutral-200 dark:border-neutral-800 px-4 sm:px-6 py-3 text-[11px] text-neutral-500 dark:text-neutral-400 flex flex-wrap items-center justify-between gap-2 max-w-7xl w-full mx-auto">
          <span>DRISHTI (दृष्टि) – Interactive Coding &amp; Learning Platform</span>
          <span>LEARN → VISUALIZE → PRACTICE → EXAMINE</span>
        </footer>
      </div>

      <ConfirmDialog
        open={showLogoutConfirm}
        title="Sign Out of Student Portal?"
        message="Are you sure you want to sign out? You will need to re-enter your student credentials to sign back in."
        confirmLabel="Yes, Sign Out"
        danger
        onConfirm={handleConfirmLogout}
        onCancel={() => setShowLogoutConfirm(false)}
      />
    </div>
  );
};
