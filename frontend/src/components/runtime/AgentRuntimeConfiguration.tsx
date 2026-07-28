import {
  Accordion,
  AccordionDetails,
  AccordionSummary,
  Alert,
  Box,
  Checkbox,
  CircularProgress,
  FormControl,
  FormControlLabel,
  FormHelperText,
  InputLabel,
  MenuItem,
  Radio,
  RadioGroup,
  Select,
  Stack,
  Typography,
} from "@mui/material";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import { Controller, useFormContext } from "react-hook-form";
import { figmaTokens } from "@/app/theme/figmaTokens";
import { useRuntimeCatalog } from "@/features/system/hooks";
import type {
  ExecutionMode,
  ReasoningEffort,
  RuntimeCatalog,
  StageExecutionProfile,
  WorkflowStage,
} from "@/types/domain";

export const CONFIGURABLE_STAGES: WorkflowStage[] = [
  "product_owner",
  "investigation",
  "implementation",
  "review",
  "final_summary",
];

const STAGE_LABELS: Record<WorkflowStage, string> = {
  product_owner: "Product Owner",
  investigation: "Investigação",
  implementation: "Implementação",
  review: "Revisão",
  final_summary: "Resumo final",
};

const EFFORT_LABELS: Record<ReasoningEffort, string> = {
  automatic: "Automático",
  low: "Baixo",
  medium: "Médio",
  high: "Alto",
  max: "Máximo",
};

export type RuntimeStageForm = {
  provider: string;
  model: string;
  reasoning_effort: ReasoningEffort;
};

export type AgentRuntimeFormValues = {
  execution_mode: ExecutionMode;
  stage_profiles: Record<WorkflowStage, RuntimeStageForm>;
  inherit_final_summary: boolean;
};

export function defaultRuntimeStages(): Record<WorkflowStage, RuntimeStageForm> {
  return Object.fromEntries(
    CONFIGURABLE_STAGES.map((stage) => [
      stage,
      { provider: "", model: "", reasoning_effort: "automatic" },
    ]),
  ) as Record<WorkflowStage, RuntimeStageForm>;
}

export function buildExecutionConfiguration(values: AgentRuntimeFormValues): {
  mode: ExecutionMode;
  stage_profiles: Record<string, StageExecutionProfile>;
} {
  if (values.execution_mode === "automatic") {
    return { mode: "automatic", stage_profiles: {} };
  }

  const profiles: Record<string, StageExecutionProfile> = {};
  for (const stage of CONFIGURABLE_STAGES) {
    if (stage === "final_summary" && values.inherit_final_summary) {
      continue;
    }
    const profile = values.stage_profiles[stage];
    profiles[stage] = {
      provider: profile.provider as StageExecutionProfile["provider"],
      model: profile.model,
      reasoning_effort: profile.reasoning_effort,
    };
  }
  return { mode: "custom", stage_profiles: profiles };
}

export function AgentRuntimeConfiguration() {
  const {
    control,
    watch,
    setValue,
    formState: { errors },
  } = useFormContext<AgentRuntimeFormValues>();
  const catalogQuery = useRuntimeCatalog();
  const mode = watch("execution_mode");
  const implementationProvider = watch("stage_profiles.implementation.provider");
  const inheritFinal = watch("inherit_final_summary");

  return (
    <Accordion
      defaultExpanded={false}
      sx={{ bgcolor: figmaTokens.surfaceRaised, borderRadius: 2 }}
    >
      <AccordionSummary expandIcon={<ExpandMoreIcon />}>
        <Box>
          <Typography sx={{ fontWeight: 600 }}>Configuração dos agentes</Typography>
          <Typography variant="caption" color="text.secondary">
            Automático é recomendado; personalize provider, modelo e esforço se
            necessário.
          </Typography>
        </Box>
      </AccordionSummary>
      <AccordionDetails>
        <Controller
          control={control}
          name="execution_mode"
          render={({ field }) => (
            <RadioGroup {...field}>
              <FormControlLabel
                value="automatic"
                control={<Radio />}
                label="Automático — recomendado"
              />
              <Typography
                variant="caption"
                color="text.secondary"
                sx={{ ml: 4, mb: 1 }}
              >
                O CodeConductor selecionará conforme complexidade, risco,
                disponibilidade e custo.
              </Typography>
              <FormControlLabel
                value="custom"
                control={<Radio />}
                label="Personalizado"
              />
            </RadioGroup>
          )}
        />

        {catalogQuery.isLoading ? (
          <Stack direction="row" spacing={1} sx={{ mt: 2, alignItems: "center" }}>
            <CircularProgress size={18} />
            <Typography variant="body2">Carregando catálogo…</Typography>
          </Stack>
        ) : null}
        {catalogQuery.isError ? (
          <Alert
            severity="error"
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
            Não foi possível carregar o catálogo de runtime.
          </Alert>
        ) : null}

        {mode === "automatic" && catalogQuery.data ? (
          <RecommendedProfiles catalog={catalogQuery.data} />
        ) : null}

        {mode === "custom" && catalogQuery.data ? (
          <Stack spacing={2} sx={{ mt: 2 }}>
            <Alert severity="info">
              O Revisor precisa usar um provider diferente do Implementador para
              preservar uma revisão independente.
            </Alert>
            {CONFIGURABLE_STAGES.map((stage) => (
              <StageProfileCard
                key={stage}
                stage={stage}
                control={control}
                watch={watch}
                setValue={setValue}
                catalog={catalogQuery.data}
                implementationProvider={implementationProvider}
                disabled={stage === "final_summary" && inheritFinal}
                errors={errors}
              />
            ))}
            <Controller
              control={control}
              name="inherit_final_summary"
              render={({ field }) => (
                <FormControlLabel
                  control={
                    <Checkbox
                      checked={Boolean(field.value)}
                      onChange={(_, checked) => field.onChange(checked)}
                    />
                  }
                  label="Resumo final herda a configuração do Product Owner"
                />
              )}
            />
          </Stack>
        ) : null}
      </AccordionDetails>
    </Accordion>
  );
}

function RecommendedProfiles({ catalog }: { catalog: RuntimeCatalog }) {
  return (
    <Stack spacing={0.5} sx={{ mt: 2 }}>
      {CONFIGURABLE_STAGES.map((stage) => {
        const profile = catalog.recommended_profiles?.[stage];
        return (
          <Typography key={stage} variant="caption" color="text.secondary">
            {STAGE_LABELS[stage]}:{" "}
            {profile
              ? `${profile.provider} / ${profile.model} / ${
                  EFFORT_LABELS[profile.reasoning_effort]
                }`
              : "selecionado no início da etapa"}
          </Typography>
        );
      })}
    </Stack>
  );
}

function StageProfileCard({
  stage,
  control,
  watch,
  setValue,
  catalog,
  implementationProvider,
  disabled,
  errors,
}: {
  stage: WorkflowStage;
  control: ReturnType<typeof useFormContext<AgentRuntimeFormValues>>["control"];
  watch: ReturnType<typeof useFormContext<AgentRuntimeFormValues>>["watch"];
  setValue: ReturnType<typeof useFormContext<AgentRuntimeFormValues>>["setValue"];
  catalog: RuntimeCatalog;
  implementationProvider: string;
  disabled: boolean;
  errors: ReturnType<
    typeof useFormContext<AgentRuntimeFormValues>
  >["formState"]["errors"];
}) {
  const providerValue = watch(`stage_profiles.${stage}.provider`);
  const modelValue = watch(`stage_profiles.${stage}.model`);
  const provider = catalog.providers.find((item) => item.provider === providerValue);
  const model = provider?.models.find((item) => item.id === modelValue);
  const stageErrors = (
    errors.stage_profiles as
      | Partial<
          Record<
            WorkflowStage,
            { provider?: { message?: string }; model?: { message?: string } }
          >
        >
      | undefined
  )?.[stage];

  return (
    <Box
      sx={{
        p: 2,
        border: 1,
        borderColor: figmaTokens.border,
        borderRadius: 2,
        opacity: disabled ? 0.65 : 1,
      }}
    >
      <Typography sx={{ mb: 1.5, fontWeight: 600 }}>{STAGE_LABELS[stage]}</Typography>
      <Stack direction={{ xs: "column", md: "row" }} spacing={1.5}>
        <Controller
          control={control}
          name={`stage_profiles.${stage}.provider`}
          render={({ field }) => (
            <FormControl
              fullWidth
              error={Boolean(stageErrors?.provider)}
              disabled={disabled}
            >
              <InputLabel>Provider</InputLabel>
              <Select
                {...field}
                label="Provider"
                onChange={(event) => {
                  field.onChange(event.target.value);
                  setValue(`stage_profiles.${stage}.model`, "");
                  setValue(`stage_profiles.${stage}.reasoning_effort`, "automatic");
                }}
              >
                {catalog.providers.map((item) => {
                  const reviewerConflict =
                    stage === "review" && item.provider === implementationProvider;
                  return (
                    <MenuItem
                      key={item.provider}
                      value={item.provider}
                      disabled={
                        !item.enabled ||
                        !item.installed ||
                        !item.authenticated ||
                        reviewerConflict
                      }
                    >
                      {item.provider}{" "}
                      {!item.authenticated
                        ? "— indisponível"
                        : reviewerConflict
                          ? "— usado pelo Implementador"
                          : ""}
                    </MenuItem>
                  );
                })}
              </Select>
              <FormHelperText>{stageErrors?.provider?.message}</FormHelperText>
            </FormControl>
          )}
        />
        <Controller
          control={control}
          name={`stage_profiles.${stage}.model`}
          render={({ field }) => (
            <FormControl
              fullWidth
              error={Boolean(stageErrors?.model)}
              disabled={disabled || !provider}
            >
              <InputLabel>Modelo</InputLabel>
              <Select {...field} label="Modelo">
                {(provider?.models ?? []).map((item) => (
                  <MenuItem key={item.id} value={item.id}>
                    {item.label}
                  </MenuItem>
                ))}
              </Select>
              <FormHelperText>{stageErrors?.model?.message}</FormHelperText>
            </FormControl>
          )}
        />
        <Controller
          control={control}
          name={`stage_profiles.${stage}.reasoning_effort`}
          render={({ field }) => (
            <FormControl fullWidth disabled={disabled || !model}>
              <InputLabel>Esforço</InputLabel>
              <Select {...field} label="Esforço">
                {(model?.supported_efforts ?? ["automatic"]).map((effort) => (
                  <MenuItem key={effort} value={effort}>
                    {EFFORT_LABELS[effort]}
                  </MenuItem>
                ))}
              </Select>
              {model?.supported_efforts.length === 1 ? (
                <FormHelperText>Controlado pelo provider</FormHelperText>
              ) : null}
            </FormControl>
          )}
        />
      </Stack>
    </Box>
  );
}
