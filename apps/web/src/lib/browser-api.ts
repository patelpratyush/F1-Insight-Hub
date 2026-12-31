import { createApiClient } from "@f1/contract";
import { useSyncExternalStore } from "react";
import { createBreaker, withSavedData } from "./saved-data";

const breaker = createBreaker();
let savedAt: string | null = null;
const listeners = new Set<() => void>();

const readSaved = async (name: string) => {
  const r = await fetch(`/saved/${name}`);
  return r.ok ? r.text() : null;
};

function note(at: string) {
  if (savedAt === at) return;
  savedAt = at;
  listeners.forEach((f) => f());
}

/** The API as components in the browser use it: public reads fall back to the copies that ship with the site. */
export function browserApi(baseUrl: string) {
  // Longer than on the server: a free host that slept needs several seconds, and the page is already up.
  return createApiClient(baseUrl, { fetch: withSavedData(baseUrl, breaker, { read: readSaved, timeoutMs: 12_000, onSaved: note }) });
}

/** Whether the API was found to be down in the last half minute. */
export const apiIsResting = () => breaker.open(Date.now());

const subscribe = (f: () => void) => {
  listeners.add(f);
  return () => void listeners.delete(f);
};

/** When the data the browser last had to take from the saved copies was taken, or null. */
export const useSavedAt = () => useSyncExternalStore(subscribe, () => savedAt, () => null);
