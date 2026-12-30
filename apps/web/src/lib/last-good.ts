/**
 * For prerendered pages. When the data service is down, failing the refresh makes Next keep serving the last
 * good copy of the page; rendering without data would replace that copy with an empty one. During the build
 * there is no earlier copy, and in development the reader wants to see the page, so both carry on.
 */
export function keepLastGood(down: boolean, phase = process.env.NEXT_PHASE, mode = process.env.NODE_ENV): void {
  if (down && mode === "production" && phase !== "phase-production-build") throw new Error("Race data can't be reached; keeping the last good page");
}
