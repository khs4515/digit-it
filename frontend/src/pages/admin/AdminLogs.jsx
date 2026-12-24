import { useCallback, useEffect, useState } from 'react';
import { AlertCircle, AlertTriangle, Info, RefreshCw, ScrollText, Search, Trash2 } from 'lucide-react';
import { api } from '../../api/client';
import { Alert, Badge, EmptyState, PageHeader, Spinner, StatCard } from '../../components/UI';

const LEVEL_BADGE = {
  INFO: 'primary',
  WARNING: 'warning',
  ERROR: 'danger',
  CRITICAL: 'danger',
};

function formatBytes(bytes) {
  const n = Number(bytes) || 0;
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(2)} MB`;
}

export default function AdminLogs() {
  const [entries, setEntries] = useState([]);
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [level, setLevel] = useState('ALL');
  const [search, setSearch] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const params = new URLSearchParams({ limit: '200' });
      if (level !== 'ALL') params.set('level', level);
      if (search.trim()) params.set('search', search.trim());
      const [logs, statsData] = await Promise.all([
        api.get(`/admin/system/logs?${params.toString()}`),
        api.get('/admin/system/logs/stats'),
      ]);
      setEntries(logs.entries || []);
      setStats(statsData);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [level, search]);

  useEffect(() => {
    const timer = setTimeout(load, 250);
    return () => clearTimeout(timer);
  }, [load]);

  async function handlePurge() {
    if (!window.confirm('Delete rotated log files older than the retention window?')) return;
    setNotice('');
    setError('');
    try {
      const result = await api.post('/admin/system/logs/purge', {});
      setNotice(
        `Log cleanup complete. Deleted ${result.deleted_files} old file(s). Retention: ${result.retention_days} day(s).`
      );
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  const counts = entries.reduce(
    (acc, entry) => {
      if (entry.level === 'INFO') acc.info += 1;
      if (entry.level === 'WARNING') acc.warning += 1;
      if (entry.level === 'ERROR' || entry.level === 'CRITICAL') acc.error += 1;
      return acc;
    },
    { info: 0, warning: 0, error: 0 }
  );

  return (
    <div>
      <PageHeader
        title="System Logs & Monitoring"
        subtitle="Review INFO, WARNING, and ERROR events. Old log files are removed automatically after the retention window."
        actions={
          <>
            <button onClick={load} className="btn-secondary" disabled={loading}>
              <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} /> Refresh
            </button>
            <button onClick={handlePurge} className="btn-secondary">
              <Trash2 className="h-4 w-4" /> Purge old logs
            </button>
          </>
        }
      />

      {error && <Alert variant="danger" className="mb-4">{error}</Alert>}
      {notice && <Alert variant="success" className="mb-4">{notice}</Alert>}

      <div className="mb-5 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Shown INFO" value={counts.info} icon={Info} tone="primary" sub="Displayed entries" />
        <StatCard label="Shown WARNING" value={counts.warning} icon={AlertTriangle} tone="warning" sub="Displayed entries" />
        <StatCard label="Shown ERROR" value={counts.error} icon={AlertCircle} tone="danger" sub="Displayed entries" />
        <StatCard
          label="Log storage"
          value={stats ? formatBytes(stats.total_size_bytes) : '—'}
          icon={ScrollText}
          sub={stats ? `${stats.file_count} file(s) · auto-purge after ${stats.retention_days} day(s)` : ''}
        />
      </div>

      <div className="card mb-5 flex flex-col gap-3 p-4 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            className="input-field pl-9"
            placeholder="Search log messages (for example: login, lock, attempt)..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="flex gap-1.5">
          {['ALL', 'INFO', 'WARNING', 'ERROR'].map((item) => (
            <button
              key={item}
              onClick={() => setLevel(item)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                level === item
                  ? 'bg-navy-800 text-white'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              {item === 'ALL' ? 'All' : item.charAt(0) + item.slice(1).toLowerCase()}
            </button>
          ))}
        </div>
      </div>

      <div className="card overflow-hidden">
        {loading ? (
          <Spinner label="Loading system logs..." />
        ) : entries.length === 0 ? (
          <div className="p-6">
            <EmptyState
              title="No log entries found"
              description="Try another level or search term. New events appear here as the application is used."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Timestamp (UTC)</th>
                  <th className="px-5 py-3">Level</th>
                  <th className="px-5 py-3">Source</th>
                  <th className="px-5 py-3">Message</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {entries.map((entry, index) => (
                  <tr key={`${entry.timestamp}-${index}`} className="hover:bg-slate-50/60">
                    <td className="whitespace-nowrap px-5 py-3 font-mono text-[11px] text-slate-500">
                      {entry.timestamp}
                    </td>
                    <td className="px-5 py-3">
                      <Badge variant={LEVEL_BADGE[entry.level] || 'neutral'}>{entry.level}</Badge>
                    </td>
                    <td className="whitespace-nowrap px-5 py-3 text-xs text-slate-500">{entry.logger}</td>
                    <td className="px-5 py-3 font-mono text-xs text-slate-700 break-words">{entry.message}</td>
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
