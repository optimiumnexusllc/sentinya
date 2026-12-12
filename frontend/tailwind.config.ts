import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: { 50: "#eef7f4", 100: "#d5ece4", 500: "#1f8a70", 600: "#16705a", 700: "#115847", 900: "#0b3329" },
        ink: { 900: "#14201c", 600: "#4a5a54", 400: "#8a9a94" },
      },
      fontFamily: { sans: ["Inter", "system-ui", "sans-serif"] },
    },
  },
  plugins: [],
};
export default config;
