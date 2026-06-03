/* ─────────────────────────────────────────────
   Reviews list page
   ───────────────────────────────────────────── */
import { useEffect, useState, useCallback } from 'react'
import { TopBar } from '@/components/layout/TopBar'
import { ReviewCard } from '@/components/ReviewCard'
import { Skeleton } from '@/components/ui/Skeleton'
import { Button } from '@/components/ui/Button'
import { reviewsApi } from '@/api'
import { toast } from 'sonner'
import type { ReviewJob, ReviewStatus } from '@/api/types'
import { ChevronLeft, ChevronRight, Filter } from 'lucide-react'
import { cn } from '@/lib/utils'
import { useSearchParams } from 'react-router-dom'

const STATUS_FILTERS: { label: string; value: ReviewStatus | 'all' }[] = [
  { label: 'All',       value: 'all' },
  { label: 'Pending',   value: 'pending' },
  { label: 'Running',   value: 'running' },
  { label: 'Completed', value: 'completed' },
  { label: 'Failed',    value: 'failed' },
]

// Demo reviews when backend unavailable
const MOCK_REVIEWS: ReviewJob[] = Array.from({ length: 12 }, (_, i) => ({
  id: `demo-${String(i + 1).padStart(4, '0')}`,
  pr_id: `pr-${i % 2 === 0 ? 'gh' : 'gl'}-${i + 1}`,
  status: (['completed', 'running', 'completed', 'failed', 'pending'] as ReviewStatus[])[i % 5],
  verdict: i % 5 === 0 ? 'approved' : i % 3 === 0 ? 'changes_requested' : undefined,
  summary: i % 5 !== 1 ? `PR review #${i + 1} — ${['Security issues found', 'LGTM', 'Minor suggestions', 'Critical bugs detected'][i % 4]}` : undefined,
  complexity_score: (i % 5) + 1,
  review_depth: (['shallow', 'standard', 'deep'] as const)[i % 3],
  created_at: new Date(Date.now() - i * 3_600_000).toISOString(),
  findings: Array.from({ length: i % 4 }, (_, j) => ({
    id: `f-${i}-${j}`,
    severity: (['critical', 'high', 'medium', 'low'] as const)[j % 4],
    category: ['Security', 'Bug', 'Performance', 'Code Quality'][j % 4],
    title: `Finding ${j + 1}`,
    description: '',
    file_path: `src/file${j}.py`,
    line_start: j * 10 + 1,
    agent_name: 'BugDetectorAgent',
    confidence: 0.85,
    is_false_positive: false,
    created_at: new Date().toISOString(),
  })),
}))

export default function Reviews() {
  const [searchParams] = useSearchParams()
  const q = searchParams.get('q') ?? ''

  const [jobs, setJobs] = useState<ReviewJob[]>(MOCK_REVIEWS)
  const [loading, setLoading] = useState(false)
  const [statusFilter, setStatusFilter] = useState<ReviewStatus | 'all'>('all')
  const [page, setPage] = useState(1)
  const [total, setTotal] = useState(MOCK_REVIEWS.length)
  const [reReviewId, setReReviewId] = useState<string | null>(null)
  const PAGE_SIZE = 10

  const fetchJobs = useCallback(async () => {
    setLoading(true)
    try {
      const { data } = await reviewsApi.list(page, PAGE_SIZE)
      setJobs(data.items)
      setTotal(data.total)
    } catch {
      // keep demo data
    } finally {
      setLoading(false)
    }
  }, [page])

  useEffect(() => { fetchJobs() }, [fetchJobs])

  const handleReReview = async (id: string) => {
    setReReviewId(id)
    try {
      await reviewsApi.reReview(id)
      toast.success('Re-review queued successfully')
    } catch {
      toast.error('Failed to queue re-review')
    } finally {
      setReReviewId(null)
    }
  }

  // Client-side filter
  const filtered = jobs.filter((j) => {
    if (statusFilter !== 'all' && j.status !== statusFilter) return false
    if (q) return JSON.stringify(j).toLowerCase().includes(q.toLowerCase())
    return true
  })

  const totalPages = Math.ceil(total / PAGE_SIZE)

  return (
    <div>
      <TopBar
        title="Reviews"
        subtitle={`${total} total review${total !== 1 ? 's' : ''}`}
      />

      <div className="p-6 space-y-4">
        {/* Filters */}
        <div className="flex items-center gap-3 flex-wrap">
          <Filter className="w-4 h-4 text-slate-500" />
          <div className="flex gap-1.5 flex-wrap">
            {STATUS_FILTERS.map(({ label, value }) => (
              <button
                key={value}
                onClick={() => setStatusFilter(value)}
                className={cn(
                  'px-3 py-1 rounded-full text-xs font-medium transition-all',
                  statusFilter === value
                    ? 'bg-brand-600 text-white border border-brand-500/50'
                    : 'glass text-slate-400 hover:text-slate-100 hover:border-slate-600/60'
                )}
              >
                {label}
              </button>
            ))}
          </div>
          {q && (
            <span className="text-xs text-slate-500">
              Searching for "<span className="text-brand-300">{q}</span>"
            </span>
          )}
        </div>

        {/* List */}
        <div className="space-y-3">
          {loading ? (
            [...Array(5)].map((_, i) => <Skeleton key={i} className="h-32 w-full rounded-xl" />)
          ) : filtered.length === 0 ? (
            <div className="glass rounded-xl p-12 text-center text-slate-500">
              No reviews match the current filter.
            </div>
          ) : (
            filtered.map((job) => (
              <ReviewCard
                key={job.id}
                job={job}
                onReReview={handleReReview}
                reReviewLoading={reReviewId === job.id}
              />
            ))
          )}
        </div>

        {/* Pagination */}
        {totalPages > 1 && (
          <div className="flex items-center justify-center gap-2">
            <Button
              variant="ghost"
              size="sm"
              disabled={page === 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              <ChevronLeft className="w-4 h-4" />
            </Button>
            <span className="text-xs text-slate-400">Page {page} of {totalPages}</span>
            <Button
              variant="ghost"
              size="sm"
              disabled={page === totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            >
              <ChevronRight className="w-4 h-4" />
            </Button>
          </div>
        )}
      </div>
    </div>
  )
}
