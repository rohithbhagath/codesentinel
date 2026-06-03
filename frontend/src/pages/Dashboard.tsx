/* ─────────────────────────────────────────────
   Dashboard page
   ───────────────────────────────────────────── */
import { useEffect, useState } from 'react'
import {
  GitPullRequest, ShieldCheck, AlertTriangle, TrendingUp,
  Cpu, ArrowRight, RefreshCw,
} from 'lucide-react'
import { TopBar } from '@/components/layout/TopBar'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Skeleton } from '@/components/ui/Skeleton'
import { QueueMonitor } from '@/components/QueueMonitor'
import { ReviewCard } from '@/components/ReviewCard'
import { StatsCharts } from '@/components/FindingsChart'
import { Button } from '@/components/ui/Button'
import { reviewsApi, statsApi } from '@/api'
import { toast } from 'sonner'
import { Link } from 'react-router-dom'
import type { ReviewJob, Stats } from '@/api/types'
import { cn } from '@/lib/utils'

// Mock stats for demo mode when backend is unreachable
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

const MOCK_JOBS: ReviewJob[] = [
  {
    id: 'a1b2c3d4-0001',
    pr_id: 'pr-gh-001',
    status: 'completed',
    verdict: 'changes_requested',
    summary: 'Found SQL injection vulnerability in user authentication module and hardcoded JWT secret.',
    complexity_score: 4,
    review_depth: 'deep',
    created_at: new Date(Date.now() - 3_600_000).toISOString(),
    findings: [
      { id: 'f1', severity: 'critical', category: 'Security', title: 'SQL Injection', description: '', file_path: 'auth.py', line_start: 12, agent_name: 'SecurityAuditAgent', confidence: 0.97, is_false_positive: false, created_at: new Date().toISOString() },
      { id: 'f2', severity: 'high',     category: 'Security', title: 'Hardcoded Secret', description: '', file_path: 'config.py', line_start: 5,  agent_name: 'SecurityAuditAgent', confidence: 0.99, is_false_positive: false, created_at: new Date().toISOString() },
    ],
  },
  {
    id: 'a1b2c3d4-0002',
    pr_id: 'pr-gh-002',
    status: 'running',
    verdict: undefined,
    summary: undefined,
    complexity_score: 2,
    review_depth: 'standard',
    created_at: new Date(Date.now() - 300_000).toISOString(),
    findings: [],
  },
  {
    id: 'a1b2c3d4-0003',
    pr_id: 'pr-gl-001',
    status: 'completed',
    verdict: 'approved',
    summary: 'Minor code quality suggestions. No security issues found.',
    complexity_score: 1,
    review_depth: 'shallow',
    created_at: new Date(Date.now() - 7_200_000).toISOString(),
    findings: [
      { id: 'f3', severity: 'low',  category: 'Code Quality', title: 'Missing docstring', description: '', file_path: 'utils.py', line_start: 33, agent_name: 'CodeQualityAgent', confidence: 0.82, is_false_positive: false, created_at: new Date().toISOString() },
    ],
  },
]

function MetricCard({
  icon: Icon,
  label,
  value,
  sub,
  iconColor,
}: {
  icon: typeof Cpu
  label: string
  value: string | number
  sub?: string
  iconColor: string
}) {
  return (
    <div className="metric-card">
      <div className={cn('w-8 h-8 rounded-lg flex items-center justify-center', iconColor)}>
        <Icon className="w-4 h-4" />
      </div>
      <div>
        <p className="text-2xl font-bold text-slate-100">{value}</p>
        <p className="text-xs text-slate-500 mt-0.5">{label}</p>
        {sub && <p className="text-xs text-slate-600">{sub}</p>}
      </div>
    </div>
  )
}

export default function Dashboard() {
  const [stats, setStats] = useState<Stats>(MOCK_STATS)
  const [jobs, setJobs] = useState<ReviewJob[]>(MOCK_JOBS)
  const [loading, setLoading] = useState(false)
  const [reReviewId, setReReviewId] = useState<string | null>(null)

  useEffect(() => {
    ;(async () => {
      setLoading(true)
      try {
        const [statsRes, jobsRes] = await Promise.all([
          statsApi.get(),
          reviewsApi.list(1, 6),
        ])
        setStats(statsRes.data)
        setJobs(jobsRes.data.items)
      } catch {
        // keep mock data – demo mode
      } finally {
        setLoading(false)
      }
    })()
  }, [])

  const handleReReview = async (id: string) => {
    setReReviewId(id)
    try {
      await reviewsApi.reReview(id)
      toast.success('Re-review queued')
    } catch {
      toast.error('Failed to queue re-review')
    } finally {
      setReReviewId(null)
    }
  }

  return (
    <div>
      <TopBar title="Dashboard" subtitle="Agentic Code Review Overview" />

      <div className="p-6 space-y-6">
        {/* Metric cards */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <MetricCard
            icon={GitPullRequest}
            label="Total Reviews"
            value={stats.total_reviews}
            iconColor="bg-brand-500/10 text-brand-400"
          />
          <MetricCard
            icon={ShieldCheck}
            label="Completed"
            value={stats.completed_reviews}
            sub={`${Math.round((stats.completed_reviews / Math.max(stats.total_reviews, 1)) * 100)}% success`}
            iconColor="bg-green-500/10 text-green-400"
          />
          <MetricCard
            icon={AlertTriangle}
            label="Avg. Findings"
            value={stats.average_findings_per_review.toFixed(1)}
            sub="per review"
            iconColor="bg-orange-500/10 text-orange-400"
          />
          <MetricCard
            icon={TrendingUp}
            label="Failed"
            value={stats.failed_reviews}
            iconColor="bg-red-500/10 text-red-400"
          />
        </div>

        {/* Charts row */}
        <StatsCharts stats={stats} loading={loading} />

        {/* Bottom 2-col */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {/* Recent reviews */}
          <div className="lg:col-span-2 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-300">Recent Reviews</h2>
              <Link to="/reviews" className="text-xs text-brand-400 hover:text-brand-300 flex items-center gap-1">
                View all <ArrowRight className="w-3 h-3" />
              </Link>
            </div>
            {loading ? (
              [...Array(3)].map((_, i) => <Skeleton key={i} className="h-28 w-full rounded-xl" />)
            ) : (
              jobs.slice(0, 4).map((job) => (
                <ReviewCard
                  key={job.id}
                  job={job}
                  onReReview={handleReReview}
                  reReviewLoading={reReviewId === job.id}
                />
              ))
            )}
          </div>

          {/* Queue monitor */}
          <div>
            <QueueMonitor />
          </div>
        </div>
      </div>
    </div>
  )
}
