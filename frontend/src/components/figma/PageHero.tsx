import { Box, Button, Typography } from "@mui/material";
import { useNavigate } from "react-router-dom";
import { figmaTokens } from "@/app/theme/figmaTokens";
import { labels } from "@/labels/pt";
export function PageHero({
  eyebrow,
  title,
  showNewSession = true,
  actions,
}: {
  eyebrow: string;
  title: string;
  showNewSession?: boolean;
  actions?: React.ReactNode;
}) {
  const navigate = useNavigate();

  return (
    <Box
      sx={{
        display: "flex",
        flexWrap: "wrap",
        justifyContent: "space-between",
        alignItems: "flex-start",
        gap: 2,
        mb: 3,
      }}
    >
      <Box sx={{ minWidth: 0 }}>
        <Typography
          sx={{
            color: figmaTokens.accentCyan,
            fontWeight: 600,
            fontSize: "0.6875rem",
            letterSpacing: "0.04em",
            textTransform: "uppercase",
            mb: 0.5,
          }}
        >
          {eyebrow}
        </Typography>
        <Typography
          component="h1"
          sx={{
            color: figmaTokens.textPrimary,
            fontWeight: 700,
            fontSize: { xs: "1.5rem", md: "1.6875rem" },
            lineHeight: 1.2,
          }}
        >
          {title}
        </Typography>
      </Box>
      <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
        {actions}
        {showNewSession ? (
          <Button
            onClick={() => navigate("/runs/new")}
            sx={{
              bgcolor: figmaTokens.accent,
              color: "#fff",
              borderRadius: `${figmaTokens.radiusMd}px`,
              px: 2.5,
              py: 1,
              fontWeight: 600,
              fontSize: "0.75rem",
              "&:hover": { bgcolor: "#6d46e0" },
            }}
          >
            {labels.nav.newRun}
          </Button>
        ) : null}
      </Box>
    </Box>
  );
}
