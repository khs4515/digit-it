import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Download, Search } from 'lucide-react';
import { api, downloadAuthenticatedFile } from '../../api/client';
import { Alert, Badge, EmptyState, PageHeader, Spinner } from '../../components/UI';

export default function InstructorReports() {
  const [rows, setRows] = useState([]);
  const [courses, setCourses] = useState([]);
  const [courseId, setCourseId] = useState('');
  const [passedFilter, setPassedFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const buildQuery = useCallback(() => {
    const p = new URLSearchParams();
    if (courseId) p.set('course_id', courseId);
    if (passedFilter === 'pass') p.set('passed', 'true');
    if (passedFilter === 'fail') p.set('passed', 'false');
    if (search.trim()) p.set('search', search.trim());
    return p.toString();
  }, [courseId, passedFilter, search]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const qs = buildQuery();
      const [rData, cData] = await Promise.all([
        api.get(`/analytics/reports${qs ? `?${qs}` : ''}`),
        api.get('/courses'),
      ]);
      setRows(rData);
      setCourses(cData);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [buildQuery]);

  useEffect(() => {
    const t = setTimeout(load, 200);
    return () => clearTimeout(t);
  }, [load]);

  function handleExport() {
    const qs = buildQuery();
    downloadAuthenticatedFile(
      `/analytics/reports/export-csv${qs ? `?${qs}` : ''}`,
      'scholarpulse_performance_report.csv'
    ).catch((err) => setError(err.message));
  }

  return (
    <div>
      <PageHeader
        title="Performance Reports"
        subtitle="Filter actual student submission records across courses and export CSV reports."
        actions={
          <button onClick={handleExport} className="btn-primary">
            <Download className="h-4 w-4" /> Export CSV
          </button>
        }
      />

      {error && <Alert variant="danger" className="mb-4">{error}</Alert>}

      <div className="card mb-5 p-4 flex flex-col gap-3 md:flex-row md:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            className="input-field pl-9"
            placeholder="Search student, roll number, course code, or assessment..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select className="input-field md:w-56" value={courseId} onChange={(e) => setCourseId(e.target.value)}>
          <option value="">All Courses</option>
          {courses.map((c) => (
            <option key={c.id} value={c.id}>{c.code} — {c.title}</option>
          ))}
        </select>
        <select className="input-field md:w-40" value={passedFilter} onChange={(e) => setPassedFilter(e.target.value)}>
          <option value="all">All Outcomes</option>
          <option value="pass">Passed</option>
          <option value="fail">Failed</option>
        </select>
      </div>

      <div className="card overflow-hidden">
        {loading ? (
          <Spinner label="Loading report records..." />
        ) : rows.length === 0 ? (
          <div className="p-6">
            <EmptyState title="No matching submissions" description="Adjust your filters to see student results." />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Student</th>
                  <th className="px-5 py-3">Course / Assessment</th>
                  <th className="px-5 py-3">Score</th>
                  <th className="px-5 py-3">Outcome</th>
                  <th className="px-5 py-3">Submitted</th>
                  <th className="px-5 py-3 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((r) => (
                  <tr key={r.attempt_id} className="hover:bg-slate-50/60">
                    <td className="px-5 py-3.5">
                      <p className="font-semibold text-slate-900">{r.student_name}</p>
                      <p className="text-xs text-slate-500 font-mono">{r.roll_number || r.student_email}</p>
                    </td>
                    <td className="px-5 py-3.5">
                      <p className="font-medium text-slate-900">{r.assessment_title}</p>
                      <p className="text-xs text-slate-500">{r.course_code} · {r.course_title}</p>
                    </td>
                    <td className="px-5 py-3.5 font-mono text-xs">
                      <strong>{r.score}</strong> / {r.total_marks} ({r.percentage}%)
                    </td>
                    <td className="px-5 py-3.5">
                      <Badge variant={r.passed ? 'success' : 'danger'}>
                        {r.passed ? 'Passed' : 'Failed'}
                      </Badge>
                    </td>
                    <td className="px-5 py-3.5 text-xs text-slate-500">
                      {r.submitted_at ? new Date(r.submitted_at + 'Z').toLocaleDateString() : '—'}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <Link to={`/results/${r.attempt_id}`} className="text-xs font-semibold text-blue-600 hover:underline">
                        Review
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
