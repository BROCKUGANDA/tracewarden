import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { StatusDot } from "@/components/ui/badge";
import { SESSIONS, CURRENT_USER, OBSERVATION_WINDOW } from "@/lib/api";
import { utcStamp } from "@/lib/utils";
import { ShieldCheck, KeyRound } from "lucide-react";

export const metadata = { title: "Security" };

export default function SecurityPage() {
  return (
    <div>
      <PageHeader eyebrow="Settings" title="Security" description="Multi-factor authentication and active sessions. Revoke anything you do not recognize." />
      <div className="grid max-w-4xl gap-3">
        <Card>
          <CardHeader>
            <div>
              <CardTitle className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-[color:var(--semantic-verified)]" aria-hidden /> Multi-factor authentication
              </CardTitle>
              <CardDescription>{CURRENT_USER.mfa ? "Enabled with a TOTP authenticator." : "Not enabled. Turn it on to protect account access."}</CardDescription>
            </div>
            <span className="rounded-sm border border-[color:var(--semantic-verified)]/40 px-2 py-0.5 text-[10.5px] text-[color:var(--semantic-verified)]">{CURRENT_USER.mfa ? "on" : "off"}</span>
          </CardHeader>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle className="flex items-center gap-2">
                <KeyRound className="h-4 w-4" aria-hidden /> Active sessions
              </CardTitle>
              <CardDescription>Signed-in devices for this account.</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-1.5 p-2">
            {SESSIONS.map((s) => (
              <div key={s.id} className="flex flex-wrap items-center gap-2 rounded-md border border-hairline px-2.5 py-2 text-[12px]">
                <span className="font-medium">{s.device}</span>
                {s.current && <span className="rounded-sm bg-signal/10 px-1.5 text-[10px] text-signal">this device</span>}
                <span className="text-[11px] text-muted">
                  {s.location} · {s.ip}
                </span>
                <span className="ml-auto text-[10.5px] text-muted">{utcStamp(s.lastSeen)}</span>
              </div>
            ))}
          </CardContent>
          <div className="border-t border-hairline px-4 py-2">
            <SourceLabel source={{ label: "auth/sessions (simulated)", mode: "simulated", observedFrom: OBSERVATION_WINDOW.from, observedTo: OBSERVATION_WINDOW.to }} />
          </div>
        </Card>
      </div>
    </div>
  );
}
