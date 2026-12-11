import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowRight, ChartNoAxesCombined, ClipboardCheck, X } from "lucide-react";
import { messageFor, post, useLoad } from "../../api";
import { ModelComparison } from "./Forecasts";
import { PolicyResults, ScenarioAssumptions } from "./Inventory";
import {
  formatNumber, modelNames, type Profile, type Recommendation, type RecommendationDetail, type Run,
} from "./types";

export function Dashboard({ run, role, queueOnly = false, dark }: {
  run: Run | undefined; role: Profile["role"]; queueOnly?: boolean; dark: boolean;
}) {
  const [offset, setOffset] = useState(0);
  const [pendingOnly, setPendingOnly] = useState(!queueOnly && role === "manager");
  const [search, setSearch] = useState("");
  const [oldest, setOldest] = useState(false);
  const [filterInput, setFilterInput] = useState("");
  const queue = useLoad<Recommendation[]>(`/inventory/recommendations?limit=25&offset=${offset}&pending=${pendingOnly}&oldest_first=${oldest}&search=${encodeURIComponent(search)}`);
  const [id, setId] = useState("");
  const detail = useLoad<RecommendationDetail>(id ? `/inventory/recommendations/${id}` : undefined);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const recommendation = detail.value;
  const reviewHeading = useRef<HTMLHeadingElement>(null);
  const reviewTrigger = useRef<HTMLButtonElement>(null);
  const hasReview = Boolean(recommendation);
  useEffect(() => {
    if (hasReview) reviewHeading.current?.focus();
  }, [hasReview, id]);

  const waiting = queue.value?.filter((row) => row.status === "pending").length;
  const metrics = run?.comparison.holdout.metrics[run.selected_model];
  const baseline = run?.comparison.holdout.metrics.seasonal_naive;
  const compareMae = metrics && baseline && run?.selected_model !== "seasonal_naive";
  const maxMae = Math.max(metrics?.mae ?? 0, baseline?.mae ?? 0, 0.001);

  async function decide(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!recommendation) return;
    const form = new FormData(event.currentTarget);
    const submitter = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    const status = submitter?.value;
    if (status !== "approved" && status !== "rejected") return;
    setPending(true);
    setError("");
    try {
      await post(`/inventory/recommendations/${recommendation.id}/decision`, { status, reason: form.get("reason") });
      detail.reload();
      queue.reload();
    } catch (error) {
      setError(messageFor(error));
    } finally {
      setPending(false);
    }
  }

  return <>
    {run && !queueOnly && <div className="overview-grid">
      <section className="card attention-panel">
        <div className="card-heading"><h2>Needs attention</h2></div>
        <a className="attention-row" href="#approvals">
          <span className={waiting ? "signal warning" : "signal"}><ClipboardCheck size={17} aria-hidden="true" /></span>
          <span><strong>{queue.error ? "Review queue unavailable" : waiting === undefined ? "Checking recommendations…" : waiting ? `${waiting}${waiting === 25 ? "+" : ""} awaiting review` : "No pending decisions in this list"}</strong>
            <small>{role === "manager" ? "Review quantities, costs and saved assumptions." : "Track the status of your submitted recommendations."}</small></span>
          <ArrowRight size={15} aria-hidden="true" />
        </a>
        <a className="attention-row" href="#forecast">
          <span className="signal"><ChartNoAxesCombined size={17} aria-hidden="true" /></span>
          <span><strong>{metrics?.wape != null ? `${formatNumber(metrics.wape * 100)}% historical forecast error (WAPE)` : "Review forecast uncertainty"}</strong>
            <small>Inspect product-level error before using this run to plan orders.</small></span>
          <ArrowRight size={15} aria-hidden="true" />
        </a>
      </section>
      <section className="card overview-panel">
        <div className="card-heading"><h2>Forecast overview</h2>{run.active && <span className="tag approved">Active</span>}</div>
        <dl className="facts">
          <div><dt>Selected model</dt><dd>{modelNames[run.selected_model]}</dd></div>
          <div><dt>Forecast origin</dt><dd>{run.origin}</dd></div>
          <div><dt>Item–store combinations</dt><dd>{formatNumber(run.series_count)}</dd></div>
          <div><dt>Observed sales rows</dt><dd>{formatNumber(run.observation_count)}</dd></div>
        </dl>
        <p className="muted">{run.source} · Historical forecast</p>
        {compareMae && <div className="mae-comparison">
          <a href="#models">Historical MAE · units/day <ArrowRight size={13} aria-hidden="true" /></a>
          <dl className="data-bars">
            {[{ name: modelNames[run.selected_model], mae: metrics.mae }, { name: "Seasonal naive", mae: baseline.mae }].map(({ name, mae }) =>
              <div key={name}><dt>{name}</dt><dd><span style={{ width: `${100 * mae / maxMae}%` }} aria-hidden="true" />{formatNumber(mae)}</dd></div>)}
          </dl>
        </div>}
      </section>
    </div>}
    <div className={id ? "review-layout" : undefined}>
    <section className="card queue-panel">
      <h2>{role === "manager" ? "Approval queue" : "My recommendations"}</h2>
      {queueOnly && <form className="queue-search" onSubmit={(event) => {
        event.preventDefault(); setSearch(filterInput); setOffset(0);
      }}>
        <label>Search by product<input value={filterInput} onChange={(event) => setFilterInput(event.target.value)} maxLength={120} /></label>
        <button className="secondary" type="submit">Search</button>
        <label>Submission order<select value={oldest ? "oldest" : "newest"} onChange={(event) => {
          setOldest(event.target.value === "oldest"); setOffset(0);
        }}><option value="newest">Newest first</option><option value="oldest">Oldest first</option></select></label>
      </form>}
      {role === "manager" && <label className="queue-filter">
        <input type="checkbox" checked={pendingOnly} onChange={(event) => { setPendingOnly(event.target.checked); setOffset(0); }} /> Pending decisions only
      </label>}
      {queue.error && <p className="error" role="alert">{queue.error} <button onClick={queue.reload}>Retry recommendations</button></p>}
      {queue.loading && <p role="status">Loading recommendations…</p>}
      {queue.value?.length === 0 && <div className="empty-state"><ClipboardCheck size={20} aria-hidden="true" /><div><strong>No matching recommendations</strong><p>{search || pendingOnly ? "Change your filters to see other decisions." : "Submitted recommendations will appear here."}</p></div></div>}
      {Boolean(queue.value?.length) && <div className="table-scroll queue-table" tabIndex={0} role="region" aria-label="Recommendations">
        <table>
          <thead><tr><th>Series</th><th>Proposed units</th><th>Status</th><th className="queue-submitted">Submitted</th><th>Details</th></tr></thead>
          <tbody>{queue.value?.map((row) => <tr key={row.id} data-selected={row.id === id || undefined}>
            <th>{row.series_id}</th><td>{formatNumber(row.quantity)}</td><td><span className={`tag ${row.status}`}>{row.status}</span></td>
            <td className="queue-submitted">{new Date(row.created_at).toLocaleString()}</td><td><button className="table-button"
              type="button" aria-label={`Review ${row.series_id}`}
              onClick={(event) => { reviewTrigger.current = event.currentTarget; setId(row.id); setError(""); }}
            >Review</button></td>
          </tr>)}</tbody>
        </table>
      </div>}
      <div className="actions">
        {offset > 0 && <button className="secondary" onClick={() => setOffset(offset - 25)}>Previous recommendations</button>}
        {queue.value?.length === 25 && <button className="secondary" onClick={() => setOffset(offset + 25)}>More recommendations</button>}
      </div>
    </section>
    {id && <section className="card review-panel" aria-label="Recommendation review">
      <div className="card-heading"><h2>Recommendation review</h2>
        <button className="secondary icon-button" type="button" aria-label="Close recommendation review" onClick={() => {
          setId(""); setError(""); reviewTrigger.current?.focus();
        }}><X size={16} aria-hidden="true" /></button>
      </div>
      {detail.error && <p className="error" role="alert">{detail.error} <button type="button" onClick={detail.reload}>Retry review</button></p>}
      {detail.loading && <p role="status">Loading audit history…</p>}
      {recommendation && <article className="review" key={recommendation.id}>
        <h3 tabIndex={-1} ref={reviewHeading}>{recommendation.series_id} · {formatNumber(recommendation.quantity)} units</h3>
        <p><span className={`tag ${recommendation.status}`}>{recommendation.status}</span> <small>Submitted {new Date(recommendation.created_at).toLocaleString()}</small></p>
        <p className="muted">Historical simulation · {modelNames[recommendation.model]}. Forecast origin {recommendation.forecast_origin}. Covers {recommendation.outcome.dates[0]} to {recommendation.outcome.dates.at(-1)}.</p>
        <h3>Saved inventory assumptions</h3>
        <ScenarioAssumptions assumptions={recommendation.assumptions} />
        <PolicyResults outcome={recommendation.outcome} dark={dark} />
        {role === "manager" && recommendation.status === "pending" && <form className="decision-form" onSubmit={decide}>
          <label>Decision reason (required for rejection)<textarea name="reason" rows={2} maxLength={500} /></label>
          <div className="actions">
            <button disabled={pending} type="submit" value="approved">Approve</button>
            <button disabled={pending} type="submit" className="secondary" value="rejected">Reject</button>
          </div>
        </form>}
        {error && <p className="error" role="alert">{error}</p>}
        <h3>Audit history</h3>
        <ol className="audit">{recommendation.audit.map((entry) => <li key={entry.action}>
          <strong>{entry.action}</strong> · {new Date(entry.occurred_at).toLocaleString()}
          <span className="muted"> · actor {entry.actor_id}</span>
          {entry.reason && <p>{entry.reason}</p>}
        </li>)}</ol>
      </article>}
    </section>}
    </div>
    {run && !queueOnly && <ModelComparison run={run} />}
  </>;
}
