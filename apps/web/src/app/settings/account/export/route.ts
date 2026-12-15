import { headers } from "next/headers";
import { auth } from "@/lib/auth";
import { env } from "@/lib/env";

// Streams the api's export through, so the API JWT never reaches the browser.
export async function GET() {
  const h = await headers();
  if (!(await auth.api.getSession({ headers: h }))) return new Response("Unauthorized", { status: 401 });
  const { token } = await auth.api.getToken({ headers: h });
  const res = await fetch(`${env.API_BASE_URL}/v1/account/export`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });
  if (!res.ok || !res.body) return new Response("Export failed", { status: 502 });
  return new Response(res.body, {
    headers: {
      "Content-Type": "application/json",
      "Content-Disposition": res.headers.get("content-disposition") ?? "attachment",
      "Cache-Control": "no-store",
    },
  });
}
