"use client";

import { useEffect, useState } from "react";

/** Server clock minus client clock, from the API response's Date header (0 if unknown). */
export function skewOffsetMs(serverDate: string | null, clientNowMs: number): number {
  const server = serverDate ? Date.parse(serverDate) : NaN;
  return Number.isNaN(server) ? 0 : server - clientNowMs;
}

export function remainingMs(locksAt: string, serverNowMs: number): number {
  return Math.max(0, Date.parse(locksAt) - serverNowMs);
}

function format(ms: number): string {
  const m = Math.floor(ms / 60_000);
  const d = Math.floor(m / 1440);
  const h = Math.floor((m % 1440) / 60);
  const pad = (n: number) => String(n).padStart(2, "0");
  return d > 0 ? `${d}d ${pad(h)}h ${pad(m % 60)}m` : `${pad(h)}h ${pad(m % 60)}m ${pad(Math.floor(ms / 1000) % 60)}s`;
}

/** Counts down to the lock using the server's clock; the server still enforces the lock. */
export function LockCountdown({ locksAt, serverDate }: { locksAt: string | null; serverDate: string | null }) {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    const offset = skewOffsetMs(serverDate, Date.now());
    const tick = () => setNow(Date.now() + offset);
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, [serverDate]);
  if (!locksAt || now === null) return null;
  const left = remainingMs(locksAt, now);
  return (
    <p className="text-sm text-carbon-200">
      {left > 0 ? <>Picks lock in <span className="tabular-nums">{format(left)}</span></> : "Picks are locked"}
    </p>
  );
}
