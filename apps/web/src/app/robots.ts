import type { MetadataRoute } from "next";
import { env } from "@/lib/env";

/** Search engines get every page once. Addresses with choices in them (laps, seasons, filters) are endless, and each costs the server work. */
export default function robots(): MetadataRoute.Robots {
  return {
    rules: { userAgent: "*", allow: "/", disallow: ["/*?", "/api/", "/settings", "/favorites", "/fantasy", "/live/", "/unsubscribe"] },
    sitemap: new URL("/sitemap.xml", env.BETTER_AUTH_URL).href,
  };
}
