import { Chip, type ChipProps } from "@mui/material";
import { labels } from "@/labels/pt";
import { statusColors } from "@/app/theme/theme";
import type { WorkflowStatus } from "@/types/domain";

const statusMap: Record<
  WorkflowStatus,
  { label: string; color: ChipProps["color"]; custom?: string }
> = {
  created: {
    label: labels.status.created,
    color: "default",
    custom: statusColors.created,
  },
  running: { label: labels.status.running, color: "info" },
  waiting_approval: {
    label: labels.status.waiting_approval,
    color: "warning",
  },
  completed: { label: labels.status.completed, color: "success" },
  failed: { label: labels.status.failed, color: "error" },
  cancelled: { label: labels.status.cancelled, color: "default" },
  escalation_required: {
    label: labels.status.escalation_required,
    color: "secondary",
  },
};

export function RunStatusChip({ status }: { status: WorkflowStatus }) {
  const config = statusMap[status];

  return (
    <Chip
      size="small"
      label={config.label}
      color={config.color}
      aria-label={`Status: ${config.label}`}
      sx={config.custom ? { bgcolor: config.custom, color: "#fff" } : undefined}
    />
  );
}
