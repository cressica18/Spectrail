/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        brand: {
          50:  '#f0f4ff',
          100: '#dce8ff',
          200: '#b9d0ff',
          300: '#8ab1ff',
          400: '#5585ff',
          500: '#2b60f0',
          600: '#1a47d6',
          700: '#1336ae',
          800: '#152c8e',
          900: '#172a72',
          950: '#111b4a',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'Fira Mono', 'monospace'],
      },
    },
  },
  plugins: [],
}
