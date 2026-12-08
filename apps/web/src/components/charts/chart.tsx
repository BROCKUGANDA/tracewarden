"use client";

import { useEffect, useRef } from "react";
import * as echarts from "echarts/core";
import { BarChart, LineChart, PieChart, RadarChart, ScatterChart } from "echarts/charts";
import { DatasetComponent, GridComponent, LegendComponent, MarkLineComponent, TooltipComponent, VisualMapComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import type { EChartsOption } from "echarts";
import { useUiStore } from "@/stores/ui";
import { cn } from "@/lib/utils";

echarts.use([LineChart, BarChart, PieChart, RadarChart, ScatterChart, GridComponent, TooltipComponent, LegendComponent, DatasetComponent, MarkLineComponent, VisualMapComponent, CanvasRenderer]);

const FONT = "Inter, sans-serif";

function themed(option: EChartsOption, highContrast: boolean): EChartsOption {
  const text = highContrast ? "#ffffff" : "#a7b4c8";
  const grid = highContrast ? "rgba(255,255,255,0.25)" : "rgba(167,180,200,0.10)";
  const axis = {
    axisLine: { lineStyle: { color: grid } },
    axisTick: { show: false },
    axisLabel: { color: text, fontSize: 10, fontFamily: FONT },
    splitLine: { lineStyle: { color: grid, type: "dashed" as const } },
  };
  return {
    backgroundColor: "transparent",
    textStyle: { fontFamily: FONT, color: text },
    tooltip: {
      backgroundColor: "#0C1220",
      borderColor: "rgba(167,180,200,0.2)",
      textStyle: { color: "#e6ecf5", fontSize: 11, fontFamily: FONT },
      confine: true,
    },
    legend: { textStyle: { color: text, fontSize: 10 }, ...(option.legend ?? {}) },
    ...option,
    xAxis: mapAxis(option.xAxis, axis),
    yAxis: mapAxis(option.yAxis, axis),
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
    instance.current?.setOption(themed(option, contrast === "high"), { notMerge: true });
  }, [option, contrast]);

  return (
    <figure className={cn("relative", className)}>
      <div ref={ref} style={{ height }} aria-hidden="true" />
      <figcaption className="sr-only">{summary}</figcaption>
    </figure>
  );
}
