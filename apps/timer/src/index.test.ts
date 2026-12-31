import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import timer, { startRun, type Tools } from "./index";

const NOW = Date.parse("2026-12-31T12:23:00Z");
const env = { GITHUB_TOKEN: "github_pat_test", REPOSITORY: "o/r" };
const run = (minutesAgo: number, status = "completed", conclusion: string | null = "success") => ({ status, conclusion, created_at: new Date(NOW - minutesAgo * 60_000).toISOString() });
const ok = () => new Response(null, { status: 204 });
const no = (status: number, headers = {}) => new Response("the token github_pat_test is bad", { status, headers });

/** GitHub with these runs. `starts` are its answers to being asked for a run, one after the other. */
function github(runs: object[], starts: (() => Response | Promise<Response>)[] = [ok], lists: (() => Response)[] = []) {
  const asked: { url: string; init: RequestInit }[] = [];
  const waits: number[] = [];
  const tools: Tools = {
    now: () => NOW,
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
    const g = github([run(60)], [() => no(502), () => Promise.reject(new TypeError("network")), () => no(403, { "retry-after": "1" }), ok]);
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
    expect(String(e)).not.toContain("github_pat_test");
    expect(g.waits).toEqual([]);
  });
});

it("can't be started from the internet, and keeps the workflow's times", () => {
  expect(Object.keys(timer)).toEqual(["scheduled"]);
  const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
  const config = read("../wrangler.jsonc"), workflow = read("../../../.github/workflows/scheduled-jobs.yml");
  expect(config).toMatch(/"workers_dev": false/);
  for (const cron of ["23 * * * *", "53 * * * "]) for (const file of [config, workflow]) expect(file).toContain(`"${cron}`);
  expect(workflow).toMatch(/^ {6}timer:$/m);
});
