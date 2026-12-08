/**
 * Structured error hierarchy for the SDK.
 *
 * Every failure surfaced to callers is a `TracewardenError` subclass so
 * transport problems, HTTP status codes and schema drift are distinguishable
 * without string-matching messages.
 */

/** Base class for every error raised by this SDK. */
export class TracewardenError extends Error {
  constructor(message: string, options?: { cause?: unknown }) {
    super(message, options);
    this.name = new.target.name;
  }
}

/** The request never produced an HTTP response (network, DNS, abort). */
export class TracewardenNetworkError extends TracewardenError {}

/** The request exceeded the configured deadline. */
export class TracewardenTimeoutError extends TracewardenNetworkError {}

/** Non-2xx HTTP response. */
export class TracewardenApiError extends TracewardenError {
  readonly status: number;
  /** Raw response body, already decoded as text. */
  readonly body: string;
  /** Server-provided error code when the body is structured JSON. */
  readonly code: string | undefined;
  readonly requestId: string | undefined;
  /** Server-provided Retry-After hint in milliseconds, when present. */
  retryAfterMs?: number;

  constructor(
    message: string,
    init: { status: number; body: string; code?: string; requestId?: string },
  ) {
    super(message);
    this.status = init.status;
    this.body = init.body;
    this.code = init.code;
    this.requestId = init.requestId;
  }
}

/** 401/403: credentials missing, invalid or lacking permission. */
export class TracewardenAuthError extends TracewardenApiError {}

/** 404: the addressed resource does not exist. */
export class TracewardenNotFoundError extends TracewardenApiError {}

/** 429 or a 5xx that survived every retry. */
export class TracewardenUnavailableError extends TracewardenApiError {}

/** The server answered with a payload that failed schema validation. */
export class TracewardenValidationError extends TracewardenError {
  readonly issues: string[];

  constructor(message: string, issues: string[]) {
    super(message);
    this.issues = issues;
  }
}
