// Live SSE fan-out: 500 concurrent stream clients held for HOLD (default 5 minutes).
//   k6 run -e BASE=http://localhost:8063 -e SESSION_KEY=990001 infra/k6/live_sse.js
// k6 has no built-in EventSource, so each VU holds one stream open with a long timeout and
// counts the events it received when the server-side hold ends. Publish-to-receive lag is
// measured by apps/api/tests/load/live_fanout.py (it publishes timestamped entries); run both
// for the full picture. Needs TRUSTED_PROXY_HOPS=1 (per-IP limit of 3 streams).
import http from "k6/http";
import { check } from "k6";
import { Counter } from "k6/metrics";

const BASE = __ENV.BASE || "http://localhost:8063";
const KEY = __ENV.SESSION_KEY || "990001";
const HOLD_S = Number(__ENV.HOLD_S || 300);

const events = new Counter("sse_events");
const dropped = new Counter("sse_dropped");

export const options = {
  scenarios: {
    viewers: { executor: "per-vu-iterations", vus: 500, iterations: 1, maxDuration: `${HOLD_S + 60}s` },
  },
  thresholds: {
    sse_dropped: ["count==0"],
    "checks{check:stream opened}": ["rate==1"],
  },
};

export default function () {
  const res = http.get(`${BASE}/v1/live/${KEY}/stream`, {
    headers: { Accept: "text/event-stream", "X-Forwarded-For": `10.${__VU >> 8}.${__VU & 255}.2` },
    timeout: `${HOLD_S}s`,
    tags: { name: "live stream" },
  });
  // A k6 timeout after HOLD_S is the expected end of a held stream (status 0, error 1050).
  const held = res.status === 200 || res.error_code === 1050;
  check(res, { "stream opened": () => held });
  if (!held) dropped.add(1);
  events.add((String(res.body || "").match(/^event: tower/gm) || []).length);
}
