import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  Compass,
  TrendingUp,
} from 'lucide-react';
import { api } from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { ScoreTrendChart, TopicMasteryChart } from '../../components/Charts';
import { Alert, Badge, PageHeader, ProgressBar, Spinner, StatCard } from '../../components/UI';

export default function StudentDashboard() {
  const { user } = useAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    api
      .get('/analytics/student/dashboard')
      .then(setData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <Spinner label="Loading your academic progress..." />;

  const kpis = data?.kpis || {};
  const firstName = user?.full_name?.split(' ')[0] || 'Student';

  return (
    <div>
      <PageHeader
        title={`Welcome back, ${firstName}`}
        subtitle="Track your topic mastery, upcoming timed assessments, and personalized study recommendations."
        actions={
          <>
            <Link to="/student/recommendations" className="btn-secondary">
              <Compass className="h-4 w-4" /> Study Plan ({kpis.weak_topics_count ?? 0})
            </Link>
            <Link to="/student/assessments" className="btn-primary">
              <ClipboardCheck className="h-4 w-4" /> Assessments
            </Link>
          </>
        }
      />

      {error && <Alert variant="danger" className="mb-5">{error}</Alert>}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Enrolled Courses"
          value={kpis.enrolled_courses ?? 0}
          sub="Exclusive access enforced"
          icon={BookOpen}
          tone="primary"
        />
        <StatCard
          label="Average Score"
          value={`${kpis.average_score ?? 0}%`}
          sub={`${kpis.passed_count ?? 0} assessment(s) passed`}
          icon={TrendingUp}
          tone={kpis.average_score >= 50 ? 'success' : 'danger'}
        />
        <StatCard
          label="Pending Exams"
          value={kpis.pending_assessments ?? 0}
          sub={`${kpis.completed_assessments ?? 0} completed`}
          icon={ClipboardCheck}
          tone="warning"
        />
        <StatCard
          label="Focus Topics (<50%)"
          value={kpis.weak_topics_count ?? 0}
          sub="Targeted recommendations active"
          icon={AlertTriangle}
          tone={kpis.weak_topics_count > 0 ? 'danger' : 'success'}
        />
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="card p-5 lg:col-span-7">
          <h2 className="text-base font-bold text-slate-900">Topic-Wise Mastery</h2>
          <p className="mb-4 text-xs text-slate-500">Topics below the dashed 50% line receive automatic recommendations.</p>
          <TopicMasteryChart data={data?.topic_performance || []} />
        </div>
        <div className="card p-5 lg:col-span-5">
          <h2 className="text-base font-bold text-slate-900">Score Trend</h2>
          <p className="mb-4 text-xs text-slate-500">Released assessment percentages over time.</p>
          <ScoreTrendChart data={data?.score_trend || []} />
        </div>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Personalized <50% Recommendations */}
        <div className="card overflow-hidden lg:col-span-7">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
            <div>
              <h2 className="text-base font-bold text-slate-900">Personalized Learning Recommendations</h2>
              <p className="text-xs text-slate-500">Generated automatically whenever you score below 50% in a topic.</p>
            </div>
            <Link to="/student/recommendations" className="text-xs font-semibold text-blue-600 hover:underline inline-flex items-center gap-1">
              View all <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          {(data?.recommendations || []).length === 0 ? (
            <div className="p-8 text-center">
              <CheckCircle2 className="mx-auto h-8 w-8 text-emerald-500 mb-2" />
              <p className="text-sm font-semibold text-slate-900">Great work! No weak topics flagged.</p>
              <p className="text-xs text-slate-500 mt-1">All your released topic scores are currently at or above 50%.</p>
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {data.recommendations.map((rec) => (
                <div key={rec.id} className="p-5">
                  <div className="flex items-center justify-between gap-2 mb-2">
                    <div className="flex items-center gap-2">
                      <Badge variant={rec.priority === 'high' ? 'danger' : 'warning'} className="uppercase text-[10px]">
                        {rec.priority} priority
                      </Badge>
                      <span className="text-xs font-semibold text-slate-500">{rec.course_code}</span>
                      <span className="text-sm font-bold text-slate-900">{rec.topic}</span>
                    </div>
                    <span className="font-mono text-xs font-bold text-rose-600">{rec.topic_score_pct}%</span>
                  </div>
                  <ProgressBar value={rec.topic_score_pct} showThreshold />
                  <p className="mt-2.5 text-xs leading-relaxed text-slate-600">{rec.recommendation_text}</p>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Upcoming Assessments */}
        <div className="card overflow-hidden lg:col-span-5">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
            <h2 className="text-base font-bold text-slate-900">Available Assessments</h2>
            <Link to="/student/assessments" className="text-xs font-semibold text-blue-600 hover:underline">
              See all
            </Link>
          </div>
          {(data?.upcoming_assessments || []).length === 0 ? (
            <p className="p-6 text-center text-xs text-slate-500">You are all caught up on published assessments!</p>
          ) : (
            <div className="divide-y divide-slate-100">
              {data.upcoming_assessments.map((a) => (
                <div key={a.id} className="p-4 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <span className="font-mono text-[11px] font-semibold text-navy-800">{a.course_code}</span>
                    <p className="truncate text-sm font-bold text-slate-900">{a.title}</p>
                    <p className="mt-0.5 flex items-center gap-2 text-xs text-slate-500">
                      <Clock className="h-3 w-3" /> {a.duration_minutes} mins · {a.total_marks} marks
                    </p>
                  </div>
                  <Link to={`/student/take/${a.id}`} className="btn-primary py-1.5 px-3 text-xs shrink-0">
                    Start
                  </Link>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
