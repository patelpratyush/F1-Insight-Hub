import { isOurs, isOutage } from "./outage";

export { isOutage };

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
  /** An answer came from a copy: when that copy was taken, and for which request. */
  onSaved?: (savedAt: string, url: string) => void;
  /** A public answer came from the API: when it was written, which for one out of a cache is earlier than now. */
  onAnswer?: (writtenAt: string, key: string) => void;
  /** The API couldn't answer and there was no copy either. */
  onMissing?: (url: string) => void;
  /** Answers of this visit (or this server), newer than the copies that ship with the site. */
  memory?: Memory;
  /** Injected in tests. */
  fetch?: typeof fetch;
  now?: () => number;
}

/** For a request that has no saved copy, while the API is down. */
export const NOT_SAVED = "The live data service can't be reached, and there is no saved copy of this.";

/** Requests that change something or are personal have no copy to turn to, so they get longer. */
const PERSONAL_TIMEOUT_MS = 30_000;

/** How requests are named in the index: parameters sorted, so their order never matters. */
export function savedKey(url: string, base: string): string {
  const u = new URL(url);
  const root = new URL(base).pathname.replace(/\/$/, "");
  const query = new URLSearchParams([...u.searchParams].sort(([a, x], [b, y]) => (a === b ? (x < y ? -1 : 1) : a < b ? -1 : 1))).toString();
  return u.pathname.slice(root.length) + (query ? `?${query}` : "");
}

/** The laps of a session that can be opened from copies. `key` is the session's list of laps. */
function savedLaps(copies: string[], key: string): string[] {
  const track = `${key.slice(0, -"laps".length)}track?`;
  return [...new Set(copies)].filter((k) => k.startsWith(track)).map((k) => {
    const q = new URLSearchParams(k.slice(track.length));
    return `${q.get("driver")}:${q.get("lap")}`;
  });
}

/** Which laps of an answered list can be opened, or null when all of them can. */
export function openableLaps(response: Response): string[] | null {
  return response.headers.get(SAVED_LAPS)?.split(",") ?? null;
}

/** The API answered that this feature is switched off. An outage that will pass carries Retry-After. */
export function isSwitchedOff(response: Response): boolean {
  return response.status === 503 && isOurs(response) && !response.headers.has("retry-after");
}

const REST_MS = { first: 30_000, longest: 240_000 };
const LONGEST_ASKED_MS = 600_000;
/** While the API rests, this many requests without a copy may still try it. */
const SPARE = 6;

/** Retry-After in milliseconds: seconds or a date, within reason. Null when there is none. */
export function retryAfterMs(response: Response, now: number): number | null {
  const raw = response.headers.get("retry-after")?.trim();
  if (!raw) return null;
  const ms = /^\d+$/.test(raw) ? Number(raw) * 1000 : Date.parse(raw) - now;
  return Number.isFinite(ms) ? Math.min(Math.max(ms, 1_000), LONGEST_ASKED_MS) : null;
}

/** Every request, as opposed to a single one. */
const ALL = "";
interface Rest {
  until: number;
  failures: number;
  /** How long to wait came from the API itself, so nothing is asked before then. */
  asked: boolean;
  status: number;
  spare: number;
  trying: boolean;
}

/**
 * Remembers what didn't answer, so a page with ten requests waits once and not ten times, and so an API that is
 * struggling isn't asked over and over. Each failure in a row doubles the wait, a little different for every
 * visitor. When the wait is over one request tries; the others keep to the copies until it has an answer.
 */
export function createBreaker(random: () => number = Math.random) {
  const rests = new Map<string, Rest>();
  const resting = (key: string, now: number, tryMs: number): Rest | null => {
    const rest = rests.get(key);
    if (!rest) return null;
    if (now < rest.until) return rest;
    Object.assign(rest, { until: now + tryMs, trying: true, asked: false, spare: SPARE });
    return null;
  };
  return {
    /** Next keeps every 200, also one that turns out to be no data. How often that was: it makes the next try a new request. */
    spoiled: new Map<string, number>(),
    /** What keeps this request from the API now, or null when it may go. */
    check: (key: string, now: number, tryMs: number) => resting(ALL, now, tryMs) ?? resting(key, now, tryMs),
    trip(key: string | null, now: number, asked: number | null, status: number) {
      const name = key ?? ALL;
      const old = rests.get(name);
      // Requests that were under way together fail together; that is one failure.
      const again = old !== undefined && now < old.until && !old.trying;
      const failures = (old?.failures ?? 0) + (again ? 0 : 1);
      const wait = asked ?? Math.min(REST_MS.first * 2 ** (failures - 1), REST_MS.longest) * (0.8 + 0.2 * random());
      if (again && now + wait <= old.until) return;
      if (rests.size > 200) for (const [k, r] of rests) if (r.until < now) rests.delete(k);
      rests.set(name, { until: now + wait, failures, asked: asked !== null, status, spare: again ? old.spare : SPARE, trying: false });
    },
    /** The API answered this request; or, without a key, it wrote an answer of some kind, so it is there. */
    reset(key?: string) {
      rests.delete(ALL);
      if (key !== undefined) rests.delete(key);
    },
  };
}
export type Breaker = ReturnType<typeof createBreaker>;

/** The latest good public answers. Held in memory only, within a limit, and never anything personal or live. */
export function createMemory(maxItems = 60, maxChars = 4_000_000) {
  const items = new Map<string, { body: string; at: string }>();
  let chars = 0;
  const drop = (key: string) => {
    chars -= items.get(key)?.body.length ?? 0;
    items.delete(key);
  };
  return {
    get: (key: string) => items.get(key) ?? null,
    keys: () => [...items.keys()],
    put(key: string, body: string, at: string) {
      drop(key);
      if (body.length > maxChars / 4) return;
      items.set(key, { body, at });
      chars += body.length;
      for (const oldest of items.keys()) {
        if (items.size <= maxItems && chars <= maxChars) break;
        drop(oldest);
      }
    },
  };
}
export type Memory = ReturnType<typeof createMemory>;

const mayKeep = (key: string, response: Response, request: Request) =>
  !key.startsWith("/v1/live") && request.cache !== "no-store" && !/no-store|private/.test(response.headers.get("cache-control") ?? "");

/** When an answer was written, which for a cached one is earlier than now. Browsers don't show us that. */
const writtenAt = (response: Response, now: number) => {
  const date = Date.parse(response.headers.get("date") ?? "");
  return new Date(Number.isFinite(date) && date < now ? date : now).toISOString();
};

/** In place of an answer while the API rests and there is no copy. */
const unanswered = (status: number) =>
  status === 429
    ? Response.json({ title: "Too many requests", status, detail: "Too many requests in a short time. Please wait a minute and try again." }, { status, headers: { "content-type": "application/problem+json" } })
    : new Response(null, { status: 502 });

/**
 * Stops a request after `ms`, or when the page no longer wants it. By hand, because Safari can forget a timer inside
 * AbortSignal.any while a page is busy: the request then waits for as long as the other side keeps it open.
 */
function giveUpAfter(ms: number, unwanted: AbortSignal): AbortSignal {
  const control = new AbortController();
  const timer: unknown = setTimeout(() => control.abort(new DOMException("No answer in time", "TimeoutError")), ms);
  (timer as { unref?: () => void }).unref?.(); // in Node: nobody waits for it to end
  const stop = () => control.abort(unwanted.reason);
  if (unwanted.aborted) stop();
  else unwanted.addEventListener("abort", stop, { once: true });
  return control.signal;
}

export function withSavedData(base: string, breaker: Breaker, options: FallbackOptions): typeof fetch {
  const now = options.now ?? Date.now;
  const ask = options.fetch ?? ((input: RequestInfo | URL, init?: RequestInit) => fetch(input, init));

  const saved = async (url: string, key: string): Promise<Response | null> => {
    try {
      const raw = await options.read("index.json").catch(() => null);
      const index = raw ? (JSON.parse(raw) as SavedIndex) : null;
      const recent = options.memory?.get(key);
      const file = index?.files[key];
      const body = recent?.body ?? (file ? await options.read(`d/${file}.json`) : null);
      const at = recent?.at ?? index?.taken_at;
      if (body === null || !at) return null;
      options.onSaved?.(at, url);
      const headers = new Headers({ "content-type": "application/json", [SAVED_AT]: at });
      if (/^\/v1\/telemetry\/.*\/laps$/.test(key)) headers.set(SAVED_LAPS, savedLaps([...Object.keys(index?.files ?? {}), ...(options.memory?.keys() ?? [])], key).join(","));
      return new Response(body, { status: 200, headers });
    } catch {
      return null; // a broken copy must not hide the real error
    }
  };

  const keepFor = (input: RequestInfo | URL, key: string): RequestInit => {
    // Next drops a Request's own `next` (how long to keep the answer) as soon as it is given anything beside it.
    const { next, headers } = input as Request & RequestInit;
    if (!next) return {};
    const tries = breaker.spoiled.get(key);
    return tries ? { next, headers: [...new Headers(headers), ["x-try", String(tries)]] } : { next };
  };

  return async (input, init) => {
    const request = input instanceof Request ? input : new Request(input, init);
    // Anything personal or that changes something is never answered from a copy, nor kept as one.
    if (request.method !== "GET" || request.headers.has("authorization")) {
      return ask(input, { ...init, signal: giveUpAfter(PERSONAL_TIMEOUT_MS, request.signal) });
    }
    const key = savedKey(request.url, base);
    const rest = breaker.check(key, now(), options.timeoutMs);
    if (rest) {
      const copy = await saved(request.url, key);
      if (copy) return copy;
      if (rest.asked || rest.spare-- <= 0) {
        options.onMissing?.(request.url);
        return unanswered(rest.status);
      }
    }
    const signal = giveUpAfter(options.timeoutMs, request.signal);
    let response: Response | undefined;
    let failure: unknown;
    let claimedOk = false;
    try {
      response = await ask(input, { ...keepFor(input, key), ...init, signal });
      claimedOk = response.status === 200;
      if (!isOutage(response) && response.status !== 429) {
        if (response.status === 200) {
          // Read here, so an answer that stops halfway or isn't what it says counts as an outage too.
          const body = await response.text();
          JSON.parse(body);
          const at = writtenAt(response, now());
          if (mayKeep(key, response, request)) options.memory?.put(key, body, at);
          options.onAnswer?.(at, key);
          response = new Response(body, { status: 200, headers: response.headers });
        }
        breaker.reset(key);
        return response;
      }
    } catch (e) {
      if (request.signal.aborted) throw e; // the page moved on; nothing is wrong with the API
      response = undefined;
      failure = e;
    }
    if (claimedOk) breaker.spoiled.set(key, (breaker.spoiled.get(key) ?? 0) + 1);
    // An error the API wrote itself is about this request. Anything else is about all of them.
    const own = response !== undefined && isOurs(response);
    const off = response !== undefined && isSwitchedOff(response);
    if (own) breaker.reset();
    if (!off) breaker.trip(own ? key : null, now(), response ? retryAfterMs(response, now()) : null, own ? response!.status : 502);
    const copy = await saved(request.url, key);
    if (copy) return copy;
    if (!off) options.onMissing?.(request.url);
    // Somebody else's 404 must not read as "no such race", nor their 403 as "not allowed".
    if (response) return own ? response : unanswered(502);
    throw failure;
  };
}
