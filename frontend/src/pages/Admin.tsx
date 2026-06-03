/* ─────────────────────────────────────────────
   Admin page – user management, system health,
   and configuration settings
   ───────────────────────────────────────────── */
import { useState } from 'react'
import {
  Users, Activity, Settings, Shield, Trash2,
  Plus, RefreshCw, Database, Cpu, Zap, CheckCircle2,
  XCircle, Clock,
} from 'lucide-react'
import { TopBar } from '@/components/layout/TopBar'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { SeverityBadge } from '@/components/ui/Badge'
import { cn } from '@/lib/utils'
import { toast } from 'sonner'
import type { UserRole } from '@/api/types'

/* ── Mock users ─────────────────────────────── */
interface AdminUser {
  id: string
  email: string
  role: UserRole
  joined: string
  reviews: number
  lastActive: string
}

const MOCK_USERS: AdminUser[] = [
  { id: '1', email: 'admin@acme.corp',    role: 'admin',    joined: '2024-01-15', reviews: 0,   lastActive: '2 min ago' },
  { id: '2', email: 'alice@acme.corp',    role: 'reviewer', joined: '2024-02-10', reviews: 34,  lastActive: '1 hr ago' },
  { id: '3', email: 'bob@acme.corp',      role: 'reviewer', joined: '2024-03-05', reviews: 18,  lastActive: '3 hrs ago' },
  { id: '4', email: 'charlie@acme.corp',  role: 'viewer',   joined: '2024-04-20', reviews: 0,   lastActive: '2 days ago' },
]

/* ── System health ──────────────────────────── */
const SYSTEM_SERVICES = [
  { name: 'FastAPI Backend',    status: 'ok',      latency: '12ms' },
  { name: 'PostgreSQL',         status: 'ok',      latency: '4ms' },
  { name: 'Redis / Celery',     status: 'ok',      latency: '2ms' },
  { name: 'Anthropic Claude',   status: 'ok',      latency: '340ms' },
  { name: 'GitHub App',         status: 'ok',      latency: '88ms' },
  { name: 'GitLab Integration', status: 'warning', latency: '—' },
  { name: 'Docker Sandbox',     status: 'ok',      latency: '—' },
  { name: 'Semgrep',            status: 'ok',      latency: '—' },
]

/* ── Config settings ────────────────────────── */
const CONFIG_ITEMS = [
  { label: 'Max parallel reviews',         value: '4',             type: 'number' },
  { label: 'Default review depth',         value: 'standard',      type: 'select', options: ['shallow', 'standard', 'deep'] },
  { label: 'Auto-approve threshold',        value: '0',             type: 'number' },
  { label: 'Rate limit (reqs/min)',         value: '60',            type: 'number' },
  { label: 'JWT expiry (minutes)',          value: '1440',          type: 'number' },
  { label: 'Enable learning feedback',      value: 'true',          type: 'boolean' },
]

const ROLE_COLORS: Record<UserRole, string> = {
  admin:    'bg-purple-500/10 text-purple-300 border border-purple-500/20',
  reviewer: 'bg-brand-500/10 text-brand-300 border border-brand-500/20',
  viewer:   'bg-slate-700/50 text-slate-400 border border-slate-600/30',
}

function StatusDot({ status }: { status: string }) {
  return (
    <span className={cn(
      'inline-flex items-center gap-1.5 text-xs font-medium',
      status === 'ok' && 'text-green-400',
      status === 'warning' && 'text-yellow-400',
      status === 'error' && 'text-red-400',
    )}>
      {status === 'ok' ? (
        <CheckCircle2 className="w-3.5 h-3.5" />
      ) : status === 'warning' ? (
        <Clock className="w-3.5 h-3.5" />
      ) : (
        <XCircle className="w-3.5 h-3.5" />
      )}
      {status.charAt(0).toUpperCase() + status.slice(1)}
    </span>
  )
}

export default function Admin() {
  const [users, setUsers] = useState<AdminUser[]>(MOCK_USERS)
  const [activeTab, setActiveTab] = useState<'users' | 'health' | 'config'>('users')
  const [inviteEmail, setInviteEmail] = useState('')
  const [inviteRole, setInviteRole] = useState<UserRole>('reviewer')
  const [inviting, setInviting] = useState(false)
  const [healthChecking, setHealthChecking] = useState(false)

  const handleDeleteUser = (id: string) => {
    setUsers((us) => us.filter((u) => u.id !== id))
    toast.success('User removed')
  }

  const handleRoleChange = (id: string, role: UserRole) => {
    setUsers((us) => us.map((u) => u.id === id ? { ...u, role } : u))
    toast.success('Role updated')
  }

  const handleInvite = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!inviteEmail.trim()) return
    setInviting(true)
    await new Promise((r) => setTimeout(r, 800))
    setUsers((us) => [...us, {
      id: String(Date.now()),
      email: inviteEmail,
      role: inviteRole,
      joined: new Date().toISOString().slice(0, 10),
      reviews: 0,
      lastActive: 'Just invited',
    }])
    setInviteEmail('')
    toast.success(`Invited ${inviteEmail}`)
    setInviting(false)
  }

  const handleHealthCheck = async () => {
    setHealthChecking(true)
    await new Promise((r) => setTimeout(r, 1200))
    setHealthChecking(false)
    toast.success('All systems nominal')
  }

  return (
    <div>
      <TopBar title="Admin" subtitle="User management, system health, and configuration" />

      <div className="p-6 space-y-5">
        {/* Stats bar */}
        <div className="grid grid-cols-4 gap-4">
          {[
            { icon: Users,    label: 'Total Users',   value: users.length,                          color: 'text-brand-400',  bg: 'bg-brand-500/10' },
            { icon: Shield,   label: 'Admins',        value: users.filter((u) => u.role === 'admin').length,    color: 'text-purple-400', bg: 'bg-purple-500/10' },
            { icon: Activity, label: 'Services OK',   value: `${SYSTEM_SERVICES.filter((s) => s.status === 'ok').length}/${SYSTEM_SERVICES.length}`, color: 'text-green-400', bg: 'bg-green-500/10' },
            { icon: Cpu,      label: 'Agents Active', value: '7',                                   color: 'text-sky-400',    bg: 'bg-sky-500/10' },
          ].map(({ icon: Icon, label, value, color, bg }) => (
            <div key={label} className="metric-card">
              <div className={cn('w-8 h-8 rounded-lg flex items-center justify-center', bg)}>
                <Icon className={cn('w-4 h-4', color)} />
              </div>
              <p className="text-2xl font-bold text-slate-100">{value}</p>
              <p className="text-xs text-slate-500">{label}</p>
            </div>
          ))}
        </div>

        {/* Tabs */}
        <div className="flex gap-1 border-b border-slate-800/60">
          {(['users', 'health', 'config'] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setActiveTab(tab)}
              className={cn(
                'px-4 py-2.5 text-sm font-medium capitalize transition-all border-b-2 -mb-px',
                activeTab === tab
                  ? 'text-brand-300 border-brand-500'
                  : 'text-slate-500 border-transparent hover:text-slate-300'
              )}
            >
              {tab === 'users' && <><Users className="w-3.5 h-3.5 inline mr-1.5 -mt-0.5" />Users</>}
              {tab === 'health' && <><Activity className="w-3.5 h-3.5 inline mr-1.5 -mt-0.5" />System Health</>}
              {tab === 'config' && <><Settings className="w-3.5 h-3.5 inline mr-1.5 -mt-0.5" />Config</>}
            </button>
          ))}
        </div>

        {/* ── Users tab ─────────────────────────── */}
        {activeTab === 'users' && (
          <div className="space-y-4 animate-fade-in">
            {/* Invite form */}
            <Card>
              <CardHeader><CardTitle className="flex items-center gap-2"><Plus className="w-4 h-4 text-brand-400" />Invite User</CardTitle></CardHeader>
              <CardContent>
                <form onSubmit={handleInvite} className="flex items-end gap-3">
                  <div className="flex-1">
                    <label className="block text-xs text-slate-500 mb-1">Email address</label>
                    <input
                      type="email"
                      value={inviteEmail}
                      onChange={(e) => setInviteEmail(e.target.value)}
                      placeholder="user@company.com"
                      className="input-base"
                      required
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-500 mb-1">Role</label>
                    <select
                      value={inviteRole}
                      onChange={(e) => setInviteRole(e.target.value as UserRole)}
                      className="input-base w-32"
                    >
                      <option value="reviewer">Reviewer</option>
                      <option value="viewer">Viewer</option>
                      <option value="admin">Admin</option>
                    </select>
                  </div>
                  <Button type="submit" loading={inviting}>
                    <Plus className="w-3.5 h-3.5" />
                    Invite
                  </Button>
                </form>
              </CardContent>
            </Card>

            {/* Users table */}
            <Card>
              <CardContent className="p-0">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-800/60">
                      {['User', 'Role', 'Reviews', 'Last Active', 'Actions'].map((h) => (
                        <th key={h} className="px-5 py-3 text-left text-xs font-medium text-slate-500 uppercase tracking-wider">
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/40">
                    {users.map((user) => (
                      <tr key={user.id} className="hover:bg-slate-800/20 transition-colors">
                        <td className="px-5 py-3">
                          <div>
                            <p className="text-slate-200 font-medium">{user.email}</p>
                            <p className="text-xs text-slate-600">Joined {user.joined}</p>
                          </div>
                        </td>
                        <td className="px-5 py-3">
                          <select
                            value={user.role}
                            onChange={(e) => handleRoleChange(user.id, e.target.value as UserRole)}
                            className={cn('text-xs px-2 py-1 rounded-full border bg-transparent cursor-pointer', ROLE_COLORS[user.role])}
                          >
                            <option value="admin">admin</option>
                            <option value="reviewer">reviewer</option>
                            <option value="viewer">viewer</option>
                          </select>
                        </td>
                        <td className="px-5 py-3 text-slate-400">{user.reviews}</td>
                        <td className="px-5 py-3 text-slate-500 text-xs">{user.lastActive}</td>
                        <td className="px-5 py-3">
                          <Button
                            variant="danger"
                            size="sm"
                            onClick={() => handleDeleteUser(user.id)}
                            disabled={user.role === 'admin'}
                            title={user.role === 'admin' ? 'Cannot remove admin' : 'Remove user'}
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          </div>
        )}

        {/* ── Health tab ─────────────────────── */}
        {activeTab === 'health' && (
          <div className="space-y-4 animate-fade-in">
            <div className="flex justify-end">
              <Button variant="secondary" size="sm" onClick={handleHealthCheck} loading={healthChecking}>
                <RefreshCw className="w-3.5 h-3.5" />
                Run Health Check
              </Button>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {SYSTEM_SERVICES.map((svc) => (
                <div
                  key={svc.name}
                  className={cn(
                    'glass rounded-xl px-4 py-3 flex items-center justify-between',
                    svc.status === 'warning' && 'border-yellow-500/20',
                    svc.status === 'error'   && 'border-red-500/20',
                  )}
                >
                  <div className="flex items-center gap-3">
                    <div className={cn(
                      'w-2 h-2 rounded-full',
                      svc.status === 'ok'      && 'bg-green-400',
                      svc.status === 'warning' && 'bg-yellow-400 animate-pulse',
                      svc.status === 'error'   && 'bg-red-400 animate-pulse',
                    )} />
                    <div>
                      <p className="text-sm font-medium text-slate-200">{svc.name}</p>
                      {svc.latency !== '—' && (
                        <p className="text-xs text-slate-500">Latency: {svc.latency}</p>
                      )}
                    </div>
                  </div>
                  <StatusDot status={svc.status} />
                </div>
              ))}
            </div>

            {/* Agents */}
            <Card>
              <CardHeader><CardTitle className="flex items-center gap-2"><Cpu className="w-4 h-4 text-brand-400" />Specialist Agents</CardTitle></CardHeader>
              <CardContent>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
                  {[
                    'BugDetectorAgent', 'SecurityAuditAgent', 'PerformanceAgent',
                    'CodeQualityAgent', 'TestCoverageAgent', 'ArchitectureAgent', 'DocumentationAgent',
                  ].map((name) => (
                    <div key={name} className="flex items-center gap-2 px-3 py-2 rounded-lg glass-lighter">
                      <Zap className="w-3 h-3 text-brand-400 flex-shrink-0" />
                      <span className="text-xs text-slate-300 truncate">{name}</span>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>
        )}

        {/* ── Config tab ─────────────────────── */}
        {activeTab === 'config' && (
          <div className="space-y-4 animate-fade-in">
            <Card>
              <CardHeader><CardTitle>System Configuration</CardTitle></CardHeader>
              <CardContent>
                <div className="space-y-4">
                  {CONFIG_ITEMS.map((item) => (
                    <div key={item.label} className="flex items-center justify-between gap-4">
                      <label className="text-sm text-slate-300 flex-1">{item.label}</label>
                      {item.type === 'boolean' ? (
                        <input type="checkbox" defaultChecked={item.value === 'true'}
                          className="w-4 h-4 accent-brand-500" />
                      ) : item.type === 'select' ? (
                        <select className="input-base w-36" defaultValue={item.value}>
                          {item.options?.map((o) => <option key={o} value={o}>{o}</option>)}
                        </select>
                      ) : (
                        <input type="number" className="input-base w-24 text-right" defaultValue={item.value} />
                      )}
                    </div>
                  ))}
                </div>
                <div className="mt-5 flex justify-end gap-2 pt-4 border-t border-slate-800/60">
                  <Button variant="secondary" size="sm">Reset Defaults</Button>
                  <Button size="sm" onClick={() => toast.success('Configuration saved')}>
                    Save Changes
                  </Button>
                </div>
              </CardContent>
            </Card>

            {/* Danger zone */}
            <Card className="border-red-500/20">
              <CardHeader>
                <CardTitle className="text-red-400 flex items-center gap-2">
                  <Shield className="w-4 h-4" />
                  Danger Zone
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                {[
                  { label: 'Clear review queue', desc: 'Remove all pending and running jobs', btn: 'Clear Queue' },
                  { label: 'Reset false positive cache', desc: 'Forget all FP feedback', btn: 'Reset Cache' },
                  { label: 'Rotate webhook secrets', desc: 'Regenerate all webhook secrets — webhooks will stop until reconfigured', btn: 'Rotate Secrets' },
                ].map(({ label, desc, btn }) => (
                  <div key={label} className="flex items-center justify-between gap-4 py-2">
                    <div>
                      <p className="text-sm font-medium text-slate-200">{label}</p>
                      <p className="text-xs text-slate-500">{desc}</p>
                    </div>
                    <Button
                      variant="danger"
                      size="sm"
                      onClick={() => toast.error(`${btn} — not connected to live backend`)}
                    >
                      {btn}
                    </Button>
                  </div>
                ))}
              </CardContent>
            </Card>
          </div>
        )}
      </div>
    </div>
  )
}
