import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, BookOpen, CheckCircle2, ClipboardCheck, GraduationCap, Users } from 'lucide-react';
import { api } from '../../api/client';
import { GradeDistributionChart, TopicMasteryChart } from '../../components/Charts';
import { Alert, PageHeader, Spinner, StatCard } from '../../components/UI';

export default function AdminDashboard() {
  const [overview, setOverview] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    Promise.all([api.get('/admin/overview'), api.get('/analytics/instructor/dashboard')])
      .then(([ov, an]) => {
        setOverview(ov);
        setAnalytics(an);
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <Spinner label="Loading platform overview..." />;

  return (
    <div>
      <PageHeader
        title="Platform Overview"
        subtitle="Real-time operational metrics calculated directly from database records."
        actions={
          <>
            <Link to="/admin/users" className="btn-secondary">
              <Users className="h-4 w-4" /> Manage Users
            </Link>
            <Link to="/admin/courses" className="btn-primary">
              <BookOpen className="h-4 w-4" /> Manage Courses
            </Link>
          </>
        }
      />

      {error && <Alert variant="danger" className="mb-5">{error}</Alert>}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Students"
          value={overview?.total_students ?? 0}
          sub={`${overview?.total_instructors ?? 0} active instructors`}
          icon={GraduationCap}
          tone="primary"
        />
        <StatCard
          label="Courses"
          value={overview?.total_courses ?? 0}
          sub={`${overview?.total_materials ?? 0} learning materials uploaded`}
          icon={BookOpen}
          tone="default"
        />
        <StatCard
          label="Assessments"
          value={overview?.total_assessments ?? 0}
          sub={`${overview?.total_attempts ?? 0} total submissions`}
          icon={ClipboardCheck}
          tone="warning"
        />
        <StatCard
          label="Average Score"
          value={`${overview?.average_score ?? 0}%`}
          sub={`${overview?.pass_rate ?? 0}% overall pass rate`}
          icon={CheckCircle2}
          tone="success"
        />
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="card p-5 lg:col-span-7">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-bold text-slate-900">Topic Performance Across Institution</h2>
              <p className="text-xs text-slate-500">Topics below 50% trigger automated study recommendations.</p>
            </div>
          </div>
          <TopicMasteryChart
            data={(analytics?.topic_performance || []).map((t) => ({
              ...t,
              percentage: t.average_percentage,
            }))}
          />
        </div>

        <div className="card p-5 lg:col-span-5">
          <h2 className="text-base font-bold text-slate-900">Submission Score Distribution</h2>
          <p className="mb-4 text-xs text-slate-500">All graded student attempts grouped by percentage band.</p>
          <GradeDistributionChart data={analytics?.grade_distribution || []} />
        </div>
      </div>

      <div className="mt-6 card overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <h2 className="text-base font-bold text-slate-900">Course Breakdown</h2>
          <Link to="/instructor/reports" className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 hover:text-blue-700">
            Full reports <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-5 py-3">Course</th>
                <th className="px-5 py-3">Enrolled Students</th>
                <th className="px-5 py-3">Submissions</th>
                <th className="px-5 py-3">Average Score</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(analytics?.course_breakdown || []).map((c) => (
                <tr key={c.course_id} className="hover:bg-slate-50/60">
                  <td className="px-5 py-3.5">
                    <span className="font-mono text-xs text-slate-500 mr-2">{c.code}</span>
                    <span className="font-medium text-slate-900">{c.title}</span>
                  </td>
                  <td className="px-5 py-3.5 text-slate-600">{c.students}</td>
                  <td className="px-5 py-3.5 text-slate-600">{c.submissions}</td>
                  <td className="px-5 py-3.5">
                    <span className={`font-semibold ${c.average_score < 50 ? 'text-rose-600' : c.average_score < 75 ? 'text-amber-600' : 'text-emerald-600'}`}>
                      {c.submissions > 0 ? `${c.average_score}%` : '—'}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
