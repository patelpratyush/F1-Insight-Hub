const clampPos = (p: number, gridSize: number) => Math.min(gridSize, Math.max(1, Number.isFinite(p) ? p : 1));

/** Expected finishing position with a bar over P1..P{gridSize} showing the 95% interval. */
export function PositionRange({ expected, ci, gridSize }: { expected: number; ci: [number, number]; gridSize: number }) {
  const size = Math.max(1, gridSize);
  const lo = Math.round(clampPos(ci[0], size));
  const hi = Math.round(clampPos(Math.max(ci[0], ci[1]), size));
  const exp = clampPos(expected, size);
  // Each position gets an equal slot; a single-slot grid fills the whole track.
  const slot = 100 / size;
  const left = (lo - 1) * slot;
  const width = (hi - lo + 1) * slot;
  return (
    <span role="img" aria-label={`Expected P${exp.toFixed(1)}, 95% range P${lo} to P${hi}`} className="flex items-center gap-2">
      <span aria-hidden className="condensed w-12 text-right text-lg">P{exp.toFixed(1)}</span>
      <span aria-hidden className="relative h-2 w-28 rounded bg-carbon-950">
        <span data-testid="range-bar" className="absolute inset-y-0 rounded opacity-60" style={{ left: `${left}%`, width: `${width}%`, background: "var(--team)" }} />
        <span className="absolute inset-y-[-2px] w-0.5 bg-carbon-50" style={{ left: `${(exp - 0.5) * slot}%` }} />
      </span>
      <span aria-hidden className="condensed whitespace-nowrap text-sm text-carbon-500">P{lo}–P{hi}</span>
    </span>
  );
}
