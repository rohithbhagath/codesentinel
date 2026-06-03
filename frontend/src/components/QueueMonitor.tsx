/* ─────────────────────────────────────────────
   QueueMonitor – live polling queue status
   ───────────────────────────────────────────── */
import { useEffect, useState, useCallback } from 'react'
import { Activity, RefreshCw, Zap, Clock, CheckCircle2, XCircle } from 'lucide-react'
import { reviewsApi } from '@/api'
import { StatusBadge } from '@/components/ui/Badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Skeleton } from '@/components/ui/Skeleton'
import { cn } from '@/lib/utils'
import type { ReviewJob } from '@/api/types'
import { formatDistanceToNow } from 'date-fns'
import { Link } from 'react-router-dom'
import { Button } from '@/components/ui/Button'

interface QueueStats {
  pending: number
  running: number
  completed: number
  failed: number
}

function computeStats(jobs: ReviewJob[]): QueueStats {
  return {
    pending:   jobs.filter((j) => j.status === 'pending').length,
    running:   jobs.filter((j) => j.status === 'running').length,
    completed: jobs.filter((j) => j.status === 'completed').length,
    failed:    jobs.filter((j) => j.status === 'failed').length,
  }
}

function StatPill({
  icon: Icon,
  label,
  value,
  color,
}: {
  icon: typeof Activity
  label: string
  value: number
  color: string
}) {
  return (
    <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg glass-lighter">
      <Icon className={cn('w-3.5 h-3.5', color)} />
      <span className="text-xs text-slate-400">{label}</span>
      <span className={cn('text-sm font-bold', color)}>{value}</span>
    </div>
  )
}

export function QueueMonitor() {
  const [jobs, setJobs] = useState<ReviewJob[]>([])
  const [loading, setLoading] = useState(true)
  const [lastRefresh, setLastRefresh] = useState(new Date())

  const fetch = useCallback(async () => {
    try {
      const { data } = await reviewsApi.list(1, 10)
      setJobs(data.items)
      setLastRefresh(new Date())
    } catch {}
    finally { setLoading(false) }
  }, [])

  // Poll every 10 s
  useEffect(() => {
    fetch()
    const id = setInterval(fetch, 10_000)
    return () => clearInterval(id)
  }, [fetch])

  const stats = computeStats(jobs)
  const activeJobs = jobs.filter((j) => j.status === 'pending' || j.status === 'running')

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4 text-brand-400" />
            <CardTitle>Review Queue</CardTitle>
            {stats.running > 0 && (
              <span className="relative flex h-2 w-2">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-brand-400 opacity-60" />
                <span className="relative inline-flex rounded-full h-2 w-2 bg-brand-400" />
              </span>
            )}
          </div>
          <div className="flex items-center gap-2">
            <span className="text-xs text-slate-600">
              {formatDistanceToNow(lastRefresh, { addSuffix: true })}
            </span>
            <Button variant="ghost" size="icon" onClick={fetch} title="Refresh">
              <RefreshCw className="w-3.5 h-3.5" />
            </Button>
          </div>
        </div>
      </CardHeader>
      <CardContent>
        {/* Stats pills */}
        <div className="flex flex-wrap gap-2 mb-4">
          <StatPill icon={Clock}        label="Pending"   value={stats.pending}   color="text-slate-400" />
          <StatPill icon={Zap}          label="Running"   value={stats.running}   color="text-brand-400" />
          <StatPill icon={CheckCircle2} label="Completed" value={stats.completed} color="text-green-400" />
          <StatPill icon={XCircle}      label="Failed"    value={stats.failed}    color="text-red-400" />
        </div>

        {/* Active jobs list */}
        {loading ? (
          <div className="space-y-2">
            {[...Array(3)].map((_, i) => <Skeleton key={i} className="h-10 w-full" />)}
          </div>
        ) : activeJobs.length === 0 ? (
          <div className="text-center py-6 text-slate-600">
            <CheckCircle2 className="w-6 h-6 mx-auto mb-1.5 opacity-40" />
            <p className="text-sm">Queue is empty</p>
          </div>
        ) : (
          <div className="space-y-2">
            {activeJobs.map((job) => (
              <Link
                key={job.id}
                to={`/reviews/${job.id}`}
                className="flex items-center gap-3 px-3 py-2.5 rounded-lg glass-lighter
                           hover:border-slate-600/60 transition-colors group"
              >
                <StatusBadge status={job.status} />
                <span className="flex-1 text-xs text-slate-400 group-hover:text-slate-200 transition-colors truncate">
                  {job.pr_id ? `PR #${job.pr_id.slice(0, 8)}` : job.id.slice(0, 8)}
                </span>
                <span className="text-xs text-slate-600">
                  {formatDistanceToNow(new Date(job.created_at), { addSuffix: true })}
                </span>
              </Link>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  )
}
