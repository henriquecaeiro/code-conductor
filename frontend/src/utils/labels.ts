import { labels } from "@/labels/pt";
import type { ApprovalType } from "@/types/domain";

export function approvalTypeLabel(type: ApprovalType): string {
  if (type in labels.approvalType) {
    return labels.approvalType[type];
  }

  return type;
}

export function stageLabel(stage: string): string {
  if (stage in labels.stage) {
    return labels.stage[stage as keyof typeof labels.stage];
  }

  return stage;
}
