import type { Metadata } from "next";
import Link from "@/components/link";

export const metadata: Metadata = { title: "Page not found" };

/** For an address that leads nowhere: a race, driver or lap that doesn't exist, or a mistyped link. */
export default function NotFound() {
  return (
    <section className="rounded-[14px] bg-carbon-800 p-6 md:p-10">
      <h1 className="display text-5xl md:text-7xl">Page not found</h1>
      <p className="mt-4 max-w-2xl text-[17px] leading-relaxed text-carbon-200">There is nothing at this address. The link may be mistyped, or the race, driver or team isn&apos;t in our data.</p>
      <div className="mt-6 flex flex-wrap gap-3">
        <Link href="/" className="inline-flex min-h-11 items-center rounded-lg bg-carbon-50 px-4 font-semibold text-carbon-950 hover:bg-white">Go to the home page</Link>
        <Link href="/calendar" className="inline-flex min-h-11 items-center rounded-lg bg-carbon-700 px-4 font-semibold hover:bg-carbon-500/40">See the calendar</Link>
      </div>
    </section>
  );
}
