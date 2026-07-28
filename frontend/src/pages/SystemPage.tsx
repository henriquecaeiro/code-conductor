import { Alert, Chip, Stack, Typography } from "@mui/material";
import { labels } from "@/labels/pt";
import { figmaTokens } from "@/app/theme/figmaTokens";
import { PageHero } from "@/components/figma/PageHero";
import { SurfaceCard } from "@/components/figma/SurfaceCard";
import { FigmaStatusPill } from "@/components/figma/FigmaStatusPill";
import { ProviderBadge } from "@/components/common/Badges";
import { ErrorState } from "@/components/feedback/StateViews";
import { PageSkeleton } from "@/components/feedback/Skeletons";
import { useReadiness, useRuntimeCatalog } from "@/features/system/hooks";

export function SystemPage() {
  const readinessQuery = useReadiness();
  const catalogQuery = useRuntimeCatalog();

  if (readinessQuery.isLoading) {
    return <PageSkeleton />;
  }

  if (readinessQuery.isError) {
    return (
      <ErrorState
        onRetry={() => {
          void readinessQuery.refetch();
        }}
      />
    );
  }

  const readiness = readinessQuery.data;

  return (
    <Stack spacing={3}>
      <PageHero eyebrow="SYSTEM" title={labels.system.title} showNewSession={false} />
      <Alert severity="warning">{labels.system.localWarning}</Alert>
      <SurfaceCard title={labels.system.apiHealth}>
        <Stack spacing={1}>
          <FigmaStatusPill
            label={
              readiness?.status === "ready"
                ? labels.system.ready
                : labels.system.degraded
            }
            variant={readiness?.status === "ready" ? "success" : "warning"}
          />
          <Typography variant="body2" sx={{ color: figmaTokens.textSecondary }}>
            {labels.system.database}:{" "}
            {readiness?.database ? labels.common.yes : labels.common.no}
          </Typography>
        </Stack>
      </SurfaceCard>
      <SurfaceCard title={labels.system.providers}>
        <Stack spacing={2}>
          {readiness?.providers.map((provider) => (
            <Stack key={provider.provider} spacing={0.5}>
              <Stack
                direction="row"
                spacing={1}
                sx={{ alignItems: "center", flexWrap: "wrap" }}
              >
                <ProviderBadge provider={provider.provider} />
                <Chip
                  size="small"
                  label={provider.installed ? labels.system.installed : "Não instalado"}
                />
                <FigmaStatusPill
                  label={
                    provider.authenticated
                      ? labels.system.authenticated
                      : "Não autenticado"
                  }
                  variant={provider.authenticated ? "success" : "muted"}
                />
              </Stack>
              {provider.version ? (
                <Typography variant="caption" sx={{ color: figmaTokens.textSecondary }}>
                  {labels.system.version}: {provider.version}
                </Typography>
              ) : null}
              {provider.available_models.length > 0 ? (
                <Typography variant="caption" sx={{ color: figmaTokens.textSecondary }}>
                  {labels.system.models}: {provider.available_models.join(", ")}
                </Typography>
              ) : null}
              {provider.limitations.length > 0 ? (
                <Typography variant="caption" sx={{ color: figmaTokens.textSecondary }}>
                  {labels.system.limitations}: {provider.limitations.join("; ")}
                </Typography>
              ) : null}
            </Stack>
          ))}
        </Stack>
      </SurfaceCard>
      <SurfaceCard title="Catálogo de runtime">
        <Stack spacing={2}>
          {catalogQuery.isLoading ? (
            <Typography variant="body2">Carregando catálogo…</Typography>
          ) : null}
          {catalogQuery.isError ? (
            <Alert
              severity="warning"
              action={
                <Typography
                  component="button"
                  onClick={() => catalogQuery.refetch()}
                  sx={{ cursor: "pointer", color: "inherit" }}
                >
                  Tentar novamente
                </Typography>
              }
            >
              Catálogo temporariamente indisponível.
            </Alert>
          ) : null}
          {catalogQuery.data?.providers.map((provider) => (
            <Stack key={provider.provider} spacing={0.75}>
              <Typography sx={{ fontWeight: 600 }}>{provider.provider}</Typography>
              {provider.models.map((model) => (
                <Typography
                  key={model.id}
                  variant="caption"
                  sx={{ color: figmaTokens.textSecondary }}
                >
                  {model.label} — esforços: {model.supported_efforts.join(", ")} —
                  padrão: {model.default_effort}
                </Typography>
              ))}
              {provider.limitations.map((limitation) => (
                <Typography
                  key={limitation}
                  variant="caption"
                  sx={{ color: figmaTokens.warning }}
                >
                  {limitation}
                </Typography>
              ))}
            </Stack>
          ))}
        </Stack>
      </SurfaceCard>
    </Stack>
  );
}
