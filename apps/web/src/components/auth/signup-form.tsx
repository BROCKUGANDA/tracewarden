"use client";

import { useState } from "react";
import { z } from "zod";
import { SamuraiMark } from "@/components/brand/samurai-mark";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { API_BASE_URL } from "@/lib/api-source";
import { cn } from "@/lib/utils";

/**
 * Workspace access request.
 *
 * The request is submitted to the TRACEWARDEN API (POST /api/v1/access-requests),
 * which notifies the platform owner by email and confirms to the requester.
 * If the API is unreachable, the form falls back to the visitor's own mail
 * client (same content, honest about what happened).
 */

const requestSchema = z
  .object({
    organization: z.string().trim().min(2, "Organization name must be at least 2 characters"),
    email: z.string().trim().min(1, "Email is required").email("Enter a valid email address"),
    use: z.string().trim().min(8, "Tell us briefly how you plan to use TRACEWARDEN (8+ characters)"),
  })
  .strict();

type RequestValues = z.infer<typeof requestSchema>;
type FieldErrors = Partial<Record<keyof RequestValues, string>>;

const REQUEST_MAILBOX = "tracewarden@aiazimara.com";

export function SignupForm() {
  const [values, setValues] = useState({ organization: "", email: "", use: "" });
  const [errors, setErrors] = useState<FieldErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const [outcome, setOutcome] = useState<"sent" | "fallback" | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);

  const set = (key: keyof RequestValues) => (e: React.ChangeEvent<HTMLInputElement> | React.ChangeEvent<HTMLTextAreaElement>) =>
    setValues((v) => ({ ...v, [key]: e.target.value }));

  const mailtoHref = (v: RequestValues) => {
    const subject = `TRACEWARDEN workspace request — ${v.organization}`;
    const body = [
      `Organization: ${v.organization}`,
      `Contact email: ${v.email}`,
      "",
      "Intended use:",
      v.use,
      "",
      "— Sent from tracewarden.aiazimara.com /signup",
    ].join("\n");
    return `mailto:${REQUEST_MAILBOX}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
  };

  const onSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    const parsed = requestSchema.safeParse(values);
    if (!parsed.success) {
      const fieldErrors: FieldErrors = {};
      for (const issue of parsed.error.issues) {
        const key = issue.path[0];
        if (key === "organization" || key === "email" || key === "use") {
          fieldErrors[key] ??= issue.message;
        }
      }
      setErrors(fieldErrors);
      return;
    }
    setErrors({});
    setApiError(null);
    setSubmitting(true);
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/access-requests`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({
          organization_name: parsed.data.organization,
          contact_email: parsed.data.email,
          intended_use: parsed.data.use,
        }),
        signal: AbortSignal.timeout(10000),
      });
      if (res.ok) {
        setOutcome("sent");
      } else if (res.status === 429) {
        setApiError("A request from this email was just received — please wait a few minutes and try again.");
      } else {
        setApiError(`The API rejected the request (${res.status}). Please try again, or use email below.`);
      }
    } catch (err) {
      const reason = err instanceof Error ? err.message : String(err);
      setApiError(`Could not reach the TRACEWARDEN API (${reason}). Opening your mail client instead.`);
      window.location.href = mailtoHref(parsed.data);
      setOutcome("fallback");
    } finally {
      setSubmitting(false);
    }
  };

  const field = (
    id: keyof RequestValues,
    label: string,
    type: string,
    autoComplete: string,
    placeholder: string,
  ) => (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={`signup-${id}`} className="text-[12px] font-medium text-secondary">
        {label}
      </label>
      <Input
        id={`signup-${id}`}
        type={type}
        autoComplete={autoComplete}
        placeholder={placeholder}
        value={values[id]}
        onChange={set(id)}
        aria-invalid={errors[id] ? true : undefined}
        aria-describedby={errors[id] ? `signup-${id}-error` : undefined}
        className={cn(errors[id] && "border-[color:var(--semantic-critical)]/70")}
      />
      {errors[id] && (
        <p id={`signup-${id}-error`} role="alert" className="text-[11.5px] text-[color:var(--semantic-critical)]">
          {errors[id]}
        </p>
      )}
    </div>
  );

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center gap-3">
        <SamuraiMark size={28} animated />
        <div>
          <h1 className="font-display text-xl font-semibold tracking-tight">Request workspace access</h1>
          <p className="text-[12px] text-muted">Vetted provisioning — credentials issued to your team</p>
        </div>
      </div>

      {outcome === "sent" ? (
        <div className="flex flex-col gap-4" role="status">
          <div className="rounded-md border border-[color:var(--semantic-verified)]/40 bg-obsidian-900/60 p-4">
            <p className="text-[13px] font-medium text-primary">Request received.</p>
            <p className="mt-1 text-[12px] leading-relaxed text-muted">
              We emailed <span className="font-mono">{values.email}</span> a confirmation, and the
              TRACEWARDEN team has been notified. When your workspace is provisioned you&apos;ll
              receive an owner API credential at that address.
            </p>
          </div>
          <a href="/login" className="text-[12px] text-signal underline-offset-2 hover:underline">
            Already have a credential? Sign in
          </a>
        </div>
      ) : (
        <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
          {field("organization", "Organization", "text", "organization", "Acme Security Operations")}
          {field("email", "Work email", "email", "email", "you@example.com")}

          <div className="flex flex-col gap-1.5">
            <label htmlFor="signup-use" className="text-[12px] font-medium text-secondary">
              Intended use
            </label>
            <textarea
              id="signup-use"
              rows={4}
              placeholder="Which agents you run, expected trace volume, and what you want to verify."
              value={values.use}
              onChange={set("use")}
              aria-invalid={errors.use ? true : undefined}
              aria-describedby={errors.use ? "signup-use-error" : undefined}
              className={cn(
                "w-full resize-y rounded-md border bg-obsidian-900/60 px-3 py-2 text-[12.5px] text-primary placeholder:text-muted/60 focus-visible:outline focus-visible:outline-1 focus-visible:outline-signal",
                errors.use && "border-[color:var(--semantic-critical)]/70",
              )}
            />
            {errors.use && (
              <p id="signup-use-error" role="alert" className="text-[11.5px] text-[color:var(--semantic-critical)]">
                {errors.use}
              </p>
            )}
          </div>

          {apiError && (
            <p role="alert" className="text-[11.5px] leading-relaxed text-[color:var(--semantic-critical)]">
              {apiError}
            </p>
          )}
          {outcome === "fallback" && (
            <p role="status" className="text-[11.5px] leading-relaxed text-muted">
              Your mail client should have opened with the request pre-filled for{" "}
              <span className="font-mono">{REQUEST_MAILBOX}</span>. Send it and we&apos;ll take it from there.
            </p>
          )}

          <Button type="submit" variant="primary" size="lg" disabled={submitting} className="mt-1 w-full">
            {submitting ? "Sending request…" : "Send request"}
          </Button>
        </form>
      )}

      <p className="rounded-md border border-hairline bg-obsidian-900/60 p-3 text-[11.5px] leading-relaxed text-muted">
        <span className="font-medium text-secondary">How provisioning works.</span> Requests are
        reviewed by the TRACEWARDEN team. Approved workspaces receive an owner API credential by
        email — shown once — and you then invite members and issue scoped credentials from
        Administration → API keys. Every workspace is tied to a real, verified identity from day one.
      </p>

      <p className="text-[12px] text-muted">
        Already have a credential?{" "}
        <a href="/login" className="text-signal underline-offset-2 hover:underline">
          Sign in
        </a>
      </p>
    </div>
  );
}
