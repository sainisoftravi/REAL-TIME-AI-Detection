import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        noc: {
          bg: "#090d16",
          panel: "#111827",
          card: "#0d1320",
          border: "#1f2937",
          accent: "#00e599",
          blue: "#3b82f6",
        },
      },
    },
  },
  plugins: [],
};

export default config;
