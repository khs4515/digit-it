import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ClipboardCheck,
  Clock,
  Eye,
  EyeOff,
  Pencil,
  Plus,
  Send,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { api } from '../../api/client';
import { Alert, Badge, EmptyState, Modal, PageHeader, Spinner } from '../../components/UI';

export default function AssessmentBuilder() {
  const [assessments, setAssessments] = useState([]);
  const [courses, setCourses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState({
    course_id: '',
    title: '',
    description: '',
    duration_minutes: 20,
    passing_percentage: 50,
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [aData, cData] = await Promise.all([api.get('/assessments'), api.get('/courses')]);
      setAssessments(aData);
      setCourses(cData);
      if (cData.length) {
        setForm((f) => (f.course_id ? f : { ...f, course_id: cData[0].id }));
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  function openCreate() {
    setEditing(null);
    setForm({
      course_id: courses[0]?.id || '',
      title: '',
      description: '',
      duration_minutes: 20,
      passing_percentage: 50,
    });
    setModalOpen(true);
  }

  function openEdit(a) {
    setEditing(a);
    setForm({
      course_id: a.course_id,
      title: a.title,
      description: a.description || '',
      duration_minutes: a.duration_minutes,
      passing_percentage: a.passing_percentage,
    });
    setModalOpen(true);
  }

  async function handleSave(e) {
    e.preventDefault();
    setError('');
    try {
      const payload = {
        course_id: Number(form.course_id),
        title: form.title,
        description: form.description,
        duration_minutes: Number(form.duration_minutes),
        passing_percentage: Number(form.passing_percentage),
      };
      if (editing) {
        await api.put(`/assessments/${editing.id}`, {
          title: payload.title,
          description: payload.description,
          duration_minutes: payload.duration_minutes,
          passing_percentage: payload.passing_percentage,
        });
        setNotice(`Updated "${payload.title}".`);
      } else {
        await api.post('/assessments', payload);
        setNotice('Assessment draft created. Add or AI-generate questions, approve them, then publish!');
      }
      setModalOpen(false);
      setEditing(null);
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handlePublish(a) {
    setError('');
    setNotice('');
    try {
      await api.post(`/assessments/${a.id}/publish`);
      setNotice(`Published "${a.title}". Students enrolled in ${a.course_code} can now attempt it.`);
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function toggleRelease(a) {
    setError('');
    setNotice('');
    try {
      const updated = await api.post(`/assessments/${a.id}/toggle-release`);
      setNotice(
        updated.results_released
          ? `Results & correct answers released for "${a.title}". Recommendations updated.`
          : `Results & correct answers hidden for "${a.title}".`
      );
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDelete(a) {
    if (!window.confirm(`Delete "${a.title}" and all attempts?`)) return;
    try {
      await api.delete(`/assessments/${a.id}`);
      setNotice('Assessment deleted.');
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  if (loading) return <Spinner label="Loading assessments..." />;

  return (
    <div>
      <PageHeader
        title="Assessments"
        subtitle="Configure timed MCQ exams, passing marks, AI approval publishing gates, and result visibility."
        actions={
          <button onClick={openCreate} className="btn-primary">
            <Plus className="h-4 w-4" /> New Assessment
          </button>
        }
      />

      {error && <Alert variant="danger" className="mb-4">{error}</Alert>}
      {notice && <Alert variant="success" className="mb-4">{notice}</Alert>}

      {assessments.length === 0 ? (
        <EmptyState icon={ClipboardCheck} title="No assessments yet" description="Create your first MCQ assessment and populate it with AI-assisted questions." />
      ) : (
        <div className="space-y-4">
          {assessments.map((a) => (
            <div key={a.id} className="card p-5 flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="navy">{a.course_code}</Badge>
                  <Badge variant={a.status === 'published' ? 'success' : 'warning'} className="capitalize">
                    {a.status}
                  </Badge>
                  <Badge variant={a.results_released ? 'primary' : 'neutral'}>
                    {a.results_released ? 'Results Released' : 'Answers Hidden'}
                  </Badge>
                  {a.pending_count > 0 && (
                    <Badge variant="danger">{a.pending_count} pending review</Badge>
                  )}
                </div>
                <h3 className="mt-2 text-lg font-bold text-slate-900">{a.title}</h3>
                {a.description && <p className="mt-0.5 text-xs text-slate-500">{a.description}</p>}
                <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-slate-600">
                  <span className="inline-flex items-center gap-1">
                    <Clock className="h-3.5 w-3.5 text-slate-400" /> {a.duration_minutes} mins
                  </span>
                  <span>Pass: <strong>{a.passing_percentage}%</strong></span>
                  <span>Marks: <strong>{a.total_marks}</strong></span>
                  <span>Approved Qs: <strong>{a.approved_count}</strong> / {a.question_count}</span>
                  <span>Submissions: <strong>{a.attempt_count}</strong></span>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2 shrink-0">
                <Link to={`/instructor/ai-studio?assessment=${a.id}`} className="btn-secondary text-xs">
                  <Sparkles className="h-3.5 w-3.5 text-blue-600" /> Questions & AI
                </Link>
                {a.status === 'draft' && (
                  <button onClick={() => handlePublish(a)} className="btn-primary text-xs">
                    <Send className="h-3.5 w-3.5" /> Publish
                  </button>
                )}
                {a.status === 'published' && (
                  <button onClick={() => toggleRelease(a)} className="btn-secondary text-xs">
                    {a.results_released ? (
                      <><EyeOff className="h-3.5 w-3.5" /> Hide Answers</>
                    ) : (
                      <><Eye className="h-3.5 w-3.5 text-emerald-600" /> Release Results</>
                    )}
                  </button>
                )}
                <button
                  onClick={() => openEdit(a)}
                  className="rounded-lg p-2 text-slate-400 hover:bg-slate-100 hover:text-slate-900"
                  title="Edit assessment settings"
                >
                  <Pencil className="h-4 w-4" />
                </button>
                <button
                  onClick={() => handleDelete(a)}
                  className="rounded-lg p-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                  title="Delete assessment"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title={editing ? 'Edit Assessment Settings' : 'Create Assessment Draft'}>
        <form onSubmit={handleSave} className="space-y-4">
          {!editing && (
            <div>
              <label className="label-text">Course</label>
              <select className="input-field" required value={form.course_id} onChange={(e) => setForm({ ...form, course_id: e.target.value })}>
                {courses.map((c) => (
                  <option key={c.id} value={c.id}>{c.code} — {c.title}</option>
                ))}
              </select>
            </div>
          )}
          <div>
            <label className="label-text">Assessment Title</label>
            <input className="input-field" required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="e.g. Week 6 Indexing & Optimization Quiz" />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label-text">Duration (Minutes)</label>
              <input type="number" min={1} max={240} className="input-field" required value={form.duration_minutes} onChange={(e) => setForm({ ...form, duration_minutes: e.target.value })} />
            </div>
            <div>
              <label className="label-text">Passing Marks (%)</label>
              <input type="number" min={1} max={100} className="input-field" required value={form.passing_percentage} onChange={(e) => setForm({ ...form, passing_percentage: e.target.value })} />
            </div>
          </div>
          <div>
            <label className="label-text">Instructions / Description</label>
            <textarea rows={3} className="input-field" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">{editing ? 'Save Changes' : 'Create Draft'}</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
