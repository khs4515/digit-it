import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, ArrowRight, BookOpen, CheckCircle2, ClipboardCheck, Sparkles, Users } from 'lucide-react';
import { api } from '../../api/client';
import { GradeDistributionChart, TopicMasteryChart } from '../../components/Charts';
import { Alert, Badge, PageHeader, Spinner, StatCard } from '../../components/UI';

export default function InstructorDashboard() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    api
      .get('/analytics/instructor/dashboard')
      .then(setData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <Spinner label="Calculating class analytics..." />;

  const kpis = data?.kpis || {};

  return (
    <div>
      <PageHeader
        title="Instructor Dashboard"
        subtitle="Monitor student mastery, review pending AI questions, and spot topics below 50%."
        actions={
          <>
            <Link to="/instructor/ai-studio" className="btn-accent">
              <Sparkles className="h-4 w-4" /> AI Question Studio
            </Link>
            <Link to="/instructor/assessments" className="btn-primary">
              <ClipboardCheck className="h-4 w-4" /> Assessments
            </Link>
          </>
        }
      />

      {error && <Alert variant="danger" className="mb-5">{error}</Alert>}

      {kpis.pending_ai_reviews > 0 && (
        <Alert variant="warning" title={`${kpis.pending_ai_reviews} AI-generated question(s) awaiting your approval`} className="mb-5">
          Assessments cannot be published until every AI-generated question is reviewed and approved or rejected.{' '}
          <Link to="/instructor/ai-studio" className="font-semibold underline">
            Open Review Queue
          </Link>
        </Alert>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Enrolled Students"
          value={kpis.total_students ?? 0}
          sub={`Across ${kpis.total_courses ?? 0} assigned course(s)`}
          icon={Users}
          tone="primary"
        />
        <StatCard
          label="Class Average"
          value={`${kpis.average_score ?? 0}%`}
          sub={`${kpis.total_submissions ?? 0} graded submissions`}
          icon={CheckCircle2}
          tone="success"
        />
        <StatCard
          label="Pass Rate"
          value={`${kpis.pass_rate ?? 0}%`}
          sub={`${kpis.total_assessments ?? 0} total assessments`}
          icon={BookOpen}
          tone="default"
        />
        <StatCard
          label="Students Below 50%"
          value={kpis.at_risk_students ?? 0}
          sub="Receiving automated study plans"
          icon={AlertTriangle}
          tone={kpis.at_risk_students > 0 ? 'danger' : 'success'}
        />
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="card p-5 lg:col-span-7">
          <h2 className="text-base font-bold text-slate-900">Topic-Wise Class Performance</h2>
          <p className="mb-4 text-xs text-slate-500">Bars in red fall below the 50% mastery benchmark.</p>
          <TopicMasteryChart
            data={(data?.topic_performance || []).map((t) => ({
              ...t,
              percentage: t.average_percentage,
            }))}
          />
        </div>
        <div className="card p-5 lg:col-span-5">
          <h2 className="text-base font-bold text-slate-900">Score Distribution</h2>
          <p className="mb-4 text-xs text-slate-500">Calculated live from submitted attempts.</p>
          <GradeDistributionChart data={data?.grade_distribution || []} />
        </div>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Students Needing Support */}
        <div className="card overflow-hidden lg:col-span-7">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
            <div>
              <h2 className="text-base font-bold text-slate-900">Students Needing Support (&lt;50% in Topic)</h2>
              <p className="text-xs text-slate-500">Automatically flagged by the analytics engine.</p>
            </div>
            <Link to="/instructor/reports" className="text-xs font-semibold text-blue-600 hover:underline inline-flex items-center gap-1">
              Reports <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          {(data?.students_needing_support || []).length === 0 ? (
            <p className="p-6 text-center text-xs text-slate-500">All students are currently scoring at or above 50% across topics.</p>
          ) : (
            <div className="divide-y divide-slate-100">
              {data.students_needing_support.map((s, i) => (
                <div key={`${s.student_id}-${s.topic}-${i}`} className="flex items-center justify-between px-5 py-3 text-sm">
                  <div>
                    <p className="font-semibold text-slate-900">{s.student_name}</p>
                    <p className="text-xs text-slate-500">
                      <span className="font-mono">{s.course_code}</span> · Weak topic: <strong className="text-slate-700">{s.topic}</strong>
                    </p>
                  </div>
                  <Badge variant={s.topic_score_pct < 25 ? 'danger' : 'warning'}>
                    {s.topic_score_pct}%
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Pending Review Queue */}
        <div className="card overflow-hidden lg:col-span-5">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
            <h2 className="text-base font-bold text-slate-900">Pending AI Review</h2>
            <Link to="/instructor/ai-studio" className="text-xs font-semibold text-blue-600 hover:underline">
              Review all
            </Link>
          </div>
          {(data?.pending_questions || []).length === 0 ? (
            <p className="p-6 text-center text-xs text-slate-500">All questions are reviewed. Nothing pending!</p>
          ) : (
            <div className="divide-y divide-slate-100">
              {data.pending_questions.map((q) => (
                <Link
                  key={q.id}
                  to={`/instructor/ai-studio?assessment=${q.assessment_id}`}
                  className="block px-5 py-3.5 hover:bg-slate-50 transition-colors"
                >
                  <div className="flex items-center gap-2 mb-1">
                    <Badge variant="warning">Pending</Badge>
                    <Badge variant="neutral">{q.topic}</Badge>
                    <span className="text-[11px] capitalize text-slate-400">{q.difficulty}</span>
                  </div>
                  <p className="text-xs text-slate-700 line-clamp-2">{q.question_text}</p>
                </Link>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
