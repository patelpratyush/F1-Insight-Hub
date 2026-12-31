/**
 * Starts the scheduled-jobs workflow on time. GitHub's own schedule drops many starts; it stays on as the fallback.
 * All the work and all the secrets of it are in the workflow: this only asks for a run.
 */
export interface Env {
  /** Fine-grained, this repository only, "Actions: read and write" and nothing else. */
  GITHUB_TOKEN: string;
  REPOSITORY: string;
  /** Optional: a page that is called after each start and raises the alarm when the calls stop (healthchecks.io). */
  HEARTBEAT_URL?: string;
}

export interface Tools {
  fetch: (url: string, init: RequestInit) => Promise<Response>;
  sleep: (ms: number) => Promise<void>;
  now: () => number;
}

interface Run {
  status: string;
  conclusion: string | null;
  created_at: string;
}

export type Result = "started" | "one is running" | "one ran just now";

const MINUTE = 60_000;
/** A run is stopped after 2 hours. One that claims to be longer at it mustn't block the next for good. */
const STUCK_MS = 180 * MINUTE;
/** The starts are 30 minutes apart, so a run younger than this was for the same one, by GitHub's schedule or by hand. */
const JUST_NOW_MS = 15 * MINUTE;
const WAITS_MS = [5_000, 15_000, 40_000];
/** Cloudflare ends a start after 15 minutes. If GitHub wants more patience than this, the next one is soon enough. */
const PATIENCE_MS = 10 * MINUTE;

/** Everything thrown here is worded here: GitHub's words, and whatever a library says, stay out of Cloudflare's log. */
class TimerError extends Error {}
class PassingError extends TimerError {
  constructor(message: string, readonly waitMs = 0) {
    super(message);
  }
}

/** How long GitHub wants to be left alone, by its rules for rate limits; 0 if it doesn't say. */
function askedToWait(headers: Headers, limited: boolean, now: number): number {
  const after = headers.get("retry-after");
  if (after) {
    const ms = /^\d+$/.test(after) ? Number(after) * 1000 : Date.parse(after) - now;
    if (Number.isFinite(ms)) return Math.max(0, ms);
  }
  const reset = Number(headers.get("x-ratelimit-reset"));
  if (headers.get("x-ratelimit-remaining") === "0" && reset > 0) return Math.max(0, reset * 1000 - now) + 1000; // clocks differ
  return limited ? MINUTE : 0;
}

export async function startRun(env: Env, { fetch, sleep, now }: Tools): Promise<Result> {
  if (!/^github_pat_\w{20,}$/.test(env.GITHUB_TOKEN ?? "")) throw new TimerError("GITHUB_TOKEN is missing or isn't a fine-grained token");
  const workflow = `https://api.github.com/repos/${env.REPOSITORY}/actions/workflows/scheduled-jobs.yml`;

  const ask = async (path: string, body?: object): Promise<Response> => {
    let answer: Response;
    try {
      answer = await fetch(workflow + path, {
        method: body ? "POST" : "GET",
        headers: { accept: "application/vnd.github+json", authorization: `Bearer ${env.GITHUB_TOKEN}`, "user-agent": "f1-jobs-timer", "x-github-api-version": "2022-11-28" },
        signal: AbortSignal.timeout(10_000),
        redirect: "manual", // the token goes to this address and to no other
        ...(body ? { body: JSON.stringify(body) } : {}),
      });
    } catch {
      throw new PassingError("GitHub can't be reached");
    }
    if (answer.ok) return answer;
    const text = `GitHub answered ${answer.status}`;
    const refused = answer.status === 403 || answer.status === 429;
    // Without headers only the message tells a limit from a missing permission.
    const limited = refused && (answer.status === 429 || answer.headers.has("retry-after") || answer.headers.get("x-ratelimit-remaining") === "0" || /rate limit/i.test(await answer.text().catch(() => "")));
    if (limited || answer.status >= 500) throw new PassingError(limited ? `${text}: too many requests` : text, askedToWait(answer.headers, limited, now()));
    if (answer.status === 401 || refused) throw new TimerError(`${text}: the token has expired or lacks "Actions: write"`);
    throw new TimerError(answer.status < 400 ? `${text}: has the repository moved?` : text);
  };

  let waited = 0;
  for (let attempt = 0; ; attempt++) {
    try {
      // Looked up again before every attempt: a request that seemed to fail may have started a run after all.
      const list = await ask("/runs?per_page=5");
      const { workflow_runs: runs } = (await list.json().catch(() => { throw new PassingError("GitHub's answer can't be read"); })) as { workflow_runs: Run[] };
      const age = (r: Run) => now() - Date.parse(r.created_at);
      if (runs.some((r) => r.status !== "completed" && age(r) < STUCK_MS)) return "one is running";
      if (runs.some((r) => r.conclusion !== "skipped" && age(r) < JUST_NOW_MS)) return "one ran just now";
      await ask("/dispatches", { ref: "main", inputs: { timer: "true" } });
      return "started";
    } catch (e) {
      const pause = WAITS_MS[attempt];
      if (!(e instanceof PassingError) || pause === undefined) throw e;
      const wait = Math.max(pause, e.waitMs);
      if (waited + wait > PATIENCE_MS) throw new TimerError(`${e.message}. It wants to be left alone for ${Math.ceil(wait / MINUTE)} min: leaving it to the next start`);
      console.warn(`${e.message}; trying again in ${Math.ceil(wait / 1000)} s`);
      await sleep(wait);
      waited += wait;
    }
  }
}

/** Starts a run and tells the monitor how it went. The monitor being away changes nothing. */
export async function tick(env: Env, tools: Tools): Promise<void> {
  const report = async (path: "" | "/fail") => {
    if (!env.HEARTBEAT_URL?.startsWith("https://")) return;
    await tools.fetch(env.HEARTBEAT_URL + path, { method: "POST", signal: AbortSignal.timeout(10_000), redirect: "manual" }).catch(() => console.warn("The monitor can't be reached"));
  };
  try {
    console.log(`scheduled-jobs: ${await startRun(env, tools)}`);
  } catch (e) {
    await report("/fail");
    throw e instanceof TimerError ? e : new TimerError("Unexpected trouble in the timer"); // shows as a failed event
  }
  await report("");
}

export default {
  async scheduled(_event: unknown, env: Env): Promise<void> {
    await tick(env, { fetch: (url, init) => fetch(url, init), sleep: (ms) => new Promise((done) => setTimeout(done, ms)), now: Date.now });
  },
};
