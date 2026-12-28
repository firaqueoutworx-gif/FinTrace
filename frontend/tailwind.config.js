/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: {
          950: '#070d18',
          900: '#0b1220',
          800: '#111c32',
          700: '#1a2946',
        },
        tealaccent: {
          500: '#0d9488',
          400: '#14b8a6',
        },
      },
    },
  },
  plugins: [],
};
