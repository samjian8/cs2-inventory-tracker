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
        surface: {
          DEFAULT: "#0d1117",   // deep navy-black
          raised: "#161e2e",    // clearly distinct card level
          overlay: "#1e2a40",   // hover / overlay level
        },
        accent: {
          DEFAULT: "#6366f1",   // indigo-500
          hover: "#818cf8",     // indigo-400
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
