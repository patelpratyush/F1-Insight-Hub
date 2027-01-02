"use client";

import Link from "@/components/link";
import { useEffect } from "react";

/** One page failing shouldn't take the site with it: the header stays, and this offers another go. */
export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => console.error(error), [error]);
  return (
    <section role="alert" className="rounded-[14px] bg-carbon-800 p-6 md:p-10">
      <h1 className="condensed text-[34px] font-bold">This page didn&apos;t load</h1>
      <p className="mt-2 max-w-2xl text-[17px] text-carbon-200">Its data didn&apos;t arrive. It may only have been slow, so try again. If other pages are showing saved data, this one has no saved copy and comes back with the data service.</p>
      <div className="mt-6 flex flex-wrap gap-3">
        <button type="button" onClick={reset} className="min-h-11 rounded-lg bg-carbon-50 px-4 font-semibold text-carbon-950 hover:bg-white">Try again</button>
        <Link href="/" className="inline-flex min-h-11 items-center rounded-lg bg-carbon-700 px-4 font-semibold hover:bg-carbon-500/40">Go to the home page</Link>
      </div>
    </section>
  );
}
