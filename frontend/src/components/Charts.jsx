import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

export function TopicMasteryChart({ data = [], dataKey = 'percentage', height = 260 }) {
  if (!data.length) {
    return (
      <div className="flex h-[220px] items-center justify-center text-xs text-slate-400">
        No topic performance data recorded yet.
      </div>
    );
  }
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 10, right: 16, left: -12, bottom: 8 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
        <XAxis
          dataKey="topic"
          tick={{ fill: '#475569', fontSize: 12 }}
          axisLine={{ stroke: '#E2E8F0' }}
          tickLine={false}
        />
        <YAxis
          domain={[0, 100]}
          tickFormatter={(v) => `${v}%`}
          tick={{ fill: '#64748B', fontSize: 11 }}
          axisLine={false}
          tickLine={false}
        />
        <Tooltip
          cursor={{ fill: '#F1F5F9' }}
          contentStyle={{
            borderRadius: '10px',
            border: '1px solid #E2E8F0',
            boxShadow: '0 4px 12px rgba(15,23,42,0.08)',
            fontSize: '12px',
          }}
          formatter={(val) => [`${val}%`, 'Mastery']}
        />
        <ReferenceLine y={50} stroke="#DC2626" strokeDasharray="4 4" label={{ value: '50% target', position: 'insideTopRight', fill: '#DC2626', fontSize: 10 }} />
        <Bar dataKey={dataKey} radius={[6, 6, 0, 0]} maxBarSize={52}>
          {data.map((entry, idx) => {
            const v = Number(entry[dataKey] || 0);
            const fill = v < 50 ? '#E11D48' : v < 75 ? '#D97706' : '#059669';
            return <Cell key={idx} fill={fill} />;
          })}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function ScoreTrendChart({ data = [], height = 240 }) {
  if (!data.length) {
    return (
      <div className="flex h-[220px] items-center justify-center text-xs text-slate-400">
        Complete and receive released results to view your score trend.
      </div>
    );
  }
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top: 10, right: 16, left: -12, bottom: 4 }}>
        <defs>
          <linearGradient id="scoreGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#2563EB" stopOpacity={0.22} />
            <stop offset="95%" stopColor="#2563EB" stopOpacity={0.01} />
          </linearGradient>
        </defs>
        <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
        <XAxis
          dataKey="date"
          tick={{ fill: '#475569', fontSize: 11 }}
          axisLine={{ stroke: '#E2E8F0' }}
          tickLine={false}
        />
        <YAxis
          domain={[0, 100]}
          tickFormatter={(v) => `${v}%`}
          tick={{ fill: '#64748B', fontSize: 11 }}
          axisLine={false}
          tickLine={false}
        />
        <Tooltip
          contentStyle={{
            borderRadius: '10px',
            border: '1px solid #E2E8F0',
            boxShadow: '0 4px 12px rgba(15,23,42,0.08)',
            fontSize: '12px',
          }}
          formatter={(val, _name, props) => [`${val}%`, props?.payload?.full_title || 'Score']}
        />
        <Area
          type="monotone"
          dataKey="percentage"
          stroke="#2563EB"
          strokeWidth={2.5}
          fillOpacity={1}
          fill="url(#scoreGrad)"
          activeDot={{ r: 5 }}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function GradeDistributionChart({ data = [], height = 240 }) {
  const colors = ['#E11D48', '#D97706', '#2563EB', '#059669'];
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 10, right: 12, left: -18, bottom: 4 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
        <XAxis dataKey="range" tick={{ fill: '#475569', fontSize: 12 }} axisLine={{ stroke: '#E2E8F0' }} tickLine={false} />
        <YAxis allowDecimals={false} tick={{ fill: '#64748B', fontSize: 11 }} axisLine={false} tickLine={false} />
        <Tooltip
          cursor={{ fill: '#F1F5F9' }}
          contentStyle={{
            borderRadius: '10px',
            border: '1px solid #E2E8F0',
            fontSize: '12px',
          }}
          formatter={(val) => [val, 'Submissions']}
        />
        <Bar dataKey="count" radius={[6, 6, 0, 0]} maxBarSize={54}>
          {data.map((_entry, idx) => (
            <Cell key={idx} fill={colors[idx % colors.length]} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
