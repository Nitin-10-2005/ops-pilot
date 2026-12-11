import { useEffect, useState } from "react";

export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
  }
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const controller = new AbortController();
  const abort = () => controller.abort();
  if (options.signal?.aborted) abort();
  options.signal?.addEventListener("abort", abort, { once: true });
  const timer = window.setTimeout(abort, 15_000);
  try {
    return await request<T>(path, { ...options, signal: controller.signal });
  } finally {
    window.clearTimeout(timer);
    options.signal?.removeEventListener("abort", abort);
  }
}

async function request<T>(path: string, options: RequestInit): Promise<T> {
  const response = await fetch(`/api/v1${path}`, {
    ...options,
    cache: "no-store",
    headers: options.body ? { "Content-Type": "application/json" } : undefined,
  });
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith("/auth/")) {
      window.dispatchEvent(new Event("opspilot:session-expired"));
    }
    const body = await response.json().catch(() => null);
    const detail = body?.detail;
    const message = Array.isArray(detail)
      ? detail.map((issue) => issue.msg).join(" ")
      : detail;
    throw new ApiError(response.status, typeof message === "string" ? message : `Request failed (${response.status}).`);
  }
  return response.status === 204 ? undefined as T : response.json();
}

export function post<T>(path: string, body?: unknown) {
  return api<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
}

export function messageFor(error: unknown) {
  return error instanceof Error ? error.message : "Request failed.";
}

export function useLoad<T>(path: string | undefined) {
  const [revision, setRevision] = useState(0);
  const [result, setResult] = useState<{ path?: string; value?: T; error?: string }>({});
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    api<T>(path, { signal: controller.signal }).then(
      (value) => { if (!controller.signal.aborted) setResult({ path, value }); },
      (error) => { if (!controller.signal.aborted) setResult({ path, error: messageFor(error) }); },
    );
    return () => controller.abort();
  }, [path, revision]);
  const current = result.path === path ? result : {};
  return {
    ...current,
    loading: Boolean(path && current.value === undefined && !current.error),
    reload: () => {
      setResult({});
      setRevision((previous) => previous + 1);
    },
  };
}
