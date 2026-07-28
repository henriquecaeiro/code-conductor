import createClient, { type Middleware } from "openapi-fetch";
import type { paths } from "./generated/schema";

function resolveBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL;

  if (configured) {
    return configured;
  }

  if (import.meta.env.MODE === "test") {
    return "http://127.0.0.1";
  }

  return "";
}

const baseUrl = resolveBaseUrl();

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;

  constructor(
    status: number,
    code: string,
    message: string,
    details: Record<string, unknown> = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

const errorMiddleware: Middleware = {
  async onResponse({ response }) {
    if (response.ok) {
      return undefined;
    }

    let payload: {
      code?: string;
      message?: string;
      details?: Record<string, unknown>;
    } = {};

    try {
      payload = (await response.clone().json()) as typeof payload;
    } catch {
      // non-json error body
    }

    const detail = payload as {
      detail?: {
        code?: string;
        message?: string;
        details?: Record<string, unknown>;
      };
    };

    const nested = detail.detail;

    throw new ApiError(
      response.status,
      nested?.code ?? payload.code ?? "unknown_error",
      nested?.message ?? payload.message ?? response.statusText,
      nested?.details ?? payload.details ?? {},
    );
  },
};

export const apiClient = createClient<paths>({ baseUrl });
apiClient.use(errorMiddleware);

export type ApiClient = typeof apiClient;
