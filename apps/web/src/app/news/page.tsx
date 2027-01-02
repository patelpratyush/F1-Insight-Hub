import type { Metadata } from "next";
import Link from "@/components/link";
import { NeedsLiveService } from "@/components/live-only";
import { SavedNotice } from "@/components/saved-notice";
import { NewsCard } from "@/components/news-card";
import { getApi, PUBLIC } from "@/lib/api";
import { tagLabel } from "@/lib/format";

export const metadata: Metadata = { title: "News" };

type Search = Promise<{ driver?: string; team?: string; before?: string }>;

export default async function NewsPage({ searchParams }: { searchParams: Search }) {
  const { driver, team, before } = await searchParams;
  const filter = { ...(driver ? { driver } : {}), ...(team ? { team } : {}) };
  const { data } = await getApi().GET("/v1/news", {
    params: { query: { ...filter, ...(before ? { before } : {}), limit: 20 } },
    ...PUBLIC,
  }).catch(() => ({ data: undefined }));
  const items = data?.items ?? [];
  const older = data?.next_cursor ? `/news?${new URLSearchParams({ ...filter, before: data.next_cursor })}` : null;
  const active = driver ?? team;
  const [lead, ...rest] = items;
  return (
    <section className="space-y-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <h1 className="display text-5xl md:text-7xl">News</h1>
        {active ? (
          <p className="flex items-center gap-4 text-[15px] text-carbon-200">
            <span>Showing <strong className="text-carbon-50">{tagLabel(active)}</strong></span>
            <Link href="/news" className="inline-flex min-h-11 items-center underline underline-offset-4 hover:text-carbon-50">All news</Link>
          </p>
        ) : null}
      </header>
      <SavedNotice />
      {lead ? (
        <>
          <NewsCard item={lead} lead />
          {rest.length > 0 ? (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {rest.map((item) => <NewsCard key={item.id} item={item} />)}
            </div>
          ) : null}
        </>
      ) : !data ? (
        <NeedsLiveService what="News" why="Headlines come from the publishers' feeds as they appear, and we don't keep copies." />
      ) : (
        <p className="rounded-[14px] bg-carbon-800 p-6 text-carbon-200">No news yet{active ? " for this filter" : ""}. New stories are collected through the day.</p>
      )}
      {older ? (
        <Link href={older} className="inline-flex min-h-11 items-center rounded-lg bg-carbon-800 px-5 font-semibold text-carbon-50 hover:bg-carbon-700">
          Older stories
        </Link>
      ) : null}
    </section>
  );
}
