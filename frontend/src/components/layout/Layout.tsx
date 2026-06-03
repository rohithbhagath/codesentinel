/* ─────────────────────────────────────────────
   Main layout shell – sidebar + content area
   ───────────────────────────────────────────── */
import { Outlet } from 'react-router-dom'
import { Sidebar } from './Sidebar'
import { Toaster } from 'sonner'

export function Layout() {
  return (
    <div className="flex h-screen overflow-hidden">
      <Sidebar />
      <main className="flex-1 flex flex-col overflow-hidden">
        <div className="flex-1 overflow-y-auto">
          <Outlet />
        </div>
      </main>
      <Toaster
        position="bottom-right"
        toastOptions={{
          style: {
            background: 'rgba(15,23,42,0.95)',
            border: '1px solid rgba(51,65,85,0.8)',
            color: '#e2e8f0',
          },
        }}
      />
    </div>
  )
}
