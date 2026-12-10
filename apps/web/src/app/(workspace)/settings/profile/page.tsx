"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { PageHeader } from "@/components/data/page-header";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { clearApiSession } from "@/lib/auth-client";
import { initials } from "@/lib/session";
import { useSessionStore } from "@/stores/session";

export default function ProfilePage() {
  const router = useRouter();
  const session = useSessionStore((s) => s.session);
  const updateProfile = useSessionStore((s) => s.updateProfile);
  const signOut = useSessionStore((s) => s.signOut);
  const [name, setName] = useState(session?.user.name ?? "");
  const [email, setEmail] = useState(session?.user.email ?? "");
  const [saved, setSaved] = useState(false);

  if (!session) return null;
  const { user, role, signedInAt, expiresAt } = session;

  const onSave = () => {
    updateProfile({ name: name.trim() || user.name, email: email.trim() || user.email });
    setSaved(true);
  };

  const onSignOut = async () => {
    await clearApiSession();
    signOut();
    router.push("/login");
  };

  return (
    <div>
      <PageHeader eyebrow="Settings" title="Profile" description="Your account details as shown across the workspace." />
      <div className="grid max-w-3xl gap-3">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Account</CardTitle>
              <CardDescription>Joined {user.joinedAt.slice(0, 10)} · {user.organization}</CardDescription>
            </div>
            <span aria-hidden className="grid h-9 w-9 place-items-center rounded-full bg-intelligence/20 text-[13px] font-semibold text-intelligence">
              {initials(user.name)}
            </span>
          </CardHeader>
          <CardContent className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1">
              <Label htmlFor="profile-name">Full name</Label>
              <Input id="profile-name" value={name} onChange={(e) => { setName(e.target.value); setSaved(false); }} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="profile-email">Email</Label>
              <Input id="profile-email" type="email" value={email} onChange={(e) => { setEmail(e.target.value); setSaved(false); }} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="profile-role">Role</Label>
              <Input id="profile-role" defaultValue={role} readOnly className="capitalize" />
            </div>
            <div className="space-y-1">
              <Label htmlFor="profile-org">Organization</Label>
              <Input id="profile-org" defaultValue={user.organization} readOnly />
            </div>
          </CardContent>
          <div className="flex items-center justify-end gap-2 border-t border-hairline px-4 py-2.5">
            <span className="mr-auto text-[11px] text-[color:var(--semantic-verified)]" role="status">
              {saved ? "Saved to this browser's session" : ""}
            </span>
            <Button variant="primary" size="sm" onClick={onSave}>
              Save changes
            </Button>
          </div>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Session</CardTitle>
              <CardDescription>
                The API credential is encrypted in an HttpOnly server cookie. This browser keeps
                only the verified identity and role; sign out clears the cookie.
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="grid gap-2 text-[12px] sm:grid-cols-2">
            <div>
              <span className="block text-[10px] uppercase tracking-wider text-muted">Signed in</span>
              <span className="font-mono text-[11px]">{new Date(signedInAt).toISOString().replace("T", " ").slice(0, 19)} UTC</span>
            </div>
            <div>
              <span className="block text-[10px] uppercase tracking-wider text-muted">Expires</span>
              <span className="font-mono text-[11px]">{new Date(expiresAt).toISOString().replace("T", " ").slice(0, 19)} UTC</span>
            </div>
          </CardContent>
          <div className="flex items-center justify-end border-t border-hairline px-4 py-2.5">
            <Button variant="secondary" size="sm" onClick={onSignOut}>
              Sign out
            </Button>
          </div>
        </Card>
      </div>
    </div>
  );
}
