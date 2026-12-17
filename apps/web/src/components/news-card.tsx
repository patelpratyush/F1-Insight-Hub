import Link from "next/link";
import type { components } from "@f1/contract";
import { formatRelativeTime } from "@/lib/format";

export type NewsItem = components["schemas"]["NewsItem"];

/** Feed URLs are untrusted: only http(s) may become a link. */
export function safeHttpUrl(url: string | undefined): string | null {
  if (!url) return null;
  try {
    const u = new URL(url);
    return u.protocol === "http:" || u.protocol === "https:" ? u.href : null;
  } catch {
    return null;
  }
}

const chip = "rounded bg-carbon-800 px-2 py-0.5 text-xs text-carbon-200 hover:text-white";

export function NewsCard({ item, now }: { item: NewsItem; now?: Date }) {
  const href = safeHttpUrl(item.sources[0]?.url);
  return (
    <article className="space-y-2 rounded-lg border border-carbon-800 p-4">
      <h2 className="text-lg font-semibold">
        {href ? (
          <a href={href} target="_blank" rel="noopener noreferrer" className="hover:underline">
            {item.title}
          </a>
        ) : (
          item.title
        )}
      </h2>
      <p className="text-sm text-carbon-200">{item.excerpt}</p>
      <p className="text-xs text-carbon-500">
        {item.sources.map((s) => s.name).join(" · ")} · <time dateTime={item.published_at}>{formatRelativeTime(item.published_at, now)}</time>
      </p>
      {item.tags.drivers.length + item.tags.teams.length > 0 ? (
        <ul className="flex flex-wrap gap-2" aria-label="Tags">
          {item.tags.drivers.map((d) => (
            <li key={`d-${d}`}><Link href={`/drivers/${encodeURIComponent(d)}`} className={chip}>{d}</Link></li>
          ))}
          {item.tags.teams.map((t) => (
            <li key={`t-${t}`}><Link href={`/teams/${encodeURIComponent(t)}`} className={chip}>{t}</Link></li>
          ))}
        </ul>
      ) : null}
    </article>
  );
}
