import { Alert, Chip, Stack, Typography } from "@mui/material";
import { labels } from "@/labels/pt";
import { figmaTokens } from "@/app/theme/figmaTokens";
import { PageHero } from "@/components/figma/PageHero";
import { SurfaceCard } from "@/components/figma/SurfaceCard";
import { FigmaStatusPill } from "@/components/figma/FigmaStatusPill";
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
    </Stack>
  );
}
