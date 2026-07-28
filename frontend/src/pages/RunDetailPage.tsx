import { SessionWorkspace } from "@/components/session/SessionWorkspace";
import { useParams } from "react-router-dom";

export function RunDetailPage() {
  const { runId = "" } = useParams();

  return <SessionWorkspace runId={runId} />;
}
