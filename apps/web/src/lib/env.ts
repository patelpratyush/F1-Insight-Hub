import { z } from "zod";

const schema = z.object({
  API_BASE_URL: z.string().url().default("http://localhost:8000"),
  BETTER_AUTH_SECRET: z.string().min(32),
  BETTER_AUTH_URL: z.string().url(),
  AUTH_DATABASE_URL: z.string().min(1),
  GOOGLE_CLIENT_ID: z.string().optional(),
  GOOGLE_CLIENT_SECRET: z.string().optional(),
  GITHUB_CLIENT_ID: z.string().optional(),
  GITHUB_CLIENT_SECRET: z.string().optional(),
  // Comma-separated Better Auth user ids whose JWTs carry role=admin (fantasy admin). Empty = no admins.
  ADMIN_USER_IDS: z.string().optional(),
  // Shared with the api: proves X-F1-Client-IP on server-side calls. Runtime-only; empty = off.
  INTERNAL_PROXY_SECRET: z.string().optional(),
});

export const env = schema.parse(process.env);
