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
import { useEffect } from "react";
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
import {
  buildProfilesFromCatalog,
  CONFIGURABLE_STAGES,
  isProviderSelectable,
  pickReviewProvider,
  providerStatusLabel,
  type RuntimeStageForm,
} from "./runtimeFormUtils";

export { CONFIGURABLE_STAGES, type RuntimeStageForm } from "./runtimeFormUtils";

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

const selectMenuProps = {
  MenuProps: {
    disablePortal: false,
    sx: { zIndex: (theme: { zIndex: { modal: number } }) => theme.zIndex.modal + 1 },
  },
};

export function AgentRuntimeConfiguration({
  defaultExpanded = true,
}: {
  defaultExpanded?: boolean;
}) {
  const {
    control,
    watch,
    setValue,
    getValues,
    formState: { errors },
  } = useFormContext<AgentRuntimeFormValues>();
  const catalogQuery = useRuntimeCatalog();
  const mode = watch("execution_mode");
  const implementationProvider = watch("stage_profiles.implementation.provider");
  const inheritFinal = watch("inherit_final_summary");
  const productOwnerProfile = watch("stage_profiles.product_owner");

  useEffect(() => {
    if (mode !== "custom" || !catalogQuery.data) {
      return;
    }

    const profiles = getValues("stage_profiles");
    const needsInit = CONFIGURABLE_STAGES.some(
      (stage) => !profiles[stage]?.provider || !profiles[stage]?.model,
    );

    if (!needsInit) {
      return;
    }

    setValue("stage_profiles", buildProfilesFromCatalog(catalogQuery.data));
  }, [mode, catalogQuery.data, getValues, setValue]);

  useEffect(() => {
    if (!inheritFinal || !productOwnerProfile?.provider) {
      return;
    }

    setValue("stage_profiles.final_summary", { ...productOwnerProfile });
  }, [inheritFinal, productOwnerProfile, setValue]);

  return (
    <Accordion
      defaultExpanded={defaultExpanded}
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
            <RadioGroup
              value={field.value}
              onChange={(event) => {
                const nextMode = event.target.value as ExecutionMode;
                field.onChange(nextMode);
                if (nextMode === "custom" && catalogQuery.data) {
                  setValue(
                    "stage_profiles",
                    buildProfilesFromCatalog(catalogQuery.data),
                  );
                  setValue("inherit_final_summary", true);
                }
              }}
            >
              <FormControlLabel
                value="automatic"
                control={<Radio />}
                label="Automático — recomendado"
              />
              <Typography
                variant="caption"
                color="text.secondary"
                sx={{ ml: 4, mb: 1, display: "block" }}
              >
                O CodeConductor selecionará os modelos conforme etapa, disponibilidade,
                complexidade e segurança.
              </Typography>
              <FormControlLabel
                value="custom"
                control={<Radio />}
                label="Personalizado"
              />
              <Typography
                variant="caption"
                color="text.secondary"
                sx={{ ml: 4, display: "block" }}
              >
                Configure provider, modelo e esforço para cada agente.
              </Typography>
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
            sx={{ mt: 2 }}
            action={
              <Typography
                component="button"
                type="button"
                onClick={() => catalogQuery.refetch()}
                sx={{
                  cursor: "pointer",
                  color: "inherit",
                  border: 0,
                  background: "none",
                }}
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
              O Revisor deve utilizar um provider diferente do Implementador para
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
                inheritedFromProductOwner={
                  stage === "final_summary" && inheritFinal ? productOwnerProfile : null
                }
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
                      onChange={(_, checked) => {
                        field.onChange(checked);
                        if (checked && productOwnerProfile) {
                          setValue("stage_profiles.final_summary", {
                            ...productOwnerProfile,
                          });
                        }
                      }}
                    />
                  }
                  label="Usar a mesma configuração do Product Owner"
                />
              )}
            />
          </Stack>
        ) : null}

        {mode === "custom" && !catalogQuery.isLoading && !catalogQuery.data ? (
          <Alert severity="warning" sx={{ mt: 2 }}>
            O catálogo de runtime não está disponível. Aguarde o carregamento ou tente
            novamente.
          </Alert>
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
  inheritedFromProductOwner,
  errors,
}: {
  stage: WorkflowStage;
  control: ReturnType<typeof useFormContext<AgentRuntimeFormValues>>["control"];
  watch: ReturnType<typeof useFormContext<AgentRuntimeFormValues>>["watch"];
  setValue: ReturnType<typeof useFormContext<AgentRuntimeFormValues>>["setValue"];
  catalog: RuntimeCatalog;
  implementationProvider: string;
  disabled: boolean;
  inheritedFromProductOwner: RuntimeStageForm | null;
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
            {
              provider?: { message?: string };
              model?: { message?: string };
              reasoning_effort?: { message?: string };
            }
          >
        >
      | undefined
  )?.[stage];

  return (
    <Box
      data-testid={`runtime-stage-${stage}`}
      sx={{
        p: 2,
        border: 1,
        borderColor: figmaTokens.border,
        borderRadius: 2,
        opacity: disabled ? 0.85 : 1,
      }}
    >
      <Typography sx={{ mb: 1.5, fontWeight: 600 }}>{STAGE_LABELS[stage]}</Typography>
      {disabled && inheritedFromProductOwner ? (
        <Typography
          variant="caption"
          color="text.secondary"
          sx={{ display: "block", mb: 1 }}
        >
          Herdando Product Owner: {inheritedFromProductOwner.provider} /{" "}
          {inheritedFromProductOwner.model} /{" "}
          {EFFORT_LABELS[inheritedFromProductOwner.reasoning_effort]}
        </Typography>
      ) : null}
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
              <InputLabel id={`${stage}-provider-label`}>Provider</InputLabel>
              <Select
                {...field}
                labelId={`${stage}-provider-label`}
                label="Provider"
                displayEmpty
                MenuProps={selectMenuProps.MenuProps}
                onChange={(event) => {
                  const nextProvider = event.target.value;
                  field.onChange(nextProvider);
                  const selected = catalog.providers.find(
                    (item) => item.provider === nextProvider,
                  );
                  if (selected?.models[0]) {
                    setValue(`stage_profiles.${stage}.model`, selected.models[0].id);
                    setValue(
                      `stage_profiles.${stage}.reasoning_effort`,
                      selected.models[0].default_effort,
                    );
                  } else {
                    setValue(`stage_profiles.${stage}.model`, "");
                    setValue(`stage_profiles.${stage}.reasoning_effort`, "automatic");
                  }

                  if (stage === "implementation" && catalog) {
                    const reviewProfile = pickReviewProvider(catalog, nextProvider);
                    setValue("stage_profiles.review", reviewProfile);
                  }
                }}
              >
                {catalog.providers.map((item) => {
                  const reviewerConflict =
                    stage === "review" && item.provider === implementationProvider;
                  const unavailable = !isProviderSelectable(item);
                  const status = providerStatusLabel(item);
                  return (
                    <MenuItem
                      key={item.provider}
                      value={item.provider}
                      disabled={unavailable || reviewerConflict}
                    >
                      {item.provider}
                      {reviewerConflict ? " — usado pelo Implementador" : ""}
                      {status ? ` — ${status}` : ""}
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
              <InputLabel id={`${stage}-model-label`}>Modelo</InputLabel>
              <Select
                {...field}
                labelId={`${stage}-model-label`}
                label="Modelo"
                displayEmpty
                MenuProps={selectMenuProps.MenuProps}
                onChange={(event) => {
                  const nextModel = event.target.value;
                  field.onChange(nextModel);
                  const selectedModel = provider?.models.find(
                    (item) => item.id === nextModel,
                  );
                  if (selectedModel) {
                    setValue(
                      `stage_profiles.${stage}.reasoning_effort`,
                      selectedModel.default_effort,
                    );
                  }
                }}
              >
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
            <FormControl
              fullWidth
              disabled={disabled || !model}
              error={Boolean(stageErrors?.reasoning_effort)}
            >
              <InputLabel id={`${stage}-effort-label`}>Esforço</InputLabel>
              <Select
                {...field}
                labelId={`${stage}-effort-label`}
                label="Esforço"
                MenuProps={selectMenuProps.MenuProps}
              >
                {(model?.supported_efforts ?? ["automatic"]).map((effort) => (
                  <MenuItem key={effort} value={effort}>
                    {EFFORT_LABELS[effort]}
                  </MenuItem>
                ))}
              </Select>
              {model?.supported_efforts.length === 1 ? (
                <FormHelperText>Esforço controlado pelo provider</FormHelperText>
              ) : null}
              {stageErrors?.reasoning_effort?.message ? (
                <FormHelperText>{stageErrors.reasoning_effort.message}</FormHelperText>
              ) : null}
            </FormControl>
          )}
        />
      </Stack>
    </Box>
  );
}
