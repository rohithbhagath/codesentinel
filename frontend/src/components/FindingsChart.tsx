/* ─────────────────────────────────────────────
   FindingsChart – recharts-based visualisation
   ───────────────────────────────────────────── */
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, LineChart, Line, CartesianGrid, Legend,
} from 'recharts'
import type { Stats } from '@/api/types'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Skeleton } from '@/components/ui/Skeleton'

/* Colour mapping */
const SEVERITY_COLORS: Record<string, string> = {
  critical: '#ef4444',
  high:     '#f97316',
  medium:   '#eab308',
  low:      '#22c55e',
  info:     '#38bdf8',
}

const CATEGORY_COLORS = [
  '#0e8de8', '#38bdf8', '#818cf8', '#c084fc', '#e879f9',
  '#f472b6', '#fb7185', '#f97316', '#eab308', '#22c55e',
]

/* Custom tooltip */
function CustomTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null
  return (
    <div className="bg-slate-900/95 border border-slate-700/60 rounded-lg px-3 py-2 shadow-xl text-xs">
      {label && <p className="text-slate-400 mb-1">{label}</p>}
      {payload.map((p: any, i: number) => (
        <p key={i} className="font-medium" style={{ color: p.color ?? p.fill }}>
          {p.name ?? p.dataKey}: {p.value}
        </p>
      ))}
    </div>
  )
}

/* ── Severity distribution bar chart ─────── */
export function SeverityBarChart({ data }: { data: Stats['findings_by_severity'] }) {
  const chartData = data.map((d) => ({
    severity: d.severity.charAt(0).toUpperCase() + d.severity.slice(1),
    count: d.count,
    fill: SEVERITY_COLORS[d.severity] ?? '#64748b',
  }))

  return (
    <ResponsiveContainer width="100%" height={180}>
      <BarChart data={chartData} margin={{ top: 4, right: 8, bottom: 0, left: -20 }}>
        <CartesianGrid strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="severity" tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
        <YAxis tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
        <Tooltip content={<CustomTooltip />} cursor={{ fill: 'rgba(255,255,255,0.03)' }} />
        <Bar dataKey="count" radius={[4, 4, 0, 0]}>
          {chartData.map((entry, i) => (
            <Cell key={i} fill={entry.fill} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

/* ── Category pie chart ───────────────────── */
export function CategoryPieChart({ data }: { data: Stats['findings_by_category'] }) {
  return (
    <ResponsiveContainer width="100%" height={200}>
      <PieChart>
        <Pie
          data={data}
          dataKey="count"
          nameKey="category"
          cx="50%"
          cy="50%"
          outerRadius={75}
          innerRadius={40}
          paddingAngle={3}
        >
          {data.map((_, i) => (
            <Cell key={i} fill={CATEGORY_COLORS[i % CATEGORY_COLORS.length]} />
          ))}
        </Pie>
        <Tooltip content={<CustomTooltip />} />
        <Legend
          formatter={(val) => <span className="text-xs text-slate-400">{val}</span>}
          iconSize={8}
          iconType="circle"
        />
      </PieChart>
    </ResponsiveContainer>
  )
}

/* ── Reviews over time line chart ─────────── */
export function ReviewsTimelineChart({ data }: { data: Stats['reviews_over_time'] }) {
  return (
    <ResponsiveContainer width="100%" height={160}>
      <LineChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: -20 }}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="date" tick={{ fill: '#64748b', fontSize: 10 }} axisLine={false} tickLine={false} />
        <YAxis tick={{ fill: '#64748b', fontSize: 10 }} axisLine={false} tickLine={false} />
        <Tooltip content={<CustomTooltip />} />
        <Line
          type="monotone"
          dataKey="count"
          name="Reviews"
          stroke="#0e8de8"
          strokeWidth={2}
          dot={{ fill: '#0e8de8', r: 3 }}
          activeDot={{ r: 5, fill: '#38bdf8' }}
        />
      </LineChart>
    </ResponsiveContainer>
  )
}

/* ── Combined Stats Cards ─────────────────── */
export function StatsCharts({ stats, loading }: { stats?: Stats; loading?: boolean }) {
  if (loading) {
    return (
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {[...Array(3)].map((_, i) => (
          <Card key={i}>
            <CardHeader><Skeleton className="h-4 w-32" /></CardHeader>
            <CardContent><Skeleton className="h-44 w-full" /></CardContent>
          </Card>
        ))}
      </div>
    )
  }

  if (!stats) return null

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
      <Card>
        <CardHeader><CardTitle>Findings by Severity</CardTitle></CardHeader>
        <CardContent>
          <SeverityBarChart data={stats.findings_by_severity} />
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Findings by Category</CardTitle></CardHeader>
        <CardContent>
          <CategoryPieChart data={stats.findings_by_category} />
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Reviews Over Time</CardTitle></CardHeader>
        <CardContent>
          <ReviewsTimelineChart data={stats.reviews_over_time} />
        </CardContent>
      </Card>
    </div>
  )
}
