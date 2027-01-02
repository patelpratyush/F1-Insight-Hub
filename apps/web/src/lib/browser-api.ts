import { createApiClient } from "@f1/contract";
import { recheck } from "./recheck";
import { createBreaker, createMemory, isOutage, SAVED_AT, withSavedData } from "./saved-data";
import { savedState, setSavedState } from "./saved-state";

let breaker = createBreaker();
let memory = createMemory();
let stop: (() => void) | null = null;

const readSaved = async (name: string) => {
  const r = await fetch(`/saved/${name}`);
  return r.ok ? r.text() : null;
};

/** The API as components in the browser use it: public reads fall back to the last good answer or the copies that ship with the site. */
export function browserApi(baseUrl: string) {
  /** Asks again for what couldn't be had, until the API answers; then components load their data anew. */
  const watch = (url: string) => {
    stop ??= recheck(async () => {
      const r = await get(new Request(url));
      if (r.headers.has(SAVED_AT) || isOutage(r) || r.status === 429) return true;
      stop = null;
      setSavedState({ savedAt: null, returns: savedState().returns + 1 });
      return false;
    }, () => { stop = null; });
  };
  const get = withSavedData(baseUrl, breaker, {
    read: readSaved,
    memory,
    timeoutMs: 12_000, // longer than on the server: a free host that slept needs several seconds, and the page is already up
    onSaved: (at, url) => {
      // With copies of different ages on the page, the oldest is the honest one to name.
      const shown = savedState().savedAt;
      if (!shown || at < shown) setSavedState({ savedAt: at });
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
  setSavedState({ savedAt: null, returns: 0 });
}
