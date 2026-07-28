import { Box, Chip, Typography, useTheme } from "@mui/material";
import type { StreamConnectionState } from "@/features/events/useRunEventStream";
import { labels } from "@/labels/pt";

export function LiveConnectionIndicator({ state }: { state: StreamConnectionState }) {
  const theme = useTheme();

  const label =
    state === "live"
      ? labels.runDetail.liveConnected
      : state === "reconnecting" || state === "connecting"
        ? labels.runDetail.liveReconnecting
        : labels.runDetail.liveOffline;

  const color =
    state === "live"
      ? theme.palette.success.main
      : state === "offline"
        ? theme.palette.warning.main
        : theme.palette.info.main;

  return (
    <Chip
      size="small"
      label={label}
      aria-live="polite"
      sx={{
        borderColor: color,
        color,
        "& .MuiChip-label": { fontWeight: 500 },
      }}
      icon={
        <Box
          sx={{
            width: 8,
            height: 8,
            borderRadius: "50%",
            bgcolor: color,
            ml: 1,
            animation:
              state === "live" ? `pulse ${theme.custom.motion.pulse}` : undefined,
            "@keyframes pulse": {
              "0%, 100%": { opacity: 1 },
              "50%": { opacity: 0.35 },
            },
            "@media (prefers-reduced-motion: reduce)": {
              animation: "none",
            },
          }}
        />
      }
      variant="outlined"
    />
  );
}

export function MessageMetadata({
  provider,
  model,
  tier,
  durationMs,
  timestamp,
}: {
  provider?: string | null;
  model?: string | null;
  tier?: string | null;
  durationMs?: number | null;
  timestamp?: string;
}) {
  const parts: string[] = [];

  if (provider) {
    parts.push(provider);
  }

  if (model) {
    parts.push(model);
  }

  if (tier) {
    parts.push(tier);
  }

  if (durationMs != null && durationMs > 0) {
    const seconds = Math.round(durationMs / 1000);
    parts.push(`${seconds}s`);
  }

  if (timestamp) {
    parts.push(new Date(timestamp).toLocaleString("pt-BR"));
  }

  if (parts.length === 0) {
    return null;
  }

  return (
    <Typography
      variant="caption"
      color="text.secondary"
      component="div"
      sx={{ mt: 0.5 }}
    >
      {parts.join(" · ")}
    </Typography>
  );
}
