// Read-heavy load: calendar, standings, race detail and news.
//   k6 run -e BASE=http://localhost:8063 -e SEASON=2025 -e ROUND=1 infra/k6/read_heavy.js
// The api limits each client IP to 120 req/min. Run it with TRUSTED_PROXY_HOPS=1 so each
// virtual user's X-Forwarded-For counts as its own viewer (as behind Railway's proxy);
// production limits are unchanged.
import http from "k6/http";
import { check, sleep } from "k6";

const BASE = __ENV.BASE || "http://localhost:8063";
const SEASON = __ENV.SEASON || "2025";
const ROUND = __ENV.ROUND || "1";
const HOLD = __ENV.HOLD || "5m";

export const options = {
  stages: [
    { duration: "1m", target: 300 },
    { duration: HOLD, target: 300 },
    { duration: "15s", target: 0 },
  ],
  thresholds: {
    "http_req_duration{kind:cached}": ["p(95)<200"],
    http_req_failed: ["rate<0.005"],
  },
};

const PATHS = [
  `/v1/calendar?season=${SEASON}`,
  `/v1/standings/drivers?season=${SEASON}`,
  `/v1/races/${SEASON}/${ROUND}`,
  "/v1/news?limit=20",
];

export default function () {
  const headers = { "X-Forwarded-For": `10.${__VU >> 8}.${__VU & 255}.1` };
  for (const path of PATHS) {
    const res = http.get(`${BASE}${path}`, { headers, tags: { kind: "cached", name: path } });
    check(res, { "status 200": (r) => r.status === 200 });
  }
  sleep(1 + Math.random());
}
