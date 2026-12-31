import { z } from "zod";

/** Without a database accounts are off and nothing is ever signed. The sign-in library still wants a secret, so it gets one nobody knows. */
const noAccounts = (url: string | undefined) => ({ BETTER_AUTH_SECRET: crypto.randomUUID() + crypto.randomUUID(), BETTER_AUTH_URL: url || "http://localhost:3000" });

const schema = z.object({
  // Paths are added to it, so it goes without the slash that addresses are often copied with.
  API_BASE_URL: z.string().url().default("http://localhost:8000").transform((url) => url.replace(/\/+$/, "")),
  BETTER_AUTH_SECRET: z.string().min(32),
  BETTER_AUTH_URL: z.string().url(),
  // Empty = no accounts: the site shows its public pages and says sign-in is unavailable.
  AUTH_DATABASE_URL: z.string().default(""),
  GOOGLE_CLIENT_ID: z.string().optional(),
  GOOGLE_CLIENT_SECRET: z.string().optional(),
  GITHUB_CLIENT_ID: z.string().optional(),
  GITHUB_CLIENT_SECRET: z.string().optional(),
  // Comma-separated Better Auth user ids whose JWTs carry role=admin (fantasy admin). Empty = no admins.
  ADMIN_USER_IDS: z.string().optional(),
  // Shared with the api: proves X-F1-Client-IP on server-side calls. Runtime-only; empty = off.
  INTERNAL_PROXY_SECRET: z.string().optional(),
});

export const readEnv = (vars: Record<string, string | undefined>) => schema.parse(vars.AUTH_DATABASE_URL ? vars : { ...vars, ...noAccounts(vars.BETTER_AUTH_URL) });

export const env = readEnv(process.env);
