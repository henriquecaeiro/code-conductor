import {
  Accordion,
  AccordionDetails,
  AccordionSummary,
  Box,
  LinearProgress,
  Stack,
  Typography,
} from "@mui/material";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import { labels } from "@/labels/pt";
import { stageLabel } from "@/utils/labels";
import { stageProgressState } from "@/features/session/workflowGraphState";
import { WorkflowStageChip } from "@/components/common/WorkflowStageChip";
import { RunStatusChip } from "@/components/common/RunStatusChip";
import { UsageSummary } from "@/components/common/UsageSummary";
import { ArtifactList } from "@/components/common/ArtifactList";
import { formatDateTime } from "@/utils/format";
import { abbreviateId } from "@/utils/id";
import type {
  ArtifactView,
  RunDetail,
  RunState,
  UsageReport,
  WorkflowStage,
} from "@/types/domain";

function StageProgress({
  stage,
  detail,
  runState,
}: {
  stage: WorkflowStage;
  detail: RunDetail;
  runState?: RunState | null;
}) {
  const progressState = stageProgressState(stage, detail, runState);

  const label =
    progressState === "complete"
      ? labels.runDetail.progressComplete
      : progressState === "pending"
        ? labels.runDetail.progressPending
        : progressState === "waiting_approval"
          ? labels.runDetail.progressWaitingApproval
          : labels.runDetail.progressIndeterminate;

  return (
    <Box sx={{ mb: 2 }}>
      <Typography variant="caption" color="text.secondary">
        {stageLabel(stage)} — {label}
      </Typography>
      <LinearProgress
        variant={
          progressState === "complete"
            ? "determinate"
            : progressState === "pending"
              ? "determinate"
              : "indeterminate"
        }
        value={
          progressState === "complete"
            ? 100
            : progressState === "pending"
              ? 0
              : undefined
        }
        sx={{ mt: 0.5, height: 6, borderRadius: 1 }}
        aria-label={`${stageLabel(stage)}: ${label}`}
      />
    </Box>
  );
}

export function SessionInspector({
  detail,
  runState,
  usage,
  artifacts,
  embedded = false,
}: {
  detail: RunDetail;
  runState?: RunState | null;
  usage?: UsageReport | null;
  artifacts: ArtifactView[];
  embedded?: boolean;
}) {
  const activeStep = runState?.active_step;

  const content = (
    <>
      {!embedded ? (
        <Typography variant="subtitle2" sx={{ mb: 2 }}>
          {labels.runDetail.inspector}
        </Typography>
      ) : null}

      <Stack spacing={1} sx={{ mb: 2 }}>
        <RunStatusChip status={detail.status} />
        <WorkflowStageChip stage={detail.current_stage} />
        <Typography variant="caption" color="text.secondary">
          ID: {abbreviateId(detail.run_id)}
        </Typography>
        <Typography variant="caption" color="text.secondary">
          {labels.runs.attempt}: {detail.attempt}/{detail.max_attempts}
        </Typography>
      </Stack>

      {runState?.steps.map((stage) => (
        <StageProgress
          key={stage.step_id}
          stage={stage.stage}
          detail={detail}
          runState={runState}
        />
      ))}

      {activeStep ? (
        <Box sx={{ mb: 2 }}>
          <Typography variant="caption" color="text.secondary">
            Provider / modelo
          </Typography>
          <Typography variant="body2">
            {activeStep.provider ?? "—"} / {activeStep.model ?? "—"}
          </Typography>
          {activeStep.tier ? (
            <Typography variant="caption" color="text.secondary">
              Tier: {activeStep.tier}
            </Typography>
          ) : null}
        </Box>
      ) : null}

      {detail.execution_configuration ? (
        <Accordion elevation={0} defaultExpanded>
          <AccordionSummary expandIcon={<ExpandMoreIcon />}>
            <Typography variant="caption">Configuração da sessão</Typography>
          </AccordionSummary>
          <AccordionDetails>
            <Typography variant="caption" sx={{ display: "block", mb: 1 }}>
              Modo:{" "}
              {detail.execution_configuration.mode === "automatic"
                ? "Automático"
                : "Personalizado"}
            </Typography>
            {detail.execution_configuration.stage_profiles.map((profile) => (
              <Typography
                key={profile.stage}
                variant="caption"
                color="text.secondary"
                sx={{ display: "block", mb: 0.5 }}
              >
                {stageLabel(profile.stage)}:{" "}
                {profile.effective_provider ?? profile.requested_provider ?? "—"} /{" "}
                {profile.effective_model ?? profile.requested_model ?? "—"} /{" "}
                {profile.effective_effort}
              </Typography>
            ))}
          </AccordionDetails>
        </Accordion>
      ) : null}

      <Accordion elevation={0} defaultExpanded={false}>
        <AccordionSummary expandIcon={<ExpandMoreIcon />}>
          <Typography variant="caption">{labels.runDetail.technicalDetails}</Typography>
        </AccordionSummary>
        <AccordionDetails>
          <Typography variant="caption" sx={{ display: "block" }}>
            {labels.runs.createdAt}: {formatDateTime(detail.created_at)}
          </Typography>
          <Typography variant="caption" sx={{ display: "block" }}>
            {labels.runs.updatedAt}: {formatDateTime(detail.updated_at)}
          </Typography>
          <Typography variant="caption" sx={{ display: "block" }}>
            {labels.runDetail.repositoryPath}: {detail.repository_path ?? "—"}
          </Typography>
          <Typography variant="caption" sx={{ display: "block" }}>
            {labels.runDetail.baseBranch}: {detail.base_branch ?? "—"}
          </Typography>
          <Typography variant="caption" sx={{ display: "block" }}>
            {labels.runDetail.taskBranch}: {detail.task_branch ?? "—"}
          </Typography>
          <Typography variant="caption" sx={{ display: "block" }}>
            {labels.runDetail.worktree}: {detail.worktree_path ?? "—"}
          </Typography>
          <Typography variant="caption" sx={{ display: "block" }}>
            {labels.runDetail.commitSha}: {detail.commit_sha ?? "—"}
          </Typography>
        </AccordionDetails>
      </Accordion>

      {usage ? (
        <Accordion elevation={0}>
          <AccordionSummary expandIcon={<ExpandMoreIcon />}>
            <Typography variant="caption">{labels.runDetail.usage}</Typography>
          </AccordionSummary>
          <AccordionDetails>
            <UsageSummary usage={usage} />
          </AccordionDetails>
        </Accordion>
      ) : null}

      {artifacts.length > 0 ? (
        <Accordion elevation={0}>
          <AccordionSummary expandIcon={<ExpandMoreIcon />}>
            <Typography variant="caption">{labels.runDetail.artifacts}</Typography>
          </AccordionSummary>
          <AccordionDetails>
            <ArtifactList artifacts={artifacts} />
          </AccordionDetails>
        </Accordion>
      ) : null}
    </>
  );

  if (embedded) {
    return (
      <Box
        sx={{
          maxHeight: { xs: "auto", lg: "calc(100vh - 380px)" },
          minHeight: 240,
          overflowY: "auto",
        }}
        aria-label={labels.runDetail.inspector}
      >
        {content}
      </Box>
    );
  }

  return (
    <Box
      sx={{
        p: 2,
        bgcolor: (theme) => theme.custom.surfaces.inspector,
        borderRadius: 2,
        border: 1,
        borderColor: "divider",
        height: { xs: "auto", lg: "calc(100vh - 320px)" },
        minHeight: 320,
        overflowY: "auto",
      }}
      aria-label={labels.runDetail.inspector}
    >
      {content}
    </Box>
  );
}
