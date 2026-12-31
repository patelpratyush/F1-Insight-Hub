"use client";

import { useCallback, useSyncExternalStore, type RefObject } from "react";

function subscribe(onChange: () => void) {
  document.addEventListener("fullscreenchange", onChange);
  return () => document.removeEventListener("fullscreenchange", onChange);
}

/** Full screen for one element. The toggle is null where the browser can't do it (iPhone Safari). */
export function useFullscreen(target: RefObject<HTMLElement | null>): [boolean, (() => void) | null] {
  const full = useSyncExternalStore(subscribe, () => document.fullscreenElement !== null, () => false);
  const can = useSyncExternalStore(subscribe, () => document.fullscreenEnabled === true, () => false);
  const toggle = useCallback(() => {
    if (document.fullscreenElement) void document.exitFullscreen();
    else void target.current?.requestFullscreen().catch(() => undefined);
  }, [target]);
  return [full, can ? toggle : null];
}
