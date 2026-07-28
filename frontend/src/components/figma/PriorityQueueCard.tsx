import { Box, Button, Typography } from "@mui/material";
import { figmaTokens } from "@/app/theme/figmaTokens";
import { FigmaStatusPill } from "@/components/figma/FigmaStatusPill";
import { abbreviateId } from "@/utils/id";
import type { RunSummary } from "@/types/domain";
import { labels } from "@/labels/pt";

function statusVariant(status: RunSummary["status"]) {
  switch (status) {
    case "waiting_approval":
      return "warning" as const;
    case "completed":
      return "success" as const;
    case "running":
      return "info" as const;
    default:
      return "default" as const;
  }
}

export function PriorityQueueCard({
  run,
  onOpen,
}: {
  run: RunSummary;
  onOpen: () => void;
}) {
  return (
    <Box
      sx={{
        bgcolor: figmaTokens.surfaceRaised,
        borderRadius: `${figmaTokens.radiusLg}px`,
        p: 2,
        display: "flex",
        justifyContent: "space-between",
        alignItems: "center",
        gap: 2,
      }}
    >
      <Box sx={{ minWidth: 0 }}>
        <Typography
          sx={{
            color: figmaTokens.textPrimary,
            fontWeight: 600,
            fontSize: "0.8125rem",
            mb: 0.5,
          }}
        >
          {abbreviateId(run.run_id)}
        </Typography>
        <FigmaStatusPill
          label={labels.status[run.status]}
          variant={statusVariant(run.status)}
        />
      </Box>
      <Button
        onClick={onOpen}
        sx={{
          color: figmaTokens.accentCyan,
          fontWeight: 600,
          fontSize: "0.75rem",
          minWidth: "auto",
        }}
      >
        Open →
      </Button>
    </Box>
  );
}
