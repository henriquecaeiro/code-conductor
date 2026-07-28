import type {
  ExecutionMode,
  ReasoningEffort,
  RunExecutionConfiguration,
  RuntimeCatalog,
  RuntimeProviderCatalog,
  WorkflowStage,
} from "@/types/domain";

export const CONFIGURABLE_STAGES: WorkflowStage[] = [
  "product_owner",
  "investigation",
  "implementation",
  "review",
  "final_summary",
];

export type RuntimeStageForm = {
  provider: string;
  model: string;
  reasoning_effort: ReasoningEffort;
};

export function defaultRuntimeStageProfiles(): Record<WorkflowStage, RuntimeStageForm> {
  return Object.fromEntries(
    CONFIGURABLE_STAGES.map((stage) => [
      stage,
      { provider: "", model: "", reasoning_effort: "automatic" },
    ]),
  ) as Record<WorkflowStage, RuntimeStageForm>;
}

export function isProviderSelectable(provider: RuntimeProviderCatalog): boolean {
  return provider.enabled && provider.installed && provider.models.length > 0;
}

export function providerStatusLabel(provider: RuntimeProviderCatalog): string {
  if (!provider.enabled) {
    return "desabilitado";
  }
  if (!provider.installed) {
    return "não instalado";
  }
  if (provider.models.length === 0) {
    return "sem modelos";
  }
  if (!provider.authenticated) {
    return "não autenticado";
  }
  return "";
}

export function profileFromCatalog(
  catalog: RuntimeCatalog,
  stage: WorkflowStage,
  implementationProvider?: string,
): RuntimeStageForm {
  const recommended = catalog.recommended_profiles?.[stage];
  if (recommended) {
    const provider = catalog.providers.find(
      (item) => item.provider === recommended.provider,
    );
    const model = provider?.models.find((item) => item.id === recommended.model);
    if (provider && isProviderSelectable(provider) && model) {
      return {
        provider: recommended.provider,
        model: recommended.model,
        reasoning_effort: model.supported_efforts.includes(recommended.reasoning_effort)
          ? recommended.reasoning_effort
          : model.default_effort,
      };
    }
  }

  const selectable = catalog.providers.filter((item) => {
    if (!isProviderSelectable(item)) {
      return false;
    }
    if (stage === "review" && implementationProvider) {
      return item.provider !== implementationProvider;
    }
    return true;
  });

  const provider = selectable[0];
  if (!provider) {
    return { provider: "", model: "", reasoning_effort: "automatic" };
  }

  const model = provider.models[0];
  return {
    provider: provider.provider,
    model: model.id,
    reasoning_effort: model.default_effort,
  };
}

export function buildProfilesFromCatalog(
  catalog: RuntimeCatalog,
): Record<WorkflowStage, RuntimeStageForm> {
  const profiles = {} as Record<WorkflowStage, RuntimeStageForm>;

  for (const stage of CONFIGURABLE_STAGES) {
    if (stage === "review" || stage === "final_summary") {
      continue;
    }
    profiles[stage] = profileFromCatalog(catalog, stage);
  }

  profiles.review = profileFromCatalog(
    catalog,
    "review",
    profiles.implementation.provider,
  );
  profiles.final_summary = profileFromCatalog(catalog, "final_summary");

  return profiles;
}

export function pickReviewProvider(
  catalog: RuntimeCatalog,
  implementationProvider: string,
): RuntimeStageForm {
  return profileFromCatalog(catalog, "review", implementationProvider);
}

export function runExecutionToFormValues(config: RunExecutionConfiguration): {
  execution_mode: ExecutionMode;
  stage_profiles: Record<WorkflowStage, RuntimeStageForm>;
  inherit_final_summary: boolean;
} {
  const stage_profiles = defaultRuntimeStageProfiles();
  let inherit_final_summary = true;

  for (const profile of config.stage_profiles) {
    const stage = profile.stage as WorkflowStage;
    if (!CONFIGURABLE_STAGES.includes(stage)) {
      continue;
    }

    stage_profiles[stage] = {
      provider: profile.requested_provider ?? profile.effective_provider ?? "",
      model: profile.requested_model ?? profile.effective_model ?? "",
      reasoning_effort: profile.requested_effort,
    };

    if (stage === "final_summary" && profile.mode === "custom") {
      inherit_final_summary = false;
    }
  }

  return {
    execution_mode: config.mode,
    stage_profiles,
    inherit_final_summary,
  };
}
