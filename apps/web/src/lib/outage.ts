/**
 * Whether our API wrote this answer. It always sends JSON, and errors as problem+json. Anything else comes from
 * something in front of it: a host whose service is gone, an error page, or a check that wants to see a browser.
 * Such a check is never answered or worked around; the API is left alone for a while.
 */
export function isOurs(response: Response): boolean {
  if (response.headers.has("x-vercel-mitigated")) return false;
  const type = response.headers.get("content-type") ?? "";
  return response.status >= 400 ? type.includes("application/problem+json") : !type.includes("text/html");
}

/** A 5xx, or an answer our API didn't write. Its own refusals (not signed in, not allowed, not found) are answers. */
export function isOutage(response: Response): boolean {
  return response.status >= 500 || !isOurs(response);
}
