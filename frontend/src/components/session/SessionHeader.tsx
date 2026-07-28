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
import { figmaTokens } from "@/app/theme/figmaTokens";
import { FigmaStatusPill } from "@/components/figma/FigmaStatusPill";
import { LiveConnectionIndicator } from "@/components/session/LiveConnectionIndicator";
import { abbreviateId } from "@/utils/id";
import { stageLabel } from "@/utils/labels";
import type { StreamConnectionState } from "@/features/events/useRunEventStream";
import type { RunDetail } from "@/types/domain";
import type { TaskSpecification } from "@/types/domain";

function statusVariant(status: RunDetail["status"]) {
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
      <Typography
        sx={{
          color: figmaTokens.accentCyan,
          fontWeight: 600,
          fontSize: "0.6875rem",
          letterSpacing: "0.04em",
          textTransform: "uppercase",
        }}
      >
        SESSION / {abbreviateId(detail.run_id)}
      </Typography>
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
        <Stack spacing={0.75} sx={{ minWidth: 0, flex: 1 }}>
          <Typography
            component="h1"
            sx={{
              color: figmaTokens.textPrimary,
              fontWeight: 700,
              fontSize: { xs: "1.25rem", md: "1.5rem" },
              lineHeight: 1.2,
            }}
            title={title}
          >
            {title}
          </Typography>
          <Stack
            direction="row"
            spacing={1}
            sx={{ flexWrap: "wrap", alignItems: "center" }}
          >
            <FigmaStatusPill
              label={labels.status[detail.status]}
              variant={statusVariant(detail.status)}
            />
            <Typography variant="caption" sx={{ color: figmaTokens.textSecondary }}>
              {stageLabel(detail.current_stage)} · live
            </Typography>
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
      anchor="right"
      open={open}
      onClose={onClose}
      slotProps={{
        paper: {
          sx: {
            width: { xs: "100%", sm: 400 },
            p: 2,
            bgcolor: figmaTokens.surface,
          },
        },
      }}
    >
      {children}
    </Drawer>
  );
}
