import { useCallback, useEffect, useState } from 'react';
import { Lock, LockOpen, Pencil, Plus, Search, Trash2, UserCheck, UserX } from 'lucide-react';
import { api } from '../../api/client';
import { Alert, Badge, EmptyState, Modal, PageHeader, Spinner } from '../../components/UI';

const ROLE_BADGE = {
  admin: 'navy',
  instructor: 'primary',
  student: 'success',
};

const EMPTY_FORM = {
  full_name: '',
  email: '',
  password: '',
  role: 'student',
  department: 'Computer Science',
  roll_number: '',
};

const DEPARTMENTS = ['Computer Science', 'Information Technology', 'Data Science'];
const ADMIN_DEPARTMENT = 'Admin';
const STAFF_EMAIL_SUFFIX = '@scholarpulse.edu';
const isStaffRole = (role) => role === 'admin' || role === 'instructor';

export default function AdminUsers() {
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('all');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (roleFilter !== 'all') params.set('role', roleFilter);
      if (search.trim()) params.set('search', search.trim());
      const data = await api.get(`/admin/users?${params.toString()}`);
      setUsers(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [roleFilter, search]);

  useEffect(() => {
    const t = setTimeout(load, 200);
    return () => clearTimeout(t);
  }, [load]);

  function openCreate() {
    setEditing(null);
    setForm(EMPTY_FORM);
    setModalOpen(true);
  }

  function openEdit(u) {
    setEditing(u);
    setForm({
      full_name: u.full_name,
      email: u.email,
      password: '',
      role: u.role,
      department: u.role === 'admin' ? ADMIN_DEPARTMENT : u.department || DEPARTMENTS[0],
      roll_number: u.role === 'student' ? u.roll_number || '' : '',
    });
    setModalOpen(true);
  }

  function changeRole(role) {
    setForm((current) => {
      const next = { ...current, role };
      if (role === 'admin') {
        next.department = ADMIN_DEPARTMENT;
        next.roll_number = '';
      } else {
        if (!DEPARTMENTS.includes(next.department)) next.department = DEPARTMENTS[0];
        if (role === 'instructor') next.roll_number = '';
      }
      return next;
    });
  }

  async function handleSave(e) {
    e.preventDefault();
    setError('');
    const payload = { ...form };
    if (isStaffRole(payload.role)) {
      if (!payload.email.trim().toLowerCase().endsWith(STAFF_EMAIL_SUFFIX)) {
        setError(`Instructor and Admin emails must end with ${STAFF_EMAIL_SUFFIX}`);
        return;
      }
      delete payload.roll_number;
    }
    if (payload.role === 'admin') payload.department = ADMIN_DEPARTMENT;
    setSaving(true);
    try {
      if (editing && !payload.password) delete payload.password;
      if (editing) {
        await api.put(`/admin/users/${editing.id}`, payload);
        setNotice(`Updated ${payload.full_name}`);
      } else {
        await api.post('/admin/users', payload);
        setNotice(`Created user ${payload.full_name}`);
      }
      setModalOpen(false);
      load();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function toggleActive(u) {
    try {
      await api.put(`/admin/users/${u.id}`, { is_active: !u.is_active });
      setNotice(`${u.full_name} is now ${!u.is_active ? 'active' : 'deactivated'}`);
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleUnlock(u) {
    try {
      await api.post(`/admin/users/${u.id}/unlock`, {});
      setNotice(`${u.full_name} unlocked. Failed login counter cleared.`);
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDelete(u) {
    if (!window.confirm(`Delete ${u.full_name}? This cannot be undone.`)) return;
    try {
      await api.delete(`/admin/users/${u.id}`);
      setNotice(`Deleted ${u.full_name}`);
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div>
      <PageHeader
        title="User Management"
        subtitle="Create, filter, edit, and manage accounts."
        actions={
          <button onClick={openCreate} className="btn-primary">
            <Plus className="h-4 w-4" /> Add User
          </button>
        }
      />

      {error && <Alert variant="danger" className="mb-4">{error}</Alert>}
      {notice && <Alert variant="success" className="mb-4">{notice}</Alert>}

      <div className="card mb-5 p-4 flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            className="input-field pl-9"
            placeholder="Search by name, email, roll number, or department..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="flex gap-1.5">
          {['all', 'student', 'instructor', 'admin'].map((r) => (
            <button
              key={r}
              onClick={() => setRoleFilter(r)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium capitalize transition-colors ${
                roleFilter === r
                  ? 'bg-navy-800 text-white'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              {r}
            </button>
          ))}
        </div>
      </div>

      <div className="card overflow-hidden">
        {loading ? (
          <Spinner label="Loading users..." />
        ) : users.length === 0 ? (
          <div className="p-6">
            <EmptyState title="No users found" description="Adjust your search or role filter, or add a new account." />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">User</th>
                  <th className="px-5 py-3">Role</th>
                  <th className="px-5 py-3">Department / Roll</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {users.map((u) => (
                  <tr key={u.id} className="hover:bg-slate-50/60">
                    <td className="px-5 py-3.5">
                      <p className="font-semibold text-slate-900">{u.full_name}</p>
                      <p className="text-xs text-slate-500">{u.email}</p>
                    </td>
                    <td className="px-5 py-3.5">
                      <Badge variant={ROLE_BADGE[u.role] || 'neutral'} className="capitalize">
                        {u.role}
                      </Badge>
                    </td>
                    <td className="px-5 py-3.5 text-xs text-slate-600">
                      <p>{u.role === 'admin' ? ADMIN_DEPARTMENT : u.department || '—'}</p>
                      {u.role === 'student' && u.roll_number && (
                        <p className="font-mono text-slate-400">{u.roll_number}</p>
                      )}
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="flex flex-col items-start gap-1">
                        <Badge variant={u.is_active ? 'success' : 'danger'}>
                          {u.is_active ? 'Active' : 'Inactive'}
                        </Badge>
                        {u.is_locked && (
                          <Badge variant="warning">
                            <Lock className="h-3 w-3" /> Locked
                          </Badge>
                        )}
                      </div>
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="flex justify-end gap-1">
                        {u.is_locked && (
                          <button
                            onClick={() => handleUnlock(u)}
                            className="rounded-lg p-1.5 text-amber-600 hover:bg-amber-50"
                            title="Unlock account"
                          >
                            <LockOpen className="h-4 w-4" />
                          </button>
                        )}
                        <button
                          onClick={() => openEdit(u)}
                          className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
                          title="Edit user"
                        >
                          <Pencil className="h-4 w-4" />
                        </button>
                        <button
                          onClick={() => toggleActive(u)}
                          className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-amber-700"
                          title={u.is_active ? 'Deactivate' : 'Activate'}
                        >
                          {u.is_active ? <UserX className="h-4 w-4" /> : <UserCheck className="h-4 w-4" />}
                        </button>
                        <button
                          onClick={() => handleDelete(u)}
                          className="rounded-lg p-1.5 text-slate-500 hover:bg-rose-50 hover:text-rose-600"
                          title="Delete user"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? 'Edit User Account' : 'Create New User'}
        subtitle="Manage account details."
      >
        <form onSubmit={handleSave} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="label-text">Full Name</label>
              <input
                className="input-field"
                required
                value={form.full_name}
                onChange={(e) => setForm({ ...form, full_name: e.target.value })}
              />
            </div>
            <div>
              <label className="label-text">Role</label>
              <select
                className="input-field"
                value={form.role}
                onChange={(e) => changeRole(e.target.value)}
              >
                <option value="student">Student</option>
                <option value="instructor">Instructor</option>
                <option value="admin">Admin</option>
              </select>
            </div>
          </div>

          <div>
            <label className="label-text">Email Address</label>
            <input
              type="email"
              className="input-field"
              required
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              placeholder={isStaffRole(form.role) ? 'name@scholarpulse.edu' : 'name@gmail.com'}
            />
            <p className="mt-1 text-[11px] text-slate-500">
              {isStaffRole(form.role)
                ? 'Instructor and Admin emails must end with @scholarpulse.edu.'
                : 'Students can use any personal email.'}
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="label-text">Department</label>
              <select
                className="input-field"
                value={form.department}
                onChange={(e) => setForm({ ...form, department: e.target.value })}
                disabled={form.role === 'admin'}
              >
                {(form.role === 'admin' ? [ADMIN_DEPARTMENT] : DEPARTMENTS).map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>
            </div>
            {form.role === 'student' && (
              <div>
                <label className="label-text">Roll Number (Optional)</label>
                <input
                  className="input-field"
                  value={form.roll_number}
                  onChange={(e) => setForm({ ...form, roll_number: e.target.value })}
                  placeholder="cs04"
                />
              </div>
            )}
          </div>

          <div>
            <label className="label-text">
              {editing ? 'New Password (leave blank to keep current)' : 'Password'}
            </label>
            <input
              type="password"
              className="input-field"
              required={!editing}
              minLength={8}
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              placeholder="At least 8 characters with upper, lower, number, symbol"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className="btn-secondary">
              Cancel
            </button>
            <button type="submit" disabled={saving} className="btn-primary">
              {saving ? 'Saving...' : editing ? 'Save Changes' : 'Create User'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
