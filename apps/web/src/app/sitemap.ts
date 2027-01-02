import type { MetadataRoute } from "next";
import { getApi, PUBLIC } from "@/lib/api";
import { env } from "@/lib/env";

export const revalidate = 86400;

const PAGES = ["/", "/calendar", "/standings", "/telemetry", "/replay", "/predictions", "/strategy", "/garage", "/news", "/methodology", "/about"];

/** The fixed pages, and those of every race there is. */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const now = new Date().getUTCFullYear();
  const seasons = await Promise.all([now, now - 1, now - 2].map((season) =>
    getApi().GET("/v1/calendar", { params: { query: { season } }, ...PUBLIC }).catch(() => ({ data: undefined }))));
  const today = new Date().toISOString().slice(0, 10);
  const raced = seasons.flatMap((s) => s.data ?? []).filter((r) => r.race_date <= today);
  const races = raced.flatMap((r) => [`/races/${r.season}/${r.round}`, `/predictions/${r.season}/${r.round}`]);
  return [...PAGES, ...races].map((path) => ({ url: new URL(path, env.BETTER_AUTH_URL).href }));
}
