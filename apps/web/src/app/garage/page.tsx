import type { Metadata } from "next";
import { Garage } from "@/components/garage/garage";
import { SavedNotice } from "@/components/saved-notice";
import { getApi, PUBLIC } from "@/lib/api";
import { gridDriver } from "@/lib/grid";
import { teamColors } from "@/lib/team-colors";

export const metadata: Metadata = {
  title: "Garage",
  description: "Walk round a Formula 1 car in 3D: what each part does, how the tyres differ and where the power unit sits.",
};

export default async function GaragePage({ searchParams }: { searchParams: Promise<{ driver?: string }> }) {
  const { driver } = await searchParams;
  // The car is worth seeing without the season's data, so a failed read only costs the team list.
  const { data } = await getApi().GET("/v1/standings/drivers", { params: { query: {} }, ...PUBLIC }).catch(() => ({ data: undefined }));
  const rows = data ?? [];
  const colors = await teamColors(rows.map((r) => r.team.ref));
  return (
    <div className="space-y-6">
      <SavedNotice />
      <Garage drivers={rows.map((r) => gridDriver(r, colors))} season={rows[0]?.season ?? null} initial={driver ?? null} />
    </div>
  );
}
