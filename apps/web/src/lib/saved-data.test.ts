import { describe, expect, it, vi } from "vitest";
import { createBreaker, createMemory, isOutage, isSwitchedOff, openableLaps, retryAfterMs, SAVED_AT, savedKey, withSavedData } from "./saved-data";

const BASE = "http://api.test";
const FILES: Record<string, string> = {
  "index.json": JSON.stringify({ version: 1, taken_at: "2026-12-30T10:00:00+00:00", sessions: [], files: { "/v1/calendar?season=2026": "abc", "/v1/x?a=1&b=n%3A2": "def", "/v1/telemetry/2026/6/Q/laps": "def", "/v1/telemetry/2026/6/Q/track?driver=norris&lap=14": "def", "/v1/telemetry/2026/6/Q/track?driver=max_verstappen&lap=25": "def", "/v1/telemetry/2026/23/Q/track?driver=hadjar&lap=11": "def" } }),
  "d/abc.json": '[{"round":1}]',
  "d/def.json": "{}",
};
const problem = (status: number, headers = {}) => new Response('{"title":"No"}', { status, headers: { "content-type": "application/problem+json", ...headers } });
const page = (status: number, headers = {}) => new Response("<!DOCTYPE html><title>Vercel Security Checkpoint</title>", { status, headers: { "content-type": "text/html; charset=utf-8", ...headers } });
const TAKEN = "2026-12-30T10:00:00+00:00";
const CALENDAR = `${BASE}/v1/calendar?season=2026`;

function setup(answer: () => Promise<Response>, clock = { now: 0 }) {
  const ask = vi.fn((...args: Parameters<typeof fetch>) => (void args, answer()));
  const onSaved = vi.fn();
  const read = vi.fn(async (name: string) => FILES[name] ?? null);
  const onMissing = vi.fn();
  const onAnswer = vi.fn();
  const get = withSavedData(BASE, createBreaker(() => 1), { read, timeoutMs: 50, onSaved, onMissing, onAnswer, memory: createMemory(), fetch: ask, now: () => clock.now });
  return { ask, onSaved, onMissing, onAnswer, read, get, clock };
}
const down = () => Promise.reject(new TypeError("fetch failed"));

describe("saved copies", () => {
  it("stay out of the way while the API answers", async () => {
    const { get, read, onSaved } = setup(async () => Response.json([]));
    expect((await get(`${BASE}/v1/calendar?season=2026`)).headers.get(SAVED_AT)).toBeNull();
    expect(read).not.toHaveBeenCalled();
    expect(onSaved).not.toHaveBeenCalled();
  });

  it("don't get in the way of how long Next keeps an answer", async () => {
    // Given a Request and anything beside it, Next looks for this beside it only.
    const { ask, get } = setup(async () => Response.json([]));
    await get(Object.assign(new Request(CALENDAR), { next: { revalidate: 300 } }));
    expect(ask.mock.calls[0]![1]).toMatchObject({ next: { revalidate: 300 }, signal: expect.any(AbortSignal) });
    await get(CALENDAR);
    expect(ask.mock.calls[1]![1]).not.toHaveProperty("next");
  });

  it("don't ask Next again for an answer it kept although it was no data", async () => {
    const answers = [page(200), Response.json([])];
    const { ask, get, clock } = setup(async () => answers.shift()!);
    const kept = () => Object.assign(new Request(CALENDAR, { headers: { accept: "application/json" } }), { next: { revalidate: 300 } });
    await get(kept());
    clock.now = 60_000;
    expect((await get(kept())).headers.get(SAVED_AT)).toBeNull();
    const headers = ask.mock.calls.map(([, init]) => new Headers(init?.headers));
    expect(headers.map((h) => h.get("x-try"))).toEqual([null, "1"]);
    expect(headers[1]!.get("accept")).toBe("application/json");
  });

  it.each([
    ["can't be reached", down],
    ["fails", async () => problem(500)],
    ["is gone and its host answers instead", async () => Response.json({ message: "Application not found" }, { status: 404 })],
    ["is behind a check that wants to see a browser", async () => page(403, { "x-vercel-mitigated": "challenge" })],
    ["is behind a sign-in page of its host", async () => page(401)],
    ["seems fine but a web page comes back", async () => page(200)],
    ["sends something cut off", async () => new Response('[{"round":', { headers: { "content-type": "application/json" } })],
    ["is asked too often", async () => problem(429, { "retry-after": "20" })],
    ["is asked too often, says its host", async () => page(429)],
    ["fails at its host", async () => page(502)],
    ["took too long, says its host", async () => page(504)],
    ["has no database", async () => problem(503, { "retry-after": "30" })],
  ])("answer when the API %s, and say when they are from", async (_, answer) => {
    const { get, onSaved } = setup(answer);
    const r = await get(`${BASE}/v1/calendar?season=2026`);
    expect(await r.json()).toEqual([{ round: 1 }]);
    expect(r.headers.get(SAVED_AT)).toBe("2026-12-30T10:00:00+00:00");
    expect(onSaved).toHaveBeenCalledWith(TAKEN, CALENDAR);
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

  it("answer when the API is silent, also where the browser forgets combined timers", async () => {
    // Safari can drop a timer inside AbortSignal.any: it then never goes off.
    const any = vi.spyOn(AbortSignal, "any").mockReturnValue(new AbortController().signal);
    const silent = withSavedData(BASE, createBreaker(), { read: async (name) => FILES[name] ?? null, timeoutMs: 50, fetch: (_, init) => new Promise((_ok, no) => init!.signal!.addEventListener("abort", () => no(init!.signal!.reason))) });
    expect(await (await silent(CALENDAR)).json()).toEqual([{ round: 1 }]);
    any.mockRestore();
  });

  it("never replace a real 'not found' or a refusal", async () => {
    for (const status of [401, 403, 404, 422]) {
      const { get, read, ask } = setup(async () => problem(status));
      for (let i = 0; i < 3; i++) expect((await get(CALENDAR)).status).toBe(status);
      expect(ask).toHaveBeenCalledTimes(3);
      expect(read).not.toHaveBeenCalled();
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

  it("leave answers to personal requests exactly as they came, and keep none of them", async () => {
    const memory = createMemory();
    const mine = { headers: { authorization: "Bearer x" } };
    for (const answer of [() => problem(401), () => problem(403), () => page(403), () => problem(429, { "retry-after": "60" }), () => problem(503, { "retry-after": "30" }), () => Response.json([{ mine: true }])]) {
      const expected = answer();
      const read = vi.fn(async () => null);
      const ask = vi.fn(async () => answer());
      const get = withSavedData(BASE, createBreaker(), { read, timeoutMs: 50, memory, fetch: ask });
      for (let i = 0; i < 2; i++) expect((await get(CALENDAR, mine)).status).toBe(expected.status);
      expect(ask).toHaveBeenCalledTimes(2);
      expect(read).not.toHaveBeenCalled();
    }
    expect(memory.keys()).toEqual([]);
  });

  it("give up on a personal request that is never answered", async () => {
    vi.useFakeTimers();
    try {
      const timeout = vi.spyOn(AbortSignal, "timeout").mockImplementation((ms) => { const c = new AbortController(); setTimeout(() => c.abort(new DOMException("", "TimeoutError")), ms); return c.signal; });
      const ask: typeof fetch = (_, init) => new Promise((_ok, fail) => init!.signal!.addEventListener("abort", () => fail(init!.signal!.reason)));
      const get = withSavedData(BASE, createBreaker(), { read: async () => null, timeoutMs: 50, fetch: ask });
      const answer = expect(get(`${BASE}/v1/favorites`, { headers: { authorization: "Bearer x" } })).rejects.toThrow();
      await vi.advanceTimersByTimeAsync(30_000);
      await answer;
      timeout.mockRestore();
    } finally {
      vi.useRealTimers();
    }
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

  it("prefer the last good answer to the older copy, and say when it was written", async () => {
    let up = true;
    const clock = { now: Date.parse("2027-01-01T12:00:00Z") };
    const { get, onSaved, onAnswer } = setup(async () => (up ? Response.json([{ round: 7 }], { headers: { date: "Fri, 01 Jan 2027 11:58:00 GMT" } }) : down()), clock);
    await get(CALENDAR);
    expect(onAnswer).toHaveBeenCalledWith("2027-01-01T11:58:00.000Z", "/v1/calendar?season=2026");
    up = false;
    const r = await get(CALENDAR);
    expect(await r.json()).toEqual([{ round: 7 }]);
    expect(onSaved).toHaveBeenCalledWith("2027-01-01T11:58:00.000Z", CALENDAR);
  });

  it.each([
    ["live timing", `${BASE}/v1/live/1`, {}],
    ["what mustn't be stored", `${BASE}/v1/races/1999/1`, { "cache-control": "no-store" }],
    ["what is private", `${BASE}/v1/races/1999/1`, { "cache-control": "private, max-age=60" }],
  ])("never keep %s", async (_, url, headers) => {
    let up = true;
    const { get } = setup(async () => (up ? Response.json({}, { headers }) : down()));
    await get(url);
    up = false;
    await expect(get(url)).rejects.toThrow("fetch failed");
  });

  it("keep serving other data live when one thing fails in the API", async () => {
    const { get, ask } = setup(async () => Response.json([]));
    ask.mockImplementation(async (input) => (String(input).includes("track") ? problem(503, { "retry-after": "30" }) : Response.json([])));
    const track = `${BASE}/v1/telemetry/2026/6/Q/track?driver=norris&lap=14`;
    expect((await get(track)).headers.get(SAVED_AT)).toBe(TAKEN);
    expect((await get(CALENDAR)).headers.get(SAVED_AT)).toBeNull();
    expect((await get(track)).headers.get(SAVED_AT)).toBe(TAKEN);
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

describe("a struggling API", () => {
  const RACE = `${BASE}/v1/races/1999/1`; // has no copy

  it("isn't asked again before the time it named, even without a copy", async () => {
    for (const status of [429, 503]) {
      const { get, ask, clock, onMissing } = setup(async () => problem(status, { "retry-after": "90" }));
      const first = await get(RACE);
      expect(first.status).toBe(status);
      clock.now = 89_000;
      for (let i = 0; i < 20; i++) expect((await get(RACE)).status).toBe(status === 429 ? 429 : 502);
      expect(ask).toHaveBeenCalledTimes(1);
      expect(onMissing).toHaveBeenCalledWith(RACE);
      clock.now = 91_000;
      await get(RACE);
      expect(ask).toHaveBeenCalledTimes(2);
    }
  });

  it("gets a handful of requests without a copy, not all of them", async () => {
    const { get, ask } = setup(down);
    for (let i = 0; i < 50; i++) await get(`${BASE}/v1/races/1999/${i}`).catch(() => null);
    expect(ask).toHaveBeenCalledTimes(7);
  });

  it("is asked less and less often, at most every four minutes", async () => {
    const { get, ask, clock } = setup(down);
    const asked: number[] = [];
    for (let s = 0; s <= 1200; s++) {
      clock.now = s * 1000;
      const before = ask.mock.calls.length;
      await get(CALENDAR);
      if (ask.mock.calls.length > before) asked.push(s);
    }
    expect(asked).toEqual([0, 30, 90, 210, 450, 690, 930, 1170]);
  });

  it("counts requests that fail together as one failure", async () => {
    const { get, ask, clock } = setup(down);
    await Promise.all(Array.from({ length: 10 }, () => get(CALENDAR)));
    expect(ask).toHaveBeenCalledTimes(10);
    clock.now = 30_000;
    await get(CALENDAR);
    expect(ask).toHaveBeenCalledTimes(11);
  });

  it("is tried by one request when the wait is over, while the others keep to their copies", async () => {
    let finish!: (r: Response) => void;
    const { get, ask, clock } = setup(down);
    await get(CALENDAR);
    clock.now = 30_000;
    ask.mockImplementation(() => new Promise((ok) => { finish = ok; }));
    const trying = get(CALENDAR);
    for (let i = 0; i < 5; i++) expect((await get(CALENDAR)).headers.get(SAVED_AT)).toBe(TAKEN);
    expect(ask).toHaveBeenCalledTimes(2);
    finish(Response.json([]));
    expect((await trying).headers.get(SAVED_AT)).toBeNull();
    ask.mockImplementation(async () => Response.json([]));
    expect((await get(CALENDAR)).headers.get(SAVED_AT)).toBeNull();
  });

  it("isn't asked by all visitors at the same moment", () => {
    const over = (random: number) => {
      const b = createBreaker(() => random);
      b.trip(null, 0, null, 502);
      let t = 0;
      while (b.check("x", t, 0)) t += 100;
      return t;
    };
    expect([over(0), over(0.5), over(1)]).toEqual([24_000, 27_000, 30_000]);
  });

  it("doesn't get a check for browsers answered: no cookie, header or second address is tried", async () => {
    const { get, ask } = setup(async () => page(403, { "x-vercel-mitigated": "challenge" }));
    const r = await get(RACE);
    expect(r.status).toBe(502); // not "forbidden"
    expect(ask).toHaveBeenCalledTimes(1);
    expect(ask.mock.calls[0]![0]).toBe(RACE);
    expect(ask.mock.calls[0]![1]?.headers).toBeUndefined();
  });
});

it("forgets the oldest answers first, and what is too big at once", () => {
  const m = createMemory(2, 100);
  m.put("a", "1", "t"); m.put("b", "1", "t"); m.put("a", "2", "t"); m.put("c", "1", "t");
  expect(m.keys()).toEqual(["a", "c"]);
  m.put("big", "x".repeat(26), "t");
  expect(m.get("big")).toBeNull();
  const full = createMemory(50, 100);
  for (let i = 0; i < 10; i++) full.put(String(i), "x".repeat(25), "t");
  expect(full.keys()).toEqual(["6", "7", "8", "9"]);
});

it("reads how long to wait, as seconds or a date, within reason", () => {
  const after = (v: string) => retryAfterMs(new Response(null, { headers: { "retry-after": v } }), Date.parse("2027-01-01T12:00:00Z"));
  expect([after("20"), after("Fri, 01 Jan 2027 12:02:00 GMT"), after("0"), after("86400"), after("soon")]).toEqual([20_000, 120_000, 1_000, 600_000, null]);
  expect(retryAfterMs(new Response(), 0)).toBeNull();
});

it("names requests whatever the order of their parameters", () => {
  expect(savedKey(`${BASE}/v1/x?b=n%3A2&a=1`, BASE)).toBe("/v1/x?a=1&b=n%3A2");
  expect(savedKey("https://h/api/v1/x", "https://h/api/")).toBe("/v1/x");
});

it("knows an outage from an answer", () => {
  expect(isOutage(new Response(null, { status: 502 }))).toBe(true);
  expect(isOutage(problem(404))).toBe(false);
  expect(isOutage(Response.json({}))).toBe(false);
  expect(isOutage(new Response(null, { status: 204 }))).toBe(false);
  expect(isOutage(problem(403))).toBe(false);
  expect(isOutage(page(403))).toBe(true);
  expect(isSwitchedOff(problem(503))).toBe(true);
  expect(isSwitchedOff(problem(503, { "retry-after": "30" }))).toBe(false);
  expect(isSwitchedOff(page(503))).toBe(false);
});
