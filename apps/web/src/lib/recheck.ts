const WAITS_S = [35, 70, 140, 280];
const TRIES = 10;

/**
 * Looks now and then whether an outage is over, for as long as `stillDown` says it isn't. Gently: further and further
 * apart, at slightly different times for every visitor, only while the page is being looked at, and not for ever.
 */
export function recheck(stillDown: () => Promise<boolean>, onGiveUp?: () => void, random: () => number = Math.random): () => void {
  let timer: ReturnType<typeof setTimeout> | undefined;
  let stopped = false;
  let tries = 0;
  const wait = () => {
    if (stopped) return;
    if (tries >= TRIES) return onGiveUp?.();
    const seconds = WAITS_S[Math.min(tries, WAITS_S.length - 1)]!;
    timer = setTimeout(look, seconds * 1000 * (1 + 0.25 * random()));
  };
  const look = () => {
    if (document.hidden) return document.addEventListener("visibilitychange", look, { once: true });
    tries += 1;
    void stillDown().catch(() => true).then((down) => { if (down) wait(); });
  };
  wait();
  return () => {
    stopped = true;
    clearTimeout(timer);
    document.removeEventListener("visibilitychange", look);
  };
}
