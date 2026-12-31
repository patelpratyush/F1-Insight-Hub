/**
 * Copies of public API answers that ship with the site (public/saved), for when the API can't be reached.
 * Used in the browser and on the server; only the way a file is read differs.
 *
 * An answer from here always carries `x-saved-at`, so the page can say when it was taken.
 */
export const SAVED_AT = "x-saved-at";
/** On a saved list of laps: the few whose telemetry was saved too, as `norris:14,piastri:17`. */
export const SAVED_LAPS = "x-saved-laps";

export interface SavedIndex {
  version: number;
  taken_at: string;
  sessions: string[];
  files: Record<string, string>;
}

/** Reads a file under /saved, or null when it isn't there. */
export type ReadSaved = (name: string) => Promise<string | null>;

export interface FallbackOptions {
  read: ReadSaved;
  /** How long the API gets before the saved copy is used. */
  timeoutMs: number;
  onSaved?: (savedAt: string) => void;
  /** Injected in tests. */
  fetch?: typeof fetch;
  now?: () => number;
}

/** For a request that has no saved copy, while the API is down. */
export const NOT_SAVED = "The live data service can't be reached, and there is no saved copy of this.";

const REST_MS = 30_000;

/** How requests are named in the index: parameters sorted, so their order never matters. */
export function savedKey(url: string, base: string): string {
  const u = new URL(url);
  const root = new URL(base).pathname.replace(/\/$/, "");
  const query = new URLSearchParams([...u.searchParams].sort(([a, x], [b, y]) => (a === b ? (x < y ? -1 : 1) : a < b ? -1 : 1))).toString();
  return u.pathname.slice(root.length) + (query ? `?${query}` : "");
}

/** The laps of a session that can be opened from the saved copies. `key` is the session's list of laps. */
function savedLaps(index: SavedIndex, key: string): string[] {
  const track = `${key.slice(0, -"laps".length)}track?`;
  return Object.keys(index.files).filter((k) => k.startsWith(track)).map((k) => {
    const q = new URLSearchParams(k.slice(track.length));
    return `${q.get("driver")}:${q.get("lap")}`;
  });
}

/** Which laps of an answered list can be opened, or null when all of them can. */
export function openableLaps(response: Response): string[] | null {
  return response.headers.get(SAVED_LAPS)?.split(",") ?? null;
}

/** A 5xx, or an answer our API didn't write: a host whose service is gone answers 404 itself. */
export function isOutage(response: Response): boolean {
  if (response.status >= 500) return true;
  return response.status === 404 && !(response.headers.get("content-type") ?? "").includes("application/problem+json");
}

/** Remembers for a while that the API didn't answer, so a page with ten requests waits once and not ten times. */
export function createBreaker() {
  let until = 0;
  return {
    open: (now: number) => now < until,
    trip: (now: number) => void (until = now + REST_MS),
    reset: () => void (until = 0),
  };
}
export type Breaker = ReturnType<typeof createBreaker>;

export function withSavedData(base: string, breaker: Breaker, options: FallbackOptions): typeof fetch {
  const now = options.now ?? Date.now;
  const ask = options.fetch ?? ((input: RequestInfo | URL, init?: RequestInit) => fetch(input, init));

  const saved = async (url: string): Promise<Response | null> => {
    try {
      const raw = await options.read("index.json");
      if (!raw) return null;
      const index = JSON.parse(raw) as SavedIndex;
      const key = savedKey(url, base);
      const file = index.files[key];
      const body = file ? await options.read(`d/${file}.json`) : null;
      if (body === null) return null;
      options.onSaved?.(index.taken_at);
      const headers = new Headers({ "content-type": "application/json", [SAVED_AT]: index.taken_at });
      if (/^\/v1\/telemetry\/.*\/laps$/.test(key)) headers.set(SAVED_LAPS, savedLaps(index, key).join(","));
      return new Response(body, { status: 200, headers });
    } catch {
      return null; // a broken copy must not hide the real error
    }
  };

  return async (input, init) => {
    const request = input instanceof Request ? input : new Request(input, init);
    // Anything personal or that changes something is never answered from a copy.
    if (request.method !== "GET" || request.headers.has("authorization")) return ask(input, init);
    if (breaker.open(now())) {
      const copy = await saved(request.url);
      if (copy) return copy;
    }
    const signal = AbortSignal.any([request.signal, AbortSignal.timeout(options.timeoutMs)]);
    let response: Response | undefined;
    let failure: unknown;
    try {
      response = await ask(input, { ...init, signal });
      if (!isOutage(response)) {
        breaker.reset();
        return response;
      }
    } catch (e) {
      if (request.signal.aborted) throw e; // the page moved on; nothing is wrong with the API
      failure = e;
    }
    // 503 can mean one feature is switched off, so it says nothing about the rest of the API.
    if (response?.status !== 503) breaker.trip(now());
    const copy = await saved(request.url);
    if (copy) return copy;
    // A dead host's own 404 must not read as "no such race".
    if (response) return response.status === 404 ? new Response(null, { status: 502 }) : response;
    throw failure;
  };
}
