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

## Independent showcase benchmark

This measured December 12, 2026 run uses the tagged application and a
disposable synthetic workspace. It retains the generator's 420 days ×
16 series and adds only synthetic schema fields for the advanced learner
(constant unit price and no named events). It uses the smoke computation
budget, three Optuna trials, seed 42 and 28 target days. Each reporting
window includes 448 item-day observations. The advanced pipeline labels
the report for January 27 to February 23, 2025 as a reused historical
benchmark. Its separate full-history refit published 2,240 forecast
points and registered its bundle as MLflow version 1. No promotion was
performed for the gallery.

| Advanced model | Mean selection MAE | Historical MAE | RMSE | WAPE | 80% interval coverage | Mean interval width |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Seasonal naive | 1.818 | 1.801 | 2.450 | 57.68% | 87.50% | 5.460 |
| TSB | 1.460 | 1.448 | 1.971 | 46.38% | 83.26% | 4.463 |
| LightGBM Poisson | 1.476 | 1.472 | 1.934 | 47.13% | 83.93% | 4.627 |
| XGBoost Poisson | 1.480 | 1.466 | 1.930 | 46.95% | 84.82% | 4.576 |
| PyTorch GRU | 3.113 | 3.062 | 4.014 | 98.05% | 83.71% | 5.586 |

TSB was selected by validation MAE. XGBoost had the lowest historical
RMSE, while GRU underpredicted by 3.026 units/day on average. Coverage
can look acceptable even with poor point forecasts and wider bounds.
Constant prices make bottom-level revenue weighting a proxy for
synthetic volume. These results cannot establish real retail accuracy.

| Default demo baseline | Mean validation MAE | Historical MAE | WAPE |
| --- | ---: | ---: | ---: |
| Seasonal naive | 1.795 | 1.801 | 57.68% |
| LightGBM L1 | 1.291 | 1.293 | 41.40% |
| PyTorch feed-forward | 1.416 | 1.333 | 42.69% |

The default demo uses four validation windows and has no interval
calibration. Its model definitions, hyperparameters and fold design
differ from the advanced run. The two tables should be interpreted
separately. Their sales are generated. Their forecasts are model output.
Inventory performance and approvals are simulated decisions.

[Pipeline and fold design](ML_PIPELINE.md) · [Actual screenshots](SHOWCASE.md)
