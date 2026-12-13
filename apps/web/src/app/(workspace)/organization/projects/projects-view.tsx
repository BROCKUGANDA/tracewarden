"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { OfflineBanner } from "@/components/data/offline-banner";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { relativeTime, utcStamp } from "@/lib/utils";

/** GET/POST /v1/projects, GET/DELETE /v1/projects/{id}. */
interface Project {
  id: string;
  created_at: string;
  updated_at: string;
  name: string;
  slug: string;
  description: string;
}

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

export function ProjectsView() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const queryClient = useQueryClient();

  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");

  const projects = useQuery({
    queryKey: ["projects", apiStatus?.mode],
    enabled: live,
    queryFn: () => liveRequest<Project[]>("/v1/projects"),
  });

  const create = useMutation({
    mutationFn: () =>
      liveRequest<Project>("/v1/projects", {
        method: "POST",
        body: JSON.stringify({ name: name.trim(), slug: slug.trim() }),
      }),
    onSuccess: async () => {
      setName("");
      setSlug("");
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  const remove = useMutation({
    mutationFn: (id: string) =>
      liveRequest<void>(`/v1/projects/${encodeURIComponent(id)}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["projects"] }),
  });

  const rows = projects.data ?? [];
  const canCreate = live && name.trim().length > 0 && /^[a-z0-9][a-z0-9-]*$/.test(slug.trim());

  return (
    <div>
      <OfflineBanner />
      <div className="mb-3 flex flex-wrap items-center gap-3 text-[11px] text-muted">
        <span>{rows.length} projects</span>
        <SourceLabel source={metricSource(apiStatus, "/api/v1/projects")} />
      </div>

      {projects.isError && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Projects could not be loaded: {errorText(projects.error)}
        </p>
      )}

      <Card className="mb-4">
        <CardHeader>
          <div>
            <CardTitle>Create a project</CardTitle>
            <CardDescription>A project groups environments, incidents and trace volume.</CardDescription>
          </div>
        </CardHeader>
        <CardContent className="flex flex-wrap items-end gap-3">
          <div className="min-w-[180px] flex-1">
            <Label htmlFor="project-name">Name</Label>
            <Input
              id="project-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Mainnet operations"
              maxLength={200}
            />
          </div>
          <div className="min-w-[180px] flex-1">
            <Label htmlFor="project-slug">Slug</Label>
            <Input
              id="project-slug"
              value={slug}
              onChange={(e) => setSlug(e.target.value)}
              placeholder="mainnet-operations"
              maxLength={80}
              pattern="[a-z0-9][a-z0-9-]*"
            />
            <p className="mt-1 text-[10.5px] text-muted">Lowercase letters, digits and dashes.</p>
          </div>
          <Button
            variant="primary"
            disabled={!canCreate || create.isPending}
            onClick={() => create.mutate()}
          >
            {create.isPending ? "Creating…" : "Create project"}
          </Button>
        </CardContent>
        {create.isError && (
          <p className="px-4 pb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
            Create failed: {errorText(create.error)}
          </p>
        )}
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Projects · {rows.length}</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Slug</TableHead>
                <TableHead>Description</TableHead>
                <TableHead>Created</TableHead>
                <TableHead className="text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((project) => (
                <TableRow key={project.id}>
                  <TableCell className="font-medium">{project.name}</TableCell>
                  <TableCell className="font-mono text-[11px] text-muted">{project.slug}</TableCell>
                  <TableCell className="max-w-[320px] truncate text-[11.5px] text-muted">
                    {project.description || "—"}
                  </TableCell>
                  <TableCell className="whitespace-nowrap text-[10.5px] text-muted" title={utcStamp(project.created_at)}>
                    {relativeTime(project.created_at)}
                  </TableCell>
                  <TableCell className="text-right">
                    <Button
                      size="sm"
                      variant="danger"
                      disabled={remove.isPending}
                      onClick={() => remove.mutate(project.id)}
                    >
                      Delete
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
              {rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={5} className="py-8 text-center text-[11.5px] text-muted" role="status">
                    {!live
                      ? "Waiting for an API session…"
                      : projects.isPending
                        ? "Loading projects…"
                        : "No projects yet. Create one above."}
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {remove.isError && (
        <p className="mt-2 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Delete failed: {errorText(remove.error)}
        </p>
      )}
    </div>
  );
}
