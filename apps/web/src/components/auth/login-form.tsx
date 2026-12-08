"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { z } from "zod";
import { TracewardenMark } from "@/components/brand/tracewarden-mark";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { Role } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useSessionStore } from "@/stores/session";

/**
 * Local-session auth. This build performs no backend authentication: signing
 * in establishes the local UI session (user + role) used by the workspace
 * shell and role gate. The panel says so explicitly - nothing here pretends
 * to reach an identity provider.
 */

const DEMO_ROLES: { role: Role; label: string; blurb: string }[] = [
  { role: "owner", label: "Operator (owner)", blurb: "Full subnet and organization controls" },
  { role: "analyst", label: "SOC analyst", blurb: "Investigations, incidents, remediation" },
  { role: "developer", label: "Platform developer", blurb: "APIs, integrations, credentials" },
];

const loginSchema = z.object({
  email: z.string().trim().min(1, "Email is required").email("Enter a valid email address"),
  password: z.string().min(8, "Password must be at least 8 characters"),
});

type LoginValues = z.infer<typeof loginSchema>;
type FieldErrors = Partial<Record<keyof LoginValues, string>>;

export function LoginForm() {
  const router = useRouter();
  const signIn = useSessionStore((s) => s.signIn);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [selectedRole, setSelectedRole] = useState<Role>("owner");
  const [errors, setErrors] = useState<FieldErrors>({});
  const [submitting, setSubmitting] = useState(false);

  const onSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    const parsed = loginSchema.safeParse({ email, password });
    if (!parsed.success) {
      const fieldErrors: FieldErrors = {};
      for (const issue of parsed.error.issues) {
        const key = issue.path[0];
        if (key === "email" || key === "password") fieldErrors[key] ??= issue.message;
      }
      setErrors(fieldErrors);
      return;
    }
    setErrors({});
    setSubmitting(true);
    // RBAC-aware demo sign-in: the session adopts the selected role, which
    // drives permission-aware navigation and the API role gate.
    signIn({ email, role: selectedRole });
    router.push("/overview/command-center");
  };

  const demoEntry = (role: Role) => {
    setSelectedRole(role);
    signIn({ email: "ada@example.com", name: "Ada Okonkwo", role });
    router.push("/overview/command-center");
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center gap-3">
        <TracewardenMark size={28} animated />
        <div>
          <h1 className="font-display text-xl font-semibold tracking-tight">Sign in to TRACEWARDEN</h1>
          <p className="text-[12px] text-muted">Agent security intelligence workspace</p>
        </div>
      </div>

      <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4" aria-describedby="auth-mode-note">
        <div className="flex flex-col gap-1.5">
          <label htmlFor="login-email" className="text-[12px] font-medium text-secondary">
            Email
          </label>
          <Input
            id="login-email"
            type="email"
            autoComplete="email"
            placeholder="analyst@example.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            aria-invalid={errors.email ? true : undefined}
            aria-describedby={errors.email ? "login-email-error" : undefined}
            className={cn(errors.email && "border-[color:var(--semantic-critical)]/70")}
          />
          {errors.email && (
            <p id="login-email-error" role="alert" className="text-[11.5px] text-[color:var(--semantic-critical)]">
              {errors.email}
            </p>
          )}
        </div>

        <div className="flex flex-col gap-1.5">
          <label htmlFor="login-password" className="text-[12px] font-medium text-secondary">
            Password
          </label>
          <Input
            id="login-password"
            type="password"
            autoComplete="current-password"
            placeholder="••••••••••••"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            aria-invalid={errors.password ? true : undefined}
            aria-describedby={errors.password ? "login-password-error" : undefined}
            className={cn(errors.password && "border-[color:var(--semantic-critical)]/70")}
          />
          {errors.password && (
            <p id="login-password-error" role="alert" className="text-[11.5px] text-[color:var(--semantic-critical)]">
              {errors.password}
            </p>
          )}
        </div>

        <Button type="submit" variant="primary" size="lg" disabled={submitting} className="mt-1 w-full">
          {submitting ? "Establishing session…" : "Sign in"}
        </Button>
      </form>

      <div className="flex items-center gap-3 text-[10px] uppercase tracking-[0.14em] text-muted" aria-hidden>
        <span className="h-px flex-1 bg-[color:var(--wc-border)]" />
        or
        <span className="h-px flex-1 bg-[color:var(--wc-border)]" />
      </div>

      <div className="flex flex-col gap-2" aria-label="Demo access">
        <p className="text-[12px] text-muted" id="demo-role-label">
          Session role - drives permission-aware navigation:
        </p>
        <div className="grid gap-2 sm:grid-cols-3" role="radiogroup" aria-labelledby="demo-role-label">
          {DEMO_ROLES.map((d) => {
            const selected = selectedRole === d.role;
            return (
              <button
                key={d.role}
                type="button"
                role="radio"
                aria-checked={selected}
                onClick={() => setSelectedRole(d.role)}
                onDoubleClick={() => demoEntry(d.role)}
                className={cn(
                  "rounded-md border bg-obsidian-900/60 p-2.5 text-left transition-colors",
                  selected
                    ? "border-signal/50 bg-obsidian-800/70"
                    : "border-hairline hover:border-signal/40 hover:bg-obsidian-800/60",
                )}
              >
                <span className="block text-[12px] font-medium">{d.label}</span>
                <span className="mt-0.5 block text-[10.5px] leading-snug text-muted">{d.blurb}</span>
              </button>
            );
          })}
        </div>
        <button
          type="button"
          onClick={() => demoEntry(selectedRole)}
          className="self-start text-[12px] text-signal underline-offset-2 hover:underline"
        >
          Enter the workspace as {DEMO_ROLES.find((d) => d.role === selectedRole)?.label}
        </button>
      </div>

      <p id="auth-mode-note" className="rounded-md border border-hairline bg-obsidian-900/60 p-3 text-[11.5px] leading-relaxed text-muted">
        <span className="font-medium text-secondary">Local demonstration mode.</span> This build
        performs no backend authentication - signing in establishes a local UI session only
        (12-hour expiry, sign out from the account menu). Wire the TRACEWARDEN API identity
        provider for real authentication.
      </p>

      <p className="text-[12px] text-muted">
        Need an account?{" "}
        <a href="/signup" className="text-signal underline-offset-2 hover:underline">
          Create one
        </a>
      </p>
    </div>
  );
}
