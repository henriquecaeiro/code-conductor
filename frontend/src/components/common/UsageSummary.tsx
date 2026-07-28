import { Chip, Stack, Typography } from "@mui/material";
import { labels } from "@/labels/pt";
import { formatCostUsd, formatDurationMs } from "@/utils/format";
import { ProviderBadge, ModelBadge } from "./Badges";
import type { UsageReport } from "@/types/domain";

export function UsageSummary({ usage }: { usage: UsageReport }) {
  const costLabel =
    usage.total_cost_usd === null
      ? labels.common.unknownCost
      : formatCostUsd(usage.total_cost_usd);

  return (
    <Stack spacing={2}>
      <Stack direction="row" spacing={1} sx={{ flexWrap: "wrap" }}>
        <Chip
          label={`${labels.usage.providerCalls}: ${String(usage.provider_calls)}`}
        />
        <Chip label={`${labels.usage.premiumCalls}: ${String(usage.premium_calls)}`} />
        <Chip label={`${labels.usage.failures}: ${String(usage.failures)}`} />
        <Chip
          label={`${labels.usage.inputTokens}: ${String(usage.total_input_tokens)}`}
        />
        <Chip
          label={`${labels.usage.outputTokens}: ${String(usage.total_output_tokens)}`}
        />
        <Chip
          label={`${labels.usage.duration}: ${formatDurationMs(usage.total_duration_ms)}`}
        />
        <Chip label={`${labels.usage.cost}: ${costLabel}`} />
      </Stack>
      <Typography variant="caption" color="text.secondary">
        {labels.usage.limits}: {String(usage.maximum_provider_calls)} chamadas ·{" "}
        {String(usage.maximum_premium_calls)} premium
      </Typography>
      <Stack spacing={1}>
        {usage.entries.map((entry, index) => (
          <Stack
            key={`${entry.provider}-${entry.model}-${String(index)}`}
            direction="row"
            spacing={1}
            sx={{ flexWrap: "wrap", alignItems: "center" }}
          >
            <ProviderBadge provider={entry.provider} />
            <ModelBadge model={entry.model} />
            {entry.tier ? <Chip size="small" label={entry.tier} /> : null}
            <Chip
              size="small"
              label={entry.succeeded ? "OK" : "Falha"}
              color={entry.succeeded ? "success" : "error"}
            />
            <Typography variant="caption">
              {formatDurationMs(entry.duration_ms)}
            </Typography>
            {entry.cost_usd !== null ? (
              <Typography variant="caption">{formatCostUsd(entry.cost_usd)}</Typography>
            ) : null}
          </Stack>
        ))}
      </Stack>
    </Stack>
  );
}
