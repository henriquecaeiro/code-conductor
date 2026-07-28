import { useCallback, useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { queryKeys } from "@/api/queryKeys";
import type { EventView } from "@/types/domain";

export type StreamConnectionState = "connecting" | "live" | "reconnecting" | "offline";

interface UseRunEventStreamOptions {
  enabled?: boolean;
  onEvent?: (event: EventView) => void;
}

const MAX_RECONNECT_ATTEMPTS = 8;
const BASE_RECONNECT_MS = 1000;

function parseSsePayload(data: string): EventView | null {
  try {
    return JSON.parse(data) as EventView;
  } catch {
    return null;
  }
}

function resolveStreamBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL;

  if (configured) {
    return configured;
  }

  return "";
}

export function useRunEventStream(
  runId: string,
  options: UseRunEventStreamOptions = {},
) {
  const { enabled = true, onEvent } = options;
  const queryClient = useQueryClient();
  const [events, setEvents] = useState<EventView[]>([]);
  const [connectionState, setConnectionState] =
    useState<StreamConnectionState>("connecting");
  const lastSequenceRef = useRef(0);
  const seenSequencesRef = useRef<Set<number>>(new Set());
  const reconnectAttemptsRef = useRef(0);
  const eventSourceRef = useRef<EventSource | null>(null);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const connectRef = useRef<() => void>(() => undefined);

  const invalidateRunQueries = useCallback(() => {
    void queryClient.invalidateQueries({
      queryKey: queryKeys.runs.detail(runId),
    });
    void queryClient.invalidateQueries({
      queryKey: queryKeys.runs.state(runId),
    });
    void queryClient.invalidateQueries({
      queryKey: queryKeys.runs.approvals(runId),
    });
    void queryClient.invalidateQueries({
      queryKey: queryKeys.runs.events(runId),
    });
    void queryClient.invalidateQueries({ queryKey: queryKeys.runs.all() });
  }, [queryClient, runId]);

  const mergeEvent = useCallback(
    (event: EventView) => {
      if (seenSequencesRef.current.has(event.sequence)) {
        return;
      }

      seenSequencesRef.current.add(event.sequence);
      lastSequenceRef.current = Math.max(lastSequenceRef.current, event.sequence);

      setEvents((current) => {
        const next = [...current, event].sort((a, b) => a.sequence - b.sequence);

        return next;
      });

      onEvent?.(event);

      if (
        event.event_type === "approval_required" ||
        event.event_type === "approval_approved" ||
        event.event_type === "approval_rejected" ||
        event.event_type === "run_completed" ||
        event.event_type === "run_failed" ||
        event.event_type === "run_cancelled" ||
        event.event_type === "step_completed"
      ) {
        invalidateRunQueries();
      }
    },
    [invalidateRunQueries, onEvent],
  );

  const connect = useCallback(() => {
    if (!enabled || !runId) {
      return;
    }

    const after = lastSequenceRef.current;
    const baseUrl = resolveStreamBaseUrl();
    const path = `/api/v1/runs/${runId}/events/stream${
      after > 0 ? `?after=${String(after)}` : ""
    }`;
    const url = baseUrl ? `${baseUrl}${path}` : path;

    eventSourceRef.current?.close();

    setConnectionState(
      reconnectAttemptsRef.current > 0 ? "reconnecting" : "connecting",
    );

    const source = new EventSource(url);
    eventSourceRef.current = source;

    source.onopen = () => {
      reconnectAttemptsRef.current = 0;
      setConnectionState("live");
    };

    source.onmessage = (message) => {
      const event = parseSsePayload(message.data);

      if (event) {
        mergeEvent(event);
      }
    };

    source.addEventListener("approval_required", (raw) => {
      const messageEvent = raw as MessageEvent<string>;
      const event = parseSsePayload(messageEvent.data);

      if (event) {
        mergeEvent(event);
      }
    });

    source.onerror = () => {
      source.close();
      eventSourceRef.current = null;

      if (reconnectAttemptsRef.current >= MAX_RECONNECT_ATTEMPTS) {
        setConnectionState("offline");

        return;
      }

      reconnectAttemptsRef.current += 1;
      setConnectionState("reconnecting");

      const delay = BASE_RECONNECT_MS * Math.pow(2, reconnectAttemptsRef.current - 1);

      reconnectTimerRef.current = setTimeout(
        () => {
          connectRef.current();
        },
        Math.min(delay, 30_000),
      );
    };
  }, [enabled, mergeEvent, runId]);

  useEffect(() => {
    connectRef.current = connect;
  }, [connect]);

  useEffect(() => {
    if (!enabled || !runId) {
      return;
    }

    connect();

    return () => {
      eventSourceRef.current?.close();
      eventSourceRef.current = null;

      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current);
      }
    };
  }, [connect, enabled, runId]);

  const seedEvents = useCallback((initial: EventView[]) => {
    const sorted = [...initial].sort((a, b) => a.sequence - b.sequence);

    for (const event of sorted) {
      seenSequencesRef.current.add(event.sequence);
      lastSequenceRef.current = Math.max(lastSequenceRef.current, event.sequence);
    }

    setEvents(sorted);
  }, []);

  return {
    events,
    connectionState,
    seedEvents,
    reconnect: connect,
  };
}
