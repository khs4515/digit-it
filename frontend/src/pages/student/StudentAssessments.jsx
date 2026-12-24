import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, ClipboardCheck, Clock, EyeOff, Play, Search } from 'lucide-react';
import { api } from '../../api/client';
import { Alert, Badge, EmptyState, PageHeader, Spinner } from '../../components/UI';

export default function StudentAssessments() {
  const [assessments, setAssessments] = useState([]);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const t = setTimeout(() => {
      setLoading(true);
      api
        .get(`/assessments${search.trim() ? `?search=${encodeURIComponent(search.trim())}` : ''}`)
        .then(setAssessments)
        .catch((err) => setError(err.message))
        .finally(() => setLoading(false));
    }, 180);
    return () => clearTimeout(t);
  }, [search]);

  return (
    <div>
      <PageHeader
        title="My Assessments"
        subtitle="Published assessments from your enrolled courses. Timers persist safely across refreshes."
      />

      {error && <Alert variant="danger" className="mb-4">{error}</Alert>}

      <div className="card mb-5 p-4">
        <div className="relative max-w-md">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            className="input-field pl-9"
            placeholder="Search assessments by title or course..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>

      {loading ? (
        <Spinner label="Loading assessments..." />
      ) : assessments.length === 0 ? (
        <EmptyState icon={ClipboardCheck} title="No assessments available" description="Published exams for your enrolled courses will appear here." />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {assessments.map((a) => {
            const submitted = a.my_attempt_status === 'submitted' || a.my_attempt_status === 'auto_submitted';
            const inProgress = a.my_attempt_status === 'in_progress';
            return (
              <div key={a.id} className="card p-5 flex flex-col justify-between gap-4 hover:shadow-soft transition-shadow">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="navy">{a.course_code}</Badge>
                    {submitted && a.results_released && (
                      <Badge variant={a.my_passed ? 'success' : 'danger'}>
                        {a.my_passed ? 'Passed' : 'Needs Review'} · {a.my_score_pct}%
                      </Badge>
                    )}
                    {submitted && !a.results_released && (
                      <Badge variant="warning">
                        <EyeOff className="h-3 w-3" /> Submitted · Pending Release
                      </Badge>
                    )}
                    {inProgress && <Badge variant="primary">In Progress</Badge>}
                  </div>
                  <h3 className="mt-2.5 text-lg font-bold text-slate-900">{a.title}</h3>
                  <p className="mt-1 text-xs text-slate-500">{a.description}</p>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3.5 text-xs">
                  <div className="flex items-center gap-3 text-slate-600">
                    <span className="inline-flex items-center gap-1"><Clock className="h-3.5 w-3.5 text-slate-400" /> {a.duration_minutes} mins</span>
                    <span>{a.total_marks} marks</span>
                    <span>Pass {a.passing_percentage}%</span>
                  </div>

                  {submitted ? (
                    <Link to={`/results/${a.my_attempt_id}`} className="btn-secondary py-1.5 px-3 text-xs">
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                      {a.results_released ? 'View Results' : 'View Status'}
                    </Link>
                  ) : (
                    <Link to={`/student/take/${a.id}`} className="btn-primary py-1.5 px-3 text-xs">
                      <Play className="h-3.5 w-3.5" />
                      {inProgress ? 'Resume Exam' : 'Start Exam'}
                    </Link>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
