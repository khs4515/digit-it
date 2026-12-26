import { useCallback, useEffect, useState } from 'react';
import { BookOpen, Pencil, Plus, Search, Trash2, UserPlus, Users } from 'lucide-react';
import { api } from '../../api/client';
import { Alert, Badge, EmptyState, Modal, PageHeader, Spinner } from '../../components/UI';

const EMPTY_COURSE = {
  code: '',
  title: '',
  description: '',
  category: 'Core CS',
  semester: 'Fall 2026',
  instructor_id: '',
};

const DEPARTMENT_PREFIXES = {
  CS: 'Computer Science',
  IT: 'Information Technology',
  DS: 'Data Science',
};

function courseDepartment(course, instructors) {
  if (!course) return null;
  const prefix = (course.code || '').trim().toUpperCase().slice(0, 2);
  if (DEPARTMENT_PREFIXES[prefix]) return DEPARTMENT_PREFIXES[prefix];
  const inst = instructors.find((i) => i.id === course.instructor_id);
  return inst && Object.values(DEPARTMENT_PREFIXES).includes(inst.department) ? inst.department : null;
}

function studentMatchesCourse(student, course, instructors) {
  const dept = courseDepartment(course, instructors);
  if (!dept || !student.department) return true;
  return student.department === dept;
}

export default function AdminCourses() {
  const [courses, setCourses] = useState([]);
  const [instructors, setInstructors] = useState([]);
  const [students, setStudents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const [courseModal, setCourseModal] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY_COURSE);

  const [enrollModal, setEnrollModal] = useState(false);
  const [activeCourse, setActiveCourse] = useState(null);
  const [enrolledList, setEnrolledList] = useState([]);
  const [selectedStudentId, setSelectedStudentId] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [cData, instData, stuData] = await Promise.all([
        api.get(`/courses${search.trim() ? `?search=${encodeURIComponent(search.trim())}` : ''}`),
        api.get('/admin/users?role=instructor'),
        api.get('/admin/users?role=student'),
      ]);
      setCourses(cData);
      setInstructors(instData);
      setStudents(stuData);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [search]);

  useEffect(() => {
    const t = setTimeout(load, 200);
    return () => clearTimeout(t);
  }, [load]);

  function openCreate() {
    setEditing(null);
    setForm({ ...EMPTY_COURSE, instructor_id: instructors[0]?.id || '' });
    setCourseModal(true);
  }

  function openEdit(c) {
    setEditing(c);
    setForm({
      code: c.code,
      title: c.title,
      description: c.description || '',
      category: c.category,
      semester: c.semester || '',
      instructor_id: c.instructor_id,
    });
    setCourseModal(true);
  }

  async function saveCourse(e) {
    e.preventDefault();
    setError('');
    try {
      const payload = { ...form, instructor_id: Number(form.instructor_id) };
      if (editing) {
        await api.put(`/courses/${editing.id}`, payload);
        setNotice(`Updated course ${payload.code}`);
      } else {
        await api.post('/courses', payload);
        setNotice(`Created course ${payload.code}`);
      }
      setCourseModal(false);
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function deleteCourse(c) {
    if (!window.confirm(`Delete course ${c.code} (${c.title}) and all linked materials/assessments?`)) return;
    try {
      await api.delete(`/courses/${c.id}`);
      setNotice(`Deleted ${c.code}`);
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function openEnrollments(c) {
    setActiveCourse(c);
    setEnrollModal(true);
    try {
      const list = await api.get(`/courses/${c.id}/students`);
      setEnrolledList(list);
      const unenrolled = students.find(
        (s) => !list.some((e) => e.id === s.id) && studentMatchesCourse(s, c, instructors)
      );
      setSelectedStudentId(unenrolled?.id || '');
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleEnroll() {
    if (!selectedStudentId || !activeCourse) return;
    try {
      await api.post(`/courses/${activeCourse.id}/enroll`, { student_id: Number(selectedStudentId) });
      const list = await api.get(`/courses/${activeCourse.id}/students`);
      setEnrolledList(list);
      const next = students.find(
        (s) => !list.some((e) => e.id === s.id) && studentMatchesCourse(s, activeCourse, instructors)
      );
      setSelectedStudentId(next?.id || '');
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleUnenroll(studentId) {
    try {
      await api.delete(`/courses/${activeCourse.id}/enroll/${studentId}`);
      const list = await api.get(`/courses/${activeCourse.id}/students`);
      setEnrolledList(list);
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  const availableToEnroll = students.filter(
    (s) => !enrolledList.some((e) => e.id === s.id) && studentMatchesCourse(s, activeCourse, instructors)
  );

  return (
    <div>
      <PageHeader
        title="Courses & Enrollments"
        subtitle="Assign instructors and manage student access."
        actions={
          <button onClick={openCreate} className="btn-primary">
            <Plus className="h-4 w-4" /> New Course
          </button>
        }
      />

      {error && <Alert variant="danger" className="mb-4">{error}</Alert>}
      {notice && <Alert variant="success" className="mb-4">{notice}</Alert>}

      <div className="card mb-5 p-4">
        <div className="relative max-w-md">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            className="input-field pl-9"
            placeholder="Search courses by code, title, or category..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>

      {loading ? (
        <Spinner label="Loading courses..." />
      ) : courses.length === 0 ? (
        <EmptyState icon={BookOpen} title="No courses yet" description="Create a course and assign an instructor to get started." />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {courses.map((c) => (
            <div key={c.id} className="card p-5 flex flex-col justify-between gap-4 hover:shadow-soft transition-shadow">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="rounded bg-navy-50 px-2 py-0.5 font-mono text-xs font-semibold text-navy-800">
                        {c.code}
                      </span>
                      <Badge variant="neutral">{c.category}</Badge>
                    </div>
                    <h3 className="mt-2 text-lg font-bold text-slate-900">{c.title}</h3>
                  </div>
                  <div className="flex gap-1">
                    <button onClick={() => openEdit(c)} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-900">
                      <Pencil className="h-4 w-4" />
                    </button>
                    <button onClick={() => deleteCourse(c)} className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600">
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-slate-600 line-clamp-2">
                  {c.description || 'No description provided.'}
                </p>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3.5 text-xs">
                <div className="text-slate-500">
                  <span className="font-medium text-slate-800">{c.instructor_name}</span> · {c.material_count} notes · {c.assessment_count} exams
                </div>
                <button onClick={() => openEnrollments(c)} className="btn-secondary py-1.5 px-3 text-xs">
                  <Users className="h-3.5 w-3.5" /> Enrollments ({c.student_count})
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Course Modal */}
      <Modal
        open={courseModal}
        onClose={() => setCourseModal(false)}
        title={editing ? 'Edit Course' : 'Create New Course'}
      >
        <form onSubmit={saveCourse} className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label-text">Course Code</label>
              <input className="input-field font-mono" required value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} placeholder="CS401" />
            </div>
            <div>
              <label className="label-text">Semester</label>
              <input className="input-field" value={form.semester} onChange={(e) => setForm({ ...form, semester: e.target.value })} placeholder="Fall 2026" />
            </div>
          </div>
          <div>
            <label className="label-text">Course Title</label>
            <input className="input-field" required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Cloud Architecture & DevOps" />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label-text">Category</label>
              <input className="input-field" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} />
            </div>
            <div>
              <label className="label-text">Assigned Instructor</label>
              <select className="input-field" required value={form.instructor_id} onChange={(e) => setForm({ ...form, instructor_id: e.target.value })}>
                <option value="">Select instructor</option>
                {instructors.map((i) => (
                  <option key={i.id} value={i.id}>{i.full_name}</option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <label className="label-text">Description</label>
            <textarea rows={3} className="input-field" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setCourseModal(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">{editing ? 'Save Changes' : 'Create Course'}</button>
          </div>
        </form>
      </Modal>

      {/* Enrollments Modal */}
      <Modal
        open={enrollModal}
        onClose={() => setEnrollModal(false)}
        title={`Enrollments — ${activeCourse?.code || ''}`}
        subtitle="Only enrolled students from the course department can see this course."
      >
        <div className="flex gap-2 mb-5">
          <select
            className="input-field flex-1"
            value={selectedStudentId}
            onChange={(e) => setSelectedStudentId(e.target.value)}
            disabled={availableToEnroll.length === 0}
          >
            {availableToEnroll.length === 0 ? (
              <option value="">No students from this department available</option>
            ) : (
              availableToEnroll.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.full_name} ({s.roll_number || s.email})
                </option>
              ))
            )}
          </select>
          <button
            onClick={handleEnroll}
            disabled={!selectedStudentId}
            className="btn-accent shrink-0"
          >
            <UserPlus className="h-4 w-4" /> Enroll
          </button>
        </div>

        <div className="divide-y divide-slate-100 rounded-xl border border-slate-200">
          {enrolledList.length === 0 ? (
            <p className="p-4 text-center text-xs text-slate-500">No students enrolled yet.</p>
          ) : (
            enrolledList.map((s) => (
              <div key={s.id} className="flex items-center justify-between px-4 py-3 text-sm">
                <div>
                  <p className="font-medium text-slate-900">{s.full_name}</p>
                  <p className="text-xs text-slate-500">{s.email} {s.roll_number ? `· ${s.roll_number}` : ''}</p>
                </div>
                <button onClick={() => handleUnenroll(s.id)} className="text-xs font-medium text-rose-600 hover:text-rose-700">
                  Remove
                </button>
              </div>
            ))
          )}
        </div>
      </Modal>
    </div>
  );
}
