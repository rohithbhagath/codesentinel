/* ─────────────────────────────────────────────────────────
   API functions – centralized request helpers
   ───────────────────────────────────────────────────────── */
import api from './client'
import type {
  TokenResponse,
  LoginRequest,
  ReviewJob,
  ReviewDetail,
  Repository,
  UpdateRepoRequest,
  TriggerReviewRequest,
  FeedbackRequest,
  Stats,
  Paginated,
  User,
} from './types'

/* ── Auth ──────────────────────────────────── */
export const authApi = {
  login: (data: LoginRequest) =>
    api.post<TokenResponse>('/api/v1/auth/token', new URLSearchParams(data as any), {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    }),
  me: () => api.get<User>('/api/v1/auth/me'),
  register: (email: string, password: string) =>
    api.post<User>('/api/v1/auth/register', { email, password }),
}

/* ── Reviews ───────────────────────────────── */
export const reviewsApi = {
  list: (page = 1, size = 20) =>
    api.get<Paginated<ReviewJob>>(`/api/v1/reviews?page=${page}&size=${size}`),
  get: (id: string) =>
    api.get<ReviewDetail>(`/api/v1/review/${id}`),
  getReport: (id: string) =>
    api.get<ReviewDetail>(`/api/v1/review/${id}/report`),
  getSummary: (id: string) =>
    api.get<{ summary: string; verdict: string }>(`/api/v1/review/${id}/summary`),
  trigger: (data: TriggerReviewRequest) =>
    api.post<ReviewJob>('/api/v1/review/trigger', data),
  reReview: (jobId: string) =>
    api.post<ReviewJob>(`/api/v1/review/${jobId}/re-review`),
}

/* ── Feedback ──────────────────────────────── */
export const feedbackApi = {
  submit: (data: FeedbackRequest) =>
    api.post('/api/v1/feedback', data),
}

/* ── Repositories ──────────────────────────── */
export const reposApi = {
  list: () => api.get<Repository[]>('/api/v1/repos'),
  update: (id: string, data: UpdateRepoRequest) =>
    api.put<Repository>(`/api/v1/repos/${id}`, data),
}

/* ── Stats ─────────────────────────────────── */
export const statsApi = {
  get: () => api.get<Stats>('/api/v1/stats'),
}
