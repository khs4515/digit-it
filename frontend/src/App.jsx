import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { ProtectedRoute, RoleHomeRedirect } from './components/ProtectedRoute';
import Layout from './components/Layout';

import LoginPage from './pages/LoginPage';
import AdminDashboard from './pages/admin/AdminDashboard';
import AdminUsers from './pages/admin/AdminUsers';
import AdminCourses from './pages/admin/AdminCourses';
import AdminLogs from './pages/admin/AdminLogs';
import InstructorDashboard from './pages/instructor/InstructorDashboard';
import CourseDetailPage from './pages/instructor/CourseDetailPage';
import AIStudioPage from './pages/instructor/AIStudioPage';
import AssessmentBuilder from './pages/instructor/AssessmentBuilder';
import InstructorReports from './pages/instructor/InstructorReports';
import StudentDashboard from './pages/student/StudentDashboard';
import StudentAssessments from './pages/student/StudentAssessments';
import TakeAssessmentPage from './pages/student/TakeAssessmentPage';
import ResultsPage from './pages/student/ResultsPage';
import RecommendationsPage from './pages/student/RecommendationsPage';

function Shell({ roles, children }) {
  return (
    <ProtectedRoute roles={roles}>
      <Layout>{children}</Layout>
    </ProtectedRoute>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/" element={<RoleHomeRedirect />} />

          {/* Admin Routes */}
          <Route path="/admin" element={<Shell roles={['admin']}><AdminDashboard /></Shell>} />
          <Route path="/admin/users" element={<Shell roles={['admin']}><AdminUsers /></Shell>} />
          <Route path="/admin/courses" element={<Shell roles={['admin']}><AdminCourses /></Shell>} />
          <Route path="/admin/logs" element={<Shell roles={['admin']}><AdminLogs /></Shell>} />

          {/* Instructor (and Admin reporting) Routes */}
          <Route path="/instructor" element={<Shell roles={['instructor', 'admin']}><InstructorDashboard /></Shell>} />
          <Route path="/instructor/courses" element={<Shell roles={['instructor', 'admin']}><CourseDetailPage /></Shell>} />
          <Route path="/instructor/assessments" element={<Shell roles={['instructor', 'admin']}><AssessmentBuilder /></Shell>} />
          <Route path="/instructor/ai-studio" element={<Shell roles={['instructor', 'admin']}><AIStudioPage /></Shell>} />
          <Route path="/instructor/reports" element={<Shell roles={['instructor', 'admin']}><InstructorReports /></Shell>} />

          {/* Student Routes */}
          <Route path="/student" element={<Shell roles={['student']}><StudentDashboard /></Shell>} />
          <Route path="/student/courses" element={<Shell roles={['student']}><CourseDetailPage /></Shell>} />
          <Route path="/student/assessments" element={<Shell roles={['student']}><StudentAssessments /></Shell>} />
          <Route path="/student/take/:assessmentId" element={<Shell roles={['student']}><TakeAssessmentPage /></Shell>} />
          <Route path="/student/recommendations" element={<Shell roles={['student']}><RecommendationsPage /></Shell>} />

          {/* Shared Results Review (Role-scoped on backend) */}
          <Route path="/results/:attemptId" element={<Shell roles={['student', 'instructor', 'admin']}><ResultsPage /></Shell>} />

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
