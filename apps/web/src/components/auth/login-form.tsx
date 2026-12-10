"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { SamuraiMark } from "@/components/brand/samurai-mark";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { ApiIdentity } from "@/lib/session";
import { cn } from "@/lib/utils";
import { useSessionStore } from "@/stores/session";

interface MeResponse {
  tenant_id: string;
  organization_slug: string;
  organization_name: string;
  user_id: string;
  user_email: string;
  role: string;
  scopes: string[];
}

export function LoginForm() {
  const router = useRouter();
  const signIn = useSessionStore((s) => s.signIn);
  const [credential, setCredential] = useState("");
  const [reveal, setReveal] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const onSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    const key = credential.trim();
    if (!key) {
      setError("Paste your TRACEWARDEN API credential to continue.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      const res = await fetch("/api/auth/session", {
        method: "POST",
        headers: { Accept: "application/json", "Content-Type": "application/json" },
        credentials: "same-origin",
        cache: "no-store",
        body: JSON.stringify({ apiKey: key }),
        signal: AbortSignal.timeout(10000),
      });
      if (res.status === 401) {
        setError("The API rejected this credential (401). Check the key and try again.");
        return;
      }
      if (res.status === 403) {
        setError("This credential cannot open a workspace session (403).");
        return;
      }
      if (!res.ok) {
        setError("The identity check failed (" + res.status + "). The API may be unavailable — try again shortly.");
        return;
      }

      const payload = (await res.json()) as { identity?: MeResponse };
      const me = payload.identity;
      if (!me) {
        setError("The API returned an invalid identity response.");
        return;
      }
      const identity: ApiIdentity = {
        tenantId: me.tenant_id,
        organizationSlug: me.organization_slug,
        organizationName: me.organization_name,
        userId: me.user_id,
        userEmail: me.user_email,
        role: me.role,
        scopes: Array.isArray(me.scopes) ? me.scopes : [],
      };
      signIn({ identity });
      setCredential("");
      router.push("/overview/command-center");
    } catch {
      setError("Could not reach the TRACEWARDEN sign-in service. Try again shortly.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center gap-3">
        <SamuraiMark size={28} animated />
        <div>
          <h1 className="font-display text-xl font-semibold tracking-tight">Sign in to TRACEWARDEN</h1>
          <p className="text-[12px] text-muted">Agent security intelligence workspace</p>
        </div>
      </div>

      <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
        <div className="flex flex-col gap-1.5">
          <label htmlFor="login-credential" className="text-[12px] font-medium text-secondary">
            API credential
          </label>
          <div className="relative">
            <Input
              id="login-credential"
              type={reveal ? "text" : "password"}
              autoComplete="off"
              spellCheck={false}
              placeholder="twk_…"
              value={credential}
              onChange={(e) => setCredential(e.target.value)}
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? "login-credential-error" : "login-credential-hint"}
              className={cn("pr-16 font-mono text-[12.5px]", error && "border-[color:var(--semantic-critical)]/70")}
            />
            <button
              type="button"
              onClick={() => setReveal((r) => !r)}
              aria-pressed={reveal}
              className="absolute right-2 top-1/2 -translate-y-1/2 rounded px-2 py-1 text-[10.5px] uppercase tracking-[0.12em] text-muted transition-colors hover:text-signal focus-visible:outline focus-visible:outline-1 focus-visible:outline-signal"
            >
              {reveal ? "Hide" : "Show"}
            </button>
          </div>
          <p id="login-credential-hint" className="text-[11px] leading-relaxed text-muted">
            Verified live against the TRACEWARDEN API. Create one under Developer platform →
            API keys after provisioning a workspace.
          </p>
          {error && (
            <p id="login-credential-error" role="alert" className="text-[11.5px] text-[color:var(--semantic-critical)]">
              {error}
            </p>
          )}
        </div>

        <Button type="submit" variant="primary" size="lg" disabled={submitting} className="mt-1 w-full">
          {submitting ? "Verifying credential…" : "Sign in"}
        </Button>
      </form>

      <p className="rounded-md border border-hairline bg-obsidian-900/60 p-3 text-[11.5px] leading-relaxed text-muted">
        <span className="font-medium text-secondary">How sign-in works.</span> Your credential is
        sent to the same-origin TRACEWARDEN server, checked against the API, then stored in an
        encrypted, HttpOnly session cookie. Browser code keeps only your verified identity and role.
        The session expires after 12 hours.
      </p>

      <p className="text-[12px] text-muted">
        Need a workspace?{" "}
        <a href="/signup" className="text-signal underline-offset-2 hover:underline">
          Request one
        </a>
      </p>
    </div>
  );
}
