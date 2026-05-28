/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: '#17202a',
        panel: '#f7f8fa',
        line: '#d9dee7',
        darkBg: '#0f1117',
        darkCard: '#1a1d2e',
        darkLine: '#2d3142',
        darkText: '#e2e8f0'
      }
    }
  },
  plugins: []
};
