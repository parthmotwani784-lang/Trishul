/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        // Trishul Midnight — aligned with the CSS design tokens in src/index.css
        surface: {
          0: '#0B1120',
          1: '#101A2B',
          2: '#162338',
          3: '#1D2B40',
        },
        ink: {
          primary: '#E5EDF7',
          secondary: '#94A3B8',
          muted: '#64748B',
        },
        grid: '#2A3A50',
        baseline: '#334155',
        accent: {
          DEFAULT: '#22D3EE',
          hover: '#06B6D4',
          muted: '#0891B2',
        },
        series: {
          1: '#22D3EE',
          2: '#F59E0B',
          3: '#22C55E',
          4: '#818CF8',
          5: '#A78BFA',
          6: '#22C55E',
          7: '#A78BFA',
          8: '#EF4444',
        },
        status: {
          good: '#22C55E',
          warning: '#F59E0B',
          serious: '#FB923C',
          critical: '#EF4444',
        },
        diverging: {
          neg: '#22C55E',
          mid: '#2A3A50',
          pos: '#EF4444',
        },
      },
      fontFamily: {
        ui: ['system-ui', '-apple-system', 'Segoe UI', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'Consolas', 'monospace'],
      },
      fontSize: {
        'tile-label': ['0.75rem', { letterSpacing: '0.05em', textTransform: 'uppercase', fontWeight: '500' }],
        'tile-value': ['1.5rem', { fontWeight: '600', fontFamily: 'var(--font-mono)' }],
      },
    },
  },
  plugins: [],
}