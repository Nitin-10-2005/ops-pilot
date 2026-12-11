import { FlaskConical, ArrowUpRight } from "lucide-react";
import { lazy, Suspense, useEffect, useRef, useState, type FormEvent } from "react";
import { messageFor, post, useLoad } from "../../api";
import { formatNumber, modelNames, type Assumptions, type Model, type Outcome, type Policy, type Profile, type Recommendation, type SavedScenario, type Scenario } from "./types";

const InventoryTrajectory = lazy(() => import("./ForecastChart").then((module) => ({ default: module.InventoryTrajectory })));

type NumericAssumption = Exclude<keyof Assumptions, "multi_period" | "use_forecast_error">;
const fields: { key: NumericAssumption; label: string; initial: number; step?: number; advanced?: boolean }[] = [
  { key: "on_hand", label: "On-hand units", initial: 0 },
  { key: "on_order", label: "Inbound units", initial: 0 },
  { key: "inbound_day", label: "Inbound arrival day", initial: 1 },
  { key: "backorders", label: "Backordered units", initial: 0 },
  { key: "lead_days", label: "Lead days", initial: 7 },
  { key: "review_days", label: "Review days", initial: 7 },
  { key: "service_level", label: "Service level (fraction)", initial: 0.95, step: 0.001 },
  { key: "daily_error_sd", label: "Daily demand error standard deviation", initial: 0, step: 0.01 },
  { key: "pack_size", label: "Pack size", initial: 1 },
  { key: "demand_multiplier", label: "Demand multiplier", initial: 1, step: 0.01 },
  { key: "holding_cost", label: "Holding cost per unit per day", initial: 0, step: 0.01 },
  { key: "shortage_cost", label: "Backorder cost per unit per day", initial: 0, step: 0.01 },
  { key: "fixed_order_cost", label: "Fixed cost per order", initial: 0, step: 0.01, advanced: true },
  { key: "shock_multiplier", label: "Demand shock multiplier", initial: 1, step: 0.01, advanced: true },
  { key: "shock_start", label: "Demand shock starts on day", initial: 1, advanced: true },
  { key: "shock_end", label: "Demand shock ends on day", initial: 28, advanced: true },
  { key: "supplier_delay", label: "Supplier delay in days", initial: 0, advanced: true },
];

const policyLabels = { no_order: "No new order", reorder_point: "Reorder point",
  period_end: "Order to period-end target", time_phased: "Timed replenishment" };
const percent = (value: number | null | undefined) => value == null ? "—" : `${formatNumber(value * 100)}%`;

export function ScenarioAssumptions({ assumptions }: { assumptions: Assumptions }) {
  return <dl className="assumption-list">{fields.filter(({ advanced }) => !advanced || assumptions.multi_period).map(({ key, label }) => {
    const value = assumptions[key];
    return <div key={key}><dt>{label}</dt><dd>{value === undefined ? "—" : formatNumber(value)}</dd></div>;
  })}</dl>;
}

export function PolicyResults({ outcome, dark }: { outcome: Outcome; dark: boolean }) {
  const [showChart, setShowChart] = useState(false);
  if (!outcome.policies) return <p>Stockout days {outcome.baseline_stockout_days} without a new order, {outcome.proposed_stockout_days} with the saved order. This scenario predates cost and policy comparisons.</p>;
  const policyResults = outcome.policies;
  const policies = (Object.keys(policyLabels) as (keyof typeof policyLabels)[]).flatMap((name) => {
    const result = policyResults[name];
    return result ? [[name, result] as [keyof typeof policyLabels, Policy]] : [];
  });
  const repeated = policies.some(([, policy]) => policy.orders !== undefined);
  const maxCost = Math.max(...policies.map(([, policy]) => policy.total_cost), 1);
  return <>
    <div className="policy-summary">
      {policies.map(([name, policy]) => <div className="policy-item" data-policy={name} key={name}>
        <strong>{policyLabels[name]}</strong>
        <dl><div><dt>Stockout days</dt><dd>{policy.stockout_days}</dd></div>
          <div><dt>Simulated cost</dt><dd>{formatNumber(policy.total_cost)}</dd></div>
          {repeated && <div><dt>Fill rate</dt><dd>{percent(policy.fill_rate)}</dd></div>}</dl>
        <div className="cost-bar" aria-hidden="true">
          <span className="holding" style={{ width: `${100 * policy.holding_cost / maxCost}%` }} />
          <span className="ordering" style={{ width: `${100 * (policy.fixed_order_cost ?? 0) / maxCost}%` }} />
          <span className="shortage" style={{ width: `${100 * policy.shortage_cost / maxCost}%` }} />
        </div>
      </div>)}
    </div>
    <div className="legend cost-legend"><span className="holding">Holding</span>{repeated && <span className="ordering">Ordering</span>}
      <span className="shortage">Backorders</span><span className="plain">Costs use the input currency.</span></div>
    <div className="table-scroll policy-detail" tabIndex={0} role="region" aria-label="Detailed policy comparison"><table>
      <thead><tr><th>Policy</th><th>Order today</th><th>Stockout days</th>
        {repeated && <><th>Orders</th><th>Fill rate</th><th>Cycle service</th><th>Ending backorders</th><th>Ordering cost</th></>}
        <th>Holding cost</th><th>Backorder cost</th><th>Total cost</th></tr></thead>
      <tbody>{policies.map(([name, policy]) => <tr key={name}>
        <th>{policyLabels[name]}</th><td>{formatNumber(policy.quantity)}</td><td>{policy.stockout_days}</td>
        {repeated && <><td>{policy.orders?.length}</td><td>{percent(policy.fill_rate)}</td><td>{percent(policy.cycle_service)}</td>
          <td>{formatNumber(policy.ending_backorders ?? 0)}</td><td>{formatNumber(policy.fixed_order_cost ?? 0)}</td></>}
        <td>{formatNumber(policy.holding_cost)}</td><td>{formatNumber(policy.shortage_cost)}</td><td>{formatNumber(policy.total_cost)}</td>
      </tr>)}</tbody>
    </table></div>
    <details>
      <summary>View daily inventory balances</summary>
      <button type="button" className="secondary" onClick={() => setShowChart(!showChart)}>{showChart ? "Hide trajectory chart" : "Show trajectory chart"}</button>
      {showChart && <Suspense fallback={<div className="skeleton" role="status" aria-label="Loading inventory chart" />}>
        <InventoryTrajectory dates={outcome.dates} dark={dark} trajectories={policies.map(([name, policy]) => ({
          name: policyLabels[name], balances: policy.balances,
        }))} />
      </Suspense>}
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Daily inventory balances"><table>
        <thead><tr><th>Date</th>{policies.map(([name]) => <th key={name}>{policyLabels[name]}</th>)}</tr></thead>
        <tbody>{outcome.dates.map((day, index) => <tr key={day}><td>{day}</td>
          {policies.map(([name, policy]) => <td key={name}>{formatNumber(policy.balances[index])}</td>)}
        </tr>)}</tbody>
      </table></div>
    </details>
    {outcome.sensitivity && <details><summary>Demand sensitivity for timed replenishment</summary>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Demand sensitivity outcomes"><table>
        <thead><tr><th>Demand multiplier</th><th>Stockout days</th><th>Immediate fill rate</th><th>Total simulated cost</th></tr></thead>
        <tbody>{outcome.sensitivity.map((row) => <tr key={row.demand_multiplier}><td>{row.demand_multiplier}×</td>
          <td>{row.stockout_days}</td><td>{percent(row.fill_rate)}</td><td>{formatNumber(row.total_cost)}</td>
        </tr>)}</tbody>
      </table></div>
    </details>}
  </>;
}

export function InventoryLab({ runId, series, model, role, dark }: {
  runId: string; series: string; model: Model; role: Profile["role"]; dark: boolean;
}) {
  const [simulation, setSimulation] = useState<{ scenario: Scenario; outcome: Outcome; requestId: string }>();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [savedId, setSavedId] = useState("");
  const [repeated, setRepeated] = useState(false);
  const [savedOffset, setSavedOffset] = useState(0);
  const [openScenario, setOpenScenario] = useState<SavedScenario>();
  const collection = useLoad<SavedScenario[]>(`/inventory/scenarios?offset=${savedOffset}`);
  const resultHeading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (simulation) resultHeading.current?.focus();
  }, [simulation]);

  async function simulate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const numeric = fields.filter(({ advanced }) => !advanced || repeated);
    const assumptions = {
      ...Object.fromEntries(numeric.map(({ key }) => [key, Number(form.get(key))])),
      multi_period: repeated, use_forecast_error: repeated && form.get("use_forecast_error") === "on",
    } as Assumptions;
    const scenario = { run_id: runId, series_id: series, model, assumptions };
    setError("");
    setConfirmation("");
    setSimulation(undefined);
    setPending(true);
    try {
      const outcome = await post<Outcome>("/inventory/simulate", scenario);
      setSimulation({ scenario, outcome, requestId: crypto.randomUUID() });
    } catch (error) {
      setError(messageFor(error));
    } finally {
      setPending(false);
    }
  }

  async function submit() {
    if (!simulation) return;
    setPending(true);
    setError("");
    try {
      const saved = await post<Recommendation>("/inventory/recommendations", {
        ...simulation.scenario, request_id: simulation.requestId,
      });
      setConfirmation(`Submitted ${formatNumber(saved.quantity)} units for manager approval.`);
    } catch (error) {
      setError(messageFor(error));
    } finally {
      setPending(false);
    }
  }

  async function save() {
    if (!simulation) return;
    setPending(true);
    setError("");
    try {
      const saved = await post<SavedScenario>("/inventory/scenarios", {
        ...simulation.scenario, request_id: simulation.requestId,
      });
      setSavedId(saved.id);
      setSavedOffset(0);
      collection.reload();
    } catch (error) {
      setError(messageFor(error));
    } finally {
      setPending(false);
    }
  }

  const outcome = simulation?.outcome;
  const groups = [
    { name: "Stock and delivery", keys: ["on_hand", "on_order", "inbound_day", "backorders", "lead_days", "review_days"] },
    { name: "Demand and service", keys: ["service_level", "daily_error_sd", "pack_size", "demand_multiplier"] },
    { name: "Costs", keys: ["holding_cost", "shortage_cost", "fixed_order_cost"] },
    { name: "Disruption", keys: ["shock_multiplier", "shock_start", "shock_end", "supplier_delay"] },
  ];
  return <>
    <div className="scenario-layout">
    <section className="card scenario-form">
      <h2>Simulated inventory assumptions</h2>
      <p className="muted">Day 1 is the first forecast day. Lead and review days must fit within 28 days.</p>
      <form onSubmit={simulate} onChange={() => { setSimulation(undefined); setConfirmation(""); setError(""); }}>
        <div className="scenario-switches">
          <label className="queue-filter"><input type="checkbox" disabled={pending} checked={repeated} onChange={(event) => setRepeated(event.target.checked)} /> Compare repeated ordering and disruptions</label>
          {repeated && <label className="queue-filter"><input type="checkbox" disabled={pending} name="use_forecast_error" /> Estimate safety stock from model calibration</label>}
        </div>
        <div className="field-groups">
        {groups.filter(({ name }) => name !== "Disruption" || repeated).map(({ name, keys }) =>
          <fieldset key={name} className="form-grid field-group" disabled={pending}>
            <legend>{name}</legend>
            {fields.filter(({ key, advanced }) => keys.includes(key) && (!advanced || repeated)).map(({ key, label, initial, step }) => <label key={key}>{label}
              <input type="number" name={key} min={0} step={step ?? 1} defaultValue={initial} required />
            </label>)}
          </fieldset>)}
        </div>
        <p className="muted form-note">Use one currency for costs. Safety stock assumes independent daily errors.</p>
        <button disabled={!series || pending} type="submit"><FlaskConical size={15} aria-hidden="true" />{pending ? "Working…" : "Simulate scenario"}</button>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
    </section>
    {outcome ? <section className="card scenario-result">
      <div className="card-heading"><h2 tabIndex={-1} ref={resultHeading}>Scenario results</h2><span className="tag">Historical simulation</span></div>
      <div className="metric-grid">
        <div><span>Proposed order</span><strong>{formatNumber(outcome.quantity)} units</strong></div>
        <div><span>{outcome.order_up_to === undefined ? "Protection-period demand" : "Order-up-to level"}</span><strong>{formatNumber(outcome.order_up_to ?? outcome.protection_demand)}</strong></div>
        <div><span>Stockout days</span><strong>{outcome.baseline_stockout_days} → {outcome.proposed_stockout_days}</strong></div>
      </div>
      <p className={outcome.pre_arrival_stockout_days ? "notice warning-note" : "muted"}>
        {outcome.pre_arrival_stockout_days ? `${outcome.pre_arrival_stockout_days} stockout days before an order can arrive on day ${outcome.order_arrival_day}.` : "No stockout days are projected before the earliest arrival."}
      </p>
      <p className="muted">{outcome.safety_stock_enabled ? `Safety stock is ${formatNumber(outcome.safety_stock)} units using ${outcome.error_source === "historical validation residuals" ? "historical model calibration" : "your daily forecast error estimate"}.` : "Safety stock is off because the daily forecast error estimate is zero."}</p>
      <PolicyResults outcome={outcome} dark={dark} />
      <div className="actions">
      <button className="secondary" type="button" disabled={pending || savedId === simulation?.requestId} onClick={save}>Save scenario</button>
      {role === "analyst" && outcome.quantity > 0 && <button type="button" disabled={pending || Boolean(confirmation)} onClick={submit}>Submit recommendation</button>}
      </div>
      {savedId === simulation?.requestId && <p className="success" role="status">Scenario saved.</p>}
      {confirmation && <p className="success" role="status">{confirmation}</p>}
    </section> : <section className="card scenario-result">
      <div className="empty-state"><FlaskConical size={23} aria-hidden="true" /><div><strong>{pending ? "Simulating stock and orders…" : "Compare policy outcomes here"}</strong>
        <p>Run a scenario to see how costs, order quantities and stockout days change.</p></div></div>
    </section>}
    </div>
    <section className="card saved-panel">
      <h2>Saved scenarios</h2>
      {collection.loading && <p role="status">Loading saved scenarios…</p>}
      {collection.error && <p role="alert">{collection.error} <button onClick={collection.reload}>Retry saved scenarios</button></p>}
      {collection.value?.length === 0 && <p>No saved scenarios on this page.</p>}
      {collection.value?.map((entry) => <p key={entry.id}>
        <button type="button" className="table-button saved-row" aria-expanded={openScenario?.id === entry.id} onClick={() => setOpenScenario(openScenario?.id === entry.id ? undefined : entry)}>
          <span><strong>{entry.series_id}</strong><small>{modelNames[entry.model]} · {new Date(entry.created_at).toLocaleString()}</small></span><ArrowUpRight size={14} aria-hidden="true" />
        </button>
      </p>)}
      <div className="actions">
        {savedOffset > 0 && <button className="secondary" onClick={() => setSavedOffset(savedOffset - 25)}>Previous scenarios</button>}
        {collection.value?.length === 25 && <button className="secondary" onClick={() => setSavedOffset(savedOffset + 25)}>More scenarios</button>}
      </div>
      {openScenario && <article>
        <h3>Saved scenario for {openScenario.series_id}</h3>
        <p>Historical forecast origin {openScenario.outcome.forecast_origin}.</p>
        <ScenarioAssumptions assumptions={openScenario.assumptions} />
        <PolicyResults outcome={openScenario.outcome} dark={dark} />
      </article>}
    </section>
  </>;
}
