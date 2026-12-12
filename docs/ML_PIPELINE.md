# Data engineering and forecasting

OpsPilot keeps training and batch publication outside the API request path. Docker has separate API, jobs and advanced-worker targets. An independent demo generator creates 420 days for sixteen item–store pairs from seeded Poisson draws with weekday effects. No retail assets feed this demo.

```mermaid
flowchart LR
  M5["Permitted local M5 sales, calendar and prices"] --> Verify["Verify source hashes and join keys"]
  Verify --> Shape["Sample IDs, unpivot sales and join dimensions"]
  Shape --> Parquet["Partition-free Parquet snapshot and checksum"]
  Independent["Independent seeded sales generator"] --> Parquet
  Parquet --> Dataset["Register dataset and series in PostgreSQL"]
  Parquet --> Training["Train and backtest offline"]
```

Pandas reshapes wide daily sales and DuckDB queries and writes compressed Parquet. The database stores IDs, metadata and forecast points for transactional serving. This avoids putting the entire historical panel in PostgreSQL, at the cost of backing up the database and files together.

## Training and temporal evaluation

```mermaid
flowchart LR
  Inputs["Origin-limited lags, history and calendar"] --> Tune["2 windows: tune LightGBM leaves"]
  Tune --> Select["3 windows: rank all five models by MAE"]
  Select --> Cal["2 windows: calibrate intervals by horizon"]
  Cal --> Report["1 historical benchmark: point and interval metrics"]
  Report --> Refit["Refit on full history"]
  Refit --> Batch["Publish next 28 target dates per model and series"]
```

The baseline uses seasonal naive, direct LightGBM with L1 and a feed-forward PyTorch network. The advanced family compares seasonal naive, TSB, Poisson LightGBM, Poisson XGBoost and a direct PyTorch GRU. The tree models handle nonlinear tabular features, TSB separates demand occurrence from size, and the GRU models sequential history. The GRU runs in a separate process to avoid OpenMP runtime conflicts. Only LightGBM receives the bounded Optuna search. Each fold uses history available at its origin, and training labels end before its scoring targets. The historical benchmark has been inspected before. It supports retrospective comparisons with limited generalization claims.

[Experiment results and interpretation](EXPERIMENTS.md) · [Baseline origin and feature generation](../jobs/forecasting.py) · [Advanced fold implementation](../jobs/advanced.py) · [Model code](../jobs/advanced_models.py) · [Metric formulas](../LEARNING_GUIDE.md#evaluation-and-calibration)

## Private M5 runs

The [University of Nicosia M5 publication](https://doi.org/10.5281/zenodo.10203108) documents the dataset. Use it only when permitted. Keep raw CSVs, local benchmark outputs, proofs and model weights in ignored storage. Redistribution permission remains unverified. See the [private runtime](DEPLOYMENT.md#private-m5-workspace).

```sh
.venv/bin/python -m jobs.ingest --store CA_1 --items 64
.venv/bin/python -m jobs.train DATASET_ID
.venv/bin/python -m jobs.publish RUN_ID

.venv/bin/python -m pip install -r jobs/requirements-advanced.txt
.venv/bin/python -m jobs.ingest --profile smoke
.venv/bin/python -m jobs.advanced train DATASET_ID --profile smoke --trials 3
.venv/bin/python -m jobs.advanced publish RUN_ID
```

Ingest prints the dataset ID and training prints the run ID. The profiles cap series selection, training origins and iterations. The M5 baseline keeps four validation folds and a final historical reporting window, then refits on all observed data. Figures and artifacts for original M5 experiments stay in the preserved private archive.
