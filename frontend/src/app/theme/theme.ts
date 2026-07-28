import { createTheme, type PaletteMode, type ThemeOptions } from "@mui/material/styles";
import { agentColors } from "@/features/session/agentConfig";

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
        default: isLight ? "#f0f4f8" : "#0b1220",
        paper: isLight ? "#ffffff" : "#141c2b",
      },
      divider: isLight ? "#e2e8f0" : "#2d3748",
      success: { main: statusColors.completed },
      warning: { main: statusColors.waiting_approval },
      error: { main: statusColors.failed },
      info: { main: statusColors.running },
    },
    typography: {
      fontFamily: '"Inter", "Segoe UI", "Roboto", "Helvetica Neue", Arial, sans-serif',
      h1: { fontWeight: 700, fontSize: "1.75rem", letterSpacing: "-0.02em" },
      h2: { fontWeight: 600, fontSize: "1.375rem", letterSpacing: "-0.01em" },
      h3: { fontWeight: 600, fontSize: "1.125rem" },
      body2: { fontSize: "0.875rem", lineHeight: 1.55 },
      caption: { fontSize: "0.75rem" },
    },
    shape: { borderRadius: 10 },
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
      MuiPaper: {
        styleOverrides: {
          root: {
            backgroundImage: "none",
          },
        },
      },
    },
    custom: {
      surfaces: {
        elevated: isLight ? "#ffffff" : "#1a2332",
        chat: isLight ? "#f8fafc" : "#0f1724",
        inspector: isLight ? "#f1f5f9" : "#121a28",
        graphNode: isLight ? "#ffffff" : "#1e293b",
      },
      borders: {
        subtle: isLight ? "rgba(15, 23, 42, 0.08)" : "rgba(148, 163, 184, 0.16)",
        glow: isLight ? "rgba(21, 101, 192, 0.35)" : "rgba(79, 195, 247, 0.45)",
      },
      agents: agentColors,
      motion: {
        pulse: "2.4s ease-in-out infinite",
        transition: "180ms cubic-bezier(0.4, 0, 0.2, 1)",
      },
    },
  };
}

export function createAppTheme(mode: PaletteMode) {
  return createTheme(getDesignTokens(mode));
}

export { statusColors };

declare module "@mui/material/styles" {
  interface Theme {
    custom: {
      surfaces: {
        elevated: string;
        chat: string;
        inspector: string;
        graphNode: string;
      };
      borders: {
        subtle: string;
        glow: string;
      };
      agents: typeof agentColors;
      motion: {
        pulse: string;
        transition: string;
      };
    };
  }

  interface ThemeOptions {
    custom?: Theme["custom"];
  }
}
