import Link from "@/components/link";
import type { components } from "@f1/contract";
import { cn } from "@f1/ui";
import { formatRelativeTime, tagLabel } from "@/lib/format";

export type NewsItem = components["schemas"]["NewsItem"];

/** Feed URLs are untrusted: only http(s) may become a link. */
export function safeHttpUrl(url: string | undefined | null): string | null {
  if (!url) return null;
  try {
    const u = new URL(url);
    return u.protocol === "http:" || u.protocol === "https:" ? u.href : null;
  } catch {
    return null;
  }
}

const chip = "inline-flex min-h-11 items-center rounded-full bg-carbon-950 px-3.5 text-sm text-carbon-200 hover:text-carbon-50";

/**
 * One story; `lead` is the big first story. `photos` is off: the approved feed use is headline,
 * short excerpt and link, so turn it on only once the publishers' terms allow their images.
 */
export function NewsCard({ item, now, lead = false, photos = false }: { item: NewsItem; now?: Date; lead?: boolean; photos?: boolean }) {
  const href = safeHttpUrl(item.sources[0]?.url);
  const image = photos ? safeHttpUrl(item.image_url) : null;
  const tags = [
    ...item.tags.drivers.map((d) => ({ key: `d-${d}`, href: `/drivers/${encodeURIComponent(d)}`, label: tagLabel(d) })),
    ...item.tags.teams.map((t) => ({ key: `t-${t}`, href: `/teams/${encodeURIComponent(t)}`, label: tagLabel(t) })),
  ];
  return (
    <article className={cn("flex flex-col overflow-hidden rounded-[14px] bg-carbon-800", lead && image && "md:grid md:grid-cols-[1.4fr_1fr]")}>
      {image ? (
        // Feed images come from many hosts; next/image would need each one allow-listed.
        // eslint-disable-next-line @next/next/no-img-element
        <img src={image} alt="" width={1200} height={675} loading={lead ? "eager" : "lazy"} className="aspect-video h-auto w-full bg-carbon-950 object-cover md:h-full" />
      ) : null}
      <div className={cn("flex flex-1 flex-col gap-3 p-5", lead && "md:justify-end md:p-8")}>
        <h2 className={lead ? "display text-[34px] leading-[0.95] md:text-5xl" : "condensed text-[22px] font-bold leading-tight"}>
          {href ? (
            <a href={href} target="_blank" rel="noopener noreferrer" className="hover:underline">
              {item.title}
            </a>
          ) : (
            item.title
          )}
        </h2>
        <p className={cn("text-carbon-200", lead ? "text-[17px] leading-relaxed" : "line-clamp-3 text-[15px]")}>{item.excerpt}</p>
        <p className="mt-auto text-sm text-carbon-500">
          {item.sources.map((s) => s.name).join(", ")}, <time dateTime={item.published_at}>{formatRelativeTime(item.published_at, now)}</time>
        </p>
        {tags.length > 0 ? (
          <ul className="flex flex-wrap gap-2" aria-label="Tags">
            {tags.map((t) => (
              <li key={t.key}><Link href={t.href} className={chip}>{t.label}</Link></li>
            ))}
          </ul>
        ) : null}
      </div>
    </article>
  );
}
