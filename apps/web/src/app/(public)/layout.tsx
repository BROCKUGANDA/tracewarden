import { SiteShell } from "@/components/marketing/site-shell";

/** Public marketing/legal shell: landing, invest, FAQ and legal pages. */
export default function PublicLayout({ children }: { children: React.ReactNode }) {
  return <SiteShell>{children}</SiteShell>;
}
