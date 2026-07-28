import { useCallback, useEffect, useRef, useState } from "react";
import { Box, Button, Paper, Stack, Typography } from "@mui/material";
import { labels } from "@/labels/pt";
import { buildConversation } from "@/features/session/buildConversation";
import type { ConversationMessage } from "@/features/session/types";
import {
  ApprovalMessageView,
  CancelledMessageView,
  ErrorMessageView,
  FinalSummaryMessageView,
  ImplementationMessageView,
  InvestigationMessageView,
  ProgressMessageView,
  ReviewMessageView,
  SystemMessageView,
  TaskSpecificationMessageView,
  UserMessage,
} from "@/components/session/ConversationMessages";
import type { ApprovalView, EventView, RunDetail, RunState } from "@/types/domain";

function renderMessage(
  message: ConversationMessage,
  handlers: {
    onApprove: (approvalId: string) => void;
    onReject: (approvalId: string) => void;
    approvalLoading: boolean;
  },
) {
  switch (message.kind) {
    case "user_request":
      return (
        <UserMessage
          anchorId={message.anchorId}
          content={message.content}
          timestamp={message.timestamp}
        />
      );
    case "task_specification":
      return (
        <TaskSpecificationMessageView
          anchorId={message.anchorId}
          specification={message.specification}
          stepMeta={message.stepMeta}
          operationalEvents={message.operationalEvents}
          timestamp={message.timestamp}
        />
      );
    case "investigation_report":
      return (
        <InvestigationMessageView
          anchorId={message.anchorId}
          report={message.report}
          stepMeta={message.stepMeta}
          operationalEvents={message.operationalEvents}
          timestamp={message.timestamp}
        />
      );
    case "implementation_report":
      return (
        <ImplementationMessageView
          anchorId={message.anchorId}
          report={message.report}
          stepMeta={message.stepMeta}
          operationalEvents={message.operationalEvents}
          timestamp={message.timestamp}
        />
      );
    case "review_report":
      return (
        <ReviewMessageView
          anchorId={message.anchorId}
          report={message.report}
          stepMeta={message.stepMeta}
          operationalEvents={message.operationalEvents}
          timestamp={message.timestamp}
        />
      );
    case "final_summary":
      return (
        <FinalSummaryMessageView
          anchorId={message.anchorId}
          summary={message.summary}
          timestamp={message.timestamp}
        />
      );
    case "approval_pending":
      return (
        <ApprovalMessageView
          anchorId={message.anchorId}
          approval={message.approval}
          onApprove={() => handlers.onApprove(message.approval.approval_id)}
          onReject={() => handlers.onReject(message.approval.approval_id)}
          loading={handlers.approvalLoading}
        />
      );
    case "approval_approved":
    case "approval_rejected":
      return (
        <ApprovalMessageView anchorId={message.anchorId} approval={message.approval} />
      );
    case "system":
      return (
        <SystemMessageView anchorId={message.anchorId} content={message.content} />
      );
    case "run_failed":
      return (
        <ErrorMessageView
          anchorId={message.anchorId}
          error={message.error}
          timestamp={message.timestamp}
        />
      );
    case "run_cancelled":
      return (
        <CancelledMessageView
          anchorId={message.anchorId}
          reason={message.reason}
          timestamp={message.timestamp}
        />
      );
    case "progress":
      return (
        <ProgressMessageView
          anchorId={message.anchorId}
          message={message.message}
          stage={message.stage}
        />
      );
    default:
      return null;
  }
}

export function ConversationComposerState() {
  return (
    <Paper
      elevation={0}
      sx={{
        p: 2,
        mt: 2,
        border: 1,
        borderColor: "divider",
        bgcolor: "action.hover",
      }}
    >
      <Typography variant="caption" color="text.secondary">
        {labels.runDetail.composerDisabled}
      </Typography>
    </Paper>
  );
}

export function SessionChat({
  detail,
  approvals,
  events,
  runState,
  onApprove,
  onReject,
  approvalLoading,
  scrollToAnchor,
  embedded = false,
}: {
  detail: RunDetail;
  approvals: ApprovalView[];
  events: EventView[];
  runState?: RunState | null;
  onApprove: (approvalId: string) => void;
  onReject: (approvalId: string) => void;
  approvalLoading: boolean;
  scrollToAnchor?: string | null;
  embedded?: boolean;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [nearBottom, setNearBottom] = useState(true);
  const [pendingScrollCount, setPendingScrollCount] = useState(0);
  const messages = buildConversation({ detail, approvals, events, runState });

  const scrollToBottom = useCallback(() => {
    const el = containerRef.current;

    if (el) {
      el.scrollTop = el.scrollHeight;
      setPendingScrollCount(0);
    }
  }, []);

  const scrollToId = useCallback((anchorId: string) => {
    const el = document.getElementById(anchorId);

    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, []);

  useEffect(() => {
    if (scrollToAnchor) {
      scrollToId(scrollToAnchor);
    }
  }, [scrollToAnchor, scrollToId]);

  useEffect(() => {
    if (nearBottom) {
      scrollToBottom();
      return;
    }

    // Track unread updates when the operator is reading history.
    // eslint-disable-next-line react-hooks/set-state-in-effect -- intentional UI feedback
    setPendingScrollCount((count) => count + 1);
  }, [messages.length, nearBottom, scrollToBottom]);

  const handleScroll = () => {
    const el = containerRef.current;

    if (!el) {
      return;
    }

    const distance = el.scrollHeight - el.scrollTop - el.clientHeight;
    const isNear = distance < 120;
    setNearBottom(isNear);

    if (isNear) {
      setPendingScrollCount(0);
    }
  };

  return (
    <Box sx={{ position: "relative", flex: 1, minHeight: 0 }}>
      <Box
        ref={containerRef}
        onScroll={handleScroll}
        aria-label={labels.session.chat}
        role="log"
        aria-live="polite"
        sx={{
          height: embedded
            ? { xs: "45vh", md: "calc(100vh - 380px)" }
            : { xs: "50vh", md: "calc(100vh - 320px)" },
          minHeight: 280,
          overflowY: "auto",
          pr: embedded ? 0 : 1,
          bgcolor: embedded ? "transparent" : (theme) => theme.custom.surfaces.chat,
          borderRadius: embedded ? 0 : 2,
          border: embedded ? 0 : 1,
          borderColor: embedded ? "transparent" : "divider",
          p: embedded ? 0 : 2,
        }}
      >
        <Stack spacing={0}>
          {messages.map((message) => (
            <Box key={message.id}>
              {renderMessage(message, {
                onApprove,
                onReject,
                approvalLoading,
              })}
            </Box>
          ))}
        </Stack>
        <ConversationComposerState />
      </Box>
      {!nearBottom && pendingScrollCount > 0 ? (
        <Button
          size="small"
          variant="contained"
          onClick={scrollToBottom}
          sx={{
            position: "absolute",
            bottom: 16,
            right: 16,
            zIndex: 1,
          }}
        >
          {labels.common.newUpdates}
        </Button>
      ) : null}
    </Box>
  );
}
