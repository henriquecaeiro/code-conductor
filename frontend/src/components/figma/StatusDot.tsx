import { Box } from "@mui/material";
import { statusDotColors, type FigmaStatusTone } from "@/app/theme/figmaTokens";

export function StatusDot({ tone = "muted" }: { tone?: FigmaStatusTone }) {
  return (
    <Box
      aria-hidden
      sx={{
        width: 8,
        height: 8,
        borderRadius: "50%",
        bgcolor: statusDotColors[tone],
        flexShrink: 0,
      }}
    />
  );
}
