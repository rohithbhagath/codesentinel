/* ─────────────────────────────────────────────
   Badge component – for severity + status labels
   ───────────────────────────────────────────── */
import { cn } from '@/lib/utils'
import type { Severity, ReviewStatus } from '@/api/types'

interface BadgeProps {
  children: React.ReactNode
  className?: string
  size?: 'sm' | 'md'
}

export function Badge({ children, className, size = 'md' }: BadgeProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 font-medium rounded-full border',
        size === 'sm' ? 'text-xs px-2 py-0.5' : 'text-xs px-2.5 py-1',
        className
      )}
    >
      {children}
    </span>
  )
}

/* ── Severity ─────────────────────────────── */
const severityMap: Record<Severity, { label: string; cls: string; dot: string }> = {
  critical: { label: 'Critical', cls: 'badge-critical', dot: 'bg-red-400' },
  high:     { label: 'High',     cls: 'badge-high',     dot: 'bg-orange-400' },
  medium:   { label: 'Medium',   cls: 'badge-medium',   dot: 'bg-yellow-400' },
  low:      { label: 'Low',      cls: 'badge-low',      dot: 'bg-green-400' },
  info:     { label: 'Info',     cls: 'badge-info',     dot: 'bg-sky-400' },
}

export function SeverityBadge({ severity }: { severity: Severity }) {
  const { label, cls, dot } = severityMap[severity] ?? severityMap.info
  return (
    <Badge className={cls}>
      <span className={cn('w-1.5 h-1.5 rounded-full', dot)} />
      {label}
    </Badge>
  )
}

/* ── Status ───────────────────────────────── */
const statusMap: Record<ReviewStatus, { label: string; cls: string; animate?: boolean }> = {
  pending:   { label: 'Pending',   cls: 'badge-pending' },
  running:   { label: 'Running',   cls: 'badge-running', animate: true },
  completed: { label: 'Completed', cls: 'badge-completed' },
  failed:    { label: 'Failed',    cls: 'badge-failed' },
}

export function StatusBadge({ status }: { status: ReviewStatus }) {
  const { label, cls, animate } = statusMap[status] ?? statusMap.pending
  return (
    <Badge className={cls}>
      {animate ? (
        <span className="relative flex h-2 w-2">
          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-brand-400 opacity-60" />
          <span className="relative inline-flex rounded-full h-2 w-2 bg-brand-400" />
        </span>
      ) : (
        <span className="w-1.5 h-1.5 rounded-full bg-current opacity-70" />
      )}
      {label}
    </Badge>
  )
}

/* ── Verdict ──────────────────────────────── */
export function VerdictBadge({ verdict }: { verdict?: string }) {
  if (!verdict) return null
  const map: Record<string, { label: string; cls: string }> = {
    approved:          { label: '✓ Approved',          cls: 'badge-completed' },
    changes_requested: { label: '⚠ Changes Requested', cls: 'badge-high' },
    needs_review:      { label: '◎ Needs Review',      cls: 'badge-pending' },
  }
  const { label, cls } = map[verdict] ?? { label: verdict, cls: 'badge-info' }
  return <Badge className={cn('text-xs', cls)}>{label}</Badge>
}
