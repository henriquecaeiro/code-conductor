import { Alert, Chip, Paper, Stack, Typography } from "@mui/material";
import { labels } from "@/labels/pt";
import { PageHeader } from "@/components/layout/PageHeader";
import { ProviderBadge } from "@/components/common/Badges";
import { ErrorState } from "@/components/feedback/StateViews";
import { PageSkeleton } from "@/components/feedback/Skeletons";
import { useReadiness } from "@/features/system/hooks";

export function SystemPage() {
  const readinessQuery = useReadiness();

  if (readinessQuery.isLoading) {
    return <PageSkeleton />;
  }

  if (readinessQuery.isError) {
    return <ErrorState onRetry={() => readinessQuery.refetch()} />;
  }

  const readiness = readinessQuery.data;

  return (
    <Stack spacing={3}>
      <PageHeader
        title={labels.system.title}
        breadcrumbs={[
          { label: labels.nav.dashboard, to: "/" },
          { label: labels.system.title },
        ]}
      />
      <Alert severity="warning">{labels.system.localWarning}</Alert>
      <Paper sx={{ p: 2 }}>
        <Stack spacing={1}>
          <Typography variant="h3">{labels.system.apiHealth}</Typography>
          <Chip
            label={
              readiness?.status === "ready"
                ? labels.system.ready
                : labels.system.degraded
            }
            color={readiness?.status === "ready" ? "success" : "warning"}
          />
          <Typography variant="body2">
            {labels.system.database}:{" "}
            {readiness?.database ? labels.common.yes : labels.common.no}
          </Typography>
        </Stack>
      </Paper>
      <Paper sx={{ p: 2 }}>
        <Typography variant="h3" gutterBottom>
          {labels.system.providers}
        </Typography>
        <Stack spacing={2}>
          {readiness?.providers.map((provider) => (
            <Stack key={provider.provider} spacing={0.5}>
              <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
                <ProviderBadge provider={provider.provider} />
                <Chip
                  size="small"
                  label={provider.installed ? labels.system.installed : "Não instalado"}
                />
                <Chip
                  size="small"
                  label={
                    provider.authenticated
                      ? labels.system.authenticated
                      : "Não autenticado"
                  }
                  color={provider.authenticated ? "success" : "default"}
                />
              </Stack>
              {provider.version ? (
                <Typography variant="caption">
                  {labels.system.version}: {provider.version}
                </Typography>
              ) : null}
              {provider.available_models.length > 0 ? (
                <Typography variant="caption">
                  {labels.system.models}: {provider.available_models.join(", ")}
                </Typography>
              ) : null}
              {provider.limitations.length > 0 ? (
                <Typography variant="caption" color="text.secondary">
                  {labels.system.limitations}: {provider.limitations.join("; ")}
                </Typography>
              ) : null}
            </Stack>
          ))}
        </Stack>
      </Paper>
    </Stack>
  );
}
