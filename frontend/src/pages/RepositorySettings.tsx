/* ─────────────────────────────────────────────
   Repository Settings page
   ───────────────────────────────────────────── */
import { useEffect, useState } from 'react'
import {
  GitBranch, Github, Globe, Power, PowerOff,
  RefreshCw, Key, AlertCircle,
} from 'lucide-react'
import { TopBar } from '@/components/layout/TopBar'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Skeleton } from '@/components/ui/Skeleton'
import { reposApi } from '@/api'
import { toast } from 'sonner'
import type { Repository } from '@/api/types'
import { cn } from '@/lib/utils'
import { formatDistanceToNow } from 'date-fns'

const MOCK_REPOS: Repository[] = [
  {
    id: 'repo-1',
    name: 'api-gateway',
    provider: 'github',
    full_name: 'acme-corp/api-gateway',
    webhook_secret: 'wh_****4f2c',
    is_active: true,
    created_at: new Date(Date.now() - 30 * 86400_000).toISOString(),
  },
  {
    id: 'repo-2',
    name: 'frontend-app',
    provider: 'github',
    full_name: 'acme-corp/frontend-app',
    webhook_secret: 'wh_****9a1b',
    is_active: true,
    created_at: new Date(Date.now() - 20 * 86400_000).toISOString(),
  },
  {
    id: 'repo-3',
    name: 'data-pipeline',
    provider: 'gitlab',
    full_name: 'acme-corp/data-pipeline',
    webhook_secret: 'wh_****3d7e',
    is_active: false,
    created_at: new Date(Date.now() - 10 * 86400_000).toISOString(),
  },
]

function ProviderIcon({ provider }: { provider: Repository['provider'] }) {
  return provider === 'github' ? (
    <Github className="w-4 h-4 text-slate-300" />
  ) : (
    <Globe className="w-4 h-4 text-orange-400" />
  )
}

function RepoCard({
  repo,
  onToggle,
  toggling,
}: {
  repo: Repository
  onToggle: (id: string, active: boolean) => void
  toggling: string | null
}) {
  const [showSecret, setShowSecret] = useState(false)

  return (
    <Card className={cn('transition-all duration-200', !repo.is_active && 'opacity-60')}>
      <CardContent className="py-4">
        <div className="flex items-start justify-between gap-4">
          {/* Left: info */}
          <div className="flex items-start gap-3 min-w-0">
            <div className="w-9 h-9 rounded-lg bg-slate-800 flex items-center justify-center flex-shrink-0">
              <ProviderIcon provider={repo.provider} />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <p className="text-sm font-semibold text-slate-100">{repo.full_name}</p>
                <span
                  className={cn(
                    'text-xs px-1.5 py-0.5 rounded-full border',
                    repo.is_active
                      ? 'bg-green-500/10 text-green-400 border-green-500/20'
                      : 'bg-slate-700/50 text-slate-500 border-slate-600/30'
                  )}
                >
                  {repo.is_active ? 'Active' : 'Disabled'}
                </span>
              </div>
              <div className="flex items-center gap-3 mt-1 text-xs text-slate-500">
                <span className="flex items-center gap-1 capitalize">
                  <GitBranch className="w-3 h-3" />
                  {repo.provider}
                </span>
                <span>Added {formatDistanceToNow(new Date(repo.created_at), { addSuffix: true })}</span>
              </div>

              {/* Webhook secret */}
              {repo.webhook_secret && (
                <div className="flex items-center gap-2 mt-2">
                  <Key className="w-3 h-3 text-slate-600" />
                  <code className="text-xs font-mono text-slate-500">
                    {showSecret ? repo.webhook_secret : '••••••••••••'}
                  </code>
                  <button
                    onClick={() => setShowSecret(!showSecret)}
                    className="text-xs text-slate-600 hover:text-slate-300 transition-colors"
                  >
                    {showSecret ? 'Hide' : 'Show'}
                  </button>
                </div>
              )}
            </div>
          </div>

          {/* Right: toggle */}
          <Button
            variant={repo.is_active ? 'danger' : 'success'}
            size="sm"
            loading={toggling === repo.id}
            onClick={() => onToggle(repo.id, !repo.is_active)}
          >
            {repo.is_active ? (
              <><PowerOff className="w-3.5 h-3.5" />Disable</>
            ) : (
              <><Power className="w-3.5 h-3.5" />Enable</>
            )}
          </Button>
        </div>

        {/* Webhook hint */}
        {repo.is_active && (
          <div className="mt-3 flex items-start gap-2 px-3 py-2 rounded-lg bg-brand-500/5 border border-brand-500/15">
            <AlertCircle className="w-3.5 h-3.5 text-brand-400 mt-0.5 flex-shrink-0" />
            <p className="text-xs text-slate-400">
              Webhook URL:{' '}
              <code className="text-brand-300 font-mono">
                https://your-domain.com/webhooks/{repo.provider}
              </code>
            </p>
          </div>
        )}
      </CardContent>
    </Card>
  )
}

export default function RepositorySettings() {
  const [repos, setRepos] = useState<Repository[]>(MOCK_REPOS)
  const [loading, setLoading] = useState(false)
  const [toggling, setToggling] = useState<string | null>(null)

  useEffect(() => {
    ;(async () => {
      setLoading(true)
      try {
        const { data } = await reposApi.list()
        setRepos(data)
      } catch { /* use demo */ }
      finally { setLoading(false) }
    })()
  }, [])

  const handleToggle = async (id: string, active: boolean) => {
    setToggling(id)
    try {
      await reposApi.update(id, { is_active: active })
      setRepos((rs) => rs.map((r) => r.id === id ? { ...r, is_active: active } : r))
      toast.success(`Repository ${active ? 'enabled' : 'disabled'}`)
    } catch {
      toast.error('Failed to update repository')
    } finally {
      setToggling(null)
    }
  }

  const activeCount  = repos.filter((r) => r.is_active).length
  const ghCount      = repos.filter((r) => r.provider === 'github').length
  const glCount      = repos.filter((r) => r.provider === 'gitlab').length

  return (
    <div>
      <TopBar title="Repositories" subtitle="Manage connected repositories and webhook settings" />

      <div className="p-6 space-y-5">
        {/* Summary row */}
        <div className="grid grid-cols-3 gap-4">
          {[
            { label: 'Total Repos',      value: repos.length,  color: 'text-slate-100' },
            { label: 'Active',           value: activeCount,   color: 'text-green-400' },
            { label: 'GitHub / GitLab',  value: `${ghCount} / ${glCount}`, color: 'text-brand-300' },
          ].map(({ label, value, color }) => (
            <div key={label} className="metric-card">
              <p className="text-xs text-slate-500">{label}</p>
              <p className={cn('text-2xl font-bold', color)}>{value}</p>
            </div>
          ))}
        </div>

        {/* Refresh */}
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-300">Connected Repositories</h2>
          <Button
            variant="ghost"
            size="sm"
            onClick={async () => {
              setLoading(true)
              try { const { data } = await reposApi.list(); setRepos(data) }
              catch {} finally { setLoading(false) }
            }}
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </Button>
        </div>

        {/* List */}
        <div className="space-y-4">
          {loading ? (
            [...Array(3)].map((_, i) => <Skeleton key={i} className="h-24 w-full rounded-xl" />)
          ) : repos.length === 0 ? (
            <div className="glass rounded-xl p-10 text-center text-slate-500">
              <GitBranch className="w-8 h-8 mx-auto mb-2 opacity-40" />
              <p>No repositories connected yet.</p>
            </div>
          ) : (
            repos.map((repo) => (
              <RepoCard
                key={repo.id}
                repo={repo}
                onToggle={handleToggle}
                toggling={toggling}
              />
            ))
          )}
        </div>

        {/* Setup guide card */}
        <Card>
          <CardHeader><CardTitle>Webhook Setup Guide</CardTitle></CardHeader>
          <CardContent>
            <ol className="space-y-3">
              {[
                { step: '1', text: 'Copy the webhook URL for your provider (GitHub or GitLab).' },
                { step: '2', text: 'In your repository settings → Webhooks, add the URL.' },
                { step: '3', text: 'Set the content type to application/json.' },
                { step: '4', text: 'Add the displayed webhook secret as the secret token.' },
                { step: '5', text: 'Select "Pull requests" (GitHub) or "Merge request events" (GitLab) trigger.' },
              ].map(({ step, text }) => (
                <li key={step} className="flex items-start gap-3">
                  <span className="w-6 h-6 rounded-full bg-brand-500/15 border border-brand-500/30 text-brand-300
                                   text-xs font-bold flex items-center justify-center flex-shrink-0">
                    {step}
                  </span>
                  <p className="text-sm text-slate-400 mt-0.5">{text}</p>
                </li>
              ))}
            </ol>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
