import { MetricTile } from "@/components/data/metric-tile";
import { SectionTitle } from "@/components/data/page-header";
import type { Metric } from "@/lib/api";

export function MetricGrid({ id, title, hint, metrics, columns = "sm:grid-cols-2 xl:grid-cols-3" }: { id: string; title: string; hint?: string; metrics: Metric[]; columns?: string }) {
  return (
    <section aria-labelledby={id} className="mb-6">
      <SectionTitle id={id} {...(hint !== undefined ? { hint } : {})}>
        {title}
      </SectionTitle>
      <div className={`grid gap-3 ${columns}`}>
        {metrics.map((m) => (
          <MetricTile key={m.id} metric={m} />
        ))}
      </div>
    </section>
  );
}
