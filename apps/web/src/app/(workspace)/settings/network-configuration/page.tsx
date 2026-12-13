"use client";

import Link from "next/link";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { relativeTime, utcStamp } from "@/lib/utils";
import { useSessionStore } from "@/stores/session";

export default function NetworkConfigurationPage() {
  const apiStatus = useApiStatus();
  const session = useSessionStore((s) => s.session);

  const rows = [
    ["API base (same-origin proxy)", apiStatus?.baseUrl ?? "/api/backend"],
    ["API status", apiStatus?.source ?? "checking"],
    ["API detail", apiStatus?.detail ?? "Checking the session…"],
    ["Checked at", apiStatus ? utcStamp(apiStatus.checkedAt) : "—"],
    ["Organization", session?.user.organization ?? "—"],
    ["Organization slug", session?.identity.organizationSlug ?? "—"],
    ["Role", session?.role ?? "—"],
    ["Credential scopes", session?.identity.scopes.join(", ") || "—"],
    [
      "Session expires",
      session
        ? `${utcStamp(new Date(session.expiresAt).toISOString())} (${relativeTime(new Date(session.expiresAt).toISOString())})`
        : "—",
    ],
  ];

  return (
    <div>
      <PageHeader
        eyebrow="Settings"
        title="Network Configuration"
        description="What this browser session is connected to. The API upstream URL and the credential are server-only and never sent to the browser."
      />
      <OfflineBanner />
      <div className="mb-3">
        <SourceLabel source={metricSource(apiStatus, "/api/auth/session")} />
      </div>
      <div className="grid max-w-3xl gap-3">
        <Card>
          <CardHeader>
            <CardTitle>This session</CardTitle>
            <CardDescription>Values come from the verified server session, not from browser preferences.</CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            <table className="w-full text-[12px]">
              <caption className="sr-only">Session and API connection values</caption>
              <tbody>
                {rows.map(([label, value]) => (
                  <tr key={label} className="border-b border-hairline last:border-0">
                    <th scope="row" className="w-56 px-4 py-2 text-left font-normal text-muted">{label}</th>
                    <td className="px-4 py-2 font-mono text-[11px]">{value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Related</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2 text-[12px]">
            <Link className="text-signal hover:underline" href="/developers/documentation">API documentation</Link>
            <Link className="text-signal hover:underline" href="/developers/api-credentials">API credentials</Link>
            <Link className="text-signal hover:underline" href="/settings/security">Security</Link>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
