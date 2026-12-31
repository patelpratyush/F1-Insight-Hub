"use client";

import { useCallback, useEffect, useMemo, useSyncExternalStore } from "react";
import { REPLAY_SPEEDS, ReplayClock, type ReplaySpeed } from "@/lib/replay-clock";

export { REPLAY_SPEEDS, type ReplaySpeed };

/** Play state, speed and loop. Re-renders when those change, never per frame. */
export const useClockStatus = (clock: ReplayClock) => useSyncExternalStore(clock.subscribe, clock.getStatus, clock.getStatus);

/** The position in ms. Re-renders every frame: only for small leaves that must show it through React. */
export function useClockTime(clock: ReplayClock): number {
  const subscribe = useCallback((fn: () => void) => clock.subscribeFrame(fn), [clock]);
  return useSyncExternalStore(subscribe, () => clock.t, () => clock.t);
}

/** Makes the page's clock, starts it unless asked not to, and stops it on unmount. */
export function useClock({ durationMs, speed = 1, startPaused = false }: { durationMs: number; speed?: ReplaySpeed; startPaused?: boolean }): ReplayClock {
  const clock = useMemo(() => new ReplayClock(durationMs, speed), [durationMs, speed]);
  useEffect(() => {
    if (!startPaused) clock.play();
    return clock.pause;
    // Only the first value of startPaused matters: a later change must not start or stop a replay in use.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clock]);
  return clock;
}

/** The clock flattened into one object, for components that re-render with it. */
export function useReplayClock(options: { durationMs: number; speed?: ReplaySpeed; startPaused?: boolean }) {
  const clock = useClock(options);
  const { playing, speed } = useClockStatus(clock);
  const t = useClockTime(clock);
  return { t, playing, speed, play: clock.play, pause: clock.pause, seek: clock.seek, setSpeed: clock.setSpeed };
}
