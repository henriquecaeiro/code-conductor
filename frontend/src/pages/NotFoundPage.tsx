import { Button, Stack, Typography } from "@mui/material";
import { Link as RouterLink } from "react-router-dom";
import { labels } from "@/labels/pt";
import { figmaTokens } from "@/app/theme/figmaTokens";

export function NotFoundPage() {
  return (
    <Stack spacing={2} sx={{ alignItems: "center", py: 8 }}>
      <Typography
        component="h1"
        sx={{
          color: figmaTokens.textPrimary,
          fontWeight: 700,
          fontSize: "2.5rem",
        }}
      >
        {labels.notFound.title}
      </Typography>
      <Typography variant="body1" sx={{ color: figmaTokens.textSecondary }}>
        {labels.notFound.message}
      </Typography>
      <Button
        component={RouterLink}
        to="/"
        sx={{
          bgcolor: figmaTokens.accent,
          color: "#fff",
          borderRadius: `${figmaTokens.radiusMd}px`,
          px: 3,
          py: 1,
          fontWeight: 600,
          "&:hover": { bgcolor: "#6d46e0" },
        }}
      >
        {labels.notFound.backHome}
      </Button>
    </Stack>
  );
}
