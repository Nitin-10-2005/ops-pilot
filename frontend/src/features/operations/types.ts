export const models = ["seasonal_naive", "lightgbm", "pytorch", "tsb", "xgboost", "gru"] as const;
export type Model = typeof models[number];
export const modelNames: Record<Model, string> = {
  seasonal_naive: "Seasonal naive",
  lightgbm: "LightGBM",
  pytorch: "PyTorch",
  tsb: "TSB intermittent demand",
  xgboost: "XGBoost",
  gru: "PyTorch GRU",
};

export type Profile = { id: string; email: string; role: "analyst" | "manager" };
export type Scores = { mae: number; rmse: number; wape: number | null; observations: number;
  bias?: number; rmsse?: number | null; subset_bottom_level_wrmsse?: number | null;
  coverage_80?: number; pinball_lower?: number; pinball_upper?: number };
export type Run = {
  id: string; origin: string; selected_model: Model; source: string;
  models: Model[]; active: boolean; profile: string;
  store_id: string; series_count: number; observation_count: number;
  comparison: {
    mean_validation_mae: Record<Model, number>;
    holdout: { from: string; through: string; status?: string; metrics: Record<Model, Scores> };
  };
};
export type Series = { id: string; item_id: string; store_id: string; category_id: string; state_id: string };
export type Point = { date: string; units: number; lower?: number | null; upper?: number | null };
export type Forecast = {
  origin: string; model: Model; source: string; observed: Point[]; forecast: Point[];
  diagnostics: { product: Scores | null; by_horizon: Scores[] } | null;
};
export type Recommendation = {
  id: string; author_id: string; run_id: string; series_id: string;
  model: Model; status: "pending" | "approved" | "rejected"; quantity: number; created_at: string;
};
export type Assumptions = {
  on_hand: number; on_order: number; inbound_day: number; backorders: number;
  lead_days: number; review_days: number; service_level: number; daily_error_sd: number;
  pack_size: number; demand_multiplier: number;
  holding_cost: number; shortage_cost: number;
  multi_period?: boolean; fixed_order_cost?: number; shock_multiplier?: number;
  shock_start?: number; shock_end?: number; supplier_delay?: number; use_forecast_error?: boolean;
};
export type Scenario = { run_id: string; series_id: string; model: Model; assumptions: Assumptions };
export type SavedScenario = Scenario & { id: string; created_at: string; outcome: Outcome };
export type Policy = {
  quantity: number; stockout_days: number; holding_unit_days: number; shortage_unit_days: number;
  holding_cost: number; shortage_cost: number; total_cost: number; balances: number[];
  orders?: { placed_day: number; arrival_day: number; quantity: number }[];
  fixed_order_cost?: number; fill_rate?: number | null; cycle_service?: number; ending_backorders?: number;
};
export type Outcome = {
  quantity: number; order_up_to: number; inventory_position: number; protection_demand: number;
  safety_stock: number; baseline_stockout_days: number; proposed_stockout_days: number;
  baseline_balance: number[]; proposed_balance: number[]; dates: string[];
  forecast_origin?: string; order_arrival_day?: number; pre_arrival_stockout_days?: number;
  safety_stock_enabled?: boolean;
  error_source?: "historical validation residuals" | "manual assumption";
  policies?: Partial<Record<"no_order" | "period_end" | "time_phased" | "reorder_point", Policy>>;
  sensitivity?: { demand_multiplier: number; stockout_days: number; total_cost: number; fill_rate: number | null }[];
};
export type RecommendationDetail = Recommendation & {
  forecast_origin: string;
  assumptions: Assumptions; outcome: Outcome;
  audit: { action: string; actor_id: string; reason: string | null; occurred_at: string }[];
};

const numbers = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 });
export const formatNumber = (value: number) => numbers.format(value);
