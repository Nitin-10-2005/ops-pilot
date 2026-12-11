import { useEffect, useState } from "react";
import { checkHealth } from "./checkHealth";

const messages = {
  loading: "Checking backend connection…",
  connected: "Backend connected.",
  error: "Backend connection failed.",
};

export function BackendStatus() {
  const [status, setStatus] = useState<keyof typeof messages>("loading");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    async function checkConnection() {
      try {
        await checkHealth(controller.signal);
        if (!controller.signal.aborted) setStatus("connected");
      } catch {
        if (!controller.signal.aborted) setStatus("error");
      }
    }

    void checkConnection();
    return () => controller.abort();
  }, [attempt]);

  function retry() {
    setStatus("loading");
    setAttempt((previous) => previous + 1);
  }

  return (
    <section aria-labelledby="backend-heading">
      <h2 id="backend-heading">Backend status</h2>
      <p role="status" data-status={status}>{messages[status]}</p>
      {status === "error" && <button onClick={retry}>Retry</button>}
    </section>
  );
}
