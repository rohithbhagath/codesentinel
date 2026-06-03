/* ─────────────────────────────────────────────
   Shared TypeScript types mirroring backend
   Pydantic schemas.
   ───────────────────────────────────────────── */

export type Severity = 'critical' | 'high' | 'medium' | 'low' | 'info'
export type ReviewStatus = 'pending' | 'running' | 'completed' | 'failed'
export type Verdict = 'approved' | 'changes_requested' | 'needs_review'
export type UserRole = 'admin' | 'reviewer' | 'viewer'

/* ── Auth ─────────────────────────────────── */
export interface LoginRequest {
  username: string
  password: string
}

export interface TokenResponse {
  access_token: string
  token_type: string
}

export interface User {
  id: string
  email: string
  role: UserRole
  created_at: string
}

/* ── Repository ─────────────────────────────── */
export interface Repository {
  id: string
  name: string
  provider: 'github' | 'gitlab'
  full_name: string
  webhook_secret?: string
  is_active: boolean
  created_at: string
}

export interface UpdateRepoRequest {
  is_active?: boolean
  webhook_secret?: string
}

/* ── Review ─────────────────────────────────── */
export interface Finding {
  id: string
  severity: Severity
  category: string
  title: string
  description: string
  file_path: string
  line_start: number
  line_end?: number
  suggestion?: string
  is_false_positive: boolean
  false_positive_reason?: string
  agent_name: string
  confidence: number
  created_at: string
}

export interface ReviewJob {
  id: string
  pr_id: string
  status: ReviewStatus
  verdict?: Verdict
  summary?: string
  complexity_score?: number
  review_depth?: 'shallow' | 'standard' | 'deep'
  started_at?: string
  completed_at?: string
  created_at: string
  findings: Finding[]
}

export interface PullRequest {
  id: string
  repo_id: string
  pr_number: number
  title: string
  author: string
  base_branch: string
  head_branch: string
  provider: 'github' | 'gitlab'
  url: string
  created_at: string
}

export interface ReviewDetail extends ReviewJob {
  pull_request: PullRequest
  repository: Repository
}

/* ── Trigger review ─────────────────────────── */
export interface TriggerReviewRequest {
  repo_id: string
  pr_number: number
  provider: 'github' | 'gitlab'
  review_depth?: 'shallow' | 'standard' | 'deep'
}

/* ── Feedback ─────────────────────────────── */
export interface FeedbackRequest {
  review_job_id: string
  finding_id?: string
  is_false_positive: boolean
  reason?: string
  rating?: number
}

/* ── Stats ─────────────────────────────────── */
export interface FindingsByCategory {
  category: string
  count: number
}

export interface FindingsBySeverity {
  severity: Severity
  count: number
}

export interface ReviewsOverTime {
  date: string
  count: number
}

export interface Stats {
  total_reviews: number
  completed_reviews: number
  failed_reviews: number
  average_findings_per_review: number
  findings_by_severity: FindingsBySeverity[]
  findings_by_category: FindingsByCategory[]
  reviews_over_time: ReviewsOverTime[]
}

/* ── Paginated wrapper ─────────────────────── */
export interface Paginated<T> {
  items: T[]
  total: number
  page: number
  size: number
}
