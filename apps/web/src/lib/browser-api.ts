import { createApiClient } from "@f1/contract";
import { useEffect, useEffectEvent, useSyncExternalStore } from "react";
import { recheck } from "./recheck";
import { createBreaker, createMemory, isOutage, SAVED_AT, withSavedData } from "./saved-data";

let breaker = createBreaker();
let memory = createMemory();
/** When the saved copies now on show were taken, and how often the API has come back during this visit. */
let state: { savedAt: string | null; returns: number } = { savedAt: null, returns: 0 };
const listeners = new Set<() => void>();
let stop: (() => void) | null = null;

const readSaved = async (name: string) => {
  const r = await fetch(`/saved/${name}`);
  return r.ok ? r.text() : null;
};

function set(next: Partial<typeof state>) {
  state = { ...state, ...next };
  listeners.forEach((f) => f());
}

/** The API as components in the browser use it: public reads fall back to the last good answer or the copies that ship with the site. */
export function browserApi(baseUrl: string) {
  /** Asks again for what couldn't be had, until the API answers; then components load their data anew. */
  const watch = (url: string) => {
    stop ??= recheck(async () => {
      const r = await get(new Request(url));
      if (r.headers.has(SAVED_AT) || isOutage(r) || r.status === 429) return true;
      stop = null;
      set({ savedAt: null, returns: state.returns + 1 });
      return false;
    }, () => { stop = null; });
  };
  const get = withSavedData(baseUrl, breaker, {
    read: readSaved,
    memory,
    timeoutMs: 12_000, // longer than on the server: a free host that slept needs several seconds, and the page is already up
    onSaved: (at, url) => {
      // With copies of different ages on the page, the oldest is the honest one to name.
      if (!state.savedAt || at < state.savedAt) set({ savedAt: at });
      watch(url);
    },
    onMissing: watch,
  });
  return createApiClient(baseUrl, { fetch: get });
}

/** For tests: as if the page had just been opened. */
export function forgetAnswers() {
  stop?.();
  stop = null;
  [breaker, memory] = [createBreaker(), createMemory()];
  set({ savedAt: null, returns: 0 });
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
