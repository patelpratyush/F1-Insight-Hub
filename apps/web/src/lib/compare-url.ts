/** A lap in a session: Jolpica driver ref + lap number, written `max_verstappen:12` in URLs. */
export interface LapRef {
  driver: string;
  lap: number;
}
export interface Selection {
  a: LapRef | null;
  b: LapRef | null;
}

// Same rule as the api's LAP_REF, so a URL the web accepts is never a 422.
const LAP_REF = /^([a-z0-9_]{2,40}):([1-9][0-9]{0,2})$/;

function parseRef(raw: string | null): LapRef | null {
  const m = raw ? LAP_REF.exec(raw) : null;
  return m ? { driver: m[1]!, lap: Number(m[2]) } : null;
}

export const formatRef = (r: LapRef) => `${r.driver}:${r.lap}`;
export const sameLap = (x: LapRef | null, y: LapRef | null) => !!x && !!y && x.driver === y.driver && x.lap === y.lap;

export function parseCompare(search: URLSearchParams): Selection {
  return { a: parseRef(search.get("a")), b: parseRef(search.get("b")) };
}

/** Query string (no leading `?`). Refs only contain `[a-z0-9_:]`, so no escaping is needed. */
export function buildCompare(a: LapRef | null, b: LapRef | null): string {
  return [a && `a=${formatRef(a)}`, b && `b=${formatRef(b)}`].filter(Boolean).join("&");
}

/** Clicking a lap: deselect it if chosen, else fill the empty side (a first), else replace b. */
export function nextSelection(cur: Selection, ref: LapRef): Selection {
  if (sameLap(cur.a, ref)) return { ...cur, a: null };
  if (sameLap(cur.b, ref)) return { ...cur, b: null };
  if (!cur.a) return { ...cur, a: ref };
  return { ...cur, b: ref };
}
