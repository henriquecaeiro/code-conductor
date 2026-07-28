import { Box } from "@mui/material";
import { figmaTokens } from "@/app/theme/figmaTokens";

export function CodeConductorLogo({ size = 24 }: { size?: number }) {
  return (
    <Box
      aria-hidden
      sx={{
        width: size,
        height: size,
        borderRadius: 1,
        background: `linear-gradient(135deg, ${figmaTokens.accent} 0%, ${figmaTokens.accentCyan} 100%)`,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        flexShrink: 0,
      }}
    >
      <Box
        sx={{
          width: size * 0.45,
          height: size * 0.45,
          borderRadius: "50%",
          bgcolor: figmaTokens.textPrimary,
          opacity: 0.9,
        }}
      />
    </Box>
  );
}
