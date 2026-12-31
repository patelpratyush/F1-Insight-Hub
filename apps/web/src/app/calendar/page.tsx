import type { Metadata } from "next";
import { SavedNotice } from "@/components/saved-notice";
import { CalendarGrid } from "@/components/calendar-grid";
import { ServiceDown } from "@/components/home/home-sections";
import { getApi, PUBLIC } from "@/lib/api";

export const metadata: Metadata = { title: "Calendar" };

export default async function CalendarPage({ searchParams }: { searchParams: Promise<{ season?: string }> }) {
  const { season } = await searchParams;
  const query = season && /^\d{4}$/.test(season) ? { season: Number(season) } : {};
  const { data } = await getApi().GET("/v1/calendar", { params: { query }, ...PUBLIC }).catch(() => ({ data: undefined }));
  const races = data ?? [];
  return (
    <section className="flex flex-col gap-6">
      <SavedNotice />
      <header>
        <h1 className="display text-5xl md:text-7xl">{races[0] ? `${races[0].season} calendar` : "Calendar"}</h1>
        <p className="mt-2 text-lg text-carbon-200">
          {races.length > 0 ? `${races.length} rounds. ` : ""}Session times are shown in your local time.
        </p>
      </header>
      {data ? <CalendarGrid races={races} now={new Date()} /> : <ServiceDown />}
    </section>
  );
}
