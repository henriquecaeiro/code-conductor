import { Box, Typography } from "@mui/material";
import { figmaTokens } from "@/app/theme/figmaTokens";

type PillVariant = "default" | "warning" | "success" | "info" | "muted";

const pillStyles: Record<PillVariant, { bg: string; color: string }> = {
  default: { bg: figmaTokens.surfacePill, color: figmaTokens.textSecondary },
  warning: { bg: figmaTokens.warningSoft, color: figmaTokens.warning },
  success: { bg: figmaTokens.successSoft, color: figmaTokens.success },
  info: { bg: figmaTokens.surfacePill, color: figmaTokens.accentCyan },
  muted: { bg: figmaTokens.surfacePill, color: figmaTokens.textSecondary },
};

export function FigmaStatusPill({
  label,
  variant = "default",
}: {
  label: string;
  variant?: PillVariant;
}) {
  const style = pillStyles[variant];

  return (
    <Box
      sx={{
        display: "inline-flex",
        alignItems: "center",
        px: 1.5,
        py: 0.5,
        borderRadius: "14px",
        bgcolor: style.bg,
        minHeight: 28,
      }}
    >
      <Typography
        variant="caption"
        sx={{ color: style.color, fontWeight: 600, fontSize: "0.6875rem" }}
      >
        {label}
      </Typography>
    </Box>
  );
}
