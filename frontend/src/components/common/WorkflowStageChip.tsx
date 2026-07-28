import { Chip } from "@mui/material";
import { stageLabel } from "@/utils/labels";
import type { WorkflowStage } from "@/types/domain";

export function WorkflowStageChip({ stage }: { stage: WorkflowStage }) {
  const label = stageLabel(stage);

  return (
    <Chip
      size="small"
      variant="outlined"
      label={label}
      aria-label={`Etapa: ${label}`}
    />
  );
}
