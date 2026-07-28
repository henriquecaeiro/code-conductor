import { Box } from "@mui/material";
import { figmaTokens } from "@/app/theme/figmaTokens";
import type { RunSummary } from "@/types/domain";

const DAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function runsByWeekday(runs: RunSummary[]): number[] {
  const counts = Array.from({ length: 7 }, () => 0);

  for (const run of runs) {
    const day = new Date(run.updated_at).getDay();
    const index = day === 0 ? 6 : day - 1;
    counts[index] += 1;
  }

  return counts;
}

export function ExecutionPulseChart({ runs }: { runs: RunSummary[] }) {
  const counts = runsByWeekday(runs);
  const max = Math.max(...counts, 1);

  return (
    <Box
      role="img"
      aria-label="Execution pulse chart"
      sx={{
        display: "flex",
        alignItems: "flex-end",
        gap: 1.5,
        height: 120,
        mt: 1,
      }}
    >
      {counts.map((count, index) => {
        const height = Math.max(12, (count / max) * 100);

        return (
          <Box
            key={DAY_LABELS[index]}
            sx={{
              flex: 1,
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              gap: 0.75,
            }}
          >
            <Box
              sx={{
                width: "100%",
                height: `${height}%`,
                minHeight: 12,
                borderRadius: `${figmaTokens.radiusSm}px`,
                bgcolor:
                  index === counts.length - 1
                    ? figmaTokens.accent
                    : figmaTokens.barMuted,
              }}
            />
            <Box
              component="span"
              sx={{ color: figmaTokens.textSecondary, fontSize: "0.625rem" }}
            >
              {DAY_LABELS[index]}
            </Box>
          </Box>
        );
      })}
    </Box>
  );
}
