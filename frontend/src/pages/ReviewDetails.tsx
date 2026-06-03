/* ─────────────────────────────────────────────
   ReviewDetails page – full diff + findings
   ───────────────────────────────────────────── */
import { useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import {
  ArrowLeft, RotateCcw, ThumbsDown, GitMerge, User, GitBranch,
  ExternalLink, Copy, CheckCheck, ChevronDown, ChevronRight,
} from 'lucide-react'
import { TopBar } from '@/components/layout/TopBar'
import { DiffViewer } from '@/components/DiffViewer'
import { SeverityBadge, StatusBadge, VerdictBadge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Skeleton } from '@/components/ui/Skeleton'
import { feedbackApi, reviewsApi } from '@/api'
import { toast } from 'sonner'
import type { ReviewDetail, Finding } from '@/api/types'
import { cn } from '@/lib/utils'
import { formatDistanceToNow } from 'date-fns'

// Demo data
const MOCK_DETAIL: ReviewDetail = {
  id: 'demo-0001',
  pr_id: 'pr-gh-001',
  status: 'completed',
  verdict: 'changes_requested',
  summary: 'This PR introduces a JWT authentication flow but contains a critical SQL injection vulnerability in the login handler and a hardcoded JWT secret. The security audit agent detected these issues with high confidence. Additionally, the BugDetectorAgent found a potential null-pointer dereference in the error handling path.',
  complexity_score: 4,
  review_depth: 'deep',
  created_at: new Date(Date.now() - 3_600_000).toISOString(),
  started_at: new Date(Date.now() - 3_500_000).toISOString(),
  completed_at: new Date(Date.now() - 3_200_000).toISOString(),
  findings: [
    {
      id: 'f1',
      severity: 'critical',
      category: 'Security',
      title: 'SQL Injection in login handler',
      description: 'User input is directly interpolated into the SQL query without parameterization, allowing arbitrary SQL execution.',
      suggestion: 'Use parameterized queries: `cursor.execute("SELECT * FROM users WHERE username = %s", (username,))`',
      file_path: 'src/auth/token.py',
      line_start: 12,
      line_end: 13,
      agent_name: 'SecurityAuditAgent',
      confidence: 0.97,
      is_false_positive: false,
      created_at: new Date().toISOString(),
    },
    {
      id: 'f2',
      severity: 'high',
      category: 'Security',
      title: 'Hardcoded JWT secret',
      description: 'The JWT signing secret is hardcoded as a string literal. This will be exposed if the source code is leaked.',
      suggestion: 'Load the secret from environment variables: `secret = os.getenv("JWT_SECRET")`',
      file_path: 'src/auth/token.py',
      line_start: 5,
      agent_name: 'SecurityAuditAgent',
      confidence: 0.99,
      is_false_positive: false,
      created_at: new Date().toISOString(),
    },
    {
      id: 'f3',
      severity: 'medium',
      category: 'Bug',
      title: 'Missing null check on user object',
      description: 'The `user` object returned from `db.get_user()` can be None, but it is accessed without a null check.',
      suggestion: 'Add: `if user is None: raise HTTPException(status_code=404, detail="User not found")`',
      file_path: 'src/db/queries.py',
      line_start: 8,
      agent_name: 'BugDetectorAgent',
      confidence: 0.89,
      is_false_positive: false,
      created_at: new Date().toISOString(),
    },
    {
      id: 'f4',
      severity: 'low',
      category: 'Code Quality',
      title: 'Missing function docstring',
      description: 'The `create_token` function lacks a docstring describing its parameters and return value.',
      suggestion: 'Add a docstring following PEP 257 conventions.',
      file_path: 'src/auth/token.py',
      line_start: 4,
      agent_name: 'DocumentationAgent',
      confidence: 0.95,
      is_false_positive: false,
      created_at: new Date().toISOString(),
    },
  ],
  pull_request: {
    id: 'pr-gh-001',
    repo_id: 'repo-1',
    pr_number: 42,
    title: 'feat: add JWT authentication flow',
    author: 'johndoe',
    base_branch: 'main',
    head_branch: 'feature/jwt-auth',
    provider: 'github',
    url: 'https://github.com/example/repo/pull/42',
    created_at: new Date(Date.now() - 7_200_000).toISOString(),
  },
  repository: {
    id: 'repo-1',
    name: 'example-repo',
    provider: 'github',
    full_name: 'acme-corp/example-repo',
    is_active: true,
    created_at: new Date().toISOString(),
  },
}

function FindingRow({
  finding,
  onFalsePositive,
  fpLoading,
}: {
  finding: Finding
  onFalsePositive: (id: string) => void
  fpLoading: string | null
}) {
  const [expanded, setExpanded] = useState(false)

  return (
    <div className={cn(
      'border border-slate-800/60 rounded-lg overflow-hidden transition-all',
      finding.is_false_positive && 'opacity-50'
    )}>
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-start gap-3 px-4 py-3 bg-slate-900/40 hover:bg-slate-900/60 transition-colors text-left"
      >
        {expanded ? (
          <ChevronDown className="w-4 h-4 text-slate-500 mt-0.5 flex-shrink-0" />
        ) : (
          <ChevronRight className="w-4 h-4 text-slate-500 mt-0.5 flex-shrink-0" />
        )}
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <SeverityBadge severity={finding.severity} />
            <span className="text-sm font-medium text-slate-200">{finding.title}</span>
            {finding.is_false_positive && (
              <span className="text-xs text-yellow-500">(false positive)</span>
            )}
          </div>
          <p className="text-xs text-slate-500 mt-0.5">
            {finding.file_path}:{finding.line_start} · {finding.agent_name} · {Math.round(finding.confidence * 100)}% confidence
          </p>
        </div>
      </button>

      {expanded && (
        <div className="px-4 pb-4 space-y-3 bg-slate-900/20 border-t border-slate-800/40 pt-3">
          <p className="text-sm text-slate-300">{finding.description}</p>
          {finding.suggestion && (
            <div className="bg-brand-500/5 border border-brand-500/20 rounded-lg px-3 py-2">
              <p className="text-xs font-medium text-brand-300 mb-1">💡 Suggestion</p>
              <p className="text-xs text-slate-300 font-mono">{finding.suggestion}</p>
            </div>
          )}
          <div className="flex items-center gap-2">
            {!finding.is_false_positive && (
              <Button
                variant="ghost"
                size="sm"
                loading={fpLoading === finding.id}
                onClick={() => onFalsePositive(finding.id)}
              >
                <ThumbsDown className="w-3 h-3" />
                Mark False Positive
              </Button>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

export default function ReviewDetails() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [detail, setDetail] = useState<ReviewDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [fpLoading, setFpLoading] = useState<string | null>(null)
  const [reReviewLoading, setReReviewLoading] = useState(false)
  const [copied, setCopied] = useState(false)
  const [activeTab, setActiveTab] = useState<'findings' | 'diff' | 'summary'>('findings')

  useEffect(() => {
    ;(async () => {
      setLoading(true)
      try {
        if (!id) return
        const { data } = await reviewsApi.getReport(id)
        setDetail(data)
      } catch {
        // use demo data
        setDetail(MOCK_DETAIL)
      } finally {
        setLoading(false)
      }
    })()
  }, [id])

  const handleFalsePositive = async (findingId: string) => {
    if (!detail) return
    setFpLoading(findingId)
    try {
      await feedbackApi.submit({
        review_job_id: detail.id,
        finding_id: findingId,
        is_false_positive: true,
        reason: 'Marked by reviewer',
      })
      setDetail((d) =>
        d
          ? {
              ...d,
              findings: d.findings.map((f) =>
                f.id === findingId ? { ...f, is_false_positive: true } : f
              ),
            }
          : null
      )
      toast.success('Finding marked as false positive')
    } catch {
      toast.error('Failed to mark as false positive')
    } finally {
      setFpLoading(null)
    }
  }

  const handleReReview = async () => {
    if (!detail) return
    setReReviewLoading(true)
    try {
      await reviewsApi.reReview(detail.id)
      toast.success('Re-review queued')
    } catch {
      toast.error('Failed to queue re-review')
    } finally {
      setReReviewLoading(false)
    }
  }

  const copyId = () => {
    navigator.clipboard.writeText(detail?.id ?? '')
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  if (loading) {
    return (
      <div>
        <TopBar title="Review Details" />
        <div className="p-6 space-y-4">
          <Skeleton className="h-32 w-full rounded-xl" />
          <Skeleton className="h-64 w-full rounded-xl" />
        </div>
      </div>
    )
  }

  if (!detail) return null
  const pr = detail.pull_request
  const repo = detail.repository
  const criticalCount = detail.findings.filter((f) => f.severity === 'critical').length
  const highCount = detail.findings.filter((f) => f.severity === 'high').length

  return (
    <div>
      <TopBar
        title={pr?.title ?? `Review ${detail.id.slice(0, 8)}`}
        subtitle={repo?.full_name}
      />

      <div className="p-6 space-y-5">
        {/* Back + actions */}
        <div className="flex items-center justify-between">
          <Button variant="ghost" size="sm" onClick={() => navigate(-1)}>
            <ArrowLeft className="w-4 h-4" />
            Back
          </Button>
          <div className="flex items-center gap-2">
            {pr?.url && (
              <a href={pr.url} target="_blank" rel="noreferrer">
                <Button variant="secondary" size="sm">
                  <ExternalLink className="w-3.5 h-3.5" />
                  Open PR
                </Button>
              </a>
            )}
            {detail.status === 'completed' && (
              <Button
                variant="primary"
                size="sm"
                onClick={handleReReview}
                loading={reReviewLoading}
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Re-review
              </Button>
            )}
          </div>
        </div>

        {/* Meta card */}
        <Card>
          <CardContent className="py-4">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              {/* Status / verdict */}
              <div className="space-y-1">
                <p className="text-xs text-slate-500">Status</p>
                <div className="flex items-center gap-2">
                  <StatusBadge status={detail.status} />
                  <VerdictBadge verdict={detail.verdict} />
                </div>
              </div>
              {/* PR info */}
              <div className="space-y-1">
                <p className="text-xs text-slate-500">Pull Request</p>
                <div className="flex items-center gap-1.5 text-sm text-slate-200">
                  <GitMerge className="w-3.5 h-3.5 text-purple-400" />
                  #{pr?.pr_number}
                </div>
              </div>
              {/* Author */}
              <div className="space-y-1">
                <p className="text-xs text-slate-500">Author</p>
                <div className="flex items-center gap-1.5 text-sm text-slate-200">
                  <User className="w-3.5 h-3.5 text-slate-500" />
                  {pr?.author}
                </div>
              </div>
              {/* Branches */}
              <div className="space-y-1">
                <p className="text-xs text-slate-500">Branch</p>
                <div className="flex items-center gap-1 text-xs text-slate-300 font-mono">
                  <GitBranch className="w-3 h-3 text-slate-500" />
                  {pr?.head_branch}
                  <span className="text-slate-600">→</span>
                  {pr?.base_branch}
                </div>
              </div>
            </div>

            {/* Extra row */}
            <div className="flex items-center gap-4 mt-3 pt-3 border-t border-slate-800/40">
              {/* Job ID */}
              <div className="flex items-center gap-1.5 text-xs text-slate-500">
                <span>Job ID:</span>
                <code className="font-mono text-slate-400">{detail.id.slice(0, 12)}…</code>
                <button onClick={copyId} className="text-slate-600 hover:text-slate-300">
                  {copied ? <CheckCheck className="w-3 h-3 text-green-400" /> : <Copy className="w-3 h-3" />}
                </button>
              </div>
              <div className="text-xs text-slate-500">
                Depth: <span className="text-slate-300 capitalize">{detail.review_depth}</span>
              </div>
              <div className="text-xs text-slate-500">
                Complexity: <span className="text-slate-300">{detail.complexity_score}/5</span>
              </div>
              {detail.completed_at && (
                <div className="text-xs text-slate-500">
                  Completed {formatDistanceToNow(new Date(detail.completed_at), { addSuffix: true })}
                </div>
              )}
            </div>
          </CardContent>
        </Card>

        {/* Alert banner */}
        {(criticalCount > 0 || highCount > 0) && (
          <div className="flex items-start gap-3 px-4 py-3 rounded-xl bg-red-500/8 border border-red-500/20 animate-fade-in">
            <span className="text-red-400 text-xl">⚠</span>
            <div>
              <p className="text-sm font-medium text-red-300">
                {criticalCount > 0 ? `${criticalCount} critical` : ''}{criticalCount > 0 && highCount > 0 ? ' + ' : ''}{highCount > 0 ? `${highCount} high` : ''} severity {(criticalCount + highCount) === 1 ? 'issue' : 'issues'} found
              </p>
              <p className="text-xs text-red-400/70 mt-0.5">Immediate attention required before merge</p>
            </div>
          </div>
        )}

        {/* Tabs */}
        <div className="flex gap-1 border-b border-slate-800/60">
          {(['findings', 'diff', 'summary'] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setActiveTab(tab)}
              className={cn(
                'px-4 py-2.5 text-sm font-medium capitalize transition-all',
                'border-b-2 -mb-px',
                activeTab === tab
                  ? 'text-brand-300 border-brand-500'
                  : 'text-slate-500 border-transparent hover:text-slate-300'
              )}
            >
              {tab}
              {tab === 'findings' && (
                <span className="ml-1.5 text-xs px-1.5 py-0.5 rounded-full bg-slate-800 text-slate-400">
                  {detail.findings.length}
                </span>
              )}
            </button>
          ))}
        </div>

        {/* Tab panels */}
        {activeTab === 'findings' && (
          <div className="space-y-2 animate-fade-in">
            {detail.findings.length === 0 ? (
              <div className="glass rounded-xl p-8 text-center text-slate-500">
                No findings — this PR looks good! 🎉
              </div>
            ) : (
              detail.findings.map((finding) => (
                <FindingRow
                  key={finding.id}
                  finding={finding}
                  onFalsePositive={handleFalsePositive}
                  fpLoading={fpLoading}
                />
              ))
            )}
          </div>
        )}

        {activeTab === 'diff' && (
          <div className="animate-fade-in">
            <DiffViewer
              findings={detail.findings}
              onFalsePositive={(f) => handleFalsePositive(f.id)}
            />
          </div>
        )}

        {activeTab === 'summary' && (
          <Card className="animate-fade-in">
            <CardHeader><CardTitle>AI Summary</CardTitle></CardHeader>
            <CardContent>
              <p className="text-sm text-slate-300 leading-relaxed whitespace-pre-wrap">
                {detail.summary ?? 'No summary available.'}
              </p>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  )
}
