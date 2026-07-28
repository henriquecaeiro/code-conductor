import { Box, Typography } from "@mui/material";
import { figmaTokens } from "@/app/theme/figmaTokens";

export function SurfaceCard({
  title,
  subtitle,
  action,
  children,
  sx,
}: {
  title?: string;
  subtitle?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
  sx?: Record<string, unknown>;
}) {
  return (
    <Box
      sx={{
        bgcolor: figmaTokens.surface,
        borderRadius: `${figmaTokens.radius2xl}px`,
        p: 3,
        ...sx,
      }}
    >
      {(title || action) && (
        <Box
          sx={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "flex-start",
            gap: 2,
            mb: subtitle ? 1 : 2,
          }}
        >
          <Box>
            {title ? (
              <Typography
                sx={{
                  color: figmaTokens.textPrimary,
                  fontWeight: 600,
                  fontSize: "1rem",
                }}
              >
                {title}
              </Typography>
            ) : null}
            {subtitle ? (
              <Typography
                variant="caption"
                sx={{ color: figmaTokens.textSecondary, display: "block", mt: 0.5 }}
              >
                {subtitle}
              </Typography>
            ) : null}
          </Box>
          {action}
        </Box>
      )}
      {children}
    </Box>
  );
}
