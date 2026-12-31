/**
 * Starts the scheduled-jobs workflow on time. GitHub's own schedule drops many starts; it stays on as the fallback.
 * All the work and all the secrets of it are in the workflow: this only asks for a run.
 */
export interface Env {
  /** Fine-grained, this repository only, "Actions: read and write" and nothing else. */
  GITHUB_TOKEN: string;
  REPOSITORY: string;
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

class PassingError extends Error {}

export async function startRun(env: Env, { fetch, sleep, now }: Tools): Promise<Result> {
  const workflow = `https://api.github.com/repos/${env.REPOSITORY}/actions/workflows/scheduled-jobs.yml`;

  const ask = async (path: string, body?: object): Promise<Response> => {
    let answer: Response;
    try {
      answer = await fetch(workflow + path, {
        method: body ? "POST" : "GET",
        headers: { accept: "application/vnd.github+json", authorization: `Bearer ${env.GITHUB_TOKEN}`, "user-agent": "f1-jobs-timer", "x-github-api-version": "2022-11-28" },
        signal: AbortSignal.timeout(10_000),
        ...(body ? { body: JSON.stringify(body) } : {}),
      });
    } catch {
      throw new PassingError("GitHub can't be reached");
    }
    if (answer.ok) return answer;
    const limited = answer.status === 429 || (answer.status === 403 && (answer.headers.has("retry-after") || answer.headers.get("x-ratelimit-remaining") === "0"));
    const text = `GitHub answered ${answer.status}`; // its own words stay out of the log
    if (limited || answer.status >= 500) throw new PassingError(text);
    throw new Error(answer.status === 401 || answer.status === 403 ? `${text}: the token has expired or lacks "Actions: write"` : text);
  };

  for (let attempt = 0; ; attempt++) {
    try {
      // Looked up again before every attempt: a request that seemed to fail may have started a run after all.
      const { workflow_runs: runs } = (await (await ask("/runs?per_page=5")).json()) as { workflow_runs: Run[] };
      const age = (r: Run) => now() - Date.parse(r.created_at);
      if (runs.some((r) => r.status !== "completed" && age(r) < STUCK_MS)) return "one is running";
      if (runs.some((r) => r.conclusion !== "skipped" && age(r) < JUST_NOW_MS)) return "one ran just now";
      await ask("/dispatches", { ref: "main", inputs: { timer: "true" } });
      return "started";
    } catch (e) {
      const wait = WAITS_MS[attempt];
      if (!(e instanceof PassingError) || wait === undefined) throw e; // shows as a failed event at Cloudflare
      console.warn(`${e.message}; trying again in ${wait / 1000} s`);
      await sleep(wait);
    }
  }
}

export default {
  async scheduled(_event: unknown, env: Env): Promise<void> {
    const tools: Tools = { fetch: (url, init) => fetch(url, init), sleep: (ms) => new Promise((done) => setTimeout(done, ms)), now: Date.now };
    console.log(`scheduled-jobs: ${await startRun(env, tools)}`);
  },
};
