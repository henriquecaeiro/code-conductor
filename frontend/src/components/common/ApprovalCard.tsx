import { Chip, Stack, Typography } from "@mui/material";
import { labels } from "@/labels/pt";
import { approvalTypeLabel } from "@/utils/labels";
import { formatDateTime } from "@/utils/format";
import { abbreviateId } from "@/utils/id";
import type { ApprovalView } from "@/types/domain";

export function ApprovalCard({
  approval,
  onDecide,
}: {
  approval: ApprovalView;
  onDecide?: (approval: ApprovalView) => void;
}) {
  const isCommit = approval.approval_type === "commit";
  const isPending = approval.status === "pending";

  return (
    <Stack
      spacing={1}
      sx={{
        p: 2,
        border: isCommit ? 2 : 1,
        borderColor: isCommit ? "warning.main" : "divider",
        borderRadius: 2,
        bgcolor: "background.paper",
      }}
    >
      <Stack
        direction="row"
        spacing={1}
        sx={{ flexWrap: "wrap", alignItems: "center" }}
      >
        <Typography variant="subtitle2">
          {approvalTypeLabel(approval.approval_type)}
        </Typography>
        <Chip
          size="small"
          label={
            labels.approvalStatus[
              approval.status as keyof typeof labels.approvalStatus
            ] ?? approval.status
          }
          color={
            approval.status === "approved"
              ? "success"
              : approval.status === "rejected"
                ? "error"
                : "warning"
          }
        />
        {isCommit ? <Chip size="small" color="warning" label="Sensível" /> : null}
      </Stack>
      <Typography variant="body2" color="text.secondary">
        Execução: {abbreviateId(approval.run_id)}
      </Typography>
      <Typography variant="body2">{approval.message}</Typography>
      <Typography variant="caption" color="text.secondary">
        {labels.approvals.requestedAt}: {formatDateTime(approval.requested_at)}
      </Typography>
      {isPending && onDecide ? (
        <Stack direction="row" spacing={1}>
          <Chip
            label={labels.approvals.approve}
            color="success"
            onClick={() => onDecide(approval)}
            clickable
            aria-label={`${labels.approvals.approve} ${approvalTypeLabel(approval.approval_type)}`}
          />
        </Stack>
      ) : null}
    </Stack>
  );
}
