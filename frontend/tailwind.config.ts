import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: { 950: "#060A18", 900: "#0A1128", 800: "#0F1A3A", 700: "#16244D", 600: "#1F3066" },
        line: "#1E2B57",
        ink: { DEFAULT: "#E6EBFA", dim: "#9AA7CC", faint: "#6573A0" },
        brand: { blue: "#4C7DFF", violet: "#8B5CF6", cyan: "#22D3EE" },
        ok: "#34D399", warn: "#FBBF24", bad: "#F87171",
      },
      fontFamily: { sans: ["'Plus Jakarta Sans Variable'", "system-ui", "sans-serif"], mono: ["'JetBrains Mono Variable'", "ui-monospace", "monospace"] },
      boxShadow: { glow: "0 0 0 1px rgba(76,125,255,.35), 0 8px 40px -12px rgba(76,125,255,.45)" },
    },
  },
  plugins: [],
};
export default config;
