# Security review (Phase 5, pre-launch)

Reviewed on the `phase-5-news-social-launch` branch (2026-12). Each item lists the result
and the fix or evidence. "Open" items need a decision or a later phase.

| # | Area | Result | Evidence / fix |
|---|------|--------|----------------|
| 1 | AuthN on every write route | Pass | `apps/api/tests/test_route_auth_inventory.py` walks every api route and asserts each POST/PUT/PATCH/DELETE depends on `current_principal`, except the one-click unsubscribe (`POST /v1/notifications/unsubscribe`, token-authenticated). |
| 2 | AuthZ / IDOR | Pass | Favorites, prefs and push subscriptions are always scoped by the JWT `sub`; tests: users cannot see or delete each other's favorites (`test_users_cannot_see_each_others_favorites`), prefs per user, DELETE subscription removes only the caller's row. Fantasy teams/leagues: Phase 4 (re-check after rebase). |
| 3 | CSRF | Pass | The api is bearer-token only (no cookies), so cross-site requests carry no credentials. Web writes use Next Server Actions (POST, origin-checked by Next) that call the api server-side. Better Auth's cookie endpoints check `trustedOrigins`. One-click unsubscribe is a deliberate public POST (RFC 8058) and only ever disables a topic. |
| 4 | Rate limits | Fixed | Per-IP limits keyed on the route *template* (was the concrete path, so `/v1/favorites/driver/<anything>` minted fresh buckets; commit c8f2907). Client IP from the Nth X-Forwarded-For entry only behind `TRUSTED_PROXY_HOPS` (spoofing tests in `test_rate_limit.py`). Live SSE: 3 streams per IP. |
| 5 | SSRF: RSS fetching | Pass | Host allowlist per source (every redirect hop re-checked, max 3), 10 s timeout, 2 MB cap on wire *and* decoded bytes (gzip bombs, commit 48d70c6), XML content-type only, `Accept-Encoding: identity`; feedparser is given a `BytesIO`, never bytes (it `open()`s path-like strings: local file read, fixed in Task 2). |
| 6 | SSRF: web push endpoints | Fixed | One canonicaliser shared by api and worker (`f1_core.notifications.push`): https only, no userinfo/backslash/control chars/`%` in authority/non-443 port/IP literals; allowlisted push-service hosts; the canonical form is stored and re-checked before every send (commit 7702a84). |
| 7 | XSS / injected content | Pass | Articles store plain text only (`clean_text`: script/style removal in linear time, bleach strip, entity-encoded tags removed, 8 KB input cap). Links must be https with a host; images https-only. Notification HTML is built from escaped parts. Web renders titles as text and links out only for http(s) URLs. |
| 8 | Security headers / CSP | Pass (api), Open (web) | Api: `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `CSP: default-src 'none'; frame-ancestors 'none'`, CORP, HSTS in production (`SecurityHeadersMiddleware`). Web CSP (`src/proxy.ts`) still allows `'unsafe-inline'` scripts for Next's inline bootstrap: **open**, move to nonces before launch. |
| 9 | Unsubscribe tokens | Pass | HMAC-SHA256 over `{user, topic, exp}`, constant-time compare, 90-day expiry; endpoint always answers the same generic 200 (no user/token oracle); body capped at 4 KB. |
| 10 | Secrets inventory | Pass | All secrets come from env, none in the repo; tests generate throwaway keys. Api: `BETTER_AUTH_SECRET` (web), `UNSUBSCRIBE_SECRET`, `S3_SECRET_KEY`, `SENTRY_DSN`. Worker: `RESEND_API_KEY`, `VAPID_PRIVATE_KEY`, `UNSUBSCRIBE_SECRET`, `S3_SECRET_KEY`. Public by design: `VAPID_PUBLIC_KEY`. Every paid/credentialed channel is off when unset. |
| 11 | Dependencies | Pass | `uv.lock` and `pnpm-lock.yaml` pinned; CI installs frozen. Nightly: `pip-audit --strict`, `pnpm audit --prod --audit-level high`, Trivy on the api and worker images (`.github/workflows/nightly.yml`). |
| 12 | DAST | Open | OWASP ZAP baseline job is ready in `nightly.yml` but skipped until a staging URL exists (`vars.STAGING_URL`; no staging, cost-free). |
| 13 | Upstream drift | Pass | Nightly canary `apps/worker/scripts/upstream_canary.py` runs one real Jolpica and OpenF1 call through our parsers. |
| 14 | Notification privacy | Pass | Opt-in per channel and topic (no row = everything off); no marketing email; `List-Unsubscribe` + one-click header on every email; push permission is requested only from a click. |

| 15 | Rate limits behind the web server | Open | Server Actions and server components call the api from the web server, so all their users share the web server's IP bucket (120/min per route). Needs per-user limits for authenticated writes (Phase 4 adds `user_rate_limit`) and a trusted header from the web tier for public reads. Better Auth's own limiter (3 sign-ins/ups per 10 s per IP) keys on the connection IP; confirm it sees the real client IP on Vercel. |
| 16 | JWT audience | Open (fixed on main) | Better Auth tokens carry `aud` = issuer; this branch's verifier rejects them (all signed-in api calls 401 locally). PR #10 on main makes the api require that audience; reconciled at rebase. |

GDPR export and deletion (plan Task 8) are deferred until Phase 4's tables are on this branch.
