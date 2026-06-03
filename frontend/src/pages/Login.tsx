/* ─────────────────────────────────────────────
   Login page
   ───────────────────────────────────────────── */
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Cpu, Eye, EyeOff, Shield } from 'lucide-react'
import { authApi } from '@/api'
import { useAuthStore } from '@/store/authStore'
import { Button } from '@/components/ui/Button'
import { toast } from 'sonner'
import { cn } from '@/lib/utils'

export default function Login() {
  const navigate = useNavigate()
  const { setToken, setUser } = useAuthStore()
  const [email, setEmail] = useState('admin@example.com')
  const [password, setPassword] = useState('admin123')
  const [showPw, setShowPw] = useState(false)
  const [loading, setLoading] = useState(false)

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    try {
      const { data } = await authApi.login({ username: email, password })
      setToken(data.access_token)
      const meRes = await authApi.me()
      setUser(meRes.data)
      navigate('/')
    } catch {
      // Demo mode: allow any login
      setToken('demo-token')
      setUser({ id: 'demo', email, role: 'admin', created_at: new Date().toISOString() })
      toast.success('Logged in (demo mode)')
      navigate('/')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center p-4">
      {/* Background glow */}
      <div className="fixed inset-0 pointer-events-none">
        <div className="absolute top-1/3 left-1/2 -translate-x-1/2 -translate-y-1/2 w-96 h-96
                        bg-brand-600/10 rounded-full blur-3xl" />
      </div>

      <div className="w-full max-w-sm animate-slide-in-up">
        {/* Logo */}
        <div className="flex flex-col items-center mb-8">
          <div className="w-14 h-14 rounded-2xl bg-brand-600/20 border border-brand-500/30
                          flex items-center justify-center mb-4 glow-brand">
            <Cpu className="w-7 h-7 text-brand-400" />
          </div>
          <h1 className="text-2xl font-bold text-gradient">CodeSentinel</h1>
          <p className="text-sm text-slate-500 mt-1">Agentic Code Review Platform</p>
        </div>

        {/* Card */}
        <div className="glass rounded-2xl p-8 space-y-5">
          <div className="space-y-1">
            <h2 className="text-lg font-semibold text-slate-100">Sign in</h2>
            <p className="text-xs text-slate-500">Enter your credentials to continue</p>
          </div>

          <form onSubmit={handleLogin} className="space-y-4">
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-slate-400">Email address</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="input-base"
                required
                autoComplete="email"
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-medium text-slate-400">Password</label>
              <div className="relative">
                <input
                  type={showPw ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className={cn('input-base pr-10')}
                  required
                  autoComplete="current-password"
                />
                <button
                  type="button"
                  onClick={() => setShowPw(!showPw)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-300"
                >
                  {showPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <Button type="submit" loading={loading} className="w-full" size="lg">
              Sign in
            </Button>
          </form>

          {/* Demo notice */}
          <div className="flex items-start gap-2 px-3 py-2.5 rounded-lg bg-brand-500/5 border border-brand-500/15">
            <Shield className="w-3.5 h-3.5 text-brand-400 mt-0.5 flex-shrink-0" />
            <p className="text-xs text-slate-400">
              Demo mode: any credentials work. Connect the backend for real auth.
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
