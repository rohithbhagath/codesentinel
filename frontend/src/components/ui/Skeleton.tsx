/* ─────────────────────────────────────────────
   Skeleton loading placeholder
   ───────────────────────────────────────────── */
import { cn } from '@/lib/utils'
import type { HTMLAttributes } from 'react'

export function Skeleton({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn('skeleton', className)} {...props} />
}
