import {
  Box,
  Button,
  CircularProgress,
  Stack,
  Typography,
  useMediaQuery,
  useTheme,
} from "@mui/material";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import ErrorIcon from "@mui/icons-material/Error";
import HourglassTopIcon from "@mui/icons-material/HourglassTop";
import PersonSearchIcon from "@mui/icons-material/PersonSearch";
import ReplayIcon from "@mui/icons-material/Replay";
import { labels } from "@/labels/pt";
import { figmaTokens } from "@/app/theme/figmaTokens";
import { stageLabel } from "@/utils/labels";
import {
  graphNodeLabel,
  resolveGraphNodeState,
} from "@/features/session/workflowGraphState";
import { PIPELINE_STAGES, type GraphNodeState } from "@/features/session/types";
import { anchorIdForStage } from "@/features/session/buildConversation";
import type { RunDetail, RunState, WorkflowStage } from "@/types/domain";

function NodeIcon({ state }: { state: GraphNodeState }) {
  switch (state) {
    case "completed":
      return <CheckCircleIcon fontSize="small" sx={{ color: figmaTokens.success }} />;
    case "failed":
      return <ErrorIcon fontSize="small" sx={{ color: figmaTokens.error }} />;
    case "waiting_approval":
      return <PersonSearchIcon fontSize="small" sx={{ color: figmaTokens.warning }} />;
    case "running":
      return (
        <CircularProgress
          size={14}
          aria-hidden
          sx={{ color: figmaTokens.accentCyan }}
        />
      );
    case "cancelled":
      return (
        <HourglassTopIcon fontSize="small" sx={{ color: figmaTokens.textSecondary }} />
      );
    case "rejected":
      return <ReplayIcon fontSize="small" sx={{ color: figmaTokens.warning }} />;
    default:
      return (
        <HourglassTopIcon fontSize="small" sx={{ color: figmaTokens.textSecondary }} />
      );
  }
}

function WorkflowPill({
  index,
  stage,
  state,
  onFocusStage,
}: {
  index: number;
  stage: WorkflowStage;
  state: GraphNodeState;
  onFocusStage: (stage: WorkflowStage) => void;
}) {
  const label = stageLabel(stage);
  const statusLabel = graphNodeLabel(state);
  const isActive = state === "running" || state === "waiting_approval";
  const isComplete = state === "completed";

  return (
    <Button
      onClick={() => onFocusStage(stage)}
      aria-label={`${label}: ${statusLabel}`}
      sx={{
        flex: 1,
        minWidth: 0,
        p: 0,
        borderRadius: `${figmaTokens.radiusLg}px`,
        textTransform: "none",
        "&:focus-visible": {
          outline: `2px solid ${figmaTokens.accent}`,
          outlineOffset: 2,
        },
      }}
    >
      <Box
        sx={{
          width: "100%",
          px: 1.5,
          py: 1.25,
          borderRadius: `${figmaTokens.radiusLg}px`,
          bgcolor: isActive ? figmaTokens.accentSoft : figmaTokens.surfaceInset,
          border: isComplete ? 1 : 0,
          borderColor: isComplete ? figmaTokens.success : "transparent",
        }}
      >
        <Stack spacing={0.25} sx={{ alignItems: "flex-start" }}>
          <Typography
            sx={{
              color: isActive ? figmaTokens.accentText : figmaTokens.textSecondary,
              fontWeight: 700,
              fontSize: "0.625rem",
            }}
          >
            {String(index + 1).padStart(2, "0")}
          </Typography>
          <Typography
            sx={{
              color: figmaTokens.textPrimary,
              fontWeight: 600,
              fontSize: "0.75rem",
              textAlign: "left",
            }}
          >
            {label}
          </Typography>
          <Stack direction="row" spacing={0.5} sx={{ alignItems: "center" }}>
            <NodeIcon state={state} />
            <Typography
              sx={{
                color: figmaTokens.textSecondary,
                fontSize: "0.625rem",
              }}
            >
              {statusLabel}
            </Typography>
          </Stack>
        </Stack>
      </Box>
    </Button>
  );
}

export function WorkflowGraph({
  detail,
  runState,
  onFocusStage,
}: {
  detail: RunDetail;
  runState?: RunState | null;
  onFocusStage: (anchorId: string) => void;
}) {
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down("md"));
  const vertical = isMobile;

  const handleStage = (stage: WorkflowStage) => {
    onFocusStage(anchorIdForStage(stage));
  };

  return (
    <Box role="group" aria-label={labels.runDetail.workflowGraph}>
      <Stack
        direction={vertical ? "column" : "row"}
        spacing={vertical ? 1 : 1}
        sx={{ alignItems: vertical ? "stretch" : "center" }}
      >
        {PIPELINE_STAGES.map((stage, index) => (
          <WorkflowPill
            key={stage}
            index={index}
            stage={stage}
            state={resolveGraphNodeState(stage, detail, runState)}
            onFocusStage={handleStage}
          />
        ))}
      </Stack>
    </Box>
  );
}
