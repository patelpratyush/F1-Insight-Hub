import Link from "@/components/link";
import type { components } from "@f1/contract";
import { formatRelativeTime } from "@/lib/format";
import { barWidth, type DriverStanding, NEUTRAL, type TowerRow } from "@/lib/home";
import { safeHttpUrl } from "../news-card";
import { teamStyle } from "../team-theme";

type ConstructorStanding = components["schemas"]["ConstructorStandingOut"];
type NewsItem = components["schemas"]["NewsItem"];

export const panel = "rounded-[14px] bg-carbon-800";
export const h2 = "condensed text-[26px] font-bold leading-tight";
const moreLink = "text-[15px] text-carbon-200 underline underline-offset-4 hover:text-carbon-50";

/** The season's story in one block: the champion (or leader), their number drawn huge in team colour. */
export function ChampionHero({ leader, gap, rival, standing, color }: {
  leader: DriverStanding; gap: number; rival: string | null; color: string;
  /** "unknown": the season may be over, but the last result isn't confirmed. */
  standing: "champion" | "leading" | "unknown";
}) {
  const style = teamStyle(color);
  return (
    <div style={style} className={`${panel} relative flex min-h-[480px] flex-col justify-end overflow-hidden p-6 pl-8 md:min-h-[600px] md:p-10 md:pl-12`}>
      <span aria-hidden="true" className="display pointer-events-none absolute -right-4 -top-10 select-none text-[300px] leading-none text-transparent opacity-55 [-webkit-text-stroke:2px_var(--team)] [font-stretch:50%] md:-right-6 md:-top-16 md:text-[520px] md:[-webkit-text-stroke:3px_var(--team)]">
        {leader.driver.number ?? ""}
      </span>
      <span aria-hidden="true" className="absolute inset-y-0 left-0 w-2 bg-team" />
      <Link href={`/garage?driver=${leader.driver.ref}`} className="group absolute inset-x-0 top-0 block" aria-label={`See a car in ${leader.team.name} colours in the garage`}>
        <CarStill team={leader.team.ref} className="ml-auto mr-1 mt-3 w-[88%] transition-transform duration-300 group-hover:-translate-x-1 motion-reduce:transition-none md:mr-3 md:mt-6 md:w-[84%]" />
      </Link>
      <p className="relative text-lg text-carbon-200">{{ champion: `${leader.season} world champion`, leading: `Leading the ${leader.season} championship`, unknown: `First in the ${leader.season} standings` }[standing]}</p>
      <h1 className="display relative mt-1 text-[64px] leading-[0.86] md:text-[112px]">
        <Link href={`/drivers/${leader.driver.ref}`} className="hover:underline">
          {leader.driver.given_name}<br />{leader.driver.family_name}
        </Link>
      </h1>
      <p className="relative mb-6 mt-3 text-lg text-carbon-200">{leader.team.name}</p>
      <dl className="relative flex flex-wrap gap-x-10 gap-y-3">
        <Stat label="Points" value={String(leader.points)} />
        <Stat label="Wins" value={String(leader.wins)} />
        {rival ? <Stat label={`Ahead of ${rival}`} value={`+${gap}`} accent /> : null}
      </dl>
    </div>
  );
}

export function Stat({ label, value, accent }: { label: string; value: string; accent?: boolean }) {
  return (
    <div>
      <dt className="text-[15px] text-carbon-200">{label}</dt>
      <dd className={`condensed text-[40px] font-bold leading-none md:text-[56px] ${accent ? "text-team" : ""}`}>{value}</dd>
    </div>
  );
}

/** Teams with a rendered still in public/images/car (see tools/car/README.md). Anyone else gets the plain car. */
const STILLS = new Set(["mclaren", "red_bull", "ferrari", "mercedes", "aston_martin", "alpine", "williams", "rb", "sauber", "haas", "audi", "cadillac"]);

/** A picture of the garage's car in a team's colours: the 3D look without the download. Lazy, or every page that prefetches Home would fetch it too. */
export function CarStill({ team, className }: { team: string | null; className?: string }) {
  const file = `/images/car/${team && STILLS.has(team) ? team : "generic"}`;
  return (
    // eslint-disable-next-line @next/next/no-img-element -- already sized and compressed; a resize step would only add a request
    <img
      src={`${file}.webp`} srcSet={`${file}-560.webp 560w, ${file}.webp 884w`} sizes="(max-width: 767px) 84vw, 560px"
      alt="" width={884} height={342} decoding="async"
      loading="lazy" className={`h-auto ${className ?? ""}`}
    />
  );
}

export interface Featured {
  season: number;
  round: number;
  race: string;
  /** Session type with lap telemetry, when there is one. */
  session: string | null;
}

/** The ways in to the 3D views, each leading to a real race rather than a demo. */
export function Explore({ latest, team }: { latest: Featured | null; team: string | null }) {
  const at = latest ? `${latest.season}/${latest.round}` : "";
  const items = [
    {
      href: latest?.session ? `/replay/${at}?session=${latest.session}` : "/replay", title: "Replay a lap",
      text: latest?.session ? `Ride with the quickest laps from the ${latest.race}, in 3D or on the map.` : "Ride with real laps in 3D or on the map.",
    },
    { href: latest ? `/predictions/${at}` : "/predictions", title: "Prediction against result", text: latest ? `What the model expected at the ${latest.race}, and why, car by car on the grid.` : "What the model expects, and why, car by car on the grid." },
    { href: "/telemetry", title: "Compare two laps", text: "Speed, throttle, brakes and gears side by side, corner by corner." },
    { href: "/strategy", title: "Plan a race", text: "Choose the tyres and the stops, then watch the race unfold lap by lap." },
  ];
  return (
    <section aria-labelledby="explore" className="grid gap-6 md:gap-8 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <Link href="/garage" className={`${panel} group flex flex-col justify-between overflow-hidden p-6 hover:bg-carbon-900`}>
        <span>
          <span id="explore" className={`${h2} block`}>Walk round the car</span>
          <span className="mt-1 block text-[17px] text-carbon-200">Open the garage to turn it, take it apart and see what each piece does.</span>
        </span>
        <CarStill team={team} className="mt-4 w-full transition-transform duration-300 group-hover:-translate-x-1 motion-reduce:transition-none" />
      </Link>
      <ul className="grid gap-px overflow-hidden rounded-[14px] bg-carbon-950 sm:grid-cols-2">
        {items.map((i) => (
          <li key={i.title} className="flex">
            <Link href={i.href} className="flex w-full flex-col gap-1.5 bg-carbon-800 p-6 hover:bg-carbon-900">
              <span className={h2}>{i.title}</span>
              <span className="text-[17px] leading-relaxed text-carbon-200">{i.text}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Shown when nothing could be read at all, so an outage never looks like an empty season. */
export function ServiceDown() {
  return (
    <div role="status" className={`${panel} border-l-4 border-l-timing-yellow p-6`}>
      <h2 className={h2}>Race data can&apos;t be reached right now</h2>
      <p className="mt-1 max-w-2xl text-[17px] leading-relaxed text-carbon-200">
        The service behind the standings, calendar and predictions isn&apos;t answering. Nothing is lost, and this page fills in again once it&apos;s back. The garage works without it.
      </p>
    </div>
  );
}

/** Standings as a race timing tower: position, team stripe, driver code, gap to the leader. */
export function TimingTower({ rows, title, total }: { rows: TowerRow[]; title: string; total: number }) {
  return (
    <div className={`${panel} flex flex-col pb-3 pt-6`}>
      <div className="flex items-baseline justify-between px-6 pb-3.5">
        <h2 className={h2}>{title}</h2>
        <Link href="/standings" className={moreLink}>All {total} drivers</Link>
      </div>
      <ol className="tabular-nums">
        {rows.map((r) => (
          <li key={r.ref} className="border-t border-carbon-950/60">
            <Link href={`/drivers/${r.ref}`} className="grid h-11 grid-cols-[28px_6px_56px_1fr_auto] items-center gap-3 px-6 hover:bg-carbon-950/50">
              <span className="condensed text-right text-[22px] font-bold text-carbon-500">{r.pos}</span>
              <span aria-hidden="true" className="h-[26px] w-1.5 rounded-sm" style={{ background: r.color }} />
              <span className="condensed text-2xl font-extrabold tracking-wide" title={r.name}>{r.code}</span>
              <span className="truncate text-[15px] text-carbon-200">
                <span className="sr-only">{r.name}, </span>{r.team}
              </span>
              <span className={`condensed text-right text-[22px] font-semibold ${r.pos === 1 ? "text-carbon-50" : "text-carbon-200"}`}>{r.gap}</span>
            </Link>
          </li>
        ))}
      </ol>
    </div>
  );
}

export function ConstructorBars({ rows, colors }: { rows: ConstructorStanding[]; colors: Record<string, string> }) {
  const lead = rows[0]?.points ?? 0;
  return (
    <div className={`${panel} flex flex-col gap-4 p-6`}>
      <h2 className={h2}>Constructors</h2>
      {rows.map((t) => (
        <Link key={t.team.ref} href={`/teams/${t.team.ref}`} className="flex min-h-11 flex-col justify-center gap-1.5 hover:text-white">
          <span className="flex justify-between text-base">
            <span className="font-semibold">{t.team.name}</span>
            <span className="tabular-nums text-carbon-200">{t.points} pts</span>
          </span>
          <span aria-hidden="true" className="h-2.5 rounded-full bg-carbon-950">
            <span className="block h-2.5 rounded-full" style={{ width: barWidth(t.points, lead), background: colors[t.team.ref] ?? NEUTRAL }} />
          </span>
        </Link>
      ))}
    </div>
  );
}

export function OffSeason({ stats, season }: { stats: { racesRun: number; winners: number; sprints: number }; season: number }) {
  return (
    <div className={`${panel} flex flex-col gap-3.5 p-6`}>
      <h2 className={h2}>Off-season</h2>
      <p className="text-[17px] leading-relaxed text-carbon-200">
        The {season + 1} calendar starts counting down here as soon as it is published.
      </p>
      <dl className="mt-auto grid grid-cols-3 gap-2 text-center">
        {([["races run", stats.racesRun], ["winners", stats.winners], ["sprints", stats.sprints]] as const).map(([k, v]) => (
          <div key={k} className="flex flex-col-reverse rounded-lg bg-carbon-950 px-1 py-3">
            <dt className="text-sm text-carbon-200">{k}</dt>
            <dd className="condensed text-[34px] font-bold leading-tight">{v}</dd>
          </div>
        ))}
      </dl>
      <Link href="/telemetry" className="rounded-lg bg-brand px-4 py-3 text-center font-bold text-carbon-50 hover:brightness-110">
        Explore {season} telemetry
      </Link>
    </div>
  );
}

export function LatestNews({ items, now }: { items: NewsItem[]; now: Date }) {
  return (
    <div className={`${panel} flex flex-col gap-1 p-6`}>
      <div className="flex items-baseline justify-between pb-2">
        <h2 className={h2}>Latest news</h2>
        <Link href="/news" className={moreLink}>All news</Link>
      </div>
      {items.length === 0 ? <p className="text-carbon-200">No stories yet. New stories are checked every 10 minutes.</p> : null}
      {items.map((n) => {
        const href = safeHttpUrl(n.sources[0]?.url);
        const meta = `${n.sources[0]?.name ?? "Unknown source"}, ${formatRelativeTime(n.published_at, now)}`;
        const body = (
          <>
            <span className="block text-base font-semibold leading-snug">{n.title}</span>
            <span className="mt-1 block text-sm text-carbon-500">{meta}</span>
          </>
        );
        return (
          <div key={n.id} className="border-t border-carbon-950/60 py-2.5">
            {href ? <a href={href} target="_blank" rel="noopener noreferrer" className="block hover:underline">{body}</a> : body}
          </div>
        );
      })}
    </div>
  );
}
