"use client";

import { cn } from "@f1/ui";
import { useSavedAt } from "@/lib/browser-api";

const when = (at: string) => new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(at));

export function SavedBanner({ at, from = "page" }: { at: string; from?: "page" | "browser" }) {
  return (
    <p
      role="status" data-saved-notice={from}
      // One notice is enough: the page's own wins.
      className={cn("rounded-[14px] border border-timing-yellow/40 bg-carbon-800 px-5 py-4 text-[17px] text-carbon-200", from === "browser" && "mb-6 [main:has([data-saved-notice=page])_&]:hidden")}
    >
      <strong className="text-timing-yellow">Showing saved data from <time dateTime={at}>{when(at)}</time>.</strong>{" "}
      The live data service can&apos;t be reached, so anything newer is missing.
    </p>
  );
}

/** For data the browser fetched itself. */
export function BrowserSavedBanner() {
  const at = useSavedAt();
  return at ? <SavedBanner at={at} from="browser" /> : null;
}
