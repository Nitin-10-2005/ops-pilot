import { Download } from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { useLoad } from "../../api";
import { formatNumber, modelNames, models, type Forecast, type Model, type Run } from "./types";

const ForecastChart = lazy(() => import("./ForecastChart").then((module) => ({ default: module.ForecastChart })));
const modelScore = new Intl.NumberFormat(undefined, { minimumFractionDigits: 3, maximumFractionDigits: 3 });

export function ModelComparison({ run }: { run: Run }) {
  const holdout = run.comparison.holdout;
  return (
    <section className="card">
      <h2>Model comparison</h2>
      <p className="muted">Selected by validation MAE. Holdout {holdout.from} to {holdout.through}.</p>
      {holdout.status && <p className="muted">{holdout.status}</p>}
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Model comparison scores">
        <table>
          <thead><tr><th>Model</th><th>Validation MAE</th><th>Holdout MAE</th><th>Holdout WAPE</th><th>Bias</th><th>RMSSE</th><th>80% interval coverage</th></tr></thead>
          <tbody>{(run.models.length ? run.models : models.filter((model) => holdout.metrics[model])).map((model) => {
            const score = holdout.metrics[model];
            if (!score) return null;
            return <tr key={model}>
              <th>{modelNames[model]} {run.selected_model === model && <span className="tag">Selected</span>}</th>
              <td>{modelScore.format(run.comparison.mean_validation_mae[model])}</td>
              <td>{modelScore.format(score.mae)}</td>
              <td>{score.wape === null ? "—" : `${formatNumber(score.wape * 100)}%`}</td>
              <td>{score.bias == null ? "—" : modelScore.format(score.bias)}</td>
              <td>{score.rmsse == null ? "—" : modelScore.format(score.rmsse)}</td>
              <td>{score.coverage_80 == null ? "—" : `${formatNumber(score.coverage_80 * 100)}%`}</td>
            </tr>;
          })}</tbody>
        </table>
      </div>
    </section>
  );
}

export function ForecastExplorer({ run, series, model, dark }: { run: Run; series: string; model: Model; dark: boolean }) {
  const [historyDays, setHistoryDays] = useState(56);
  const [forecastOnly, setForecastOnly] = useState(false);
  const historyQuery = historyDays === 56 ? "" : `&history_days=${historyDays}`;
  const path = series && `/forecasts/${run.id}/series/${encodeURIComponent(series)}?model=${model}${historyQuery}`;
  const { value, error, loading, reload } = useLoad<Forecast>(path || undefined);
  if (error) return <section className="card"><h2>Forecast unavailable</h2><p className="error" role="alert">{error}</p><button onClick={reload}>Retry forecast</button></section>;
  if (!value) return loading
    ? <div className="skeleton chart-skeleton" role="status" aria-label="Loading forecast" />
    : <p className="notice" role="status">Select a product with a published forecast.</p>;
  const bars = [
    ...value.observed.map((point) => ({ ...point, kind: "observed" })),
    ...value.forecast.map((point) => ({ ...point, kind: "forecast" })),
  ];
  const maximum = Math.max(1, Math.ceil(Math.max(...bars.map((point) => point.units))));
  const allZero = value.forecast.every(({ units }) => units === 0);
  const originPercent = (100 * value.observed.length) / bars.length;
  const interval = value.forecast.some(({ lower, upper }) => lower != null && upper != null);
  const exportCsv = () => {
    const lines = ["date,source,units,lower,upper", ...bars.map((point) =>
      [point.date, point.kind, point.units, point.lower ?? "", point.upper ?? ""].join(","))];
    const url = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/csv" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `opspilot-${value.origin}-${value.model}.csv`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  return <>
    <section className="card forecast-panel">
      <div className="card-heading"><h2>Daily units</h2><button className="secondary" onClick={exportCsv}><Download size={14} aria-hidden="true" /> Export CSV</button></div>
      <p className="muted">Historical forecast origin {value.origin}. {modelNames[value.model]} projects 28 days.</p>
      <div className="chart-controls"><label className="compact-control">Sales history<select value={historyDays} onChange={(event) => setHistoryDays(Number(event.target.value))}>
        <option value={28}>28 days</option><option value={56}>56 days</option><option value={112}>112 days</option><option value={365}>365 days</option>
      </select></label>
        {interval && <div className="segmented" role="group" aria-label="Chart range">
          <button type="button" aria-pressed={!forecastOnly} onClick={() => setForecastOnly(false)}>All dates</button>
          <button type="button" aria-pressed={forecastOnly} onClick={() => setForecastOnly(true)}>Forecast window</button>
        </div>}
      </div>
      <div className="legend"><span className="observed">Observed sales · {value.source}</span><span className="forecast">Forecast</span>{interval && <span className="interval">Nominal 80% interval</span>}</div>
      {allZero && <p role="status">All {value.forecast.length} forecast days are present and predict zero units.</p>}
      {interval ? <Suspense fallback={<div className="skeleton" role="status" aria-label="Loading forecast chart" />}>
        <ForecastChart value={value} dark={dark} forecastOnly={forecastOnly} />
      </Suspense> : <><p className="chart-axis">Units sold per day</p>
      <div className="forecast-chart" aria-hidden="true">
        <div className="chart-ticks">{[maximum, maximum / 2, 0].map((tick) => <span key={tick}>{formatNumber(tick)}</span>)}</div>
        <div className="chart-area">
          <div className="bars">{bars.map((point) => <span
            key={point.date} className={`${point.kind}${point.units === 0 ? " zero" : ""}`}
            data-zero-forecast={point.kind === "forecast" && point.units === 0 ? "" : undefined}
            style={{ height: `${(100 * point.units) / maximum}%` }}
            title={`${point.date} · ${formatNumber(point.units)} units`}
          />)}</div>
          <div className="origin-marker" style={{ left: `${originPercent}%` }}><span>Forecast starts</span></div>
          <div className="chart-range"><span>{bars[0]?.date}</span><span>{bars.at(-1)?.date}</span></div>
        </div>
      </div></>}
      <details>
        <summary>View observed and forecast values</summary>
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Observed and forecast values">
          <table>
            <thead><tr><th>Date</th><th>Source</th><th>Units</th>{interval && <><th>Lower bound</th><th>Upper bound</th></>}</tr></thead>
            <tbody>{bars.map((point) => <tr key={point.date}><td>{point.date}</td><td>{point.kind}</td><td>{formatNumber(point.units)}</td>
              {interval && <><td>{point.lower == null ? "—" : formatNumber(point.lower)}</td><td>{point.upper == null ? "—" : formatNumber(point.upper)}</td></>}
            </tr>)}</tbody>
          </table>
        </div>
      </details>
    </section>
    {value.diagnostics && <section className="card diagnostics-panel">
      <h2>Holdout diagnostics</h2>
      {value.diagnostics.product && <p><strong>{formatNumber(value.diagnostics.product.mae)} units</strong> mean absolute error for this item across {value.diagnostics.product.observations} days.</p>}
      <details><summary>Error by days ahead across all products</summary>
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Forecast error by days ahead"><table>
          <thead><tr><th>Days ahead</th><th>Mean absolute error (units)</th><th>Weighted absolute error</th></tr></thead>
          <tbody>{value.diagnostics.by_horizon.map((score, index) => <tr key={index}><td>{index + 1}</td>
            <td>{formatNumber(score.mae)}</td><td>{score.wape === null ? "—" : `${formatNumber(score.wape * 100)}%`}</td>
          </tr>)}</tbody>
        </table></div>
      </details>
    </section>}
    <ModelComparison run={run} />
  </>;
}
