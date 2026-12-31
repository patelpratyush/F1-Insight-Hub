import { betterAuth } from "better-auth";
import { jwt } from "better-auth/plugins";
import { nextCookies } from "better-auth/next-js";
import { Pool } from "pg";
import { jwtPayload } from "./admin-claim";
import { env } from "./env";

/** Shared with lib/reauth-limit.ts so re-auth counters use Better Auth's own connection. */
export const authPool = new Pool({
  // Without a database nothing may be looked up elsewhere (pg would fall back to PGHOST or localhost).
  connectionString: env.AUTH_DATABASE_URL || "postgresql://off@accounts.invalid/off",
  max: 3, // per instance: a free database allows few connections and there may be many instances
  idleTimeoutMillis: 10_000,
  connectionTimeoutMillis: 10_000, // a database that sleeps when idle needs a few seconds to wake
});
// A database that goes to sleep closes idle connections. Unhandled, that error would end the process.
authPool.on("error", (e) => console.warn("auth database connection closed:", e.message));

export const auth = betterAuth({
  database: authPool,
  secret: env.BETTER_AUTH_SECRET,
  baseURL: env.BETTER_AUTH_URL,
  emailAndPassword: { enabled: true, requireEmailVerification: false, minPasswordLength: 10 },
  socialProviders: {
    ...(env.GOOGLE_CLIENT_ID && env.GOOGLE_CLIENT_SECRET
      ? { google: { clientId: env.GOOGLE_CLIENT_ID, clientSecret: env.GOOGLE_CLIENT_SECRET } } : {}),
    ...(env.GITHUB_CLIENT_ID && env.GITHUB_CLIENT_SECRET
      ? { github: { clientId: env.GITHUB_CLIENT_ID, clientSecret: env.GITHUB_CLIENT_SECRET } } : {}),
  },
  // Database storage: shared by every web instance (memory is per instance), and the account
  // re-auth limiter (lib/reauth-limit.ts) counts in the same table; no Redis client in web.
  rateLimit: { enabled: true, window: 60, max: 30, storage: "database" },
  plugins: [
    jwt({
      jwt: {
        issuer: env.BETTER_AUTH_URL,
        expirationTime: "10m",
        definePayload: ({ user }) => jwtPayload(user, env.ADMIN_USER_IDS),
      },
    }),
    nextCookies(),
  ],
});
