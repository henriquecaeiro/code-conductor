import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  Stack,
  Typography,
  Card,
  CardContent,
} from "@mui/material";
import { useTheme } from "@mui/material/styles";
import useMediaQuery from "@mui/material/useMediaQuery";
import { labels } from "@/labels/pt";
import { formatBytes, formatDateTime } from "@/utils/format";
import { AgentBadge } from "./Badges";
import type { ArtifactView } from "@/types/domain";

export function ArtifactList({ artifacts }: { artifacts: ArtifactView[] }) {
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down("md"));

  if (artifacts.length === 0) {
    return (
      <Typography variant="body2" color="text.secondary">
        {labels.runDetail.noArtifacts}
      </Typography>
    );
  }

  if (isMobile) {
    return (
      <Stack spacing={1}>
        {artifacts.map((artifact) => (
          <Card key={artifact.artifact_id} variant="outlined">
            <CardContent>
              <Typography variant="subtitle2">{artifact.artifact_id}</Typography>
              <Typography variant="body2">{artifact.artifact_type}</Typography>
              <Typography variant="caption" color="text.secondary">
                {formatBytes(artifact.size_bytes)} ·{" "}
                {formatDateTime(artifact.created_at)}
              </Typography>
            </CardContent>
          </Card>
        ))}
      </Stack>
    );
  }

  return (
    <Table size="small" aria-label={labels.runDetail.artifacts}>
      <TableHead>
        <TableRow>
          <TableCell>{labels.artifacts.id}</TableCell>
          <TableCell>{labels.artifacts.type}</TableCell>
          <TableCell>{labels.artifacts.agent}</TableCell>
          <TableCell>{labels.artifacts.size}</TableCell>
          <TableCell>{labels.artifacts.hash}</TableCell>
          <TableCell>{labels.artifacts.date}</TableCell>
        </TableRow>
      </TableHead>
      <TableBody>
        {artifacts.map((artifact) => (
          <TableRow key={artifact.artifact_id}>
            <TableCell>{artifact.artifact_id}</TableCell>
            <TableCell>{artifact.artifact_type}</TableCell>
            <TableCell>
              {artifact.agent_role ? <AgentBadge role={artifact.agent_role} /> : "—"}
            </TableCell>
            <TableCell>{formatBytes(artifact.size_bytes)}</TableCell>
            <TableCell>{artifact.sha256 ?? "—"}</TableCell>
            <TableCell>{formatDateTime(artifact.created_at)}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
