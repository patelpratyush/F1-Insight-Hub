import { createApiClient } from "@f1/contract";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { cache } from "react";
import { clientIpHeaders } from "./client-ip";
import { env } from "./env";
import { createBreaker, createMemory, withSavedData } from "./saved-data";

const breaker = createBreaker();
const memory = createMemory();
const files = new Map<string, Promise<string | null>>();

/** The saved copies deploy with the server (outputFileTracingIncludes in next.config.ts). They never change while it runs. */
function readSaved(name: string): Promise<string | null> {
  let file = files.get(name);
  if (!file) {
    file = readFile(path.join(process.cwd(), "public", "saved", name), "utf8").catch(() => null);
    if (name === "index.json") files.set(name, file);
  }
  return file;
}

/** What this render has had to take from the saved copies. */
const render = cache(() => ({ savedAt: null as string | null, writtenAt: null as string | null }));

/** When the data on this page was saved, or null if it all came from the API. Call after the page's own reads. */
export const savedAt = () => render().savedAt;

/** When the oldest of this page's answers was written. Telemetry is left out: it never changes, so its age says nothing. */
export const writtenAt = () => render().writtenAt;

/** Pass the incoming request headers on per-viewer calls so the api limits the viewer, not us. */
export function getApi(token?: string, incoming?: Headers) {
  const headers = {
    ...clientIpHeaders(incoming, env.INTERNAL_PROXY_SECRET),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
  const mark = render();
  // Long enough for a free database and API to wake up; pages are cached, so few visitors ever wait for it.
  const fetch = withSavedData(env.API_BASE_URL, breaker, {
    read: readSaved, memory, timeoutMs: 8_000,
    onSaved: (at) => { if (!mark.savedAt || at < mark.savedAt) mark.savedAt = at; },
    onAnswer: (at, key) => { if (!key.startsWith("/v1/telemetry/") && (!mark.writtenAt || at < mark.writtenAt)) mark.writtenAt = at; },
  });
  return createApiClient(env.API_BASE_URL, { fetch, ...(Object.keys(headers).length ? { headers } : {}) });
}

/** Public data: kept for 5 minutes, as long as the API lets a CDN keep it. The jobs that change it run hourly. */
export const PUBLIC = { next: { revalidate: 300 } };
