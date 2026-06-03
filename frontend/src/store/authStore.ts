/* ─────────────────────────────────────────────
   Zustand auth store
   ───────────────────────────────────────────── */
import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import type { User } from '../api/types'

interface AuthState {
  token: string | null
  user: User | null
  setToken: (token: string) => void
  setUser: (user: User) => void
  logout: () => void
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      token: null,
      user: null,
      setToken: (token) => {
        localStorage.setItem('cs_access_token', token)
        set({ token })
      },
      setUser: (user) => set({ user }),
      logout: () => {
        localStorage.removeItem('cs_access_token')
        set({ token: null, user: null })
      },
    }),
    {
      name: 'cs-auth',
      partialize: (s) => ({ token: s.token, user: s.user }),
    }
  )
)
