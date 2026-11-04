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
        brand: {
          50: '#eef2ff',
          100: '#e0e7ff',
          500: '#6366f1',
          600: '#4f46e5',
          700: '#4338ca',
        },
        dark: {
          bg: '#0b0f17',
          card: '#131b2b',
          cardHover: '#1c263d',
          border: '#23304a',
          text: '#e2e8f0',
          muted: '#8e9db5',
        }
      }
    },
  },
  plugins: [],
}

