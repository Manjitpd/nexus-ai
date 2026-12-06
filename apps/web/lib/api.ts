import { getApiBaseUrl } from "@/lib/config";
import { clearToken, readToken } from "@/lib/session";
import type { ApiErrorBody } from "@/lib/types";

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export async function apiRequest<T>(path: string, init: RequestInit = {}, token?: string | null): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const bearer = token === undefined ? readToken() : token;
  if (bearer) {
    headers.set("Authorization", `Bearer ${bearer}`);
  }

  const response = await fetch(`${getApiBaseUrl()}${path}`, { ...init, headers, cache: "no-store" });
  if (response.status === 401 && bearer && token === undefined) {
    clearToken();
    if (window.location.pathname !== "/login") {
      window.location.assign("/login?expired=1");
    }
  }
  if (!response.ok) {
    let code = "request_failed";
    let message = `Request failed (${response.status}).`;
    try {
      const body = (await response.json()) as ApiErrorBody;
      code = body.error?.code ?? code;
      message = body.error?.message ?? message;
    } catch {
      // The response body is not JSON.
    }
    throw new ApiError(response.status, code, message);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}
