import { createCipheriv, createDecipheriv, randomBytes } from "node:crypto";

export const API_SESSION_COOKIE = "tracewarden_api_session";
export const API_SESSION_TTL_SECONDS = 12 * 60 * 60;
export const API_SESSION_TTL_MS = API_SESSION_TTL_SECONDS * 1000;

const AAD = Buffer.from("tracewarden-api-session-v1", "utf8");
const MAX_CREDENTIAL_LENGTH = 1024;

function encryptionKey(): Buffer {
  const configured = process.env.TRACEWARDEN_WEB_SESSION_SECRET?.trim();
  if (!configured) {
    throw new Error("TRACEWARDEN_WEB_SESSION_SECRET is not configured");
  }

  const key = /^[0-9a-f]{64}$/i.test(configured)
    ? Buffer.from(configured, "hex")
    : Buffer.from(configured, "base64url");
  if (key.byteLength !== 32) {
    throw new Error("TRACEWARDEN_WEB_SESSION_SECRET must encode exactly 32 bytes");
  }
  return key;
}

export function apiOrigin(): string {
  const configured = process.env.TRACEWARDEN_API_URL ?? "http://localhost:8000";
  const parsed = new URL(configured);
  if (
    (parsed.protocol !== "http:" && parsed.protocol !== "https:") ||
    parsed.username ||
    parsed.password ||
    parsed.pathname !== "/" ||
    parsed.search ||
    parsed.hash
  ) {
    throw new Error("TRACEWARDEN_API_URL must be an HTTP(S) origin without a path");
  }
  return parsed.origin;
}

export function sealApiCredential(apiKey: string, now = Date.now()): string {
  if (
    apiKey.length === 0 ||
    apiKey.length > MAX_CREDENTIAL_LENGTH ||
    apiKey !== apiKey.trim() ||
    Array.from(apiKey).some((character) => {
      const code = character.charCodeAt(0);
      return code < 33 || code > 126;
    })
  ) {
    throw new Error("Invalid API credential");
  }

  const iv = randomBytes(12);
  const cipher = createCipheriv("aes-256-gcm", encryptionKey(), iv);
  cipher.setAAD(AAD);
  const payload = Buffer.from(
    JSON.stringify({ apiKey, expiresAt: now + API_SESSION_TTL_MS }),
    "utf8",
  );
  const ciphertext = Buffer.concat([cipher.update(payload), cipher.final()]);
  const tag = cipher.getAuthTag();
  return [
    "v1",
    iv.toString("base64url"),
    tag.toString("base64url"),
    ciphertext.toString("base64url"),
  ].join(".");
}

export function openApiCredential(
  sealed: string | undefined,
  now = Date.now(),
): string | null {
  if (!sealed || sealed.length > 4096) return null;

  const [version, encodedIv, encodedTag, encodedCiphertext, extra] = sealed.split(".");
  if (version !== "v1" || !encodedIv || !encodedTag || !encodedCiphertext || extra) {
    return null;
  }

  try {
    const iv = Buffer.from(encodedIv, "base64url");
    const tag = Buffer.from(encodedTag, "base64url");
    const ciphertext = Buffer.from(encodedCiphertext, "base64url");
    if (iv.byteLength !== 12 || tag.byteLength !== 16 || ciphertext.byteLength > 2048) {
      return null;
    }

    const decipher = createDecipheriv("aes-256-gcm", encryptionKey(), iv);
    decipher.setAAD(AAD);
    decipher.setAuthTag(tag);
    const plaintext = Buffer.concat([decipher.update(ciphertext), decipher.final()]);
    const value: unknown = JSON.parse(plaintext.toString("utf8"));
    if (
      typeof value !== "object" ||
      value === null ||
      !("apiKey" in value) ||
      !("expiresAt" in value) ||
      typeof value.apiKey !== "string" ||
      typeof value.expiresAt !== "number" ||
      value.expiresAt <= now ||
      value.apiKey.length === 0 ||
      value.apiKey.length > MAX_CREDENTIAL_LENGTH
    ) {
      return null;
    }
    return value.apiKey;
  } catch (error) {
    if (error instanceof Error && error.message.includes("TRACEWARDEN_WEB_SESSION_SECRET")) {
      throw error;
    }
    return null;
  }
}

/**
 * CSRF guard for state-changing browser calls: the Origin header must name
 * this deployment.
 *
 * The comparison is by host, not by full origin: behind Render's TLS
 * terminating proxy the server sees an internal http URL, so comparing
 * `Origin` to `new URL(request.url).origin` rejects every legitimate browser
 * request. The scheme is not part of the check - the browser sets Origin
 * truthfully and the session cookie is SameSite=strict and Secure.
 */
export function isSameOriginRequest(request: Request): boolean {
  const origin = request.headers.get("origin");
  if (origin === null) return false;
  let originHost: string;
  try {
    originHost = new URL(origin).host.toLowerCase();
  } catch {
    return false;
  }
  const forwardedHost = request.headers.get("x-forwarded-host");
  const firstHost = (forwardedHost ?? request.headers.get("host") ?? "").split(",")[0] ?? "";
  const host = firstHost.trim().toLowerCase();
  if (host) return originHost === host;
  return origin === new URL(request.url).origin;
}

/** Read a request body without buffering more than the route's explicit limit. */
export async function readBoundedBody(
  request: Request,
  maxBytes: number,
): Promise<Uint8Array | null> {
  const contentLength = request.headers.get("content-length");
  if (contentLength !== null) {
    const advertisedLength = Number(contentLength);
    if (Number.isFinite(advertisedLength) && advertisedLength > maxBytes) return null;
  }

  if (!request.body) return new Uint8Array();
  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let total = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > maxBytes) {
        await reader.cancel();
        return null;
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }

  const body = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    body.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return body;
}
