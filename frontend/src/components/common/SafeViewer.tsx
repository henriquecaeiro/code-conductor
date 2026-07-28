import { Box, Typography } from "@mui/material";

export function SafeTextBlock({ content, title }: { content: string; title?: string }) {
  return (
    <Box sx={{ mb: 2 }}>
      {title ? (
        <Typography variant="subtitle2" gutterBottom>
          {title}
        </Typography>
      ) : null}
      <Box
        component="pre"
        sx={{
          p: 2,
          bgcolor: "action.hover",
          borderRadius: 1,
          overflow: "auto",
          maxHeight: 400,
          fontFamily: "ui-monospace, monospace",
          fontSize: "0.8125rem",
          whiteSpace: "pre-wrap",
          wordBreak: "break-word",
        }}
      >
        {content}
      </Box>
    </Box>
  );
}

export function JsonViewer({ data, title }: { data: unknown; title?: string }) {
  const content = JSON.stringify(data, null, 2);

  return <SafeTextBlock content={content} title={title} />;
}
