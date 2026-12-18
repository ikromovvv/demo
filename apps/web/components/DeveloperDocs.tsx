"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Logo } from "@/components/Logo";
import { API_URL } from "@/lib/api";

/* Public developer portal (spec §5.12). English only, like most API references. The endpoint list comes from the server's
   OpenAPI document, so it cannot drift from the real routes. */
type Op = { summary: string; "x-scope"?: string; parameters?: { name: string; schema?: { default?: number; maximum?: number } }[] };
type Spec = { paths: Record<string, { get?: Op }> };

function Code({ children }: { children: string }) {
  return <pre className="overflow-x-auto rounded-xl border border-line bg-surface p-4 font-mono text-xs leading-relaxed"><code>{children}</code></pre>;
}

function Section({ id, title, children }: { id: string; title: string; children: React.ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-h`} className="scroll-mt-6 space-y-3">
      <h2 id={`${id}-h`} className="text-lg font-bold">{title}</h2>
      {children}
    </section>
  );
}

const TOC = [["quickstart", "Quickstart"], ["endpoints", "Endpoints"], ["oauth", "OAuth 2.0"], ["webhooks", "Webhooks"], ["limits", "Errors and limits"], ["versioning", "Versioning"], ["sdks", "SDKs"]];

export function DeveloperDocs() {
  const [spec, setSpec] = useState<Spec | null>(null);
  const [failed, setFailed] = useState(false);
  const [base, setBase] = useState(API_URL);
  useEffect(() => {
    if (API_URL.startsWith("/")) setBase(`${window.location.origin}${API_URL}`);
    fetch(`${API_URL}/dev/openapi.json`).then((r) => (r.ok ? r.json() : Promise.reject())).then(setSpec).catch(() => setFailed(true));
  }, []);
  return (
    <div lang="en" className="mx-auto max-w-3xl space-y-10 px-4 py-8">
      <header className="space-y-4">
        <Link href="/" aria-label="DemoLens home"><Logo /></Link>
        <h1 className="text-3xl font-extrabold">DemoLens for developers</h1>
        <p className="text-muted">A read-only API to your own CS2 data, plus signed webhooks when something new happens. Create a key in <Link href="/settings#api-keys" className="text-primary hover:underline">Settings → Developer API keys</Link>.</p>
        <nav aria-label="On this page" className="flex flex-wrap gap-2 text-sm">
          {TOC.map(([id, label]) => <a key={id} href={`#${id}`} className="rounded-lg border border-line px-3 py-1.5 hover:border-primary">{label}</a>)}
        </nav>
      </header>

      <Section id="quickstart" title="Quickstart">
        <p className="text-sm">Send the key as a bearer token (or in an <code>X-API-Key</code> header). The key is shown once; keep it on your server, never in a web page or a public repository.</p>
        <Code>{`curl -H "Authorization: Bearer dl_YOUR_KEY" ${base}/dev/stats`}</Code>
        <p className="text-sm">Each key has scopes and only reads your own data. A leaked key cannot create keys or change anything; revoke it in Settings.</p>
      </Section>

      <Section id="endpoints" title="Endpoints">
        {spec ? (
          <ul className="space-y-3">
            {Object.entries(spec.paths).map(([path, v]) => v.get && (
              <li key={path} className="card p-4">
                <p className="break-all font-mono text-sm"><span className="mr-2 font-bold text-success">GET</span>{path}</p>
                <p className="mt-1 text-sm">{v.get.summary}</p>
                <p className="mt-1 text-xs text-muted">Scope <code>{v.get["x-scope"]}</code>
                  {v.get.parameters?.map((p) => <span key={p.name}> · <code>?{p.name}=</code> default {p.schema?.default}, max {p.schema?.maximum}</span>)}
                </p>
              </li>))}
          </ul>
        ) : <p role="status" className="text-sm text-muted">{failed ? "The API description could not be loaded right now." : "Loading…"}</p>}
        <p className="text-sm"><a className="text-primary hover:underline" href={`${API_URL}/dev/openapi.json`} target="_blank" rel="noreferrer">Full OpenAPI 3.1 document</a></p>
      </Section>

      <Section id="oauth" title="OAuth 2.0: read other players’ data with their consent">
        <p className="text-sm">Register an app in <Link href="/settings#apps" className="text-primary hover:underline">Settings → Your applications</Link>. Only the authorisation code flow is offered, PKCE (S256) is required, and redirect URIs must match exactly (https, or http on localhost).</p>
        <p className="text-sm">1. Send the person to the consent screen:</p>
        <Code>{`/oauth/authorize?response_type=code&client_id=dlc_…&redirect_uri=https://your.app/cb
  &scope=profile:read%20stats:read&state=RANDOM&code_challenge=BASE64URL(SHA256(verifier))&code_challenge_method=S256`}</Code>
        <p className="text-sm">2. Check <code>state</code>, then swap the code (valid 5 minutes, one use):</p>
        <Code>{`curl -X POST ${base}/oauth/token \\
  -d grant_type=authorization_code -d code=CODE -d code_verifier=VERIFIER \\
  -d redirect_uri=https://your.app/cb -d client_id=dlc_… -d client_secret=dls_…`}</Code>
        <p className="text-sm">The access token lasts one hour; use it as a bearer token on the endpoints above. Refresh with <code>grant_type=refresh_token</code>: each refresh token works once, and presenting an old one ends the authorisation. Give tokens back with <code>POST /oauth/revoke</code>. A person can disconnect your app at any time, and changing their password does so too.</p>
      </Section>

      <Section id="webhooks" title="Webhooks">
        <p className="text-sm">Add an <code>https</code> address in Settings → Webhooks. Events: <code>match.analyzed</code>, <code>highlight.found</code>, <code>clip.ready</code> and <code>ping</code>. The body is <code>{"{id, event, created, data}"}</code>.</p>
        <p className="text-sm">Every request carries <code>X-DemoLens-Signature: t=&lt;unix&gt;,v1=&lt;hex&gt;</code>, an HMAC-SHA256 of <code>&lt;t&gt;.&lt;raw body&gt;</code> with your webhook secret. Verify it over the raw bytes and reject timestamps older than five minutes.</p>
        <Code>{`import hmac, hashlib, time

def verify(secret: str, header: str, raw: bytes) -> bool:
    parts = dict(p.split("=", 1) for p in header.split(","))
    if abs(time.time() - int(parts["t"])) > 300:
        return False
    want = hmac.new(secret.encode(), parts["t"].encode() + b"." + raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(want, parts["v1"])`}</Code>
        <p className="text-sm">Answer with a 2xx within 5 seconds. A failed delivery is tried again after 30 seconds, 2 minutes and 8 minutes; the same event keeps the same <code>id</code>, so ignore ids you have already handled. Redirects are not followed. A hook that fails 10 events in a row is switched off.</p>
      </Section>

      <Section id="limits" title="Errors and limits">
        <ul className="list-disc space-y-1 pl-5 text-sm">
          <li><code>401</code> the key is missing, wrong, revoked or over the current plan limit. After a downgrade, the oldest unrevoked keys keep their slots.</li>
          <li><code>403</code> the key does not have the scope for this route.</li>
          <li><code>429</code> more than 1000 requests in an hour for one key. Wait for the number of seconds in <code>Retry-After</code>.</li>
        </ul>
        <p className="text-sm">Errors are JSON with a <code>detail</code> field. Settings shows how each key was used in the last 30 days, including failed and rate-limited calls.</p>
      </Section>

      <Section id="versioning" title="Versioning and deprecation">
        <p className="text-sm">The major version is in the address (<code>/api/v1</code>) and every response says <code>DemoLens-API-Version: 1</code>. Inside v1 we may add fields and routes, so ignore fields you do not know. We do not remove a field or change what it means.</p>
        <p className="text-sm">If a route is going away, it answers with <code>Deprecation: true</code> and a <code>Sunset</code> date for at least 180 days first. Nothing is deprecated today.</p>
      </Section>

      <Section id="sdks" title="SDKs">
        <p className="text-sm">Small Python and JavaScript clients with no dependencies live in the project’s <code>packages/sdk-python</code> and <code>packages/sdk-js</code> folders. They are not published to PyPI or npm yet.</p>
        <Code>{`from demolens import DemoLens

dl = DemoLens("dl_YOUR_KEY", base_url="${base}")
print(dl.stats())
print(dl.matches(limit=5))`}</Code>
      </Section>
    </div>
  );
}
