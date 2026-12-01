import { createSystem, defaultConfig, defineConfig } from "@chakra-ui/react";

/** Shared design tokens for HyperFlow's Chakra-based interface. */
const hyperFlowConfig = defineConfig({
  theme: {
    tokens: {
      colors: {
        brand: {
          50: { value: "#edf2ff" },
          100: { value: "#dce6ff" },
          200: { value: "#bed0ff" },
          300: { value: "#9bb7ff" },
          400: { value: "#7f9ff5" },
          500: { value: "#6f91ed" },
          600: { value: "#5879d0" },
          700: { value: "#4662ad" },
          800: { value: "#374e89" },
          900: { value: "#293c69" },
          950: { value: "#172033" },
        },
        sidebar: { value: "#111318" },
        surface: { value: "#1b1d24" },
        canvas: { value: "#14161b" },
        muted: { value: "#a0a6b4" },
        line: { value: "#30333d" },
        success: { value: "#55c99a" },
        warning: { value: "#e5b85c" },
        danger: { value: "#f07878" },
      },
      fonts: {
        heading: { value: "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" },
        body: { value: "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" },
      },
      radii: {
        panel: { value: "8px" },
      },
      shadows: {
        panel: { value: "0 8px 24px rgba(0, 0, 0, 0.18)" },
      },
    },
  },
});

export const hyperFlowSystem = createSystem(defaultConfig, hyperFlowConfig);
