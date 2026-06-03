/* ─────────────────────────────────────────────
   App – router, auth guard, and lazy pages
   ───────────────────────────────────────────── */
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { Suspense, lazy } from 'react'
import { Layout } from '@/components/layout/Layout'
import { useAuthStore } from '@/store/authStore'
import { Cpu } from 'lucide-react'

/* Lazy-loaded pages */
const Login              = lazy(() => import('@/pages/Login'))
const Dashboard          = lazy(() => import('@/pages/Dashboard'))
const Reviews            = lazy(() => import('@/pages/Reviews'))
const ReviewDetails      = lazy(() => import('@/pages/ReviewDetails'))
const Analytics          = lazy(() => import('@/pages/Analytics'))
const RepositorySettings = lazy(() => import('@/pages/RepositorySettings'))
const Admin              = lazy(() => import('@/pages/Admin'))

function Spinner() {
  return (
    <div className="flex-1 flex items-center justify-center min-h-screen">
      <div className="flex flex-col items-center gap-3">
        <div className="w-10 h-10 rounded-xl bg-brand-600/20 border border-brand-500/30 flex items-center justify-center">
          <Cpu className="w-5 h-5 text-brand-400 animate-spin-slow" />
        </div>
        <p className="text-xs text-slate-500">Loading CodeSentinel…</p>
      </div>
    </div>
  )
}

function AuthGuard({ children }: { children: React.ReactNode }) {
  const { token } = useAuthStore()
  if (!token) return <Navigate to="/login" replace />
  return <>{children}</>
}

export default function App() {
  return (
    <BrowserRouter>
      <Suspense fallback={<Spinner />}>
        <Routes>
          {/* Public */}
          <Route path="/login" element={<Login />} />

          {/* Protected – all share the Layout shell */}
          <Route
            element={
              <AuthGuard>
                <Layout />
              </AuthGuard>
            }
          >
            <Route path="/"         element={<Dashboard />} />
            <Route path="/reviews"  element={<Reviews />} />
            <Route path="/reviews/:id" element={<ReviewDetails />} />
            <Route path="/analytics"   element={<Analytics />} />
            <Route path="/repos"       element={<RepositorySettings />} />
            <Route path="/admin"       element={<Admin />} />
          </Route>

          {/* Catch-all */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  )
}
