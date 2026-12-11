export async function checkHealth(signal: AbortSignal): Promise<void> {
  const request = new AbortController();
  const cancelRequest = () => request.abort();
  if (signal.aborted) cancelRequest();
  signal.addEventListener("abort", cancelRequest, { once: true });
  const timeout = window.setTimeout(cancelRequest, 5000);

  try {
    const response = await fetch("/api/v1/health", {
      cache: "no-store",
      signal: request.signal,
    });

    if (!response.ok) {
      throw new Error(`Health check returned HTTP ${response.status}`);
    }

    const body: unknown = await response.json();
    if (
      typeof body !== "object" ||
      body === null ||
      !("status" in body) ||
      body.status !== "ok"
    ) {
      throw new Error("Health check returned an unexpected response");
    }
  } finally {
    window.clearTimeout(timeout);
    signal.removeEventListener("abort", cancelRequest);
  }
}
