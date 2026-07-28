import { zodResolver } from "@hookform/resolvers/zod";
import {
  Alert,
  Button,
  Checkbox,
  FormControlLabel,
  Stack,
  TextField,
} from "@mui/material";
import { FormProvider, useForm } from "react-hook-form";
import { useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { z } from "zod";
import { labels } from "@/labels/pt";
import { figmaTokens } from "@/app/theme/figmaTokens";
import { PageHero } from "@/components/figma/PageHero";
import { SurfaceCard } from "@/components/figma/SurfaceCard";
import { useCreateRun } from "@/features/runs/hooks";
import { useRuntimeCatalog } from "@/features/system/hooks";
import {
  AgentRuntimeConfiguration,
  buildExecutionConfiguration,
  CONFIGURABLE_STAGES,
  defaultRuntimeStages,
} from "@/components/runtime/AgentRuntimeConfiguration";
import type { RuntimeCatalog } from "@/types/domain";

const runtimeProfileSchema = z.object({
  provider: z.string(),
  model: z.string(),
  reasoning_effort: z.enum(["automatic", "low", "medium", "high", "max"]),
});

function createSchema(catalog?: RuntimeCatalog) {
  return z
    .object({
      user_request: z
        .string()
        .min(5, labels.newRun.validation.userRequestMin)
        .max(5000, labels.newRun.validation.userRequestMax),
      repository_path: z.string().min(1, labels.newRun.validation.repositoryRequired),
      max_attempts: z
        .number()
        .min(1, labels.newRun.validation.maxAttemptsMin)
        .max(10, labels.newRun.validation.maxAttemptsMax),
      autostart: z.boolean(),
      execution_mode: z.enum(["automatic", "custom"]),
      stage_profiles: z.object({
        product_owner: runtimeProfileSchema,
        investigation: runtimeProfileSchema,
        implementation: runtimeProfileSchema,
        review: runtimeProfileSchema,
        final_summary: runtimeProfileSchema,
      }),
      inherit_final_summary: z.boolean(),
    })
    .superRefine((values, context) => {
      if (values.execution_mode !== "custom") {
        return;
      }
      for (const stage of CONFIGURABLE_STAGES) {
        if (stage === "final_summary" && values.inherit_final_summary) {
          continue;
        }
        const profile = values.stage_profiles[stage];
        if (!profile?.provider) {
          context.addIssue({
            code: z.ZodIssueCode.custom,
            path: ["stage_profiles", stage, "provider"],
            message: "Selecione um provider.",
          });
          continue;
        }
        if (!profile.model) {
          context.addIssue({
            code: z.ZodIssueCode.custom,
            path: ["stage_profiles", stage, "model"],
            message: "Selecione um modelo.",
          });
          continue;
        }
        const provider = catalog?.providers.find(
          (item) => item.provider === profile.provider,
        );
        const model = provider?.models.find((item) => item.id === profile.model);
        if (
          !provider ||
          !provider.enabled ||
          !provider.installed ||
          !provider.authenticated ||
          !model ||
          !model.supported_efforts.includes(profile.reasoning_effort)
        ) {
          context.addIssue({
            code: z.ZodIssueCode.custom,
            path: ["stage_profiles", stage, "model"],
            message: "A combinação selecionada não está disponível.",
          });
        }
      }
      if (
        values.stage_profiles.implementation?.provider &&
        values.stage_profiles.implementation.provider ===
          values.stage_profiles.review?.provider
      ) {
        context.addIssue({
          code: z.ZodIssueCode.custom,
          path: ["stage_profiles", "review", "provider"],
          message: "O Revisor deve usar um provider diferente do Implementador.",
        });
      }
    });
}

type FormValues = z.infer<ReturnType<typeof createSchema>>;

const fieldSx = {
  "& .MuiOutlinedInput-root": {
    borderRadius: `${figmaTokens.radiusMd}px`,
    bgcolor: figmaTokens.surfaceRaised,
  },
};

export function NewRunPage() {
  const navigate = useNavigate();
  const createRun = useCreateRun();
  const catalogQuery = useRuntimeCatalog();
  const schema = useMemo(() => createSchema(catalogQuery.data), [catalogQuery.data]);

  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      user_request: "",
      repository_path: "",
      max_attempts: 3,
      autostart: true,
      execution_mode: "automatic",
      stage_profiles: defaultRuntimeStages(),
      inherit_final_summary: true,
    },
  });
  const {
    register,
    handleSubmit,
    formState: { errors },
    watch,
    setValue,
  } = form;

  const autostart = watch("autostart");

  const onSubmit = handleSubmit(async (values) => {
    const result = await createRun.mutateAsync({
      user_request: values.user_request,
      repository_path: values.repository_path,
      max_attempts: values.max_attempts,
      autostart: values.autostart,
      execution_configuration: buildExecutionConfiguration(values),
    });

    navigate(`/runs/${result.run_id}`);
  });

  return (
    <Stack spacing={3} sx={{ maxWidth: 720 }}>
      <PageHero
        eyebrow="NEW SESSION"
        title={labels.newRun.title}
        showNewSession={false}
      />
      {createRun.isError ? (
        <Alert severity="error">{labels.errors.generic}</Alert>
      ) : null}
      <SurfaceCard>
        <FormProvider {...form}>
          <form onSubmit={onSubmit} noValidate>
            <Stack spacing={2}>
              <TextField
                label={labels.newRun.userRequest}
                helperText={
                  errors.user_request?.message ?? labels.newRun.userRequestHelp
                }
                error={Boolean(errors.user_request)}
                multiline
                minRows={4}
                fullWidth
                sx={fieldSx}
                {...register("user_request")}
              />
              <Alert severity="info" icon={false}>
                Exemplo: {labels.newRun.userRequestExample}
              </Alert>
              <TextField
                label={labels.newRun.repositoryPath}
                helperText={
                  errors.repository_path?.message ?? labels.newRun.repositoryPathHelp
                }
                error={Boolean(errors.repository_path)}
                fullWidth
                sx={fieldSx}
                {...register("repository_path")}
              />
              <TextField
                label={labels.newRun.maxAttempts}
                type="number"
                error={Boolean(errors.max_attempts)}
                helperText={errors.max_attempts?.message}
                fullWidth
                sx={fieldSx}
                {...register("max_attempts", { valueAsNumber: true })}
              />
              <FormControlLabel
                control={
                  <Checkbox
                    checked={autostart}
                    onChange={(event) => setValue("autostart", event.target.checked)}
                  />
                }
                label={labels.newRun.autostart}
              />
              <AgentRuntimeConfiguration />
              <Button
                type="submit"
                disabled={createRun.isPending}
                sx={{
                  bgcolor: figmaTokens.accent,
                  color: "#fff",
                  borderRadius: `${figmaTokens.radiusMd}px`,
                  py: 1.25,
                  fontWeight: 600,
                  "&:hover": { bgcolor: "#6d46e0" },
                }}
              >
                {labels.newRun.submit}
              </Button>
            </Stack>
          </form>
        </FormProvider>
      </SurfaceCard>
    </Stack>
  );
}
