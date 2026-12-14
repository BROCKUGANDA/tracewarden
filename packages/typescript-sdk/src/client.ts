/**
 * TRACEWARDEN TypeScript SDK: a thin, typed client over the HTTP API.
 *
 * The API service is a FastAPI application (see `services/api`); this client
 * speaks JSON over `fetch`, validates responses with zod, retries transient
 * failures with exponential backoff, and maps everything to structured
 * errors from `./errors`.
 */
import type { z } from "zod";
import { type Finding, type Trace } from "@tracewarden/shared-types";
import {
  TracewardenApiError,
  TracewardenAuthError,
  TracewardenError,
  TracewardenNetworkError,
  TracewardenNotFoundError,
  TracewardenTimeoutError,
  TracewardenUnavailableError,
  TracewardenValidationError,
} from "./errors.js";
import { type AuthProvider, resolveAuth } from "./auth.js";
import { DEFAULT_RETRY, type RetryOptions, parseRetryAfter, withRetry } from "./retry.js";
import {
  ApiErrorBodySchema,
  FindingPageSchema,
  HealthSchema,
  TraceSubmissionSchema,
  type FindingPage,
  type Health,
  type TraceSubmission,
} from "./schemas.js";

export type FetchLike = (input: string, init: RequestInit) => Promise<Response>;

export interface ClientOptions {
  /** API origin, e.g. `https://api.tracewarden.example`. No trailing slash needed. */
  baseUrl: string;
  /** Bearer token, header key, or custom provider. Falls back to TRACEWARDEN_API_KEY. */
  auth?: AuthProvider | string;
  /** Per-request deadline in milliseconds. */
  timeoutMs?: number;
  /** Retry policy; pass `{ ...DEFAULT_RETRY, maxAttempts: 1 }` to disable. */
  retry?: Partial<RetryOptions>;
  /** Extra headers merged into every request. */
  headers?: Record<string, string>;
  /** Injectable fetch for tests or non-standard runtimes. */
  fetch?: FetchLike;
  /** User agent suffix, useful for server-side telemetry. */
  userAgent?: string;
}

export interface RequestOptions {
  /** Per-call deadline override. */
  timeoutMs?: number;
  /** Abort signal from the caller, combined with the timeout. */
  signal?: AbortSignal;
}

export interface ListFindingsParams {
  cursor?: string;
  limit?: number;
  severity?: string;
}

const DEFAULT_TIMEOUT_MS = 30_000;
const DEFAULT_USER_AGENT = "tracewarden-sdk-ts/0.1.0";

export class TracewardenClient {
  readonly #baseUrl: string;
  readonly #auth: AuthProvider | undefined;
  readonly #timeoutMs: number;
  readonly #retry: RetryOptions;
  readonly #headers: Record<string, string>;
  readonly #fetch: FetchLike;
  readonly #userAgent: string;

  constructor(options: ClientOptions) {
    this.#baseUrl = options.baseUrl.replace(/\/+$/, "");
    this.#auth = resolveAuth(options.auth);
    this.#timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
    this.#retry = { ...DEFAULT_RETRY, ...options.retry };
    this.#headers = { ...options.headers };
    const fetchImpl = options.fetch ?? globalThis.fetch;
    if (typeof fetchImpl !== "function") {
      throw new TracewardenError("no global fetch available; pass `fetch` in ClientOptions");
    }
    // Bind to globalThis so runtimes that brand-check `this` keep working.
    this.#fetch = options.fetch ?? ((input, init) => fetchImpl.call(globalThis, input, init));
    this.#userAgent = options.userAgent ?? DEFAULT_USER_AGENT;
  }

  /** GET /healthz */
  health(opts: RequestOptions = {}): Promise<Health> {
    return this.#request("GET", "/healthz", HealthSchema, opts);
  }

  /** POST /v1/traces: submit a normalized agent trace for analysis. */
  submitTrace(trace: Trace, opts: RequestOptions = {}): Promise<TraceSubmission> {
    return this.#request("POST", "/v1/traces", TraceSubmissionSchema, opts, trace);
  }

  /** GET /v1/findings: page through findings, optionally filtered. */
  listFindings(params: ListFindingsParams = {}, opts: RequestOptions = {}): Promise<FindingPage> {
    const query = new URLSearchParams();
    if (params.cursor !== undefined) query.set("cursor", params.cursor);
    if (params.limit !== undefined) query.set("limit", String(params.limit));
    if (params.severity !== undefined) query.set("severity", params.severity);
    const suffix = query.size > 0 ? `?${query.toString()}` : "";
    return this.#request("GET", `/v1/findings${suffix}`, FindingPageSchema, opts);
  }

  /** Convenience: collect every finding across pages. */
  async allFindings(params: Omit<ListFindingsParams, "cursor"> = {}, opts: RequestOptions = {}): Promise<Finding[]> {
    const out: Finding[] = [];
    let cursor: string | undefined;
    do {
      const page = await this.listFindings(cursor === undefined ? params : { ...params, cursor }, opts);
      out.push(...page.items);
      cursor = page.next_cursor ?? undefined;
    } while (cursor !== undefined);
    return out;
  }

  async #request<S extends z.ZodTypeAny>(
    method: "GET" | "POST",
    path: string,
    schema: S,
    opts: RequestOptions,
    body?: unknown,
  ): Promise<z.infer<S>> {
    const url = `${this.#baseUrl}${path}`;
    const timeoutMs = opts.timeoutMs ?? this.#timeoutMs;

    return withRetry(
      async () => {
        const { signal, cleanup } = this.#deadline(timeoutMs, opts.signal);
        try {
          const headers: Record<string, string> = {
            accept: "application/json",
            "user-agent": this.#userAgent,
            ...this.#headers,
          };
          if (this.#auth) {
            const extra = this.#auth.authHeaders
              ? await this.#auth.authHeaders()
              : undefined;
            if (extra) Object.assign(headers, extra);
            const auth = await this.#auth.authorization();
            if (auth !== undefined) headers.authorization = auth;
          }
          let payload: string | undefined;
          if (body !== undefined) {
            headers["content-type"] = "application/json";
            payload = JSON.stringify(body);
          }
          const init: RequestInit = { method, headers, signal };
          if (payload !== undefined) init.body = payload;
          let response: Response;
          try {
            response = await this.#fetch(url, init);
          } catch (err) {
            if (signal.aborted) {
              throw new TracewardenTimeoutError(`request to ${path} exceeded ${timeoutMs}ms`);
            }
            throw new TracewardenNetworkError(`request to ${path} failed`, { cause: err });
          }
          return await this.#decode(response, path, schema);
        } finally {
          cleanup();
        }
      },
      this.#retry,
      {
        shouldRetry: (err) =>
          err instanceof TracewardenUnavailableError ||
          (err instanceof TracewardenApiError && this.#retry.retryableStatuses.has(err.status)),
        retryAfterMs: (err) =>
          err instanceof TracewardenApiError ? (err.retryAfterMs ?? undefined) : undefined,
      },
    );
  }

  async #decode<S extends z.ZodTypeAny>(
    response: Response,
    path: string,
    schema: S,
  ): Promise<z.infer<S>> {
    const text = await response.text();
    if (!response.ok) throw this.#apiError(response, path, text);

    let json: unknown;
    try {
      json = text.length === 0 ? undefined : JSON.parse(text);
    } catch (err) {
      throw new TracewardenValidationError(`response from ${path} was not valid JSON`, [
        err instanceof Error ? err.message : String(err),
      ]);
    }
    const parsed = schema.safeParse(json);
    if (!parsed.success) {
      throw new TracewardenValidationError(
        `response from ${path} did not match the expected schema`,
        parsed.error.issues.map((i) => `${i.path.join(".")}: ${i.message}`),
      );
    }
    return parsed.data;
  }

  #apiError(response: Response, path: string, text: string): TracewardenApiError {
    let code: string | undefined;
    let requestId: string | undefined;
    let message: string | undefined;
    try {
      const body = ApiErrorBodySchema.parse(JSON.parse(text));
      code = body.code;
      requestId = body.request_id;
      message = body.message;
    } catch {
      // Non-JSON error body: keep the raw text for the message.
    }
    const detail = message ?? (text.length > 0 ? text.slice(0, 500) : response.statusText);
    const summary = `${response.status} ${detail || "request failed"} (${path})`;
    const init: { status: number; body: string; code?: string; requestId?: string } = { status: response.status, body: text };
    if (code !== undefined) init.code = code;
    if (requestId !== undefined) init.requestId = requestId;
    const err =
      response.status === 401 || response.status === 403
        ? new TracewardenAuthError(summary, init)
        : response.status === 404
          ? new TracewardenNotFoundError(summary, init)
          : response.status === 429 || response.status >= 500
            ? new TracewardenUnavailableError(summary, init)
            : new TracewardenApiError(summary, init);
    const retryAfter = parseRetryAfter(response.headers.get("retry-after"));
    if (retryAfter !== undefined) err.retryAfterMs = retryAfter;
    return err;
  }

  #deadline(timeoutMs: number, external?: AbortSignal): { signal: AbortSignal; cleanup: () => void } {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    const onAbort = (): void => controller.abort();
    if (external !== undefined) {
      if (external.aborted) controller.abort();
      else external.addEventListener("abort", onAbort, { once: true });
    }
    return {
      signal: controller.signal,
      cleanup: () => {
        clearTimeout(timer);
        external?.removeEventListener("abort", onAbort);
      },
    };
  }
}
