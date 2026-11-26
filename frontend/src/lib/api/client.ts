import { getLocalRuntime } from "@/lib/config/local-runtime";
import "server-only";

import { z } from "zod";

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function getApiConfiguration() {
  const baseUrl = process.env.INFINITE_API_BASE_URL;
  const token = process.env.INFINITE_REPORT_API_TOKEN;

  if (baseUrl !== getLocalRuntime().backendUrl) {
    throw new ApiError(
      503,
      "Invalid backend configuration.",
    );
  }

  if (!token || token.length < 32) {
    throw new ApiError(
      503,
      "API credentials unavailable.",
    );
  }

  return { baseUrl, token };
}

export async function apiGet<T>(
  endpoint: string,
  schema: z.ZodType<T>,
  params?: Record<string, string | number>,
): Promise<T> {

  const { baseUrl, token } = getApiConfiguration();

  if (
    !endpoint.startsWith("/api/") ||
    endpoint.includes("..") ||
    endpoint.includes("\\")
  ) {
    throw new ApiError(
      400,
      "Invalid API endpoint.",
    );
  }

  const url = new URL(endpoint, baseUrl);

  if (url.origin !== baseUrl) {
    throw new ApiError(
      400,
      "Invalid API destination.",
    );
  }

  if (params) {
    for (const [key, value] of Object.entries(params)) {
      url.searchParams.set(key, String(value));
    }
  }

  let response: Response;

  try {
    response = await fetch(url, {
      method: "GET",

      headers: {
        "X-API-Key": token,
        Accept: "application/json",
      },

      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(15000),
    });

  } catch {
    throw new ApiError(
      503,
      "Backend service unavailable.",
    );
  }

  if (!response.ok) {
    throw new ApiError(
      response.status,
      `Backend request failed (${response.status}).`,
    );
  }

  let data: unknown;

  try {
    data = await response.json();
  } catch {
    throw new ApiError(
      502,
      "Invalid backend response.",
    );
  }

  const result = schema.safeParse(data);

  if (!result.success) {
    throw new ApiError(
      502,
      "Backend response validation failed.",
    );
  }

  return result.data;
}
