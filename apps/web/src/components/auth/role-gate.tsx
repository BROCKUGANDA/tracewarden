"use client";

/**
 * Client-side route gate. The UI role (Zustand, persisted) decides whether a
 * page renders; privileged pages also inherit admin-only data fetches because
 * useApiStatus() reports "denied" when /api/v1/me answers 403 for the key.
 *
 * This is defense in depth for the interface. The real boundary is the API's
 * require_role on every mutating route - a hidden page is not a security
 * control on its own.
 */
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ShieldX } from "lucide-react";
import { Button } from "@/components/ui/button";
import { canAccessPath } from "@/lib/nav";
import { useSessionStore } from "@/stores/session";

export function RoleGate({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const role = useSessionStore((s) => s.session?.role ?? "viewer");
  if (canAccessPath(role, pathname)) return <>{children}</>;
  return (
    <div
      className="flex flex-col items-center justify-center gap-3 py-16 text-center"
      role="alert"
      data-testid="role-gate"
    >
      <ShieldX className="h-8 w-8 text-[color:var(--semantic-critical)]" aria-hidden />
      <h2 className="font-display text-lg">Restricted area</h2>
      <p className="max-w-md text-[12px] text-muted">
        Your role (<span className="font-mono">{role}</span>) cannot open this page. Your role is
        assigned by the API credential you signed in with; ask an administrator for access.
      </p>
      <Button asChild variant="secondary">
        <Link href="/overview/command-center">Return to Command Center</Link>
      </Button>
    </div>
  );
}
