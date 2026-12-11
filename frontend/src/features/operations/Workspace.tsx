import { useEffect, useRef, useState } from "react";
import { Activity, Boxes, ChartNoAxesCombined, Database, FlaskConical, LayoutDashboard, Moon, PanelLeft, Settings, ShieldCheck, Sun, X, ChevronRight, LogOut, SlidersHorizontal } from "lucide-react";
import { useLoad } from "../../api";
import { Dashboard } from "./Dashboard";
import { ForecastExplorer } from "./Forecasts";
import { InventoryLab } from "./Inventory";
import { Administration, BudgetPlanner, DataQuality, ModelObservatory } from "./Operations";
import { modelNames, type Model, type Profile, type Run, type Series } from "./types";

const pages = [
  { id: "dashboard", label: "Operations Command Center", short: "Command Center", icon: LayoutDashboard, group: "Planning" },
  { id: "forecast", label: "Forecast Intelligence", short: "Forecast Intelligence", icon: ChartNoAxesCombined, group: "Planning" },
  { id: "planning", label: "Inventory Intelligence", short: "Inventory Intelligence", icon: Boxes, group: "Planning" },
  { id: "inventory", label: "Scenario Laboratory", short: "Scenario Laboratory", icon: FlaskConical, group: "Planning" },
  { id: "approvals", label: "Approval Center", short: "Approval Center", icon: ShieldCheck, group: "Management" },
  { id: "models", label: "ML Model Observatory", short: "Model Observatory", icon: Activity, group: "Management" },
  { id: "data", label: "Data Quality Center", short: "Data Quality Center", icon: Database, group: "Management" },
  { id: "admin", label: "System Administration", short: "Administration", icon: Settings, group: "Management" },
] as const;

function activePage() {
  return pages.find((page) => `#${page.id}` === window.location.hash) ?? pages[0];
}

const pagePurpose: Record<(typeof pages)[number]["id"], string> = {
  dashboard: "Review decisions that need attention and the forecast behind them.",
  forecast: "Inspect projected demand, uncertainty and historical model error.",
  planning: "Compare replenishment choices under a purchasing limit.",
  inventory: "Test stock, demand and supplier assumptions before placing an order.",
  approvals: "Review recommendations with their saved assumptions and audit history.",
  models: "Compare experiments, validation windows and activation history.",
  data: "Inspect input coverage, missing prices and shifts in observed sales.",
  admin: "Check service readiness, role access and data restrictions.",
};

export function Workspace({ profile, signOut }: { profile: Profile; signOut: () => void }) {
  const [page, setPage] = useState(activePage);
  const menu = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const [dark, setDark] = useState(() => localStorage.getItem("opspilot-theme") === "dark");
  const [runChoice, setRunChoice] = useState("");
  const [seriesChoice, setSeriesChoice] = useState("");
  const [modelChoice, setModelChoice] = useState<Model>();
  const [query, setQuery] = useState("");
  const [store, setStore] = useState("");
  const [category, setCategory] = useState("");
  useEffect(() => {
    const navigate = () => {
      menu.current?.close();
      setPage(activePage());
      requestAnimationFrame(() => {
        window.scrollTo(0, 0);
        heading.current?.focus({ preventScroll: true });
      });
    };
    window.addEventListener("hashchange", navigate);
    const desktop = window.matchMedia("(min-width: 961px)");
    const closeDrawerOnDesktop = () => { if (desktop.matches) menu.current?.close(); };
    desktop.addEventListener("change", closeDrawerOnDesktop);
    return () => {
      window.removeEventListener("hashchange", navigate);
      desktop.removeEventListener("change", closeDrawerOnDesktop);
    };
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.setItem("opspilot-theme", dark ? "dark" : "light");
  }, [dark]);

  const runs = useLoad<Run[]>("/forecasts/runs");
  const run = runs.value?.find(({ id }) => id === runChoice) ?? runs.value?.[0];
  const needProducts = page.id === "forecast" || page.id === "inventory" || page.id === "planning";
  const seriesList = useLoad<Series[]>(run && needProducts ? `/forecasts/${run.id}/series` : undefined);
  const stores = [...new Set(seriesList.value?.map((item) => item.store_id))].sort();
  const categories = [...new Set(seriesList.value?.map((item) => item.category_id))].sort();
  const filtered = seriesList.value?.filter((item) =>
    (!store || item.store_id === store) && (!category || item.category_id === category) &&
    item.item_id.toLowerCase().includes(query.toLowerCase()),
  ) ?? [];
  const series = filtered.find(({ id }) => id === seriesChoice)?.id ?? filtered[0]?.id ?? "";
  const model = modelChoice ?? run?.selected_model ?? "seasonal_naive";
  const hasRunContext = !["admin", "approvals"].includes(page.id);
  const ThemeIcon = dark ? Sun : Moon;
  const runSelector = run && <label className="run-control">Forecast run<select value={run.id} onChange={(event) => {
            setRunChoice(event.target.value); setSeriesChoice(""); setModelChoice(undefined);
            setStore(""); setCategory(""); setQuery("");
          }}>
            {runs.value?.map((entry) => <option key={entry.id} value={entry.id}>{entry.profile} · {entry.origin}</option>)}
          </select></label>;

  const navigation = <>
    <a className="brand" href="#dashboard" onClick={() => menu.current?.close()}>
      <span className="brand-mark"><Activity size={16} aria-hidden="true" /></span><span className="wordmark">OpsPilot</span>
    </a>
    <nav aria-label="Workspace">
      {(["Planning", "Management"] as const).map((group) => <div className="navigation-group" key={group}>
        <p>{group}</p>
        {pages.filter((item) => item.group === group && (item.id !== "admin" || profile.role === "manager")).map((item) =>
          <a href={`#${item.id}`} key={item.id} onClick={() => menu.current?.close()}
            aria-current={item.id === page.id ? "page" : undefined}>
            <item.icon size={16} aria-hidden="true" />{item.short}
          </a>)}
      </div>)}
    </nav>
    <div className="sidebar-user"><span className="user-monogram" aria-hidden="true">{profile.email[0]?.toUpperCase()}</span>
      <div><strong title={profile.email}>{profile.email}</strong><small>{profile.role}</small></div>
    </div>
  </>;

  return <div className="shell" data-theme={dark ? "dark" : "light"}>
    <a className="skip-link" href="#main-content" onClick={(event) => { event.preventDefault(); heading.current?.focus(); }}>Skip to content</a>
    <aside className="sidebar">{navigation}</aside>
    <dialog ref={menu} className="nav-drawer" aria-label="Workspace navigation">
      <button type="button" className="secondary icon-button close-nav" aria-label="Close navigation" onClick={() => menu.current?.close()}><X size={16} /></button>
      {navigation}
    </dialog>
    <div className="work-area">
      <header className="topbar">
        <button type="button" className="secondary menu-toggle icon-button" aria-haspopup="dialog" aria-label="Workspace navigation" onClick={() => menu.current?.showModal()}><PanelLeft size={17} /></button>
        <span className="topbar-context">{page.group} <ChevronRight size={13} aria-hidden="true" /> <strong>{page.short}</strong></span>
        <div className="actions"><button type="button" className="secondary icon-button" aria-label={dark ? "Use light theme" : "Use dark theme"} onClick={() => setDark(!dark)}><ThemeIcon size={16} /></button>
          <button type="button" className="secondary signout" onClick={signOut}><LogOut size={14} aria-hidden="true" />Sign out</button></div>
      </header>
      <main className="workspace" id="main-content">
        <header className="page-heading">
          <div><h1 ref={heading} tabIndex={-1}>{page.label}</h1><p>{pagePurpose[page.id]}</p></div>
          {hasRunContext && !needProducts && runSelector}
        </header>
        {hasRunContext && runs.loading && <div className="skeleton" role="status" aria-label="Loading published runs" />}
        {hasRunContext && runs.error && <p className="error" role="alert">{runs.error} <button onClick={runs.reload}>Retry forecast runs</button></p>}
        {hasRunContext && runs.value?.length === 0 && <p className="notice">No published forecasts are available in this workspace.</p>}
        {hasRunContext && run && needProducts && <section className="query-bar product-filters" aria-label="Forecast filters">
          <span className="filter-mark" title="Forecast filters"><SlidersHorizontal size={16} aria-hidden="true" /></span>
          {runSelector}
          {needProducts && <>
            <label>Store<select value={store} onChange={(event) => setStore(event.target.value)}><option value="">All stores</option>
              {stores.map((item) => <option key={item}>{item}</option>)}</select></label>
            <label>Category<select value={category} onChange={(event) => setCategory(event.target.value)}><option value="">All categories</option>
              {categories.map((item) => <option key={item}>{item}</option>)}</select></label>
            {page.id !== "planning" && <>
              <label>Search products<input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Product identifier" /></label>
              <label>Product<select disabled={!series} value={series} onChange={(event) => setSeriesChoice(event.target.value)}>
                {!series && <option value="">{seriesList.loading ? "Loading products…" : "No matching products"}</option>}
                {filtered.map((entry) => <option key={entry.id} value={entry.id}>{entry.item_id} · {entry.store_id}</option>)}
              </select></label>
            </>}
            <label>Model<select value={model} onChange={(event) => setModelChoice(event.target.value as Model)}>
              {(run.models.length ? run.models : [run.selected_model]).map((entry) => <option key={entry} value={entry}>{modelNames[entry]}</option>)}
            </select></label>
          </>}
        </section>}
        {seriesList.error && needProducts && <p className="error" role="alert">{seriesList.error} <button onClick={seriesList.reload}>Retry products</button></p>}
        {page.id === "dashboard" && <Dashboard run={run} role={profile.role} dark={dark} />}
        {page.id === "approvals" && <Dashboard run={undefined} role={profile.role} queueOnly dark={dark} />}
        {run && page.id === "forecast" && <ForecastExplorer run={run} series={series} model={model} dark={dark} />}
        {run && page.id === "inventory" && (series
          ? <InventoryLab key={`${run.id}:${series}:${model}`} runId={run.id} series={series} model={model} role={profile.role} dark={dark} />
          : seriesList.loading
            ? <p className="notice" role="status">Loading products for the scenario.</p>
            : !seriesList.error && <p className="notice">Select a matching product to simulate an inventory scenario.</p>)}
        {run && page.id === "planning" && <BudgetPlanner key={run.id} run={run} series={filtered} model={model} inspectSeries={(id) => {
          setStore(""); setCategory(""); setQuery(""); setSeriesChoice(id); window.location.hash = "inventory";
        }} />}
        {run && page.id === "models" && <ModelObservatory key={run.id} run={run} />}
        {run && page.id === "data" && <DataQuality run={run} />}
        {page.id === "admin" && (profile.role === "manager" ? <Administration /> : <p className="notice">This workspace view requires a manager account.</p>)}
      </main>
    </div>
  </div>;
}
