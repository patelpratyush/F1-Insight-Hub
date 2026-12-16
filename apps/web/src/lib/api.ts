import { createApiClient } from "@f1/contract";
import { clientIpHeaders } from "./client-ip";
import { env } from "./env";

/** Pass the incoming request headers on per-viewer calls so the api limits the viewer, not us. */
export function getApi(token?: string, incoming?: Headers) {
  const headers = {
    ...clientIpHeaders(incoming, env.INTERNAL_PROXY_SECRET),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
  return createApiClient(env.API_BASE_URL, Object.keys(headers).length ? { headers } : {});
}

/** Public data: Next caches the response and revalidates it every 60 s. */
export const PUBLIC = { next: { revalidate: 60 } };
