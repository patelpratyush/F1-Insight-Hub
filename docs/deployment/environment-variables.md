# Environment variables

Names and where each value comes from. Values never go in the repository, a document, a chat or a screenshot.
`.env.example` lists all of them with safe local values.

## Web: the existing Vercel project

Vercel > web project > Settings > Environment Variables > **Production**. Redeploy after a change.

| Name | Value | Where from |
|---|---|---|
| `API_BASE_URL` | `https://<api project>.vercel.app` | The API project's address, no slash at the end. **Change this one** |
| `AUTH_DATABASE_URL` | Neon **direct** string + `&options=-c%20search_path%3Dauth` | Neon > Connect, pooling off. **Change this one**. Empty turns accounts off: the public site works and sign-in says it is unavailable |
| `BETTER_AUTH_SECRET` | Leave as it is | Already set. It must not change when the database moves |
| `BETTER_AUTH_URL` | The site's address | Already set |
| `INTERNAL_PROXY_SECRET` | 32 or more random characters, same as on the API | `openssl rand -hex 32` |
| `ADMIN_USER_IDS` | Optional: your user id | `select id from auth."user"` in Neon's SQL editor |
| `GOOGLE_CLIENT_ID/SECRET`, `GITHUB_CLIENT_ID/SECRET` | Optional sign-in buttons | Google Cloud console, GitHub developer settings |

## API: the new Vercel project

| Name | Value | Where from |
|---|---|---|
| `ENVIRONMENT` | `production` | Fixed |
| `DATABASE_URL` | Neon **pooled** string (`-pooler` in the host), `?sslmode=require` | Neon > Connect, pooling on |
| `DB_POOL_SIZE` | `2` | Fixed |
| `REDIS_URL` | `off` | Fixed. If it is missing, the API looks for a local Redis |
| `TRUSTED_PROXY_HOPS` | `1` | Fixed: [Vercel overwrites the header](https://vercel.com/docs/headers/request-headers) |
| `CORS_ORIGINS` | `["https://<your site>"]` | The site's address, as a JSON list |
| `AUTH_ISSUER` | Same as the web's `BETTER_AUTH_URL` | |
| `AUTH_JWKS_URL` | `<BETTER_AUTH_URL>/api/auth/jwks` | |
| `INTERNAL_PROXY_SECRET` | Same as on the web | |
| `S3_ENDPOINT` | `https://<account id>.r2.cloudflarestorage.com` | Cloudflare > R2 |
| `S3_BUCKET` | `f1-telemetry` | |
| `S3_ACCESS_KEY`, `S3_SECRET_KEY` | An R2 token with **Object Read only** on that bucket | Cloudflare > R2 > Manage API tokens |
| `UNSUBSCRIBE_SECRET` | Optional, for email: same as in GitHub | Copy the old one, or `openssl rand -hex 32` |
| `VAPID_PUBLIC_KEY` | Optional, for push | `npx web-push generate-vapid-keys` |
| `EMAIL_PROVIDER` | Optional: `resend` | |
| `CORS_ORIGIN_REGEX`, `SENTRY_DSN`, `ANTHROPIC_API_KEY`, `RESPONSE_CACHE_TTL` | Optional | `.env.example` explains each. An Anthropic key costs money |

## Data jobs: GitHub

Repository > Settings > Environments > new environment **`production-data`**, limited to the branch `main`.

| Kind | Name | Value |
|---|---|---|
| Secret | `DATABASE_URL` | Neon **direct** string |
| Secret | `S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` | R2 token with **Object Read & Write** on that bucket |
| Variable | `S3_BUCKET` | `f1-telemetry` |
| Variable | `WEB_BASE_URL`, `API_BASE_URL` | The two addresses |
| Secret, optional | `RESEND_API_KEY`, `UNSUBSCRIBE_SECRET`, `VAPID_PRIVATE_KEY`, `SENTRY_DSN` | Email, push, error reports |
| Variable, optional | `EMAIL_PROVIDER`, `EMAIL_FROM`, `VAPID_SUBJECT` | |

And one **repository** variable (Settings > Secrets and variables > Actions > Variables): `SCHEDULED_JOBS` = `on`. It is the switch.

A new variable that the web needs **while building** must also be listed in `turbo.json` under `build.env`.
