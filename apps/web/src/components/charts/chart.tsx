"use client";

import { useEffect, useRef } from "react";
import * as echarts from "echarts/core";
import { BarChart, LineChart, PieChart, RadarChart, ScatterChart } from "echarts/charts";
import { DatasetComponent, GridComponent, LegendComponent, MarkLineComponent, TooltipComponent, VisualMapComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import type { EChartsOption } from "echarts";
import { useUiStore } from "@/stores/ui";
import { useResolvedTheme, type ResolvedTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";

echarts.use([LineChart, BarChart, PieChart, RadarChart, ScatterChart, GridComponent, TooltipComponent, LegendComponent, DatasetComponent, MarkLineComponent, VisualMapComponent, CanvasRenderer]);

const FONT = "Inter, sans-serif";

/**
 * Chart option colours are authored against the dark brand palette (bright
 * cyan/violet on obsidian). On light surfaces those same hues wash out, so
 * map them to contrast-safe equivalents before handing the option to canvas.
 */
const LIGHT_COLOR_MAP: Record<string, string> = {
  "#37d9d0": "#0b7e86",
  "#8a75ff": "#5b3fd1",
  "#5798ff": "#1d4ed8",
  "#55d6a2": "#047857",
  "#f1bd59": "#a16207",
  "#f1b95b": "#b45309",
  "#ff526b": "#d1243f",
  "#ff8b62": "#c2410c",
  "#64b7e8": "#0369a1",
  "#a7b4c8": "#52637a",
  "rgba(55,217,208,0.75)": "rgba(11,126,134,0.8)",
  "rgba(138,117,255,0.75)": "rgba(91,63,209,0.8)",
  "rgba(87,152,255,0.75)": "rgba(29,78,216,0.8)",
};

function remapColors<T>(value: T): T {
  if (typeof value === "string") {
    const mapped = LIGHT_COLOR_MAP[value.trim().toLowerCase()];
    return (mapped ?? value) as unknown as T;
  }
  if (Array.isArray(value)) {
    return value.map((item) => remapColors(item)) as unknown as T;
  }
  if (value && typeof value === "object") {
    const out: Record<string, unknown> = {};
    for (const [key, item] of Object.entries(value as Record<string, unknown>)) {
      out[key] = remapColors(item);
    }
    return out as T;
  }
  return value;
}

function themed(option: EChartsOption, highContrast: boolean, theme: ResolvedTheme): EChartsOption {
  const light = theme === "light";
  const text = light
    ? highContrast
      ? "#000000"
      : "#334155"
    : highContrast
      ? "#ffffff"
      : "#a7b4c8";
  const grid = light
    ? highContrast
      ? "rgba(0,0,0,0.35)"
      : "rgba(15,23,42,0.12)"
    : highContrast
      ? "rgba(255,255,255,0.25)"
      : "rgba(167,180,200,0.10)";
  const axis = {
    axisLine: { lineStyle: { color: grid } },
    axisTick: { show: false },
    axisLabel: { color: text, fontSize: 10, fontFamily: FONT },
    splitLine: { lineStyle: { color: grid, type: "dashed" as const } },
  };
  const base = light ? remapColors(option) : option;
  return {
    ...base,
    backgroundColor: "transparent",
    textStyle: { fontFamily: FONT, color: text, ...(base.textStyle ?? {}) },
    tooltip: {
      backgroundColor: light ? "#ffffff" : "#0C1220",
      borderColor: light ? "rgba(15,23,42,0.18)" : "rgba(167,180,200,0.2)",
      textStyle: { color: light ? "#0b1220" : "#e6ecf5", fontSize: 11, fontFamily: FONT },
      confine: true,
      ...(base.tooltip ?? {}),
    },
    legend: { textStyle: { color: text, fontSize: 10 }, ...(base.legend ?? {}) },
    xAxis: mapAxis(base.xAxis, axis),
    yAxis: mapAxis(base.yAxis, axis),
  } as EChartsOption;
}

function mapAxis<T>(value: T | T[] | undefined, axis: object): T | T[] | undefined {
  if (!value) return undefined;
  const apply = (a: T) => ({ ...axis, ...(a as object) }) as T;
  return Array.isArray(value) ? value.map(apply) : apply(value);
}

interface ChartProps {
  option: EChartsOption;
  className?: string;
  height?: number;
  /** Accessible summary; the chart itself is aria-hidden because it is canvas. */
  summary: string;
}

/**
 * ECharts canvas wrapper. Canvas is invisible to screen readers, so a
 * `summary` is required and rendered as visually-hidden text, and the
 * surrounding figure is focusable for keyboard users to reach the summary.
 */
export function Chart({ option, className, height = 240, summary }: ChartProps) {
  const ref = useRef<HTMLDivElement>(null);
  const instance = useRef<echarts.ECharts | null>(null);
  const contrast = useUiStore((s) => s.contrast);
  const theme = useResolvedTheme();

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const chart = echarts.init(el, undefined, { renderer: "canvas" });
    instance.current = chart;
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(el);
    return () => {
      observer.disconnect();
      chart.dispose();
      instance.current = null;
    };
  }, []);

  useEffect(() => {
    instance.current?.setOption(themed(option, contrast === "high", theme), { notMerge: true });
  }, [option, contrast, theme]);

  return (
    <figure className={cn("relative", className)}>
      <div ref={ref} style={{ height }} aria-hidden="true" />
      <figcaption className="sr-only">{summary}</figcaption>
    </figure>
  );
}
