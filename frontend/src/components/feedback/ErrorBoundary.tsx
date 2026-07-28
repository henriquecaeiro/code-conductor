import { Component, type ErrorInfo, type ReactNode } from "react";
import { Alert, Button, Stack } from "@mui/material";
import { labels } from "@/labels/pt";

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false };

  static getDerivedStateFromError(): State {
    return { hasError: true };
  }

  componentDidCatch(_error: Error, _info: ErrorInfo) {
    // Errors are surfaced in the UI; avoid logging sensitive payloads.
  }

  render() {
    if (this.state.hasError) {
      return (
        <Stack spacing={2} sx={{ p: 4 }}>
          <Alert severity="error">{labels.errors.generic}</Alert>
          <Button onClick={() => this.setState({ hasError: false })}>
            {labels.common.retry}
          </Button>
        </Stack>
      );
    }

    return this.props.children;
  }
}
