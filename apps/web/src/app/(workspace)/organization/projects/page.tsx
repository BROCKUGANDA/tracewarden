import { PageHeader } from "@/components/data/page-header";
import { ProjectsView } from "./projects-view";

export const metadata = { title: "Projects" };

export default function ProjectsPage() {
  return (
    <div>
      <PageHeader
        eyebrow="Organization"
        title="Projects"
        description="Agent deployments grouped by project and environment. Each project has its own incidents and trace volume."
      />
      <ProjectsView />
    </div>
  );
}
