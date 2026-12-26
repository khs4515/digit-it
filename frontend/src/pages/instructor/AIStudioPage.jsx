import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Check,
  CheckCheck,
  Clock,
  Pencil,
  Plus,
  Send,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import { api } from '../../api/client';
import { Alert, Badge, EmptyState, Modal, PageHeader, Spinner } from '../../components/UI';

const STATUS_BADGE = {
  approved: 'success',
  pending: 'warning',
  rejected: 'danger',
};

export default function AIStudioPage() {
  const [searchParams] = useSearchParams();
  const [assessments, setAssessments] = useState([]);
  const [selectedAssessmentId, setSelectedAssessmentId] = useState(
    searchParams.get('assessment') ? Number(searchParams.get('assessment')) : ''
  );
  const [questions, setQuestions] = useState([]);
  const [statusFilter, setStatusFilter] = useState('all');

  const [genForm, setGenForm] = useState({
    difficulty: 'medium',
    count: 3,
    marks_per_question: 2,
    custom_context: '',
  });

  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [lastSource, setLastSource] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const [editQ, setEditQ] = useState(null);
  const [timerDraft, setTimerDraft] = useState('');
  const [savingTimer, setSavingTimer] = useState(false);
  const [editForm, setEditForm] = useState({});
  const [manualOpen, setManualOpen] = useState(false);
  const [manualForm, setManualForm] = useState({
    difficulty: 'medium',
    question_text: '',
    option_a: '',
    option_b: '',
    option_c: '',
    option_d: '',
    correct_option: 'A',
    explanation: '',
    marks: 2,
  });

  const loadAssessments = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.get('/assessments');
      setAssessments(data);
      setSelectedAssessmentId((prev) => {
        if (prev || !data.length) return prev;
        const courseParam = searchParams.get('course');
        const match = courseParam
          ? data.find((a) => a.course_id === Number(courseParam))
          : data.find((a) => a.pending_count > 0) || data[0];
        return match ? match.id : '';
      });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [searchParams]);

  useEffect(() => {
    loadAssessments();
  }, [loadAssessments]);

  const activeAssessment = assessments.find((a) => a.id === Number(selectedAssessmentId));

  useEffect(() => {
    if (activeAssessment) setTimerDraft(String(activeAssessment.duration_minutes));
  }, [activeAssessment]);

  const loadQuestions = useCallback(async () => {
    if (!activeAssessment) return;
    try {
      const qs = await api.get(
        `/assessments/${activeAssessment.id}/questions${statusFilter !== 'all' ? `?approval_status=${statusFilter}` : ''}`
      );
      setQuestions(qs);
    } catch (err) {
      setError(err.message);
    }
  }, [activeAssessment, statusFilter]);

  useEffect(() => {
    loadQuestions();
  }, [loadQuestions]);

  async function handleGenerate(e) {
    e.preventDefault();
    if (!activeAssessment) return;
    setGenerating(true);
    setError('');
    setNotice('');
    try {
      const res = await api.post('/assessments/ai-generate', {
        assessment_id: activeAssessment.id,
        difficulty: genForm.difficulty,
        count: Number(genForm.count),
        marks_per_question: Number(genForm.marks_per_question),
        custom_context: genForm.custom_context || undefined,
      });
      setLastSource(res.source);
      setNotice(res.message);
      await loadQuestions();
      const updated = await api.get('/assessments');
      setAssessments(updated);
    } catch (err) {
      setError(err.message);
    } finally {
      setGenerating(false);
    }
  }

  async function reviewQuestion(qId, approval_status) {
    setError('');
    try {
      await api.patch(`/assessments/questions/${qId}/review`, { approval_status });
      await loadQuestions();
      setAssessments(await api.get('/assessments'));
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleApproveAll() {
    if (!activeAssessment) return;
    try {
      const res = await api.post(`/assessments/${activeAssessment.id}/approve-all-pending`);
      setNotice(res.message);
      await loadQuestions();
      setAssessments(await api.get('/assessments'));
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDelete(qId) {
    if (!window.confirm('Delete this question?')) return;
    try {
      await api.delete(`/assessments/questions/${qId}`);
      await loadQuestions();
      setAssessments(await api.get('/assessments'));
    } catch (err) {
      setError(err.message);
    }
  }

  async function handlePublish() {
    if (!activeAssessment) return;
    setError('');
    setNotice('');
    try {
      await api.post(`/assessments/${activeAssessment.id}/publish`);
      setNotice(`"${activeAssessment.title}" is now published and available to enrolled students!`);
      setAssessments(await api.get('/assessments'));
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleSaveTimer() {
    if (!activeAssessment) return;
    setSavingTimer(true);
    setError('');
    try {
      await api.put(`/assessments/${activeAssessment.id}`, {
        duration_minutes: Number(timerDraft),
      });
      setNotice(`Timer set to ${timerDraft} minutes for "${activeAssessment.title}".`);
      setAssessments(await api.get('/assessments'));
    } catch (err) {
      setError(err.message);
    } finally {
      setSavingTimer(false);
    }
  }

  function openEdit(q) {
    setEditQ(q);
    setEditForm({
      topic: q.topic,
      difficulty: q.difficulty,
      question_text: q.question_text,
      option_a: q.option_a,
      option_b: q.option_b,
      option_c: q.option_c,
      option_d: q.option_d,
      correct_option: q.correct_option,
      explanation: q.explanation || '',
      marks: q.marks,
    });
  }

  async function saveEdit(e) {
    e.preventDefault();
    try {
      await api.put(`/assessments/questions/${editQ.id}`, {
        ...editForm,
        marks: Number(editForm.marks),
      });
      setEditQ(null);
      setNotice('Question updated.');
      await loadQuestions();
      setAssessments(await api.get('/assessments'));
    } catch (err) {
      setError(err.message);
    }
  }

  async function saveManual(e) {
    e.preventDefault();
    if (!activeAssessment) return;
    setError('');
    try {
      await api.post('/assessments/questions', {
        ...manualForm,
        assessment_id: activeAssessment.id,
        marks: Number(manualForm.marks),
      });
      setManualOpen(false);
      setManualForm({
        difficulty: 'medium',
        question_text: '',
        option_a: '',
        option_b: '',
        option_c: '',
        option_d: '',
        correct_option: 'A',
        explanation: '',
        marks: 2,
      });
      setNotice('Manual question added and approved.');
      await loadQuestions();
      setAssessments(await api.get('/assessments'));
    } catch (err) {
      setError(err.message);
    }
  }

  if (loading) return <Spinner label="Loading AI Question Studio..." />;

  return (
    <div className="flex h-[calc(100vh-3.5rem)] flex-col overflow-hidden lg:h-[calc(100vh-4rem)]">
      <PageHeader
        title="AI Question Studio"
        subtitle="Generate fresh AI questions from the selected assessment's subject."
        actions={
          activeAssessment && (
            <>
              <button onClick={() => setManualOpen(true)} className="btn-secondary">
                <Plus className="h-4 w-4" /> Add Manual Q
              </button>
              {activeAssessment.status === 'draft' && (
                <button onClick={handlePublish} className="btn-primary">
                  <Send className="h-4 w-4" /> Publish Assessment
                </button>
              )}
            </>
          )
        }
      />

      {error && <Alert variant="danger" className="mb-3">{error}</Alert>}
      {notice && (
        <Alert variant="success" title={lastSource ? `Source: ${lastSource}` : undefined} className="mb-3">
          {notice}
        </Alert>
      )}

      <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 lg:grid-cols-12 lg:gap-5">
        {/* Left: Generator Form */}
        <div className="min-h-0 space-y-3 lg:col-span-4 lg:overflow-y-auto lg:pr-1">
          <div className="card p-4">
            <div className="flex items-center gap-2 mb-3">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-50 text-blue-600">
                <Sparkles className="h-4 w-4" />
              </div>
              <div>
                <h2 className="text-sm font-bold text-slate-900">Generate Draft MCQs</h2>
              </div>
            </div>

            <form onSubmit={handleGenerate} className="space-y-2.5">
              <div>
                <label className="label-text">Target Assessment</label>
                <select
                  className="input-field"
                  value={selectedAssessmentId}
                  onChange={(e) => setSelectedAssessmentId(Number(e.target.value))}
                >
                  {assessments.map((a) => (
                    <option key={a.id} value={a.id}>
                      [{a.course_code}] {a.title} ({a.status})
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label className="label-text">Difficulty</label>
                  <select
                    className="input-field"
                    value={genForm.difficulty}
                    onChange={(e) => setGenForm({ ...genForm, difficulty: e.target.value })}
                  >
                    <option value="easy">Easy</option>
                    <option value="medium">Medium</option>
                    <option value="hard">Hard</option>
                  </select>
                </div>
                <div>
                  <label className="label-text">Questions</label>
                  <input
                    type="number"
                    min={1}
                    max={10}
                    className="input-field"
                    value={genForm.count}
                    onChange={(e) => setGenForm({ ...genForm, count: e.target.value })}
                  />
                </div>
              </div>

              <div>
                <label className="label-text">Marks per Question</label>
                <input
                  type="number"
                  min={1}
                  max={20}
                  step="0.5"
                  className="input-field"
                  value={genForm.marks_per_question}
                  onChange={(e) => setGenForm({ ...genForm, marks_per_question: e.target.value })}
                />
              </div>

              <div>
                <label className="label-text">Extra Context / Snippet (Optional)</label>
                <textarea
                  rows={2}
                  className="input-field"
                  placeholder="Paste extra lecture notes or focus hints..."
                  value={genForm.custom_context}
                  onChange={(e) => setGenForm({ ...genForm, custom_context: e.target.value })}
                />
              </div>

              <button type="submit" disabled={generating || !activeAssessment} className="btn-accent w-full py-2.5">
                <Sparkles className="h-4 w-4" />
                {generating ? 'Generating questions...' : 'Generate AI Questions'}
              </button>
              <p className="text-[11px] leading-snug text-slate-500">
                The generative AI agent uses only the selected subject and never repeats a question. Every run creates new questions and new answer orders. AI questions start as <strong>Pending</strong>. Approve or reject them before publishing.
              </p>
            </form>
          </div>
        </div>

        {/* Right: Review Queue */}
        <div className="min-h-0 space-y-3 lg:col-span-8 lg:flex lg:flex-col">
          {activeAssessment && (
            <div className="card p-3 flex flex-wrap items-center justify-between gap-2 shrink-0">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <Badge variant="navy">{activeAssessment.course_code}</Badge>
                <span className="font-bold text-slate-900">{activeAssessment.title}</span>
                <Badge variant="success">{activeAssessment.approved_count} approved</Badge>
                <Badge variant="warning">{activeAssessment.pending_count} pending</Badge>
                {activeAssessment.rejected_count > 0 && (
                  <Badge variant="danger">{activeAssessment.rejected_count} rejected</Badge>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <div className="flex items-center gap-1.5">
                  <Clock className="h-3.5 w-3.5 text-slate-400" />
                  <input
                    type="number"
                    min={1}
                    max={240}
                    className="input-field w-20 py-1 text-xs"
                    value={timerDraft}
                    onChange={(e) => setTimerDraft(e.target.value)}
                    title="Assessment timer in minutes"
                  />
                  <span className="text-xs text-slate-500">mins</span>
                  <button
                    onClick={handleSaveTimer}
                    disabled={savingTimer}
                    className="btn-secondary py-1.5 px-3 text-xs"
                  >
                    {savingTimer ? 'Saving...' : 'Set Timer'}
                  </button>
                </div>
                {activeAssessment.pending_count > 0 && (
                  <button onClick={handleApproveAll} className="btn-secondary py-1.5 px-3 text-xs">
                    <CheckCheck className="h-3.5 w-3.5 text-emerald-600" /> Approve All Pending
                  </button>
                )}
              </div>
            </div>
          )}

          {/* Filter Pills */}
          <div className="flex flex-wrap gap-1.5 shrink-0">
            {['all', 'pending', 'approved', 'rejected'].map((st) => (
              <button
                key={st}
                onClick={() => setStatusFilter(st)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium capitalize transition-colors ${statusFilter === st ? 'bg-navy-800 text-white' : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'
                  }`}
              >
                {st}
              </button>
            ))}
          </div>

          {questions.length === 0 ? (
            <EmptyState
              icon={Sparkles}
              title="No questions in this view"
              description="Generate AI questions on the left or switch the approval status filter."
            />
          ) : (
            <div className="min-h-0 flex-1 space-y-3 lg:overflow-y-auto lg:pr-1">
              {questions.map((q) => (
                <div key={q.id} className="card p-5">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge variant={STATUS_BADGE[q.approval_status] || 'neutral'} className="capitalize">
                        {q.approval_status}
                      </Badge>
                      <Badge variant="primary">{q.topic}</Badge>
                      <Badge variant="neutral" className="capitalize">{q.difficulty}</Badge>
                      <Badge variant="neutral">{q.marks} pts</Badge>
                      {q.is_ai_generated && (
                        <Badge variant="navy">
                          <Sparkles className="h-3 w-3" /> {q.ai_source || 'AI Generated'}
                        </Badge>
                      )}
                    </div>
                    <div className="flex items-center gap-1">
                      <button onClick={() => openEdit(q)} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-900" title="Edit">
                        <Pencil className="h-4 w-4" />
                      </button>
                      <button onClick={() => handleDelete(q.id)} className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600" title="Delete">
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>

                  <p className="mt-3 text-sm font-semibold text-slate-900 whitespace-pre-line">{q.question_text}</p>

                  <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {['A', 'B', 'C', 'D'].map((opt) => {
                      const val = q[`option_${opt.toLowerCase()}`];
                      const isCorrect = q.correct_option === opt;
                      return (
                        <div
                          key={opt}
                          className={`rounded-lg border px-3 py-2 text-xs ${isCorrect
                            ? 'border-emerald-300 bg-emerald-50/70 text-emerald-900 font-medium'
                            : 'border-slate-200 bg-slate-50/50 text-slate-700'
                            }`}
                        >
                          <span className="font-mono font-bold mr-1.5">{opt}.</span>
                          {val}
                        </div>
                      );
                    })}
                  </div>

                  {q.explanation && (
                    <p className="mt-3 rounded-lg bg-blue-50/60 px-3 py-2 text-xs text-slate-700 border border-blue-100">
                      <strong className="text-blue-900">Explanation:</strong> {q.explanation}
                    </p>
                  )}

                  <div className="mt-4 flex flex-wrap items-center justify-end gap-2 border-t border-slate-100 pt-3">
                    {q.approval_status !== 'rejected' && (
                      <button
                        onClick={() => reviewQuestion(q.id, 'rejected')}
                        className="btn-secondary py-1.5 px-3 text-xs text-rose-600 hover:bg-rose-50"
                      >
                        <X className="h-3.5 w-3.5" /> Reject
                      </button>
                    )}
                    {q.approval_status !== 'approved' && (
                      <button
                        onClick={() => reviewQuestion(q.id, 'approved')}
                        className="btn-primary py-1.5 px-3 text-xs bg-emerald-600 hover:bg-emerald-700"
                      >
                        <Check className="h-3.5 w-3.5" /> Approve Question
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Edit Question Modal */}
      <Modal open={Boolean(editQ)} onClose={() => setEditQ(null)} title="Edit Question" size="lg">
        <form onSubmit={saveEdit} className="space-y-4">
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="label-text">Topic</label>
              <input className="input-field" required value={editForm.topic || ''} onChange={(e) => setEditForm({ ...editForm, topic: e.target.value })} />
            </div>
            <div>
              <label className="label-text">Difficulty</label>
              <select className="input-field" value={editForm.difficulty || 'medium'} onChange={(e) => setEditForm({ ...editForm, difficulty: e.target.value })}>
                <option value="easy">Easy</option>
                <option value="medium">Medium</option>
                <option value="hard">Hard</option>
              </select>
            </div>
            <div>
              <label className="label-text">Marks</label>
              <input type="number" step="0.5" min="0.5" className="input-field" value={editForm.marks || 1} onChange={(e) => setEditForm({ ...editForm, marks: e.target.value })} />
            </div>
          </div>
          <div>
            <label className="label-text">Question Text</label>
            <textarea rows={3} className="input-field" required value={editForm.question_text || ''} onChange={(e) => setEditForm({ ...editForm, question_text: e.target.value })} />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {['a', 'b', 'c', 'd'].map((k) => (
              <div key={k}>
                <label className="label-text">Option {k.toUpperCase()}</label>
                <input className="input-field" required value={editForm[`option_${k}`] || ''} onChange={(e) => setEditForm({ ...editForm, [`option_${k}`]: e.target.value })} />
              </div>
            ))}
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="label-text">Correct Option</label>
              <select className="input-field" value={editForm.correct_option || 'A'} onChange={(e) => setEditForm({ ...editForm, correct_option: e.target.value })}>
                <option value="A">A</option>
                <option value="B">B</option>
                <option value="C">C</option>
                <option value="D">D</option>
              </select>
            </div>
            <div className="col-span-2">
              <label className="label-text">Explanation</label>
              <input className="input-field" value={editForm.explanation || ''} onChange={(e) => setEditForm({ ...editForm, explanation: e.target.value })} />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setEditQ(null)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save Question</button>
          </div>
        </form>
      </Modal>
      {/* Add Manual Question Modal */}
      <Modal open={manualOpen} onClose={() => setManualOpen(false)} title="Add Manual MCQ Question" size="lg">
        <form onSubmit={saveManual} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label-text">Difficulty</label>
              <select className="input-field" value={manualForm.difficulty} onChange={(e) => setManualForm({ ...manualForm, difficulty: e.target.value })}>
                <option value="easy">Easy</option>
                <option value="medium">Medium</option>
                <option value="hard">Hard</option>
              </select>
            </div>
            <div>
              <label className="label-text">Marks</label>
              <input type="number" step="0.5" min="0.5" className="input-field" value={manualForm.marks} onChange={(e) => setManualForm({ ...manualForm, marks: e.target.value })} />
            </div>
          </div>
          <div>
            <label className="label-text">Question Text</label>
            <textarea rows={3} className="input-field" required value={manualForm.question_text} onChange={(e) => setManualForm({ ...manualForm, question_text: e.target.value })} />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {['a', 'b', 'c', 'd'].map((k) => (
              <div key={k}>
                <label className="label-text">Option {k.toUpperCase()}</label>
                <input className="input-field" required value={manualForm[`option_${k}`]} onChange={(e) => setManualForm({ ...manualForm, [`option_${k}`]: e.target.value })} />
              </div>
            ))}
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="label-text">Correct Option</label>
              <select className="input-field" value={manualForm.correct_option} onChange={(e) => setManualForm({ ...manualForm, correct_option: e.target.value })}>
                <option value="A">A</option>
                <option value="B">B</option>
                <option value="C">C</option>
                <option value="D">D</option>
              </select>
            </div>
            <div className="col-span-2">
              <label className="label-text">Explanation</label>
              <input className="input-field" value={manualForm.explanation} onChange={(e) => setManualForm({ ...manualForm, explanation: e.target.value })} />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setManualOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Add Question</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
