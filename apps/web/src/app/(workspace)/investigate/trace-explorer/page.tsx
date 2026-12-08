import { PageHeader } from "@/components/data/page-header";
import { TraceExplorerView } from "./trace-explorer-view";

export const metadata = { title: "Trace Explorer" };

export default function TraceExplorerPage() {
  return (
    <div>
      <PageHeader
        eyebrow="Investigate"
        title="Trace Explorer"
        description="Normalized agent execution traces. Pick a trace, then follow it event by event across timeline, graph and tool views."
      />
      <TraceExplorerView />
    </div>
  );
}
