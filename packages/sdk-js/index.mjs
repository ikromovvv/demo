// DemoLens JavaScript SDK: dependency-free (Node 18+, browsers for the client; Node for verifyWebhook).
import { createHmac, timingSafeEqual } from "node:crypto";

export class DemoLensError extends Error {
  constructor(status, message) { super(`HTTP ${status}: ${message}`); this.status = status; this.detail = message; }
}

export class DemoLens {
  constructor(apiKey, { baseUrl = "http://localhost:8000/api/v1", fetchImpl = globalThis.fetch } = {}) {
    if (typeof apiKey !== "string" || !apiKey.startsWith("dl_")) throw new TypeError("API keys start with 'dl_'.");
    this.key = apiKey; this.base = baseUrl.replace(/\/+$/, ""); this.fetch = fetchImpl;
  }
  async #get(path, params = {}) {
    const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v != null)).toString();
    const res = await this.fetch(`${this.base}${path}${q ? `?${q}` : ""}`, { headers: { Authorization: `Bearer ${this.key}` } });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new DemoLensError(res.status, body.detail ?? res.statusText);
    return body;
  }
  me() { return this.#get("/dev/me"); }                                   // scope profile:read
  stats() { return this.#get("/dev/stats"); }                              // scope stats:read
  async matches(limit = 20) { return (await this.#get("/dev/matches", { limit })).results; } // scope matches:read
}

/** True only if X-DemoLens-Signature (`t=<unix>,v1=<hex>`) matches HMAC-SHA256(secret, `<t>.<rawBody>`) and t is recent.
 *  `rawBody` must be the exact bytes/string received, not re-serialised JSON. */
export function verifyWebhook(secret, signatureHeader, rawBody, { toleranceS = 300, now = Date.now() / 1000 } = {}) {
  const parts = Object.fromEntries(String(signatureHeader).split(",").map((p) => p.split(/=(.*)/s).slice(0, 2)));
  const t = Number(parts.t);
  if (!Number.isInteger(t) || typeof parts.v1 !== "string" || Math.abs(now - t) > toleranceS) return false;
  const expected = createHmac("sha256", secret).update(`${t}.`).update(rawBody).digest("hex");
  const a = Buffer.from(parts.v1), b = Buffer.from(expected);
  return a.length === b.length && timingSafeEqual(a, b);
}
