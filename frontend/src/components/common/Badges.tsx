import { Chip } from "@mui/material";

export function ProviderBadge({ provider }: { provider: string }) {
  return (
    <Chip
      size="small"
      label={provider}
      variant="outlined"
      aria-label={`Provider: ${provider}`}
    />
  );
}

export function ModelBadge({ model }: { model: string }) {
  return (
    <Chip
      size="small"
      label={model}
      color="primary"
      variant="outlined"
      aria-label={`Modelo: ${model}`}
    />
  );
}

export function AgentBadge({ role }: { role: string }) {
  return (
    <Chip
      size="small"
      label={role.replaceAll("_", " ")}
      aria-label={`Agente: ${role}`}
    />
  );
}
