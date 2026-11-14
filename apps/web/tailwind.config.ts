import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#0e1412",
        panel: "#16201c",
        line: "#2c3b34",
        gold: "#e0b15a",
        moss: "#8ea898",
      },
      fontFamily: {
        sans: ["var(--font-ar)", "var(--font-sans)", "Geeza Pro", "Tahoma", "sans-serif"],
      },
    },
  },
  plugins: [],
};

export default config;
