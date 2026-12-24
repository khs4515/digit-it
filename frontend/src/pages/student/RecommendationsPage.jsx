import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { BookOpen, CheckCircle2, Compass, Download } from 'lucide-react';
import { api, downloadAuthenticatedFile } from '../../api/client';
import { Alert, Badge, EmptyState, PageHeader, ProgressBar, Spinner } from '../../components/UI';

export default function RecommendationsPage() {
  const [recs, setRecs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    api
      .get('/analytics/student/recommendations')
      .then(setRecs)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <Spinner label="Building your personalized study plan..." />;

  const active = recs.filter((r) => !r.is_resolved);
  const resolved = recs.filter((r) => r.is_resolved);

  return (
    <div>
      <PageHeader
        title="Personalized Study Plan"
        subtitle="Automatically generated from actual database scores whenever you score below 50% in a topic."
      />

      {error && <Alert variant="danger" className="mb-4">{error}</Alert>}

      {active.length === 0 ? (
        <EmptyState
          icon={CheckCircle2}
          title="No active weak-topic alerts!"
          description="You are scoring at or above 50% across every evaluated topic. Keep up the momentum!"
          action={<Link to="/student/assessments" className="btn-primary">Take Next Assessment</Link>}
        />
      ) : (
        <div className="space-y-4">
          {active.map((r) => (
            <div key={r.id} className="card p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant={r.priority === 'high' ? 'danger' : 'warning'} className="uppercase">
                      {r.priority} priority
                    </Badge>
                    <Badge variant="navy">{r.course_code}</Badge>
                    <span className="text-xs text-slate-500">{r.course_title}</span>
                  </div>
                  <h3 className="mt-2 text-lg font-bold text-slate-900">Topic to Strengthen: {r.topic}</h3>
                </div>
                <span className="font-mono text-xl font-extrabold text-rose-600">{r.topic_score_pct}%</span>
              </div>

              <div className="mt-3">
                <ProgressBar value={r.topic_score_pct} showThreshold />
                <p className="mt-1 text-[11px] text-slate-400">Target threshold: 50% mastery</p>
              </div>

              <p className="mt-3 text-sm leading-relaxed text-slate-700">{r.recommendation_text}</p>

              {r.recommended_material_title && (
                <div className="mt-4 rounded-xl border border-blue-100 bg-blue-50/60 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <BookOpen className="h-4 w-4 text-blue-600" />
                      <span className="text-xs font-bold text-blue-900">
                        Recommended Course Material: {r.recommended_material_title}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <Link to="/student/courses" className="text-xs font-semibold text-blue-700 hover:underline">
                        Open in My Courses
                      </Link>
                      {r.recommended_material_type === 'pdf' && (
                        <button
                          onClick={() =>
                            downloadAuthenticatedFile(
                              `/courses/materials/${r.recommended_material_id}/download`,
                              `${r.recommended_material_title}.pdf`
                            )
                          }
                          className="btn-secondary py-1 px-2 text-xs"
                        >
                          <Download className="h-3 w-3" /> PDF
                        </button>
                      )}
                    </div>
                  </div>
                  {r.recommended_material_excerpt && (
                    <p className="mt-2 text-xs leading-relaxed text-slate-700">{r.recommended_material_excerpt}</p>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {resolved.length > 0 && (
        <div className="mt-8">
          <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-slate-700">
            <Compass className="h-4 w-4 text-emerald-600" /> Previously Improved Topics
          </h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {resolved.map((r) => (
              <div key={r.id} className="card p-4 flex items-center justify-between">
                <div>
                  <p className="text-sm font-bold text-slate-900">{r.topic}</p>
                  <p className="text-xs text-slate-500">{r.course_code} · Improved above 50%</p>
                </div>
                <Badge variant="success">{r.topic_score_pct}%</Badge>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
