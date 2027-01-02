import { useEffect, useEffectEvent, useSyncExternalStore } from "react";

/**
 * When the saved copies now on show were taken, and how often the API has come back during this visit. Apart from
 * browser-api.ts because every page shows the notice, and most load nothing in the browser.
 */
let state: { savedAt: string | null; returns: number } = { savedAt: null, returns: 0 };
const listeners = new Set<() => void>();

export const savedState = () => state;

export function setSavedState(next: Partial<typeof state>) {
  state = { ...state, ...next };
  listeners.forEach((f) => f());
}

const subscribe = (f: () => void) => {
  listeners.add(f);
  return () => void listeners.delete(f);
};

/** When the data the browser last had to take from the saved copies was taken, or null. */
export const useSavedAt = () => useSyncExternalStore(subscribe, () => state.savedAt, () => null);

/** Runs `reload` when the API answers again after an outage. */
export function useApiReturned(reload: () => void) {
  const returns = useSyncExternalStore(subscribe, () => state.returns, () => 0);
  const run = useEffectEvent(reload);
  useEffect(() => {
    if (returns > 0) run();
  }, [returns]);
}
