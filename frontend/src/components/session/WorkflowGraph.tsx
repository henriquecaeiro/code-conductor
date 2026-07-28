import {
  Box,
  Button,
  CircularProgress,
  Paper,
  Stack,
  Typography,
  keyframes,
  useMediaQuery,
  useTheme,
  type Theme,
} from "@mui/material";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import ErrorIcon from "@mui/icons-material/Error";
import HourglassTopIcon from "@mui/icons-material/HourglassTop";
import PersonSearchIcon from "@mui/icons-material/PersonSearch";
import ReplayIcon from "@mui/icons-material/Replay";
import { labels } from "@/labels/pt";
import { stageLabel } from "@/utils/labels";
import {
  graphNodeLabel,
  resolveGraphNodeState,
} from "@/features/session/workflowGraphState";
import { PIPELINE_STAGES, type GraphNodeState } from "@/features/session/types";
import { anchorIdForStage } from "@/features/session/buildConversation";
import type { RunDetail, RunState, WorkflowStage } from "@/types/domain";

const pulse = keyframes`
  0%, 100% { box-shadow: 0 0 0 0 rgba(21, 101, 192, 0.25); }
  50% { box-shadow: 0 0 0 6px rgba(21, 101, 192, 0); }
`;

function nodeAccent(state: GraphNodeState, theme: Theme) {
  switch (state) {
    case "completed":
      return theme.palette.success.main;
    case "failed":
      return theme.palette.error.main;
    case "waiting_approval":
      return theme.palette.warning.main;
    case "running":
      return theme.palette.info.main;
    case "cancelled":
      return theme.palette.text.disabled;
    case "rejected":
      return theme.palette.warning.dark;
    default:
      return theme.palette.divider;
  }
}

function NodeIcon({ state }: { state: GraphNodeState }) {
  switch (state) {
    case "completed":
      return <CheckCircleIcon fontSize="small" color="success" />;
    case "failed":
      return <ErrorIcon fontSize="small" color="error" />;
    case "waiting_approval":
      return <PersonSearchIcon fontSize="small" color="warning" />;
    case "running":
      return <CircularProgress size={16} aria-hidden />;
    case "cancelled":
      return <HourglassTopIcon fontSize="small" color="disabled" />;
    case "rejected":
      return <ReplayIcon fontSize="small" color="warning" />;
    default:
      return <HourglassTopIcon fontSize="small" color="disabled" />;
  }
}

function WorkflowNode({
  stage,
  state,
  onFocusStage,
  vertical,
}: {
  stage: WorkflowStage;
  state: GraphNodeState;
  onFocusStage: (stage: WorkflowStage) => void;
  vertical: boolean;
}) {
  const theme = useTheme();
  const accent = nodeAccent(state, theme);
  const label = stageLabel(stage);
  const statusLabel = graphNodeLabel(state);

  return (
    <Button
      onClick={() => onFocusStage(stage)}
      aria-label={`${label}: ${statusLabel}`}
      sx={{
        minWidth: vertical ? "100%" : 120,
        p: 0,
        borderRadius: 2,
        textTransform: "none",
        "&:focus-visible": {
          outline: `2px solid ${theme.palette.primary.main}`,
          outlineOffset: 2,
        },
      }}
    >
      <Paper
        elevation={0}
        sx={{
          width: "100%",
          p: 1.25,
          border: 1,
          borderColor: accent,
          bgcolor: theme.custom.surfaces.graphNode,
          animation:
            state === "running" ? `${pulse} ${theme.custom.motion.pulse}` : undefined,
          "@media (prefers-reduced-motion: reduce)": {
            animation: "none",
          },
        }}
      >
        <Stack spacing={0.5} sx={{ alignItems: "center" }}>
          <NodeIcon state={state} />
          <Typography variant="caption" sx={{ fontWeight: 600, textAlign: "center" }}>
            {label}
          </Typography>
          <Typography
            variant="caption"
            color="text.secondary"
            sx={{ textAlign: "center" }}
          >
            {statusLabel}
          </Typography>
        </Stack>
      </Paper>
    </Button>
  );
}

function Connector({ vertical }: { vertical: boolean }) {
  const theme = useTheme();

  if (vertical) {
    return (
      <Box
        sx={{
          width: 2,
          height: 20,
          bgcolor: theme.palette.divider,
          mx: "auto",
        }}
        aria-hidden
      />
    );
  }

  return (
    <Box
      sx={{
        flex: 1,
        height: 2,
        minWidth: 12,
        bgcolor: theme.palette.divider,
        alignSelf: "center",
      }}
      aria-hidden
    />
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
  const isMobile = useMediaQuery(theme.breakpoints.down("sm"));
  const vertical = isMobile;

  const handleStage = (stage: WorkflowStage) => {
    onFocusStage(anchorIdForStage(stage));
  };

  return (
    <Box
      role="group"
      aria-label={labels.runDetail.workflowGraph}
      sx={{
        overflowX: vertical ? "visible" : "auto",
        pb: vertical ? 0 : 0.5,
      }}
    >
      <Stack
        direction={vertical ? "column" : "row"}
        spacing={vertical ? 0 : 0}
        sx={{
          px: vertical ? 0 : 1,
          alignItems: vertical ? "stretch" : "center",
        }}
      >
        {PIPELINE_STAGES.map((stage, index) => {
          const state = resolveGraphNodeState(stage, detail, runState);

          return (
            <Box
              key={stage}
              sx={{
                display: "flex",
                flexDirection: vertical ? "column" : "row",
                alignItems: "center",
                flex: vertical ? undefined : 1,
              }}
            >
              <WorkflowNode
                stage={stage}
                state={state}
                onFocusStage={handleStage}
                vertical={vertical}
              />
              {index < PIPELINE_STAGES.length - 1 ? (
                <Connector vertical={vertical} />
              ) : null}
            </Box>
          );
        })}
      </Stack>
    </Box>
  );
}
