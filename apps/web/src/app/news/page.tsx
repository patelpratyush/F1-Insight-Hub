import type { Metadata } from "next";
import Link from "next/link";
import { NewsCard } from "@/components/news-card";
import { getApi, PUBLIC } from "@/lib/api";

export const metadata: Metadata = { title: "News" };

type Search = Promise<{ driver?: string; team?: string; before?: string }>;

export default async function NewsPage({ searchParams }: { searchParams: Search }) {
  const { driver, team, before } = await searchParams;
  const filter = { ...(driver ? { driver } : {}), ...(team ? { team } : {}) };
  const { data } = await getApi().GET("/v1/news", {
    params: { query: { ...filter, ...(before ? { before } : {}), limit: 20 } },
    ...PUBLIC,
  });
  const items = data?.items ?? [];
  const older = data?.next_cursor ? `/news?${new URLSearchParams({ ...filter, before: data.next_cursor })}` : null;
  const active = driver ?? team;
  return (
    <section className="space-y-4">
      <header className="flex items-end justify-between">
        <h1 className="font-[var(--font-display)] text-4xl font-bold">News</h1>
        {active ? (
          <p className="text-sm text-carbon-200">
            Showing <strong>{active}</strong> · <Link href="/news" className="underline">All news</Link>
          </p>
        ) : null}
      </header>
      {items.length > 0 ? (
        <div className="space-y-3">
          {items.map((item) => <NewsCard key={item.id} item={item} />)}
        </div>
      ) : (
        <p className="text-carbon-500">No news yet{active ? " for this filter" : ""}. Check back soon.</p>
      )}
      {older ? <Link href={older} className="inline-block text-sm text-carbon-200 hover:underline">Older →</Link> : null}
    </section>
  );
}
