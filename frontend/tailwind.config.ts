import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: [
    "./pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        // CS2 / dark UI palette
        surface: {
          DEFAULT: "#0f0f11",
          raised: "#1a1a1f",
          overlay: "#222228",
        },
        accent: {
          DEFAULT: "#e8a138",  // CS2 gold
          hover: "#f5b547",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};

export default config;
