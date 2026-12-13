"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { OfflineBanner } from "@/components/data/offline-banner";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { LiveApiError, liveRequest } from "@/lib/live";
import { metricSource } from "@/lib/api-source";
import { useApiStatus } from "@/lib/use-api";
import { relativeTime, utcStamp } from "@/lib/utils";

/** GET/POST /v1/environments, DELETE /v1/environments/{id}. */
interface Environment {
  id: string;
  created_at: string;
  updated_at: string;
  project_id: string | null;
  name: string;
  slug: string;
  kind: string;
}

interface Project {
  id: string;
  name: string;
  slug: string;
}

const NO_PROJECT = "none";

function errorText(error: unknown): string {
  if (error instanceof LiveApiError) return `API ${error.status}: ${error.message}`;
  return error instanceof Error ? error.message : "request failed";
}

export function EnvironmentsView() {
  const apiStatus = useApiStatus();
  const live = apiStatus?.source === "live";
  const queryClient = useQueryClient();

  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [projectId, setProjectId] = useState(NO_PROJECT);

  const projects = useQuery({
    queryKey: ["projects", apiStatus?.mode],
    enabled: live,
    queryFn: () => liveRequest<Project[]>("/v1/projects"),
  });

  const environments = useQuery({
    queryKey: ["environments", apiStatus?.mode],
    enabled: live,
    queryFn: () => liveRequest<Environment[]>("/v1/environments"),
  });

  const create = useMutation({
    mutationFn: () =>
      liveRequest<Environment>("/v1/environments", {
        method: "POST",
        body: JSON.stringify({
          name: name.trim(),
          slug: slug.trim(),
          project_id: projectId === NO_PROJECT ? null : projectId,
        }),
      }),
    onSuccess: async () => {
      setName("");
      setSlug("");
      setProjectId(NO_PROJECT);
      await queryClient.invalidateQueries({ queryKey: ["environments"] });
    },
  });

  const remove = useMutation({
    mutationFn: (id: string) =>
      liveRequest<void>(`/v1/environments/${encodeURIComponent(id)}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["environments"] }),
  });

  const rows = environments.data ?? [];
  const projectRows = projects.data ?? [];
  const projectName = (id: string | null): string => {
    if (id === null) return "No project";
    const project = projectRows.find((p) => p.id === id);
    return project ? `${project.name} (${project.slug})` : id;
  };
  const canCreate = live && name.trim().length > 0 && /^[a-z0-9][a-z0-9-]*$/.test(slug.trim());

  return (
    <div>
      <OfflineBanner />
      <div className="mb-3 flex flex-wrap items-center gap-3 text-[11px] text-muted">
        <span>{rows.length} environments</span>
        <SourceLabel source={metricSource(apiStatus, "/api/v1/environments")} />
      </div>

      {environments.isError && (
        <p className="mb-3 text-[11.5px] text-[color:var(--semantic-critical)]" role="alert">
          Environments could not be loaded: {errorText(environments.error)}
        </p>
      )}

      <Card className="mb-4">
        <CardHeader>
          <div>
            <CardTitle>Create an environment</CardTitle>
            <CardDescription>Attach it to a project or leave it standalone.</CardDescription>
          </div>
        </CardHeader>
        <CardContent className="flex flex-wrap items-end gap-3">
          <div className="min-w-[180px] flex-1">
            <Label htmlFor="environment-name">Name</Label>
            <Input
              id="environment-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Production"
              maxLength={200}
            />
          </div>
          <div className="min-w-[180px] flex-1">
            <Label htmlFor="environment-slug">Slug</Label>
            <Input
              id="environment-slug"
              value={slug}
              onChange={(e) => setSlug(e.target.value)}
              placeholder="production"
              maxLength={80}
              pattern="[a-z0-9][a-z0-9-]*"
            />
          </div>
          <div className="min-w-[180px] flex-1">
            <Label htmlFor="environment-project">Project</Label>
            <Select value={projectId} onValueChange={setProjectId}>
              <SelectTrigger id="environment-project" aria-label="Project">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={NO_PROJECT}>No project</SelectItem>
                {projectRows.map((project) => (
                  <SelectItem key={project.id} value={project.id}>
                    {project.name} ({project.slug})
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <Button
            variant="primary"
            disabled={!canCreate || create.isPending}
            onClick={() => create.mutate()}
          >
            {create.isPending ? "Creating…" : "Create environment"}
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
          <CardTitle>Deployments · {rows.length}</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table className="rounded-none border-0">
            <TableHeader>
              <TableRow>
                <TableHead>Environment</TableHead>
                <TableHead>Slug</TableHead>
                <TableHead>Project</TableHead>
                <TableHead>Kind</TableHead>
                <TableHead>Created</TableHead>
                <TableHead className="text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((environment) => (
                <TableRow key={environment.id}>
                  <TableCell className="font-medium">{environment.name}</TableCell>
                  <TableCell className="font-mono text-[11px] text-muted">{environment.slug}</TableCell>
                  <TableCell className="text-[11.5px] text-muted">
                    {projectName(environment.project_id)}
                  </TableCell>
                  <TableCell>
                    <Badge>{environment.kind}</Badge>
                  </TableCell>
                  <TableCell className="whitespace-nowrap text-[10.5px] text-muted" title={utcStamp(environment.created_at)}>
                    {relativeTime(environment.created_at)}
                  </TableCell>
                  <TableCell className="text-right">
                    <Button
                      size="sm"
                      variant="danger"
                      disabled={remove.isPending}
                      onClick={() => remove.mutate(environment.id)}
                    >
                      Delete
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
              {rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={6} className="py-8 text-center text-[11.5px] text-muted" role="status">
                    {!live
                      ? "Waiting for an API session…"
                      : environments.isPending
                        ? "Loading environments…"
                        : "No environments yet. Create one above."}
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
