"use client";
import { useEffect, useState, type ComponentType } from "react";

type Search = ComponentType<{ apiBaseUrl: string; typed: () => string }>;

/**
 * Waits for Cmd/Ctrl+K. Only then is the search loaded: it is a tenth of a page's code, and few visitors open it.
 * Loading begins when Cmd or Ctrl goes down, and what is typed before it is there isn't lost.
 */
export function CommandPaletteHost({ apiBaseUrl }: { apiBaseUrl: string }) {
  const [search, setSearch] = useState<{ View: Search; typed: () => string } | null>(null);
  useEffect(() => {
    if (search) return; // from here on it listens itself
    let asked = false;
    let typed = "";
    const load = () => import("./search-palette");
    const onKey = (e: KeyboardEvent) => {
      const command = e.metaKey || e.ctrlKey;
      if (e.key === "Control" || e.key === "Meta") return void load().catch(() => undefined);
      if (command && e.key.toLowerCase() === "k") {
        e.preventDefault();
        asked = true;
        load().then((m) => { if (asked) setSearch({ View: m.SearchPalette, typed: () => typed }); }).catch(() => { asked = false; }); // the next press tries again
      } else if (asked && e.key === "Escape") {
        [asked, typed] = [false, ""];
      } else if (asked && !command && !e.altKey && e.key.length === 1) {
        e.preventDefault();
        typed += e.key;
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [search]);
  return search ? <search.View apiBaseUrl={apiBaseUrl} typed={search.typed} /> : null;
}
