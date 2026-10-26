/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        ink: '#080b11',
        'ink-soft': '#0d121c',
        surface: '#111726',
        'surface-lift': '#172033',
        'surface-panel': '#0a0e18',
        'surface-glass': 'rgba(13, 18, 28, 0.85)',
        line: '#1f2a3f',
        'line-subtle': '#161f30',
        'line-bright': '#2f4060',
        text: '#f1f5f9',
        'text-dim': '#cbd5e1',
        'text-muted': '#64748b',
        'text-faint': '#475569',
        'text-inverse': '#080b11',
        accent: {
          DEFAULT: '#38bdf8',
          hover: '#7dd3fc',
          dim: 'rgba(56, 189, 248, 0.12)',
          border: 'rgba(56, 189, 248, 0.3)',
        },
        // Strict semantic statuses
        verified: {
          DEFAULT: '#10b981',
          light: '#34d399',
          bg: 'rgba(16, 185, 129, 0.1)',
          border: 'rgba(16, 185, 129, 0.28)',
        },
        failed: {
          DEFAULT: '#f43f5e',
          light: '#fb7185',
          bg: 'rgba(244, 63, 94, 0.1)',
          border: 'rgba(244, 63, 94, 0.28)',
        },
        unverified: {
          DEFAULT: '#f59e0b',
          light: '#fbbf24',
          bg: 'rgba(245, 158, 11, 0.1)',
          border: 'rgba(245, 158, 11, 0.28)',
        },
      },
      fontFamily: {
        display: ['"Space Grotesk"', 'Inter', 'sans-serif'],
        sans: ['Inter', '-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
    },
  },
  plugins: [],
}
