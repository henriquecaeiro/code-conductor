import {
  List,
  ListItem,
  ListItemIcon,
  ListItemText,
  Chip,
  Stack,
  Typography,
} from "@mui/material";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import CancelIcon from "@mui/icons-material/Cancel";

export function AcceptanceCriteriaList({
  criteria,
}: {
  criteria: Array<{
    criterion_id: string;
    description: string;
    verification?: string;
    status?: string;
    details?: string;
  }>;
}) {
  return (
    <List dense aria-label="Critérios de aceite">
      {criteria.map((criterion) => {
        const passed = criterion.status === "passed";

        return (
          <ListItem key={criterion.criterion_id} alignItems="flex-start">
            <ListItemIcon sx={{ minWidth: 36 }}>
              {criterion.status ? (
                passed ? (
                  <CheckCircleIcon color="success" fontSize="small" />
                ) : (
                  <CancelIcon color="error" fontSize="small" />
                )
              ) : (
                <CheckCircleIcon color="disabled" fontSize="small" />
              )}
            </ListItemIcon>
            <ListItemText
              primary={
                <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
                  <Typography variant="body2" sx={{ fontWeight: 600 }}>
                    {criterion.criterion_id}
                  </Typography>
                  {criterion.status ? (
                    <Chip
                      size="small"
                      label={criterion.status}
                      color={passed ? "success" : "error"}
                    />
                  ) : null}
                </Stack>
              }
              secondary={
                <>
                  {criterion.description}
                  {criterion.verification ? (
                    <Typography variant="caption" sx={{ display: "block", mt: 0.5 }}>
                      Verificação: {criterion.verification}
                    </Typography>
                  ) : null}
                  {criterion.details ? (
                    <Typography variant="caption" sx={{ display: "block", mt: 0.5 }}>
                      {criterion.details}
                    </Typography>
                  ) : null}
                </>
              }
            />
          </ListItem>
        );
      })}
    </List>
  );
}
