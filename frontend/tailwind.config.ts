import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        void: { 950: "#03050a", 900: "#060a12", 800: "#0a111d", 700: "#111a2a" },
        neon: { DEFAULT: "#2cf2c0", soft: "#2cf2c033", deep: "#0fb68d" },
        cyan: { glow: "#38bdf8" },
        violet: { glow: "#8b5cf6" },
        ink: { 50: "#eef4ff", 200: "#c4cfe2", 400: "#8190a8", 600: "#56627a" },
        brand: { 50: "#e6fff8", 100: "#b8fbe9", 500: "#2cf2c0", 600: "#16d6a6", 700: "#0fb68d", 900: "#063b30" },
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
        display: ["'Space Grotesk'", "Inter", "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ["'JetBrains Mono'", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      boxShadow: {
        glow: "0 0 0 1px rgba(44,242,192,.25), 0 0 32px -6px rgba(44,242,192,.45)",
        "glow-violet": "0 0 0 1px rgba(139,92,246,.3), 0 0 32px -6px rgba(139,92,246,.5)",
        panel: "0 1px 0 0 rgba(255,255,255,.06) inset, 0 20px 40px -24px rgba(0,0,0,.8)",
      },
      keyframes: {
        "fade-up": { from: { opacity: "0", transform: "translateY(10px)" }, to: { opacity: "1", transform: "none" } },
        "pulse-ring": { "0%": { transform: "scale(.6)", opacity: ".9" }, "100%": { transform: "scale(2.4)", opacity: "0" } },
        sweep: { from: { transform: "rotate(0deg)" }, to: { transform: "rotate(360deg)" } },
        shimmer: { "0%": { backgroundPosition: "0% 50%" }, "100%": { backgroundPosition: "200% 50%" } },
        float: { "0%,100%": { transform: "translateY(0)" }, "50%": { transform: "translateY(-6px)" } },
        scan: { "0%": { transform: "translateY(-100%)" }, "100%": { transform: "translateY(100%)" } },
        dash: { to: { strokeDashoffset: "0" } },
      },
      animation: {
        "fade-up": "fade-up .5s cubic-bezier(.2,.7,.2,1) both",
        "pulse-ring": "pulse-ring 1.8s cubic-bezier(.2,.6,.4,1) infinite",
        sweep: "sweep 6s linear infinite",
        shimmer: "shimmer 6s linear infinite",
        float: "float 6s ease-in-out infinite",
        scan: "scan 3.5s ease-in-out infinite",
        dash: "dash 1.6s ease-out forwards",
      },
    },
  },
  plugins: [],
};
export default config;
