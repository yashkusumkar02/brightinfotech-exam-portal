import React, { useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  Activity,
  Archive,
  BarChart3,
  BookMarked,
  ClipboardList,
  Code2,
  Database,
  FileBarChart2,
  Layers,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Settings,
  ShieldCheck,
  Sun,
  Users,
  X,
} from 'lucide-react';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { DrishtiLogo } from '../components/DrishtiLogo';
import { useAuth } from '../contexts/AuthContext';
import { useTheme } from '../contexts/ThemeContext';
import { useToast } from '../contexts/ToastContext';

const coreNavItems = [
  { to: '/admin/overview', label: 'Overview Dashboard', icon: LayoutDashboard },
  { to: '/admin/students', label: 'Student Management', icon: Users },
  { to: '/admin/batches', label: 'Batch Management', icon: Layers },
  { to: '/admin/visualizer-analytics', label: 'Code Visualization Analytics', icon: Activity },
  { to: '/admin/practice', label: 'Practice Management', icon: Code2 },
  { to: '/admin/data-analytics', label: 'Data Analytics Management', icon: Database },
  { to: '/admin/exams', label: 'Examination Management', icon: ClipboardList },
  { to: '/admin/questions', label: 'Question Bank', icon: BookMarked },
  { to: '/admin/results', label: 'Results & Reports', icon: BarChart3 },
  { to: '/admin/settings', label: 'System Settings', icon: Settings },
];

const secondaryNavItems = [
  { to: '/admin/reports', label: 'Proctor & Cohort Reports', icon: FileBarChart2 },
  { to: '/admin/archived-exams', label: 'Archived Exams', icon: Archive },
  { to: '/admin/audit-logs', label: 'Audit Logs & Security', icon: ShieldCheck },
];

export const AdminLayout: React.FC = () => {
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
    showToast('Signed out of Admin Console.', 'info');
    navigate('/admin/login', { replace: true });
  };

  return (
    <div className="min-h-screen flex bg-[#F6F7F9] dark:bg-neutral-950 text-neutral-800 dark:text-neutral-100">
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 w-68 bg-[#1F2937] text-white flex flex-col border-r border-neutral-800 transition-transform lg:static lg:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex items-center justify-between px-5 py-5 border-b border-white/10">
          <DrishtiLogo dark subtitle="Instructor & Administrator Console" />
          <button onClick={() => setSidebarOpen(false)} className="lg:hidden text-neutral-300" aria-label="Close menu">
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          <div className="px-3 pb-1.5 text-[10px] font-bold uppercase tracking-wider text-neutral-400">
            Platform Modules
          </div>
          {coreNavItems.map((item) => {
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

          <div className="pt-4 pb-1.5 px-3 text-[10px] font-bold uppercase tracking-wider text-neutral-400">
            Archive &amp; Governance
          </div>
          {secondaryNavItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3.5 py-2 rounded-xl text-xs font-medium transition ${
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

        <div className="p-4 border-t border-white/10">
          <div className="text-xs text-neutral-400 truncate mb-2">{user?.email}</div>
          <button
            onClick={() => setShowLogoutConfirm(true)}
            className="w-full flex items-center justify-center gap-2 rounded-xl bg-white/10 hover:bg-rose-600/80 active:scale-[0.98] px-3 py-2 text-xs font-semibold transition"
          >
            <LogOut className="w-4 h-4" />
            Sign Out
          </button>
        </div>
      </aside>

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
            <div className="hidden sm:flex items-center gap-2 text-sm">
              <div className="w-8 h-8 rounded-full bg-orange-100 dark:bg-orange-950 text-orange-700 dark:text-orange-300 flex items-center justify-center font-bold text-xs">
                {user?.full_name?.slice(0, 2).toUpperCase() || 'AD'}
              </div>
              <span className="font-medium text-neutral-800 dark:text-neutral-200">{user?.full_name}</span>
            </div>
          </div>
        </header>

        <main className="flex-1 min-w-0 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">
          <div key={location.pathname} className="animate-page-enter min-w-0">
            <Outlet />
          </div>
        </main>

        <footer className="border-t border-neutral-200 dark:border-neutral-800 px-4 sm:px-6 lg:px-8 py-3 text-[11px] text-neutral-500 dark:text-neutral-400 flex flex-wrap items-center justify-between gap-2 max-w-7xl w-full mx-auto">
          <span>DRISHTI (दृष्टि) – Interactive Coding &amp; Learning Platform</span>
          <span>Code Visualizer • Practice Arena • Examinations</span>
        </footer>
      </div>

      <ConfirmDialog
        open={showLogoutConfirm}
        title="Sign Out of Admin Console?"
        message="Are you sure you want to sign out of the DRISHTI administrator dashboard?"
        confirmLabel="Yes, Sign Out"
        danger
        onConfirm={handleConfirmLogout}
        onCancel={() => setShowLogoutConfirm(false)}
      />
    </div>
  );
};
