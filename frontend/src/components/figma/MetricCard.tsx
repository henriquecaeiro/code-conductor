import { Box, Typography } from "@mui/material";
import { figmaTokens } from "@/app/theme/figmaTokens";
import { StatusDot } from "@/components/figma/StatusDot";
import type { FigmaStatusTone } from "@/app/theme/figmaTokens";

export function MetricCard({
  label,
  value,
  tone = "purple",
  hint,
}: {
  label: string;
  value: string | number;
  tone?: FigmaStatusTone;
  hint?: string;
}) {
  return (
    <Box
      sx={{
        bgcolor: figmaTokens.surface,
        borderRadius: `${figmaTokens.radiusXl}px`,
        p: 2.5,
        minHeight: 112,
        display: "flex",
        flexDirection: "column",
      }}
    >
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, mb: 1 }}>
        <StatusDot tone={tone} />
        <Typography
          variant="caption"
          sx={{
            color: figmaTokens.textSecondary,
            fontWeight: 500,
            fontSize: "0.6875rem",
          }}
        >
          {label}
        </Typography>
      </Box>
      <Typography
        sx={{
          color: figmaTokens.textPrimary,
          fontWeight: 700,
          fontSize: "1.8125rem",
          lineHeight: 1.1,
        }}
      >
        {value}
      </Typography>
      {hint ? (
        <Typography
          variant="caption"
          sx={{ color: figmaTokens.textSecondary, mt: 0.5 }}
        >
          {hint}
        </Typography>
      ) : null}
    </Box>
  );
}
