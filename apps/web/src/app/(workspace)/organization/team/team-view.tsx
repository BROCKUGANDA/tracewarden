"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { OfflineBanner } from "@/components/data/offline-banner";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { relativeTime, utcStamp } from "@/lib/utils";
import { useSessionStore } from "@/stores/session";

interface Member {
  id: string;
  user_id: string;
  email: string;
  display_name: string;
  role: string;
  status: string;
  created_at: string;
}

const INVITE_ROLES = ["viewer", "analyst", "admin"] as const;

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

export function TeamView() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const role = useSessionStore((s) => s.session?.role ?? "viewer");
  const canManage = role === "owner" || role === "admin";
  const queryClient = useQueryClient();

  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [inviteRole, setInviteRole] = useState<(typeof INVITE_ROLES)[number]>("viewer");
  const [notice, setNotice] = useState<string | null>(null);

  const members = useQuery({
    queryKey: ["members", apiStatus?.mode],
    enabled: live,
    queryFn: () => liveRequest<Member[]>("/v1/organizations/current/members"),
  });

  const invite = useMutation({
    mutationFn: () =>
      liveRequest<Member>("/v1/organizations/current/members", {
        method: "POST",
        body: JSON.stringify({ email: email.trim(), display_name: displayName.trim(), role: inviteRole }),
      }),
    onSuccess: async (member) => {
      setEmail("");
      setDisplayName("");
      setNotice(`Invited ${member.email} as ${member.role}.`);
      await queryClient.invalidateQueries({ queryKey: ["members"] });
    },
  });

  const remove = useMutation({
    mutationFn: (id: string) =>
      liveRequest<void>(`/v1/organizations/current/members/${encodeURIComponent(id)}`, { method: "DELETE" }),
    onSuccess: async () => {
      setNotice("Member removed.");
      await queryClient.invalidateQueries({ queryKey: ["members"] });
    },
  });

  const rows = members.data ?? [];

  return (
    <div>
      <PageHeader
        eyebrow="Organization"
        title="Team"
        description="Members of this organization and their roles. Managing members requires the owner or admin role."
      />
      <OfflineBanner />
      <div className="mb-3">
        <SourceLabel source={metricSource(apiStatus, "/api/v1/organizations/current/members")} />
      </div>

      {members.isError && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Members could not be loaded: {errorText(members.error)}
        </p>
      )}
      {notice && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-verified)]" role="status">
          {notice}
        </p>
      )}

      {canManage && (
        <Card className="mb-4">
          <CardHeader>
            <CardTitle>Invite a member</CardTitle>
          </CardHeader>
          <CardContent>
            <form
              className="flex flex-wrap items-end gap-2"
              onSubmit={(event) => {
                event.preventDefault();
                setNotice(null);
                invite.mutate();
              }}
            >
              <div className="min-w-[220px] flex-1">
                <label htmlFor="invite-email" className="text-[11px] font-medium text-secondary">
                  Email
                </label>
                <Input id="invite-email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
              </div>
              <div className="min-w-[160px] flex-1">
                <label htmlFor="invite-name" className="text-[11px] font-medium text-secondary">
                  Display name
                </label>
                <Input id="invite-name" value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
              </div>
              <div className="w-32">
                <label htmlFor="invite-role" className="text-[11px] font-medium text-secondary">
                  Role
                </label>
                <Select value={inviteRole} onValueChange={(v) => setInviteRole(v as typeof inviteRole)}>
                  <SelectTrigger id="invite-role">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {INVITE_ROLES.map((r) => (
                      <SelectItem key={r} value={r}>
                        {r}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <Button type="submit" variant="primary" disabled={invite.isPending || !live || !email.trim()}>
                {invite.isPending ? "Inviting…" : "Invite"}
              </Button>
            </form>
            {invite.isError && (
              <p className="mt-2 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
                Invite failed: {errorText(invite.error)}
              </p>
            )}
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Members · {rows.length}</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Email</TableHead>
                <TableHead>Role</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Joined</TableHead>
                {canManage && <TableHead className="text-right">Actions</TableHead>}
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((m) => (
                <TableRow key={m.id}>
                  <TableCell className="font-medium">{m.display_name || "—"}</TableCell>
                  <TableCell className="text-[11.5px] text-muted">{m.email}</TableCell>
                  <TableCell className="capitalize text-[11.5px]">{m.role}</TableCell>
                  <TableCell>
                    <Badge>{m.status}</Badge>
                  </TableCell>
                  <TableCell className="text-[11px] text-muted" title={utcStamp(m.created_at)}>
                    {relativeTime(m.created_at)}
                  </TableCell>
                  {canManage && (
                    <TableCell className="text-right">
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={remove.isPending}
                        onClick={() => {
                          setNotice(null);
                          remove.mutate(m.id);
                        }}
                      >
                        Remove
                      </Button>
                    </TableCell>
                  )}
                </TableRow>
              ))}
              {!members.isPending && rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={canManage ? 6 : 5} className="py-8 text-center text-[11.5px] text-muted">
                    {live ? "No members returned by the API." : "Waiting for an API session…"}
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
      {remove.isError && (
        <p className="mt-2 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Remove failed: {errorText(remove.error)}
        </p>
      )}
    </div>
  );
}
