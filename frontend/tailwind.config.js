import tailwindAnimate from 'tailwindcss-animate'

/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // Base slate palette (kept from Tailwind defaults)
        // Brand accents
        brand: {
          50:  '#f0f7ff',
          100: '#e0effe',
          200: '#bae0fd',
          300: '#7ec8fb',
          400: '#38aaf6',
          500: '#0e8de8',
          600: '#036dc5',
          700: '#0457a1',
          800: '#064b85',
          900: '#0a3f6f',
          950: '#07284a',
        },
        // Severity colours
        critical: { DEFAULT: '#ef4444', subtle: '#2d1212', border: '#7f1d1d' },
        high:     { DEFAULT: '#f97316', subtle: '#2d1a0e', border: '#7c2d12' },
        medium:   { DEFAULT: '#eab308', subtle: '#2a2208', border: '#713f12' },
        low:      { DEFAULT: '#22c55e', subtle: '#0d2117', border: '#14532d' },
        info:     { DEFAULT: '#38bdf8', subtle: '#0c1f2e', border: '#075985' },
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular'],
      },
      backgroundImage: {
        'gradient-radial': 'radial-gradient(var(--tw-gradient-stops))',
        'mesh-brand':
          'radial-gradient(at 40% 20%, hsla(210,100%,56%,0.08) 0px, transparent 50%), radial-gradient(at 80% 0%, hsla(189,100%,56%,0.06) 0px, transparent 50%), radial-gradient(at 0% 50%, hsla(222,100%,60%,0.06) 0px, transparent 50%)',
      },
      animation: {
        'fade-in':      'fadeIn .25s ease-out',
        'slide-in-up':  'slideInUp .3s ease-out',
        'pulse-brand':  'pulseBrand 2s cubic-bezier(0.4,0,0.6,1) infinite',
        'spin-slow':    'spin 3s linear infinite',
        'shimmer':      'shimmer 1.5s infinite',
      },
      keyframes: {
        fadeIn:      { from: { opacity: 0 }, to: { opacity: 1 } },
        slideInUp:   { from: { opacity: 0, transform: 'translateY(12px)' }, to: { opacity: 1, transform: 'translateY(0)' } },
        pulseBrand:  { '0%,100%': { opacity: 1 }, '50%': { opacity: 0.6 } },
        shimmer:     { '0%': { backgroundPosition: '-200% 0' }, '100%': { backgroundPosition: '200% 0' } },
      },
      boxShadow: {
        'brand-sm':  '0 0 0 1px rgba(14,141,232,0.2), 0 1px 2px rgba(0,0,0,0.5)',
        'brand-md':  '0 0 0 1px rgba(14,141,232,0.3), 0 4px 12px rgba(14,141,232,0.15)',
        'brand-glow':'0 0 20px rgba(14,141,232,0.35)',
        'inner-sm':  'inset 0 1px 0 rgba(255,255,255,0.06)',
      },
    },
  },
  plugins: [
    tailwindAnimate,
  ],
}
