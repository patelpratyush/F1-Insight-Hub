# Runbook: notifications setup (push and email)

Every channel is off until its env vars are set. Set the same secret value on every service
that needs it, then redeploy those services.

## 1. VAPID keys (web push)
Generate one key pair, once per environment:

```bash
npx web-push generate-vapid-keys        # prints a public and a private key
# or, Python:
uvx --from py-vapid vapid --gen && uvx --from py-vapid vapid --applicationServerKey
```

The public key goes to the api (it hands it to browsers); the private key stays on the worker.
Rotating the keys invalidates every existing push subscription (users must re-enable push).

## 2. Unsubscribe secret
One random value, **the same on api and worker** (it signs one-click unsubscribe links):
`openssl rand -hex 32`.

## 3. Env vars per service

**worker** (Railway > worker > Variables)

| Variable | Value |
| --- | --- |
| `VAPID_PRIVATE_KEY` | private key from step 1 |
| `VAPID_SUBJECT` | `mailto:<contact address>` or `https://<domain>` |
| `UNSUBSCRIBE_SECRET` | value from step 2 |
| `EMAIL_PROVIDER` | `resend` (leave empty to disable email) |
| `RESEND_API_KEY` | from Resend |
| `EMAIL_FROM` | e.g. `F1 Insight Hub <notify@<domain>>` (verified domain) |
| `WEB_BASE_URL` | `https://<domain>` (links in emails) |
| `API_BASE_URL` | public api URL (one-click unsubscribe endpoint) |
| `NOTIFY_FANTASY_ENABLED` | `true` to send fantasy notifications |
| `NOTIFY_PREDICTIONS_ENABLED` | `true` to send prediction notifications |
| `PUSH_EXTRA_HOSTS` | e2e only; never set in production |

**api** (Railway > api > Variables)

| Variable | Value |
| --- | --- |
| `VAPID_PUBLIC_KEY` | public key from step 1 |
| `UNSUBSCRIBE_SECRET` | same value as on the worker |
| `EMAIL_PROVIDER` | same as the worker (the settings page offers email only when set) |
| `PUSH_EXTRA_HOSTS` | e2e only; never set in production |

## 4. Resend domain
1. Resend > Domains > Add domain; add the SPF/DKIM (and optional DMARC) DNS records it shows.
2. Wait for "Verified", then use an address on that domain as `EMAIL_FROM`.
3. Free tier limits apply; check them before enabling high-volume topics.

## 5. Email only goes to verified addresses
The worker sends email only to users whose Better Auth `emailVerified` is true. Sign-up does
**not** verify emails yet, so email stays unavailable to every user until email verification
is enabled in Better Auth (`apps/web/src/lib/auth.ts`, with a sender for the verification
mail). Push works without it.

## 6. Fantasy admin
`ADMIN_USER_IDS` (web, Vercel) lists the Better Auth user ids allowed to run fantasy admin
actions. Setup and revocation: `docs/runbooks/fantasy-scoring.md`.

## Check
Enable push in Settings > Notifications on a real browser, trigger a topic, and confirm the
outbox drains (`docs/runbooks/monitoring.md`, outbox backlog query).
