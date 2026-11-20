/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#e9e9ec",
        card: "#ffffff",
        soft: "#f3f3f5",
        line: "#e3e3e8",
        "line-strong": "#c9c9d1",
        ink: "#0b0b0c",
        "ink-2": "#26262b",
        muted: "#5c5c66",
        faint: "#9b9ba5",
        night: "#050505",
        "night-2": "#151517",
        "night-muted": "#a6a6b0",
        violet: "#5b14f5",
        "violet-deep": "#4207c4",
        "violet-soft": "#ede6ff",
        "violet-light": "#b9a2ff",
        pink: "#ff8ad8",
        cyan: "#74e3ff",
        success: "#13764a",
        danger: "#c0262d",
        scrim: "#0b0b0c",
      },
      borderRadius: {
        xs: "10px",
        control: "16px",
        "card-sm": "22px",
        card: "30px",
      },
      boxShadow: {
        card: "0 1px 0 rgb(255 255 255 / 0.9) inset, 0 24px 48px -32px rgb(20 10 60 / 0.18)",
        float: "0 30px 80px -24px rgb(16 6 50 / 0.35)",
        violet: "0 24px 60px -24px rgb(91 20 245 / 0.65)",
        focus: "0 0 0 3px rgb(91 20 245 / 0.28)",
      },
      fontFamily: {
        sans: [
          "-apple-system",
          "BlinkMacSystemFont",
          '"Segoe UI"',
          "Roboto",
          "Helvetica",
          "Arial",
          "sans-serif",
        ],
      },
      animation: {
        "spin-slow": "spin-slow 60s linear infinite",
        float: "float 8s ease-in-out infinite",
        marquee: "marquee 38s linear infinite",
        shimmer: "shimmer 1.6s linear infinite",
        hue: "hue 14s ease-in-out infinite alternate",
      },
      keyframes: {
        "spin-slow": {
          to: { transform: "rotate(360deg)" },
        },
        float: {
          "0%, 100%": { transform: "translate3d(0, 0, 0) rotate(0deg)" },
          "50%": { transform: "translate3d(0, -14px, 0) rotate(2deg)" },
        },
        marquee: {
          from: { transform: "translateX(0)" },
          to: { transform: "translateX(-50%)" },
        },
        shimmer: {
          from: { backgroundPosition: "-200% 0" },
          to: { backgroundPosition: "200% 0" },
        },
        hue: {
          from: { filter: "hue-rotate(-10deg) saturate(1)" },
          to: { filter: "hue-rotate(18deg) saturate(1.15)" },
        },
      },
    },
  },
  plugins: [],
};
