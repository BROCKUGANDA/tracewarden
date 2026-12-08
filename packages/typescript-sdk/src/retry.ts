import { TracewardenTimeoutError } from "./errors.js";

export interface RetryOptions {
  /** Total attempts including the first. `1` disables retrying. */
  maxAttempts: number;
  /** Delay before the first retry, in milliseconds. */
  baseDelayMs: number;
  /** Upper bound for an individual backoff delay. */
  maxDelayMs: number;
  /** Multiplier applied per attempt (exponential backoff). */
  factor: number;
  /** Jitter fraction in [0, 1): delay is scaled by 1 ± jitter * random. */
  jitter: number;
  /** HTTP statuses worth retrying. */
  retryableStatuses: ReadonlySet<number>;
}

export const DEFAULT_RETRY: RetryOptions = {
  maxAttempts: 3,
  baseDelayMs: 250,
  maxDelayMs: 5_000,
  factor: 2,
  jitter: 0.2,
  retryableStatuses: new Set([408, 429, 500, 502, 503, 504]),
};

/** Sleep helper that is injectable for deterministic tests. */
export type Sleeper = (ms: number) => Promise<void>;

export const defaultSleep: Sleeper = (ms) => {
  const { promise, resolve } = Promise.withResolvers<void>();
  setTimeout(resolve, ms);
  return promise;
};

/**
 * Exponential backoff with capped delay and symmetric jitter.
 * `attempt` is 1-based: attempt 1 is the delay before the *second* try.
 */
export function backoffDelay(attempt: number, opts: RetryOptions, random: () => number = Math.random): number {
  const raw = opts.baseDelayMs * Math.pow(opts.factor, Math.max(0, attempt - 1));
  const capped = Math.min(raw, opts.maxDelayMs);
  const spread = capped * opts.jitter;
  return Math.max(0, capped - spread + random() * spread * 2);
}

/** Parse a `Retry-After` header (seconds or HTTP date) into milliseconds. */
export function parseRetryAfter(value: string | null, now: number = Date.now()): number | undefined {
  if (value === null) return undefined;
  const seconds = Number(value);
  if (Number.isFinite(seconds) && seconds >= 0) return seconds * 1000;
  const date = Date.parse(value);
  if (Number.isNaN(date)) return undefined;
  return Math.max(0, date - now);
}

/**
 * Run `fn` until it succeeds, a non-retryable error is thrown, or attempts
 * run out. `shouldRetry` decides which errors are worth a second try and
 * `retryAfterMs` lets a server-provided hint override the backoff.
 */
export async function withRetry<T>(
  fn: (attempt: number) => Promise<T>,
  opts: RetryOptions,
  hooks: {
    shouldRetry: (err: unknown) => boolean;
    retryAfterMs?: (err: unknown) => number | undefined;
    sleep?: Sleeper;
    random?: () => number;
  },
): Promise<T> {
  const sleep = hooks.sleep ?? defaultSleep;
  const random = hooks.random ?? Math.random;
  let lastError: unknown;
  for (let attempt = 1; attempt <= opts.maxAttempts; attempt++) {
    try {
      return await fn(attempt);
    } catch (err) {
      lastError = err;
      if (attempt >= opts.maxAttempts || !hooks.shouldRetry(err)) throw err;
      const hinted = hooks.retryAfterMs?.(err);
      const delay = hinted ?? backoffDelay(attempt, opts, random);
      await sleep(Math.min(delay, opts.maxDelayMs));
    }
  }
  // Unreachable: the loop either returns or throws.
  throw lastError instanceof Error ? lastError : new TracewardenTimeoutError(String(lastError));
}
