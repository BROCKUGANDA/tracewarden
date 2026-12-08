import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Chart } from "@/components/charts/chart";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { PERFORMANCE_COMPARISON, OBSERVATION_WINDOW, MINERS } from "@/lib/api";
import type { EChartsOption } from "echarts";

export const metadata = { title: "Performance Comparisons" };

const lineOption: EChartsOption = {
  grid: { left: 40, right: 12, top: 28, bottom: 24 },
  tooltip: { trigger: "axis" },
  legend: { top: 0, type: "scroll", textStyle: { fontSize: 9 } },
  xAxis: { type: "category", data: PERFORMANCE_COMPARISON.buckets },
  yAxis: { type: "value", min: 0.3, max: 1 },
  series: PERFORMANCE_COMPARISON.miners.map((m, i) => ({
    name: m.name,
    type: "line" as const,
    smooth: true,
    showSymbol: false,
    data: m.values,
    lineStyle: { color: ["#37D9D0", "#8A75FF", "#5798FF", "#55D6A2", "#F1BD59"][i] ?? "#37D9D0" },
  })),
};

const radarOption: EChartsOption = {
  radar: {
    indicator: MINERS.slice(0, 5).map((m) => ({ name: m.displayName, max: 1 })),
    radius: "60%",
    axisName: { fontSize: 9, color: "#a7b4c8" },
    splitLine: { lineStyle: { color: "rgba(167,180,200,0.12)" } },
    axisLine: { lineStyle: { color: "rgba(167,180,200,0.12)" } },
  },
  tooltip: {},
  series: [
    {
      type: "radar",
      data: [
        {
          value: MINERS.slice(0, 5).map((m) => m.compositeScore),
          name: "composite",
          areaStyle: { color: "rgba(138,117,255,0.2)" },
          lineStyle: { color: "#8A75FF" },
          itemStyle: { color: "#8A75FF" },
        },
      ],
    },
  ],
};

export default function PerformanceComparisonsPage() {
  return (
    <div>
      <PageHeader eyebrow="Research" title="Performance Comparisons" description="Compare miners across benchmark runs and inspect their composite score profiles side by side." />
      <div className="mb-3">
        <SourceLabel source={{ label: "comparisons (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
      </div>

      <div className="grid gap-3 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>{PERFORMANCE_COMPARISON.label}</CardTitle>
              <CardDescription>Unit: {PERFORMANCE_COMPARISON.unit}. Five leading miners over seven runs.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <Chart option={lineOption} height={320} summary="Multi-line chart of composite score per benchmark run for the five leading miners." />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Composite profile</CardTitle>
              <CardDescription>Top five miners by composite.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <Chart option={radarOption} height={320} summary="Radar chart comparing composite scores of the top five miners." />
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
