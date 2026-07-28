import {
  Button,
  Drawer,
  IconButton,
  Stack,
  Typography,
  useMediaQuery,
  useTheme,
} from "@mui/material";
import InfoOutlinedIcon from "@mui/icons-material/InfoOutlined";
import { labels } from "@/labels/pt";
import { RunStatusChip } from "@/components/common/RunStatusChip";
import { WorkflowStageChip } from "@/components/common/WorkflowStageChip";
import { LiveConnectionIndicator } from "@/components/session/LiveConnectionIndicator";
import type { StreamConnectionState } from "@/features/events/useRunEventStream";
import type { RunDetail } from "@/types/domain";
import type { TaskSpecification } from "@/types/domain";

export function SessionHeader({
  detail,
  connectionState,
  onRefresh,
  onCancel,
  onResume,
  onOpenInspector,
  inspectorOpen,
  actionsDisabled,
}: {
  detail: RunDetail;
  connectionState: StreamConnectionState;
  onRefresh: () => void;
  onCancel: () => void;
  onResume: () => void;
  onOpenInspector: () => void;
  inspectorOpen: boolean;
  actionsDisabled?: boolean;
}) {
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down("lg"));
  const spec = detail.task_specification as TaskSpecification | null;
  const title = spec?.title ?? detail.user_request.slice(0, 80);

  return (
    <Stack spacing={1.5}>
      <Stack
        direction="row"
        spacing={1}
        sx={{
          flexWrap: "wrap",
          gap: 1,
          alignItems: "flex-start",
          justifyContent: "space-between",
        }}
      >
        <Stack spacing={0.5} sx={{ minWidth: 0, flex: 1 }}>
          <Typography variant="h2" noWrap title={title}>
            {title}
          </Typography>
          <Stack
            direction="row"
            spacing={1}
            sx={{ flexWrap: "wrap", alignItems: "center" }}
          >
            <RunStatusChip status={detail.status} />
            <WorkflowStageChip stage={detail.current_stage} />
            <LiveConnectionIndicator state={connectionState} />
          </Stack>
        </Stack>
        <Stack direction="row" spacing={1} sx={{ flexWrap: "wrap" }}>
          <Button size="small" onClick={onRefresh} disabled={actionsDisabled}>
            {labels.common.refresh}
          </Button>
          {detail.status !== "cancelled" && detail.status !== "completed" ? (
            <Button
              size="small"
              color="warning"
              onClick={onCancel}
              disabled={actionsDisabled}
            >
              {labels.runs.cancelRun}
            </Button>
          ) : null}
          {detail.status !== "completed" && detail.status !== "cancelled" ? (
            <Button size="small" onClick={onResume} disabled={actionsDisabled}>
              {labels.runs.resumeRun}
            </Button>
          ) : null}
          {isMobile ? (
            <IconButton
              aria-label={
                inspectorOpen
                  ? labels.runDetail.closeInspector
                  : labels.runDetail.openInspector
              }
              onClick={onOpenInspector}
            >
              <InfoOutlinedIcon />
            </IconButton>
          ) : null}
        </Stack>
      </Stack>
    </Stack>
  );
}

export function MobileInspectorDrawer({
  open,
  onClose,
  children,
}: {
  open: boolean;
  onClose: () => void;
  children: React.ReactNode;
}) {
  return (
    <Drawer
      anchor="bottom"
      open={open}
      onClose={onClose}
      slotProps={{
        paper: {
          sx: { maxHeight: "80vh", borderTopLeftRadius: 16, borderTopRightRadius: 16 },
        },
      }}
    >
      <Stack sx={{ p: 2 }}>{children}</Stack>
    </Drawer>
  );
}
