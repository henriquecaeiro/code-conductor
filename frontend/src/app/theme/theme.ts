import { createTheme, type PaletteMode, type ThemeOptions } from "@mui/material/styles";

const statusColors = {
  completed: "#2e7d32",
  running: "#1565c0",
  waiting_approval: "#ed6c02",
  failed: "#c62828",
  rejected: "#c62828",
  created: "#6b7280",
  cancelled: "#6b7280",
  escalation_required: "#9c27b0",
};

export function getDesignTokens(mode: PaletteMode): ThemeOptions {
  const isLight = mode === "light";

  return {
    palette: {
      mode,
      primary: {
        main: isLight ? "#0d47a1" : "#4fc3f7",
        light: isLight ? "#5472d3" : "#80d8ff",
        dark: isLight ? "#002171" : "#0093c4",
      },
      secondary: {
        main: isLight ? "#00695c" : "#4db6ac",
      },
      background: {
        default: isLight ? "#f4f6f9" : "#0f1724",
        paper: isLight ? "#ffffff" : "#1a2332",
      },
      divider: isLight ? "#e2e8f0" : "#2d3748",
      success: { main: statusColors.completed },
      warning: { main: statusColors.waiting_approval },
      error: { main: statusColors.failed },
      info: { main: statusColors.running },
    },
    typography: {
      fontFamily: '"Inter", "Segoe UI", "Roboto", "Helvetica Neue", Arial, sans-serif',
      h1: { fontWeight: 700, fontSize: "1.75rem" },
      h2: { fontWeight: 600, fontSize: "1.375rem" },
      h3: { fontWeight: 600, fontSize: "1.125rem" },
      body2: { fontSize: "0.875rem" },
      caption: { fontSize: "0.75rem" },
    },
    shape: { borderRadius: 8 },
    components: {
      MuiButton: {
        defaultProps: { disableElevation: true },
        styleOverrides: {
          root: { textTransform: "none", fontWeight: 600 },
        },
      },
      MuiChip: {
        styleOverrides: {
          root: { fontWeight: 500 },
        },
      },
    },
  };
}

export function createAppTheme(mode: PaletteMode) {
  return createTheme(getDesignTokens(mode));
}

export { statusColors };
