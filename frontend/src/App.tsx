import { useEffect, useState, type FormEvent } from "react";
import { ApiError, api, messageFor, post } from "./api";
import { BackendStatus } from "./features/health/BackendStatus";
import { Workspace } from "./features/operations/Workspace";
import type { Profile } from "./features/operations/types";

export function App() {
  const [profile, setProfile] = useState<Profile | null>();
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    const expire = () => {
      setProfile(null);
      setError("Session expired. Sign in again.");
    };
    window.addEventListener("opspilot:session-expired", expire);
    api<Profile>("/auth/me", { signal: controller.signal }).then(setProfile, (error) => {
      if (controller.signal.aborted) return;
      if (!(error instanceof ApiError && error.status === 401)) setError(messageFor(error));
      setProfile(null);
    });
    return () => {
      controller.abort();
      window.removeEventListener("opspilot:session-expired", expire);
    };
  }, []);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body = new FormData(event.currentTarget);
    setWorking(true);
    setError("");
    try {
      const account = await post<Profile>("/auth/login", { email: body.get("email"), password: body.get("password") });
      setProfile(account);
    } catch (error) {
      setError(messageFor(error));
    } finally {
      setWorking(false);
    }
  }

  async function signOut() {
    setError("");
    try {
      await post("/auth/logout");
      setProfile(null);
    } catch (error) {
      setError(messageFor(error));
    }
  }

  if (profile) return <>
    {error && <p role="alert" className="error global-error">{error}</p>}
    <Workspace profile={profile} signOut={() => void signOut()} />
  </>;

  return (
    <main className="login-layout">
      <div>
        <span className="wordmark">OpsPilot</span>
        <h1>Demand forecasting &amp; inventory planning</h1>
        <BackendStatus />
      </div>
      <section className="card">
        <h2>Sign in</h2>
        {profile === undefined ? <p role="status">Checking your session…</p> :
          <form className="login-form" onSubmit={signIn}>
            <label>Email<input name="email" type="email" autoComplete="username" required /></label>
            <label>Password<input name="password" type="password" autoComplete="current-password" required /></label>
            {error && <p className="error" role="alert">{error}</p>}
            <button type="submit" disabled={working}>{working ? "Signing in…" : "Sign in"}</button>
          </form>}
      </section>
    </main>
  );
}
