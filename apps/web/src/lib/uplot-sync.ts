/**
 * Shared cursor for one comparison. uPlot syncs its own charts via `cursor.sync.key`
 * (uPlot.sync under the hood); this also republishes the hovered sample index so
 * non-uPlot views (the track map's car marker) can follow it without React re-renders.
 */
type Listener = (index: number | null) => void;
const listeners = new Map<string, Set<Listener>>();
const last = new Map<string, number | null>();

/** Every synced chart reports the same index; only changes reach listeners. */
export function publishCursor(syncKey: string, index: number | null): void {
  if (last.get(syncKey) === index) return;
  last.set(syncKey, index);
  listeners.get(syncKey)?.forEach((fn) => fn(index));
}

/** Returns an unsubscribe function (use it as a useEffect cleanup). */
export function subscribeCursor(syncKey: string, fn: Listener): () => void {
  const set = listeners.get(syncKey) ?? new Set<Listener>();
  listeners.set(syncKey, set.add(fn));
  return () => {
    set.delete(fn);
    if (set.size === 0) { listeners.delete(syncKey); last.delete(syncKey); }
  };
}

/** uPlot cursor options: sync by the x (distance) value; series toggles stay per chart. */
export const syncedCursor = (syncKey: string) => ({ sync: { key: syncKey, setSeries: false }, drag: { x: false, y: false } });
