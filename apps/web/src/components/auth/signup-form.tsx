"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { z } from "zod";
import { TracewardenMark } from "@/components/brand/tracewarden-mark";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import { useSessionStore } from "@/stores/session";

/**
 * Local-session signup. Same honest contract as the login form: this creates
 * the local UI session for the demonstration workspace; no backend account,
 * billing or identity provider is contacted.
 */

const signupSchema = z
  .object({
    organization: z.string().trim().min(2, "Organization name must be at least 2 characters"),
    email: z.string().trim().min(1, "Email is required").email("Enter a valid email address"),
    password: z.string().min(8, "Password must be at least 8 characters"),
    confirm: z.string().min(1, "Confirm your password"),
  })
  .refine((v) => v.password === v.confirm, {
    message: "Passwords do not match",
    path: ["confirm"],
  });

type SignupValues = z.infer<typeof signupSchema>;
type FieldErrors = Partial<Record<keyof SignupValues, string>>;

export function SignupForm() {
  const router = useRouter();
  const signIn = useSessionStore((s) => s.signIn);
  const [values, setValues] = useState({ organization: "", email: "", password: "", confirm: "" });
  const [errors, setErrors] = useState<FieldErrors>({});
  const [submitting, setSubmitting] = useState(false);

  const set = (key: keyof SignupValues) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setValues((v) => ({ ...v, [key]: e.target.value }));

  const onSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    const parsed = signupSchema.safeParse(values);
    if (!parsed.success) {
      const fieldErrors: FieldErrors = {};
      for (const issue of parsed.error.issues) {
        const key = issue.path[0];
        if (key === "organization" || key === "email" || key === "password" || key === "confirm") {
          fieldErrors[key] ??= issue.message;
        }
      }
      setErrors(fieldErrors);
      return;
    }
    setErrors({});
    setSubmitting(true);
    // New workspaces start as owner of their own (local) organization.
    signIn({ email: values.email, organization: values.organization, role: "owner" });
    router.push("/overview/command-center");
  };

  const field = (
    id: keyof SignupValues,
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
        <TracewardenMark size={28} animated />
        <div>
          <h1 className="font-display text-xl font-semibold tracking-tight">Create your workspace</h1>
          <p className="text-[12px] text-muted">Organize investigations, projects and API access</p>
        </div>
      </div>

      <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4" aria-describedby="signup-mode-note">
        {field("organization", "Organization", "text", "organization", "Acme Security Operations")}
        {field("email", "Work email", "email", "email", "you@example.com")}
        <div className="grid gap-4 sm:grid-cols-2">
          {field("password", "Password", "password", "new-password", "At least 8 characters")}
          {field("confirm", "Confirm password", "password", "new-password", "Repeat password")}
        </div>

        <Button type="submit" variant="primary" size="lg" disabled={submitting} className="mt-1 w-full">
          {submitting ? "Provisioning workspace…" : "Create workspace"}
        </Button>
      </form>

      <p id="signup-mode-note" className="rounded-md border border-hairline bg-obsidian-900/60 p-3 text-[11.5px] leading-relaxed text-muted">
        <span className="font-medium text-secondary">Local demonstration mode.</span> No backend
        account, billing or identity provider is contacted in this build - the workspace is
        provisioned locally. Connect the TRACEWARDEN API for real organization management.
      </p>

      <p className="text-[12px] text-muted">
        Already have access?{" "}
        <a href="/login" className="text-signal underline-offset-2 hover:underline">
          Sign in
        </a>
      </p>
    </div>
  );
}
