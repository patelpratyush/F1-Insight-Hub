"use client";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { browserApi } from "@/lib/browser-api";
import { type SearchHit } from "@f1/contract";
import { CommandPalette } from "@f1/ui";

/** The search itself, loaded by CommandPaletteHost when it is first opened. Fed by `/v1/search`, debounced 150 ms. The
 *  browser calls the API directly (CORS and CSP connect-src already allow API_BASE_URL) so rate limits apply per viewer. */
export function SearchPalette({ apiBaseUrl, typed }: { apiBaseUrl: string; typed: () => string }) {
  const router = useRouter();
  const api = useMemo(() => browserApi(apiBaseUrl), [apiBaseUrl]);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[]>([]);

  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) return; // the API rejects shorter queries
    let stale = false;
    const id = setTimeout(async () => {
      const { data } = await api
        .GET("/v1/search", { params: { query: { q: q.slice(0, 64) } } })
        .catch(() => ({ data: undefined }));
      if (!stale) setHits(data ?? []);
    }, 150);
    return () => {
      stale = true;
      clearTimeout(id);
    };
  }, [api, query]);

  const shown = query.trim().length < 2 ? [] : hits;
  return (
    <CommandPalette
      defaultOpen
      typedBefore={typed}
      items={shown.map((h) => ({ id: h.id, label: h.label, hint: h.hint ?? h.kind }))}
      onQueryChange={setQuery}
      onSelect={(item) => {
        const hit = shown.find((h) => h.id === item.id);
        if (hit) router.push(hit.href);
      }}
    />
  );
}
