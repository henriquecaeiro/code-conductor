import {
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  TextField,
  Typography,
  Alert,
} from "@mui/material";
import { useState } from "react";
import { labels } from "@/labels/pt";
import { approvalTypeLabel } from "@/utils/labels";
import type { ApprovalView } from "@/types/domain";

interface ApprovalDialogProps {
  open: boolean;
  approval: ApprovalView | null;
  mode: "approve" | "reject";
  loading?: boolean;
  error?: string | null;
  onClose: () => void;
  onConfirm: (payload: { decided_by: string; comment?: string }) => void;
}

export function ApprovalDialog({
  open,
  approval,
  mode,
  loading = false,
  error,
  onClose,
  onConfirm,
}: ApprovalDialogProps) {
  const [decidedBy, setDecidedBy] = useState("operador");
  const [comment, setComment] = useState("");
  const [commitConfirm, setCommitConfirm] = useState("");

  const isCommit = approval?.approval_type === "commit";
  const commitAuthorized = commitConfirm === "AUTORIZAR";

  const canSubmit =
    decidedBy.trim().length > 0 &&
    !loading &&
    (!isCommit || mode === "reject" || commitAuthorized);

  const handleClose = () => {
    setComment("");
    setCommitConfirm("");
    onClose();
  };

  const handleConfirm = () => {
    onConfirm({
      decided_by: decidedBy.trim(),
      comment: comment.trim() || undefined,
    });
  };

  return (
    <Dialog
      open={open}
      onClose={handleClose}
      fullWidth
      maxWidth="sm"
      aria-labelledby="approval-dialog-title"
    >
      <DialogTitle id="approval-dialog-title">
        {mode === "approve" ? labels.approvals.approve : labels.approvals.reject}
        {approval ? ` — ${approvalTypeLabel(approval.approval_type)}` : ""}
      </DialogTitle>
      <DialogContent>
        {error ? (
          <Alert severity="error" sx={{ mb: 2 }}>
            {error}
          </Alert>
        ) : null}
        {approval ? (
          <Typography variant="body2" sx={{ mb: 2 }}>
            {approval.message}
          </Typography>
        ) : null}
        {mode === "approve" ? (
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            {labels.approvals.approveConfirm}
          </Typography>
        ) : (
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            {labels.approvals.rejectConfirm}
          </Typography>
        )}
        {isCommit && mode === "approve" ? (
          <Alert severity="warning" sx={{ mb: 2 }}>
            {labels.approvals.commitWarning}
          </Alert>
        ) : null}
        <TextField
          fullWidth
          margin="dense"
          label={labels.approvals.decidedByLabel}
          helperText={labels.approvals.decidedByHelp}
          value={decidedBy}
          onChange={(event) => setDecidedBy(event.target.value)}
          required
        />
        <TextField
          fullWidth
          margin="dense"
          label={labels.approvals.commentLabel}
          value={comment}
          onChange={(event) => setComment(event.target.value)}
          multiline
          minRows={2}
        />
        {isCommit && mode === "approve" ? (
          <TextField
            fullWidth
            margin="dense"
            label={labels.approvals.commitConfirmText}
            value={commitConfirm}
            onChange={(event) => setCommitConfirm(event.target.value)}
            required
          />
        ) : null}
      </DialogContent>
      <DialogActions>
        <Button onClick={handleClose} disabled={loading}>
          {labels.common.cancel}
        </Button>
        <Button
          onClick={handleConfirm}
          disabled={!canSubmit}
          color={mode === "approve" ? "success" : "error"}
          variant="contained"
        >
          {mode === "approve" ? labels.approvals.approve : labels.approvals.reject}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
