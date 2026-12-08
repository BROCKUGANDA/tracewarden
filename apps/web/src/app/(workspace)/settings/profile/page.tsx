"use client";

import { useState } from "react";
import { PageHeader } from "@/components/data/page-header";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { CURRENT_USER } from "@/lib/api";

export default function ProfilePage() {
  const [name, setName] = useState(CURRENT_USER.name);
  const [saved, setSaved] = useState(false);
  return (
    <div>
      <PageHeader eyebrow="Settings" title="Profile" description="Your account details as shown across the workspace." />
      <div className="grid max-w-3xl gap-3">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Account</CardTitle>
              <CardDescription>Joined {CURRENT_USER.joinedAt.slice(0, 10)} · {CURRENT_USER.org}</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1">
              <Label htmlFor="profile-name">Full name</Label>
              <Input id="profile-name" value={name} onChange={(e) => { setName(e.target.value); setSaved(false); }} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="profile-email">Email</Label>
              <Input id="profile-email" type="email" defaultValue={CURRENT_USER.email} readOnly />
            </div>
            <div className="space-y-1">
              <Label htmlFor="profile-role">Role</Label>
              <Input id="profile-role" defaultValue={CURRENT_USER.role} readOnly className="capitalize" />
            </div>
            <div className="space-y-1">
              <Label htmlFor="profile-org">Organization</Label>
              <Input id="profile-org" defaultValue={CURRENT_USER.org} readOnly />
            </div>
          </CardContent>
          <div className="flex items-center justify-end gap-2 border-t border-hairline px-4 py-2.5">
            <span className="mr-auto text-[11px] text-[color:var(--semantic-verified)]" role="status">
              {saved ? "Saved (local only, no backend connected)" : ""}
            </span>
            <Button variant="primary" size="sm" onClick={() => setSaved(true)}>
              Save changes
            </Button>
          </div>
        </Card>
      </div>
    </div>
  );
}
