import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { AlertTriangle, CheckCircle2, ChevronLeft, ChevronRight, Clock, Send } from 'lucide-react';
import { api } from '../../api/client';
import { Alert, Badge, Spinner } from '../../components/UI';

function formatClock(totalSeconds) {
  const s = Math.max(0, Math.floor(totalSeconds));
  const hrs = Math.floor(s / 3600);
  const mins = Math.floor((s % 3600) / 60);
  const secs = s % 60;
  const pad = (n) => String(n).padStart(2, '0');
  return hrs > 0 ? `${pad(hrs)}:${pad(mins)}:${pad(secs)}` : `${pad(mins)}:${pad(secs)}`;
}

export default function TakeAssessmentPage() {
  const { assessmentId } = useParams();
  const navigate = useNavigate();

  const [session, setSession] = useState(null);
  const [answers, setAnswers] = useState({});
  const [currentIdx, setCurrentIdx] = useState(0);
  const [remaining, setRemaining] = useState(null);
  const [loading, setLoading] = useState(true);
  const [savingId, setSavingId] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const submittedRef = useRef(false);
  const expiresMsRef = useRef(null);
  const answersRef = useRef({});
  answersRef.current = answers;

  // Start or resume attempt — server persists `expires_at` so refreshing continues the countdown!
  useEffect(() => {
    let active = true;
    async function init() {
      try {
        const data = await api.post(`/attempts/start/${assessmentId}`);
        if (!active) return;
        setSession(data);

        const initial = {};
        data.questions.forEach((q) => {
          if (q.selected_option) initial[q.id] = q.selected_option;
        });
        setAnswers(initial);

        // Anchor countdown to authoritative server remaining seconds (immune to client clock skew)
        const serverRemaining = Math.max(0, data.remaining_seconds);
        expiresMsRef.current = Date.now() + serverRemaining * 1000;
        setRemaining(serverRemaining);
      } catch (err) {
        if (!active) return;
        setError(err.message);
      } finally {
        if (active) setLoading(false);
      }
    }
    init();
    return () => {
      active = false;
    };
  }, [assessmentId]);

  const handleSubmit = useCallback(async (isAuto = false) => {
    if (!session || submittedRef.current) return;
    if (!isAuto && !window.confirm('Submit your assessment now? You cannot change answers after submitting.')) {
      return;
    }
    submittedRef.current = true;
    setSubmitting(true);
    setError('');
    try {
      const payloadAnswers = Object.entries(answersRef.current).map(([qId, opt]) => ({
        question_id: Number(qId),
        selected_option: opt,
      }));
      await api.post(`/attempts/${session.attempt_id}/submit`, { answers: payloadAnswers });
      navigate(`/results/${session.attempt_id}`, { replace: true });
    } catch (err) {
      if (err.status === 409) {
        // Already submitted (for example in another tab): open the recorded result.
        navigate(`/results/${session.attempt_id}`, { replace: true });
        return;
      }
      submittedRef.current = false;
      setError(err.message);
      setSubmitting(false);
    }
  }, [session, navigate]);

  // Persistent tick timer — auto-submits cleanly when time hits zero
  const timerActive = remaining !== null && Boolean(session);
  useEffect(() => {
    if (!timerActive) return;
    const id = setInterval(() => {
      const secsLeft = Math.max(0, Math.round((expiresMsRef.current - Date.now()) / 1000));
      setRemaining(secsLeft);
      if (secsLeft <= 0 && !submittedRef.current) {
        clearInterval(id);
        handleSubmit(true);
      }
    }, 500);
    return () => clearInterval(id);
  }, [timerActive, handleSubmit]);

  async function selectOption(questionId, opt) {
    setAnswers((prev) => ({ ...prev, [questionId]: opt }));
    if (!session) return;
    setSavingId(questionId);
    try {
      const res = await api.post(`/attempts/${session.attempt_id}/answer`, {
        question_id: questionId,
        selected_option: opt,
      });
      // Re-anchor remaining time to server response for accuracy
      if (typeof res.remaining_seconds === 'number') {
        expiresMsRef.current = Date.now() + res.remaining_seconds * 1000;
        setRemaining(res.remaining_seconds);
      }
    } catch (err) {
      if (err.status === 409) {
        // The server auto-submitted the attempt because the timer expired.
        submittedRef.current = true;
        navigate(`/results/${session.attempt_id}`, { replace: true });
      }
    } finally {
      setSavingId(null);
    }
  }

  if (loading) return <Spinner label="Preparing timed assessment session..." />;

  if (error && !session) {
    return (
      <div className="mx-auto max-w-xl py-10 space-y-4">
        <Alert variant="danger" title="Unable to open assessment">{error}</Alert>
        <button onClick={() => navigate('/student/assessments')} className="btn-secondary">
          Back to Assessments
        </button>
      </div>
    );
  }

  const questions = session?.questions || [];
  const q = questions[currentIdx];
  const answeredCount = Object.keys(answers).length;
  const urgent = remaining !== null && remaining <= 120;

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      {/* Sticky Exam Header */}
      <div className="card sticky top-2 z-20 p-4 flex flex-wrap items-center justify-between gap-3 shadow-soft">
        <div>
          <div className="flex items-center gap-2">
            <Badge variant="navy">{session.course_code}</Badge>
            <span className="text-xs text-slate-500">
              {answeredCount} of {questions.length} answered
            </span>
          </div>
          <h1 className="mt-1 text-base font-bold text-slate-900 sm:text-lg">{session.assessment_title}</h1>
        </div>

        <div className="flex items-center gap-3">
          <div
            className={`flex items-center gap-2 rounded-xl border px-3.5 py-2 font-mono text-sm font-bold ${
              urgent
                ? 'border-rose-300 bg-rose-50 text-rose-700 animate-pulse'
                : 'border-slate-200 bg-slate-50 text-navy-900'
            }`}
            title="Server-synchronized timer continues even if you refresh"
          >
            <Clock className="h-4 w-4" />
            <span>{formatClock(remaining ?? 0)}</span>
          </div>
          <button onClick={() => handleSubmit(false)} disabled={submitting} className="btn-primary">
            <Send className="h-4 w-4" /> {submitting ? 'Submitting...' : 'Submit'}
          </button>
        </div>
      </div>

      {error && <Alert variant="danger">{error}</Alert>}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Question Card */}
        <div className="card p-6 lg:col-span-8">
          {q && (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
                <div className="flex items-center gap-2">
                  <Badge variant="primary">Question {currentIdx + 1} / {questions.length}</Badge>
                  <Badge variant="neutral">{q.topic}</Badge>
                  <Badge variant="neutral" className="capitalize">{q.difficulty}</Badge>
                </div>
                <span className="text-xs font-semibold text-slate-500">
                  {savingId === q.id ? 'Saving...' : `${q.marks} marks`}
                </span>
              </div>

              <h2 className="text-base font-semibold leading-relaxed text-slate-900 whitespace-pre-line sm:text-lg">
                {q.question_text}
              </h2>

              <div className="mt-5 space-y-2.5">
                {['A', 'B', 'C', 'D'].map((opt) => {
                  const text = q[`option_${opt.toLowerCase()}`];
                  const selected = answers[q.id] === opt;
                  return (
                    <button
                      key={opt}
                      type="button"
                      onClick={() => selectOption(q.id, opt)}
                      className={`flex w-full items-start gap-3 rounded-xl border p-4 text-left text-sm transition-all ${
                        selected
                          ? 'border-blue-600 bg-blue-50/70 ring-2 ring-blue-500/15'
                          : 'border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50'
                      }`}
                    >
                      <span
                        className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-md font-mono text-xs font-bold ${
                          selected ? 'bg-blue-600 text-white' : 'bg-slate-100 text-slate-600'
                        }`}
                      >
                        {opt}
                      </span>
                      <span className="text-slate-800">{text}</span>
                    </button>
                  );
                })}
              </div>

              <div className="mt-6 flex items-center justify-between border-t border-slate-100 pt-4">
                <button
                  onClick={() => setCurrentIdx((i) => Math.max(0, i - 1))}
                  disabled={currentIdx === 0}
                  className="btn-secondary"
                >
                  <ChevronLeft className="h-4 w-4" /> Previous
                </button>
                {currentIdx < questions.length - 1 ? (
                  <button
                    onClick={() => setCurrentIdx((i) => Math.min(questions.length - 1, i + 1))}
                    className="btn-primary"
                  >
                    Next <ChevronRight className="h-4 w-4" />
                  </button>
                ) : (
                  <button onClick={() => handleSubmit(false)} disabled={submitting} className="btn-accent">
                    <CheckCircle2 className="h-4 w-4" /> Finish & Submit
                  </button>
                )}
              </div>
            </>
          )}
        </div>

        {/* Question Palette */}
        <div className="lg:col-span-4 space-y-4">
          <div className="card p-5">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-3">
              Question Palette
            </h3>
            <div className="grid grid-cols-5 gap-2">
              {questions.map((item, idx) => {
                const isAnswered = Boolean(answers[item.id]);
                const isCurrent = idx === currentIdx;
                return (
                  <button
                    key={item.id}
                    onClick={() => setCurrentIdx(idx)}
                    className={`h-10 rounded-lg font-mono text-xs font-bold transition-all ${
                      isCurrent
                        ? 'bg-navy-800 text-white ring-2 ring-blue-500/40'
                        : isAnswered
                        ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                        : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                    }`}
                  >
                    {idx + 1}
                  </button>
                );
              })}
            </div>
            <div className="mt-4 flex flex-wrap gap-3 text-[11px] text-slate-500">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-emerald-500" /> Saved
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-slate-300" /> Unanswered
              </span>
            </div>
          </div>

          <Alert variant="info" title="Refresh-Safe Session">
            Your answers autosave directly to the database and the countdown continues from the server clock if you reload this page.
          </Alert>

          {urgent && (
            <Alert variant="danger" title="Less than 2 minutes left">
              Your saved answers will be submitted automatically when the timer reaches 00:00.
            </Alert>
          )}
        </div>
      </div>
    </div>
  );
}
