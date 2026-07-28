import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { Snackbar, Alert } from "@mui/material";

interface SnackbarState {
  message: string;
  severity: "success" | "error" | "info" | "warning";
}

interface SnackbarContextValue {
  showMessage: (message: string, severity?: SnackbarState["severity"]) => void;
}

const SnackbarContext = createContext<SnackbarContextValue | null>(null);

export function SnackbarProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<SnackbarState | null>(null);

  const showMessage = useCallback(
    (message: string, severity: SnackbarState["severity"] = "info") => {
      setState({ message, severity });
    },
    [],
  );

  const value = useMemo(() => ({ showMessage }), [showMessage]);

  return (
    <SnackbarContext.Provider value={value}>
      {children}
      <Snackbar
        open={Boolean(state)}
        autoHideDuration={5000}
        onClose={() => setState(null)}
        anchorOrigin={{ vertical: "bottom", horizontal: "center" }}
      >
        {state ? (
          <Alert
            onClose={() => setState(null)}
            severity={state.severity}
            variant="filled"
          >
            {state.message}
          </Alert>
        ) : undefined}
      </Snackbar>
    </SnackbarContext.Provider>
  );
}

export function useSnackbar() {
  const context = useContext(SnackbarContext);

  if (!context) {
    throw new Error("useSnackbar must be used within SnackbarProvider");
  }

  return context;
}
