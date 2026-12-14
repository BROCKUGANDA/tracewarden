"use client";

import Link from "next/link";
import { useSessionStore } from "@/stores/session";

/**
 * Shown while the session is a time-boxed demo credential (the API marks it
 * with the `demo` scope): says how long is left and offers the sign-up and
 * upgrade paths. Renders nothing for a normal workspace session.
 */
export function DemoBanner() {
  const session = useSessionStore((s) => s.session);
  if (!session || !session.identity?.scopes?.includes("demo")) return null;
  const minutesLeft = Math.max(0, Math.round((session.expiresAt - Date.now()) / 60000));

  return (
    <div
      className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-md border border-signal/40 bg-signal/5 px-4 py-2.5 text-[12px]"
      role="status"
    >
      <span className="font-medium text-signal">Demo workspace</span>
      <span className="text-muted">
        {minutesLeft} min left · limited requests · account settings are read-only
      </span>
      <span className="ml-auto flex gap-2">
        <Link
          href="/signup"
          className="rounded border border-hairline px-2.5 py-1 text-[11.5px] text-secondary hover:bg-obsidian-800"
        >
          Sign up
        </Link>
        <Link
          href="/organization/usage-billing"
          className="rounded bg-signal/90 px-2.5 py-1 text-[11.5px] font-medium text-obsidian-950 hover:bg-signal"
        >
          See plans
        </Link>
      </span>
    </div>
  );
}
