/** Client IP for limiting: first x-forwarded-for entry (set by Vercel's edge), else x-real-ip. */
export function clientIp(h: Headers): string {
  return h.get("x-forwarded-for")?.split(",")[0]?.trim() || h.get("x-real-ip")?.trim() || "unknown";
}

/**
 * Headers that let the api rate-limit the real viewer instead of this server's shared IP.
 * The secret proves to the api that the claimed IP came from us; server-only, never sent to browsers.
 */
export function clientIpHeaders(incoming: Headers | undefined, secret: string | undefined): Record<string, string> {
  if (!secret || !incoming) return {};
  const ip = clientIp(incoming);
  return ip === "unknown" ? {} : { "X-F1-Client-IP": ip, "X-F1-Proxy-Secret": secret };
}
