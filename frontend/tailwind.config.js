/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        ink: {
          950: "#0A0D11",
          900: "#0F1318",
          800: "#151A21",
          700: "#1D242D",
          600: "#2A333F",
        },
        trace: {
          DEFAULT: "#F0A857",
          bright: "#FFC077",
          dim: "#7A5A34",
        },
        signal: {
          DEFAULT: "#4FC3B0",
          bright: "#6FE0CC",
        },
        ash: {
          100: "#E9ECEF",
          300: "#B8C0CA",
          500: "#7C8794",
          700: "#4A525C",
        },
      },
      fontFamily: {
        display: ["var(--font-display)", "sans-serif"],
        body: ["var(--font-body)", "sans-serif"],
        mono: ["var(--font-mono)", "monospace"],
      },
      backgroundImage: {
        "grid-fade":
          "linear-gradient(to bottom, rgba(240,168,87,0.06), transparent 60%)",
      },
    },
  },
  plugins: [],
};
