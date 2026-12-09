"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { SamuraiMark } from "@/components/brand/samurai-mark";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { API_BASE_URL } from "@/lib/api-source";
import type { ApiIdentity } from "@/lib/session";
import { cn } from "@/lib/utils";
import { useSessionStore } from "@/stores/session";

/**
 * Real credential sign-in.
 *
 * The entered TRACEWARDEN API credential is validated against the API
 * identity provider (`GET /api/v1/me`); the returned tenant, organization,
 * user and role establish the session. There is no local-only mode: a
 * session exists only after the API has verified the credential.
 */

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
    setErrors(null);
    setError(null);
    setSubmitting(true);
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/me`, {
        headers: { Accept: "application/json", Authorization: `Bearer ${key}` },
        signal: AbortSignal.timeout(8000),
      });
      if (res.status === 401) {
        setError("The API rejected this credential (401). Check the key and try again.");
        return;
      }
      if (res.status === 403) {
        setError("This credential is valid but its role cannot open a workspace session (403).");
        return;
      }
      if (!res.ok) {
        setError(`Identity check failed (${res.status}). The API may be unavailable — try again shortly.`);
        return;
      }
      const me = (await res.json()) as MeResponse;
      const identity: ApiIdentity = {
        tenantId: me.tenant_id,
        organizationSlug: me.organization_slug,
        organizationName: me.organization_name,
        userId: me.user_id,
        userEmail: me.user_email,
        role: me.role,
        scopes: Array.isArray(me.scopes) ? me.scopes : [],
      };
      signIn({ apiKey: key, identity });
      router.push("/overview/command-center");
    } catch (err) {
      const reason = err instanceof Error ? err.message : String(err);
      setError(`Could not reach the TRACEWARDEN API at ${API_BASE_URL} (${reason}).`);
    } finally {
      setSubmitting(false);
    }
  };

  const setErrors = (value: string | null) => setError(value);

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
        checked against <code className="font-mono">/api/v1/me</code>; the session adopts the
        identity the API returns (tenant, organization, role) and expires after 12 hours. The
        credential itself is kept in this tab&apos;s session storage only and is never sent
        anywhere except the TRACEWARDEN API.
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
