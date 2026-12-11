# Forecast experiments

The local M5 baseline and stratified experimental profiles are preserved.
Private manifests retain their real parameters, metrics, detailed slices,
benchmark dates, and artifacts. The archived experiment report is stored with
the ignored local release evidence under `data/v2.2-qa/private/`. Use the
independently generated demo for any approved public preview. Its verified
dataset has 16 item–store series and 6,720 observations. Its three baseline
models publish 1,344 forecast points. The demo is a workflow illustration.

## 2.2 audit

- The lookback and model training labels end at the origin. Future date
  encodings require only the calendar. Price and named-event inputs are
  historical. Dataset selection is based on stable IDs. Unit tests
  perturb post-origin inputs to catch accidental use.
- Two origins tune LightGBM leaves using a seeded bounded Optuna grid.
  Three disjoint windows rank models. Two subsequent windows supply
  interval residuals and the final window supplies the report. The
  models share scoring windows, while only LightGBM has a tuned search.
- Absolute residuals pool series by horizon, and lower bounds clip at
  zero. Cross-series and time dependence limit coverage guarantees.
  Historical sales are not unconstrained demand. Tree feature gain
  explains model usage of features, without causal interpretation.
- The archived expanded batch replayed all immutable forecast points in 2.2.
  An isolated MLflow registry logged its real metrics and artifact bundle
  as version 1. Repeat registration returned the same version and
  reverified the mirror. A distinct PostgreSQL integration test uses
  controlled validation values and real artifact upload/download and
  forecast publication to exercise two promotions, rollback, and tamper
  rejection. It is a lifecycle test, not a benchmark result.
- Data Quality reports snapshot sparsity, price coverage and the
  difference between the last two 28-day observed windows. The reported
  drift and all forecast accuracy in these runs are historical. There is
  no live sales feed, drift alarm, or live forecast accuracy claim.

See [advanced pipeline](../jobs/advanced.py), [metrics](../jobs/advanced_metrics.py),
[GRU](../jobs/gru.py) and [registry](../jobs/registry.py).
