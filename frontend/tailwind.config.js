/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: {
          50: '#eef2ff',
          100: '#e0e7ff',
          600: '#2563eb',
          800: '#1e3a8a',
          900: '#0f2557',
          950: '#091534',
        },
      },
    },
  },
  plugins: [],
};
