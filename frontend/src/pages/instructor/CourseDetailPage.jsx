import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  BookOpen,
  Download,
  FileText,
  Link as LinkIcon,
  Plus,
  Search,
  Sparkles,
  Trash2,
  Upload,
  Users,
} from 'lucide-react';
import { api, downloadAuthenticatedFile } from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { Alert, Badge, EmptyState, Modal, PageHeader, Spinner } from '../../components/UI';

export default function CourseDetailPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const isStaff = user?.role === 'instructor' || user?.role === 'admin';

  const [courses, setCourses] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [materials, setMaterials] = useState([]);
  const [students, setStudents] = useState([]);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const [matModal, setMatModal] = useState(false);
  const [uploadMode, setUploadMode] = useState('note');
  const [matForm, setMatForm] = useState({ title: '', topic: '', description: '', content_text: '', external_url: '' });
  const [file, setFile] = useState(null);
  const [saving, setSaving] = useState(false);

  const loadCourses = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.get('/courses');
      setCourses(data);
      setSelectedId((prev) => (prev || !data.length ? prev : data[0].id));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadCourses();
  }, [loadCourses]);

  const loadCourseDetails = useCallback(async (cid) => {
    if (!cid) return;
    try {
      const params = search.trim() ? `?search=${encodeURIComponent(search.trim())}` : '';
      const mats = await api.get(`/courses/${cid}/materials${params}`);
      setMaterials(mats);
      if (isStaff) {
        const stu = await api.get(`/courses/${cid}/students`);
        setStudents(stu);
      }
    } catch (err) {
      setError(err.message);
    }
  }, [isStaff, search]);

  useEffect(() => {
    const t = setTimeout(() => loadCourseDetails(selectedId), 180);
    return () => clearTimeout(t);
  }, [selectedId, loadCourseDetails]);

  async function handleAddMaterial(e) {
    e.preventDefault();
    setSaving(true);
    setError('');
    try {
      if (uploadMode === 'file') {
        if (!file) throw new Error('Please choose a PDF, TXT, or MD file.');
        const fd = new FormData();
        fd.append('title', matForm.title);
        fd.append('topic', matForm.topic);
        if (matForm.description) fd.append('description', matForm.description);
        fd.append('file', file);
        await api.upload(`/courses/${selectedId}/materials/upload`, fd);
      } else {
        await api.post(`/courses/${selectedId}/materials`, {
          title: matForm.title,
          topic: matForm.topic,
          description: matForm.description || undefined,
          material_type: uploadMode === 'link' ? 'link' : 'note',
          external_url: uploadMode === 'link' ? matForm.external_url : undefined,
          content_text: uploadMode === 'note' ? matForm.content_text : undefined,
        });
      }
      setNotice('Learning material added successfully.');
      setMatModal(false);
      setMatForm({ title: '', topic: '', description: '', content_text: '', external_url: '' });
      setFile(null);
      loadCourseDetails(selectedId);
      loadCourses();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteMaterial(m) {
    if (!window.confirm(`Delete "${m.title}"?`)) return;
    try {
      await api.delete(`/courses/materials/${m.id}`);
      setNotice('Material deleted.');
      loadCourseDetails(selectedId);
    } catch (err) {
      setError(err.message);
    }
  }

  const activeCourse = courses.find((c) => c.id === selectedId);

  if (loading) return <Spinner label="Loading courses..." />;

  return (
    <div>
      <PageHeader
        title={isStaff ? 'My Courses & Learning Materials' : 'Enrolled Courses'}
        subtitle={
          isStaff
            ? 'Upload lecture notes (PDF, TXT, MD, or text) to power AI question generation and student study plans.'
            : 'Access notes and study resources exclusively from your enrolled courses.'
        }
        actions={
          isStaff && selectedId && (
            <>
              <button onClick={() => navigate(`/instructor/ai-studio?course=${selectedId}`)} className="btn-accent">
                <Sparkles className="h-4 w-4" /> Generate AI Quiz
              </button>
              <button onClick={() => setMatModal(true)} className="btn-primary">
                <Plus className="h-4 w-4" /> Add Material
              </button>
            </>
          )
        }
      />

      {error && <Alert variant="danger" className="mb-4">{error}</Alert>}
      {notice && <Alert variant="success" className="mb-4">{notice}</Alert>}

      {courses.length === 0 ? (
        <EmptyState
          icon={BookOpen}
          title="No courses available"
          description={isStaff ? 'Ask an administrator to assign a course to you.' : 'You are not enrolled in any courses yet.'}
        />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Course Selector List */}
          <div className="space-y-2.5 lg:col-span-4">
            {courses.map((c) => (
              <button
                key={c.id}
                onClick={() => setSelectedId(c.id)}
                className={`w-full rounded-xl border p-4 text-left transition-all ${
                  c.id === selectedId
                    ? 'border-blue-500 bg-white shadow-soft ring-2 ring-blue-500/10'
                    : 'border-slate-200 bg-white hover:border-slate-300'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="rounded bg-navy-50 px-2 py-0.5 font-mono text-[11px] font-semibold text-navy-800">
                    {c.code}
                  </span>
                  <span className="text-[11px] text-slate-400">{c.semester}</span>
                </div>
                <h3 className="mt-2 text-sm font-bold text-slate-900">{c.title}</h3>
                <p className="mt-1 text-xs text-slate-500">
                  {c.material_count} materials · {c.assessment_count} assessments
                  {isStaff ? ` · ${c.student_count} students` : ''}
                </p>
              </button>
            ))}
          </div>

          {/* Active Course Details */}
          <div className="space-y-5 lg:col-span-8">
            {activeCourse && (
              <div className="card p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <Badge variant="navy">{activeCourse.code}</Badge>
                      <Badge variant="neutral">{activeCourse.category}</Badge>
                    </div>
                    <h2 className="mt-2 text-xl font-bold text-slate-900">{activeCourse.title}</h2>
                    <p className="mt-1 text-xs text-slate-600">{activeCourse.description}</p>
                    <p className="mt-2 text-xs text-slate-400">Instructor: {activeCourse.instructor_name}</p>
                  </div>
                  {!isStaff && (
                    <Link to="/student/assessments" className="btn-primary text-xs">
                      View Assessments <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  )}
                </div>
              </div>
            )}

            {/* Search bar */}
            <div className="flex items-center gap-3">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  className="input-field pl-9"
                  placeholder="Search learning materials by title or topic..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </div>
            </div>

            {/* Materials list */}
            <div className="space-y-3">
              {materials.length === 0 ? (
                <EmptyState
                  icon={FileText}
                  title="No learning materials found"
                  description={isStaff ? 'Add lecture notes or upload a PDF/TXT file to get started.' : 'Your instructor has not uploaded materials for this course yet.'}
                />
              ) : (
                materials.map((m) => (
                  <div key={m.id} className="card p-4">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge variant="primary">{m.topic}</Badge>
                          <Badge variant="neutral" className="uppercase">{m.material_type}</Badge>
                        </div>
                        <h4 className="mt-2 text-sm font-bold text-slate-900">{m.title}</h4>
                        {m.description && <p className="mt-0.5 text-xs text-slate-500">{m.description}</p>}
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        {m.file_name && (
                          <button
                            onClick={() => downloadAuthenticatedFile(`/courses/materials/${m.id}/download`, m.file_name)}
                            className="btn-secondary py-1.5 px-2.5 text-xs"
                          >
                            <Download className="h-3.5 w-3.5" /> File
                          </button>
                        )}
                        {m.external_url && (
                          <a href={m.external_url} target="_blank" rel="noreferrer" className="btn-secondary py-1.5 px-2.5 text-xs">
                            <LinkIcon className="h-3.5 w-3.5" /> Open
                          </a>
                        )}
                        {isStaff && (
                          <button
                            onClick={() => handleDeleteMaterial(m)}
                            className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                            title="Delete material"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        )}
                      </div>
                    </div>
                    {m.content_text && (
                      <div className="mt-3 rounded-lg bg-slate-50 p-3 text-xs leading-relaxed text-slate-700 whitespace-pre-line max-h-40 overflow-y-auto border border-slate-100">
                        {m.content_text}
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>

            {/* Enrolled Roster for Instructor */}
            {isStaff && (
              <div className="card overflow-hidden">
                <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5">
                  <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
                    <Users className="h-4 w-4 text-slate-500" /> Enrolled Students ({students.length})
                  </div>
                </div>
                {students.length === 0 ? (
                  <p className="p-4 text-xs text-slate-500">No students enrolled yet.</p>
                ) : (
                  <div className="grid grid-cols-1 divide-y divide-slate-100 sm:grid-cols-2 sm:divide-y-0">
                    {students.map((s) => (
                      <div key={s.id} className="flex items-center justify-between px-5 py-3 text-xs border-b border-slate-100">
                        <div>
                          <p className="font-semibold text-slate-900">{s.full_name}</p>
                          <p className="text-slate-500">{s.email}</p>
                        </div>
                        <span className="font-mono text-slate-400">{s.roll_number || '—'}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Add Material Modal */}
      <Modal
        open={matModal}
        onClose={() => setMatModal(false)}
        title="Add Learning Material"
        subtitle="Uploaded text and PDF contents can be used directly by the AI Question Studio."
      >
        <div className="mb-4 flex rounded-lg bg-slate-100 p-1">
          {[
            { id: 'note', label: 'Text Note', icon: FileText },
            { id: 'file', label: 'Upload PDF / TXT', icon: Upload },
            { id: 'link', label: 'External Link', icon: LinkIcon },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setUploadMode(tab.id)}
              className={`flex flex-1 items-center justify-center gap-1.5 rounded-md py-1.5 text-xs font-medium transition-all ${
                uploadMode === tab.id ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600'
              }`}
            >
              <tab.icon className="h-3.5 w-3.5" /> {tab.label}
            </button>
          ))}
        </div>

        <form onSubmit={handleAddMaterial} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="label-text">Title</label>
              <input className="input-field" required value={matForm.title} onChange={(e) => setMatForm({ ...matForm, title: e.target.value })} placeholder="Indexing Deep Dive" />
            </div>
            <div>
              <label className="label-text">Topic Tag</label>
              <input className="input-field" required value={matForm.topic} onChange={(e) => setMatForm({ ...matForm, topic: e.target.value })} placeholder="e.g. SQL, Normalization" />
            </div>
          </div>
          <div>
            <label className="label-text">Short Description</label>
            <input className="input-field" value={matForm.description} onChange={(e) => setMatForm({ ...matForm, description: e.target.value })} />
          </div>

          {uploadMode === 'note' && (
            <div>
              <label className="label-text">Lecture Notes Content</label>
              <textarea
                rows={6}
                className="input-field"
                required
                value={matForm.content_text}
                onChange={(e) => setMatForm({ ...matForm, content_text: e.target.value })}
                placeholder="Paste key definitions, concepts, and explanations. The AI generator reads these directly to create questions!"
              />
            </div>
          )}

          {uploadMode === 'file' && (
            <div>
              <label className="label-text">Upload File (.pdf, .txt, .md — max 10 MB)</label>
              <input
                type="file"
                accept=".pdf,.txt,.md"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
                className="block w-full text-xs text-slate-600 file:mr-4 file:rounded-lg file:border-0 file:bg-blue-50 file:px-4 file:py-2 file:text-xs file:font-semibold file:text-blue-700 hover:file:bg-blue-100"
              />
            </div>
          )}

          {uploadMode === 'link' && (
            <div>
              <label className="label-text">External URL</label>
              <input
                type="url"
                className="input-field"
                required
                value={matForm.external_url}
                onChange={(e) => setMatForm({ ...matForm, external_url: e.target.value })}
                placeholder="https://dev.mysql.com/doc/..."
              />
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setMatModal(false)} className="btn-secondary">Cancel</button>
            <button type="submit" disabled={saving} className="btn-primary">
              {saving ? 'Uploading...' : 'Save Material'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
