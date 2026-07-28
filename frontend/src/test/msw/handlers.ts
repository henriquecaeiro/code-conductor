import { http, HttpResponse } from "msw";
import {
  approval,
  events,
  readiness,
  runtimeCatalog,
  runDetail,
  runSummary,
  RUN_ID,
  APPROVAL_ID,
  usageReport,
} from "../fixtures";

const API_BASE = "http://127.0.0.1";

export const handlers = [
  http.get(`${API_BASE}/health`, () => HttpResponse.json({ status: "ok" })),
  http.get(`${API_BASE}/ready`, () => HttpResponse.json(readiness)),
  http.get(`${API_BASE}/api/v1/runtime/catalog`, () =>
    HttpResponse.json(runtimeCatalog),
  ),
  http.get(`${API_BASE}/api/v1/runs`, () => HttpResponse.json([runSummary])),
  http.post(`${API_BASE}/api/v1/runs`, async ({ request }) => {
    const body = (await request.json()) as Record<string, unknown>;

    return HttpResponse.json(
      {
        ...runSummary,
        status: body.autostart ? "running" : "created",
      },
      { status: 201 },
    );
  }),
  http.get(`${API_BASE}/api/v1/runs/${RUN_ID}`, () => HttpResponse.json(runDetail)),
  http.get(`${API_BASE}/api/v1/runs/${RUN_ID}/state`, () =>
    HttpResponse.json({
      run_id: RUN_ID,
      status: runSummary.status,
      current_stage: runSummary.current_stage,
      attempt: runSummary.attempt,
      max_attempts: runSummary.max_attempts,
      active_step: null,
      steps: [],
      pending_approval: runDetail.pending_approval,
    }),
  ),
  http.get(`${API_BASE}/api/v1/runs/${RUN_ID}/events`, () => HttpResponse.json(events)),
  http.get(`${API_BASE}/api/v1/runs/${RUN_ID}/artifacts`, () => HttpResponse.json([])),
  http.get(`${API_BASE}/api/v1/runs/${RUN_ID}/approvals`, () =>
    HttpResponse.json([approval]),
  ),
  http.get(`${API_BASE}/api/v1/runs/${RUN_ID}/usage`, () =>
    HttpResponse.json(usageReport),
  ),
  http.get(`${API_BASE}/api/v1/runs/${RUN_ID}/execution-configuration`, () =>
    HttpResponse.json(runDetail.execution_configuration),
  ),
  http.put(
    `${API_BASE}/api/v1/runs/${RUN_ID}/execution-configuration`,
    async ({ request }) => {
      const body = (await request.json()) as {
        execution_configuration?: { mode?: string };
      };
      return HttpResponse.json({
        run_id: RUN_ID,
        mode: body.execution_configuration?.mode ?? "automatic",
        stage_profiles: runDetail.execution_configuration?.stage_profiles ?? [],
      });
    },
  ),
  http.post(`${API_BASE}/api/v1/runs/${RUN_ID}/cancel`, () =>
    HttpResponse.json({ ...runSummary, status: "cancelled" }),
  ),
  http.post(`${API_BASE}/api/v1/runs/${RUN_ID}/resume`, () =>
    HttpResponse.json(runSummary),
  ),
  http.get(`${API_BASE}/api/v1/approvals/${APPROVAL_ID}`, () =>
    HttpResponse.json(approval),
  ),
  http.post(`${API_BASE}/api/v1/approvals/${APPROVAL_ID}/approve`, () =>
    HttpResponse.json({ ...runSummary, status: "running" }),
  ),
  http.post(`${API_BASE}/api/v1/approvals/${APPROVAL_ID}/reject`, () =>
    HttpResponse.json({ ...runSummary, status: "waiting_approval" }),
  ),
];

export const approvalAlreadyDecidedHandler = http.post(
  `${API_BASE}/api/v1/approvals/${APPROVAL_ID}/approve`,
  () =>
    HttpResponse.json(
      {
        code: "approval_already_decided",
        message: "Approval already decided.",
        details: {},
      },
      { status: 409 },
    ),
);
