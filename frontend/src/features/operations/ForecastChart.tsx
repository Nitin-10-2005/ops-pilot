import { useEffect, useRef } from "react";
import { init, use } from "echarts/core";
import { LineChart, ScatterChart } from "echarts/charts";
import { AriaComponent, DataZoomComponent, GridComponent, LegendComponent, MarkLineComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { formatNumber, type Forecast } from "./types";

use([LineChart, ScatterChart, AriaComponent, DataZoomComponent, GridComponent, LegendComponent, MarkLineComponent, TooltipComponent, CanvasRenderer]);

const dates = new Intl.DateTimeFormat("en", { month: "short", day: "numeric", timeZone: "UTC" });
const shortDate = (value: string) => dates.format(new Date(value));

function colorsFor(node: HTMLElement) {
  const style = getComputedStyle(node);
  const color = (token: string) => style.getPropertyValue(token).trim();
  return {
    ink: color("--ink"), muted: color("--muted"), grid: color("--line"), surface: color("--surface"),
    observed: color("--chart-observed"), forecast: color("--accent"), interval: color("--chart-interval"),
    warning: color("--warning"), alternate: color("--chart-alt"),
  };
}

export function ForecastChart({ value, dark, forecastOnly }: { value: Forecast; dark: boolean; forecastOnly: boolean }) {
  const container = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const node = container.current;
    if (!node) return;
    const chart = init(node);
    const colors = colorsFor(node);
    const points = [...value.observed, ...value.forecast];
    const observed = value.observed.length;
    const labels = points.map(({ date }) => date);
    chart.setOption({
      animation: false, aria: { enabled: true },
      textStyle: { color: colors.muted, fontSize: 11 },
      grid: { left: 47, right: 18, top: 28, bottom: 54 },
      tooltip: {
        trigger: "axis", confine: true, renderMode: "richText", backgroundColor: colors.surface,
        borderColor: colors.grid, textStyle: { color: colors.ink, fontSize: 12 },
        axisPointer: { type: "line", lineStyle: { color: colors.muted } },
        formatter: (params: unknown) => {
          const index = (params as { dataIndex: number }[])[0]?.dataIndex;
          const point = points[index];
          if (!point) return "";
          const amount = `${index < observed ? "Observed sales" : "Forecast"}: ${formatNumber(point.units)} units`;
          const range = point.lower != null && point.upper != null
            ? `\nNominal 80% interval: ${formatNumber(point.lower)}–${formatNumber(point.upper)}` : "";
          return `${point.date}\n${amount}${range}`;
        },
      },
      xAxis: { type: "category", boundaryGap: false, data: labels, axisTick: { show: false },
        axisLine: { lineStyle: { color: colors.grid } }, axisLabel: { color: colors.muted, hideOverlap: true, formatter: shortDate } },
      yAxis: { type: "value", name: "Units / day", min: 0, nameTextStyle: { color: colors.muted },
        axisLabel: { color: colors.muted }, splitLine: { lineStyle: { color: colors.grid } } },
      dataZoom: [
        { type: "inside", startValue: forecastOnly ? Math.max(0, observed - 1) : 0, end: 100, zoomOnMouseWheel: "ctrl", moveOnMouseWheel: false },
        { type: "slider", height: 18, bottom: 7, showDetail: false, borderColor: colors.grid,
          backgroundColor: colors.surface, fillerColor: colors.interval, textStyle: { color: colors.muted } },
      ],
      series: [
        { name: "Lower bound", type: "line", stack: "interval", silent: true, symbol: "none",
          lineStyle: { opacity: 0 }, data: points.map(({ lower }) => lower ?? null) },
        { name: "Nominal 80% interval", type: "line", stack: "interval", symbol: "none", silent: true,
          lineStyle: { opacity: 0 }, areaStyle: { color: colors.interval },
          data: points.map(({ upper, lower }) => upper == null || lower == null ? null : upper - lower) },
        { name: "Observed sales", type: "line", symbol: "none", itemStyle: { color: colors.observed },
          lineStyle: { width: 1.7 }, data: points.map((point, index) => index < observed ? point.units : null) },
        { name: "Forecast", type: "line", symbol: "none", itemStyle: { color: colors.forecast },
          lineStyle: { width: 2.3 }, data: points.map((point, index) => index >= observed ? point.units : null),
          markLine: { symbol: "none", label: { formatter: "Origin", color: colors.muted }, lineStyle: { color: colors.muted },
            data: [{ xAxis: value.origin }] } },
        { name: "Zero forecast", type: "scatter", symbolSize: 6, itemStyle: { color: colors.forecast },
          data: points.map((point, index) => index >= observed && point.units === 0 ? 0 : null) },
      ],
    });
    if (forecastOnly) chart.dispatchAction({ type: "dataZoom", startValue: Math.max(0, observed - 1), endValue: points.length - 1 });
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(node);
    return () => { observer.disconnect(); chart.dispose(); };
  }, [value, dark, forecastOnly]);
  return <div ref={container} className="interactive-forecast" role="img" aria-label="Daily sales and forecast with uncertainty interval" />;
}

export function InventoryTrajectory({ dates, trajectories, dark }: {
  dates: string[];
  trajectories: { name: string; balances: number[] }[];
  dark: boolean;
}) {
  const container = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const node = container.current;
    if (!node) return;
    const chart = init(node);
    const colors = colorsFor(node);
    chart.setOption({
      animation: false, aria: { enabled: true },
      color: [colors.observed, colors.warning, colors.alternate, colors.forecast],
      textStyle: { color: colors.muted },
      tooltip: { trigger: "axis", confine: true, backgroundColor: colors.surface, borderColor: colors.grid, textStyle: { color: colors.ink } },
      legend: { type: "scroll", bottom: 0, textStyle: { color: colors.muted }, pageTextStyle: { color: colors.muted } },
      grid: { left: 47, right: 18, top: 30, bottom: 56 },
      xAxis: { type: "category", data: dates, axisLabel: { color: colors.muted, hideOverlap: true, formatter: shortDate },
        axisLine: { lineStyle: { color: colors.grid } } },
      yAxis: { type: "value", name: "Net inventory units", nameTextStyle: { color: colors.muted },
        axisLabel: { color: colors.muted }, splitLine: { lineStyle: { color: colors.grid } } },
      series: trajectories.map(({ name, balances }) => ({ name, data: balances, type: "line", symbol: "none" })),
    });
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(node);
    return () => { observer.disconnect(); chart.dispose(); };
  }, [dates, trajectories, dark]);
  return <div ref={container} className="interactive-forecast trajectory" role="img" aria-label="Daily net inventory and backorders by policy" />;
}
