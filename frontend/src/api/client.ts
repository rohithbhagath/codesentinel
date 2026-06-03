/* ──────────────────────────────────────────────
   API client – thin Axios wrapper with JWT auth
   ────────────────────────────────────────────── */
import axios from 'axios'

const BASE = import.meta.env.VITE_API_URL ?? ''

export const api = axios.create({
  baseURL: BASE,
  headers: { 'Content-Type': 'application/json' },
})

// Inject Bearer token on every request
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('cs_access_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

// Handle 401 globally → redirect to /login
api.interceptors.response.use(
  (r) => r,
  (err) => {
    if (err.response?.status === 401) {
      localStorage.removeItem('cs_access_token')
      window.location.href = '/login'
    }
    return Promise.reject(err)
  }
)

export default api
