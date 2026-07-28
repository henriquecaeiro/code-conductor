import { Button, Stack, Typography } from "@mui/material";
import { Link as RouterLink } from "react-router-dom";
import { labels } from "@/labels/pt";

export function NotFoundPage() {
  return (
    <Stack spacing={2} sx={{ alignItems: "center", py: 8 }}>
      <Typography variant="h1">{labels.notFound.title}</Typography>
      <Typography variant="body1" color="text.secondary">
        {labels.notFound.message}
      </Typography>
      <Button component={RouterLink} to="/" variant="contained">
        {labels.notFound.backHome}
      </Button>
    </Stack>
  );
}
