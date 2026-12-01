"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export const REPLAY_SPEEDS = [0.25, 0.5, 1, 2, 4] as const;
export type ReplaySpeed = (typeof REPLAY_SPEEDS)[number];

/** A playback clock in ms, advanced by requestAnimationFrame and clamped to [0, durationMs]. */
export function useReplayClock({ durationMs, speed: initialSpeed = 1, startPaused = false }: { durationMs: number; speed?: ReplaySpeed; startPaused?: boolean }) {
  const [t, setT] = useState(0);
  const [playing, setPlaying] = useState(!startPaused && durationMs > 0);
  const [speed, setSpeed] = useState<ReplaySpeed>(initialSpeed);
  const tRef = useRef(0); // the loop reads the latest position without restarting on every frame

  const seek = useCallback(
    (ms: number) => {
      const next = Math.min(Math.max(ms, 0), durationMs);
      tRef.current = next;
      setT(next);
    },
    [durationMs],
  );

  useEffect(() => {
    if (!playing) return;
    let last: number | null = null;
    let id = 0;
    const tick = (now: number) => {
      if (last !== null) {
        const next = Math.min(durationMs, tRef.current + (now - last) * speed);
        tRef.current = next;
        setT(next);
        if (next >= durationMs) {
          setPlaying(false);
          return;
        }
      }
      last = now;
      id = requestAnimationFrame(tick);
    };
    id = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(id);
  }, [playing, speed, durationMs]);

  const play = useCallback(() => {
    if (durationMs <= 0) return;
    if (tRef.current >= durationMs) seek(0);
    setPlaying(true);
  }, [durationMs, seek]);
  const pause = useCallback(() => setPlaying(false), []);

  return { t, playing, speed, play, pause, seek, setSpeed };
}
