import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { ErrorBoundary } from './components/ErrorBoundary';
import { LoadingSpinner } from './components/LoadingSpinner';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { ThemeProvider } from './contexts/ThemeContext';
import { ToastProvider } from './contexts/ToastContext';
import { AdminLayout } from './layouts/AdminLayout';
import { StudentLayout } from './layouts/StudentLayout';
import { LoginPage } from './pages/LoginPage';
import { AdminArchivedExamsPage } from './admin/AdminArchivedExamsPage';
import { AdminAuditLogsPage } from './admin/AdminAuditLogsPage';
import { AdminBatchesPage } from './admin/AdminBatchesPage';
import { AdminDataAnalyticsPage } from './admin/AdminDataAnalyticsPage';
import { AdminExamReportsPage } from './admin/AdminExamReportsPage';
import { AdminExamsPage } from './admin/AdminExamsPage';
import { AdminOverviewPage } from './admin/AdminOverviewPage';
import { AdminPracticePage } from './admin/AdminPracticePage';
import { AdminQuestionBankPage } from './admin/AdminQuestionBankPage';
import { AdminResultsPage } from './admin/AdminResultsPage';
import { AdminSettingsPage } from './admin/AdminSettingsPage';
import { AdminStudentsPage } from './admin/AdminStudentsPage';
import { AdminVisualizerAnalyticsPage } from './admin/AdminVisualizerAnalyticsPage';
import { StudentExamPrecheckPage } from './exam/StudentExamPrecheckPage';
import { StudentExamRoomPage } from './exam/StudentExamRoomPage';
import { CodeVisualizerPage } from './student/CodeVisualizerPage';
import { StudentDashboardPage } from './student/StudentDashboardPage';
import { StudentDataAnalyticsPage } from './student/StudentDataAnalyticsPage';
import { StudentDataAnalyticsWorkspacePage } from './student/StudentDataAnalyticsWorkspacePage';
import { StudentExamsPage } from './student/StudentExamsPage';
import { StudentPracticeArenaPage } from './student/StudentPracticeArenaPage';
import { StudentPracticeWorkspacePage } from './student/StudentPracticeWorkspacePage';
import { StudentProfilePage } from './student/StudentProfilePage';
import { StudentResourcesPage } from './student/StudentResourcesPage';
import { StudentResultDetailPage } from './student/StudentResultDetailPage';
import { StudentResultsListPage } from './student/StudentResultsListPage';
import { UserRole } from './types';

const RequireRole: React.FC<{ requiredRole: UserRole; children: React.ReactElement }> = ({
  requiredRole,
  children,
}) => {
  const { user, role, loading } = useAuth();
  if (loading) return <LoadingSpinner label="Verifying session..." />;
  if (!user || role !== requiredRole) {
    return <Navigate to={requiredRole === 'admin' ? '/admin/login' : '/login'} replace />;
  }
  return children;
};

export const AppRoutes: React.FC = () => (
  <Routes>
    <Route path="/" element={<Navigate to="/login" replace />} />
    <Route path="/login" element={<LoginPage key="student" mode="student" />} />
    <Route path="/admin/login" element={<LoginPage key="admin" mode="admin" />} />

    {/* Protected Admin Interface */}
    <Route
      path="/admin"
      element={
        <RequireRole requiredRole="admin">
          <AdminLayout />
        </RequireRole>
      }
    >
      <Route index element={<Navigate to="overview" replace />} />
      <Route path="overview" element={<AdminOverviewPage />} />
      <Route path="students" element={<AdminStudentsPage />} />
      <Route path="batches" element={<AdminBatchesPage />} />
      <Route path="visualizer-analytics" element={<AdminVisualizerAnalyticsPage />} />
      <Route path="practice" element={<AdminPracticePage />} />
      <Route path="data-analytics" element={<AdminDataAnalyticsPage />} />
      <Route path="exams" element={<AdminExamsPage />} />
      <Route path="questions" element={<AdminQuestionBankPage />} />
      <Route path="archived-exams" element={<AdminArchivedExamsPage />} />
      <Route path="reports" element={<AdminExamReportsPage />} />
      <Route path="results" element={<AdminResultsPage />} />
      <Route path="audit-logs" element={<AdminAuditLogsPage />} />
      <Route path="settings" element={<AdminSettingsPage />} />
    </Route>

    {/* Protected Student Interface */}
    <Route
      path="/student"
      element={
        <RequireRole requiredRole="student">
          <StudentLayout />
        </RequireRole>
      }
    >
      <Route index element={<Navigate to="dashboard" replace />} />
      <Route path="dashboard" element={<StudentDashboardPage />} />
      <Route path="visualizer" element={<CodeVisualizerPage />} />
      <Route path="practice" element={<StudentPracticeArenaPage />} />
      <Route path="practice/:questionId" element={<StudentPracticeWorkspacePage />} />
      <Route path="data-analytics" element={<StudentDataAnalyticsPage />} />
      <Route path="data-analytics/workspace/:questionId" element={<StudentDataAnalyticsWorkspacePage />} />
      <Route path="exams" element={<StudentExamsPage />} />
      <Route path="exams/:examId" element={<StudentExamPrecheckPage />} />
      <Route path="results" element={<StudentResultsListPage />} />
      <Route path="results/:attemptId" element={<StudentResultDetailPage />} />
      <Route path="resources" element={<StudentResourcesPage />} />
      <Route path="profile" element={<StudentProfilePage />} />
    </Route>

    {/* Distraction-free Exam Room */}
    <Route
      path="/student/attempts/:attemptId"
      element={
        <RequireRole requiredRole="student">
          <StudentExamRoomPage />
        </RequireRole>
      }
    />

    <Route path="*" element={<Navigate to="/login" replace />} />
  </Routes>
);

export const App: React.FC = () => (
  <ErrorBoundary>
    <ThemeProvider>
      <ToastProvider>
        <AuthProvider>
          <BrowserRouter>
            <AppRoutes />
          </BrowserRouter>
        </AuthProvider>
      </ToastProvider>
    </ThemeProvider>
  </ErrorBoundary>
);

export default App;
