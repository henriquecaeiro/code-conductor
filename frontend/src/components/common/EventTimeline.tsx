import { Chip, Stack, Typography } from "@mui/material";
import { labels } from "@/labels/pt";
import { stageLabel } from "@/utils/labels";
import { formatDateTime } from "@/utils/format";
import { AgentBadge } from "./Badges";
import type { EventView, WorkflowStage } from "@/types/domain";

export function ConnectionStatus({
  state,
}: {
  state: "connecting" | "live" | "reconnecting" | "offline";
}) {
  const config = {
    connecting: { label: labels.events.connectionLive, color: "info" as const },
    live: { label: labels.events.connectionLive, color: "success" as const },
    reconnecting: {
      label: labels.events.connectionReconnecting,
      color: "warning" as const,
    },
    offline: {
      label: labels.events.connectionOffline,
      color: "default" as const,
    },
  }[state];

  return (
    <Chip
      size="small"
      label={config.label}
      color={config.color}
      aria-live="polite"
      aria-label={config.label}
    />
  );
}

export function EventTimelineItem({ event }: { event: EventView }) {
  return (
    <Stack
      spacing={0.5}
      sx={{
        py: 1.5,
        borderBottom: 1,
        borderColor: "divider",
      }}
    >
      <Stack
        direction="row"
        spacing={1}
        sx={{ alignItems: "center", flexWrap: "wrap" }}
      >
        <Typography variant="caption" color="text.secondary">
          #{event.sequence} · {formatDateTime(event.occurred_at)}
        </Typography>
        <Chip size="small" label={event.event_type} variant="outlined" />
        {event.stage ? <Chip size="small" label={stageLabel(event.stage)} /> : null}
        {event.agent_role ? <AgentBadge role={event.agent_role} /> : null}
      </Stack>
      <Typography variant="body2">{event.message}</Typography>
      {event.artifact_ids.length > 0 ? (
        <Typography variant="caption" color="text.secondary">
          Artefatos: {event.artifact_ids.join(", ")}
        </Typography>
      ) : null}
    </Stack>
  );
}

export function EventTimeline({
  events,
  stageFilter,
  typeFilter,
}: {
  events: EventView[];
  stageFilter?: WorkflowStage | "all";
  typeFilter?: string;
}) {
  const filtered = events.filter((event) => {
    if (stageFilter && stageFilter !== "all" && event.stage !== stageFilter) {
      return false;
    }

    if (typeFilter && typeFilter !== "all" && event.event_type !== typeFilter) {
      return false;
    }

    return true;
  });

  if (filtered.length === 0) {
    return (
      <Typography variant="body2" color="text.secondary">
        {labels.runDetail.noEvents}
      </Typography>
    );
  }

  return (
    <Stack aria-label={labels.events.title}>
      {filtered.map((event) => (
        <EventTimelineItem key={event.sequence} event={event} />
      ))}
    </Stack>
  );
}
