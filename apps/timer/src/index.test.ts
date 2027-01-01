import { readFileSync } from "node:fs";
import { afterEach, describe, expect, it, vi } from "vitest";
import timer, { startRun, tick, type Env, type Tools } from "./index";

const NOW = Date.parse("2026-12-31T12:23:00Z");
const TOKEN = "github_pat_11TESTONLY0123456789_abcdefghij"; // not-a-secret
const env: Env = { GITHUB_TOKEN: TOKEN, REPOSITORY: "o/r" };
const MONITOR = "https://monitor.test/secret-path";
const run = (minutesAgo: number, status = "completed", conclusion: string | null = "success") => ({ status, conclusion, created_at: new Date(NOW - minutesAgo * 60_000).toISOString() });
const ok = () => new Response(null, { status: 204 });
const no = (status: number, headers = {}) => new Response(`the token ${TOKEN} is bad`, { status, headers });

/** GitHub with these runs. `starts` are its answers to being asked for a run, one after the other. */
function github(runs: object[], starts: (() => Response | Promise<Response>)[] = [ok], lists: (() => Response)[] = []) {
  const asked: { url: string; init: RequestInit }[] = [];
  const waits: number[] = [];
  const tools: Tools = {
    now: () => NOW + waits.reduce((a, b) => a + b, 0),
    sleep: async (ms) => void waits.push(ms),
    fetch: async (url, init) => {
      asked.push({ url, init });
      if (init.method === "POST") return starts.shift()!();
      return lists.shift()?.() ?? Response.json({ workflow_runs: runs });
    },
  };
  return { tools, waits, asked, started: () => asked.filter((a) => a.init.method === "POST") };
}

describe("startRun", () => {
  it("asks for a run on main, and says that it was the timer", async () => {
    const g = github([run(60)]);
    expect(await startRun(env, g.tools)).toBe("started");
    expect(g.started()).toHaveLength(1);
    expect(g.started()[0]!.url).toBe("https://api.github.com/repos/o/r/actions/workflows/scheduled-jobs.yml/dispatches");
    expect(JSON.parse(g.started()[0]!.init.body as string)).toEqual({ ref: "main", inputs: { timer: "true" } });
  });

  it.each([
    ["one is working", [run(40, "in_progress", null)], "one is running"],
    ["one waits", [run(1, "queued", null)], "one is running"],
    ["GitHub's schedule was quicker", [run(2)], "one ran just now"],
    ["one failed just now", [run(3, "completed", "failure")], "one ran just now"],
  ])("doesn't start another when %s", async (_name, runs, said) => {
    const g = github(runs);
    expect(await startRun(env, g.tools)).toBe(said);
    expect(g.started()).toHaveLength(0);
  });

  it.each([
    ["the last was half an hour ago", [run(30)]],
    ["one hangs since this morning", [run(200, "queued", null)]],
    ["the last one was skipped", [run(1, "completed", "skipped")]],
    ["there never was one", []],
  ])("starts one when %s", async (_name, runs) => {
    expect(await startRun(env, github(runs).tools)).toBe("started");
  });

  it("tries again after passing trouble, waiting longer each time", async () => {
    const g = github([run(60)], [() => no(502), () => Promise.reject(new TypeError("network")), () => no(500), ok]);
    expect(await startRun(env, g.tools)).toBe("started");
    expect(g.waits).toEqual([5_000, 15_000, 40_000]);
  });

  it("doesn't start a second run when the first request got through after all", async () => {
    const runs = [run(60)];
    const g = github(runs, [() => { runs.unshift(run(0, "queued", null)); return no(504); }]);
    expect(await startRun(env, g.tools)).toBe("one is running");
    expect(g.started()).toHaveLength(1);
  });

  it("gives up after four attempts, so that the event shows as failed", async () => {
    const g = github([], [], Array.from({ length: 9 }, () => () => no(500)));
    await expect(startRun(env, g.tools)).rejects.toThrow("GitHub answered 500");
    expect(g.asked).toHaveLength(4);
  });

  it("doesn't repeat what can't work, and never quotes GitHub or the token", async () => {
    const g = github([], [() => no(401)]);
    const e = await startRun(env, g.tools).catch((x: Error) => x);
    expect(String(e)).toContain("the token has expired");
    expect(String(e)).not.toContain(TOKEN);
    expect(g.waits).toEqual([]);
  });
});

describe("GitHub's limits", () => {
  const reset = (seconds: number) => ({ "x-ratelimit-remaining": "0", "x-ratelimit-reset": String(NOW / 1000 + seconds) });
  it.each([
    ["Retry-After in seconds", () => no(429, { "retry-after": "90" }), 90_000],
    ["Retry-After as a date", () => no(503, { "retry-after": new Date(NOW + 120_000).toUTCString() }), 120_000],
    ["the time of the reset", () => no(403, reset(200)), 201_000],
    ["both: Retry-After counts", () => no(403, { ...reset(500), "retry-after": "70" }), 70_000],
    ["no header, only its message: a minute", () => new Response("You have exceeded a secondary rate limit", { status: 403 }), 60_000],
    ["less than our own pause", () => no(429, { "retry-after": "1" }), 5_000],
    ["a header that makes no sense: a minute", () => no(429, { "retry-after": "soon" }), 60_000],
  ])("waits as asked: %s", async (_name, answer, wait) => {
    const g = github([], [answer, ok]);
    expect(await startRun(env, g.tools)).toBe("started");
    expect(g.waits).toEqual([wait]);
  });

  it.each([["an hour", [reset(3600)]], ["again and again", [{ "retry-after": "400" }, { "retry-after": "400" }]]])("leaves it to the next start when it takes too long: %s", async (_name, answers) => {
    const g = github([], [], answers.map((h) => () => no(403, h)));
    await expect(startRun(env, g.tools)).rejects.toThrow("leaving it to the next start");
    expect(g.waits.length).toBe(answers.length - 1); // not one request while GitHub wants none
    expect(g.asked).toHaveLength(answers.length);
  });

  it("doesn't take a missing permission for a limit", async () => {
    const g = github([], [() => new Response("Resource not accessible by personal access token", { status: 403, headers: { "x-ratelimit-remaining": "4999" } })]);
    await expect(startRun(env, g.tools)).rejects.toThrow('lacks "Actions: write"');
    expect(g.waits).toEqual([]);
  });
});

describe("the timer and GitHub's schedule at the same moment", () => {
  /** GitHub with the workflow's concurrency group: one run works, one waits, a newer one takes the place of the waiting one. */
  function world() {
    const runs: { by: string; status: string; conclusion: string | null; created_at: string }[] = [];
    let atWork = 0, most = 0;
    const next = () => {
      const waiting = runs.find((r) => r.status === "pending");
      if (runs.some((r) => r.status === "in_progress") || !waiting) return;
      waiting.status = "in_progress";
      most = Math.max(most, ++atWork);
    };
    return {
      runs,
      most: () => most,
      create(by: string) {
        for (const r of runs) if (r.status === "pending") Object.assign(r, { status: "completed", conclusion: "cancelled" });
        runs.push({ by, status: "pending", conclusion: null, created_at: new Date(NOW).toISOString() });
        next();
      },
      finish() {
        const r = runs.find((x) => x.status === "in_progress");
        if (r) { Object.assign(r, { status: "completed", conclusion: "success" }); atWork--; next(); }
      },
    };
  }
  const against = (w: ReturnType<typeof world>, between: () => void): Tools => ({
    now: () => NOW,
    sleep: async () => {},
    fetch: async (_url, init) => {
      if (init.method === "POST") { between(); w.create("timer"); return ok(); }
      return Response.json({ workflow_runs: [...w.runs].reverse() });
    },
  });

  it("starts nothing when GitHub was first", async () => {
    const w = world();
    w.create("schedule");
    expect(await startRun(env, against(w, () => {}))).toBe("one is running");
    w.finish();
    expect(await startRun(env, against(w, () => {}))).toBe("one ran just now");
    expect(w.runs.map((r) => r.by)).toEqual(["schedule"]);
  });

  it("never has two at work, even when GitHub's comes between the look and the request", async () => {
    const w = world();
    await startRun(env, against(w, () => w.create("schedule")));
    expect(w.runs.map((r) => [r.by, r.status])).toEqual([["schedule", "in_progress"], ["timer", "pending"]]);
    w.finish(); w.finish();
    expect(w.most()).toBe(1);
    expect(w.runs.every((r) => r.conclusion === "success")).toBe(true); // the second finds nothing due
  });

  it("asks once for two starts of the timer in the same moment, at most", async () => {
    const w = world();
    await Promise.all([startRun(env, against(w, () => {})), startRun(env, against(w, () => {}))]);
    while (w.runs.some((r) => r.status !== "completed")) w.finish();
    expect(w.most()).toBe(1);
  });
});

describe("what leaves the timer", () => {
  afterEach(() => vi.restoreAllMocks());

  it("never says the token or the monitor's address, whatever goes wrong", async () => {
    const said: unknown[] = [];
    for (const how of ["log", "warn", "error", "info", "debug"] as const) vi.spyOn(console, how).mockImplementation((...x) => void said.push(...x));
    const boom = () => { throw new TypeError(`Invalid header value: Bearer ${TOKEN}, ${MONITOR}`); };
    const lists: (() => Response)[] = [() => no(401), () => no(403), () => no(404), () => no(422), () => no(301, { location: `https://evil.test/?t=${TOKEN}` }), () => no(429), () => no(500), () => no(200), () => Response.json({ [TOKEN]: 1 }), boom];
    const sent: string[] = [];
    for (const list of lists) {
      const g = github([], [ok], Array.from({ length: 4 }, () => list));
      const e = await tick({ ...env, HEARTBEAT_URL: MONITOR }, g.tools).catch((x: Error) => x);
      said.push(e, (e as Error)?.stack, (e as Error)?.cause);
      sent.push(...g.asked.filter((a) => JSON.stringify(a).includes(TOKEN)).map((a) => new URL(a.url).host));
    }
    for (const bad of ["", "ghp_classic", `${TOKEN}\n`, `Bearer ${TOKEN}`]) said.push(await tick({ ...env, GITHUB_TOKEN: bad }, github([]).tools).catch((x: Error) => `${x} ${x.stack}`));
    const all = said.map((x) => (x instanceof Error ? `${x.name} ${x.message} ${x.stack}` : String(x))).join("\n");
    expect(all).toContain("GitHub answered 401");
    for (const secret of [TOKEN, "ghp_classic", MONITOR, "secret-path", "evil.test"]) expect(all).not.toContain(secret);
    expect(new Set(sent)).toEqual(new Set(["api.github.com"])); // the token goes to GitHub only
  });

  it("follows no redirect, as the token would go along", async () => {
    const g = github([], [ok], [() => no(307, { location: "https://elsewhere.test" })]);
    await expect(startRun(env, g.tools)).rejects.toThrow("has the repository moved?");
    expect(g.asked).toHaveLength(1);
    expect(g.asked[0]!.init.redirect).toBe("manual");
  });

  it("tells the monitor how each start went, without a word more", async () => {
    vi.spyOn(console, "log").mockImplementation(() => {});
    const calls = (g: ReturnType<typeof github>) => g.asked.filter((a) => a.url.startsWith(MONITOR)).map((a) => [a.url.slice(MONITOR.length), a.init.body, a.init.headers]);
    const good = github([run(60)], [ok, ok]), busy = github([run(5, "in_progress", null)], [ok]), bad = github([], [() => no(401), ok]), none = github([run(60)]);
    await tick({ ...env, HEARTBEAT_URL: MONITOR }, good.tools);
    await tick({ ...env, HEARTBEAT_URL: MONITOR }, busy.tools);
    await expect(tick({ ...env, HEARTBEAT_URL: MONITOR }, bad.tools)).rejects.toThrow("401");
    await tick(env, none.tools);
    expect([good, busy, bad, none].map(calls)).toEqual([[["", undefined, undefined]], [["", undefined, undefined]], [["/fail", undefined, undefined]], []]);
  });

  it("starts the jobs all the same when the monitor is away", async () => {
    vi.spyOn(console, "log").mockImplementation(() => {});
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    const g = github([run(60)], [ok, () => Promise.reject(new TypeError("away"))]);
    await tick({ ...env, HEARTBEAT_URL: MONITOR }, g.tools);
    expect(g.started()).toHaveLength(2);
    expect(warn).toHaveBeenCalledWith("The monitor can't be reached");
  });
});

it("can't be started from the internet, and keeps the workflow's times", () => {
  expect(Object.keys(timer)).toEqual(["scheduled"]);
  const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
  const config = read("../wrangler.jsonc"), workflow = read("../../../.github/workflows/scheduled-jobs.yml");
  expect(config).toMatch(/"workers_dev": false/);
  for (const cron of ["23 * * * *", "53 * * * "]) for (const file of [config, workflow]) expect(file).toContain(`"${cron}`);
  expect(workflow).toMatch(/^ {6}timer:$/m);
  expect(workflow).toMatch(/^concurrency:\n {2}group: scheduled-jobs\n {2}cancel-in-progress: false$/m); // what the simulation above relies on
});
