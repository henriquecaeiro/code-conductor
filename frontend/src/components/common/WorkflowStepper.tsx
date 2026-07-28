import { Step, StepLabel, Stepper } from "@mui/material";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import ErrorIcon from "@mui/icons-material/Error";
import HourglassEmptyIcon from "@mui/icons-material/HourglassEmpty";
import PlayArrowIcon from "@mui/icons-material/PlayArrow";
import { stageLabel } from "@/utils/labels";
import type { WorkflowStage, WorkflowStatus } from "@/types/domain";

const PIPELINE_STAGES: WorkflowStage[] = [
  "product_owner",
  "investigation",
  "implementation",
  "review",
  "final_summary",
];

type StageState = "completed" | "active" | "pending" | "failed" | "waiting";

function resolveStageState(
  stage: WorkflowStage,
  currentStage: WorkflowStage,
  status: WorkflowStatus,
): StageState {
  const stageIndex = PIPELINE_STAGES.indexOf(stage);
  const currentIndex = PIPELINE_STAGES.indexOf(currentStage);

  if (status === "failed" && stage === currentStage) {
    return "failed";
  }

  if (status === "waiting_approval" && stage === currentStage) {
    return "waiting";
  }

  if (stageIndex < currentIndex) {
    return "completed";
  }

  if (stageIndex === currentIndex) {
    if (status === "completed") {
      return "completed";
    }

    return "active";
  }

  return "pending";
}

function StageIcon({ state }: { state: StageState }) {
  switch (state) {
    case "completed":
      return <CheckCircleIcon color="success" fontSize="small" />;
    case "failed":
      return <ErrorIcon color="error" fontSize="small" />;
    case "waiting":
      return <HourglassEmptyIcon color="warning" fontSize="small" />;
    case "active":
      return <PlayArrowIcon color="info" fontSize="small" />;
    default:
      return <HourglassEmptyIcon color="disabled" fontSize="small" />;
  }
}

export function WorkflowStepper({
  currentStage,
  status,
}: {
  currentStage: WorkflowStage;
  status: WorkflowStatus;
}) {
  const activeStep = PIPELINE_STAGES.indexOf(currentStage);

  return (
    <Stepper activeStep={activeStep} alternativeLabel aria-label="Pipeline da execução">
      {PIPELINE_STAGES.map((stage) => {
        const state = resolveStageState(stage, currentStage, status);
        const label = stageLabel(stage);

        return (
          <Step key={stage} completed={state === "completed"}>
            <StepLabel icon={<StageIcon state={state} />}>{label}</StepLabel>
          </Step>
        );
      })}
    </Stepper>
  );
}
