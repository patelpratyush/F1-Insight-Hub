import { describe, expect, it, vi } from "vitest";
import { createBreaker, isOutage, openableLaps, SAVED_AT, savedKey, withSavedData } from "./saved-data";

const BASE = "http://api.test";
const FILES: Record<string, string> = {
  "index.json": JSON.stringify({ version: 1, taken_at: "2026-12-30T10:00:00+00:00", sessions: [], files: { "/v1/calendar?season=2026": "abc", "/v1/x?a=1&b=n%3A2": "def", "/v1/telemetry/2026/6/Q/laps": "def", "/v1/telemetry/2026/6/Q/track?driver=norris&lap=14": "def", "/v1/telemetry/2026/6/Q/track?driver=max_verstappen&lap=25": "def", "/v1/telemetry/2026/23/Q/track?driver=hadjar&lap=11": "def" } }),
  "d/abc.json": '[{"round":1}]',
  "d/def.json": "{}",
};
const problem = (status: number) => new Response('{"title":"No"}', { status, headers: { "content-type": "application/problem+json" } });

function setup(answer: () => Promise<Response>, clock = { now: 0 }) {
  const ask = vi.fn((...args: Parameters<typeof fetch>) => (void args, answer()));
  const onSaved = vi.fn();
  const read = vi.fn(async (name: string) => FILES[name] ?? null);
  const get = withSavedData(BASE, createBreaker(), { read, timeoutMs: 50, onSaved, fetch: ask, now: () => clock.now });
  return { ask, onSaved, read, get, clock };
}
const down = () => Promise.reject(new TypeError("fetch failed"));

describe("saved copies", () => {
  it("stay out of the way while the API answers", async () => {
    const { get, read, onSaved } = setup(async () => Response.json([]));
    expect((await get(`${BASE}/v1/calendar?season=2026`)).headers.get(SAVED_AT)).toBeNull();
    expect(read).not.toHaveBeenCalled();
    expect(onSaved).not.toHaveBeenCalled();
  });

  it.each([
    ["can't be reached", down],
    ["fails", async () => problem(500)],
    ["is gone and its host answers instead", async () => Response.json({ message: "Application not found" }, { status: 404 })],
  ])("answer when the API %s, and say when they are from", async (_, answer) => {
    const { get, onSaved } = setup(answer);
    const r = await get(`${BASE}/v1/calendar?season=2026`);
    expect(await r.json()).toEqual([{ round: 1 }]);
    expect(r.headers.get(SAVED_AT)).toBe("2026-12-30T10:00:00+00:00");
    expect(onSaved).toHaveBeenCalledWith("2026-12-30T10:00:00+00:00");
  });

  it("say which laps of a session can be opened, and leave the API's own list alone", async () => {
    const laps = `${BASE}/v1/telemetry/2026/6/Q/laps`;
    expect(openableLaps(await setup(down).get(laps))).toEqual(["norris:14", "max_verstappen:25"]);
    expect(openableLaps(await setup(async () => Response.json({})).get(laps))).toBeNull();
  });

  it("answer when the API is too slow", async () => {
    const ask: typeof fetch = (_, init) => new Promise((_ok, fail) => init!.signal!.addEventListener("abort", () => fail(init!.signal!.reason)));
    const get = withSavedData(BASE, createBreaker(), { read: async (n) => FILES[n] ?? null, timeoutMs: 20, fetch: ask });
    expect((await get(`${BASE}/v1/calendar?season=2026`)).status).toBe(200);
  });

  it("never replace a real 'not found' or a refusal", async () => {
    for (const status of [404, 422, 429]) {
      const { get } = setup(async () => problem(status));
      expect((await get(`${BASE}/v1/calendar?season=2026`)).status).toBe(status);
    }
  });

  it("don't turn a dead host into 'not found' when there is no copy", async () => {
    const { get } = setup(async () => new Response("gone", { status: 404 }));
    expect((await get(`${BASE}/v1/races/1999/1`)).status).toBe(502);
    await expect(setup(down).get(`${BASE}/v1/races/1999/1`)).rejects.toThrow("fetch failed");
  });

  it("are never used for anything personal, or for a change", async () => {
    const { get, read } = setup(down);
    await expect(get(`${BASE}/v1/calendar?season=2026`, { headers: { authorization: "Bearer x" } })).rejects.toThrow();
    await expect(get(`${BASE}/v1/calendar?season=2026`, { method: "POST" })).rejects.toThrow();
    expect(read).not.toHaveBeenCalled();
  });

  it("are used straight away for a while after a failure, then the API is asked again", async () => {
    let up = false;
    const { get, ask, clock } = setup(async () => (up ? Response.json([]) : down()));
    await get(`${BASE}/v1/calendar?season=2026`);
    await get(`${BASE}/v1/calendar?season=2026`);
    expect(ask).toHaveBeenCalledTimes(1);
    up = true;
    clock.now = 31_000;
    expect((await get(`${BASE}/v1/calendar?season=2026`)).headers.get(SAVED_AT)).toBeNull();
    await get(`${BASE}/v1/calendar?season=2026`);
    expect(ask).toHaveBeenCalledTimes(3);
  });

  it("leave a feature that is switched off alone when there is no copy, without giving up on the API", async () => {
    const { get, ask } = setup(async () => problem(503));
    expect((await get(`${BASE}/v1/live/1`)).status).toBe(503);
    await get(`${BASE}/v1/calendar?season=2026`);
    expect(ask).toHaveBeenCalledTimes(2);
  });

  it("don't hide the real error when a copy is damaged", async () => {
    const get = withSavedData(BASE, createBreaker(), { read: async () => "{not json", timeoutMs: 50, fetch: down });
    await expect(get(`${BASE}/v1/calendar`)).rejects.toThrow("fetch failed");
  });

  it("don't blame the API when the page itself gave up", async () => {
    const stop = new AbortController();
    stop.abort();
    const { get, read } = setup(down);
    await expect(get(`${BASE}/v1/calendar?season=2026`, { signal: stop.signal })).rejects.toThrow();
    expect(read).not.toHaveBeenCalled();
  });
});

it("names requests whatever the order of their parameters", () => {
  expect(savedKey(`${BASE}/v1/x?b=n%3A2&a=1`, BASE)).toBe("/v1/x?a=1&b=n%3A2");
  expect(savedKey("https://h/api/v1/x", "https://h/api/")).toBe("/v1/x");
});

it("knows an outage from an answer", () => {
  expect(isOutage(new Response(null, { status: 502 }))).toBe(true);
  expect(isOutage(problem(404))).toBe(false);
  expect(isOutage(Response.json({}))).toBe(false);
});
