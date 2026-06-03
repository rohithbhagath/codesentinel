/* ─────────────────────────────────────────────
   Analytics page – comprehensive charts & KPIs
   ───────────────────────────────────────────── */
import { useEffect, useState } from 'react'
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, LineChart, Line, CartesianGrid,
  RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis, Radar,
  AreaChart, Area,
} from 'recharts'
import { TopBar } from '@/components/layout/TopBar'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Skeleton } from '@/components/ui/Skeleton'
import { statsApi } from '@/api'
import type { Stats } from '@/api/types'
import { TrendingUp, TrendingDown, Minus } from 'lucide-react'
import { cn } from '@/lib/utils'

/* ── Mock stats ──────────────────────────────── */
const MOCK_STATS: Stats = {
  total_reviews: 142,
  completed_reviews: 128,
  failed_reviews: 3,
  average_findings_per_review: 4.7,
  findings_by_severity: [
    { severity: 'critical', count: 18 },
    { severity: 'high',     count: 47 },
    { severity: 'medium',   count: 98 },
    { severity: 'low',      count: 134 },
    { severity: 'info',     count: 62 },
  ],
  findings_by_category: [
    { category: 'Security',      count: 52 },
    { category: 'Bug',           count: 44 },
    { category: 'Performance',   count: 38 },
    { category: 'Code Quality',  count: 71 },
    { category: 'Tests',         count: 29 },
    { category: 'Architecture',  count: 17 },
    { category: 'Docs',          count: 8 },
  ],
  reviews_over_time: [
    { date: 'May 27', count: 8 },
    { date: 'May 28', count: 12 },
    { date: 'May 29', count: 9 },
    { date: 'May 30', count: 15 },
    { date: 'May 31', count: 11 },
    { date: 'Jun 01', count: 18 },
    { date: 'Jun 02', count: 14 },
  ],
}

const VERDICT_DATA = [
  { name: 'Approved',           value: 62, color: '#22c55e' },
  { name: 'Changes Requested',  value: 51, color: '#f97316' },
  { name: 'Needs Review',       value: 15, color: '#94a3b8' },
]

const AGENT_PERF_DATA = [
  { agent: 'Security',     findings: 65, confidence: 94 },
  { agent: 'Bug Detector', findings: 52, confidence: 88 },
  { agent: 'Performance',  findings: 38, confidence: 82 },
  { agent: 'Code Quality', findings: 71, confidence: 91 },
  { agent: 'Tests',        findings: 29, confidence: 76 },
  { agent: 'Architecture', findings: 17, confidence: 85 },
  { agent: 'Docs',         findings: 8,  confidence: 97 },
]

const RADAR_DATA = [
  { subject: 'Security',     A: 85, fullMark: 100 },
  { subject: 'Bugs',         A: 72, fullMark: 100 },
  { subject: 'Performance',  A: 63, fullMark: 100 },
  { subject: 'Quality',      A: 91, fullMark: 100 },
  { subject: 'Tests',        A: 58, fullMark: 100 },
  { subject: 'Docs',         A: 44, fullMark: 100 },
]

const FALSE_POSITIVE_TREND = [
  { date: 'May 27', rate: 8.2 },
  { date: 'May 28', rate: 7.5 },
  { date: 'May 29', rate: 9.1 },
  { date: 'May 30', rate: 6.8 },
  { date: 'May 31', rate: 5.4 },
  { date: 'Jun 01', rate: 4.9 },
  { date: 'Jun 02', rate: 4.2 },
]

const SEV_COLORS: Record<string, string> = {
  critical: '#ef4444',
  high:     '#f97316',
  medium:   '#eab308',
  low:      '#22c55e',
  info:     '#38bdf8',
}

const CAT_COLORS = [
  '#0e8de8','#38bdf8','#818cf8','#c084fc','#e879f9','#fb7185','#f97316',
]

function CustomTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null
  return (
    <div className="bg-slate-900/95 border border-slate-700/60 rounded-lg px-3 py-2 shadow-xl text-xs">
      {label && <p className="text-slate-400 mb-1">{label}</p>}
      {payload.map((p: any, i: number) => (
        <p key={i} className="font-medium" style={{ color: p.color ?? p.fill }}>
          {p.name ?? p.dataKey}: {typeof p.value === 'number' && p.value % 1 !== 0 ? p.value.toFixed(1) : p.value}{p.name === 'FP Rate' ? '%' : ''}
        </p>
      ))}
    </div>
  )
}

function KpiCard({
  label,
  value,
  sub,
  trend,
}: {
  label: string
  value: string | number
  sub?: string
  trend?: 'up' | 'down' | 'flat'
}) {
  const TrendIcon = trend === 'up' ? TrendingUp : trend === 'down' ? TrendingDown : Minus
  const trendColor = trend === 'up' ? 'text-green-400' : trend === 'down' ? 'text-red-400' : 'text-slate-500'
  return (
    <div className="metric-card">
      <div className="flex items-start justify-between">
        <p className="text-xs text-slate-500">{label}</p>
        {trend && <TrendIcon className={cn('w-4 h-4', trendColor)} />}
      </div>
      <p className="text-2xl font-bold text-slate-100">{value}</p>
      {sub && <p className="text-xs text-slate-600">{sub}</p>}
    </div>
  )
}

export default function Analytics() {
  const [stats, setStats] = useState<Stats>(MOCK_STATS)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    ;(async () => {
      setLoading(true)
      try {
        const { data } = await statsApi.get()
        setStats(data)
      } catch { /* keep mock */ }
      finally { setLoading(false) }
    })()
  }, [])

  const successRate = Math.round((stats.completed_reviews / Math.max(stats.total_reviews, 1)) * 100)
  const fpRate = 4.2

  return (
    <div>
      <TopBar title="Analytics" subtitle="Finding trends, agent performance, and review quality metrics" />

      <div className="p-6 space-y-6">
        {/* KPI row */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <KpiCard label="Total Reviews"        value={stats.total_reviews}             trend="up" />
          <KpiCard label="Success Rate"         value={`${successRate}%`}               trend="up"   sub="completed / total" />
          <KpiCard label="Avg. Findings / PR"   value={stats.average_findings_per_review.toFixed(1)} trend="down" />
          <KpiCard label="False Positive Rate"  value={`${fpRate}%`}                    trend="down" sub="↓ improving" />
        </div>

        {/* Row 1: timeline + severity */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {/* Reviews area chart */}
          <Card>
            <CardHeader><CardTitle>Reviews Over Time</CardTitle></CardHeader>
            <CardContent>
              {loading ? <Skeleton className="h-44 w-full" /> : (
                <ResponsiveContainer width="100%" height={180}>
                  <AreaChart data={stats.reviews_over_time} margin={{ top: 4, right: 8, bottom: 0, left: -20 }}>
                    <defs>
                      <linearGradient id="reviewGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%"  stopColor="#0e8de8" stopOpacity={0.3} />
                        <stop offset="95%" stopColor="#0e8de8" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="date" tick={{ fill: '#64748b', fontSize: 10 }} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fill: '#64748b', fontSize: 10 }} axisLine={false} tickLine={false} />
                    <Tooltip content={<CustomTooltip />} />
                    <Area
                      type="monotone"
                      dataKey="count"
                      name="Reviews"
                      stroke="#0e8de8"
                      strokeWidth={2}
                      fill="url(#reviewGrad)"
                    />
                  </AreaChart>
                </ResponsiveContainer>
              )}
            </CardContent>
          </Card>

          {/* Severity bar chart */}
          <Card>
            <CardHeader><CardTitle>Findings by Severity</CardTitle></CardHeader>
            <CardContent>
              {loading ? <Skeleton className="h-44 w-full" /> : (
                <ResponsiveContainer width="100%" height={180}>
                  <BarChart
                    data={stats.findings_by_severity.map((d) => ({
                      ...d,
                      label: d.severity.charAt(0).toUpperCase() + d.severity.slice(1),
                      fill: SEV_COLORS[d.severity] ?? '#64748b',
                    }))}
                    margin={{ top: 4, right: 8, bottom: 0, left: -20 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="label" tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
                    <Tooltip content={<CustomTooltip />} cursor={{ fill: 'rgba(255,255,255,0.03)' }} />
                    <Bar dataKey="count" name="Findings" radius={[4, 4, 0, 0]}>
                      {stats.findings_by_severity.map((entry, i) => (
                        <Cell key={i} fill={SEV_COLORS[entry.severity] ?? '#64748b'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Row 2: pie + radar + FP rate */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {/* Verdict distribution */}
          <Card>
            <CardHeader><CardTitle>Verdict Distribution</CardTitle></CardHeader>
            <CardContent>
              <ResponsiveContainer width="100%" height={200}>
                <PieChart>
                  <Pie
                    data={VERDICT_DATA}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    outerRadius={70}
                    innerRadius={35}
                    paddingAngle={4}
                  >
                    {VERDICT_DATA.map((d, i) => <Cell key={i} fill={d.color} />)}
                  </Pie>
                  <Tooltip content={<CustomTooltip />} />
                </PieChart>
              </ResponsiveContainer>
              <div className="space-y-1.5 mt-2">
                {VERDICT_DATA.map((d) => (
                  <div key={d.name} className="flex items-center justify-between text-xs">
                    <div className="flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full" style={{ background: d.color }} />
                      <span className="text-slate-400">{d.name}</span>
                    </div>
                    <span className="text-slate-300 font-medium">{d.value}</span>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>

          {/* Coverage radar */}
          <Card>
            <CardHeader><CardTitle>Coverage Radar</CardTitle></CardHeader>
            <CardContent>
              <ResponsiveContainer width="100%" height={220}>
                <RadarChart data={RADAR_DATA}>
                  <PolarGrid stroke="rgba(51,65,85,0.5)" />
                  <PolarAngleAxis dataKey="subject" tick={{ fill: '#64748b', fontSize: 10 }} />
                  <PolarRadiusAxis angle={30} domain={[0, 100]} tick={{ fill: '#475569', fontSize: 9 }} />
                  <Radar
                    name="Score"
                    dataKey="A"
                    stroke="#0e8de8"
                    fill="#0e8de8"
                    fillOpacity={0.2}
                  />
                  <Tooltip content={<CustomTooltip />} />
                </RadarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>

          {/* FP rate trend */}
          <Card>
            <CardHeader><CardTitle>False Positive Rate Trend</CardTitle></CardHeader>
            <CardContent>
              <ResponsiveContainer width="100%" height={160}>
                <LineChart data={FALSE_POSITIVE_TREND} margin={{ top: 4, right: 8, bottom: 0, left: -20 }}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="date" tick={{ fill: '#64748b', fontSize: 10 }} axisLine={false} tickLine={false} />
                  <YAxis
                    tick={{ fill: '#64748b', fontSize: 10 }}
                    axisLine={false}
                    tickLine={false}
                    tickFormatter={(v) => `${v}%`}
                  />
                  <Tooltip content={<CustomTooltip />} />
                  <Line
                    type="monotone"
                    dataKey="rate"
                    name="FP Rate"
                    stroke="#22c55e"
                    strokeWidth={2}
                    dot={{ fill: '#22c55e', r: 3 }}
                  />
                </LineChart>
              </ResponsiveContainer>
              <p className="text-xs text-green-400/80 mt-2 text-center">↓ FP rate improving over time</p>
            </CardContent>
          </Card>
        </div>

        {/* Agent performance table */}
        <Card>
          <CardHeader><CardTitle>Agent Performance</CardTitle></CardHeader>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-slate-800/60">
                    {['Agent', 'Findings', 'Avg. Confidence', 'Performance'].map((h) => (
                      <th key={h} className="px-5 py-3 text-left text-xs font-medium text-slate-500 uppercase tracking-wider">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/40">
                  {AGENT_PERF_DATA.map((agent) => (
                    <tr key={agent.agent} className="hover:bg-slate-800/20 transition-colors">
                      <td className="px-5 py-3 text-slate-200 font-medium">{agent.agent}Agent</td>
                      <td className="px-5 py-3 text-slate-400">{agent.findings}</td>
                      <td className="px-5 py-3 text-slate-400">{agent.confidence}%</td>
                      <td className="px-5 py-3">
                        <div className="flex items-center gap-2">
                          <div className="flex-1 bg-slate-800 rounded-full h-1.5 max-w-24">
                            <div
                              className="h-full rounded-full bg-gradient-to-r from-brand-600 to-brand-400"
                              style={{ width: `${agent.confidence}%` }}
                            />
                          </div>
                          <span className="text-xs text-slate-500">{agent.confidence}%</span>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>

        {/* Category breakdown */}
        <Card>
          <CardHeader><CardTitle>Findings by Category</CardTitle></CardHeader>
          <CardContent>
            {loading ? <Skeleton className="h-48 w-full" /> : (
              <ResponsiveContainer width="100%" height={200}>
                <BarChart
                  data={stats.findings_by_category}
                  layout="vertical"
                  margin={{ top: 4, right: 8, bottom: 0, left: 60 }}
                >
                  <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                  <XAxis type="number" tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
                  <YAxis
                    type="category"
                    dataKey="category"
                    tick={{ fill: '#94a3b8', fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                    width={60}
                  />
                  <Tooltip content={<CustomTooltip />} cursor={{ fill: 'rgba(255,255,255,0.03)' }} />
                  <Bar dataKey="count" name="Findings" radius={[0, 4, 4, 0]}>
                    {stats.findings_by_category.map((_, i) => (
                      <Cell key={i} fill={CAT_COLORS[i % CAT_COLORS.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
