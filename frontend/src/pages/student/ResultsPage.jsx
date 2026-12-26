import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, CheckCircle2, Compass, EyeOff, Sparkles, XCircle } from 'lucide-react';
import { api } from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { Alert, Badge, PageHeader, ProgressBar, Spinner } from '../../components/UI';

export default function ResultsPage() {
  const { attemptId } = useParams();
  const { user } = useAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    api
      .get(`/attempts/${attemptId}/result`)
      .then(setData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [attemptId]);

  if (loading) return <Spinner label="Loading assessment results..." />;

  if (error || !data) {
    return (
      <div className="space-y-4">
        <Alert variant="danger">{error || 'Result not found'}</Alert>
        <Link to={user?.role === 'student' ? '/student/assessments' : '/instructor/reports'} className="btn-secondary">
          <ArrowLeft className="h-4 w-4" /> Go Back
        </Link>
      </div>
    );
  }

  const backTo = user?.role === 'student' ? '/student/assessments' : '/instructor/reports';

  return (
    <div className="space-y-6">
      <PageHeader
        title={data.assessment_title}
        subtitle={`${data.course_code} · ${data.course_title} · Student: ${data.student_name}`}
        actions={
          <Link to={backTo} className="btn-secondary">
            <ArrowLeft className="h-4 w-4" /> Back
          </Link>
        }
      />

      {!data.results_released && user?.role === 'student' ? (
        <div className="card p-10 text-center max-w-2xl mx-auto">
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-amber-50 text-amber-600 border border-amber-200">
            <EyeOff className="h-7 w-7" />
          </div>
          <h2 className="text-xl font-bold text-slate-900">Submission Recorded — Results Pending Release</h2>
          <p className="mt-2 text-sm text-slate-600 leading-relaxed">{data.message}</p>
          <p className="mt-4 text-xs text-slate-400">
            Submitted: {data.submitted_at ? new Date(data.submitted_at + 'Z').toLocaleString() : 'Just now'} · Status: {data.status}
          </p>
        </div>
      ) : (
        <>
          {/* Summary Banner */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="card p-5">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Final Score</p>
              <p className="mt-2 font-display text-3xl font-extrabold text-slate-900">
                {data.score} <span className="text-lg font-medium text-slate-400">/ {data.total_marks}</span>
              </p>
            </div>
            <div className="card p-5">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Percentage</p>
              <p className={`mt-2 font-display text-3xl font-extrabold ${data.passed ? 'text-emerald-600' : 'text-rose-600'}`}>
                {data.percentage}%
              </p>
              <p className="mt-1 text-xs text-slate-500">Passing threshold: {data.passing_percentage}%</p>
            </div>
            <div className="card p-5 flex flex-col justify-between">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Result Status</p>
              <div className="mt-2 flex items-center gap-2">
                {data.passed ? (
                  <Badge variant="success" className="text-sm px-3 py-1">
                    <CheckCircle2 className="h-4 w-4" /> Passed
                  </Badge>
                ) : (
                  <Badge variant="danger" className="text-sm px-3 py-1">
                    <XCircle className="h-4 w-4" /> Needs Improvement
                  </Badge>
                )}
              </div>
              {data.topic_breakdown?.some((t) => t.needs_recommendation) && user?.role === 'student' && (
                <Link to="/student/recommendations" className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-blue-600 hover:underline">
                  <Compass className="h-3.5 w-3.5" /> View Personalized Study Plan
                </Link>
              )}
            </div>
          </div>

          {/* AI Evaluation Agent */}
          {data.ai_evaluation && (
            <div className="card p-5 border-blue-100 bg-gradient-to-br from-blue-50/60 to-white">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
                  <Sparkles className="h-4 w-4 text-blue-600" /> AI Evaluation Report
                </h2>
                {data.ai_evaluation.ai_source && (
                  <Badge variant="navy">{data.ai_evaluation.ai_source}</Badge>
                )}
              </div>
              <p className="text-sm leading-relaxed text-slate-700">{data.ai_evaluation.summary}</p>

              <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
                <div className="rounded-xl border border-emerald-200 bg-emerald-50/60 p-4">
                  <h3 className="text-sm font-bold text-emerald-800 mb-2">Strengths</h3>
                  {(data.ai_evaluation.strengths || []).length === 0 ? (
                    <p className="text-xs text-slate-600">No strengths listed.</p>
                  ) : (
                    <ul className="list-disc pl-4 space-y-1.5 text-xs text-slate-700">
                      {(data.ai_evaluation.strengths || []).map((item, i) => (
                        <li key={i}>{item}</li>
                      ))}
                    </ul>
                  )}
                </div>
                <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-4">
                  <h3 className="text-sm font-bold text-amber-800 mb-2">Focus Areas</h3>
                  {(data.ai_evaluation.focus_areas || []).length === 0 ? (
                    <p className="text-xs text-slate-600">No focus areas listed.</p>
                  ) : (
                    <ul className="list-disc pl-4 space-y-1.5 text-xs text-slate-700">
                      {(data.ai_evaluation.focus_areas || []).map((item, i) => (
                        <li key={i}>{item}</li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>

              {(data.ai_evaluation.study_plan || []).length > 0 && (
                <div className="mt-4 rounded-xl border border-slate-200 bg-white p-4">
                  <h3 className="text-sm font-bold text-slate-900 mb-2">Personal Study Plan</h3>
                  <ol className="list-decimal pl-4 space-y-1.5 text-xs text-slate-700">
                    {(data.ai_evaluation.study_plan || []).map((item, i) => (
                      <li key={i}>{item}</li>
                    ))}
                  </ol>
                </div>
              )}
            </div>
          )}

          {/* Topic Breakdown */}
          <div className="card p-5">
            <h2 className="text-base font-bold text-slate-900 mb-4">Topic-Wise Performance</h2>
            <div className="space-y-4">
              {(data.topic_breakdown || []).map((t) => (
                <div key={t.topic}>
                  <div className="flex items-center justify-between text-xs mb-1.5">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-slate-900">{t.topic}</span>
                      <span className="text-slate-500">{t.correct_count}/{t.total_count} correct</span>
                      {t.needs_recommendation && <Badge variant="danger">Below 50% — Study Plan Triggered</Badge>}
                    </div>
                    <span className="font-mono font-bold text-slate-800">{t.percentage}%</span>
                  </div>
                  <ProgressBar value={t.percentage} showThreshold />
                </div>
              ))}
            </div>
          </div>

          {/* Answer Review */}
          <div className="space-y-3">
            <h2 className="text-base font-bold text-slate-900">Detailed Answer Review</h2>
            {(data.questions || []).map((q, idx) => (
              <div key={q.question_id} className="card p-5">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                  <div className="flex items-center gap-2">
                    <Badge variant={q.is_correct ? 'success' : 'danger'}>
                      {q.is_correct ? 'Correct' : 'Incorrect'} ({q.marks_awarded}/{q.marks})
                    </Badge>
                    <Badge variant="neutral">{q.topic}</Badge>
                  </div>
                  <span className="text-xs text-slate-400">Q{idx + 1}</span>
                </div>
                <p className="text-sm font-semibold text-slate-900">{q.question_text}</p>
                <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {['A', 'B', 'C', 'D'].map((opt) => {
                    const isCorrect = q.correct_option === opt;
                    const isChosen = q.selected_option === opt;
                    let cls = 'border-slate-200 bg-slate-50/40 text-slate-700';
                    if (isCorrect) cls = 'border-emerald-400 bg-emerald-50 text-emerald-900 font-medium';
                    else if (isChosen && !isCorrect) cls = 'border-rose-300 bg-rose-50 text-rose-900';
                    return (
                      <div key={opt} className={`rounded-lg border px-3 py-2 text-xs ${cls}`}>
                        <span className="font-mono font-bold mr-1.5">{opt}.</span>
                        {q[`option_${opt.toLowerCase()}`]}
                        {isCorrect && <span className="ml-2 font-semibold text-emerald-700">(Answer)</span>}
                        {isChosen && !isCorrect && <span className="ml-2 font-semibold text-rose-700">(Your choice)</span>}
                      </div>
                    );
                  })}
                </div>
                {q.explanation && (
                  <p className="mt-3 rounded-lg bg-blue-50/70 px-3 py-2 text-xs text-slate-700 border border-blue-100">
                    <strong>Explanation:</strong> {q.explanation}
                  </p>
                )}
                {(() => {
                  const fb = (data.ai_evaluation?.question_feedback || []).find(
                    (item) => item.question_id === q.question_id
                  );
                  if (!fb?.feedback) return null;
                  return (
                    <p className="mt-2 rounded-lg bg-indigo-50/70 px-3 py-2 text-xs text-indigo-900 border border-indigo-100">
                      <strong>AI Feedback:</strong> {fb.feedback}
                    </p>
                  );
                })()}
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
