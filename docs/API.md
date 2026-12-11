# OpsPilot API

Browser requests use same-origin `/api/v1` and JSON. The API's generated
OpenAPI at `/openapi.json` describes Pydantic field constraints when you
connect directly to the local API. The web proxy exposes application API
routes and withholds the internal metrics endpoint.

| Endpoint | Access | Contract |
| --- | --- | --- |
| `GET /health`, `GET /ready` | Anonymous | Liveness is independent of PostgreSQL. Readiness checks database connectivity and the Alembic head. Demo readiness also checks synthetic dataset identity and publication. |
| `POST /auth/login`, `POST /auth/logout` | Exact request origin | Login accepts email and password. It sets an HttpOnly, SameSite Strict session cookie. HTTPS uses a Secure, host-only cookie. Logout revokes the current session. |
| `GET /auth/me` | Signed in | Account UUID, email and role. |
| `GET /forecasts/runs` | Signed in | Up to 25 published runs, model metrics, origin and activation state. |
| `GET /forecasts/{run_id}/series` | Signed in | Run series keys and store/product hierarchy. |
| `GET /forecasts/{run_id}/series/{series_id}` | Signed in | Optional `model` and `history_days` (1–365). Verified observed history, contiguous 28-day forecast, nullable interval bounds and available diagnostics. |
| `POST /inventory/simulate` | Signed in | Takes run UUID, series ID, optional model and bounded assumptions. Returns temporary scenario outcomes. |
| `POST /inventory/budget` | Signed in | Takes up to seven unique series with purchase prices, assumptions and a spend limit. Returns selected policies, purchase and operating costs, historical stockout days and fill rates. |
| `GET /inventory/scenarios`, `POST /inventory/scenarios` | Signed in | Author-owned saved simulations. List takes `offset`. Store uses a client UUID as `request_id`. |
| `GET /inventory/recommendations`, `GET /inventory/recommendations/{id}` | Owner or manager | List supports offset, limit, pending, order and search. Detail includes saved scenario context and audit history. |
| `POST /inventory/recommendations` | Analyst | Takes scenario data and a request UUID. Quantity must be positive. Repeated UUID and body return the original result. |
| `POST /inventory/recommendations/{id}/decision` | Manager | Approve or reject a pending record. Rejection requires a reason. Status and audit persist atomically. |
| `GET /operations/runs/{run_id}` | Signed in | Dataset and historical drift profile, validation folds, group metrics, tree gain and model activation history where recorded. |
| `GET /operations/administration` | Manager | Enabled account counts, pending decisions and the deployment data policy. |
| `GET /metrics` (outside versioned prefix) | Internal network | Prometheus exposition for process, database and persisted pipeline metrics. |

Writes check the exact browser origin. Error bodies contain `detail`.
Common cases are 401 for an expired session, 403 for a forbidden origin or
role, 404 for unavailable or unauthorized objects, 409 for incomplete
immutable forecasts or conflicting requests, 422 for validation failures,
429 for proxy throttling, and 503 for readiness or observed-file failures.
An all-zero complete forecast is a successful response.

Related code lives under [backend/api/v1](../backend/api/v1).
