import Link from "@/components/link";
import type { DriverProfile, ResultRow } from "@f1/contract";
import { panel, Stat } from "./home/home-sections";

/** Driver hero: car number drawn huge in team-colour outline, name in display type, latest season's numbers. */
export function DriverHeader({ driver, team }: { driver: DriverProfile; team: ResultRow["team"] | null }) {
  const latest = driver.seasons.reduce<DriverProfile["seasons"][number] | null>((a, s) => (a && a.year >= s.year ? a : s), null);
  return (
    <header data-testid="driver-header" className={`${panel} relative flex min-h-[340px] flex-col justify-end overflow-hidden p-6 pl-8 md:min-h-[440px] md:p-10 md:pl-12`}>
      {driver.number !== null ? (
        <span aria-hidden="true" className="display pointer-events-none absolute -right-4 -top-10 select-none text-[260px] leading-none text-transparent opacity-55 [-webkit-text-stroke:2px_var(--team)] [font-stretch:50%] md:-right-6 md:-top-16 md:text-[440px] md:[-webkit-text-stroke:3px_var(--team)]">
          {driver.number}
        </span>
      ) : null}
      <span aria-hidden="true" className="absolute inset-y-0 left-0 w-2 bg-team" />
      {driver.nationality ? <p className="relative text-lg text-carbon-200">{driver.nationality}</p> : null}
      <h1 className="display relative mt-1 text-[56px] leading-[0.86] md:text-[104px]">
        <span className="block">{driver.given_name}</span> <span className="block">{driver.family_name}</span>
      </h1>
      {team ? (
        <Link href={`/teams/${team.ref}`} className="relative mb-6 mt-2 inline-flex min-h-11 items-center self-start text-lg text-carbon-200 underline-offset-4 hover:underline">
          {team.name}
        </Link>
      ) : <div className="mb-6" />}
      {latest ? (
        <dl className="relative flex flex-wrap gap-x-10 gap-y-3">
          <Stat label={`${latest.year} position`} value={`P${latest.position}`} accent />
          <Stat label="Points" value={String(latest.points)} />
          <Stat label="Wins" value={String(latest.wins)} />
        </dl>
      ) : null}
    </header>
  );
}
