// Write mix: 50 signed-in users toggling favorites (fantasy saves join after Phase 4 lands).
//   k6 run -e BASE=http://localhost:8063 -e WEB=http://localhost:3063 -e DRIVER=max_verstappen \
//     infra/k6/write_mix.js
// setup() signs up throwaway users through Better Auth on the web app and exchanges each
// session for an api JWT (/api/auth/token). Needs TRUSTED_PROXY_HOPS=1 on the api.
import http from "k6/http";
import { check, sleep } from "k6";

const BASE = __ENV.BASE || "http://localhost:8063";
const WEB = __ENV.WEB || "http://localhost:3063";
const DRIVER = __ENV.DRIVER || "max_verstappen";
const USERS = 50;

export const options = {
  setupTimeout: "10m",
  scenarios: {
    writers: { executor: "constant-vus", vus: USERS, duration: __ENV.HOLD || "5m" },
  },
  thresholds: {
    "http_req_duration{kind:write}": ["p(95)<400"],
    "http_req_failed{kind:write}": ["rate<0.005"],
  },
};

// Better Auth limits one IP to 3 sign-ups per 10 s (and 30 auth calls per minute): setup
// waits out each 429, so it takes a few minutes. Only setup is slow; it is not measured.
function patient(request) {
  for (;;) {
    const res = request();
    if (res.status !== 429) return res;
    sleep(Number(res.headers["X-Retry-After"] || 10) + 0.5);
  }
}

export function setup() {
  const run = Date.now();
  const tokens = [];
  for (let i = 0; i < USERS; i++) {
    const jar = http.cookieJar();
    jar.clear(WEB);
    const email = `k6-${run}-${i}@example.com`;
    const body = JSON.stringify({ email, password: "k6-load-password-123", name: `k6 ${i}` });
    const signup = patient(() =>
      http.post(`${WEB}/api/auth/sign-up/email`, body, {
        headers: { "Content-Type": "application/json", Origin: WEB },
      }),
    );
    check(signup, { "signed up": (r) => r.status === 200 });
    const tok = patient(() => http.get(`${WEB}/api/auth/token`, { headers: { Origin: WEB } }));
    tokens.push(tok.json("token"));
  }
  return { tokens };
}

export default function (data) {
  const headers = {
    Authorization: `Bearer ${data.tokens[(__VU - 1) % data.tokens.length]}`,
    "X-Forwarded-For": `10.${__VU >> 8}.${__VU & 255}.3`,
  };
  const url = `${BASE}/v1/favorites/driver/${DRIVER}`;
  const put = http.put(url, null, { headers, tags: { kind: "write" } });
  check(put, { "put 204": (r) => r.status === 204 });
  const list = http.get(`${BASE}/v1/favorites`, { headers, tags: { kind: "read" } });
  check(list, { "list 200": (r) => r.status === 200 });
  const del = http.del(url, null, { headers, tags: { kind: "write" } });
  check(del, { "delete 204": (r) => r.status === 204 });
  sleep(1 + Math.random());
}
