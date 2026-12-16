import type { Config } from 'tailwindcss';

const config: Config = {
  content: ['./app/**/*.{ts,tsx}', './components/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: { DEFAULT: '#0F142B', 2: '#3A3F55', 3: '#6B7085' },
        glass: '0 1px 0 0 rgba(255,255,255,0.65) inset, 0 12px 32px -12px rgba(0,0,0,0.55)',
        // Một màu nhấn ấm duy nhất, gợi ánh đèn trong phòng; dùng tiết chế.
        warm: { DEFAULT: '#C8894A', soft: '#F3E3CF' },
        good: '#3E7A5A',
        bad: '#B4473B',
      },
      fontFamily: { sans: ['var(--font-inter)', 'system-ui', 'sans-serif'] },
      boxShadow: {
        glass: '0 1px 0 0 rgba(255,255,255,0.7) inset, 0 1px 2px rgba(15,20,43,0.12), 0 18px 40px -18px rgba(5,8,20,0.6)',
      },
      borderRadius: { '4xl': '2rem' },
    },
  },
  plugins: [],
};
export default config;
