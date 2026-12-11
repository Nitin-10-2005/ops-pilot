import { ArrowUpRight, Database, LockKeyhole, Server, TriangleAlert } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useLoad, post, messageFor } from "../../api";
import { ModelComparison } from "./Forecasts";
import { formatNumber, modelNames, type Model, type Run, type Scores, type Series } from "./types";

type RunDetails = {
  dataset: { id: string; source: string; first_date: string; last_date: string; series_count: number; row_count: number; profile: string };
  quality: { zero_fraction: number; missing_price_fraction: number } | null;
  monitoring: { mode: string; previous_28_day_mean: number; recent_28_day_mean: number; zero_fraction_change: number } | null;
  resources: { seconds: number; parent_peak_rss_bytes: number; snapshot_bytes: number } | null;
  importance: Record<string, Record<string, number>> | null;
  validation: { from: string; through: string; metrics: Record<string, Scores> }[];
  groups: Record<string, Record<string, Record<string, Scores>>>;
  activations: { run_id: string; version: string; action: string; created_at: string }[];
};

const title = (key: string) => key.replaceAll("_", " ");
const percent = (value: number) => formatNumber(value * 100) + "%";

export function ModelObservatory({ run }: { run: Run }) {
  const report = useLoad<RunDetails>(`/operations/runs/${run.id}`);
  const [group, setGroup] = useState("store");
  const [diagnosticModel, setDiagnosticModel] = useState<Model>(run.selected_model);
  const [sortByError, setSortByError] = useState(false);
  const value = report.value;
  const metrics = run.comparison.holdout.metrics[run.selected_model];
  const diagnosticGroups = value?.groups[diagnosticModel];
  const rows = Object.entries(diagnosticGroups?.[group] ?? {});
  if (sortByError) rows.sort(([, left], [, right]) => right.mae - left.mae);
  return <>
    <section className="card model-run">
      <div className="card-heading"><h2>{modelNames[run.selected_model]}</h2>{run.active && <span className="tag approved">Active model</span>}</div>
      <p className="muted">Forecast origin {run.origin} · {run.profile} profile</p>
      <div className="metric-grid">
        <div><span>Selection MAE</span><strong>{formatNumber(run.comparison.mean_validation_mae[run.selected_model])}</strong></div>
        <div><span>Historical WAPE</span><strong>{metrics?.wape == null ? "—" : percent(metrics.wape)}</strong></div>
        <div><span>Historical interval coverage</span><strong>{metrics?.coverage_80 == null ? "—" : percent(metrics.coverage_80)}</strong></div>
      </div>
    </section>
    <ModelComparison run={run} />
    {report.loading && <div className="skeleton" role="status" aria-label="Loading model observatory" />}
    {report.error && <section className="card"><p role="alert">{report.error}</p><button onClick={report.reload}>Retry report</button></section>}
    {value && <>
      <section className="card">
        <h2>Operational model history</h2>
        {value.activations.length === 0 ? <p className="muted">This dataset has no activated model.</p> :
          <div className="table-scroll" tabIndex={0} role="region" aria-label="Model activation history"><table><thead><tr><th>Action</th><th>Run</th><th>MLflow version</th><th>When</th></tr></thead>
            <tbody>{value.activations.map((event) => <tr key={event.run_id + event.created_at}><td>{event.action}</td>
              <td title={event.run_id}>{event.run_id.slice(0, 8)}</td><td>{event.version}</td><td>{new Date(event.created_at).toLocaleString()}</td></tr>)}</tbody>
          </table></div>}
      </section>
      <section className="card">
        <h2>Rolling validation windows</h2>
        {!value.validation.length && <p className="muted">This run does not have recorded rolling-window scores.</p>}
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Rolling validation scores"><table><thead><tr><th>Target dates</th>{run.models.map((name) => <th key={name}>{modelNames[name]} MAE</th>)}</tr></thead>
          <tbody>{value.validation.map((fold) => <tr key={fold.from}><td>{fold.from} to {fold.through}</td>
            {run.models.map((name) => <td key={name}>{fold.metrics[name] ? formatNumber(fold.metrics[name].mae) : "—"}</td>)}</tr>)}</tbody>
        </table></div>
      </section>
      {diagnosticGroups && <section className="card">
        <h2>Holdout diagnostics for {modelNames[diagnosticModel]}</h2>
        <div className="inline-controls">
          <label className="compact-control">Diagnostic model<select value={diagnosticModel} onChange={(event) => setDiagnosticModel(event.target.value as Model)}>
            {run.models.filter((name) => value.groups[name]).map((name) => <option key={name} value={name}>{modelNames[name]}</option>)}
          </select></label>
          <label className="compact-control">Group by<select value={group} onChange={(event) => setGroup(event.target.value)}>
            {Object.keys(diagnosticGroups).map((name) => <option key={name} value={name}>{title(name)}</option>)}
          </select></label>
          <label className="queue-filter"><input type="checkbox" checked={sortByError} onChange={(event) => setSortByError(event.target.checked)} /> Highest MAE first</label>
        </div>
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Grouped holdout results"><table><thead><tr><th>Group</th><th>MAE</th><th>WAPE</th><th>Observations</th></tr></thead>
          <tbody>{rows.map(([name, score]) => <tr key={name}>
            <th>{name}</th><td>{formatNumber(score.mae)}</td><td>{score.wape == null ? "—" : percent(score.wape)}</td>
            <td>{formatNumber(score.observations)}</td></tr>)}</tbody></table></div>
      </section>}
      {value.importance && <section className="card">
        <h2>Tree feature importance</h2>
        <p className="muted">Relative model gain by feature. Importance does not establish causality.</p>
        <div className="importance-grid">{Object.entries(value.importance).map(([name, features]) => {
          const sorted = Object.entries(features).sort((a, b) => b[1] - a[1]).slice(0, 7);
          const max = sorted[0]?.[1] || 1;
          return <div key={name}><h3>{modelNames[name as Model]}</h3>{sorted.map(([feature, score]) =>
            <div className="importance-row" key={feature}><span>{title(feature)}</span><meter max={max} value={score} aria-label={title(feature)} /></div>)}</div>;
        })}</div>
      </section>}
    </>}
  </>;
}

export function DataQuality({ run }: { run: Run }) {
  const report = useLoad<RunDetails>(`/operations/runs/${run.id}`);
  if (report.error) return <section className="card"><p role="alert">{report.error}</p><button onClick={report.reload}>Retry data quality</button></section>;
  if (!report.value) return <div className="skeleton" role="status" aria-label="Loading data quality" />;
  const { dataset, quality, monitoring, resources } = report.value;
  const driftMax = monitoring ? Math.max(monitoring.previous_28_day_mean, monitoring.recent_28_day_mean, 0.001) : 1;
  return <>
    <section className="card">
      <div className="card-heading"><h2>Dataset snapshot</h2><Database size={17} aria-hidden="true" /></div>
      <p className="muted">{dataset.source} · {dataset.profile} · {dataset.first_date} to {dataset.last_date}</p>
      <div className="metric-grid">
        <div><span>Product-store series</span><strong>{formatNumber(dataset.series_count)}</strong></div>
        <div><span>Observed rows</span><strong>{formatNumber(dataset.row_count)}</strong></div>
        <div><span>Zero sales days</span><strong>{quality ? percent(quality.zero_fraction) : "—"}</strong></div>
        <div><span>Missing prices</span><strong>{quality ? percent(quality.missing_price_fraction) : "—"}</strong></div>
      </div>
      <dl className="facts"><div><dt>Snapshot identifier</dt><dd><code className="fingerprint">{dataset.id}</code></dd></div></dl>
    </section>
    <section className="card">
      <h2>Historical drift check</h2>
      {monitoring ? <>
        <p className="muted">Historical replay compares consecutive 28-day observed windows.</p>
        <dl className="data-bars">
          <div><dt>Previous window</dt><dd><span aria-hidden="true" style={{ width: `${100 * monitoring.previous_28_day_mean / driftMax}%` }} />{formatNumber(monitoring.previous_28_day_mean)} units/day</dd></div>
          <div><dt>Recent window</dt><dd><span aria-hidden="true" style={{ width: `${100 * monitoring.recent_28_day_mean / driftMax}%` }} />{formatNumber(monitoring.recent_28_day_mean)} units/day</dd></div>
        </dl>
        <p>Change in zero-day share <strong>{formatNumber(monitoring.zero_fraction_change * 100)} percentage points</strong></p>
      </> : <p className="muted">This run predates historical drift monitoring.</p>}
      {resources && <p>{formatNumber(resources.seconds)} seconds training · {formatNumber(resources.parent_peak_rss_bytes / 1048576)} MiB peak parent RSS · {formatNumber(resources.snapshot_bytes / 1024)} KiB Parquet.</p>}
    </section>
  </>;
}

export function Administration() {
  const state = useLoad<{ enabled_accounts_by_role: Record<string, number>; pending_recommendations: number; data_policy: string }>("/operations/administration");
  const readiness = useLoad<{ status: string }>("/ready");
  return <div className="overview-grid">
    <section className="card">
      <div className="card-heading"><h2>Workspace controls</h2><LockKeyhole size={17} aria-hidden="true" /></div>
      {state.error && <p className="error" role="alert">{state.error} <button onClick={state.reload}>Retry system status</button></p>}
      {state.loading && <div className="skeleton" role="status" aria-label="Loading system status" />}
      {state.value && <>
        <p className="notice">{state.value.data_policy}</p>
        <dl className="facts">
          <div><dt>Enabled analysts</dt><dd>{state.value.enabled_accounts_by_role.analyst ?? 0}</dd></div>
          <div><dt>Enabled managers</dt><dd>{state.value.enabled_accounts_by_role.manager ?? 0}</dd></div>
          <div><dt>Pending decisions</dt><dd><a href="#approvals">{state.value.pending_recommendations} in approval queue <ArrowUpRight size={13} aria-hidden="true" /></a></dd></div>
        </dl>
        <p className="muted">Account provisioning and model activation use operator-only commands.</p>
      </>}
    </section>
    <section className="card">
      <div className="card-heading"><h2>Service readiness</h2><Server size={17} aria-hidden="true" /></div>
      <p className="muted">The readiness endpoint checks the API’s database connection.</p>
      <p role="status"><span className={`tag ${readiness.error ? "rejected" : readiness.value?.status === "ok" ? "approved" : ""}`}>
        {readiness.error ? "Unavailable" : readiness.value?.status === "ok" ? "Ready" : "Checking…"}
      </span></p>
      <button className="secondary" type="button" disabled={readiness.loading} onClick={readiness.reload}>Check again</button>
    </section>
  </div>;
}

type Allocation = { spend: string; simulated_cost: number; allocation: {
  series_id: string; policy: string; ordered_units: number; purchase_cost: string; simulated_cost: number; stockout_days?: number; baseline_stockout_days?: number; fill_rate?: number | null;
}[] };

export function BudgetPlanner({ run, series, model, inspectSeries }: { run: Run; series: Series[]; model: Model; inspectSeries: (id: string) => void }) {
  const [chosen, setChosen] = useState<string[]>([]);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<{ result?: Allocation; error?: string; loading?: boolean }>({});
  const sortedAllocation = [...(status.result?.allocation ?? [])].sort((a, b) => (b.stockout_days ?? 0) - (a.stockout_days ?? 0));
  const riskCoverage = sortedAllocation.every((item) => item.stockout_days !== undefined);
  const atRisk = sortedAllocation.filter((item) => (item.stockout_days ?? 0) > 0).length;
  async function calculate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setStatus({ loading: true });
    try {
      setStatus({ result: await post<Allocation>("/inventory/budget", {
        max_spend: form.get("budget"),
        lines: chosen.map((id) => ({ run_id: run.id, series_id: id, model,
          purchasing_unit_cost: form.get(id),
          assumptions: { on_hand: Number(form.get("stock")), holding_cost: Number(form.get("holding")),
            shortage_cost: Number(form.get("shortage")), fixed_order_cost: Number(form.get("fixed")) } })),
      }) });
    } catch (error) {
      setStatus({ error: messageFor(error) });
    }
  }
  return <>
    <section className="card budget-panel">
      <h2>Purchasing budget</h2>
      <p className="muted">Choose up to seven item–store combinations. The purchasing limit applies to all orders placed in the 28-day simulation.</p>
      <form onSubmit={calculate} onChange={() => { if (!status.loading) setStatus({}); }}>
        <fieldset className="budget-fields" disabled={status.loading}><div className="budget-layout"><div>
        <h3>Constraints and costs</h3>
        <div className="form-grid">
          <label>Maximum purchasing spend<input name="budget" type="number" min="0" step=".01" defaultValue="1000" required /></label>
          <label>Opening stock per product<input name="stock" type="number" min="0" defaultValue="0" required /></label>
          <label>Daily holding cost per unit<input name="holding" type="number" min="0" step=".01" defaultValue=".05" required /></label>
          <label>Daily backorder cost per unit<input name="shortage" type="number" min="0" step=".01" defaultValue="1" required /></label>
          <label>Fixed cost per order<input name="fixed" type="number" min="0" step=".01" defaultValue="0" required /></label>
        </div>
        </div><div><div className="card-heading"><h3>Items to compare</h3><span className="tag">{chosen.length} of 7 selected</span></div>
        <label>Find products<input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Product or store" /></label>
        <div className="product-options">
          {series.filter((entry) => (entry.item_id + " " + entry.store_id).toLowerCase().includes(query.toLowerCase())).slice(0, 12).map((entry) =>
            <label className="queue-filter" key={entry.id}><input type="checkbox" checked={chosen.includes(entry.id)}
              disabled={!chosen.includes(entry.id) && chosen.length === 7}
              onChange={() => setChosen((current) => current.includes(entry.id) ? current.filter((id) => id !== entry.id) : [...current, entry.id])} />
              {entry.item_id} · {entry.store_id}
            </label>)}
        </div>
        <div className="form-grid">{chosen.map((id) => {
          const item = series.find((entry) => entry.id === id);
          return <label key={id}>Unit cost · {item ? `${item.item_id} · ${item.store_id}` : id}
            <input name={id} type="number" min=".01" step=".01" defaultValue="1" required />
          </label>;
        })}</div>
        </div></div></fieldset>
        <button type="submit" disabled={!chosen.length || status.loading}>{status.loading ? "Comparing…" : "Compare budget plans"}</button>
      </form>
      {status.error && <p role="alert" className="error">{status.error}</p>}
    </section>
    {status.result && <section className="card budget-result">
      <div className="card-heading"><h2>Simulated budget allocation</h2><span className="tag">Historical simulation</span></div>
      <div className="metric-grid">
        <div><span>Purchasing spend</span><strong>{formatNumber(Number(status.result.spend))}</strong></div>
        <div><span>Simulated operating cost</span><strong>{formatNumber(status.result.simulated_cost)}</strong></div>
        <div><span>Items with remaining stockouts</span><strong>{riskCoverage ? atRisk : "—"}</strong></div>
      </div>
      {atRisk > 0 && <p className="notice warning-note"><TriangleAlert size={15} aria-hidden="true" /> Review remaining stockouts before submitting an order.</p>}
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Budget allocation results"><table>
        <thead><tr><th>Series</th><th>Policy</th><th>Stockout days</th><th>Fill rate</th><th>Ordered units</th><th>Purchase cost</th><th>Scenario</th></tr></thead>
        <tbody>{sortedAllocation.map((item) => <tr key={item.series_id}><th>{item.series_id}</th><td>{title(item.policy)}</td>
          <td>{item.stockout_days === undefined ? "—" : `${item.baseline_stockout_days} → ${item.stockout_days}`}</td>
          <td>{item.fill_rate == null ? "—" : percent(item.fill_rate)}</td>
          <td>{formatNumber(item.ordered_units)}</td><td>{formatNumber(Number(item.purchase_cost))}</td>
          <td><button className="table-button" type="button" onClick={() => inspectSeries(item.series_id)}>Inspect <ArrowUpRight size={13} aria-hidden="true" /></button></td></tr>)}</tbody>
      </table></div>
      <p className="muted">Inspect opens the selected item with the lab’s own assumptions.</p>
    </section>}
  </>;
}
