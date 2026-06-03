/* ─────────────────────────────────────────────
   Sidebar navigation
   ───────────────────────────────────────────── */
import { NavLink, useNavigate } from 'react-router-dom'
import {
  LayoutDashboard,
  GitPullRequest,
  Settings,
  BarChart3,
  Shield,
  LogOut,
  ChevronLeft,
  ChevronRight,
  Cpu,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/store/authStore'
import { useState } from 'react'

const navItems = [
  { to: '/',        label: 'Dashboard',   icon: LayoutDashboard },
  { to: '/reviews', label: 'Reviews',     icon: GitPullRequest },
  { to: '/analytics', label: 'Analytics', icon: BarChart3 },
  { to: '/repos',   label: 'Repositories',icon: Settings },
  { to: '/admin',   label: 'Admin',       icon: Shield },
]

export function Sidebar() {
  const { user, logout } = useAuthStore()
  const navigate = useNavigate()
  const [collapsed, setCollapsed] = useState(false)

  const handleLogout = () => {
    logout()
    navigate('/login')
  }

  return (
    <aside
      className={cn(
        'relative flex flex-col h-full',
        'bg-slate-900/80 backdrop-blur-xl border-r border-slate-800/60',
        'transition-all duration-200',
        collapsed ? 'w-16' : 'w-56'
      )}
    >
      {/* Logo */}
      <div className="flex items-center gap-3 px-4 py-5 border-b border-slate-800/60">
        <div className="flex-shrink-0 w-8 h-8 rounded-lg bg-brand-600/20 border border-brand-500/30 flex items-center justify-center">
          <Cpu className="w-4 h-4 text-brand-400" />
        </div>
        {!collapsed && (
          <div className="flex flex-col min-w-0">
            <span className="text-sm font-bold text-white leading-tight">CodeSentinel</span>
            <span className="text-xs text-slate-500 leading-tight">Agentic Review</span>
          </div>
        )}
      </div>

      {/* Nav */}
      <nav className="flex-1 px-2 py-4 space-y-0.5 overflow-y-auto no-scrollbar">
        {navItems.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            className={({ isActive }) =>
              cn('sidebar-link', isActive && 'active', collapsed && 'justify-center px-0')
            }
            title={collapsed ? label : undefined}
          >
            <Icon className="w-4 h-4 flex-shrink-0" />
            {!collapsed && <span className="truncate">{label}</span>}
          </NavLink>
        ))}
      </nav>

      {/* User */}
      <div className="px-2 py-3 border-t border-slate-800/60 space-y-1">
        {user && !collapsed && (
          <div className="px-3 py-2 rounded-lg">
            <p className="text-xs font-medium text-slate-300 truncate">{user.email}</p>
            <p className="text-xs text-slate-500 capitalize">{user.role}</p>
          </div>
        )}
        <button
          onClick={handleLogout}
          className={cn('sidebar-link w-full text-red-400 hover:text-red-300 hover:bg-red-500/10',
            collapsed && 'justify-center px-0')}
          title={collapsed ? 'Logout' : undefined}
        >
          <LogOut className="w-4 h-4 flex-shrink-0" />
          {!collapsed && <span>Logout</span>}
        </button>
      </div>

      {/* Collapse toggle */}
      <button
        onClick={() => setCollapsed(!collapsed)}
        className="absolute -right-3 top-6 w-6 h-6 rounded-full bg-slate-800 border border-slate-700
                   flex items-center justify-center text-slate-400 hover:text-slate-100
                   transition-colors hover:bg-slate-700 z-10"
      >
        {collapsed ? <ChevronRight className="w-3 h-3" /> : <ChevronLeft className="w-3 h-3" />}
      </button>
    </aside>
  )
}
