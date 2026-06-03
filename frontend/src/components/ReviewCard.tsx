/* ─────────────────────────────────────────────
   ReviewCard – compact card in the reviews list
   ───────────────────────────────────────────── */
import { Link } from 'react-router-dom'
import { GitPullRequest, Calendar, GitBranch, RotateCcw } from 'lucide-react'
import { formatDistanceToNow } from 'date-fns'
import { cn } from '@/lib/utils'
import { SeverityBadge, StatusBadge, VerdictBadge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import type { ReviewJob, Severity } from '@/api/types'

const SEVERITY_ORDER: Severity[] = ['critical', 'high', 'medium', 'low', 'info']

function findingsSummary(findings: ReviewJob['findings']) {
  const bySev: Record<Severity, number> = {
    critical: 0, high: 0, medium: 0, low: 0, info: 0,
  }
  findings.forEach((f) => { bySev[f.severity] = (bySev[f.severity] ?? 0) + 1 })
  return SEVERITY_ORDER.filter((s) => bySev[s] > 0).map((s) => ({ severity: s, count: bySev[s] }))
}

interface ReviewCardProps {
  job: ReviewJob
  onReReview?: (id: string) => void
  reReviewLoading?: boolean
}

export function ReviewCard({ job, onReReview, reReviewLoading }: ReviewCardProps) {
  const summary = findingsSummary(job.findings ?? [])
  const date = job.created_at ? new Date(job.created_at) : new Date()

  return (
    <div
      className={cn(
        'glass rounded-xl p-4 flex flex-col gap-3',
        'hover:border-slate-700/70 transition-all duration-200 animate-fade-in'
      )}
    >
      {/* Header row */}
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2 min-w-0">
          <GitPullRequest className="w-4 h-4 text-brand-400 flex-shrink-0" />
          <Link
            to={`/reviews/${job.id}`}
            className="text-sm font-semibold text-slate-100 hover:text-brand-300 transition-colors truncate"
          >
            Review {job.id.slice(0, 8)}
          </Link>
        </div>
        <div className="flex items-center gap-2 flex-shrink-0">
          <StatusBadge status={job.status} />
          <VerdictBadge verdict={job.verdict} />
        </div>
      </div>

      {/* Findings chips */}
      {summary.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {summary.map(({ severity, count }) => (
            <span key={severity} className="flex items-center gap-1">
              <SeverityBadge severity={severity} />
              <span className="text-xs text-slate-500">×{count}</span>
            </span>
          ))}
        </div>
      )}

      {/* Summary */}
      {job.summary && (
        <p className="text-xs text-slate-400 line-clamp-2">{job.summary}</p>
      )}

      {/* Footer */}
      <div className="flex items-center justify-between pt-1">
        <div className="flex items-center gap-3 text-xs text-slate-500">
          <span className="flex items-center gap-1">
            <Calendar className="w-3 h-3" />
            {formatDistanceToNow(date, { addSuffix: true })}
          </span>
          {job.review_depth && (
            <span className="flex items-center gap-1">
              <GitBranch className="w-3 h-3" />
              {job.review_depth}
            </span>
          )}
          {job.complexity_score != null && (
            <span className="text-slate-600">complexity {job.complexity_score}/5</span>
          )}
        </div>

        <div className="flex items-center gap-2">
          {job.status === 'completed' && onReReview && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => onReReview(job.id)}
              loading={reReviewLoading}
              title="Re-run review"
            >
              <RotateCcw className="w-3 h-3" />
              Re-review
            </Button>
          )}
          <Link to={`/reviews/${job.id}`}>
            <Button variant="secondary" size="sm">View</Button>
          </Link>
        </div>
      </div>
    </div>
  )
}
