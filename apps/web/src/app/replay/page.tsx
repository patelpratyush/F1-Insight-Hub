import type { Metadata } from "next";
import { SavedNotice } from "@/components/saved-notice";
import { FIRST_TELEMETRY_SEASON, SessionPicker, TelemetryUnavailable } from "@/components/telemetry/session-picker";
import { getApi, PUBLIC } from "@/lib/api";

export const metadata: Metadata = { title: "Lap replay" };

export default async function ReplayIndexPage({ searchParams }: { searchParams: Promise<{ season?: string }> }) {
  const thisYear = new Date().getUTCFullYear();
  const raw = Number((await searchParams).season);
  const season = raw >= FIRST_TELEMETRY_SEASON && raw <= thisYear ? raw : thisYear;
  const seasons = Array.from({ length: thisYear - FIRST_TELEMETRY_SEASON + 1 }, (_, i) => thisYear - i);
  const { data, response } = await getApi().GET("/v1/telemetry/sessions", { params: { query: { season } }, ...PUBLIC }).catch(() => ({ data: undefined, response: null }));
  return (
    <section className="space-y-8">
      <SavedNotice />
      <header className="space-y-3">
        <h1 className="display text-5xl md:text-7xl">Lap replay</h1>
        <p className="max-w-2xl text-lg text-carbon-200">Watch real laps again on their own circuit, in 3D or on a map. Pick a session to start with its two quickest laps.</p>
        <p className="text-[15px] text-carbon-500">Telemetry is available from {FIRST_TELEMETRY_SEASON} onwards.</p>
      </header>
      {response?.status === 503 ? (
        <TelemetryUnavailable title="Telemetry isn't enabled yet" detail="Lap telemetry will appear here once processing is switched on." />
      ) : data ? (
        <SessionPicker sessions={data} season={season} seasons={seasons} opens="replay" />
      ) : (
        <TelemetryUnavailable title="Sessions unavailable" detail="The service behind race data isn't answering right now. Nothing is lost: try again shortly." />
      )}
    </section>
  );
}
