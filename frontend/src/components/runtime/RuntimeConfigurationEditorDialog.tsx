import {
  Alert,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Stack,
} from "@mui/material";
import { zodResolver } from "@hookform/resolvers/zod";
import { FormProvider, useForm } from "react-hook-form";
import { useMemo } from "react";
import { z } from "zod";
import {
  AgentRuntimeConfiguration,
  buildExecutionConfiguration,
  CONFIGURABLE_STAGES,
  type AgentRuntimeFormValues,
} from "@/components/runtime/AgentRuntimeConfiguration";
import { runExecutionToFormValues } from "@/components/runtime/runtimeFormUtils";
import { useRuntimeCatalog } from "@/features/system/hooks";
import { useUpdateRunExecutionConfiguration } from "@/features/runs/hooks";
import type { RunExecutionConfiguration, RuntimeCatalog } from "@/types/domain";
import { labels } from "@/labels/pt";

const runtimeProfileSchema = z.object({
  provider: z.string(),
  model: z.string(),
  reasoning_effort: z.enum(["automatic", "low", "medium", "high", "max"]),
});

function createSchema(catalog?: RuntimeCatalog) {
  return z
    .object({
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

export function RuntimeConfigurationEditorDialog({
  runId,
  open,
  onClose,
  initialConfiguration,
  onSaved,
}: {
  runId: string;
  open: boolean;
  onClose: () => void;
  initialConfiguration: RunExecutionConfiguration;
  onSaved?: () => void;
}) {
  const catalogQuery = useRuntimeCatalog();
  const updateConfig = useUpdateRunExecutionConfiguration(runId);
  const schema = useMemo(() => createSchema(catalogQuery.data), [catalogQuery.data]);

  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    values: runExecutionToFormValues(initialConfiguration),
  });

  const onSubmit = form.handleSubmit(async (values) => {
    await updateConfig.mutateAsync(
      buildExecutionConfiguration(values as AgentRuntimeFormValues),
    );
    onSaved?.();
    onClose();
  });

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="md">
      <DialogTitle>Editar configuração dos agentes</DialogTitle>
      <DialogContent>
        <FormProvider {...form}>
          <Stack spacing={2} sx={{ mt: 1 }}>
            {updateConfig.isError ? (
              <Alert severity="error">{labels.errors.generic}</Alert>
            ) : null}
            <AgentRuntimeConfiguration defaultExpanded />
          </Stack>
        </FormProvider>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>{labels.common.cancel}</Button>
        <Button onClick={onSubmit} disabled={updateConfig.isPending}>
          {labels.common.save}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
