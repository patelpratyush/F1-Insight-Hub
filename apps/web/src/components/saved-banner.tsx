"use client";

import { cn } from "@f1/ui";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useSavedAt } from "@/lib/browser-api";
import { recheck } from "@/lib/recheck";
import { isOutage } from "@/lib/saved-data";

const day = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
const time = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "UTC" });
const when = (at: string) => `${day.format(new Date(at))}, ${time.format(new Date(at))} UTC`;

/** `part`: the page itself is live, something on it is not. */
export function SavedBanner({ at, from = "page" }: { at: string; from?: "page" | "part" }) {
  return (
    <p
      role="status" data-saved-notice={from}
      // One notice is enough: the page's own wins.
      className={cn("rounded-[14px] border border-timing-yellow/40 bg-carbon-800 px-5 py-4 text-[17px] text-carbon-200", from === "part" && "mb-6 [main:has([data-saved-notice=page])_&]:hidden")}
    >
      <strong className="text-timing-yellow">Showing saved data from <time dateTime={at}>{when(at)}</time>.</strong>{" "}
      The live data service can&apos;t be reached, so anything newer is missing. This updates by itself when it&apos;s back.
    </p>
  );
}

/** For a page the server made from saved copies: asks for a new one now and then until it isn't. */
export function SavedPageBanner({ at }: { at: string }) {
  const router = useRouter();
  useEffect(() => recheck(async () => {
    router.refresh(); // the new page decides: without saved data this notice is gone, and so is its timer
    return true;
  }), [router]);
  return <SavedBanner at={at} />;
}

/** Older than the API's own caches and ours keep anything together. */
const OLD_MS = 20 * 60_000;

async function unreachable(apiBaseUrl: string): Promise<boolean> {
  try {
    return isOutage(await fetch(`${apiBaseUrl}/v1/meta/freshness`, { signal: AbortSignal.timeout(12_000) }));
  } catch {
    return true;
  }
}

/**
 * A page out of the site's cache looks the same whether it is old because nobody came by or because the API is down.
 * So when it is old, ask once: if the API is there, get the new page; if not, say how old this one is.
 */
export function AgeCheck({ at, apiBaseUrl }: { at: string; apiBaseUrl: string }) {
  const router = useRouter();
  const [down, setDown] = useState(false);
  useEffect(() => {
    if (Date.now() - Date.parse(at) < OLD_MS) return;
    let gone = false;
    let stop: (() => void) | undefined;
    const look = async () => {
      const isDown = await unreachable(apiBaseUrl);
      if (gone) return false;
      setDown(isDown);
      if (!isDown) router.refresh();
      return isDown;
    };
    void look().then((isDown) => {
      if (isDown) stop = recheck(look);
    });
    return () => {
      gone = true;
      stop?.();
    };
  }, [at, apiBaseUrl, router]);
  return down ? <SavedBanner at={at} /> : null;
}

/** For data the browser fetched itself. */
export function BrowserSavedBanner() {
  const at = useSavedAt();
  return at ? <SavedBanner at={at} from="part" /> : null;
}
