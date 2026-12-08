import * as React from "react";
import { cn } from "@/lib/utils";

export function Input({ className, ...props }: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={cn(
        "flex h-9 w-full rounded-md border border-hairline bg-obsidian-900/70 px-3 py-1 text-[13px] placeholder:text-muted focus-visible:border-signal/60 disabled:opacity-50",
        className,
      )}
      {...props}
    />
  );
}

export function Textarea({ className, ...props }: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      className={cn("flex min-h-20 w-full rounded-md border border-hairline bg-obsidian-900/70 px-3 py-2 text-[13px] placeholder:text-muted focus-visible:border-signal/60 disabled:opacity-50", className)}
      {...props}
    />
  );
}

export function Label({ className, ...props }: React.LabelHTMLAttributes<HTMLLabelElement>) {
  return <label className={cn("text-[12px] font-medium text-secondary", className)} {...props} />;
}

export function Checkbox({ className, ...props }: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input type="checkbox" className={cn("h-4 w-4 rounded border-hairline bg-obsidian-900 accent-[color:var(--accent-signal-cyan)]", className)} {...props} />;
}
