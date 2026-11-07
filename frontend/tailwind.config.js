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
      // Strict semantic statuses — muted, sophisticated palette
      verified: {
        DEFAULT: '#78C8B0',
        light: '#A8D8C8',
        bg: 'rgba(120, 200, 176, 0.1)',
        border: 'rgba(120, 200, 176, 0.32)',
        dim: '#3E7A6A',
      },
      failed: {
        DEFAULT: '#D991A5',
        light: '#E9C2D0',
        bg: 'rgba(217, 145, 165, 0.1)',
        border: 'rgba(217, 145, 165, 0.32)',
        dim: '#7A5260',
      },
      unverified: {
        DEFAULT: '#B4A5E8',
        light: '#D0C6F0',
        bg: 'rgba(180, 165, 232, 0.1)',
        border: 'rgba(180, 165, 232, 0.32)',
        dim: '#5A4E90',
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
