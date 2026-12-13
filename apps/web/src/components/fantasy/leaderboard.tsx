import type { components } from "@f1/contract";
import { TimingTowerRow, cn } from "@f1/ui";

type Board = components["schemas"]["Leaderboard"];
type Entry = components["schemas"]["LeaderboardEntry"];

const TREND = {
  up: { glyph: "▲", label: "up", cls: "text-timing-green" },
  down: { glyph: "▼", label: "down", cls: "text-brand" },
  same: { glyph: "–", label: "no change", cls: "text-carbon-500" },
} as const;

function Row({ e, me }: { e: Entry; me: boolean }) {
  const t = TREND[e.trend];
  return (
    <div data-me={me ? "true" : undefined} className={cn("flex items-center", me && "bg-carbon-800")}>
      <span aria-label={t.label} className={cn("w-6 text-center text-xs", t.cls)}>{t.glyph}</span>
      <div className="flex-1">
        <TimingTowerRow
          position={e.rank}
          code={e.team_name}
          name={me ? `${e.user_display} (you)` : e.user_display}
          value={`${e.total} pts`}
          {...(e.last_round !== null && e.last_round !== undefined ? { delta: `last ${e.last_round}` } : {})}
        />
      </div>
    </div>
  );
}

const isMe = (e: Entry, me: Entry | null | undefined) => !!me && me.rank === e.rank && me.team_name === e.team_name;

/** Timing-tower leaderboard; the signed-in user's row is highlighted and pinned below when off-page. */
export function Leaderboard({ board }: { board: Board }) {
  if (board.entries.length === 0) return <p className="text-carbon-200">No scores yet</p>;
  const onPage = board.entries.some((e) => isMe(e, board.me));
  return (
    <div className="space-y-3">
      <div role="table" aria-label="Leaderboard" className="rounded-[var(--radius-card)] border border-carbon-700">
        {board.entries.map((e) => <Row key={`${e.rank}-${e.team_name}`} e={e} me={isMe(e, board.me)} />)}
      </div>
      {board.me && !onPage ? (
        <div className="space-y-1">
          <p className="text-sm text-carbon-200">Your position</p>
          <div role="table" aria-label="Your position" className="rounded-[var(--radius-card)] border border-carbon-700">
            <Row e={board.me} me />
          </div>
        </div>
      ) : null}
    </div>
  );
}
