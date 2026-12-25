/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        drishti: {
          50: '#fff7ed',
          100: '#ffedd5',
          200: '#fed7aa',
          500: '#f97316',
          600: '#ea580c',
          700: '#c2410c',
          800: '#9a3412',
          charcoal: '#1f2937',
          ink: '#111827',
          surface: '#f6f7f9',
        },
        navy: {
          50: '#fff7ed',
          100: '#ffedd5',
          600: '#ea580c',
          800: '#1f2937',
          900: '#18181b',
          950: '#111827',
        },
      },
    },
  },
  plugins: [],
};
